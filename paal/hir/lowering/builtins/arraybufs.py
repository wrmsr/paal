"""`array.array` (and hoisted `bytearray` / `list`) buffer-lock, cache, typecode dispatch, and slow-path helpers."""
import array

from ....mir.nodes import Const as MirConst
from ....mir.nodes import Phi as MirPhi
from ....mir.nodes import ScalarConst
from ....mir.nodes import Temp as MirTemp
from ....mir.nodes import Ty
from ....mir.nodes import Value as MirValue
from ....utils import check
from ...ir.ops import ArrayBuf
from ...ir.ops import ArrayCacheLoad
from ...ir.ops import ArrayCacheSuspend
from ...ir.ops import ArrayLen
from ...ir.ops import ArrayUnlock
from ...ir.ops import ObjectLock
from ...ir.states import FrameState
from ..arraylocks import ArrayLocks
from ..assets import RuntimeAssets
from ..callouts import CallOutCoordinator
from ..guardsink import GuardDeoptSink
from ..mirstate import MirEmitter
from .common import ARR
from .common import BA
from .common import LL
from .common import OBJ
from .common import emit_array_slow_guard


##
# Shared locking, typecode-dispatch, and element load/store helpers


def emit_array_uncontended(
        mir: MirEmitter,
        arr: MirValue,
        ok_lbl: str,
        fail_lbl: str,
) -> None:
    """
    Free-threaded uncontended check for `array.array`: unlocked AND thread-unique
    (`ob_tid == tid`, `ob_ref_local == 1`, `ob_ref_shared == 0`).
    """

    b = mir.b
    chk_uniq, chk_loc, chk_sh = mir.cont(), mir.cont(), mir.cont()
    mtx = b.load(b.add(arr, LL['ob_mutex_offset']), ty=Ty.W, op='loadub', atomic='relaxed')
    b.jnz(b.cmp('ceqw', mtx, 0, ty=Ty.W), chk_uniq, fail_lbl)
    b.block(chk_uniq)
    tid = b.load(b.add(arr, OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', tid, mir.tid, ty=Ty.W), chk_loc, fail_lbl)
    b.block(chk_loc)
    loc = b.load_u32(b.add(arr, OBJ.ob_ref_local_offset), atomic='relaxed')
    b.jnz(b.cmp('ceqw', loc, 1, ty=Ty.W), chk_sh, fail_lbl)
    b.block(chk_sh)
    sh = b.load(b.add(arr, OBJ.ob_ref_shared_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', sh, 0, ty=Ty.W), ok_lbl, fail_lbl)


def emit_array_tc_match(
        mir: MirEmitter,
        arr: MirValue,
        fmt: str,
        ok_lbl: str,
        fail_lbl: str,
) -> None:
    """Branch to `ok_lbl` iff `arr->ob_descr->typecode` matches single exact format `fmt` (`'i'|'I'|'q'|'B'|'d'`)."""

    b = mir.b
    descr = b.load(b.add(arr, ARR.ob_descr_offset), ty=Ty.L)
    tc = b.load(b.add(descr, ARR.descr_typecode_offset), ty=Ty.W, op='loadub')
    if fmt == 'q' and ARR.sizeof_c_long == 8:
        chk_l = mir.cont()
        b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), ok_lbl, chk_l)
        b.block(chk_l)
        b.jnz(b.cmp('ceqw', tc, ord('l'), ty=Ty.W), ok_lbl, fail_lbl)
    else:
        b.jnz(b.cmp('ceqw', tc, ord(fmt), ty=Ty.W), ok_lbl, fail_lbl)


def emit_int_typecode_dispatch(
        mir: MirEmitter,
        arr: MirValue,
        lbl_u32: str,
        lbl_q: str,
        lbl_u8: str,
        lbl_i: str,
        fail_lbl: str,
) -> None:
    """Dispatch `arr->ob_descr->typecode` across `'I'`, `'q'`/`'l'`, `'B'`, `'i'`, or `fail_lbl`."""

    b = mir.b
    chk_q, chk_u8, chk_i = mir.cont(), mir.cont(), mir.cont()
    descr = b.load(b.add(arr, ARR.ob_descr_offset), ty=Ty.L)
    tc = b.load(b.add(descr, ARR.descr_typecode_offset), ty=Ty.W, op='loadub')
    b.jnz(b.cmp('ceqw', tc, ord('I'), ty=Ty.W), lbl_u32, chk_q)
    b.block(chk_q)
    if ARR.sizeof_c_long == 8:
        chk_l = mir.cont()
        b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), lbl_q, chk_l)
        b.block(chk_l)
        b.jnz(b.cmp('ceqw', tc, ord('l'), ty=Ty.W), lbl_q, chk_u8)
    else:
        b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), lbl_q, chk_u8)
    b.block(chk_u8)
    b.jnz(b.cmp('ceqw', tc, ord('B'), ty=Ty.W), lbl_u8, chk_i)
    b.block(chk_i)
    b.jnz(b.cmp('ceqw', tc, ord('i'), ty=Ty.W), lbl_i, fail_lbl)


def emit_load_int_elem(
        mir: MirEmitter,
        buf: MirValue,
        idx: MirValue,
        fmt: str,
        ok_lbl: str,
        fail_lbl: str,
) -> MirValue:
    b = mir.b
    if fmt == 'I':
        ival = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loaduw')
        b.jmp(ok_lbl)
        return ival

    if fmt == 'i':
        ival = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loadsw')
        b.jmp(ok_lbl)
        return ival

    if fmt == 'B':
        ival = b.load(b.add(buf, idx), ty=Ty.L, op='loadub')
        b.jmp(ok_lbl)
        return ival

    if fmt == 'h':
        ival = b.load(b.add(buf, b.shl(idx, 1)), ty=Ty.L, op='loadsh')
        b.jmp(ok_lbl)
        return ival

    if fmt == 'H':
        ival = b.load(b.add(buf, b.shl(idx, 1)), ty=Ty.L, op='loaduh')
        b.jmp(ok_lbl)
        return ival

    ival = b.load(b.add(buf, b.shl(idx, 3)), ty=Ty.L)
    b.jnz(
        b.cmp('ceql', b.sar(b.shl(ival, 4, ty=Ty.L), 4, ty=Ty.L), ival, ty=Ty.W),
        ok_lbl,
        fail_lbl,
    )
    return ival


def needs_int_range_check(fmt: str, val_fits: int) -> bool:
    if fmt == 'I':
        return not (val_fits & 2)

    if fmt == 'i':
        return not (val_fits & 4)

    if fmt == 'B':
        return not (val_fits & 1)

    if fmt == 'H':
        return not (val_fits & 8)

    if fmt == 'h':
        return not (val_fits & 16)

    return False


def emit_int_val_range_check(
        mir: MirEmitter,
        val: MirValue,
        fmt: str,
        ok_lbl: str,
        fail_lbl: str,
) -> None:
    b = mir.b
    if fmt == 'I':
        b.jnz(b.cmp('cultl', val, ScalarConst(0x100000000), ty=Ty.W), ok_lbl, fail_lbl)

    elif fmt == 'i':
        b.jnz(b.cmp('cultl', b.add(val, ScalarConst(0x80000000)), ScalarConst(0x100000000), ty=Ty.W), ok_lbl, fail_lbl)

    elif fmt == 'H':
        b.jnz(b.cmp('cultl', val, 65536, ty=Ty.W), ok_lbl, fail_lbl)

    elif fmt == 'h':
        b.jnz(b.cmp('cultl', b.add(val, 32768), 65536, ty=Ty.W), ok_lbl, fail_lbl)

    else:
        b.jnz(b.cmp('cultl', val, 256, ty=Ty.W), ok_lbl, fail_lbl)


def emit_store_int_elem(
        mir: MirEmitter,
        buf: MirValue,
        idx: MirValue,
        val: MirValue,
        fmt: str,
) -> None:
    b = mir.b
    if fmt in ('I', 'i'):
        b.store(val, b.add(buf, b.shl(idx, 2)), ty=Ty.W)

    elif fmt in ('h', 'H'):
        b.store(val, b.add(buf, b.shl(idx, 1)), ty=Ty.W, op='storeh')

    elif fmt == 'B':
        b.store(val, b.add(buf, idx), ty=Ty.W, op='storeb')

    else:
        b.store(val, b.add(buf, b.shl(idx, 3)), ty=Ty.L)


def valid_int_fmt(fmt: str) -> str:
    if (
            fmt in ('i', 'I', 'q', 'B', 'h', 'H') and
            (fmt != 'q' or ARR.sizeof_c_long_long == 8) and
            (fmt not in ('h', 'H') or ARR.sizeof_c_short == 2)
    ):
        return fmt
    return ''


def emit_load_float_elem(mir: MirEmitter, buf: MirValue, idx: MirValue, fmt: str) -> MirValue:
    b = mir.b
    if fmt == 'f':
        return b.exts(b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.S, op='loads'))
    return b.load(b.add(buf, b.shl(idx, 3)), ty=Ty.D)


def emit_store_float_elem(mir: MirEmitter, buf: MirValue, idx: MirValue, val: MirValue, fmt: str) -> None:
    b = mir.b
    if fmt == 'f':
        b.store(b.truncd(val), b.add(buf, b.shl(idx, 2)), ty=Ty.S, op='stores')
    else:
        b.store(val, b.add(buf, b.shl(idx, 3)), ty=Ty.D)


##


class ArrayBufferLowering:
    """Lowering for array/buffer lock acquisition, cache slots, `ArrayBuf`/`ArrayLen`, and scalar slow paths."""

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

    def emit_array_acquire_inline(
            self,
            arr: MirValue,
            slow_lbl: str,
    ) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        locks = self._locks
        b = mir.b
        if not assets.can_resolve_helper('PyMutex_Unlock'):
            body_lbl = mir.cont()
            emit_array_uncontended(mir, arr, body_lbl, slow_lbl)
            b.block(body_lbl)
            return None

        if (
            (locks.array_lock_count > 0 or locks.array_cache_count > 0) and
            assets.can_resolve_helper('ll_acquire_array_inline')
        ):
            try_lock, unlocked_ok, body_lbl = mir.cont(), mir.cont(), mir.cont()
            emit_array_uncontended(mir, arr, unlocked_ok, try_lock)
            b.block(try_lock)
            slots_ptr = locks.array_lock_slot(0) if locks.array_lock_count > 0 else MirConst(0)
            cbuf_ptr: MirValue = locks.array_cache_buf if locks.array_cache_count > 0 else MirConst(0)
            rc = check.not_none(b.call(
                assets.helper('ll_acquire_array_inline'),
                [
                    (Ty.L, arr),
                    (Ty.L, mir.tid),
                    (Ty.L, slots_ptr),
                    (Ty.L, MirConst(locks.array_lock_count)),
                    (Ty.L, cbuf_ptr),
                    (Ty.L, MirConst(locks.array_cache_count)),
                ],
                ty=Ty.W,
            ))
            b.jnz(b.cmp('csgew', rc, 0, ty=Ty.W), body_lbl, slow_lbl)
            b.block(unlocked_ok)
            z0 = b.copy(0, ty=Ty.W)
            b.jmp(body_lbl)
            b.block(body_lbl)
            did_lock = b.tmp()
            b.emit(MirPhi(did_lock, Ty.W, ((unlocked_ok, z0), (try_lock, rc))))
            return did_lock

        try_lock, unlocked_ok, locked_ok, body_lbl = mir.cont(), mir.cont(), mir.cont(), mir.cont()
        emit_array_uncontended(mir, arr, unlocked_ok, try_lock)
        b.block(try_lock)
        for j in range(locks.array_lock_count):
            nxt_chk = mir.cont()
            b.jnz(b.cmp('ceql', b.load(locks.array_lock_slot(j), ty=Ty.L), arr, ty=Ty.W), unlocked_ok, nxt_chk)
            b.block(nxt_chk)
        maddr = b.add(arr, LL['ob_mutex_offset'])
        b.jnz(b.casb(maddr, 0, 1), locked_ok, slow_lbl)
        b.block(unlocked_ok)
        z0 = b.copy(0, ty=Ty.W)
        b.jmp(body_lbl)
        b.block(locked_ok)
        z1 = b.copy(1, ty=Ty.W)
        b.jmp(body_lbl)
        b.block(body_lbl)
        did_lock = b.tmp()
        b.emit(MirPhi(did_lock, Ty.W, ((unlocked_ok, z0), (locked_ok, z1))))
        return did_lock

    def emit_array_release_inline(
            self,
            arr: MirValue,
            did_lock: MirValue | None,
            next_lbl: str,
            *,
            cold: bool = False,
    ) -> None:
        mir = self._mir
        b = mir.b
        if did_lock is None:
            b.jmp(next_lbl)
            return

        rel, rel_slow = mir.cont(cold=cold), mir.cont(cold=True)
        b.jnz(did_lock, rel, next_lbl)
        b.block(rel, cold=cold)
        maddr = b.add(arr, LL['ob_mutex_offset'])
        b.jnz(b.casb(maddr, 1, 0), next_lbl, rel_slow)
        b.block(rel_slow, cold=True)
        b.call(self._assets.helper('PyMutex_Unlock'), [(Ty.L, maddr)], ty=None)
        b.jmp(next_lbl)

    def emit_array_buf_guard(
            self,
            arr: MirValue,
            lock_slot: int,
            ok_lbl: str,
            fail_lbl: str,
    ) -> bool:
        mir = self._mir
        assets = self._assets
        locks = self._locks
        b = mir.b
        use_lock = 0 <= lock_slot < locks.array_lock_count
        if not use_lock:
            emit_array_uncontended(mir, arr, ok_lbl, fail_lbl)
            return False

        if assets.can_resolve_helper('ll_lock_array_slot'):
            try_lock = mir.cont()
            emit_array_uncontended(mir, arr, ok_lbl, try_lock)
            b.block(try_lock)
            cbuf_ptr: MirValue = locks.array_cache_buf if locks.array_cache_count > 0 else MirConst(0)
            got = check.not_none(b.call(
                assets.helper('ll_lock_array_slot'),
                [
                    (Ty.L, arr),
                    (Ty.L, mir.tid),
                    (Ty.L, locks.array_lock_slot(0)),
                    (Ty.L, MirConst(locks.array_lock_count)),
                    (Ty.L, MirConst(lock_slot)),
                    (Ty.L, cbuf_ptr),
                    (Ty.L, MirConst(locks.array_cache_count)),
                ],
                ty=Ty.W,
            ))
            b.jnz(got, ok_lbl, fail_lbl)
            return True

        try_lock, got_lock = mir.cont(), mir.cont()
        emit_array_uncontended(mir, arr, ok_lbl, try_lock)
        b.block(try_lock)
        for j in range(locks.array_lock_count):
            nxt_chk = mir.cont()
            b.jnz(b.cmp('ceql', b.load(locks.array_lock_slot(j), ty=Ty.L), arr, ty=Ty.W), ok_lbl, nxt_chk)
            b.block(nxt_chk)
        maddr = b.add(arr, LL['ob_mutex_offset'])
        b.jnz(b.casb(maddr, 0, 1), got_lock, fail_lbl)
        b.block(got_lock)
        b.store(arr, locks.array_lock_slot(lock_slot), ty=Ty.L)
        b.jmp(ok_lbl)
        return True

    def emit_slow_get_scalar(
            self,
            helper_name: str,
            arr: MirValue,
            idx: MirValue,
            state: FrameState,
            out_ty: Ty,
            *,
            check_type: bool = False,
    ) -> MirTemp:
        mir = self._mir
        b = mir.b
        emit_array_slow_guard(
            mir,
            self._locks,
            self._guards,
            self._callouts,
            state,
            arr if check_type else None,
            check_type=check_type,
        )
        ok = check.not_none(b.call(
            self._assets.helper(helper_name),
            [(Ty.L, arr), (Ty.L, idx), (Ty.L, mir.scratch)],
            ty=Ty.W,
        ))
        self._guards.must(ok, state)
        return b.load(mir.scratch, ty=out_ty)

    def emit_slow_set_scalar(
            self,
            helper_name: str,
            arr: MirValue,
            idx: MirValue,
            val: MirValue,
            val_ty: Ty,
            state: FrameState,
            *,
            check_type: bool = False,
    ) -> None:
        mir = self._mir
        b = mir.b
        emit_array_slow_guard(
            mir,
            self._locks,
            self._guards,
            self._callouts,
            state,
            arr if check_type else None,
            check_type=check_type,
        )
        ok = check.not_none(b.call(
            self._assets.helper(helper_name),
            [(Ty.L, arr), (Ty.L, idx), (val_ty, val)],
            ty=Ty.W,
        ))
        self._guards.must(ok, state)

    def _emit_unlock_slot_fast(self, lock_slot: int) -> None:
        if self._assets.can_resolve_helper('ll_unlock_array_slots'):
            self._mir.b.call(
                self._assets.helper('ll_unlock_array_slots'),
                [(Ty.L, self._locks.array_lock_slot(lock_slot)), (Ty.L, MirConst(1))],
                ty=None,
            )
        else:
            self._locks.emit_unlock_array_slot(lock_slot)

    def object_lock(self, op: ObjectLock) -> MirValue | None:
        mir = self._mir
        locks = self._locks
        b = mir.b
        state = check.not_none(op.state)
        slot = op.slot
        if not (0 <= slot < locks.array_lock_count):
            b.jmp(self._guards.leave(state))
            return None

        owner = mir.obj(op.args[0])
        miss = self._guards.leave(state)
        got_lock, locked_ok = mir.cont(), mir.cont()

        # Aliasing / nested-loop safety: if `owner` is already held in another active lock slot, skip `casb`
        # (PyMutex is non-reentrant) and leave `slot` cleared so `ArrayUnlock(slot)` is a no-op.
        for j in range(locks.array_lock_count):
            if j == slot:
                continue
            nxt_chk = mir.cont()
            b.jnz(b.cmp('ceql', b.load(locks.array_lock_slot(j), ty=Ty.L), owner, ty=Ty.W), locked_ok, nxt_chk)
            b.block(nxt_chk)

        maddr = b.add(owner, LL['ob_mutex_offset'])
        b.jnz(b.casb(maddr, 0, 1), got_lock, miss)
        b.block(got_lock)
        b.store(owner, locks.array_lock_slot(slot), ty=Ty.L)
        b.jmp(locked_ok)
        b.block(locked_ok)

        if op.check_no_dict:
            md_off = LL['managed_dict_offset']
            md_addr = b.sub(owner, -md_off) if md_off < 0 else b.add(owner, md_off)
            md_ptr = b.load(md_addr, ty=Ty.L, op='ldarl')
            no_dict_ok = mir.cont()
            b.jnz(b.cmp('ceql', md_ptr, 0, ty=Ty.W), no_dict_ok, miss)
            b.block(no_dict_ok)

        return None

    def array_unlock(self, op: ArrayUnlock) -> MirValue | None:
        self._locks.emit_unlock_array_slot(op.slot)
        return None

    def array_cache_load(self, op: ArrayCacheLoad) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        locks = self._locks
        if not ARR.valid or locks.array_cache_count <= 0 or not assets.can_resolve_helper('ll_array_cache_load_batch'):
            return None

        b = mir.b
        scratch = mir.scratch
        objs = [mir.obj(a) for a in op.args]
        cls_vals: list[MirValue] = [b.copy(id(oc)) if oc is not None else MirConst(0) for oc in op.owner_classes]
        for i, (slot, arg_idx, field_off, tc_ord) in enumerate(op.specs):
            packed = (slot & 0xFF) | ((tc_ord & 0xFF) << 8) | (field_off << 16)
            base = i * 24
            b.store(objs[arg_idx], scratch if base == 0 else b.add(scratch, base), ty=Ty.L)
            b.store(cls_vals[arg_idx], b.add(scratch, base + 8), ty=Ty.L)
            b.store(ScalarConst(packed), b.add(scratch, base + 16), ty=Ty.L)
        b.call(
            assets.helper('ll_array_cache_load_batch'),
            [
                (Ty.L, locks.array_cache_buf),
                (Ty.L, MirConst(locks.array_cache_count)),
                (Ty.L, scratch),
                (Ty.L, MirConst(len(op.specs))),
                (Ty.L, mir.tid),
            ],
            ty=None,
        )
        return None

    def array_cache_suspend(self, op: ArrayCacheSuspend) -> MirValue | None:
        self._locks.emit_clear_array_cache(op.lo, op.count)
        return None

    def _array_buf_bytearray(self, op: ArrayBuf) -> MirValue:
        mir = self._mir
        b = mir.b
        if not BA.valid:
            return b.copy(0)

        ba = mir.obj(op.args[0])
        ba_fail_unlocked = mir.cont(cold=True)
        if op.check_type:
            type_ok = mir.cont()
            tp = b.load(b.add(ba, OBJ.ob_type_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', tp, id(bytearray), ty=Ty.W), type_ok, ba_fail_unlocked)
            b.block(type_ok)

        ok_lbl, fail_locked, done = mir.cont(), mir.cont(cold=True), mir.cont()
        use_lock = self.emit_array_buf_guard(ba, op.lock_slot, ok_lbl, ba_fail_unlocked)

        b.block(ok_lbl)
        buf = b.load(b.add(ba, BA.ob_start_offset), ty=Ty.L)
        b.jnz_nonnull(buf, done, fail_locked if use_lock else ba_fail_unlocked)

        if use_lock:
            b.block(fail_locked, cold=True)
            self._emit_unlock_slot_fast(op.lock_slot)
            b.jmp(ba_fail_unlocked)

        b.block(ba_fail_unlocked, cold=True)
        zero = b.copy(0)
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((ok_lbl, buf), (ba_fail_unlocked, zero))))
        return out

    def _array_buf_single_fmt(
            self,
            op: ArrayBuf,
            arr: MirValue,
            fail_unlocked: str | None,
    ) -> MirValue:
        mir = self._mir
        b = mir.b
        if fail_unlocked is None:
            fail_unlocked = mir.cont(cold=True)

        lock_lbl, ok_lbl, fail_locked, done = mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont()
        emit_array_tc_match(mir, arr, op.fmt, lock_lbl, fail_unlocked)
        b.block(lock_lbl)
        use_lock = self.emit_array_buf_guard(arr, op.lock_slot, ok_lbl, fail_unlocked)
        b.block(ok_lbl)
        buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
        b.jnz_nonnull(buf, done, fail_locked if use_lock else fail_unlocked)
        if use_lock:
            b.block(fail_locked, cold=True)
            self._emit_unlock_slot_fast(op.lock_slot)
            b.jmp(fail_unlocked)

        b.block(fail_unlocked, cold=True)
        zero = b.copy(0)
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((ok_lbl, buf), (fail_unlocked, zero))))
        return out

    def _array_buf_tagged_int(
            self,
            op: ArrayBuf,
            arr: MirValue,
            fail_unlocked: str | None,
    ) -> MirValue:
        mir = self._mir
        b = mir.b
        chk_tc = mir.cont()
        ok_u32, tag_u32, ok_q, tag_q, ok_i, tag_i, ok_u8, tag_u8, fail_lbl, done = (
            mir.cont(), mir.cont(), mir.cont(), mir.cont(), mir.cont(),
            mir.cont(), mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont(),
        )
        use_lock = self.emit_array_buf_guard(arr, op.lock_slot, chk_tc, fail_lbl)
        b.block(chk_tc)
        emit_int_typecode_dispatch(mir, arr, ok_u32, ok_q, ok_u8, ok_i, fail_lbl)

        b.block(ok_i)
        buf_i = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
        b.jnz_nonnull(buf_i, tag_i, fail_lbl)
        b.block(tag_i)
        b.jmp(done)

        b.block(ok_q)
        raw_q = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
        b.jnz_nonnull(raw_q, tag_q, fail_lbl)
        b.block(tag_q)
        buf_q = b.or_(raw_q, 1)
        b.jmp(done)

        b.block(ok_u32)
        raw_u32 = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
        b.jnz_nonnull(raw_u32, tag_u32, fail_lbl)
        b.block(tag_u32)
        buf_u32 = b.or_(raw_u32, 2)
        b.jmp(done)

        b.block(ok_u8)
        raw_u8 = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
        b.jnz_nonnull(raw_u8, tag_u8, fail_lbl)
        b.block(tag_u8)
        buf_u8 = b.or_(raw_u8, 3)
        b.jmp(done)

        b.block(fail_lbl, cold=True)
        if use_lock:
            self._locks.emit_unlock_array_slot(op.lock_slot)
        zero = b.copy(0)
        fail_end = check.not_none(b.cur_block).label
        b.jmp(done)
        phi_in: list[tuple[str, MirValue]] = [
            (tag_i, buf_i), (tag_q, buf_q), (tag_u32, buf_u32), (tag_u8, buf_u8), (fail_end, zero),
        ]
        if fail_unlocked is not None:
            b.block(fail_unlocked, cold=True)
            zero_u = b.copy(0)
            b.jmp(done)
            phi_in.append((fail_unlocked, zero_u))
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, tuple(phi_in)))
        return out

    def _array_buf_list(self, op: ArrayBuf) -> MirValue:
        mir = self._mir
        b = mir.b
        lst = mir.obj(op.args[0])
        fail_unlocked = mir.cont(cold=True)
        if op.check_type:
            type_ok = mir.cont()
            tp = b.load(b.add(lst, OBJ.ob_type_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', tp, OBJ.list_type_addr, ty=Ty.W), type_ok, fail_unlocked)
            b.block(type_ok)

        ok_lbl, fail_locked, done = mir.cont(), mir.cont(cold=True), mir.cont()
        use_lock = self.emit_array_buf_guard(lst, op.lock_slot, ok_lbl, fail_unlocked)

        b.block(ok_lbl)
        buf = b.load(b.add(lst, OBJ.list_items_offset), ty=Ty.L)
        b.jnz_nonnull(buf, done, fail_locked if use_lock else fail_unlocked)

        if use_lock:
            b.block(fail_locked, cold=True)
            self._emit_unlock_slot_fast(op.lock_slot)
            b.jmp(fail_unlocked)

        b.block(fail_unlocked, cold=True)
        zero = b.copy(0)
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((ok_lbl, buf), (fail_unlocked, zero))))
        return out

    def array_buf(self, op: ArrayBuf) -> MirValue | None:
        mir = self._mir
        b = mir.b
        if op.typecode == 'ba':
            return self._array_buf_bytearray(op)

        if op.typecode == 'list':
            return self._array_buf_list(op)

        if (
                not ARR.valid or
                op.typecode not in ('d', 'f', 'i') or
                (op.typecode == 'i' and ARR.sizeof_c_int != 4) or
                (op.typecode == 'f' and ARR.sizeof_c_float != 4)
        ):
            return b.copy(0)

        arr = mir.obj(op.args[0])
        fail_unlocked: str | None = None
        if op.check_type:
            type_ok = mir.cont()
            fail_unlocked = mir.cont(cold=True)
            tp = b.load(b.add(arr, OBJ.ob_type_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', tp, id(array.array), ty=Ty.W), type_ok, fail_unlocked)
            b.block(type_ok)

        if op.typecode == 'i' and valid_int_fmt(op.fmt):
            return self._array_buf_single_fmt(op, arr, fail_unlocked)

        if op.typecode == 'i' and ARR.sizeof_c_long_long == 8:
            return self._array_buf_tagged_int(op, arr, fail_unlocked)

        chk_tc, ok_lbl, tag_ok, fail_lbl, done = mir.cont(), mir.cont(), mir.cont(), mir.cont(cold=True), mir.cont()
        use_lock = self.emit_array_buf_guard(arr, op.lock_slot, chk_tc, fail_lbl)
        b.block(chk_tc)
        descr = b.load(b.add(arr, ARR.ob_descr_offset), ty=Ty.L)
        tc = b.load(b.add(descr, ARR.descr_typecode_offset), ty=Ty.W, op='loadub')
        b.jnz(b.cmp('ceqw', tc, ord(op.typecode), ty=Ty.W), ok_lbl, fail_lbl)
        b.block(ok_lbl)
        buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
        b.jnz_nonnull(buf, tag_ok, fail_lbl)
        b.block(tag_ok)
        b.jmp(done)
        b.block(fail_lbl, cold=True)
        if use_lock:
            self._locks.emit_unlock_array_slot(op.lock_slot)
        zero = b.copy(0)
        fail_end = check.not_none(b.cur_block).label
        b.jmp(done)
        phi_in_d: list[tuple[str, MirValue]] = [(tag_ok, buf), (fail_end, zero)]
        if fail_unlocked is not None:
            b.block(fail_unlocked, cold=True)
            zero_u = b.copy(0)
            b.jmp(done)
            phi_in_d.append((fail_unlocked, zero_u))
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, tuple(phi_in_d)))
        return out

    def array_len(self, op: ArrayLen) -> MirValue | None:
        mir = self._mir
        b = mir.b
        abuf_op = op.args[1]
        tc = abuf_op.typecode if isinstance(abuf_op, ArrayBuf) else ''
        if tc == 'ba':
            if not BA.valid:
                return b.copy(0)
            size_off = BA.ob_size_offset

        elif tc == 'list':
            size_off = OBJ.var_size_offset

        else:
            if not ARR.valid:
                return b.copy(0)
            size_off = ARR.ob_size_offset

        arr = mir.obj(op.args[0])
        buf = mir.val(op.args[1])
        ok_lbl, fail_lbl, done = mir.cont(), mir.cont(cold=True), mir.cont()
        b.jnz_nonnull(buf, ok_lbl, fail_lbl)
        b.block(ok_lbl)
        n = b.load(b.add(arr, size_off), ty=Ty.L)
        b.jmp(done)
        b.block(fail_lbl, cold=True)
        zero = b.copy(0)
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((ok_lbl, n), (fail_lbl, zero))))
        return out
