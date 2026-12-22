import enum
import gc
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
@dc.class_options(no_gc=True, unboxed=True)
class _Sym:
    type: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    id: int = dc.field(default=0) | dc.field_options(unboxed='i32')


_SYM0 = _Sym()


@dc.dataclass(slots=True)
@dc.class_options(unboxed=True, packed=True)
class _InsPacked:
    op: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    cls: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    to: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    arg0: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    arg1: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    iid: int = dc.field(default=0) | dc.field_options(unboxed='i32')


@dc.dataclass(slots=True)
@dc.class_options(unboxed=True, packed=True)
class _TmpPacked:
    name: str = ''
    use_off: int = dc.field(default=-1) | dc.field_options(unboxed='i32')
    nuse: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    bid: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    cost: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    slot: int = dc.field(default=-1) | dc.field_options(unboxed='i32')
    cls: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    phi: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    alias_sym: _Sym = dc.field(default=_SYM0) | dc.field_options(inline=True)
    opt_sym: _Sym | None = dc.field(default=None) | dc.field_options(inline=True)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed=True, packed=True)
class _FrozenPacked:
    x: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    y: int = dc.field(default=0) | dc.field_options(unboxed='i32')


@dc.dataclass(slots=True)
class _BlkPacked:
    ins: dc.Packed[_InsPacked] = dc.field(default_factory=lambda: dc.Packed(_InsPacked))


class _IdxEnum(enum.IntEnum):
    FIRST = 0
    SECOND = 1


class _WeakBox:
    pass


def _mk_ins(n: int) -> dc.Packed[_InsPacked]:
    s = dc.Packed(_InsPacked)
    for k in range(n):
        s.append(_InsPacked(k & 63, k & 3, k, (k + 1) % max(n, 1), (k + 2) % max(n, 1), k))
    return s


def _mk_tmps(n: int) -> dc.Packed[_TmpPacked]:
    s = dc.Packed(_TmpPacked)
    for k in range(n):
        opt = _Sym(k & 7, k * 3) if (k & 1) == 0 else None
        s.append(_TmpPacked(f't{k}', k, 0, k & 7, k * 10, -1, k & 3, 0, _Sym(k & 3, k * 2), opt))
    return s


def _mk_frozen() -> dc.Packed[_FrozenPacked]:
    s = dc.Packed(_FrozenPacked)
    for k in range(6):
        s.append(_FrozenPacked(k, k * 2))
    return s


##


def _sum_range(ins: dc.Packed[_InsPacked]) -> int:
    tot = 0
    for idx in range(len(ins)):
        i = ins[idx]
        tot += i.op + i.arg0 + i.arg1
    return tot


def _mutate_range(ins: dc.Packed[_InsPacked]) -> int:
    for idx in range(len(ins)):
        i = ins[idx]
        i.op = i.op + 1
        i.arg0 = i.arg1
    return len(ins)


def _chuse_like(tmps: dc.Packed[_TmpPacked], t: int, du: int, cost: int) -> int:
    tm = tmps[t]
    tm.nuse += du
    tm.cost += cost
    return tm.nuse + tm.cost


def _scatter_like(ins: dc.Packed[_InsPacked], tmps: dc.Packed[_TmpPacked]) -> int:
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


def _append_ins(dst: dc.Packed[_InsPacked], op: int, cls: int, to: int, a0: int, a1: int) -> int:
    dst.append(_InsPacked(op, cls, to, a0, a1, 0))
    return len(dst)


def _setitem_ins(dst: dc.Packed[_InsPacked], idx: int, op: int, cls: int, to: int, a0: int, a1: int) -> int:
    dst[idx] = _InsPacked(op, cls, to, a0, a1, idx)
    return dst[idx].op


def _read_inline_sym(tmps: dc.Packed[_TmpPacked], idx: int) -> int:
    tm = tmps[idx]
    s = tm.alias_sym
    return s.type + s.id


def _nested_blks_sum(blks: list[_BlkPacked]) -> int:
    tot = 0
    for b in blks:
        ins = b.ins
        for idx in range(len(ins)):
            i = ins[idx]
            tot += i.op + i.arg0
    return tot


def test_packed_hir_zero_alloc_and_arraybuf_hoisting() -> None:
    """Core `dc.Packed[T]` hot patterns compile frameless with 0 view/row allocs and hoisted `ArrayBuf('ba')`."""

    ins = _mk_ins(40)
    tmps = _mk_tmps(40)
    blks = [_BlkPacked(_mk_ins(20)), _BlkPacked(_mk_ins(25))]

    cases: list[tuple[ta.Callable[..., ta.Any], list[tuple[ta.Any, ...]], int]] = [
        (_sum_range, [(ins,)], 1),
        (_mutate_range, [(ins,)], 1),
        (_chuse_like, [(tmps, 5, 1, 3)], 0),
        (_scatter_like, [(ins, tmps)], 1),
        (_append_ins, [(_mk_ins(4), 1, 2, 3, 4, 5)], 0),
        (_setitem_ins, [(ins, 5, 1, 2, 3, 4, 5)], 0),
        (_read_inline_sym, [(tmps, 5)], 0),
        (_nested_blks_sum, [(blks,)], 1),
    ]

    with hir_session(memory_model='relaxed'):
        for fn, typical, min_bufs in cases:
            md = drive(fn, typical)
            g = graph_of(fn)
            assert md.get('kind') == 'hir', (fn.__name__, md)
            assert md.get('frameless_offset') is not None, (fn.__name__, md, g)
            assert 'AllocInstance' not in g, (fn.__name__, g)
            assert 'CallRecord' not in g, (fn.__name__, g)
            assert 'Call ' not in g, (fn.__name__, g)
            assert g.count("ArrayBuf 'ba'") >= min_bufs, (fn.__name__, min_bufs, g)

        # Verify `_append_ins` lowers to native `ByteArrayExtendZero` + `StructPackInto`.
        g_app = graph_of(_append_ins)
        assert 'ByteArrayExtendZero' in g_app and 'StructPackInto' in g_app, g_app

        # Verify `_sum_range` inner loop has zero `BoxInt`, `GuardCell`, `GuardClassVersion`, or `LoadField`.
        g_sum = graph_of(_sum_range)
        loop_part = g_sum.split('for_iter range', 1)[1].split('b3:', 1)[0]
        for forbidden in ('BoxInt', 'SwapLocal', 'GuardCell', 'GuardClassVersion', 'LoadField', 'Length'):
            assert forbidden not in loop_part, (forbidden, g_sum)


##


def _index_get_op(ins: dc.Packed[_InsPacked], idx: ta.Any) -> ta.Any:
    r = ins[idx]
    if isinstance(r, dc.Packed):
        return len(r)
    return r.op


def _index_set_row(ins: dc.Packed[_InsPacked], idx: ta.Any, val: ta.Any) -> int:
    ins[idx] = val
    return len(ins)


def _replace_view_row(tmps: dc.Packed[_TmpPacked], idx: int, new_cost: int) -> tuple[str, int, int]:
    tm = tmps[idx]
    cp0 = dc.replace(tm)
    cp1 = dc.replace(tm, cost=new_cost)
    assert type(cp0) is _TmpPacked and type(cp1) is _TmpPacked
    return (cp0.name, cp0.cost, cp1.cost)


def _nullable_inline_cycle(tmps: dc.Packed[_TmpPacked], idx: int, s: _Sym | None) -> int:
    tm = tmps[idx]
    prev = tm.opt_sym
    tm.opt_sym = s
    cur = tm.opt_sym
    p_val = -1 if prev is None else prev.type * 100 + prev.id
    c_val = -1 if cur is None else cur.type * 100 + cur.id
    return p_val + c_val


def _frozen_read_or_write(rows: dc.Packed[_FrozenPacked], idx: int, do_write: bool) -> int:
    r = rows[idx]
    if do_write:
        r.x = 99  # type: ignore[misc]
    return r.x + r.y


@pytest.mark.parametrize(
    ('name', 'fn', 'typical', 'others'),
    [
        (
            'index_get_op',
            _index_get_op,
            [(_mk_ins(10), 0), (_mk_ins(10), 3), (_mk_ins(10), -1)],
            [
                (_mk_ins(10), -10),
                (_mk_ins(10), 10),
                (_mk_ins(10), -11),
                (_mk_ins(10), slice(1, 5)),
                (_mk_ins(10), slice(None, None, -2)),
                (_mk_ins(10), _IdxEnum.SECOND),
                (_mk_ins(10), 'bad'),
            ],
        ),
        (
            'index_set_row',
            _index_set_row,
            [lambda: (_mk_ins(6), 2, _InsPacked(9, 1, 2, 3, 4, 5))],
            [
                lambda: (_mk_ins(6), -1, _InsPacked(8, 1, 2, 3, 4, 5)),
                lambda: (_mk_ins(6), 99, _InsPacked(8, 1, 2, 3, 4, 5)),
                lambda: (_mk_ins(6), 2, 'bad'),
                lambda: (_mk_ins(6), slice(1, 3), [_InsPacked(1, 2, 3, 4, 5, 6)]),
            ],
        ),
        (
            'replace_view_row',
            _replace_view_row,
            [(_mk_tmps(6), 0, 77), (_mk_tmps(6), 3, 88)],
            [(_mk_tmps(6), -1, 99), (_mk_tmps(6), 10, 99)],
        ),
        (
            'nullable_inline_cycle',
            _nullable_inline_cycle,
            [lambda: (_mk_tmps(6), 0, _Sym(2, 5)), lambda: (_mk_tmps(6), 1, None)],
            [
                lambda: (_mk_tmps(6), 0, None),
                lambda: (_mk_tmps(6), 1, _Sym(3, 7)),
                lambda: (_mk_tmps(6), 0, 'bad'),
                lambda: (_mk_tmps(6), 99, None),
            ],
        ),
        (
            'frozen_read_or_write',
            _frozen_read_or_write,
            [(_mk_frozen(), 0, False), (_mk_frozen(), 3, False)],
            [(_mk_frozen(), 0, True), (_mk_frozen(), 99, False)],
        ),
        (
            'sum_and_scatter',
            _scatter_like,
            [lambda: (_mk_ins(12), _mk_tmps(16))],
            [lambda: (_mk_ins(0), _mk_tmps(4)), lambda: (_mk_ins(20), _mk_tmps(4))],
        ),
    ],
)
def test_packed_hir_parity_and_cold_exits(
        name: str,
        fn: ta.Callable[..., ta.Any],
        typical: list[ta.Any],
        others: list[ta.Any],
) -> None:
    check(fn, typical, others)


def test_packed_hir_replace_reversed_and_refcounts() -> None:
    def do_rev(dst: dc.Packed[_TmpPacked], src: dc.Packed[_TmpPacked], n: int) -> int:
        dst.replace_reversed(src, n)
        acc = 0
        for i in range(len(dst)):
            acc += dst[i].use_off + dst[i].cost
        return acc

    check(
        do_rev,
        [
            lambda: (_mk_tmps(4), _mk_tmps(12), 10),
            lambda: (_mk_tmps(12), _mk_tmps(12), 5),
        ],
        [
            lambda: (_mk_tmps(10), _mk_tmps(10), 0),
            lambda: (_mk_tmps(4), _mk_tmps(4), -1),
            lambda: (_mk_tmps(4), _mk_tmps(4), 9),
        ],
    )

    @dc.dataclass(slots=True)
    @dc.class_options(unboxed=True, packed=True)
    class _RefRow:
        x: int = dc.field(default=0) | dc.field_options(unboxed='i32')
        ref: ta.Any = None

    def shrink_drop(v: dc.Packed[_RefRow], src: dc.Packed[_RefRow], n: int) -> int:
        v.replace_reversed(src, n)
        return len(v)

    with hir_session():
        s0 = dc.Packed(_RefRow, [_RefRow(i, None) for i in range(4)])
        d0 = dc.Packed(_RefRow, [_RefRow(i, None) for i in range(10)])
        drive(shrink_drop, [(d0, s0, 2)])

        box = _WeakBox()
        wref = weakref.ref(box)
        dst = dc.Packed(_RefRow, [_RefRow(i, box if i == 9 else None) for i in range(10)])
        del box
        gc.collect()
        assert wref() is not None
        assert shrink_drop(dst, s0, 2) == 2
        gc.collect()
        assert wref() is None
