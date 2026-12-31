# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Tests for:
- StoreListInt (`STORE_SUBSCR` on exact `list[int]`: positive & negative indices, unboxed/boxed/mortal values,
  overwriting objects with `__del__`, out-of-bounds IndexError, list subclass / dict fallback, spliced callee
  bodies, guard preservation across stores, and arm64 cross-lowering).
- Null-safe `_own` (`paal_sr_xnew`) when a spliced call whose `LOAD_ATTR` pushed `(plain_func, NULL)` takes a cold
  way-out.
- HirEngine `_waiting` callee-wakeup map: wakes an outer caller held back on an unprofiled callee as soon as that
  callee finishes optimizing, without waiting for `RETIER_AFTER` more calls to the caller.
"""
import gc
import sys
import typing as ta

from ... import _rt
from ... import get_compiled_metadata
from ...targets import Target
from ...testing import wait_jit_idle
from ...utils import dataclasses as dc
from ..runtime.compiling import generate
from ..runtime.compiling import made_from
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


class _SubList(list):
    def __init__(self, items: ta.Sequence[object]) -> None:
        super().__init__(items)
        self.writes: list[tuple[int, object]] = []

    def __setitem__(self, index: ta.Any, value: ta.Any) -> None:
        self.writes.append((index, value))
        super().__setitem__(index, value)


class _Finalizer:
    log: ta.ClassVar[list[int]] = []

    def __init__(self, tag: int) -> None:
        self.tag = tag

    def __del__(self) -> None:
        _Finalizer.log.append(self.tag)


class _FramePeekFinalizer:
    seen: ta.ClassVar[list[object]] = []

    def __init__(self, tag: int) -> None:
        self.tag = tag

    def __del__(self) -> None:
        f = sys._getframe(1)  # noqa: SLF001
        _FramePeekFinalizer.seen.append((self.tag, f.f_locals.get('marker')))


def _put_in_list(xs: list[object], idx: int, val: object) -> list[object]:
    xs[idx] = val
    return xs


def _fill_loop(xs: list[int], n: int) -> list[int]:
    for i in range(n):
        xs[i] = i * 3 + 1
    return xs


def test_store_list_int_correctness_and_ir() -> None:
    def store_basic(xs: ta.Any, idx: int, val: object) -> object:
        xs[idx] = val
        return xs[idx]

    def store_neg_and_two(xs: list[object], a: int, b: object) -> list[object]:
        xs[0] = a + 10
        xs[-1] = b
        return xs

    def store_loop(n: int) -> list[int]:
        xs = [0] * n
        for i in range(n):
            xs[i] = i * 2 + 1
        return xs

    def store_mortal_and_float(xs: list[object], idx: int, x: float) -> list[object]:
        xs[idx] = [x, x + 1.5]
        xs[-1] = x + 2.5
        return xs

    def store_self_alias(xs: list[object]) -> bool:
        xs[0] = xs
        same = xs[0] is xs
        xs[0] = None
        return same

    def store_via_spliced(xs: list[object], idx: int, val: object) -> list[object]:
        return _put_in_list(xs, idx, val)

    def store_via_spliced_loop(n: int) -> list[int]:
        return _fill_loop([0] * n, n)

    check(
        store_basic,
        [lambda: ([1, 2, 3], 1, 99), lambda: ([1, 2, 3], -1, [10, 20])],
        [
            lambda: ([1, 2, 3], 5, 0),
            lambda: ([1, 2, 3], -4, 0),
            lambda: (_SubList([1, 2, 3]), 1, 42),
            lambda: ({0: 'a', 1: 'b'}, 1, 'z'),
        ],
    )
    check(
        store_neg_and_two,
        [lambda: ([1, 2, 3], 5, 'ok'), lambda: (['a', 'b'], 7, [1, 2])],
        [lambda: ([], 1, 'x')],
    )
    check(store_loop, [(5,), (0,), (12,)])
    check(store_mortal_and_float, [lambda: ([None, None, None], 0, 1.5), lambda: ([1, 2, 3], 1, 2.25)])
    check(store_self_alias, [lambda: ([0, 1],)])
    check(
        store_via_spliced,
        [lambda: ([1, 2, 3], 0, 'x'), lambda: ([1, 2, 3], -1, [9])],
        [lambda: ([1, 2], 9, 'bad')],
    )
    check(store_via_spliced_loop, [(6,), (0,)])

    with hir_session(direct_entries=True, fresh=True):
        drive(store_basic, [lambda: ([1, 2, 3], 1, 99)])
        g_basic = graph_of(store_basic)
        assert 'StoreListInt' in g_basic, g_basic
        assert 'Generic STORE_SUBSCR' not in g_basic and 'Leaf STORE_SUBSCR' not in g_basic, g_basic

        # SubList fallback actually triggers custom __setitem__.
        sub = _SubList([10, 20, 30])
        assert store_basic(sub, 1, 77) == 77
        assert sub.writes == [(1, 77)]

        # GuardType(list) is preserved across a StoreListInt + non-finalizer/second StoreListInt.
        drive(store_neg_and_two, [lambda: ([1, 2, 3], 5, 'ok')])
        g_two = graph_of(store_neg_and_two)
        assert g_two.count('StoreListInt') == 2, g_two
        assert 'Generic STORE_SUBSCR' not in g_two and 'Leaf STORE_SUBSCR' not in g_two, g_two

        # Spliced callee with StoreListInt (straight-line and in-loop).
        drive(_put_in_list, [lambda: ([1, 2, 3], 0, 'x')])
        drive(store_via_spliced, [lambda: ([1, 2, 3], 0, 'x')])
        g_sp = graph_of(store_via_spliced)
        assert ' in _put_in_list@' in g_sp and 'StoreListInt' in g_sp, g_sp

        drive(_fill_loop, [lambda: ([0, 0, 0], 3)])
        g_fl = graph_of(_fill_loop)
        assert 'StoreListInt' in g_fl and 'Generic STORE_SUBSCR' not in g_fl, g_fl
        drive(store_via_spliced_loop, [(4,)])
        assert store_via_spliced_loop(4) == [1, 4, 7, 10]

        # Cross-lowering to arm64 succeeds cleanly.
        md = get_compiled_metadata(store_neg_and_two)
        assert md is not None
        _rt.set_thread_disabled(True)
        try:
            arm_gen = generate(store_neg_and_two.__code__, made_from(md), target=Target('arm64', 'linux'))
        finally:
            _rt.set_thread_disabled(False)
        assert len(arm_gen.machine) > 0


def test_store_list_int_finalizer_and_frame_inspection() -> None:
    def overwrite_fin(xs: list[object], idx: int, val: object) -> int:
        marker = 123
        xs[idx] = val
        return marker

    def overwrite_in_spliced(xs: list[object], idx: int, val: object) -> list[object]:
        return _put_in_list(xs, idx, val)

    with hir_session(direct_entries=True, fresh=True):
        drive(overwrite_fin, [lambda: ([0, 1], 0, 2)])
        assert 'StoreListInt' in graph_of(overwrite_fin)

        _Finalizer.log.clear()
        xs: list[object] = [_Finalizer(11), _Finalizer(22)]
        assert overwrite_fin(xs, 0, 'done') == 123
        assert _Finalizer.log == [11]
        assert overwrite_fin(xs, -1, 'done2') == 123
        assert _Finalizer.log == [11, 22]

        # Frame-inspecting __del__ sees exact frame state and triggers observed fallback safely.
        _FramePeekFinalizer.seen.clear()
        xs2: list[object] = [_FramePeekFinalizer(7)]
        assert overwrite_fin(xs2, 0, 'after') == 123
        assert _FramePeekFinalizer.seen == [(7, 123)]

        # Spliced body defers release of overwritten element until after body returns.
        drive(_put_in_list, [lambda: ([0, 1], 0, 2)])
        drive(overwrite_in_spliced, [lambda: ([0, 1], 0, 2)])
        assert 'StoreListInt' in graph_of(overwrite_in_spliced)
        _Finalizer.log.clear()
        xs3: list[object] = [_Finalizer(99)]
        overwrite_in_spliced(xs3, 0, 'replaced')
        assert _Finalizer.log == [99]


##


def _target_fn_a(x: object) -> int:
    if isinstance(x, int):
        return x + 1
    return -1


def _target_fn_b(x: object) -> int:
    if isinstance(x, int):
        return x + 10
    return -2


@dc.dataclass
class _TargetHolder:
    fn: ta.Callable[[object], int]


def test_polymorphic_attr_func_spliced_way_out_with_null_self() -> None:
    """
    Regression test for ll_sr_new(0x0) crash in `_Rega.rega`: `LOAD_ATTR` with method bit set on an instance
    holding a plain function attribute pushes `(func, NULL)` where the `NULL` slot is not a static `Null` op.
    When the spliced callee takes a cold way-out (`not callee.done`), `_own()` must handle runtime `PyStackRef_NULL`.
    """

    def dispatch(holder: _TargetHolder, x: object) -> int:
        return holder.fn(x)

    t_a = _TargetHolder(_target_fn_a)
    t_b = _TargetHolder(_target_fn_b)

    with hir_session(direct_entries=True, fresh=True):
        drive(_target_fn_a, [(1,), (2,)])
        drive(_target_fn_b, [(1,), (2,)])
        drive(dispatch, [(t_a, 1), (t_b, 2)])
        # Trigger guard miss inside the spliced callee (x is str, not profiled int) -> cold way-out calls _own!
        assert dispatch(t_a, 'miss') == -1
        assert dispatch(t_b, 'miss') == -2
        assert dispatch(t_a, 5) == 6
        assert dispatch(t_b, 5) == 15


##


def _waiting_inner(xs: list[int]) -> int:
    return xs[0] * 3 + 1


def test_waiting_wakes_outer_caller_when_callee_optimizes() -> None:
    """
    An outer caller compiled to `hir` before its callee has profiled records `held_back > 0` and registers in
    `HirEngine._waiting`. When the callee later finishes its optimizing compile, `_waiting` wakes the caller via
    `request_tier_up` immediately - even if the caller is never called `RETIER_AFTER` (64) more times.
    """

    def outer(xs: list[int], flag: bool) -> int:
        if flag:
            return _waiting_inner(xs)
        return len(xs)

    with hir_session(threshold=4, compile_workers=1, direct_entries=True):
        # 1. Reach hir_first on `outer` with flag=False so `_waiting_inner` is untouched.
        for _ in range(10):
            assert outer([5], False) == 1
        wait_jit_idle()
        assert (get_compiled_metadata(outer) or {}).get('kind') == 'hir_first'
        assert get_compiled_metadata(_waiting_inner) is None

        # 2. Record `_waiting_inner` ONCE in `outer`'s hir_first profile (called 1x < threshold=4 -> uncompiled).
        assert outer([5], True) == 16
        wait_jit_idle()
        assert get_compiled_metadata(_waiting_inner) is None

        # 3. Promote `outer` to `hir` while `_waiting_inner` is still uncompiled -> `held_back >= 1`, waits on it.
        for _ in range(80):
            assert outer([5], False) == 1
        wait_jit_idle()
        md_before = get_compiled_metadata(outer)
        assert md_before is not None and md_before.get('kind') == 'hir', md_before
        assert get_compiled_metadata(_waiting_inner) is None
        assert md_before.get('held_back', 0) >= 1, md_before
        g_before = graph_of(outer)
        assert ' in _waiting_inner@' not in g_before and 'Item list' not in g_before, g_before

        # 4. Warm ONLY `_waiting_inner` directly (ZERO more calls to `outer`!).
        for _ in range(10):
            for i in range(20):
                assert _waiting_inner([i]) == i * 3 + 1
            wait_jit_idle()
            md_inner = get_compiled_metadata(_waiting_inner)
            if md_inner is not None and md_inner.get('kind') == 'hir':
                break
        wait_jit_idle()
        md_inner = get_compiled_metadata(_waiting_inner)
        assert md_inner is not None and md_inner.get('kind') == 'hir', md_inner

        # 5. `_waiting` must have woken and recompiled `outer` with `_waiting_inner` spliced - 0 calls to `outer`!
        md_after = get_compiled_metadata(outer)
        assert md_after is not None and md_after.get('kind') == 'hir', md_after
        assert md_after.get('retiers', 0) >= 1, md_after
        assert md_after.get('held_back', 0) == 0, md_after
        g_after = graph_of(outer)
        assert (' in _waiting_inner@' in g_after or ('Item list' in g_after and 'CallKnown' not in g_after)), g_after
        assert outer([7], True) == 22
        assert outer([7], False) == 1
    gc.collect()


class _StarvePolyA:
    def __init__(self, v: int) -> None:
        self.v = v

    def calc(self) -> int:
        return self.v + 1


class _StarvePolyB:
    def __init__(self, v: int) -> None:
        self.v = v

    def calc(self) -> int:
        return self.v * 2


class _StarvePureGetter:
    def __init__(self, v: int) -> None:
        self.v = v

    def get_v(self) -> int:
        return self.v


def test_unprofiled_callee_does_not_self_starve_waiting() -> None:
    """
    Regression test for `held_back` self-starvation:
    - An unprofiled callee whose lifted body still contains unspecialized generic ops (like `_StarvePolyA.calc`'s
      `self.v + 1` -> `Leaf BINARY_OP`) must NOT be spliced while `profile is None`. Keeping the real call ensures
      calling ONLY the caller still runs, profiles, and optimizes the callee, waking `_waiting` so the caller re-tiers
      with an int-specialized splice and `held_back == 0`.
    - An unprofiled callee whose lifted body is already completely typed/folded (like `_StarvePureGetter.get_v`'s
      `self.v` -> `LoadField`) splices immediately with `held_back == 0` (never waiting on a call it inlined away).
    """

    def poly_caller(objs: list[object]) -> int:
        total = 0
        for o in objs:
            total += o.v + o.calc()  # type: ignore[attr-defined]
        return total

    def pure_caller(objs: list[_StarvePureGetter], flag: bool) -> int:
        if flag:
            return objs[0].get_v()
        return len(objs)

    with hir_session(threshold=4, compile_workers=1, direct_entries=True):
        a = _StarvePolyA(5)
        b = _StarvePolyB(6)
        # 1. Warm `_StarvePolyB.calc`, leave `_StarvePolyA.calc` uncompiled (< threshold=4).
        drive(_StarvePolyB.calc, [(b,)])
        assert (get_compiled_metadata(_StarvePolyB.calc) or {}).get('kind') == 'hir'
        assert get_compiled_metadata(_StarvePolyA.calc) is None

        # 2. Warm `poly_caller` to `hir_first` on `[b]`, record ONE call with `[a, b]` (< threshold=4 for `a.calc`),
        # then promote `poly_caller` to `hir` while `_StarvePolyA.calc` is still uncompiled.
        for _ in range(10):
            assert poly_caller([b]) == 18
        wait_jit_idle()
        assert (get_compiled_metadata(poly_caller) or {}).get('kind') == 'hir_first'
        assert poly_caller([a, b]) == 29
        assert get_compiled_metadata(_StarvePolyA.calc) is None
        for _ in range(80):
            assert poly_caller([b]) == 18
        wait_jit_idle()

        md_mid = get_compiled_metadata(poly_caller)
        assert md_mid is not None and md_mid.get('kind') == 'hir', md_mid
        assert md_mid.get('held_back', 0) >= 1, md_mid
        assert get_compiled_metadata(_StarvePolyA.calc) is None
        g_mid = graph_of(poly_caller)
        assert 'Leaf BINARY_OP' not in g_mid, g_mid
        assert 'CallKnown' in g_mid, g_mid

        # 3. Call ONLY `poly_caller([a, b])` (never `_StarvePolyA.calc` directly!): the real call must drive
        # `_StarvePolyA.calc` through tier-1 -> `hir`, waking `poly_caller` into `held_back == 0` with `IntBinary add`.
        for _ in range(12):
            for _ in range(12):
                assert poly_caller([a, b]) == 29
            wait_jit_idle()
            md_done = get_compiled_metadata(poly_caller)
            if md_done is not None and md_done.get('kind') == 'hir' and not md_done.get('held_back'):
                break
        md_done = get_compiled_metadata(poly_caller)
        assert md_done is not None and md_done.get('kind') == 'hir', md_done
        assert md_done.get('held_back', 0) == 0, md_done
        assert md_done.get('retiers', 0) >= 1, md_done
        assert (get_compiled_metadata(_StarvePolyA.calc) or {}).get('kind') == 'hir'
        g_done = graph_of(poly_caller)
        assert 'Leaf BINARY_OP' not in g_done and 'CallKnown' not in g_done, g_done

        # 4. Pure getter (`self.v` -> `LoadField` only): splices immediately when unprofiled with `held_back == 0`.
        g0 = _StarvePureGetter(42)
        for _ in range(10):
            assert pure_caller([g0], False) == 1
        wait_jit_idle()
        assert (get_compiled_metadata(pure_caller) or {}).get('kind') == 'hir_first'
        assert pure_caller([g0], True) == 42
        assert get_compiled_metadata(_StarvePureGetter.get_v) is None
        for _ in range(80):
            assert pure_caller([g0], False) == 1
        wait_jit_idle()
        md_pure = get_compiled_metadata(pure_caller)
        assert md_pure is not None and md_pure.get('kind') == 'hir', md_pure
        assert md_pure.get('held_back', 0) == 0, md_pure
        assert get_compiled_metadata(_StarvePureGetter.get_v) is None
        g_pure = graph_of(pure_caller)
        assert (
            'GuardFunction _StarvePureGetter.get_v' in g_pure and
            'LoadField' in g_pure and
            'CallKnown' not in g_pure
        ), g_pure
        assert pure_caller([g0], True) == 42
    gc.collect()
