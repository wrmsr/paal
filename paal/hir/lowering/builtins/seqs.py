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
            [(Ty.L, steal_ref(e, op.args[0], op.owned[0])), (Ty.L, e.tid)],
            ty=Ty.L,
        ))
    elif n == 2:
        made = check.not_none(b.call(
            e.helper('ll_make_tuple2_steal'),
            [
                (Ty.L, steal_ref(e, op.args[0], op.owned[0])),
                (Ty.L, steal_ref(e, op.args[1], op.owned[1])),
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
                (Ty.L, e.tid),
            ],
            ty=Ty.L,
        ))
    else:
        for i, (arg, owned) in enumerate(zip(op.args, op.owned, strict=True)):
            b.store(steal_ref(e, arg, owned), b.add(e.scratch, 8 * i), ty=Ty.L)
        made = check.not_none(b.call(
            e.helper('ll_make_tuple_steal'),
            [(Ty.L, e.scratch), (Ty.L, MirConst(n)), (Ty.L, e.tid)],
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
    if op.kind is tuple:
        item = check.not_none(emit_ll(
            e,
            _ll_tuple_item_inline,
            [(obj, LL_MTYPES['ptr']), (idx, LL_MTYPES['i64'])],
        ))
        e.must(b.cmp('cnel', item, 0, ty=Ty.W), check.not_none(op.state))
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
        e.must(b.cmp('cnel', item, 0, ty=Ty.W), check.not_none(op.state))
        slow_sr = b.sr_steal(item)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
        return out

    check.state(op.kind is list)
    if not e.inline_fast:
        item = check.not_none(b.call(
            e.helper('ll_list_item'), [(Ty.L, obj), (Ty.L, idx), (Ty.L, e.tid)], ty=Ty.L,
        ))
        e.must(b.cmp('cnel', item, 0, ty=Ty.W), check.not_none(op.state))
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
    item = check.not_none(b.call(
        e.helper('ll_list_item'), [(Ty.L, obj), (Ty.L, idx), (Ty.L, e.tid)], ty=Ty.L,
    ))
    e.must(b.cmp('cnel', item, 0, ty=Ty.W), check.not_none(op.state))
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
            (Ty.L, e.tstate),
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
            (Ty.L, e.tstate),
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
            (Ty.L, e.tstate),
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
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.val(op.args[1])), (Ty.L, e.tstate)],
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
        made = check.not_none(b.call(e.helper('PyList_New'), [(Ty.L, MirConst(0))], ty=Ty.L))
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
    chk_u, chk_tid, chk_sh, chk_st, chk_hd = e.cont(), e.cont(), e.cont(), e.cont(), e.cont()
    mtx = b.load(mtx_addr, ty=Ty.W, op='loadub', atomic='relaxed')
    b.jnz(b.cmp('ceqw', mtx, 0, ty=Ty.W), chk_u, try_lock)
    b.block(chk_u)
    loc = b.load_u32(b.add(lst_o, OBJ.ob_ref_local_offset), atomic='relaxed')
    b.jnz(b.cmp('ceqw', loc, 1, ty=Ty.W), chk_tid, chk_st)
    b.block(chk_tid)
    otid = b.load(b.add(lst_o, OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', otid, e.tid, ty=Ty.W), chk_sh, chk_st)
    b.block(chk_sh)
    sh = b.load(b.add(lst_o, OBJ.ob_ref_shared_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', sh, 0, ty=Ty.W), fast_unlocked, chk_st)
    b.block(chk_st)
    st = b.load(MirConst(LL['st_head_addr']), ty=Ty.L, op='ldarl')
    b.jnz(b.cmp('cnel', st, 0, ty=Ty.W), chk_hd, try_lock)
    b.block(chk_hd)
    hd = b.load(MirConst(LL['interp_threads_head_addr']), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', hd, st, ty=Ty.W), fast_unlocked, try_lock)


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
    lst, idx, val = op.args
    lst_o = e.obj(lst)
    idx_v = e.val(idx)
    val_sr = steal_ref(e, val, op.owned)
    if not e.inline_fast:
        old = check.not_none(b.call(
            e.helper('ll_store_subscr_list_int_keep'),
            [(Ty.L, lst_o), (Ty.L, idx_v), (Ty.L, val_sr), (Ty.L, e.tid)],
            ty=Ty.L,
        ))
        e.must(b.cmp('cnel', old, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(old)

    fast_old = check.not_none(emit_ll(
        e,
        _ll_list_store_local_inline,
        [
            (lst_o, LL_MTYPES['ptr']),
            (idx_v, LL_MTYPES['i64']),
            (val_sr, LL_MTYPES['sr']),
            (e.tstate, LL_MTYPES['ptr']),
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
    e.must(b.cmp('cnel', old, 0, ty=Ty.W), check.not_none(op.state))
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
    chk_st, chk_hd, fast, slow, done = e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont()
    mtx = b.load(b.add(lst, LL['ob_mutex_offset']), ty=Ty.W, op='loadub', atomic='relaxed')
    b.jnz(b.cmp('ceqw', mtx, 0, ty=Ty.W), chk_st, slow)
    b.block(chk_st)
    st = b.load(MirConst(LL['st_head_addr']), ty=Ty.L, op='ldarl')
    b.jnz(b.cmp('cnel', st, 0, ty=Ty.W), chk_hd, slow)
    b.block(chk_hd)
    hd = b.load(MirConst(LL['interp_threads_head_addr']), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', hd, st, ty=Ty.W), fast, slow)
    b.block(fast)
    sz = b.load(b.add(lst, OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
    sz_ok = e.cont()
    b.jnz(b.cmp('ceql', sz, op.size, ty=Ty.W), sz_ok, miss)
    b.block(sz_ok)
    items = b.load(b.add(lst, OBJ.list_items_offset), ty=Ty.L)
    for o in range(op.size):
        elem = b.load(b.add(items, (op.size - 1 - o) * 8), ty=Ty.L)
        b.store(b.sr_new(elem), b.add(e.scratch, o * 8), ty=Ty.L)

    b.jmp(done)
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
