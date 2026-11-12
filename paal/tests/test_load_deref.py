"""
LOAD_DEREF's read of a cell (docs/56): first without the cell's lock - a try-incref of the value against the cell's
own word, as ceval's LOAD_DEREF does - and under it only for an empty cell or a value replaced under the read. Every
kind of value against the interpreter, the references balanced, the empty cell's NameError, and threads rebinding the
variable under readers.
"""
import sys
import threading

import pytest

from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


##


_SRC = """
class Obj:
    pass

def make(value):
    def read():
        return value
    def read_twice():
        return (value, value)
    def rebind(new):
        nonlocal value
        value = new
    return read, read_twice, rebind

def make_empty(flag):
    def read():
        return late
    if flag:
        late = 1
    return read

def own_cell(flag):
    def read():
        return mine
    if flag:
        mine = 1
    return mine    # this function's own cell, read here: unbound is an UnboundLocalError, not the NameError above
"""


def _make() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<load_deref>', 'exec'), ns)  # noqa: S102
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


def test_every_kind_of_value_and_its_references() -> None:
    ns = _make()
    obj = ns['Obj']()
    with jit_session(threshold=1, specialize=True):
        read, read_twice, rebind = ns['make'](obj)
        drive_to_optimized(read)
        drive_to_optimized(read_twice)
        for value in (obj, None, True, 7, 10 ** 30, 'text', (1, 2), len, ns['Obj'], ns['make'], 2.5):
            rebind(value)
            for _ in range(3):
                assert read() is value
                assert read_twice() == (value, value) and read_twice()[0] is value
        rebind(obj)
        for _ in range(200):
            read()
            read_twice()
        wait_jit_idle()
        before = sys.getrefcount(obj)
        for _ in range(5000):
            assert read() is obj
            a, b = read_twice()
            assert a is obj and b is obj
        del a, b
        assert sys.getrefcount(obj) == before


def test_an_empty_cell_raises_the_interpreters_error() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        full = ns['make_empty'](True)
        drive_to_optimized(full)
        assert full() == 1
        empty = ns['make_empty'](False)   # (the same code object, its cell never filled)
        want = _outcome(ref['make_empty'](False))
        assert want[0] == 'NameError'
        for _ in range(5):
            assert _outcome(empty) == want
        assert full() == 1
        # ... and a cell of the function's own: ceval's _PyEval_FormatExcUnbound tells the two apart, and so must
        # this (CPython's test_scope.testUnboundLocal, run under the JIT, found that it did not - docs/62)
        own = ns['own_cell']
        drive_to_optimized(own, True)
        assert own(True) == 1
        want = _outcome(ref['own_cell'], False)
        assert want[0] == 'UnboundLocalError', want
        for _ in range(5):
            assert _outcome(own, False) == want
        assert own(True) == 1


def test_threads_rebinding_under_readers() -> None:
    ns = _make()
    objs = [ns['Obj']() for _ in range(6)]
    allowed = {id(o) for o in objs}
    stop = threading.Event()
    errors: list = []
    with jit_session(threshold=1, specialize=True):
        fns = list(ns['make'](objs[0]))  # [read, read_twice, rebind]
        drive_to_optimized(fns[0])
        drive_to_optimized(fns[1])

        def reader() -> None:
            try:
                while not stop.is_set():
                    for _ in range(300):
                        got = fns[0]()
                        pair = fns[1]()
                        if id(got) not in allowed or id(pair[0]) not in allowed or id(pair[1]) not in allowed:
                            errors.append((got, pair))
                            return
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        def writer() -> None:
            i = 0
            while not stop.is_set():
                fns[2](objs[i % len(objs)])
                i += 1

        threads = [threading.Thread(target=reader) for _ in range(3)] + [threading.Thread(target=writer)]
        for t in threads:
            t.start()
        stop.wait(1.5)
        stop.set()
        for t in threads:
            t.join()
        assert not errors, errors[:2]
        fns[2](None)
        fns.clear()
        wait_jit_idle()
    # nothing was leaked or over-released: each object is held by the list alone again
    counts = {sys.getrefcount(o) for o in objs}
    assert len(counts) == 1, counts
