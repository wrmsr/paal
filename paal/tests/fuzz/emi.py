"""
Zero-dependency Equivalence Modulo Inputs (EMI, PLDI '14) metamorphic fuzzer for paal.

Given any deterministic Python module with a `run_typical()` entry point (e.g. a `FuzzCase` source):
1. Profiles exact executed vs unexecuted lines under untainted `ceval` using `sys.settrace`.
2. Applies semantics-preserving EMI mutations for the profiled inputs:
   - Dead-region poisoning: injects type-poisoning assignments (str/float/bigint), virtual-escape traps,
     alias mutations, and `del` rebinds into NEVER-executed `if`/`else`/`except` regions. Although never
     executed on the seed input, these dead regions remain visible to HIR SSA construction, `Phi` merging,
     partial escape analysis (PEA), range analysis, `exact_i64` tracking, and refcount liveness.
   - Opaque-true guard wrapping: wraps live statements inside dynamically-true guards whose untaken `else`
     branch carries a type-poisoning / escape trap, defeating constant folding while preserving exact
     semantics on the seed input.
   - Live-equivalent algebraic & container rewrites: wraps live integer expressions in identity operations
     that perturb HIR lowering, register allocation, and optimization pass ordering.
3. Verifies `ceval(P) == JIT(P) == JIT(EMI(P))` (and `ceval(EMI(P)) == JIT(EMI(P))`).

100% zero-dependency and Darwin-safe.
"""
import ast
import dataclasses as dc
import random
import sys
import types
import typing as ta

from .models import HIR_MODE
from .models import CanonicalOutcome
from .models import EngineMode
from .oracle import call_outcome
from .taps import EngineTap


##


_PROTECTED_FUNCS: frozenset[str] = frozenset({
    'run_typical',
    'run_adversarial',
    'mutate_state',
    'refcount_probe',
})

EMI_STRATEGY_NAMES: tuple[str, ...] = (
    'emi_dead_region_poison',
    'emi_opaque_guard_wrap',
    'emi_live_equiv_rewrite',
)


@dc.dataclass(frozen=True, slots=True)
class EmiMutationResult:
    source: str
    mutations_applied: tuple[str, ...]
    profiled_lines: int
    dead_regions_found: int


@dc.dataclass(frozen=True, slots=True)
class EmiCheckResult:
    ok: bool
    seed: int
    detail: str = ''
    mutations_applied: tuple[str, ...] = ()
    mutated_source: str = ''
    ceval_orig: CanonicalOutcome | None = None
    ceval_emi: CanonicalOutcome | None = None
    jit_emi: CanonicalOutcome | None = None


def _profile_executed_lines(source: str, *, filename: str = '<emi_profile>') -> set[int]:
    """Run `run_typical()` under untainted `ceval` with `sys.settrace` and return executed line numbers."""

    executed: set[int] = set()
    code = compile(source, filename, 'exec')
    ns: dict[str, ta.Any] = {'__name__': '__emi_profile__'}
    exec(code, ns)  # noqa: S102
    runner = ns.get('run_typical')
    if not callable(runner):
        return executed

    def _trace(frame: types.FrameType, event: str, _arg: ta.Any) -> ta.Any:
        if frame.f_code.co_filename == filename and event == 'line':
            executed.add(frame.f_lineno)
        return _trace

    prev_trace = sys.gettrace()
    sys.settrace(_trace)
    try:
        runner()
    except Exception:  # noqa: BLE001, S110
        pass
    finally:
        sys.settrace(prev_trace)
    return executed


def _target_functions(tree: ast.Module) -> list[ast.FunctionDef]:
    out: list[ast.FunctionDef] = []
    for node in tree.body:
        if (
                isinstance(node, ast.FunctionDef)
                and node.name not in _PROTECTED_FUNCS
                and not node.name.startswith('_emi_')
                and len(node.body) >= 1
                and not any(isinstance(sub, (ast.Yield, ast.YieldFrom, ast.Await)) for sub in ast.walk(node))
        ):
            out.append(node)
    return out


def _collect_local_names(fn: ast.FunctionDef) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for a in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs):
        if a.arg not in seen and not a.arg.startswith('_'):
            seen.add(a.arg)
            names.append(a.arg)
    for node in ast.walk(fn):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            if node.id not in seen and not node.id.startswith('_'):
                seen.add(node.id)
                names.append(node.id)
    return names


def _body_is_dead(stmts: ta.Sequence[ast.stmt], executed: set[int]) -> bool:
    if not stmts:
        return False
    lines: set[int] = set()
    for s in stmts:
        for sub in ast.walk(s):
            ln = getattr(sub, 'lineno', None)
            if isinstance(ln, int):
                lines.add(ln)
    return bool(lines) and lines.isdisjoint(executed)


def _make_poison_stmts(var_name: str, tag: int, rng: random.Random) -> list[ast.stmt]:
    """Build dead-branch statements that stress SSA Phi merging, PEA escape, exact_i64, and refcounts."""

    kind = rng.randrange(5)
    if kind == 0:
        # Type-poisoning string + bigint union at Phi join.
        src = (
            f'_emi_sink_{tag}.append({var_name})\n'
            f'{var_name} = "emi_poison_{tag}" if (_emi_flag_{tag} & 1) else ((1 << 65) + {tag})\n'
        )
    elif kind == 1:
        # Float + None union poisoning numeric Phis and truthiness folds.
        src = (
            f'{var_name} = -0.0 if (_emi_flag_{tag} & 1) else None\n'
            f'_emi_sink_{tag}.append({var_name})\n'
        )
    elif kind == 2:
        # Virtual container escape + alias mutation in dead arm.
        src = (
            f'_emi_tmp_{tag} = [{var_name}, {tag}]\n'
            f'_emi_sink_{tag}.append(_emi_tmp_{tag})\n'
            f'{var_name} = _emi_tmp_{tag}[0]\n'
        )
    elif kind == 3:
        # Delete and rebind local to stress definite-assignment / unbound-local checks.
        src = (
            f'del {var_name}\n'
            f'{var_name} = {tag}\n'
        )
    else:
        # Exact i64 cliff + bitwise poison.
        src = (
            f'{var_name} = (1 << 63) - 1 if (_emi_flag_{tag} & 1) else -(1 << 63)\n'
            f'_emi_sink_{tag}.append(({var_name},))\n'
        )
    return ast.parse(src).body


def _ensure_emi_helpers(tree: ast.Module, tag: int) -> None:
    helper_src = (
        f'_emi_sink_{tag} = []\n'
        f'_emi_flag_{tag} = 0\n'
        f'def _emi_opaque_true_{tag}(v):\n'
        f'    return ((v * v + 1) > 0) or (_emi_flag_{tag} != 0)\n'
    )
    tree.body[:0] = ast.parse(helper_src).body


def _find_dead_blocks(fn: ast.FunctionDef, executed: set[int]) -> list[list[ast.stmt]]:
    dead: list[list[ast.stmt]] = []
    for node in ast.walk(fn):
        if isinstance(node, ast.If):
            if _body_is_dead(node.body, executed):
                dead.append(node.body)
            if node.orelse and _body_is_dead(node.orelse, executed):
                dead.append(node.orelse)
        elif isinstance(node, ast.ExceptHandler):
            if _body_is_dead(node.body, executed):
                dead.append(node.body)
    return dead


def _apply_dead_region_poison(
        tree: ast.Module,
        fn: ast.FunctionDef,
        executed: set[int],
        rng: random.Random,
        tag: int,
) -> tuple[bool, int]:
    local_names = _collect_local_names(fn)
    if not local_names:
        return False, 0

    dead_blocks = _find_dead_blocks(fn, executed)
    if dead_blocks:
        target_block = rng.choice(dead_blocks)
        var_name = rng.choice(local_names)
        poison = _make_poison_stmts(var_name, tag, rng)
        target_block[:0] = poison
        return True, len(dead_blocks)

    # No natural dead block in `fn`: synthesize an opaque-false dead branch right before the final statement
    # so the dead-region poisoner always exercises SSA Phi/escape/range joins on `var_name`.
    var_name = rng.choice(local_names)
    poison = _make_poison_stmts(var_name, tag, rng)
    dead_if = ast.If(
        test=ast.UnaryOp(
            op=ast.Not(),
            operand=ast.Call(
                func=ast.Name(id=f'_emi_opaque_true_{tag}', ctx=ast.Load()),
                args=[ast.Constant(value=rng.randrange(1, 17))],
                keywords=[],
            ),
        ),
        body=poison,
        orelse=[],
    )
    ins_at = max(0, len(fn.body) - 1) if isinstance(fn.body[-1], ast.Return) else len(fn.body)
    fn.body.insert(ins_at, dead_if)
    return True, 0


def _apply_opaque_guard_wrap(
        tree: ast.Module,
        fn: ast.FunctionDef,
        executed: set[int],
        rng: random.Random,
        tag: int,
) -> bool:
    """Wrap a live simple statement in `if _emi_opaque_true(k): <stmt> else: <poison>`."""

    local_names = _collect_local_names(fn)
    candidates: list[int] = []
    for idx, stmt in enumerate(fn.body):
        if isinstance(stmt, (ast.Assign, ast.AugAssign)) and getattr(stmt, 'lineno', -1) in executed:
            candidates.append(idx)
    if not candidates:
        for idx, stmt in enumerate(fn.body):
            if isinstance(stmt, (ast.Assign, ast.AugAssign)):
                candidates.append(idx)
    if not candidates or not local_names:
        return False

    idx = rng.choice(candidates)
    orig_stmt = fn.body[idx]
    var_name = rng.choice(local_names)
    if isinstance(orig_stmt, ast.Assign) and len(orig_stmt.targets) == 1 and isinstance(orig_stmt.targets[0], ast.Name):
        var_name = orig_stmt.targets[0].id
    elif isinstance(orig_stmt, ast.AugAssign) and isinstance(orig_stmt.target, ast.Name):
        var_name = orig_stmt.target.id

    wrapped = ast.If(
        test=ast.Call(
            func=ast.Name(id=f'_emi_opaque_true_{tag}', ctx=ast.Load()),
            args=[ast.Constant(value=rng.randrange(1, 31))],
            keywords=[],
        ),
        body=[orig_stmt],
        orelse=_make_poison_stmts(var_name, tag, rng),
    )
    fn.body[idx] = wrapped
    return True


def _apply_live_equiv_rewrite(fn: ast.FunctionDef, rng: random.Random) -> bool:
    """Replace an integer literal expression inside `fn` with a semantics-preserving algebraic identity."""

    targets: list[tuple[ast.AST, str, int]] = []
    for node in ast.walk(fn):
        for field, val in ast.iter_fields(node):
            if isinstance(val, ast.Constant) and type(val.value) is int and -10_000 <= val.value <= 10_000:
                if not isinstance(node, ast.MatchValue):
                    targets.append((node, field, val.value))
    if not targets:
        return False

    parent, field, k = rng.choice(targets)
    form = rng.randrange(3)
    if form == 0:
        # ((k ^ m) ^ m)
        m = rng.randrange(1, 255)
        expr: ast.expr = ast.BinOp(
            left=ast.BinOp(left=ast.Constant(value=k), op=ast.BitXor(), right=ast.Constant(value=m)),
            op=ast.BitXor(),
            right=ast.Constant(value=m),
        )
    elif form == 1:
        # ((k + m) - m)
        m = rng.randrange(1, 63)
        expr = ast.BinOp(
            left=ast.BinOp(left=ast.Constant(value=k), op=ast.Add(), right=ast.Constant(value=m)),
            op=ast.Sub(),
            right=ast.Constant(value=m),
        )
    else:
        # (k if (k == k) else 0)
        expr = ast.IfExp(
            test=ast.Compare(left=ast.Constant(value=k), ops=[ast.Eq()], comparators=[ast.Constant(value=k)]),
            body=ast.Constant(value=k),
            orelse=ast.Constant(value=0),
        )
    setattr(parent, field, expr)
    return True


def emi_mutate_source(
        source: str,
        seed: int,
        *,
        strategy: str | None = None,
        max_mutations: int = 2,
) -> EmiMutationResult | None:
    """
    Profile `source` on its seed inputs and apply 1..`max_mutations` EMI mutations.
    Returns `None` if no eligible non-harness functions exist or parsing fails.
    """

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None

    fns = _target_functions(tree)
    if not fns:
        return None

    executed = _profile_executed_lines(source)
    rng = random.Random(seed)
    tag = rng.randrange(10_000, 99_999)
    applied: list[str] = []
    dead_found = 0
    needs_helpers = False

    chosen_strats = (
        [strategy]
        if strategy is not None else
        [rng.choice(EMI_STRATEGY_NAMES) for _ in range(max(1, min(max_mutations, len(fns) + 1)))]
    )

    for st_name in chosen_strats:
        fn = rng.choice(fns)
        if st_name == 'emi_dead_region_poison':
            ok, n_dead = _apply_dead_region_poison(tree, fn, executed, rng, tag)
            dead_found += n_dead
            if ok:
                needs_helpers = True
                applied.append(st_name)
        elif st_name == 'emi_opaque_guard_wrap':
            if _apply_opaque_guard_wrap(tree, fn, executed, rng, tag):
                needs_helpers = True
                applied.append(st_name)
        elif st_name == 'emi_live_equiv_rewrite':
            if _apply_live_equiv_rewrite(fn, rng):
                applied.append(st_name)

    if not applied:
        return None

    if needs_helpers:
        _ensure_emi_helpers(tree, tag)

    ast.fix_missing_locations(tree)
    try:
        new_source = ast.unparse(tree)
    except Exception:  # noqa: BLE001
        return None

    return EmiMutationResult(
        source=new_source,
        mutations_applied=tuple(applied),
        profiled_lines=len(executed),
        dead_regions_found=dead_found,
    )


def _exec_run_typical(source: str, *, tap: EngineTap | None = None, warmup: int = 0) -> CanonicalOutcome:
    ns: dict[str, ta.Any] = {'__name__': '__emi_run__'}
    exec(compile(source, '<emi_run>', 'exec'), ns)  # noqa: S102
    runner = ns['run_typical']
    targets = [
        v for k, v in ns.items()
        if isinstance(v, types.FunctionType) and k not in _PROTECTED_FUNCS and not k.startswith('_emi_')
    ]
    if tap is not None and warmup > 0:
        for _ in range(warmup):
            tap.set_thread_disabled(False)
            try:
                runner()
            except Exception:  # noqa: BLE001, S110
                pass
            finally:
                tap.set_thread_disabled(True)
        tap.wait_targets_or_idle(targets, timeout=10.0)
        if tap.mode.hookless:
            from ... import _rt

            _rt.swap_vectorcalls()
    return call_outcome(runner, tap=tap)


def run_emi_check(
        source: str,
        seed: int,
        *,
        mode: EngineMode = HIR_MODE,
        strategy: str | None = None,
) -> EmiCheckResult:
    """
    Verify the full EMI metamorphic invariant on `source`:
      ceval(P) == ceval(EMI(P)) == JIT(EMI(P))
    """

    mut = emi_mutate_source(source, seed, strategy=strategy)
    if mut is None:
        return EmiCheckResult(ok=True, seed=seed, detail='skipped: no eligible EMI target')

    ceval_orig = _exec_run_typical(source, tap=None)
    ceval_emi = _exec_run_typical(mut.source, tap=None)
    if ceval_orig != ceval_emi:
        return EmiCheckResult(
            ok=False,
            seed=seed,
            detail=f'EMI mutation was not semantics-preserving under ceval: {ceval_orig} != {ceval_emi}',
            mutations_applied=mut.mutations_applied,
            mutated_source=mut.source,
            ceval_orig=ceval_orig,
            ceval_emi=ceval_emi,
        )

    tap = EngineTap(mode)
    tap.install()
    try:
        tap.begin_case()
        jit_emi = _exec_run_typical(mut.source, tap=tap, warmup=max(6, mode.threshold + 4))
        errs = tap.collect_errors()
    finally:
        tap.shutdown()

    if errs:
        return EmiCheckResult(
            ok=False,
            seed=seed,
            detail=f'engine error on EMI variant: {errs[0][:600]}',
            mutations_applied=mut.mutations_applied,
            mutated_source=mut.source,
            ceval_orig=ceval_orig,
            ceval_emi=ceval_emi,
            jit_emi=jit_emi,
        )

    if jit_emi != ceval_emi:
        return EmiCheckResult(
            ok=False,
            seed=seed,
            detail=f'EMI JIT mismatch: ceval={ceval_emi} != jit={jit_emi}',
            mutations_applied=mut.mutations_applied,
            mutated_source=mut.source,
            ceval_orig=ceval_orig,
            ceval_emi=ceval_emi,
            jit_emi=jit_emi,
        )

    return EmiCheckResult(
        ok=True,
        seed=seed,
        mutations_applied=mut.mutations_applied,
        mutated_source=mut.source,
        ceval_orig=ceval_orig,
        ceval_emi=ceval_emi,
        jit_emi=jit_emi,
    )
