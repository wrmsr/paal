"""`array.array` scalar indexing, store, append, and pop lowering (composing `ArrayBufferLowering`)."""
import array
import typing as ta

from ....mir.nodes import Const as MirConst
from ....mir.nodes import Phi as MirPhi
from ....mir.nodes import Ty
from ....mir.nodes import Value as MirValue
from ....utils import check
from ...ir.ops import ArrayAppendInt
from ...ir.ops import ArrayBuf
from ...ir.ops import ArrayCacheLoad
from ...ir.ops import ArrayCacheSuspend
from ...ir.ops import ArrayDoubleItem
from ...ir.ops import ArrayIntItem
from ...ir.ops import ArrayLen
from ...ir.ops import ArrayPopInt
from ...ir.ops import ArrayUnlock
from ...ir.ops import ObjectLock
from ...ir.ops import StoreArrayDouble
from ...ir.ops import StoreArrayInt
from ...ir.states import FrameState
from ..arraylocks import ArrayLocks
from ..assets import RuntimeAssets
from ..callouts import CallOutCoordinator
from ..guardsink import GuardDeoptSink
from ..mirstate import MirEmitter
from ..rules import lowers
from .arraybufs import ArrayBufferLowering
from .arraybufs import emit_array_tc_match
from .arraybufs import emit_array_uncontended
from .arraybufs import emit_int_typecode_dispatch
from .arraybufs import emit_int_val_range_check
from .arraybufs import emit_load_float_elem
from .arraybufs import emit_load_int_elem
from .arraybufs import emit_store_float_elem
from .arraybufs import emit_store_int_elem
from .arraybufs import needs_int_range_check
from .arraybufs import valid_int_fmt
from .common import ARR
from .common import OBJ
from .common import emit_array_slow_guard


if ta.TYPE_CHECKING:
    from ..context import LowerRuleCtx


##


class ArrayLowering:
    """Narrow capability-injected lowering for `array.array` and hoisted buffer-lock operations."""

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
        self._bufs = ArrayBufferLowering(mir, assets, locks, guards, callouts)

    # Lock / cache management and `ArrayBuf` / `ArrayLen` (delegated to `ArrayBufferLowering`)

    def object_lock(self, op: ObjectLock) -> MirValue | None:
        return self._bufs.object_lock(op)

    def array_unlock(self, op: ArrayUnlock) -> MirValue | None:
        return self._bufs.array_unlock(op)

    def array_cache_load(self, op: ArrayCacheLoad) -> MirValue | None:
        return self._bufs.array_cache_load(op)

    def array_cache_suspend(self, op: ArrayCacheSuspend) -> MirValue | None:
        return self._bufs.array_cache_suspend(op)

    def array_buf(self, op: ArrayBuf) -> MirValue | None:
        return self._bufs.array_buf(op)

    def array_len(self, op: ArrayLen) -> MirValue | None:
        return self._bufs.array_len(op)

    # Double array item load & store

    def _array_double_item_cached(
            self,
            op: ArrayDoubleItem,
            arr: MirValue,
            idx: MirValue,
            state: FrameState,
    ) -> MirValue:
        mir = self._mir
        b = mir.b
        slot_p = self._locks.array_cache_slot(op.cache_slot)
        cbuf = b.load(slot_p, ty=Ty.L)
        ceff_len = b.load(b.add(slot_p, 8), ty=Ty.L)
        fast, slow, done = mir.cont(), mir.cont(cold=True), mir.cont()
        b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), fast, slow)
        b.block(fast)
        fval = emit_load_float_elem(mir, cbuf, idx, op.fmt)
        b.jmp(done)
        b.block(slow, cold=True)
        emit_array_slow_guard(mir, self._locks, self._guards, self._callouts, state)
        cls_v: MirValue = b.copy(id(op.owner_cls)) if op.owner_cls is not None else MirConst(0)
        ok = check.not_none(b.call(
            self._assets.helper('ll_array_cache_slow_get_double'),
            [
                (Ty.L, arr),
                (Ty.L, MirConst(op.field_off)),
                (Ty.L, cls_v),
                (Ty.L, idx),
                (Ty.L, mir.scratch),
                (Ty.L, mir.tid),
            ],
            ty=Ty.W,
        ))
        self._guards.must(ok, state)
        sval = b.load(mir.scratch, ty=Ty.D)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.D, ((fast, fval), (slow_blk, sval))))
        return out

    def _array_double_item_buf(
            self,
            op: ArrayDoubleItem,
            arr: MirValue,
            idx: MirValue,
            state: FrameState,
    ) -> MirValue:
        mir = self._mir
        b = mir.b
        buf = mir.val(op.args[2])
        eff_len = mir.val(op.args[3])
        fast, slow, done = mir.cont(), mir.cont(cold=True), mir.cont()
        b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
        b.block(fast)
        fval = emit_load_float_elem(mir, buf, idx, op.fmt)
        b.jmp(done)
        b.block(slow, cold=True)
        sval = self._bufs.emit_slow_get_scalar('ll_array_get_double', arr, idx, state, Ty.D, check_type=op.check_type)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.D, ((fast, fval), (slow_blk, sval))))
        return out

    def array_double_item(self, op: ArrayDoubleItem) -> MirValue | None:
        mir = self._mir
        b = mir.b
        arr = mir.obj(op.args[0])
        idx = mir.val(op.args[1])
        state = check.not_none(op.state)

        if (
            ARR.valid and
            0 <= op.cache_slot < self._locks.array_cache_count and
            self._assets.can_resolve_helper('ll_array_cache_slow_get_double')
        ):
            return self._array_double_item_cached(op, arr, idx, state)

        if ARR.valid and len(op.args) == 4:
            return self._array_double_item_buf(op, arr, idx, state)

        if op.check_type:
            tp = b.load(b.add(arr, OBJ.ob_type_offset), ty=Ty.L)
            self._guards.must(b.cmp('ceql', tp, id(array.array), ty=Ty.W), state)

        if ARR.valid and (op.fmt == 'd' or ARR.sizeof_c_float == 4):
            chk_b, fast, ok_done, fail_unlock, slow, done = (
                mir.cont(), mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont(cold=True), mir.cont(),
            )
            did_lock = self._bufs.emit_array_acquire_inline(arr, slow)
            emit_array_tc_match(mir, arr, op.fmt, chk_b, fail_unlock)
            b.block(chk_b)
            n = b.load(b.add(arr, ARR.ob_size_offset), ty=Ty.L)
            b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), fast, fail_unlock)
            b.block(fast)
            buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
            fval = emit_load_float_elem(mir, buf, idx, op.fmt)
            self._bufs.emit_array_release_inline(arr, did_lock, ok_done)
            b.block(ok_done)
            b.jmp(done)
            b.block(fail_unlock, cold=True)
            self._bufs.emit_array_release_inline(arr, did_lock, slow, cold=True)
            b.block(slow, cold=True)
            sval = self._bufs.emit_slow_get_scalar('ll_array_get_double', arr, idx, state, Ty.D)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.D, ((ok_done, fval), (slow_blk, sval))))
            return out

        return self._bufs.emit_slow_get_scalar('ll_array_get_double', arr, idx, state, Ty.D)

    def store_array_double(self, op: StoreArrayDouble) -> MirValue | None:
        mir = self._mir
        b = mir.b
        arr = mir.obj(op.args[0])
        idx = mir.val(op.args[1])
        val = mir.val(op.args[2])
        state = check.not_none(op.state)

        if (
            ARR.valid and
            0 <= op.cache_slot < self._locks.array_cache_count and
            self._assets.can_resolve_helper('ll_array_cache_slow_set_double')
        ):
            slot_p = self._locks.array_cache_slot(op.cache_slot)
            cbuf = b.load(slot_p, ty=Ty.L)
            ceff_len = b.load(b.add(slot_p, 8), ty=Ty.L)
            fast, slow, done = mir.cont(), mir.cont(cold=True), mir.cont()
            b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), fast, slow)
            b.block(fast)
            emit_store_float_elem(mir, cbuf, idx, val, op.fmt)
            b.jmp(done)
            b.block(slow, cold=True)
            emit_array_slow_guard(mir, self._locks, self._guards, self._callouts, state)
            cls_v: MirValue = b.copy(id(op.owner_cls)) if op.owner_cls is not None else MirConst(0)
            ok = check.not_none(b.call(
                self._assets.helper('ll_array_cache_slow_set_double'),
                [
                    (Ty.L, arr),
                    (Ty.L, MirConst(op.field_off)),
                    (Ty.L, cls_v),
                    (Ty.L, idx),
                    (Ty.D, val),
                    (Ty.L, mir.tid),
                ],
                ty=Ty.W,
            ))
            self._guards.must(ok, state)
            b.jmp(done)
            b.block(done)
            return None

        if ARR.valid and len(op.args) == 5:
            buf = mir.val(op.args[3])
            eff_len = mir.val(op.args[4])
            fast, slow, done = mir.cont(), mir.cont(cold=True), mir.cont()
            b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
            b.block(fast)
            emit_store_float_elem(mir, buf, idx, val, op.fmt)
            b.jmp(done)
            b.block(slow, cold=True)
            self._bufs.emit_slow_set_scalar('ll_array_set_double', arr, idx, val, Ty.D, state, check_type=op.check_type)
            b.jmp(done)
            b.block(done)
            return None

        if op.check_type:
            tp = b.load(b.add(arr, OBJ.ob_type_offset), ty=Ty.L)
            self._guards.must(b.cmp('ceql', tp, id(array.array), ty=Ty.W), state)

        if ARR.valid and (op.fmt == 'd' or ARR.sizeof_c_float == 4):
            chk_b, fast, fail_unlock, slow, done = (
                mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont(cold=True), mir.cont(),
            )
            did_lock = self._bufs.emit_array_acquire_inline(arr, slow)
            emit_array_tc_match(mir, arr, op.fmt, chk_b, fail_unlock)
            b.block(chk_b)
            n = b.load(b.add(arr, ARR.ob_size_offset), ty=Ty.L)
            b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), fast, fail_unlock)
            b.block(fast)
            buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
            emit_store_float_elem(mir, buf, idx, val, op.fmt)
            self._bufs.emit_array_release_inline(arr, did_lock, done)
            b.block(fail_unlock, cold=True)
            self._bufs.emit_array_release_inline(arr, did_lock, slow, cold=True)
            b.block(slow, cold=True)
            self._bufs.emit_slow_set_scalar('ll_array_set_double', arr, idx, val, Ty.D, state)
            b.jmp(done)
            b.block(done)
            return None

        self._bufs.emit_slow_set_scalar('ll_array_set_double', arr, idx, val, Ty.D, state)
        return None

    # Integer array item load (`ArrayIntItem`)

    def _array_int_item_cached(
            self,
            op: ArrayIntItem,
            arr: MirValue,
            idx: MirValue,
            fmt: str,
            state: FrameState,
    ) -> MirValue:
        mir = self._mir
        b = mir.b
        slot_p = self._locks.array_cache_slot(op.cache_slot)
        cbuf = b.load(slot_p, ty=Ty.L)
        ceff_len = b.load(b.add(slot_p, 8), ty=Ty.L)
        fast, slow, done = mir.cont(), mir.cont(cold=True), mir.cont()
        b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), fast, slow)
        b.block(fast)
        ival = emit_load_int_elem(mir, cbuf, idx, fmt, done, slow)
        b.block(slow, cold=True)
        emit_array_slow_guard(mir, self._locks, self._guards, self._callouts, state)
        cls_v: MirValue = b.copy(id(op.owner_cls)) if op.owner_cls is not None else MirConst(0)
        ok = check.not_none(b.call(
            self._assets.helper('ll_array_cache_slow_get_int'),
            [
                (Ty.L, arr),
                (Ty.L, MirConst(op.field_off)),
                (Ty.L, cls_v),
                (Ty.L, idx),
                (Ty.L, mir.scratch),
                (Ty.L, mir.tid),
            ],
            ty=Ty.W,
        ))
        self._guards.must(ok, state)
        sval = b.load(mir.scratch, ty=Ty.L)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast, ival), (slow_blk, sval))))
        return out

    def _array_int_item_buf(
            self,
            op: ArrayIntItem,
            arr: MirValue,
            idx: MirValue,
            fmt: str,
            state: FrameState,
    ) -> MirValue:
        mir = self._mir
        b = mir.b
        buf = mir.val(op.args[2])
        eff_len = mir.val(op.args[3])

        if fmt:
            fast, slow, done = mir.cont(), mir.cont(cold=True), mir.cont()
            b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
            b.block(fast)
            ival = emit_load_int_elem(mir, buf, idx, fmt, done, slow)
            b.block(slow, cold=True)
            sval = self._bufs.emit_slow_get_scalar('ll_array_get_int', arr, idx, state, Ty.L, check_type=op.check_type)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast, ival), (slow_blk, sval))))
            return out

        if ARR.sizeof_c_long_long == 8:
            fast, fast_s, fast_u, fast_i, fast_q, fast_u32, fast_u8, slow, done = (
                mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(),
                mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont(),
            )
            b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
            b.block(fast)
            b.jnz(b.cmp('cnel', b.and_(buf, 2), 0, ty=Ty.W), fast_u, fast_s)
            b.block(fast_s)
            b.jnz(b.cmp('cnel', b.and_(buf, 1), 0, ty=Ty.W), fast_q, fast_i)
            b.block(fast_u)
            b.jnz(b.cmp('cnel', b.and_(buf, 1), 0, ty=Ty.W), fast_u8, fast_u32)

            b.block(fast_i)
            ival_i = emit_load_int_elem(mir, buf, idx, 'i', done, slow)
            b.block(fast_q)
            ival_q = emit_load_int_elem(mir, b.and_(buf, -4), idx, 'q', done, slow)
            b.block(fast_u32)
            ival_u32 = emit_load_int_elem(mir, b.and_(buf, -4), idx, 'I', done, slow)
            b.block(fast_u8)
            ival_u8 = emit_load_int_elem(mir, b.and_(buf, -4), idx, 'B', done, slow)

            b.block(slow, cold=True)
            sval = self._bufs.emit_slow_get_scalar('ll_array_get_int', arr, idx, state, Ty.L, check_type=op.check_type)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(
                out,
                Ty.L,
                ((fast_i, ival_i), (fast_q, ival_q), (fast_u32, ival_u32), (fast_u8, ival_u8), (slow_blk, sval)),
            ))
            return out

        fast, slow, done = mir.cont(), mir.cont(cold=True), mir.cont()
        b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
        b.block(fast)
        ival = emit_load_int_elem(mir, buf, idx, 'i', done, slow)
        b.block(slow, cold=True)
        sval = self._bufs.emit_slow_get_scalar('ll_array_get_int', arr, idx, state, Ty.L, check_type=op.check_type)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast, ival), (slow_blk, sval))))
        return out

    def _array_int_item_inline(
            self,
            arr: MirValue,
            idx: MirValue,
            fmt: str,
            state: FrameState,
    ) -> MirValue:
        mir = self._mir
        b = mir.b
        if fmt or ARR.sizeof_c_long_long != 8:
            eff_fmt = fmt or 'i'
            chk_tc, fast, ok_rel, ok_done, fail_unlock, slow, done = (
                mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont(cold=True), mir.cont(),
            )
            did_lock = self._bufs.emit_array_acquire_inline(arr, slow)
            n = b.load(b.add(arr, ARR.ob_size_offset), ty=Ty.L)
            b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), chk_tc, fail_unlock)
            b.block(chk_tc)
            emit_array_tc_match(mir, arr, eff_fmt, fast, fail_unlock)
            b.block(fast)
            buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
            ival = emit_load_int_elem(mir, buf, idx, eff_fmt, ok_rel, fail_unlock)
            b.block(ok_rel)
            self._bufs.emit_array_release_inline(arr, did_lock, ok_done)
            b.block(ok_done)
            b.jmp(done)
            b.block(fail_unlock, cold=True)
            self._bufs.emit_array_release_inline(arr, did_lock, slow, cold=True)
            b.block(slow, cold=True)
            sval = self._bufs.emit_slow_get_scalar('ll_array_get_int', arr, idx, state, Ty.L)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((ok_done, ival), (slow_blk, sval))))
            return out

        chk_tc = mir.cont()
        fast_u32, fast_q, fast_u8, fast_i, ok_rel, ok_done, fail_unlock, slow, done = (
            mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(),
            mir.cont(cold=True), mir.cont(cold=True), mir.cont(),
        )
        did_lock = self._bufs.emit_array_acquire_inline(arr, slow)
        n = b.load(b.add(arr, ARR.ob_size_offset), ty=Ty.L)
        b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), chk_tc, fail_unlock)
        b.block(chk_tc)
        buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
        emit_int_typecode_dispatch(mir, arr, fast_u32, fast_q, fast_u8, fast_i, fail_unlock)

        b.block(fast_u32)
        ival_u32 = emit_load_int_elem(mir, buf, idx, 'I', ok_rel, fail_unlock)
        b.block(fast_q)
        ival_q = emit_load_int_elem(mir, buf, idx, 'q', ok_rel, fail_unlock)
        b.block(fast_u8)
        ival_u8 = emit_load_int_elem(mir, buf, idx, 'B', ok_rel, fail_unlock)
        b.block(fast_i)
        ival_i = emit_load_int_elem(mir, buf, idx, 'i', ok_rel, fail_unlock)

        b.block(ok_rel)
        fast_val = b.tmp()
        b.emit(MirPhi(
            fast_val,
            Ty.L,
            ((fast_u32, ival_u32), (fast_q, ival_q), (fast_u8, ival_u8), (fast_i, ival_i)),
        ))
        self._bufs.emit_array_release_inline(arr, did_lock, ok_done)
        b.block(ok_done)
        b.jmp(done)
        b.block(fail_unlock, cold=True)
        self._bufs.emit_array_release_inline(arr, did_lock, slow, cold=True)
        b.block(slow, cold=True)
        sval = self._bufs.emit_slow_get_scalar('ll_array_get_int', arr, idx, state, Ty.L)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((ok_done, fast_val), (slow_blk, sval))))
        return out

    def array_int_item(self, op: ArrayIntItem) -> MirValue | None:
        mir = self._mir
        arr = mir.obj(op.args[0])
        idx = mir.val(op.args[1])
        state = check.not_none(op.state)
        fmt = valid_int_fmt(op.fmt)

        if (
            ARR.valid and
            ARR.sizeof_c_int == 4 and
            0 <= op.cache_slot < self._locks.array_cache_count and
            fmt and
            self._assets.can_resolve_helper('ll_array_cache_slow_get_int')
        ):
            return self._array_int_item_cached(op, arr, idx, fmt, state)

        if ARR.valid and ARR.sizeof_c_int == 4 and len(op.args) == 4:
            return self._array_int_item_buf(op, arr, idx, fmt, state)

        if op.check_type:
            tp = mir.b.load(mir.b.add(arr, OBJ.ob_type_offset), ty=Ty.L)
            self._guards.must(mir.b.cmp('ceql', tp, id(array.array), ty=Ty.W), state)

        if ARR.valid and ARR.sizeof_c_int == 4:
            return self._array_int_item_inline(arr, idx, fmt, state)

        return self._bufs.emit_slow_get_scalar('ll_array_get_int', arr, idx, state, Ty.L)

    # Integer array item store (`StoreArrayInt`)

    def _store_array_int_cached(
            self,
            op: StoreArrayInt,
            arr: MirValue,
            idx: MirValue,
            val: MirValue,
            fmt: str,
            state: FrameState,
    ) -> None:
        mir = self._mir
        b = mir.b
        slot_p = self._locks.array_cache_slot(op.cache_slot)
        cbuf = b.load(slot_p, ty=Ty.L)
        ceff_len = b.load(b.add(slot_p, 8), ty=Ty.L)
        fast, slow, done = mir.cont(), mir.cont(cold=True), mir.cont()

        if needs_int_range_check(fmt, op.val_fits):
            chk_r = mir.cont()
            b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), chk_r, slow)
            b.block(chk_r)
            emit_int_val_range_check(mir, val, fmt, fast, slow)
        else:
            b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), fast, slow)

        b.block(fast)
        emit_store_int_elem(mir, cbuf, idx, val, fmt)
        b.jmp(done)
        b.block(slow, cold=True)
        emit_array_slow_guard(mir, self._locks, self._guards, self._callouts, state)
        cls_v: MirValue = b.copy(id(op.owner_cls)) if op.owner_cls is not None else MirConst(0)
        ok = check.not_none(b.call(
            self._assets.helper('ll_array_cache_slow_set_int'),
            [
                (Ty.L, arr),
                (Ty.L, MirConst(op.field_off)),
                (Ty.L, cls_v),
                (Ty.L, idx),
                (Ty.L, val),
                (Ty.L, mir.tid),
            ],
            ty=Ty.W,
        ))
        self._guards.must(ok, state)
        b.jmp(done)
        b.block(done)

    def _store_array_int_buf(
            self,
            op: StoreArrayInt,
            arr: MirValue,
            idx: MirValue,
            val: MirValue,
            fmt: str,
            state: FrameState,
    ) -> None:
        mir = self._mir
        b = mir.b
        buf = mir.val(op.args[3])
        eff_len = mir.val(op.args[4])
        fits_u8 = bool(op.val_fits & 1)
        fits_u32 = bool(op.val_fits & 2)
        fits_i32 = bool(op.val_fits & 4)

        if fmt:
            fast, slow, done = mir.cont(), mir.cont(cold=True), mir.cont()
            if needs_int_range_check(fmt, op.val_fits):
                chk_r = mir.cont()
                b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), chk_r, slow)
                b.block(chk_r)
                emit_int_val_range_check(mir, val, fmt, fast, slow)
            else:
                b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
            b.block(fast)
            emit_store_int_elem(mir, buf, idx, val, fmt)
            b.jmp(done)
            b.block(slow, cold=True)
            self._bufs.emit_slow_set_scalar('ll_array_set_int', arr, idx, val, Ty.L, state, check_type=op.check_type)
            b.jmp(done)
            b.block(done)
            return

        if ARR.sizeof_c_long_long == 8:
            fast, fast_s, fast_u, chk_ri, fast_i, fast_q, chk_ru32, fast_u32, chk_ru8, fast_u8, slow, done = (
                mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(),
                mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont(),
            )
            b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
            b.block(fast)
            b.jnz(b.cmp('cnel', b.and_(buf, 2), 0, ty=Ty.W), fast_u, fast_s)
            b.block(fast_s)
            b.jnz(b.cmp('cnel', b.and_(buf, 1), 0, ty=Ty.W), fast_q, fast_i if fits_i32 else chk_ri)
            b.block(fast_u)
            b.jnz(
                b.cmp('cnel', b.and_(buf, 1), 0, ty=Ty.W),
                fast_u8 if fits_u8 else chk_ru8,
                fast_u32 if fits_u32 else chk_ru32,
            )

            if not fits_i32:
                b.block(chk_ri)
                emit_int_val_range_check(mir, val, 'i', fast_i, slow)
            b.block(fast_i)
            emit_store_int_elem(mir, buf, idx, val, 'i')
            b.jmp(done)

            b.block(fast_q)
            emit_store_int_elem(mir, b.and_(buf, -4), idx, val, 'q')
            b.jmp(done)

            if not fits_u32:
                b.block(chk_ru32)
                emit_int_val_range_check(mir, val, 'I', fast_u32, slow)
            b.block(fast_u32)
            emit_store_int_elem(mir, b.and_(buf, -4), idx, val, 'I')
            b.jmp(done)

            if not fits_u8:
                b.block(chk_ru8)
                emit_int_val_range_check(mir, val, 'B', fast_u8, slow)
            b.block(fast_u8)
            emit_store_int_elem(mir, b.and_(buf, -4), idx, val, 'B')
            b.jmp(done)

            b.block(slow, cold=True)
            self._bufs.emit_slow_set_scalar('ll_array_set_int', arr, idx, val, Ty.L, state, check_type=op.check_type)
            b.jmp(done)
            b.block(done)
            return

        chk_r, fast, slow, done = mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont()
        b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), chk_r, slow)
        b.block(chk_r)
        emit_int_val_range_check(mir, val, 'i', fast, slow)
        b.block(fast)
        emit_store_int_elem(mir, buf, idx, val, 'i')
        b.jmp(done)
        b.block(slow, cold=True)
        self._bufs.emit_slow_set_scalar('ll_array_set_int', arr, idx, val, Ty.L, state, check_type=op.check_type)
        b.jmp(done)
        b.block(done)

    def _store_array_int_inline(
            self,
            op: StoreArrayInt,
            arr: MirValue,
            idx: MirValue,
            val: MirValue,
            fmt: str,
            state: FrameState,
    ) -> None:
        mir = self._mir
        b = mir.b
        fits_u8 = bool(op.val_fits & 1)
        fits_u32 = bool(op.val_fits & 2)
        fits_i32 = bool(op.val_fits & 4)

        if fmt or ARR.sizeof_c_long_long != 8:
            eff_fmt = fmt or 'i'
            chk_tc, fast, fail_unlock, slow, done = (
                mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont(cold=True), mir.cont(),
            )
            did_lock = self._bufs.emit_array_acquire_inline(arr, slow)
            n = b.load(b.add(arr, ARR.ob_size_offset), ty=Ty.L)
            b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), chk_tc, fail_unlock)
            b.block(chk_tc)
            if needs_int_range_check(eff_fmt, op.val_fits if fmt else 0):
                chk_r = mir.cont()
                emit_array_tc_match(mir, arr, eff_fmt, chk_r, fail_unlock)
                b.block(chk_r)
                emit_int_val_range_check(mir, val, eff_fmt, fast, fail_unlock)
            else:
                emit_array_tc_match(mir, arr, eff_fmt, fast, fail_unlock)
            b.block(fast)
            buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
            emit_store_int_elem(mir, buf, idx, val, eff_fmt)
            self._bufs.emit_array_release_inline(arr, did_lock, done)
            b.block(fail_unlock, cold=True)
            self._bufs.emit_array_release_inline(arr, did_lock, slow, cold=True)
            b.block(slow, cold=True)
            self._bufs.emit_slow_set_scalar('ll_array_set_int', arr, idx, val, Ty.L, state)
            b.jmp(done)
            b.block(done)
            return

        chk_tc = mir.cont()
        chk_ru32, fast_u32, fast_q, chk_ru8, fast_u8, chk_ri, fast_i, ok_rel, fail_unlock, slow, done = (
            mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(),
            mir.cont(cold=True), mir.cont(cold=True), mir.cont(),
        )
        did_lock = self._bufs.emit_array_acquire_inline(arr, slow)
        n = b.load(b.add(arr, ARR.ob_size_offset), ty=Ty.L)
        b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), chk_tc, fail_unlock)
        b.block(chk_tc)
        buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
        emit_int_typecode_dispatch(
            mir,
            arr,
            fast_u32 if fits_u32 else chk_ru32,
            fast_q,
            fast_u8 if fits_u8 else chk_ru8,
            fast_i if fits_i32 else chk_ri,
            fail_unlock,
        )

        if not fits_u32:
            b.block(chk_ru32)
            emit_int_val_range_check(mir, val, 'I', fast_u32, fail_unlock)
        b.block(fast_u32)
        emit_store_int_elem(mir, buf, idx, val, 'I')
        b.jmp(ok_rel)

        b.block(fast_q)
        emit_store_int_elem(mir, buf, idx, val, 'q')
        b.jmp(ok_rel)

        if not fits_u8:
            b.block(chk_ru8)
            emit_int_val_range_check(mir, val, 'B', fast_u8, fail_unlock)
        b.block(fast_u8)
        emit_store_int_elem(mir, buf, idx, val, 'B')
        b.jmp(ok_rel)

        if not fits_i32:
            b.block(chk_ri)
            emit_int_val_range_check(mir, val, 'i', fast_i, fail_unlock)
        b.block(fast_i)
        emit_store_int_elem(mir, buf, idx, val, 'i')
        b.jmp(ok_rel)

        b.block(ok_rel)
        self._bufs.emit_array_release_inline(arr, did_lock, done)
        b.block(fail_unlock, cold=True)
        self._bufs.emit_array_release_inline(arr, did_lock, slow, cold=True)
        b.block(slow, cold=True)
        self._bufs.emit_slow_set_scalar('ll_array_set_int', arr, idx, val, Ty.L, state)
        b.jmp(done)
        b.block(done)

    def store_array_int(self, op: StoreArrayInt) -> MirValue | None:
        mir = self._mir
        arr = mir.obj(op.args[0])
        idx = mir.val(op.args[1])
        val = mir.val(op.args[2])
        state = check.not_none(op.state)
        fmt = valid_int_fmt(op.fmt)

        if (
            ARR.valid and
            ARR.sizeof_c_int == 4 and
            0 <= op.cache_slot < self._locks.array_cache_count and
            fmt and
            self._assets.can_resolve_helper('ll_array_cache_slow_set_int')
        ):
            self._store_array_int_cached(op, arr, idx, val, fmt, state)
            return None

        if ARR.valid and ARR.sizeof_c_int == 4 and len(op.args) == 5:
            self._store_array_int_buf(op, arr, idx, val, fmt, state)
            return None

        if op.check_type:
            tp = mir.b.load(mir.b.add(arr, OBJ.ob_type_offset), ty=Ty.L)
            self._guards.must(mir.b.cmp('ceql', tp, id(array.array), ty=Ty.W), state)

        if ARR.valid and ARR.sizeof_c_int == 4:
            self._store_array_int_inline(op, arr, idx, val, fmt, state)
            return None

        self._bufs.emit_slow_set_scalar('ll_array_set_int', arr, idx, val, Ty.L, state)
        return None

    # Integer array append & pop

    def array_append_int(self, op: ArrayAppendInt) -> MirValue | None:
        mir = self._mir
        b = mir.b
        arr = mir.obj(op.args[0])
        val = mir.val(op.args[1])
        state = check.not_none(op.state)
        fits_u8 = bool(op.val_fits & 1)
        fits_u32 = bool(op.val_fits & 2)
        fits_i32 = bool(op.val_fits & 4)

        if ARR.valid and ARR.sizeof_c_int == 4 and ARR.sizeof_c_long_long == 8:
            chk_exp, chk_cap, chk_tc = mir.cont(), mir.cont(), mir.cont()
            chk_ru32, fast_u32, fast_q, chk_ru8, fast_u8, chk_ri, fast_i, inc_sz, slow, done = (
                mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(),
                mir.cont(), mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont(),
            )
            emit_array_uncontended(mir, arr, chk_exp, slow)
            b.block(chk_exp)
            exp = b.load(b.add(arr, ARR.ob_exports_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', exp, 0, ty=Ty.W), chk_cap, slow)
            b.block(chk_cap)
            sz = b.load(b.add(arr, ARR.ob_size_offset), ty=Ty.L)
            alloc = b.load(b.add(arr, ARR.allocated_offset), ty=Ty.L)
            b.jnz(b.cmp('csltl', sz, alloc, ty=Ty.W), chk_tc, slow)
            b.block(chk_tc)
            buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
            emit_int_typecode_dispatch(
                mir,
                arr,
                fast_u32 if fits_u32 else chk_ru32,
                fast_q,
                fast_u8 if fits_u8 else chk_ru8,
                fast_i if fits_i32 else chk_ri,
                slow,
            )

            if not fits_u32:
                b.block(chk_ru32)
                emit_int_val_range_check(mir, val, 'I', fast_u32, slow)
            b.block(fast_u32)
            emit_store_int_elem(mir, buf, sz, val, 'I')
            b.jmp(inc_sz)

            b.block(fast_q)
            emit_store_int_elem(mir, buf, sz, val, 'q')
            b.jmp(inc_sz)

            if not fits_u8:
                b.block(chk_ru8)
                emit_int_val_range_check(mir, val, 'B', fast_u8, slow)
            b.block(fast_u8)
            emit_store_int_elem(mir, buf, sz, val, 'B')
            b.jmp(inc_sz)

            if not fits_i32:
                b.block(chk_ri)
                emit_int_val_range_check(mir, val, 'i', fast_i, slow)
            b.block(fast_i)
            emit_store_int_elem(mir, buf, sz, val, 'i')
            b.jmp(inc_sz)

            b.block(inc_sz)
            b.store(b.add(sz, 1), b.add(arr, ARR.ob_size_offset), ty=Ty.L)
            b.jmp(done)

            b.block(slow, cold=True)
            ok = check.not_none(b.call(
                self._assets.helper('ll_array_append_int'),
                [(Ty.L, arr), (Ty.L, val)],
                ty=Ty.W,
            ))
            self._guards.must(ok, state)
            b.jmp(done)
            b.block(done)
            return None

        ok = check.not_none(b.call(
            self._assets.helper('ll_array_append_int'),
            [(Ty.L, arr), (Ty.L, val)],
            ty=Ty.W,
        ))
        self._guards.must(ok, state)
        return None

    def array_pop_int(self, op: ArrayPopInt) -> MirValue | None:
        mir = self._mir
        b = mir.b
        arr = mir.obj(op.args[0])
        state = check.not_none(op.state)

        if ARR.valid and ARR.sizeof_c_int == 4 and ARR.sizeof_c_long_long == 8:
            chk_exp, chk_sz, chk_tc = mir.cont(), mir.cont(), mir.cont()
            fast_u32, fast_q, ok_q, fast_u8, fast_i, slow, done = (
                mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont(),
            )
            emit_array_uncontended(mir, arr, chk_exp, slow)
            b.block(chk_exp)
            exp = b.load(b.add(arr, ARR.ob_exports_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', exp, 0, ty=Ty.W), chk_sz, slow)
            b.block(chk_sz)
            sz = b.load(b.add(arr, ARR.ob_size_offset), ty=Ty.L)
            b.jnz(b.cmp('csgtl', sz, 0, ty=Ty.W), chk_tc, slow)
            b.block(chk_tc)
            idx = b.sub(sz, 1)
            buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
            emit_int_typecode_dispatch(mir, arr, fast_u32, fast_q, fast_u8, fast_i, slow)

            b.block(fast_u32)
            ival_u32 = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loaduw')
            b.store(idx, b.add(arr, ARR.ob_size_offset), ty=Ty.L)
            b.jmp(done)

            b.block(fast_q)
            ival_q = emit_load_int_elem(mir, buf, idx, 'q', ok_q, slow)
            b.block(ok_q)
            b.store(idx, b.add(arr, ARR.ob_size_offset), ty=Ty.L)
            b.jmp(done)

            b.block(fast_u8)
            ival_u8 = b.load(b.add(buf, idx), ty=Ty.L, op='loadub')
            b.store(idx, b.add(arr, ARR.ob_size_offset), ty=Ty.L)
            b.jmp(done)

            b.block(fast_i)
            ival_i = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loadsw')
            b.store(idx, b.add(arr, ARR.ob_size_offset), ty=Ty.L)
            b.jmp(done)

            b.block(slow, cold=True)
            ok = check.not_none(b.call(
                self._assets.helper('ll_array_pop_int'),
                [(Ty.L, arr), (Ty.L, mir.scratch)],
                ty=Ty.W,
            ))
            self._guards.must(ok, state)
            sval = b.load(mir.scratch, ty=Ty.L)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(
                out,
                Ty.L,
                ((fast_u32, ival_u32), (ok_q, ival_q), (fast_u8, ival_u8), (fast_i, ival_i), (slow_blk, sval)),
            ))
            return out

        ok = check.not_none(b.call(
            self._assets.helper('ll_array_pop_int'),
            [(Ty.L, arr), (Ty.L, mir.scratch)],
            ty=Ty.W,
        ))
        self._guards.must(ok, state)
        return b.load(mir.scratch, ty=Ty.L)


##


@lowers(ObjectLock)
def _object_lock(lo: LowerRuleCtx, op: ObjectLock) -> MirValue | None:
    return lo.builtins.arrays.object_lock(op)


@lowers(ArrayUnlock)
def _array_unlock(lo: LowerRuleCtx, op: ArrayUnlock) -> MirValue | None:
    return lo.builtins.arrays.array_unlock(op)


@lowers(ArrayCacheLoad)
def _array_cache_load(lo: LowerRuleCtx, op: ArrayCacheLoad) -> MirValue | None:
    return lo.builtins.arrays.array_cache_load(op)


@lowers(ArrayCacheSuspend)
def _array_cache_suspend(lo: LowerRuleCtx, op: ArrayCacheSuspend) -> MirValue | None:
    return lo.builtins.arrays.array_cache_suspend(op)


@lowers(ArrayBuf)
def _array_buf(lo: LowerRuleCtx, op: ArrayBuf) -> MirValue | None:
    return lo.builtins.arrays.array_buf(op)


@lowers(ArrayLen)
def _array_len(lo: LowerRuleCtx, op: ArrayLen) -> MirValue | None:
    return lo.builtins.arrays.array_len(op)


@lowers(ArrayDoubleItem)
def _array_double_item(lo: LowerRuleCtx, op: ArrayDoubleItem) -> MirValue | None:
    return lo.builtins.arrays.array_double_item(op)


@lowers(StoreArrayDouble)
def _store_array_double(lo: LowerRuleCtx, op: StoreArrayDouble) -> MirValue | None:
    return lo.builtins.arrays.store_array_double(op)


@lowers(ArrayIntItem)
def _array_int_item(lo: LowerRuleCtx, op: ArrayIntItem) -> MirValue | None:
    return lo.builtins.arrays.array_int_item(op)


@lowers(StoreArrayInt)
def _store_array_int(lo: LowerRuleCtx, op: StoreArrayInt) -> MirValue | None:
    return lo.builtins.arrays.store_array_int(op)


@lowers(ArrayAppendInt)
def _array_append_int(lo: LowerRuleCtx, op: ArrayAppendInt) -> MirValue | None:
    return lo.builtins.arrays.array_append_int(op)


@lowers(ArrayPopInt)
def _array_pop_int(lo: LowerRuleCtx, op: ArrayPopInt) -> MirValue | None:
    return lo.builtins.arrays.array_pop_int(op)
