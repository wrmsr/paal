"""
Refcount balance of optimized code: inline Py_INCREF/Py_DECREF (and the passes that remove them) must leave every
object's refcount exactly where the interpreter would. Each workload is tiered up to the optimizing tier, then run many
more times; the refcounts of everything it touches - receivers, attribute values (non-immortal: big ints, fresh
strings), the containers, the methods - must not drift. A leak shows up as growth, a missing incref as shrinkage (and,
usually, a crash soon after).
"""
import sys
import time
import typing as ta

import pytest

from ... import get_compiled_metadata
from ... import install
from ... import shutdown
from ...testing import native_backend


_SRC = """
class Order:
    def __init__(self, qty, price, sku):
        self.qty = qty
        self.price = price
        self.sku = sku
    def total(self):
        return self.qty * self.price
    def is_open(self):
        return self.qty > 0

def attr_sum(xs):
    t = 0
    for o in xs:
        t += o.qty * o.price
    return t

def filter_map(xs):
    out = []
    for o in xs:
        if o.is_open():
            out.append(o.sku)
    return out

def method_sum(xs):
    t = 0
    for o in xs:
        t += o.total()
    return t

def lookups(d, keys):
    n = 0
    for k in keys:
        v = d.get(k)
        if v is not None and v is not k:
            n += 1
    return n

def shuffle(a, b):
    x = a
    y = b
    a = y
    b = x
    return a if a is not None else b
"""


def _tracked(ns: dict) -> list[object]:
    out: list[object] = [ns['ORDERS'], ns['D'], ns['KEYS'], ns['Order'].total, ns['Order'].is_open]
    for o in ns['ORDERS']:
        out += [o, o.qty, o.price, o.sku]
    out += list(ns['D'].values()) + ns['KEYS']
    return out


def _quiesce() -> None:
    # The JIT thread compiles concurrently (at threshold=1, everything that has run is queued) and its allocations
    # land in sys.getallocatedblocks(). Wait until the count holds still - the queue has drained - before measuring.
    deadline = time.monotonic() + 60
    prev = sys.getallocatedblocks()
    while time.monotonic() < deadline:
        time.sleep(0.25)
        cur = sys.getallocatedblocks()
        if abs(cur - prev) < 50:
            return
        prev = cur


def test_optimized_code_keeps_refcounts_balanced() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')

    ns: dict = {}
    exec(_SRC, ns)  # noqa: S102
    big = 10 ** 30
    ns['ORDERS'] = [ns['Order'](big + i % 3, big + 7, f'sku-{i}-{"x" * (i % 4)}') for i in range(64)]
    ns['ORDERS'][5].qty = -big  # one closed order
    ns['KEYS'] = [f'k{i}' for i in range(48)]
    ns['D'] = {k: f'v{k}' for k in ns['KEYS'][::2]}

    calls = [
        (ns['attr_sum'], (ns['ORDERS'],)),
        (ns['filter_map'], (ns['ORDERS'],)),
        (ns['method_sum'], (ns['ORDERS'],)),
        (ns['lookups'], (ns['D'], ns['KEYS'])),
        (ns['shuffle'], (ns['KEYS'][0], None)),
        (ns['shuffle'], (None, ns['KEYS'][1])),
    ]
    expected = [fn(*args) for fn, args in calls]

    install(threshold=1, specialize=True)
    try:
        def settled(fn: ta.Any) -> bool:
            # optimized, or a baseline compile with nothing to specialize on (no feedback sites -> never tiers up)
            md = get_compiled_metadata(fn) or {}
            return md.get('kind') == 'optimized' or (md.get('kind') == 'baseline' and 'feedback' not in md)

        deadline = time.monotonic() + 120
        while not all(settled(fn) for fn, _ in calls):
            assert time.monotonic() < deadline, [(fn.__name__, get_compiled_metadata(fn)) for fn, _ in calls]
            for fn, args in calls:
                fn(*args)
            time.sleep(0.01)

        tracked = _tracked(ns)
        results = [fn(*args) for fn, args in calls]
        _quiesce()
        before = [sys.getrefcount(o) for o in tracked]
        blocks_before = sys.getallocatedblocks()
        for _ in range(2000):
            results = [fn(*args) for fn, args in calls]
        blocks_after = sys.getallocatedblocks()
        after = [sys.getrefcount(o) for o in tracked]  # like `before`, with one round's results alive
        assert results == expected
    finally:
        shutdown()

    drift = [(repr(o)[:40], b, a) for o, b, a in zip(tracked, before, after) if a != b]
    assert not drift, drift

    # leaked temporaries (the big-int products, the result lists) are not in `tracked`: 2000 rounds of ~200 fresh
    # objects each would leave hundreds of thousands of blocks behind. Allow a little allocator noise.
    assert blocks_after - blocks_before < 2000, (blocks_before, blocks_after)
