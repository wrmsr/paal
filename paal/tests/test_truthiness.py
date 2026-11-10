"""
TO_BOOL specialized from feedback (docs/43): CPython's TO_BOOL_BOOL / _INT / _NONE / _STR / _LIST. Each site trained on
one type, then fed every other kind of value - the guard miss must give the interpreter's answer, including a __bool__
that raises and a list whose last reference (and its items' finalizers) goes away in the TO_BOOL.
"""
import pytest

from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_compiled


##


class _Truthy:
    def __init__(self, v):  # noqa: ANN001
        self.v = v

    def __bool__(self) -> bool:
        if self.v is None:
            raise ValueError('no truth')
        return bool(self.v)


class _Sized:
    def __len__(self) -> int:
        return 0


class _MyList(list):
    def __bool__(self) -> bool:
        return True


_FINALIZED: list = []


class _Fin:
    def __del__(self) -> None:
        _FINALIZED.append(1)


def truth(values):  # noqa: ANN001, ANN202
    out = []
    for v in values:
        if v:
            out.append(1)
        else:
            out.append(0)
    return out


def fresh_list_truth(n):  # noqa: ANN001, ANN202
    # `[...]` is consumed by the TO_BOOL: the list's last reference, and its item's finalizer, go there
    return 1 if [_Fin() for _ in range(n)] else 0


_TRAINING: dict[str, list] = {
    'bool': [True, False, True],
    'int': [0, 1, -5, 10 ** 30, 0],
    'none': [None, None],
    'str': ['', 'a', 'xyz'],
    'list': [[], [1], [1, 2]],
}

_OTHERS: list[object] = [
    True, False, 0, 3, -(10 ** 30), None, '', 'x', [], [0], (), (1,), {}, 0.0, 2.5, _Truthy(0), _Truthy(1), _Sized(),
    _MyList(), b'', b'b',
]


@pytest.mark.parametrize('kind', sorted(_TRAINING))
def test_truth_matches_the_interpreter(kind: str) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    ns: dict = {}
    exec(compile('def f(values):\n' + ''.join(  # a fresh code object per kind: its own feedback
        f'    {line}\n' for line in ('out = []', 'for v in values:', '    out.append(1 if v else 0)', 'return out')),
        f'<truth-{kind}>', 'exec'), ns)  # noqa: S102
    f = ns['f']
    training = _TRAINING[kind]
    with jit_session(threshold=1, specialize=True):
        f(training)
        assert wait_compiled(f) == 'READY'
        md = drive_to_optimized(f, training)
        assert any(v == f'tobool:{kind}' for v in (md.get('specialized') or {}).values()), md.get('specialized')
        assert f(training) == [1 if v else 0 for v in training]
        assert f(_OTHERS) == [1 if v else 0 for v in _OTHERS]
        with pytest.raises(ValueError, match='no truth'):
            f([_Truthy(None)])


def test_a_list_released_by_the_truth_test() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    with jit_session(threshold=1, specialize=True):
        fresh_list_truth(1)
        assert wait_compiled(fresh_list_truth) == 'READY'
        drive_to_optimized(fresh_list_truth, 1)
        _FINALIZED.clear()
        assert fresh_list_truth(3) == 1
        assert fresh_list_truth(0) == 0
        assert len(_FINALIZED) == 3


_READINESS_SRC = """
import select

def readiness(ready, read_fd, write_fd):
    readable = writable = False
    for fd, ev in ready:
        if ev & select.POLLNVAL:
            raise ValueError(f'filedescriptor {fd} is not open')
        if fd == read_fd and ev & (select.POLLIN | select.POLLHUP | select.POLLERR):
            readable = True
        if fd == write_fd and ev & (select.POLLOUT | select.POLLHUP | select.POLLERR):
            writable = True
    return readable, writable
"""


def test_a_specialized_truth_widened_under_register_pressure() -> None:
    # The poll loop that hung the real program (docs/51): TO_BOOL_INT's 0/1 flag is widened to a long for the bool
    # object's address arithmetic, and in a function with this much live state the flag is spilled - as a word, in
    # qbe's copy pass's eye, that a long then read back with its neighbour's bits above (pyqbe/patches). `writable`
    # was never True; the caller polled forever.
    if not native_backend():
        pytest.skip('no native backend for this arch')
    import select  # noqa: PLC0415

    ns: dict = {}
    exec(compile(_READINESS_SRC, '<readiness>', 'exec'), ns)  # noqa: S102
    fn = ns['readiness']
    rw = select.POLLIN | select.POLLOUT
    cases = [
        ([(3, rw)], 3, 3), ([(3, rw)], 3, None), ([(3, select.POLLIN)], 3, 3), ([(3, select.POLLOUT)], None, 3),
        ([(3, rw), (4, select.POLLIN)], 4, 3), ([(3, select.POLLHUP)], 3, 3), ([], 3, 3),
    ]
    expected = [fn(*c) for c in cases]
    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(fn, *cases[0])
        assert 'tobool:int' in (md.get('specialized') or {}).values(), md.get('specialized')
        assert [fn(*c) for c in cases] == expected
        with pytest.raises(ValueError, match='not open'):
            fn([(3, select.POLLNVAL)], 3, 3)
