"""
Module attributes through a self-filling cell (docs/45): CPython's LOAD_ATTR_MODULE - `m.f(x)`, `m.K` - read from
the module's dict as LOAD_GLOBAL reads globals. Every way the cell must miss or refuse, against the interpreter: a
rebinding in place, a new or deleted name, PEP 562's __getattr__, another module at the site, a module subclass, a
non-module, a name the module type itself defines; and a module rebound by another thread while it is read.
"""
import threading
import types

import pytest

from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend


##


_SRC = """
def use(m, x):
    return m.f(x) + m.K

def klass(m):
    return m.__class__
"""


def _module(name: str = 'm', k: int = 10) -> types.ModuleType:
    m = types.ModuleType(name)
    m.f = lambda x: x * 2  # type: ignore[attr-defined]
    m.K = k  # type: ignore[attr-defined]
    return m


class _SubModule(types.ModuleType):
    pass


def _make() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<module_attrs>', 'exec'), ns)  # noqa: S102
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


def test_module_attributes_match_the_interpreter() -> None:
    ns = _make()
    use = ns['use']
    m = _module()
    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(use, m, 1)
        cells = md.get('global_cache')
        assert cells is not None and any(isinstance(k, tuple) and k[0] == -1 for k in cells.offsets), md
        assert use(m, 3) == 16
        m.K = 20  # type: ignore[attr-defined]  # rebound in place: the entry stays, the value is read fresh
        assert use(m, 3) == 26
        m.extra = 1  # type: ignore[attr-defined]  # a new name: the keys version moves - refill, then hit
        for _ in range(3):
            assert use(m, 3) == 26
        m.f = lambda x: -x  # type: ignore[attr-defined]
        assert use(m, 3) == 17
        del m.K
        assert _outcome(use, m, 3)[0] == 'AttributeError'
        setattr(m, '__getattr__', lambda name: 1000)  # noqa: B010  # PEP 562: missing names
        assert use(m, 3) == 997
        m.K = 5  # type: ignore[attr-defined]
        assert use(m, 3) == 2

        other = _module('other', 7)  # another module at the same site: another dict
        for _ in range(3):
            assert use(other, 1) == 9
            assert use(m, 1) == 4
        sub = _SubModule('sub')
        sub.f, sub.K = (lambda x: x), 1  # type: ignore[attr-defined]
        assert use(sub, 5) == 6
        assert use(types.SimpleNamespace(f=lambda x: x + 1, K=100), 1) == 102


def test_a_name_the_module_type_defines_is_never_cached() -> None:
    # __class__ is a data descriptor on the type: it wins over the module's dict, so a cell must never serve it
    ns = _make()
    klass = ns['klass']
    m = _module()
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(klass, m)
        m.__dict__['__class__'] = 'planted'
        for _ in range(5):
            assert klass(m) is types.ModuleType


def test_a_module_rebound_by_another_thread() -> None:
    ns = _make()
    use = ns['use']
    m = _module()
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(use, m, 1)
        stop = threading.Event()
        bad: list = []

        def writer() -> None:
            k = 0
            while not stop.is_set():
                k += 1
                m.K = k  # type: ignore[attr-defined]
                setattr(m, f'junk{k % 7}', k)
                if k % 3 == 0:
                    delattr(m, f'junk{k % 7}')

        def reader() -> None:
            for _ in range(30000):
                v = use(m, 1)
                if type(v) is not int:
                    bad.append(v)

        threads = [threading.Thread(target=writer), *(threading.Thread(target=reader) for _ in range(3))]
        for t in threads:
            t.start()
        for t in threads[1:]:
            t.join()
        stop.set()
        threads[0].join()
        assert not bad, bad[:3]
