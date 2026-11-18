"""The first slice (docs/74): what the lifter and the lowering do with plain functions, against the interpreter."""
import typing as ta

import pytest

from ..testing import check


##


def chain(x, y, z):  # noqa: ANN001, ANN201
    return (x + y) * z


def edge(x, y, z, flag):  # noqa: ANN001, ANN201
    return (((x + y if flag else x - y) * z + z) * z + z)


def count(n):  # noqa: ANN001, ANN201
    i = 0
    while i < n:
        i += 1
    return i


def mixed(a, b):  # noqa: ANN001, ANN201
    return a * 2.5 - b / 4 + (a - 1) * b


def compare(a, b):  # noqa: ANN001, ANN201
    if a < b:
        return a
    if a >= b + 10:
        return b
    return a == b


class Item:
    def __init__(self, qty, price) -> None:  # noqa: ANN001
        self.qty = qty
        self.price = price

    def total(self):  # noqa: ANN201
        return self.qty * self.price


def sum_products(xs):  # noqa: ANN001, ANN201
    s = 0
    for x in xs:
        s += x.qty * x.price
    return s


def sum_totals(xs):  # noqa: ANN001, ANN201
    s = 0
    for x in xs:
        s += x.total()
    return s


def guarded(x):  # noqa: ANN001, ANN201
    try:
        return 10 // x
    except ZeroDivisionError:
        return -1
    finally:
        x = None  # noqa: F841


def raises(x):  # noqa: ANN001, ANN201
    if x is None:
        raise ValueError('none')
    return x + 1


def swaps(a, b):  # noqa: ANN001, ANN201
    a, b = b, a
    c = [a, b, (a, b)]
    return c, {'a': a, 'b': b}, f'{a}-{b}'


def nested(n):  # noqa: ANN001, ANN201
    t = 0.0
    for i in range(n):
        for j in range(i):
            if (i + j) % 3:
                t += i * 0.5
            else:
                t -= j
    return t


_ITEMS = [Item(i, i + 1) for i in range(40)]

_CASES: dict[str, tuple[ta.Callable[..., ta.Any], list[ta.Any], list[ta.Any]]] = {
    'chain': (chain, [(2.5, 1.25, 3.5)], [(1, 2, 3), ('a', 'b', 2), (1.5, 2, 3), (2**40, 1, 2), (1.0, 'x', 2)]),
    'edge': (
        edge,
        [(2.5, 1.25, 3.5, True), (2.5, 1.25, 3.5, False)],
        [(1, 2, 3, True), (2.5, 1, 3.5, 0), ([], [], 2, 1)],
    ),
    'count': (count, [(10,), (300,)], [(0,), (-5,), (2.5,), (5000,)]),
    'mixed': (mixed, [(3, 2.0), (7, 0.5)], [(3, 0.0), (3, 0), (2.5, 1.5), (2**35, 1.0), ('a', 2.0)]),
    'compare': (compare, [(1, 2), (20, 3), (4, 4)], [(1.5, 2), ('a', 'b'), (2**40, 1), (None, 1)]),
    'sum_products': (sum_products, [(_ITEMS,)], [([],), ([Item(1.5, 2)],), ([Item(2**40, 2)],), ([object()],), (5,)]),
    'sum_totals': (sum_totals, [(_ITEMS,)], [([],), ([Item('a', 2)],), ([object()],)]),
    'guarded': (guarded, [(3,), (7,)], [(0,), ('a',), (2.5,)]),
    'raises': (raises, [(1,), (5,)], [(None,), ('a',), (2.5,)]),
    'swaps': (swaps, [(1, 2), ('a', 'b')], [(None, 2.5)]),
    'nested': (nested, [(12,)], [(0,), (1,), (40,)]),
}


@pytest.mark.parametrize('name', sorted(_CASES))
def test_against_the_interpreter(name: str) -> None:
    fn, typical, others = _CASES[name]
    md = check(fn, typical, others)
    assert md['kind'] == 'hir'
