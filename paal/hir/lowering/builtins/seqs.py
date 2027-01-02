"""`list` and `tuple` indexing, slicing, comparison, mutation, unpacking, and construction lowering."""
import typing as ta

from ....llpy.lib.bytes_ import str_item_fast_inline as _ll_str_item_fast_inline
from ....llpy.lib.lists import list_item_fast_inline as _ll_list_item_fast_inline
from ....llpy.lib.lists import list_store_local_inline as _ll_list_store_local_inline
from ....llpy.lib.tuples import tuple_item_inline as _ll_tuple_item_inline
from ....llpy.types import MTYPES as LL_MTYPES
from ....mir.nodes import Const as MirConst
from ....mir.nodes import Phi as MirPhi
from ....mir.nodes import Ty
from ....mir.nodes import Value as MirValue
from ....utils import check
from ...ir.ops import BisectInt
from ...ir.ops import BuildIntList
from ...ir.ops import BuildList
from ...ir.ops import BuildTuple
from ...ir.ops import Const
from ...ir.ops import ConstInt
from ...ir.ops import IntListAppend
from ...ir.ops import IntListCheckLen
from ...ir.ops import IntListItem
from ...ir.ops import IntListLen
from ...ir.ops import IntListPop
from ...ir.ops import IntListReduce
from ...ir.ops import IntListStore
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
from ...ir.ops import TupleFloatItem
from ...ir.ops import TupleIntItem
from ...ir.ops import TupleItem
from ...ir.ops import TupleSlice
from ...ir.ops import TupleSplice
from ...ir.ops import UnpackItem
from ...ir.ops import UnpackList
from ..arraylocks import ArrayLocks
from ..assets import RuntimeAssets
from ..callouts import CallOutCoordinator
from ..guardsink import GuardDeoptSink
from ..mirstate import MirEmitter
from ..rules import lowers
from .common import LL
from .common import OBJ
from .common import steal_ref


if ta.TYPE_CHECKING:
    from ..context import LowerRuleCtx


##


_TUPLE_ORDER_CODES: frozendict[str, int] = frozendict({'lt': 0, 'le': 1, 'gt': 2, 'ge': 3})


def _emit_list_unlocked_guard(
        mir: MirEmitter,
        lst_o: MirValue,
        mtx_addr: MirValue,
        fast_unlocked: str,
        try_lock: str,
) -> None:
    b = mir.b
    chk_u, chk_tid, chk_sh = mir.cont(), mir.cont(), mir.cont()
    mtx = b.load(mtx_addr, ty=Ty.W, op='loadub', atomic='relaxed')
    b.jnz(b.cmp('ceqw', mtx, 0, ty=Ty.W), chk_u, try_lock)
    b.block(chk_u)
    loc = b.load_u32(b.add(lst_o, OBJ.ob_ref_local_offset), atomic='relaxed')
    b.jnz(b.cmp('ceqw', loc, 1, ty=Ty.W), chk_tid, try_lock)
    b.block(chk_tid)
    otid = b.load(b.add(lst_o, OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', otid, mir.tid, ty=Ty.W), chk_sh, try_lock)
    b.block(chk_sh)
    sh = b.load(b.add(lst_o, OBJ.ob_ref_shared_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', sh, 0, ty=Ty.W), fast_unlocked, try_lock)


class SeqLowering:
    """Narrow capability-injected lowering for `list` and `tuple` operations."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            locks: ArrayLocks,
            guards: GuardDeoptSink,
            callouts: CallOutCoordinator,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._locks = locks
        self._guards = guards
        self._callouts = callouts

    def tuple_equal(self, op: TupleEqual) -> MirValue | None:
        mir = self._mir
        b = mir.b
        eq = check.not_none(b.call(
            self._assets.helper('ll_tuple_eq'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1]))],
            ty=Ty.W,
        ))
        self._guards.must(b.cmp('csgew', eq, 0, ty=Ty.W), check.not_none(op.state))
        return b.cmp('ceqw' if op.negate else 'cnew', eq, 0, ty=Ty.W)

    def tuple2_eq(self, op: Tuple2Eq) -> MirValue | None:
        mir = self._mir
        b = mir.b
        eq = check.not_none(b.call(
            self._assets.helper('ll_tuple2_eq'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1])), (Ty.L, mir.obj(op.args[2]))],
            ty=Ty.W,
        ))
        self._guards.must(b.cmp('csgew', eq, 0, ty=Ty.W), check.not_none(op.state))
        return b.cmp('ceqw' if op.negate else 'cnew', eq, 0, ty=Ty.W)

    def tuple_compare(self, op: TupleCompare) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        b = mir.b
        code = MirConst(_TUPLE_ORDER_CODES[op.op])
        ln, rn = op.left_n, op.right_n
        if ln == 0 and rn == 0:
            rc = check.not_none(b.call(
                assets.helper('ll_tuple_order_cmp'),
                [(Ty.W, code), (Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1]))],
                ty=Ty.W,
            ))
        elif ln == 2 and rn == 0:
            rc = check.not_none(b.call(
                assets.helper('ll_tuple2_vs_tuple_order_cmp'),
                [
                    (Ty.W, code),
                    (Ty.L, mir.obj(op.args[0])),
                    (Ty.L, mir.obj(op.args[1])),
                    (Ty.L, mir.obj(op.args[2])),
                    (Ty.W, MirConst(0)),
                ],
                ty=Ty.W,
            ))
        elif ln == 0 and rn == 2:
            rc = check.not_none(b.call(
                assets.helper('ll_tuple2_vs_tuple_order_cmp'),
                [
                    (Ty.W, code),
                    (Ty.L, mir.obj(op.args[1])),
                    (Ty.L, mir.obj(op.args[2])),
                    (Ty.L, mir.obj(op.args[0])),
                    (Ty.W, MirConst(1)),
                ],
                ty=Ty.W,
            ))
        elif ln == 2 and rn == 2:
            rc = check.not_none(b.call(
                assets.helper('ll_tuple2_pair_order_cmp'),
                [
                    (Ty.W, code),
                    (Ty.L, mir.obj(op.args[0])),
                    (Ty.L, mir.obj(op.args[1])),
                    (Ty.L, mir.obj(op.args[2])),
                    (Ty.L, mir.obj(op.args[3])),
                ],
                ty=Ty.W,
            ))
        elif ln == 3 and rn == 3:
            rc = check.not_none(b.call(
                assets.helper('ll_tuple3_pair_order_cmp'),
                [
                    (Ty.W, code),
                    (Ty.L, mir.obj(op.args[0])),
                    (Ty.L, mir.obj(op.args[1])),
                    (Ty.L, mir.obj(op.args[2])),
                    (Ty.L, mir.obj(op.args[3])),
                    (Ty.L, mir.obj(op.args[4])),
                    (Ty.L, mir.obj(op.args[5])),
                ],
                ty=Ty.W,
            ))
        else:
            raise ValueError(f'unsupported TupleCompare shape {ln}:{rn}')
        self._guards.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))
        return b.cmp('cnew', rc, 0, ty=Ty.W)

    def tuple_slice(self, op: TupleSlice) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper('ll_tuple_slice'),
            [
                (Ty.L, mir.obj(op.args[0])),
                (Ty.L, mir.val(op.args[1])),
                (Ty.L, mir.val(op.args[2])),
                (Ty.W, MirConst(op.none_mask)),
                (Ty.L, mir.tid),
            ],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(res)

    def tuple_concat(self, op: TupleConcat) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper('ll_tuple_concat'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1])), (Ty.L, mir.tid)],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(res)

    def list_to_tuple(self, op: ListToTuple) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper('ll_list_to_tuple'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.tid)],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(res)

    def tuple_splice(self, op: TupleSplice) -> MirValue | None:
        mir = self._mir
        b = mir.b
        scratch = mir.scratch
        ai = 0
        for p, kind in enumerate(op.kinds):
            base = p * 32
            b.store(MirConst(kind), scratch if base == 0 else b.add(scratch, base), ty=Ty.L)
            b.store(mir.obj(op.args[ai]), b.add(scratch, base + 8), ty=Ty.L)
            if kind < 0:
                ai += 1
            else:
                if (kind & 1) == 0:
                    b.store(mir.val(op.args[ai + 1]), b.add(scratch, base + 16), ty=Ty.L)
                if (kind & 2) == 0:
                    b.store(mir.val(op.args[ai + 2]), b.add(scratch, base + 24), ty=Ty.L)
                ai += 3
        res = check.not_none(b.call(
            self._assets.helper('ll_tuple_splice'),
            [(Ty.L, scratch), (Ty.L, MirConst(len(op.kinds))), (Ty.L, mir.tid)],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(res)

    def tuple_item(self, op: TupleItem) -> MirValue | None:
        mir = self._mir
        b = mir.b
        item = b.load(b.add(mir.obj(op.args[0]), OBJ.tuple_items_offset + 8 * op.index), ty=Ty.L)
        return b.sr_steal(item) if op.borrowed else b.sr_new(item)

    def _tuple_table_item(self, op: TupleIntItem | TupleFloatItem, tbl: MirValue, n: int, ty: Ty) -> MirValue:
        mir = self._mir
        b = mir.b
        idx = mir.val(op.args[1])
        if not op.checked:
            return b.load(b.add(tbl, b.shl(idx, 3)), ty=ty)

        state = check.not_none(op.state)
        idx_op = op.args[1]
        if op.non_neg or (isinstance(idx_op, ConstInt) and idx_op.value >= 0):
            eff_idx = idx
        else:
            neg, chk = mir.cont(cold=True), mir.cont()
            blk_in = check.not_none(b.cur_block).label
            b.jnz(b.cmp('csltl', idx, 0, ty=Ty.W), neg, chk)
            b.block(neg, cold=True)
            idx_adj = b.add(idx, n)
            b.jmp(chk)
            b.block(chk)
            eff_idx = b.tmp()
            b.emit(MirPhi(eff_idx, Ty.L, ((blk_in, idx), (neg, idx_adj))))
        self._guards.must(b.cmp('cultl', eff_idx, n, ty=Ty.W), state)
        return b.load(b.add(tbl, b.shl(eff_idx, 3)), ty=ty)

    def tuple_int_item(self, op: TupleIntItem) -> MirValue | None:
        tup_arg = check.isinstance(op.args[0], Const)
        tup = tup_arg.obj
        check.state(type(tup) is tuple and bool(tup))
        tbl = self._mir.b.copy(self._assets.int_table(tup))
        return self._tuple_table_item(op, tbl, len(tup), Ty.L)

    def tuple_float_item(self, op: TupleFloatItem) -> MirValue | None:
        tup_arg = check.isinstance(op.args[0], Const)
        tup = tup_arg.obj
        check.state(type(tup) is tuple and bool(tup))
        tbl = self._mir.b.copy(self._assets.float_table(tup))
        return self._tuple_table_item(op, tbl, len(tup), Ty.D)

    def build_tuple(self, op: BuildTuple) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        b = mir.b
        n = len(op.args)
        if n == 0:
            return assets.const(())

        if n == 1:
            made = check.not_none(b.call(
                assets.helper('ll_make_tuple1_steal'),
                [(Ty.L, steal_ref(mir, op.args[0], op.owned[0])), (Ty.L, mir.tstate), (Ty.L, mir.tid)],
                ty=Ty.L,
            ))
        elif n == 2:
            made = check.not_none(b.call(
                assets.helper('ll_make_tuple2_steal'),
                [
                    (Ty.L, steal_ref(mir, op.args[0], op.owned[0])),
                    (Ty.L, steal_ref(mir, op.args[1], op.owned[1])),
                    (Ty.L, mir.tstate),
                    (Ty.L, mir.tid),
                ],
                ty=Ty.L,
            ))
        elif n == 3:
            made = check.not_none(b.call(
                assets.helper('ll_make_tuple3_steal'),
                [
                    (Ty.L, steal_ref(mir, op.args[0], op.owned[0])),
                    (Ty.L, steal_ref(mir, op.args[1], op.owned[1])),
                    (Ty.L, steal_ref(mir, op.args[2], op.owned[2])),
                    (Ty.L, mir.tstate),
                    (Ty.L, mir.tid),
                ],
                ty=Ty.L,
            ))
        else:
            for i, (arg, owned) in enumerate(zip(op.args, op.owned, strict=True)):
                b.store(steal_ref(mir, arg, owned), b.add(mir.scratch, 8 * i), ty=Ty.L)
            made = check.not_none(b.call(
                assets.helper('ll_make_tuple_steal'),
                [(Ty.L, mir.scratch), (Ty.L, MirConst(n)), (Ty.L, mir.tstate), (Ty.L, mir.tid)],
                ty=Ty.L,
            ))

        ok = mir.cont()
        b.jnz_nonnull(made, ok, mir.oom())
        b.block(ok)
        return b.sr_steal(made)

    def item(self, op: Item) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        obj, idx = mir.obj(op.args[0]), mir.val(op.args[1])
        state = check.not_none(op.state)
        if op.kind is tuple:
            item = check.not_none(mir.emit_ll(
                _ll_tuple_item_inline,
                [(obj, LL_MTYPES['ptr']), (idx, LL_MTYPES['i64'])],
            ))
            if op.landing is not None:
                ok, absent = mir.cont(), mir.cont(cold=True)
                b.jnz_nonnull(item, ok, absent)
                b.block(absent, cold=True)
                self._callouts.land(op.landing, state)
                b.block(ok)
            else:
                guards.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
            return b.sr_steal(item) if op.borrowed else b.sr_new(item)

        if op.kind is str:
            fast_item = check.not_none(mir.emit_ll(
                _ll_str_item_fast_inline,
                [(obj, LL_MTYPES['ptr']), (idx, LL_MTYPES['i64'])],
            ))
            fast_sr = b.or_(fast_item, OBJ.stackref_tag_refcnt)
            fast_blk = check.not_none(b.cur_block).label
            done, slow = mir.cont(), mir.cont(cold=True)
            b.jnz_nonnull(fast_item, done, slow)
            b.block(slow, cold=True)
            item = check.not_none(b.call(assets.helper('ll_str_item'), [(Ty.L, obj), (Ty.L, idx)], ty=Ty.L))
            if op.landing is not None:
                slow_hit = mir.cont(cold=True)
                slow_null = mir.cont(cold=True)
                chk_oob = mir.cont(cold=True)
                oob_blk = mir.cont(cold=True)
                b.jnz_nonnull(item, slow_hit, slow_null)
                b.block(slow_null, cold=True)
                sz_s = b.load(b.add(obj, OBJ.unicode_length_offset), ty=Ty.L)
                neg_s = mir.cont(cold=True)
                b.jnz(b.cmp('csltl', idx, 0, ty=Ty.W), neg_s, chk_oob)
                b.block(neg_s, cold=True)
                idx_s_adj = b.add(idx, sz_s)
                b.jmp(chk_oob)
                b.block(chk_oob, cold=True)
                eff_s = b.tmp()
                b.emit(MirPhi(eff_s, Ty.L, ((slow_null, idx), (neg_s, idx_s_adj))))
                b.jnz(b.cmp('cugel', eff_s, sz_s, ty=Ty.W), oob_blk, guards.leave(state))
                b.block(oob_blk, cold=True)
                self._callouts.land(op.landing, state)
                b.block(slow_hit, cold=True)
            else:
                guards.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
            slow_sr = b.sr_steal(item)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
            return out

        check.state(op.kind is list)
        if len(op.args) == 4:
            buf = mir.val(op.args[2])
            n = mir.val(op.args[3])
            miss = guards.leave(state)
            idx_op = op.args[1]
            if op.borrowed:
                hoist_fast, hoist_ok = mir.cont(), mir.cont()
                b.jnz_nonnull(buf, hoist_fast, miss)
                b.block(hoist_fast)
                if op.non_neg or (isinstance(idx_op, ConstInt) and idx_op.value >= 0):
                    eff_idx = idx
                else:
                    hoist_neg, hoist_chk = mir.cont(cold=True), mir.cont()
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
                return b.sr_steal(elem)

            hoist_fast, hoist_ok, slow, done = mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont()
            b.jnz_nonnull(buf, hoist_fast, slow)
            b.block(hoist_fast)
            if op.non_neg or (isinstance(idx_op, ConstInt) and idx_op.value >= 0):
                eff_idx = idx
            else:
                hoist_neg, hoist_chk = mir.cont(cold=True), mir.cont()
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
                assets.helper('ll_list_item'),
                [(Ty.L, obj), (Ty.L, idx), (Ty.L, mir.tid)],
                ty=Ty.L,
            ))
            guards.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
            slow_sr = b.sr_steal(item)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
            return out

        if not mir.inline_fast:
            if op.landing is not None:
                item = check.not_none(b.call(
                    assets.helper('ll_list_item_status'),
                    [(Ty.L, obj), (Ty.L, idx), (Ty.L, mir.tid)],
                    ty=Ty.L,
                ))
                ok, absent = mir.cont(), mir.cont(cold=True)
                b.jnz_nonnull(item, ok, absent)
                b.block(absent, cold=True)
                self._callouts.land(op.landing, state)
                b.block(ok)
                return b.sr_steal(item)
            item = check.not_none(b.call(
                assets.helper('ll_list_item'),
                [(Ty.L, obj), (Ty.L, idx), (Ty.L, mir.tid)],
                ty=Ty.L,
            ))
            guards.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
            return b.sr_steal(item)

        list_fast_sr = check.not_none(mir.emit_ll(
            _ll_list_item_fast_inline,
            [
                (obj, LL_MTYPES['ptr']),
                (idx, LL_MTYPES['i64']),
                (mir.tid, LL_MTYPES['u64']),
            ],
        ))
        fast_blk = check.not_none(b.cur_block).label
        done, slow = mir.cont(), mir.cont(cold=True)
        b.jnz(b.cmp('cnel', list_fast_sr, OBJ.stackref_null, ty=Ty.W), done, slow)
        b.block(slow, cold=True)
        if op.landing is not None:
            item = check.not_none(b.call(
                assets.helper('ll_list_item_status'),
                [(Ty.L, obj), (Ty.L, idx), (Ty.L, mir.tid)],
                ty=Ty.L,
            ))
            slow_hit, absent = mir.cont(cold=True), mir.cont(cold=True)
            b.jnz_nonnull(item, slow_hit, absent)
            b.block(absent, cold=True)
            self._callouts.land(op.landing, state)
            b.block(slow_hit, cold=True)
        else:
            item = check.not_none(b.call(
                assets.helper('ll_list_item'),
                [(Ty.L, obj), (Ty.L, idx), (Ty.L, mir.tid)],
                ty=Ty.L,
            ))
            guards.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
        slow_sr = b.sr_steal(item)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_blk, list_fast_sr), (slow_blk, slow_sr))))
        return out

    def list_slice(self, op: ListSlice) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper('ll_list_slice'),
            [
                (Ty.L, mir.obj(op.args[0])),
                (Ty.L, mir.val(op.args[1])),
                (Ty.L, mir.val(op.args[2])),
                (Ty.W, MirConst(op.none_mask)),
                (Ty.L, mir.tid),
            ],
            ty=Ty.L,
        ))
        ok = mir.cont()
        b.jnz_nonnull(res, ok, mir.oom())
        b.block(ok)
        return b.sr_steal(res)

    def list_slice_step(self, op: ListSliceStep) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper('ll_list_slice_step'),
            [
                (Ty.L, mir.obj(op.args[0])),
                (Ty.L, mir.val(op.args[1])),
                (Ty.L, mir.val(op.args[2])),
                (Ty.L, mir.val(op.args[3])),
                (Ty.W, MirConst(op.none_mask)),
                (Ty.L, mir.tid),
            ],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(res)

    def store_list_slice(self, op: StoreListSlice) -> MirValue | None:
        mir = self._mir
        b = mir.b
        ok = check.not_none(b.call(
            self._assets.helper('ll_list_store_slice'),
            [
                (Ty.L, mir.obj(op.args[0])),
                (Ty.L, mir.val(op.args[1])),
                (Ty.L, mir.val(op.args[2])),
                (Ty.W, MirConst(op.none_mask)),
                (Ty.L, mir.obj(op.args[3])),
                (Ty.L, mir.tid),
            ],
            ty=Ty.W,
        ))
        self._guards.must(ok, check.not_none(op.state))
        return None

    def list_reverse_prefix(self, op: ListReversePrefix) -> MirValue | None:
        mir = self._mir
        b = mir.b
        ok = check.not_none(b.call(
            self._assets.helper('ll_list_reverse_prefix'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.val(op.args[1])), (Ty.L, mir.tid)],
            ty=Ty.W,
        ))
        self._guards.must(ok, check.not_none(op.state))
        return None

    def bisect_int(self, op: BisectInt) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper('ll_bisect_int'),
            [
                (Ty.L, mir.obj(op.args[0])),
                (Ty.L, mir.val(op.args[1])),
                (Ty.W, MirConst(1 if op.right else 0)),
                (Ty.L, mir.tid),
            ],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('csgel', res, 0, ty=Ty.W), check.not_none(op.state))
        return res

    def list_repeat(self, op: ListRepeat) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper('ll_list_repeat'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.val(op.args[1])), (Ty.L, mir.tid)],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(res)

    def build_list(self, op: BuildList) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        b = mir.b
        n = len(op.args)
        if n == 0:
            made = check.not_none(b.call(
                assets.helper('ll_new_empty_list'),
                [(Ty.L, mir.tstate), (Ty.L, mir.tid)],
                ty=Ty.L,
            ))
        else:
            for i, (arg, owned) in enumerate(zip(op.args, op.owned, strict=True)):
                b.store(steal_ref(mir, arg, owned), b.add(mir.scratch, 8 * i), ty=Ty.L)
            made = check.not_none(b.call(
                assets.helper('ll_make_list_steal'),
                [(Ty.L, mir.scratch), (Ty.L, MirConst(n)), (Ty.L, mir.tid)],
                ty=Ty.L,
            ))

        ok = mir.cont()
        b.jnz_nonnull(made, ok, mir.oom())
        b.block(ok)
        return b.sr_steal(made)

    def build_int_list(self, op: BuildIntList) -> MirValue | None:
        mir = self._mir
        b = mir.b
        if op.alt_slot >= 0:
            prev = mir.val(op.args[0])
            s0 = self._locks.int_list_slot(op.slot)
            s1 = self._locks.int_list_slot(op.alt_slot)
            pick0, pick1, joined = mir.cont(), mir.cont(), mir.cont()
            b.jnz(b.cmp('ceql', prev, s0, ty=Ty.W), pick1, pick0)
            b.block(pick0)
            b.jmp(joined)
            b.block(pick1)
            b.jmp(joined)
            b.block(joined)
            hdr_phi = b.tmp()
            b.emit(MirPhi(hdr_phi, Ty.L, ((pick0, s0), (pick1, s1))))
            hdr: MirValue = hdr_phi
            init_args = op.args[1:]
        else:
            hdr = self._locks.int_list_slot(op.slot)
            init_args = op.args

        if op.repeat:
            fill_raw = mir.val(init_args[0])
            fill_bits = b.bits(fill_raw) if op.is_float else fill_raw
            cnt = mir.val(init_args[1])
            ok = check.not_none(b.call(
                self._assets.helper('ll_raw_int_list_repeat'),
                [(Ty.L, hdr), (Ty.L, fill_bits), (Ty.L, cnt)],
                ty=Ty.W,
            ))
            self._guards.must(ok, check.not_none(op.state))
            return hdr

        n_init = len(init_args)
        b.store(MirConst(n_init), b.add(hdr, 8), ty=Ty.L)
        if n_init > 0:
            elem_ty = Ty.D if op.is_float else Ty.L
            data = b.load(hdr, ty=Ty.L)
            for i, a in enumerate(init_args):
                b.store(mir.val(a), data if i == 0 else b.add(data, 8 * i), ty=elem_ty)
        return hdr

    def int_list_append(self, op: IntListAppend) -> MirValue | None:
        mir = self._mir
        b = mir.b
        hdr = mir.val(op.args[0])
        val = mir.val(op.args[1])
        len_addr = b.add(hdr, 8)
        ln = b.load(len_addr, ty=Ty.L)
        cap = b.load(b.add(hdr, 16), ty=Ty.L)
        grow, store_blk = mir.cont(cold=True), mir.cont()
        b.jnz(b.cmp('csltl', ln, cap, ty=Ty.W), store_blk, grow)
        b.block(grow, cold=True)
        ok = check.not_none(b.call(
            self._assets.helper('ll_raw_int_list_grow'),
            [(Ty.L, hdr)],
            ty=Ty.W,
        ))
        b.jnz(ok, store_blk, mir.oom())
        b.block(store_blk)
        data = b.load(hdr, ty=Ty.L)
        b.store(val, b.add(data, b.shl(ln, 3)), ty=Ty.D if op.is_float else Ty.L)
        b.store(b.add(ln, 1), len_addr, ty=Ty.L)
        return None

    def _int_list_elem_addr(
            self,
            hdr: MirValue,
            idx_op: ta.Any,
            *,
            checked: bool,
            non_neg: bool,
            state: ta.Any,
    ) -> MirValue:
        mir = self._mir
        b = mir.b
        idx = mir.val(idx_op)
        if not checked:
            data = b.load(hdr, ty=Ty.L)
            return b.add(data, b.shl(idx, 3))

        ln = b.load(b.add(hdr, 8), ty=Ty.L)
        if non_neg or (isinstance(idx_op, ConstInt) and idx_op.value >= 0):
            eff_idx = idx
        else:
            neg, chk = mir.cont(cold=True), mir.cont()
            blk_in = check.not_none(b.cur_block).label
            b.jnz(b.cmp('csltl', idx, 0, ty=Ty.W), neg, chk)
            b.block(neg, cold=True)
            idx_adj = b.add(idx, ln)
            b.jmp(chk)
            b.block(chk)
            eff_idx = b.tmp()
            b.emit(MirPhi(eff_idx, Ty.L, ((blk_in, idx), (neg, idx_adj))))
        self._guards.must(b.cmp('cultl', eff_idx, ln, ty=Ty.W), check.not_none(state))
        data = b.load(hdr, ty=Ty.L)
        return b.add(data, b.shl(eff_idx, 3))

    def int_list_item(self, op: IntListItem) -> MirValue | None:
        addr = self._int_list_elem_addr(
            self._mir.val(op.args[0]),
            op.args[1],
            checked=op.checked,
            non_neg=op.non_neg,
            state=op.state,
        )
        return self._mir.b.load(addr, ty=Ty.D if op.is_float else Ty.L)

    def int_list_store(self, op: IntListStore) -> MirValue | None:
        addr = self._int_list_elem_addr(
            self._mir.val(op.args[0]),
            op.args[1],
            checked=op.checked,
            non_neg=op.non_neg,
            state=op.state,
        )
        self._mir.b.store(self._mir.val(op.args[2]), addr, ty=Ty.D if op.is_float else Ty.L)
        return None

    def int_list_len(self, op: IntListLen) -> MirValue | None:
        return self._mir.b.load(self._mir.b.add(self._mir.val(op.args[0]), 8), ty=Ty.L)

    def int_list_check_len(self, op: IntListCheckLen) -> MirValue | None:
        b = self._mir.b
        ln = b.load(b.add(self._mir.val(op.args[0]), 8), ty=Ty.L)
        self._guards.must(b.cmp('ceql', ln, op.size, ty=Ty.W), check.not_none(op.state))
        return None

    def int_list_pop(self, op: IntListPop) -> MirValue | None:
        b = self._mir.b
        hdr = self._mir.val(op.args[0])
        len_addr = b.add(hdr, 8)
        ln = b.load(len_addr, ty=Ty.L)
        self._guards.must(b.cmp('csgtl', ln, 0, ty=Ty.W), check.not_none(op.state))
        new_ln = b.sub(ln, 1)
        b.store(new_ln, len_addr, ty=Ty.L)
        data = b.load(hdr, ty=Ty.L)
        return b.load(b.add(data, b.shl(new_ln, 3)), ty=Ty.D if op.is_float else Ty.L)

    def int_list_reduce(self, op: IntListReduce) -> MirValue | None:
        mir = self._mir
        b = mir.b
        hdr = mir.val(op.args[0])
        ln = b.load(b.add(hdr, 8), ty=Ty.L)
        state = check.not_none(op.state)

        if op.kind == 'sum':
            data = b.load(hdr, ty=Ty.L)
            entry_lbl = check.not_none(b.cur_block).label
            hdr_lbl, body_lbl, body_ok, ovf_lbl, done_lbl = (
                mir.cont(), mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont(),
            )
            i_phi = b.tmp()
            acc_phi = b.tmp()
            b.jmp(hdr_lbl)

            b.block(hdr_lbl)
            hdr_blk = check.not_none(b.cur_block)
            b.jnz(b.cmp('csltl', i_phi, ln, ty=Ty.W), body_lbl, done_lbl)

            b.block(body_lbl)
            v = b.load(b.add(data, b.shl(i_phi, 3)), ty=Ty.L)
            acc_next = b.add(acc_phi, v)
            fits = b.cmp('ceql', b.sar(b.shl(acc_next, 4, ty=Ty.L), 4, ty=Ty.L), acc_next, ty=Ty.W)
            b.jnz(fits, body_ok, ovf_lbl)

            b.block(body_ok)
            i_next = b.add(i_phi, 1)
            b.jmp(hdr_lbl)

            hdr_blk.insts[0:0] = [
                MirPhi(i_phi, Ty.L, ((entry_lbl, MirConst(0)), (body_ok, i_next))),
                MirPhi(acc_phi, Ty.L, ((entry_lbl, MirConst(0)), (body_ok, acc_next))),
            ]

            b.block(ovf_lbl, cold=True)
            b.jmp(self._guards.leave(state))

            b.block(done_lbl)
            return acc_phi

        # min / max (int or IEEE-754 float: `cltd`/`cgtd` return 0 on NaN or equal, preserving first element).
        self._guards.must(b.cmp('csgtl', ln, 0, ty=Ty.W), state)
        data = b.load(hdr, ty=Ty.L)
        elem_ty = Ty.D if op.is_float else Ty.L
        first = b.load(data, ty=elem_ty)
        entry_lbl = check.not_none(b.cur_block).label
        hdr_lbl, body_lbl, take_lbl, next_lbl, done_lbl = (
            mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(),
        )
        i_phi = b.tmp()
        best_phi = b.tmp()
        b.jmp(hdr_lbl)

        b.block(hdr_lbl)
        hdr_blk = check.not_none(b.cur_block)
        b.jnz(b.cmp('csltl', i_phi, ln, ty=Ty.W), body_lbl, done_lbl)

        b.block(body_lbl)
        v = b.load(b.add(data, b.shl(i_phi, 3)), ty=elem_ty)
        cmp_op = ('cltd' if op.is_float else 'csltl') if op.kind == 'min' else ('cgtd' if op.is_float else 'csgtl')
        b.jnz(b.cmp(cmp_op, v, best_phi, ty=Ty.W), take_lbl, next_lbl)

        b.block(take_lbl)
        b.jmp(next_lbl)

        b.block(next_lbl)
        best_next = b.tmp()
        b.emit(MirPhi(best_next, elem_ty, ((body_lbl, best_phi), (take_lbl, v))))
        i_next = b.add(i_phi, 1)
        b.jmp(hdr_lbl)

        hdr_blk.insts[0:0] = [
            MirPhi(i_phi, Ty.L, ((entry_lbl, MirConst(1)), (next_lbl, i_next))),
            MirPhi(best_phi, elem_ty, ((entry_lbl, first), (next_lbl, best_next))),
        ]

        b.block(done_lbl)
        return best_phi

    def _emit_list_append_locked(
            self,
            lst_o: MirValue,
            item_sr: MirValue,
            mtx_addr: MirValue,
            try_lock: str,
            done: str,
            slow: str,
    ) -> None:
        mir = self._mir
        assets = self._assets
        b = mir.b
        locked_chk, do_locked, unlock_slow, unlock_fail, ul_slow = (
            mir.cont(cold=True), mir.cont(cold=True), mir.cont(cold=True), mir.cont(cold=True), mir.cont(cold=True),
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
        b.call(assets.helper('PyMutex_Unlock'), [(Ty.L, mtx_addr)], ty=None)
        b.jmp(done)
        b.block(unlock_fail, cold=True)
        b.jnz(b.casb(mtx_addr, 1, 0), slow, ul_slow)
        b.block(ul_slow, cold=True)
        b.call(assets.helper('PyMutex_Unlock'), [(Ty.L, mtx_addr)], ty=None)
        b.jmp(slow)

    def _emit_list_append_inline_fast(self, lst_o: MirValue, item_sr: MirValue) -> None:
        """Direct MIR for `list_append_local_inline` (avoids `emit_inline`/`ast.parse` on every `ListAppend`)."""

        mir = self._mir
        b = mir.b
        done, slow = mir.cont(), mir.cont(cold=True)
        fast_unlocked, do_unlocked, try_lock = mir.cont(), mir.cont(), mir.cont(cold=True)

        mtx_addr = b.add(lst_o, LL['ob_mutex_offset'])
        _emit_list_unlocked_guard(mir, lst_o, mtx_addr, fast_unlocked, try_lock)

        b.block(fast_unlocked)
        sz0 = b.load(b.add(lst_o, OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
        alloc0 = b.load(b.add(lst_o, LL['list_allocated_offset']), ty=Ty.L)
        b.jnz(b.cmp('csltl', sz0, alloc0, ty=Ty.W), do_unlocked, slow)
        b.block(do_unlocked)
        items0 = b.load(b.add(lst_o, OBJ.list_items_offset), ty=Ty.L)
        b.store(b.sr_as_obj_steal(item_sr), b.add(items0, b.shl(sz0, 3)), ty=Ty.L)
        b.store(b.add(sz0, 1), b.add(lst_o, OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
        b.jmp(done)

        self._emit_list_append_locked(lst_o, item_sr, mtx_addr, try_lock, done, slow)

        b.block(slow, cold=True)
        rc = check.not_none(b.call(
            self._assets.helper('ll_list_append_steal'),
            [(Ty.L, lst_o), (Ty.L, item_sr), (Ty.L, mir.tid)],
            ty=Ty.W,
        ))
        b.jnz(b.cmp('csltw', rc, 0, ty=Ty.W), mir.oom(), done)
        b.block(done)

    def list_append(self, op: ListAppend) -> MirValue | None:
        mir = self._mir
        b = mir.b
        lst, item = op.args
        lst_o = mir.obj(lst)
        item_sr = steal_ref(mir, item, op.owned)
        if not mir.inline_fast:
            rc = check.not_none(b.call(
                self._assets.helper('ll_list_append_steal'),
                [(Ty.L, lst_o), (Ty.L, item_sr), (Ty.L, mir.tid)],
                ty=Ty.W,
            ))
            ok = mir.cont()
            b.jnz(b.cmp('csltw', rc, 0, ty=Ty.W), mir.oom(), ok)
            b.block(ok)
            return None

        self._emit_list_append_inline_fast(lst_o, item_sr)
        return None

    def list_extend(self, op: ListExtend) -> MirValue | None:
        mir = self._mir
        b = mir.b
        lst, seq = op.args
        rc = check.not_none(b.call(
            self._assets.helper('ll_list_extend_seq'),
            [(Ty.L, mir.obj(lst)), (Ty.L, mir.obj(seq))],
            ty=Ty.W,
        ))
        not_oom = mir.cont()
        b.jnz(b.cmp('csltw', rc, 0, ty=Ty.W), mir.oom(), not_oom)
        b.block(not_oom)
        self._guards.must(b.cmp('ceqw', rc, 0, ty=Ty.W), check.not_none(op.state))
        return None

    def store_list_int(self, op: StoreListInt) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        lst, idx, val = op.args[0], op.args[1], op.args[2]
        lst_o = mir.obj(lst)
        idx_v = mir.val(idx)
        val_sr = steal_ref(mir, val, op.owned)
        state = check.not_none(op.state)

        if len(op.args) == 5:
            buf = mir.val(op.args[3])
            n = mir.val(op.args[4])
            miss = guards.leave(state)
            hoist_fast, hoist_ok, slow, done = mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont()
            b.jnz_nonnull(buf, hoist_fast, slow)
            b.block(hoist_fast)
            if isinstance(idx, ConstInt) and idx.value >= 0:
                eff_idx = idx_v
            else:
                hoist_neg, hoist_chk = mir.cont(cold=True), mir.cont()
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
                assets.helper('ll_store_subscr_list_int_keep'),
                [(Ty.L, lst_o), (Ty.L, idx_v), (Ty.L, val_sr), (Ty.L, mir.tid)],
                ty=Ty.L,
            ))
            guards.must(b.cmp('cnel', old, 0, ty=Ty.W), state)
            slow_sr = b.sr_steal(old)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
            return out

        if not mir.inline_fast:
            old = check.not_none(b.call(
                assets.helper('ll_store_subscr_list_int_keep'),
                [(Ty.L, lst_o), (Ty.L, idx_v), (Ty.L, val_sr), (Ty.L, mir.tid)],
                ty=Ty.L,
            ))
            guards.must(b.cmp('cnel', old, 0, ty=Ty.W), state)
            return b.sr_steal(old)

        fast_old = check.not_none(mir.emit_ll(
            _ll_list_store_local_inline,
            [
                (lst_o, LL_MTYPES['ptr']),
                (idx_v, LL_MTYPES['i64']),
                (val_sr, LL_MTYPES['sr']),
                (mir.tid, LL_MTYPES['u64']),
            ],
            syms={'PyMutex_Unlock': assets.address('PyMutex_Unlock')},
        ))
        fast_sr = b.sr_steal(fast_old)
        fast_blk = check.not_none(b.cur_block).label
        done, slow = mir.cont(), mir.cont(cold=True)
        b.jnz_nonnull(fast_old, done, slow)
        b.block(slow, cold=True)
        old = check.not_none(b.call(
            assets.helper('ll_store_subscr_list_int_keep'),
            [(Ty.L, lst_o), (Ty.L, idx_v), (Ty.L, val_sr), (Ty.L, mir.tid)],
            ty=Ty.L,
        ))
        guards.must(b.cmp('cnel', old, 0, ty=Ty.W), state)
        slow_sr = b.sr_steal(old)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
        return out

    def unpack_list(self, op: UnpackList) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        lst = mir.obj(op.args[0])
        state = check.not_none(op.state)
        if not mir.inline_fast or op.size > 4:
            ok = check.not_none(b.call(
                assets.helper('ll_unpack_list'),
                [(Ty.L, lst), (Ty.L, MirConst(op.size)), (Ty.L, mir.scratch), (Ty.L, mir.tid)],
                ty=Ty.W,
            ))
            guards.must(ok, state)
            return None

        miss = guards.leave(state)
        if op.size == 0:
            sz0 = b.load(b.add(lst, OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
            done0 = mir.cont()
            b.jnz(b.cmp('ceql', sz0, 0, ty=Ty.W), done0, miss)
            b.block(done0)
            return None

        # Free-threaded lock-free QSBR inline fast path (matching CPython 3.15t `_PyList_GetItemRefNoLock`):
        # avoids `mutex_trylock`/`mutex_unlock` and out-of-line calls for aliased thread-owned or shared lists.
        fast, sz_ok, items_ok, cap_ok, slow, done = (
            mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont(),
        )
        rb_lbls = [slow] + [mir.cont(cold=True) for _ in range(op.size - 1)]

        owned = b.cmp('ceql', b.load(b.add(lst, OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed'), mir.tid, ty=Ty.W)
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
                mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont(), mir.cont(),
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
            b.jnz(b.cmp('ceql', etid, mir.tid, ty=Ty.W), do_loc, rb_lbls[o])
            b.block(do_loc)
            b.store(nxt, loc_at, ty=Ty.W, atomic='relaxed')
            loc_ref = b.sr_steal(elem)
            b.jmp(store_el)
            b.block(store_el)
            ref = b.tmp()
            b.emit(MirPhi(ref, Ty.L, ((do_imm, imm_ref), (do_loc, loc_ref))))
            b.store(ref, b.add(mir.scratch, o * 8), ty=Ty.L)

        b.jmp(done)
        for k in range(op.size - 1, 0, -1):
            b.block(rb_lbls[k], cold=True)
            b.sr_xclose(b.load(b.add(mir.scratch, (k - 1) * 8), ty=Ty.L))
            b.jmp(rb_lbls[k - 1])

        b.block(slow, cold=True)
        ok = check.not_none(b.call(
            assets.helper('ll_unpack_list'),
            [(Ty.L, lst), (Ty.L, MirConst(op.size)), (Ty.L, mir.scratch), (Ty.L, mir.tid)],
            ty=Ty.W,
        ))
        b.jnz(ok, done, miss)
        b.block(done)
        return None

    def unpack_item(self, op: UnpackItem) -> MirValue | None:
        return self._mir.b.load(self._mir.b.add(self._mir.scratch, 8 * op.index), ty=Ty.L)


##


@lowers(TupleEqual)
def _tuple_equal(lo: LowerRuleCtx, op: TupleEqual) -> MirValue | None:
    return lo.builtins.seqs.tuple_equal(op)


@lowers(Tuple2Eq)
def _tuple2_eq(lo: LowerRuleCtx, op: Tuple2Eq) -> MirValue | None:
    return lo.builtins.seqs.tuple2_eq(op)


@lowers(TupleCompare)
def _tuple_compare(lo: LowerRuleCtx, op: TupleCompare) -> MirValue | None:
    return lo.builtins.seqs.tuple_compare(op)


@lowers(TupleSlice)
def _tuple_slice(lo: LowerRuleCtx, op: TupleSlice) -> MirValue | None:
    return lo.builtins.seqs.tuple_slice(op)


@lowers(TupleConcat)
def _tuple_concat(lo: LowerRuleCtx, op: TupleConcat) -> MirValue | None:
    return lo.builtins.seqs.tuple_concat(op)


@lowers(ListToTuple)
def _list_to_tuple(lo: LowerRuleCtx, op: ListToTuple) -> MirValue | None:
    return lo.builtins.seqs.list_to_tuple(op)


@lowers(TupleSplice)
def _tuple_splice(lo: LowerRuleCtx, op: TupleSplice) -> MirValue | None:
    return lo.builtins.seqs.tuple_splice(op)


@lowers(TupleItem)
def _tuple_item(lo: LowerRuleCtx, op: TupleItem) -> MirValue | None:
    return lo.builtins.seqs.tuple_item(op)


@lowers(TupleIntItem)
def _tuple_int_item(lo: LowerRuleCtx, op: TupleIntItem) -> MirValue | None:
    return lo.builtins.seqs.tuple_int_item(op)


@lowers(TupleFloatItem)
def _tuple_float_item(lo: LowerRuleCtx, op: TupleFloatItem) -> MirValue | None:
    return lo.builtins.seqs.tuple_float_item(op)


@lowers(BuildTuple)
def _build_tuple(lo: LowerRuleCtx, op: BuildTuple) -> MirValue | None:
    return lo.builtins.seqs.build_tuple(op)


@lowers(Item)
def _item(lo: LowerRuleCtx, op: Item) -> MirValue | None:
    return lo.builtins.seqs.item(op)


@lowers(ListSlice)
def _list_slice(lo: LowerRuleCtx, op: ListSlice) -> MirValue | None:
    return lo.builtins.seqs.list_slice(op)


@lowers(ListSliceStep)
def _list_slice_step(lo: LowerRuleCtx, op: ListSliceStep) -> MirValue | None:
    return lo.builtins.seqs.list_slice_step(op)


@lowers(StoreListSlice)
def _store_list_slice(lo: LowerRuleCtx, op: StoreListSlice) -> MirValue | None:
    return lo.builtins.seqs.store_list_slice(op)


@lowers(ListReversePrefix)
def _list_reverse_prefix(lo: LowerRuleCtx, op: ListReversePrefix) -> MirValue | None:
    return lo.builtins.seqs.list_reverse_prefix(op)


@lowers(BisectInt)
def _bisect_int(lo: LowerRuleCtx, op: BisectInt) -> MirValue | None:
    return lo.builtins.seqs.bisect_int(op)


@lowers(ListRepeat)
def _list_repeat(lo: LowerRuleCtx, op: ListRepeat) -> MirValue | None:
    return lo.builtins.seqs.list_repeat(op)


@lowers(BuildList)
def _build_list(lo: LowerRuleCtx, op: BuildList) -> MirValue | None:
    return lo.builtins.seqs.build_list(op)


@lowers(BuildIntList)
def _build_int_list(lo: LowerRuleCtx, op: BuildIntList) -> MirValue | None:
    return lo.builtins.seqs.build_int_list(op)


@lowers(IntListAppend)
def _int_list_append(lo: LowerRuleCtx, op: IntListAppend) -> MirValue | None:
    return lo.builtins.seqs.int_list_append(op)


@lowers(IntListItem)
def _int_list_item(lo: LowerRuleCtx, op: IntListItem) -> MirValue | None:
    return lo.builtins.seqs.int_list_item(op)


@lowers(IntListStore)
def _int_list_store(lo: LowerRuleCtx, op: IntListStore) -> MirValue | None:
    return lo.builtins.seqs.int_list_store(op)


@lowers(IntListLen)
def _int_list_len(lo: LowerRuleCtx, op: IntListLen) -> MirValue | None:
    return lo.builtins.seqs.int_list_len(op)


@lowers(IntListPop)
def _int_list_pop(lo: LowerRuleCtx, op: IntListPop) -> MirValue | None:
    return lo.builtins.seqs.int_list_pop(op)


@lowers(IntListReduce)
def _int_list_reduce(lo: LowerRuleCtx, op: IntListReduce) -> MirValue | None:
    return lo.builtins.seqs.int_list_reduce(op)


@lowers(IntListCheckLen)
def _int_list_check_len(lo: LowerRuleCtx, op: IntListCheckLen) -> MirValue | None:
    return lo.builtins.seqs.int_list_check_len(op)


@lowers(ListAppend)
def _list_append(lo: LowerRuleCtx, op: ListAppend) -> MirValue | None:
    return lo.builtins.seqs.list_append(op)


@lowers(ListExtend)
def _list_extend(lo: LowerRuleCtx, op: ListExtend) -> MirValue | None:
    return lo.builtins.seqs.list_extend(op)


@lowers(StoreListInt)
def _store_list_int(lo: LowerRuleCtx, op: StoreListInt) -> MirValue | None:
    return lo.builtins.seqs.store_list_int(op)


@lowers(UnpackList)
def _unpack_list(lo: LowerRuleCtx, op: UnpackList) -> MirValue | None:
    return lo.builtins.seqs.unpack_list(op)


@lowers(UnpackItem)
def _unpack_item(lo: LowerRuleCtx, op: UnpackItem) -> MirValue | None:
    return lo.builtins.seqs.unpack_item(op)
