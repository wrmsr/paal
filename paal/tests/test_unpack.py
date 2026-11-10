"""
UNPACK_SEQUENCE's fast paths in the optimizing tier: an exact tuple read inline (docs/43), and an exact list read under
its lock (docs/48, CPython's UNPACK_SEQUENCE_LIST). Every other shape - another size, a subclass, an iterator - goes the
generic way with the interpreter's errors; a list resized by another thread while it is unpacked gives whole values or
the interpreter's ValueError, never a freed item.
"""
import sys
import threading

import pytest

from ..mir.render import render_function
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from .test_comments import _compile


##


_SRC = """
class L(list):
    def __iter__(self):
        return iter(['a', 'b'])

def two(seq):
    a, b = seq
    return a, b

def three(seq):
    a, b, c = seq
    return c, b, a

def rows(pts):
    s = 0.0
    for p in pts:
        x, y, z = p
        s = s + x * y - z
    return s
"""


def _make() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<unpack>', 'exec'), ns)  # noqa: S102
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


def test_unpacking_matches_the_interpreter() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(ns['two'], [1, 2])
        drive_to_optimized(ns['three'], [1, 2, 3])

        def seqs(mod: dict) -> list:
            return [
                [1, 2], [1, 2, 3], [1], [], (1, 2), (1, 2, 3), 'ab', 'abc', range(2), range(3), {1: 0, 2: 0},
                iter([1, 2]), mod['L']([9, 9, 9]), mod['L']([9]), [object, None, [1]], [2 ** 70, -1, 0.5], 5, None,
            ]

        for name in ('two', 'three'):
            for mine, theirs in zip(seqs(ns), seqs(ref)):
                assert _outcome(ns[name], mine) == _outcome(ref[name], theirs), (name, theirs)


def test_a_list_unpack_takes_the_fast_path(monkeypatch: pytest.MonkeyPatch) -> None:
    ns = _make()
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(ns['three'], [1, 2, 3])
        for arch in ('amd64', 'arm64'):
            il = render_function(_compile(ns['three'], arch, monkeypatch, comments=True).mir)
            assert 'paal_unpack_list' in il, arch


def test_items_are_new_references() -> None:
    ns = _make()
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(ns['three'], [1, 2, 3])
        a, b, c = object(), object(), object()
        before = [sys.getrefcount(o) for o in (a, b, c)]
        for _ in range(100):
            out = ns['three']([a, b, c])
            del out
        assert [sys.getrefcount(o) for o in (a, b, c)] == before
        held = ns['three']([a, b, c])
        assert held == (c, b, a)
        assert [sys.getrefcount(o) for o in (a, b, c)] == [n + 1 for n in before]


def test_in_a_carried_loop() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        pts = [[float(i), 2.0, 1.0] for i in range(40)]
        drive_to_optimized(ns['rows'], pts)
        assert ns['rows'](pts) == ref['rows'](pts)
        for bad in ([[1.0, 2.0, 3.0], [1.0, 2.0]], [[1.0, 2.0, 3.0], (4.0, 5.0, 6.0)], [[1, 2, 3], [4.0, 5.0, 6.0]]):
            assert _outcome(ns['rows'], bad) == _outcome(ref['rows'], bad), bad


def test_a_list_resized_by_another_thread() -> None:
    # sized 3 or not: the unpack sees three whole values or raises the interpreter's ValueError - never a freed item
    ns = _make()
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(ns['three'], [1, 2, 3])
        shared = [object(), object(), object()]
        stop = threading.Event()
        errors: list = []

        def churn() -> None:
            while not stop.is_set():
                shared.append(object())
                shared.pop(0)
                shared.pop()
                shared.append(object())

        def unpacker() -> None:
            for _ in range(20000):
                try:
                    vals = ns['three'](shared)
                    if not all(type(v) is object for v in vals):
                        errors.append(vals)
                except ValueError:
                    pass
                except Exception as e:  # noqa: BLE001
                    errors.append(e)

        threads = [threading.Thread(target=churn), *(threading.Thread(target=unpacker) for _ in range(3))]
        for t in threads:
            t.start()
        for t in threads[1:]:
            t.join()
        stop.set()
        threads[0].join()
        assert not errors, errors[:3]
