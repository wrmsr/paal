import array
import enum
import sys
import threading
import typing as ta
import weakref

import pytest

from ...utils import dataclasses as dc
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, unboxed=True)
class _Sym:
    type: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    id: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')


_SYM0 = _Sym()


@dc.dataclass(slots=True)
@dc.class_struct_options(no_gc=True, arena=True, unboxed=True)
@dc.class_extra_options(soa=True)
class _InsLike:
    op: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    cls: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    to: int = dc.field(default=0) | dc.field_struct_options(unboxed='u32')
    arg0: int = dc.field(default=0) | dc.field_struct_options(unboxed='u32')
    arg1: int = dc.field(default=0) | dc.field_struct_options(unboxed='u32')
    iid: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')


@dc.dataclass(slots=True)
@dc.class_struct_options(no_gc=True, arena=True, unboxed=True)
@dc.class_extra_options(soa=True)
class _TmpLike:
    name: str = ''
    use_off: int = dc.field(default=-1) | dc.field_struct_options(unboxed='i32')
    nuse: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    bid: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    cost: int = dc.field(default=0) | dc.field_struct_options(unboxed='u32')
    slot: int = dc.field(default=-1) | dc.field_struct_options(unboxed='i32')
    cls: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    phi: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    alias_sym: _Sym = dc.field(default=_SYM0) | dc.field_extra_options(inline=True)
    opt_sym: _Sym | None = dc.field(default=None) | dc.field_extra_options(inline=True)


@dc.dataclass(slots=True)
@dc.class_struct_options(no_gc=True, arena=True, unboxed=True)
@dc.class_extra_options(soa=True)
class _FullTmpLike:
    name: str = ''
    def_: object | None = None
    use_off: int = dc.field(default=-1) | dc.field_struct_options(unboxed='i32')
    use_cap: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    ndef: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    nuse: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    bid: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    cost: int = dc.field(default=0) | dc.field_struct_options(unboxed='u32')
    slot: int = dc.field(default=-1) | dc.field_struct_options(unboxed='i32')
    cls: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    phi: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    width: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    visit: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    gcmbid: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    hint_r: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    hint_w: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    hint_m_lo: int = dc.field(default=0) | dc.field_struct_options(unboxed='u32')
    hint_m_hi: int = dc.field(default=0) | dc.field_struct_options(unboxed='u32')
    alias_type: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    alias_base: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    alias_offset: int = dc.field(default=0) | dc.field_struct_options(unboxed='i64')
    alias_sym: _Sym = dc.field(default=_SYM0) | dc.field_extra_options(inline=True)
    alias_loc_sz: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    alias_loc_m_lo: int = dc.field(default=0) | dc.field_struct_options(unboxed='u32')
    alias_loc_m_hi: int = dc.field(default=0) | dc.field_struct_options(unboxed='u32')
    alias_slot: int = dc.field(default=-1) | dc.field_struct_options(unboxed='i32')


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, unboxed=True)
@dc.class_extra_options(soa=True)
class _FrozenRow:
    x: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    y: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')


@dc.dataclass(slots=True)
class _BlkLike:
    ins: dc.Soa[_InsLike] = dc.field(default_factory=lambda: dc.Soa(_InsLike))


class _IdxEnum(enum.IntEnum):
    FIRST = 0
    SECOND = 1


def _mk_ins(n: int) -> dc.Soa[_InsLike]:
    s = dc.Soa(_InsLike)
    for k in range(n):
        s.append(_InsLike(k & 63, k & 3, k, (k + 1) % max(n, 1), (k + 2) % max(n, 1), k))
    return s


def _mk_tmps(n: int) -> dc.Soa[_TmpLike]:
    s = dc.Soa(_TmpLike)
    for k in range(n):
        opt = _Sym(k & 7, k * 3) if (k & 1) == 0 else None
        s.append(_TmpLike(f't{k}', k, 0, k & 7, k * 10, -1, k & 3, 0, _Sym(k & 3, k * 2), opt))
    return s


def _mk_full_tmps(n: int) -> dc.Soa[_FullTmpLike]:
    s = dc.Soa(_FullTmpLike)
    for k in range(n):
        s.append(_FullTmpLike(f't{k}', None, k, 4, 1, k, k & 3, k * 5, -1, k & 3, 0, 1, 0, 0))
    return s


##


def _sum_range(ins: dc.Soa[_InsLike]) -> int:
    tot = 0
    for idx in range(len(ins)):
        i = ins[idx]
        tot += i.op + i.arg0 + i.arg1
    return tot


def _mutate_range(ins: dc.Soa[_InsLike]) -> int:
    for idx in range(len(ins)):
        i = ins[idx]
        i.op = i.op + 1
        i.arg0 = i.arg1
    return len(ins)


def _chuse_like(tmps: dc.Soa[_TmpLike], t: int, du: int, cost: int) -> int:
    tm = tmps[t]
    tm.nuse += du
    tm.cost += cost
    return tm.nuse + tm.cost


def _scatter_like(ins: dc.Soa[_InsLike], tmps: dc.Soa[_TmpLike]) -> int:
    tot = 0
    for idx in range(len(ins)):
        i = ins[idx]
        a = i.arg0
        if a > 0:
            tm = tmps[a]
            c = tm.nuse
            tm.nuse = c + 1
            tot += tm.use_off + c
        b = i.arg1
        if b > 0:
            tm = tmps[b]
            c = tm.nuse
            tm.nuse = c + 1
            tot += tm.use_off + c
    return tot


def _append_ins(dst: dc.Soa[_InsLike], op: int, cls: int, to: int, a0: int, a1: int) -> int:
    dst.append(_InsLike(op, cls, to, a0, a1, 0))
    return len(dst)


def _setitem_ins(dst: dc.Soa[_InsLike], idx: int, op: int, cls: int, to: int, a0: int, a1: int) -> int:
    dst[idx] = _InsLike(op, cls, to, a0, a1, idx)
    return dst[idx].op


def _read_inline_sym(tmps: dc.Soa[_TmpLike], idx: int) -> int:
    tm = tmps[idx]
    s = tm.alias_sym
    return s.type + s.id


def _reset_full_tmps(tmps: dc.Soa[_FullTmpLike]) -> int:
    n = len(tmps)
    for t in range(n):
        tm = tmps[t]
        tm.bid = -1
        tm.ndef = 0
        tm.nuse = 0
        tm.cls = 0
        tm.phi = 0
        tm.width = 0
    return n


def _nested_blks_sum(blks: list[_BlkLike]) -> int:
    tot = 0
    for b in blks:
        ins = b.ins
        for idx in range(len(ins)):
            i = ins[idx]
            tot += i.op + i.arg0
    return tot


def test_soa_hir_zero_alloc_and_arraybuf_hoisting() -> None:
    """Core `dc.Soa[T]` hot patterns compile frameless with 0 view/row allocations and hoisted `ArrayBuf`s."""

    ins = _mk_ins(40)
    tmps = _mk_tmps(40)
    ftmps = _mk_full_tmps(40)
    blks = [_BlkLike(_mk_ins(20)), _BlkLike(_mk_ins(25))]

    cases: list[tuple[ta.Callable[..., ta.Any], list[tuple[ta.Any, ...]], int]] = [
        (_sum_range, [(ins,)], 3),
        (_mutate_range, [(ins,)], 3),
        (_chuse_like, [(tmps, 5, 1, 3)], 0),
        (_scatter_like, [(ins, tmps)], 2),
        (_append_ins, [(_mk_ins(4), 1, 2, 3, 4, 5)], 0),
        (_setitem_ins, [(ins, 5, 1, 2, 3, 4, 5)], 0),
        (_read_inline_sym, [(tmps, 5)], 0),
        (_reset_full_tmps, [(ftmps,)], 6),
        (_nested_blks_sum, [(blks,)], 2),
    ]

    with hir_session():
        for fn, typical, min_bufs in cases:
            md = drive(fn, typical)
            g = graph_of(fn)
            assert md.get('kind') == 'hir', (fn.__name__, md)
            assert md.get('frameless_offset') is not None, (fn.__name__, md, g)
            assert 'AllocInstance' not in g, (fn.__name__, g)
            assert 'Call' not in g, (fn.__name__, g)
            assert g.count('ArrayBuf') >= min_bufs, (fn.__name__, min_bufs, g)

        # Verify `sum_range` inner loop has zero `BoxInt`, `SwapLocal`, `GuardCell`, `GuardClassVersion`,
        # `LoadField`, or `Length` inside the loop body (everything hoisted to preheader!).
        g_sum = graph_of(_sum_range)
        loop_part = g_sum.split('for_iter range', 1)[1].split('b3:', 1)[0]
        for forbidden in ('BoxInt', 'SwapLocal', 'GuardCell', 'GuardClassVersion', 'LoadField', 'Length'):
            assert forbidden not in loop_part, (forbidden, g_sum)


##


def _index_get_op(ins: dc.Soa[_InsLike], idx: ta.Any) -> ta.Any:
    r = ins[idx]
    if isinstance(r, dc.Soa):
        return len(r)
    return r.op


def _index_set_row(ins: dc.Soa[_InsLike], idx: ta.Any, val: ta.Any) -> int:
    ins[idx] = val
    return len(ins)


def _replace_view_row(tmps: dc.Soa[_TmpLike], idx: int, new_cost: int) -> tuple[str, int, int]:
    tm = tmps[idx]
    cp0 = dc.replace(tm)
    cp1 = dc.replace(tm, cost=new_cost)
    assert type(cp0) is _TmpLike and type(cp1) is _TmpLike
    return (cp0.name, cp0.cost, cp1.cost)


def _nullable_inline_cycle(tmps: dc.Soa[_TmpLike], idx: int, s: _Sym | None) -> int:
    tm = tmps[idx]
    prev = tm.opt_sym
    tm.opt_sym = s
    cur = tm.opt_sym
    p_val = -1 if prev is None else prev.type * 100 + prev.id
    c_val = -1 if cur is None else cur.type * 100 + cur.id
    return p_val + c_val


def _frozen_read_or_write(rows: dc.Soa[_FrozenRow], idx: int, do_write: bool) -> int:
    r = rows[idx]
    if do_write:
        r.x = 99  # type: ignore[misc]
    return r.x + r.y


def _mk_frozen() -> dc.Soa[_FrozenRow]:
    s = dc.Soa(_FrozenRow)
    for k in range(6):
        s.append(_FrozenRow(k, k * 2))
    return s


@pytest.mark.parametrize(
    ('name', 'fn', 'typical', 'others'),
    [
        (
            'index_get_op',
            _index_get_op,
            [(_mk_ins(10), 2), (_mk_ins(10), 7)],
            [
                (_mk_ins(10), -1),
                (_mk_ins(10), -10),
                (_mk_ins(10), 10),
                (_mk_ins(10), -11),
                (_mk_ins(10), slice(1, 5, 2)),
                (_mk_ins(10), _IdxEnum.SECOND),
                (_mk_ins(10), 'bad'),
            ],
        ),
        (
            'index_set_row',
            _index_set_row,
            [lambda: (_mk_ins(10), 3, _InsLike(9, 1, 2, 3, 4, 5))],
            [
                lambda: (_mk_ins(10), -1, _InsLike(9, 1, 2, 3, 4, 5)),
                lambda: (_mk_ins(10), 99, _InsLike(9, 1, 2, 3, 4, 5)),
                lambda: (_mk_ins(10), _IdxEnum.FIRST, _InsLike(8, 0, 1, 2, 3, 4)),
                lambda: (_mk_ins(10), 1, 'not-an-ins'),
                lambda: (_mk_ins(10), slice(1, 3), [_InsLike(1, 0, 0, 0, 0, 0)]),
                lambda: (_mk_ins(10), 2, _mk_ins(10)[4]),  # assigning view directly
            ],
        ),
        (
            'replace_view_row',
            _replace_view_row,
            [(_mk_tmps(10), 3, 777)],
            [(_mk_tmps(10), -1, 123), (_mk_tmps(10), 0, 0)],
        ),
        (
            'nullable_inline_cycle',
            _nullable_inline_cycle,
            [lambda: (_mk_tmps(8), 2, _Sym(3, 11)), lambda: (_mk_tmps(8), 3, None)],
            [
                lambda: (_mk_tmps(8), 2, None),
                lambda: (_mk_tmps(8), 3, _Sym(5, 22)),
                lambda: (_mk_tmps(8), 0, 'bad-sym'),
            ],
        ),
        (
            'frozen_read_or_write',
            _frozen_read_or_write,
            [(_mk_frozen(), 2, False), (_mk_frozen(), 4, False)],
            [(_mk_frozen(), 2, True), (_mk_frozen(), -1, False)],
        ),
        (
            'scatter_like',
            _scatter_like,
            [lambda: (_mk_ins(12), _mk_tmps(12))],
            [lambda: (_mk_ins(12), _mk_tmps(2))],  # OOB IndexError mid-loop
        ),
    ],
    ids=lambda x: x if isinstance(x, str) else '',
)
def test_soa_hir_cold_exits_and_refcounts(
        name: str,
        fn: ta.Callable[..., ta.Any],
        typical: list[ta.Any],
        others: list[ta.Any],
) -> None:
    """Cold exits, exceptions, slicing, IntEnum, `dc.replace(view)`, nullable inline, and frozen views match CPython."""

    del name
    check(fn, typical, others)


##


class _SizedPure:
    __slots__ = ('_items',)

    def __init__(self, items: list[int]) -> None:
        self._items = items

    def __len__(self) -> int:
        return len(self._items)


class _SizedDynamic:
    __slots__ = ('val', 'calls')

    def __init__(self, val: ta.Any) -> None:
        self.val = val
        self.calls = 0

    def __len__(self) -> ta.Any:
        self.calls += 1
        return self.val


def _call_len_pure(x: _SizedPure) -> int:
    return len(x) + 1


def _call_len_dyn(x: _SizedDynamic) -> int:
    return len(x)


def test_custom_len_dunder_splicing_and_edge_cases() -> None:
    """User `__len__` splices cleanly without `Resumed` on pure leaves and matches CPython on all error/edge paths."""

    p1 = _SizedPure([1, 2, 3])
    p2 = _SizedPure([])

    with hir_session():
        md = drive(_call_len_pure, [(p1,), (p2,)])
        g = graph_of(_call_len_pure)
        assert md.get('kind') == 'hir', md
        assert md.get('frameless_offset') is not None, (md, g)
        assert 'GuardFunction _SizedPure.__len__' in g, g
        assert 'Resumed' not in g and 'Call' not in g, g
        assert _call_len_pure(p1) == 4
        assert _call_len_pure(p2) == 1

        # Class method mutation invalidates spliced `__len__`.
        orig_len = _SizedPure.__len__
        try:
            _SizedPure.__len__ = lambda self: 99  # type: ignore[method-assign]
            assert _call_len_pure(p1) == 100
        finally:
            _SizedPure.__len__ = orig_len  # type: ignore[method-assign]

    # Exact interpreter parity & refcounts on non-negative int, bool, negative int (ValueError, single execution!),
    # and non-int (TypeError).
    check(
        _call_len_dyn,
        [lambda: (_SizedDynamic(5),), lambda: (_SizedDynamic(0),)],
        [
            lambda: (_SizedDynamic(True),),
            lambda: (_SizedDynamic(False),),
            lambda: (_SizedDynamic(-1),),
            lambda: (_SizedDynamic('nope'),),
            lambda: (_SizedDynamic(None),),
            lambda: (_SizedDynamic(1 << 80),),
        ],
    )

    # Explicitly verify a side-effecting `__len__` returning `-1` is NOT executed twice on deopt!
    with hir_session():
        drive(_call_len_dyn, [(_SizedDynamic(3),), (_SizedDynamic(7),)])
        bad_neg = _SizedDynamic(-1)
        with pytest.raises(ValueError, match='__len__\\(\\) should return >= 0'):
            _call_len_dyn(bad_neg)
        assert bad_neg.calls == 1

        bad_type = _SizedDynamic('str')
        with pytest.raises(TypeError):
            _call_len_dyn(bad_type)
        assert bad_type.calls == 1


##


class _DtorTracker:
    __slots__ = ('tag',)
    log: ta.ClassVar[list[int]] = []

    def __init__(self, tag: int) -> None:
        self.tag = tag

    def __del__(self) -> None:
        _DtorTracker.log.append(self.tag)


class _WeakTracker:
    __slots__ = ('tag', '__weakref__')

    def __init__(self, tag: int) -> None:
        self.tag = tag


def _multi_store_dtor(flag1: bool, flag2: bool) -> int:
    res = 0
    if flag1:
        x = _DtorTracker(1)
        res += x.tag
    _DtorTracker.log.append(10)
    if flag2:
        x = _DtorTracker(2)
        res += x.tag
    _DtorTracker.log.append(20)
    return res


def _multi_store_weakref(flag1: bool, flag2: bool, log: list[int], refs: list[weakref.ref]) -> int:
    res = 0
    if flag1:
        x = _WeakTracker(1)
        refs.append(weakref.ref(x, lambda _r: log.append(1)))
        res += x.tag
    log.append(10)
    if flag2:
        x = _WeakTracker(2)
        refs.append(weakref.ref(x, lambda _r: log.append(2)))
        res += x.tag
    log.append(20)
    return res


def test_multi_store_local_reuse_soundness() -> None:
    """Multi-store local reuse must never reorder `__del__` or weakref callback timing."""

    # Reference CPython ordering: x=1 lives across log(10), is destroyed when overwritten by x=2 (before log(20))!
    _DtorTracker.log.clear()
    assert _multi_store_dtor(True, True) == 3
    expected_dtor = list(_DtorTracker.log)
    assert expected_dtor == [10, 1, 20, 2]

    wlog_ref: list[int] = []
    wrefs_ref: list[weakref.ref] = []
    assert _multi_store_weakref(True, True, wlog_ref, wrefs_ref) == 3
    assert wlog_ref == [10, 1, 20, 2]

    with hir_session():
        drive(_multi_store_dtor, [(True, True), (True, False), (False, True)])
        _DtorTracker.log.clear()
        assert _multi_store_dtor(True, True) == 3
        assert _DtorTracker.log == expected_dtor

        drive(_multi_store_weakref, [(True, True, [], []), (True, False, [], []), (False, True, [], [])])
        wlog_jit: list[int] = []
        wrefs_jit: list[weakref.ref] = []
        assert _multi_store_weakref(True, True, wlog_jit, wrefs_jit) == 3
        assert wlog_jit == wlog_ref


##


def _phicls_like(t: int, tmps: dc.Soa[_TmpLike]) -> int:
    t1 = tmps[t].phi
    if not t1:
        return t
    r = t1
    while True:
        nxt = tmps[r].phi
        if not nxt:
            break
        r = nxt
    cur = t
    while cur != r:
        nxt = tmps[cur].phi
        tmps[cur].phi = r
        cur = nxt
    return r


def _hint_like(tmps: dc.Soa[_TmpLike], t: int) -> int:
    tm = tmps[t]
    if tm.phi:
        return tmps[_phicls_like(t, tmps)].cost
    return tm.cost


def _sethint_like(tmps: dc.Soa[_TmpLike], t: int, r: int, w: int) -> int:
    tm = tmps[t]
    if tm.phi:
        t = _phicls_like(t, tmps)
        tm = tmps[t]
    if tm.slot < 0 or tm.cost < w:
        tm.slot = r
        tm.cost = w
    return tm.slot + tm.cost


def _unboxed_idx_lookup(tmps: dc.Soa[_TmpLike], packed: int) -> int:
    idx = packed & 0xFF
    return tmps[idx].cost


def _mk_phi_tmps(n: int = 16) -> dc.Soa[_TmpLike]:
    s = _mk_tmps(n)
    s[2].phi = 3
    s[3].phi = 4
    s[4].phi = 5
    s[5].cost = 42
    s[6].phi = 7
    s[7].cost = 77
    return s


def test_soa_hir_while_loop_hoisting_and_spliced_helpers() -> None:
    """
    Regression coverage for Phase 3B HIR optimizations:
    - `while`-loop invariant `LoadLocal` + `ArrayBuf` hoisting (`phicls`-shaped loop: `Alloc=0`, `ArrayBuf >= 2`,
      frameless).
    - Depth-2 spliced SoA helper + `Branch(IsSame(TypeOf, Const(int)))` immortal elision (`_hint`-shaped).
    - Multi-property write + second SoA write across `extra_skip_cold` (`_sethint`-shaped VerifyError regression).
    - `type(x)` folding for unboxed `Rep.INT` indices (`packed & 0xFF` -> zero boxing / zero call-outs).
    """

    with hir_session():
        s_phi = _mk_phi_tmps()
        md_phi = drive(_phicls_like, [(2, s_phi), (6, s_phi), (8, s_phi)])
        g_phi = graph_of(_phicls_like)
        assert md_phi.get('kind') == 'hir', md_phi
        assert md_phi.get('frameless_offset') is not None, (md_phi, g_phi)
        assert 'AllocInstance' not in g_phi, g_phi
        assert 'Call' not in g_phi, g_phi
        assert g_phi.count('ArrayBuf') >= 2, g_phi

        s_ub = _mk_phi_tmps()
        md_ub = drive(_unboxed_idx_lookup, [(s_ub, 0x305), (s_ub, 0x107)])
        g_ub = graph_of(_unboxed_idx_lookup)
        assert md_ub.get('kind') == 'hir', md_ub
        assert md_ub.get('frameless_offset') is not None, (md_ub, g_ub)
        assert 'AllocInstance' not in g_ub, g_ub
        assert 'Call' not in g_ub, g_ub

        s_hint = _mk_phi_tmps()
        md_hint = drive(_hint_like, [(s_hint, 2), (s_hint, 6), (s_hint, 8)])
        g_hint = graph_of(_hint_like)
        assert md_hint.get('kind') == 'hir', md_hint
        assert g_hint.count('VirtualRecord') >= 4, g_hint

        s_set = _mk_phi_tmps()
        md_set = drive(_sethint_like, [(s_set, 2, 3, 100), (s_set, 6, 4, 200), (s_set, 8, 5, 50)])
        g_set = graph_of(_sethint_like)
        assert md_set.get('kind') == 'hir', md_set
        assert g_set.count('VirtualRecord') >= 4, g_set


@pytest.mark.parametrize(
    ('name', 'fn', 'typical', 'others'),
    [
        (
            'phicls_like',
            _phicls_like,
            [lambda: (2, _mk_phi_tmps()), lambda: (8, _mk_phi_tmps())],
            [lambda: (6, _mk_phi_tmps()), lambda: (0, _mk_phi_tmps())],
        ),
        (
            'hint_like',
            _hint_like,
            [lambda: (_mk_phi_tmps(), 2), lambda: (_mk_phi_tmps(), 8)],
            [lambda: (_mk_phi_tmps(), 6), lambda: (_mk_phi_tmps(), -1)],
        ),
        (
            'sethint_like',
            _sethint_like,
            [lambda: (_mk_phi_tmps(), 2, 3, 100), lambda: (_mk_phi_tmps(), 8, 5, 50)],
            [lambda: (_mk_phi_tmps(), 6, 4, 1), lambda: (_mk_phi_tmps(), -1, 2, 99)],
        ),
        (
            'unboxed_idx_lookup',
            _unboxed_idx_lookup,
            [lambda: (_mk_phi_tmps(), 0x305), lambda: (_mk_phi_tmps(), 0x107)],
            [lambda: (_mk_phi_tmps(), 0xFF)],
        ),
    ],
    ids=lambda x: x if isinstance(x, str) else '',
)
def test_soa_hir_while_loop_helpers_parity_and_refcounts(
        name: str,
        fn: ta.Callable[..., ta.Any],
        typical: list[ta.Any],
        others: list[ta.Any],
) -> None:
    """Parametrized CPython parity & refcount verification for Phase 3B `while`-loop / spliced SoA helpers."""

    del name
    check(fn, typical, others)


##


@dc.dataclass(slots=True)
@dc.class_struct_options(no_gc=True, arena=True, unboxed=True)
@dc.class_extra_options(soa=True)
class _MixedRow:
    a: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    b: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')


@dc.dataclass(slots=True)
@dc.class_struct_options(no_gc=True)
class _LinkedBlk:
    ins: dc.Soa[_InsLike]
    jmp_arg: int = 0
    link: _LinkedBlk | None = None


def _mk_mixed(n: int = 24) -> dc.Soa[_MixedRow]:
    s = dc.Soa(_MixedRow)
    for k in range(n):
        s.append(_MixedRow(k + 1, k * 3))
    return s


def _mk_linked_blks() -> _LinkedBlk:
    b2 = _LinkedBlk(_mk_ins(6), jmp_arg=2, link=None)
    b1 = _LinkedBlk(_mk_ins(8), jmp_arg=3, link=b2)
    return _LinkedBlk(_mk_ins(10), jmp_arg=1, link=b1)


def _sum_mixed_range(rows: dc.Soa[_MixedRow]) -> int:
    tot = 0
    for idx in range(len(rows)):
        r = rows[idx]
        tot += r.a + r.b
    return tot


def _get_mixed_param_int(rows: dc.Soa[_MixedRow], idx: int) -> int:
    r = rows[idx]
    return r.a + r.b


def _get_mixed_param(rows: dc.Soa[_MixedRow], idx: ta.Any) -> int:
    r = rows[idx]
    if isinstance(r, dc.Soa):
        return len(r)
    return r.a + r.b


def _linked_scatter_like(head: _LinkedBlk | None, tmps: dc.Soa[_TmpLike]) -> int:
    tot = 0
    b = head
    while b is not None:
        ins = b.ins
        for idx in range(len(ins)):
            i = ins[idx]
            a0 = i.arg0
            if a0 > 0:
                tm = tmps[a0]
                c = tm.nuse
                tm.nuse = c + 1
                tot += tm.use_off + c
            a1 = i.arg1
            if a1 > 0:
                tm = tmps[a1]
                c = tm.nuse
                tm.nuse = c + 1
                tot += tm.use_off + c
        ja = b.jmp_arg
        if ja > 0:
            tm = tmps[ja]
            c = tm.nuse
            tm.nuse = c + 1
            tot += tm.use_off + c
        b = b.link
    return tot


def _range_soa_try_except(rows: dc.Soa[_MixedRow], d: dict[int, int]) -> int:
    tot = 0
    for idx in range(len(rows)):
        try:
            tot += d[idx] + rows[idx].a
        except KeyError:
            tot += rows[idx].b
    return tot


def test_soa_hir_hot_slice_neg_profile_dominance_and_try_except() -> None:
    """
    Regression coverage for Phase 3C-3 general HIR fixes:
    - Built-in `range` `ForIter` exact `int` propagation + `guard_other` on subscript + numeric local diamond Phi
      in `body_open` + `_try_drop_pure_leaf_resumed` + `b_init` `BackEdge` + pure-`Leave` `_elide_range_idx_boxes`:
      even after `_MixedRow` storage has HOT `slice` and negative-index profiles, both `range(len(rows))` and
      untyped-parameter int indexing compile frameless with 0 `AllocInstance`, 0 `Call`, 0 `Resumed`, and zero
      per-iteration `LoadField`/`Length`/`Release` inside the loop.
    - `_local_relevant_blocks` dominance check on conditional loop-local multi-store reuse (`_linked_scatter_like`).
    - `_loop_reentered` safety for `for idx in range(...)` containing `try/except` (`_range_soa_try_except`).
    """

    rows = _mk_mixed(24)

    with hir_session():
        # Warm BOTH slice and negative-index branches on `_MixedRow.__dataclass_soa_storage__.__getitem__`
        # so its own profile has `_getitem_slow` and `idx < 0` hot before any caller compiles!
        for _ in range(40):
            _ = rows[1:5]
            _ = rows[-1]
            _ = rows[2]

        md_rng = drive(_sum_mixed_range, [(rows,)])
        g_rng = graph_of(_sum_mixed_range)
        assert md_rng.get('kind') == 'hir', md_rng
        assert md_rng.get('frameless_offset') is not None, (md_rng, g_rng)
        assert 'AllocInstance' not in g_rng, g_rng
        assert 'Call' not in g_rng, g_rng
        assert 'Resumed' not in g_rng, g_rng
        assert g_rng.count('ArrayBuf') >= 2, g_rng
        loop_part = g_rng.split('for_iter range', 1)[1].split('b3:', 1)[0]
        for forbidden in ('BoxInt', 'SwapLocal', 'LoadField', 'Length', 'Release'):
            assert forbidden not in loop_part, (forbidden, g_rng)

        md_param = drive(_get_mixed_param_int, [(rows, 3), (rows, 11)])
        g_param = graph_of(_get_mixed_param_int)
        assert md_param.get('kind') == 'hir', md_param
        assert md_param.get('frameless_offset') is not None, (md_param, g_param)
        assert 'AllocInstance' not in g_param, g_param
        assert 'Call' not in g_param, g_param
        assert 'Resumed' not in g_param, g_param

        md_sc = drive(_linked_scatter_like, [lambda: (_mk_linked_blks(), _mk_tmps(16))])
        g_sc = graph_of(_linked_scatter_like)
        assert md_sc.get('kind') == 'hir', md_sc
        assert md_sc.get('frameless_offset') is not None, (md_sc, g_sc)
        assert 'AllocInstance' not in g_sc, g_sc
        assert g_sc.count('VirtualRecord') >= 3, g_sc
        assert g_sc.count('ArrayBuf') >= 2, g_sc

        md_try = drive(_range_soa_try_except, [(rows, {0: 10, 2: 20, 5: 30})])
        assert md_try.get('kind') == 'hir', md_try


@pytest.mark.parametrize(
    ('name', 'fn', 'typical', 'others'),
    [
        (
            'get_mixed_param',
            _get_mixed_param,
            [(_mk_mixed(12), 2), (_mk_mixed(12), 7)],
            [
                (_mk_mixed(12), -1),
                (_mk_mixed(12), -12),
                (_mk_mixed(12), 12),
                (_mk_mixed(12), slice(1, 6, 2)),
                (_mk_mixed(12), _IdxEnum.SECOND),
                (_mk_mixed(12), 'bad'),
            ],
        ),
        (
            'linked_scatter_like',
            _linked_scatter_like,
            [lambda: (_mk_linked_blks(), _mk_tmps(16))],
            [lambda: (_mk_linked_blks(), _mk_tmps(2)), lambda: (None, _mk_tmps(8))],
        ),
        (
            'range_soa_try_except',
            _range_soa_try_except,
            [(_mk_mixed(12), {0: 10, 3: 30, 7: 70})],
            [(_mk_mixed(12), {}), (_mk_mixed(0), {0: 1})],
        ),
    ],
    ids=lambda x: x if isinstance(x, str) else '',
)
def test_soa_hir_phase3c3_parity_and_refcounts(
        name: str,
        fn: ta.Callable[..., ta.Any],
        typical: list[ta.Any],
        others: list[ta.Any],
) -> None:
    """CPython parity & refcount verification for Phase 3C-3 regression patterns."""

    del name
    check(fn, typical, others)


##


class _ArrHolder:
    __slots__ = ('a', 'f')

    def __init__(self, a: ta.Any, f: ta.Any = None) -> None:
        self.a = a
        self.f = f if f is not None else array.array('d', [1.5, 2.5, 3.5, 4.5])

    def get(self, idx: int) -> int:
        return self.a[idx]

    def set(self, idx: int, val: int) -> None:
        self.a[idx] = val


def _acache_cold_noop(x: int) -> int:
    return x + 1


def _acache_cold_noop2(x: int) -> int:
    return x + 2


def _acache_direct_loop(a: array.array, d: array.array, n: int, cb: ta.Callable[[int], int], trig: int) -> int:
    tot = 0
    for i in range(n):
        v = a[i]
        if i == trig:
            v = cb(v)
        a[i] = v + 1
        d[i] = d[i] + 0.5
        tot += a[i]
    return tot + int(d[0] * 2)


def _acache_holder_loop(h: _ArrHolder, n: int, cb: ta.Callable[[int], int], trig: int) -> int:
    tot = 0
    for i in range(n):
        v = h.get(i)
        if i == trig:
            v = cb(v)
        h.set(i, v + 2)
        tot += h.get(i)
    return tot


def _acache_soa_cold_loop(ins: dc.Soa[_InsLike], cb: ta.Callable[[int], int], trig: int) -> int:
    tot = 0
    for idx in range(len(ins)):
        i = ins[idx]
        v = i.op + i.arg0
        if idx == trig:
            v = cb(v)
        i.op = v
        tot += i.op + i.arg1
    return tot


def _acache_try_resize_loop(a: array.array, n: int, cb: ta.Callable[[int], int], trig: int) -> int:
    tot = 0
    for i in range(n):
        try:
            if i == trig:
                cb(i)
            tot += a[i]
        except ValueError:
            tot += a[i] * 10
    return tot


def _acache_nested_outer_inner(a: array.array, b: array.array, cb: ta.Callable[[int], int], trig: int) -> int:
    tot = 0
    n = len(a)
    for i in range(n):
        if i == trig:
            tot += cb(a[i])
        s = 0
        for j in range(len(b)):
            s += b[j]
            b[j] = b[j] + 1
        tot += a[i] + s
    return tot


def test_clobber_array_cache_ir_semantics_and_edge_cases() -> None:
    """
    Comprehensive verification of clobber-aware `ArrayCache`:
    - IR emits `ArrayCacheLoad` / `ArrayCacheSuspend` on direct `array.array` and slotted `Soa` / holder columns.
    - Callee resizing `array.array` mid-loop, replacing `holder.a` with another array or non-array (`list`/`None`),
      `try`/`except` resizing inside a loop, negative/OOB/overflow slow paths, nested outer `ArrayCache` + inner
      `ArrayBuf` (including aliased `a is b`), and multi-threaded contention match CPython with 0 refcount leaks.
    """

    with hir_session():
        # 1. Verify IR emits `ArrayCacheLoad` & `ArrayCacheSuspend` on direct, holder, and SoA loops with cold calls.
        #    Drive with polymorphic `(noop, noop2)` and `trig=15` so `cb(v)` stays as a real in-loop `Call` while
        #    15/16 iterations take the hot clobber-free back-edge.
        md_dir = drive(
            _acache_direct_loop,
            [
                lambda: (array.array('i', range(16)), array.array('d', [1.0] * 16), 16, _acache_cold_noop, 15),
                lambda: (array.array('i', range(16)), array.array('d', [1.0] * 16), 16, _acache_cold_noop2, 15),
            ],
        )
        g_dir = graph_of(_acache_direct_loop)
        assert md_dir.get('kind') == 'hir', md_dir
        assert 'ArrayCacheLoad' in g_dir and 'ArrayCacheSuspend' in g_dir, g_dir

        md_hold = drive(
            _acache_holder_loop,
            [
                lambda: (_ArrHolder(array.array('i', range(16))), 16, _acache_cold_noop, 15),
                lambda: (_ArrHolder(array.array('i', range(16))), 16, _acache_cold_noop2, 15),
            ],
        )
        g_hold = graph_of(_acache_holder_loop)
        assert md_hold.get('kind') == 'hir', md_hold
        assert 'ArrayCacheLoad' in g_hold and 'ArrayCacheSuspend' in g_hold, g_hold

        md_soa = drive(
            _acache_soa_cold_loop,
            [
                lambda: (_mk_ins(16), _acache_cold_noop, 15),
                lambda: (_mk_ins(16), _acache_cold_noop2, 15),
            ],
        )
        g_soa = graph_of(_acache_soa_cold_loop)
        assert md_soa.get('kind') == 'hir', md_soa
        assert 'ArrayCacheLoad' in g_soa and 'ArrayCacheSuspend' in g_soa, g_soa

        # 2. Callee resizing array mid-loop (both grow via extend and shrink via del -> IndexError on next iter!).
        arr_grow = array.array('i', range(12))
        dbl_grow = array.array('d', [1.0] * 12)

        def _cb_grow(v: int) -> int:
            arr_grow.extend([100 + k for k in range(64)])
            dbl_grow.extend([2.0] * 64)
            arr_grow[11] = 999
            return v + 5

        got_grow = _acache_direct_loop(arr_grow, dbl_grow, 12, _cb_grow, 3)
        exp_a = array.array('i', range(12))
        exp_d = array.array('d', [1.0] * 12)
        exp_tot = 0
        for i in range(12):
            vv = exp_a[i]
            if i == 3:
                exp_a.extend([100 + k for k in range(64)])
                exp_d.extend([2.0] * 64)
                exp_a[11] = 999
                vv += 5
            exp_a[i] = vv + 1
            exp_d[i] = exp_d[i] + 0.5
            exp_tot += exp_a[i]
        exp_tot += int(exp_d[0] * 2)
        assert got_grow == exp_tot and arr_grow == exp_a and dbl_grow == exp_d

        # Shrink array inside callback -> subsequent iteration MUST raise IndexError!
        arr_sh = array.array('i', range(10))
        dbl_sh = array.array('d', [1.0] * 10)

        def _cb_shrink(v: int) -> int:
            del arr_sh[4:]
            return v

        with pytest.raises(IndexError):
            _acache_direct_loop(arr_sh, dbl_sh, 10, _cb_shrink, 2)

        # Overflow on StoreArrayInt slow path (`i32` > 0x7FFFFFFF).
        arr_ovf = array.array('i', [0, 1, 2, 3])
        dbl_ovf = array.array('d', [1.0] * 4)
        with pytest.raises(OverflowError):
            _acache_direct_loop(arr_ovf, dbl_ovf, 4, lambda _v: 1 << 40, 1)

        # 3. Callee replacing `holder.a` with another `array.array`, a `list`, or `None` mid-loop!
        h_swap = _ArrHolder(array.array('i', [1, 2, 3, 4, 5, 6]))

        def _cb_swap_arr(v: int) -> int:
            h_swap.a = array.array('i', [10, 20, 30, 40, 50, 60])
            return v + 1

        got_swap = _acache_holder_loop(h_swap, 6, _cb_swap_arr, 2)
        # i=0: 1->3; i=1: 2->4; i=2: v=3->cb swaps to [10..60] returns 4 -> h.a[2]=6;
        # i=3: 40->42; i=4: 50->52; i=5: 60->62.
        assert got_swap == 3 + 4 + 6 + 42 + 52 + 62
        assert list(h_swap.a) == [10, 20, 6, 42, 52, 62]

        h_list = _ArrHolder(array.array('i', [1, 2, 3, 4, 5]))

        def _cb_swap_list(v: int) -> int:
            h_list.a = [100, 200, 300, 400, 500]
            return v

        got_list = _acache_holder_loop(h_list, 5, _cb_swap_list, 1)
        assert got_list == 3 + 4 + 302 + 402 + 502
        assert h_list.a == [100, 4, 302, 402, 502]

        h_none = _ArrHolder(array.array('i', [1, 2, 3, 4]))

        def _cb_swap_none(v: int) -> int:
            h_none.a = None
            return v

        with pytest.raises(TypeError):
            _acache_holder_loop(h_none, 4, _cb_swap_none, 1)

        # 4. Multi-threaded contention on cached loops (`st_head == 0` -> MT `ll_array_cache_load_batch` / `clear`).
        errs_mt: list[BaseException] = []
        barrier = threading.Barrier(4)

        def _mt_worker(tid: int) -> None:
            try:
                barrier.wait()
                for it in range(40):
                    la = array.array('i', range(16))
                    ld = array.array('d', [1.0] * 16)
                    r = _acache_direct_loop(la, ld, 16, _acache_cold_noop, 5 if (it & 1) else -1)
                    exp = sum(range(1, 17)) + (1 if (it & 1) else 0) + 3
                    assert r == exp, (tid, it, r, exp)
                    lh = _ArrHolder(array.array('i', range(10)))
                    r2 = _acache_holder_loop(lh, 10, _acache_cold_noop, 3 if (it % 3 == 0) else -1)
                    assert r2 == sum(range(2, 12)) + (1 if (it % 3 == 0) else 0)
            except BaseException as exc:  # noqa: BLE001
                errs_mt.append(exc)

        threads = [threading.Thread(target=_mt_worker, args=(k,)) for k in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not errs_mt, errs_mt

    # 5. Exact CPython parity & refcount check on try/except resize and nested outer ArrayCache + inner ArrayBuf
    #    (including aliased `a is b`!).
    def _mk_try_resize() -> tuple[ta.Any, ...]:
        a = array.array('i', [1, 2, 3, 4, 5, 6])

        def _cb(idx: int) -> int:
            a.extend([50] * 64)
            a[idx] = 77
            raise ValueError('boom')

        return (a, 6, _cb, 2)

    def _mk_try_shrink() -> tuple[ta.Any, ...]:
        a = array.array('i', [1, 2, 3, 4, 5, 6])

        def _cb(_idx: int) -> int:
            del a[2:]
            raise ValueError('shrink')

        return (a, 6, _cb, 2)

    check(
        _acache_try_resize_loop,
        [lambda: (array.array('i', range(8)), 8, _acache_cold_noop, -1)],
        [_mk_try_resize, _mk_try_shrink, lambda: (array.array('i', range(4)), 6, _acache_cold_noop, -1)],
    )

    def _mk_nested_alias() -> tuple[ta.Any, ...]:
        a = array.array('i', [1, 2, 3, 4, 5])
        return (a, a, _acache_cold_noop, 2)

    check(
        _acache_nested_outer_inner,
        [lambda: (array.array('i', [1, 2, 3, 4]), array.array('i', [5, 6, 7]), _acache_cold_noop, -1)],
        [
            lambda: (array.array('i', [1, 2, 3, 4]), array.array('i', [5, 6, 7]), _acache_cold_noop, 2),
            _mk_nested_alias,
        ],
    )


##


@dc.dataclass(slots=True)
@dc.class_struct_options(no_gc=True, unboxed=True)
class _PtRec:
    x: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    y: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')


def _multi_backedge_soa_loop(rows: dc.Soa[_MixedRow]) -> int:
    tot = 0
    for idx in range(len(rows)):
        r = rows[idx]
        if r.a & 1:
            tot += r.a
            continue
        if r.b > 10:
            tot += r.b * 2
            continue
        tot += r.a + r.b
    return tot


def _lem_break_or_exhaust(rows: dc.Soa[_MixedRow], stop_a: int) -> tuple[int, int]:
    r: ta.Any = rows[0]
    for idx in range(len(rows)):
        r = rows[idx]
        if r.a == stop_a:
            break
    return (r.a, r.b)


def _lem_dead_mat_elision(rows: dc.Soa[_MixedRow]) -> int:
    tot = 0
    for idx in range(len(rows)):
        r = rows[idx]
        tot += r.a
    return tot


def _inspect_caller_locals(tag: int) -> int:
    loc = sys._getframe(1).f_locals
    r = loc['r']
    return r.a + r.b + tag


def _raise_with_caller_locals(tag: int) -> int:
    raise RuntimeError(f'boom:{tag}')


def _pending_vr_across_calls(rows: dc.Soa[_MixedRow], idx: int, fn: ta.Callable[[int], int]) -> int:
    r = rows[idx]
    v = fn(r.a)
    return v + r.b


def test_escape_multi_backedge_loop_lem_pending_and_dead_mat_elision() -> None:
    """
    Regression coverage for Phase 3C-5 / 3C-6 escape & hoisting machinery:
    - Multi-back-edge natural loops (`if/else` + `continue`) virtualize `Soa` views with 0 `AllocInstance` and 0
      inner-loop `vr_loop_exit` `MaterializeLocal`s.
    - Loop-exit `MaterializeLocal(VirtualRecord)` (`lem_info`) materializes cleanly on `break` and exhaustion.
    - Dead `MaterializeLocal(VirtualRecord)` elides completely when overwritten/unused after the loop.
    - Pending `VirtualRecord` across `Call`/`CallKnown` materializes properly when callee inspects
      `sys._getframe(1).f_locals` OR raises an exception inspected via `tb_frame.f_locals`.
    """

    rows = _mk_mixed(16)

    with hir_session():
        # 1. Multi-back-edge loop: 0 AllocInstance, 0 view MaterializeLocal / vr_loop_exit!
        md_mb = drive(_multi_backedge_soa_loop, [(rows,)])
        g_mb = graph_of(_multi_backedge_soa_loop)
        assert md_mb.get('kind') == 'hir', md_mb
        assert md_mb.get('frameless_offset') is not None, (md_mb, g_mb)
        assert 'AllocInstance' not in g_mb, g_mb
        assert 'vr_loop_exit' not in g_mb, g_mb
        assert 'MaterializeLocal 3' not in g_mb, g_mb

        # 2. Dead `MaterializeLocal(VirtualRecord)` elided when unused after loop.
        md_dm = drive(_lem_dead_mat_elision, [(rows,)])
        g_dm = graph_of(_lem_dead_mat_elision)
        assert md_dm.get('kind') == 'hir', md_dm
        assert 'AllocInstance' not in g_dm, g_dm
        assert 'MaterializeLocal 3' not in g_dm, g_dm

        # 3. `lem_info` loop-exit materialization when view escapes after loop (both break and normal exit).
        md_lem = drive(_lem_break_or_exhaust, [(rows, 5), (rows, 999)])
        assert md_lem.get('kind') == 'hir', md_lem
        assert _lem_break_or_exhaust(rows, 5) == (5, 12)
        assert _lem_break_or_exhaust(rows, 999) == (16, 45)

        # 4. Pending `VirtualRecord` across Python call: callee reads `sys._getframe(1).f_locals['r']` and raises!
        drive(_pending_vr_across_calls, [(rows, 3, _acache_cold_noop), (rows, 7, _acache_cold_noop)])
        assert _pending_vr_across_calls(rows, 4, _inspect_caller_locals) == (5 + 12 + 5) + 12
        try:
            _pending_vr_across_calls(rows, 6, _raise_with_caller_locals)
            raise AssertionError('expected RuntimeError')
        except RuntimeError as exc:
            tb = exc.__traceback__
            assert tb is not None and tb.tb_next is not None
            caller_r = tb.tb_next.tb_frame.f_locals['r']
            assert caller_r.a == 7 and caller_r.b == 18

    check(_multi_backedge_soa_loop, [(_mk_mixed(16),)], [(_mk_mixed(0),), (_mk_mixed(1),)])
    check(_lem_break_or_exhaust, [(_mk_mixed(12), 4), (_mk_mixed(12), 999)], [(_mk_mixed(12), 1), (_mk_mixed(12), 12)])
    check(_lem_dead_mat_elision, [(_mk_mixed(12),)], [(_mk_mixed(1),)])
    check(
        _pending_vr_across_calls,
        [(_mk_mixed(12), 3, _acache_cold_noop)],
        [(_mk_mixed(12), 4, _inspect_caller_locals), (_mk_mixed(12), 5, _raise_with_caller_locals)],
    )


##


@dc.dataclass(slots=True)
@dc.class_struct_options(no_gc=True, unboxed=True)
class _WriteOnceObj:
    box: object
    val: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    cnt: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')


def _clobber_opaque(x: int) -> int:
    return x * 2 + 1


def _clobber_opaque2(x: int) -> int:
    return x * 3 + 1


def _mutate_wo_escaped(o: _WriteOnceObj) -> int:
    o.box = 'mutated'
    o.val = 999
    return 1


def _mutate_caller_wo_via_frame(n: int) -> int:
    o = sys._getframe(1).f_locals['o']
    o.box = 'frame_mut'
    o.val = 777
    return n


def _wo_nonescaping_across_call(a: str, v: int, n: int, cb: ta.Callable[[int], int]) -> int:
    o = object.__new__(_WriteOnceObj)
    o.box = a
    o.val = v
    o.cnt = 0
    acc = 0
    for i in range(n):
        o.cnt += 1
        acc += cb(i) + o.val + len(o.box)
    # Non-escaping write-once `o.box` and `o.val` are forwarded across opaque `cb(i)`!
    return acc + o.cnt


def _wo_escape_mid_fn(a: str, v: int, cb: ta.Callable[[_WriteOnceObj], int]) -> tuple[object, int]:
    o = object.__new__(_WriteOnceObj)
    o.box = a
    o.val = v
    o.cnt = 0
    before = o.val
    cb(o)
    # After `o` escapes into `cb`, forwarding MUST stop so mutations to `o.box`/`o.val` are observed!
    return (o.box, before + o.val)


def _wo_frame_mut_fn(a: str, v: int, cb: ta.Callable[[int], int]) -> tuple[object, int]:
    o = object.__new__(_WriteOnceObj)
    o.box = a
    o.val = v
    o.cnt = 0
    cb(v)
    return (o.box, o.val)


class _QuietBox:
    __slots__ = ('x',)

    def __init__(self, x: int) -> None:
        self.x = x


class _LoudMutator:
    __slots__ = ('target',)

    def __init__(self, target: _QuietBox) -> None:
        self.target = target

    def __del__(self) -> None:
        self.target.x = 4242


def _forward_across_release(box: _QuietBox, make_tmp: ta.Callable[[_QuietBox], object]) -> int:
    first = box.x
    tmp = make_tmp(box)
    del tmp
    second = box.x
    return first + second


def test_forward_loads_nonescaping_write_once_and_quiet_release() -> None:
    """
    Verify `ForwardLoads._forward_nonescaping_write_once` and `Release(quiet=True)` forwarding:
    - Non-escaping `AllocInstance` write-once `LoadField`/`LoadMember` forward across opaque calls (guarded by
      `GuardNoFrameObject`).
    - Mid-function escape and `sys._getframe(1).f_locals` mutation observe the updated fields identically to CPython.
    - `ForwardLoads` forwards across `Release(quiet=True)` while still invalidating on non-quiet `__del__` releases.
    """

    with hir_session():
        md_wo = drive(
            _wo_nonescaping_across_call,
            [('hi', 7, 5, _clobber_opaque), ('abc', 3, 4, _clobber_opaque2)],
        )
        g_wo = graph_of(_wo_nonescaping_across_call)
        assert md_wo.get('kind') == 'hir', md_wo
        assert 'AllocInstance _WriteOnceObj' in g_wo, g_wo
        assert 'GuardNoFrameObject' in g_wo, g_wo
        # Write-once `.box` (`LoadField`) and `.val` (`LoadMember ... .val`) are forwarded across `cb(i)`!
        assert 'LoadField' not in g_wo, g_wo
        assert '.val' not in '\n'.join(ln for ln in g_wo.splitlines() if 'LoadMember' in ln), g_wo

        # Mid-function escape must stop forwarding after `cb(o)`.
        drive(_wo_escape_mid_fn, [('init', 10, lambda _o: 0), ('init', 10, lambda _o: 1)])
        assert _wo_escape_mid_fn('init', 10, _mutate_wo_escaped) == ('mutated', 1009)

        # `sys._getframe(1)` mutation invalidates `GuardNoFrameObject` and observes new field values.
        drive(_wo_frame_mut_fn, [('init', 10, _clobber_opaque), ('init', 10, _clobber_opaque2)])
        assert _wo_frame_mut_fn('init', 10, _mutate_caller_wo_via_frame) == ('frame_mut', 777)

        # Quiet release vs loud `__del__` release.
        drive(_forward_across_release, [lambda: (_QuietBox(10), lambda _b: _QuietBox(1))])
        b_loud = _QuietBox(10)
        assert _forward_across_release(b_loud, _LoudMutator) == 10 + 4242

    check(
        _wo_nonescaping_across_call,
        [('hi', 7, 5, _clobber_opaque), ('abc', 3, 4, _clobber_opaque2)],
        [('xyz', -3, 0, _clobber_opaque), ('', 0, 8, _clobber_opaque2)],
    )
    check(
        _wo_escape_mid_fn,
        [('init', 10, lambda _o: 0), ('init', 10, lambda _o: 1)],
        [('init', 10, _mutate_wo_escaped)],
    )
    check(
        _wo_frame_mut_fn,
        [('init', 10, _clobber_opaque), ('init', 10, _clobber_opaque2)],
        [('init', 10, _mutate_caller_wo_via_frame)],
    )
    check(
        _forward_across_release,
        [lambda: (_QuietBox(10), lambda _b: _QuietBox(1))],
        [lambda: (_QuietBox(10), _LoudMutator)],
    )
