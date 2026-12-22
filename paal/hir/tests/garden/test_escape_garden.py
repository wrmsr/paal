# ruff: noqa: S101
"""
Optimization Garden — Escape Analysis & Object Virtualization.

Section A guards baseline escape/virtualization idioms (plus soundness traps that MUST NOT be broken). Section B
guards CFG-wide partial escape analysis (PEA) capabilities (cold-branch sinking, cross-type nested virtualization,
diamond & loop-carried mutable objects, tagged nullable merges, and spliced-call forwarding).
"""
import array
import struct
import sys
import typing as ta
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
@dc.class_options(no_gc=True)
class _InlineSym:
    kind: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    val: int = dc.field(default=0) | dc.field_options(unboxed='i64')


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class _InlineHolder:
    sym: _InlineSym = dc.field() | dc.field_options(inline=True)
    opt: _InlineSym | None = dc.field(default=None) | dc.field_options(inline=True)


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True, soa=True)
class _SoaItem:
    a: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    b: int = dc.field(default=0) | dc.field_options(unboxed='i64')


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
        memory_model='relaxed',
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


def test_garden_pea_virtual_mutable_list_append_pop_and_unpack() -> None:
    def append_pop(a: int, b: int) -> int:
        out: list[int] = []
        out.append(a)
        out.append(b)
        out.append(a + b)
        last = out.pop()
        return out[0] + out[1] + last + len(out)

    assert_garden(
        append_pop,
        [(1000, 2000), (3000, 4000)],
        [(-5000, 6000), (0, 0)],
        forbid_ops=('BuildList', 'ListAppend', 'CallC'),
        require_frameless=True,
    )

    def mutate_and_unpack(a: int, b: int) -> int:
        xs = [a, b]
        xs[0] = b + 1
        u, v = xs
        return u + v

    assert_garden(
        mutate_and_unpack,
        [(1000, 2000), (3000, 4000)],
        [(-5000, 6000)],
        forbid_ops=('BuildList', 'StoreListInt', 'UnpackList'),
        require_frameless=True,
    )


def test_garden_pea_virtual_list_diamond_loop_and_cold_sink() -> None:
    def diamond_list(a: int, b: int, cond: bool) -> int:
        xs = [a, b]
        if cond:
            xs[0] = xs[0] + 10
        else:
            xs[1] = xs[1] + 20
        return xs[0] + xs[1]

    assert_garden(
        diamond_list,
        [(1000, 2000, True), (3000, 4000, False)],
        [(-5000, 6000, True), (-5000, 6000, False)],
        forbid_ops=('BuildList', 'StoreListInt'),
        require_frameless=True,
    )

    def loop_list(n: int) -> int:
        acc = [0, 0]
        for i in range(n):
            acc[0] = acc[0] + i
            acc[1] = acc[1] + 1
        return acc[0] + acc[1]

    assert_garden(
        loop_list,
        [(0,), (10,), (25,)],
        [(1,), (50,)],
        forbid_ops=('BuildList', 'StoreListInt', 'BoxInt'),
        require_frameless=True,
    )

    def cold_sink_list(a: int, b: int, rare: bool) -> int | list[int]:
        xs = [a, b]
        if rare:
            return xs
        return xs[0] + xs[1]

    def _no_list_in_entry(g: str) -> None:
        blks = block_sections(g)
        entry_blk = next(iter(blks.values()))
        assert count_op(entry_blk, 'BuildList') == 0, f'BuildList stayed in entry block:\n{g}'
        assert count_op(g, 'BuildList') == 1, f'Expected 1 cold-branch BuildList:\n{g}'

    assert_garden(
        cold_sink_list,
        [(1000, 2000, False), (3000, 4000, False)],
        [(5000, 6000, True)],
        check_graph=_no_list_in_entry,
    )

    # Sound escape: unbounded loop append must NOT crash or miscompile.
    def unbounded_append(n: int) -> int:
        out: list[int] = []
        for i in range(n):
            out.append(i)  # noqa: PERF402
        return len(out)

    check(unbounded_append, [(0,), (5,), (25,)], [(40,)])


def test_garden_pea_virtual_mutable_dict_literal_and_ops() -> None:
    def scratch_dict(x: int, y: int) -> int:
        d: dict[str, int] = {'a': x, 'b': y}
        d['c'] = x + y
        got_a = d['a']
        got_m = d.get('missing', 10)
        has_b = 1 if 'b' in d else 0
        popped = d.pop('c')
        pop_miss = d.pop('nope', 5)
        return got_a + got_m + has_b + popped + pop_miss + len(d)

    assert_garden(
        scratch_dict,
        [(1000, 2000), (3000, 4000)],
        [(-5000, 6000)],
        forbid_ops=('BuildDict', 'BuildEmptyDict', 'StoreDictItem', 'DictItem', 'DictGet', 'DictPop', 'Contains'),
        require_frameless=True,
    )

    def cold_sink_dict(a: int, b: int, rare: bool) -> int | dict[str, int]:
        d = {'x': a, 'y': b}
        if rare:
            return d
        return d['x'] + d['y']

    def _no_dict_in_entry(g: str) -> None:
        blks = block_sections(g)
        entry_blk = next(iter(blks.values()))
        assert count_op(entry_blk, 'BuildDict') == 0, f'BuildDict stayed in entry block:\n{g}'
        assert count_op(g, 'BuildDict') == 1, f'Expected 1 cold-branch BuildDict:\n{g}'

    assert_garden(
        cold_sink_dict,
        [(1000, 2000, False), (3000, 4000, False)],
        [(5000, 6000, True)],
        check_graph=_no_dict_in_entry,
    )

    # Soundness: exact Python insertion order and `1 == True` original key identity preserved on escape!
    def key_identity_and_order(a: int, b: int, escape: bool) -> object:
        d: dict[object, int] = {1: a, 'k': b}
        d[True] = a + 10
        if escape:
            return [(type(k).__name__, k, v) for k, v in d.items()]
        return d[1] + d['k']

    check(key_identity_and_order, [(1000, 2000, False), (3000, 4000, False)], [(5000, 6000, True)])


def _kw_target(a: int, b: int) -> int:
    return a * 10 + b


def _kw_wrap(**kw: int) -> int:
    return _kw_target(**kw)


def _kw_edit(**kw: int) -> int:
    kw['c'] = 3
    return kw['a'] + kw['c']


def _kw_mutator(**kw: int) -> int:
    kw['injected'] = 99
    return kw['a'] + kw['injected']


def _kw_safe_forward(**kw: int) -> tuple[int, int]:
    res = _kw_mutator(**kw)
    return (res, len(kw))


def test_garden_pea_virtual_dict_kwargs_forwarding_and_merge() -> None:
    def direct_unpack(x: int, y: int) -> int:
        return _kw_target(**{'a': x, 'b': y})  # noqa: PIE804

    assert_garden(
        direct_unpack,
        [(1000, 2000), (3000, 4000)],
        [(-5000, 6000)],
        forbid_ops=('BuildDict', 'BuildEmptyDict', 'CallEx', 'Generic'),
    )

    def call_wrap(x: int, y: int) -> int:
        return _kw_wrap(a=x, b=y)

    assert_garden(
        call_wrap,
        [(1000, 2000), (3000, 4000)],
        [(-5000, 6000)],
        forbid_ops=('BuildDict', 'BuildEmptyDict', 'CallEx', 'Generic'),
    )

    def call_edit(x: int) -> int:
        return _kw_edit(a=x)

    assert_garden(
        call_edit,
        [(1000,), (3000,)],
        [(-5000,)],
        forbid_ops=('BuildDict', 'StoreDictItem', 'DictItem'),
    )

    # Soundness: mutating a callee's `**kwargs` MUST NOT alias caller's dict!
    def call_safe(x: int) -> tuple[int, int]:
        return _kw_safe_forward(a=x)

    check(call_safe, [(1000,), (2000,)], [(3000,)])


def test_garden_pea_nested_list_dict_and_tuple() -> None:
    def nested(a: int, b: int, c: int, d: int) -> int:
        box = {'pts': [a, b], 'pair': (c, d)}
        pts = box['pts']
        pts.append(a + b)  # type: ignore[attr-defined]
        pair = box['pair']
        return pts[0] + pts[2] + pair[0] + pair[1]

    assert_garden(
        nested,
        [(1000, 2000, 3000, 4000), (10, 20, 30, 40)],
        [(-5000, 6000, 1, 2)],
        forbid_ops=('BuildDict', 'BuildList', 'BuildTuple', 'ListAppend', 'DictItem'),
        require_frameless=True,
    )


def test_garden_pea_loop_slot_has_real_and_nested_escape_soundness() -> None:
    """
    Regression guards for two real-world QBE self-accel soundness bugs:
      1. A loop-local variable (`active = []`) unbound before the loop that later receives a real/escaped list
         must NOT delete `SwapLocal active` on iteration >= 1 (back-edge `slot_has_real` monotonicity).
      2. A loop-local virtual variable read before being overwritten on iteration >= 1 with incompatible layouts
         must preserve its previous-iteration value across the back-edge.
      3. An outer virtual object holding a nested virtual container that escapes BEFORE a subsequent deopt snapshot
         must point its `VirtualRecord` field at the escaped container's materialized value (never a deleted alloc op).
    """

    def loop_rebound_real_overwrite(items: list[tuple[int, bool]]) -> dict[int, list[int]]:
        out: dict[int, list[int]] = {}
        for k, flag in items:
            active: list[int] = []
            if flag:
                prev = out.get(k - 1)
                if prev:
                    active = list(prev)
            active.append(k)
            out[k] = active
        return out

    def loop_read_before_write_incompat(n: int) -> int:
        acc = 0
        buf: list[int]
        for i in range(n):
            if i > 0:
                acc += len(buf)  # noqa: F821
            buf = [i] if (i & 1) == 0 else [i, i + 1]  # noqa: F841
        return acc

    class _Holder:
        __slots__ = ('tbl', 'x')

        def __init__(self, x: int) -> None:
            self.tbl: dict[int, int] = {}
            self.x = x

    def nested_escape_then_deopt_snapshot(x: int, sink: list[dict[int, int]]) -> int:
        h = _Holder(x)
        # Escape inner dict while `h` stays virtual, then perform a potentially-deopting int op (`x + 1`)!
        sink.append(h.tbl)
        return h.x + 1

    check(
        loop_rebound_real_overwrite,
        [([(0, False), (1, True), (2, False), (3, True)],)],
        [([(0, False), (1, False), (2, True)],), ([],)],
    )
    check(loop_read_before_write_incompat, [(6,), (5,)], [(0,), (1,), (10,)])
    check(
        nested_escape_then_deopt_snapshot,
        [lambda: (1000, []), lambda: (2000, [])],
        [lambda: (-5000, []), lambda: (1 << 70, [])],
    )


class _BoxPair:
    __slots__ = ('a', 'b')

    def __init__(self, a: int, b: int) -> None:
        self.a = a
        self.b = b


def _make_pair_loop(x: int, y: int) -> _BoxPair:
    # Contains a loop so callers emit `CallKnown` (producing an owned stack ref later stolen by a virtual tuple).
    t = 0
    for i in range(2):
        t += i
    return _BoxPair(x + t, y + t)


def test_garden_pea_owned_stack_before_virtual_tuple_and_nested_loop_virtual_local() -> None:
    """
    Regression guards for:
      1. `_close_owned_captures` MUST NOT add a value already `owned=True` on `FrameState.stack` to `state.drops`
         when that value is later stolen by a virtual `BuildTuple` (prevents double-free on leave before capture).
      2. Nested loops rebinding a virtual local (`vid_def_block` of outer synthetic `vid` dominates inner loop header).
      3. `try/except` inside a `while` loop (`Dispatch` irreducible edge into a loop carrying a virtual container).
    """

    def walrus_tuple_select(x: int, y: int) -> tuple[int, int]:
        return (r := _make_pair_loop(x, y), (r.a, r.b))[1]

    assert_garden(
        walrus_tuple_select,
        [(1000, 2000), (3000, 4000)],
        [(-5000, 6000)],
        forbid_ops=('Item',),
        max_ops={'BuildTuple 2': 1},
    )

    def nested_loop_virtual_local(rows: list[list[int]]) -> int:
        acc = 0
        for row in rows:
            for v in row:
                box = _BoxPair(v, v + 1)
                acc += box.a + box.b
        return acc

    assert_garden(
        nested_loop_virtual_local,
        [([[1, 2, 3], [4, 5]],), ([[10, 20]],)],
        [([],), ([[], [7]],)],
        forbid_ops=('AllocInstance',),
        require_frameless=True,
    )

    def try_in_while_with_virtual_list(src: str) -> list[str]:
        out: list[str] = []
        pos = 0
        n = len(src)
        while pos < n:
            try:
                ch = src[pos]
            except IndexError:
                break
            if ch == '.':
                pos += 1
                continue
            buf = [ch]
            pos += 1
            out.append(buf[0])
        return out

    check(
        try_in_while_with_virtual_list,
        [('a.b.c',), ('xy.z',)],
        [('',), ('...',)],
    )


_GARDEN_MISSING: ta.Any = object()
_GARDEN_I32 = struct.Struct('<i')
_GARDEN_PACK_I32 = _GARDEN_I32.pack_into
_GARDEN_UNPACK_I32 = _GARDEN_I32.unpack_from


class _GardenJmp:
    __slots__ = ('type', 'arg', 'bit', 'flags')

    def __init__(self, type_: int, arg: int, bit: int, flags: int) -> None:
        self.type = type_
        self.arg = arg
        self.bit = bit
        self.flags = flags

    def replace_kw(self, **kw: ta.Any) -> _GardenJmp:
        return _GardenJmp(
            kw.get('type', self.type),
            kw.get('arg', self.arg),
            kw.get('bit', self.bit),
            kw.get('flags', self.flags),
        )

    def replace_sentinel(
            self,
            *,
            type: ta.Any = _GARDEN_MISSING,  # noqa: A002
            arg: ta.Any = _GARDEN_MISSING,
            bit: ta.Any = _GARDEN_MISSING,
            flags: ta.Any = _GARDEN_MISSING,
    ) -> _GardenJmp:
        return _GardenJmp(
            self.type if type is _GARDEN_MISSING else type,
            self.arg if arg is _GARDEN_MISSING else arg,
            self.bit if bit is _GARDEN_MISSING else bit,
            self.flags if flags is _GARDEN_MISSING else flags,
        )


class _GardenSoaView:
    __slots__ = ('_s', '_i')

    def __init__(self, s: _GardenSoa, i: int) -> None:
        self._s = s
        self._i = i

    @property
    def x(self) -> int:
        return self._s._x[self._i]

    @x.setter
    def x(self, v: int) -> None:
        self._s._x[self._i] = v

    @property
    def y(self) -> int:
        return self._s._y[self._i]

    @y.setter
    def y(self, v: int) -> None:
        self._s._y[self._i] = v


class _GardenSoa:
    __slots__ = ('_x', '_y')

    def __init__(self, n: int) -> None:
        self._x = array.array('i', [0] * n)
        self._y = array.array('i', [0] * n)

    def __len__(self) -> int:
        return len(self._x)

    def __getitem__(self, i: int) -> _GardenSoaView:
        return _GardenSoaView(self, i)


class _GardenPackedView:
    __slots__ = ('_buf', '_off')

    def __init__(self, buf: bytearray, off: int) -> None:
        self._buf = buf
        self._off = off

    @property
    def x(self) -> int:
        return _GARDEN_UNPACK_I32(self._buf, self._off)[0]

    @x.setter
    def x(self, v: int) -> None:
        _GARDEN_PACK_I32(self._buf, self._off, v)

    @property
    def y(self) -> int:
        return _GARDEN_UNPACK_I32(self._buf, self._off + 4)[0]

    @y.setter
    def y(self, v: int) -> None:
        _GARDEN_PACK_I32(self._buf, self._off + 4, v)


class _GardenPackedVec:
    __slots__ = ('_buf', '_n')

    def __init__(self, n: int) -> None:
        self._buf = bytearray(n * 8)
        self._n = n

    def __len__(self) -> int:
        return self._n

    def __getitem__(self, i: int) -> _GardenPackedView:
        return _GardenPackedView(self._buf, i * 8)


def test_garden_pea_replace_sentinel_and_kwargs_zero_alloc() -> None:
    """
    Guards Opt 3.1 (unboxed `IS_OP` disjoint-type folding), Opt 3.2 (PEA `st.unboxed_loads` capture + `DictGet`
    definite-miss unboxed forwarding), and Opt 3.3 (`CallRecord(pure=True)` pure-leaf `Resumed` drop): both
    sentinel-based and `**kwargs`-based immutable `replace` compile to zero-allocation, zero-box frameless loops.
    """

    def loop_sentinel(n: int) -> int:
        j = _GardenJmp(0, 1, 2, 3)
        acc = 0
        for i in range(n):
            j = j.replace_sentinel(type=(j.type + 1) & 3, arg=i)
            j = j.replace_sentinel(flags=i & 7)
            acc += j.type + j.arg + j.bit + j.flags
        return acc

    def loop_kwargs(n: int) -> int:
        j = _GardenJmp(0, 1, 2, 3)
        acc = 0
        for i in range(n):
            j = j.replace_kw(type=(j.type + 1) & 3, arg=i)
            j = j.replace_kw(flags=i & 7)
            acc += j.type + j.arg + j.bit + j.flags
        return acc

    assert_garden(
        loop_sentinel,
        [(16,), (32,)],
        [(0,), (1,)],
        forbid_ops=('CallRecord', 'CallBound', 'Leaf', 'BoxInt', 'IsSame', 'Resumed'),
        require_frameless=True,
    )
    assert_garden(
        loop_kwargs,
        [(16,), (32,)],
        [(0,), (1,)],
        forbid_ops=('CallRecord', 'BuildDict', 'DictGet', 'BoxInt', 'Resumed'),
        require_frameless=True,
    )

    class _InlinedParent:
        __slots__ = ('_t', '_a', '_b', '_f')

        def __init__(self, t: int, a: int, b: int, f: int) -> None:
            self._t = t
            self._a = a
            self._b = b
            self._f = f

        @property
        def jmp(self) -> _GardenJmp:
            return _GardenJmp(self._t, self._a, self._b, self._f)

        @jmp.setter
        def jmp(self, val: _GardenJmp) -> None:
            self._t = val.type
            self._a = val.arg
            self._b = val.bit
            self._f = val.flags

    def loop_inlined_parent(p: _InlinedParent, n: int) -> int:
        acc = 0
        for i in range(n):
            p.jmp = p.jmp.replace_sentinel(type=(p.jmp.type + 1) & 3, arg=i)
            p.jmp = p.jmp.replace_sentinel(flags=i & 7)
            j = p.jmp
            acc += j.type + j.arg + j.bit + j.flags
        return acc

    assert_garden(
        loop_inlined_parent,
        [lambda: (_InlinedParent(0, 1, 2, 3), 16), lambda: (_InlinedParent(1, 2, 3, 4), 32)],
        [lambda: (_InlinedParent(0, 1, 2, 3), 0), lambda: (_InlinedParent(0, 1, 2, 3), 1)],
        forbid_ops=('CallRecord', 'CallBound', 'Leaf', 'IsSame'),
        require_frameless=True,
    )


def test_garden_pea_soa_and_packed_bytearray_views_zero_alloc() -> None:
    """
    Guards multi-round root-abort PEA re-analysis, `CallRecord(pure=True)` / `VirtualTuple` / `StructPackInto`
    pure-leaf `Resumed` dropping, and post-capture `GuardType(IMMUTABLE & NO_FINALIZER)` dtor-cap elimination:
    pure-Python `array.array` SoA views and `bytearray` + `struct.Struct` AoS views virtualize to zero view
    allocations and expose loop-hoisted `ArrayBuf` / native `StructUnpackByteArray` + `StructPackInto`.
    """

    def soa_view_sum(n: int) -> int:
        s = _GardenSoa(n)
        for i in range(len(s)):
            v = s[i]
            v.x = i * 3
            v.y = i * 5
        acc = 0
        for i in range(len(s)):
            v = s[i]
            acc += v.x + v.y
        return acc

    def packed_ba_sum(vec: _GardenPackedVec) -> int:
        for i in range(len(vec)):
            v = vec[i]
            v.x = i * 3
            v.y = i * 5
        acc = 0
        for i in range(len(vec)):
            v = vec[i]
            acc += v.x + v.y
        return acc

    assert_garden(
        soa_view_sum,
        [(16,), (24,)],
        [(0,), (1,)],
        require_ops=('ArrayBuf', 'ArrayIntItem', 'StoreArrayInt'),
        forbid_ops=('CallRecord', 'BoxInt'),
        memory_model='relaxed',
    )
    assert_garden(
        packed_ba_sum,
        [lambda: (_GardenPackedVec(16),), lambda: (_GardenPackedVec(24),)],
        [lambda: (_GardenPackedVec(0),), lambda: (_GardenPackedVec(1),)],
        require_ops=('ArrayBuf', 'ArrayUnlock', 'StructUnpackByteArray', 'StructPackInto'),
        forbid_ops=('CallRecord', 'Resumed'),
        memory_model='relaxed',
    )
