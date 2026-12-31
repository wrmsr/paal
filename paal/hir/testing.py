# ruff: noqa: S101
"""
Helpers for this engine's tests: hold a function to what the interpreter does with it - compiled, and then again with
each instruction that can leave to the interpreter made to (docs/74).
"""
import contextlib
import gc
import sys
import typing as ta

from .. import _rt
from .. import get_compile_failure
from .. import get_compiled_metadata
from ..engines import get_engine
from ..runtime import _RUNTIME
from ..runtime import flush_runtime_swaps
from ..runtime import shutdown_runtime
from ..testing import jit_session
from ..testing import wait_jit_idle
from ..utils import dataclasses as dc
from .ir.printing import format_graph
from .lifting.capabilities.inliningstate import InliningConfig
from .lowering.inputs import LowerHooks
from .profiling.hints import InterpreterHints
from .profiling.hints import take as take_hints
from .profiling.probes import Probe
from .profiling.profile import EmptyProfile
from .profiling.reading import RecordedProfile
from .profiling.recording import Recording
from .profiling.store import ProfileStore
from .runtime.compiling import KIND
from .runtime.compiling import Forcing
from .runtime.compiling import Inputs
from .runtime.compiling import build_graph
from .runtime.compiling import compile_code
from .runtime.compiling import made_from
from .runtime.packaging import CompileReport
from .runtime.profitconfig import DEFAULT_PROFITABILITY_CONFIG
from .runtime.profitconfig import DISABLED_PROFITABILITY_CONFIG
from .runtime.profitconfig import ProfitabilityConfig
from .runtime.tiers import BY_KIND
from .runtime.tiers import FIRST


##


Args: ta.TypeAlias = ta.Sequence[ta.Any] | ta.Callable[[], ta.Sequence[ta.Any]]


class Outcome(ta.NamedTuple):
    value: ta.Any
    raised: str | None  # the exception's type and text, when it raised


def _args(args: Args) -> ta.Sequence[ta.Any]:
    return args() if callable(args) else args


def outcome(fn: ta.Callable[..., ta.Any], args: Args) -> Outcome:
    try:
        return Outcome(fn(*_args(args)), None)
    except Exception as e:  # noqa: BLE001
        return Outcome(None, f'{type(e).__name__}: {e}')


def _alike(a: ta.Any, b: ta.Any) -> bool:
    return type(a) is type(b) and (a == b or repr(a) == repr(b))


def same(got: ta.Sequence[Outcome], want: ta.Sequence[Outcome]) -> bool:
    return len(got) == len(want) and all(g.raised == w.raised and _alike(g.value, w.value) for g, w in zip(got, want))


@contextlib.contextmanager
def hir_session(
        *,
        threshold: int = 2,
        on_compile: ta.Callable[[ta.Any, CompileReport], None] | None = None,
        lower_hooks: LowerHooks | None = None,
        inlining_config: InliningConfig | None = None,
        profitability: ProfitabilityConfig | bool | None = False,
        fresh: bool = False,
        **kwargs: ta.Any,
) -> ta.Iterator[None]:
    if fresh and not _rt.is_installed():
        # Force a fresh `_rt` generation (`reuse_from = gen`) and drop prior-session metadata so shared module-level
        # methods already compiled by earlier tests on the same pytest worker recompile cleanly under `on_compile`.
        from .. import api as _paal_api  # noqa: PLC0415

        _RUNTIME._compiled_metadata.clear()  # noqa: SLF001
        _RUNTIME._failures.clear()  # noqa: SLF001
        _paal_api.force_fresh_next_session()

    eng = get_engine(KIND)
    prev = getattr(eng, 'on_compile', None)
    prev_hooks = getattr(eng, 'lower_hooks', None)
    prev_inlining = getattr(eng, 'inlining_config', None)
    prev_profit = getattr(eng, 'profitability_config', None)
    if on_compile is not None:
        setattr(eng, 'on_compile', on_compile)
    if lower_hooks is not None:
        setattr(eng, 'lower_hooks', lower_hooks)
    if inlining_config is not None:
        setattr(eng, 'inlining_config', inlining_config)
    if profitability is False:
        setattr(eng, 'profitability_config', DISABLED_PROFITABILITY_CONFIG)
    elif profitability is True:
        setattr(eng, 'profitability_config', DEFAULT_PROFITABILITY_CONFIG)
    elif isinstance(profitability, ProfitabilityConfig):
        setattr(eng, 'profitability_config', profitability)
    try:
        with jit_session(threshold=threshold, engine=KIND, profitability=None, **kwargs):
            yield
    finally:
        if on_compile is not None:
            setattr(eng, 'on_compile', prev)
        if lower_hooks is not None:
            setattr(eng, 'lower_hooks', prev_hooks)
        if inlining_config is not None:
            setattr(eng, 'inlining_config', prev_inlining)
        if profitability is not None and prev_profit is not None:
            setattr(eng, 'profitability_config', prev_profit)


def drive(
        fn: ta.Callable[..., ta.Any],
        argsets: ta.Sequence[Args],
        *,
        rounds: int = 400,
        until: ta.Any = None,
) -> ta.Mapping[str, ta.Any]:
    """
    Call `fn` over `argsets` (in an hir session) until the code this engine makes from its profile - for it, or
    for `until`, a function it runs - is attached; that code's metadata.
    """

    target = until if until is not None else fn
    md: ta.Mapping[str, ta.Any] | None = None
    for _ in range(rounds):
        for args in argsets:
            with contextlib.suppress(Exception):
                fn(*_args(args))
        md = get_compiled_metadata(target)
        if md is not None and md.get('kind') == KIND:
            # Flush pending hookless vectorcall swaps so immediate post-drive calls enter native code.
            flush_runtime_swaps()
            return md
        if get_compile_failure(target) is not None:
            break  # (refused: it stays where it is)
        wait_jit_idle(timeout=5.0)
    raise AssertionError(
        f'{getattr(fn, "__name__", fn)} was not compiled from its profile by the {KIND} engine: {md} '
        f'{get_compile_failure(target)}')


def record(
        fn: ta.Callable[..., ta.Any],
        argsets: ta.Sequence[Args],
        *,
        probes: ta.Sequence[Probe] | None = None,
        calls: int = 3,
) -> RecordedProfile:
    """
    Run `fn` over `argsets` (in an hir session) as first-tier code that records - `probes`, or every kind there
    is - into a store of its own: what was recorded, read back. The code is attached for the calls made here and
    asks for no other tier; the runtime knows it, so that a call site elsewhere that recorded `fn` resolves.
    """

    store = ProfileStore()
    made = Inputs(tier=FIRST, recording=Recording(tuple(probes) if probes is not None else FIRST.probes(), store))
    code = fn.__code__  # noqa
    _rt.set_thread_disabled(True)
    try:
        compiled = compile_code(code, made, metadata={'profile': store, 'settled': True})
    finally:
        _rt.set_thread_disabled(False)
    _RUNTIME.engine_compiled(code, compiled.metadata)
    _rt.attach_code(code, compiled.mem, 0, compiled.metadata, 0, False)
    for _ in range(calls):
        for args in argsets:
            with contextlib.suppress(Exception):
                fn(*_args(args))
    return RecordedProfile(store, resolve_code=_RUNTIME.resolve_code)


# Calls of each argument set over which reference counts are held to the interpreter's (0: they are not). A test
# run's `--hir-refs N` sets it: one call's outcome does not show a reference given up twice, or never, on a path -
# the object is usually still there - and that is exactly what a path taken once in a thousand runs can get wrong
# (docs/74, "One crash").
REFS_CALLS = 0


def ref_drift(fn: ta.Callable[..., ta.Any], args: Args, calls: int) -> list[int]:
    """How far each argument's reference count moves over `calls` calls of `fn` with the same arguments."""

    made = list(_args(args))

    def counts() -> list[int]:
        gc.collect()  # (an exception's traceback holds the frames that held the arguments)
        return [sys.getrefcount(o) for o in made]

    outcome(fn, made)  # (what a first call caches is not drift)
    before = counts()
    for _ in range(calls):
        outcome(fn, made)
    return [a - b for a, b in zip(counts(), before)]


def _hold_refs(
        fn: ta.Callable[..., ta.Any],
        argsets: ta.Sequence[Args],
        want: ta.Sequence[ta.Sequence[int]] | None,
        how: str,
) -> None:
    if want is None:
        return
    slack = max(2, REFS_CALLS // 2)  # (caches take and drop a reference or two; a path that leaks moves it by `calls`)
    for args, interpreted in zip(argsets, want):
        compiles = _RUNTIME.compiles
        got = ref_drift(fn, args, REFS_CALLS)
        landed = 0
        if not all(abs(g - w) < slack for g, w in zip(got, interpreted)):
            # A compile that landed among those calls (a loaded machine, an emulated one) is not drift: the new
            # code keeps what it was specialized on - an argument that is the call's one callee, three or five
            # times over - and takes it once, where a path that leaks takes it at every call. docs/81 section 13:
            # with a test's workers starved onto one CPU every nonzero drift was in a window with a compile in it,
            # and none without. Measured again, once, with the compiler idle; with no compile in between there
            # is nothing to measure again.
            wait_jit_idle()
            landed = _RUNTIME.compiles - compiles
            if landed:
                got = ref_drift(fn, args, REFS_CALLS)
        assert all(abs(g - w) < slack for g, w in zip(got, interpreted)), (
            f'{fn.__name__}: reference counts over {REFS_CALLS} calls, {how}: {got}; the interpreter: {interpreted}'
            + (f' ({landed} compiles landed in a first measurement; this is the second)' if landed else ''))


def graph_of(fn: ta.Callable[..., ta.Any]) -> str:
    """
    The graph `fn`'s attached code was made from, printed. Built with the JIT off on this thread: in a session with
    a low threshold the lifter's own functions would otherwise get hot, and the compile thread would spend the test
    compiling the compiler.
    """

    md = get_compiled_metadata(fn)
    assert md is not None and md.get('kind') in BY_KIND, md
    _rt.set_thread_disabled(True)
    try:
        eng = get_engine(KIND)
        made = made_from(
            md,
            dicts=(fn.__globals__, fn.__builtins__),  # type: ignore[attr-defined,unused-ignore]
            resolve_code=_RUNTIME.resolve_code,
            unboxed_shapes=getattr(eng, 'unboxed_shapes', None),
        )
        inlining_cfg = getattr(eng, 'inlining_config', None)
        if inlining_cfg is not None:
            made = dc.replace(made, inlining_config=inlining_cfg)
        strict_heap = getattr(eng, 'memory_model', 'strict') == 'strict'
        g = build_graph(fn.__code__, made, strict_heap=strict_heap)  # noqa
        try:
            return format_graph(g)
        finally:
            g.dispose()
    finally:
        _rt.set_thread_disabled(False)


def check(
        fn: ta.Callable[..., ta.Any],
        typical: ta.Sequence[Args],
        others: ta.Sequence[Args] = (),
        *,
        leaves: bool = True,
        repeat: int = 3,
        hookless: bool = False,
        memory_model: ta.Literal['strict', 'relaxed'] | None = None,
        subject: ta.Callable[..., ta.Any] | None = None,
        inlining_config: InliningConfig | None = None,
) -> ta.Mapping[str, ta.Any]:
    """
    `fn` does what the interpreter does. `typical`: the arguments it is profiled and compiled with; `others`: more to
    hold it to - the ones that make its guards fail. Then, `leaves`: once for each of its instructions that can leave
    to the interpreter, the function compiled so that that one always does, and held to the same; and once for each
    with a path of its own for what may run Python, compiled so that it always takes that path. Returns the metadata
    of the ordinary compile.

    Arguments may be callables that make them: for a function that changes what it is given. `hookless`: in a
    session with no eval-frame hook (paal.hookless). `subject`: the function whose compile this is about, where
    that is not `fn` but something `fn` runs - a generator, a coroutine: `fn` is what is called and compared.
    """

    target = subject if subject is not None else fn
    argsets = [*typical, *others]
    want = [outcome(fn, a) for a in argsets]
    want_refs = [ref_drift(fn, a, REFS_CALLS) for a in argsets] if REFS_CALLS else None
    with hir_session(hookless=hookless, memory_model=memory_model, inlining_config=inlining_config):
        md = drive(fn, typical, until=target)
        for _ in range(repeat):
            got = [outcome(fn, a) for a in argsets]
            assert same(got, want), f'{fn.__name__}: compiled\n  got  {got}\n  want {want}'
        assert wait_jit_idle()
        md = get_compiled_metadata(target) or md
        shutdown_runtime()  # (nothing recompiles the function behind _hold_refs or forced leaves)
        _hold_refs(fn, argsets, want_refs, 'compiled')
        if leaves and md.get('kind') == KIND:
            code = target.__code__  # noqa
            dicts = (target.__globals__, target.__builtins__)  # type: ignore[attr-defined,unused-ignore]
            # What the session's compile was made from, read once: one picture for every compile below (a callee's
            # first tier goes on recording whenever it runs - which a forced way out makes it do).
            # (counted on a compile made now: the profile may have moved since the one the session attached - a
            # code object shared with another test's session)
            hir_eng = get_engine('hir')
            made = made_from(
                md,
                dicts=dicts,
                resolve_code=_RUNTIME.resolve_code,
                unboxed_shapes=getattr(hir_eng, 'unboxed_shapes', None),
            )
            if inlining_config is not None:
                made = dc.replace(made, inlining_config=inlining_config)
            kept = {'profile': md['profile'], 'callee_profiles': md.get('callee_profiles', {})}
            # (calls of known functions as the session made them: through direct entries or not - docs/80)
            direct = bool(getattr(hir_eng, 'direct_entries', False))
            strict_heap = getattr(hir_eng, 'memory_model', 'strict') == 'strict'

            def held(what: str, *, twice: bool = False) -> None:
                for _ in range(2 if twice else 1):
                    got = [outcome(fn, a) for a in argsets]
                    assert same(got, want), f'{fn.__name__}: {what}\n  got  {got}\n  want {want}'
                _hold_refs(fn, argsets, want_refs, what)

            plain = compile_code(
                code,
                made,
                metadata=kept,
                direct_entries=direct,
                strict_heap=strict_heap,
            ).metadata
            forcings = [Forcing(leave=site) for site in range(plain['leaves'])]
            forcings += [Forcing(side=site) for site in range(plain['sides'])]
            for force in forcings:
                forced = compile_code(
                    code,
                    made,
                    metadata=kept,
                    force=force,
                    direct_entries=direct,
                    strict_heap=strict_heap,
                )
                assert forced.metadata['leaves'] == plain['leaves'], (forced.metadata['leaves'], plain['leaves'])
                _rt.attach_code(code, forced.mem, 0, forced.metadata, 0, False)
                held(f'with {force}')
            # ... and compiled the other way a function is (the lifter's `observed`): asking nothing of the frame
            # after a call, reading it again
            observed = compile_code(
                code,
                dc.replace(made, observed=True),
                metadata=kept,
                direct_entries=direct,
                strict_heap=strict_heap,
            )
            _rt.attach_code(code, observed.mem, 0, observed.metadata, 0, False)
            held('observed', twice=True)
            # ... and as the first tier makes it: every instruction itself, everything recorded - into a store of
            # its own, which is not the one the compiles here are made from - and then again from what the
            # interpreter's own specialization says of the code by now (a hint the other arguments prove wrong)
            for hinted in (False, True):
                first = compile_code(
                    code,
                    Inputs(
                        tier=FIRST,
                        profile=InterpreterHints(take_hints(code)) if hinted else EmptyProfile(),
                        recording=Recording(FIRST.probes(), ProfileStore())),
                    metadata=kept,
                    strict_heap=strict_heap,
                )
                _rt.attach_code(code, first.mem, 0, first.metadata, 0, False)
                held('in the first tier' + (', hinted' if hinted else ''), twice=True)
            # What is left attached is an ordinary compile again, and the runtime's record of it says so - with the
            # leaves all of the above made counted as before it: a later session in this process, compiling a
            # function that shares the code object, is not to take them for the function's own.
            last = compile_code(
                code,
                made,
                metadata={
                    **kept,
                    'retiers': md.get('retiers', 0),
                    'deopts_at_compile': _rt.get_code_state(code)['deopts'],
                },
                direct_entries=direct,
                strict_heap=strict_heap,
            )
            _RUNTIME.engine_compiled(code, last.metadata)
            _rt.attach_code(code, last.mem, 0, last.metadata, 0, False)
    return md
