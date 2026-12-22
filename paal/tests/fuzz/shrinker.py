"""
Automatic delta-debugging shrinker for `FuzzCase` findings.

Minimizes `source`, `mutated_bytecode`, `bytecode`, and `malformed` reproducers while verifying at every step (in an
isolated subprocess) that the target failure mode continues to reproduce, bounded by a strict wall-clock budget so
overnight campaigns never stall on shrinking.
"""
import ast
import copy
import tempfile
import time
import typing as ta

from .bytecodeasm import AsmFuncSpec
from .bytecodeasm import AsmInstr
from .bytecodeasm import AsmItem
from .bytecodeasm import BytecodeAssemblyError
from .bytecodeasm import assemble_function
from .models import CEVAL_MODE
from .models import EngineMode
from .models import FuzzCase
from .workers import WorkerHandle
from .workers import run_standalone
from .workers import run_vault_roundtrip


##


_ESSENTIAL_TOPLEVEL: frozenset[str] = frozenset({
    'run_typical',
    'TYPICAL_STEPS',
    'TARGETS',
})


def _reproduces(
        case: FuzzCase,
        mode: EngineMode,
        *,
        target_failure_kind: str | None,
        case_timeout_s: float,
        refcount_calls: int,
        ceval_w: WorkerHandle | None = None,
        mode_w: WorkerHandle | None = None,
) -> tuple[bool, str | None]:
    """Return `(still_fails_with_matching_kind, observed_failure_kind)` using persistent or standalone workers."""

    if case.kind == 'malformed' or mode.malformed_only:
        if mode_w is not None:
            res, _err = mode_w.run_case(case, timeout_s=case_timeout_s)
        else:
            res, _err = run_standalone(case, mode, timeout_s=case_timeout_s)
        if res.ok:
            return False, None
        ok_kind = target_failure_kind is None or res.failure_kind == target_failure_kind
        return ok_kind, res.failure_kind

    if ceval_w is not None:
        ref, _ref_err = ceval_w.run_case(
            case,
            timeout_s=case_timeout_s,
            refcount_calls=refcount_calls,
            depth_sweep=mode.depth_sweep,
        )
    else:
        ref, _ref_err = run_standalone(
            case,
            CEVAL_MODE,
            timeout_s=case_timeout_s,
            refcount_calls=refcount_calls,
            depth_sweep=mode.depth_sweep,
        )
    if not ref.ok or ref.phases is None:
        return False, None

    if mode.vault:
        got, _err = run_vault_roundtrip(
            case,
            mode,
            expected=ref.phases,
            timeout_s=case_timeout_s,
            refcount_calls=refcount_calls,
        )
    elif mode_w is not None:
        got, _err = mode_w.run_case(
            case,
            expected=ref.phases,
            timeout_s=case_timeout_s,
            refcount_calls=refcount_calls,
        )
    else:
        got, _err = run_standalone(
            case,
            mode,
            expected=ref.phases,
            timeout_s=case_timeout_s,
            refcount_calls=refcount_calls,
        )

    if got.ok:
        return False, None
    ok_kind = target_failure_kind is None or got.failure_kind == target_failure_kind
    return ok_kind, got.failure_kind


def _ddmin_indices(
        n: int,
        keep_test: ta.Callable[[list[int]], bool],
        deadline: float,
) -> list[int]:
    """Standard Zeller ddmin over item indices `0..n-1`, bounded by `deadline`."""

    current = list(range(n))
    granularity = 2
    while len(current) >= 2 and time.monotonic() < deadline:
        chunk = max(1, len(current) // granularity)
        reduced = False
        # Try dropping chunks.
        for start in range(0, len(current), chunk):
            if time.monotonic() >= deadline:
                break
            cand = current[:start] + current[start + chunk:]
            if not cand:
                continue
            if keep_test(cand):
                current = cand
                granularity = max(2, granularity - 1)
                reduced = True
                break
        if not reduced:
            if granularity >= len(current):
                break
            granularity = min(len(current), granularity * 2)
    return current


def _top_level_name(stmt: ast.stmt) -> str | None:
    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return stmt.name
    if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
        return stmt.targets[0].id
    return None


def _shrink_source_text(
        source: str,
        check_src: ta.Callable[[str], bool],
        deadline: float,
) -> str:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source

    best_src = source
    best_tree = tree

    def try_tree(cand_tree: ast.Module) -> bool:
        nonlocal best_src, best_tree
        if time.monotonic() >= deadline:
            return False
        ast.fix_missing_locations(cand_tree)
        try:
            cand_src = ast.unparse(cand_tree) + '\n'
            compile(cand_src, '<shrink>', 'exec')
        except SyntaxError:
            return False
        if len(cand_src) >= len(best_src):
            return False
        if check_src(cand_src):
            best_src = cand_src
            best_tree = cand_tree
            return True
        return False

    # Phase 0: Fast one-shot prune of top-level definitions whose names are never referenced outside themselves.
    if time.monotonic() < deadline:
        ref_names: set[str] = set()
        for st in best_tree.body:
            if _top_level_name(st) in _ESSENTIAL_TOPLEVEL:
                for node in ast.walk(st):
                    if isinstance(node, ast.Name):
                        ref_names.add(node.id)
                    elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                        ref_names.add(node.value)
        # Transitively include names referenced by already-reachable defs.
        changed_reach = True
        while changed_reach:
            changed_reach = False
            for st in best_tree.body:
                nm = _top_level_name(st)
                if nm is not None and nm in ref_names:
                    for node in ast.walk(st):
                        if isinstance(node, ast.Name) and node.id not in ref_names:
                            ref_names.add(node.id)
                            changed_reach = True
        kept_body = [
            st for st in best_tree.body
            if isinstance(st, (ast.Import, ast.ImportFrom)) or
            _top_level_name(st) in _ESSENTIAL_TOPLEVEL or
            _top_level_name(st) in ref_names
        ]
        if len(kept_body) < len(best_tree.body):
            try_tree(ast.Module(body=kept_body, type_ignores=[]))

    # Phase 1: Drop optional top-level definitions via ddmin (imports & non-essential funcs/classes/globals).
    removable_idxs = [
        i for i, st in enumerate(best_tree.body)
        if _top_level_name(st) not in _ESSENTIAL_TOPLEVEL
    ]
    if removable_idxs and time.monotonic() < deadline:
        orig_body = list(best_tree.body)
        essential_set = {i for i in range(len(orig_body)) if i not in removable_idxs}

        def keep_top(kept_pos: list[int]) -> bool:
            kept_orig = essential_set | {removable_idxs[p] for p in kept_pos}
            cand = ast.Module(body=[orig_body[i] for i in sorted(kept_orig)], type_ignores=[])
            return try_tree(cand)

        # First try dropping ALL removable items at once.
        if not keep_top([]):
            _ddmin_indices(len(removable_idxs), keep_top, deadline)

    # Phase 2: Shrink step counts (`TYPICAL_STEPS`, `ADVERSARIAL_STEPS`, `MUTATE_PHASES`) to 1 or 0.
    for var_name, targets in (
        ('MUTATE_PHASES', (0,)),
        ('ADVERSARIAL_STEPS', (0, 1)),
        ('TYPICAL_STEPS', (1,)),
    ):
        if time.monotonic() >= deadline:
            break
        for tgt_val in targets:
            cand = copy.deepcopy(best_tree)
            changed = False
            for st in cand.body:
                if (
                    isinstance(st, ast.Assign) and
                    len(st.targets) == 1 and
                    isinstance(st.targets[0], ast.Name) and
                    st.targets[0].id == var_name and
                    isinstance(st.value, ast.Constant) and
                    isinstance(st.value.value, int) and
                    st.value.value > tgt_val
                ):
                    st.value = ast.Constant(value=tgt_val)
                    changed = True
            if changed and try_tree(cand):
                break

    # Phase 3: Remove individual statements inside function bodies (and unwrap try/if/with wrappers).
    changed_pass = True
    while changed_pass and time.monotonic() < deadline:
        changed_pass = False
        n_top = len(best_tree.body)
        for ti in range(n_top):
            if time.monotonic() >= deadline:
                break
            st_top = best_tree.body[ti]
            if not isinstance(st_top, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            body_len = len(st_top.body)
            if body_len <= 1:
                continue
            for si in range(body_len - 1, -1, -1):
                if time.monotonic() >= deadline:
                    break
                cur_fn = best_tree.body[ti]
                if not isinstance(cur_fn, (ast.FunctionDef, ast.AsyncFunctionDef)) or si >= len(cur_fn.body):
                    continue
                if len(cur_fn.body) <= 1:
                    break
                # Try deleting statement `si`.
                cand = copy.deepcopy(best_tree)
                cfn = cand.body[ti]
                if not isinstance(cfn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                del cfn.body[si]
                if try_tree(cand):
                    changed_pass = True
                    continue
                # Try unwrapping compound statement (`If`, `Try`, `With`) into its main body.
                stmt = cur_fn.body[si]
                if isinstance(stmt, (ast.If, ast.Try, ast.With)) and stmt.body:
                    cand2 = copy.deepcopy(best_tree)
                    cfn2 = cand2.body[ti]
                    if not isinstance(cfn2, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        continue
                    cfn2.body[si:si + 1] = copy.deepcopy(stmt.body)
                    if try_tree(cand2):
                        changed_pass = True

    return best_src


def _shrink_bytecode_spec(
        case: FuzzCase,
        check_case: ta.Callable[[FuzzCase], bool],
        deadline: float,
) -> FuzzCase:
    best = case
    if best.bytecode_spec is None:
        return best

    funcs = list(best.bytecode_spec.get('funcs', ()))
    for fi, raw_fn in enumerate(funcs):
        if time.monotonic() >= deadline:
            break
        try:
            spec = AsmFuncSpec.from_dict(raw_fn)
        except Exception:  # noqa: BLE001, S112
            continue

        def try_spec(cand_spec: AsmFuncSpec, idx: int = fi) -> bool:
            nonlocal best, spec
            if time.monotonic() >= deadline or best.bytecode_spec is None:
                return False
            try:
                assemble_function(cand_spec, verify=True)
            except BytecodeAssemblyError:
                return False
            new_funcs = list(best.bytecode_spec['funcs'])
            new_funcs[idx] = cand_spec.to_dict()
            new_bcs = dict(best.bytecode_spec)
            new_bcs['funcs'] = new_funcs
            cand_case = FuzzCase(
                case_id=best.case_id,
                seed=best.seed,
                kind=best.kind,
                profile=best.profile,
                origin='shrink',
                bytecode_spec=new_bcs,
                parent_id=case.case_id,
            )
            if check_case(cand_case):
                best = cand_case
                spec = cand_spec
                return True
            return False

        # 1. Strip all redundant EXTENDED_ARG prefixes.
        if any(isinstance(it, AsmInstr) and it.ext_prefix > 0 for it in spec.items):
            stripped: list[AsmItem] = [
                AsmInstr(op=it.op, arg=it.arg, target=it.target, ext_prefix=0)
                if isinstance(it, AsmInstr) else it
                for it in spec.items
            ]
            try_spec(AsmFuncSpec(
                name=spec.name,
                argnames=spec.argnames,
                varnames=spec.varnames,
                consts=spec.consts,
                names=spec.names,
                items=tuple(stripped),
                exc_table=spec.exc_table,
                flags=spec.flags,
                posonlyargcount=spec.posonlyargcount,
                kwonlyargcount=spec.kwonlyargcount,
                freevars=spec.freevars,
                cellvars=spec.cellvars,
            ))

        # 2. Strip NOP and NOT_TAKEN instructions.
        if any(isinstance(it, AsmInstr) and it.op in ('NOP', 'NOT_TAKEN') for it in spec.items):
            no_nops = tuple(
                it for it in spec.items
                if not (isinstance(it, AsmInstr) and it.op in ('NOP', 'NOT_TAKEN'))
            )
            try_spec(AsmFuncSpec(
                name=spec.name,
                argnames=spec.argnames,
                varnames=spec.varnames,
                consts=spec.consts,
                names=spec.names,
                items=no_nops,
                exc_table=spec.exc_table,
                flags=spec.flags,
                posonlyargcount=spec.posonlyargcount,
                kwonlyargcount=spec.kwonlyargcount,
                freevars=spec.freevars,
                cellvars=spec.cellvars,
            ))

        # 3. Drop trailing unused padded locals.
        if len(spec.varnames) > len(spec.argnames) + 6:
            trimmed = spec.varnames[:len(spec.argnames) + 6]
            try_spec(AsmFuncSpec(
                name=spec.name,
                argnames=spec.argnames,
                varnames=trimmed,
                consts=spec.consts,
                names=spec.names,
                items=spec.items,
                exc_table=spec.exc_table,
                flags=spec.flags,
                posonlyargcount=spec.posonlyargcount,
                kwonlyargcount=spec.kwonlyargcount,
                freevars=spec.freevars,
                cellvars=spec.cellvars,
            ))

    # 4. Also shrink harness_source via AST shrinker.
    if best.bytecode_spec is not None and best.bytecode_spec.get('harness_source') and time.monotonic() < deadline:
        orig_harness = str(best.bytecode_spec['harness_source'])

        def check_harness(cand_h: str) -> bool:
            if best.bytecode_spec is None:
                return False
            new_bcs = dict(best.bytecode_spec)
            new_bcs['harness_source'] = cand_h
            cand_case = FuzzCase(
                case_id=best.case_id,
                seed=best.seed,
                kind=best.kind,
                profile=best.profile,
                origin='shrink',
                bytecode_spec=new_bcs,
                parent_id=case.case_id,
            )
            return check_case(cand_case)

        shrunk_h = _shrink_source_text(orig_harness, check_harness, deadline)
        if shrunk_h != orig_harness and best.bytecode_spec is not None:
            new_bcs = dict(best.bytecode_spec)
            new_bcs['harness_source'] = shrunk_h
            best = FuzzCase(
                case_id=best.case_id,
                seed=best.seed,
                kind=best.kind,
                profile=best.profile,
                origin='shrink',
                bytecode_spec=new_bcs,
                parent_id=case.case_id,
            )

    return best


def _shrink_malformed(
        case: FuzzCase,
        check_case: ta.Callable[[FuzzCase], bool],
        deadline: float,
) -> FuzzCase:
    best = case
    if best.bytecode_spec is None:
        return best

    for field, step in (('co_code_hex', 4), ('co_exceptiontable_hex', 2)):
        raw_hex = str(best.bytecode_spec.get(field, ''))
        units = [raw_hex[i:i + step] for i in range(0, len(raw_hex), step)]
        if len(units) <= 1 or time.monotonic() >= deadline:
            continue

        def keep_units(kept: list[int], fld: str = field, orig_u: list[str] = units) -> bool:
            nonlocal best
            if best.bytecode_spec is None:
                return False
            new_bcs = dict(best.bytecode_spec)
            new_bcs[fld] = ''.join(orig_u[i] for i in kept)
            cand = FuzzCase(
                case_id=best.case_id,
                seed=best.seed,
                kind='malformed',
                profile=best.profile,
                origin='shrink',
                bytecode_spec=new_bcs,
                parent_id=case.case_id,
            )
            if check_case(cand):
                best = cand
                return True
            return False

        if not keep_units([]):
            _ddmin_indices(len(units), keep_units, deadline)

    return best


def shrink_case(
        case: FuzzCase,
        mode: EngineMode,
        *,
        target_failure_kind: str | None = None,
        timeout_s: float = 90.0,
        case_timeout_s: float = 30.0,
        refcount_calls: int = 8,
) -> FuzzCase | None:
    """
    Delta-debug `case` until minimal or `timeout_s` expires.
    Returns minimized `FuzzCase`, or `None` if the original case does not reproduce standalone.
    """

    deadline = time.monotonic() + timeout_s
    with tempfile.TemporaryDirectory(prefix='paal-fuzz-shrink-') as td:
        ceval_w = WorkerHandle(CEVAL_MODE, work_dir=td, worker_id='sh_ceval', recycle_cases=200)
        mode_w = (
            None if mode.vault else
            WorkerHandle(mode, work_dir=td, worker_id=f'sh_{mode.name}', recycle_cases=100)
        )
        try:
            ok, observed_kind = _reproduces(
                case,
                mode,
                target_failure_kind=target_failure_kind,
                case_timeout_s=case_timeout_s,
                refcount_calls=refcount_calls,
                ceval_w=ceval_w,
                mode_w=mode_w,
            )
            if not ok:
                return None
            want_kind = target_failure_kind or observed_kind

            def check_cand(cand: FuzzCase) -> bool:
                if time.monotonic() >= deadline:
                    return False
                repro, _ = _reproduces(
                    cand,
                    mode,
                    target_failure_kind=want_kind,
                    case_timeout_s=case_timeout_s,
                    refcount_calls=refcount_calls,
                    ceval_w=ceval_w,
                    mode_w=mode_w,
                )
                return repro

            best = case

            if best.kind == 'malformed':
                return _shrink_malformed(best, check_cand, deadline)

            if best.kind == 'bytecode':
                return _shrink_bytecode_spec(best, check_cand, deadline)

            # For mutated_bytecode, first reduce bytecode_mutations (down to plain source if mutations aren't needed!).
            if best.kind == 'mutated_bytecode' and best.bytecode_mutations:
                plain_cand = FuzzCase(
                    case_id=best.case_id,
                    seed=best.seed,
                    kind='source',
                    profile=best.profile,
                    origin='shrink',
                    source=best.source,
                    bytecode_mutations=(),
                    parent_id=case.case_id,
                )
                if check_cand(plain_cand):
                    best = plain_cand
                elif len(best.bytecode_mutations) > 1:
                    orig_muts = best.bytecode_mutations

                    def keep_muts(kept: list[int]) -> bool:
                        nonlocal best
                        cand = FuzzCase(
                            case_id=best.case_id,
                            seed=best.seed,
                            kind='mutated_bytecode',
                            profile=best.profile,
                            origin='shrink',
                            source=best.source,
                            bytecode_mutations=tuple(orig_muts[i] for i in kept),
                            parent_id=case.case_id,
                        )
                        if check_cand(cand):
                            best = cand
                            return True
                        return False

                    _ddmin_indices(len(orig_muts), keep_muts, deadline)

            # Shrink Python source via AST ddmin.
            if best.source and time.monotonic() < deadline:
                def check_src(cand_src: str) -> bool:
                    cand = FuzzCase(
                        case_id=best.case_id,
                        seed=best.seed,
                        kind=best.kind,
                        profile=best.profile,
                        origin='shrink',
                        source=cand_src,
                        bytecode_mutations=best.bytecode_mutations,
                        parent_id=case.case_id,
                    )
                    return check_cand(cand)

                shrunk_src = _shrink_source_text(best.source, check_src, deadline)
                if shrunk_src != best.source:
                    best = FuzzCase(
                        case_id=best.case_id,
                        seed=best.seed,
                        kind=best.kind,
                        profile=best.profile,
                        origin='shrink',
                        source=shrunk_src,
                        bytecode_mutations=best.bytecode_mutations,
                        parent_id=case.case_id,
                    )

            return best
        finally:
            ceval_w.close()
            if mode_w is not None:
                mode_w.close()
