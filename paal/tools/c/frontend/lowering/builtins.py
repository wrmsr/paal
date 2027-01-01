"""Lowering for GCC/Clang/C11 compiler builtins (`__builtin_*` and `__atomic_*`)."""
import typing as ta

from .....asm.arches import Arch
from .....utils import check
from ...errors import LowerError
from ...errors import TypeCheckError
from ...ir import IR_F32
from ...ir import IR_F64
from ...ir import IR_I32
from ...ir import IR_I64
from ...ir import IR_PTR
from ...ir import IR_U8
from ...ir import IR_U16
from ...ir import IR_U32
from ...ir import IR_U64
from ...ir import IR_VOID
from ...ir import AtomicCas
from ...ir import AtomicFence
from ...ir import AtomicLoad
from ...ir import AtomicRmw
from ...ir import AtomicRmwKind
from ...ir import AtomicStore
from ...ir import BinOp
from ...ir import BinOpKind
from ...ir import Blit
from ...ir import Call
from ...ir import CallArg
from ...ir import Cast
from ...ir import CmpOp
from ...ir import CmpPred
from ...ir import DynAlloca
from ...ir import FloatConst
from ...ir import IntConst
from ...ir import IrValue
from ...ir import Load
from ...ir import MemoryOrder
from ...ir import ReadTp
from ...ir import Reg
from ...ir import ScalarType
from ...ir import Store
from ...ir import SymAddr
from ...ir import UnaryOp
from ...ir import UnaryOpKind
from ...ir import Unreachable
from ...ir import VaStart
from ...ir import ZeroMem
from ...parsing import CallExpr
from ...parsing import CastExpr
from ...parsing import ExprNode
from ...parsing import IdentExpr
from ...parsing import SourceSpan
from ...parsing import StringLitExpr
from ...targets import TargetOs
from ...types import C_BOOL
from ...types import C_DOUBLE
from ...types import C_FLOAT
from ...types import C_INT
from ...types import C_LONG
from ...types import C_UINT
from ...types import C_ULONG
from ...types import C_USHORT
from ...types import C_VOID
from ...types import C_VOID_PTR
from ...types import CType
from ...types import FuncParamType
from ...types import FuncType
from ...types import PtrType
from ...types import RecordRefType
from ...types import as_int_type
from ...types import decay_type
from ...types import is_atomic_type
from ...types import is_volatile_type
from ...types import strip_atomic
from ..literals import parse_string_parts_typed
from ..scopes import SymKind
from .state import LoweringState
from .state import LValue
from .state import TypedVal


##


ATOMIC_RMW_BUILTINS: ta.Mapping[str, AtomicRmwKind] = frozendict({
    '__atomic_exchange_n': AtomicRmwKind.XCHG,
    '__atomic_fetch_add': AtomicRmwKind.ADD,
    '__atomic_fetch_sub': AtomicRmwKind.SUB,
    '__atomic_fetch_and': AtomicRmwKind.AND,
    '__atomic_fetch_or': AtomicRmwKind.OR,
    '__atomic_fetch_xor': AtomicRmwKind.XOR,
})


_MAX_INLINE_MEMCPY = 64
_MAX_INLINE_MEMMOVE = 32
_MAX_INLINE_MEMSET = 64
_MAX_INLINE_MEMCMP_EQ = 16

_PLAIN_MEM_BUILTINS: frozenset[str] = frozenset({
    'memcpy',
    'memmove',
    'memset',
    'strlen',
})


def _chunk_sizes(n: int) -> tuple[tuple[int, ScalarType], ...]:
    """Decompose `n` bytes into descending 8/4/2/1-byte unsigned scalar chunks."""

    out: list[tuple[int, ScalarType]] = []
    off = 0
    for sz, sty in ((8, IR_U64), (4, IR_U32), (2, IR_U16), (1, IR_U8)):
        while off + sz <= n:
            out.append((off, sty))
            off += sz
    return tuple(out)


def _extract_string_literal(node: ExprNode) -> StringLitExpr | None:
    cur: ExprNode = node
    while isinstance(cur, CastExpr):
        cur = cur.expr
    return cur if isinstance(cur, StringLitExpr) else None


def parse_mem_order(raw: int) -> MemoryOrder:
    for mo in MemoryOrder:
        if mo.value == raw:
            return mo
    return MemoryOrder.SEQ_CST


class BuiltinLowerer:
    """Lowers `__builtin_*` and `__atomic_*` calls into typed C-IR instructions."""

    def __init__(
            self,
            state: LoweringState,
            *,
            lower_expr: ta.Callable[[ExprNode], TypedVal],
            lower_lvalue: ta.Callable[[ExprNode], LValue],
            infer_expr_type: ta.Callable[[ExprNode], CType],
    ) -> None:
        super().__init__()

        self._s = state
        self._lower_expr = lower_expr
        self._lower_lvalue = lower_lvalue
        self._infer_expr_type = infer_expr_type

    def infer_builtin_return_type(self, name: str, args: ta.Sequence[ExprNode]) -> CType | None:
        if name == '__builtin_choose_expr' and len(args) >= 3:
            cond = self._s.const_eval.eval_int(args[0])
            return self._infer_expr_type(args[1] if cond != 0 else args[2])

        if name in ('__atomic_load_n', *ATOMIC_RMW_BUILTINS) and args:
            pty = decay_type(self._infer_expr_type(args[0]))
            if isinstance(pty, PtrType):
                return strip_atomic(pty.pointee)

        if name == '__builtin_bswap16':
            return C_USHORT

        if name == '__builtin_bswap32':
            return C_UINT

        if name == '__builtin_bswap64':
            return C_ULONG

        if name in (
            '__builtin_thread_pointer',
            '__builtin_frame_address',
            '__builtin_alloca',
            '__builtin_assume_aligned',
        ):
            return C_VOID_PTR

        if name in (
            '__builtin_inff',
            '__builtin_huge_valf',
            '__builtin_nanf',
            '__builtin_fabsf',
            '__builtin_copysignf',
        ):
            return C_FLOAT

        if name in (
            '__builtin_inf',
            '__builtin_infl',
            '__builtin_huge_val',
            '__builtin_huge_vall',
            '__builtin_nan',
            '__builtin_nanl',
            '__builtin_fabs',
            '__builtin_fabsl',
            '__builtin_copysign',
            '__builtin_copysignl',
        ):
            return C_DOUBLE

        if name in (
            '__builtin_signbit',
            '__builtin_signbitf',
            '__builtin_signbitl',
            '__builtin_isnan',
            '__builtin_isinf',
            '__builtin_isfinite',
        ):
            return C_INT

        if name == '__builtin_object_size':
            return C_ULONG

        if name in ('__builtin_expect', '__builtin_expect_with_probability'):
            return C_LONG

        if name == '__builtin___clear_cache':
            return C_VOID

        if name in ('__builtin_add_overflow', '__builtin_sub_overflow', '__builtin_mul_overflow'):
            return C_BOOL

        return None

    def _require_args(
            self,
            name: str,
            args: ta.Sequence[ExprNode],
            min_args: int,
            span: SourceSpan,
    ) -> None:
        if len(args) < min_args:
            raise TypeCheckError(
                f'{name} requires at least {min_args} argument(s), got {len(args)}',
                location=span.to_location(),
            )

    def try_lower_call(
            self,
            name: str,
            args: ta.Sequence[ExprNode],
            span: SourceSpan,
    ) -> TypedVal | None:
        fb = self._s.cur_fb()

        if name == '__builtin_va_start':
            self._require_args(name, args, 1, span)
            ap_val = self._va_list_ptr(args[0])
            fb.emit(VaStart(ap_val))
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name == '__builtin_va_end':
            if args:
                self._lower_expr(args[0])
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name == '__builtin_va_copy':
            self._require_args(name, args, 2, span)
            dst_lv = self._lower_lvalue(args[0])
            dst_ptr = self._va_list_ptr(args[0])
            src_ptr = self._va_list_ptr(args[1])
            if isinstance(dst_lv.ty, PtrType) and isinstance(dst_lv.ty.pointee, RecordRefType):
                copy_sz = self._s.layout.size_of(dst_lv.ty.pointee)
            else:
                copy_sz = self._s.layout.size_of(dst_lv.ty)
            fb.emit(Blit(dst=dst_ptr, src=src_ptr, size=copy_sz))
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name in ('__builtin_expect', '__builtin_expect_with_probability'):
            self._require_args(name, args, 2, span)
            return self._s.convert(self._lower_expr(args[0]), C_LONG)

        if name == '__builtin_unreachable':
            fb.terminate(Unreachable())
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name == '__builtin_constant_p':
            return TypedVal(IntConst(0, IR_I32), C_INT)

        if name in ('__builtin_prefetch', '__builtin_assume'):
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name == '__builtin___clear_cache':
            self._require_args(name, args, 2, span)
            return self._lower_clear_cache(args)

        if name == '__builtin_assume_aligned':
            self._require_args(name, args, 1, span)
            return self._s.convert(self._lower_expr(args[0]), C_VOID_PTR)

        if name == '__builtin_thread_pointer':
            reg = fb.fresh_reg(IR_PTR, prefix='tp_')
            fb.emit(ReadTp(reg))
            return TypedVal(reg, C_VOID_PTR)

        if name == '__builtin_frame_address':
            level = self._s.const_eval.eval_int(args[0]) if args else 0
            if level != 0:
                raise LowerError(
                    f'__builtin_frame_address only supports level 0, got {level}',
                    location=span.to_location(),
                )

            if self._s.frame_addr_slot is None:
                self._s.frame_addr_slot = fb.alloca(8, 8, prefix='fp_')

            return TypedVal(self._s.frame_addr_slot, C_VOID_PTR)

        if name in ('__builtin_inff', '__builtin_huge_valf'):
            return TypedVal(FloatConst(float('inf'), IR_F32), C_FLOAT)

        if name in ('__builtin_inf', '__builtin_infl', '__builtin_huge_val', '__builtin_huge_vall'):
            return TypedVal(FloatConst(float('inf'), IR_F64), C_DOUBLE)

        if name == '__builtin_nanf':
            return TypedVal(FloatConst(float('nan'), IR_F32), C_FLOAT)

        if name in ('__builtin_nan', '__builtin_nanl'):
            return TypedVal(FloatConst(float('nan'), IR_F64), C_DOUBLE)

        if name in ('__builtin_signbit', '__builtin_signbitf', '__builtin_signbitl'):
            self._require_args(name, args, 1, span)
            return self._lower_signbit(name, args[0])

        if name in ('__builtin_fabsf', '__builtin_fabs', '__builtin_fabsl'):
            self._require_args(name, args, 1, span)
            return self._lower_fabs(name, args[0])

        if name in ('__builtin_copysignf', '__builtin_copysign', '__builtin_copysignl'):
            self._require_args(name, args, 2, span)
            return self._lower_copysign(name, args[0], args[1])

        if name in ('__builtin_isnan', '__builtin_isinf', '__builtin_isfinite'):
            self._require_args(name, args, 1, span)
            return self._lower_fp_classify(name, args[0])

        if name == '__builtin_object_size':
            kind = self._s.const_eval.eval_int(args[1]) if len(args) >= 2 else 0
            # Conservative unknown-size result per GCC/Clang spec: (size_t)-1 for upper-bound (0/1), 0 for lower (2/3).
            val = 0 if (kind & 2) else 0xFFFFFFFFFFFFFFFF
            return TypedVal(IntConst(val, IR_U64), C_ULONG)

        if name == '__builtin_alloca':
            self._require_args(name, args, 1, span)
            sz_tv = self._s.convert(self._lower_expr(args[0]), C_LONG)
            reg = fb.fresh_reg(IR_PTR, prefix='alloca_')
            fb.emit(DynAlloca(reg, sz_tv.val, 16))
            return TypedVal(reg, C_VOID_PTR)

        if name == '__builtin_trap':
            fb.terminate(Unreachable())
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name == '__builtin_choose_expr':
            self._require_args(name, args, 3, span)
            cond = self._s.const_eval.eval_int(args[0])
            return self._lower_expr(args[1] if cond != 0 else args[2])

        if name in (
            '__builtin_memcpy',
            '__builtin_memmove',
            '__builtin_memset',
            '__builtin_memcmp',
            '__builtin_strlen',
        ):
            libc_name = name[len('__builtin_'):]
            expanded = self._try_expand_mem_builtin(libc_name, args)
            if expanded is not None:
                return expanded
            return self._lower_libc_call(libc_name, args)

        if name in _PLAIN_MEM_BUILTINS and self._can_expand_plain_libc(name):
            expanded = self._try_expand_mem_builtin(name, args)
            if expanded is not None:
                return expanded

        if name in ('__builtin_bswap16', '__builtin_bswap32', '__builtin_bswap64'):
            self._require_args(name, args, 1, span)
            return self._lower_bswap(name, args[0])

        if name in ('__builtin_clz', '__builtin_clzl', '__builtin_clzll'):
            self._require_args(name, args, 1, span)
            return self._lower_bitcount('clz', name, args[0])

        if name in ('__builtin_ctz', '__builtin_ctzl', '__builtin_ctzll'):
            self._require_args(name, args, 1, span)
            return self._lower_bitcount('ctz', name, args[0])

        if name in ('__builtin_popcount', '__builtin_popcountl', '__builtin_popcountll'):
            self._require_args(name, args, 1, span)
            return self._lower_bitcount('popcount', name, args[0])

        if name in ('__builtin_add_overflow', '__builtin_sub_overflow', '__builtin_mul_overflow'):
            self._require_args(name, args, 3, span)
            return self._lower_arith_overflow(name, args, span)

        return self._try_lower_atomic(name, args, span)

    def _lower_clear_cache(self, args: ta.Sequence[ExprNode]) -> TypedVal:
        fb = self._s.cur_fb()
        start = self._s.convert(self._lower_expr(args[0]), C_VOID_PTR).val
        end = self._s.convert(self._lower_expr(args[1]), C_VOID_PTR).val
        if self._s.target.arch is Arch.AMD64:
            # x86-64 maintains hardware D-cache/I-cache coherence; evaluating arguments is sufficient.
            return TypedVal(IntConst(0, IR_I32), C_VOID)
        if self._s.target.os is TargetOs.DARWIN:
            s_i = fb.fresh_reg(IR_I64, prefix='cc_s_')
            e_i = fb.fresh_reg(IR_I64, prefix='cc_e_')
            sz = fb.fresh_reg(IR_I64, prefix='cc_sz_')
            fb.emit(Cast(s_i, start, IR_I64))
            fb.emit(Cast(e_i, end, IR_I64))
            fb.emit(BinOp(sz, BinOpKind.SUB, e_i, s_i))
            fb.emit(
                Call(None, SymAddr('sys_icache_invalidate'), (CallArg(start, IR_PTR), CallArg(sz, IR_I64)), IR_VOID),
            )
            return TypedVal(IntConst(0, IR_I32), C_VOID)
        fb.emit(Call(None, SymAddr('__clear_cache'), (CallArg(start, IR_PTR), CallArg(end, IR_PTR)), IR_VOID))
        return TypedVal(IntConst(0, IR_I32), C_VOID)

    def _lower_signbit(self, name: str, arg_node: ExprNode) -> TypedVal:
        fb = self._s.cur_fb()
        val = self._lower_expr(arg_node)
        is_f32 = name == '__builtin_signbitf' or (name == '__builtin_signbit' and val.ty == C_FLOAT)
        if is_f32:
            fv = self._s.convert(val, C_FLOAT).val
            slot = fb.alloca(4, 4, prefix='sb_')
            fb.emit(Store(slot, fv, IR_F32))
            bits = fb.fresh_reg(IR_U32, prefix='sb_u_')
            fb.emit(Load(bits, slot, IR_U32))
            sign = fb.fresh_reg(IR_U32, prefix='sb_s_')
            fb.emit(BinOp(sign, BinOpKind.SHR, bits, IntConst(31, IR_U32)))
            res = fb.fresh_reg(IR_I32, prefix='sb_i_')
            fb.emit(Cast(res, sign, IR_I32))
            return TypedVal(res, C_INT)
        dv = self._s.convert(val, C_DOUBLE).val
        slot = fb.alloca(8, 8, prefix='sb_')
        fb.emit(Store(slot, dv, IR_F64))
        bits = fb.fresh_reg(IR_U64, prefix='sb_u_')
        fb.emit(Load(bits, slot, IR_U64))
        sign = fb.fresh_reg(IR_U64, prefix='sb_s_')
        fb.emit(BinOp(sign, BinOpKind.SHR, bits, IntConst(63, IR_U64)))
        res = fb.fresh_reg(IR_I32, prefix='sb_i_')
        fb.emit(Cast(res, sign, IR_I32))
        return TypedVal(res, C_INT)

    def _lower_fabs(self, name: str, arg_node: ExprNode) -> TypedVal:
        fb = self._s.cur_fb()
        val = self._lower_expr(arg_node)

        if name == '__builtin_fabsf':
            fv = self._s.convert(val, C_FLOAT).val
            slot = fb.alloca(4, 4, prefix='fabs_')
            fb.emit(Store(slot, fv, IR_F32))
            bits = fb.fresh_reg(IR_U32, prefix='fabs_u_')
            fb.emit(Load(bits, slot, IR_U32))
            cleared = fb.fresh_reg(IR_U32, prefix='fabs_m_')
            fb.emit(BinOp(cleared, BinOpKind.AND, bits, IntConst(0x7FFFFFFF, IR_U32)))
            fb.emit(Store(slot, cleared, IR_U32))
            res = fb.fresh_reg(IR_F32, prefix='fabs_r_')
            fb.emit(Load(res, slot, IR_F32))
            return TypedVal(res, C_FLOAT)

        dv = self._s.convert(val, C_DOUBLE).val
        slot = fb.alloca(8, 8, prefix='fabs_')
        fb.emit(Store(slot, dv, IR_F64))
        bits = fb.fresh_reg(IR_U64, prefix='fabs_u_')
        fb.emit(Load(bits, slot, IR_U64))
        cleared = fb.fresh_reg(IR_U64, prefix='fabs_m_')
        fb.emit(BinOp(cleared, BinOpKind.AND, bits, IntConst(0x7FFFFFFFFFFFFFFF, IR_U64)))
        fb.emit(Store(slot, cleared, IR_U64))
        res = fb.fresh_reg(IR_F64, prefix='fabs_r_')
        fb.emit(Load(res, slot, IR_F64))
        return TypedVal(res, C_DOUBLE)

    def _lower_copysign(self, name: str, mag_node: ExprNode, sgn_node: ExprNode) -> TypedVal:
        fb = self._s.cur_fb()
        mag_v = self._lower_expr(mag_node)
        sgn_v = self._lower_expr(sgn_node)

        if name == '__builtin_copysignf':
            mf = self._s.convert(mag_v, C_FLOAT).val
            sf = self._s.convert(sgn_v, C_FLOAT).val
            mslot = fb.alloca(4, 4, prefix='cs_m_')
            sslot = fb.alloca(4, 4, prefix='cs_s_')
            fb.emit(Store(mslot, mf, IR_F32))
            fb.emit(Store(sslot, sf, IR_F32))
            mb = fb.fresh_reg(IR_U32, prefix='cs_mb_')
            sb = fb.fresh_reg(IR_U32, prefix='cs_sb_')
            fb.emit(Load(mb, mslot, IR_U32))
            fb.emit(Load(sb, sslot, IR_U32))
            m_clr = fb.fresh_reg(IR_U32, prefix='cs_mc_')
            s_bit = fb.fresh_reg(IR_U32, prefix='cs_sm_')
            comb = fb.fresh_reg(IR_U32, prefix='cs_c_')
            fb.emit(BinOp(m_clr, BinOpKind.AND, mb, IntConst(0x7FFFFFFF, IR_U32)))
            fb.emit(BinOp(s_bit, BinOpKind.AND, sb, IntConst(0x80000000, IR_U32)))
            fb.emit(BinOp(comb, BinOpKind.OR, m_clr, s_bit))
            fb.emit(Store(mslot, comb, IR_U32))
            res = fb.fresh_reg(IR_F32, prefix='cs_r_')
            fb.emit(Load(res, mslot, IR_F32))
            return TypedVal(res, C_FLOAT)

        md = self._s.convert(mag_v, C_DOUBLE).val
        sd = self._s.convert(sgn_v, C_DOUBLE).val
        mslot = fb.alloca(8, 8, prefix='cs_m_')
        sslot = fb.alloca(8, 8, prefix='cs_s_')
        fb.emit(Store(mslot, md, IR_F64))
        fb.emit(Store(sslot, sd, IR_F64))
        mb = fb.fresh_reg(IR_U64, prefix='cs_mb_')
        sb = fb.fresh_reg(IR_U64, prefix='cs_sb_')
        fb.emit(Load(mb, mslot, IR_U64))
        fb.emit(Load(sb, sslot, IR_U64))
        m_clr = fb.fresh_reg(IR_U64, prefix='cs_mc_')
        s_bit = fb.fresh_reg(IR_U64, prefix='cs_sm_')
        comb = fb.fresh_reg(IR_U64, prefix='cs_c_')
        fb.emit(BinOp(m_clr, BinOpKind.AND, mb, IntConst(0x7FFFFFFFFFFFFFFF, IR_U64)))
        fb.emit(BinOp(s_bit, BinOpKind.AND, sb, IntConst(0x8000000000000000, IR_U64)))
        fb.emit(BinOp(comb, BinOpKind.OR, m_clr, s_bit))
        fb.emit(Store(mslot, comb, IR_U64))
        res = fb.fresh_reg(IR_F64, prefix='cs_r_')
        fb.emit(Load(res, mslot, IR_F64))
        return TypedVal(res, C_DOUBLE)

    def _lower_fp_classify(self, name: str, arg_node: ExprNode) -> TypedVal:
        fb = self._s.cur_fb()
        val = self._lower_expr(arg_node)
        is_f32 = val.ty == C_FLOAT

        if name == '__builtin_isnan':
            fv = self._s.convert(val, C_FLOAT if is_f32 else C_DOUBLE).val
            res = fb.fresh_reg(IR_I32, prefix='isnan_')
            fb.emit(CmpOp(res, CmpPred.NE, fv, fv))
            return TypedVal(res, C_INT)

        if is_f32:
            fv = self._s.convert(val, C_FLOAT).val
            slot = fb.alloca(4, 4, prefix='fpc_')
            fb.emit(Store(slot, fv, IR_F32))
            bits = fb.fresh_reg(IR_U32, prefix='fpc_u_')
            fb.emit(Load(bits, slot, IR_U32))
            if name == '__builtin_isfinite':
                exp = fb.fresh_reg(IR_U32, prefix='fpc_e_')
                fb.emit(BinOp(exp, BinOpKind.AND, bits, IntConst(0x7F800000, IR_U32)))
                res = fb.fresh_reg(IR_I32, prefix='isfin_')
                fb.emit(CmpOp(res, CmpPred.NE, exp, IntConst(0x7F800000, IR_U32)))
                return TypedVal(res, C_INT)

            mag = fb.fresh_reg(IR_U32, prefix='fpc_m_')
            fb.emit(BinOp(mag, BinOpKind.AND, bits, IntConst(0x7FFFFFFF, IR_U32)))
            res = fb.fresh_reg(IR_I32, prefix='isinf_')
            fb.emit(CmpOp(res, CmpPred.EQ, mag, IntConst(0x7F800000, IR_U32)))
            return TypedVal(res, C_INT)

        dv = self._s.convert(val, C_DOUBLE).val
        slot = fb.alloca(8, 8, prefix='fpc_')
        fb.emit(Store(slot, dv, IR_F64))
        bits = fb.fresh_reg(IR_U64, prefix='fpc_u_')
        fb.emit(Load(bits, slot, IR_U64))
        if name == '__builtin_isfinite':
            exp = fb.fresh_reg(IR_U64, prefix='fpc_e_')
            fb.emit(BinOp(exp, BinOpKind.AND, bits, IntConst(0x7FF0000000000000, IR_U64)))
            res = fb.fresh_reg(IR_I32, prefix='isfin_')
            fb.emit(CmpOp(res, CmpPred.NE, exp, IntConst(0x7FF0000000000000, IR_U64)))
            return TypedVal(res, C_INT)

        mag = fb.fresh_reg(IR_U64, prefix='fpc_m_')
        fb.emit(BinOp(mag, BinOpKind.AND, bits, IntConst(0x7FFFFFFFFFFFFFFF, IR_U64)))
        res = fb.fresh_reg(IR_I32, prefix='isinf_')
        fb.emit(CmpOp(res, CmpPred.EQ, mag, IntConst(0x7FF0000000000000, IR_U64)))
        return TypedVal(res, C_INT)

    def _va_list_ptr(self, node: ExprNode) -> IrValue:
        lv = self._lower_lvalue(node)
        if isinstance(lv.ty, PtrType) and isinstance(lv.ty.pointee, RecordRefType):
            return self._lower_expr(node).val
        return lv.addr

    def _try_lower_atomic(
            self,
            name: str,
            args: ta.Sequence[ExprNode],
            span: SourceSpan,
    ) -> TypedVal | None:
        fb = self._s.cur_fb()

        if name in ('__atomic_thread_fence', '__atomic_signal_fence'):
            order = parse_mem_order(self._s.const_eval.eval_int(args[0])) if args else MemoryOrder.SEQ_CST
            fb.emit(AtomicFence(order))
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name == '__atomic_load_n':
            self._require_args(name, args, 1, span)
            ptr_tv = self._lower_expr(args[0])
            pty = decay_type(ptr_tv.ty)
            if not isinstance(pty, PtrType):
                raise TypeCheckError('__atomic_load_n requires pointer argument', location=span.to_location())

            val_cty = strip_atomic(pty.pointee)
            val_ir = self._s.typeconv.to_ir_scalar(val_cty)
            order = parse_mem_order(self._s.const_eval.eval_int(args[1])) if len(args) > 1 else MemoryOrder.SEQ_CST
            is_vol = is_volatile_type(pty.pointee)
            res = fb.fresh_reg(val_ir)
            fb.emit(AtomicLoad(res, ptr_tv.val, val_ir, order, volatile=is_vol))
            return TypedVal(res, val_cty)

        if name == '__atomic_load':
            self._require_args(name, args, 2, span)
            ptr_tv = self._lower_expr(args[0])
            ret_tv = self._lower_expr(args[1])
            pty = decay_type(ptr_tv.ty)
            if not isinstance(pty, PtrType):
                raise TypeCheckError('__atomic_load requires pointer argument', location=span.to_location())

            val_cty = strip_atomic(pty.pointee)
            val_ir = self._s.typeconv.to_ir_scalar(val_cty)
            order = parse_mem_order(self._s.const_eval.eval_int(args[2])) if len(args) > 2 else MemoryOrder.SEQ_CST
            is_vol = is_volatile_type(pty.pointee)
            res = fb.fresh_reg(val_ir)
            fb.emit(AtomicLoad(res, ptr_tv.val, val_ir, order, volatile=is_vol))
            fb.emit(Store(ret_tv.val, res, val_ir))
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name == '__atomic_store_n':
            self._require_args(name, args, 2, span)
            ptr_tv = self._lower_expr(args[0])
            pty = decay_type(ptr_tv.ty)
            if not isinstance(pty, PtrType):
                raise TypeCheckError('__atomic_store_n requires pointer argument', location=span.to_location())

            val_cty = strip_atomic(pty.pointee)
            val_tv = self._s.convert(self._lower_expr(args[1]), val_cty)
            val_ir = self._s.typeconv.to_ir_scalar(val_cty)
            order = parse_mem_order(self._s.const_eval.eval_int(args[2])) if len(args) > 2 else MemoryOrder.SEQ_CST
            is_vol = is_volatile_type(pty.pointee)
            fb.emit(AtomicStore(ptr_tv.val, val_tv.val, val_ir, order, volatile=is_vol))
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name == '__atomic_store':
            self._require_args(name, args, 2, span)
            ptr_tv = self._lower_expr(args[0])
            valp_tv = self._lower_expr(args[1])
            pty = decay_type(ptr_tv.ty)
            if not isinstance(pty, PtrType):
                raise TypeCheckError('__atomic_store requires pointer argument', location=span.to_location())

            val_cty = strip_atomic(pty.pointee)
            val_ir = self._s.typeconv.to_ir_scalar(val_cty)
            order = parse_mem_order(self._s.const_eval.eval_int(args[2])) if len(args) > 2 else MemoryOrder.SEQ_CST
            is_vol = is_volatile_type(pty.pointee)
            loaded = fb.fresh_reg(val_ir)
            fb.emit(Load(loaded, valp_tv.val, val_ir))
            fb.emit(AtomicStore(ptr_tv.val, loaded, val_ir, order, volatile=is_vol))
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name == '__atomic_exchange':
            self._require_args(name, args, 3, span)
            ptr_tv = self._lower_expr(args[0])
            valp_tv = self._lower_expr(args[1])
            retp_tv = self._lower_expr(args[2])
            pty = decay_type(ptr_tv.ty)
            if not isinstance(pty, PtrType):
                raise TypeCheckError('__atomic_exchange requires pointer argument', location=span.to_location())
            val_cty = strip_atomic(pty.pointee)
            val_ir = self._s.typeconv.to_ir_scalar(val_cty)
            order = parse_mem_order(self._s.const_eval.eval_int(args[3])) if len(args) > 3 else MemoryOrder.SEQ_CST
            val_reg = fb.fresh_reg(val_ir)
            fb.emit(Load(val_reg, valp_tv.val, val_ir))
            old_reg = fb.fresh_reg(val_ir)
            fb.emit(AtomicRmw(old_reg, AtomicRmwKind.XCHG, ptr_tv.val, val_reg, val_ir, order))
            fb.emit(Store(retp_tv.val, old_reg, val_ir))
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name in ATOMIC_RMW_BUILTINS:
            self._require_args(name, args, 2, span)
            ptr_tv = self._lower_expr(args[0])
            pty = decay_type(ptr_tv.ty)
            if not isinstance(pty, PtrType):
                raise TypeCheckError(f'{name} requires pointer argument', location=span.to_location())
            val_cty = strip_atomic(pty.pointee)
            val_tv = self._s.convert(self._lower_expr(args[1]), val_cty)
            val_ir = self._s.typeconv.to_ir_scalar(val_cty)
            order = parse_mem_order(self._s.const_eval.eval_int(args[2])) if len(args) > 2 else MemoryOrder.SEQ_CST
            res = fb.fresh_reg(val_ir)
            fb.emit(AtomicRmw(res, ATOMIC_RMW_BUILTINS[name], ptr_tv.val, val_tv.val, val_ir, order))
            return TypedVal(res, val_cty)

        if name in ('__atomic_compare_exchange_n', '__atomic_compare_exchange'):
            self._require_args(name, args, 3, span)
            ptr_tv = self._lower_expr(args[0])
            exp_tv = self._lower_expr(args[1])
            pty = decay_type(ptr_tv.ty)
            if not isinstance(pty, PtrType):
                raise TypeCheckError(f'{name} requires pointer argument', location=span.to_location())
            val_cty = strip_atomic(pty.pointee)
            val_ir = self._s.typeconv.to_ir_scalar(val_cty)
            if name == '__atomic_compare_exchange':
                desp_tv = self._lower_expr(args[2])
                des_reg = fb.fresh_reg(val_ir)
                fb.emit(Load(des_reg, desp_tv.val, val_ir))
                des_val: IrValue = des_reg
            else:
                des_val = self._s.convert(self._lower_expr(args[2]), val_cty).val
            weak = bool(self._s.const_eval.eval_int(args[3])) if len(args) > 3 else False
            succ = parse_mem_order(self._s.const_eval.eval_int(args[4])) if len(args) > 4 else MemoryOrder.SEQ_CST
            fail = parse_mem_order(self._s.const_eval.eval_int(args[5])) if len(args) > 5 else MemoryOrder.SEQ_CST
            res = fb.fresh_reg(IR_I32)
            fb.emit(AtomicCas(res, ptr_tv.val, exp_tv.val, des_val, val_ir, weak, succ, fail))
            return self._s.convert(TypedVal(res, C_INT), C_BOOL)

        return None

    def _can_expand_plain_libc(self, name: str) -> bool:
        if not self._s.allows_libc_builtin(name):
            return False
        if name in self._s.defined_symbols:
            return False
        sym = self._s.scopes.lookup_symbol(name)
        if sym is None:
            return True
        return sym.kind is SymKind.FUNC and sym.ir_name == name

    def _try_expand_mem_builtin(self, libc_name: str, args: ta.Sequence[ExprNode]) -> TypedVal | None:
        if libc_name == 'memcpy' and len(args) == 3:
            n = self._s.const_eval.try_eval_pure_int(args[2])
            if n is not None and 0 <= n <= _MAX_INLINE_MEMCPY:
                dst = self._s.convert(self._lower_expr(args[0]), C_VOID_PTR).val
                src = self._s.convert(self._lower_expr(args[1]), C_VOID_PTR).val
                if n > 0:
                    self._s.cur_fb().emit(Blit(dst=dst, src=src, size=n))
                return TypedVal(dst, C_VOID_PTR)
            return None

        if libc_name == 'memmove' and len(args) == 3:
            n = self._s.const_eval.try_eval_pure_int(args[2])
            if n is not None and 0 <= n <= _MAX_INLINE_MEMMOVE:
                fb = self._s.cur_fb()
                dst = self._s.convert(self._lower_expr(args[0]), C_VOID_PTR).val
                src = self._s.convert(self._lower_expr(args[1]), C_VOID_PTR).val
                if n == 0:
                    return TypedVal(dst, C_VOID_PTR)
                chunks = _chunk_sizes(n)
                # Load every chunk before issuing any store so overlapping regions copy identically to memmove.
                loaded: list[tuple[int, ScalarType, Reg]] = []
                for off, sty in chunks:
                    s_addr = self._s.ptr_add_const(src, off)
                    reg = fb.fresh_reg(sty, prefix='mmv_')
                    fb.emit(Load(reg, s_addr, sty))
                    loaded.append((off, sty, reg))
                for off, sty, reg in loaded:
                    d_addr = self._s.ptr_add_const(dst, off)
                    fb.emit(Store(d_addr, reg, sty))
                return TypedVal(dst, C_VOID_PTR)
            return None

        if libc_name == 'memset' and len(args) == 3:
            n = self._s.const_eval.try_eval_pure_int(args[2])
            if n is not None and 0 <= n <= _MAX_INLINE_MEMSET:
                fb = self._s.cur_fb()
                dst = self._s.convert(self._lower_expr(args[0]), C_VOID_PTR).val
                c_const = self._s.const_eval.try_eval_pure_int(args[1])
                if c_const is None:
                    c_val = self._s.convert(self._lower_expr(args[1]), C_UINT).val
                else:
                    c_val = None
                if n == 0:
                    return TypedVal(dst, C_VOID_PTR)
                if c_const is not None and (c_const & 0xFF) == 0:
                    fb.emit(ZeroMem(dst=dst, size=n))
                    return TypedVal(dst, C_VOID_PTR)
                self._emit_inline_memset_chunks(dst, n, c_const=c_const, c_val=c_val)
                return TypedVal(dst, C_VOID_PTR)
            return None

        if libc_name == 'strlen' and len(args) == 1:
            slit = _extract_string_literal(args[0])
            if slit is not None:
                raw, esz = parse_string_parts_typed(slit.parts)
                if esz == 1:
                    nul = raw.find(b'\x00')
                    length = len(raw) if nul < 0 else nul
                    return TypedVal(IntConst(length, IR_U64), C_ULONG)
            return None

        return None

    def _emit_inline_memset_chunks(
            self,
            dst: IrValue,
            n: int,
            *,
            c_const: int | None,
            c_val: IrValue | None,
    ) -> None:
        fb = self._s.cur_fb()
        chunks = _chunk_sizes(n)
        needed_widths = {sty.byte_size for _, sty in chunks}

        val_by_width: dict[int, IrValue] = {}
        if c_const is not None:
            b = c_const & 0xFF
            if 8 in needed_widths:
                val_by_width[8] = IntConst(b * 0x0101010101010101, IR_U64)
            if 4 in needed_widths:
                val_by_width[4] = IntConst(b * 0x01010101, IR_U32)
            if 2 in needed_widths:
                val_by_width[2] = IntConst(b * 0x0101, IR_U16)
            if 1 in needed_widths:
                val_by_width[1] = IntConst(b, IR_U8)
        else:
            b32 = fb.fresh_reg(IR_U32, prefix='msb_')
            fb.emit(BinOp(b32, BinOpKind.AND, check.not_none(c_val), IntConst(0xFF, IR_U32)))
            w64: IrValue | None = None
            if 8 in needed_widths:
                b64 = fb.fresh_reg(IR_U64, prefix='msb64_')
                fb.emit(Cast(b64, b32, IR_U64))
                w64_r = fb.fresh_reg(IR_U64, prefix='msw64_')
                fb.emit(BinOp(w64_r, BinOpKind.MUL, b64, IntConst(0x0101010101010101, IR_U64)))
                w64 = w64_r
                val_by_width[8] = w64_r
            if 4 in needed_widths:
                w32_r = fb.fresh_reg(IR_U32, prefix='msw32_')
                if w64 is not None:
                    fb.emit(Cast(w32_r, w64, IR_U32))
                else:
                    fb.emit(BinOp(w32_r, BinOpKind.MUL, b32, IntConst(0x01010101, IR_U32)))
                val_by_width[4] = w32_r
            if 2 in needed_widths:
                w16_r = fb.fresh_reg(IR_U16, prefix='msw16_')
                if w64 is not None:
                    fb.emit(Cast(w16_r, w64, IR_U16))
                elif 4 in val_by_width:
                    fb.emit(Cast(w16_r, val_by_width[4], IR_U16))
                else:
                    t16 = fb.fresh_reg(IR_U32, prefix='msw16t_')
                    fb.emit(BinOp(t16, BinOpKind.MUL, b32, IntConst(0x0101, IR_U32)))
                    fb.emit(Cast(w16_r, t16, IR_U16))
                val_by_width[2] = w16_r
            if 1 in needed_widths:
                b8 = fb.fresh_reg(IR_U8, prefix='msb8_')
                fb.emit(Cast(b8, b32, IR_U8))
                val_by_width[1] = b8

        for off, sty in chunks:
            addr = self._s.ptr_add_const(dst, off)
            fb.emit(Store(addr, val_by_width[sty.byte_size], sty))

    def try_lower_memcmp_zero(self, call_node: CallExpr, *, want_equal: bool) -> TypedVal | None:
        """Lower `memcmp(a, b, N) == 0` / `!= 0` (for constant `N <= 16`) to branchless XOR+OR compares."""

        if not isinstance(call_node.callee, IdentExpr) or len(call_node.args) != 3:
            return None
        cname = call_node.callee.name
        if cname == '__builtin_memcmp':
            pass
        elif cname == 'memcmp' and self._can_expand_plain_libc('memcmp'):
            pass
        else:
            return None

        n = self._s.const_eval.try_eval_pure_int(call_node.args[2])
        if n is None or n < 0 or n > _MAX_INLINE_MEMCMP_EQ:
            return None

        fb = self._s.cur_fb()
        a_ptr = self._s.convert(self._lower_expr(call_node.args[0]), C_VOID_PTR).val
        b_ptr = self._s.convert(self._lower_expr(call_node.args[1]), C_VOID_PTR).val
        if n == 0:
            return TypedVal(IntConst(1 if want_equal else 0, IR_I32), C_INT)

        chunks = _chunk_sizes(n)
        wide = any(sty.byte_size == 8 for _, sty in chunks)
        acc_ty = IR_U64 if wide else IR_U32
        acc: IrValue | None = None
        for off, sty in chunks:
            la = fb.fresh_reg(sty, prefix='mca_')
            lb = fb.fresh_reg(sty, prefix='mcb_')
            fb.emit(Load(la, self._s.ptr_add_const(a_ptr, off), sty))
            fb.emit(Load(lb, self._s.ptr_add_const(b_ptr, off), sty))
            va: IrValue = la
            vb: IrValue = lb
            if sty != acc_ty:
                va_r = fb.fresh_reg(acc_ty, prefix='mcaw_')
                vb_r = fb.fresh_reg(acc_ty, prefix='mcbw_')
                fb.emit(Cast(va_r, la, acc_ty))
                fb.emit(Cast(vb_r, lb, acc_ty))
                va, vb = va_r, vb_r
            diff = fb.fresh_reg(acc_ty, prefix='mcd_')
            fb.emit(BinOp(diff, BinOpKind.XOR, va, vb))
            if acc is None:
                acc = diff
            else:
                nxt = fb.fresh_reg(acc_ty, prefix='mco_')
                fb.emit(BinOp(nxt, BinOpKind.OR, acc, diff))
                acc = nxt

        res = fb.fresh_reg(IR_I32, prefix='mcr_')
        pred = CmpPred.EQ if want_equal else CmpPred.NE
        fb.emit(CmpOp(res, pred, check.not_none(acc), IntConst(0, acc_ty)))
        return TypedVal(res, C_INT)

    def _lower_libc_call(self, libc_name: str, args: ta.Sequence[ExprNode]) -> TypedVal:
        fb = self._s.cur_fb()
        sym = self._s.scopes.lookup_symbol(libc_name)

        if sym is not None and isinstance(sym.ty, FuncType):
            ftype = sym.ty

        elif libc_name in ('memcpy', 'memmove'):
            ftype = FuncType(
                PtrType(C_VOID),
                (
                    FuncParamType(None, PtrType(C_VOID)),
                    FuncParamType(None, PtrType(C_VOID)),
                    FuncParamType(None, C_ULONG),
                ),
                False,
            )

        elif libc_name == 'memset':
            ftype = FuncType(
                PtrType(C_VOID),
                (FuncParamType(None, PtrType(C_VOID)), FuncParamType(None, C_INT), FuncParamType(None, C_ULONG)),
                False,
            )

        elif libc_name == 'memcmp':
            ftype = FuncType(
                C_INT,
                (
                    FuncParamType(None, PtrType(C_VOID)),
                    FuncParamType(None, PtrType(C_VOID)),
                    FuncParamType(None, C_ULONG),
                ),
                False,
            )

        else:  # strlen
            ftype = FuncType(C_ULONG, (FuncParamType(None, PtrType(self._s.layout.char_type())),), False)

        call_args = []
        for idx, arg_node in enumerate(args):
            av = self._lower_expr(arg_node)
            pt = ftype.params[idx].ty if idx < len(ftype.params) else decay_type(av.ty)
            cv = self._s.convert(av, pt)
            call_args.append(CallArg(cv.val, self._s.typeconv.to_ir_type(pt)))
        self._s.declared_externs.add(libc_name)
        ret_ir = self._s.typeconv.to_ir_type(ftype.ret)
        res = fb.fresh_reg(ret_ir)
        fb.emit(Call(res, SymAddr(libc_name, extern=False), tuple(call_args), ret_ir))
        return TypedVal(res, ftype.ret)

    def _lower_bswap(self, name: str, arg: ExprNode) -> TypedVal:
        fb = self._s.cur_fb()

        if name == '__builtin_bswap16':
            raw = self._s.convert(self._lower_expr(arg), C_UINT).val
            v16 = fb.fresh_reg(IR_U32)
            fb.emit(BinOp(v16, BinOpKind.AND, raw, IntConst(0xFFFF, IR_U32)))
            sw = fb.fresh_reg(IR_U32)
            fb.emit(UnaryOp(sw, UnaryOpKind.BSWAP, v16))
            hi = fb.fresh_reg(IR_U32)
            fb.emit(BinOp(hi, BinOpKind.SHR, sw, IntConst(16, IR_U32)))
            return self._s.convert(TypedVal(hi, C_UINT), C_USHORT)

        if name == '__builtin_bswap32':
            v32 = self._s.convert(self._lower_expr(arg), C_UINT).val
            res32 = fb.fresh_reg(IR_U32)
            fb.emit(UnaryOp(res32, UnaryOpKind.BSWAP, v32))
            return TypedVal(res32, C_UINT)

        v64 = self._s.convert(self._lower_expr(arg), C_ULONG).val
        res64 = fb.fresh_reg(IR_U64)
        fb.emit(UnaryOp(res64, UnaryOpKind.BSWAP, v64))
        return TypedVal(res64, C_ULONG)

    def _lower_bitcount(self, kind: str, name: str, arg: ExprNode) -> TypedVal:
        """Lower `__builtin_{clz,ctz,popcount}` to first-class QBE bit ops (`clz`/`ctz`/`popcnt`)."""

        fb = self._s.cur_fb()
        is64 = name.endswith(('l', 'll'))
        cty = C_ULONG if is64 else C_UINT
        irty = IR_U64 if is64 else IR_U32
        v = self._s.convert(self._lower_expr(arg), cty).val

        if kind == 'popcount':
            uop = UnaryOpKind.POPCNT
        elif kind == 'ctz':
            uop = UnaryOpKind.CTZ
        else:
            uop = UnaryOpKind.CLZ

        raw = fb.fresh_reg(irty)
        fb.emit(UnaryOp(raw, uop, v))
        out = fb.fresh_reg(IR_I32)
        fb.emit(Cast(out, raw, IR_I32))
        return TypedVal(out, C_INT)

    def _extend_to_i128(self, tv: TypedVal) -> tuple[IrValue, IrValue]:
        """Extend any <=64-bit integer `tv` to exact 2's-complement 128-bit `(hi: i64, lo: u64)`."""

        fb = self._s.cur_fb()
        ity = as_int_type(tv.ty)
        if ity is None:
            raise TypeCheckError(f'checked arithmetic requires integer operand, got {tv.ty!r}')

        if ity.signed:
            s64 = self._s.convert(tv, C_LONG).val
            lo = fb.fresh_reg(IR_U64, prefix='ov_lo_')
            fb.emit(Cast(lo, s64, IR_U64))
            hi = fb.fresh_reg(IR_I64, prefix='ov_hi_')
            fb.emit(BinOp(hi, BinOpKind.SHR, s64, IntConst(63, IR_I64)))
            return hi, lo

        lo_u = self._s.convert(tv, C_ULONG).val
        return IntConst(0, IR_I64), lo_u

    def _lower_arith_overflow(
            self,
            name: str,
            args: ta.Sequence[ExprNode],
            span: SourceSpan,
    ) -> TypedVal:
        """
        Lower `__builtin_{add,sub,mul}_overflow(a, b, res_ptr)` (and C23 `ckd_{add,sub,mul}`)
        with exact 128-bit signed/unsigned range checking across all <=64-bit integer types.
        """

        if len(args) != 3:
            raise TypeCheckError(f'{name} expects 3 arguments', location=span.to_location())

        fb = self._s.cur_fb()
        av = self._lower_expr(args[0])
        bv = self._lower_expr(args[1])
        pv = self._lower_expr(args[2])

        pty = decay_type(pv.ty)
        if not isinstance(pty, PtrType):
            raise TypeCheckError(f'{name} third argument must be a pointer', location=span.to_location())
        res_cty = pty.pointee
        res_ity = as_int_type(res_cty)
        if res_ity is None:
            raise TypeCheckError(
                f'{name} result pointer must point to an integer type, got {res_cty!r}',
                location=span.to_location(),
            )

        hi_a, lo_a = self._extend_to_i128(av)
        hi_b, lo_b = self._extend_to_i128(bv)

        if name == '__builtin_add_overflow':
            res_lo = fb.fresh_reg(IR_U64, prefix='ov_rlo_')
            fb.emit(BinOp(res_lo, BinOpKind.ADD, lo_a, lo_b))
            carry32 = fb.fresh_reg(IR_I32, prefix='ov_c32_')
            fb.emit(CmpOp(carry32, CmpPred.LT, res_lo, lo_a))
            carry64 = fb.fresh_reg(IR_I64, prefix='ov_c64_')
            fb.emit(Cast(carry64, carry32, IR_I64))
            hi_sum = fb.fresh_reg(IR_I64, prefix='ov_hsum_')
            fb.emit(BinOp(hi_sum, BinOpKind.ADD, hi_a, hi_b))
            res_hi = fb.fresh_reg(IR_I64, prefix='ov_rhi_')
            fb.emit(BinOp(res_hi, BinOpKind.ADD, hi_sum, carry64))

        elif name == '__builtin_sub_overflow':
            res_lo = fb.fresh_reg(IR_U64, prefix='ov_rlo_')
            fb.emit(BinOp(res_lo, BinOpKind.SUB, lo_a, lo_b))
            borrow32 = fb.fresh_reg(IR_I32, prefix='ov_b32_')
            fb.emit(CmpOp(borrow32, CmpPred.LT, lo_a, lo_b))
            borrow64 = fb.fresh_reg(IR_I64, prefix='ov_b64_')
            fb.emit(Cast(borrow64, borrow32, IR_I64))
            hi_diff = fb.fresh_reg(IR_I64, prefix='ov_hdiff_')
            fb.emit(BinOp(hi_diff, BinOpKind.SUB, hi_a, hi_b))
            res_hi = fb.fresh_reg(IR_I64, prefix='ov_rhi_')
            fb.emit(BinOp(res_hi, BinOpKind.SUB, hi_diff, borrow64))

        else:  # __builtin_mul_overflow
            mask32 = IntConst(0xFFFFFFFF, IR_U64)
            c32 = IntConst(32, IR_U64)

            a0 = fb.fresh_reg(IR_U64, prefix='ov_a0_')
            a1 = fb.fresh_reg(IR_U64, prefix='ov_a1_')
            b0 = fb.fresh_reg(IR_U64, prefix='ov_b0_')
            b1 = fb.fresh_reg(IR_U64, prefix='ov_b1_')
            fb.emit(BinOp(a0, BinOpKind.AND, lo_a, mask32))
            fb.emit(BinOp(a1, BinOpKind.SHR, lo_a, c32))
            fb.emit(BinOp(b0, BinOpKind.AND, lo_b, mask32))
            fb.emit(BinOp(b1, BinOpKind.SHR, lo_b, c32))

            p00 = fb.fresh_reg(IR_U64, prefix='ov_p00_')
            p01 = fb.fresh_reg(IR_U64, prefix='ov_p01_')
            p10 = fb.fresh_reg(IR_U64, prefix='ov_p10_')
            p11 = fb.fresh_reg(IR_U64, prefix='ov_p11_')
            fb.emit(BinOp(p00, BinOpKind.MUL, a0, b0))
            fb.emit(BinOp(p01, BinOpKind.MUL, a0, b1))
            fb.emit(BinOp(p10, BinOpKind.MUL, a1, b0))
            fb.emit(BinOp(p11, BinOpKind.MUL, a1, b1))

            p00_hi = fb.fresh_reg(IR_U64, prefix='ov_p00h_')
            p01_lo = fb.fresh_reg(IR_U64, prefix='ov_p01l_')
            p01_hi = fb.fresh_reg(IR_U64, prefix='ov_p01h_')
            p10_lo = fb.fresh_reg(IR_U64, prefix='ov_p10l_')
            p10_hi = fb.fresh_reg(IR_U64, prefix='ov_p10h_')
            fb.emit(BinOp(p00_hi, BinOpKind.SHR, p00, c32))
            fb.emit(BinOp(p01_lo, BinOpKind.AND, p01, mask32))
            fb.emit(BinOp(p01_hi, BinOpKind.SHR, p01, c32))
            fb.emit(BinOp(p10_lo, BinOpKind.AND, p10, mask32))
            fb.emit(BinOp(p10_hi, BinOpKind.SHR, p10, c32))

            mid1 = fb.fresh_reg(IR_U64, prefix='ov_m1_')
            mid2 = fb.fresh_reg(IR_U64, prefix='ov_m2_')
            mid_hi = fb.fresh_reg(IR_U64, prefix='ov_mh_')
            fb.emit(BinOp(mid1, BinOpKind.ADD, p00_hi, p01_lo))
            fb.emit(BinOp(mid2, BinOpKind.ADD, mid1, p10_lo))
            fb.emit(BinOp(mid_hi, BinOpKind.SHR, mid2, c32))

            u1 = fb.fresh_reg(IR_U64, prefix='ov_u1_')
            u2 = fb.fresh_reg(IR_U64, prefix='ov_u2_')
            u_hi = fb.fresh_reg(IR_U64, prefix='ov_uhi_')
            fb.emit(BinOp(u1, BinOpKind.ADD, p11, p01_hi))
            fb.emit(BinOp(u2, BinOpKind.ADD, u1, p10_hi))
            fb.emit(BinOp(u_hi, BinOpKind.ADD, u2, mid_hi))

            res_lo = fb.fresh_reg(IR_U64, prefix='ov_rlo_')
            fb.emit(BinOp(res_lo, BinOpKind.MUL, lo_a, lo_b))

            u_hi_s = fb.fresh_reg(IR_I64, prefix='ov_uhis_')
            lo_a_s = fb.fresh_reg(IR_I64, prefix='ov_las_')
            lo_b_s = fb.fresh_reg(IR_I64, prefix='ov_lbs_')
            fb.emit(Cast(u_hi_s, u_hi, IR_I64))
            fb.emit(Cast(lo_a_s, lo_a, IR_I64))
            fb.emit(Cast(lo_b_s, lo_b, IR_I64))

            adj_a = fb.fresh_reg(IR_I64, prefix='ov_adja_')
            adj_b = fb.fresh_reg(IR_I64, prefix='ov_adjb_')
            fb.emit(BinOp(adj_a, BinOpKind.MUL, hi_a, lo_b_s))
            fb.emit(BinOp(adj_b, BinOpKind.MUL, hi_b, lo_a_s))
            h1 = fb.fresh_reg(IR_I64, prefix='ov_h1_')
            res_hi = fb.fresh_reg(IR_I64, prefix='ov_rhi_')
            fb.emit(BinOp(h1, BinOpKind.ADD, u_hi_s, adj_a))
            fb.emit(BinOp(res_hi, BinOpKind.ADD, h1, adj_b))

        # Truncate wrapped result to `*res_ptr`'s type and store.
        res_ir_ty = self._s.typeconv.to_ir_scalar(res_cty)
        if res_ity.is_bool:
            trunc_u = fb.fresh_reg(IR_U64, prefix='ov_btrunc_')
            fb.emit(BinOp(trunc_u, BinOpKind.AND, res_lo, IntConst(1, IR_U64)))
            trunc = fb.fresh_reg(res_ir_ty, prefix='ov_tr_')
            fb.emit(Cast(trunc, trunc_u, res_ir_ty))
        else:
            trunc = fb.fresh_reg(res_ir_ty, prefix='ov_tr_')
            fb.emit(Cast(trunc, res_lo, res_ir_ty))

        if is_atomic_type(res_cty):
            fb.emit(AtomicStore(pv.val, trunc, res_ir_ty, MemoryOrder.SEQ_CST))
        else:
            fb.emit(Store(pv.val, trunc, res_ir_ty, volatile=is_volatile_type(res_cty)))

        # Re-extend stored value back to 128-bit `(exp_hi, exp_lo)` and compare against `(res_hi, res_lo)`.
        exp_hi, exp_lo = self._extend_to_i128(TypedVal(trunc, res_cty))
        lo_ne = fb.fresh_reg(IR_I32, prefix='ov_lne_')
        hi_ne = fb.fresh_reg(IR_I32, prefix='ov_hne_')
        fb.emit(CmpOp(lo_ne, CmpPred.NE, res_lo, exp_lo))
        fb.emit(CmpOp(hi_ne, CmpPred.NE, res_hi, exp_hi))
        ov = fb.fresh_reg(IR_I32, prefix='ov_or_')
        fb.emit(BinOp(ov, BinOpKind.OR, lo_ne, hi_ne))
        ov_bool = fb.fresh_reg(IR_U8, prefix='ov_b_')
        fb.emit(Cast(ov_bool, ov, IR_U8))
        return TypedVal(ov_bool, C_BOOL)
