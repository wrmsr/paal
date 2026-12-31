"""
Differential execution engine, canonical result comparator, and refcount/weakref drift oracle.

Executes a `FuzzCase` through a structured multi-phase protocol (warmup -> steady -> adversarial guard-breaks ->
post-adversarial -> post-compile state invalidations -> refcount probe -> optional forced-deopt & cross-arch checks)
and compares JIT results against untainted `ceval` ground truth while respecting `CAVEATS.md`.
"""
import array
import contextlib
import dis
import gc
import importlib
import json
import math
import re
import sys
import time
import types
import typing as ta
import weakref

from ... import _rt
from .models import CanonicalOutcome
from .models import EngineResult
from .models import FuzzCase
from .models import PhaseRun
from .taps import EngineTap


##


_HEX_ADDR_RE = re.compile(r'0x[0-9a-fA-F]{6,}')
_SSIZE_OVERFLOW_MSGS = frozenset({
    'Python int too large to convert to C ssize_t',
    "cannot fit 'int' into an index-sized integer",
})
_MAX_CANON_DEPTH = 12
_MAX_CANON_ITEMS = 256
_MAX_STR_LEN = 2048
_BIG_INT_BITS = 53
_HARNESS_FN_NAMES = frozenset({'run_typical', 'run_adversarial', 'mutate_state', 'refcount_probe'})
_DEPTH_SWEEP_ORDER: tuple[int, ...] = (*range(80, 175), *range(40, 80))
_DEPTH_SWEEP_MAX_DIFFS = 8
_DEPTH_SWEEP_BUDGET_S = 2.5


class _RefSentinel:
    """Module-level sentinel class supporting weakrefs (never recreated per call, avoiding noted_types noise)."""

    __slots__ = ('tag', '__weakref__')

    def __init__(self, tag: int) -> None:
        super().__init__()

        self.tag = tag

    def __repr__(self) -> str:
        return f'Sentinel({self.tag})'

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _RefSentinel) and self.tag == other.tag

    def __hash__(self) -> int:
        return hash(('Sentinel', self.tag))


def _scrub_addrs(text: str) -> str:
    return _HEX_ADDR_RE.sub('0xADDR', text)


def _canon_float(x: float) -> list[ta.Any]:
    if math.isnan(x):
        return ['float', 'nan']
    if math.isinf(x):
        return ['float', '+inf' if x > 0 else '-inf']
    if x == 0.0:
        return ['float', '+0.0' if math.copysign(1.0, x) > 0 else '-0.0']
    return ['float', x.hex()]


def canonicalize(obj: ta.Any, *, _depth: int = 0, _seen: set[int] | None = None) -> ta.Any:
    """Convert an arbitrary Python value into a JSON-serializable, exact-type, address-free canonical tree."""

    if obj is None:
        return ['none']
    tp = type(obj)
    if tp is bool:
        return ['bool', bool(obj)]
    if tp is int:
        if obj.bit_length() > _BIG_INT_BITS:
            return ['bigint', hex(obj)]
        return ['int', int(obj)]
    if tp is float:
        return _canon_float(obj)
    if tp is complex:
        return ['complex', _canon_float(obj.real), _canon_float(obj.imag)]
    if tp is str:
        s = obj if len(obj) <= _MAX_STR_LEN else obj[:_MAX_STR_LEN] + f'...<{len(obj)}>'
        return ['str', s]
    if tp is bytes:
        b = obj[:_MAX_STR_LEN]
        return ['bytes', b.hex(), len(obj)]
    if tp is bytearray:
        b = bytes(obj[:_MAX_STR_LEN])
        return ['bytearray', b.hex(), len(obj)]
    if tp is slice:
        return ['slice', canonicalize(obj.start), canonicalize(obj.stop), canonicalize(obj.step)]
    if tp is range:
        return ['range', canonicalize(obj.start), canonicalize(obj.stop), canonicalize(obj.step)]

    if _depth >= _MAX_CANON_DEPTH:
        return ['depth_limit', tp.__qualname__]

    oid = id(obj)
    seen = set() if _seen is None else _seen
    if oid in seen:
        return ['cycle', tp.__qualname__]

    # Exact built-in containers and common subclasses.
    if isinstance(obj, (list, tuple)):
        seen.add(oid)
        try:
            items = [canonicalize(x, _depth=_depth + 1, _seen=seen) for x in obj[:_MAX_CANON_ITEMS]]
            return [tp.__qualname__, len(obj), items]
        finally:
            seen.discard(oid)

    if isinstance(obj, (dict, frozendict)):
        seen.add(oid)
        try:
            pairs = [
                [
                    canonicalize(k, _depth=_depth + 1, _seen=seen),
                    canonicalize(v, _depth=_depth + 1, _seen=seen),
                ]
                for k, v in list(obj.items())[:_MAX_CANON_ITEMS]
            ]
            return [tp.__qualname__, len(obj), pairs]
        finally:
            seen.discard(oid)

    if isinstance(obj, (set, frozenset)):
        seen.add(oid)
        try:
            c_items = [canonicalize(x, _depth=_depth + 1, _seen=seen) for x in obj]
            c_items.sort(key=lambda item: json.dumps(item, sort_keys=True))
            return [tp.__qualname__, len(obj), c_items[:_MAX_CANON_ITEMS]]
        finally:
            seen.discard(oid)

    if isinstance(obj, array.array):
        return ['array', obj.typecode, len(obj), [canonicalize(x, _depth=_depth + 1) for x in obj[:_MAX_CANON_ITEMS]]]

    if isinstance(obj, BaseException):
        return ['exc', tp.__qualname__, _scrub_addrs(str(obj))]

    # Custom objects: prefer structured state over repr (to avoid memory addresses).
    seen.add(oid)
    try:
        state: list[list[ta.Any]] = []
        d = getattr(obj, '__dict__', None)
        if isinstance(d, dict):
            for k in sorted(d):
                state.append([str(k), canonicalize(d[k], _depth=_depth + 1, _seen=seen)])
        slots = getattr(tp, '__slots__', ())
        if isinstance(slots, str):
            slots = (slots,)
        for sname in sorted(str(s) for s in slots):
            if sname in ('__dict__', '__weakref__'):
                continue
            if hasattr(obj, sname):
                state.append([sname, canonicalize(getattr(obj, sname), _depth=_depth + 1, _seen=seen)])
        if state:
            return ['obj', tp.__qualname__, state[:_MAX_CANON_ITEMS]]
        return ['repr', tp.__qualname__, _scrub_addrs(repr(obj))[:_MAX_STR_LEN]]
    finally:
        seen.discard(oid)


def _call_raw(fn: ta.Callable[..., ta.Any], *args: ta.Any) -> None:
    try:
        fn(*args)
    except Exception:  # noqa: BLE001, S110
        pass


def call_outcome(
        fn: ta.Callable[..., ta.Any],
        *args: ta.Any,
        tap: EngineTap | None = None,
) -> CanonicalOutcome:
    if tap is not None:
        tap.set_thread_disabled(False)
    try:
        res = fn(*args)
    except Exception as e:  # noqa: BLE001
        if tap is not None:
            tap.set_thread_disabled(True)
        exc_msg = _scrub_addrs(str(e))[:_MAX_STR_LEN]
        if isinstance(e, OverflowError) and exc_msg in _SSIZE_OVERFLOW_MSGS:
            exc_msg = '<ssize_t overflow>'
        return CanonicalOutcome(
            status='raised',
            exc_type=type(e).__qualname__,
            exc_msg=exc_msg,
        )
    if tap is not None:
        tap.set_thread_disabled(True)
    return CanonicalOutcome(status='ok', value=canonicalize(res))


def _extract_module_targets(mod: types.ModuleType) -> list[types.FunctionType]:
    names = getattr(mod, 'TARGETS', ())
    seen: set[int] = set()
    out: list[types.FunctionType] = []

    def add_fn(obj: ta.Any) -> None:
        if isinstance(obj, types.FunctionType) and id(obj.__code__) not in seen:
            seen.add(id(obj.__code__))
            out.append(obj)
        elif isinstance(obj, property):
            for part in (obj.fget, obj.fset, obj.fdel):
                if isinstance(part, types.FunctionType) and id(part.__code__) not in seen:
                    seen.add(id(part.__code__))
                    out.append(part)
        elif isinstance(obj, (classmethod, staticmethod)):
            inner = getattr(obj, '__func__', None)
            if isinstance(inner, types.FunctionType) and id(inner.__code__) not in seen:
                seen.add(id(inner.__code__))
                out.append(inner)

    for name in names:
        val = getattr(mod, name, None)
        if isinstance(val, type):
            for member in vars(val).values():
                add_fn(member)
        else:
            add_fn(val)

    # Also include any helper functions defined in this module.
    for val in vars(mod).values():
        if isinstance(val, types.FunctionType) and val.__module__ == mod.__name__:
            add_fn(val)
        elif isinstance(val, type) and val.__module__ == mod.__name__:
            for member in vars(val).values():
                add_fn(member)

    return out


def _collect_bytecodes(targets: ta.Sequence[types.FunctionType]) -> set[str]:
    ops: set[str] = set()
    for fn in targets:
        try:
            for ins in dis.get_instructions(fn.__code__):
                ops.add(ins.opname)
        except Exception:  # noqa: BLE001, S110
            pass
    return ops


_MOD_SEQ = 0


@contextlib.contextmanager
def load_case_module(case: FuzzCase, *, deterministic_name: bool = False) -> ta.Iterator[types.ModuleType]:
    """
    Materialize a `FuzzCase` into a real `sys.modules`-registered `ModuleType` (unlocking watched globals in HIR)
    and remove it cleanly on exit.
    """

    global _MOD_SEQ
    _MOD_SEQ += 1
    if deterministic_name:
        mod_name = f'paal_fuzz_mod_{case.case_id}'
    else:
        mod_name = f'paal_fuzz_mod_{case.case_id}_{_MOD_SEQ}'

    mod = types.ModuleType(mod_name)
    mod.__dict__['__name__'] = mod_name
    mod.__dict__['__builtins__'] = __builtins__
    sys.modules[mod_name] = mod
    try:
        if case.kind in ('source', 'mutated_bytecode'):
            code = compile(case.source, f'<fuzz:{case.case_id}>', 'exec')
            exec(code, mod.__dict__)
            if case.kind == 'mutated_bytecode' and case.bytecode_mutations:
                mut_mod = importlib.import_module('paal.tests.fuzz.mutators')
                mut_mod.apply_bytecode_mutations(mod, case.bytecode_mutations)
        elif case.kind == 'bytecode':
            if case.bytecode_spec is None:
                raise ValueError(f'bytecode case {case.case_id} missing bytecode_spec')
            asm_mod = importlib.import_module('paal.tests.fuzz.bytecodeasm')
            asm_mod.instantiate_bytecode_case(case.bytecode_spec, mod)
        else:
            raise ValueError(f'cannot execute case kind {case.kind!r}')
        yield mod
    finally:
        sys.modules.pop(mod_name, None)


def _measure_refcounts(
        probe_fn: ta.Callable[[list[ta.Any]], ta.Any],
        calls: int,
        *,
        tap: EngineTap | None = None,
) -> tuple[tuple[int, ...], int]:
    if calls <= 0:
        return (), 0

    sentinels = [_RefSentinel(i) for i in range(4)]

    def snapshot() -> list[int]:
        gc.collect()
        return [sys.getrefcount(s) for s in sentinels]

    def run_once(arg: list[ta.Any]) -> None:
        if tap is not None:
            tap.set_thread_disabled(False)
        try:
            _call_raw(probe_fn, arg)
        finally:
            if tap is not None:
                tap.set_thread_disabled(True)

    # One warm call absorbs lazy caches before measuring steady-state drift.
    run_once(sentinels)
    before = snapshot()
    for _ in range(calls):
        run_once(sentinels)
    after = snapshot()
    deltas = tuple(a - b for a, b in zip(after, before))

    # Temporary weakref death check: verifies no sentinel is permanently leaked.
    temps = [_RefSentinel(100 + i) for i in range(3)]
    wrefs = [weakref.ref(t) for t in temps]
    run_once(temps)
    temps.clear()
    gc.collect()
    alive = sum(1 for r in wrefs if r() is not None)
    return deltas, alive


def _collect_watched_module_objects(mod: types.ModuleType) -> list[tuple[str, ta.Any]]:
    """
    Collect non-immortal module-level objects whose reference counts must remain stable across steady calls:
    explicit `REFCOUNT_WATCH` names, module-defined functions, and their non-immortal `__defaults__` /
    `__kwdefaults__` values (catching leaks like `RT-B2` generator-func leaks and `RT-B5` kw-default leaks).
    """

    items: list[tuple[str, ta.Any]] = []
    seen_ids: set[int] = set()

    def _add(label: str, obj: ta.Any) -> None:
        if obj is None or isinstance(obj, (bool, int, float, str, bytes)):
            return
        oid = id(obj)
        if oid in seen_ids:
            return
        seen_ids.add(oid)
        items.append((label, obj))

    watch_names = getattr(mod, 'REFCOUNT_WATCH', ())
    for name in watch_names:
        if isinstance(name, str) and name in mod.__dict__:
            _add(f'watch:{name}', mod.__dict__[name])

    for name in sorted(mod.__dict__):
        if name.startswith('__') or name in _HARNESS_FN_NAMES:
            continue
        val = mod.__dict__[name]
        if isinstance(val, types.FunctionType) and val.__module__ == mod.__name__:
            _add(f'fn:{name}', val)
            defs = val.__defaults__
            if defs:
                for idx, dv in enumerate(defs):
                    _add(f'def:{name}[{idx}]', dv)
            kwdefs = val.__kwdefaults__
            if kwdefs:
                for k in sorted(kwdefs):
                    _add(f'kwdef:{name}.{k}', kwdefs[k])

    return items


def _module_retired_snapshot(mod: types.ModuleType) -> tuple[tuple[int, int], ...]:
    """Snapshot `(id(code), retired)` for module-defined functions and methods to detect in-window recompiles."""

    codes: list[types.CodeType] = []
    seen: set[int] = set()

    def _add_code(fn: ta.Any) -> None:
        if isinstance(fn, types.FunctionType) and fn.__module__ == mod.__name__:
            co = fn.__code__
            cid = id(co)
            if cid not in seen:
                seen.add(cid)
                codes.append(co)

    for name in sorted(mod.__dict__):
        if name.startswith('__'):
            continue
        val = mod.__dict__[name]
        if isinstance(val, types.FunctionType):
            _add_code(val)
        elif isinstance(val, type) and val.__module__ == mod.__name__:
            for attr in val.__dict__.values():
                _add_code(attr)

    return tuple((id(co), int(_rt.get_code_state(co)['retired'])) for co in codes)


def _measure_module_refcounts(
        mod: types.ModuleType,
        run_typical: ta.Callable[[int], ta.Any],
        refcount_probe: ta.Callable[[list[ta.Any]], ta.Any] | None,
        calls: int,
        *,
        tap: EngineTap | None = None,
        depth_sweep: bool = False,
) -> tuple[tuple[str, int], ...]:
    """Snapshot refcounts of watched module objects across repeated steady (and optional depth-swept) calls."""

    if calls <= 0:
        return ()
    watched = _collect_watched_module_objects(mod)
    if not watched:
        return ()

    sentinels = [_RefSentinel(200 + i) for i in range(4)]

    def _run_one() -> None:
        if tap is not None:
            tap.set_thread_disabled(False)
        try:
            if callable(refcount_probe):
                _call_raw(refcount_probe, sentinels)
            else:
                _call_raw(run_typical, 0)
        finally:
            if tap is not None:
                tap.set_thread_disabled(True)

    def _measure_once() -> tuple[list[tuple[str, int]], bool]:
        if tap is not None:
            tap.wait_idle()
        gc.collect()
        ret_before = _module_retired_snapshot(mod) if (tap is not None and tap.is_jit) else ()
        before = [sys.getrefcount(obj) for _, obj in watched]
        for _ in range(calls):
            _run_one()
        if depth_sweep:
            # Cross datastack chunk boundaries twice to catch slow-path default/kwargs leaks (RT-B5).
            deadline = time.monotonic() + 1.5
            for _rep in range(2):
                for d in range(85, 165):
                    if time.monotonic() >= deadline:
                        break
                    _call_at_depth(d, run_typical, 0, tap=tap)
        if tap is not None:
            tap.wait_idle()
        gc.collect()
        after = [sys.getrefcount(obj) for _, obj in watched]
        ret_after = _module_retired_snapshot(mod) if (tap is not None and tap.is_jit) else ()
        diffs = [
            (label, a - b)
            for (label, _obj), b, a in zip(watched, before, after)
            if a != b
        ]
        return diffs, ret_after != ret_before

    # Warm one call to absorb lazy caches before snapshotting.
    _run_one()
    nonzero, recompiled = _measure_once()
    # A tier-up, big-int promotion, or callee-invalidation recompile landing during a measurement window pins
    # referenced functions/classes in `retired_metadata`; re-measure while compilations are actively landing (up to 8
    # windows) and allow at most one confirmation window when no recompile occurred so real leaks are never masked.
    if nonzero and tap is not None and tap.is_jit:
        quiet_retries = 0
        for _ in range(8):
            if not recompiled:
                if quiet_retries >= 1:
                    break
                quiet_retries += 1
            nonzero, recompiled = _measure_once()
            if not nonzero:
                break
    return tuple(nonzero)


def _call_at_depth(
        depth: int,
        fn: ta.Callable[[int], ta.Any],
        step: int,
        *,
        tap: EngineTap | None = None,
) -> CanonicalOutcome:
    """
    Push `depth` real interpreted CPython frames onto `tstate->datastack_chunk` (with JIT disabled on this
    thread so the padding frames stay interpreted) before invoking `fn(step)` at the target datastack offset.
    """

    if depth > 0:
        return _call_at_depth(depth - 1, fn, step, tap=tap)
    return call_outcome(fn, step, tap=tap)


def _run_depth_sweep(
        fn: ta.Callable[[int], ta.Any],
        *,
        tap: EngineTap | None = None,
) -> tuple[tuple[int, CanonicalOutcome], ...]:
    """
    Invoke `fn(0)` across a full datastack chunk span (`_DEPTH_SWEEP_ORDER`), returning any depths whose
    outcome diverges from depth 0 (catching chunk-boundary frame-push slow-path bugs like `RT-B5`).
    """

    base = call_outcome(fn, 0, tap=tap)
    diffs: list[tuple[int, CanonicalOutcome]] = []
    deadline = time.monotonic() + _DEPTH_SWEEP_BUDGET_S
    for d in _DEPTH_SWEEP_ORDER:
        if time.monotonic() >= deadline:
            break
        out = _call_at_depth(d, fn, 0, tap=tap)
        if out != base:
            diffs.append((d, out))
            if len(diffs) >= _DEPTH_SWEEP_MAX_DIFFS:
                break
    return tuple(diffs)


def compare_phases(
        got: PhaseRun,
        want: PhaseRun,
        *,
        refcount_calls: int = 8,
) -> tuple[str | None, str]:
    """Compare a JIT `PhaseRun` against `ceval` ground truth. Returns `(failure_kind, detail)` or `(None, '')`."""

    for label, g_seq, w_seq in (
        ('typical', got.typical, want.typical),
        ('adversarial', got.adversarial, want.adversarial),
        ('post_adversarial', got.post_adversarial, want.post_adversarial),
    ):
        if len(g_seq) != len(w_seq):
            return 'mismatch', f'{label}: length mismatch got={len(g_seq)} want={len(w_seq)}'
        for idx, (g, w) in enumerate(zip(g_seq, w_seq)):
            if g != w:
                return 'mismatch', f'{label}[{idx}]:\n  got:  {g}\n  want: {w}'

    if len(got.invalidations) != len(want.invalidations):
        return 'mismatch', f'invalidations: phase count got={len(got.invalidations)} want={len(want.invalidations)}'
    for p_idx, (g_phase, w_phase) in enumerate(zip(got.invalidations, want.invalidations)):
        if len(g_phase) != len(w_phase):
            return 'mismatch', f'invalidation[{p_idx}]: length got={len(g_phase)} want={len(w_phase)}'
        for idx, (g, w) in enumerate(zip(g_phase, w_phase)):
            if g != w:
                return 'mismatch', f'invalidation[{p_idx}][{idx}]:\n  got:  {g}\n  want: {w}'

    if got.depth_sweep_diffs != want.depth_sweep_diffs:
        return (
            'mismatch',
            (
                f'depth_sweep: datastack chunk-boundary divergence:\n'
                f'  got:  {got.depth_sweep_diffs[:4]}\n'
                f'  want: {want.depth_sweep_diffs[:4]}'
            ),
        )

    if want.refcount_deltas and got.refcount_deltas:
        slack = max(2, refcount_calls // 2)
        if len(got.refcount_deltas) != len(want.refcount_deltas):
            return 'refcount_drift', f'refcount vector len got={got.refcount_deltas} want={want.refcount_deltas}'
        for idx, (gd, wd) in enumerate(zip(got.refcount_deltas, want.refcount_deltas)):
            if abs(gd - wd) >= slack:
                return (
                    'refcount_drift',
                    (
                        f'sentinel[{idx}] refcount drift over {refcount_calls} calls: got={got.refcount_deltas} '
                        f'want={want.refcount_deltas} (slack={slack})'
                    ),
                )
        if got.weakrefs_alive > want.weakrefs_alive:
            return (
                'refcount_drift',
                f'leaked temporary sentinel(s): weakrefs_alive got={got.weakrefs_alive} want={want.weakrefs_alive}',
            )

    if got.module_rc_deltas or want.module_rc_deltas:
        mod_slack = max(2, refcount_calls // 2) if refcount_calls > 0 else 2
        g_map = dict(got.module_rc_deltas)
        w_map = dict(want.module_rc_deltas)
        for key in sorted(set(g_map) | set(w_map)):
            gd = g_map.get(key, 0)
            wd = w_map.get(key, 0)
            if abs(gd - wd) >= mod_slack:
                return (
                    'refcount_drift',
                    (
                        f'module object {key!r} refcount drift over {refcount_calls} calls: '
                        f'got={gd:+d} want={wd:+d} (slack={mod_slack})'
                    ),
                )

    return None, ''


def _run_all_steps(
        fn: ta.Callable[[int], ta.Any],
        count: int,
        *,
        tap: EngineTap | None = None,
) -> tuple[CanonicalOutcome, ...]:
    return tuple(call_outcome(fn, i, tap=tap) for i in range(count))


def execute_case(
        case: FuzzCase,
        tap: EngineTap,
        *,
        expected: PhaseRun | None = None,
        refcount_calls: int = 8,
        run_forcing: bool | None = None,
        forcing_max_sites: int = 4,
        depth_sweep: bool | None = None,
        run_pass_oracle: bool | None = None,
        deterministic_mod_name: bool = False,
) -> EngineResult:
    """Run one `FuzzCase` against an `EngineTap`, returning full phase results, coverage, and any failure."""

    started = time.monotonic()
    # Keep JIT disabled across all harness bookkeeping (module exec, canonicalization, dis, coverage, comparison);
    # toggle it on strictly around target user-code invocations so the compiler never wastes time compiling the fuzzer.
    tap.set_thread_disabled(True)
    tap.begin_case()

    try:
        with load_case_module(case, deterministic_name=deterministic_mod_name) as mod:
            run_typical = getattr(mod, 'run_typical', None)
            if not callable(run_typical):
                return EngineResult(
                    case_id=case.case_id,
                    mode=tap.mode.name,
                    ok=False,
                    failure_kind='harness_error',
                    failure_detail='module defines no callable run_typical(step)',
                    elapsed_ms=(time.monotonic() - started) * 1000.0,
                )
            run_adversarial = getattr(mod, 'run_adversarial', None)
            mutate_state = getattr(mod, 'mutate_state', None)
            refcount_probe = getattr(mod, 'refcount_probe', None)
            typical_steps = int(getattr(mod, 'TYPICAL_STEPS', 3))
            adversarial_steps = int(getattr(mod, 'ADVERSARIAL_STEPS', 0))
            mutate_phases = int(getattr(mod, 'MUTATE_PHASES', 0))

            targets = _extract_module_targets(mod)
            primary_names = set(getattr(mod, 'TARGETS', ()))
            primary_targets = [f for f in targets if f.__name__ in primary_names] or targets[:4]
            bytecodes = _collect_bytecodes(targets)

            # Phase 1: Warmup to trigger Tier-1 -> Tier-2 (hir) or specialize + compile (rote).
            if tap.is_jit:
                if tap.mode.engine == 'rote':
                    warm_rounds = max(30, tap.mode.threshold + 8)
                    tap.set_thread_disabled(False)
                    try:
                        for _ in range(warm_rounds):
                            for s in range(typical_steps):
                                _call_raw(run_typical, s)
                    finally:
                        tap.set_thread_disabled(True)
                    tap.wait_idle(timeout=20.0)
                    tap.set_thread_disabled(False)
                    try:
                        for _ in range(4):
                            for s in range(typical_steps):
                                _call_raw(run_typical, s)
                    finally:
                        tap.set_thread_disabled(True)
                    tap.wait_idle(timeout=15.0)
                else:
                    # HIR: run until primary targets reach Tier-2 or warmup wall budget exhausted.
                    warm_deadline = time.monotonic() + (10.0 if tap.mode.self_accel else 15.0)
                    for rnd in range(40):
                        if time.monotonic() >= warm_deadline:
                            break
                        tap.set_thread_disabled(False)
                        try:
                            for _ in range(4):
                                for s in range(typical_steps):
                                    _call_raw(run_typical, s)
                        finally:
                            tap.set_thread_disabled(True)
                        rem_w = max(0.5, min(6.0, warm_deadline - time.monotonic()))
                        tap.wait_targets_or_idle(primary_targets, timeout=rem_w)
                        if rnd >= 1 and all(tap.is_target_settled(t) for t in primary_targets):
                            break
                if tap.mode.reclaim_code:
                    tap.trigger_reclaim(force_evict=False)
                if tap.mode.concurrent_gc:
                    gc_err = tap.trigger_concurrent_gc(active_only=True)
                    if gc_err is not None:
                        return EngineResult(
                            case_id=case.case_id,
                            mode=tap.mode.name,
                            ok=False,
                            failure_kind='gc_error',
                            failure_detail=gc_err,
                            elapsed_ms=(time.monotonic() - started) * 1000.0,
                        )

            # Phase 2: Steady-state typical outcomes.
            typical_out = _run_all_steps(run_typical, typical_steps, tap=tap)

            # Phase 3: Adversarial guard-breaking inputs + post-adversarial typical check.
            if callable(run_adversarial) and adversarial_steps > 0:
                adv_out = _run_all_steps(run_adversarial, adversarial_steps, tap=tap)
                if tap.is_jit:
                    tap.set_thread_disabled(False)
                    try:
                        for _ in range(3):
                            for s in range(adversarial_steps):
                                _call_raw(run_adversarial, s)
                    finally:
                        tap.set_thread_disabled(True)
                    tap.wait_targets_or_idle(primary_targets, timeout=10.0)
                    if tap.mode.reclaim_code:
                        tap.trigger_reclaim(force_evict=True)
                    if tap.mode.concurrent_gc:
                        gc_err = tap.trigger_concurrent_gc(active_only=False)
                        if gc_err is not None:
                            return EngineResult(
                                case_id=case.case_id,
                                mode=tap.mode.name,
                                ok=False,
                                failure_kind='gc_error',
                                failure_detail=gc_err,
                                elapsed_ms=(time.monotonic() - started) * 1000.0,
                            )
                post_adv_out = _run_all_steps(run_typical, typical_steps, tap=tap)
            else:
                adv_out = ()
                post_adv_out = ()

            # Phase 4: Post-compile state invalidations (globals, methods, class attrs, ABCs).
            inval_outs: list[tuple[CanonicalOutcome, ...]] = []
            if callable(mutate_state) and mutate_phases > 0:
                for p in range(mutate_phases):
                    tap.set_thread_disabled(False)
                    try:
                        mutate_state(p)
                    finally:
                        tap.set_thread_disabled(True)
                    step_res = list(_run_all_steps(run_typical, typical_steps, tap=tap))
                    if callable(run_adversarial) and adversarial_steps > 0:
                        step_res.extend(_run_all_steps(run_adversarial, adversarial_steps, tap=tap))
                    inval_outs.append(tuple(step_res))

            # Phase 5: Reference-count & weakref leak check (sentinels + whole-module objects).
            do_depth_sweep = tap.mode.depth_sweep if depth_sweep is None else depth_sweep
            rc_deltas: tuple[int, ...] = ()
            wr_alive = 0
            mod_rc_deltas: tuple[tuple[str, int], ...] = ()
            if refcount_calls > 0:
                if tap.is_jit and not tap.mode.self_accel:
                    tap.wait_idle(timeout=15.0)
                if callable(refcount_probe):
                    rc_deltas, wr_alive = _measure_refcounts(refcount_probe, refcount_calls, tap=tap)
                    # Re-measure once after waiting for idle if drift looks off (a compile may have landed mid-window).
                    if expected is not None and tap.is_jit and expected.refcount_deltas:
                        slack = max(2, refcount_calls // 2)
                        bad_rc = (
                            any(abs(g - w) >= slack for g, w in zip(rc_deltas, expected.refcount_deltas)) or
                            wr_alive > expected.weakrefs_alive
                        )
                        if bad_rc:
                            tap.wait_targets_or_idle(primary_targets, timeout=15.0)
                            rc_deltas, wr_alive = _measure_refcounts(refcount_probe, refcount_calls, tap=tap)

                mod_rc_deltas = _measure_module_refcounts(
                    mod,
                    run_typical,
                    refcount_probe if callable(refcount_probe) else None,
                    refcount_calls,
                    tap=tap,
                    depth_sweep=do_depth_sweep,
                )
                if expected is not None and tap.is_jit and mod_rc_deltas:
                    mod_slack = max(2, refcount_calls // 2)
                    w_map = dict(expected.module_rc_deltas)
                    if any(abs(d - w_map.get(k, 0)) >= mod_slack for k, d in mod_rc_deltas):
                        tap.wait_targets_or_idle(primary_targets, timeout=15.0)
                        mod_rc_deltas = _measure_module_refcounts(
                            mod,
                            run_typical,
                            refcount_probe if callable(refcount_probe) else None,
                            refcount_calls,
                            tap=tap,
                            depth_sweep=do_depth_sweep,
                        )

            # Phase 5b: Optional datastack chunk-boundary depth sweep (`RT-B5` class).
            depth_diffs: tuple[tuple[int, CanonicalOutcome], ...] = ()
            if do_depth_sweep:
                depth_diffs = _run_depth_sweep(run_typical, tap=tap)

            phases = PhaseRun(
                typical=typical_out,
                adversarial=adv_out,
                post_adversarial=post_adv_out,
                invalidations=tuple(inval_outs),
                refcount_deltas=rc_deltas,
                weakrefs_alive=wr_alive,
                module_rc_deltas=mod_rc_deltas,
                depth_sweep_diffs=depth_diffs,
            )

            if tap.is_jit and tap.mode.reclaim_code:
                tap.trigger_reclaim(force_evict=True)
            if tap.is_jit and tap.mode.concurrent_gc:
                gc_err = tap.trigger_concurrent_gc(active_only=False)
                if gc_err is not None:
                    return EngineResult(
                        case_id=case.case_id,
                        mode=tap.mode.name,
                        ok=False,
                        failure_kind='gc_error',
                        failure_detail=gc_err,
                        phases=phases,
                        elapsed_ms=(time.monotonic() - started) * 1000.0,
                    )

            repr_err = tap.check_compact_reprs(primary_targets)
            if repr_err is not None:
                return EngineResult(
                    case_id=case.case_id,
                    mode=tap.mode.name,
                    ok=False,
                    failure_kind='repr_error',
                    failure_detail=repr_err,
                    phases=phases,
                    elapsed_ms=(time.monotonic() - started) * 1000.0,
                )

            # Check internal engine errors before differential comparison.
            if tap.is_jit:
                if tap.mode.self_accel:
                    tap.wait_targets_or_idle(primary_targets, timeout=10.0)
                else:
                    tap.wait_idle(timeout=15.0)
            eng_errors = tap.collect_errors()
            coverage = tap.collect_coverage(targets, bytecodes)
            gdump = tap.graph_dump()

            if eng_errors:
                return EngineResult(
                    case_id=case.case_id,
                    mode=tap.mode.name,
                    ok=False,
                    failure_kind='engine_error',
                    failure_detail='\n\n'.join(eng_errors[:4]),
                    phases=phases,
                    coverage=coverage,
                    engine_errors=eng_errors,
                    graph_dump=gdump,
                    elapsed_ms=(time.monotonic() - started) * 1000.0,
                )

            # Differential check against ceval ground truth.
            if expected is not None:
                fkind, fdetail = compare_phases(phases, expected, refcount_calls=refcount_calls)
                if fkind is not None:
                    return EngineResult(
                        case_id=case.case_id,
                        mode=tap.mode.name,
                        ok=False,
                        failure_kind=fkind,
                        failure_detail=fdetail,
                        phases=phases,
                        coverage=coverage,
                        graph_dump=gdump,
                        elapsed_ms=(time.monotonic() - started) * 1000.0,
                    )

            # Helper shared by forcing sweep and white-box pass-bisection oracle.
            def _check_recompiled(label: str) -> str | None:
                if expected is None:
                    return None
                got_typ = _run_all_steps(run_typical, typical_steps, tap=tap)
                if mutate_phases == 0:
                    if got_typ != expected.typical:
                        return f'({label}) typical mismatch:\n  got:  {got_typ}\n  want: {expected.typical}'
                    if callable(run_adversarial) and adversarial_steps > 0:
                        got_adv = _run_all_steps(run_adversarial, adversarial_steps, tap=tap)
                        if got_adv != expected.adversarial:
                            return (
                                f'({label}) adversarial mismatch:\n'
                                f'  got:  {got_adv}\n  want: {expected.adversarial}'
                            )
                elif expected.invalidations:
                    want_last_typ = expected.invalidations[-1][:typical_steps]
                    if got_typ != want_last_typ:
                        return (
                            f'({label}) post-inval typical mismatch:\n'
                            f'  got:  {got_typ}\n  want: {want_last_typ}'
                        )
                return None

            # Phase 6: Optional sampled Forcing(leave/side) + observed=True sweep (HIR only).
            do_forcing = tap.mode.forcing if run_forcing is None else run_forcing
            if do_forcing and expected is not None:
                def _check_forced(label: str) -> str | None:
                    base_err = _check_recompiled(label)
                    if base_err is not None:
                        return f'forced {base_err}'
                    if callable(refcount_probe) and refcount_calls > 0 and expected.refcount_deltas:
                        frc, fwr = _measure_refcounts(refcount_probe, max(4, refcount_calls // 2), tap=tap)
                        slack = max(2, max(4, refcount_calls // 2) // 2)
                        if any(abs(g - w) >= slack for g, w in zip(frc, expected.refcount_deltas)):
                            return f'forced ({label}) refcount drift: got={frc} want={expected.refcount_deltas}'
                        if fwr > expected.weakrefs_alive:
                            return f'forced ({label}) leaked temporary sentinel: alive={fwr}'
                    return None

                ferr = tap.run_forcing_sweep(
                    primary_targets,
                    _check_forced,
                    max_sites=forcing_max_sites,
                    seed=case.seed,
                )
                if ferr is not None:
                    return EngineResult(
                        case_id=case.case_id,
                        mode=tap.mode.name,
                        ok=False,
                        failure_kind='forcing_mismatch',
                        failure_detail=ferr,
                        phases=phases,
                        coverage=coverage,
                        graph_dump=gdump,
                        elapsed_ms=(time.monotonic() - started) * 1000.0,
                    )

            # Phase 6b: Optional white-box HIR pass-bisection oracle (0-pass vs full pipeline).
            do_pass_oracle = tap.mode.pass_oracle if run_pass_oracle is None else run_pass_oracle
            if do_pass_oracle and expected is not None:
                perr = tap.run_pass_bisect_check(primary_targets, _check_recompiled)
                if perr is not None:
                    return EngineResult(
                        case_id=case.case_id,
                        mode=tap.mode.name,
                        ok=False,
                        failure_kind='pass_oracle_mismatch',
                        failure_detail=perr,
                        phases=phases,
                        coverage=coverage,
                        graph_dump=gdump,
                        elapsed_ms=(time.monotonic() - started) * 1000.0,
                    )

            # Phase 7: Optional cross-arch (non-host arch) assembly check.
            if tap.mode.cross_arch:
                cerr = tap.run_cross_arch_check(primary_targets, seed=case.seed)
                if cerr is not None:
                    return EngineResult(
                        case_id=case.case_id,
                        mode=tap.mode.name,
                        ok=False,
                        failure_kind='cross_arch_error',
                        failure_detail=cerr,
                        phases=phases,
                        coverage=coverage,
                        graph_dump=gdump,
                        elapsed_ms=(time.monotonic() - started) * 1000.0,
                    )

            # Phase 8: Optional multi-threaded + chaos stress run.
            if tap.mode.threads and tap.is_jit:
                chaos_mod = importlib.import_module('paal.tests.fuzz.chaos')
                exp_excs: frozenset[str] = frozenset()
                if expected is not None:
                    exp_excs = frozenset(
                        o.exc_type
                        for o in (*expected.typical, *expected.adversarial, *expected.post_adversarial)
                        if o.exc_type is not None
                    )
                ch_err = chaos_mod.run_module_chaos(
                    mod,
                    seed=case.seed,
                    disable_chaos_thread=lambda: tap.set_thread_disabled(True),
                    reclaim_fn=(
                        (lambda: tap.trigger_reclaim(force_evict=True))
                        if tap.mode.reclaim_code
                        else None
                    ),
                    concurrent_gc_fn=(
                        (lambda alt: tap.trigger_concurrent_gc(active_only=alt))
                        if tap.mode.concurrent_gc
                        else None
                    ),
                    expected_exc_names=exp_excs,
                )
                if ch_err is not None:
                    return EngineResult(
                        case_id=case.case_id,
                        mode=tap.mode.name,
                        ok=False,
                        failure_kind='chaos_error',
                        failure_detail=ch_err,
                        phases=phases,
                        coverage=coverage,
                        graph_dump=gdump,
                        elapsed_ms=(time.monotonic() - started) * 1000.0,
                    )
                post_ch_errs = tap.collect_errors()
                if post_ch_errs:
                    return EngineResult(
                        case_id=case.case_id,
                        mode=tap.mode.name,
                        ok=False,
                        failure_kind='engine_error',
                        failure_detail='\n\n'.join(post_ch_errs[:4]),
                        phases=phases,
                        coverage=coverage,
                        engine_errors=post_ch_errs,
                        graph_dump=gdump,
                        elapsed_ms=(time.monotonic() - started) * 1000.0,
                    )

            return EngineResult(
                case_id=case.case_id,
                mode=tap.mode.name,
                ok=True,
                phases=phases,
                coverage=coverage,
                graph_dump=gdump,
                elapsed_ms=(time.monotonic() - started) * 1000.0,
            )

    except Exception as e:  # noqa: BLE001
        return EngineResult(
            case_id=case.case_id,
            mode=tap.mode.name,
            ok=False,
            failure_kind='harness_error',
            failure_detail=f'{type(e).__name__}: {e}',
            elapsed_ms=(time.monotonic() - started) * 1000.0,
        )
    finally:
        tap.set_thread_disabled(False)
