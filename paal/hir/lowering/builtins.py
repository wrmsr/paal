"""
Instructions on objects of the builtin types: strs compared, a dict known to be empty, a truth read off the object,
an item of a sequence by a machine int, a cell that holds what it held.
"""
import array
import collections
import ctypes as ct
import typing as ta

from ... import _rt
from ...cpy.layout import array_layout
from ...cpy.layout import bytearray_layout
from ...cpy.layout import object_layout
from ...llpy import emit_inline
from ...llpy.lib.builtins import ord_fast_inline as _ll_ord_fast_inline
from ...llpy.lib.ints import i64_bit_count as _ll_i64_bit_count
from ...llpy.lib.ints import i64_bit_length as _ll_i64_bit_length
from ...llpy.lib.mappings import dict_lookup_tuple2_inline as _ll_dict_lookup_tuple2_inline
from ...llpy.lib.mappings import dict_probe0_contains_gen_inline as _ll_dict_probe0_contains_gen_inline
from ...llpy.lib.mappings import dict_probe0_contains_str_inline as _ll_dict_probe0_contains_str_inline
from ...llpy.lib.mappings import dict_probe0_gen_inline as _ll_dict_probe0_gen_inline
from ...llpy.lib.mappings import dict_probe0_i64_contains_inline as _ll_dict_probe0_i64_contains_inline
from ...llpy.lib.mappings import dict_probe0_i64_inline as _ll_dict_probe0_i64_inline
from ...llpy.lib.mappings import dict_probe0_str_inline as _ll_dict_probe0_str_inline
from ...llpy.lib.mappings import int_hash_inline as _ll_int_hash_inline
from ...llpy.lib.mappings import ptr_hash_inline as _ll_ptr_hash_inline
from ...llpy.lib.mappings import set_probe0_i64_inline as _ll_set_probe0_i64_inline
from ...llpy.lib.mappings import set_probe0_int_inline as _ll_set_probe0_int_inline
from ...llpy.lib.mappings import set_probe0_str_inline as _ll_set_probe0_str_inline
from ...llpy.lib.mappings import str_hash_inline as _ll_str_hash_inline
from ...llpy.lib.seqs import bytearray_item_inline as _ll_bytearray_item_inline
from ...llpy.lib.seqs import bytearray_store_inline as _ll_bytearray_store_inline
from ...llpy.lib.seqs import bytes_item_inline as _ll_bytes_item_inline
from ...llpy.lib.seqs import bytes_slice_to_int_inline as _ll_bytes_slice_to_int_inline
from ...llpy.lib.seqs import bytes_to_int_inline as _ll_bytes_to_int_inline
from ...llpy.lib.seqs import list_item_fast_inline as _ll_list_item_fast_inline
from ...llpy.lib.seqs import list_store_local_inline as _ll_list_store_local_inline
from ...llpy.lib.seqs import str_item_fast_inline as _ll_str_item_fast_inline
from ...llpy.lib.seqs import str_ord_item_inline as _ll_str_ord_item_inline
from ...llpy.lib.seqs import tuple_item_inline as _ll_tuple_item_inline
from ...llpy.lib.structs import bytearray_read_scalar_inline as _ll_bytearray_read_scalar_inline
from ...llpy.lib.structs import bytearray_write_buf_inline as _ll_bytearray_write_buf_inline
from ...llpy.lib.structs import unbox_i64_exact_inline as _ll_unbox_i64_exact_inline
from ...llpy.lib.structs import unbox_u64_exact_inline as _ll_unbox_u64_exact_inline
from ...llpy.types import MTYPES as _LL_MTYPES
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import MEMBER_BYTE_SIZES
from ..ir.ops import AbcToken
from ..ir.ops import AllocInstance
from ..ir.ops import ArrayAppendInt
from ..ir.ops import ArrayBuf
from ..ir.ops import ArrayCacheLoad
from ..ir.ops import ArrayCacheSuspend
from ..ir.ops import ArrayDoubleItem
from ..ir.ops import ArrayIntItem
from ..ir.ops import ArrayLen
from ..ir.ops import ArrayPopInt
from ..ir.ops import ArrayUnlock
from ..ir.ops import BisectInt
from ..ir.ops import BoolBitop
from ..ir.ops import BoolToInt
from ..ir.ops import BoxBool
from ..ir.ops import BuildDict
from ..ir.ops import BuildEmptyDict
from ..ir.ops import BuildEmptySet
from ..ir.ops import BuildList
from ..ir.ops import BuildTuple
from ..ir.ops import ByteArrayExtend
from ..ir.ops import ByteArrayItem
from ..ir.ops import ByteArraySlice
from ..ir.ops import BytesConcat
from ..ir.ops import BytesEqual
from ..ir.ops import BytesItem
from ..ir.ops import BytesSlice
from ..ir.ops import BytesSliceToInt
from ..ir.ops import BytesToInt
from ..ir.ops import Chr
from ..ir.ops import Const
from ..ir.ops import Contains
from ..ir.ops import ContainsDictInt
from ..ir.ops import ContainsListInt
from ..ir.ops import ContainsSetInt
from ..ir.ops import CopyFreeVars
from ..ir.ops import DictGet
from ..ir.ops import DictItem
from ..ir.ops import DictLookupTuple2
from ..ir.ops import DictPop
from ..ir.ops import Dup
from ..ir.ops import FloatAbs
from ..ir.ops import FloatNeg
from ..ir.ops import GuardCell
from ..ir.ops import GuardCFunction
from ..ir.ops import GuardEmptyDict
from ..ir.ops import GuardFieldIs
from ..ir.ops import GuardListOrTuple
from ..ir.ops import GuardNonNull
from ..ir.ops import GuardTupleLen
from ..ir.ops import IntAbs
from ..ir.ops import IntArithObj
from ..ir.ops import IntBitCount
from ..ir.ops import IntBitLength
from ..ir.ops import IntBitop
from ..ir.ops import IntCompareObj
from ..ir.ops import IntToStr
from ..ir.ops import IntUnary
from ..ir.ops import Item
from ..ir.ops import Length
from ..ir.ops import ListAppend
from ..ir.ops import ListExtend
from ..ir.ops import ListRepeat
from ..ir.ops import ListReversePrefix
from ..ir.ops import ListSlice
from ..ir.ops import ListSliceStep
from ..ir.ops import ListToTuple
from ..ir.ops import LoadLocal
from ..ir.ops import MakeGen1
from ..ir.ops import Null
from ..ir.ops import Ord
from ..ir.ops import PolyEq
from ..ir.ops import SetAdd
from ..ir.ops import SetAndLen
from ..ir.ops import SetBinop
from ..ir.ops import SetDiscard
from ..ir.ops import SetFuncAttr
from ..ir.ops import SetIorSub
from ..ir.ops import SetIsDisjoint
from ..ir.ops import StoreArrayDouble
from ..ir.ops import StoreArrayInt
from ..ir.ops import StoreByteArrayItem
from ..ir.ops import StoreDictItem
from ..ir.ops import StoreListInt
from ..ir.ops import StoreListSlice
from ..ir.ops import StrConcat
from ..ir.ops import StrEqual
from ..ir.ops import StrOrdItem
from ..ir.ops import StrRepeat
from ..ir.ops import StrSlice
from ..ir.ops import StructCheckOffset
from ..ir.ops import StructPack
from ..ir.ops import StructPackInto
from ..ir.ops import StructUnpackByteArray
from ..ir.ops import StructUnpackBytes
from ..ir.ops import Truth
from ..ir.ops import Tuple2Eq
from ..ir.ops import TupleCompare
from ..ir.ops import TupleConcat
from ..ir.ops import TupleEqual
from ..ir.ops import TupleItem
from ..ir.ops import TupleSlice
from ..ir.ops import TupleSplice
from ..ir.ops import UnboxIntIndex
from ..ir.ops import UnpackItem
from ..ir.ops import UnpackList
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Phi
from .rules import Emitter
from .rules import lowers


##


_OBJ = object_layout()
_BA = bytearray_layout()
_LONG = _rt.get_long_layout()
_FLOAT = _rt.get_float_layout()
_LL = _rt.get_ll_layout()
_SCALAR_PURE_KEYS: frozenset[type] = frozenset({
    str,
    int,
    bytes,
    type,
    bool,
    type(None),
})


def _exact(**types: type | None) -> dict[str, type] | None:
    """
    `emit_inline`'s `exact`: the helper's parameters whose objects are exactly of a type the graph has established -
    by the instruction's own contract (`DictItem`: a dict, or a frozendict where `frozen`) or by what a pass wrote on
    it (`Ord.kind`). The helper is then compiled knowing it: its own look at `ob_type`, and whatever only another
    type would need, is not emitted (docs/104).
    """

    return {name: cls for name, cls in types.items() if cls is not None} or None


def _deque_len_call(e: Emitter, obj: MirValue) -> MirValue:
    b = e.b
    seq_methods = b.load(MirConst(id(collections.deque) + _LL['type_as_sequence_offset']), ty=Ty.L)
    sq_len = b.load(b.add(seq_methods, _LL['sq_length_offset']), ty=Ty.L)
    return check.not_none(b.call(sq_len, [(Ty.L, obj)], ty=Ty.L))


def _i64(u: int) -> int:
    return u - (1 << 64) if u >= (1 << 63) else u


def _is_compact_ascii(e: Emitter, obj: MirValue) -> MirValue:
    b = e.b
    state = b.load_u32(b.add(obj, _OBJ.unicode_state_offset))
    return b.cmp(
        'ceql',
        b.and_(state, _OBJ.unicode_compact_ascii_mask),
        _OBJ.unicode_compact_ascii_value,
        ty=Ty.W,
    )


@lowers(StrSlice)
def _str_slice(e: Emitter, op: StrSlice) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('paal_str_slice'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.val(op.args[1])), (Ty.L, e.val(op.args[2]))],
        ty=Ty.L,
    ))
    ok = e.cont()
    b.jnz_nonnull(res, ok, e.oom())
    b.block(ok)
    return b.sr_steal(res)


@lowers(StrConcat)
def _str_concat(e: Emitter, op: StrConcat) -> MirValue | None:
    b = e.b
    n = len(op.args)
    if n == 2:
        res = check.not_none(b.call(
            e.helper('paal_str_concat2'),
            [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
            ty=Ty.L,
        ))

    elif n == 3:
        res = check.not_none(b.call(
            e.helper('paal_str_concat3'),
            [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.obj(op.args[2]))],
            ty=Ty.L,
        ))

    else:
        scratch = e.scratch
        for k, a in enumerate(op.args):
            b.store(e.obj(a), b.add(scratch, 8 * k), ty=Ty.L)
        res = check.not_none(b.call(
            e.helper('paal_str_join_arr'),
            [(Ty.L, scratch), (Ty.L, MirConst(n))],
            ty=Ty.L,
        ))

    ok = e.cont()
    b.jnz_nonnull(res, ok, e.oom())
    b.block(ok)
    return b.sr_steal(res)


@lowers(IntToStr)
def _int_to_str(e: Emitter, op: IntToStr) -> MirValue | None:
    b = e.b
    a = op.args[0]
    if a.rep is Rep.INT:
        res = check.not_none(b.call(e.helper('paal_i64_to_str'), [(Ty.L, e.val(a))], ty=Ty.L))
    else:
        res = check.not_none(b.call(e.helper('paal_int_to_str'), [(Ty.L, e.obj(a))], ty=Ty.L))

    ok = e.cont()
    b.jnz_nonnull(res, ok, e.oom())
    b.block(ok)
    return b.sr_steal(res)


@lowers(BytesConcat)
def _bytes_concat(e: Emitter, op: BytesConcat) -> MirValue | None:
    b = e.b
    n = len(op.args)
    if n == 2:
        res = check.not_none(b.call(
            e.helper('paal_bytes_concat'),
            [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
            ty=Ty.L,
        ))

    elif n == 3:
        res = check.not_none(b.call(
            e.helper('paal_bytes_concat3'),
            [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.obj(op.args[2]))],
            ty=Ty.L,
        ))

    else:
        scratch = e.scratch
        for k, a in enumerate(op.args):
            b.store(e.obj(a), b.add(scratch, 8 * k), ty=Ty.L)
        res = check.not_none(b.call(
            e.helper('paal_bytes_join_arr'),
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
        e.helper('paal_bytes_slice'),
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
        e.helper('paal_bytearray_iadd_bytes'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
        ty=Ty.W,
    ))
    e.must(ok, check.not_none(op.state))
    return None


@lowers(BytesToInt)
def _bytes_to_int(e: Emitter, op: BytesToInt) -> MirValue | None:
    b = e.b
    val = check.not_none(emit_inline(
        _ll_bytes_to_int_inline,
        b,
        {},
        [(e.obj(op.args[0]), _LL_MTYPES['ptr'])],
        spec={'big_endian': op.big_endian},
        arch=e.arch,
        label_prefix=e.cont(),
    ))
    e.must(b.cmp('csgel', val, 0, ty=Ty.W), check.not_none(op.state))
    return val


@lowers(BytesSliceToInt)
def _bytes_slice_to_int(e: Emitter, op: BytesSliceToInt) -> MirValue | None:
    b = e.b
    val = check.not_none(emit_inline(
        _ll_bytes_slice_to_int_inline,
        b,
        {},
        [
            (e.obj(op.args[0]), _LL_MTYPES['ptr']),
            (e.val(op.args[1]), _LL_MTYPES['i64']),
            (e.val(op.args[2]), _LL_MTYPES['i64']),
        ],
        spec={'none_mask': op.none_mask, 'big_endian': op.big_endian},
        arch=e.arch,
        label_prefix=e.cont(),
    ))
    e.must(b.cmp('csgel', val, 0, ty=Ty.W), check.not_none(op.state))
    return val


_STRUCT_BYTES_SVAL_OFF: int = _LL['bytes_sval_offset']
_STRUCT_S59_LIMIT: int = 1 << 59
_STRUCT_PACK_INT_RANGE: dict[str, tuple[int, int, str | None]] = {
    'i8': (1 << 7, 1 << 8, 'storeb'),
    'u8': (0, 1 << 8, 'storeb'),
    'i16': (1 << 15, 1 << 16, 'storeh'),
    'u16': (0, 1 << 16, 'storeh'),
    'i32': (1 << 31, 1 << 32, None),
    'u32': (0, 1 << 32, None),
}
_STRUCT_UNPACK_LE: dict[str, tuple[Ty, str | None]] = {
    'i8': (Ty.L, 'loadsb'),
    'u8': (Ty.L, 'loadub'),
    'i16': (Ty.L, 'loadsh'),
    'u16': (Ty.L, 'loaduh'),
    'i32': (Ty.L, 'loadsw'),
    'u32': (Ty.L, 'loaduw'),
    'i64': (Ty.L, None),
    'u64': (Ty.L, None),
    'f64': (Ty.D, None),
}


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
            if arg_op.rep is Rep.INT:
                val = e.val(arg_op)
                if kind == 'u64' and checked:
                    e.must(b.cmp('csgel', val, 0, ty=Ty.W), state)
            else:
                val_slot = b.add(buf, 64)
                if e.inline_fast and nfields == 1:
                    inline_fn = _ll_unbox_i64_exact_inline if kind == 'i64' else _ll_unbox_u64_exact_inline
                    ok = check.not_none(emit_inline(
                        inline_fn,
                        b,
                        {},
                        [(e.obj(arg_op), _LL_MTYPES['ptr']), (val_slot, _LL_MTYPES['ptr'])],
                        arch=e.arch,
                        label_prefix=e.cont(),
                        exact=_exact(obj=int) if arg_op.type is int else None,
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
            if f.big_endian:
                val = _bswap64(e, val)
            b.store(val, dst, ty=Ty.L)

        elif kind == 'f64':
            fval = e.val(arg_op)
            if f.big_endian:
                b.store(_bswap64(e, b.bits(fval)), dst, ty=Ty.L)
            else:
                b.store(fval, dst, ty=Ty.D)

        else:
            check.state(kind == 'f32')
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
            if f.big_endian:
                b.store(_bswap32_w(e, wbits), dst, ty=Ty.W)
            else:
                b.store(sval, dst, ty=Ty.S)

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
        _emit_array_slow_guard(e, state)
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

    rc = check.not_none(emit_inline(
        _ll_bytearray_write_buf_inline,
        b,
        {'PyMutex_Unlock': e.address('PyMutex_Unlock')},
        [
            (ba, _LL_MTYPES['ptr']),
            (off, _LL_MTYPES['i64']),
            (buf, _LL_MTYPES['ptr']),
            (e.tid, _LL_MTYPES['u64']),
        ],
        spec={'size': size, 'non_neg': op.non_neg},
        arch=e.arch,
        label_prefix=e.cont(),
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
    sz = b.load(b.add(e.obj(op.args[0]), _OBJ.var_size_offset), ty=Ty.L)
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
        _emit_array_slow_guard(e, state)
        ok = check.not_none(b.call(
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
        slow_val = _decode_struct_scalar(e, out_slot, op.kind, op.big_endian, state)
        slow_end = check.not_none(b.cur_block).label
        b.jmp(done_lbl)

        b.block(done_lbl)
        res_ty = Ty.D if op.kind in ('f32', 'f64') else Ty.W if op.kind == 'bool' else Ty.L
        out = b.tmp()
        b.emit(MirPhi(out, res_ty, ((fast_end, fast_val), (slow_end, slow_val))))
        return out

    if not e.inline_fast:
        ok = check.not_none(b.call(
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
    else:
        rc = check.not_none(emit_inline(
            _ll_bytearray_read_scalar_inline,
            b,
            {'PyMutex_Unlock': e.address('PyMutex_Unlock')},
            [
                (ba, _LL_MTYPES['ptr']),
                (off, _LL_MTYPES['i64']),
                (out_slot, _LL_MTYPES['ptr']),
                (e.tid, _LL_MTYPES['u64']),
            ],
            spec={
                'total_size': op.total_size,
                'field_off': op.offset,
                'width': width,
                'exact': op.exact,
                'non_neg': op.non_neg,
            },
            arch=e.arch,
            label_prefix=e.cont(),
        ))
        done, slow_or_oob, contended = e.cont(), e.cont(cold=True), e.cont(cold=True)
        b.jnz(b.cmp('csgtw', rc, 0, ty=Ty.W), done, slow_or_oob)
        b.block(slow_or_oob, cold=True)
        b.jnz(b.cmp('ceqw', rc, -2, ty=Ty.W), contended, e.leave(state))
        b.block(contended, cold=True)
        ok = check.not_none(b.call(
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
        b.jmp(done)
        b.block(done)
    return _decode_struct_scalar(e, out_slot, op.kind, op.big_endian, state)


@lowers(StrOrdItem)
def _str_ord_item(e: Emitter, op: StrOrdItem) -> MirValue | None:
    b = e.b
    ch = check.not_none(emit_inline(
        _ll_str_ord_item_inline,
        b,
        {},
        [(e.obj(op.args[0]), _LL_MTYPES['ptr']), (e.val(op.args[1]), _LL_MTYPES['i64'])],
        arch=e.arch,
        label_prefix=e.cont(),
    ))
    e.must(b.cmp('csgel', ch, 0, ty=Ty.W), check.not_none(op.state))
    return ch


@lowers(BytesEqual)
def _bytes_equal(e: Emitter, op: BytesEqual) -> MirValue | None:
    b = e.b
    eq = check.not_none(b.call(
        e.helper('paal_bytes_eq'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
        ty=Ty.W,
    ))
    return b.cmp('ceqw' if op.negate else 'cnew', eq, 0, ty=Ty.W)


@lowers(TupleEqual)
def _tuple_equal(e: Emitter, op: TupleEqual) -> MirValue | None:
    b = e.b
    eq = check.not_none(b.call(
        e.helper('paal_tuple_eq'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
        ty=Ty.W,
    ))
    e.must(b.cmp('csgew', eq, 0, ty=Ty.W), check.not_none(op.state))
    return b.cmp('ceqw' if op.negate else 'cnew', eq, 0, ty=Ty.W)


@lowers(Tuple2Eq)
def _tuple2_eq(e: Emitter, op: Tuple2Eq) -> MirValue | None:
    b = e.b
    eq = check.not_none(b.call(
        e.helper('paal_tuple2_eq'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.obj(op.args[2]))],
        ty=Ty.W,
    ))
    e.must(b.cmp('csgew', eq, 0, ty=Ty.W), check.not_none(op.state))
    return b.cmp('ceqw' if op.negate else 'cnew', eq, 0, ty=Ty.W)


@lowers(PolyEq)
def _poly_eq(e: Emitter, op: PolyEq) -> MirValue | None:
    b = e.b
    if op.mode == 'empty_list':
        res = check.not_none(b.call(
            e.helper('ll_poly_eq_empty_list'),
            [(Ty.L, e.obj(op.args[0]))],
            ty=Ty.W,
        ))
    elif op.mode == 'empty_dict':
        res = check.not_none(b.call(
            e.helper('ll_poly_eq_empty_dict'),
            [(Ty.L, e.obj(op.args[0]))],
            ty=Ty.W,
        ))
    elif op.mode == 'none':
        res = check.not_none(b.call(
            e.helper('ll_poly_eq_none'),
            [(Ty.L, e.obj(op.args[0]))],
            ty=Ty.W,
        ))
    elif op.mode == 'str':
        res = check.not_none(b.call(
            e.helper('ll_poly_eq_str'),
            [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
            ty=Ty.W,
        ))
    else:
        res = check.not_none(b.call(
            e.helper('ll_poly_eq_obj'),
            [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
            ty=Ty.W,
        ))
    e.must(b.cmp('csgew', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.cmp('ceqw' if op.negate else 'cnew', res, 0, ty=Ty.W)


_TUPLE_ORDER_CODES: dict[str, int] = {'lt': 0, 'le': 1, 'gt': 2, 'ge': 3}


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
            [(Ty.W, code), (Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])),
             (Ty.L, e.obj(op.args[2])), (Ty.W, MirConst(0))],
            ty=Ty.W,
        ))
    elif ln == 0 and rn == 2:
        rc = check.not_none(b.call(
            e.helper('ll_tuple2_vs_tuple_order_cmp'),
            [(Ty.W, code), (Ty.L, e.obj(op.args[1])), (Ty.L, e.obj(op.args[2])),
             (Ty.L, e.obj(op.args[0])), (Ty.W, MirConst(1))],
            ty=Ty.W,
        ))
    elif ln == 2 and rn == 2:
        rc = check.not_none(b.call(
            e.helper('ll_tuple2_pair_order_cmp'),
            [(Ty.W, code), (Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])),
             (Ty.L, e.obj(op.args[2])), (Ty.L, e.obj(op.args[3]))],
            ty=Ty.W,
        ))
    elif ln == 3 and rn == 3:
        rc = check.not_none(b.call(
            e.helper('ll_tuple3_pair_order_cmp'),
            [(Ty.W, code), (Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.obj(op.args[2])),
             (Ty.L, e.obj(op.args[3])), (Ty.L, e.obj(op.args[4])), (Ty.L, e.obj(op.args[5]))],
            ty=Ty.W,
        ))
    else:
        raise AssertionError(f'unsupported TupleCompare shape {ln}:{rn}')
    e.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))
    return b.cmp('cnew', rc, 0, ty=Ty.W)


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
        [
            (Ty.L, e.obj(op.args[0])),
            (Ty.L, e.val(op.args[1])),
            (Ty.L, e.tstate),
        ],
        ty=Ty.W,
    ))
    e.must(ok, check.not_none(op.state))
    return None


@lowers(StrEqual)
def _str_equal(e: Emitter, op: StrEqual) -> MirValue | None:
    b = e.b
    a0, a1 = op.args[0], op.args[1]
    if isinstance(a0, Const) and not isinstance(a1, Const):
        a0, a1 = a1, a0
    lhs, rhs = e.obj(a0), e.obj(a1)

    if isinstance(a1, Const) and type(a1.obj) is str:
        s = a1.obj
        if not s:
            length = b.load(b.add(lhs, _OBJ.unicode_length_offset), ty=Ty.L)
            return b.cmp('cnel' if op.negate else 'ceql', length, 0, ty=Ty.W)

        if len(s) == 1 and ord(s) < 128:
            src_a0 = a0.args[0] if isinstance(a0, Dup) else a0
            if (
                    isinstance(src_a0, Item) and src_a0.kind is str and
                    id(s) == _OBJ.ascii_strings_addr + ord(s) * _OBJ.ascii_strings_stride
            ):
                # `Item str` always returns CPython's immortal ASCII singleton for ch < 128 (and a distinct non-ASCII
                # object otherwise), so equality with a 1-char ASCII singleton collapses to one pointer compare.
                return b.cmp('cnel' if op.negate else 'ceql', lhs, rhs, ty=Ty.W)

            # 1-char ASCII constant: canonical PEP 393 guarantees length == 1 && compact ASCII && byte0 == ord(s)
            # holds iff lhs == s (even for non-singleton 1-char strings), with zero C calls.
            home = e.meet_w
            check_ascii, check_byte, done = e.cont(), e.cont(), e.cont()
            b.store(MirConst(1 if op.negate else 0), home, ty=Ty.W)
            length = b.load(b.add(lhs, _OBJ.unicode_length_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', length, 1, ty=Ty.W), check_ascii, done)
            b.block(check_ascii)
            b.jnz(_is_compact_ascii(e, lhs), check_byte, done)
            b.block(check_byte)
            ch = b.load(b.add(lhs, _OBJ.ascii_object_size), ty=Ty.W, op='loadub')
            b.store(b.cmp('cnew' if op.negate else 'ceqw', ch, ord(s), ty=Ty.W), home, ty=Ty.W)
            b.jmp(done)
            b.block(done)
            return b.load(home, ty=Ty.W)

        # Multi-char constant str: pointer identity hit (interned strings), length mismatch fast reject, else C call.
        home = e.meet_w
        not_same, slow, done = e.cont(), e.cont(cold=True), e.cont()
        b.store(MirConst(0 if op.negate else 1), home, ty=Ty.W)
        b.jnz(b.cmp('ceql', lhs, rhs, ty=Ty.W), done, not_same)
        b.block(not_same)
        b.store(MirConst(1 if op.negate else 0), home, ty=Ty.W)
        length = b.load(b.add(lhs, _OBJ.unicode_length_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', length, len(s), ty=Ty.W), slow, done)
        b.block(slow, cold=True)
        equal = check.not_none(b.call(e.helper('_PyUnicode_Equal'), [(Ty.L, lhs), (Ty.L, rhs)], ty=Ty.W))
        b.store(b.cmp('ceqw' if op.negate else 'cnew', equal, 0, ty=Ty.W), home, ty=Ty.W)
        b.jmp(done)
        b.block(done)
        return b.load(home, ty=Ty.W)

    home = e.meet_w
    not_same, slow, done = e.cont(), e.cont(cold=True), e.cont()
    b.store(MirConst(0 if op.negate else 1), home, ty=Ty.W)
    b.jnz(b.cmp('ceql', lhs, rhs, ty=Ty.W), done, not_same)
    b.block(not_same)
    b.store(MirConst(1 if op.negate else 0), home, ty=Ty.W)
    l0 = b.load(b.add(lhs, _OBJ.unicode_length_offset), ty=Ty.L)
    l1 = b.load(b.add(rhs, _OBJ.unicode_length_offset), ty=Ty.L)
    b.jnz(b.cmp('ceql', l0, l1, ty=Ty.W), slow, done)
    b.block(slow, cold=True)
    equal = check.not_none(b.call(e.helper('_PyUnicode_Equal'), [(Ty.L, lhs), (Ty.L, rhs)], ty=Ty.W))
    b.store(b.cmp('ceqw' if op.negate else 'cnew', equal, 0, ty=Ty.W), home, ty=Ty.W)
    b.jmp(done)
    b.block(done)
    return b.load(home, ty=Ty.W)


@lowers(GuardCell)
def _guard_cell(e: Emitter, op: GuardCell) -> MirValue | None:
    b = e.b
    held = b.load(b.copy(id(op.cell) + _OBJ.cell_ref_offset), ty=Ty.L)
    e.must(b.cmp('ceql', held, id(op.obj), ty=Ty.W), check.not_none(op.state))
    return None


@lowers(GuardFieldIs)
def _guard_field_is(e: Emitter, op: GuardFieldIs) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    obj = e.obj(op.args[0])
    if op.valid_offset:
        e.must(b.load(b.add(obj, op.valid_offset), ty=Ty.W, op='loadub', atomic='relaxed'), state)
    held = b.load(b.add(obj, op.offset), ty=Ty.L)
    e.must(b.cmp('ceql', held, id(op.obj), ty=Ty.W), state)
    return None


@lowers(GuardCFunction)
def _guard_cfunction(e: Emitter, op: GuardCFunction) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    obj = e.obj(op.args[0])
    tp = b.load(b.add(obj, _OBJ.ob_type_offset), ty=Ty.L)
    e.must(b.cmp('ceql', tp, b.copy(_OBJ.builtin_function_type_addr), ty=Ty.W), state)
    ml = ct.c_void_p.from_address(id(op.func) + _OBJ.cfunction_ml_offset).value or 0
    cself = ct.c_void_p.from_address(id(op.func) + _OBJ.cfunction_self_offset).value or 0
    e.must(b.cmp('ceql', b.load(b.add(obj, _OBJ.cfunction_ml_offset), ty=Ty.L), b.copy(ml), ty=Ty.W), state)
    e.must(b.cmp('ceql', b.load(b.add(obj, _OBJ.cfunction_self_offset), ty=Ty.L), b.copy(cself), ty=Ty.W), state)
    return None


@lowers(GuardEmptyDict)
def _guard_empty_dict(e: Emitter, op: GuardEmptyDict) -> MirValue | None:
    # exactly a dict (a subclass may say anything of its keys), holding nothing - read as the interpreter's own
    # merge would read it, at some moment
    b = e.b
    obj = e.obj(op.args[0])
    state = check.not_none(op.state)
    e.must(b.cmp('ceql', b.load(b.add(obj, _OBJ.ob_type_offset), ty=Ty.L), _OBJ.dict_type_addr, ty=Ty.W), state)
    e.must(b.cmp('ceql', b.load(b.add(obj, _OBJ.dict_used_offset), ty=Ty.L), 0, ty=Ty.W), state)
    return None


@lowers(GuardListOrTuple)
def _guard_list_or_tuple(e: Emitter, op: GuardListOrTuple) -> MirValue | None:
    b = e.b
    tp = b.load(b.add(e.obj(op.args[0]), _OBJ.ob_type_offset), ty=Ty.L)
    ok = b.or_(
        b.cmp('ceql', tp, _OBJ.list_type_addr, ty=Ty.W),
        b.cmp('ceql', tp, _OBJ.tuple_type_addr, ty=Ty.W),
        ty=Ty.W,
    )
    e.must(ok, check.not_none(op.state))
    return None


@lowers(AbcToken)
def _abc_token(e: Emitter, op: AbcToken) -> MirValue | None:
    b = e.b
    val = b.load(b.copy(op.addr), ty=Ty.L)
    e.must(b.cmp('cultl', val, _LONG['compact_value_limit'], ty=Ty.W), check.not_none(op.state))
    return val


# where each type keeps what its truth is: a size that is nothing or something
_SIZES: dict[type, int] = {
    list: _OBJ.var_size_offset,
    tuple: _OBJ.var_size_offset,
    bytes: _OBJ.var_size_offset,
    bytearray: _OBJ.var_size_offset,
    array.array: _OBJ.var_size_offset,
    str: _OBJ.unicode_length_offset,
    dict: _OBJ.dict_used_offset,
    frozendict: _OBJ.dict_used_offset,
    set: _OBJ.set_used_offset,
    frozenset: _OBJ.set_used_offset,
}


@lowers(Truth)
def _truth(e: Emitter, op: Truth) -> MirValue | None:
    b = e.b
    obj = e.obj(op.args[0])
    if op.kind is int:
        # (!_PyLong_IsZero: the tag's sign bits)
        sign = b.and_(b.load(b.add(obj, _LONG['tag_offset']), ty=Ty.L), _OBJ.long_sign_mask)
        return b.cmp('cnel', sign, _OBJ.long_sign_zero, ty=Ty.W)

    if op.kind is float:
        # IEEE 754: +0.0 and -0.0 are the only doubles whose non-sign bits are all zero (NaN/inf/subnormal are truthy).
        bits = b.load(b.add(obj, _FLOAT['fval_offset']), ty=Ty.L)
        return b.cmp('cnel', b.shl(bits, 1), 0, ty=Ty.W)

    if op.kind is collections.deque:
        size = _deque_len_call(e, obj)
        return b.cmp('cnel', size, 0, ty=Ty.W)

    return b.cmp('cnel', b.load(b.add(obj, _SIZES[op.kind]), ty=Ty.L, atomic='relaxed'), 0, ty=Ty.W)


@lowers(Length)
def _length(e: Emitter, op: Length) -> MirValue | None:
    b = e.b
    obj = e.obj(op.args[0])
    if op.kind is collections.deque:
        size = _deque_len_call(e, obj)

    elif op.kind is not None:
        size = b.load(b.add(obj, _SIZES[op.kind]), ty=Ty.L, atomic='relaxed')

    else:
        size = check.not_none(b.call(e.helper('paal_fast_len'), [(Ty.L, obj)], ty=Ty.L))

    # Unsigned < compact_value_limit rejects both -1 (not a built-in sized container) and huge >= 2**30 lengths.
    e.must(b.cmp('cultl', size, _LONG['compact_value_limit'], ty=Ty.W), check.not_none(op.state))
    return size


def _key_suffix(v: object, key_type: type | None = None) -> str:
    tp: type | None = type(v.obj) if isinstance(v, Const) else (key_type or getattr(v, 'type', None))
    if tp is str:
        return '_str'
    if tp is int:
        return '_int'
    return ''


def _const_key_hash(e: Emitter, v: object) -> tuple[str, int] | None:
    if isinstance(v, Const):
        tp = type(v.obj)
        if tp is str:
            if not e.relocating:
                return ('_str_kh', hash(v.obj))
            return None

        if tp is int:
            h = hash(v.obj)
            if not e.relocating or abs(h) <= 0x10000:
                return ('_int_kh', h)
            return None

    return None


def _inline_dict_hash(
        e: Emitter,
        key_v: object,
        key_obj: MirValue,
        key_type: type | None,
) -> tuple[MirValue, bool, bool] | None:
    """Return `(hash_mir, is_str, is_int)` for inline probe-0 dict lookup, or `None` if unsupported."""

    ktp: type | None
    if isinstance(key_v, Const):
        tp = type(key_v.obj)
        if tp is str:
            if not e.relocating:
                return MirConst(hash(key_v.obj)), True, False
            ktp = str

        elif tp is int:
            h_int = hash(key_v.obj)
            if not e.relocating or abs(h_int) <= 0x10000:
                return MirConst(h_int), False, True
            ktp = int

        elif tp in (type, sentinel):
            if not e.relocating:
                return MirConst(hash(key_v.obj)), False, False
            ktp = tp

        else:
            return None
    else:
        ktp = key_type or getattr(key_v, 'type', None)
    if ktp is str:
        h = check.not_none(emit_inline(
            _ll_str_hash_inline,
            e.b,
            {},
            [(key_obj, _LL_MTYPES['ptr'])],
            arch=e.arch,
            label_prefix=e.cont(),
        ))
        return h, True, False

    if ktp is int:
        h = check.not_none(emit_inline(
            _ll_int_hash_inline,
            e.b,
            {},
            [(key_obj, _LL_MTYPES['ptr'])],
            arch=e.arch,
            label_prefix=e.cont(),
        ))
        return h, False, True

    if ktp in (type, sentinel):
        h = check.not_none(emit_inline(
            _ll_ptr_hash_inline,
            e.b,
            {},
            [(key_obj, _LL_MTYPES['ptr'])],
            arch=e.arch,
            label_prefix=e.cont(),
        ))
        return h, False, False

    return None


def _emit_dict_probe0_ref(
        e: Emitter,
        dict_cls: type,
        dict_obj: MirValue,
        key_obj: MirValue,
        h: MirValue,
        is_str: bool,
        is_int: bool,
) -> MirValue:
    """`dict_cls`: what `dict_obj` is exactly - `dict` or `frozendict`, by the instruction's guard."""

    if is_str:
        return check.not_none(emit_inline(
            _ll_dict_probe0_str_inline,
            e.b,
            {},
            [
                (dict_obj, _LL_MTYPES['ptr']),
                (key_obj, _LL_MTYPES['ptr']),
                (h, _LL_MTYPES['i64']),
                (e.tid, _LL_MTYPES['u64']),
            ],
            arch=e.arch,
            label_prefix=e.cont(),
            exact=_exact(dict_obj=dict_cls),
        ))

    return check.not_none(emit_inline(
        _ll_dict_probe0_gen_inline,
        e.b,
        {},
        [
            (dict_obj, _LL_MTYPES['ptr']),
            (key_obj, _LL_MTYPES['ptr']),
            (h, _LL_MTYPES['i64']),
            (MirConst(1 if is_int else 0), _LL_MTYPES['i32']),
            (e.tid, _LL_MTYPES['u64']),
        ],
        arch=e.arch,
        label_prefix=e.cont(),
        exact=_exact(dict_obj=dict_cls),
    ))


def _emit_dict_probe0_contains(
        e: Emitter,
        dict_cls: type,
        dict_obj: MirValue,
        key_obj: MirValue,
        h: MirValue,
        is_str: bool,
        is_int: bool,
) -> MirValue:
    """`dict_cls`: what `dict_obj` is exactly - `dict` or `frozendict`, by the instruction's guard."""

    if is_str:
        return check.not_none(emit_inline(
            _ll_dict_probe0_contains_str_inline,
            e.b,
            {},
            [
                (dict_obj, _LL_MTYPES['ptr']),
                (key_obj, _LL_MTYPES['ptr']),
                (h, _LL_MTYPES['i64']),
                (e.tid, _LL_MTYPES['u64']),
            ],
            arch=e.arch,
            label_prefix=e.cont(),
            exact=_exact(dict_obj=dict_cls),
        ))

    return check.not_none(emit_inline(
        _ll_dict_probe0_contains_gen_inline,
        e.b,
        {},
        [
            (dict_obj, _LL_MTYPES['ptr']),
            (key_obj, _LL_MTYPES['ptr']),
            (h, _LL_MTYPES['i64']),
            (MirConst(1 if is_int else 0), _LL_MTYPES['i32']),
            (e.tid, _LL_MTYPES['u64']),
        ],
        arch=e.arch,
        label_prefix=e.cont(),
        exact=_exact(dict_obj=dict_cls),
    ))


@lowers(DictItem)
def _dict_item(e: Emitter, op: DictItem) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    dict_obj = e.obj(op.args[0])
    if op.args[1].rep is Rep.INT:
        k_i64 = e.val(op.args[1])
        dict_cls: type = frozendict if op.frozen else dict
        if op.landing is not None:
            if e.inline_fast:
                fast = check.not_none(emit_inline(
                    _ll_dict_probe0_i64_inline,
                    b,
                    {},
                    [(dict_obj, _LL_MTYPES['ptr']), (k_i64, _LL_MTYPES['i64']), (e.tid, _LL_MTYPES['u64'])],
                    arch=e.arch,
                    label_prefix=e.cont(),
                    exact=_exact(dict_obj=dict_cls),
                ))
                fast_sr = b.sr_steal(fast)
                fast_blk = check.not_none(b.cur_block).label
                not_hit, slow, absent, done = e.cont(cold=True), e.cont(cold=True), e.cont(cold=True), e.cont()
                b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, not_hit)
                b.block(not_hit, cold=True)
                b.jnz_nonnull(fast, slow, absent)
                b.block(slow, cold=True)
                item = check.not_none(b.call(
                    e.helper('ll_dict_get_status_i64'),
                    [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, e.tid)],
                    ty=Ty.L,
                ))
                e.must(b.cmp('cnel', item, 1, ty=Ty.W), state)
                slow_hit = e.cont(cold=True)
                b.jnz_nonnull(item, slow_hit, absent)
                b.block(slow_hit, cold=True)
                slow_sr = b.sr_steal(item)
                slow_blk = check.not_none(b.cur_block).label
                b.jmp(done)
                b.block(absent, cold=True)
                e.land(op.landing, state)
                b.block(done)
                out = b.tmp()
                b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
                return out

            item = check.not_none(b.call(
                e.helper('ll_dict_get_status_i64'),
                [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, e.tid)],
                ty=Ty.L,
            ))
            e.must(b.cmp('cnel', item, 1, ty=Ty.W), state)
            there, absent = e.cont(), e.cont(cold=True)
            b.jnz_nonnull(item, there, absent)
            b.block(absent, cold=True)
            e.land(op.landing, state)
            b.block(there)
            return b.sr_steal(item)

        if e.inline_fast:
            fast = check.not_none(emit_inline(
                _ll_dict_probe0_i64_inline,
                b,
                {},
                [(dict_obj, _LL_MTYPES['ptr']), (k_i64, _LL_MTYPES['i64']), (e.tid, _LL_MTYPES['u64'])],
                arch=e.arch,
                label_prefix=e.cont(),
                exact=_exact(dict_obj=dict_cls),
            ))
            fast_sr = b.sr_steal(fast)
            fast_blk = check.not_none(b.cur_block).label
            done, slow = e.cont(), e.cont(cold=True)
            b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, slow)
            b.block(slow, cold=True)
            e.must(b.cmp('cnel', fast, 0, ty=Ty.W), state)
            item = check.not_none(b.call(
                e.helper('ll_dict_get_exact_i64'),
                [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, e.tid)],
                ty=Ty.L,
            ))
            e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
            slow_sr = b.sr_steal(item)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
            return out

        item = check.not_none(b.call(
            e.helper('ll_dict_get_exact_i64'),
            [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, e.tid)],
            ty=Ty.L,
        ))
        e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
        return b.sr_steal(item)

    key_obj = e.obj(op.args[1])
    kh = _const_key_hash(e, op.args[1])

    if op.landing is not None:
        if e.inline_fast and (ih := _inline_dict_hash(e, op.args[1], key_obj, op.key_type)) is not None:
            fast = _emit_dict_probe0_ref(e, frozendict if op.frozen else dict, dict_obj, key_obj, *ih)
            fast_sr = b.sr_steal(fast)
            fast_blk = check.not_none(b.cur_block).label
            not_hit, slow, absent, done = e.cont(cold=True), e.cont(cold=True), e.cont(cold=True), e.cont()
            b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, not_hit)
            b.block(not_hit, cold=True)
            b.jnz_nonnull(fast, slow, absent)
            b.block(slow, cold=True)
            if kh is not None:
                suf, h = kh
                item = check.not_none(b.call(
                    e.helper(f'll_dict_get_status{suf}'),
                    [(Ty.L, dict_obj), (Ty.L, key_obj), (Ty.L, MirConst(h)), (Ty.L, e.tid)],
                    ty=Ty.L,
                ))
            else:
                suf = _key_suffix(op.args[1], op.key_type)
                item = check.not_none(b.call(
                    e.helper(f'll_dict_get_status{suf}'),
                    [(Ty.L, dict_obj), (Ty.L, key_obj), (Ty.L, e.tid)],
                    ty=Ty.L,
                ))

            e.must(b.cmp('cnel', item, 1, ty=Ty.W), state)
            slow_hit = e.cont(cold=True)
            b.jnz_nonnull(item, slow_hit, absent)
            b.block(slow_hit, cold=True)
            slow_sr = b.sr_steal(item)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(absent, cold=True)
            e.land(op.landing, state)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
            return out

        if kh is not None:
            suf, h = kh
            item = check.not_none(b.call(
                e.helper(f'll_dict_get_status{suf}'),
                [(Ty.L, dict_obj), (Ty.L, key_obj), (Ty.L, MirConst(h)), (Ty.L, e.tid)],
                ty=Ty.L,
            ))

        else:
            suf = _key_suffix(op.args[1], op.key_type)
            item = check.not_none(b.call(
                e.helper(f'll_dict_get_status{suf}'),
                [(Ty.L, dict_obj), (Ty.L, key_obj), (Ty.L, e.tid)],
                ty=Ty.L,
            ))

        e.must(b.cmp('cnel', item, 1, ty=Ty.W), state)
        there, absent = e.cont(), e.cont(cold=True)
        b.jnz_nonnull(item, there, absent)
        b.block(absent, cold=True)
        e.land(op.landing, state)
        b.block(there)
        return b.sr_steal(item)

    if e.inline_fast and (ih := _inline_dict_hash(e, op.args[1], key_obj, op.key_type)) is not None:
        fast = _emit_dict_probe0_ref(e, frozendict if op.frozen else dict, dict_obj, key_obj, *ih)
        fast_sr = b.sr_steal(fast)
        fast_blk = check.not_none(b.cur_block).label
        done, slow = e.cont(), e.cont(cold=True)
        b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, slow)
        b.block(slow, cold=True)
        e.must(b.cmp('cnel', fast, 0, ty=Ty.W), state)
        if kh is not None:
            suf, h = kh
            item = check.not_none(b.call(
                e.helper(f'll_dict_get_exact{suf}'),
                [(Ty.L, dict_obj), (Ty.L, key_obj), (Ty.L, MirConst(h)), (Ty.L, e.tid)],
                ty=Ty.L,
            ))
        else:
            suf = _key_suffix(op.args[1], op.key_type)
            item = check.not_none(b.call(
                e.helper(f'll_dict_get_exact{suf}'),
                [(Ty.L, dict_obj), (Ty.L, key_obj), (Ty.L, e.tid)],
                ty=Ty.L,
            ))

        e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
        slow_sr = b.sr_steal(item)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
        return out

    if kh is not None:
        suf, h = kh
        item = check.not_none(b.call(
            e.helper(f'll_dict_get_exact{suf}'),
            [(Ty.L, dict_obj), (Ty.L, key_obj), (Ty.L, MirConst(h)), (Ty.L, e.tid)],
            ty=Ty.L,
        ))

    else:
        suf = _key_suffix(op.args[1], op.key_type)
        item = check.not_none(b.call(
            e.helper(f'll_dict_get_exact{suf}'),
            [(Ty.L, dict_obj), (Ty.L, key_obj), (Ty.L, e.tid)],
            ty=Ty.L,
        ))

    e.must(b.cmp('cnel', item, 0, ty=Ty.W), state)
    return b.sr_steal(item)


@lowers(DictLookupTuple2)
def _dict_lookup_tuple2(e: Emitter, op: DictLookupTuple2) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    dict_obj = e.obj(op.args[0])
    k0_obj = e.obj(op.args[1])
    k1_obj = e.obj(op.args[2])
    mode_i = 0 if op.mode == 'get' else (1 if op.mode == 'item' else 2)
    def_obj = e.obj(op.args[3]) if op.mode == 'get' else MirConst(0)
    dict_cls: type = frozendict if op.frozen else dict
    exact = _exact(dict_obj=dict_cls, k0=op.k0_cls, k1=op.k1_cls)
    fast = check.not_none(emit_inline(
        _ll_dict_lookup_tuple2_inline,
        b,
        {},
        [
            (dict_obj, _LL_MTYPES['ptr']),
            (k0_obj, _LL_MTYPES['ptr']),
            (k1_obj, _LL_MTYPES['ptr']),
            (def_obj, _LL_MTYPES['ptr']),
            (MirConst(mode_i), _LL_MTYPES['i32']),
            (e.tid, _LL_MTYPES['u64']),
        ],
        arch=e.arch,
        label_prefix=e.cont(),
        exact=exact,
    ))
    fast_blk = check.not_none(b.cur_block).label
    contended = e.cont(cold=True)
    done = e.cont()
    b.jnz(b.cmp('ceql', fast, 1, ty=Ty.W), contended, done)
    b.block(contended, cold=True)
    slow = check.not_none(b.call(
        e.helper('ll_dict_lookup_tuple2_locked'),
        [
            (Ty.L, dict_obj),
            (Ty.L, k0_obj),
            (Ty.L, k1_obj),
            (Ty.L, def_obj),
            (Ty.W, MirConst(mode_i)),
            (Ty.L, e.tid),
        ],
        ty=Ty.L,
    ))
    slow_blk = check.not_none(b.cur_block).label
    b.jmp(done)
    b.block(done)
    res = b.tmp()
    b.emit(MirPhi(res, Ty.L, ((fast_blk, fast), (slow_blk, slow))))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), state)
    if op.mode == 'contains':
        return b.cmp('ceql' if op.negate else 'cnel', res, MirConst(id(None)), ty=Ty.W)
    return b.sr_steal(res)


@lowers(BisectInt)
def _bisect_int(e: Emitter, op: BisectInt) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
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
    e.must(b.cmp('csgel', res, 0, ty=Ty.W), state)
    return res


@lowers(DictGet)
def _dict_get(e: Emitter, op: DictGet) -> MirValue | None:
    b = e.b
    dict_obj = e.obj(op.args[0])
    def_obj = e.obj(op.args[2])
    if op.args[1].rep is Rep.INT:
        k_i64 = e.val(op.args[1])
        dict_cls: type = frozendict if op.frozen else dict
        if e.inline_fast:
            fast = check.not_none(emit_inline(
                _ll_dict_probe0_i64_inline,
                b,
                {},
                [(dict_obj, _LL_MTYPES['ptr']), (k_i64, _LL_MTYPES['i64']), (e.tid, _LL_MTYPES['u64'])],
                arch=e.arch,
                label_prefix=e.cont(),
                exact=_exact(dict_obj=dict_cls),
            ))
            fast_sr = b.sr_steal(fast)
            fast_blk = check.not_none(b.cur_block).label
            not_hit, miss, slow, done = e.cont(), e.cont(), e.cont(cold=True), e.cont()
            b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, not_hit)
            b.block(not_hit)
            b.jnz_nonnull(fast, slow, miss)
            b.block(miss)
            miss_sr = b.sr_new(def_obj)
            miss_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(slow, cold=True)
            item = check.not_none(b.call(
                e.helper('ll_dict_get_default_i64'),
                [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, def_obj), (Ty.L, e.tid)],
                ty=Ty.L,
            ))
            e.must(b.cmp('cnel', item, 0, ty=Ty.W), check.not_none(op.state))
            slow_sr = b.sr_steal(item)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (miss_blk, miss_sr), (slow_blk, slow_sr))))
            return out

        item = check.not_none(b.call(
            e.helper('ll_dict_get_default_i64'),
            [(Ty.L, dict_obj), (Ty.L, k_i64), (Ty.L, def_obj), (Ty.L, e.tid)],
            ty=Ty.L,
        ))
        e.must(b.cmp('cnel', item, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(item)

    key_obj = e.obj(op.args[1])
    kh = _const_key_hash(e, op.args[1])

    if e.inline_fast and (ih := _inline_dict_hash(e, op.args[1], key_obj, op.key_type)) is not None:
        fast = _emit_dict_probe0_ref(e, frozendict if op.frozen else dict, dict_obj, key_obj, *ih)
        fast_sr = b.sr_steal(fast)
        fast_blk = check.not_none(b.cur_block).label
        not_hit, miss, slow, done = e.cont(), e.cont(), e.cont(cold=True), e.cont()
        b.jnz(b.cmp('cugtl', fast, 1, ty=Ty.W), done, not_hit)
        b.block(not_hit)
        b.jnz_nonnull(fast, slow, miss)
        b.block(miss)
        miss_sr = b.sr_new(def_obj)
        miss_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(slow, cold=True)
        if kh is not None:
            suf, h = kh
            item = check.not_none(b.call(
                e.helper(f'll_dict_get_default{suf}'),
                [(Ty.L, dict_obj), (Ty.L, key_obj), (Ty.L, MirConst(h)), (Ty.L, def_obj), (Ty.L, e.tid)],
                ty=Ty.L,
            ))
        else:
            suf = _key_suffix(op.args[1], op.key_type)
            item = check.not_none(b.call(
                e.helper(f'll_dict_get_default{suf}'),
                [(Ty.L, dict_obj), (Ty.L, key_obj), (Ty.L, def_obj), (Ty.L, e.tid)],
                ty=Ty.L,
            ))

        e.must(b.cmp('cnel', item, 0, ty=Ty.W), check.not_none(op.state))
        slow_sr = b.sr_steal(item)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (miss_blk, miss_sr), (slow_blk, slow_sr))))
        return out

    if kh is not None:
        suf, h = kh
        item = check.not_none(b.call(
            e.helper(f'll_dict_get_default{suf}'),
            [
                (Ty.L, dict_obj),
                (Ty.L, key_obj),
                (Ty.L, MirConst(h)),
                (Ty.L, def_obj),
                (Ty.L, e.tid),
            ],
            ty=Ty.L,
        ))
    else:
        suf = _key_suffix(op.args[1], op.key_type)
        item = check.not_none(b.call(
            e.helper(f'll_dict_get_default{suf}'),
            [(Ty.L, dict_obj), (Ty.L, key_obj), (Ty.L, def_obj), (Ty.L, e.tid)],
            ty=Ty.L,
        ))

    e.must(b.cmp('cnel', item, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(item)


@lowers(DictPop)
def _dict_pop(e: Emitter, op: DictPop) -> MirValue | None:
    b = e.b
    def_arg: MirValue = e.obj(op.args[2]) if op.has_default else MirConst(0)
    kh = _const_key_hash(e, op.args[1])
    if kh is not None:
        suf, h = kh
        val = check.not_none(b.call(
            e.helper(f'll_dict_pop_pure{suf}'),
            [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, MirConst(h)), (Ty.L, def_arg), (Ty.L, e.tid)],
            ty=Ty.L,
        ))
    else:
        suf = _key_suffix(op.args[1], op.key_type)
        val = check.not_none(b.call(
            e.helper(f'll_dict_pop_pure{suf}'),
            [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, def_arg), (Ty.L, e.tid)],
            ty=Ty.L,
        ))

    e.must(b.cmp('cnel', val, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(val)


@lowers(Contains)
def _contains(e: Emitter, op: Contains) -> MirValue | None:
    b = e.b
    needle_v, haystack_v = op.args[0], op.args[1]
    needle, haystack = e.obj(needle_v), e.obj(haystack_v)
    if op.kind is str:
        if isinstance(haystack_v, Const) and type(haystack_v.obj) is str:
            hs = haystack_v.obj
            lo_mask = 0
            hi_mask = 0
            for c in hs:
                oc = ord(c)
                if oc < 64:
                    lo_mask |= 1 << oc

                elif oc < 128:
                    hi_mask |= 1 << (oc - 64)

            # Fast path for 1-char compact-ASCII needle via 128-bit compile-time ASCII bitmask (zero C call!).
            home = e.meet_w
            check_ascii, fast, slow, done = e.cont(), e.cont(), e.cont(cold=True), e.cont()
            nlen = b.load(b.add(needle, _OBJ.unicode_length_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', nlen, 1, ty=Ty.W), check_ascii, slow)
            b.block(check_ascii)
            b.jnz(_is_compact_ascii(e, needle), fast, slow)
            b.block(fast)

            if lo_mask == 0 and hi_mask == 0:
                b.store(MirConst(1 if op.negate else 0), home, ty=Ty.W)
                b.jmp(done)

            else:
                ch = b.load(b.add(needle, _OBJ.ascii_object_size), ty=Ty.W, op='loadub')

                if hi_mask == 0:
                    in_lo = e.cont()
                    b.store(MirConst(1 if op.negate else 0), home, ty=Ty.W)
                    b.jnz(b.cmp('cultw', ch, 64, ty=Ty.W), in_lo, done)
                    b.block(in_lo)
                    bit = b.and_(b.shr(b.copy(_i64(lo_mask)), ch), 1)
                    b.store(b.cmp('ceql' if op.negate else 'cnel', bit, 0, ty=Ty.W), home, ty=Ty.W)
                    b.jmp(done)

                elif lo_mask == 0:
                    in_hi = e.cont()
                    b.store(MirConst(1 if op.negate else 0), home, ty=Ty.W)
                    b.jnz(b.cmp('cugew', ch, 64, ty=Ty.W), in_hi, done)
                    b.block(in_hi)
                    bit = b.and_(b.shr(b.copy(_i64(hi_mask)), b.sub(ch, 64, ty=Ty.W)), 1)
                    b.store(b.cmp('ceql' if op.negate else 'cnel', bit, 0, ty=Ty.W), home, ty=Ty.W)
                    b.jmp(done)

                else:
                    in_lo, in_hi = e.cont(), e.cont()
                    b.jnz(b.cmp('cultw', ch, 64, ty=Ty.W), in_lo, in_hi)
                    b.block(in_lo)
                    bit_lo = b.and_(b.shr(b.copy(_i64(lo_mask)), ch), 1)
                    b.store(b.cmp('ceql' if op.negate else 'cnel', bit_lo, 0, ty=Ty.W), home, ty=Ty.W)
                    b.jmp(done)
                    b.block(in_hi)
                    bit_hi = b.and_(b.shr(b.copy(_i64(hi_mask)), b.sub(ch, 64, ty=Ty.W)), 1)
                    b.store(b.cmp('ceql' if op.negate else 'cnel', bit_hi, 0, ty=Ty.W), home, ty=Ty.W)
                    b.jmp(done)

            b.block(slow, cold=True)
            rc = check.not_none(b.call(e.helper('paal_contains_str'), [(Ty.L, haystack), (Ty.L, needle)], ty=Ty.W))
            b.store(b.cmp('ceqw' if op.negate else 'cnew', rc, 0, ty=Ty.W), home, ty=Ty.W)
            b.jmp(done)
            b.block(done)
            return b.load(home, ty=Ty.W)

        rc = check.not_none(b.call(e.helper('paal_contains_str'), [(Ty.L, haystack), (Ty.L, needle)], ty=Ty.W))

    elif op.kind in (set, frozenset):
        ascii_fsets: list[tuple[frozenset[str], int, int]] | None = None
        if op.kind is frozenset:
            if (
                isinstance(haystack_v, Const) and
                type(haystack_v.obj) is frozenset and
                all(type(c) is str and len(c) == 1 and ord(c) < 128 for c in haystack_v.obj)
            ):
                fs0 = haystack_v.obj
                lo0 = sum(1 << ord(c) for c in fs0 if ord(c) < 64)
                hi0 = sum(1 << (ord(c) - 64) for c in fs0 if ord(c) >= 64)
                ascii_fsets = [(fs0, lo0, hi0)]
            elif (
                isinstance(haystack_v, Phi) and
                2 <= len(haystack_v.incoming) <= 4 and
                all(
                    isinstance(inc, Const) and
                    type(inc.obj) is frozenset and
                    all(type(c) is str and len(c) == 1 and ord(c) < 128 for c in inc.obj)
                    for inc in haystack_v.incoming
                )
            ):
                uniq_fs: list[tuple[frozenset[str], int, int]] = []
                for inc in haystack_v.incoming:
                    if isinstance(inc, Const) and isinstance(inc.obj, frozenset):
                        fsi = inc.obj
                        if not any(fsi is u[0] for u in uniq_fs):
                            loi = sum(1 << ord(c) for c in fsi if ord(c) < 64)
                            hii = sum(1 << (ord(c) - 64) for c in fsi if ord(c) >= 64)
                            uniq_fs.append((fsi, loi, hii))
                ascii_fsets = uniq_fs

        if ascii_fsets is not None:
            # 128-bit compile-time ASCII bitmask for constant (or Phi of constant) frozenset(s) of 1-char ASCII
            # strings: exact `str` with len != 1 or non-ASCII is guaranteed False (zero C call!).
            home = e.meet_w
            src_needle = needle_v.args[0] if isinstance(needle_v, Dup) else needle_v
            known_len1_str = isinstance(src_needle, Item) and src_needle.kind is str
            check_ascii, fast, done = e.cont(), e.cont(), e.cont()
            b.store(MirConst(1 if op.negate else 0), home, ty=Ty.W)
            if known_len1_str:
                b.jmp(check_ascii)
            else:
                check_len = e.cont()
                if op.key_type is str or needle_v.type is str:
                    b.jmp(check_len)
                else:
                    slow = e.cont(cold=True)
                    ntp = b.load(b.add(needle, _OBJ.ob_type_offset), ty=Ty.L)
                    b.jnz(b.cmp('ceql', ntp, _OBJ.unicode_type_addr, ty=Ty.W), check_len, slow)
                    b.block(slow, cold=True)
                    rc_s = check.not_none(b.call(
                        e.helper('PySet_Contains'), [(Ty.L, haystack), (Ty.L, needle)], ty=Ty.W))
                    b.store(b.cmp('ceqw' if op.negate else 'cnew', rc_s, 0, ty=Ty.W), home, ty=Ty.W)
                    b.jmp(done)

                b.block(check_len)
                nlen = b.load(b.add(needle, _OBJ.unicode_length_offset), ty=Ty.L)
                b.jnz(b.cmp('ceql', nlen, 1, ty=Ty.W), check_ascii, done)

            b.block(check_ascii)
            b.jnz(_is_compact_ascii(e, needle), fast, done)
            b.block(fast)

            any_lo = any(m[1] != 0 for m in ascii_fsets)
            any_hi = any(m[2] != 0 for m in ascii_fsets)
            if not any_lo and not any_hi:
                b.jmp(done)
            else:
                ch = b.load(b.add(needle, _OBJ.ascii_object_size), ty=Ty.W, op='loadub')

                def _emit_half_mask(is_hi: bool) -> None:
                    half_masks = [(fs_o, hi_m if is_hi else lo_m) for fs_o, lo_m, hi_m in ascii_fsets]
                    uniq_m = {m for _, m in half_masks}
                    if len(uniq_m) == 1:
                        m0 = half_masks[0][1]
                        if m0 == 0:
                            b.jmp(done)
                            return
                        if m0 & (m0 - 1) == 0:
                            target_ch = (64 if is_hi else 0) + m0.bit_length() - 1
                            b.store(
                                b.cmp('cnew' if op.negate else 'ceqw', ch, target_ch, ty=Ty.W),
                                home,
                                ty=Ty.W,
                            )
                            b.jmp(done)
                            return
                        shift_s = b.sub(ch, 64, ty=Ty.W) if is_hi else ch
                        bit_s = b.and_(b.shr(b.copy(_i64(m0)), shift_s), 1)
                        b.store(b.cmp('ceql' if op.negate else 'cnel', bit_s, 0, ty=Ty.W), home, ty=Ty.W)
                        b.jmp(done)
                        return

                    shift_p = b.sub(ch, 64, ty=Ty.W) if is_hi else ch
                    mask_in: list[tuple[str, MirValue]] = []
                    test_lbl = e.cont()
                    for idx_f, (fs_obj, m_val) in enumerate(half_masks):
                        if idx_f < len(half_masks) - 1:
                            hit_l, nxt_l = e.cont(), e.cont()
                            b.jnz(b.cmp('ceql', haystack, b.copy(id(fs_obj)), ty=Ty.W), hit_l, nxt_l)
                            b.block(hit_l)
                            mask_in.append((hit_l, b.copy(_i64(m_val))))
                            b.jmp(test_lbl)
                            b.block(nxt_l)
                        else:
                            cur_l = check.not_none(b.cur_block).label
                            mask_in.append((cur_l, b.copy(_i64(m_val))))
                            b.jmp(test_lbl)
                    b.block(test_lbl)
                    sel_m = b.tmp()
                    b.emit(MirPhi(sel_m, Ty.L, tuple(mask_in)))
                    bit_p = b.and_(b.shr(sel_m, shift_p), 1)
                    b.store(b.cmp('ceql' if op.negate else 'cnel', bit_p, 0, ty=Ty.W), home, ty=Ty.W)
                    b.jmp(done)

                if not any_hi:
                    in_lo = e.cont()
                    b.jnz(b.cmp('cultw', ch, 64, ty=Ty.W), in_lo, done)
                    b.block(in_lo)
                    _emit_half_mask(False)
                elif not any_lo:
                    in_hi = e.cont()
                    b.jnz(b.cmp('cugew', ch, 64, ty=Ty.W), in_hi, done)
                    b.block(in_hi)
                    _emit_half_mask(True)
                else:
                    in_lo, in_hi = e.cont(), e.cont()
                    b.jnz(b.cmp('cultw', ch, 64, ty=Ty.W), in_lo, in_hi)
                    b.block(in_lo)
                    _emit_half_mask(False)
                    b.block(in_hi)
                    _emit_half_mask(True)

            b.block(done)
            return b.load(home, ty=Ty.W)

        def _call_set_probe() -> MirValue:
            kh_s = _const_key_hash(e, needle_v)
            if kh_s is not None:
                suf_s, h_s = kh_s
                return check.not_none(b.call(
                    e.helper(f'll_set_probe_pure{suf_s}'),
                    [(Ty.L, haystack), (Ty.L, needle), (Ty.L, MirConst(h_s)), (Ty.L, e.tid)],
                    ty=Ty.W,
                ))
            suf_s = _key_suffix(needle_v, op.key_type)
            return check.not_none(b.call(
                e.helper(f'll_set_probe_pure{suf_s}'),
                [(Ty.L, haystack), (Ty.L, needle), (Ty.L, e.tid)],
                ty=Ty.W,
            ))

        ktp_s = type(needle_v.obj) if isinstance(needle_v, Const) else (op.key_type or needle_v.type)
        if (
            e.inline_fast and
            (ih_s := _inline_dict_hash(e, needle_v, needle, op.key_type)) is not None and
            (ih_s[1] or ih_s[2])
        ):
            h_v, is_str_s, _ = ih_s
            probe_fn = _ll_set_probe0_str_inline if is_str_s else _ll_set_probe0_int_inline
            fast_rc = check.not_none(emit_inline(
                probe_fn,
                b,
                {'PyMutex_Unlock': e.address('PyMutex_Unlock')},
                [
                    (haystack, _LL_MTYPES['ptr']),
                    (needle, _LL_MTYPES['ptr']),
                    (h_v, _LL_MTYPES['i64']),
                    (MirConst(1 if op.kind is frozenset else 0), _LL_MTYPES['i32']),
                    (e.tid, _LL_MTYPES['u64']),
                ],
                arch=e.arch,
                label_prefix=e.cont(),
            ))
            fast_blk = check.not_none(b.cur_block).label
            done_p, slow_p = e.cont(), e.cont(cold=True)
            b.jnz(b.cmp('csgew', fast_rc, 0, ty=Ty.W), done_p, slow_p)
            b.block(slow_p, cold=True)
            slow_rc = _call_set_probe()
            e.must(b.cmp('csgew', slow_rc, 0, ty=Ty.W), check.not_none(op.state))
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done_p)
            b.block(done_p)
            rc = b.tmp()
            b.emit(MirPhi(rc, Ty.W, ((fast_blk, fast_rc), (slow_blk, slow_rc))))

        elif ktp_s in _SCALAR_PURE_KEYS:
            # Free-threaded safe empty-set fast path (matches CPython 3.15t relaxed PySetObject.used load):
            # scalar pure keys are guaranteed hashable and never raise TypeError even on an empty set.
            home_s = e.meet_w
            probe_s, done_s = e.cont(), e.cont()
            b.store(MirConst(1 if op.negate else 0), home_s, ty=Ty.W)
            used_s = b.load(b.add(haystack, _OBJ.set_used_offset), ty=Ty.L)
            b.jnz(b.cmp('cnel', used_s, 0, ty=Ty.W), probe_s, done_s)
            b.block(probe_s)
            rc_p = _call_set_probe()
            e.must(b.cmp('csgew', rc_p, 0, ty=Ty.W), check.not_none(op.state))
            b.store(b.cmp('ceqw' if op.negate else 'cnew', rc_p, 0, ty=Ty.W), home_s, ty=Ty.W)
            b.jmp(done_s)
            b.block(done_s)
            return b.load(home_s, ty=Ty.W)

        else:
            rc_u = _call_set_probe()
            e.must(b.cmp('csgew', rc_u, 0, ty=Ty.W), check.not_none(op.state))
            return b.cmp('ceqw' if op.negate else 'cnew', rc_u, 0, ty=Ty.W)

    elif op.kind is list:
        rc = check.not_none(b.call(
            e.helper('ll_contains_list_pure'),
            [(Ty.L, haystack), (Ty.L, needle), (Ty.L, e.tstate)],
            ty=Ty.W,
        ))
        e.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))

    elif op.kind in (dict, frozendict):
        kh = _const_key_hash(e, needle_v)
        if e.inline_fast and (ih := _inline_dict_hash(e, needle_v, needle, op.key_type)) is not None:
            fast_rc = _emit_dict_probe0_contains(e, check.not_none(op.kind), haystack, needle, *ih)
            fast_blk = check.not_none(b.cur_block).label
            done, slow = e.cont(), e.cont(cold=True)
            b.jnz(b.cmp('csgew', fast_rc, 0, ty=Ty.W), done, slow)
            b.block(slow, cold=True)
            if kh is not None:
                suf, h = kh
                slow_rc = check.not_none(b.call(
                    e.helper(f'll_contains_dict_exact{suf}'),
                    [(Ty.L, haystack), (Ty.L, needle), (Ty.L, MirConst(h)), (Ty.L, e.tid)],
                    ty=Ty.W,
                ))
            else:
                suf = _key_suffix(needle_v, op.key_type)
                slow_rc = check.not_none(b.call(
                    e.helper(f'll_contains_dict_exact{suf}'),
                    [(Ty.L, haystack), (Ty.L, needle), (Ty.L, e.tid)],
                    ty=Ty.W,
                ))

            e.must(b.cmp('csgew', slow_rc, 0, ty=Ty.W), check.not_none(op.state))
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            rc = b.tmp()
            b.emit(MirPhi(rc, Ty.W, ((fast_blk, fast_rc), (slow_blk, slow_rc))))

        else:
            if kh is not None:
                suf, h = kh
                rc = check.not_none(b.call(
                    e.helper(f'll_contains_dict_exact{suf}'),
                    [(Ty.L, haystack), (Ty.L, needle), (Ty.L, MirConst(h)), (Ty.L, e.tid)],
                    ty=Ty.W,
                ))
            else:
                suf = _key_suffix(needle_v, op.key_type)
                rc = check.not_none(b.call(
                    e.helper(f'll_contains_dict_exact{suf}'),
                    [(Ty.L, haystack), (Ty.L, needle), (Ty.L, e.tid)],
                    ty=Ty.W,
                ))

            e.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))

    else:
        check.state(op.kind is None)
        rc = check.not_none(b.call(
            e.helper('ll_contains_pure'), [(Ty.L, haystack), (Ty.L, needle), (Ty.L, e.tid)], ty=Ty.W))
        e.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))

    return b.cmp('ceqw' if op.negate else 'cnew', rc, 0, ty=Ty.W)


@lowers(ContainsListInt)
def _contains_list_int(e: Emitter, op: ContainsListInt) -> MirValue | None:
    b = e.b
    rc = check.not_none(b.call(
        e.helper('ll_contains_list_int'),
        [(Ty.L, e.obj(op.args[1])), (Ty.L, e.val(op.args[0])), (Ty.L, e.tstate)],
        ty=Ty.W,
    ))
    e.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))
    return b.cmp('ceqw' if op.negate else 'cnew', rc, 0, ty=Ty.W)


@lowers(ContainsSetInt)
def _contains_set_int(e: Emitter, op: ContainsSetInt) -> MirValue | None:
    b = e.b
    haystack = e.obj(op.args[1])
    k = e.val(op.args[0])
    if e.inline_fast:
        fast_rc = check.not_none(emit_inline(
            _ll_set_probe0_i64_inline,
            b,
            {'PyMutex_Unlock': e.address('PyMutex_Unlock')},
            [
                (haystack, _LL_MTYPES['ptr']),
                (k, _LL_MTYPES['i64']),
                (MirConst(1 if op.frozen else 0), _LL_MTYPES['i32']),
                (e.tid, _LL_MTYPES['u64']),
            ],
            arch=e.arch,
            label_prefix=e.cont(),
        ))
        fast_blk = check.not_none(b.cur_block).label
        done, slow = e.cont(), e.cont(cold=True)
        b.jnz(b.cmp('csgew', fast_rc, 0, ty=Ty.W), done, slow)
        b.block(slow, cold=True)
        slow_rc = check.not_none(b.call(
            e.helper('ll_contains_set_int'),
            [(Ty.L, haystack), (Ty.L, k), (Ty.L, e.tid)],
            ty=Ty.W,
        ))
        e.must(b.cmp('csgew', slow_rc, 0, ty=Ty.W), check.not_none(op.state))
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        rc = b.tmp()
        b.emit(MirPhi(rc, Ty.W, ((fast_blk, fast_rc), (slow_blk, slow_rc))))
    else:
        rc = check.not_none(b.call(
            e.helper('ll_contains_set_int'),
            [(Ty.L, haystack), (Ty.L, k), (Ty.L, e.tid)],
            ty=Ty.W,
        ))
        e.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))

    return b.cmp('ceqw' if op.negate else 'cnew', rc, 0, ty=Ty.W)


@lowers(ContainsDictInt)
def _contains_dict_int(e: Emitter, op: ContainsDictInt) -> MirValue | None:
    b = e.b
    haystack = e.obj(op.args[1])
    k = e.val(op.args[0])
    dict_cls: type = frozendict if op.frozen else dict
    if e.inline_fast:
        fast_rc = check.not_none(emit_inline(
            _ll_dict_probe0_i64_contains_inline,
            b,
            {},
            [(haystack, _LL_MTYPES['ptr']), (k, _LL_MTYPES['i64']), (e.tid, _LL_MTYPES['u64'])],
            arch=e.arch,
            label_prefix=e.cont(),
            exact=_exact(dict_obj=dict_cls),
        ))
        fast_blk = check.not_none(b.cur_block).label
        done, slow = e.cont(), e.cont(cold=True)
        b.jnz(b.cmp('csgew', fast_rc, 0, ty=Ty.W), done, slow)
        b.block(slow, cold=True)
        slow_rc = check.not_none(b.call(
            e.helper('ll_contains_dict_int'),
            [(Ty.L, haystack), (Ty.L, k), (Ty.L, e.tid)],
            ty=Ty.W,
        ))
        e.must(b.cmp('csgew', slow_rc, 0, ty=Ty.W), check.not_none(op.state))
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        rc = b.tmp()
        b.emit(MirPhi(rc, Ty.W, ((fast_blk, fast_rc), (slow_blk, slow_rc))))
    else:
        rc = check.not_none(b.call(
            e.helper('ll_contains_dict_int'),
            [(Ty.L, haystack), (Ty.L, k), (Ty.L, e.tid)],
            ty=Ty.W,
        ))
        e.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))

    return b.cmp('ceqw' if op.negate else 'cnew', rc, 0, ty=Ty.W)


@lowers(Item)
def _item(e: Emitter, op: Item) -> MirValue | None:
    b = e.b
    obj, idx = e.obj(op.args[0]), e.val(op.args[1])
    if op.kind is tuple:
        item = check.not_none(emit_inline(
            _ll_tuple_item_inline,
            b,
            {},
            [(obj, _LL_MTYPES['ptr']), (idx, _LL_MTYPES['i64'])],
            arch=e.arch,
            label_prefix=e.cont(),
        ))
        e.must(b.cmp('cnel', item, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(item) if op.borrowed else b.sr_new(item)

    if op.kind is str:
        # Inline compact 1/2/4-byte fast path: 0 <= idx < length and ch < 128 -> immortal ASCII singleton.
        fast_item = check.not_none(emit_inline(
            _ll_str_item_fast_inline,
            b,
            {},
            [(obj, _LL_MTYPES['ptr']), (idx, _LL_MTYPES['i64'])],
            arch=e.arch,
            label_prefix=e.cont(),
        ))
        fast_sr = b.or_(fast_item, _OBJ.stackref_tag_refcnt)
        fast_blk = check.not_none(b.cur_block).label
        done, slow = e.cont(), e.cont(cold=True)
        b.jnz_nonnull(fast_item, done, slow)
        b.block(slow, cold=True)
        item = check.not_none(b.call(e.helper('paal_str_item'), [(Ty.L, obj), (Ty.L, idx)], ty=Ty.L))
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
            e.helper('ll_list_item'), [(Ty.L, obj), (Ty.L, idx), (Ty.L, e.tid)], ty=Ty.L))
        e.must(b.cmp('cnel', item, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(item)

    list_fast_sr = check.not_none(emit_inline(
        _ll_list_item_fast_inline,
        b,
        {},
        [
            (obj, _LL_MTYPES['ptr']),
            (idx, _LL_MTYPES['i64']),
            (e.tid, _LL_MTYPES['u64']),
        ],
        arch=e.arch,
        label_prefix=e.cont(),
    ))
    fast_blk = check.not_none(b.cur_block).label
    done, slow = e.cont(), e.cont(cold=True)
    b.jnz(b.cmp('cnel', list_fast_sr, _OBJ.stackref_null, ty=Ty.W), done, slow)
    b.block(slow, cold=True)
    item = check.not_none(b.call(
        e.helper('ll_list_item'), [(Ty.L, obj), (Ty.L, idx), (Ty.L, e.tid)], ty=Ty.L))
    e.must(b.cmp('cnel', item, 0, ty=Ty.W), check.not_none(op.state))
    slow_sr = b.sr_steal(item)
    slow_blk = check.not_none(b.cur_block).label
    b.jmp(done)
    b.block(done)
    out = b.tmp()
    b.emit(MirPhi(out, Ty.L, ((fast_blk, list_fast_sr), (slow_blk, slow_sr))))
    return out


@lowers(BytesItem)
def _bytes_item(e: Emitter, op: BytesItem) -> MirValue | None:
    b = e.b
    val = check.not_none(emit_inline(
        _ll_bytes_item_inline,
        b,
        {},
        [(e.obj(op.args[0]), _LL_MTYPES['ptr']), (e.val(op.args[1]), _LL_MTYPES['i64'])],
        arch=e.arch,
        label_prefix=e.cont(),
    ))
    e.must(b.cmp('csgel', val, 0, ty=Ty.W), check.not_none(op.state))
    return val


@lowers(ByteArrayItem)
def _bytearray_item(e: Emitter, op: ByteArrayItem) -> MirValue | None:
    b = e.b
    ba, idx = e.obj(op.args[0]), e.val(op.args[1])
    state = check.not_none(op.state)
    if not e.inline_fast:
        val = check.not_none(b.call(e.helper('ll_bytearray_item'), [(Ty.L, ba), (Ty.L, idx)], ty=Ty.L))
        e.must(b.cmp('csgel', val, 0, ty=Ty.W), state)
        return val

    fast = check.not_none(emit_inline(
        _ll_bytearray_item_inline,
        b,
        {'PyMutex_Unlock': e.address('PyMutex_Unlock')},
        [(ba, _LL_MTYPES['ptr']), (idx, _LL_MTYPES['i64']), (e.tid, _LL_MTYPES['u64'])],
        arch=e.arch,
        label_prefix=e.cont(),
    ))
    fast_blk = check.not_none(b.cur_block).label
    done, slow_or_oob, contended = e.cont(), e.cont(cold=True), e.cont(cold=True)
    b.jnz(b.cmp('csgel', fast, 0, ty=Ty.W), done, slow_or_oob)
    b.block(slow_or_oob, cold=True)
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
            e.helper('ll_bytearray_store'), [(Ty.L, ba), (Ty.L, idx), (Ty.L, val)], ty=Ty.W))
        e.must(ok, state)
        return None

    rc = check.not_none(emit_inline(
        _ll_bytearray_store_inline,
        b,
        {'PyMutex_Unlock': e.address('PyMutex_Unlock')},
        [
            (ba, _LL_MTYPES['ptr']),
            (idx, _LL_MTYPES['i64']),
            (val, _LL_MTYPES['i64']),
            (e.tid, _LL_MTYPES['u64']),
        ],
        arch=e.arch,
        label_prefix=e.cont(),
    ))
    done, slow_or_oob, contended = e.cont(), e.cont(cold=True), e.cont(cold=True)
    b.jnz(b.cmp('csgtw', rc, 0, ty=Ty.W), done, slow_or_oob)
    b.block(slow_or_oob, cold=True)
    b.jnz(b.cmp('ceqw', rc, -2, ty=Ty.W), contended, e.leave(state))
    b.block(contended, cold=True)
    ok = check.not_none(b.call(
        e.helper('ll_bytearray_store'), [(Ty.L, ba), (Ty.L, idx), (Ty.L, val)], ty=Ty.W))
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


@lowers(StrRepeat)
def _str_repeat(e: Emitter, op: StrRepeat) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('ll_str_repeat'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.val(op.args[1]))],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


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


_ARR = array_layout()
_COMPACT_INT_LIMIT = _LONG['compact_value_limit']


def _emit_array_uncontended(
        e: Emitter,
        arr: MirValue,
        ok_lbl: str,
        fail_lbl: str,
) -> None:
    """
    Free-threaded uncontended check for `array.array`: unlocked AND either single-threaded
    (`interp->threads.head == paal_st_head`) OR thread-unique (`ob_tid == tid`, `ob_ref_local == 1`,
    `ob_ref_shared == 0`).
    """

    b = e.b
    chk_st, chk_hd, chk_uniq, chk_loc, chk_sh = e.cont(), e.cont(), e.cont(), e.cont(), e.cont()
    mtx = b.load(b.add(arr, _LL['ob_mutex_offset']), ty=Ty.W, op='loadub', atomic='relaxed')
    b.jnz(b.cmp('ceqw', mtx, 0, ty=Ty.W), chk_st, fail_lbl)
    b.block(chk_st)
    st = b.load(MirConst(_LL['st_head_addr']), ty=Ty.L, op='ldarl')
    b.jnz(b.cmp('cnel', st, 0, ty=Ty.W), chk_hd, chk_uniq)
    b.block(chk_hd)
    hd = b.load(MirConst(_LL['interp_threads_head_addr']), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', hd, st, ty=Ty.W), ok_lbl, chk_uniq)
    b.block(chk_uniq)
    tid = b.load(b.add(arr, _OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', tid, e.tid, ty=Ty.W), chk_loc, fail_lbl)
    b.block(chk_loc)
    loc = b.load_u32(b.add(arr, _OBJ.ob_ref_local_offset), atomic='relaxed')
    b.jnz(b.cmp('ceqw', loc, 1, ty=Ty.W), chk_sh, fail_lbl)
    b.block(chk_sh)
    sh = b.load(b.add(arr, _OBJ.ob_ref_shared_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', sh, 0, ty=Ty.W), ok_lbl, fail_lbl)


def _emit_array_slow_guard(
        e: Emitter,
        state: FrameState,
        arr: MirValue | None = None,
        *,
        check_type: bool = False,
) -> None:
    """
    Validate `ob_type == array.array` when `check_type` is set (leaving cleanly on mismatch), and if any
    loop-scoped array lock is currently held, leave/resume cleanly instead of calling blocking C helpers.
    """

    if check_type and arr is not None:
        tp = e.b.load(e.b.add(arr, _OBJ.ob_type_offset), ty=Ty.L)
        e.must(e.b.cmp('ceql', tp, id(array.array), ty=Ty.W), state)
    if e.array_cache_count > 0:
        e.emit_clear_array_cache(0, e.array_cache_count)
    if e.array_lock_count <= 0:
        return
    b = e.b
    go_leave, go_call = e.cont(cold=True), e.cont(cold=True)
    b.jnz_nonnull(e.emit_has_any_array_lock(), go_leave, go_call)
    b.block(go_leave, cold=True)
    e.emit_leave_or_resume(state)
    b.block(go_call, cold=True)


def _emit_array_tc_match(
        e: Emitter,
        arr: MirValue,
        fmt: str,
        ok_lbl: str,
        fail_lbl: str,
) -> None:
    """Branch to `ok_lbl` iff `arr->ob_descr->typecode` matches single exact format `fmt` (`'i'|'I'|'q'|'B'|'d'`)."""

    b = e.b
    descr = b.load(b.add(arr, _ARR.ob_descr_offset), ty=Ty.L)
    tc = b.load(b.add(descr, _ARR.descr_typecode_offset), ty=Ty.W, op='loadub')
    if fmt == 'q' and _ARR.sizeof_c_long == 8:
        chk_l = e.cont()
        b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), ok_lbl, chk_l)
        b.block(chk_l)
        b.jnz(b.cmp('ceqw', tc, ord('l'), ty=Ty.W), ok_lbl, fail_lbl)
    else:
        b.jnz(b.cmp('ceqw', tc, ord(fmt), ty=Ty.W), ok_lbl, fail_lbl)


def _emit_array_acquire_inline(
        e: Emitter,
        arr: MirValue,
        slow_lbl: str,
) -> MirValue | None:
    """
    Enter a single non-hoisted array access safely under free-threaded CPython:
    - Fast path: uncontended (`st_head != 0` or thread-unique) -> `did_lock = 0`
    - Alias path: `arr` already locked by an enclosing loop `lock_slot` -> `did_lock = 0`
    - MT path: non-blocking `casb(ob_mutex, 0 -> 1)` -> `did_lock = 1` (else jump to `slow_lbl` unlocked)
    Returns `did_lock` (`Ty.W`), or `None` if `PyMutex_Unlock` is unavailable (uncontended-only fallback).
    """

    b = e.b
    if not e.can_resolve_helper('PyMutex_Unlock'):
        body_lbl = e.cont()
        _emit_array_uncontended(e, arr, body_lbl, slow_lbl)
        b.block(body_lbl)
        return None

    if e.can_resolve_helper('ll_acquire_array_inline'):
        chk_hd, try_lock, unlocked_ok, body_lbl = e.cont(), e.cont(cold=True), e.cont(), e.cont()
        st = b.load(MirConst(_LL['st_head_addr']), ty=Ty.L, op='ldarl')
        b.jnz(b.cmp('cnel', st, 0, ty=Ty.W), chk_hd, try_lock)
        b.block(chk_hd)
        hd = b.load(MirConst(_LL['interp_threads_head_addr']), ty=Ty.L, atomic='relaxed')
        b.jnz(b.cmp('ceql', hd, st, ty=Ty.W), unlocked_ok, try_lock)
        b.block(try_lock, cold=True)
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
    maddr = b.add(arr, _LL['ob_mutex_offset'])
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
    """
    Release inline `ob_mutex` acquired by `_emit_array_acquire_inline` when `did_lock != 0`, then jump to `next_lbl`.
    """

    b = e.b
    if did_lock is None:
        b.jmp(next_lbl)
        return
    rel, rel_slow = e.cont(cold=cold), e.cont(cold=True)
    b.jnz(did_lock, rel, next_lbl)
    b.block(rel, cold=cold)
    maddr = b.add(arr, _LL['ob_mutex_offset'])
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
    """
    Guard `arr` for `ArrayBuf`. Returns True if a loop-scoped `lock_slot` is active (caller must call
    `e.emit_unlock_array_slot(lock_slot)` on `fail_lbl` in case typecode/NULL checks fail after locking).
    """

    b = e.b
    use_lock = lock_slot >= 0 and lock_slot < e.array_lock_count
    if not use_lock:
        _emit_array_uncontended(e, arr, ok_lbl, fail_lbl)
        return False

    if e.can_resolve_helper('ll_lock_array_slot'):
        chk_hd, try_lock = e.cont(), e.cont(cold=True)
        st = b.load(MirConst(_LL['st_head_addr']), ty=Ty.L, op='ldarl')
        b.jnz(b.cmp('cnel', st, 0, ty=Ty.W), chk_hd, try_lock)
        b.block(chk_hd)
        hd = b.load(MirConst(_LL['interp_threads_head_addr']), ty=Ty.L, atomic='relaxed')
        b.jnz(b.cmp('ceql', hd, st, ty=Ty.W), ok_lbl, try_lock)
        b.block(try_lock, cold=True)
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
    maddr = b.add(arr, _LL['ob_mutex_offset'])
    b.jnz(b.casb(maddr, 0, 1), got_lock, fail_lbl)
    b.block(got_lock)
    b.store(arr, e.array_lock_slot(lock_slot), ty=Ty.L)
    b.jmp(ok_lbl)
    return True


@lowers(ArrayUnlock)
def _array_unlock(e: Emitter, op: ArrayUnlock) -> MirValue | None:
    e.emit_unlock_array_slot(op.slot)
    return None


@lowers(ArrayCacheLoad)
def _array_cache_load(e: Emitter, op: ArrayCacheLoad) -> MirValue | None:
    if not _ARR.valid or e.array_cache_count <= 0 or not e.can_resolve_helper('ll_array_cache_load_batch'):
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
            (Ty.L, e.tstate),
            (Ty.L, e.tid),
        ],
        ty=None,
    )
    return None


@lowers(ArrayCacheSuspend)
def _array_cache_suspend(e: Emitter, op: ArrayCacheSuspend) -> MirValue | None:
    e.emit_clear_array_cache(op.lo, op.count)
    return None


@lowers(ArrayBuf)
def _array_buf(e: Emitter, op: ArrayBuf) -> MirValue | None:
    b = e.b
    if op.typecode == 'ba':
        if not _BA.valid:
            return b.copy(0)

        ba = e.obj(op.args[0])
        ba_fail_unlocked = e.cont(cold=True)
        if op.check_type:
            type_ok = e.cont()
            tp = b.load(b.add(ba, _OBJ.ob_type_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', tp, id(bytearray), ty=Ty.W), type_ok, ba_fail_unlocked)
            b.block(type_ok)

        ok_lbl, fail_locked, done = e.cont(), e.cont(cold=True), e.cont()
        use_lock = _emit_array_buf_guard(e, ba, op.lock_slot, ok_lbl, ba_fail_unlocked)

        b.block(ok_lbl)
        buf = b.load(b.add(ba, _BA.ob_start_offset), ty=Ty.L)
        b.jnz_nonnull(buf, done, fail_locked if use_lock else ba_fail_unlocked)

        if use_lock:
            b.block(fail_locked, cold=True)
            if e.can_resolve_helper('ll_unlock_array_slots'):
                b.call(
                    e.helper('ll_unlock_array_slots'),
                    [(Ty.L, e.array_lock_slot(op.lock_slot)), (Ty.L, MirConst(1))],
                    ty=None,
                )
            else:
                e.emit_unlock_array_slot(op.lock_slot)
            b.jmp(ba_fail_unlocked)

        b.block(ba_fail_unlocked, cold=True)
        zero = b.copy(0)
        b.jmp(done)

        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((ok_lbl, buf), (ba_fail_unlocked, zero))))
        return out

    if not _ARR.valid or op.typecode not in ('d', 'i') or (op.typecode == 'i' and _ARR.sizeof_c_int != 4):
        return b.copy(0)

    arr = e.obj(op.args[0])
    fail_unlocked: str | None = None
    if op.check_type:
        type_ok = e.cont()
        fail_unlocked = e.cont(cold=True)
        tp = b.load(b.add(arr, _OBJ.ob_type_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', tp, id(array.array), ty=Ty.W), type_ok, fail_unlocked)
        b.block(type_ok)

    if op.typecode == 'i' and op.fmt in ('i', 'I', 'q', 'B') and (op.fmt != 'q' or _ARR.sizeof_c_long_long == 8):
        # Single-format specialized `ArrayBuf`: verify immutable typecode before locking, then load `ob_item`.
        if fail_unlocked is None:
            fail_unlocked = e.cont(cold=True)
        lock_lbl, ok_lbl, fail_locked, done = e.cont(), e.cont(), e.cont(cold=True), e.cont()
        _emit_array_tc_match(e, arr, op.fmt, lock_lbl, fail_unlocked)
        b.block(lock_lbl)
        use_lock = _emit_array_buf_guard(e, arr, op.lock_slot, ok_lbl, fail_unlocked)
        b.block(ok_lbl)
        buf = b.load(b.add(arr, _ARR.ob_item_offset), ty=Ty.L)
        b.jnz_nonnull(buf, done, fail_locked if use_lock else fail_unlocked)
        if use_lock:
            b.block(fail_locked, cold=True)
            if e.can_resolve_helper('ll_unlock_array_slots'):
                b.call(
                    e.helper('ll_unlock_array_slots'),
                    [(Ty.L, e.array_lock_slot(op.lock_slot)), (Ty.L, MirConst(1))],
                    ty=None,
                )
            else:
                e.emit_unlock_array_slot(op.lock_slot)
            b.jmp(fail_unlocked)
        b.block(fail_unlocked, cold=True)
        zero = b.copy(0)
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((ok_lbl, buf), (fail_unlocked, zero))))
        return out

    if op.typecode == 'i' and _ARR.sizeof_c_long_long == 8:
        # 2-bit low tag on returned buffer pointer (`ob_item` is >= 8-byte aligned when non-NULL; NULL yields 0):
        # 0 = 'i' (int32), 1 = 'q'/'l' (int64), 2 = 'I' (uint32), 3 = 'B' (uint8).
        chk_tc, chk_q, chk_l, chk_i, chk_u8 = e.cont(), e.cont(), e.cont(), e.cont(), e.cont()
        ok_u32, tag_u32, ok_q, tag_q, ok_i, tag_i, ok_u8, tag_u8, fail_lbl, done = (
            e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont(),
        )
        use_lock = _emit_array_buf_guard(e, arr, op.lock_slot, chk_tc, fail_lbl)
        b.block(chk_tc)
        descr = b.load(b.add(arr, _ARR.ob_descr_offset), ty=Ty.L)
        tc = b.load(b.add(descr, _ARR.descr_typecode_offset), ty=Ty.W, op='loadub')
        b.jnz(b.cmp('ceqw', tc, ord('I'), ty=Ty.W), ok_u32, chk_q)
        b.block(chk_q)
        if _ARR.sizeof_c_long == 8:
            b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), ok_q, chk_l)
            b.block(chk_l)
            b.jnz(b.cmp('ceqw', tc, ord('l'), ty=Ty.W), ok_q, chk_i)
        else:
            b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), ok_q, chk_i)
        b.block(chk_i)
        b.jnz(b.cmp('ceqw', tc, ord('i'), ty=Ty.W), ok_i, chk_u8)
        b.block(chk_u8)
        b.jnz(b.cmp('ceqw', tc, ord('B'), ty=Ty.W), ok_u8, fail_lbl)

        b.block(ok_i)
        buf_i = b.load(b.add(arr, _ARR.ob_item_offset), ty=Ty.L)
        b.jnz_nonnull(buf_i, tag_i, fail_lbl)
        b.block(tag_i)
        b.jmp(done)

        b.block(ok_q)
        raw_q = b.load(b.add(arr, _ARR.ob_item_offset), ty=Ty.L)
        b.jnz_nonnull(raw_q, tag_q, fail_lbl)
        b.block(tag_q)
        buf_q = b.or_(raw_q, 1)
        b.jmp(done)

        b.block(ok_u32)
        raw_u32 = b.load(b.add(arr, _ARR.ob_item_offset), ty=Ty.L)
        b.jnz_nonnull(raw_u32, tag_u32, fail_lbl)
        b.block(tag_u32)
        buf_u32 = b.or_(raw_u32, 2)
        b.jmp(done)

        b.block(ok_u8)
        raw_u8 = b.load(b.add(arr, _ARR.ob_item_offset), ty=Ty.L)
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
        phi_in_i: list[tuple[str, MirValue]] = [
            (tag_i, buf_i), (tag_q, buf_q), (tag_u32, buf_u32), (tag_u8, buf_u8), (fail_end, zero),
        ]
        if fail_unlocked is not None:
            b.block(fail_unlocked, cold=True)
            zero_u = b.copy(0)
            b.jmp(done)
            phi_in_i.append((fail_unlocked, zero_u))
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, tuple(phi_in_i)))
        return out

    chk_tc, ok_lbl, tag_ok, fail_lbl, done = e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont()
    use_lock = _emit_array_buf_guard(e, arr, op.lock_slot, chk_tc, fail_lbl)
    b.block(chk_tc)
    descr = b.load(b.add(arr, _ARR.ob_descr_offset), ty=Ty.L)
    tc = b.load(b.add(descr, _ARR.descr_typecode_offset), ty=Ty.W, op='loadub')
    b.jnz(b.cmp('ceqw', tc, ord(op.typecode), ty=Ty.W), ok_lbl, fail_lbl)
    b.block(ok_lbl)
    buf = b.load(b.add(arr, _ARR.ob_item_offset), ty=Ty.L)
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
    is_ba = isinstance(op.args[1], ArrayBuf) and op.args[1].typecode == 'ba'
    if is_ba:
        if not _BA.valid:
            return b.copy(0)
        size_off = _BA.ob_size_offset
    else:
        if not _ARR.valid:
            return b.copy(0)
        size_off = _ARR.ob_size_offset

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


@lowers(ArrayDoubleItem)
def _array_double_item(e: Emitter, op: ArrayDoubleItem) -> MirValue | None:
    b = e.b
    arr = e.obj(op.args[0])
    idx = e.val(op.args[1])
    state = check.not_none(op.state)

    if (
            _ARR.valid and
            op.cache_slot >= 0 and
            op.cache_slot < e.array_cache_count and
            e.can_resolve_helper('ll_array_cache_slow_get_double')
    ):
        slot_p = e.array_cache_slot(op.cache_slot)
        cbuf = b.load(slot_p, ty=Ty.L)
        ceff_len = b.load(b.add(slot_p, 8), ty=Ty.L)
        fast, slow, done = e.cont(), e.cont(cold=True), e.cont()
        b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), fast, slow)
        b.block(fast)
        fval = b.load(b.add(cbuf, b.shl(idx, 3)), ty=Ty.D)
        b.jmp(done)
        b.block(slow, cold=True)
        _emit_array_slow_guard(e, state)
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

    if _ARR.valid and len(op.args) == 4:
        buf = e.val(op.args[2])
        eff_len = e.val(op.args[3])
        fast, slow, done = e.cont(), e.cont(cold=True), e.cont()
        b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
        b.block(fast)
        fval = b.load(b.add(buf, b.shl(idx, 3)), ty=Ty.D)
        b.jmp(done)
        b.block(slow, cold=True)
        _emit_array_slow_guard(e, state, arr, check_type=op.check_type)
        ok = check.not_none(b.call(
            e.helper('paal_array_get_double'),
            [(Ty.L, arr), (Ty.L, idx), (Ty.L, e.scratch)],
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

    if op.check_type:
        tp = b.load(b.add(arr, _OBJ.ob_type_offset), ty=Ty.L)
        e.must(b.cmp('ceql', tp, id(array.array), ty=Ty.W), state)

    if _ARR.valid:
        chk_b, fast, ok_done, fail_unlock, slow, done = (
            e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont(cold=True), e.cont(),
        )
        did_lock = _emit_array_acquire_inline(e, arr, slow)
        _emit_array_tc_match(e, arr, 'd', chk_b, fail_unlock)
        b.block(chk_b)
        n = b.load(b.add(arr, _ARR.ob_size_offset), ty=Ty.L)
        b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), fast, fail_unlock)
        b.block(fast)
        buf = b.load(b.add(arr, _ARR.ob_item_offset), ty=Ty.L)
        fval = b.load(b.add(buf, b.shl(idx, 3)), ty=Ty.D)
        _emit_array_release_inline(e, arr, did_lock, ok_done)
        b.block(ok_done)
        b.jmp(done)
        b.block(fail_unlock, cold=True)
        _emit_array_release_inline(e, arr, did_lock, slow, cold=True)
        b.block(slow, cold=True)
        _emit_array_slow_guard(e, state)
        ok = check.not_none(b.call(
            e.helper('paal_array_get_double'),
            [(Ty.L, arr), (Ty.L, idx), (Ty.L, e.scratch)],
            ty=Ty.W,
        ))
        e.must(ok, state)
        sval = b.load(e.scratch, ty=Ty.D)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.D, ((ok_done, fval), (slow_blk, sval))))
        return out

    _emit_array_slow_guard(e, state)
    ok = check.not_none(b.call(
        e.helper('paal_array_get_double'),
        [(Ty.L, arr), (Ty.L, idx), (Ty.L, e.scratch)],
        ty=Ty.W,
    ))
    e.must(ok, state)
    return b.load(e.scratch, ty=Ty.D)


@lowers(StoreArrayDouble)
def _store_array_double(e: Emitter, op: StoreArrayDouble) -> MirValue | None:
    b = e.b
    arr = e.obj(op.args[0])
    idx = e.val(op.args[1])
    val = e.val(op.args[2])
    state = check.not_none(op.state)

    if (
            _ARR.valid and op.cache_slot >= 0 and op.cache_slot < e.array_cache_count and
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
        _emit_array_slow_guard(e, state)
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

    if _ARR.valid and len(op.args) == 5:
        buf = e.val(op.args[3])
        eff_len = e.val(op.args[4])
        fast, slow, done = e.cont(), e.cont(cold=True), e.cont()
        b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
        b.block(fast)
        b.store(val, b.add(buf, b.shl(idx, 3)), ty=Ty.D)
        b.jmp(done)
        b.block(slow, cold=True)
        _emit_array_slow_guard(e, state, arr, check_type=op.check_type)
        ok = check.not_none(b.call(
            e.helper('paal_array_set_double'),
            [(Ty.L, arr), (Ty.L, idx), (Ty.D, val)],
            ty=Ty.W,
        ))
        e.must(ok, state)
        b.jmp(done)
        b.block(done)
        return None

    if op.check_type:
        tp = b.load(b.add(arr, _OBJ.ob_type_offset), ty=Ty.L)
        e.must(b.cmp('ceql', tp, id(array.array), ty=Ty.W), state)

    if _ARR.valid:
        chk_b, fast, fail_unlock, slow, done = e.cont(), e.cont(), e.cont(cold=True), e.cont(cold=True), e.cont()
        did_lock = _emit_array_acquire_inline(e, arr, slow)
        _emit_array_tc_match(e, arr, 'd', chk_b, fail_unlock)
        b.block(chk_b)
        n = b.load(b.add(arr, _ARR.ob_size_offset), ty=Ty.L)
        b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), fast, fail_unlock)
        b.block(fast)
        buf = b.load(b.add(arr, _ARR.ob_item_offset), ty=Ty.L)
        b.store(val, b.add(buf, b.shl(idx, 3)), ty=Ty.D)
        _emit_array_release_inline(e, arr, did_lock, done)
        b.block(fail_unlock, cold=True)
        _emit_array_release_inline(e, arr, did_lock, slow, cold=True)
        b.block(slow, cold=True)
        _emit_array_slow_guard(e, state)
        ok = check.not_none(b.call(
            e.helper('paal_array_set_double'),
            [(Ty.L, arr), (Ty.L, idx), (Ty.D, val)],
            ty=Ty.W,
        ))
        e.must(ok, state)
        b.jmp(done)
        b.block(done)
        return None

    _emit_array_slow_guard(e, state)
    ok = check.not_none(b.call(
        e.helper('paal_array_set_double'),
        [(Ty.L, arr), (Ty.L, idx), (Ty.D, val)],
        ty=Ty.W,
    ))
    e.must(ok, state)
    return None


@lowers(ArrayIntItem)
def _array_int_item(e: Emitter, op: ArrayIntItem) -> MirValue | None:
    b = e.b
    arr = e.obj(op.args[0])
    idx = e.val(op.args[1])
    state = check.not_none(op.state)
    fmt = op.fmt if op.fmt in ('i', 'I', 'q', 'B') and (op.fmt != 'q' or _ARR.sizeof_c_long_long == 8) else ''

    if (
            _ARR.valid and _ARR.sizeof_c_int == 4 and op.cache_slot >= 0 and
            op.cache_slot < e.array_cache_count and fmt and
            e.can_resolve_helper('ll_array_cache_slow_get_int')
    ):
        slot_p = e.array_cache_slot(op.cache_slot)
        cbuf = b.load(slot_p, ty=Ty.L)
        ceff_len = b.load(b.add(slot_p, 8), ty=Ty.L)
        fast, slow, done = e.cont(), e.cont(cold=True), e.cont()
        b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), fast, slow)
        b.block(fast)
        if fmt == 'I':
            ival = b.load(b.add(cbuf, b.shl(idx, 2)), ty=Ty.L, op='loaduw')
            b.jmp(done)
        elif fmt == 'i':
            ival = b.load(b.add(cbuf, b.shl(idx, 2)), ty=Ty.L, op='loadsw')
            b.jmp(done)
        elif fmt == 'B':
            ival = b.load(b.add(cbuf, idx), ty=Ty.L, op='loadub')
            b.jmp(done)
        else:  # 'q'
            ival = b.load(b.add(cbuf, b.shl(idx, 3)), ty=Ty.L)
            b.jnz(
                b.cmp('ceql', b.sar(b.shl(ival, 4, ty=Ty.L), 4, ty=Ty.L), ival, ty=Ty.W),
                done,
                slow,
            )
        b.block(slow, cold=True)
        _emit_array_slow_guard(e, state)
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

    if _ARR.valid and _ARR.sizeof_c_int == 4 and len(op.args) == 4:
        buf = e.val(op.args[2])
        eff_len = e.val(op.args[3])
        if fmt:
            fast, slow, done = e.cont(), e.cont(cold=True), e.cont()
            b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
            b.block(fast)
            if fmt == 'I':
                ival = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loaduw')
                b.jmp(done)
            elif fmt == 'i':
                ival = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loadsw')
                b.jmp(done)
            elif fmt == 'B':
                ival = b.load(b.add(buf, idx), ty=Ty.L, op='loadub')
                b.jmp(done)
            else:  # 'q'
                ival = b.load(b.add(buf, b.shl(idx, 3)), ty=Ty.L)
                b.jnz(
                    b.cmp('ceql', b.sar(b.shl(ival, 4, ty=Ty.L), 4, ty=Ty.L), ival, ty=Ty.W),
                    done,
                    slow,
                )
            b.block(slow, cold=True)
            _emit_array_slow_guard(e, state, arr, check_type=op.check_type)
            ok = check.not_none(b.call(
                e.helper('paal_array_get_int'),
                [(Ty.L, arr), (Ty.L, idx), (Ty.L, e.scratch)],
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

        if _ARR.sizeof_c_long_long == 8:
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
            ival_i = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loadsw')
            b.jmp(done)

            b.block(fast_q)
            base_q = b.and_(buf, -4)
            ival_q = b.load(b.add(base_q, b.shl(idx, 3)), ty=Ty.L)
            # Enforce Rep.INT s59 range ([-2**59, 2**59 - 1], matching `_check_s59`).
            b.jnz(
                b.cmp('ceql', b.sar(b.shl(ival_q, 4, ty=Ty.L), 4, ty=Ty.L), ival_q, ty=Ty.W),
                done,
                slow,
            )

            b.block(fast_u32)
            base_u32 = b.and_(buf, -4)
            ival_u32 = b.load(b.add(base_u32, b.shl(idx, 2)), ty=Ty.L, op='loaduw')
            b.jmp(done)

            b.block(fast_u8)
            base_u8 = b.and_(buf, -4)
            ival_u8 = b.load(b.add(base_u8, idx), ty=Ty.L, op='loadub')
            b.jmp(done)

            b.block(slow, cold=True)
            _emit_array_slow_guard(e, state, arr, check_type=op.check_type)
            ok = check.not_none(b.call(
                e.helper('paal_array_get_int'),
                [(Ty.L, arr), (Ty.L, idx), (Ty.L, e.scratch)],
                ty=Ty.W,
            ))
            e.must(ok, state)
            sval = b.load(e.scratch, ty=Ty.L)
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
        ival = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loadsw')
        b.jmp(done)
        b.block(slow, cold=True)
        _emit_array_slow_guard(e, state, arr, check_type=op.check_type)
        ok = check.not_none(b.call(
            e.helper('paal_array_get_int'),
            [(Ty.L, arr), (Ty.L, idx), (Ty.L, e.scratch)],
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

    if op.check_type:
        tp = b.load(b.add(arr, _OBJ.ob_type_offset), ty=Ty.L)
        e.must(b.cmp('ceql', tp, id(array.array), ty=Ty.W), state)

    if _ARR.valid and _ARR.sizeof_c_int == 4:
        if fmt:
            chk_tc, fast, ok_rel, ok_done, fail_unlock, slow, done = (
                e.cont(), e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont(cold=True), e.cont(),
            )
            did_lock = _emit_array_acquire_inline(e, arr, slow)
            n = b.load(b.add(arr, _ARR.ob_size_offset), ty=Ty.L)
            b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), chk_tc, fail_unlock)
            b.block(chk_tc)
            _emit_array_tc_match(e, arr, fmt, fast, fail_unlock)
            b.block(fast)
            buf = b.load(b.add(arr, _ARR.ob_item_offset), ty=Ty.L)
            if fmt == 'I':
                ival = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loaduw')
                b.jmp(ok_rel)
            elif fmt == 'i':
                ival = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loadsw')
                b.jmp(ok_rel)
            elif fmt == 'B':
                ival = b.load(b.add(buf, idx), ty=Ty.L, op='loadub')
                b.jmp(ok_rel)
            else:  # 'q'
                ival = b.load(b.add(buf, b.shl(idx, 3)), ty=Ty.L)
                b.jnz(
                    b.cmp('ceql', b.sar(b.shl(ival, 4, ty=Ty.L), 4, ty=Ty.L), ival, ty=Ty.W),
                    ok_rel,
                    fail_unlock,
                )
            b.block(ok_rel)
            _emit_array_release_inline(e, arr, did_lock, ok_done)
            b.block(ok_done)
            b.jmp(done)
            b.block(fail_unlock, cold=True)
            _emit_array_release_inline(e, arr, did_lock, slow, cold=True)
            b.block(slow, cold=True)
            _emit_array_slow_guard(e, state)
            ok = check.not_none(b.call(
                e.helper('paal_array_get_int'),
                [(Ty.L, arr), (Ty.L, idx), (Ty.L, e.scratch)],
                ty=Ty.W,
            ))
            e.must(ok, state)
            sval = b.load(e.scratch, ty=Ty.L)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((ok_done, ival), (slow_blk, sval))))
            return out

        if _ARR.sizeof_c_long_long == 8:
            chk_tc, chk_q, chk_l, chk_u8, chk_i = (
                e.cont(), e.cont(), e.cont(), e.cont(), e.cont(),
            )
            fast_u32, fast_q, fast_u8, fast_i, ok_rel, ok_done, fail_unlock, slow, done = (
                e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(),
                e.cont(cold=True), e.cont(cold=True), e.cont(),
            )
            did_lock = _emit_array_acquire_inline(e, arr, slow)
            n = b.load(b.add(arr, _ARR.ob_size_offset), ty=Ty.L)
            b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), chk_tc, fail_unlock)
            b.block(chk_tc)
            buf = b.load(b.add(arr, _ARR.ob_item_offset), ty=Ty.L)
            descr = b.load(b.add(arr, _ARR.ob_descr_offset), ty=Ty.L)
            tc = b.load(b.add(descr, _ARR.descr_typecode_offset), ty=Ty.W, op='loadub')
            b.jnz(b.cmp('ceqw', tc, ord('I'), ty=Ty.W), fast_u32, chk_q)
            b.block(chk_q)
            if _ARR.sizeof_c_long == 8:
                b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), fast_q, chk_l)
                b.block(chk_l)
                b.jnz(b.cmp('ceqw', tc, ord('l'), ty=Ty.W), fast_q, chk_u8)
            else:
                b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), fast_q, chk_u8)
            b.block(chk_u8)
            b.jnz(b.cmp('ceqw', tc, ord('B'), ty=Ty.W), fast_u8, chk_i)
            b.block(chk_i)
            b.jnz(b.cmp('ceqw', tc, ord('i'), ty=Ty.W), fast_i, fail_unlock)

            b.block(fast_u32)
            ival_u32 = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loaduw')
            b.jmp(ok_rel)

            b.block(fast_q)
            ival_q = b.load(b.add(buf, b.shl(idx, 3)), ty=Ty.L)
            b.jnz(
                b.cmp('ceql', b.sar(b.shl(ival_q, 4, ty=Ty.L), 4, ty=Ty.L), ival_q, ty=Ty.W),
                ok_rel,
                fail_unlock,
            )

            b.block(fast_u8)
            ival_u8 = b.load(b.add(buf, idx), ty=Ty.L, op='loadub')
            b.jmp(ok_rel)

            b.block(fast_i)
            ival_i = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loadsw')
            b.jmp(ok_rel)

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
            _emit_array_slow_guard(e, state)
            ok = check.not_none(b.call(
                e.helper('paal_array_get_int'),
                [(Ty.L, arr), (Ty.L, idx), (Ty.L, e.scratch)],
                ty=Ty.W,
            ))
            e.must(ok, state)
            sval = b.load(e.scratch, ty=Ty.L)
            slow_blk = check.not_none(b.cur_block).label
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((ok_done, fast_val), (slow_blk, sval))))
            return out

        chk_b, fast, ok_done, fail_unlock, slow, done = (
            e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont(cold=True), e.cont(),
        )
        did_lock = _emit_array_acquire_inline(e, arr, slow)
        _emit_array_tc_match(e, arr, 'i', chk_b, fail_unlock)
        b.block(chk_b)
        n = b.load(b.add(arr, _ARR.ob_size_offset), ty=Ty.L)
        b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), fast, fail_unlock)
        b.block(fast)
        buf = b.load(b.add(arr, _ARR.ob_item_offset), ty=Ty.L)
        ival = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loadsw')
        _emit_array_release_inline(e, arr, did_lock, ok_done)
        b.block(ok_done)
        b.jmp(done)
        b.block(fail_unlock, cold=True)
        _emit_array_release_inline(e, arr, did_lock, slow, cold=True)
        b.block(slow, cold=True)
        _emit_array_slow_guard(e, state)
        ok = check.not_none(b.call(
            e.helper('paal_array_get_int'),
            [(Ty.L, arr), (Ty.L, idx), (Ty.L, e.scratch)],
            ty=Ty.W,
        ))
        e.must(ok, state)
        sval = b.load(e.scratch, ty=Ty.L)
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((ok_done, ival), (slow_blk, sval))))
        return out

    _emit_array_slow_guard(e, state)
    ok = check.not_none(b.call(
        e.helper('paal_array_get_int'),
        [(Ty.L, arr), (Ty.L, idx), (Ty.L, e.scratch)],
        ty=Ty.W,
    ))
    e.must(ok, state)
    return b.load(e.scratch, ty=Ty.L)


@lowers(StoreArrayInt)
def _store_array_int(e: Emitter, op: StoreArrayInt) -> MirValue | None:
    b = e.b
    arr = e.obj(op.args[0])
    idx = e.val(op.args[1])
    val = e.val(op.args[2])
    state = check.not_none(op.state)
    fmt = op.fmt if op.fmt in ('i', 'I', 'q', 'B') and (op.fmt != 'q' or _ARR.sizeof_c_long_long == 8) else ''

    fits_u8 = bool(op.val_fits & 1)
    fits_u32 = bool(op.val_fits & 2)
    fits_i32 = bool(op.val_fits & 4)

    if (
            _ARR.valid and _ARR.sizeof_c_int == 4 and op.cache_slot >= 0 and
            op.cache_slot < e.array_cache_count and fmt and
            e.can_resolve_helper('ll_array_cache_slow_set_int')
    ):
        slot_p = e.array_cache_slot(op.cache_slot)
        cbuf = b.load(slot_p, ty=Ty.L)
        ceff_len = b.load(b.add(slot_p, 8), ty=Ty.L)
        fast, slow, done = e.cont(), e.cont(cold=True), e.cont()
        if fmt == 'I':
            if fits_u32:
                b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), fast, slow)
            else:
                chk_r = e.cont()
                b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), chk_r, slow)
                b.block(chk_r)
                b.jnz(b.cmp('cultl', val, 0x100000000, ty=Ty.W), fast, slow)
            b.block(fast)
            b.store(val, b.add(cbuf, b.shl(idx, 2)), ty=Ty.W)
        elif fmt == 'i':
            if fits_i32:
                b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), fast, slow)
            else:
                chk_r = e.cont()
                b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), chk_r, slow)
                b.block(chk_r)
                b.jnz(b.cmp('cultl', b.add(val, 0x80000000), 0x100000000, ty=Ty.W), fast, slow)
            b.block(fast)
            b.store(val, b.add(cbuf, b.shl(idx, 2)), ty=Ty.W)
        elif fmt == 'B':
            if fits_u8:
                b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), fast, slow)
            else:
                chk_r = e.cont()
                b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), chk_r, slow)
                b.block(chk_r)
                b.jnz(b.cmp('cultl', val, 256, ty=Ty.W), fast, slow)
            b.block(fast)
            b.store(val, b.add(cbuf, idx), ty=Ty.W, op='storeb')
        else:  # 'q'
            b.jnz(b.cmp('cultl', idx, ceff_len, ty=Ty.W), fast, slow)
            b.block(fast)
            b.store(val, b.add(cbuf, b.shl(idx, 3)), ty=Ty.L)
        b.jmp(done)
        b.block(slow, cold=True)
        _emit_array_slow_guard(e, state)
        cls_v: MirValue = b.copy(id(op.owner_cls)) if op.owner_cls is not None else MirConst(0)
        ok = check.not_none(b.call(
            e.helper('ll_array_cache_slow_set_int'),
            [(Ty.L, arr), (Ty.L, MirConst(op.field_off)), (Ty.L, cls_v), (Ty.L, idx), (Ty.L, val), (Ty.L, e.tid)],
            ty=Ty.W,
        ))
        e.must(ok, state)
        b.jmp(done)
        b.block(done)
        return None

    if _ARR.valid and _ARR.sizeof_c_int == 4 and len(op.args) == 5:
        buf = e.val(op.args[3])
        eff_len = e.val(op.args[4])
        if fmt:
            fast, slow, done = e.cont(), e.cont(cold=True), e.cont()
            if fmt == 'I':
                if fits_u32:
                    b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
                else:
                    chk_r = e.cont()
                    b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), chk_r, slow)
                    b.block(chk_r)
                    b.jnz(b.cmp('cultl', val, 0x100000000, ty=Ty.W), fast, slow)
                b.block(fast)
                b.store(val, b.add(buf, b.shl(idx, 2)), ty=Ty.W)
            elif fmt == 'i':
                if fits_i32:
                    b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
                else:
                    chk_r = e.cont()
                    b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), chk_r, slow)
                    b.block(chk_r)
                    b.jnz(b.cmp('cultl', b.add(val, 0x80000000), 0x100000000, ty=Ty.W), fast, slow)
                b.block(fast)
                b.store(val, b.add(buf, b.shl(idx, 2)), ty=Ty.W)
            elif fmt == 'B':
                if fits_u8:
                    b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
                else:
                    chk_r = e.cont()
                    b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), chk_r, slow)
                    b.block(chk_r)
                    b.jnz(b.cmp('cultl', val, 256, ty=Ty.W), fast, slow)
                b.block(fast)
                b.store(val, b.add(buf, idx), ty=Ty.W, op='storeb')
            else:  # 'q'
                b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), fast, slow)
                b.block(fast)
                b.store(val, b.add(buf, b.shl(idx, 3)), ty=Ty.L)
            b.jmp(done)
            b.block(slow, cold=True)
            _emit_array_slow_guard(e, state, arr, check_type=op.check_type)
            ok = check.not_none(b.call(
                e.helper('paal_array_set_int'),
                [(Ty.L, arr), (Ty.L, idx), (Ty.L, val)],
                ty=Ty.W,
            ))
            e.must(ok, state)
            b.jmp(done)
            b.block(done)
            return None

        if _ARR.sizeof_c_long_long == 8:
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
                b.jnz(b.cmp('cultl', b.add(val, 0x80000000), 0x100000000, ty=Ty.W), fast_i, slow)
            b.block(fast_i)
            b.store(val, b.add(buf, b.shl(idx, 2)), ty=Ty.W)
            b.jmp(done)

            b.block(fast_q)
            base_q = b.and_(buf, -4)
            b.store(val, b.add(base_q, b.shl(idx, 3)), ty=Ty.L)
            b.jmp(done)

            if not fits_u32:
                b.block(chk_ru32)
                b.jnz(b.cmp('cultl', val, 0x100000000, ty=Ty.W), fast_u32, slow)
            b.block(fast_u32)
            base_u32 = b.and_(buf, -4)
            b.store(val, b.add(base_u32, b.shl(idx, 2)), ty=Ty.W)
            b.jmp(done)

            if not fits_u8:
                b.block(chk_ru8)
                b.jnz(b.cmp('cultl', val, 256, ty=Ty.W), fast_u8, slow)
            b.block(fast_u8)
            base_u8 = b.and_(buf, -4)
            b.store(val, b.add(base_u8, idx), ty=Ty.W, op='storeb')
            b.jmp(done)

            b.block(slow, cold=True)
            _emit_array_slow_guard(e, state, arr, check_type=op.check_type)
            ok = check.not_none(b.call(
                e.helper('paal_array_set_int'),
                [(Ty.L, arr), (Ty.L, idx), (Ty.L, val)],
                ty=Ty.W,
            ))
            e.must(ok, state)
            b.jmp(done)
            b.block(done)
            return None

        chk_r, fast, slow, done = e.cont(), e.cont(), e.cont(cold=True), e.cont()
        b.jnz(b.cmp('cultl', idx, eff_len, ty=Ty.W), chk_r, slow)
        b.block(chk_r)
        b.jnz(b.cmp('cultl', b.add(val, 0x80000000), 0x100000000, ty=Ty.W), fast, slow)
        b.block(fast)
        b.store(val, b.add(buf, b.shl(idx, 2)), ty=Ty.W)
        b.jmp(done)
        b.block(slow, cold=True)
        _emit_array_slow_guard(e, state, arr, check_type=op.check_type)
        ok = check.not_none(b.call(
            e.helper('paal_array_set_int'),
            [(Ty.L, arr), (Ty.L, idx), (Ty.L, val)],
            ty=Ty.W,
        ))
        e.must(ok, state)
        b.jmp(done)
        b.block(done)
        return None

    if op.check_type:
        tp = b.load(b.add(arr, _OBJ.ob_type_offset), ty=Ty.L)
        e.must(b.cmp('ceql', tp, id(array.array), ty=Ty.W), state)

    if _ARR.valid and _ARR.sizeof_c_int == 4:
        if fmt:
            chk_tc, fast, fail_unlock, slow, done = (
                e.cont(), e.cont(), e.cont(cold=True), e.cont(cold=True), e.cont(),
            )
            did_lock = _emit_array_acquire_inline(e, arr, slow)
            n = b.load(b.add(arr, _ARR.ob_size_offset), ty=Ty.L)
            b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), chk_tc, fail_unlock)
            b.block(chk_tc)
            need_chk = (
                (fmt == 'I' and not fits_u32) or
                (fmt == 'i' and not fits_i32) or
                (fmt == 'B' and not fits_u8)
            )
            if need_chk:
                chk_r = e.cont()
                _emit_array_tc_match(e, arr, fmt, chk_r, fail_unlock)
                b.block(chk_r)
                if fmt == 'I':
                    b.jnz(b.cmp('cultl', val, 0x100000000, ty=Ty.W), fast, fail_unlock)
                elif fmt == 'i':
                    b.jnz(b.cmp('cultl', b.add(val, 0x80000000), 0x100000000, ty=Ty.W), fast, fail_unlock)
                else:
                    b.jnz(b.cmp('cultl', val, 256, ty=Ty.W), fast, fail_unlock)
            else:
                _emit_array_tc_match(e, arr, fmt, fast, fail_unlock)
            b.block(fast)
            buf = b.load(b.add(arr, _ARR.ob_item_offset), ty=Ty.L)
            if fmt in ('I', 'i'):
                b.store(val, b.add(buf, b.shl(idx, 2)), ty=Ty.W)
            elif fmt == 'B':
                b.store(val, b.add(buf, idx), ty=Ty.W, op='storeb')
            else:  # 'q'
                b.store(val, b.add(buf, b.shl(idx, 3)), ty=Ty.L)
            _emit_array_release_inline(e, arr, did_lock, done)
            b.block(fail_unlock, cold=True)
            _emit_array_release_inline(e, arr, did_lock, slow, cold=True)
            b.block(slow, cold=True)
            _emit_array_slow_guard(e, state)
            ok = check.not_none(b.call(
                e.helper('paal_array_set_int'),
                [(Ty.L, arr), (Ty.L, idx), (Ty.L, val)],
                ty=Ty.W,
            ))
            e.must(ok, state)
            b.jmp(done)
            b.block(done)
            return None

        if _ARR.sizeof_c_long_long == 8:
            chk_tc, chk_q, chk_l, chk_u8, chk_i = (
                e.cont(), e.cont(), e.cont(), e.cont(), e.cont(),
            )
            chk_ru32, fast_u32, fast_q, chk_ru8, fast_u8, chk_ri, fast_i, ok_rel, fail_unlock, slow, done = (
                e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(),
                e.cont(cold=True), e.cont(cold=True), e.cont(),
            )
            did_lock = _emit_array_acquire_inline(e, arr, slow)
            n = b.load(b.add(arr, _ARR.ob_size_offset), ty=Ty.L)
            b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), chk_tc, fail_unlock)
            b.block(chk_tc)
            buf = b.load(b.add(arr, _ARR.ob_item_offset), ty=Ty.L)
            descr = b.load(b.add(arr, _ARR.ob_descr_offset), ty=Ty.L)
            tc = b.load(b.add(descr, _ARR.descr_typecode_offset), ty=Ty.W, op='loadub')
            b.jnz(b.cmp('ceqw', tc, ord('I'), ty=Ty.W), fast_u32 if fits_u32 else chk_ru32, chk_q)
            b.block(chk_q)
            if _ARR.sizeof_c_long == 8:
                b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), fast_q, chk_l)
                b.block(chk_l)
                b.jnz(b.cmp('ceqw', tc, ord('l'), ty=Ty.W), fast_q, chk_u8)
            else:
                b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), fast_q, chk_u8)
            b.block(chk_u8)
            b.jnz(b.cmp('ceqw', tc, ord('B'), ty=Ty.W), fast_u8 if fits_u8 else chk_ru8, chk_i)
            b.block(chk_i)
            b.jnz(b.cmp('ceqw', tc, ord('i'), ty=Ty.W), fast_i if fits_i32 else chk_ri, fail_unlock)

            if not fits_u32:
                b.block(chk_ru32)
                b.jnz(b.cmp('cultl', val, 0x100000000, ty=Ty.W), fast_u32, fail_unlock)
            b.block(fast_u32)
            b.store(val, b.add(buf, b.shl(idx, 2)), ty=Ty.W)
            b.jmp(ok_rel)

            b.block(fast_q)
            b.store(val, b.add(buf, b.shl(idx, 3)), ty=Ty.L)
            b.jmp(ok_rel)

            if not fits_u8:
                b.block(chk_ru8)
                b.jnz(b.cmp('cultl', val, 256, ty=Ty.W), fast_u8, fail_unlock)
            b.block(fast_u8)
            b.store(val, b.add(buf, idx), ty=Ty.W, op='storeb')
            b.jmp(ok_rel)

            if not fits_i32:
                b.block(chk_ri)
                b.jnz(b.cmp('cultl', b.add(val, 0x80000000), 0x100000000, ty=Ty.W), fast_i, fail_unlock)
            b.block(fast_i)
            b.store(val, b.add(buf, b.shl(idx, 2)), ty=Ty.W)
            b.jmp(ok_rel)

            b.block(ok_rel)
            _emit_array_release_inline(e, arr, did_lock, done)

            b.block(fail_unlock, cold=True)
            _emit_array_release_inline(e, arr, did_lock, slow, cold=True)
            b.block(slow, cold=True)
            _emit_array_slow_guard(e, state)
            ok = check.not_none(b.call(
                e.helper('paal_array_set_int'),
                [(Ty.L, arr), (Ty.L, idx), (Ty.L, val)],
                ty=Ty.W,
            ))
            e.must(ok, state)
            b.jmp(done)
            b.block(done)
            return None

        chk_b, chk_r, fast, fail_unlock, slow, done = (
            e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont(cold=True), e.cont(),
        )
        did_lock = _emit_array_acquire_inline(e, arr, slow)
        _emit_array_tc_match(e, arr, 'i', chk_b, fail_unlock)
        b.block(chk_b)
        n = b.load(b.add(arr, _ARR.ob_size_offset), ty=Ty.L)
        b.jnz(b.cmp('cultl', idx, n, ty=Ty.W), chk_r, fail_unlock)
        b.block(chk_r)
        b.jnz(b.cmp('cultl', b.add(val, 0x80000000), 0x100000000, ty=Ty.W), fast, fail_unlock)
        b.block(fast)
        buf = b.load(b.add(arr, _ARR.ob_item_offset), ty=Ty.L)
        b.store(val, b.add(buf, b.shl(idx, 2)), ty=Ty.W)
        _emit_array_release_inline(e, arr, did_lock, done)
        b.block(fail_unlock, cold=True)
        _emit_array_release_inline(e, arr, did_lock, slow, cold=True)
        b.block(slow, cold=True)
        _emit_array_slow_guard(e, state)
        ok = check.not_none(b.call(
            e.helper('paal_array_set_int'),
            [(Ty.L, arr), (Ty.L, idx), (Ty.L, val)],
            ty=Ty.W,
        ))
        e.must(ok, state)
        b.jmp(done)
        b.block(done)
        return None

    _emit_array_slow_guard(e, state)
    ok = check.not_none(b.call(
        e.helper('paal_array_set_int'),
        [(Ty.L, arr), (Ty.L, idx), (Ty.L, val)],
        ty=Ty.W,
    ))
    e.must(ok, state)
    return None


@lowers(ArrayAppendInt)
def _array_append_int(e: Emitter, op: ArrayAppendInt) -> MirValue | None:
    b = e.b
    arr = e.obj(op.args[0])
    val = e.val(op.args[1])
    state = check.not_none(op.state)

    fits_u8 = bool(op.val_fits & 1)
    fits_u32 = bool(op.val_fits & 2)
    fits_i32 = bool(op.val_fits & 4)

    if _ARR.valid and _ARR.sizeof_c_int == 4 and _ARR.sizeof_c_long_long == 8:
        chk_exp, chk_cap, chk_tc, chk_q, chk_l, chk_u8, chk_i = (
            e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(),
        )
        chk_ru32, fast_u32, fast_q, chk_ru8, fast_u8, chk_ri, fast_i, inc_sz, slow, done = (
            e.cont(), e.cont(), e.cont(), e.cont(), e.cont(),
            e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont(),
        )
        _emit_array_uncontended(e, arr, chk_exp, slow)
        b.block(chk_exp)
        exp = b.load(b.add(arr, _ARR.ob_exports_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', exp, 0, ty=Ty.W), chk_cap, slow)
        b.block(chk_cap)
        sz = b.load(b.add(arr, _ARR.ob_size_offset), ty=Ty.L)
        alloc = b.load(b.add(arr, _ARR.allocated_offset), ty=Ty.L)
        b.jnz(b.cmp('csltl', sz, alloc, ty=Ty.W), chk_tc, slow)
        b.block(chk_tc)
        buf = b.load(b.add(arr, _ARR.ob_item_offset), ty=Ty.L)
        descr = b.load(b.add(arr, _ARR.ob_descr_offset), ty=Ty.L)
        tc = b.load(b.add(descr, _ARR.descr_typecode_offset), ty=Ty.W, op='loadub')
        b.jnz(b.cmp('ceqw', tc, ord('I'), ty=Ty.W), fast_u32 if fits_u32 else chk_ru32, chk_q)
        b.block(chk_q)
        if _ARR.sizeof_c_long == 8:
            b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), fast_q, chk_l)
            b.block(chk_l)
            b.jnz(b.cmp('ceqw', tc, ord('l'), ty=Ty.W), fast_q, chk_u8)
        else:
            b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), fast_q, chk_u8)
        b.block(chk_u8)
        b.jnz(b.cmp('ceqw', tc, ord('B'), ty=Ty.W), fast_u8 if fits_u8 else chk_ru8, chk_i)
        b.block(chk_i)
        b.jnz(b.cmp('ceqw', tc, ord('i'), ty=Ty.W), fast_i if fits_i32 else chk_ri, slow)

        if not fits_u32:
            b.block(chk_ru32)
            b.jnz(b.cmp('cultl', val, 0x100000000, ty=Ty.W), fast_u32, slow)
        b.block(fast_u32)
        b.store(val, b.add(buf, b.shl(sz, 2)), ty=Ty.W)
        b.jmp(inc_sz)

        b.block(fast_q)
        b.store(val, b.add(buf, b.shl(sz, 3)), ty=Ty.L)
        b.jmp(inc_sz)

        if not fits_u8:
            b.block(chk_ru8)
            b.jnz(b.cmp('cultl', val, 256, ty=Ty.W), fast_u8, slow)
        b.block(fast_u8)
        b.store(val, b.add(buf, sz), ty=Ty.W, op='storeb')
        b.jmp(inc_sz)

        if not fits_i32:
            b.block(chk_ri)
            b.jnz(b.cmp('cultl', b.add(val, 0x80000000), 0x100000000, ty=Ty.W), fast_i, slow)
        b.block(fast_i)
        b.store(val, b.add(buf, b.shl(sz, 2)), ty=Ty.W)
        b.jmp(inc_sz)

        b.block(inc_sz)
        b.store(b.add(sz, 1), b.add(arr, _ARR.ob_size_offset), ty=Ty.L)
        b.jmp(done)

        b.block(slow, cold=True)
        ok = check.not_none(b.call(
            e.helper('ll_array_append_int'),
            [(Ty.L, arr), (Ty.L, val)],
            ty=Ty.W,
        ))
        e.must(ok, state)
        b.jmp(done)
        b.block(done)
        return None

    ok = check.not_none(b.call(
        e.helper('ll_array_append_int'),
        [(Ty.L, arr), (Ty.L, val)],
        ty=Ty.W,
    ))
    e.must(ok, state)
    return None


@lowers(ArrayPopInt)
def _array_pop_int(e: Emitter, op: ArrayPopInt) -> MirValue | None:
    b = e.b
    arr = e.obj(op.args[0])
    state = check.not_none(op.state)

    if _ARR.valid and _ARR.sizeof_c_int == 4 and _ARR.sizeof_c_long_long == 8:
        chk_exp, chk_sz, chk_tc, chk_q, chk_l, chk_u8, chk_i = (
            e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(),
        )
        fast_u32, fast_q, ok_q, fast_u8, fast_i, slow, done = (
            e.cont(), e.cont(), e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont(),
        )
        _emit_array_uncontended(e, arr, chk_exp, slow)
        b.block(chk_exp)
        exp = b.load(b.add(arr, _ARR.ob_exports_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', exp, 0, ty=Ty.W), chk_sz, slow)
        b.block(chk_sz)
        sz = b.load(b.add(arr, _ARR.ob_size_offset), ty=Ty.L)
        b.jnz(b.cmp('csgtl', sz, 0, ty=Ty.W), chk_tc, slow)
        b.block(chk_tc)
        idx = b.sub(sz, 1)
        buf = b.load(b.add(arr, _ARR.ob_item_offset), ty=Ty.L)
        descr = b.load(b.add(arr, _ARR.ob_descr_offset), ty=Ty.L)
        tc = b.load(b.add(descr, _ARR.descr_typecode_offset), ty=Ty.W, op='loadub')
        b.jnz(b.cmp('ceqw', tc, ord('I'), ty=Ty.W), fast_u32, chk_q)
        b.block(chk_q)
        if _ARR.sizeof_c_long == 8:
            b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), fast_q, chk_l)
            b.block(chk_l)
            b.jnz(b.cmp('ceqw', tc, ord('l'), ty=Ty.W), fast_q, chk_u8)
        else:
            b.jnz(b.cmp('ceqw', tc, ord('q'), ty=Ty.W), fast_q, chk_u8)
        b.block(chk_u8)
        b.jnz(b.cmp('ceqw', tc, ord('B'), ty=Ty.W), fast_u8, chk_i)
        b.block(chk_i)
        b.jnz(b.cmp('ceqw', tc, ord('i'), ty=Ty.W), fast_i, slow)

        b.block(fast_u32)
        ival_u32 = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loaduw')
        b.store(idx, b.add(arr, _ARR.ob_size_offset), ty=Ty.L)
        b.jmp(done)

        b.block(fast_q)
        ival_q = b.load(b.add(buf, b.shl(idx, 3)), ty=Ty.L)
        b.jnz(
            b.cmp('ceql', b.sar(b.shl(ival_q, 4, ty=Ty.L), 4, ty=Ty.L), ival_q, ty=Ty.W),
            ok_q,
            slow,
        )
        b.block(ok_q)
        b.store(idx, b.add(arr, _ARR.ob_size_offset), ty=Ty.L)
        b.jmp(done)

        b.block(fast_u8)
        ival_u8 = b.load(b.add(buf, idx), ty=Ty.L, op='loadub')
        b.store(idx, b.add(arr, _ARR.ob_size_offset), ty=Ty.L)
        b.jmp(done)

        b.block(fast_i)
        ival_i = b.load(b.add(buf, b.shl(idx, 2)), ty=Ty.L, op='loadsw')
        b.store(idx, b.add(arr, _ARR.ob_size_offset), ty=Ty.L)
        b.jmp(done)

        b.block(slow, cold=True)
        ok = check.not_none(b.call(
            e.helper('ll_array_pop_int'),
            [(Ty.L, arr), (Ty.L, e.scratch)],
            ty=Ty.W,
        ))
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

    ok = check.not_none(b.call(
        e.helper('ll_array_pop_int'),
        [(Ty.L, arr), (Ty.L, e.scratch)],
        ty=Ty.W,
    ))
    e.must(ok, state)
    return b.load(e.scratch, ty=Ty.L)


_MIR_INT_CMPS: dict[str, str] = {
    'lt': 'csltl', 'le': 'cslel', 'eq': 'ceql', 'ne': 'cnel', 'gt': 'csgtl', 'ge': 'csgel',
}


@lowers(GuardNonNull)
def _guard_non_null(e: Emitter, op: GuardNonNull) -> MirValue | None:
    if e.frameless is not None and e.frameless.is_unboxed_load(op.args[0]):
        return None
    b = e.b
    e.must(b.cmp('cnel', e.val(op.args[0]), _OBJ.stackref_null, ty=Ty.W), check.not_none(op.state))
    return None


@lowers(UnboxIntIndex)
def _unbox_int_index(e: Emitter, op: UnboxIntIndex) -> MirValue | None:
    if (fl := e.frameless) is not None and isinstance(arg0 := op.args[0], LoadLocal) and fl.is_unboxed_load(arg0):
        return fl.arg_params[arg0.index]
    b = e.b
    state = check.not_none(op.state)
    obj = e.obj(op.args[0])
    if op.cls is None:
        tp = b.load(b.add(obj, _OBJ.ob_type_offset), ty=Ty.L)
        unbox, check_sub = e.cont(), e.cont(cold=True)
        b.jnz(b.cmp('ceql', tp, _LONG['int_type_addr'], ty=Ty.W), unbox, check_sub)
        b.block(check_sub, cold=True)
        ok = check.not_none(b.call(e.helper('paal_is_plain_int_index'), [(Ty.L, tp)], ty=Ty.W))
        e.must(ok, state)
        b.jmp(unbox)
        b.block(unbox)
    else:
        tp = b.load(b.add(obj, _OBJ.ob_type_offset), ty=Ty.L)
        if op.cls is int:
            e.must(b.cmp('ceql', tp, _LONG['int_type_addr'], ty=Ty.W), state)
        else:
            ok_tp = b.or_(
                b.cmp('ceql', tp, id(op.cls), ty=Ty.W),
                b.cmp('ceql', tp, _LONG['int_type_addr'], ty=Ty.W),
                ty=Ty.W,
            )
            e.must(ok_tp, state)

    miss = e.leave(state)
    tag = b.load(b.add(obj, _LONG['tag_offset']), ty=Ty.L)
    compact, wide, two_digit, done = e.cont(), e.cont(cold=True), e.cont(cold=True), e.cont()
    b.jnz(b.cmp('cultl', tag, _LONG['both_compact_limit'], ty=Ty.W), compact, wide)
    b.block(compact)
    digit = b.load_u32(b.add(obj, _LONG['digit_offset']))
    sign = b.sub(1, b.and_(tag, _LONG['sign_mask']))
    val1 = b.mul(sign, digit)
    b.jmp(done)
    b.block(wide, cold=True)
    three_digit_limit = (_LONG['both_compact_limit'] >> 1) * 3
    b.jnz(b.cmp('cultl', tag, three_digit_limit, ty=Ty.W), two_digit, miss)
    b.block(two_digit, cold=True)
    d0 = b.load_u32(b.add(obj, _LONG['digit_offset']))
    d1 = b.load_u32(b.add(obj, _LONG['digit_offset'] + 4))
    mag = b.or_(b.shl(d1, 30, ty=Ty.L), d0)
    sign2 = b.sub(1, b.and_(tag, _LONG['sign_mask']))
    val2 = b.mul(sign2, mag)
    b.jnz(b.cmp('ceql', b.sar(b.shl(val2, 4, ty=Ty.L), 4, ty=Ty.L), val2, ty=Ty.W), done, miss)
    b.block(done)
    out = b.tmp()
    b.emit(MirPhi(out, Ty.L, ((compact, val1), (two_digit, val2))))
    return out


@lowers(IntBitop)
def _int_bitop(e: Emitter, op: IntBitop) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper(f'll_int_bitop_{op.op}'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(IntArithObj)
def _int_arith_obj(e: Emitter, op: IntArithObj) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper(f'll_int_arith_{op.op}'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(IntBitLength)
def _int_bit_length(e: Emitter, op: IntBitLength) -> MirValue | None:
    b = e.b
    if op.unboxed:
        return check.not_none(emit_inline(
            _ll_i64_bit_length,
            b,
            {},
            [(e.val(op.args[0]), _LL_MTYPES['i64'])],
            label_prefix=e.cont(),
        ))

    res = check.not_none(b.call(e.helper('paal_int_bit_length'), [(Ty.L, e.obj(op.args[0]))], ty=Ty.L))
    e.must(b.cmp('csgel', res, 0, ty=Ty.W), check.not_none(op.state))
    return res


@lowers(IntBitCount)
def _int_bit_count(e: Emitter, op: IntBitCount) -> MirValue | None:
    b = e.b
    if op.unboxed:
        return check.not_none(emit_inline(
            _ll_i64_bit_count,
            b,
            {},
            [(e.val(op.args[0]), _LL_MTYPES['i64'])],
            label_prefix=e.cont(),
        ))

    res = check.not_none(b.call(e.helper('paal_int_bit_count'), [(Ty.L, e.obj(op.args[0]))], ty=Ty.L))
    e.must(b.cmp('csgel', res, 0, ty=Ty.W), check.not_none(op.state))
    return res


@lowers(SetAdd)
def _set_add(e: Emitter, op: SetAdd) -> MirValue | None:
    b = e.b
    if op.args[1].rep is Rep.INT:
        s_o = e.obj(op.args[0])
        k = e.val(op.args[1])
        if e.inline_fast:
            hit_rc = check.not_none(emit_inline(
                _ll_set_probe0_i64_inline,
                b,
                {'PyMutex_Unlock': e.address('PyMutex_Unlock')},
                [
                    (s_o, _LL_MTYPES['ptr']),
                    (k, _LL_MTYPES['i64']),
                    (MirConst(0), _LL_MTYPES['i32']),
                    (e.tid, _LL_MTYPES['u64']),
                ],
                arch=e.arch,
                label_prefix=e.cont(),
            ))
            done, miss = e.cont(), e.cont()
            b.jnz(b.cmp('ceqw', hit_rc, 1, ty=Ty.W), done, miss)
            b.block(miss)
            ok_i = check.not_none(b.call(
                e.helper('ll_set_add_int'),
                [(Ty.L, s_o), (Ty.L, k), (Ty.L, e.tstate), (Ty.L, e.tid)],
                ty=Ty.W,
            ))
            e.must(ok_i, check.not_none(op.state))
            b.jmp(done)
            b.block(done)
            return None

        ok_i = check.not_none(b.call(
            e.helper('ll_set_add_int'),
            [(Ty.L, s_o), (Ty.L, k), (Ty.L, e.tstate), (Ty.L, e.tid)],
            ty=Ty.W,
        ))
        e.must(ok_i, check.not_none(op.state))
        return None

    kh = _const_key_hash(e, op.args[1])
    if kh is not None:
        suf, h = kh
        ok = check.not_none(b.call(
            e.helper(f'll_set_add_pure{suf}'),
            [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, MirConst(h)), (Ty.L, e.tid)],
            ty=Ty.W,
        ))
    else:
        suf = _key_suffix(op.args[1], op.key_type)
        ok = check.not_none(b.call(
            e.helper(f'll_set_add_pure{suf}'),
            [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.tid)],
            ty=Ty.W,
        ))

    e.must(ok, check.not_none(op.state))
    return None


@lowers(SetDiscard)
def _set_discard(e: Emitter, op: SetDiscard) -> MirValue | None:
    b = e.b
    if op.args[1].rep is Rep.INT:
        ok_i = check.not_none(b.call(
            e.helper('ll_set_discard_int'),
            [(Ty.L, e.obj(op.args[0])), (Ty.L, e.val(op.args[1])), (Ty.L, e.scratch), (Ty.L, e.tid)],
            ty=Ty.W,
        ))
        e.must(ok_i, check.not_none(op.state))
        return b.load(e.scratch, ty=Ty.L)

    kh = _const_key_hash(e, op.args[1])
    if kh is not None:
        suf, h = kh
        ok = check.not_none(b.call(
            e.helper(f'll_set_discard_pure{suf}'),
            [
                (Ty.L, e.obj(op.args[0])),
                (Ty.L, e.obj(op.args[1])),
                (Ty.L, MirConst(h)),
                (Ty.L, e.scratch),
                (Ty.L, e.tid),
            ],
            ty=Ty.W,
        ))
    else:
        suf = _key_suffix(op.args[1], op.key_type)
        ok = check.not_none(b.call(
            e.helper(f'll_set_discard_pure{suf}'),
            [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.scratch), (Ty.L, e.tid)],
            ty=Ty.W,
        ))

    e.must(ok, check.not_none(op.state))
    return b.load(e.scratch, ty=Ty.L)


@lowers(SetBinop)
def _set_binop(e: Emitter, op: SetBinop) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper(f'll_set_binop_{op.op}'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(SetIorSub)
def _set_ior_sub(e: Emitter, op: SetIorSub) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper('ll_set_ior_sub'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.obj(op.args[2])), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(SetAndLen)
def _set_and_len(e: Emitter, op: SetAndLen) -> MirValue | None:
    b = e.b
    cnt = check.not_none(b.call(
        e.helper('ll_set_and_len'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    e.must(b.cmp('csgel', cnt, 0, ty=Ty.W), check.not_none(op.state))
    return cnt


@lowers(SetIsDisjoint)
def _set_isdisjoint(e: Emitter, op: SetIsDisjoint) -> MirValue | None:
    b = e.b
    rc = check.not_none(b.call(
        e.helper('ll_set_isdisjoint_pure'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.tid)],
        ty=Ty.W,
    ))
    e.must(b.cmp('csgew', rc, 0, ty=Ty.W), check.not_none(op.state))
    return rc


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


@lowers(IntUnary)
def _int_unary(e: Emitter, op: IntUnary) -> MirValue | None:
    b = e.b
    res = check.not_none(b.call(
        e.helper(f'll_int_unary_{op.op}'),
        [(Ty.L, e.obj(op.args[0]))],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(res)


@lowers(FloatNeg)
def _float_neg(e: Emitter, op: FloatNeg) -> MirValue | None:
    b = e.b
    return b.from_bits(b.xor(b.bits(e.val(op.args[0])), -(1 << 63)))


@lowers(FloatAbs)
def _float_abs(e: Emitter, op: FloatAbs) -> MirValue | None:
    b = e.b
    return b.from_bits(b.and_(b.bits(e.val(op.args[0])), 0x7FFF_FFFF_FFFF_FFFF))


@lowers(IntAbs)
def _int_abs(e: Emitter, op: IntAbs) -> MirValue | None:
    b = e.b
    x = e.val(op.args[0])
    mask = b.sar(x, 63, ty=Ty.L)
    res = b.sub(b.xor(x, mask, ty=Ty.L), mask, ty=Ty.L)
    if op.checked:
        chk = b.sar(b.shl(res, 4, ty=Ty.L), 4, ty=Ty.L)
        e.must(b.cmp('ceql', chk, res, ty=Ty.W), check.not_none(op.state))
    return res


@lowers(Ord)
def _ord(e: Emitter, op: Ord) -> MirValue | None:
    b = e.b
    ch = check.not_none(emit_inline(
        _ll_ord_fast_inline,
        b,
        {},
        [(e.obj(op.args[0]), _LL_MTYPES['ptr'])],
        arch=e.arch,
        label_prefix=e.cont(),
        exact=_exact(obj=op.kind),
    ))
    e.must(b.cmp('csgel', ch, 0, ty=Ty.W), check.not_none(op.state))
    return ch


@lowers(Chr)
def _chr(e: Emitter, op: Chr) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    v = e.val(op.args[0])
    fast, slow, done = e.cont(), e.cont(cold=True), e.cont()
    b.jnz(b.cmp('cultl', v, 128, ty=Ty.W), fast, slow)
    b.block(fast)
    fast_obj = b.add(_OBJ.ascii_strings_addr, b.mul(v, _OBJ.ascii_strings_stride, ty=Ty.L))
    fast_sr = b.or_(fast_obj, _OBJ.stackref_tag_refcnt)
    fast_blk = check.not_none(b.cur_block).label
    b.jmp(done)
    b.block(slow, cold=True)
    if e.frameless is not None:
        b.jmp(e.leave(state))
        b.block(done)
        return fast_sr

    e.must(b.cmp('cultl', v, 0x110000, ty=Ty.W), state)
    slow_obj = check.not_none(b.call(e.helper('PyUnicode_FromOrdinal'), [(Ty.W, b.copy(v, ty=Ty.W))], ty=Ty.L))
    e.must(b.cmp('cnel', slow_obj, 0, ty=Ty.W), state)
    slow_sr = b.sr_steal(slow_obj)
    slow_blk = check.not_none(b.cur_block).label
    b.jmp(done)
    b.block(done)
    out = b.tmp()
    b.emit(MirPhi(out, Ty.L, ((fast_blk, fast_sr), (slow_blk, slow_sr))))
    return out


@lowers(BoolBitop)
def _bool_bitop(e: Emitter, op: BoolBitop) -> MirValue | None:
    b = e.b
    lv, rv = e.val(op.args[0]), e.val(op.args[1])
    if op.op == 'and':
        return b.and_(lv, rv, ty=Ty.W)
    if op.op == 'or':
        return b.or_(lv, rv, ty=Ty.W)
    return b.xor(lv, rv, ty=Ty.W)


@lowers(BoolToInt)
def _bool_to_int(e: Emitter, op: BoolToInt) -> MirValue | None:
    return e.b.extuw(e.val(op.args[0]))


@lowers(IntCompareObj)
def _int_compare_obj(e: Emitter, op: IntCompareObj) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    home = e.meet_w
    slow, done = e.cont(cold=True), e.cont()

    def _inline_unbox(arg: object, hint_cls: type | None) -> MirValue:
        if (
                isinstance(arg, Const) and isinstance(arg.obj, int) and
                -_COMPACT_INT_LIMIT < int(arg.obj) < _COMPACT_INT_LIMIT
        ):
            return MirConst(int(arg.obj))

        obj = e.obj(arg)  # type: ignore[arg-type]
        tp = b.load(b.add(obj, _OBJ.ob_type_offset), ty=Ty.L)
        check_tag = e.cont()
        if hint_cls is None or hint_cls is int:
            b.jnz(b.cmp('ceql', tp, _LONG['int_type_addr'], ty=Ty.W), check_tag, slow)
        else:
            ok_tp = b.or_(
                b.cmp('ceql', tp, id(hint_cls), ty=Ty.W),
                b.cmp('ceql', tp, _LONG['int_type_addr'], ty=Ty.W),
                ty=Ty.W,
            )
            b.jnz(ok_tp, check_tag, slow)

        b.block(check_tag)
        tag = b.load(b.add(obj, _LONG['tag_offset']), ty=Ty.L)
        extract = e.cont()
        b.jnz(b.cmp('cultl', tag, _LONG['both_compact_limit'], ty=Ty.W), extract, slow)
        b.block(extract)
        digit = b.load_u32(b.add(obj, _LONG['digit_offset']))
        sign = b.sub(1, b.and_(tag, _LONG['sign_mask']))
        return b.mul(sign, digit)

    va = _inline_unbox(op.args[0], op.cls_l)
    vb = _inline_unbox(op.args[1], op.cls_r)
    if isinstance(va, MirConst) and isinstance(vb, MirConst):
        va = b.copy(va)
    b.store(b.cmp(_MIR_INT_CMPS[op.cond], va, vb, ty=Ty.W), home, ty=Ty.W)
    b.jmp(done)

    b.block(slow, cold=True)
    rc = check.not_none(b.call(
        e.helper(f'll_int_cmp_{op.cond}'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1]))],
        ty=Ty.W,
    ))
    e.must(b.cmp('csgew', rc, 0, ty=Ty.W), state)
    b.store(rc, home, ty=Ty.W)
    b.jmp(done)

    b.block(done)
    return b.load(home, ty=Ty.W)


def _steal_ref(e: Emitter, arg: object, owned: bool) -> MirValue:
    # Owned stackrefs (or already deferred Const/Null/BoxBool) pass straight through; borrowed locals/refs are tagged
    # borrowed so PyStackRef_AsPyObjectSteal takes a fresh ref without touching the caller's borrow.
    v = e.val(arg)  # type: ignore[arg-type]
    if owned or isinstance(arg, (Const, Null, BoxBool)):
        return v
    return e.b.sr_borrow(v)


@lowers(BuildTuple)
def _build_tuple(e: Emitter, op: BuildTuple) -> MirValue | None:
    b = e.b
    n = len(op.args)
    if n == 0:
        return e.const(())

    if n == 1:
        made = check.not_none(b.call(
            e.helper('ll_make_tuple1_steal'),
            [(Ty.L, _steal_ref(e, op.args[0], op.owned[0])), (Ty.L, e.tid)],
            ty=Ty.L,
        ))

    elif n == 2:
        made = check.not_none(b.call(
            e.helper('ll_make_tuple2_steal'),
            [
                (Ty.L, _steal_ref(e, op.args[0], op.owned[0])),
                (Ty.L, _steal_ref(e, op.args[1], op.owned[1])),
                (Ty.L, e.tid),
            ],
            ty=Ty.L,
        ))

    elif n == 3:
        made = check.not_none(b.call(
            e.helper('ll_make_tuple3_steal'),
            [
                (Ty.L, _steal_ref(e, op.args[0], op.owned[0])),
                (Ty.L, _steal_ref(e, op.args[1], op.owned[1])),
                (Ty.L, _steal_ref(e, op.args[2], op.owned[2])),
                (Ty.L, e.tid),
            ],
            ty=Ty.L,
        ))

    else:
        for i, (arg, owned) in enumerate(zip(op.args, op.owned, strict=True)):
            b.store(_steal_ref(e, arg, owned), b.add(e.scratch, 8 * i), ty=Ty.L)
        made = check.not_none(b.call(
            e.helper('ll_make_tuple_steal'), [(Ty.L, e.scratch), (Ty.L, MirConst(n)), (Ty.L, e.tid)], ty=Ty.L))

    ok = e.cont()
    b.jnz_nonnull(made, ok, e.oom())
    b.block(ok)
    return b.sr_steal(made)


@lowers(BuildList)
def _build_list(e: Emitter, op: BuildList) -> MirValue | None:
    b = e.b
    n = len(op.args)
    if n == 0:
        made = check.not_none(b.call(e.helper('PyList_New'), [(Ty.L, MirConst(0))], ty=Ty.L))
    else:
        for i, (arg, owned) in enumerate(zip(op.args, op.owned, strict=True)):
            b.store(_steal_ref(e, arg, owned), b.add(e.scratch, 8 * i), ty=Ty.L)
        made = check.not_none(b.call(
            e.helper('ll_make_list_steal'), [(Ty.L, e.scratch), (Ty.L, MirConst(n)), (Ty.L, e.tid)], ty=Ty.L))

    ok = e.cont()
    b.jnz_nonnull(made, ok, e.oom())
    b.block(ok)
    return b.sr_steal(made)


@lowers(MakeGen1)
def _make_gen1(e: Emitter, op: MakeGen1) -> MirValue | None:
    b = e.b
    gen = check.not_none(b.call(
        e.helper('paal_make_gen1'),
        [(Ty.L, e.tstate), (Ty.L, b.copy(id(op.func))), (Ty.L, e.obj(op.args[0])), (Ty.L, b.copy(op.state_addr))],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', gen, 0, ty=Ty.W), check.not_none(op.state))
    return b.sr_steal(gen)


@lowers(SetFuncAttr)
def _set_func_attr(e: Emitter, op: SetFuncAttr) -> MirValue | None:
    b = e.b
    func, attr = op.args
    stolen = b.sr_as_obj_steal(_steal_ref(e, attr, op.owned))
    b.call(
        e.helper('paal_set_function_attribute'),
        [(Ty.L, e.obj(func)), (Ty.W, MirConst(op.oparg)), (Ty.L, stolen)],
        ty=None,
    )
    return None


@lowers(ListAppend)
def _list_append(e: Emitter, op: ListAppend) -> MirValue | None:
    b = e.b
    lst, item = op.args
    lst_o = e.obj(lst)
    item_sr = _steal_ref(e, item, op.owned)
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

    # Direct MIR for `list_append_local_inline`: avoids `emit_inline`/`ast.parse` on every ListAppend.
    done, slow = e.cont(), e.cont(cold=True)
    chk_u, chk_tid, chk_sh, chk_st, chk_hd = e.cont(), e.cont(), e.cont(), e.cont(), e.cont()
    fast_unlocked, do_unlocked = e.cont(), e.cont()
    try_lock, locked_chk, do_locked, unlock_slow, unlock_fail, ul_slow = (
        e.cont(cold=True), e.cont(cold=True), e.cont(cold=True),
        e.cont(cold=True), e.cont(cold=True), e.cont(cold=True),
    )
    mtx_addr = b.add(lst_o, _LL['ob_mutex_offset'])
    mtx = b.load(mtx_addr, ty=Ty.W, op='loadub', atomic='relaxed')
    b.jnz(b.cmp('ceqw', mtx, 0, ty=Ty.W), chk_u, try_lock)
    b.block(chk_u)
    loc = b.load_u32(b.add(lst_o, _OBJ.ob_ref_local_offset), atomic='relaxed')
    b.jnz(b.cmp('ceqw', loc, 1, ty=Ty.W), chk_tid, chk_st)
    b.block(chk_tid)
    otid = b.load(b.add(lst_o, _OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', otid, e.tid, ty=Ty.W), chk_sh, chk_st)
    b.block(chk_sh)
    sh = b.load(b.add(lst_o, _OBJ.ob_ref_shared_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', sh, 0, ty=Ty.W), fast_unlocked, chk_st)
    b.block(chk_st)
    st = b.load(MirConst(_LL['st_head_addr']), ty=Ty.L, op='ldarl')
    b.jnz(b.cmp('cnel', st, 0, ty=Ty.W), chk_hd, try_lock)
    b.block(chk_hd)
    hd = b.load(MirConst(_LL['interp_threads_head_addr']), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', hd, st, ty=Ty.W), fast_unlocked, try_lock)

    b.block(fast_unlocked)
    sz0 = b.load(b.add(lst_o, _OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
    alloc0 = b.load(b.add(lst_o, _LL['list_allocated_offset']), ty=Ty.L)
    b.jnz(b.cmp('csltl', sz0, alloc0, ty=Ty.W), do_unlocked, slow)
    b.block(do_unlocked)
    items0 = b.load(b.add(lst_o, _OBJ.list_items_offset), ty=Ty.L)
    b.store(b.sr_as_obj_steal(item_sr), b.add(items0, b.shl(sz0, 3)), ty=Ty.L)
    b.store(b.add(sz0, 1), b.add(lst_o, _OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
    b.jmp(done)

    b.block(try_lock, cold=True)
    b.jnz(b.casb(mtx_addr, 0, 1), locked_chk, slow)
    b.block(locked_chk, cold=True)
    sz1 = b.load(b.add(lst_o, _OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
    alloc1 = b.load(b.add(lst_o, _LL['list_allocated_offset']), ty=Ty.L)
    b.jnz(b.cmp('csltl', sz1, alloc1, ty=Ty.W), do_locked, unlock_fail)
    b.block(do_locked, cold=True)
    items1 = b.load(b.add(lst_o, _OBJ.list_items_offset), ty=Ty.L)
    b.store(b.sr_as_obj_steal(item_sr), b.add(items1, b.shl(sz1, 3)), ty=Ty.L, op='stlrl')
    b.store(b.add(sz1, 1), b.add(lst_o, _OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.casb(mtx_addr, 1, 0), done, unlock_slow)
    b.block(unlock_slow, cold=True)
    b.call(e.helper('PyMutex_Unlock'), [(Ty.L, mtx_addr)], ty=None)
    b.jmp(done)
    b.block(unlock_fail, cold=True)
    b.jnz(b.casb(mtx_addr, 1, 0), slow, ul_slow)
    b.block(ul_slow, cold=True)
    b.call(e.helper('PyMutex_Unlock'), [(Ty.L, mtx_addr)], ty=None)
    b.jmp(slow)

    b.block(slow, cold=True)
    rc = check.not_none(b.call(
        e.helper('ll_list_append_steal'),
        [(Ty.L, lst_o), (Ty.L, item_sr), (Ty.L, e.tid)],
        ty=Ty.W,
    ))
    b.jnz(b.cmp('csltw', rc, 0, ty=Ty.W), e.oom(), done)
    b.block(done)
    return None


@lowers(ListExtend)
def _list_extend(e: Emitter, op: ListExtend) -> MirValue | None:
    b = e.b
    lst, seq = op.args
    rc = check.not_none(b.call(
        e.helper('paal_list_extend_seq'),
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
    val_sr = _steal_ref(e, val, op.owned)
    if not e.inline_fast:
        old = check.not_none(b.call(
            e.helper('ll_store_subscr_list_int_keep'),
            [(Ty.L, lst_o), (Ty.L, idx_v), (Ty.L, val_sr), (Ty.L, e.tid)],
            ty=Ty.L,
        ))
        e.must(b.cmp('cnel', old, 0, ty=Ty.W), check.not_none(op.state))
        return b.sr_steal(old)

    fast_old = check.not_none(emit_inline(
        _ll_list_store_local_inline,
        b,
        {'PyMutex_Unlock': e.address('PyMutex_Unlock')},
        [
            (lst_o, _LL_MTYPES['ptr']),
            (idx_v, _LL_MTYPES['i64']),
            (val_sr, _LL_MTYPES['sr']),
            (e.tstate, _LL_MTYPES['ptr']),
            (e.tid, _LL_MTYPES['u64']),
        ],
        arch=e.arch,
        label_prefix=e.cont(),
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


@lowers(StoreDictItem)
def _store_dict_item(e: Emitter, op: StoreDictItem) -> MirValue | None:
    b = e.b
    dct, key, val = op.args
    if key.rep is Rep.INT:
        ok = check.not_none(b.call(
            e.helper('ll_store_subscr_dict_int_keep'),
            [
                (Ty.L, e.obj(dct)),
                (Ty.L, e.val(key)),
                (Ty.L, _steal_ref(e, val, op.owned)),
                (Ty.L, e.scratch),
                (Ty.L, e.tstate),
                (Ty.L, e.tid),
            ],
            ty=Ty.W,
        ))
        e.must(ok, check.not_none(op.state))
        return b.load(e.scratch, ty=Ty.L)

    kh = _const_key_hash(e, key)
    if kh is not None:
        suf, h = kh
        ok = check.not_none(b.call(
            e.helper(f'll_store_subscr_dict_pure_keep{suf}'),
            [
                (Ty.L, e.obj(dct)),
                (Ty.L, e.obj(key)),
                (Ty.L, MirConst(h)),
                (Ty.L, _steal_ref(e, val, op.owned)),
                (Ty.L, e.scratch),
                (Ty.L, e.tid),
            ],
            ty=Ty.W,
        ))
    else:
        suf = _key_suffix(key, op.key_type)
        ok = check.not_none(b.call(
            e.helper(f'll_store_subscr_dict_pure_keep{suf}'),
            [
                (Ty.L, e.obj(dct)),
                (Ty.L, e.obj(key)),
                (Ty.L, _steal_ref(e, val, op.owned)),
                (Ty.L, e.scratch),
                (Ty.L, e.tid),
            ],
            ty=Ty.W,
        ))

    e.must(ok, check.not_none(op.state))
    return b.load(e.scratch, ty=Ty.L)


@lowers(GuardTupleLen)
def _guard_tuple_len(e: Emitter, op: GuardTupleLen) -> MirValue | None:
    b = e.b
    size = b.load(b.add(e.obj(op.args[0]), _OBJ.var_size_offset), ty=Ty.L)
    e.must(b.cmp('ceql', size, op.size, ty=Ty.W), check.not_none(op.state))
    return None


@lowers(TupleItem)
def _tuple_item(e: Emitter, op: TupleItem) -> MirValue | None:
    b = e.b
    item = b.load(b.add(e.obj(op.args[0]), _OBJ.tuple_items_offset + 8 * op.index), ty=Ty.L)
    return b.sr_steal(item) if op.borrowed else b.sr_new(item)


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
    mtx = b.load(b.add(lst, _LL['ob_mutex_offset']), ty=Ty.W, op='loadub', atomic='relaxed')
    b.jnz(b.cmp('ceqw', mtx, 0, ty=Ty.W), chk_st, slow)
    b.block(chk_st)
    st = b.load(MirConst(_LL['st_head_addr']), ty=Ty.L, op='ldarl')
    b.jnz(b.cmp('cnel', st, 0, ty=Ty.W), chk_hd, slow)
    b.block(chk_hd)
    hd = b.load(MirConst(_LL['interp_threads_head_addr']), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', hd, st, ty=Ty.W), fast, slow)
    b.block(fast)
    sz = b.load(b.add(lst, _OBJ.var_size_offset), ty=Ty.L, atomic='relaxed')
    sz_ok = e.cont()
    b.jnz(b.cmp('ceql', sz, op.size, ty=Ty.W), sz_ok, miss)
    b.block(sz_ok)
    items = b.load(b.add(lst, _OBJ.list_items_offset), ty=Ty.L)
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
    b = e.b
    return b.load(b.add(e.scratch, 8 * op.index), ty=Ty.L)


@lowers(BuildEmptyDict)
def _build_empty_dict(e: Emitter, op: BuildEmptyDict) -> MirValue | None:
    b = e.b
    made = check.not_none(b.call(e.helper('PyDict_New'), [], ty=Ty.L))
    ok = e.cont()
    b.jnz_nonnull(made, ok, e.oom())
    b.block(ok)
    return b.sr_steal(made)


@lowers(BuildDict)
def _build_dict(e: Emitter, op: BuildDict) -> MirValue | None:
    b = e.b
    n_pairs = len(op.args) // 2
    for i, arg in enumerate(op.args):
        b.store(b.sr_borrow(e.val(arg)), b.add(e.scratch, 8 * i), ty=Ty.L)
    made = check.not_none(b.call(
        e.helper('paal_build_map'), [(Ty.L, e.scratch), (Ty.W, MirConst(n_pairs))], ty=Ty.L,
    ))
    for arg, is_owned in zip(op.args, op.owned, strict=True):
        if is_owned:
            b.sr_xclose(e.val(arg))
    ok = e.cont()
    b.jnz_nonnull(made, ok, e.oom())
    b.block(ok)
    return b.sr_steal(made)


@lowers(BuildEmptySet)
def _build_empty_set(e: Emitter, op: BuildEmptySet) -> MirValue | None:
    b = e.b
    made = check.not_none(b.call(
        e.helper('paal_build_set'), [(Ty.L, MirConst(0)), (Ty.W, MirConst(0))], ty=Ty.L))
    ok = e.cont()
    b.jnz_nonnull(made, ok, e.oom())
    b.block(ok)
    return b.sr_steal(made)


@lowers(AllocInstance)
def _alloc_instance(e: Emitter, op: AllocInstance) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)

    if op.args:
        arena_obj = e.obj(op.args[0])
        cls_ptr = MirConst(id(op.cls))
        basicsize = op.cls.__basicsize__
        if basicsize <= _LL['arena_max_obj_size'] and basicsize >= 32 and (basicsize & 7) == 0:
            obj = check.not_none(b.call(
                e.helper('ll_arena_alloc_fast'),
                [(Ty.L, e.tstate), (Ty.L, arena_obj), (Ty.L, cls_ptr), (Ty.L, MirConst(basicsize)), (Ty.L, b.tid)],
                ty=Ty.L,
            ))
        else:
            obj = check.not_none(b.call(
                MirConst(_LL['arena_alloc_slow_addr']),
                [(Ty.L, arena_obj), (Ty.L, cls_ptr)],
                ty=Ty.L,
            ))
    else:
        tp_alloc = b.load(MirConst(id(op.cls) + _LL['type_alloc_offset']), ty=Ty.L)
        obj = check.not_none(b.call(tp_alloc, [(Ty.L, MirConst(id(op.cls))), (Ty.L, MirConst(0))], ty=Ty.L))

    ok, err = e.cont(), e.cont(cold=True)
    b.jnz_nonnull(obj, ok, err)
    b.block(err, cold=True)
    if e.frameless is not None:
        e.emit_frameless_throw(op.instr, state)

    elif state.callee is not None:
        e.emit_pure_callee_raised(op.instr, state)

    else:
        exc = check.not_none(b.call(e.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
        e.call_out_aside(op.instr, state)
        b.call(e.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)
        b.jmp(e.raised(op.instr, state))

    b.block(ok)
    return b.sr_steal(obj)


# CO_GENERATOR | CO_COROUTINE | CO_ITERABLE_COROUTINE | CO_ASYNC_GENERATOR: heap frames need owned cell refs.
_CO_HEAP_FRAME = 0x20 | 0x80 | 0x100 | 0x200


@lowers(CopyFreeVars)
def _copy_free_vars(e: Emitter, op: CopyFreeVars) -> MirValue | None:
    b = e.b
    func = (
        e.frameless.func
        if e.frameless is not None
        else b.sr_as_obj_borrow(b.load(b.add(e.frame, _OBJ.frame_funcobj_offset), ty=Ty.L))
    )
    closure = b.load(b.add(func, _OBJ.function_closure_offset), ty=Ty.L)

    # Non-generator/coroutine thread-stack frames keep `f_funcobj` (and its immutable `func_closure` tuple of cells)
    # alive until after `localsplus` is cleared, and `_PyFrame_Copy` runs `PyStackRef_MakeHeapSafe` if a frame ever
    # escapes to the heap: storing borrowed stackrefs skips all entry INCREFs and all teardown DECREFs.
    borrow = not (e.code.co_flags & _CO_HEAP_FRAME)
    for i in range(op.count):
        cell = b.load(b.add(closure, _OBJ.tuple_items_offset + 8 * i), ty=Ty.L)
        b.store(b.sr_borrow(cell) if borrow else b.sr_new(cell), e.local_slot(op.base + i), ty=Ty.L)

    return None
