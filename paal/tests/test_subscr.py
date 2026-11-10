"""
Subscripts specialized from feedback (docs/45): CPython's BINARY_OP_SUBSCR_LIST_INT / _TUPLE_INT and
STORE_SUBSCR_LIST_INT. Every way out - a negative, big, bool or out-of-range index, another container type, a list
subclass - against the interpreter; inside an inlined body (the value taken strong) and a carried loop (the miss
flushes and deopts); and a list resized by another thread while it is read and written.
"""
import threading
import time

import pytest

from .. import get_code_state
from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend


##


_SRC = """
class L(list):
    def __getitem__(self, i):
        return 'sub'

def reads(xs, i):
    return xs[i], xs[0], xs[i - 1]

def writes(xs, i, v):
    xs[i] = v
    xs[0] = v
    return xs

def first(xs):
    return xs[0]

def via_inline(rows):
    s = 0
    for r in rows:
        s = s + first(r)
    return s

def at_one_and_two(xs, n):
    s = 0
    for i in range(n):
        s = s + xs[1] + xs[2]
    return s

def summed(xs, n):
    s = 0
    for i in range(n):
        s += xs[i]
    return s
"""


def _make() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<subscr>', 'exec'), ns)  # noqa: S102
    return ns


def _outcome(fn, *args):  # noqa: ANN001, ANN002, ANN202
    try:
        return 'ok', fn(*args)
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, str(e)


def _optimized(fn, *args) -> dict:  # noqa: ANN001, ANN002
    md = dict(drive_to_optimized(fn, *args))
    deadline = time.monotonic() + 60.0
    while md.get('inline_pending') and time.monotonic() < deadline:
        for _ in range(30):
            fn(*args)
        time.sleep(0.01)
        md = dict(get_compiled_metadata(fn) or {})
    return md


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_reads_match_the_interpreter() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        md = _optimized(ns['reads'], [10, 20, 30], 1)
        assert 'sub:list_int' in md.get('specialized', {}).values(), md
        lists = ([10, 20, 30], (10, 20, 30), [7], [None, 'a', [1]], ref['L']([1, 2]), 'abc', {0: 'z', 1: 'y'})
        for xs in lists:
            for i in (0, 1, 2, 3, -1, -4, 2 ** 40, True, False, 1.0):
                assert _outcome(ns['reads'], xs, i) == _outcome(ref['reads'], xs, i), (xs, i)


def test_writes_match_the_interpreter() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        md = _optimized(ns['writes'], [1, 2, 3], 1, 'v')
        assert 'store:list_int' in md.get('specialized', {}).values(), md

        def containers(mod: dict) -> list:
            return [[1, 2, 3], [9], mod['L']([1, 2]), (1, 2), {}]

        for i in (0, 1, 2, 3, -1, -4, 2 ** 40, True, 1.0):
            for mine, theirs in zip(containers(ns), containers(ref)):
                assert _outcome(ns['writes'], mine, i, 'v') == _outcome(ref['writes'], theirs, i, 'v'), (theirs, i)
                assert repr(mine) == repr(theirs)


def test_a_subscript_in_an_inlined_body_and_a_carried_loop() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        for _ in range(60):
            ns['first']([1])
        rows = [[i, 0] for i in range(30)]
        md = _optimized(ns['via_inline'], rows)
        assert md.get('inlined'), md
        assert ns['via_inline'](rows) == ref['via_inline'](rows)
        for bad in ([[1], (2, 3), [4]], [[1], [], [5]], [[1], [2 ** 62], [3]], [[1], ['x']]):
            assert _outcome(ns['via_inline'], bad) == _outcome(ref['via_inline'], bad), bad
        # fresh lists (the inlined read takes its item strong - which matters only against a concurrent writer and a
        # collection mid-body, beyond a deterministic test; this checks the values)
        assert ns['via_inline']([[object(), 1][1:] for _ in range(20)]) == 20

        xs = list(range(100))
        md = _optimized(ns['summed'], xs, 100)
        assert md.get('loop_carried'), md
        for args in ((xs, 100), (xs, 101), ((1, 2, 3), 3), ([1, 2.5, 3], 3), ([1, 2 ** 62, 3], 3)):
            assert _outcome(ns['summed'], *args) == _outcome(ref['summed'], *args), args


def test_a_list_resized_by_another_thread() -> None:
    # the reader's item may vanish under a concurrent pop or move with a resize: it must see a whole value or miss,
    # never a freed one; the writer's store lands or misses to the locked generic path
    ns = _make()
    with jit_session(threshold=1, specialize=True):
        shared = [object() for _ in range(64)]
        _optimized(ns['reads'], shared, 5)
        _optimized(ns['writes'], [0, 1, 2], 1, 'v')
        stop = threading.Event()
        errors: list = []

        def churn() -> None:
            while not stop.is_set():
                shared.append(object())
                shared.pop(0)
                shared.extend([object()] * 3)
                del shared[-3:]

        def reader() -> None:
            # (an IndexError is the interpreter's answer too, now and then: a free-threaded list resized concurrently)
            for k in range(20000):
                try:
                    a, b, c = ns['reads'](shared, k % 60)
                    if not all(type(v) is object for v in (a, b, c)):
                        errors.append((a, b, c))
                    ns['writes'](shared, k % 60, object())
                except IndexError:
                    pass
                except Exception as e:  # noqa: BLE001
                    errors.append(e)

        threads = [threading.Thread(target=churn), *(threading.Thread(target=reader) for _ in range(3))]
        for t in threads:
            t.start()
        for t in threads[1:]:
            t.join()
        stop.set()
        threads[0].join()
        assert not errors, errors[:3]


def test_small_indexes_take_the_fast_path() -> None:
    # A small int carries CPython's immortality bit in its tag: the index guard must mask it, as
    # _PyLong_IsNonNegativeCompact does, or every small index but 0 misses. In a carried loop a miss deopts, so the
    # counter shows it.
    ns = _make()
    with jit_session(threshold=1, specialize=True):
        xs = [10, 20, 30]
        md = _optimized(ns['at_one_and_two'], xs, 50)
        assert md.get('loop_carried'), md
        base = get_code_state(ns['at_one_and_two'])['deopts']
        for _ in range(5):
            assert ns['at_one_and_two'](xs, 50) == 2500
        assert get_code_state(ns['at_one_and_two'])['deopts'] == base
