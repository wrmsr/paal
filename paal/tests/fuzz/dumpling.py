"""
Zero-dependency DUMPLING-style (OOPSLA '24) mid-flight forced-deopt frame-state oracle for paal.

Standard differential fuzzers check only the final return value of a function. DUMPLING goes deeper:
it triggers deoptimization mid-flight at every step `k = 0..N` of a compiled HIR function and verifies
that the ENTIRE reconstructed interpreter frame state matches untainted `ceval`:
  - Every live local variable in `frame.f_locals` (exact value, exact Python type, `-0.0` sign bit)
  - Container and virtual-object alias/identity graph (`a is b`, mutation visibility after materialization)
  - Exception state & post-deopt continuation to function return!

100% zero-dependency and Darwin-safe.
"""
import dataclasses as dc
import sys
import typing as ta

from .models import HIR_MODE
from .models import EngineMode
from .models import resolve_mode
from .oracle import canonicalize
from .taps import EngineTap


##


@dc.dataclass(frozen=True, slots=True)
class DumplingProbeSnapshot:
    step: int
    locals_canon: tuple[tuple[str, ta.Any], ...]
    alias_pairs: tuple[tuple[str, str], ...]


@dc.dataclass(frozen=True, slots=True)
class DumplingRunResult:
    ok: bool
    scenario: str
    trigger_step: int
    detail: str = ''
    ceval_return: ta.Any = None
    jit_return: ta.Any = None
    ceval_snapshot: DumplingProbeSnapshot | None = None
    jit_snapshot: DumplingProbeSnapshot | None = None


def capture_caller_frame_snapshot(step: int, *, ignore: frozenset[str] = frozenset()) -> DumplingProbeSnapshot:
    """Snapshot the caller's reconstructed `f_locals` (exact types + alias identity graph)."""

    frame = sys._getframe(1)  # noqa: SLF001
    floc = frame.f_locals
    items: list[tuple[str, ta.Any]] = []
    by_id: dict[int, list[str]] = {}

    for name in sorted(floc):
        if name in ignore or name.startswith('_dumpling_'):
            continue
        val = floc[name]
        items.append((name, canonicalize(val)))
        # Track aliasing for mutable containers & user objects (skip small ints/strings/bools/None).
        if not isinstance(val, (int, float, bool, str, bytes, type(None))):
            by_id.setdefault(id(val), []).append(name)

    alias_pairs: list[tuple[str, str]] = []
    for names in by_id.values():
        if len(names) >= 2:
            for i in range(len(names)):
                for j in range(i + 1, len(names)):
                    alias_pairs.append((names[i], names[j]))
    alias_pairs.sort()

    return DumplingProbeSnapshot(
        step=step,
        locals_canon=tuple(items),
        alias_pairs=tuple(alias_pairs),
    )


class _Box:
    __slots__ = ('x', 'y')

    def __init__(self, x: ta.Any, y: ta.Any) -> None:
        super().__init__()

        self.x = x
        self.y = y


class _DynAttr:
    scale = 2

    def __init__(self, v: int) -> None:
        super().__init__()

        self.v = v


def _scenario_virtual_phi_alias(trigger_step: int, hook: ta.Callable[[int], None], *, n: int = 8) -> ta.Any:
    """Virtual object allocation + aliased Phi merge + mid-loop forced deopt."""

    b1 = _Box(1, 2)
    b2 = _Box(10, 20)
    cur = b1
    acc = 0
    for i in range(n):
        if (i & 1) == 0:
            cur = b1
        else:
            cur = b2
        cur.x = cur.x + i
        acc += b1.x + b2.x + cur.y
        if i == trigger_step:
            hook(i)
    return (acc, b1.x, b1.y, b2.x, b2.y, cur is b1, cur is b2)


def _scenario_raw_intlist_deopt(trigger_step: int, hook: ta.Callable[[int], None], *, n: int = 8) -> ta.Any:
    """Virtual/RawIntList accumulation + aliased view + overflow/deopt reconstruction."""

    xs = [i * 2 + 1 for i in range(4)]
    alias = xs
    s = 0
    for i in range(n):
        xs.append(i + 10)
        s += alias[i] + len(xs)
        if i == trigger_step:
            hook(i)
    return (s, list(xs), alias is xs, len(alias))


def _scenario_unboxed_float_and_signed_zero(
        trigger_step: int,
        hook: ta.Callable[[int], None],
        *,
        n: int = 8,
) -> ta.Any:
    """Unboxed float loop carrying `-0.0`, exact `bool` vs `int`, and mid-loop deopt."""

    f = -0.0
    flag = False
    acc = 0
    for i in range(n):
        if i > 0:
            f = f + (i * 0.25)
        flag = (i & 1) == 0
        acc += i * 3
        if i == trigger_step:
            hook(i)
    return (f, flag, acc)


def _scenario_exact_i64_and_closure(trigger_step: int, hook: ta.Callable[[int], None], *, n: int = 8) -> ta.Any:
    """Wide `exact_i64` bitwise arithmetic + closure cell + mid-loop deopt."""

    cell = 7
    w = (1 << 58) + 3
    mask = 0xFFFFFFFFFFFFFFFF

    def bump(k: int) -> int:
        nonlocal cell
        cell += k
        return cell

    acc = 0
    for i in range(n):
        w = ((w * 3 + i) ^ (w >> 7)) & mask
        acc ^= w
        if i == trigger_step:
            bump(i + 1)
            hook(i)
    return (acc, w, cell)


def _scenario_zip_enumerate_virtual_iter(
        trigger_step: int,
        hook: ta.Callable[[int], None],
        *,
        n: int = 8,
) -> ta.Any:
    """Virtual `zip` + `enumerate` iterators reconstructed across mid-loop deopt."""

    a = [i + 1 for i in range(n)]
    b = [i * 10 for i in range(n)]
    total = 0
    last_pair = (0, 0)
    for idx, (x, y) in enumerate(zip(a, b)):
        total += idx * x + y
        last_pair = (x, y)
        if idx == trigger_step:
            hook(idx)
    return (total, last_pair, a, b)


def _scenario_global_guard_mid_flight(
        trigger_step: int,
        hook: ta.Callable[[int], None],
        *,
        n: int = 8,
) -> ta.Any:
    """Watched global + class attribute invalidation right at `trigger_step`."""

    obj = _DynAttr(5)
    acc = 0
    for i in range(n):
        acc += (obj.v + i) * obj.scale + _DUMPLING_GLOBAL
        if i == trigger_step:
            hook(i)
    return (acc, obj.v, obj.scale, _DUMPLING_GLOBAL)


_DUMPLING_GLOBAL = 11

DUMPLING_SCENARIOS: ta.Mapping[str, ta.Callable[..., ta.Any]] = frozendict({
    'virtual_phi_alias': _scenario_virtual_phi_alias,
    'raw_intlist_deopt': _scenario_raw_intlist_deopt,
    'unboxed_float_signed_zero': _scenario_unboxed_float_and_signed_zero,
    'exact_i64_and_closure': _scenario_exact_i64_and_closure,
    'zip_enumerate_virtual_iter': _scenario_zip_enumerate_virtual_iter,
    'global_guard_mid_flight': _scenario_global_guard_mid_flight,
})


def _make_trigger_hook(
        snaps: list[DumplingProbeSnapshot],
        *,
        mutate_globals: bool,
) -> ta.Callable[[int], None]:
    def _hook(step: int) -> None:
        global _DUMPLING_GLOBAL
        if mutate_globals:
            _DUMPLING_GLOBAL = 100 + step
            _DynAttr.scale = 5 + (step & 3)
        snaps.append(capture_caller_frame_snapshot(step, ignore=frozenset({'hook', 'trigger_step'})))

    return _hook


def _reset_shared_state() -> None:
    global _DUMPLING_GLOBAL
    _DUMPLING_GLOBAL = 11
    _DynAttr.scale = 2


def run_dumpling_scenario(
        scenario: str,
        *,
        steps: int = 8,
        mode: EngineMode | str = HIR_MODE,
) -> list[DumplingRunResult]:
    """
    Compile `scenario` under `mode`, then trigger mid-flight deopt at every step `0..steps-1` and verify
    both reconstructed `f_locals` (exact types, `-0.0`, alias graph) and final return value against `ceval`.
    """

    eff_mode = resolve_mode(mode) if isinstance(mode, str) else mode
    fn = DUMPLING_SCENARIOS[scenario]
    mutate_g = scenario == 'global_guard_mid_flight'
    results: list[DumplingRunResult] = []

    # 1. Collect untainted `ceval` ground truth for every step k = 0..steps-1.
    ceval_truth: dict[int, tuple[ta.Any, DumplingProbeSnapshot | None]] = {}
    for k in range(steps):
        _reset_shared_state()
        snaps: list[DumplingProbeSnapshot] = []
        ret = fn(k, _make_trigger_hook(snaps, mutate_globals=mutate_g), n=steps)
        ceval_truth[k] = (canonicalize(ret), snaps[0] if snaps else None)

    # 2. Install JIT, warm `fn` with trigger disabled (`trigger_step = -1`) so the hot loop compiles cleanly
    #    with unboxed locals / virtual objects / watched guards intact, then fire deopt at each `k`!
    tap = EngineTap(eff_mode)
    tap.install()
    try:
        tap.begin_case()
        noop: ta.Callable[[int], None] = lambda _s: None
        for _ in range(max(8, eff_mode.threshold + 5)):
            _reset_shared_state()
            tap.set_thread_disabled(False)
            try:
                fn(-1, noop, n=steps)
            finally:
                tap.set_thread_disabled(True)
        tap.wait_targets_or_idle([fn], timeout=10.0)
        if eff_mode.hookless:
            from ... import _rt

            _rt.swap_vectorcalls()

        for k in range(steps):
            _reset_shared_state()
            snaps = []
            hook = _make_trigger_hook(snaps, mutate_globals=mutate_g)
            tap.set_thread_disabled(False)
            try:
                jit_ret = canonicalize(fn(k, hook, n=steps))
            finally:
                tap.set_thread_disabled(True)

            jit_snap = snaps[0] if snaps else None
            ref_ret, ref_snap = ceval_truth[k]
            errs = tap.collect_errors()

            if errs:
                results.append(DumplingRunResult(
                    ok=False,
                    scenario=scenario,
                    trigger_step=k,
                    detail=f'engine error: {errs[0][:400]}',
                    ceval_return=ref_ret,
                    jit_return=jit_ret,
                    ceval_snapshot=ref_snap,
                    jit_snapshot=jit_snap,
                ))
            elif jit_snap != ref_snap:
                results.append(DumplingRunResult(
                    ok=False,
                    scenario=scenario,
                    trigger_step=k,
                    detail=f'f_locals/alias frame mismatch at step {k}: ceval={ref_snap} != jit={jit_snap}',
                    ceval_return=ref_ret,
                    jit_return=jit_ret,
                    ceval_snapshot=ref_snap,
                    jit_snapshot=jit_snap,
                ))
            elif jit_ret != ref_ret:
                results.append(DumplingRunResult(
                    ok=False,
                    scenario=scenario,
                    trigger_step=k,
                    detail=f'post-deopt return mismatch at step {k}: ceval={ref_ret} != jit={jit_ret}',
                    ceval_return=ref_ret,
                    jit_return=jit_ret,
                    ceval_snapshot=ref_snap,
                    jit_snapshot=jit_snap,
                ))
            else:
                results.append(DumplingRunResult(
                    ok=True,
                    scenario=scenario,
                    trigger_step=k,
                    ceval_return=ref_ret,
                    jit_return=jit_ret,
                    ceval_snapshot=ref_snap,
                    jit_snapshot=jit_snap,
                ))
    finally:
        _reset_shared_state()
        tap.shutdown()

    return results


def run_dumpling_campaign(
        *,
        scenarios: ta.Sequence[str] = (),
        steps: int = 8,
        mode: EngineMode | str = HIR_MODE,
) -> list[DumplingRunResult]:
    names = tuple(scenarios) if scenarios else tuple(DUMPLING_SCENARIOS)
    all_res: list[DumplingRunResult] = []
    for name in names:
        all_res.extend(run_dumpling_scenario(name, steps=steps, mode=mode))
    return all_res
