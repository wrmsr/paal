"""
The engine's life with a function (docs/66): compiled before the interpreter has specialized anything, it exits to
the interpreter where that would specialize, and is compiled again with what the interpreter then knew; it follows a
change of types the same way, keeping the fast paths it had; a site the specializer can do nothing with exits only as
its budget allows; and a function that has settled is neither looked at nor counted.
"""
import threading
import typing as ta

from ... import get_code_state
from ... import get_compiled_metadata
from ...engines import get_engine
from ...testing import native_backend
from ...testing import wait_jit_idle
from ..engine import MAX_RECOMPILES
from ..stubs import EXIT_BUDGET
from ..stubs import LOOK_AFTER
from ..testing import compiled
from ..testing import forms_compiled
from ..testing import rote_session


class P:
    def __init__(self, x: ta.Any, y: ta.Any) -> None:
        self.x = x
        self.y = y


class S:
    __slots__ = ('x', 'y')

    def __init__(self, x: ta.Any, y: ta.Any) -> None:
        self.x = x
        self.y = y


class G:
    def __getattr__(self, name: str) -> int:
        return 7


def _f() -> ta.Any:
    ns: dict = {'__builtins__': __builtins__}
    exec(compile('def f(o):\n    return o.x + o.y\n', '<rote-life>', 'exec'), ns)  # noqa: S102
    return ns['f']


def _md(fn: ta.Any) -> ta.Mapping[str, ta.Any]:
    md = get_compiled_metadata(fn)
    assert md is not None
    return md


def _settle(fn: ta.Any, arg: ta.Any, want: ta.Any, calls: int) -> None:
    for _ in range(calls):
        assert fn(arg) == want
    assert wait_jit_idle()


def _looks() -> int:
    return ta.cast(ta.Any, get_engine('rote')).looks


def _entries_counted(fn: ta.Any) -> int:
    return get_code_state(fn)['native_calls']


def test_compiled_cold_it_exits_once_and_is_compiled_again_with_the_forms() -> None:
    if not native_backend():
        return
    f = _f()
    with rote_session():
        md = compiled(f, (P(1, 2),))
        assert forms_compiled(md) == set(), md['sites']  # nothing was specialized yet: no fast path
        assert md['recompiles'] == 0
        _settle(f, P(1, 2), 3, LOOK_AFTER + 8)
        _settle(f, P(1, 2), 3, LOOK_AFTER + 8)
        md = _md(f)
        assert md['recompiles'] >= 1, md
        assert forms_compiled(md) == {'LOAD_ATTR_INSTANCE_VALUE', 'BINARY_OP_ADD_INT'}, md['sites']
        # the exits it took: the interpreter specialized every site in the calls it was handed - each the first this
        # copy of the bytecode asked for at its site, and so none of them out of a site's budget
        deopts = get_code_state(f)['deopts']
        assert 1 <= deopts <= 3, deopts
        assert set(md['cells'].exits_left().values()) == {EXIT_BUDGET}
        # ... and it settles: more calls, no more exits, no more compiles - and nobody looking, or counting entries
        recompiles, looks, counted = md['recompiles'], _looks(), _entries_counted(f)
        _settle(f, P(5, 6), 11, 5000)
        assert get_code_state(f)['deopts'] == deopts
        assert _md(f)['recompiles'] == recompiles
        assert _looks() == looks
        assert _entries_counted(f) == counted


def test_a_change_of_types_is_followed_and_what_it_had_is_kept() -> None:
    if not native_backend():
        return
    f = _f()
    for _ in range(40):
        f(P(1, 2))
    with rote_session():
        md = compiled(f, (P(1, 2),))
        assert 'LOAD_ATTR_INSTANCE_VALUE' in forms_compiled(md)
        # slots now: the guards miss, each miss runs the adaptive counter down as ceval's would, the exit hands the
        # instruction to ceval's specializer, and the look the exit asked for finds LOAD_ATTR_SLOT
        _settle(f, S(3, 4), 7, 400)
        _settle(f, S(3, 4), 7, 400)
        md = _md(f)
        assert {'LOAD_ATTR_SLOT', 'LOAD_ATTR_INSTANCE_VALUE'} <= forms_compiled(md), md['sites']
        assert f(P(1, 2)) == 3
        assert f(S('a', 'b')) == 'ab'
        # back and forth between the two, as often as it likes: each time the interpreter is asked to rewrite the
        # instruction it costs the site an exit, of which it has few - but never another compile
        recompiles = md['recompiles']
        for _ in range(6):
            _settle(f, P(1, 2), 3, 300)
            _settle(f, S(3, 4), 7, 300)
        assert _md(f)['recompiles'] == recompiles, _md(f)
        assert get_code_state(f)['deopts'] <= 2 * (1 + EXIT_BUDGET) + 2 * EXIT_BUDGET, get_code_state(f)['deopts']


def test_a_site_the_specializer_can_do_nothing_with_is_rationed_its_exits() -> None:
    if not native_backend():
        return
    f = _f()
    calls = 220_000
    with rote_session():
        compiled(f, (G(),))
        # Two attribute sites the specializer can do nothing with (a __getattr__). The interpreter comes back to such
        # an instruction every 4,096 executions; a site exits the first time this thread's copy of the bytecode asks,
        # then EXIT_BUDGET times, and then once in PATIENCE * 4,096 executions - more than these.
        for _ in range(4):
            _settle(f, G(), 14, calls // 4)
        deopts = get_code_state(f)['deopts']
        assert 2 <= deopts <= 2 * (1 + EXIT_BUDGET), deopts
        assert deopts < 2 * (calls // 4096), deopts  # (what the counters alone would have allowed)
        assert all(n == 0 for off, n in _md(f)['cells'].exits_left().items() if not _md(f)['sites'][off].forms)
        assert get_code_state(f)['state'] == 'READY'
        # nothing left to look for: its entries are not counted
        counted = _entries_counted(f)
        _settle(f, G(), 14, 1000)
        assert _entries_counted(f) == counted


def test_a_function_is_not_compiled_again_for_ever() -> None:
    if not native_backend():
        return
    f = _f()
    for _ in range(40):
        f(P(1, 2))
    with rote_session():
        md = compiled(f, (P(1, 2),))
        assert forms_compiled(md) == {'LOAD_ATTR_INSTANCE_VALUE', 'BINARY_OP_ADD_INT'}, md['sites']
        # as if it had been compiled again as often as a function may be: what the interpreter learns next - slots,
        # strings - is asked for and looked at as ever, and nothing comes of it but the right answers
        ta.cast('dict[str, ta.Any]', md)['recompiles'] = MAX_RECOMPILES
        looks = _looks()
        for _ in range(3):
            _settle(f, S('a', 'b'), 'ab', 300)
        md = _md(f)
        assert md['recompiles'] == MAX_RECOMPILES
        assert forms_compiled(md) == {'LOAD_ATTR_INSTANCE_VALUE', 'BINARY_OP_ADD_INT'}, md['sites']
        assert _looks() > looks
        assert f(P(1, 2)) == 3
        assert f(S(3, 4)) == 7


def test_forms_come_from_every_threads_copy_of_the_bytecode() -> None:
    if not native_backend():
        return
    # Each thread specializes its own copy of the bytecode: here only a worker thread has run the function, and the
    # main thread's copy - the code object's own - has seen nothing.
    f = _f()

    def work() -> None:
        for _ in range(60):
            assert f(P(1, 2)) == 3

    t = threading.Thread(target=work)
    t.start()
    t.join()
    with rote_session():
        results: list[ta.Any] = []

        def more() -> None:
            results.append(f(P(2, 3)))

        t = threading.Thread(target=more)
        t.start()
        t.join()
        assert results == [5]
        md = compiled(f, (P(1, 2),))
        assert 'LOAD_ATTR_INSTANCE_VALUE' in forms_compiled(md), md['sites']
        threads = [threading.Thread(target=work) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
