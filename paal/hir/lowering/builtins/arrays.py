"""`array.array` (and hoisted `bytearray`) buffer-lock, cache, indexing, store, append, and pop lowering."""
import array

from ....mir.nodes import Const as MirConst
from ....mir.nodes import Phi as MirPhi
from ....mir.nodes import Temp as MirTemp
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
from ...ir.ops import StoreArrayDouble
from ...ir.ops import StoreArrayInt
from ...ir.states import FrameState
from ..rules import Emitter
from ..rules import lowers
from .common import ARR
from .common import BA
from .common import LL
from .common import OBJ
from .common import emit_array_slow_guard


##
# Shared locking, typecode-dispatch, element load/store, and slow-path helpers


def _emit_array_uncontended(
        e: Emitter,
        arr: MirValue,
        ok_lbl: str,
        fail_lbl: str,
) -> None:
    """
    Free-threaded uncontended check for `array.array`: unlocked AND thread-unique
    (`ob_tid == tid`, `ob_ref_local == 1`, `ob_ref_shared == 0`).
    """

    b = e.b
    chk_uniq, chk_loc, chk_sh = e.cont(), e.cont(), e.cont()
    mtx = b.load(b.add(arr, LL['ob_mutex_offset']), ty=Ty.W, op='loadub', atomic='relaxed')
    b.jnz(b.cmp('ceqw', mtx, 0, ty=Ty.W), chk_uniq, fail_lbl)
    b.block(chk_uniq)
    tid = b.load(b.add(arr, OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', tid, e.tid, ty=Ty.W), chk_loc, fail_lbl)
    b.block(chk_loc)
    loc = b.load_u32(b.add(arr, OBJ.ob_ref_local_offset), atomic='relaxed')
    b.jnz(b.cmp('ceqw', loc, 1, ty=Ty.W), chk_sh, fail_lbl)
    b.block(chk_sh)
    sh = b.load(b.add(arr, OBJ.ob_ref_shared_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', sh, 0, ty=Ty.W), ok_lbl, fail_lbl)


def _emit_array_tc_match(
        e: Emitter,
        arr: MirValue,
        fmt: str,
        ok_lbl: str,
        fail_lbl: str,
) -> None:
    """Branch to `ok_lbl` iff `arr->ob_descr->typecode` matches single exact format `fmt` (`'i'|'I'|'q'|'B'|'d'`)."""

    b = e.b
    descr = b.load(b.add(arr, ARR.ob_descr_offset), ty=Ty.L)
    tc = b.load(b.add(descr, ARR.descr_typecode_offset), ty=Ty.W, op='loadub')
    if fmt == 'q' and ARR.sizeof_c_long == 8:
        chk_l = e.cont()
        b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), ok_lbl, chk_l)
        b.block(chk_l)
        b.jnz(b.cmp('ceqw', tc, ord('l'), ty=Ty.W), ok_lbl, fail_lbl)
    else:
        b.jnz(b.cmp('ceqw', tc, ord(fmt), ty=Ty.W), ok_lbl, fail_lbl)


def _emit_int_typecode_dispatch(
        e: Emitter,
        arr: MirValue,
        lbl_u32: str,
        lbl_q: str,
        lbl_u8: str,
        lbl_i: str,
        fail_lbl: str,
) -> None:
    """Dispatch `arr->ob_descr->typecode` across `'I'`, `'q'`/`'l'`, `'B'`, `'i'`, or `fail_lbl`."""

    b = e.b
    chk_q, chk_u8, chk_i = e.cont(), e.cont(), e.cont()
    descr = b.load(b.add(arr, ARR.ob_descr_offset), ty=Ty.L)
    tc = b.load(b.add(descr, ARR.descr_typecode_offset), ty=Ty.W, op='loadub')
    b.jnz(b.cmp('ceqw', tc, ord('I'), ty=Ty.W), lbl_u32, chk_q)
    b.block(chk_q)
    if ARR.sizeof_c_long == 8:
        chk_l = e.cont()
        b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), lbl_q, chk_l)
        b.block(chk_l)
        b.jnz(b.cmp('ceqw', tc, ord('l'), ty=Ty.W), lbl_q, chk_u8)
    else:
        b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), lbl_q, chk_u8)
    b.block(chk_u8)
    b.jnz(b.cmp('ceqw', tc, ord('B'), ty=Ty.W), lbl_u8, chk_i)
    b.block(chk_i)
    b.jnz(b.cmp('ceqw', tc, ord('i'), ty=Ty.W), lbl_i, fail_lbl)


def _emit_array_acquire_inline(
        e: Emitter,
        arr: MirValue,
        slow_lbl: str,
) -> MirValue | None:
    b = e.b
    if not e.can_resolve_helper('PyMutex_Unlock'):
        body_lbl = e.cont()
        _emit_array_uncontended(e, arr, body_lbl, slow_lbl)
        b.block(body_lbl)
        return None

    if (e.array_lock_count > 0 or e.array_cache_count > 0) and e.can_resolve_helper('ll_acquire_array_inline'):
        try_lock, unlocked_ok, body_lbl = e.cont(), e.cont(), e.cont()
        _emit_array_uncontended(e, arr, unlocked_ok, try_lock)
        b.block(try_lock)
        slots_ptr = e.array_lock_slot(0) if e.array_lock_count > 0 else MirConst(0)
        cbuf_ptr: MirValue = e.array_cache_buf if e.array_cache_count > 0 else MirConst(0)
        rc = check.not_none(b.call(
            e.helper('ll_acquire_array_inline'),
            [
                (Ty.L, arr),
                (Ty.L, e.tid),
                (Ty.L, slots_ptr),
                (Ty.L, MirConst(e.array_lock_count)),
                (Ty.L, cbuf_ptr),
                (Ty.L, MirConst(e.array_cache_count)),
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

    try_lock, unlocked_ok, locked_ok, body_lbl = e.cont(), e.cont(), e.cont(), e.cont()
    _emit_array_uncontended(e, arr, unlocked_ok, try_lock)
    b.block(try_lock)
    for j in range(e.array_lock_count):
        nxt_chk = e.cont()
        b.jnz(b.cmp('ceql', b.load(e.array_lock_slot(j), ty=Ty.L), arr, ty=Ty.W), unlocked_ok, nxt_chk)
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


def _emit_array_release_inline(
        e: Emitter,
        arr: MirValue,
        did_lock: MirValue | None,
        next_lbl: str,
        *,
        cold: bool = False,
) -> None:
    b = e.b
    if did_lock is None:
        b.jmp(next_lbl)
        return
    rel, rel_slow = e.cont(cold=cold), e.cont(cold=True)
    b.jnz(did_lock, rel, next_lbl)
    b.block(rel, cold=cold)
    maddr = b.add(arr, LL['ob_mutex_offset'])
    b.jnz(b.casb(maddr, 1, 0), next_lbl, rel_slow)
    b.block(rel_slow, cold=True)
    b.call(e.helper('PyMutex_Unlock'), [(Ty.L, maddr)], ty=None)
    b.jmp(next_lbl)


def _emit_array_buf_guard(
        e: Emitter,
        arr: MirValue,
        lock_slot: int,
        ok_lbl: str,
        fail_lbl: str,
) -> bool:
    b = e.b
    use_lock = 0 <= lock_slot < e.array_lock_count
    if not use_lock:
        _emit_array_uncontended(e, arr, ok_lbl, fail_lbl)
        return False

    if e.can_resolve_helper('ll_lock_array_slot'):
        try_lock = e.cont()
        _emit_array_uncontended(e, arr, ok_lbl, try_lock)
        b.block(try_lock)
        cbuf_ptr: MirValue = e.array_cache_buf if e.array_cache_count > 0 else MirConst(0)
        got = check.not_none(b.call(
            e.helper('ll_lock_array_slot'),
            [
                (Ty.L, arr),
                (Ty.L, e.tid),
                (Ty.L, e.array_lock_slot(0)),
                (Ty.L, MirConst(e.array_lock_count)),
                (Ty.L, MirConst(lock_slot)),
                (Ty.L, cbuf_ptr),
                (Ty.L, MirConst(e.array_cache_count)),
            ],
            ty=Ty.W,
        ))
        b.jnz(got, ok_lbl, fail_lbl)
        return True

    try_lock, got_lock = e.cont(), e.cont()
    _emit_array_uncontended(e, arr, ok_lbl, try_lock)
    b.block(try_lock)
    for j in range(e.array_lock_count):
        nxt_chk = e.cont()
        b.jnz(b.cmp('ceql', b.load(e.array_lock_slot(j), ty=Ty.L), arr, ty=Ty.W), ok_lbl, nxt_chk)
        b.block(nxt_chk)
    maddr = b.add(arr, LL['ob_mutex_offset'])
    b.jnz(b.casb(maddr, 0, 1), got_lock, fail_lbl)
    b.block(got_lock)
    b.store(arr, e.array_lock_slot(lock_slot), ty=Ty.L)
    b.jmp(ok_lbl)
    return True


def _emit_load_int_elem(
        e: Emitter,
        buf: MirValue,
        idx: MirValue,
        fmt: str,
        ok_lbl: str,
        fail_lbl: str,
) -> MirValue:
    b = e.b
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
    ival = b.load(b.add(buf, b.shl(idx, 3)), ty=Ty.L)
    b.jnz(
        b.cmp('ceql', b.sar(b.shl(ival, 4, ty=Ty.L), 4, ty=Ty.L), ival, ty=Ty.W),
        ok_lbl,
        fail_lbl,
    )
    return ival


def _needs_int_range_check(fmt: str, val_fits: int) -> bool:
    if fmt == 'I':
        return not (val_fits & 2)
    if fmt == 'i':
        return not (val_fits & 4)
    if fmt == 'B':
        return not (val_fits & 1)
    return False


def _emit_int_val_range_check(
        e: Emitter,
        val: MirValue,
        fmt: str,
        ok_lbl: str,
        fail_lbl: str,
) -> None:
    b = e.b
    if fmt == 'I':
        b.jnz(b.cmp('cultl', val, 0x100000000, ty=Ty.W), ok_lbl, fail_lbl)
    elif fmt == 'i':
        b.jnz(b.cmp('cultl', b.add(val, 0x80000000), 0x100000000, ty=Ty.W), ok_lbl, fail_lbl)
    else:
        b.jnz(b.cmp('cultl', val, 256, ty=Ty.W), ok_lbl, fail_lbl)


def _emit_store_int_elem(
        e: Emitter,
        buf: MirValue,
        idx: MirValue,
        val: MirValue,
        fmt: str,
) -> None:
    b = e.b
    if fmt in ('I', 'i'):
        b.store(val, b.add(buf, b.shl(idx, 2)), ty=Ty.W)
    elif fmt == 'B':
        b.store(val, b.add(buf, idx), ty=Ty.W, op='storeb')
    else:
        b.store(val, b.add(buf, b.shl(idx, 3)), ty=Ty.L)


def _emit_slow_get_scalar(
        e: Emitter,
        helper_name: str,
        arr: MirValue,
        idx: MirValue,
        state: FrameState,
        out_ty: Ty,
        *,
        check_type: bool = False,
) -> MirTemp:
    b = e.b
    emit_array_slow_guard(e, state, arr if check_type else None, check_type=check_type)
    ok = check.not_none(b.call(
        e.helper(helper_name),
        [(Ty.L, arr), (Ty.L, idx), (Ty.L, e.scratch)],
        ty=Ty.W,
    ))
    e.must(ok, state)
    return b.load(e.scratch, ty=out_ty)


def _emit_slow_set_scalar(
        e: Emitter,
        helper_name: str,
        arr: MirValue,
        idx: MirValue,
        val: MirValue,
        val_ty: Ty,
        state: FrameState,
        *,
        check_type: bool = False,
) -> None:
    b = e.b
    emit_array_slow_guard(e, state, arr if check_type else None, check_type=check_type)
    ok = check.not_none(b.call(
        e.helper(helper_name),
        [(Ty.L, arr), (Ty.L, idx), (val_ty, val)],
        ty=Ty.W,
    ))
    e.must(ok, state)


def _valid_int_fmt(fmt: str) -> str:
    if fmt in ('i', 'I', 'q', 'B') and (fmt != 'q' or ARR.sizeof_c_long_long == 8):
        return fmt
    return ''


##
# Lock / cache management and `ArrayBuf` / `ArrayLen`


@lowers(ArrayUnlock)
def _array_unlock(e: Emitter, op: ArrayUnlock) -> MirValue | None:
    e.emit_unlock_array_slot(op.slot)
    return None


@lowers(ArrayCacheLoad)
def _array_cache_load(e: Emitter, op: ArrayCacheLoad) -> MirValue | None:
    if not ARR.valid or e.array_cache_count <= 0 or not e.can_resolve_helper('ll_array_cache_load_batch'):
        return None
    b = e.b
    scratch = e.scratch
    objs = [e.obj(a) for a in op.args]
    cls_vals: list[MirValue] = [b.copy(id(oc)) if oc is not None else MirConst(0) for oc in op.owner_classes]
    for i, (slot, arg_idx, field_off, tc_ord) in enumerate(op.specs):
        packed = (slot & 0xFF) | ((tc_ord & 0xFF) << 8) | (field_off << 16)
        base = i * 24
        b.store(objs[arg_idx], scratch if base == 0 else b.add(scratch, base), ty=Ty.L)
        b.store(cls_vals[arg_idx], b.add(scratch, base + 8), ty=Ty.L)
        b.store(MirConst(packed), b.add(scratch, base + 16), ty=Ty.L)
    b.call(
        e.helper('ll_array_cache_load_batch'),
        [
            (Ty.L, e.array_cache_buf),
            (Ty.L, MirConst(e.array_cache_count)),
            (Ty.L, scratch),
            (Ty.L, MirConst(len(op.specs))),
            (Ty.L, e.tid),
        ],
        ty=None,
    )
    return None


@lowers(ArrayCacheSuspend)
def _array_cache_suspend(e: Emitter, op: ArrayCacheSuspend) -> MirValue | None:
    e.emit_clear_array_cache(op.lo, op.count)
    return None


def _emit_unlock_slot_fast(e: Emitter, lock_slot: int) -> None:
    if e.can_resolve_helper('ll_unlock_array_slots'):
        e.b.call(
            e.helper('ll_unlock_array_slots'),
            [(Ty.L, e.array_lock_slot(lock_slot)), (Ty.L, MirConst(1))],
            ty=None,
        )
    else:
        e.emit_unlock_array_slot(lock_slot)


def _array_buf_bytearray(e: Emitter, op: ArrayBuf) -> MirValue:
    b = e.b
    if not BA.valid:
        return b.copy(0)

    ba = e.obj(op.args[0])
    ba_fail_unlocked = e.cont(cold=True)
    if op.check_type:
        type_ok = e.cont()
        tp = b.load(b.add(ba, OBJ.ob_type_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', tp, id(bytearray), ty=Ty.W), type_ok, ba_fail_unlocked)
        b.block(type_ok)

    ok_lbl, fail_locked, done = e.cont(), e.cont(cold=True), e.cont()
    use_lock = _emit_array_buf_guard(e, ba, op.lock_slot, ok_lbl, ba_fail_unlocked)

    b.block(ok_lbl)
    buf = b.load(b.add(ba, BA.ob_start_offset), ty=Ty.L)
    b.jnz_nonnull(buf, done, fail_locked if use_lock else ba_fail_unlocked)

    if use_lock:
        b.block(fail_locked, cold=True)
        _emit_unlock_slot_fast(e, op.lock_slot)
        b.jmp(ba_fail_unlocked)

    b.block(ba_fail_unlocked, cold=True)
    zero = b.copy(0)
    b.jmp(done)
    b.block(done)
    out = b.tmp()
    b.emit(MirPhi(out, Ty.L, ((ok_lbl, buf), (ba_fail_unlocked, zero))))
    return out


def _array_buf_single_fmt(
        e: Emitter,
        op: ArrayBuf,
        arr: MirValue,
        fail_unlocked: str | None,
) -> MirValue:
    b = e.b
    if fail_unlocked is None:
        fail_unlocked = e.cont(cold=True)
    lock_lbl, ok_lbl, fail_locked, done = e.cont(), e.cont(), e.cont(cold=True), e.cont()
    _emit_array_tc_match(e, arr, op.fmt, lock_lbl, fail_unlocked)
    b.block(lock_lbl)
    use_lock = _emit_array_buf_guard(e, arr, op.lock_slot, ok_lbl, fail_unlocked)
    b.block(ok_lbl)
    buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
    b.jnz_nonnull(buf, done, fail_locked if use_lock else fail_unlocked)
    if use_lock:
        b.block(fail_locked, cold=True)
        _emit_unlock_slot_fast(e, op.lock_slot)
        b.jmp(fail_unlocked)
    b.block(fail_unlocked, cold=True)
    zero = b.copy(0)
    b.jmp(done)
    b.block(done)
    out = b.tmp()
    b.emit(MirPhi(out, Ty.L, ((ok_lbl, buf), (fail_unlocked, zero))))
    return out


def _array_buf_tagged_int(
        e: Emitter,
        op: ArrayBuf,
        arr: MirValue,
        fail_unlocked: str | None,
) -> MirValue:
    b = e.b
    chk_tc = e.cont()
    ok_u32, tag_u32, ok_q, tag_q, ok_i, tag_i, ok_u8, tag_u8, fail_lbl, done = (
        e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont(),
    )
    use_lock = _emit_array_buf_guard(e, arr, op.lock_slot, chk_tc, fail_lbl)
    b.block(chk_tc)
    _emit_int_typecode_dispatch(e, arr, ok_u32, ok_q, ok_u8, ok_i, fail_lbl)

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
        e.emit_unlock_array_slot(op.lock_slot)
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


def _array_buf_list(e: Emitter, op: ArrayBuf) -> MirValue:
    b = e.b
    lst = e.obj(op.args[0])
    fail_unlocked = e.cont(cold=True)
    if op.check_type:
        type_ok = e.cont()
        tp = b.load(b.add(lst, OBJ.ob_type_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', tp, OBJ.list_type_addr, ty=Ty.W), type_ok, fail_unlocked)
        b.block(type_ok)

    ok_lbl, fail_locked, done = e.cont(), e.cont(cold=True), e.cont()
    use_lock = _emit_array_buf_guard(e, lst, op.lock_slot, ok_lbl, fail_unlocked)

    b.block(ok_lbl)
    buf = b.load(b.add(lst, OBJ.list_items_offset), ty=Ty.L)
    b.jnz_nonnull(buf, done, fail_locked if use_lock else fail_unlocked)

    if use_lock:
        b.block(fail_locked, cold=True)
        _emit_unlock_slot_fast(e, op.lock_slot)
        b.jmp(fail_unlocked)

    b.block(fail_unlocked, cold=True)
    zero = b.copy(0)
    b.jmp(done)
    b.block(done)
    out = b.tmp()
    b.emit(MirPhi(out, Ty.L, ((ok_lbl, buf), (fail_unlocked, zero))))
    return out


@lowers(ArrayBuf)
def _array_buf(e: Emitter, op: ArrayBuf) -> MirValue | None:
    b = e.b
    if op.typecode == 'ba':
        return _array_buf_bytearray(e, op)
    if op.typecode == 'list':
        return _array_buf_list(e, op)

    if not ARR.valid or op.typecode not in ('d', 'i') or (op.typecode == 'i' and ARR.sizeof_c_int != 4):
        return b.copy(0)

    arr = e.obj(op.args[0])
    fail_unlocked: str | None = None
    if op.check_type:
        type_ok = e.cont()
        fail_unlocked = e.cont(cold=True)
        tp = b.load(b.add(arr, OBJ.ob_type_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', tp, id(array.array), ty=Ty.W), type_ok, fail_unlocked)
        b.block(type_ok)

    if op.typecode == 'i' and _valid_int_fmt(op.fmt):
        return _array_buf_single_fmt(e, op, arr, fail_unlocked)

    if op.typecode == 'i' and ARR.sizeof_c_long_long == 8:
        return _array_buf_tagged_int(e, op, arr, fail_unlocked)

    chk_tc, ok_lbl, tag_ok, fail_lbl, done = e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont()
    use_lock = _emit_array_buf_guard(e, arr, op.lock_slot, chk_tc, fail_lbl)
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
        e.emit_unlock_array_slot(op.lock_slot)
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


@lowers(ArrayLen)
def _array_len(e: Emitter, op: ArrayLen) -> MirValue | None:
    b = e.b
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

    arr = e.obj(op.args[0])
    buf = e.val(op.args[1])
    ok_lbl, fail_lbl, done = e.cont(), e.cont(cold=True), e.cont()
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


##
# Double array item load & store


def _array_double_item_cached(
        e: Emitter,
        op: ArrayDoubleItem,
        arr: MirValue,
        idx: MirValue,
        state: FrameState,
) -> MirValue:
    b = e.b
    slot_p = e.array_cache_slot(op.cache_slot)
    cbuf = b.load(slot_p, ty=Ty.L)
    ceff_len = b.load(b.add(slot_p, 8), ty=Ty.L)
    fast, slow, done = e.cont(), e.cont(cold=True), e.cont()
    b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), fast, slow)
    b.block(fast)
    fval = b.load(b.add(cbuf, b.shl(idx, 3)), ty=Ty.D)
    b.jmp(done)
    b.block(slow, cold=True)
    emit_array_slow_guard(e, state)
    cls_v: MirValue = b.copy(id(op.owner_cls)) if op.owner_cls is not None else MirConst(0)
    ok = check.not_none(b.call(
        e.helper('ll_array_cache_slow_get_double'),
        [(Ty.L, arr), (Ty.L, MirConst(op.field_off)), (Ty.L, cls_v), (Ty.L, idx), (Ty.L, e.scratch), (Ty.L, e.tid)],
        ty=Ty.W,
    ))
    e.must(ok, state)
    sval = b.load(e.scratch, ty=Ty.D)
    slow_blk = check.not_none(b.cur_block).label
    b.jmp(done)
    b.block(done)
    out = b.tmp()
    b.emit(MirPhi(out, Ty.D, ((fast, fval), (slow_blk, sval))))
    return out


def _array_double_item_buf(
        e: Emitter,
        op: ArrayDoubleItem,
        arr: MirValue,
        idx: MirValue,
        state: FrameState,
) -> MirValue:
    b = e.b
    buf = e.val(op.args[2])
    eff_len = e.val(op.args[3])
    fast, slow, done = e.cont(), e.cont(cold=True), e.cont()
    b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
    b.block(fast)
    fval = b.load(b.add(buf, b.shl(idx, 3)), ty=Ty.D)
    b.jmp(done)
    b.block(slow, cold=True)
    sval = _emit_slow_get_scalar(e, 'll_array_get_double', arr, idx, state, Ty.D, check_type=op.check_type)
    slow_blk = check.not_none(b.cur_block).label
    b.jmp(done)
    b.block(done)
    out = b.tmp()
    b.emit(MirPhi(out, Ty.D, ((fast, fval), (slow_blk, sval))))
    return out


@lowers(ArrayDoubleItem)
def _array_double_item(e: Emitter, op: ArrayDoubleItem) -> MirValue | None:
    b = e.b
    arr = e.obj(op.args[0])
    idx = e.val(op.args[1])
    state = check.not_none(op.state)

    if (
        ARR.valid and
        0 <= op.cache_slot < e.array_cache_count and
        e.can_resolve_helper('ll_array_cache_slow_get_double')
    ):
        return _array_double_item_cached(e, op, arr, idx, state)

    if ARR.valid and len(op.args) == 4:
        return _array_double_item_buf(e, op, arr, idx, state)

    if op.check_type:
        tp = b.load(b.add(arr, OBJ.ob_type_offset), ty=Ty.L)
        e.must(b.cmp('ceql', tp, id(array.array), ty=Ty.W), state)

    if ARR.valid:
        chk_b, fast, ok_done, fail_unlock, slow, done = (
            e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont(cold=True), e.cont(),
        )
        did_lock = _emit_array_acquire_inline(e, arr, slow)
        _emit_array_tc_match(e, arr, 'd', chk_b, fail_unlock)
        b.block(chk_b)
        n = b.load(b.add(arr, ARR.ob_size_offset), ty=Ty.L)
        b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), fast, fail_unlock)
        b.block(fast)
        buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
        fval = b.load(b.add(buf, b.shl(idx, 3)), ty=Ty.D)
        _emit_array_release_inline(e, arr, did_lock, ok_done)
        b.block(ok_done)
        b.jmp(done)
        b.block(fail_unlock, cold=True)
        _emit_array_release_inline(e, arr, did_lock, slow, cold=True)
        b.block(slow, cold=True)
        sval = _emit_slow_get_scalar(e, 'll_array_get_double', arr, idx, state, Ty.D)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.D, ((ok_done, fval), (slow_blk, sval))))
        return out

    return _emit_slow_get_scalar(e, 'll_array_get_double', arr, idx, state, Ty.D)


@lowers(StoreArrayDouble)
def _store_array_double(e: Emitter, op: StoreArrayDouble) -> MirValue | None:
    b = e.b
    arr = e.obj(op.args[0])
    idx = e.val(op.args[1])
    val = e.val(op.args[2])
    state = check.not_none(op.state)

    if (
        ARR.valid and
        0 <= op.cache_slot < e.array_cache_count and
        e.can_resolve_helper('ll_array_cache_slow_set_double')
    ):
        slot_p = e.array_cache_slot(op.cache_slot)
        cbuf = b.load(slot_p, ty=Ty.L)
        ceff_len = b.load(b.add(slot_p, 8), ty=Ty.L)
        fast, slow, done = e.cont(), e.cont(cold=True), e.cont()
        b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), fast, slow)
        b.block(fast)
        b.store(val, b.add(cbuf, b.shl(idx, 3)), ty=Ty.D)
        b.jmp(done)
        b.block(slow, cold=True)
        emit_array_slow_guard(e, state)
        cls_v: MirValue = b.copy(id(op.owner_cls)) if op.owner_cls is not None else MirConst(0)
        ok = check.not_none(b.call(
            e.helper('ll_array_cache_slow_set_double'),
            [(Ty.L, arr), (Ty.L, MirConst(op.field_off)), (Ty.L, cls_v), (Ty.L, idx), (Ty.D, val), (Ty.L, e.tid)],
            ty=Ty.W,
        ))
        e.must(ok, state)
        b.jmp(done)
        b.block(done)
        return None

    if ARR.valid and len(op.args) == 5:
        buf = e.val(op.args[3])
        eff_len = e.val(op.args[4])
        fast, slow, done = e.cont(), e.cont(cold=True), e.cont()
        b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
        b.block(fast)
        b.store(val, b.add(buf, b.shl(idx, 3)), ty=Ty.D)
        b.jmp(done)
        b.block(slow, cold=True)
        _emit_slow_set_scalar(e, 'll_array_set_double', arr, idx, val, Ty.D, state, check_type=op.check_type)
        b.jmp(done)
        b.block(done)
        return None

    if op.check_type:
        tp = b.load(b.add(arr, OBJ.ob_type_offset), ty=Ty.L)
        e.must(b.cmp('ceql', tp, id(array.array), ty=Ty.W), state)

    if ARR.valid:
        chk_b, fast, fail_unlock, slow, done = e.cont(), e.cont(), e.cont(cold=True), e.cont(cold=True), e.cont()
        did_lock = _emit_array_acquire_inline(e, arr, slow)
        _emit_array_tc_match(e, arr, 'd', chk_b, fail_unlock)
        b.block(chk_b)
        n = b.load(b.add(arr, ARR.ob_size_offset), ty=Ty.L)
        b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), fast, fail_unlock)
        b.block(fast)
        buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
        b.store(val, b.add(buf, b.shl(idx, 3)), ty=Ty.D)
        _emit_array_release_inline(e, arr, did_lock, done)
        b.block(fail_unlock, cold=True)
        _emit_array_release_inline(e, arr, did_lock, slow, cold=True)
        b.block(slow, cold=True)
        _emit_slow_set_scalar(e, 'll_array_set_double', arr, idx, val, Ty.D, state)
        b.jmp(done)
        b.block(done)
        return None

    _emit_slow_set_scalar(e, 'll_array_set_double', arr, idx, val, Ty.D, state)
    return None


##
# Integer array item load (`ArrayIntItem`)


def _array_int_item_cached(
        e: Emitter,
        op: ArrayIntItem,
        arr: MirValue,
        idx: MirValue,
        fmt: str,
        state: FrameState,
) -> MirValue:
    b = e.b
    slot_p = e.array_cache_slot(op.cache_slot)
    cbuf = b.load(slot_p, ty=Ty.L)
    ceff_len = b.load(b.add(slot_p, 8), ty=Ty.L)
    fast, slow, done = e.cont(), e.cont(cold=True), e.cont()
    b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), fast, slow)
    b.block(fast)
    ival = _emit_load_int_elem(e, cbuf, idx, fmt, done, slow)
    b.block(slow, cold=True)
    emit_array_slow_guard(e, state)
    cls_v: MirValue = b.copy(id(op.owner_cls)) if op.owner_cls is not None else MirConst(0)
    ok = check.not_none(b.call(
        e.helper('ll_array_cache_slow_get_int'),
        [(Ty.L, arr), (Ty.L, MirConst(op.field_off)), (Ty.L, cls_v), (Ty.L, idx), (Ty.L, e.scratch), (Ty.L, e.tid)],
        ty=Ty.W,
    ))
    e.must(ok, state)
    sval = b.load(e.scratch, ty=Ty.L)
    slow_blk = check.not_none(b.cur_block).label
    b.jmp(done)
    b.block(done)
    out = b.tmp()
    b.emit(MirPhi(out, Ty.L, ((fast, ival), (slow_blk, sval))))
    return out


def _array_int_item_buf(
        e: Emitter,
        op: ArrayIntItem,
        arr: MirValue,
        idx: MirValue,
        fmt: str,
        state: FrameState,
) -> MirValue:
    b = e.b
    buf = e.val(op.args[2])
    eff_len = e.val(op.args[3])

    if fmt:
        fast, slow, done = e.cont(), e.cont(cold=True), e.cont()
        b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
        b.block(fast)
        ival = _emit_load_int_elem(e, buf, idx, fmt, done, slow)
        b.block(slow, cold=True)
        sval = _emit_slow_get_scalar(e, 'll_array_get_int', arr, idx, state, Ty.L, check_type=op.check_type)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast, ival), (slow_blk, sval))))
        return out

    if ARR.sizeof_c_long_long == 8:
        fast, fast_s, fast_u, fast_i, fast_q, fast_u32, fast_u8, slow, done = (
            e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont(),
        )
        b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
        b.block(fast)
        b.jnz(b.cmp('cnel', b.and_(buf, 2), 0, ty=Ty.W), fast_u, fast_s)
        b.block(fast_s)
        b.jnz(b.cmp('cnel', b.and_(buf, 1), 0, ty=Ty.W), fast_q, fast_i)
        b.block(fast_u)
        b.jnz(b.cmp('cnel', b.and_(buf, 1), 0, ty=Ty.W), fast_u8, fast_u32)

        b.block(fast_i)
        ival_i = _emit_load_int_elem(e, buf, idx, 'i', done, slow)
        b.block(fast_q)
        ival_q = _emit_load_int_elem(e, b.and_(buf, -4), idx, 'q', done, slow)
        b.block(fast_u32)
        ival_u32 = _emit_load_int_elem(e, b.and_(buf, -4), idx, 'I', done, slow)
        b.block(fast_u8)
        ival_u8 = _emit_load_int_elem(e, b.and_(buf, -4), idx, 'B', done, slow)

        b.block(slow, cold=True)
        sval = _emit_slow_get_scalar(e, 'll_array_get_int', arr, idx, state, Ty.L, check_type=op.check_type)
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

    fast, slow, done = e.cont(), e.cont(cold=True), e.cont()
    b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
    b.block(fast)
    ival = _emit_load_int_elem(e, buf, idx, 'i', done, slow)
    b.block(slow, cold=True)
    sval = _emit_slow_get_scalar(e, 'll_array_get_int', arr, idx, state, Ty.L, check_type=op.check_type)
    slow_blk = check.not_none(b.cur_block).label
    b.jmp(done)
    b.block(done)
    out = b.tmp()
    b.emit(MirPhi(out, Ty.L, ((fast, ival), (slow_blk, sval))))
    return out


def _array_int_item_inline(
        e: Emitter,
        arr: MirValue,
        idx: MirValue,
        fmt: str,
        state: FrameState,
) -> MirValue:
    b = e.b
    if fmt or ARR.sizeof_c_long_long != 8:
        eff_fmt = fmt or 'i'
        chk_tc, fast, ok_rel, ok_done, fail_unlock, slow, done = (
            e.cont(), e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont(cold=True), e.cont(),
        )
        did_lock = _emit_array_acquire_inline(e, arr, slow)
        n = b.load(b.add(arr, ARR.ob_size_offset), ty=Ty.L)
        b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), chk_tc, fail_unlock)
        b.block(chk_tc)
        _emit_array_tc_match(e, arr, eff_fmt, fast, fail_unlock)
        b.block(fast)
        buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
        ival = _emit_load_int_elem(e, buf, idx, eff_fmt, ok_rel, fail_unlock)
        b.block(ok_rel)
        _emit_array_release_inline(e, arr, did_lock, ok_done)
        b.block(ok_done)
        b.jmp(done)
        b.block(fail_unlock, cold=True)
        _emit_array_release_inline(e, arr, did_lock, slow, cold=True)
        b.block(slow, cold=True)
        sval = _emit_slow_get_scalar(e, 'll_array_get_int', arr, idx, state, Ty.L)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((ok_done, ival), (slow_blk, sval))))
        return out

    chk_tc = e.cont()
    fast_u32, fast_q, fast_u8, fast_i, ok_rel, ok_done, fail_unlock, slow, done = (
        e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(),
        e.cont(cold=True), e.cont(cold=True), e.cont(),
    )
    did_lock = _emit_array_acquire_inline(e, arr, slow)
    n = b.load(b.add(arr, ARR.ob_size_offset), ty=Ty.L)
    b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), chk_tc, fail_unlock)
    b.block(chk_tc)
    buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
    _emit_int_typecode_dispatch(e, arr, fast_u32, fast_q, fast_u8, fast_i, fail_unlock)

    b.block(fast_u32)
    ival_u32 = _emit_load_int_elem(e, buf, idx, 'I', ok_rel, fail_unlock)
    b.block(fast_q)
    ival_q = _emit_load_int_elem(e, buf, idx, 'q', ok_rel, fail_unlock)
    b.block(fast_u8)
    ival_u8 = _emit_load_int_elem(e, buf, idx, 'B', ok_rel, fail_unlock)
    b.block(fast_i)
    ival_i = _emit_load_int_elem(e, buf, idx, 'i', ok_rel, fail_unlock)

    b.block(ok_rel)
    fast_val = b.tmp()
    b.emit(MirPhi(
        fast_val,
        Ty.L,
        ((fast_u32, ival_u32), (fast_q, ival_q), (fast_u8, ival_u8), (fast_i, ival_i)),
    ))
    _emit_array_release_inline(e, arr, did_lock, ok_done)
    b.block(ok_done)
    b.jmp(done)
    b.block(fail_unlock, cold=True)
    _emit_array_release_inline(e, arr, did_lock, slow, cold=True)
    b.block(slow, cold=True)
    sval = _emit_slow_get_scalar(e, 'll_array_get_int', arr, idx, state, Ty.L)
    slow_blk = check.not_none(b.cur_block).label
    b.jmp(done)
    b.block(done)
    out = b.tmp()
    b.emit(MirPhi(out, Ty.L, ((ok_done, fast_val), (slow_blk, sval))))
    return out


@lowers(ArrayIntItem)
def _array_int_item(e: Emitter, op: ArrayIntItem) -> MirValue | None:
    arr = e.obj(op.args[0])
    idx = e.val(op.args[1])
    state = check.not_none(op.state)
    fmt = _valid_int_fmt(op.fmt)

    if (
        ARR.valid and
        ARR.sizeof_c_int == 4 and
        0 <= op.cache_slot < e.array_cache_count and
        fmt and
        e.can_resolve_helper('ll_array_cache_slow_get_int')
    ):
        return _array_int_item_cached(e, op, arr, idx, fmt, state)

    if ARR.valid and ARR.sizeof_c_int == 4 and len(op.args) == 4:
        return _array_int_item_buf(e, op, arr, idx, fmt, state)

    if op.check_type:
        tp = e.b.load(e.b.add(arr, OBJ.ob_type_offset), ty=Ty.L)
        e.must(e.b.cmp('ceql', tp, id(array.array), ty=Ty.W), state)

    if ARR.valid and ARR.sizeof_c_int == 4:
        return _array_int_item_inline(e, arr, idx, fmt, state)

    return _emit_slow_get_scalar(e, 'll_array_get_int', arr, idx, state, Ty.L)


##
# Integer array item store (`StoreArrayInt`)


def _store_array_int_cached(
        e: Emitter,
        op: StoreArrayInt,
        arr: MirValue,
        idx: MirValue,
        val: MirValue,
        fmt: str,
        state: FrameState,
) -> None:
    b = e.b
    slot_p = e.array_cache_slot(op.cache_slot)
    cbuf = b.load(slot_p, ty=Ty.L)
    ceff_len = b.load(b.add(slot_p, 8), ty=Ty.L)
    fast, slow, done = e.cont(), e.cont(cold=True), e.cont()

    if _needs_int_range_check(fmt, op.val_fits):
        chk_r = e.cont()
        b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), chk_r, slow)
        b.block(chk_r)
        _emit_int_val_range_check(e, val, fmt, fast, slow)
    else:
        b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), fast, slow)

    b.block(fast)
    _emit_store_int_elem(e, cbuf, idx, val, fmt)
    b.jmp(done)
    b.block(slow, cold=True)
    emit_array_slow_guard(e, state)
    cls_v: MirValue = b.copy(id(op.owner_cls)) if op.owner_cls is not None else MirConst(0)
    ok = check.not_none(b.call(
        e.helper('ll_array_cache_slow_set_int'),
        [(Ty.L, arr), (Ty.L, MirConst(op.field_off)), (Ty.L, cls_v), (Ty.L, idx), (Ty.L, val), (Ty.L, e.tid)],
        ty=Ty.W,
    ))
    e.must(ok, state)
    b.jmp(done)
    b.block(done)


def _store_array_int_buf(
        e: Emitter,
        op: StoreArrayInt,
        arr: MirValue,
        idx: MirValue,
        val: MirValue,
        fmt: str,
        state: FrameState,
) -> None:
    b = e.b
    buf = e.val(op.args[3])
    eff_len = e.val(op.args[4])
    fits_u8 = bool(op.val_fits & 1)
    fits_u32 = bool(op.val_fits & 2)
    fits_i32 = bool(op.val_fits & 4)

    if fmt:
        fast, slow, done = e.cont(), e.cont(cold=True), e.cont()
        if _needs_int_range_check(fmt, op.val_fits):
            chk_r = e.cont()
            b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), chk_r, slow)
            b.block(chk_r)
            _emit_int_val_range_check(e, val, fmt, fast, slow)
        else:
            b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
        b.block(fast)
        _emit_store_int_elem(e, buf, idx, val, fmt)
        b.jmp(done)
        b.block(slow, cold=True)
        _emit_slow_set_scalar(e, 'll_array_set_int', arr, idx, val, Ty.L, state, check_type=op.check_type)
        b.jmp(done)
        b.block(done)
        return

    if ARR.sizeof_c_long_long == 8:
        fast, fast_s, fast_u, chk_ri, fast_i, fast_q, chk_ru32, fast_u32, chk_ru8, fast_u8, slow, done = (
            e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(),
            e.cont(), e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont(),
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
            _emit_int_val_range_check(e, val, 'i', fast_i, slow)
        b.block(fast_i)
        _emit_store_int_elem(e, buf, idx, val, 'i')
        b.jmp(done)

        b.block(fast_q)
        _emit_store_int_elem(e, b.and_(buf, -4), idx, val, 'q')
        b.jmp(done)

        if not fits_u32:
            b.block(chk_ru32)
            _emit_int_val_range_check(e, val, 'I', fast_u32, slow)
        b.block(fast_u32)
        _emit_store_int_elem(e, b.and_(buf, -4), idx, val, 'I')
        b.jmp(done)

        if not fits_u8:
            b.block(chk_ru8)
            _emit_int_val_range_check(e, val, 'B', fast_u8, slow)
        b.block(fast_u8)
        _emit_store_int_elem(e, b.and_(buf, -4), idx, val, 'B')
        b.jmp(done)

        b.block(slow, cold=True)
        _emit_slow_set_scalar(e, 'll_array_set_int', arr, idx, val, Ty.L, state, check_type=op.check_type)
        b.jmp(done)
        b.block(done)
        return

    chk_r, fast, slow, done = e.cont(), e.cont(), e.cont(cold=True), e.cont()
    b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), chk_r, slow)
    b.block(chk_r)
    _emit_int_val_range_check(e, val, 'i', fast, slow)
    b.block(fast)
    _emit_store_int_elem(e, buf, idx, val, 'i')
    b.jmp(done)
    b.block(slow, cold=True)
    _emit_slow_set_scalar(e, 'll_array_set_int', arr, idx, val, Ty.L, state, check_type=op.check_type)
    b.jmp(done)
    b.block(done)


def _store_array_int_inline(
        e: Emitter,
        op: StoreArrayInt,
        arr: MirValue,
        idx: MirValue,
        val: MirValue,
        fmt: str,
        state: FrameState,
) -> None:
    b = e.b
    fits_u8 = bool(op.val_fits & 1)
    fits_u32 = bool(op.val_fits & 2)
    fits_i32 = bool(op.val_fits & 4)

    if fmt or ARR.sizeof_c_long_long != 8:
        eff_fmt = fmt or 'i'
        chk_tc, fast, fail_unlock, slow, done = (
            e.cont(), e.cont(), e.cont(cold=True), e.cont(cold=True), e.cont(),
        )
        did_lock = _emit_array_acquire_inline(e, arr, slow)
        n = b.load(b.add(arr, ARR.ob_size_offset), ty=Ty.L)
        b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), chk_tc, fail_unlock)
        b.block(chk_tc)
        if _needs_int_range_check(eff_fmt, op.val_fits if fmt else 0):
            chk_r = e.cont()
            _emit_array_tc_match(e, arr, eff_fmt, chk_r, fail_unlock)
            b.block(chk_r)
            _emit_int_val_range_check(e, val, eff_fmt, fast, fail_unlock)
        else:
            _emit_array_tc_match(e, arr, eff_fmt, fast, fail_unlock)
        b.block(fast)
        buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
        _emit_store_int_elem(e, buf, idx, val, eff_fmt)
        _emit_array_release_inline(e, arr, did_lock, done)
        b.block(fail_unlock, cold=True)
        _emit_array_release_inline(e, arr, did_lock, slow, cold=True)
        b.block(slow, cold=True)
        _emit_slow_set_scalar(e, 'll_array_set_int', arr, idx, val, Ty.L, state)
        b.jmp(done)
        b.block(done)
        return

    chk_tc = e.cont()
    chk_ru32, fast_u32, fast_q, chk_ru8, fast_u8, chk_ri, fast_i, ok_rel, fail_unlock, slow, done = (
        e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(),
        e.cont(cold=True), e.cont(cold=True), e.cont(),
    )
    did_lock = _emit_array_acquire_inline(e, arr, slow)
    n = b.load(b.add(arr, ARR.ob_size_offset), ty=Ty.L)
    b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), chk_tc, fail_unlock)
    b.block(chk_tc)
    buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
    _emit_int_typecode_dispatch(
        e,
        arr,
        fast_u32 if fits_u32 else chk_ru32,
        fast_q,
        fast_u8 if fits_u8 else chk_ru8,
        fast_i if fits_i32 else chk_ri,
        fail_unlock,
    )

    if not fits_u32:
        b.block(chk_ru32)
        _emit_int_val_range_check(e, val, 'I', fast_u32, fail_unlock)
    b.block(fast_u32)
    _emit_store_int_elem(e, buf, idx, val, 'I')
    b.jmp(ok_rel)

    b.block(fast_q)
    _emit_store_int_elem(e, buf, idx, val, 'q')
    b.jmp(ok_rel)

    if not fits_u8:
        b.block(chk_ru8)
        _emit_int_val_range_check(e, val, 'B', fast_u8, fail_unlock)
    b.block(fast_u8)
    _emit_store_int_elem(e, buf, idx, val, 'B')
    b.jmp(ok_rel)

    if not fits_i32:
        b.block(chk_ri)
        _emit_int_val_range_check(e, val, 'i', fast_i, fail_unlock)
    b.block(fast_i)
    _emit_store_int_elem(e, buf, idx, val, 'i')
    b.jmp(ok_rel)

    b.block(ok_rel)
    _emit_array_release_inline(e, arr, did_lock, done)
    b.block(fail_unlock, cold=True)
    _emit_array_release_inline(e, arr, did_lock, slow, cold=True)
    b.block(slow, cold=True)
    _emit_slow_set_scalar(e, 'll_array_set_int', arr, idx, val, Ty.L, state)
    b.jmp(done)
    b.block(done)


@lowers(StoreArrayInt)
def _store_array_int(e: Emitter, op: StoreArrayInt) -> MirValue | None:
    arr = e.obj(op.args[0])
    idx = e.val(op.args[1])
    val = e.val(op.args[2])
    state = check.not_none(op.state)
    fmt = _valid_int_fmt(op.fmt)

    if (
        ARR.valid and
        ARR.sizeof_c_int == 4 and
        0 <= op.cache_slot < e.array_cache_count and
        fmt and
        e.can_resolve_helper('ll_array_cache_slow_set_int')
    ):
        _store_array_int_cached(e, op, arr, idx, val, fmt, state)
        return None

    if ARR.valid and ARR.sizeof_c_int == 4 and len(op.args) == 5:
        _store_array_int_buf(e, op, arr, idx, val, fmt, state)
        return None

    if op.check_type:
        tp = e.b.load(e.b.add(arr, OBJ.ob_type_offset), ty=Ty.L)
        e.must(e.b.cmp('ceql', tp, id(array.array), ty=Ty.W), state)

    if ARR.valid and ARR.sizeof_c_int == 4:
        _store_array_int_inline(e, op, arr, idx, val, fmt, state)
        return None

    _emit_slow_set_scalar(e, 'll_array_set_int', arr, idx, val, Ty.L, state)
    return None


##
# Integer array append & pop


@lowers(ArrayAppendInt)
def _array_append_int(e: Emitter, op: ArrayAppendInt) -> MirValue | None:
    b = e.b
    arr = e.obj(op.args[0])
    val = e.val(op.args[1])
    state = check.not_none(op.state)
    fits_u8 = bool(op.val_fits & 1)
    fits_u32 = bool(op.val_fits & 2)
    fits_i32 = bool(op.val_fits & 4)

    if ARR.valid and ARR.sizeof_c_int == 4 and ARR.sizeof_c_long_long == 8:
        chk_exp, chk_cap, chk_tc = e.cont(), e.cont(), e.cont()
        chk_ru32, fast_u32, fast_q, chk_ru8, fast_u8, chk_ri, fast_i, inc_sz, slow, done = (
            e.cont(), e.cont(), e.cont(), e.cont(), e.cont(),
            e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont(),
        )
        _emit_array_uncontended(e, arr, chk_exp, slow)
        b.block(chk_exp)
        exp = b.load(b.add(arr, ARR.ob_exports_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', exp, 0, ty=Ty.W), chk_cap, slow)
        b.block(chk_cap)
        sz = b.load(b.add(arr, ARR.ob_size_offset), ty=Ty.L)
        alloc = b.load(b.add(arr, ARR.allocated_offset), ty=Ty.L)
        b.jnz(b.cmp('csltl', sz, alloc, ty=Ty.W), chk_tc, slow)
        b.block(chk_tc)
        buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
        _emit_int_typecode_dispatch(
            e,
            arr,
            fast_u32 if fits_u32 else chk_ru32,
            fast_q,
            fast_u8 if fits_u8 else chk_ru8,
            fast_i if fits_i32 else chk_ri,
            slow,
        )

        if not fits_u32:
            b.block(chk_ru32)
            _emit_int_val_range_check(e, val, 'I', fast_u32, slow)
        b.block(fast_u32)
        _emit_store_int_elem(e, buf, sz, val, 'I')
        b.jmp(inc_sz)

        b.block(fast_q)
        _emit_store_int_elem(e, buf, sz, val, 'q')
        b.jmp(inc_sz)

        if not fits_u8:
            b.block(chk_ru8)
            _emit_int_val_range_check(e, val, 'B', fast_u8, slow)
        b.block(fast_u8)
        _emit_store_int_elem(e, buf, sz, val, 'B')
        b.jmp(inc_sz)

        if not fits_i32:
            b.block(chk_ri)
            _emit_int_val_range_check(e, val, 'i', fast_i, slow)
        b.block(fast_i)
        _emit_store_int_elem(e, buf, sz, val, 'i')
        b.jmp(inc_sz)

        b.block(inc_sz)
        b.store(b.add(sz, 1), b.add(arr, ARR.ob_size_offset), ty=Ty.L)
        b.jmp(done)

        b.block(slow, cold=True)
        ok = check.not_none(b.call(e.helper('ll_array_append_int'), [(Ty.L, arr), (Ty.L, val)], ty=Ty.W))
        e.must(ok, state)
        b.jmp(done)
        b.block(done)
        return None

    ok = check.not_none(b.call(e.helper('ll_array_append_int'), [(Ty.L, arr), (Ty.L, val)], ty=Ty.W))
    e.must(ok, state)
    return None


@lowers(ArrayPopInt)
def _array_pop_int(e: Emitter, op: ArrayPopInt) -> MirValue | None:
    b = e.b
    arr = e.obj(op.args[0])
    state = check.not_none(op.state)

    if ARR.valid and ARR.sizeof_c_int == 4 and ARR.sizeof_c_long_long == 8:
        chk_exp, chk_sz, chk_tc = e.cont(), e.cont(), e.cont()
        fast_u32, fast_q, ok_q, fast_u8, fast_i, slow, done = (
            e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont(),
        )
        _emit_array_uncontended(e, arr, chk_exp, slow)
        b.block(chk_exp)
        exp = b.load(b.add(arr, ARR.ob_exports_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', exp, 0, ty=Ty.W), chk_sz, slow)
        b.block(chk_sz)
        sz = b.load(b.add(arr, ARR.ob_size_offset), ty=Ty.L)
        b.jnz(b.cmp('csgtl', sz, 0, ty=Ty.W), chk_tc, slow)
        b.block(chk_tc)
        idx = b.sub(sz, 1)
        buf = b.load(b.add(arr, ARR.ob_item_offset), ty=Ty.L)
        _emit_int_typecode_dispatch(e, arr, fast_u32, fast_q, fast_u8, fast_i, slow)

        b.block(fast_u32)
        ival_u32 = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loaduw')
        b.store(idx, b.add(arr, ARR.ob_size_offset), ty=Ty.L)
        b.jmp(done)

        b.block(fast_q)
        ival_q = _emit_load_int_elem(e, buf, idx, 'q', ok_q, slow)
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
        ok = check.not_none(b.call(e.helper('ll_array_pop_int'), [(Ty.L, arr), (Ty.L, e.scratch)], ty=Ty.W))
        e.must(ok, state)
        sval = b.load(e.scratch, ty=Ty.L)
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

    ok = check.not_none(b.call(e.helper('ll_array_pop_int'), [(Ty.L, arr), (Ty.L, e.scratch)], ty=Ty.W))
    e.must(ok, state)
    return b.load(e.scratch, ty=Ty.L)
