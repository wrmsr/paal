# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
The interpreter's own specialization as a hint (paal.hir.profiling.hints, docs/84): what its forms say of a
function's operands is read off the bytecode; a first tier made from it is typed from the start, still records,
and is right where the hint is wrong; and nothing needs a hint to be there.
"""
import typing as ta

from ... import get_compiled_metadata
from ...bytecode.decoding import decode
from ...engines import INLINE_COMPILE_WORKER
from ...engines import CompileJob
from ...engines import get_engine
from ...runtime import _RUNTIME
from ...testing import wait_jit_idle
from ..ir.printing import format_graph
from ..profiling.hints import InterpreterHints
from ..profiling.hints import take
from ..profiling.kinds.operand_types import OperandTypes
from ..profiling.kinds.operand_types import Seen
from ..profiling.kinds.receivers import Receivers
from ..profiling.profile import EmptyProfile
from ..profiling.reading import RecordedProfile
from ..runtime import engine as engine_module
from ..runtime.compiling import Inputs
from ..runtime.compiling import build_graph
from ..runtime.storms import Plan
from ..runtime.tiers import FIRST
from ..testing import hir_session


##


def _fresh(src: str, name: str) -> ta.Callable[..., ta.Any]:
    ns: dict = {}
    exec(compile(src, f'<hir-hints-{name}>', 'exec'), ns)  # noqa: S102
    return ns[name]


def _offsets(fn, opname: str) -> list[int]:
    return [i.offset for i in decode(fn.__code__).instrs if i.opinfo.name == opname]


_WORK = (
    'def work(xs, k, d):\n'
    '    t = 0\n'
    '    for x in xs:\n'
    '        if x < k and d:\n'
    '            t += x * k\n'
    '        t += xs[0]\n'
    '    return t + d["k"]\n'
)


def _warm(fn, *args, times: int = 60) -> None:
    for _ in range(times):
        fn(*args)


def test_what_the_interpreters_forms_say_is_read_off_the_bytecode() -> None:
    work = _fresh(_WORK, 'work')
    assert take(work.__code__) == {}  # (never run: nothing said, and that is an answer)
    _warm(work, [1, 2, 3], 5, {'k': 1})
    hints = InterpreterHints(take(work.__code__))
    compare, = _offsets(work, 'COMPARE_OP')
    assert hints.operand_types(compare) == (int, int)
    binary = {tuple(hints.operand_types(off) or ()) for off in _offsets(work, 'BINARY_OP')}
    assert (int, int) in binary and (list, int) in binary and (dict, None) in binary, binary
    get_iter, = _offsets(work, 'GET_ITER')
    assert hints.operand_types(get_iter) == (list,)  # (said by the loop's step, of what the loop was made over)
    assert hints.read(OperandTypes, compare) == (Seen(1, int), Seen(1, int))
    # what a form does not say is not made up: nothing of receivers, nothing at an instruction with no form
    assert hints.read(Receivers, compare) is None
    assert hints.operand_types(_offsets(work, 'RETURN_VALUE')[0]) is None


def test_a_form_that_changed_its_mind_is_the_form_it_is_now() -> None:
    work = _fresh(_WORK, 'work')
    _warm(work, [1.5, 2.5], 5.5, {'k': 1.0})
    compare, = _offsets(work, 'COMPARE_OP')
    assert InterpreterHints(take(work.__code__)).operand_types(compare) == (float, float)


def test_a_first_tier_made_from_hints_is_typed_and_one_made_from_none_is_not() -> None:
    work = _fresh(_WORK, 'work')
    _warm(work, [1, 2, 3], 5, {'k': 1})
    with hir_session(threshold=10**9):
        plain = format_graph(build_graph(work.__code__, Inputs(tier=FIRST, profile=EmptyProfile())))
        hinted = format_graph(build_graph(
            work.__code__, Inputs(tier=FIRST, profile=InterpreterHints(take(work.__code__)))))
    assert 'IntBinary' not in plain and 'IntCompare' not in plain, plain
    assert 'IntBinary' in hinted and 'IntCompare' in hinted, hinted


def test_a_hint_is_taken_until_it_is_wrong_and_no_tier_is_made_from_what_it_left_unrecorded() -> None:
    work = _fresh(_WORK, 'work')
    ints = ([1, 2, 3], 5, {'k': 1})
    want_ints = work(*ints)
    floats = ([1.5, 2.5], 5.5, {'k': 1.0})
    want_floats = work(*floats)
    _warm(work, *ints)  # (the interpreter sees ints)
    compare, = _offsets(work, 'COMPARE_OP')
    mul = _offsets(work, 'BINARY_OP')[0]  # `x * k`, after the guard at `compare`
    with hir_session(threshold=10**9):
        engine = get_engine('hir')
        # the function's first compile
        engine.compile_one(_RUNTIME, INLINE_COMPILE_WORKER, CompileJob(work.__code__, None))
        md = get_compiled_metadata(work)
        assert md is not None and md['kind'] == 'hir_first' and md['typed'] > 0, md
        assert md['hints'][compare] == (int, int)
        assert md['hints'][mul] == (int, int)
        store = md['profile']
        # the hint holds: typed code, the same answer; and wrong: a guard leaves, the interpreter's answer
        assert [work(*ints) for _ in range(5)] == [want_ints] * 5
        assert [work(*floats) for _ in range(5)] == [want_floats] * 5
        # (`compare`'s own probe runs before its guard leaves, but what the floats' executions did after leaving
        # at `compare` was not recorded: downstream sites like `x * k` still say ints)
        assert RecordedProfile(store).read(OperandTypes, compare) == (
            Seen(2, number=True), Seen(2, number=True))
        assert RecordedProfile(store).read(OperandTypes, mul) == (Seen(1, int), Seen(1, int))

        # asked about again - its count has run out - it is not made in the next tier from that: the first tier
        # again, from nothing
        engine.compile_one(_RUNTIME, INLINE_COMPILE_WORKER, CompileJob(work.__code__, None))
        again = get_compiled_metadata(work)
        assert again is not None and again['kind'] == 'hir_first' and again['hints'] is None, again
        assert again['profile'] is store and not again['settled']
        assert [work(*floats) for _ in range(5)] == [want_floats] * 5
        assert [work(*ints) for _ in range(2)] == [want_ints] * 2
        assert RecordedProfile(store).read(OperandTypes, mul) == (
            Seen(2, number=True), Seen(2, number=True))

        # ... and then the next tier, from all of it
        engine.compile_one(_RUNTIME, INLINE_COMPILE_WORKER, CompileJob(work.__code__, None))
        last = get_compiled_metadata(work)
        assert last is not None and last['kind'] == 'hir', last
        assert [work(*floats) for _ in range(5)] == [want_floats] * 5
        assert [work(*ints) for _ in range(5)] == [want_ints] * 5
        assert wait_jit_idle()


def test_a_hint_that_held_goes_on_to_the_next_tier() -> None:
    work = _fresh(_WORK, 'work')
    ints = ([1, 2, 3], 5, {'k': 1})
    want = work(*ints)
    _warm(work, *ints)
    with hir_session(threshold=10**9):
        engine = get_engine('hir')
        engine.compile_one(_RUNTIME, INLINE_COMPILE_WORKER, CompileJob(work.__code__, None))
        md = get_compiled_metadata(work)
        assert md is not None and md['kind'] == 'hir_first' and md['hints'], md
        assert [work(*ints) for _ in range(10)] == [want] * 10
        engine.compile_one(_RUNTIME, INLINE_COMPILE_WORKER, CompileJob(work.__code__, None))
        md = get_compiled_metadata(work)
        assert md is not None and md['kind'] == 'hir', md
        assert [work(*ints) for _ in range(10)] == [want] * 10


def test_a_function_sent_back_to_the_first_tier_for_good_takes_no_hint() -> None:
    work = _fresh(_WORK, 'work')
    _warm(work, [1, 2, 3], 5, {'k': 1})
    with hir_session(threshold=10**9):
        engine = get_engine('hir')
        engine._compile(  # type: ignore[attr-defined]  # noqa: SLF001
            _RUNTIME,
            INLINE_COMPILE_WORKER,
            CompileJob(work.__code__, None),
            None,
            Plan(FIRST, settled=True, observed=True),
        )
        md = get_compiled_metadata(work)
        assert md is not None and md['kind'] == 'hir_first' and md['settled'] and md['hints'] is None, md
        assert work([1, 2, 3], 5, {'k': 1}) == 1 * 5 + 2 * 5 + 3 * 5 + 3 * 1 + 1
        assert work([1.5], 2.5, {'k': 0.5}) == 1.5 * 2.5 + 1.5 + 0.5


def test_a_hinted_compile_that_cannot_be_made_is_made_from_nothing(monkeypatch) -> None:
    # (a guess must not cost a function its tier: typed code can ask of the back end what plain code does not)
    work = _fresh(_WORK, 'work')
    ints = ([1, 2, 3], 5, {'k': 1})
    want = work(*ints)
    _warm(work, *ints)
    real = engine_module.compile_code

    def failing(code, made, **kwargs):
        if code is work.__code__ and isinstance(made.profile, InterpreterHints) and made.profile.snapshot:
            raise RuntimeError('the hinted compile fails')
        return real(code, made, **kwargs)

    monkeypatch.setattr(engine_module, 'compile_code', failing)
    with hir_session(threshold=10**9):
        engine = get_engine('hir')
        failed = engine.hints.get('failed', 0)  # type: ignore[attr-defined]
        engine.compile_one(_RUNTIME, INLINE_COMPILE_WORKER, CompileJob(work.__code__, None))
        md = get_compiled_metadata(work)
        assert md is not None and md['kind'] == 'hir_first' and md['hints'] is None, md
        assert engine.hints.get('failed', 0) == failed + 1  # type: ignore[attr-defined]
        assert [work(*ints) for _ in range(5)] == [want] * 5
