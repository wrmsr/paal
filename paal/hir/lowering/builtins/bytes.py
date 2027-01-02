"""`bytes` and `bytearray` operation lowering."""
import typing as ta

from .... import _rt
from ....cpy.layout import object_layout
from ....llpy.lib.bytes_ import BA_VALID as _BA_VALID
from ....llpy.lib.bytes_ import bytearray_item_inline as _ll_bytearray_item_inline
from ....llpy.lib.bytes_ import bytearray_store_inline as _ll_bytearray_store_inline
from ....llpy.lib.bytes_ import bytes_item_inline as _ll_bytes_item_inline
from ....llpy.lib.bytes_ import bytes_slice_to_int_inline as _ll_bytes_slice_to_int_inline
from ....llpy.lib.bytes_ import bytes_to_int_inline as _ll_bytes_to_int_inline
from ....llpy.types import MTYPES as LL_MTYPES
from ....mir.nodes import Const as MirConst
from ....mir.nodes import Phi as MirPhi
from ....mir.nodes import Ty
from ....mir.nodes import Value as MirValue
from ....utils import check
from ...ir.ops import ByteArrayExtend
from ...ir.ops import ByteArrayExtendZero
from ...ir.ops import ByteArrayItem
from ...ir.ops import ByteArrayNew
from ...ir.ops import ByteArraySlice
from ...ir.ops import BytesConcat
from ...ir.ops import BytesEqual
from ...ir.ops import BytesItem
from ...ir.ops import BytesNew
from ...ir.ops import BytesSlice
from ...ir.ops import BytesSliceToInt
from ...ir.ops import BytesToInt
from ...ir.ops import ConstInt
from ...ir.ops import StoreByteArrayItem
from ..arraylocks import ArrayLocks
from ..assets import RuntimeAssets
from ..callouts import CallOutCoordinator
from ..guardsink import GuardDeoptSink
from ..mirstate import MirEmitter
from ..rules import lowers
from .common import BA
from .common import emit_array_slow_guard


if ta.TYPE_CHECKING:
    from ..context import LowerRuleCtx


##


_OBJ = object_layout()
_LL = _rt.get_ll_layout()


class BytesLowering:
    """Narrow capability-injected lowering for `bytes` and `bytearray` operations."""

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

    def bytes_concat(self, op: BytesConcat) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        b = mir.b
        n = len(op.args)
        if n == 2:
            res = check.not_none(b.call(
                assets.helper('ll_bytes_concat'),
                [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1]))],
                ty=Ty.L,
            ))
        elif n == 3:
            res = check.not_none(b.call(
                assets.helper('ll_bytes_concat3'),
                [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1])), (Ty.L, mir.obj(op.args[2]))],
                ty=Ty.L,
            ))
        else:
            scratch = mir.scratch
            for k, a in enumerate(op.args):
                b.store(mir.obj(a), b.add(scratch, 8 * k), ty=Ty.L)
            res = check.not_none(b.call(
                assets.helper('ll_bytes_join_arr'),
                [(Ty.L, scratch), (Ty.L, MirConst(n))],
                ty=Ty.L,
            ))

        ok = mir.cont()
        b.jnz_nonnull(res, ok, mir.oom())
        b.block(ok)
        return b.sr_steal(res)

    def bytes_slice(self, op: BytesSlice) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper('ll_bytes_slice'),
            [
                (Ty.L, mir.obj(op.args[0])),
                (Ty.L, mir.val(op.args[1])),
                (Ty.L, mir.val(op.args[2])),
                (Ty.W, MirConst(op.none_mask)),
            ],
            ty=Ty.L,
        ))
        ok = mir.cont()
        b.jnz_nonnull(res, ok, mir.oom())
        b.block(ok)
        return b.sr_steal(res)

    def bytearray_extend(self, op: ByteArrayExtend) -> MirValue | None:
        mir = self._mir
        b = mir.b
        ok = check.not_none(b.call(
            self._assets.helper('ll_bytearray_iadd_bytes'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1]))],
            ty=Ty.W,
        ))
        self._guards.must(ok, check.not_none(op.state))
        return None

    def bytearray_new(self, op: ByteArrayNew) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper('ll_bytearray_new_zero'),
            [(Ty.L, mir.val(op.args[0]))],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(res)

    def bytes_new(self, op: BytesNew) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper('ll_bytes_new_zero'),
            [(Ty.L, mir.val(op.args[0]))],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(res)

    def bytearray_extend_zero(self, op: ByteArrayExtendZero) -> MirValue | None:
        mir = self._mir
        b = mir.b
        ok = check.not_none(b.call(
            self._assets.helper('ll_bytearray_extend_zero'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.val(op.args[1]))],
            ty=Ty.W,
        ))
        self._guards.must(ok, check.not_none(op.state))
        return None

    def bytes_to_int(self, op: BytesToInt) -> MirValue | None:
        mir = self._mir
        b = mir.b
        val = check.not_none(mir.emit_ll(
            _ll_bytes_to_int_inline,
            [(mir.obj(op.args[0]), LL_MTYPES['ptr'])],
            spec={'big_endian': op.big_endian},
        ))
        self._guards.must(b.cmp('csgel', val, 0, ty=Ty.W), check.not_none(op.state))
        return val

    def bytes_slice_to_int(self, op: BytesSliceToInt) -> MirValue | None:
        mir = self._mir
        b = mir.b
        val = check.not_none(mir.emit_ll(
            _ll_bytes_slice_to_int_inline,
            [
                (mir.obj(op.args[0]), LL_MTYPES['ptr']),
                (mir.val(op.args[1]), LL_MTYPES['i64']),
                (mir.val(op.args[2]), LL_MTYPES['i64']),
            ],
            spec={'none_mask': op.none_mask, 'big_endian': op.big_endian},
        ))
        self._guards.must(b.cmp('csgel', val, 0, ty=Ty.W), check.not_none(op.state))
        return val

    def bytes_equal(self, op: BytesEqual) -> MirValue | None:
        mir = self._mir
        b = mir.b
        eq = check.not_none(b.call(
            self._assets.helper('ll_bytes_eq'),
            [(Ty.L, mir.obj(op.args[0])), (Ty.L, mir.obj(op.args[1]))],
            ty=Ty.W,
        ))
        return b.cmp('ceqw' if op.negate else 'cnew', eq, 0, ty=Ty.W)

    def bytes_item(self, op: BytesItem) -> MirValue | None:
        mir = self._mir
        b = mir.b
        obj = mir.obj(op.args[0])
        idx = mir.val(op.args[1])
        if not op.checked:
            return b.load(b.add(b.add(obj, _LL['bytes_sval_offset']), idx), ty=Ty.L, op='loadub')

        state = check.not_none(op.state)
        if op.landing is None and (op.non_neg or (isinstance(op.args[1], ConstInt) and op.args[1].value >= 0)):
            sz = b.load(b.add(obj, _OBJ.var_size_offset), ty=Ty.L)
            self._guards.must(b.cmp('cultl', idx, sz, ty=Ty.W), state)
            return b.load(b.add(b.add(obj, _LL['bytes_sval_offset']), idx), ty=Ty.L, op='loadub')

        val = check.not_none(mir.emit_ll(
            _ll_bytes_item_inline,
            [(obj, LL_MTYPES['ptr']), (idx, LL_MTYPES['i64'])],
        ))
        if op.landing is not None:
            ok, absent = mir.cont(), mir.cont(cold=True)
            b.jnz(b.cmp('csgel', val, 0, ty=Ty.W), ok, absent)
            b.block(absent, cold=True)
            self._callouts.land(op.landing, state)
            b.block(ok)
        else:
            self._guards.must(b.cmp('csgel', val, 0, ty=Ty.W), state)
        return val

    def bytearray_item(self, op: ByteArrayItem) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        ba, idx = mir.obj(op.args[0]), mir.val(op.args[1])
        state = check.not_none(op.state)
        if BA.valid and len(op.args) == 4:
            buf = mir.val(op.args[2])
            eff_len = mir.val(op.args[3])
            fast_lbl, slow_lbl, done_lbl = mir.cont(), mir.cont(cold=True), mir.cont()
            b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast_lbl, slow_lbl)
            b.block(fast_lbl)
            fval = b.load(b.add(buf, idx), ty=Ty.L, op='loadub')
            b.jmp(done_lbl)
            b.block(slow_lbl, cold=True)
            emit_array_slow_guard(mir, self._locks, guards, self._callouts, state)
            sval = check.not_none(b.call(assets.helper('ll_bytearray_item'), [(Ty.L, ba), (Ty.L, idx)], ty=Ty.L))
            guards.must(b.cmp('csgel', sval, 0, ty=Ty.W), state)
            slow_end = check.not_none(b.cur_block).label
            b.jmp(done_lbl)
            b.block(done_lbl)
            out_h = b.tmp()
            b.emit(MirPhi(out_h, Ty.L, ((fast_lbl, fval), (slow_end, sval))))
            return out_h

        use_land = op.landing is not None and bool(_BA_VALID)
        if not mir.inline_fast:
            val = check.not_none(b.call(assets.helper('ll_bytearray_item'), [(Ty.L, ba), (Ty.L, idx)], ty=Ty.L))
            if use_land:
                ok, absent = mir.cont(), mir.cont(cold=True)
                b.jnz(b.cmp('csgel', val, 0, ty=Ty.W), ok, absent)
                b.block(absent, cold=True)
                self._callouts.land(check.not_none(op.landing), state)
                b.block(ok)
            else:
                guards.must(b.cmp('csgel', val, 0, ty=Ty.W), state)
            return val

        fast = check.not_none(mir.emit_ll(
            _ll_bytearray_item_inline,
            [(ba, LL_MTYPES['ptr']), (idx, LL_MTYPES['i64']), (mir.tid, LL_MTYPES['u64'])],
            syms={'PyMutex_Unlock': assets.address('PyMutex_Unlock')},
        ))
        fast_blk = check.not_none(b.cur_block).label
        done, slow_or_oob, contended = mir.cont(), mir.cont(cold=True), mir.cont(cold=True)
        b.jnz(b.cmp('csgel', fast, 0, ty=Ty.W), done, slow_or_oob)
        b.block(slow_or_oob, cold=True)
        if use_land:
            absent = mir.cont(cold=True)
            b.jnz(b.cmp('ceql', fast, -2, ty=Ty.W), contended, absent)
            b.block(contended, cold=True)
            slow = check.not_none(b.call(assets.helper('ll_bytearray_item'), [(Ty.L, ba), (Ty.L, idx)], ty=Ty.L))
            slow_hit = mir.cont(cold=True)
            b.jnz(b.cmp('csgel', slow, 0, ty=Ty.W), slow_hit, absent)
            b.block(absent, cold=True)
            self._callouts.land(check.not_none(op.landing), state)
            b.block(slow_hit, cold=True)
        else:
            b.jnz(b.cmp('ceql', fast, -2, ty=Ty.W), contended, guards.leave(state))
            b.block(contended, cold=True)
            slow = check.not_none(b.call(assets.helper('ll_bytearray_item'), [(Ty.L, ba), (Ty.L, idx)], ty=Ty.L))
            guards.must(b.cmp('csgel', slow, 0, ty=Ty.W), state)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_blk, fast), (slow_blk, slow))))
        return out

    def store_bytearray_item(self, op: StoreByteArrayItem) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        b = mir.b
        ba, idx, val = mir.obj(op.args[0]), mir.val(op.args[1]), mir.val(op.args[2])
        state = check.not_none(op.state)
        if BA.valid and len(op.args) == 5:
            buf = mir.val(op.args[3])
            eff_len = mir.val(op.args[4])
            fast, slow, done = mir.cont(), mir.cont(cold=True), mir.cont()
            if op.val_fits & 1:
                b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
            else:
                chk_val = mir.cont()
                b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), chk_val, slow)
                b.block(chk_val)
                b.jnz(b.cmp('cultl', val, 256, ty=Ty.W), fast, slow)
            b.block(fast)
            b.store(val, b.add(buf, idx), ty=Ty.W, op='storeb')
            b.jmp(done)
            b.block(slow, cold=True)
            emit_array_slow_guard(mir, self._locks, guards, self._callouts, state)
            ok = check.not_none(b.call(
                assets.helper('ll_bytearray_store'),
                [(Ty.L, ba), (Ty.L, idx), (Ty.L, val)],
                ty=Ty.W,
            ))
            guards.must(ok, state)
            b.jmp(done)
            b.block(done)
            return None

        if not mir.inline_fast:
            ok = check.not_none(b.call(
                assets.helper('ll_bytearray_store'),
                [(Ty.L, ba), (Ty.L, idx), (Ty.L, val)],
                ty=Ty.W,
            ))
            guards.must(ok, state)
            return None

        rc = check.not_none(mir.emit_ll(
            _ll_bytearray_store_inline,
            [
                (ba, LL_MTYPES['ptr']),
                (idx, LL_MTYPES['i64']),
                (val, LL_MTYPES['i64']),
                (mir.tid, LL_MTYPES['u64']),
            ],
            syms={'PyMutex_Unlock': assets.address('PyMutex_Unlock')},
        ))
        done, slow_or_oob, contended = mir.cont(), mir.cont(cold=True), mir.cont(cold=True)
        b.jnz(b.cmp('csgtw', rc, 0, ty=Ty.W), done, slow_or_oob)
        b.block(slow_or_oob, cold=True)
        b.jnz(b.cmp('ceqw', rc, -2, ty=Ty.W), contended, guards.leave(state))
        b.block(contended, cold=True)
        ok = check.not_none(b.call(
            assets.helper('ll_bytearray_store'),
            [(Ty.L, ba), (Ty.L, idx), (Ty.L, val)],
            ty=Ty.W,
        ))
        guards.must(ok, state)
        b.jmp(done)
        b.block(done)
        return None

    def bytearray_slice(self, op: ByteArraySlice) -> MirValue | None:
        mir = self._mir
        b = mir.b
        res = check.not_none(b.call(
            self._assets.helper('ll_bytearray_slice'),
            [
                (Ty.L, mir.obj(op.args[0])),
                (Ty.L, mir.val(op.args[1])),
                (Ty.L, mir.val(op.args[2])),
                (Ty.W, MirConst(op.none_mask)),
            ],
            ty=Ty.L,
        ))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(res)


##


@lowers(BytesConcat)
def _bytes_concat(lo: LowerRuleCtx, op: BytesConcat) -> MirValue | None:
    return lo.builtins.bytes.bytes_concat(op)


@lowers(BytesSlice)
def _bytes_slice(lo: LowerRuleCtx, op: BytesSlice) -> MirValue | None:
    return lo.builtins.bytes.bytes_slice(op)


@lowers(ByteArrayExtend)
def _bytearray_extend(lo: LowerRuleCtx, op: ByteArrayExtend) -> MirValue | None:
    return lo.builtins.bytes.bytearray_extend(op)


@lowers(ByteArrayNew)
def _bytearray_new(lo: LowerRuleCtx, op: ByteArrayNew) -> MirValue | None:
    return lo.builtins.bytes.bytearray_new(op)


@lowers(BytesNew)
def _bytes_new(lo: LowerRuleCtx, op: BytesNew) -> MirValue | None:
    return lo.builtins.bytes.bytes_new(op)


@lowers(ByteArrayExtendZero)
def _bytearray_extend_zero(lo: LowerRuleCtx, op: ByteArrayExtendZero) -> MirValue | None:
    return lo.builtins.bytes.bytearray_extend_zero(op)


@lowers(BytesToInt)
def _bytes_to_int(lo: LowerRuleCtx, op: BytesToInt) -> MirValue | None:
    return lo.builtins.bytes.bytes_to_int(op)


@lowers(BytesSliceToInt)
def _bytes_slice_to_int(lo: LowerRuleCtx, op: BytesSliceToInt) -> MirValue | None:
    return lo.builtins.bytes.bytes_slice_to_int(op)


@lowers(BytesEqual)
def _bytes_equal(lo: LowerRuleCtx, op: BytesEqual) -> MirValue | None:
    return lo.builtins.bytes.bytes_equal(op)


@lowers(BytesItem)
def _bytes_item(lo: LowerRuleCtx, op: BytesItem) -> MirValue | None:
    return lo.builtins.bytes.bytes_item(op)


@lowers(ByteArrayItem)
def _bytearray_item(lo: LowerRuleCtx, op: ByteArrayItem) -> MirValue | None:
    return lo.builtins.bytes.bytearray_item(op)


@lowers(StoreByteArrayItem)
def _store_bytearray_item(lo: LowerRuleCtx, op: StoreByteArrayItem) -> MirValue | None:
    return lo.builtins.bytes.store_bytearray_item(op)


@lowers(ByteArraySlice)
def _bytearray_slice(lo: LowerRuleCtx, op: ByteArraySlice) -> MirValue | None:
    return lo.builtins.bytes.bytearray_slice(op)
