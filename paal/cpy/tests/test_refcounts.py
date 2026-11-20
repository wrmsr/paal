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

from ... import get_code_state
from ... import get_compiled_metadata
from ... import install
from ... import shutdown
from ...runtime import _RUNTIME
from ...testing import native_backend
from ...testing import settle_jit
from ...testing import wait_jit_idle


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
        workload = [fn for fn, _ in calls] + [ns['Order'].total, ns['Order'].is_open]
        results = expected

        def batch() -> None:
            nonlocal results
            for _ in range(200):
                results = [fn(*args) for fn, args in calls]

        # Past the storms. These workloads' big ints are not what their int sites were specialized for: each such
        # site deopts sixty-four times, is despecialized by a recompile, and only then does the next one start - two
        # sites each in attr_sum and method_sum, a third of a thousand deopts and five recompiles in all, each
        # landing whenever the compile thread gets to it. A fixed warm-up was past them on a quiet machine only.
        settle_jit(batch, workload)

        def attached() -> list[tuple[int, int]]:
            # which compile each workload function is running, and how many it has had replaced
            return [(id(get_compiled_metadata(f)), get_code_state(f)['retired']) for f in workload]

        windows: list[dict] = []  # (said on a failure: what was compiled while the counts were taken)
        for _ in range(6):
            # a window no compile lands in: a deopt storm's recompile or a re-tier (docs/50, 53) landing inside it
            # pins its plan's objects - the function behind a method cache, a class - and the retired compile keeps
            # its pins until the code dies (docs/49); that is a plan's reference, not a leak of the generated code
            wait_jit_idle(timeout=60)
            _quiesce()
            compiles = _RUNTIME.compiles
            running = attached()
            before = [sys.getrefcount(o) for o in tracked]
            grown = []
            for _ in range(2):  # two windows: a leak grows both, a one-off allocation elsewhere only one
                blocks_before = sys.getallocatedblocks()
                for _ in range(2000):
                    results = [fn(*args) for fn, args in calls]
                grown.append(sys.getallocatedblocks() - blocks_before)
            after = [sys.getrefcount(o) for o in tracked]  # like `before`, with one round's results alive
            wait_jit_idle(timeout=60)
            # (a compile already under way when the window opened is in neither count: what is attached says)
            recompiled = attached() != running
            windows.append({
                'compiles': _RUNTIME.compiles - compiles,
                'workload_recompiled': recompiled,
                'drifted': sum(1 for b, a in zip(before, after) if a != b),
            })
            if _RUNTIME.compiles == compiles and not recompiled:
                break
        else:
            # every window had a compile in it. One that recompiled the workload itself says nothing either way
            # about the generated code's counts (see above): that is no leak found, and no balance shown.
            assert not recompiled, f'no window without a recompile of the workload in it: {windows}'
        assert results == expected
    finally:
        shutdown()

    drift = [(repr(o)[:40], b, a) for o, b, a in zip(tracked, before, after) if a != b]
    assert not drift, (drift, windows)

    # leaked temporaries (the big-int products, the result lists) are not in `tracked`: 2000 rounds of ~200 fresh
    # objects each would leave hundreds of thousands of blocks behind. Allow a little allocator noise.
    assert min(grown) < 2000, grown


_SRC2 = """
class Pt:
    def __init__(self, a, b):
        self.a = a
        self.b = b
        self.note = None

class V:
    __slots__ = ('a', 'b')
    def __init__(self, a, b):
        self.a = a
        self.b = b

class Sq:
    def __init__(self, s):
        self.s = s
    def area(self):
        return self.s

class Rect:
    def __init__(self, w):
        self.w = w
    def area(self):
        return self.w

def leaf(x):
    return x + 1

def wrap(x):
    return [x]

def build(xs):
    out = []
    for x in xs:
        out.append(Pt(x, BIG))
    return len(out)

def inlined_and_deopting(xs):
    t = 0
    for x in xs:
        t = t + leaf(x)          # inlined, specialized for small ints: a big int takes the body's deopt
    return t

def direct_calls(xs):
    n = 0
    for x in xs:
        n += len(wrap(x))        # a direct (non-inlined) call and a C call on its result
    return n

def stores(pts, vs, labels):
    i = 0
    for p in pts:
        p.note = labels[i % 4]   # STORE_ATTR_INSTANCE_VALUE: old values released
        i += 1
    for v in vs:
        v.b = labels[i % 4]      # STORE_ATTR_SLOT
        i += 1
    return i

def c_calls(labels):
    n = 0
    for s in labels:
        if isinstance(s, str) and s.upper() != s:
            n += len(s)
    return n

def poly_methods(shapes):
    t = 0
    for sh in shapes:
        t = t + sh.area()        # two receiver classes: the uncached method load, then the direct call
    return t

def iterate(tup, n):
    t = 0
    for x in tup:
        t = t + x
    for i in range(n):
        t = t + i
    return t
"""


def test_todays_paths_keep_refcounts_balanced() -> None:
    # docs/42-43: cached globals, direct and inlined calls (with deopts), class instantiation, C-function calls,
    # attribute stores, uncached method loads, inline iteration - the objects each touches must not drift
    if not native_backend():
        pytest.skip('no native backend for this arch')
    from ...baseline.engine import _RETIER_THRESHOLD  # noqa: PLC0415
    from ...runtime import _RUNTIME  # noqa: PLC0415
    from ...testing import drive_to_optimized  # noqa: PLC0415
    from ...testing import jit_session  # noqa: PLC0415
    from ...testing import wait_jit_idle  # noqa: PLC0415

    ns: dict = {}
    exec(_SRC2, ns)  # noqa: S102
    big = 10 ** 30
    ns['BIG'] = big
    xs = [1, 2, big, 3, big + 1]
    labels = [f'label-{i}' for i in range(4)]
    pts = [ns['Pt'](i, big) for i in range(8)]
    vs = [ns['V'](i, big) for i in range(8)]
    shapes = [ns['Sq'](big + i) if i % 2 else ns['Rect'](big - i) for i in range(10)]
    tup = (big, 1, big + 2)
    calls = [
        (ns['build'], (xs,)),
        (ns['inlined_and_deopting'], (xs,)),
        (ns['direct_calls'], (labels,)),
        (ns['stores'], (pts, vs, labels)),
        (ns['c_calls'], (labels,)),
        (ns['poly_methods'], (shapes,)),
        (ns['iterate'], (tup, 300)),
    ]
    expected = [fn(*args) for fn, args in calls]

    with jit_session(threshold=1, specialize=True):
        for _ in range(60):
            ns['leaf'](1)
            ns['wrap'](1)
        for fn, args in calls:
            drive_to_optimized(fn, *args)
        # let the bounded re-tiers land before the window (docs/33: an optimized caller whose inlined callee had not
        # recorded yet recompiles once, after _RETIER_THRESHOLD more calls). A recompile inside the window would show
        # as drift: the new compile's metadata keeps its classes alive, and the replaced one is retained with the code
        # object (docs/49) - by design, not a leak of these paths.
        for _ in range(40):  # until a whole pass compiles nothing (the re-tiers back off, docs/50)
            before_compiles = _RUNTIME.compiles
            for _ in range(_RETIER_THRESHOLD + 16):
                for fn, args in calls:
                    fn(*args)
            wait_jit_idle()
            if _RUNTIME.compiles == before_compiles:
                break
        tracked: list[object] = [
            big, *xs, *labels, *pts, *vs, *shapes, tup, *tup, ns['Pt'], ns['V'], ns['Sq'], ns['Rect'], ns['leaf'],
            ns['wrap'], ns['Sq'].area, ns['Rect'].area,
        ]
        results = [fn(*args) for fn, args in calls]
        _quiesce()
        before = [sys.getrefcount(o) for o in tracked]
        blocks_before = sys.getallocatedblocks()
        for _ in range(1000):
            results = [fn(*args) for fn, args in calls]
        blocks_after = sys.getallocatedblocks()
        after = [sys.getrefcount(o) for o in tracked]
        assert results == expected

    drift = [(repr(o)[:40], b, a) for o, b, a in zip(tracked, before, after) if a != b]
    assert not drift, drift
    assert blocks_after - blocks_before < 2000, (blocks_before, blocks_after)
