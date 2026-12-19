"""`struct` pack/unpack lowering (`StructPack`, `StructPackInto`, `StructCheckOffset`, `StructUnpack*`)."""
import typing as ta

from ....llpy.lib.structs import bytearray_read_scalar_inline as _ll_bytearray_read_scalar_inline
from ....llpy.lib.structs import bytearray_write_buf_inline as _ll_bytearray_write_buf_inline
from ....llpy.lib.structs import unbox_i64_exact_inline as _ll_unbox_i64_exact_inline
from ....llpy.lib.structs import unbox_u64_exact_inline as _ll_unbox_u64_exact_inline
from ....mir.nodes import Const as MirConst
from ....mir.nodes import Phi as MirPhi
from ....mir.nodes import Ty
from ....mir.nodes import Value as MirValue
from ....utils import check
from ...ir.ops import MEMBER_BYTE_SIZES
from ...ir.ops import StructCheckOffset
from ...ir.ops import StructPack
from ...ir.ops import StructPackInto
from ...ir.ops import StructUnpackByteArray
from ...ir.ops import StructUnpackBytes
from ...ir.reps import Rep
from ...ir.states import FrameState
from ..rules import Emitter
from ..rules import lowers
from .common import LL
from .common import LL_MTYPES
from .common import OBJ
from .common import emit_array_slow_guard
from .common import emit_ll
from .common import exact


##


_STRUCT_BYTES_SVAL_OFF: int = LL['bytes_sval_offset']

_STRUCT_S59_LIMIT: int = 1 << 59

_STRUCT_PACK_INT_RANGE: ta.Mapping[str, tuple[int, int, str | None]] = frozendict({
    'i8': (1 << 7, 1 << 8, 'storeb'),
    'u8': (0, 1 << 8, 'storeb'),
    'i16': (1 << 15, 1 << 16, 'storeh'),
    'u16': (0, 1 << 16, 'storeh'),
    'i32': (1 << 31, 1 << 32, None),
    'u32': (0, 1 << 32, None),
})

_STRUCT_UNPACK_LE: ta.Mapping[str, tuple[Ty, str | None]] = frozendict({
    'i8': (Ty.L, 'loadsb'),
    'u8': (Ty.L, 'loadub'),
    'i16': (Ty.L, 'loadsh'),
    'u16': (Ty.L, 'loaduh'),
    'i32': (Ty.L, 'loadsw'),
    'u32': (Ty.L, 'loaduw'),
    'i64': (Ty.L, None),
    'u64': (Ty.L, None),
    'f64': (Ty.D, None),
})


def _bswap16(e: Emitter, v: MirValue) -> MirValue:
    b = e.b
    return b.or_(b.shl(b.and_(v, 0xFF), 8), b.and_(b.shr(v, 8), 0xFF))


def _bswap32_l(e: Emitter, v: MirValue) -> MirValue:
    b = e.b
    t = b.or_(b.shl(b.and_(v, 0x00FF_00FF), 8), b.and_(b.shr(v, 8), 0x00FF_00FF))
    return b.or_(b.shl(b.and_(t, 0xFFFF), 16), b.and_(b.shr(t, 16), 0xFFFF))


def _bswap32_w(e: Emitter, v: MirValue) -> MirValue:
    b = e.b
    t = b.or_(
        b.shl(b.and_(v, 0x00FF_00FF, ty=Ty.W), 8, ty=Ty.W),
        b.and_(b.shr(v, 8, ty=Ty.W), 0x00FF_00FF, ty=Ty.W),
        ty=Ty.W,
    )
    return b.or_(
        b.shl(b.and_(t, 0xFFFF, ty=Ty.W), 16, ty=Ty.W),
        b.and_(b.shr(t, 16, ty=Ty.W), 0xFFFF, ty=Ty.W),
        ty=Ty.W,
    )


def _bswap64(e: Emitter, v: MirValue) -> MirValue:
    b = e.b
    lo = _bswap32_l(e, v)
    hi = _bswap32_l(e, b.shr(v, 32))
    return b.or_(b.shl(lo, 32), hi)


def _pack_int64_field(
        e: Emitter,
        buf: MirValue,
        dst: MirValue,
        kind: str,
        arg_op: ta.Any,
        *,
        checked: bool,
        big_endian: bool,
        nfields: int,
        state: FrameState,
) -> None:
    b = e.b
    if arg_op.rep is Rep.INT:
        val = e.val(arg_op)
        if kind == 'u64' and checked:
            e.must(b.cmp('csgel', val, 0, ty=Ty.W), state)
    else:
        val_slot = b.add(buf, 64)
        if e.inline_fast and nfields == 1:
            inline_fn = _ll_unbox_i64_exact_inline if kind == 'i64' else _ll_unbox_u64_exact_inline
            ok = check.not_none(emit_ll(
                e,
                inline_fn,
                [(e.obj(arg_op), LL_MTYPES['ptr']), (val_slot, LL_MTYPES['ptr'])],
                exact=exact(obj=int) if arg_op.type is int else None,
            ))
        else:
            hname = 'll_unbox_i64_exact' if kind == 'i64' else 'll_unbox_u64_exact'
            ok = check.not_none(b.call(
                e.helper(hname),
                [(Ty.L, e.obj(arg_op)), (Ty.L, val_slot)],
                ty=Ty.W,
            ))
        e.must(ok, state)
        val = b.load(val_slot, ty=Ty.L)

    if big_endian:
        val = _bswap64(e, val)
    b.store(val, dst, ty=Ty.L)


def _pack_f32_field(
        e: Emitter,
        dst: MirValue,
        arg_op: ta.Any,
        *,
        big_endian: bool,
        state: FrameState,
) -> None:
    b = e.b
    fval = e.val(arg_op)
    sval = b.truncd(fval)
    wbits = b.bits32(sval)
    abs_s = b.and_(wbits, 0x7FFF_FFFF, ty=Ty.W)
    is_s_inf = b.cmp('ceqw', abs_s, 0x7F80_0000, ty=Ty.W)
    chk_orig, do_store = e.cont(cold=True), e.cont()
    b.jnz(is_s_inf, chk_orig, do_store)
    b.block(chk_orig, cold=True)
    abs_d = b.and_(b.bits(fval), 0x7FFF_FFFF_FFFF_FFFF, ty=Ty.L)
    e.must(b.cmp('csgel', abs_d, 0x7FF0_0000_0000_0000, ty=Ty.W), state)
    b.jmp(do_store)
    b.block(do_store)
    if big_endian:
        b.store(_bswap32_w(e, wbits), dst, ty=Ty.W)
    else:
        b.store(sval, dst, ty=Ty.S)


def _pack_fields_to_scratch(
        e: Emitter,
        op: StructPack | StructPackInto,
        field_args: list[ta.Any],
        state: FrameState,
) -> MirValue:
    """Validate and pack all fields of `op.plan` into `e.scratch[0..size-1]`, zeroing any pad offsets."""

    b = e.b
    buf = e.scratch
    plan = op.plan
    checked_mask = op.checked_mask
    nfields = len(plan.fields)

    for fi, (f, arg_op) in enumerate(zip(plan.fields, field_args)):
        dst = b.add(buf, f.offset) if f.offset else buf
        kind = f.kind
        checked = bool((checked_mask >> fi) & 1)

        if kind == 'bool':
            b.store(e.val(arg_op), dst, ty=Ty.W, op='storeb')
        elif kind in _STRUCT_PACK_INT_RANGE:
            val = e.val(arg_op)
            bias, limit, sop = _STRUCT_PACK_INT_RANGE[kind]
            if checked:
                shifted = b.add(val, bias) if bias else val
                e.must(b.cmp('cultl', shifted, limit, ty=Ty.W), state)
            if f.big_endian:
                val = _bswap16(e, val) if sop == 'storeh' else _bswap32_l(e, val)
            b.store(val, dst, ty=Ty.W, op=sop)
        elif kind in ('i64', 'u64'):
            _pack_int64_field(
                e,
                buf,
                dst,
                kind,
                arg_op,
                checked=checked,
                big_endian=f.big_endian,
                nfields=nfields,
                state=state,
            )
        elif kind == 'f64':
            fval = e.val(arg_op)
            if f.big_endian:
                b.store(_bswap64(e, b.bits(fval)), dst, ty=Ty.L)
            else:
                b.store(fval, dst, ty=Ty.D)
        else:
            check.state(kind == 'f32')
            _pack_f32_field(e, dst, arg_op, big_endian=f.big_endian, state=state)

    for poff in plan.pad_offsets:
        pdst = b.add(buf, poff) if poff else buf
        b.store(MirConst(0), pdst, ty=Ty.W, op='storeb')

    return buf


def _decode_struct_scalar(
        e: Emitter,
        addr: MirValue,
        kind: str,
        big_endian: bool,
        state: FrameState | None,
) -> MirValue:
    """Decode one scalar struct field from `addr` into an unboxed `Rep.INT` / `Rep.FLOAT` / `Rep.BOOL` MIR value."""

    b = e.b
    if kind == 'bool':
        return b.cmp('cnew', b.load(addr, ty=Ty.W, op='loadub'), 0, ty=Ty.W)

    if not big_endian:
        if kind == 'f32':
            return b.exts(b.load(addr, ty=Ty.S))
        ty, lop = _STRUCT_UNPACK_LE[kind]
        val = b.load(addr, ty=ty, op=lop)
        if kind == 'i64':
            e.must(b.cmp('ceql', b.sar(b.shl(val, 4, ty=Ty.L), 4, ty=Ty.L), val, ty=Ty.W), check.not_none(state))
        elif kind == 'u64':
            e.must(b.cmp('cultl', val, _STRUCT_S59_LIMIT, ty=Ty.W), check.not_none(state))
        return val

    if kind == 'f32':
        return b.exts(b.from_bits32(_bswap32_w(e, b.load(addr, ty=Ty.W))))
    if kind == 'f64':
        return b.from_bits(_bswap64(e, b.load(addr, ty=Ty.L)))
    if kind in ('i16', 'u16'):
        sw = _bswap16(e, b.load(addr, ty=Ty.L, op='loaduh'))
        return b.sar(b.shl(sw, 48), 48) if kind == 'i16' else sw
    if kind in ('i32', 'u32'):
        sw = _bswap32_l(e, b.load(addr, ty=Ty.L, op='loaduw'))
        return b.sar(b.shl(sw, 32), 32) if kind == 'i32' else sw
    sw64 = _bswap64(e, b.load(addr, ty=Ty.L))
    if kind == 'i64':
        e.must(b.cmp('ceql', b.sar(b.shl(sw64, 4, ty=Ty.L), 4, ty=Ty.L), sw64, ty=Ty.W), check.not_none(state))
    else:
        check.state(kind == 'u64')
        e.must(b.cmp('cultl', sw64, _STRUCT_S59_LIMIT, ty=Ty.W), check.not_none(state))
    return sw64


@lowers(StructPack)
def _struct_pack(e: Emitter, op: StructPack) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    buf = _pack_fields_to_scratch(e, op, list(op.args), state)
    res = check.not_none(b.call(
        e.helper('PyBytes_FromStringAndSize'),
        [(Ty.L, buf), (Ty.L, MirConst(op.plan.size))],
        ty=Ty.L,
    ))
    ok = e.cont()
    b.jnz_nonnull(res, ok, e.oom())
    b.block(ok)
    return b.sr_steal(res)


def _emit_copy_fixed(e: Emitter, dst: MirValue, src: MirValue, size: int) -> None:
    """Emit an unrolled fixed-size byte copy from `src` to `dst` (`size` bytes)."""

    b = e.b
    i = 0
    while i + 8 <= size:
        s = src if i == 0 else b.add(src, i)
        d = dst if i == 0 else b.add(dst, i)
        b.store(b.load(s, ty=Ty.L), d, ty=Ty.L)
        i += 8

    if i + 4 <= size:
        s = src if i == 0 else b.add(src, i)
        d = dst if i == 0 else b.add(dst, i)
        b.store(b.load(s, ty=Ty.W), d, ty=Ty.W)
        i += 4

    if i + 2 <= size:
        s = src if i == 0 else b.add(src, i)
        d = dst if i == 0 else b.add(dst, i)
        b.store(b.load(s, ty=Ty.W, op='loaduh'), d, ty=Ty.W, op='storeh')
        i += 2

    if i < size:
        s = src if i == 0 else b.add(src, i)
        d = dst if i == 0 else b.add(dst, i)
        b.store(b.load(s, ty=Ty.W, op='loadub'), d, ty=Ty.W, op='storeb')


def _emit_struct_ba_eff_offset(
        e: Emitter,
        off: MirValue,
        blen: MirValue,
        size: int,
        non_neg: bool,
        state: FrameState,
) -> MirValue:
    """Bounds-check `off` against hoisted bytearray length `blen` for `size` bytes, leaving on OOB."""

    b = e.b
    lim = b.sub(blen, size)
    e.must(b.cmp('csgel', lim, 0, ty=Ty.W), state)

    if non_neg:
        eff = off
    else:
        entry_blk = check.not_none(b.cur_block).label
        neg_blk, chk_blk = e.cont(cold=True), e.cont()
        b.jnz(b.cmp('csltl', off, 0, ty=Ty.W), neg_blk, chk_blk)
        b.block(neg_blk, cold=True)
        adj = b.add(off, blen)
        b.jmp(chk_blk)
        b.block(chk_blk)
        eff = b.tmp()
        b.emit(MirPhi(eff, Ty.L, ((entry_blk, off), (neg_blk, adj))))

    e.must(b.cmp('culel', eff, lim, ty=Ty.W), state)
    return eff


@lowers(StructPackInto)
def _struct_pack_into(e: Emitter, op: StructPackInto) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    ba = e.obj(op.args[0])
    off = e.val(op.args[1])
    nfields = len(op.plan.fields)
    buf = _pack_fields_to_scratch(e, op, list(op.args[2:2 + nfields]), state)
    size = op.plan.size

    if len(op.args) == 4 + nfields:
        ba_buf = e.val(op.args[-2])
        blen = e.val(op.args[-1])
        fast_lbl, slow_lbl, done_lbl = e.cont(), e.cont(cold=True), e.cont()
        b.jnz_nonnull(ba_buf, fast_lbl, slow_lbl)

        b.block(fast_lbl)
        eff = _emit_struct_ba_eff_offset(e, off, blen, size, op.non_neg, state)
        dst = ba_buf if (isinstance(eff, MirConst) and eff.value == 0) else b.add(ba_buf, eff)
        _emit_copy_fixed(e, dst, buf, size)
        b.jmp(done_lbl)

        b.block(slow_lbl, cold=True)
        emit_array_slow_guard(e, state)
        ok = check.not_none(b.call(
            e.helper('ll_bytearray_write_buf'),
            [(Ty.L, ba), (Ty.L, off), (Ty.L, buf), (Ty.L, MirConst(size))],
            ty=Ty.W,
        ))
        e.must(ok, state)
        b.jmp(done_lbl)

        b.block(done_lbl)
        return None

    if not e.inline_fast:
        ok = check.not_none(b.call(
            e.helper('ll_bytearray_write_buf'),
            [(Ty.L, ba), (Ty.L, off), (Ty.L, buf), (Ty.L, MirConst(size))],
            ty=Ty.W,
        ))
        e.must(ok, state)
        return None

    rc = check.not_none(emit_ll(
        e,
        _ll_bytearray_write_buf_inline,
        [
            (ba, LL_MTYPES['ptr']),
            (off, LL_MTYPES['i64']),
            (buf, LL_MTYPES['ptr']),
            (e.tid, LL_MTYPES['u64']),
        ],
        syms={'PyMutex_Unlock': e.address('PyMutex_Unlock')},
        spec={'size': size, 'non_neg': op.non_neg},
    ))
    done, slow_or_oob, contended = e.cont(), e.cont(cold=True), e.cont(cold=True)
    b.jnz(b.cmp('csgtw', rc, 0, ty=Ty.W), done, slow_or_oob)
    b.block(slow_or_oob, cold=True)
    b.jnz(b.cmp('ceqw', rc, -2, ty=Ty.W), contended, e.leave(state))
    b.block(contended, cold=True)
    ok = check.not_none(b.call(
        e.helper('ll_bytearray_write_buf'),
        [(Ty.L, ba), (Ty.L, off), (Ty.L, buf), (Ty.L, MirConst(size))],
        ty=Ty.W,
    ))
    e.must(ok, state)
    b.jmp(done)
    b.block(done)
    return None


@lowers(StructCheckOffset)
def _struct_check_offset(e: Emitter, op: StructCheckOffset) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    sz = b.load(b.add(e.obj(op.args[0]), OBJ.var_size_offset), ty=Ty.L)
    if op.exact:
        e.must(b.cmp('ceql', sz, op.size, ty=Ty.W), state)
        return MirConst(0)

    lim = b.sub(sz, op.size)
    e.must(b.cmp('csgel', lim, 0, ty=Ty.W), state)
    off = e.val(op.args[1])
    if op.non_neg:
        eff = off
    else:
        entry_blk = check.not_none(b.cur_block).label
        neg_blk, check_blk = e.cont(cold=True), e.cont()
        b.jnz(b.cmp('csltl', off, 0, ty=Ty.W), neg_blk, check_blk)
        b.block(neg_blk, cold=True)
        adj = b.add(off, sz)
        b.jmp(check_blk)
        b.block(check_blk)
        eff = b.tmp()
        b.emit(MirPhi(eff, Ty.L, ((entry_blk, off), (neg_blk, adj))))
    e.must(b.cmp('culel', eff, lim, ty=Ty.W), state)
    return eff


@lowers(StructUnpackBytes)
def _struct_unpack_bytes(e: Emitter, op: StructUnpackBytes) -> MirValue | None:
    b = e.b
    base = b.add(e.obj(op.args[0]), _STRUCT_BYTES_SVAL_OFF + op.offset)
    eff = op.args[1]
    if isinstance(eff, StructCheckOffset) and eff.exact:
        addr = base
    else:
        ev = e.val(eff)
        addr = base if (isinstance(ev, MirConst) and ev.value == 0) else b.add(base, ev)
    return _decode_struct_scalar(e, addr, op.kind, op.big_endian, op.state)


def _call_bytearray_read_scalar(
        e: Emitter,
        op: StructUnpackByteArray,
        ba: MirValue,
        off: MirValue,
        out_slot: MirValue,
        width: int,
        state: FrameState,
) -> None:
    ok = check.not_none(e.b.call(
        e.helper('ll_bytearray_read_scalar'),
        [
            (Ty.L, ba),
            (Ty.L, off),
            (Ty.L, out_slot),
            (Ty.L, MirConst(op.total_size)),
            (Ty.L, MirConst(op.offset)),
            (Ty.L, MirConst(width)),
            (Ty.W, MirConst(1 if op.exact else 0)),
        ],
        ty=Ty.W,
    ))
    e.must(ok, state)


@lowers(StructUnpackByteArray)
def _struct_unpack_bytearray(e: Emitter, op: StructUnpackByteArray) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    ba = e.obj(op.args[0])
    off = e.val(op.args[1])
    out_slot = e.scratch
    width = MEMBER_BYTE_SIZES[op.kind]

    if len(op.args) == 4:
        ba_buf = e.val(op.args[2])
        blen = e.val(op.args[3])
        fast_lbl, slow_lbl, done_lbl = e.cont(), e.cont(cold=True), e.cont()
        b.jnz_nonnull(ba_buf, fast_lbl, slow_lbl)

        b.block(fast_lbl)
        base = b.add(ba_buf, op.offset) if op.offset else ba_buf
        if op.exact:
            e.must(b.cmp('ceql', blen, op.total_size, ty=Ty.W), state)
            addr = base
        else:
            eff = _emit_struct_ba_eff_offset(e, off, blen, op.total_size, op.non_neg, state)
            addr = base if (isinstance(eff, MirConst) and eff.value == 0) else b.add(base, eff)
        fast_val = _decode_struct_scalar(e, addr, op.kind, op.big_endian, state)
        fast_end = check.not_none(b.cur_block).label
        b.jmp(done_lbl)

        b.block(slow_lbl, cold=True)
        emit_array_slow_guard(e, state)
        _call_bytearray_read_scalar(e, op, ba, off, out_slot, width, state)
        slow_val = _decode_struct_scalar(e, out_slot, op.kind, op.big_endian, state)
        slow_end = check.not_none(b.cur_block).label
        b.jmp(done_lbl)

        b.block(done_lbl)
        res_ty = Ty.D if op.kind in ('f32', 'f64') else Ty.W if op.kind == 'bool' else Ty.L
        out = b.tmp()
        b.emit(MirPhi(out, res_ty, ((fast_end, fast_val), (slow_end, slow_val))))
        return out

    if not e.inline_fast:
        _call_bytearray_read_scalar(e, op, ba, off, out_slot, width, state)
    else:
        rc = check.not_none(emit_ll(
            e,
            _ll_bytearray_read_scalar_inline,
            [
                (ba, LL_MTYPES['ptr']),
                (off, LL_MTYPES['i64']),
                (out_slot, LL_MTYPES['ptr']),
                (e.tid, LL_MTYPES['u64']),
            ],
            syms={'PyMutex_Unlock': e.address('PyMutex_Unlock')},
            spec={
                'total_size': op.total_size,
                'field_off': op.offset,
                'width': width,
                'exact': op.exact,
                'non_neg': op.non_neg,
            },
        ))
        done, slow_or_oob, contended = e.cont(), e.cont(cold=True), e.cont(cold=True)
        b.jnz(b.cmp('csgtw', rc, 0, ty=Ty.W), done, slow_or_oob)
        b.block(slow_or_oob, cold=True)
        b.jnz(b.cmp('ceqw', rc, -2, ty=Ty.W), contended, e.leave(state))
        b.block(contended, cold=True)
        _call_bytearray_read_scalar(e, op, ba, off, out_slot, width, state)
        b.jmp(done)
        b.block(done)
    return _decode_struct_scalar(e, out_slot, op.kind, op.big_endian, state)
