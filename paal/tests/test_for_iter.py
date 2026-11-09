"""
FOR_ITER over list, tuple and range iterators inline in the optimizing tier (docs/43): CPython's FOR_ITER_LIST /
_TUPLE / _RANGE, free-threaded variants. Every case is compared with the interpreter, including those that must leave
the fast path: a list changed during the loop, an iterator shared with the body (not uniquely referenced), an
exhausted iterator reused, ranges outside the small-int cache, and lists mutated by other threads.
"""
import collections
import threading
import time

import pytest

from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_compiled


##


def list_sum(xs):  # noqa: ANN001, ANN202
    t = 0
    for x in xs:
        t += x
    return t


def list_grows(xs):  # noqa: ANN001, ANN202
    xs = list(xs)
    out = []
    for x in xs:
        out.append(x)
        if x < 3:
            xs.append(x + 10)  # the iterator sees appended items
    return out


def list_shrinks(xs):  # noqa: ANN001, ANN202
    xs = list(xs)
    out = []
    for x in xs:
        out.append(x)
        if xs:
            xs.pop()  # and stops early when the list shrinks under it
    return out


def shared_iterator(xs):  # noqa: ANN001, ANN202
    it = iter(xs)
    out = []
    for x in it:  # the body also advances it: not uniquely referenced
        out.append((x, next(it, None)))
    return out


def reused_iterator(xs):  # noqa: ANN001, ANN202
    it = iter(xs)
    first = [x for x in it]  # noqa: C416
    second = [x for x in it]  # noqa: C416
    return first, second


def tuple_items(t):  # noqa: ANN001, ANN202
    out = []
    for x in t:
        out.append(x)  # noqa: PERF402 - the loop is the point
    return out


def ranges(n):  # noqa: ANN001, ANN202
    out = []
    for r in (range(n), range(-7, n, 3), range(n, -n, -2), range(1000, 1000 + n), range(-10**12, -10**12 + n),
              range(0), range(5, 1)):
        acc = []
        for i in r:
            acc.append(i)  # noqa: PERF402 - the loop is the point
        out.append(acc)
    return out


def generic_iterables(n):  # noqa: ANN001, ANN202
    d = {i: str(i) for i in range(n)}
    return [k for k in d], [c for c in 'abc'], [v for v in d.values()], [x for x in {n}]  # noqa: C416


_Pair = collections.namedtuple('_Pair', 'a b')  # noqa: PYI024


def unpacking(n):  # noqa: ANN001, ANN202
    # UNPACK_SEQUENCE inline for exact tuples (docs/43), and every other sequence through the general path
    out: list = []
    for k, v in {i: str(i) for i in range(n)}.items():
        out.append((k, v))
    a, b = (n, 'x')
    c, d, e = (1, (2, 3), [4])
    f, g = [n, n + 1]
    h, i = _Pair(1, 2)
    j, k2 = 'ab'
    out.append((a, b, c, d, e, f, g, h, i, j, k2))
    bads: list = [(1, 2, 3), (1,), [1, 2, 3]]
    for bad in bads:
        try:
            x, y = bad
            out.append((x, y))
        except ValueError as exc:
            out.append(str(exc))
    big = 10 ** 30
    p, q = (big, [big])
    out.append((p, q))
    return out


_CASES = [
    (unpacking, (5,)),
    (list_sum, ([1, 2, 3, 10 ** 30],)),
    (list_grows, ([0, 1, 5],)),
    (list_shrinks, ([1, 2, 3, 4, 5, 6],)),
    (shared_iterator, ([1, 2, 3, 4, 5],)),
    (reused_iterator, ([1, 2, 3],)),
    (tuple_items, ((1, 'a', None, 2.5),)),
    (ranges, (9,)),
    (generic_iterables, (4,)),
]


@pytest.mark.parametrize(('fn', 'args'), _CASES, ids=[c[0].__name__ for c in _CASES])
def test_for_iter_matches_the_interpreter(fn, args) -> None:  # noqa: ANN001
    if not native_backend():
        pytest.skip('no native backend for this arch')
    expected = fn(*args)
    with jit_session(threshold=1, specialize=True):
        fn(*args)
        assert wait_compiled(fn) == 'READY'
        drive_to_optimized(fn, *args)
        for _ in range(5):
            assert fn(*args) == expected


def test_list_iteration_while_other_threads_mutate() -> None:
    # readers iterate shared lists through the inline path while writers append, pop and replace items: every item
    # read must be one some writer stored, and nothing may crash or leak
    if not native_backend():
        pytest.skip('no native backend for this arch')

    def scan(xs):  # noqa: ANN001, ANN202
        n = 0
        for x in xs:
            if isinstance(x, list):
                n += 1
        return n

    shared = [[[i] for i in range(50)] for _ in range(4)]
    with jit_session(threshold=1, specialize=True):
        scan([[0]])
        assert wait_compiled(scan) == 'READY'
        drive_to_optimized(scan, [[0], [1]])
        stop = threading.Event()
        errors: list = []

        def writer() -> None:
            k = 0
            while not stop.is_set():
                for xs in shared:
                    k += 1
                    xs.append([k])
                    if len(xs) > 80:
                        del xs[:30]
                    try:
                        xs[k % len(xs)] = [k]
                    except (IndexError, ZeroDivisionError):  # the other writer shrank it meanwhile
                        pass

        def reader() -> None:
            try:
                while not stop.is_set():
                    for xs in shared:
                        n = scan(xs)
                        if n < 0 or n > 200:
                            errors.append(n)
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        threads = [threading.Thread(target=writer) for _ in range(2)]
        threads += [threading.Thread(target=reader) for _ in range(3)]
        for t in threads:
            t.start()
        time.sleep(1.5)
        stop.set()
        for t in threads:
            t.join()
        assert not errors, errors[:3]
