"""
Watched global cells (docs/55): a LOAD_GLOBAL in the optimizing tier reads its value from a cell word that a dict
watcher zeroes before the name's value changes - one load where the versioned cell re-proved the dicts' keys on every
read. The word's kind (immortal, deferred refcounting, any other object), every way a name can change under it
(rebound, shadowing a builtin, deleted, the dict cleared), a name that keeps changing, a code object run under other
globals (the entry check), an inlined body's globals, threads rebinding under readers, and cell blocks dying while
their dicts live on.
"""
import gc
import sys
import threading
import types

import pytest

from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


##


_SRC = """
class Obj:
    pass

def helper():
    return 1

SMALL = 7
inst = Obj()

def f():
    return (helper, Obj, SMALL, inst, len, None)

def small():
    return SMALL

def held():
    return inst

def caller():
    return (small(), held())

def name_of():
    return TAG
"""


def _make() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<global_watch>', 'exec'), ns)  # noqa: S102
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


def test_the_kinds_of_value() -> None:
    ns = _make()
    f = ns['f']
    with jit_session(threshold=1):
        drive_to_optimized(f)
        for _ in range(50):
            assert f() == (ns['helper'], ns['Obj'], 7, ns['inst'], len, None)
        before = (sys.getrefcount(ns['inst']), sys.getrefcount(ns['helper']), sys.getrefcount(ns['Obj']))
        for _ in range(2000):
            f()
        assert (sys.getrefcount(ns['inst']), sys.getrefcount(ns['helper']), sys.getrefcount(ns['Obj'])) == before


def test_every_way_a_name_changes() -> None:
    ns, ref = _make(), _make()
    f = ns['f']
    with jit_session(threshold=1):
        drive_to_optimized(f)
        for _ in range(50):
            f()

        def other() -> int:
            return 2

        ns['helper'] = other
        assert f()[0] is other
        for _ in range(20):
            assert f()[0] is other

        # a global of the name shadows the builtin, and unshadows it
        ns['len'] = 'shadow'
        assert f()[4] == 'shadow'
        del ns['len']
        assert f()[4] is len

        # the builtin itself rebound (the cell watches both dicts)
        import builtins  # noqa: PLC0415
        real = builtins.len
        for _ in range(20):
            f()
        builtins.len = 'patched'  # type: ignore[assignment]
        try:
            got = f()[4]
        finally:
            builtins.len = real
        assert got == 'patched'
        assert f()[4] is real

        # another kind of value under the same name
        ns['SMALL'] = [1, 2, 3]
        assert f()[2] == [1, 2, 3]
        for _ in range(20):
            f()

        # a key that is not an exact str may equal any name: everything of the dict is emptied
        class Sneaky(str):
            __slots__ = ()

        ns[Sneaky('inst')] = 'sneaked'
        assert f()[3] == 'sneaked'

        # deleted: the interpreter's NameError; back: the value
        del ns['SMALL']
        del ref['SMALL']
        assert _outcome(f) == _outcome(ref['f'])
        assert _outcome(f)[0] == 'NameError'
        ns['SMALL'] = 9
        assert f()[2] == 9

        # the whole dict cleared
        keep = dict(ns)
        ns.clear()
        assert _outcome(f)[0] == 'NameError'
        ns.update(keep)
        assert f()[2] == 9


def test_a_name_that_keeps_changing_leaves_the_watch() -> None:
    ns = _make()
    ns['TAG'] = 0
    name_of = ns['name_of']
    with jit_session(threshold=1):
        drive_to_optimized(name_of)
        for i in range(400):
            ns['TAG'] = i
            assert name_of() == i
            assert name_of() == i


def test_a_code_object_under_other_globals() -> None:
    ns, other = _make(), _make()
    f = ns['f']
    with jit_session(threshold=1):
        drive_to_optimized(f)
        for _ in range(20):
            f()
        twin = types.FunctionType(f.__code__, other)
        other['SMALL'] = 70
        for _ in range(10):
            assert twin()[2] == 70
            assert twin()[0] is other['helper']
            assert f()[2] == 7
        for _ in range(400):
            assert twin()[2] == 70
            assert f()[2] == 7
        wait_jit_idle()
        for _ in range(100):
            assert twin()[2] == 70
            assert f()[2] == 7


def test_an_inlined_bodys_globals() -> None:
    ns = _make()
    caller = ns['caller']
    with jit_session(threshold=1):
        drive_to_optimized(ns['small'])
        drive_to_optimized(ns['held'])
        drive_to_optimized(caller)
        inst = ns['inst']
        before = sys.getrefcount(inst)
        for _ in range(500):
            assert caller() == (7, inst)
        assert sys.getrefcount(inst) == before
        ns['SMALL'] = 'new'
        assert caller() == ('new', inst)
        fresh = ns['Obj']()
        ns['inst'] = fresh
        assert caller() == ('new', fresh)
        for _ in range(200):
            assert caller() == ('new', fresh)
        del ns['SMALL']
        assert _outcome(caller)[0] == 'NameError'
        ns['SMALL'] = 1
        assert caller() == (1, fresh)


def test_threads_rebinding_under_readers() -> None:
    ns = _make()
    f = ns['f']
    objs = [ns['Obj']() for _ in range(4)]
    fns = [lambda: 1, lambda: 2, ns['helper']]
    allowed_inst = {id(o) for o in objs} | {id(ns['inst'])}
    allowed_fn = {id(x) for x in fns}
    stop = threading.Event()
    errors: list = []

    def reader() -> None:
        try:
            while not stop.is_set():
                for _ in range(200):
                    got = f()
                    if id(got[3]) not in allowed_inst or id(got[0]) not in allowed_fn or got[2] not in (7, 8):
                        errors.append(got)
                        return
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    def writer() -> None:
        i = 0
        while not stop.is_set():
            ns['inst'] = objs[i % len(objs)]
            ns['helper'] = fns[i % len(fns)]
            ns['SMALL'] = 7 + (i & 1)
            i += 1

    with jit_session(threshold=1):
        drive_to_optimized(f)
        threads = [threading.Thread(target=reader) for _ in range(3)] + [threading.Thread(target=writer)]
        for t in threads:
            t.start()
        stop.wait(1.5)
        stop.set()
        for t in threads:
            t.join()
        assert not errors, errors[:2]
        assert f()[5] is None


def test_cell_blocks_die_before_their_dicts() -> None:
    # a compile's cells are released from the watch before they are freed: the dict's later changes write nowhere
    ns = _make()
    with jit_session(threshold=1):
        for round_ in range(6):
            exec(f'def temp{round_}():\n    return (SMALL, inst, helper)\n', ns)  # noqa: S102
            fn = ns.pop(f'temp{round_}')
            drive_to_optimized(fn)
            for _ in range(30):
                assert fn()[0] == ns['SMALL']
            del fn
            wait_jit_idle()
            gc.collect()
            for i in range(20):
                ns['SMALL'] = i
                ns['inst'] = ns['Obj']()
        assert ns['f']()[2] == 19
