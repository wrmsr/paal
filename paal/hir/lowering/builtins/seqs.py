"""`list` and `tuple` indexing, slicing, comparison, mutation, unpacking, and construction lowering."""
from ....llpy.lib.seqs import list_item_fast_inline as _ll_list_item_fast_inline
from ....llpy.lib.seqs import list_store_local_inline as _ll_list_store_local_inline
from ....llpy.lib.seqs import str_item_fast_inline as _ll_str_item_fast_inline
from ....llpy.lib.seqs import tuple_item_inline as _ll_tuple_item_inline
from ....mir.nodes import Const as MirConst
from ....mir.nodes import Phi as MirPhi
from ....mir.nodes import Ty
from ....mir.nodes import Value as MirValue
from ....utils import check
from ...ir.ops import BisectInt
from ...ir.ops import BuildList
from ...ir.ops import BuildTuple
from ...ir.ops import ConstInt
from ...ir.ops import Item
from ...ir.ops import ListAppend
from ...ir.ops import ListExtend
from ...ir.ops import ListRepeat
from ...ir.ops import ListReversePrefix
from ...ir.ops import ListSlice
from ...ir.ops import ListSliceStep
from ...ir.ops import ListToTuple
from ...ir.ops import StoreListInt
from ...ir.ops import StoreListSlice
from ...ir.ops import Tuple2Eq
from ...ir.ops import TupleCompare
from ...ir.ops import TupleConcat
from ...ir.ops import TupleEqual
from ...ir.ops import TupleItem
from ...ir.ops import TupleSlice
from ...ir.ops import TupleSplice
from ...ir.ops import UnpackItem
from ...ir.ops import UnpackList
from ..rules import Emitter
from ..rules import lowers
from .common import LL
from .common import LL_MTYPES
from .common import OBJ
from .common import emit_ll
from .common import steal_ref


##


_TUPLE_ORDER_CODES: frozendict[str, int] = frozendict({'lt': 0, 'le': 1, 'gt': 2, 'ge': 3})


@lowers(TupleEqual)
def _tuple_equal(e: Emitter, op: TupleEqual) -> MirValue | None:
    b = e.b
    eq = check.not_none(b.call(
        e.helper('ll_tuple_eq'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
        ty=Ty.W,
    ))
    e.must(b.cmp('csgew', eq, 0, ty=Ty.W), check.not_none(op.state))
    return b.cmp('ceqw' if op.negate else 'cnew', eq, 0, ty=Ty.W)


@lowers(Tuple2Eq)
def _tuple2_eq(e: Emitter, op: Tuple2Eq) -> MirValue | None:
    b = e.b
    eq = check.not_none(b.call(
        e.helper('ll_tuple2_eq'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.obj(op.args[2]))],
        ty=Ty.W,
    ))
    e.must(b.cmp('csgew', eq, 0, ty=Ty.W), check.not_none(op.state))
    return b.cmp('ceqw' if op.negate else 'cnew', eq, 0, ty=Ty.W)


@lowers(TupleCompare)
def _tuple_compare(e: Emitter, op: TupleCompare) -> MirValue | None:
    b = e.b
    code = MirConst(_TUPLE_ORDER_CODES[op.op])
    ln, rn = op.left_n, op.right_n
    if ln == 0 and rn == 0:
        rc = check.not_none(b.call(
            e.helper('ll_tuple_order_cmp'),
            [(Ty.W, code), (Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
            ty=Ty.W,
        ))
    elif ln == 2 and rn == 0:
        rc = check.not_none(b.call(
            e.helper('ll_tuple2_vs_tuple_order_cmp'),
            [
                (Ty.W, code),
                (Ty.L, e.obj(op.args[0])),
                (Ty.L, e.obj(op.args[1])),
                (Ty.L, e.obj(op.args[2])),
                (Ty.W, MirConst(0)),
            ],
            ty=Ty.W,
        ))
    elif ln == 0 and rn == 2:
        rc = check.not_none(b.call(
            e.helper('ll_tuple2_vs_tuple_order_cmp'),
            [
                (Ty.W, code),
                (Ty.L, e.obj(op.args[1])),
                (Ty.L, e.obj(op.args[2])),
                (Ty.L, e.obj(op.args[0])),
                (Ty.W, MirConst(1)),
            ],
            ty=Ty.W,
        ))
    elif ln == 2 and rn == 2:
        rc = check.not_none(b.call(
            e.helper('ll_tuple2_pair_order_cmp'),
            [
                (Ty.W, code),
                (Ty.L, e.obj(op.args[0])),
                (Ty.L, e.obj(op.args[1])),
                (Ty.L, e.obj(op.args[2])),
                (Ty.L, e.obj(op.args[3])),
            ],
            ty=Ty.W,
        ))
    elif ln == 3 and rn == 3:
        rc = check.not_none(b.call(
            e.helper('ll_tuple3_pair_order_cmp'),
            [
                (Ty.W, code),
                (Ty.L, e.obj(op.args[0])),
                (Ty.L, e.obj(op.args[1])),
                (Ty.L, e.obj(op.args[2])),
                (Ty.L, e.obj(op.args[3])),
                (Ty.L, e.obj(op.args[4])),
                (Ty.L, e.obj(op.args[5])),
            ],
            ty=Ty.W,
        ))
    else:
        raise AssertionError(f'unsupported TupleCompare shape {ln}:{rn}')
    e.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))
    return b.cmp('cnew', rc, 0, ty=Ty.W)


@lowers(TupleSlice)
def _tuple_slice(e: Emitter, op: TupleSlice) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('ll_tuple_slice'),
        [
            (Ty.L, e.obj(op.args[0])),
            (Ty.L, e.val(op.args[1])),
            (Ty.L, e.val(op.args[2])),
            (Ty.W, MirConst(op.none_mask)),
            (Ty.L, e.tid),
        ],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(TupleConcat)
def _tuple_concat(e: Emitter, op: TupleConcat) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('ll_tuple_concat'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(ListToTuple)
def _list_to_tuple(e: Emitter, op: ListToTuple) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('ll_list_to_tuple'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(TupleSplice)
def _tuple_splice(e: Emitter, op: TupleSplice) -> MirValue | None:
    b = e.b
    scratch = e.scratch
    ai = 0
    for p, kind in enumerate(op.kinds):
        base = p * 32
        b.store(MirConst(kind), scratch if base == 0 else b.add(scratch, base), ty=Ty.L)
        b.store(e.obj(op.args[ai]), b.add(scratch, base + 8), ty=Ty.L)
        if kind < 0:
            ai += 1
        else:
            if (kind & 1) == 0:
                b.store(e.val(op.args[ai + 1]), b.add(scratch, base + 16), ty=Ty.L)
            if (kind & 2) == 0:
                b.store(e.val(op.args[ai + 2]), b.add(scratch, base + 24), ty=Ty.L)
            ai += 3
    res = check.not_none(b.call(
        e.helper('ll_tuple_splice'),
        [(Ty.L, scratch), (Ty.L, MirConst(len(op.kinds))), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(TupleItem)
def _tuple_item(e: Emitter, op: TupleItem) -> MirValue | None:
    b = e.b
    item = b.load(b.add(e.obj(op.args[0]), OBJ.tuple_items_offset + 8 * op.index), ty=Ty.L)
    return b.sr_steal(item) if op.borrowed else b.sr_new(item)


@lowers(BuildTuple)
def _build_tuple(e: Emitter, op: BuildTuple) -> MirValue | None:
    b = e.b
    n = len(op.args)
    if n == 0:
        return e.const(())

    if n == 1:
        made = check.not_none(b.call(
            e.helper('ll_make_tuple1_steal'),
            [(Ty.L, steal_ref(e, op.args[0], op.owned[0])), (Ty.L, e.tstate), (Ty.L, e.tid)],
            ty=Ty.L,
        ))
    elif n == 2:
        made = check.not_none(b.call(
            e.helper('ll_make_tuple2_steal'),
            [
                (Ty.L, steal_ref(e, op.args[0], op.owned[0])),
                (Ty.L, steal_ref(e, op.args[1], op.owned[1])),
                (Ty.L, e.tstate),
                (Ty.L, e.tid),
            ],
            ty=Ty.L,
        ))
    elif n == 3:
        made = check.not_none(b.call(
            e.helper('ll_make_tuple3_steal'),
            [
                (Ty.L, steal_ref(e, op.args[0], op.owned[0])),
                (Ty.L, steal_ref(e, op.args[1], op.owned[1])),
                (Ty.L, steal_ref(e, op.args[2], op.owned[2])),
                (Ty.L, e.tstate),
                (Ty.L, e.tid),
            ],
            ty=Ty.L,
        ))
    else:
        for i, (arg, owned) in enumerate(zip(op.args, op.owned, strict=True)):
            b.store(steal_ref(e, arg, owned), b.add(e.scratch, 8 * i), ty=Ty.L)
        made = check.not_none(b.call(
            e.helper('ll_make_tuple_steal'),
            [(Ty.L, e.scratch), (Ty.L, MirConst(n)), (Ty.L, e.tstate), (Ty.L, e.tid)],
            ty=Ty.L,
        ))

    ok = e.cont()
    b.jnz_nonnull(made, ok, e.oom())
    b.block(ok)
    return b.sr_steal(made)


@lowers(Item)
def _item(e: Emitter, op: Item) -> MirValue | None:
    b = e.b
    obj, idx = e.obj(op.args[0]), e.val(op.args[1])
    state = check.not_none(op.state)
    if op.kind is tuple:
        item = check.not_none(emit_ll(
            e,
            _ll_tuple_item_inline,
            [(obj, LL_MTYPES['ptr']), (idx, LL_MTYPES['i64'])],
        ))
        if op.landing is not None:
            ok, absent = e.cont(), e.cont(cold=True)
            b.jnz_nonnull(item, ok, absent)
            b.block(absent, cold=True)
            e.land(op.landing, state)
            b.block(ok)
        else:
            e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
        return b.sr_steal(item) if op.borrowed else b.sr_new(item)

    if op.kind is str:
        fast_item = check.not_none(emit_ll(
            e,
            _ll_str_item_fast_inline,
            [(obj, LL_MTYPES['ptr']), (idx, LL_MTYPES['i64'])],
        ))
        fast_sr = b.or_(fast_item, OBJ.stackref_tag_refcnt)
        fast_blk = check.not_none(b.cur_block).label
        done, slow = e.cont(), e.cont(cold=True)
        b.jnz_nonnull(fast_item, done, slow)
        b.block(slow, cold=True)
        item = check.not_none(b.call(e.helper('ll_str_item'), [(Ty.L, obj), (Ty.L, idx)], ty=Ty.L))
        if op.landing is not None:
            slow_hit = e.cont(cold=True)
            slow_null = e.cont(cold=True)
            chk_oob = e.cont(cold=True)
            oob_blk = e.cont(cold=True)
            b.jnz_nonnull(item, slow_hit, slow_null)
            b.block(slow_null, cold=True)
            sz_s = b.load(b.add(obj, OBJ.unicode_length_offset), ty=Ty.L)
            neg_s = e.cont(cold=True)
            b.jnz(b.cmp('csltl', idx, 0, ty=Ty.W), neg_s, chk_oob)
            b.block(neg_s, cold=True)
            idx_s_adj = b.add(idx, sz_s)
            b.jmp(chk_oob)
            b.block(chk_oob, cold=True)
            eff_s = b.tmp()
            b.emit(MirPhi(eff_s, Ty.L, ((slow_null, idx), (neg_s, idx_s_adj))))
            b.jnz(b.cmp('cugel', eff_s, sz_s, ty=Ty.W), oob_blk, e.leave(state))
            b.block(oob_blk, cold=True)
            e.land(op.landing, state)
            b.block(slow_hit, cold=True)
        else:
            e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
        slow_sr = b.sr_steal(item)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
        return out

    check.state(op.kind is list)
    if len(op.args) == 4:
        buf = e.val(op.args[2])
        n = e.val(op.args[3])
        miss = e.leave(state)
        hoist_fast, hoist_ok, slow, done = (
            e.cont(), e.cont(), e.cont(cold=True), e.cont(),
        )
        b.jnz_nonnull(buf, hoist_fast, slow)
        b.block(hoist_fast)
        idx_op = op.args[1]
        if isinstance(idx_op, ConstInt) and idx_op.value >= 0:
            eff_idx = idx
        else:
            hoist_neg, hoist_chk = e.cont(cold=True), e.cont()
            b.jnz(b.cmp('csltl', idx, 0, ty=Ty.W), hoist_neg, hoist_chk)
            b.block(hoist_neg, cold=True)
            idx_adj = b.add(idx, n)
            b.jmp(hoist_chk)
            b.block(hoist_chk)
            eff_idx = b.tmp()
            b.emit(MirPhi(eff_idx, Ty.L, ((hoist_fast, idx), (hoist_neg, idx_adj))))
        b.jnz(b.cmp('cultl', eff_idx, n, ty=Ty.W), hoist_ok, miss)
        b.block(hoist_ok)
        elem = b.load(b.add(buf, b.shl(eff_idx, 3)), ty=Ty.L)
        fast_sr = b.sr_new(elem)
        fast_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(slow, cold=True)
        item = check.not_none(b.call(
            e.helper('ll_list_item'), [(Ty.L, obj), (Ty.L, idx), (Ty.L, e.tid)], ty=Ty.L,
        ))
        e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
        slow_sr = b.sr_steal(item)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
        return out

    if not e.inline_fast:
        if op.landing is not None:
            item = check.not_none(b.call(
                e.helper('ll_list_item_status'), [(Ty.L, obj), (Ty.L, idx), (Ty.L, e.tid)], ty=Ty.L,
            ))
            ok, absent = e.cont(), e.cont(cold=True)
            b.jnz_nonnull(item, ok, absent)
            b.block(absent, cold=True)
            e.land(op.landing, state)
            b.block(ok)
            return b.sr_steal(item)
        item = check.not_none(b.call(
            e.helper('ll_list_item'), [(Ty.L, obj), (Ty.L, idx), (Ty.L, e.tid)], ty=Ty.L,
        ))
        e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
        return b.sr_steal(item)

    list_fast_sr = check.not_none(emit_ll(
        e,
        _ll_list_item_fast_inline,
        [
            (obj, LL_MTYPES['ptr']),
            (idx, LL_MTYPES['i64']),
            (e.tid, LL_MTYPES['u64']),
        ],
    ))
    fast_blk = check.not_none(b.cur_block).label
    done, slow = e.cont(), e.cont(cold=True)
    b.jnz(b.cmp('cnel', list_fast_sr, OBJ.stackref_null, ty=Ty.W), done, slow)
    b.block(slow, cold=True)
    if op.landing is not None:
        item = check.not_none(b.call(
            e.helper('ll_list_item_status'), [(Ty.L, obj), (Ty.L, idx), (Ty.L, e.tid)], ty=Ty.L,
        ))
        slow_hit, absent = e.cont(cold=True), e.cont(cold=True)
        b.jnz_nonnull(item, slow_hit, absent)
        b.block(absent, cold=True)
        e.land(op.landing, state)
        b.block(slow_hit, cold=True)
    else:
        item = check.not_none(b.call(
            e.helper('ll_list_item'), [(Ty.L, obj), (Ty.L, idx), (Ty.L, e.tid)], ty=Ty.L,
        ))
        e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
    slow_sr = b.sr_steal(item)
    slow_blk = check.not_none(b.cur_block).label
    b.jmp(done)
    b.block(done)
    out = b.tmp()
    b.emit(MirPhi(out, Ty.L, ((fast_blk, list_fast_sr), (slow_blk, slow_sr))))
    return out


@lowers(ListSlice)
def _list_slice(e: Emitter, op: ListSlice) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('ll_list_slice'),
        [
            (Ty.L, e.obj(op.args[0])),
            (Ty.L, e.val(op.args[1])),
            (Ty.L, e.val(op.args[2])),
            (Ty.W, MirConst(op.none_mask)),
            (Ty.L, e.tid),
        ],
        ty=Ty.L,
    ))
    ok = e.cont()
    b.jnz_nonnull(res, ok, e.oom())
    b.block(ok)
    return b.sr_steal(res)


@lowers(ListSliceStep)
def _list_slice_step(e: Emitter, op: ListSliceStep) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('ll_list_slice_step'),
        [
            (Ty.L, e.obj(op.args[0])),
            (Ty.L, e.val(op.args[1])),
            (Ty.L, e.val(op.args[2])),
            (Ty.L, e.val(op.args[3])),
            (Ty.W, MirConst(op.none_mask)),
            (Ty.L, e.tid),
        ],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(StoreListSlice)
def _store_list_slice(e: Emitter, op: StoreListSlice) -> MirValue | None:
    b = e.b
    ok = check.not_none(b.call(
        e.helper('ll_list_store_slice'),
        [
            (Ty.L, e.obj(op.args[0])),
            (Ty.L, e.val(op.args[1])),
            (Ty.L, e.val(op.args[2])),
            (Ty.W, MirConst(op.none_mask)),
            (Ty.L, e.obj(op.args[3])),
            (Ty.L, e.tid),
        ],
        ty=Ty.W,
    ))
    e.must(ok, check.not_none(op.state))
    return None


@lowers(ListReversePrefix)
def _list_reverse_prefix(e: Emitter, op: ListReversePrefix) -> MirValue | None:
    b = e.b
    ok = check.not_none(b.call(
        e.helper('ll_list_reverse_prefix'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.val(op.args[1])), (Ty.L, e.tid)],
        ty=Ty.W,
    ))
    e.must(ok, check.not_none(op.state))
    return None


@lowers(BisectInt)
def _bisect_int(e: Emitter, op: BisectInt) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('ll_bisect_int'),
        [
            (Ty.L, e.obj(op.args[0])),
            (Ty.L, e.val(op.args[1])),
            (Ty.W, MirConst(1 if op.right else 0)),
            (Ty.L, e.tid),
        ],
        ty=Ty.L,
    ))
    e.must(b.cmp('csgel', res, 0, ty=Ty.W), check.not_none(op.state))
    return res


@lowers(ListRepeat)
def _list_repeat(e: Emitter, op: ListRepeat) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('ll_list_repeat'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.val(op.args[1])), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(BuildList)
def _build_list(e: Emitter, op: BuildList) -> MirValue | None:
    b = e.b
    n = len(op.args)
    if n == 0:
        made = check.not_none(b.call(
            e.helper('ll_new_empty_list'),
            [(Ty.L, e.tstate), (Ty.L, e.tid)],
            ty=Ty.L,
        ))
    else:
        for i, (arg, owned) in enumerate(zip(op.args, op.owned, strict=True)):
            b.store(steal_ref(e, arg, owned), b.add(e.scratch, 8 * i), ty=Ty.L)
        made = check.not_none(b.call(
            e.helper('ll_make_list_steal'),
            [(Ty.L, e.scratch), (Ty.L, MirConst(n)), (Ty.L, e.tid)],
            ty=Ty.L,
        ))

    ok = e.cont()
    b.jnz_nonnull(made, ok, e.oom())
    b.block(ok)
    return b.sr_steal(made)


def _emit_list_unlocked_guard(
        e: Emitter,
        lst_o: MirValue,
        mtx_addr: MirValue,
        fast_unlocked: str,
        try_lock: str,
) -> None:
    b = e.b
    chk_u, chk_tid, chk_sh = e.cont(), e.cont(), e.cont()
    mtx = b.load(mtx_addr, ty=Ty.W, op='loadub', atomic='relaxed')
    b.jnz(b.cmp('ceqw', mtx, 0, ty=Ty.W), chk_u, try_lock)
    b.block(chk_u)
    loc = b.load_u32(b.add(lst_o, OBJ.ob_ref_local_offset), atomic='relaxed')
    b.jnz(b.cmp('ceqw', loc, 1, ty=Ty.W), chk_tid, try_lock)
    b.block(chk_tid)
    otid = b.load(b.add(lst_o, OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', otid, e.tid, ty=Ty.W), chk_sh, try_lock)
    b.block(chk_sh)
    sh = b.load(b.add(lst_o, OBJ.ob_ref_shared_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', sh, 0, ty=Ty.W), fast_unlocked, try_lock)


def _emit_list_append_locked(
        e: Emitter,
        lst_o: MirValue,
        item_sr: MirValue,
        mtx_addr: MirValue,
        try_lock: str,
        done: str,
        slow: str,
) -> None:
    b = e.b
    locked_chk, do_locked, unlock_slow, unlock_fail, ul_slow = (
        e.cont(cold=True), e.cont(cold=True), e.cont(cold=True), e.cont(cold=True), e.cont(cold=True),
    )
    b.block(try_lock, cold=True)
    b.jnz(b.casb(mtx_addr, 0, 1), locked_chk, slow)
    b.block(locked_chk, cold=True)
    sz1 = b.load(b.add(lst_o, OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
    alloc1 = b.load(b.add(lst_o, LL['list_allocated_offset']), ty=Ty.L)
    b.jnz(b.cmp('csltl', sz1, alloc1, ty=Ty.W), do_locked, unlock_fail)
    b.block(do_locked, cold=True)
    items1 = b.load(b.add(lst_o, OBJ.list_items_offset), ty=Ty.L)
    b.store(b.sr_as_obj_steal(item_sr), b.add(items1, b.shl(sz1, 3)), ty=Ty.L, op='stlrl')
    b.store(b.add(sz1, 1), b.add(lst_o, OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.casb(mtx_addr, 1, 0), done, unlock_slow)
    b.block(unlock_slow, cold=True)
    b.call(e.helper('PyMutex_Unlock'), [(Ty.L, mtx_addr)], ty=None)
    b.jmp(done)
    b.block(unlock_fail, cold=True)
    b.jnz(b.casb(mtx_addr, 1, 0), slow, ul_slow)
    b.block(ul_slow, cold=True)
    b.call(e.helper('PyMutex_Unlock'), [(Ty.L, mtx_addr)], ty=None)
    b.jmp(slow)


def _emit_list_append_inline_fast(e: Emitter, lst_o: MirValue, item_sr: MirValue) -> None:
    """Direct MIR for `list_append_local_inline` (avoids `emit_inline`/`ast.parse` on every `ListAppend`)."""

    b = e.b
    done, slow = e.cont(), e.cont(cold=True)
    fast_unlocked, do_unlocked, try_lock = e.cont(), e.cont(), e.cont(cold=True)

    mtx_addr = b.add(lst_o, LL['ob_mutex_offset'])
    _emit_list_unlocked_guard(e, lst_o, mtx_addr, fast_unlocked, try_lock)

    b.block(fast_unlocked)
    sz0 = b.load(b.add(lst_o, OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
    alloc0 = b.load(b.add(lst_o, LL['list_allocated_offset']), ty=Ty.L)
    b.jnz(b.cmp('csltl', sz0, alloc0, ty=Ty.W), do_unlocked, slow)
    b.block(do_unlocked)
    items0 = b.load(b.add(lst_o, OBJ.list_items_offset), ty=Ty.L)
    b.store(b.sr_as_obj_steal(item_sr), b.add(items0, b.shl(sz0, 3)), ty=Ty.L)
    b.store(b.add(sz0, 1), b.add(lst_o, OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
    b.jmp(done)

    _emit_list_append_locked(e, lst_o, item_sr, mtx_addr, try_lock, done, slow)

    b.block(slow, cold=True)
    rc = check.not_none(b.call(
        e.helper('ll_list_append_steal'),
        [(Ty.L, lst_o), (Ty.L, item_sr), (Ty.L, e.tid)],
        ty=Ty.W,
    ))
    b.jnz(b.cmp('csltw', rc, 0, ty=Ty.W), e.oom(), done)
    b.block(done)


@lowers(ListAppend)
def _list_append(e: Emitter, op: ListAppend) -> MirValue | None:
    b = e.b
    lst, item = op.args
    lst_o = e.obj(lst)
    item_sr = steal_ref(e, item, op.owned)
    if not e.inline_fast:
        rc = check.not_none(b.call(
            e.helper('ll_list_append_steal'),
            [(Ty.L, lst_o), (Ty.L, item_sr), (Ty.L, e.tid)],
            ty=Ty.W,
        ))
        ok = e.cont()
        b.jnz(b.cmp('csltw', rc, 0, ty=Ty.W), e.oom(), ok)
        b.block(ok)
        return None

    _emit_list_append_inline_fast(e, lst_o, item_sr)
    return None


@lowers(ListExtend)
def _list_extend(e: Emitter, op: ListExtend) -> MirValue | None:
    b = e.b
    lst, seq = op.args
    rc = check.not_none(b.call(
        e.helper('ll_list_extend_seq'),
        [(Ty.L, e.obj(lst)), (Ty.L, e.obj(seq))],
        ty=Ty.W,
    ))
    not_oom = e.cont()
    b.jnz(b.cmp('csltw', rc, 0, ty=Ty.W), e.oom(), not_oom)
    b.block(not_oom)
    e.must(b.cmp('ceqw', rc, 0, ty=Ty.W), check.not_none(op.state))
    return None


@lowers(StoreListInt)
def _store_list_int(e: Emitter, op: StoreListInt) -> MirValue | None:
    b = e.b
    lst, idx, val = op.args[0], op.args[1], op.args[2]
    lst_o = e.obj(lst)
    idx_v = e.val(idx)
    val_sr = steal_ref(e, val, op.owned)
    state = check.not_none(op.state)

    if len(op.args) == 5:
        buf = e.val(op.args[3])
        n = e.val(op.args[4])
        miss = e.leave(state)
        hoist_fast, hoist_ok, slow, done = (
            e.cont(), e.cont(), e.cont(cold=True), e.cont(),
        )
        b.jnz_nonnull(buf, hoist_fast, slow)
        b.block(hoist_fast)
        if isinstance(idx, ConstInt) and idx.value >= 0:
            eff_idx = idx_v
        else:
            hoist_neg, hoist_chk = e.cont(cold=True), e.cont()
            b.jnz(b.cmp('csltl', idx_v, 0, ty=Ty.W), hoist_neg, hoist_chk)
            b.block(hoist_neg, cold=True)
            idx_adj = b.add(idx_v, n)
            b.jmp(hoist_chk)
            b.block(hoist_chk)
            eff_idx = b.tmp()
            b.emit(MirPhi(eff_idx, Ty.L, ((hoist_fast, idx_v), (hoist_neg, idx_adj))))
        b.jnz(b.cmp('cultl', eff_idx, n, ty=Ty.W), hoist_ok, miss)
        b.block(hoist_ok)
        slot = b.add(buf, b.shl(eff_idx, 3))
        old_fast = b.load(slot, ty=Ty.L)
        # Release store keeps concurrent lock-free QSBR readers (`list_get_item_ref` / `UnpackList`) TSan-clean.
        b.store(b.sr_as_obj_steal(val_sr), slot, ty=Ty.L, op='stlrl')
        fast_sr = b.sr_steal(old_fast)
        fast_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(slow, cold=True)
        old = check.not_none(b.call(
            e.helper('ll_store_subscr_list_int_keep'),
            [(Ty.L, lst_o), (Ty.L, idx_v), (Ty.L, val_sr), (Ty.L, e.tid)],
            ty=Ty.L,
        ))
        e.must(b.cmp('cnel', old, 0, ty=Ty.W), state)
        slow_sr = b.sr_steal(old)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
        return out

    if not e.inline_fast:
        old = check.not_none(b.call(
            e.helper('ll_store_subscr_list_int_keep'),
            [(Ty.L, lst_o), (Ty.L, idx_v), (Ty.L, val_sr), (Ty.L, e.tid)],
            ty=Ty.L,
        ))
        e.must(b.cmp('cnel', old, 0, ty=Ty.W), state)
        return b.sr_steal(old)

    fast_old = check.not_none(emit_ll(
        e,
        _ll_list_store_local_inline,
        [
            (lst_o, LL_MTYPES['ptr']),
            (idx_v, LL_MTYPES['i64']),
            (val_sr, LL_MTYPES['sr']),
            (e.tid, LL_MTYPES['u64']),
        ],
        syms={'PyMutex_Unlock': e.address('PyMutex_Unlock')},
    ))
    fast_sr = b.sr_steal(fast_old)
    fast_blk = check.not_none(b.cur_block).label
    done, slow = e.cont(), e.cont(cold=True)
    b.jnz_nonnull(fast_old, done, slow)
    b.block(slow, cold=True)
    old = check.not_none(b.call(
        e.helper('ll_store_subscr_list_int_keep'),
        [(Ty.L, lst_o), (Ty.L, idx_v), (Ty.L, val_sr), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', old, 0, ty=Ty.W), state)
    slow_sr = b.sr_steal(old)
    slow_blk = check.not_none(b.cur_block).label
    b.jmp(done)
    b.block(done)
    out = b.tmp()
    b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
    return out


@lowers(UnpackList)
def _unpack_list(e: Emitter, op: UnpackList) -> MirValue | None:
    b = e.b
    lst = e.obj(op.args[0])
    state = check.not_none(op.state)
    if not e.inline_fast or op.size > 4:
        ok = check.not_none(b.call(
            e.helper('ll_unpack_list'),
            [(Ty.L, lst), (Ty.L, MirConst(op.size)), (Ty.L, e.scratch), (Ty.L, e.tid)],
            ty=Ty.W,
        ))
        e.must(ok, state)
        return None

    miss = e.leave(state)
    if op.size == 0:
        sz0 = b.load(b.add(lst, OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
        done0 = e.cont()
        b.jnz(b.cmp('ceql', sz0, 0, ty=Ty.W), done0, miss)
        b.block(done0)
        return None

    # Free-threaded lock-free QSBR inline fast path (matching CPython 3.15t `_PyList_GetItemRefNoLock`):
    # avoids `mutex_trylock`/`mutex_unlock` and out-of-line calls for aliased thread-owned or shared lists.
    fast, sz_ok, items_ok, cap_ok, slow, done = (
        e.cont(), e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont(),
    )
    rb_lbls = [slow] + [e.cont(cold=True) for _ in range(op.size - 1)]

    owned = b.cmp('ceql', b.load(b.add(lst, OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed'), e.tid, ty=Ty.W)
    shared = b.and_(
        b.load(b.add(lst, OBJ.ob_gc_bits_offset), ty=Ty.W, op='loadub', atomic='relaxed'),
        OBJ.gc_bits_shared,
        ty=Ty.W,
    )
    b.jnz(b.or_(owned, shared, ty=Ty.W), fast, slow)

    b.block(fast)
    sz = b.load(b.add(lst, OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', sz, op.size, ty=Ty.W), sz_ok, miss)

    b.block(sz_ok)
    items = b.load(b.add(lst, OBJ.list_items_offset), ty=Ty.L, op='ldarl')
    b.jnz_nonnull(items, items_ok, slow)

    b.block(items_ok)
    cap = b.load(b.sub(items, 8), ty=Ty.L)
    b.jnz(b.cmp('cugel', cap, op.size, ty=Ty.W), cap_ok, slow)

    b.block(cap_ok)
    for o in range(op.size):
        elem = b.load(b.add(items, (op.size - 1 - o) * 8), ty=Ty.L, op='ldarl')
        has_elem, chk_tid, do_imm, do_loc, store_el = (
            e.cont(), e.cont(), e.cont(cold=True), e.cont(), e.cont(),
        )
        b.jnz_nonnull(elem, has_elem, rb_lbls[o])
        b.block(has_elem)
        loc_at = b.add(elem, OBJ.ob_ref_local_offset)
        nxt = b.add(b.load_u32(loc_at, atomic='relaxed'), 1, ty=Ty.W)
        b.jnz(b.cmp('ceqw', nxt, 0, ty=Ty.W), do_imm, chk_tid)
        b.block(do_imm, cold=True)
        imm_ref = b.or_(elem, OBJ.stackref_tag_refcnt)
        b.jmp(store_el)
        b.block(chk_tid)
        etid = b.load(b.add(elem, OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed')
        b.jnz(b.cmp('ceql', etid, e.tid, ty=Ty.W), do_loc, rb_lbls[o])
        b.block(do_loc)
        b.store(nxt, loc_at, ty=Ty.W, atomic='relaxed')
        loc_ref = b.sr_steal(elem)
        b.jmp(store_el)
        b.block(store_el)
        ref = b.tmp()
        b.emit(MirPhi(ref, Ty.L, ((do_imm, imm_ref), (do_loc, loc_ref))))
        b.store(ref, b.add(e.scratch, o * 8), ty=Ty.L)

    b.jmp(done)
    for k in range(op.size - 1, 0, -1):
        b.block(rb_lbls[k], cold=True)
        b.sr_xclose(b.load(b.add(e.scratch, (k - 1) * 8), ty=Ty.L))
        b.jmp(rb_lbls[k - 1])

    b.block(slow, cold=True)
    ok = check.not_none(b.call(
        e.helper('ll_unpack_list'),
        [(Ty.L, lst), (Ty.L, MirConst(op.size)), (Ty.L, e.scratch), (Ty.L, e.tid)],
        ty=Ty.W,
    ))
    b.jnz(ok, done, miss)
    b.block(done)
    return None


@lowers(UnpackItem)
def _unpack_item(e: Emitter, op: UnpackItem) -> MirValue | None:
    return e.b.load(e.b.add(e.scratch, 8 * op.index), ty=Ty.L)
