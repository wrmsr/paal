"""
Calls to builtins specialized from feedback (docs/50): CPython's CALL_ISINSTANCE and CALL_LEN. isinstance's exact-type
and plain-subclass answers come inline, everything else - tuples of types, ABCs and other metaclasses, the __class__
fallback, errors - from PyObject_IsInstance; len reads the builtin containers' size fields and asks PyObject_Size for
the rest. Each against the interpreter, with the callable rebound (a guard miss), and in the monitoring and refcount
corners the call path has.
"""
import collections.abc
import sys

import pytest

from ..runtime import _RUNTIME
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


##


_SRC = """
class A:
    pass

class B(A):
    pass

class Liar:
    @property
    def __class__(self):
        return B

class Meta(type):
    def __instancecheck__(cls, inst):
        return getattr(inst, 'tag', None) == 'yes'

class Checked(metaclass=Meta):
    pass

class Tagged:
    tag = 'yes'

class Lengthy:
    def __init__(self, n):
        self.n = n
    def __len__(self):
        return self.n

class Lenless:
    pass

def is_a(x, cls):
    return isinstance(x, cls)

def count_as(xs, cls):
    n = 0
    for x in xs:
        if isinstance(x, cls):
            n += 1
    return n

def size(x):
    return len(x)

def total_len(xs):
    n = 0
    for x in xs:
        n += len(x)
    return n
"""


def _make() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<builtin_calls>', 'exec'), ns)  # noqa: S102
    return ns


def _outcome(fn, *args):  # noqa: ANN001, ANN002, ANN202
    try:
        return 'ok', fn(*args)
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, str(e)


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_isinstance_matches_the_interpreter() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1):
        drive_to_optimized(ns['is_a'], ns['B'](), ns['A'])

        def cases(mod: dict) -> list:
            return [
                (mod['A'](), mod['A']), (mod['B'](), mod['A']), (mod['A'](), mod['B']), (1, int), (True, int),
                (1, float), ('s', str), (1, (str, int)), ((), (str, int)), (mod['Liar'](), mod['B']),
                (mod['Liar'](), mod['A']), (mod['Tagged'](), mod['Checked']), (mod['A'](), mod['Checked']),
                ([], collections.abc.Sized), (1, collections.abc.Sized), (1, 'not a class'), (1, (int, 'x')),
                (None, type(None)), (mod['A'], type), (mod['A'], object),
            ]

        for mine, theirs in zip(cases(ns), cases(ref)):
            assert _outcome(ns['is_a'], *mine) == _outcome(ref['is_a'], *theirs), theirs


def test_isinstance_in_a_loop() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1):
        xs = [ns['A'](), ns['B'](), 1, 's', ns['B']()]
        drive_to_optimized(ns['count_as'], xs, ns['A'])
        for cls in (ns['A'], ns['B'], int, object, (int, str), ns['Checked']):
            assert ns['count_as'](xs, cls) == ref['count_as'](xs, cls)


def test_len_matches_the_interpreter() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1):
        drive_to_optimized(ns['size'], [1, 2, 3])

        def cases(mod: dict) -> list:
            return [
                [], [1, 2, 3], (), (1,), '', 'abc', 'é' * 5, {}, {1: 2}, b'', b'xyz', bytearray(b'ab'), set(), {1, 2},
                range(7), mod['Lengthy'](4), mod['Lengthy'](0), mod['Lengthy'](-1), mod['Lengthy'](2 ** 70),
                mod['Lengthy']('x'), mod['Lenless'](), 5, None, memoryview(b'abcd'), frozenset({1}),
            ]

        for mine, theirs in zip(cases(ns), cases(ref)):
            assert _outcome(ns['size'], mine) == _outcome(ref['size'], theirs), theirs
        big = list(range(2 ** 20))
        assert ns['size'](big) == 2 ** 20


def test_len_in_a_loop() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1):
        xs = ['ab', [1], (1, 2, 3), {}, b'xyz', bytearray(2)]
        drive_to_optimized(ns['total_len'], xs)
        args: list[list] = [xs, [ns['Lengthy'](3), 'x'], [[], [], []], [ns['Lengthy'](-2)], [1]]
        for arg in args:
            assert _outcome(ns['total_len'], arg) == _outcome(ref['total_len'], arg)


def test_a_negative_is_remembered_until_the_class_changes() -> None:
    ns = _make()
    with jit_session(threshold=1):
        drive_to_optimized(ns['is_a'], ns['A'](), ns['B'])
        a = ns['A']()
        for _ in range(50):
            assert ns['is_a'](a, ns['B']) is False

        def lying(self, name):  # noqa: ANN001, ANN202
            return ns['B'] if name == '__class__' else object.__getattribute__(self, name)

        ns['A'].__getattribute__ = lying
        assert ns['is_a'](a, ns['B']) is True
        del ns['A'].__getattribute__
        assert ns['is_a'](a, ns['B']) is False
        assert ns['is_a'](ns['Liar'](), ns['B']) is True
        for _ in range(50):
            assert ns['is_a'](ns['Liar'](), ns['B']) is True


def test_many_classes_are_remembered_at_once() -> None:
    ns = _make()
    classes = [type(f'K{i}', (), {}) for i in range(64)]
    with jit_session(threshold=1):
        drive_to_optimized(ns['is_a'], ns['A'](), ns['B'])
        insts = [k() for k in classes]
        for _ in range(3):
            for inst in insts:
                assert ns['is_a'](inst, ns['B']) is False
        setattr(classes[0], 'touched', True)  # noqa: B010
        assert ns['is_a'](insts[0], ns['B']) is False


def test_a_tuple_of_classes() -> None:
    def cases(m: dict) -> list:
        a, b = m['A'](), m['B']()
        return [
            (a, (m['B'], int)), (b, (int, m['A'])), (b, (m['B'],)), (1, (str, int)), (1, (str, bytes)),
            (m['Liar'](), (int, m['B'])), (m['Tagged'](), (int, m['Checked'])), (a, (int, m['Checked'])),
            (a, (int, (str, (m['A'],)))), (a, ()), ([], (collections.abc.Sequence, int)),
            (a, (collections.abc.Sequence, int)), (m['A'], (m['B'], int)), (m['A'], (type, int)),
            (a, (1,)), (a, (m['B'], 1)), (b, (m['B'], 1)),
        ]

    ns, ref = _make(), _make()
    with jit_session(threshold=1):
        drive_to_optimized(ns['is_a'], ns['A'](), ns['B'])
        for _ in range(3):
            for (x, cls), (rx, rcls) in zip(cases(ns), cases(ref), strict=True):
                assert _outcome(ns['is_a'], x, cls) == _outcome(ref['is_a'], rx, rcls), (x, cls)


def test_a_rebound_builtin_misses_to_the_ordinary_call() -> None:
    ns = _make()
    with jit_session(threshold=1):
        drive_to_optimized(ns['is_a'], 1, int)
        drive_to_optimized(ns['size'], 'abc')
        ns['isinstance'] = lambda x, c: 'shadowed'
        ns['len'] = lambda x: -7
        assert ns['is_a'](1, int) == 'shadowed'
        assert ns['size']('abc') == -7
        del ns['isinstance'], ns['len']
        assert ns['is_a'](1, int) is True
        assert ns['size']('abc') == 3


def test_references_are_balanced() -> None:
    ns = _make()
    with jit_session(threshold=1):
        a = ns['A']()
        xs = ['abc', [1, 2]]
        drive_to_optimized(ns['is_a'], a, ns['A'])
        drive_to_optimized(ns['size'], xs[0])
        for _ in range(100):
            ns['is_a'](a, ns['A'])
            ns['is_a'](a, ns['B'])
            ns['size'](xs[0])
            ns['size'](xs[1])
        # (a window a recompile lands in is not a measurement, docs/54: a compile pins the classes its plans name -
        # one reference, once - so each window starts from an idle JIT and is retaken if a compile started in it)
        before = after = None
        for _ in range(5):
            wait_jit_idle()
            compiles = _RUNTIME.compiles
            before = [sys.getrefcount(o) for o in (a, ns['A'], ns['B'], xs[0], xs[1])]
            for _ in range(1000):
                ns['is_a'](a, ns['A'])
                ns['is_a'](a, ns['B'])
                ns['size'](xs[0])
                ns['size'](xs[1])
            after = [sys.getrefcount(o) for o in (a, ns['A'], ns['B'], xs[0], xs[1])]
            if _RUNTIME.compiles == compiles:
                break
        assert after == before


def test_a_finalizer_run_by_the_closed_argument() -> None:
    # isinstance(make(), cls): the window holds the instance's last reference; closing it runs __del__, which runs
    # Python with this frame live - the result must still be right and the frame intact
    ns = _make()
    seen: list = []

    class Loud:
        def __del__(self):
            seen.append(sys._getframe(1).f_code.co_name if sys._getframe(1) else None)  # noqa: SLF001

    with jit_session(threshold=1):
        drive_to_optimized(ns['is_a'], Loud(), Loud)
        assert ns['is_a'](Loud(), Loud) is True
        assert ns['is_a'](Loud(), int) is False
    assert len(seen) >= 2
