"""
Dual-backend proof for `x.llpy2`: translates `paal.tools.c.ir.IrFunction` directly into `paal.mir.Function` /
`paal.mir.FunctionBuilder` (so the **exact same** `paal.tools.c.ir` pipeline can feed BOTH AOT
`QbeCodeGenerator`/`ElfLinker` AND live JIT-inlined `paal.mir` / `CodeMemory`, superseding `paal/llpy`).
"""
import struct
import typing as ta

from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Alloc
from paal.mir.nodes import Const
from paal.mir.nodes import Conv
from paal.mir.nodes import Copy as MirCopy
from paal.mir.nodes import Function as MirFunction
from paal.mir.nodes import Phi as MirPhi
from paal.mir.nodes import ScalarConst
from paal.mir.nodes import Temp
from paal.mir.nodes import Ty
from paal.mir.nodes import Value
from paal.tools.c.ir import IR_PTR
from paal.tools.c.ir import Alloca
from paal.tools.c.ir import AtomicLoad
from paal.tools.c.ir import AtomicStore
from paal.tools.c.ir import BinOp
from paal.tools.c.ir import BinOpKind
from paal.tools.c.ir import Branch
from paal.tools.c.ir import Call
from paal.tools.c.ir import Cast
from paal.tools.c.ir import CmpOp
from paal.tools.c.ir import CmpPred
from paal.tools.c.ir import Copy
from paal.tools.c.ir import FloatConst
from paal.tools.c.ir import IntConst
from paal.tools.c.ir import IrFunction
from paal.tools.c.ir import IrType
from paal.tools.c.ir import IrValue
from paal.tools.c.ir import Jump
from paal.tools.c.ir import Load
from paal.tools.c.ir import MemoryOrder
from paal.tools.c.ir import Phi
from paal.tools.c.ir import PtrAdd
from paal.tools.c.ir import Reg
from paal.tools.c.ir import Return
from paal.tools.c.ir import ScalarKind
from paal.tools.c.ir import ScalarType
from paal.tools.c.ir import Store
from paal.tools.c.ir import Switch
from paal.tools.c.ir import SymAddr
from paal.tools.c.ir import UnaryOp
from paal.tools.c.ir import UnaryOpKind
from paal.tools.c.ir import Unreachable
from paal.tools.c.ir import ZeroMem
from paal.utils import check

from .errors import LowerError


##


_PACK_F32 = struct.Struct('<f').pack
_UNPACK_U32 = struct.Struct('<I').unpack
_PACK_F64 = struct.Struct('<d').pack
_UNPACK_U64 = struct.Struct('<Q').unpack


def _ir_val_scalar_ty(v: IrValue) -> ScalarType:
    if isinstance(v, (Reg, IntConst, FloatConst)):
        return check.isinstance(v.ty, ScalarType)
    if isinstance(v, SymAddr):
        return IR_PTR
    raise LowerError(f'IR value has no scalar type: {v!r}')


def _ir_to_mir_ty(ty: IrType) -> Ty | None:
    if not isinstance(ty, ScalarType):
        raise LowerError(f'paal.mir emitter expects scalar IR types, got {ty!r}')

    k = ty.kind

    if k is ScalarKind.VOID:
        return None

    if k in (ScalarKind.I8, ScalarKind.U8, ScalarKind.I16, ScalarKind.U16, ScalarKind.I32, ScalarKind.U32):
        return Ty.W

    if k in (ScalarKind.I64, ScalarKind.U64, ScalarKind.PTR):
        return Ty.L

    if k is ScalarKind.F32:
        return Ty.S

    if k is ScalarKind.F64:
        return Ty.D

    raise LowerError(f'unsupported scalar kind for MIR: {k}')


def _load_op(ty: ScalarType) -> str | None:
    return {
        ScalarKind.I8: 'loadsb',
        ScalarKind.U8: 'loadub',
        ScalarKind.I16: 'loadsh',
        ScalarKind.U16: 'loaduh',
        ScalarKind.I32: 'loadsw',
        ScalarKind.U32: 'loaduw',
    }.get(ty.kind)


def _store_op(ty: ScalarType) -> str | None:
    return {
        ScalarKind.I8: 'storeb',
        ScalarKind.U8: 'storeb',
        ScalarKind.I16: 'storeh',
        ScalarKind.U16: 'storeh',
    }.get(ty.kind)


def _cmp_op(pred: CmpPred, ty: ScalarType) -> str:
    if ty.kind is ScalarKind.F64:
        return {
            CmpPred.EQ: 'ceqd',
            CmpPred.NE: 'cned',
            CmpPred.LT: 'cltd',
            CmpPred.LE: 'cled',
            CmpPred.GT: 'cgtd',
            CmpPred.GE: 'cged',
        }[pred]

    if ty.kind is ScalarKind.F32:
        return {
            CmpPred.EQ: 'ceqs',
            CmpPred.NE: 'cnes',
            CmpPred.LT: 'clts',
            CmpPred.LE: 'cles',
            CmpPred.GT: 'cgts',
            CmpPred.GE: 'cges',
        }[pred]

    suf = 'l' if ty.byte_size == 8 else 'w'
    if pred is CmpPred.EQ:
        return f'ceq{suf}'
    if pred is CmpPred.NE:
        return f'cne{suf}'

    sign = 's' if ty.is_signed else 'u'

    return {
        CmpPred.LT: f'c{sign}lt{suf}',
        CmpPred.LE: f'c{sign}le{suf}',
        CmpPred.GT: f'c{sign}gt{suf}',
        CmpPred.GE: f'c{sign}ge{suf}',
    }[pred]


class IrToMirEmitter:
    """Emits a `paal.tools.c.ir.IrFunction` as a standalone `paal.mir.Function` or inline into a `FunctionBuilder`."""

    def emit_function(
            self,
            fn: IrFunction,
            *,
            syms: ta.Mapping[str, int] = (),  # type: ignore[assignment]
    ) -> MirFunction:
        """Emit `fn` as a standalone `paal.mir.Function` ready for `paal.mir.backend.assemble` -> `CodeMemory`."""

        sym_map = dict(syms) if syms else {}
        ret_ty = _ir_to_mir_ty(fn.ret_ty)
        params = [(check.not_none(_ir_to_mir_ty(p.ty)), p.name) for p in fn.params]
        b = FunctionBuilder(fn.name, ret=ret_ty, params=params)
        val_map: dict[str, Value] = {p.name: b.param(p.name) for p in fn.params}
        self._emit_body(fn, b, val_map, sym_map, label_prefix='', inline_exit=None)
        return b.fn

    def emit_inline(
            self,
            fn: IrFunction,
            b: FunctionBuilder,
            args: ta.Sequence[Value],
            *,
            syms: ta.Mapping[str, int] = (),  # type: ignore[assignment]
            label_prefix: str = 'll2_',
    ) -> Temp | None:
        """Emit `fn` inline directly into an active `paal.mir.FunctionBuilder`!"""

        if len(args) != len(fn.params):
            raise LowerError(f'inline call to {fn.name!r} expected {len(fn.params)} args, got {len(args)}')
        sym_map = dict(syms) if syms else {}
        val_map: dict[str, Value] = {p.name: av for p, av in zip(fn.params, args)}
        exit_lbl = f'{label_prefix}exit'
        rets = self._emit_body(fn, b, val_map, sym_map, label_prefix=label_prefix, inline_exit=exit_lbl)
        b.block(exit_lbl)
        ret_ty = _ir_to_mir_ty(fn.ret_ty)
        if ret_ty is None or not rets:
            return None
        if len(rets) == 1:
            return b.copy(rets[0][1], ty=ret_ty)
        res = b.tmp()
        b.emit(MirPhi(res, ret_ty, tuple(rets)))
        return res

    def _emit_body(  # noqa: C901, PLR0912, PLR0915
            self,
            fn: IrFunction,
            b: FunctionBuilder,
            val_map: dict[str, Value],
            sym_map: ta.Mapping[str, int],
            *,
            label_prefix: str,
            inline_exit: str | None,
    ) -> list[tuple[str, Value]]:
        lbl_map = {blk.label: f'{label_prefix}{blk.label}' for blk in fn.blocks}
        inline_rets: list[tuple[str, Value]] = []

        # Pre-allocate MIR Temps for all IR Regs so forward references in Phis resolve cleanly.
        for blk in fn.blocks:
            for inst in blk.insts:
                res = getattr(inst, 'result', None)
                if isinstance(res, Reg) and res.name not in val_map:
                    val_map[res.name] = b.tmp()

        def v_of(iv: IrValue) -> Value:
            if isinstance(iv, Reg):
                return val_map[iv.name]

            if isinstance(iv, IntConst):
                return ScalarConst(iv.value)

            if isinstance(iv, FloatConst):
                if iv.ty.kind is ScalarKind.F32:
                    bits32 = _UNPACK_U32(_PACK_F32(iv.value))[0]
                    return b.from_bits32(Const(bits32))

                bits = _UNPACK_U64(_PACK_F64(iv.value))[0]
                return b.from_bits(Const(bits))

            if isinstance(iv, SymAddr):
                addr = sym_map.get(iv.name)
                if addr is None:
                    raise LowerError(f'unresolved symbol {iv.name!r} when emitting MIR')
                return Const(addr)

            raise LowerError(f'unsupported IR value for MIR: {iv!r}')

        if inline_exit is not None and fn.blocks:
            b.jmp(lbl_map[fn.blocks[0].label])

        for blk in fn.blocks:
            cur_lbl = lbl_map[blk.label]
            b.block(cur_lbl)

            for inst in blk.insts:
                if isinstance(inst, Alloca):
                    dst = check.isinstance(val_map[inst.result.name], Temp)
                    # Hoist stack alloc into entry block (QBE rule).
                    entry = b.fn.blocks[0]
                    idx = 0
                    while idx < len(entry.insts) and isinstance(entry.insts[idx], MirPhi):
                        idx += 1
                    entry.insts.insert(idx, Alloc(dst, inst.size))

                elif isinstance(inst, Load):
                    dst = check.isinstance(val_map[inst.result.name], Temp)
                    mty = check.not_none(_ir_to_mir_ty(inst.load_ty))
                    t = b.load(v_of(inst.addr), ty=mty, op=_load_op(inst.load_ty))
                    _bind_copy(b, dst, mty, t)

                elif isinstance(inst, Store):
                    mty = check.not_none(_ir_to_mir_ty(inst.store_ty))
                    b.store(v_of(inst.value), v_of(inst.addr), ty=mty, op=_store_op(inst.store_ty))

                elif isinstance(inst, AtomicLoad):
                    dst = check.isinstance(val_map[inst.result.name], Temp)
                    mty = check.not_none(_ir_to_mir_ty(inst.load_ty))
                    amode: ta.Literal['relaxed', 'acquire'] = (
                        'relaxed' if inst.order is MemoryOrder.RELAXED else 'acquire'
                    )
                    t = b.load(v_of(inst.addr), ty=mty, op=_load_op(inst.load_ty), atomic=amode)
                    _bind_copy(b, dst, mty, t)

                elif isinstance(inst, AtomicStore):
                    mty = check.not_none(_ir_to_mir_ty(inst.store_ty))
                    smode: ta.Literal['relaxed', 'release'] = (
                        'relaxed' if inst.order is MemoryOrder.RELAXED else 'release'
                    )
                    b.store(v_of(inst.value), v_of(inst.addr), ty=mty, op=_store_op(inst.store_ty), atomic=smode)

                elif isinstance(inst, ZeroMem):
                    base = v_of(inst.dst)
                    off = 0
                    while off + 8 <= inst.size:
                        a = base if off == 0 else b.add(base, off, ty=Ty.L)
                        b.store(ScalarConst(0), a, ty=Ty.L)
                        off += 8
                    while off < inst.size:
                        a = base if off == 0 else b.add(base, off, ty=Ty.L)
                        b.store(ScalarConst(0), a, ty=Ty.W, op='storeb')
                        off += 1

                elif isinstance(inst, BinOp):
                    dst = check.isinstance(val_map[inst.result.name], Temp)
                    mty = check.not_none(_ir_to_mir_ty(inst.result.ty))
                    lv, rv = v_of(inst.lhs), v_of(inst.rhs)
                    t = _emit_mir_binop(b, inst.op, lv, rv, mty, inst.result.ty)
                    _bind_copy(b, dst, mty, t)

                elif isinstance(inst, UnaryOp):
                    dst = check.isinstance(val_map[inst.result.name], Temp)
                    mty = check.not_none(_ir_to_mir_ty(inst.result.ty))
                    ov = v_of(inst.operand)
                    if inst.op is UnaryOpKind.NEG:
                        t = b.sub(ScalarConst(0), ov, ty=mty)
                    else:
                        t = b.xor(ov, ScalarConst(-1), ty=mty)
                    _bind_copy(b, dst, mty, t)

                elif isinstance(inst, CmpOp):
                    dst = check.isinstance(val_map[inst.result.name], Temp)
                    lty = _ir_val_scalar_ty(inst.lhs)
                    t = b.cmp(_cmp_op(inst.pred, lty), v_of(inst.lhs), v_of(inst.rhs), ty=Ty.W)
                    _bind_copy(b, dst, Ty.W, t)

                elif isinstance(inst, PtrAdd):
                    dst = check.isinstance(val_map[inst.result.name], Temp)
                    t = b.add(v_of(inst.base), v_of(inst.offset), ty=Ty.L)
                    _bind_copy(b, dst, Ty.L, t)

                elif isinstance(inst, Copy):
                    dst = check.isinstance(val_map[inst.result.name], Temp)
                    mty = check.not_none(_ir_to_mir_ty(inst.result.ty))
                    _bind_copy(b, dst, mty, v_of(inst.src))

                elif isinstance(inst, Cast):
                    dst = check.isinstance(val_map[inst.result.name], Temp)
                    src_ty = _ir_val_scalar_ty(inst.src)
                    dst_ty = inst.dst_ty
                    mty = check.not_none(_ir_to_mir_ty(dst_ty))
                    cast_v = _emit_mir_cast(b, v_of(inst.src), src_ty, dst_ty, inst.to_bool)
                    _bind_copy(b, dst, mty, cast_v)

                elif isinstance(inst, Call):
                    cargs = [(check.not_none(_ir_to_mir_ty(a.ty)), v_of(a.value)) for a in inst.args]
                    rty = _ir_to_mir_ty(inst.ret_ty)
                    res_t = b.call(v_of(inst.callee), cargs, ty=rty)
                    if inst.result is not None and res_t is not None and rty is not None:
                        dst = check.isinstance(val_map[inst.result.name], Temp)
                        _bind_copy(b, dst, rty, res_t)

                elif isinstance(inst, Phi):
                    dst = check.isinstance(val_map[inst.result.name], Temp)
                    mty = check.not_none(_ir_to_mir_ty(inst.result.ty))
                    inc = tuple((lbl_map[plbl], v_of(pv)) for plbl, pv in inst.incoming)
                    b.emit(MirPhi(dst, mty, inc))

                else:
                    raise LowerError(f'unsupported IR instruction for MIR emitter: {type(inst).__name__}')

            term = blk.term

            if isinstance(term, Jump):
                b.jmp(lbl_map[term.target])

            elif isinstance(term, Branch):
                b.jnz(v_of(term.cond), lbl_map[term.if_true], lbl_map[term.if_false])

            elif isinstance(term, Switch):
                # Lower switch to a compare-branch chain in MIR.
                sv = v_of(term.value)
                sty = _ir_val_scalar_ty(term.value)
                cmp_m = 'ceql' if sty.byte_size == 8 else 'ceqw'
                for ci, (cv, tgt_lbl) in enumerate(term.cases):
                    nxt_lbl = lbl_map[term.default] if ci + 1 == len(term.cases) else f'{cur_lbl}_sw{ci}'
                    c = b.cmp(cmp_m, sv, ScalarConst(cv), ty=Ty.W)
                    b.jnz(c, lbl_map[tgt_lbl], nxt_lbl)
                    if ci + 1 < len(term.cases):
                        b.block(nxt_lbl)
                if not term.cases:
                    b.jmp(lbl_map[term.default])

            elif isinstance(term, Return):
                ret_v: Value | None = v_of(term.value) if term.value is not None else None
                if inline_exit is not None:
                    if ret_v is not None:
                        inline_rets.append((cur_lbl, ret_v))
                    b.jmp(inline_exit)
                else:
                    b.ret(ret_v)

            elif isinstance(term, Unreachable):
                b.ret(None)

            else:
                raise LowerError(f'unsupported IR terminator for MIR emitter: {type(term).__name__}')

        return inline_rets


def _bind_copy(b: FunctionBuilder, dst: Temp, ty: Ty, src: Value) -> None:
    b.emit(MirCopy(dst, ty, src))


def _emit_mir_binop(
        b: FunctionBuilder,
        op: BinOpKind,
        lhs: Value,
        rhs: Value,
        mty: Ty,
        ir_ty: IrType,
) -> Temp:
    if op is BinOpKind.ADD:
        return b.add(lhs, rhs, ty=mty)

    if op is BinOpKind.SUB:
        return b.sub(lhs, rhs, ty=mty)

    if op is BinOpKind.MUL:
        return b.mul(lhs, rhs, ty=mty)

    if op is BinOpKind.DIV:
        if isinstance(ir_ty, ScalarType) and not ir_ty.is_signed and not ir_ty.is_float:
            return b.udiv(lhs, rhs, ty=mty)

        return b.div(lhs, rhs, ty=mty)

    if op is BinOpKind.REM:
        if isinstance(ir_ty, ScalarType) and not ir_ty.is_signed:
            return b.urem(lhs, rhs, ty=mty)

        return b.rem(lhs, rhs, ty=mty)

    if op is BinOpKind.AND:
        return b.and_(lhs, rhs, ty=mty)

    if op is BinOpKind.OR:
        return b.or_(lhs, rhs, ty=mty)

    if op is BinOpKind.XOR:
        return b.xor(lhs, rhs, ty=mty)

    if op is BinOpKind.SHL:
        return b.shl(lhs, rhs, ty=mty)

    if op is BinOpKind.SHR:
        if isinstance(ir_ty, ScalarType) and ir_ty.is_signed:
            return b.sar(lhs, rhs, ty=mty)
        return b.shr(lhs, rhs, ty=mty)

    raise LowerError(f'unsupported binop for MIR: {op}')


def _emit_mir_cast(
        b: FunctionBuilder,
        src: Value,
        src_ty: ScalarType,
        dst_ty: ScalarType,
        to_bool: bool,
) -> Value:
    if to_bool:
        op = 'cned' if src_ty.kind is ScalarKind.F64 else ('cnel' if src_ty.byte_size == 8 else 'cnew')
        return b.cmp(op, src, ScalarConst(0), ty=Ty.W)

    sm = check.not_none(_ir_to_mir_ty(src_ty))
    dm = check.not_none(_ir_to_mir_ty(dst_ty))

    if sm is dm:
        return src

    if sm is Ty.W and dm is Ty.L:
        op = 'extsw' if src_ty.is_signed else 'extuw'
        d = b.tmp()
        b.emit(Conv(d, Ty.L, op, src))
        return d

    if sm is Ty.L and dm is Ty.W:
        return b.copy(src, ty=Ty.W)

    if dm is Ty.D and sm in (Ty.W, Ty.L):
        op = ('sltof' if src_ty.is_signed else 'ultof') if sm is Ty.L else ('swtof' if src_ty.is_signed else 'uwtof')
        d = b.tmp()
        b.emit(Conv(d, Ty.D, op, src))
        return d

    if sm is Ty.D and dm in (Ty.W, Ty.L):
        op = 'dtosi' if dst_ty.is_signed else 'dtoui'
        d = b.tmp()
        b.emit(Conv(d, dm, op, src))
        return d

    raise LowerError(f'unsupported MIR cast {src_ty!r} -> {dst_ty!r}')
