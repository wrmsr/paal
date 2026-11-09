"""
Method-call inline cache. Under install(specialize=True), a monomorphic LOAD_ATTR method-form site on a *dict-less*
receiver type (a __slots__ class, no managed dict) tiers up to a guarded fast path: guard receiver type identity +
tp_version_tag, then push the cached (func, receiver-as-self) - skipping the attribute lookup AND the bound-method
allocation. A guard miss deopts to the generic LOAD_ATTR.

Correctness rests on two things, both tested here: dict-less types cannot have an instance attribute shadowing a class
method (so a type+version guard suffices), and reassigning the method bumps tp_version_tag so the guard fails. Managed-
dict types (regular classes) are deliberately left uncached, because there an instance attribute CAN shadow the method.
"""
import time

import pytest

from .. import _rt
from .. import get_code_state
from .. import get_compiled_metadata
from .. import install
from .. import shutdown


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _await_ready(fn) -> str:  # noqa: ANN001
    deadline = time.monotonic() + 60.0
    while get_code_state(fn)['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.02)
    return get_code_state(fn)['state']


def _drive_tier_up(fn, *args) -> dict:  # noqa: ANN001, ANN002
    deadline = time.monotonic() + 60.0
    while time.monotonic() < deadline:
        for _ in range(10):
            fn(*args)
        md = get_compiled_metadata(fn)
        if md is not None and md.get('kind') == 'optimized':
            return dict(md)
        time.sleep(0.02)
    return dict(get_compiled_metadata(fn) or {})


class _Vec:
    __slots__ = ('x', 'y')

    def __init__(self, x, y):  # noqa: ANN001, ANN204
        self.x = x
        self.y = y

    def norm2(self):  # noqa: ANN202
        return self.x * self.x + self.y * self.y

    def scaled(self, k):  # noqa: ANN001, ANN202
        return _Vec(self.x * k, self.y * k)


def test_slots_method_is_cached_and_correct() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def use(v):  # noqa: ANN001, ANN202
        return v.norm2()

    install(threshold=1, specialize=True)
    try:
        v = _Vec(3, 4)
        for _ in range(3):
            use(v)
        assert _await_ready(use) == 'READY'
        md = _drive_tier_up(use, v)
        assert md.get('method_cache'), 'a __slots__ method call should be inline-cached'
        # the fast path is correct across many receivers
        for i in range(100):
            assert use(_Vec(i, i)) == 2 * i * i
    finally:
        shutdown()


def test_chained_method_calls_cached() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def use(v, k):  # noqa: ANN001, ANN202
        return v.scaled(k).norm2()  # two method-form LOAD_ATTRs

    install(threshold=1, specialize=True)
    try:
        v = _Vec(1, 1)
        for _ in range(3):
            use(v, 2)
        assert _await_ready(use) == 'READY'
        md = _drive_tier_up(use, v, 2)
        assert len(md.get('method_cache') or {}) == 2
        assert use(_Vec(2, 3), 2) == (4 * 4 + 6 * 6)
    finally:
        shutdown()


def test_version_change_deopts() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    class Box:
        __slots__ = ('v',)

        def __init__(self, v):  # noqa: ANN001, ANN204
            self.v = v

        def get(self):  # noqa: ANN202
            return self.v

    def call_get(b):  # noqa: ANN001, ANN202
        return b.get()

    install(threshold=1, specialize=True)
    try:
        b = Box(7)
        for _ in range(3):
            call_get(b)
        assert _await_ready(call_get) == 'READY'
        assert _drive_tier_up(call_get, b).get('method_cache')
        assert call_get(b) == 7
        # reassigning the method bumps tp_version_tag -> the cache guard fails -> generic path picks up the new method.
        Box.get = lambda self: self.v * 100  # type: ignore[method-assign]
        assert call_get(Box(7)) == 700
    finally:
        shutdown()


def test_managed_dict_class_cached_and_shadowing_respected() -> None:
    # An ordinary class (instances have a __dict__, so an instance attribute CAN shadow the method) is cached with
    # CPython's LOAD_ATTR_METHOD_WITH_VALUES guards (docs/39): inline values valid + the type's shared keys at the
    # version taken with the name absent. Every way of shadowing must still be seen.
    if not _native():
        pytest.skip('no native backend for this arch')

    def make():  # noqa: ANN202
        class Dicty:
            def m(self):  # noqa: ANN202
                return 'class'

        return Dicty

    def call_m(o):  # noqa: ANN001, ANN202
        return o.m()

    install(threshold=1, specialize=True)
    try:
        dicty = make()
        o = dicty()
        for _ in range(3):
            call_m(o)
        assert _await_ready(call_m) == 'READY'
        md = _drive_tier_up(call_m, o)
        (entry,) = (md.get('method_cache') or {}).values()
        assert entry.guards_shadowing, 'an ordinary class gets the keys-version guard'
        assert call_m(dicty()) == 'class'

        shadowed = dicty()
        shadowed.m = lambda: 'instance'  # adds 'm' to the shared keys: their version resets, the guard misses
        assert call_m(shadowed) == 'instance'
        assert call_m(dicty()) == 'class'

        via_dict = dicty()
        via_dict.__dict__['m'] = lambda: 'via-dict'
        assert call_m(via_dict) == 'via-dict'

        replaced = dicty()
        replaced.__dict__ = {'m': lambda: 'replaced-dict'}  # inline values no longer valid
        assert call_m(replaced) == 'replaced-dict'

        dicty.m = lambda self: 'reassigned'  # type version bump
        assert call_m(dicty()) == 'reassigned'
    finally:
        shutdown()


def test_managed_dict_shadow_present_at_plan_time_is_not_cached() -> None:
    # if some instance already shadows the method when the caller tiers up, the name is in the shared keys: no cache
    if not _native():
        pytest.skip('no native backend for this arch')

    class Dicty:
        def m(self):  # noqa: ANN202
            return 'class'

    def call_m(o):  # noqa: ANN001, ANN202
        return o.m()

    early = Dicty()
    early.m = lambda: 'early'  # type: ignore[method-assign]
    install(threshold=1, specialize=True)
    try:
        o = Dicty()
        for _ in range(3):
            call_m(o)
        assert _await_ready(call_m) == 'READY'
        md = _drive_tier_up(call_m, o)
        assert not md.get('method_cache')
        assert call_m(early) == 'early'
        assert call_m(o) == 'class'
    finally:
        shutdown()


def test_builtin_method_descriptors_are_cached() -> None:
    # dict.get / list.append on builtin (dict-less) types: cached as the method descriptor, CPython's
    # LOAD_ATTR_METHOD_NO_DICT - the CALL vectorcalls the descriptor with self first, no bound method allocated.
    if not _native():
        pytest.skip('no native backend for this arch')

    class SubDict(dict):  # another type at the site: the guard misses, and its own get runs
        def get(self, k, default=None):  # noqa: ANN001, ANN202
            return ('sub', k)

    def run(d, keys, out):  # noqa: ANN001, ANN202
        n = 0
        for k in keys:
            v = d.get(k)
            if v is not None:
                out.append(v)
                n += 1
        return n

    d = {i: i * 2 for i in range(10)}
    install(threshold=1, specialize=True)
    try:
        md = _drive_tier_up(run, d, range(20), [])
        assert len(md.get('method_cache') or {}) == 2, md.get('method_cache')
        out: list = []
        assert run(d, range(20), out) == 10
        assert out == [i * 2 for i in range(10)]
        out = []
        assert run(SubDict(), [1, 2], out) == 2
        assert out == [('sub', 1), ('sub', 2)]
    finally:
        shutdown()


def test_two_receiver_classes_get_a_two_way_cache() -> None:
    # docs/43: a method-call site seeing two classes records both (two-type feedback) and gets a two-way cache, each
    # entry with its own guards; anything else - a third class, a reassigned method, a shadowing instance attribute, a
    # subclass - takes the generic path with the interpreter's answer.
    if not _native():
        pytest.skip('no native backend for this arch')
    from ..testing import drive_to_optimized  # noqa: PLC0415
    from ..testing import jit_session  # noqa: PLC0415

    class Sq:
        def __init__(self, s):  # noqa: ANN001
            self.s = s

        def area(self):  # noqa: ANN202
            return self.s * self.s

    class Rect:
        __slots__ = ('h', 'w')

        def __init__(self, w, h):  # noqa: ANN001
            self.w, self.h = w, h

        def area(self):  # noqa: ANN202
            return self.w * self.h

    class Tri:
        def area(self):  # noqa: ANN202
            return 'tri'

    def total(shapes):  # noqa: ANN001, ANN202
        out = []
        for sh in shapes:
            out.append(sh.area())
        return out

    shapes = [Sq(2), Rect(2, 3)] * 5
    with jit_session(threshold=1, specialize=True):
        for _ in range(60):  # both callees hot first: their feedback specializes both inlined arms
            Sq(2).area()
            Rect(2, 3).area()
        md = drive_to_optimized(total, shapes)
        deadline = time.monotonic() + 60
        while (md.get('inline_pending') or not md.get('inlined')) and time.monotonic() < deadline:
            for _ in range(50):
                total(shapes)
            md = get_compiled_metadata(total) or {}
        assert md.get('poly_method_cache'), {k: md.get(k) for k in ('method_cache', 'poly_method_cache')}
        assert md.get('inlined'), md  # both arms spliced (docs/43)
        assert total(shapes) == [4, 6] * 5
        big = 10 ** 30
        assert total([Sq(big), Rect(big, 2), Sq(3)]) == [big * big, big * 2, 9]  # each arm's body deopts
        assert total([Tri(), Sq(3)]) == ['tri', 9]

        class SubSq(Sq):
            def area(self):  # noqa: ANN202
                return 'sub'

        assert total([SubSq(1), Rect(1, 1)]) == ['sub', 1]

        shadowed = Sq(5)
        shadowed.area = lambda: 'instance'  # type: ignore[method-assign]
        assert total([shadowed, Sq(5)]) == ['instance', 25]

        Rect.area = lambda self: 'reassigned'  # type: ignore[method-assign]
        assert total([Rect(1, 2), Sq(1)]) == ['reassigned', 1]
