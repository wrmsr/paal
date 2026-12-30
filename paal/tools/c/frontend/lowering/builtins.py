"""Lowering for GCC/Clang/C11 compiler builtins (`__builtin_*` and `__atomic_*`)."""
import typing as ta

from .....asm.arches import Arch
from ...errors import TypeCheckError
from ...ir import IR_F32
from ...ir import IR_F64
from ...ir import IR_I32
from ...ir import IR_I64
from ...ir import IR_PTR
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
from ...ir import Branch
from ...ir import Call
from ...ir import CallArg
from ...ir import Cast
from ...ir import CmpOp
from ...ir import CmpPred
from ...ir import DynAlloca
from ...ir import FloatConst
from ...ir import IntConst
from ...ir import IrValue
from ...ir import Jump
from ...ir import Load
from ...ir import MemoryOrder
from ...ir import ReadTp
from ...ir import Store
from ...ir import SymAddr
from ...ir import Unreachable
from ...ir import VaStart
from ...parsing import ExprNode
from ...parsing import SourceSpan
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
from ...types import decay_type
from ...types import strip_atomic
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

        if name in ('__builtin_inff', '__builtin_huge_valf', '__builtin_nanf'):
            return C_FLOAT

        if name in (
            '__builtin_inf', '__builtin_infl', '__builtin_huge_val',
            '__builtin_huge_vall', '__builtin_nan', '__builtin_nanl',
        ):
            return C_DOUBLE

        if name in ('__builtin_signbit', '__builtin_signbitf', '__builtin_signbitl'):
            return C_INT

        if name in ('__builtin_expect', '__builtin_expect_with_probability'):
            return C_LONG

        if name == '__builtin___clear_cache':
            return C_VOID

        return None

    def try_lower_call(
            self,
            name: str,
            args: ta.Sequence[ExprNode],
            span: SourceSpan,
    ) -> TypedVal | None:
        fb = self._s.cur_fb()

        if name == '__builtin_va_start':
            ap_val = self._va_list_ptr(args[0])
            fb.emit(VaStart(ap_val))
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name == '__builtin_va_copy':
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
            return self._s.convert(self._lower_expr(args[0]), C_LONG)

        if name == '__builtin_unreachable':
            fb.terminate(Unreachable())
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name == '__builtin_constant_p':
            return TypedVal(IntConst(0, IR_I32), C_INT)

        if name in ('__builtin_prefetch', '__builtin_assume'):
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name == '__builtin___clear_cache':
            return self._lower_clear_cache(args)

        if name == '__builtin_assume_aligned':
            return self._s.convert(self._lower_expr(args[0]), C_VOID_PTR)

        if name == '__builtin_thread_pointer':
            reg = fb.fresh_reg(IR_PTR, prefix='tp_')
            fb.emit(ReadTp(reg))
            return TypedVal(reg, C_VOID_PTR)

        if name == '__builtin_frame_address':
            slot = fb.alloca(8, 8, prefix='fp_')
            return TypedVal(slot, C_VOID_PTR)

        if name in ('__builtin_inff', '__builtin_huge_valf'):
            return TypedVal(FloatConst(float('inf'), IR_F32), C_FLOAT)

        if name in ('__builtin_inf', '__builtin_infl', '__builtin_huge_val', '__builtin_huge_vall'):
            return TypedVal(FloatConst(float('inf'), IR_F64), C_DOUBLE)

        if name == '__builtin_nanf':
            return TypedVal(FloatConst(float('nan'), IR_F32), C_FLOAT)

        if name in ('__builtin_nan', '__builtin_nanl'):
            return TypedVal(FloatConst(float('nan'), IR_F64), C_DOUBLE)

        if name in ('__builtin_signbit', '__builtin_signbitf', '__builtin_signbitl'):
            return self._lower_signbit(name, args[0])

        if name == '__builtin_alloca':
            sz_tv = self._s.convert(self._lower_expr(args[0]), C_LONG)
            reg = fb.fresh_reg(IR_PTR, prefix='alloca_')
            fb.emit(DynAlloca(reg, sz_tv.val, 16))
            return TypedVal(reg, C_VOID_PTR)

        if name == '__builtin_trap':
            fb.terminate(Unreachable())
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name == '__builtin_choose_expr':
            cond = self._s.const_eval.eval_int(args[0])
            return self._lower_expr(args[1] if cond != 0 else args[2])

        if name in (
            '__builtin_memcpy',
            '__builtin_memmove',
            '__builtin_memset',
            '__builtin_memcmp',
            '__builtin_strlen',
        ):
            return self._lower_libc_call(name[len('__builtin_'):], args)

        if name in ('__builtin_bswap16', '__builtin_bswap32', '__builtin_bswap64'):
            return self._lower_bswap(name, args[0])

        if name in ('__builtin_clz', '__builtin_clzl', '__builtin_clzll'):
            return self._lower_bitcount('clz', name, args[0])

        if name in ('__builtin_ctz', '__builtin_ctzl', '__builtin_ctzll'):
            return self._lower_bitcount('ctz', name, args[0])

        if name in ('__builtin_popcount', '__builtin_popcountl', '__builtin_popcountll'):
            return self._lower_bitcount('popcount', name, args[0])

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
            ptr_tv = self._lower_expr(args[0])
            pty = decay_type(ptr_tv.ty)
            if not isinstance(pty, PtrType):
                raise TypeCheckError('__atomic_load_n requires pointer argument', location=span.to_location())
            val_cty = strip_atomic(pty.pointee)
            val_ir = self._s.typeconv.to_ir_scalar(val_cty)
            order = parse_mem_order(self._s.const_eval.eval_int(args[1])) if len(args) > 1 else MemoryOrder.SEQ_CST
            res = fb.fresh_reg(val_ir)
            fb.emit(AtomicLoad(res, ptr_tv.val, val_ir, order))
            return TypedVal(res, val_cty)

        if name == '__atomic_load':
            ptr_tv = self._lower_expr(args[0])
            ret_tv = self._lower_expr(args[1])
            pty = decay_type(ptr_tv.ty)
            if not isinstance(pty, PtrType):
                raise TypeCheckError('__atomic_load requires pointer argument', location=span.to_location())
            val_cty = strip_atomic(pty.pointee)
            val_ir = self._s.typeconv.to_ir_scalar(val_cty)
            order = parse_mem_order(self._s.const_eval.eval_int(args[2])) if len(args) > 2 else MemoryOrder.SEQ_CST
            res = fb.fresh_reg(val_ir)
            fb.emit(AtomicLoad(res, ptr_tv.val, val_ir, order))
            fb.emit(Store(ret_tv.val, res, val_ir))
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name == '__atomic_store_n':
            ptr_tv = self._lower_expr(args[0])
            pty = decay_type(ptr_tv.ty)
            if not isinstance(pty, PtrType):
                raise TypeCheckError('__atomic_store_n requires pointer argument', location=span.to_location())
            val_cty = strip_atomic(pty.pointee)
            val_tv = self._s.convert(self._lower_expr(args[1]), val_cty)
            val_ir = self._s.typeconv.to_ir_scalar(val_cty)
            order = parse_mem_order(self._s.const_eval.eval_int(args[2])) if len(args) > 2 else MemoryOrder.SEQ_CST
            fb.emit(AtomicStore(ptr_tv.val, val_tv.val, val_ir, order))
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name == '__atomic_store':
            ptr_tv = self._lower_expr(args[0])
            valp_tv = self._lower_expr(args[1])
            pty = decay_type(ptr_tv.ty)
            if not isinstance(pty, PtrType):
                raise TypeCheckError('__atomic_store requires pointer argument', location=span.to_location())
            val_cty = strip_atomic(pty.pointee)
            val_ir = self._s.typeconv.to_ir_scalar(val_cty)
            order = parse_mem_order(self._s.const_eval.eval_int(args[2])) if len(args) > 2 else MemoryOrder.SEQ_CST
            loaded = fb.fresh_reg(val_ir)
            fb.emit(Load(loaded, valp_tv.val, val_ir))
            fb.emit(AtomicStore(ptr_tv.val, loaded, val_ir, order))
            return TypedVal(IntConst(0, IR_I32), C_VOID)

        if name == '__atomic_exchange':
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
        fb.emit(Call(res, SymAddr(libc_name, extern=True), tuple(call_args), ret_ir))
        return TypedVal(res, ftype.ret)

    def _lower_bswap(self, name: str, arg: ExprNode) -> TypedVal:
        fb = self._s.cur_fb()

        if name == '__builtin_bswap16':
            v = self._s.convert(self._lower_expr(arg), C_UINT).val
            lo = fb.fresh_reg(IR_U32)
            fb.emit(BinOp(lo, BinOpKind.SHL, v, IntConst(8, IR_U32)))
            hi = fb.fresh_reg(IR_U32)
            fb.emit(BinOp(hi, BinOpKind.SHR, v, IntConst(8, IR_U32)))
            or_r = fb.fresh_reg(IR_U32)
            fb.emit(BinOp(or_r, BinOpKind.OR, lo, hi))
            masked = fb.fresh_reg(IR_U32)
            fb.emit(BinOp(masked, BinOpKind.AND, or_r, IntConst(0xFFFF, IR_U32)))
            return self._s.convert(TypedVal(masked, C_UINT), C_USHORT)

        if name == '__builtin_bswap32':
            v = self._s.convert(self._lower_expr(arg), C_UINT).val
            acc: IrValue | None = None
            for i in range(4):
                sh = i * 8
                dsh = (3 - i) * 8
                t = fb.fresh_reg(IR_U32)
                fb.emit(BinOp(t, BinOpKind.SHR, v, IntConst(sh, IR_U32)))
                b = fb.fresh_reg(IR_U32)
                fb.emit(BinOp(b, BinOpKind.AND, t, IntConst(0xFF, IR_U32)))
                p = fb.fresh_reg(IR_U32)
                fb.emit(BinOp(p, BinOpKind.SHL, b, IntConst(dsh, IR_U32)))
                if acc is None:
                    acc = p
                else:
                    nx = fb.fresh_reg(IR_U32)
                    fb.emit(BinOp(nx, BinOpKind.OR, acc, p))
                    acc = nx
            return TypedVal(acc if acc is not None else IntConst(0, IR_U32), C_UINT)

        v64 = self._s.convert(self._lower_expr(arg), C_ULONG).val
        acc64: IrValue | None = None
        for i in range(8):
            sh = i * 8
            dsh = (7 - i) * 8
            t = fb.fresh_reg(IR_U64)
            fb.emit(BinOp(t, BinOpKind.SHR, v64, IntConst(sh, IR_U64)))
            b = fb.fresh_reg(IR_U64)
            fb.emit(BinOp(b, BinOpKind.AND, t, IntConst(0xFF, IR_U64)))
            p = fb.fresh_reg(IR_U64)
            fb.emit(BinOp(p, BinOpKind.SHL, b, IntConst(dsh, IR_U64)))
            if acc64 is None:
                acc64 = p
            else:
                nx = fb.fresh_reg(IR_U64)
                fb.emit(BinOp(nx, BinOpKind.OR, acc64, p))
                acc64 = nx

        return TypedVal(acc64 if acc64 is not None else IntConst(0, IR_U64), C_ULONG)

    def _lower_bitcount(self, kind: str, name: str, arg: ExprNode) -> TypedVal:
        """Portable IR lowering for `__builtin_{clz,ctz,popcount}{,l,ll}`."""

        fb = self._s.cur_fb()
        is64 = name.endswith(('l', 'll'))
        bits = 64 if is64 else 32
        cty = C_ULONG if is64 else C_UINT
        irty = IR_U64 if is64 else IR_U32
        v = self._s.convert(self._lower_expr(arg), cty).val

        if kind == 'popcount':
            slot_c = fb.alloca(4, 4, prefix='popc_')
            slot_x = fb.alloca(8 if is64 else 4, 8 if is64 else 4, prefix='popx_')
            fb.emit(Store(slot_c, IntConst(0, IR_I32), IR_I32))
            fb.emit(Store(slot_x, v, irty))
            lp = fb.fresh_label('pop_lp_')
            bd = fb.fresh_label('pop_bd_')
            dn = fb.fresh_label('pop_dn_')
            fb.terminate(Jump(lp))
            fb.switch_to(lp)
            xv = fb.fresh_reg(irty)
            fb.emit(Load(xv, slot_x, irty))
            nz = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(nz, CmpPred.NE, xv, IntConst(0, irty)))
            fb.terminate(Branch(nz, bd, dn))
            fb.switch_to(bd)
            xm1 = fb.fresh_reg(irty)
            fb.emit(BinOp(xm1, BinOpKind.SUB, xv, IntConst(1, irty)))
            xn = fb.fresh_reg(irty)
            fb.emit(BinOp(xn, BinOpKind.AND, xv, xm1))
            fb.emit(Store(slot_x, xn, irty))
            cv = fb.fresh_reg(IR_I32)
            fb.emit(Load(cv, slot_c, IR_I32))
            cn = fb.fresh_reg(IR_I32)
            fb.emit(BinOp(cn, BinOpKind.ADD, cv, IntConst(1, IR_I32)))
            fb.emit(Store(slot_c, cn, IR_I32))
            fb.terminate(Jump(lp))
            fb.switch_to(dn)
            out = fb.fresh_reg(IR_I32)
            fb.emit(Load(out, slot_c, IR_I32))
            return TypedVal(out, C_INT)

        slot_c = fb.alloca(4, 4, prefix='bc_')
        slot_x = fb.alloca(8 if is64 else 4, 8 if is64 else 4, prefix='bx_')
        fb.emit(Store(slot_c, IntConst(0, IR_I32), IR_I32))
        fb.emit(Store(slot_x, v, irty))
        lp = fb.fresh_label('bc_lp_')
        bd = fb.fresh_label('bc_bd_')
        dn = fb.fresh_label('bc_dn_')
        fb.terminate(Jump(lp))
        fb.switch_to(lp)
        xv = fb.fresh_reg(irty)
        fb.emit(Load(xv, slot_x, irty))
        mask = (1 << (bits - 1)) if kind == 'clz' else 1
        bit_v = fb.fresh_reg(irty)
        fb.emit(BinOp(bit_v, BinOpKind.AND, xv, IntConst(mask, irty)))
        cv = fb.fresh_reg(IR_I32)
        fb.emit(Load(cv, slot_c, IR_I32))
        is_zero = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(is_zero, CmpPred.EQ, bit_v, IntConst(0, irty)))
        in_range = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(in_range, CmpPred.LT, cv, IntConst(bits, IR_I32)))
        cont = fb.fresh_reg(IR_I32)
        fb.emit(BinOp(cont, BinOpKind.AND, is_zero, in_range))
        fb.terminate(Branch(cont, bd, dn))
        fb.switch_to(bd)
        xn = fb.fresh_reg(irty)
        fb.emit(BinOp(xn, BinOpKind.SHL if kind == 'clz' else BinOpKind.SHR, xv, IntConst(1, irty)))
        fb.emit(Store(slot_x, xn, irty))
        cn = fb.fresh_reg(IR_I32)
        fb.emit(BinOp(cn, BinOpKind.ADD, cv, IntConst(1, IR_I32)))
        fb.emit(Store(slot_c, cn, IR_I32))
        fb.terminate(Jump(lp))
        fb.switch_to(dn)
        out = fb.fresh_reg(IR_I32)
        fb.emit(Load(out, slot_c, IR_I32))
        return TypedVal(out, C_INT)
