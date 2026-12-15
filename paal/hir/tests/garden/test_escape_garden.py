# ruff: noqa: S101
"""
Optimization Garden — Escape Analysis & Object Virtualization.

Section A guards baseline escape/virtualization idioms (plus soundness traps that MUST NOT be broken). Section B
guards CFG-wide partial escape analysis (PEA) capabilities (cold-branch sinking, cross-type nested virtualization,
diamond & loop-carried mutable objects, tagged nullable merges, and spliced-call forwarding).
"""
import sys
import weakref

from ....utils import dataclasses as dc
from ...testing import check
from ...testing import drive
from ...testing import graph_of
from ...testing import hir_session
from .helpers import assert_garden
from .helpers import block_sections
from .helpers import count_op


##
# Test types


@dc.dataclass(frozen=True, slots=True)
class _Vec2:
    x: float
    y: float

    def add(self, other: _Vec2) -> _Vec2:
        return _Vec2(self.x + other.x, self.y + other.y)

    def scale(self, k: float) -> _Vec2:
        return _Vec2(self.x * k, self.y * k)


@dc.dataclass(slots=True)
class _MutAcc:
    total: int
    count: int


class _SlotPair:
    __slots__ = ('a', 'b')

    def __init__(self, a: int, b: int) -> None:
        self.a = a
        self.b = b


class _CustomInitPair:
    """Slotted class with non-trivial `__init__` so HIR splices it via `AllocInstance` rather than `CallRecord`."""

    __slots__ = ('a', 'b')

    def __init__(self, a: int, b: int) -> None:
        x = a + 1
        y = b * 2
        self.a = x
        self.b = y


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class _InlineSym:
    kind: int = dc.field(default=0) | dc.field_struct_options(unboxed='i64')
    val: int = dc.field(default=0) | dc.field_struct_options(unboxed='i64')


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class _InlineHolder:
    sym: _InlineSym = dc.field() | dc.field_extra_options(inline=True)
    opt: _InlineSym | None = dc.field(default=None) | dc.field_extra_options(inline=True)


@dc.dataclass(slots=True)
@dc.class_struct_options(no_gc=True, unboxed=True)
@dc.class_extra_options(soa=True)
class _SoaItem:
    a: int = dc.field(default=0) | dc.field_struct_options(unboxed='i64')
    b: int = dc.field(default=0) | dc.field_struct_options(unboxed='i64')


class _WithFinalizer:
    __slots__ = ('log', 'tag')

    def __init__(self, log: list[int], tag: int) -> None:
        self.log = log
        self.tag = tag

    def __del__(self) -> None:
        self.log.append(self.tag)


class _WithWeakref:
    __slots__ = ('x', '__weakref__')

    def __init__(self, x: int) -> None:
        self.x = x


class _SlotHolder:
    __slots__ = ('item',)

    def __init__(self, item: object) -> None:
        self.item = item


##
# Section A — Existing escape / virtualization guarantees


def test_garden_frozen_callrecord_chained_virtualization() -> None:
    def step(x: float, y: float, k: float) -> float:
        a = _Vec2(x, y)
        b = a.scale(k)
        return b.x + b.y

    assert_garden(
        step,
        [(1.5, 2.5, 3.0), (-2.0, 4.0, 0.5)],
        [(1.0, 2.0, 0.0)],
        forbid_ops=('CallRecord', 'AllocInstance', 'BoxFloat'),
        require_frameless=True,
    )


def test_garden_mutable_callrecord_virtualization() -> None:
    def accum(a: int, b: int, c: int) -> int:
        acc = _MutAcc(a, b)
        acc.total = acc.total + c
        acc.count = acc.count + 1
        return acc.total + acc.count

    assert_garden(
        accum,
        [(1, 2, 3), (10, 20, -5)],
        [(0, 0, 0)],
        forbid_ops=('CallRecord', 'AllocInstance'),
        require_frameless=True,
    )


def test_garden_slotted_alloc_instance_virtualization() -> None:
    def compute(n: int) -> int:
        total = 0
        for i in range(n):
            p = _CustomInitPair(i, i + 1)
            total += p.a * 3 + p.b
        return total

    assert_garden(
        compute,
        [(0,), (10,), (20,)],
        [(1,)],
        forbid_ops=('AllocInstance', 'CallRecord'),
        require_frameless=True,
    )


def test_garden_inline_nonnull_and_nullable_field_virtualization() -> None:
    def sum_holders(items: list[_InlineHolder]) -> int:
        total = 0
        for h in items:
            s = h.sym
            total += s.kind + s.val
            opt = h.opt
            if opt is not None:
                total += opt.kind * 10 + opt.val
        return total

    h1 = _InlineHolder(sym=_InlineSym(1, 2), opt=_InlineSym(3, 4))
    h2 = _InlineHolder(sym=_InlineSym(5, 6), opt=None)
    assert_garden(
        sum_holders,
        [([h1, h2, h1],), ([h2, h2],)],
        [([],), ([h1],)],
        forbid_ops=('AllocInstance', 'CallRecord', 'LoadField'),
        require_ops=('LoadMember',),
    )


def test_garden_soa_view_virtualization_and_arraybuf() -> None:
    def sum_soa(soa: dc.Soa[_SoaItem]) -> int:
        total = 0
        for i in range(len(soa)):
            it = soa[i]
            total += it.a + it.b
        return total

    s = dc.Soa(_SoaItem)
    for i in range(16):
        s.append(_SoaItem(a=i * 2, b=i + 3))
    assert_garden(
        sum_soa,
        [(s,)],
        [(dc.Soa(_SoaItem),)],
        require_ops=('ArrayBuf', 'ArrayIntItem'),
        forbid_ops=('AllocInstance', 'CallRecord'),
    )


def test_garden_multi_backedge_loop_live_local_exit_materialization() -> None:
    def find_pair(n: int, target: int) -> int:
        cur = _SlotPair(0, 0)
        i = 0
        while i < n:
            if i == target:
                cur = _SlotPair(i, i * 2)
                i += 1
                continue
            cur = _SlotPair(i, i + 1)
            i += 1
        return cur.a + cur.b

    assert_garden(
        find_pair,
        [(10, 4), (10, 9), (5, 99)],
        [(0, 0), (1, 0)],
        forbid_ops=('AllocInstance',),
    )


def test_garden_pending_virtual_record_across_calls_and_f_locals() -> None:
    def _helper(x: int) -> int:
        return x * 2 + 1

    def _inspect_caller(flag: bool) -> int:
        if flag:
            f = sys._getframe(1)
            p = f.f_locals['p']
            return p.a + p.b
        return 0

    def with_frameless_call(a: int, b: int) -> int:
        p = _SlotPair(a, b)
        h = _helper(p.a)
        return h + p.b

    def with_inspection_call(a: int, b: int, flag: bool) -> int:
        p = _SlotPair(a, b)
        extra = _inspect_caller(flag) if flag else 0
        return p.a + p.b + extra

    assert_garden(
        with_frameless_call,
        [(3, 4), (10, 20)],
        [(0, -5)],
        forbid_ops=('AllocInstance',),
    )
    assert_garden(
        with_inspection_call,
        [(3, 4, False), (5, 6, False)],
        [(3, 4, True), (10, 20, True)],
        forbid_ops=('AllocInstance',),
    )


def test_garden_build_tuple_and_phi_tuple_virtualization() -> None:
    def _div_pair(x: int, y: int) -> tuple[int, int]:
        return (x + y, x - y)

    def use_tuples(a: int, b: int) -> int:
        x, y = (a + 1, b + 2)
        s, d = _div_pair(x, y)
        return s * 10 + d

    assert_garden(
        use_tuples,
        [(3, 1), (10, 4), (-2, 5)],
        [(0, 0)],
        forbid_ops=('BuildTuple',),
        require_frameless=True,
    )


def test_garden_soundness_finalizer_weakref_identity_and_overwrite() -> None:
    # 1. Finalizer order must be preserved (cannot virtualize __del__ class).
    def fin_order() -> list[int]:
        log: list[int] = []
        a = _WithFinalizer(log, 1)
        b = _WithFinalizer(log, 2)
        del a
        log.append(99)
        del b
        return log

    check(fin_order, [()])

    # 2. Weakref must stay alive while virtual-looking local is alive.
    def weak_check(x: int) -> tuple[bool, bool]:
        obj = _WithWeakref(x)
        ref = weakref.ref(obj)
        alive_before = ref() is not None
        del obj
        alive_after = ref() is not None
        return (alive_before, alive_after)

    check(weak_check, [(42,), (7,)])

    # 3. Identity checks (`is`, `id`) must match CPython exactly.
    def identity_ops(x: int, y: int) -> tuple[bool, bool, bool]:
        a = _SlotPair(x, y)
        b = _SlotPair(x, y)
        same_ref = a
        return (a is same_ref, a is b, id(a) != id(b))

    check(identity_ops, [(1, 2), (3, 4)])

    # 4. Overwriting a local/field holding a potentially-finalizable object must fire __del__ at the overwrite.
    def overwrite_order(make_fin: bool) -> list[int]:
        log: list[int] = []
        h = _SlotHolder(_WithFinalizer(log, 1) if make_fin else 123)
        h.item = 0
        log.append(2)
        return log

    check(overwrite_order, [(False,)], [(True,)])


##
# Section B — CFG-wide Partial Escape Analysis (PEA)


def test_garden_pea_cold_branch_alloc_instance() -> None:
    sink: list[_CustomInitPair] = []

    def fn(a: int, b: int, rare: bool) -> int:
        p = _CustomInitPair(a, b)
        if rare:
            sink.append(p)
        return p.a + p.b

    def _no_alloc_in_entry(g: str) -> None:
        blks = block_sections(g)
        entry_blk = next(iter(blks.values()))
        assert count_op(entry_blk, 'AllocInstance') == 0, f'AllocInstance stayed in entry block:\n{g}'
        assert count_op(g, 'AllocInstance') == 1, f'Expected 1 cold-branch AllocInstance:\n{g}'

    assert_garden(
        fn,
        [(1, 2, False), (3, 4, False), (5, 6, True)],
        [(7, 8, False), (9, 10, True)],
        check_graph=_no_alloc_in_entry,
    )
    assert any(p.a == 6 and p.b == 12 for p in sink) and any(p.a == 10 and p.b == 20 for p in sink)


def test_garden_pea_cold_branch_call_record() -> None:
    def fn(x: float, y: float, rare: bool) -> float | _Vec2:
        v = _Vec2(x, y)
        if rare:
            return v
        return v.x + v.y

    def _no_cr_in_entry(g: str) -> None:
        blks = block_sections(g)
        entry_blk = next(iter(blks.values()))
        assert count_op(entry_blk, 'CallRecord') == 0, f'CallRecord stayed in entry block:\n{g}'

    assert_garden(
        fn,
        [(1.5, 2.5, False), (3.0, 4.0, False)],
        [(5.0, 6.0, True)],
        check_graph=_no_cr_in_entry,
    )


def test_garden_pea_cold_branch_build_tuple() -> None:
    def fn(a: int, b: int, rare: bool) -> int | tuple[int, int]:
        t = (a, b)
        if rare:
            return t
        return t[0] + t[1]

    def _no_bt_in_entry(g: str) -> None:
        blks = block_sections(g)
        entry_blk = next(iter(blks.values()))
        assert count_op(entry_blk, 'BuildTuple') == 0, f'BuildTuple stayed in entry block:\n{g}'

    assert_garden(
        fn,
        [(1, 2, False), (10, 20, False)],
        [(3, 4, True)],
        check_graph=_no_bt_in_entry,
    )


def test_garden_pea_cross_type_nested_virtual_objects() -> None:
    def fn(a: int, b: int, c: int) -> int:
        inner = (a, b)
        outer = _SlotHolder(inner)
        pair = outer.item
        return pair[0] + pair[1] + c  # type: ignore[index]

    assert_garden(
        fn,
        [(1, 2, 3), (10, 20, 30)],
        [(-1, 0, 5)],
        forbid_ops=('AllocInstance', 'CallRecord', 'BuildTuple'),
        require_frameless=True,
    )


def test_garden_pea_diamond_mutable_slotted_struct() -> None:
    def fn(a: int, b: int, cond: bool) -> int:
        p = _SlotPair(a, b)
        if cond:
            p.a = p.a + 10
        else:
            p.b = p.b + 20
        return p.a + p.b

    assert_garden(
        fn,
        [(1, 2, True), (3, 4, False)],
        [(0, 0, True), (-5, 7, False)],
        forbid_ops=('AllocInstance', 'CallRecord'),
        require_frameless=True,
    )


def test_garden_pea_tagged_nullable_virtual_merge() -> None:
    def fn(a: int, b: int, cond: bool, extra: int) -> int:
        p = _SlotPair(a, b) if cond else None
        acc = extra * 2
        if p is not None:
            acc += p.a + p.b
        return acc

    assert_garden(
        fn,
        [(1, 2, True, 5), (3, 4, False, 7)],
        [(10, 20, True, 0), (0, 0, False, -1)],
        forbid_ops=('AllocInstance', 'CallRecord'),
    )


def test_garden_pea_callrecord_across_spliced_call() -> None:
    def step(x: float, y: float, k: float) -> float:
        a = _Vec2(x, y)
        b = a.scale(k)
        c = a.add(b)
        return c.x + c.y

    assert_garden(
        step,
        [(1.5, 2.5, 3.0), (-2.0, 4.0, 0.5)],
        [(1.0, 2.0, 0.0)],
        forbid_ops=('CallRecord', 'AllocInstance', 'BoxFloat'),
        require_frameless=True,
    )


def test_garden_pea_loop_carried_mutable_record() -> None:
    def sum_acc(n: int) -> int:
        acc = _MutAcc(0, 0)
        i = 0
        while i < n:
            acc.total = acc.total + i
            acc.count = acc.count + 1
            i += 1
        return acc.total + acc.count

    assert_garden(
        sum_acc,
        [(0,), (10,), (25,)],
        [(1,), (50,)],
        forbid_ops=('CallRecord', 'AllocInstance', 'BoxInt'),
        require_frameless=True,
    )


def test_garden_pea_loop_carried_build_tuple() -> None:
    def swap_loop(n: int, a: int, b: int) -> int:
        pair = (a, b)
        for _ in range(n):
            pair = (pair[1], pair[0] + 1)
        x, y = pair
        return x * 10 + y

    assert_garden(
        swap_loop,
        [(0, 1, 2), (5, 3, 4), (10, 7, 8)],
        [(1, -1, 5)],
        forbid_ops=('BuildTuple',),
        require_frameless=True,
    )


def test_garden_escape_dead_box_local_elision() -> None:
    """Dead boxed int/float locals with only cold FrameState uses stay unboxed on the hot path."""

    def fn(n: int) -> int:
        total = 0
        last_unused = 0
        for i in range(n):
            total += i
            last_unused = i + 1
        _ = last_unused
        return total

    with hir_session(threshold=2):
        drive(fn, [(10,), (20,)])
        g = graph_of(fn)
        assert count_op(g, 'BoxInt') == 0, g
    check(fn, [(0,), (10,), (20,)])
