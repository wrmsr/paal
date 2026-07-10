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
    deadline = time.monotonic() + 10.0
    while get_code_state(fn)['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.02)
    return get_code_state(fn)['state']


def _drive_tier_up(fn, *args) -> dict:  # noqa: ANN001, ANN002
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        for _ in range(10):
            fn(*args)
        md = get_compiled_metadata(fn)
        if md is not None and md.get('kind') == 'specialized':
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


def test_managed_dict_class_not_cached() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    class Dicty:  # a regular class: instances have __dict__, so an instance attr can shadow the method -> never cached
        def m(self):  # noqa: ANN202
            return 'class'

    def call_m(o):  # noqa: ANN001, ANN202
        return o.m()

    install(threshold=1, specialize=True)
    try:
        o = Dicty()
        for _ in range(3):
            call_m(o)
        assert _await_ready(call_m) == 'READY'
        md = _drive_tier_up(call_m, o)
        assert not md.get('method_cache'), 'a managed-dict class method must not be inline-cached'
        # and instance shadowing is respected (via the generic LOAD_ATTR)
        shadowed = Dicty()
        shadowed.m = lambda: 'instance'  # type: ignore[method-assign]
        assert call_m(shadowed) == 'instance'
        assert call_m(Dicty()) == 'class'
    finally:
        shutdown()
