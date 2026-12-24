"""`bytes` and `bytearray` operation lowering."""
from ....llpy.lib.bytes_ import BA_VALID as _BA_VALID
from ....llpy.lib.seqs import bytearray_item_inline as _ll_bytearray_item_inline
from ....llpy.lib.seqs import bytearray_store_inline as _ll_bytearray_store_inline
from ....llpy.lib.seqs import bytes_item_inline as _ll_bytes_item_inline
from ....llpy.lib.seqs import bytes_slice_to_int_inline as _ll_bytes_slice_to_int_inline
from ....llpy.lib.seqs import bytes_to_int_inline as _ll_bytes_to_int_inline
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
from ...ir.ops import StoreByteArrayItem
from ..rules import Emitter
from ..rules import lowers
from .common import LL_MTYPES
from .common import emit_ll


##


@lowers(BytesConcat)
def _bytes_concat(e: Emitter, op: BytesConcat) -> MirValue | None:
    b = e.b
    n = len(op.args)
    if n == 2:
        res = check.not_none(b.call(
            e.helper('ll_bytes_concat'),
            [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
            ty=Ty.L,
        ))
    elif n == 3:
        res = check.not_none(b.call(
            e.helper('ll_bytes_concat3'),
            [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.obj(op.args[2]))],
            ty=Ty.L,
        ))
    else:
        scratch = e.scratch
        for k, a in enumerate(op.args):
            b.store(e.obj(a), b.add(scratch, 8 * k), ty=Ty.L)
        res = check.not_none(b.call(
            e.helper('ll_bytes_join_arr'),
            [(Ty.L, scratch), (Ty.L, MirConst(n))],
            ty=Ty.L,
        ))

    ok = e.cont()
    b.jnz_nonnull(res, ok, e.oom())
    b.block(ok)
    return b.sr_steal(res)


@lowers(BytesSlice)
def _bytes_slice(e: Emitter, op: BytesSlice) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('ll_bytes_slice'),
        [
            (Ty.L, e.obj(op.args[0])),
            (Ty.L, e.val(op.args[1])),
            (Ty.L, e.val(op.args[2])),
            (Ty.W, MirConst(op.none_mask)),
        ],
        ty=Ty.L,
    ))
    ok = e.cont()
    b.jnz_nonnull(res, ok, e.oom())
    b.block(ok)
    return b.sr_steal(res)


@lowers(ByteArrayExtend)
def _bytearray_extend(e: Emitter, op: ByteArrayExtend) -> MirValue | None:
    b = e.b
    ok = check.not_none(b.call(
        e.helper('ll_bytearray_iadd_bytes'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
        ty=Ty.W,
    ))
    e.must(ok, check.not_none(op.state))
    return None


@lowers(ByteArrayNew)
def _bytearray_new(e: Emitter, op: ByteArrayNew) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('ll_bytearray_new_zero'),
        [(Ty.L, e.val(op.args[0]))],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(BytesNew)
def _bytes_new(e: Emitter, op: BytesNew) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('ll_bytes_new_zero'),
        [(Ty.L, e.val(op.args[0]))],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(ByteArrayExtendZero)
def _bytearray_extend_zero(e: Emitter, op: ByteArrayExtendZero) -> MirValue | None:
    b = e.b
    ok = check.not_none(b.call(
        e.helper('ll_bytearray_extend_zero'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.val(op.args[1]))],
        ty=Ty.W,
    ))
    e.must(ok, check.not_none(op.state))
    return None


@lowers(BytesToInt)
def _bytes_to_int(e: Emitter, op: BytesToInt) -> MirValue | None:
    b = e.b
    val = check.not_none(emit_ll(
        e,
        _ll_bytes_to_int_inline,
        [(e.obj(op.args[0]), LL_MTYPES['ptr'])],
        spec={'big_endian': op.big_endian},
    ))
    e.must(b.cmp('csgel', val, 0, ty=Ty.W), check.not_none(op.state))
    return val


@lowers(BytesSliceToInt)
def _bytes_slice_to_int(e: Emitter, op: BytesSliceToInt) -> MirValue | None:
    b = e.b
    val = check.not_none(emit_ll(
        e,
        _ll_bytes_slice_to_int_inline,
        [
            (e.obj(op.args[0]), LL_MTYPES['ptr']),
            (e.val(op.args[1]), LL_MTYPES['i64']),
            (e.val(op.args[2]), LL_MTYPES['i64']),
        ],
        spec={'none_mask': op.none_mask, 'big_endian': op.big_endian},
    ))
    e.must(b.cmp('csgel', val, 0, ty=Ty.W), check.not_none(op.state))
    return val


@lowers(BytesEqual)
def _bytes_equal(e: Emitter, op: BytesEqual) -> MirValue | None:
    b = e.b
    eq = check.not_none(b.call(
        e.helper('ll_bytes_eq'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
        ty=Ty.W,
    ))
    return b.cmp('ceqw' if op.negate else 'cnew', eq, 0, ty=Ty.W)


@lowers(BytesItem)
def _bytes_item(e: Emitter, op: BytesItem) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    val = check.not_none(emit_ll(
        e,
        _ll_bytes_item_inline,
        [(e.obj(op.args[0]), LL_MTYPES['ptr']), (e.val(op.args[1]), LL_MTYPES['i64'])],
    ))
    if op.landing is not None:
        ok, absent = e.cont(), e.cont(cold=True)
        b.jnz(b.cmp('csgel', val, 0, ty=Ty.W), ok, absent)
        b.block(absent, cold=True)
        e.land(op.landing, state)
        b.block(ok)
    else:
        e.must(b.cmp('csgel', val, 0, ty=Ty.W), state)
    return val


@lowers(ByteArrayItem)
def _bytearray_item(e: Emitter, op: ByteArrayItem) -> MirValue | None:
    b = e.b
    ba, idx = e.obj(op.args[0]), e.val(op.args[1])
    state = check.not_none(op.state)
    use_land = op.landing is not None and bool(_BA_VALID)
    if not e.inline_fast:
        val = check.not_none(b.call(e.helper('ll_bytearray_item'), [(Ty.L, ba), (Ty.L, idx)], ty=Ty.L))
        if use_land:
            ok, absent = e.cont(), e.cont(cold=True)
            b.jnz(b.cmp('csgel', val, 0, ty=Ty.W), ok, absent)
            b.block(absent, cold=True)
            e.land(check.not_none(op.landing), state)
            b.block(ok)
        else:
            e.must(b.cmp('csgel', val, 0, ty=Ty.W), state)
        return val

    fast = check.not_none(emit_ll(
        e,
        _ll_bytearray_item_inline,
        [(ba, LL_MTYPES['ptr']), (idx, LL_MTYPES['i64']), (e.tid, LL_MTYPES['u64'])],
        syms={'PyMutex_Unlock': e.address('PyMutex_Unlock')},
    ))
    fast_blk = check.not_none(b.cur_block).label
    done, slow_or_oob, contended = e.cont(), e.cont(cold=True), e.cont(cold=True)
    b.jnz(b.cmp('csgel', fast, 0, ty=Ty.W), done, slow_or_oob)
    b.block(slow_or_oob, cold=True)
    if use_land:
        absent = e.cont(cold=True)
        b.jnz(b.cmp('ceql', fast, -2, ty=Ty.W), contended, absent)
        b.block(contended, cold=True)
        slow = check.not_none(b.call(e.helper('ll_bytearray_item'), [(Ty.L, ba), (Ty.L, idx)], ty=Ty.L))
        slow_hit = e.cont(cold=True)
        b.jnz(b.cmp('csgel', slow, 0, ty=Ty.W), slow_hit, absent)
        b.block(absent, cold=True)
        e.land(check.not_none(op.landing), state)
        b.block(slow_hit, cold=True)
    else:
        b.jnz(b.cmp('ceql', fast, -2, ty=Ty.W), contended, e.leave(state))
        b.block(contended, cold=True)
        slow = check.not_none(b.call(e.helper('ll_bytearray_item'), [(Ty.L, ba), (Ty.L, idx)], ty=Ty.L))
        e.must(b.cmp('csgel', slow, 0, ty=Ty.W), state)
    slow_blk = check.not_none(b.cur_block).label
    b.jmp(done)
    b.block(done)
    out = b.tmp()
    b.emit(MirPhi(out, Ty.L, ((fast_blk, fast), (slow_blk, slow))))
    return out


@lowers(StoreByteArrayItem)
def _store_bytearray_item(e: Emitter, op: StoreByteArrayItem) -> MirValue | None:
    b = e.b
    ba, idx, val = e.obj(op.args[0]), e.val(op.args[1]), e.val(op.args[2])
    state = check.not_none(op.state)
    if not e.inline_fast:
        ok = check.not_none(b.call(
            e.helper('ll_bytearray_store'), [(Ty.L, ba), (Ty.L, idx), (Ty.L, val)], ty=Ty.W,
        ))
        e.must(ok, state)
        return None

    rc = check.not_none(emit_ll(
        e,
        _ll_bytearray_store_inline,
        [
            (ba, LL_MTYPES['ptr']),
            (idx, LL_MTYPES['i64']),
            (val, LL_MTYPES['i64']),
            (e.tid, LL_MTYPES['u64']),
        ],
        syms={'PyMutex_Unlock': e.address('PyMutex_Unlock')},
    ))
    done, slow_or_oob, contended = e.cont(), e.cont(cold=True), e.cont(cold=True)
    b.jnz(b.cmp('csgtw', rc, 0, ty=Ty.W), done, slow_or_oob)
    b.block(slow_or_oob, cold=True)
    b.jnz(b.cmp('ceqw', rc, -2, ty=Ty.W), contended, e.leave(state))
    b.block(contended, cold=True)
    ok = check.not_none(b.call(
        e.helper('ll_bytearray_store'), [(Ty.L, ba), (Ty.L, idx), (Ty.L, val)], ty=Ty.W,
    ))
    e.must(ok, state)
    b.jmp(done)
    b.block(done)
    return None


@lowers(ByteArraySlice)
def _bytearray_slice(e: Emitter, op: ByteArraySlice) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('ll_bytearray_slice'),
        [
            (Ty.L, e.obj(op.args[0])),
            (Ty.L, e.val(op.args[1])),
            (Ty.L, e.val(op.args[2])),
            (Ty.W, MirConst(op.none_mask)),
        ],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)
