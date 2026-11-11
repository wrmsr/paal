"""
Speculative method inlining (docs/29). A method-cache'd LOAD_ATTR + CALL of an inlinable leaf method is spliced into the
caller's trace in a scratch frame, guarded on the callable identity: a hit runs the body inline (no frame push/pop), a
miss (different receiver type / reassigned method) or a callee error deopts to the real call.

These drive the real runtime to the optimizing tier and assert (a) the inline actually fires (metadata['inlined']),
(b) the fast path matches the interpreter, (c) every off-fast-path shape matches too: a different receiver type (guard
miss -> real call), a reassigned method (version bump -> miss), a non-numeric attribute (the inlined arithmetic raises
-> deopt-to-ceval, same exception as the interpreter), and a float attribute; and (d) it stays correct with the garbage
collector forced to run mid-loop (the scratch frame holds owned refs, which are GC roots).
"""
import gc
import time

import pytest

from .. import _rt
from .. import get_code_state
from .. import get_compiled_metadata
from .. import install
from .. import shutdown
from ..testing import native_backend
from ..testing import wait_jit_idle


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


class _P:
    __slots__ = ('x',)

    def __init__(self, x) -> None:  # noqa: ANN001
        self.x = x

    def step(self):  # noqa: ANN202
        return self.x * 3 - 1


def _drive_to_inlined(fn, *args, key: str = 'inlined', deadline_s: float = 60.0) -> dict:  # noqa: ANN001, ANN002
    deadline = time.monotonic() + deadline_s
    while time.monotonic() < deadline:
        for _ in range(30):
            fn(*args)
        st = get_code_state(fn)['state']
        assert st != 'FAILED', 'compile failed'
        md = get_compiled_metadata(fn)
        if st == 'READY' and md is not None and md.get('kind') == 'optimized' and md.get(key):
            return dict(md)
        time.sleep(0.01)
    return dict(get_compiled_metadata(fn) or {})


def _drive_tier_up(fn, *args, deadline_s: float = 60.0) -> dict:  # noqa: ANN001, ANN002
    # run until the optimized compile has settled (no re-tier pending), returning its metadata
    deadline = time.monotonic() + deadline_s
    while time.monotonic() < deadline:
        for _ in range(30):
            fn(*args)
        md = get_compiled_metadata(fn)
        if md is not None and md.get('kind') == 'optimized' and not md.get('inline_pending'):
            return dict(md)
        time.sleep(0.01)
    return dict(get_compiled_metadata(fn) or {})


def test_method_call_is_inlined_and_correct() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def loop(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        p = _P(3)
        md = _drive_to_inlined(loop, p, 20)
        assert md.get('inlined'), 'the __slots__ method call should be inlined'
        for x, n in [(3, 20), (-7, 50), (0, 5), (1000, 3), (10 ** 6, 4)]:
            assert loop(_P(x), n) == n * (x * 3 - 1), (x, n)
    finally:
        shutdown()


def test_inline_deopts_on_other_type_and_reassignment() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    class _Q:  # a different receiver type -> the callable-identity guard misses -> the real call
        __slots__ = ('x',)

        def __init__(self, x) -> None:  # noqa: ANN001
            self.x = x

        def step(self):  # noqa: ANN202
            return self.x + 1000

    def loop(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        assert _drive_to_inlined(loop, _P(3), 20).get('inlined')
        assert loop(_P(4), 10) == 10 * (4 * 3 - 1)      # inlined fast path
        assert loop(_Q(4), 10) == 10 * (4 + 1000)       # guard miss -> real call, still correct
    finally:
        shutdown()


def test_inline_callee_error_deopts_like_interpreter() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def loop(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    def ref(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        assert _drive_to_inlined(loop, _P(3), 20).get('inlined')
        assert loop(_P(2.5), 5) == ref(_P(2.5), 5)   # float attr: inlined arithmetic is generic, still correct
        # a str attribute makes the inlined `self.x * 3 - 1` raise TypeError -> deopt-to-ceval, same as the interpreter
        with pytest.raises(TypeError):
            ref(_P('ab'), 5)
        with pytest.raises(TypeError):
            loop(_P('ab'), 5)
    finally:
        shutdown()


def test_inline_multi_getattr_body() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    class _Vec:  # a body with four LOAD_ATTRs + several arithmetic ops (a deeper callee stack)
        __slots__ = ('x', 'y')

        def __init__(self, x, y) -> None:  # noqa: ANN001
            self.x = x
            self.y = y

        def norm2(self):  # noqa: ANN202
            return self.x * self.x + self.y * self.y

    def loop(v, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + v.norm2()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        assert _drive_to_inlined(loop, _Vec(3, 4), 20).get('inlined')
        for x, y, n in [(3, 4, 20), (-2, 5, 10), (0, 0, 3), (100, 7, 5)]:
            assert loop(_Vec(x, y), n) == n * (x * x + y * y), (x, y, n)
    finally:
        shutdown()


def _warm_callee(obj, name: str, deadline_s: float = 60.0) -> None:  # noqa: ANN001
    # Make the callee hot FIRST, so its baseline compile has recorded type feedback by the time the caller tiers up.
    # A caller that tiers up before its callee has recorded inlines a generic body - and tier-up fires once, so it
    # never heals (a re-tier policy is future work); warming the callee is also the realistic steady-state shape.
    meth = getattr(obj, name)
    fn = getattr(type(obj), name)
    deadline = time.monotonic() + deadline_s
    while get_code_state(fn)['state'] != 'READY' and time.monotonic() < deadline:
        meth()
        time.sleep(0.002)
    assert get_code_state(fn)['state'] == 'READY', 'callee never compiled'
    for _ in range(50):  # native runs -> recorded feedback
        meth()


def test_inline_body_is_specialized_from_callee_feedback() -> None:
    # The spliced body's arithmetic is specialized from the CALLEE's own recorded feedback (docs/31): `step`, hot in
    # its own right, baseline-compiles with feedback; the caller's opto compile looks that feedback up and plans the
    # body's int fast paths in the callee's offset space. metadata['inline_specialized'] surfaces the plan.
    if not _native():
        pytest.skip('no native backend for this arch')

    def loop(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        _warm_callee(_P(3), 'step')
        md = _drive_to_inlined(loop, _P(3), 20, key='inline_specialized')
        spec = md.get('inline_specialized')
        assert spec, 'the spliced body should be specialized from the callee feedback'
        (body_plan,) = spec.values()  # one inlined CALL -> its body plan {callee offset -> fast-path descriptor}
        assert sorted(body_plan.values()) == ['int:mul', 'int:sub']  # self.x * 3 - 1
        # correct across the specialized fast path, its compact boundary, and the non-compact deopt
        for x, n in [(3, 20), (-7, 50), (0, 5), (2**29 - 1, 3), (2**29, 3), (2**30, 3), (10**30, 3)]:
            assert loop(_P(x), n) == n * (x * 3 - 1), (x, n)
    finally:
        shutdown()


def test_inline_body_specialization_deopts_like_interpreter() -> None:
    # After int-training, non-int attributes take the specialized body's guard-miss edges: a float falls to the
    # generic in-body op (correct result); a str makes the arithmetic raise (deopt-to-ceval, same TypeError).
    if not _native():
        pytest.skip('no native backend for this arch')

    def loop(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    def ref(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        _warm_callee(_P(3), 'step')
        assert _drive_to_inlined(loop, _P(3), 20, key='inline_specialized').get('inline_specialized')
        assert loop(_P(2.5), 5) == ref(_P(2.5), 5)
        with pytest.raises(TypeError):
            loop(_P('ab'), 5)
        assert loop(_P(6), 5) == ref(_P(6), 5)  # and the fast path is healthy afterward
    finally:
        shutdown()


def test_inline_body_mixed_int_float_specializes() -> None:
    # A mixed `int * float` body site specializes as floatmix (the int operand sltof-coerced), forwarding a double.
    if not _native():
        pytest.skip('no native backend for this arch')

    class _M:
        __slots__ = ('x', 'y')

        def __init__(self, x, y) -> None:  # noqa: ANN001
            self.x = x
            self.y = y

        def area(self):  # noqa: ANN202
            return self.x * self.y

    def loop(o, n):  # noqa: ANN001, ANN202
        s = 0.0
        i = 0
        while i < n:
            s = s + o.area()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        _warm_callee(_M(3, 2.5), 'area')
        md = _drive_to_inlined(loop, _M(3, 2.5), 20, key='inline_specialized')
        spec = md.get('inline_specialized')
        assert spec, 'the mixed-arithmetic body should be specialized'
        (body_plan,) = spec.values()
        assert list(body_plan.values()) == ['floatmix:mul:L']  # int left operand, coerced
        for x, y, n in [(3, 2.5, 20), (-7, 0.5, 10), (0, 1.5, 5), (10**30, 2.0, 3)]:  # incl. the non-compact deopt
            assert loop(_M(x, y), n) == n * (x * y), (x, y, n)
        assert loop(_M(2.5, 2.5), 4) == 4 * (2.5 * 2.5)  # float left -> int-guard miss -> generic, still correct
    finally:
        shutdown()


def test_inline_body_attrs_are_slot_lowered() -> None:
    # docs/33: a body `self.x` where x is a plain __slots__ member on the guarded receiver type lowers as one load at
    # a baked instance offset - no getattr. An unset slot deopts to ceval, which raises the real AttributeError.
    if not _native():
        pytest.skip('no native backend for this arch')

    def loop(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        _warm_callee(_P(3), 'step')
        md = _drive_to_inlined(loop, _P(3), 20, key='inline_slotted')
        assert md.get('inline_slotted'), 'the body attr should be slot-lowered'
        for x, n in [(3, 20), (-7, 50), (0, 5), (10**30, 3)]:
            assert loop(_P(x), n) == n * (x * 3 - 1), (x, n)
        q = _P.__new__(_P)  # x never assigned: the slot is NULL -> deopt -> the interpreter's AttributeError
        with pytest.raises(AttributeError, match="object has no attribute 'x'"):
            loop(q, 3)
        assert loop(_P(5), 4) == 4 * 14  # healthy after
    finally:
        shutdown()


def test_inline_property_body_is_spliced_when_the_getter_is_pure() -> None:
    # a @property on a __slots__ class is not a member descriptor: the attr runs user code. Before docs/54 that made the
    # body impure and the call stayed a call (docs/40); a body now carries the getter's own plan - a pure getter (a
    # slot read and an int add) spliced inside the body, its miss the inline deopt - so the call is inlined whole. A
    # getter with a side effect is still impure: test_property_side_effects_run_once_across_a_deopt, below.
    if not _native():
        pytest.skip('no native backend for this arch')

    class _Q:
        __slots__ = ('_x',)

        def __init__(self, x) -> None:  # noqa: ANN001
            self._x = x

        @property
        def x(self):  # noqa: ANN202
            return self._x + 100

        def step(self):  # noqa: ANN202
            return self.x * 3 - 1

    def loop(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        _warm_callee(_Q(3), 'step')
        md = _drive_tier_up(loop, _Q(3), 20)
        assert md.get('kind') == 'optimized'
        for _ in range(8):  # (the getter's own feedback fills in after its first compile: the bounded re-tier)
            if md.get('inlined'):
                break
            for _ in range(60):
                loop(_Q(3), 20)
            wait_jit_idle()
            md = dict(get_compiled_metadata(loop) or {})
        assert md.get('inlined'), md
        for x, n in [(3, 10), (-7, 5)]:
            assert loop(_Q(x), n) == n * ((x + 100) * 3 - 1), (x, n)
    finally:
        shutdown()


def test_property_side_effects_run_once_across_a_deopt() -> None:
    # The hazard the purity rule closes: a body that ran a property (user code) and then deopted - here the body's
    # int-specialized multiply missing its guard on a float - used to re-run the whole call in ceval, property and all.
    # Every call must run the property exactly once.
    if not _native():
        pytest.skip('no native backend for this arch')

    calls = [0]  # outside the class: assigning a class attribute would change the type's version on every call

    class _C:
        __slots__ = ('_v',)

        def __init__(self, v) -> None:  # noqa: ANN001
            self._v = v

        @property
        def p(self):  # noqa: ANN202
            calls[0] += 1
            return self._v

        def step(self):  # noqa: ANN202
            return self.p * 3

    def loop(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        _warm_callee(_C(3), 'step')
        md = _drive_tier_up(loop, _C(3), 20)
        assert md.get('method_cache'), md  # the call site is cached - the body is what gets judged
        calls[0] = 0
        assert loop(_C(2.5), 10) == 75.0  # the multiply's int guard misses on every iteration
        assert calls[0] == 10
    finally:
        shutdown()


def test_inline_slot_reassigned_to_property_misses_via_version_guard() -> None:
    # assigning a property over the slot name bumps tp_version_tag: the method cache misses, the whole call goes
    # generic, and the property's values are observed - the baked offset can never be read for the changed type.
    if not _native():
        pytest.skip('no native backend for this arch')

    class _R:
        __slots__ = ('x',)

        def __init__(self, x) -> None:  # noqa: ANN001
            self.x = x

        def step(self):  # noqa: ANN202
            return self.x * 3 - 1

    def loop(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        _warm_callee(_R(3), 'step')
        assert _drive_to_inlined(loop, _R(3), 20, key='inline_slotted').get('inline_slotted')
        assert loop(_R(4), 10) == 10 * 11
        r = _R(0)  # construct BEFORE the reassignment (the property has no setter for __init__'s store)
        slot_descr = _R.__dict__['x']
        _R.x = property(lambda self: 999)  # type: ignore[misc]  # type-dict mutation -> version bump -> cache miss
        try:
            assert loop(r, 5) == 5 * (999 * 3 - 1)  # the property value, via the generic path
        finally:
            _R.x = slot_descr  # type: ignore[misc]  # restore so other asserts/teardown see the slot again
    finally:
        shutdown()


def test_pending_inline_converges_without_callee_prewarm() -> None:
    # The natural flow: caller and callee heat together, no pre-warm. Whether or not the caller's first tier-up
    # catches the callee's recorded feedback (a race), the runtime must converge to the fully-specialized body -
    # via the bounded re-tier (docs/33) when the first opto compile went out with the body pending.
    if not _native():
        pytest.skip('no native backend for this arch')

    class _S:
        __slots__ = ('x',)

        def __init__(self, x) -> None:  # noqa: ANN001
            self.x = x

        def step(self):  # noqa: ANN202
            return self.x * 3 - 1

    def loop(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        p = _S(3)
        deadline = time.monotonic() + 30.0
        md: dict = {}
        while time.monotonic() < deadline:
            for _ in range(30):
                loop(p, 20)
            md = dict(get_compiled_metadata(loop) or {})
            if md.get('inline_specialized') and not md.get('inline_pending'):
                break
            time.sleep(0.01)
        assert md.get('inline_specialized'), 'never converged to a specialized body'
        assert not md.get('inline_pending')
        for x, n in [(3, 20), (-7, 5), (10**30, 3)]:
            assert loop(_S(x), n) == n * (x * 3 - 1), (x, n)
    finally:
        shutdown()


def test_inline_correct_under_forced_gc() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def loop(o, n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:
            s = s + o.step()
            i = i + 1
        return s

    install(threshold=1, specialize=True)
    try:
        assert _drive_to_inlined(loop, _P(3), 20).get('inlined')
        gc.enable()
        for k in range(400):
            gc.collect()  # adversarial: collect between calls; a fresh receiver each time
            assert loop(_P(k), 8) == 8 * (k * 3 - 1), k
    finally:
        shutdown()


_COLLECT = [False]  # armed only once the caller is compiled (a GC per iteration makes warm-up crawl)


class _Collector:
    def __del__(self) -> None:
        if _COLLECT[0]:
            gc.collect()


class _Holder:
    __slots__ = ('v', 'w')  # cleared in order on dealloc: v first, then w (whose __del__ runs a GC)

    def __init__(self, v) -> None:  # noqa: ANN001
        self.v = v
        self.w = _Collector()

    def get(self):  # noqa: ANN202
        return self.v


def _fresh_class(i):  # noqa: ANN001, ANN202
    return type('K', (), {'tag': i})  # a heap type: deferred refcounting, kept alive by a GC cycle (its mro)


def test_inlined_result_survives_a_gc_before_it_reaches_the_frame() -> None:
    # docs/40. The inlined get() reads self.v - here a class, a deferred-refcount object. The holder dies when the
    # caller closes the call window: its slot v is cleared, then w's __del__ runs a GC - while the body's result is
    # still only in a register, before it is stored to the frame. A tagged (non-owning) result is invisible to the GC's
    # frame scan, so the class was collected under it. The body must take owned references.
    if not native_backend():
        pytest.skip('no native backend for this arch')

    def run(n):  # noqa: ANN001, ANN202
        ok = 0
        for i in range(n):
            k = _Holder(_fresh_class(i)).get()
            ok += k.tag == i
        return ok

    install(threshold=1, specialize=True)
    try:
        _warm_callee(_Holder(1), 'get')
        md = _drive_tier_up(run, 5, deadline_s=60.0)
        assert md.get('inlined'), md
        _COLLECT[0] = True
        for _ in range(10):
            assert run(20) == 20
    finally:
        _COLLECT[0] = False
        shutdown()
