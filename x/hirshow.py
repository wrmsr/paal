"""
What the hir engine makes of a function: its graph, and what its compiled code's metadata says.

    ./python x/hirshow.py count
    ./python x/hirshow.py sum_totals
"""
import dataclasses as dc
import sys

import paal
from paal.hir.ir.printing import format_graph
from paal.hir.profiles.sites import FeedbackProfile
from paal.hir.runtime.compiling import build_graph
from paal.hir.testing import drive
from paal.hir.testing import hir_session


@dc.dataclass(frozen=True)
class Item:
    qty: int
    price: int

    def total(self) -> int:
        return self.qty * self.price


def count(n):
    i = 0
    total = 0
    while i < n:
        total = total + i * 2
        i = i + 1
    return total


def sum_products(xs, k):
    total = 0.0
    for x in xs:
        total += x * k
    return total


def temps(xs, k):
    total = 0.0
    for x in xs:
        t = x * k
        u = t + 1.0
        total += t * u
    return total


def sum_totals(xs):
    s = 0
    for x in xs:
        s += x.total()
    return s


ITEMS = [Item(i % 7 + 1, i % 5 + 2) for i in range(200)]
FLOATS = [float(i) for i in range(200)]

CASES = {
    'count': (count, (200,)),
    'sum_products': (sum_products, (FLOATS, 1.5)),
    'temps': (temps, (FLOATS, 1.5)),
    'sum_totals': (sum_totals, (ITEMS,)),
}


def main() -> None:
    fn, args = CASES[sys.argv[1]]
    with hir_session():
        for _ in range(50):
            ITEMS[0].total()  # (a callee has a profile of its own before its caller is compiled)
        md = drive(fn, [args])
        print({k: v for k, v in md.items() if k not in ('feedback', 'pins', 'callee_feedback')})
        callees = md.get('callee_feedback', {})
        print(format_graph(build_graph(
            fn.__code__,
            FeedbackProfile(md['feedback']),
            profiles=lambda c: FeedbackProfile(callees[c]) if c in callees else None,
        )))
        print(paal.get_code_state(fn))


if __name__ == '__main__':
    main()
