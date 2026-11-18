# ruff: noqa: ANN001, ANN201, ANN202, S101
"""The graph passes (docs/76). So far one: an unbox of a value defined before a loop is made once, before it."""
import pytest

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


def scale(xs, k):
    t = 0.0
    for x in xs:
        t += x * k
    return t


def scale_int(xs, k):
    t = 0
    for x in xs:
        t += x * k + 1
    return t


def nested(rows, k, j):
    t = 0.0
    for row in rows:
        for x in row:
            t += x * k
        t += j
    return t


def twice(xs, k):
    t = 0.0
    for x in xs:
        t += x * k
        t -= k
    return t


def rebound(xs, k):
    t = 0.0
    for x in xs:
        t += x * k
        k = k + 0.5  # (not the same object round the loop: nothing to hoist)
    return t


def guarded(xs, k):
    t = 0.0
    for x in xs:
        try:
            t += x * k
        except TypeError:
            t -= 1.0
    return t


def gen(xs, k):
    for x in xs:
        yield x * k


def through_gen(xs, k):
    return list(gen(xs, k))


def _loop_ops(graph: str, what: str) -> tuple[int, int]:
    """How many `what` instructions the printed graph has before its first loop header, and from it on."""

    before = after = 0
    seen_header = False
    for line in graph.splitlines():
        if ' phi ' in line:
            seen_header = True
        if what in line:
            if seen_header:
                after += 1
            else:
                before += 1
    return before, after


_FLOATS = [1.5, 2.5, -3.25, 4.0]
_INTS = [1, 2, 3, 40]


def test_an_unbox_of_what_was_made_before_the_loop_is_made_before_the_loop() -> None:
    with hir_session():
        drive(scale, [(_FLOATS, 2.5)])
        graph = graph_of(scale)
        # two unboxes: the item's, every trip, and k's, once
        assert _loop_ops(graph, 'UnboxFloat') == (1, 1), graph
        drive(twice, [(_FLOATS, 2.5)])
        graph = graph_of(twice)
        assert _loop_ops(graph, 'UnboxFloat') == (1, 1), graph  # (k is read twice a trip in the source: one unbox)
        drive(rebound, [(_FLOATS, 2.5)])
        graph = graph_of(rebound)
        assert _loop_ops(graph, 'UnboxFloat')[0] <= 1, graph  # (at most the k of the way in)


_CASES = [
    (scale, [(_FLOATS, 2.5)], [([], 2.5), ([], 'k'), (_FLOATS, 3), (_FLOATS, None), ([2, 3], 1.5), (['a'], 2)]),
    (scale_int, [(_INTS, 3)], [([], 3), ([], None), (_INTS, 2.5), (_INTS, 1 << 40), ([1.5], 2)]),
    (
        nested,
        [([_FLOATS, _FLOATS], 2.0, 1.0)],
        [([], 2.0, 1.0), ([[]], 'k', 1.0), ([_FLOATS], 2, 1), ([[1.0]], 2.0, 3)],
    ),
    (twice, [(_FLOATS, 2.5)], [([], None), (_FLOATS, 2)]),
    (rebound, [(_FLOATS, 2.5)], [(_FLOATS, 2), ([], 0.0)]),
    (guarded, [(_FLOATS, 2.5)], [(_FLOATS, None), ([1.0, 'a', 2.0], 1.5), ([], 2.5)]),
    (through_gen, [(_FLOATS, 2.5)], [(_FLOATS, 2), ([], 1.0), ([1, 2], 2.5)]),
]


@pytest.mark.parametrize(('fn', 'typical', 'others'), _CASES, ids=[c[0].__name__ for c in _CASES])
def test_loops_with_hoisted_unboxes_match_the_interpreter(fn, typical, others) -> None:
    # (`check` also compiles the function once for each instruction that can leave, that one always leaving: the
    # hoisted unbox among them, which leaves before the loop's first trip)
    check(fn, typical, others, subject=gen if fn is through_gen else None)
