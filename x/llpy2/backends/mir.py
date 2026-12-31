"""
Direct `SModule` / `SFn` -> `paal.mir.FunctionBuilder` fast-path backend for `x.llpy2`.

Designed for hot JIT compilation & inlining (superseding `paal/llpy` while speaking the exact same unified `x.llpy2`
semantic IR as AOT `CirEmitter` and `Llpy2Simulator`):
- Skips `paal.tools.c.ir` construction, verification, and pass pipeline (~3x+ faster than `c.ir -> IrToMirEmitter`)
- Supports standalone `MirFunction` emission AND direct `emit_inline` into an active caller `FunctionBuilder`
- Supports `likely()`/`unlikely()` -> `b.mark_cold(...)` hot/cold block layout and `ScalarConst` vs address `Const`
- Supports pluggable `MirIntrinsicHook`s so `x.llpy2.cpy` can register `paal.cpy.ops` macros while core `x.llpy2` stays
  100% CPython-agnostic
- Supports callsite `exact=` static-type provenance specialization (folding `obj.ob_type` loads at compile time!)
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
from paal.tools.c.ir import MemoryOrder
from paal.tools.c.types import FloatKind
from paal.tools.c.types import FloatType
from paal.tools.c.types import IntType
from paal.tools.c.types import PtrType
from paal.tools.c.types import as_int_type
from paal.tools.c.types import is_integer_type
from paal.tools.c.types import strip_atomic
from paal.utils import check
from paal.utils import dataclasses as dc
from paal.utils.abstract import Abstract

from ..errors import LowerError
from ..sema.builder import SIntrinsicSpec
from ..sema.nodes import SAddrOf
from ..sema.nodes import SAssign
from ..sema.nodes import SAtomicKind
from ..sema.nodes import SAtomicOp
from ..sema.nodes import SAugAssign
from ..sema.nodes import SBinOp
from ..sema.nodes import SBinOpKind
from ..sema.nodes import SBoolOp
from ..sema.nodes import SBreak
from ..sema.nodes import SCall
from ..sema.nodes import SCast
from ..sema.nodes import SCmpOp
from ..sema.nodes import SCompare
from ..sema.nodes import SConst
from ..sema.nodes import SContinue
from ..sema.nodes import SDeref
from ..sema.nodes import SDrop
from ..sema.nodes import SEnumMatch
from ..sema.nodes import SExpr
from ..sema.nodes import SExprStmt
from ..sema.nodes import SField
from ..sema.nodes import SFn
from ..sema.nodes import SForRange
from ..sema.nodes import SIf
from ..sema.nodes import SIfExp
from ..sema.nodes import SIndex
from ..sema.nodes import SIndirectCall
from ..sema.nodes import SIntrinsicCall
from ..sema.nodes import SMatch
from ..sema.nodes import SModule
from ..sema.nodes import SMove
from ..sema.nodes import SReturn
from ..sema.nodes import SStackAlloc
from ..sema.nodes import SStmt
from ..sema.nodes import SStructInit
from ..sema.nodes import SUnary
from ..sema.nodes import SUnaryOp
from ..sema.nodes import SVar
from ..sema.nodes import SVarDecl
from ..sema.nodes import SWhile
from ..sema.nodes import SWith
from ..sema.nodes import SZeroInit
from ..sema.types import S_I64
from ..sema.types import S_U32
from ..sema.types import ArraySType
from ..sema.types import AtomicSType
from ..sema.types import PtrSType
from ..sema.types import RefSType
from ..sema.types import ScalarSType
from ..sema.types import SemaTypeSystem
from ..sema.types import StructSType
from ..sema.types import SType
from ..sema.types import VoidSType
from ..sema.types import decay_st
from ..sema.types import is_bool_st
from ..sema.types import is_float_st
from ..sema.types import strip_atomic_st


##
# Pluggable MIR intrinsic hook interface (keeps core `x.llpy2` 100% CPython-agnostic!).


class MirIntrinsicHook(Abstract):
    """Interface allowing outer layers (like `x.llpy2.cpy`) to register custom MIR macro intrinsics."""

    def specs(self) -> ta.Mapping[str, SIntrinsicSpec]:
        raise NotImplementedError

    def emit(
            self,
            b: FunctionBuilder,
            name: str,
            args: ta.Sequence[Value],
            const_args: ta.Sequence[ta.Any],
    ) -> Value | None:
        raise NotImplementedError


##


_PACK_F32 = struct.Struct('<f').pack
_UNPACK_U32 = struct.Struct('<I').unpack
_PACK_F64 = struct.Struct('<d').pack
_UNPACK_U64 = struct.Struct('<Q').unpack


@dc.dataclass(frozen=True, slots=True)
class _MirRaiiEntry:
    guard_slot: Temp
    exit_fn: str


class MirEmitter:
    """Emits `paal.mir.Function` or inline MIR directly from a typed `SModule` / `SFn`."""

    def __init__(
            self,
            type_sys: SemaTypeSystem,
            *,
            syms: ta.Mapping[str, int] = (),  # type: ignore[assignment]
            hooks: ta.Sequence[MirIntrinsicHook] = (),
    ) -> None:
        super().__init__()

        self._types = type_sys
        self._layout = type_sys.layout
        self._syms: dict[str, int] = dict(syms) if syms else {}
        self._hook_by_name: dict[str, MirIntrinsicHook] = {}
        for h in hooks:
            for iname in h.specs():
                self._hook_by_name[iname] = h

        self._mod_fns: dict[str, SFn] = {}
        self._b: FunctionBuilder | None = None
        self._lbl_prefix: str = ''
        self._lbl_seq: int = 0
        self._cur_lbl: str = 'entry'
        self._terminated: bool = False
        self._cur_ret_ty: SType = VoidSType()
        self._inline_exit: str | None = None
        self._inline_rets: list[tuple[str, Value]] = []
        self._locals: dict[str, tuple[Temp, SType]] = {}
        self._exact_types: dict[str, int] = {}
        self._break_stack: list[tuple[str, int]] = []
        self._continue_stack: list[tuple[str, int]] = []
        self._raii_scopes: list[list[_MirRaiiEntry]] = []

    def emit_function(
            self,
            mod: SModule,
            fn_name: str,
            *,
            exact: ta.Mapping[str, int] | None = None,
    ) -> MirFunction:
        """Emit `fn_name` from `mod` as a standalone `paal.mir.Function`."""

        self._mod_fns = {f.name: f for f in mod.functions}
        fn = self._mod_fns[fn_name]

        ret_mty = self._mir_ty(fn.ret_ty)
        params = [(check.not_none(self._mir_ty(p.ty)), p.name) for p in fn.params]
        b = FunctionBuilder(fn.name, ret=ret_mty, params=params)
        b.block('entry')

        self._b = b
        self._lbl_prefix = ''
        self._lbl_seq = 0
        self._cur_lbl = 'entry'
        self._terminated = False
        self._cur_ret_ty = fn.ret_ty
        self._inline_exit = None
        self._inline_rets = []
        self._locals = {}
        self._exact_types = dict(exact) if exact else {}
        self._break_stack = []
        self._continue_stack = []
        self._raii_scopes = [[]]

        try:
            for p in fn.params:
                slot = self._alloc_entry(self._types.size_of(p.ty))
                self._store_to_addr(slot, p.ty, b.param(p.name), p.ty)
                self._locals[p.name] = (slot, p.ty)

            for stmt in fn.body:
                if self._terminated:
                    break
                self._emit_stmt(stmt)

            if not self._terminated:
                self._emit_raii_down_to(0)
                if ret_mty is None:
                    b.ret(None)
                else:
                    b.ret(ScalarConst(0))
        finally:
            self._b = None
            self._raii_scopes.clear()

        return b.fn

    def emit_inline(
            self,
            mod: SModule,
            fn_name: str,
            b: FunctionBuilder,
            args: ta.Sequence[Value],
            *,
            label_prefix: str = 'll2_',
            exact: ta.Mapping[str, int] | None = None,
    ) -> Temp | None:
        """Emit `fn_name` from `mod` inline directly into an active caller `FunctionBuilder`."""

        self._mod_fns = {f.name: f for f in mod.functions}
        fn = self._mod_fns[fn_name]

        if len(args) != len(fn.params):
            raise LowerError(f'inline call to {fn.name!r} expected {len(fn.params)} args, got {len(args)}')

        return self._emit_inline_sfn(fn, b, args, label_prefix=label_prefix, exact=exact)

    def _emit_inline_sfn(
            self,
            fn: SFn,
            b: FunctionBuilder,
            args: ta.Sequence[Value],
            *,
            label_prefix: str,
            exact: ta.Mapping[str, int] | None = None,
    ) -> Temp | None:
        saved = (
            self._b,
            self._lbl_prefix,
            self._lbl_seq,
            self._cur_lbl,
            self._terminated,
            self._cur_ret_ty,
            self._inline_exit,
            self._inline_rets,
            self._locals,
            self._exact_types,
            self._break_stack,
            self._continue_stack,
            self._raii_scopes,
        )

        entry_lbl = f'{label_prefix}entry'
        exit_lbl = f'{label_prefix}exit'
        b.jmp(entry_lbl)
        b.block(entry_lbl)

        self._b = b
        self._lbl_prefix = label_prefix
        self._lbl_seq = 0
        self._cur_lbl = entry_lbl
        self._terminated = False
        self._cur_ret_ty = fn.ret_ty
        self._inline_exit = exit_lbl
        self._inline_rets = []
        self._locals = {}
        self._exact_types = dict(exact) if exact else {}
        self._break_stack = []
        self._continue_stack = []
        self._raii_scopes = [[]]

        try:
            for p, av in zip(fn.params, args):
                slot = self._alloc_entry(self._types.size_of(p.ty))
                self._store_to_addr(slot, p.ty, av, p.ty)
                self._locals[p.name] = (slot, p.ty)

            for stmt in fn.body:
                if self._terminated:
                    break
                self._emit_stmt(stmt)

            if not self._terminated:
                self._emit_raii_down_to(0)
                b.jmp(exit_lbl)

            rets = list(self._inline_rets)
        finally:
            (
                self._b,
                self._lbl_prefix,
                self._lbl_seq,
                self._cur_lbl,
                self._terminated,
                self._cur_ret_ty,
                self._inline_exit,
                self._inline_rets,
                self._locals,
                self._exact_types,
                self._break_stack,
                self._continue_stack,
                self._raii_scopes,
            ) = saved

        b.block(exit_lbl)
        if self._b is b:
            self._cur_lbl = exit_lbl
            self._terminated = False

        ret_mty = self._mir_ty(fn.ret_ty)
        if ret_mty is None or not rets:
            return None
        if len(rets) == 1:
            return b.copy(rets[0][1], ty=ret_mty)
        res = b.tmp()
        b.emit(MirPhi(res, ret_mty, tuple(rets)))
        return res

    ##
    # MIR block, type, and allocation helpers.

    def _cur_b(self) -> FunctionBuilder:
        return check.not_none(self._b)

    def _fresh_lbl(self, base: str) -> str:
        idx = self._lbl_seq
        self._lbl_seq += 1
        return f'{self._lbl_prefix}{base}{idx}'

    def _switch(self, lbl: str, *, cold: bool = False) -> None:
        b = self._cur_b()
        b.block(lbl, cold=cold)
        self._cur_lbl = lbl
        self._terminated = False

    def _alloc_entry(self, size: int) -> Temp:
        b = self._cur_b()
        dst = b.tmp()
        entry = b.fn.blocks[0]
        idx = 0
        while idx < len(entry.insts) and isinstance(entry.insts[idx], MirPhi):
            idx += 1
        entry.insts.insert(idx, Alloc(dst, max(size, 8)))
        return dst

    def _mir_ty(self, ty: SType) -> Ty | None:
        raw = strip_atomic_st(decay_st(ty))

        if isinstance(raw, VoidSType):
            return None

        if isinstance(raw, (PtrSType, RefSType)):
            return Ty.L

        if isinstance(raw, ScalarSType):
            cty = strip_atomic(raw.ctype)

            if isinstance(cty, FloatType):
                return Ty.S if cty.kind is FloatKind.FLOAT else Ty.D

            if is_integer_type(cty):
                return Ty.L if self._layout.size_of(cty) == 8 else Ty.W

            if isinstance(cty, PtrType):
                return Ty.L

        if isinstance(raw, StructSType):
            return Ty.L  # stack slot pointer for aggregate values inside MIR

        raise LowerError(f'unsupported SType in MirEmitter: {ty!r}')

    def _load_op(self, ty: SType) -> str | None:
        raw = strip_atomic_st(ty)
        if not isinstance(raw, ScalarSType):
            return None

        cty = strip_atomic(raw.ctype)
        if not isinstance(cty, IntType):
            return None

        sz = self._layout.size_of(cty)
        if sz == 1:
            return 'loadsb' if cty.signed else 'loadub'
        if sz == 2:
            return 'loadsh' if cty.signed else 'loaduh'
        if sz == 4:
            return 'loadsw' if cty.signed else 'loaduw'

        return None

    def _store_op(self, ty: SType) -> str | None:
        raw = strip_atomic_st(ty)
        if not isinstance(raw, ScalarSType):
            return None

        cty = strip_atomic(raw.ctype)
        if not isinstance(cty, IntType):
            return None

        sz = self._layout.size_of(cty)
        if sz == 1:
            return 'storeb'
        if sz == 2:
            return 'storeh'

        return None

    def _is_signed(self, ty: SType) -> bool:
        raw = strip_atomic_st(ty)
        if isinstance(raw, ScalarSType):
            it = as_int_type(raw.ctype)
            return it.signed if it is not None else False
        return False

    def _cmp_op(self, op: SCmpOp, ty: SType) -> str:
        raw = strip_atomic_st(decay_st(ty))

        if is_float_st(raw):
            mty = self._mir_ty(raw)
            suf = 's' if mty is Ty.S else 'd'

            return {
                SCmpOp.EQ: f'ceq{suf}',
                SCmpOp.NE: f'cne{suf}',
                SCmpOp.LT: f'clt{suf}',
                SCmpOp.LE: f'cle{suf}',
                SCmpOp.GT: f'cgt{suf}',
                SCmpOp.GE: f'cge{suf}',
            }[op]

        mty = self._mir_ty(raw)
        suf = 'l' if mty is Ty.L else 'w'
        if op is SCmpOp.EQ:
            return f'ceq{suf}'
        if op is SCmpOp.NE:
            return f'cne{suf}'

        sign = 's' if self._is_signed(raw) else 'u'

        return {
            SCmpOp.LT: f'c{sign}lt{suf}',
            SCmpOp.LE: f'c{sign}le{suf}',
            SCmpOp.GT: f'c{sign}gt{suf}',
            SCmpOp.GE: f'c{sign}ge{suf}',
        }[op]

    def _emit_raii_down_to(self, depth: int) -> None:
        b = self._cur_b()
        for sc in reversed(self._raii_scopes[depth:]):
            for entry in reversed(sc):
                if self._terminated:
                    return
                exit_sfn = self._mod_fns.get(entry.exit_fn)
                if exit_sfn is not None:
                    self._emit_inline_sfn(
                        exit_sfn,
                        b,
                        [entry.guard_slot],
                        label_prefix=self._fresh_lbl('raii_'),
                    )

    ##
    # Statements.

    def _emit_stmt(self, stmt: SStmt) -> None:
        b = self._cur_b()

        if isinstance(stmt, SExprStmt):
            self._emit_expr(stmt.expr)
            return

        if isinstance(stmt, SVarDecl):
            sz = self._types.size_of(stmt.ty)
            slot = self._alloc_entry(sz)
            self._locals[stmt.name] = (slot, stmt.ty)
            if stmt.init is None:
                self._emit_zero(slot, sz)
            else:
                v = self._emit_expr(stmt.init)
                self._store_to_addr(slot, stmt.ty, v, stmt.init.ty)
            return

        if isinstance(stmt, SAssign):
            v = self._emit_expr(stmt.value)
            addr, l_ty = self._emit_lval_addr(stmt.target)
            self._store_to_addr(addr, l_ty, v, stmt.value.ty)
            return

        if isinstance(stmt, SAugAssign):
            addr, l_ty = self._emit_lval_addr(stmt.target)
            cur = self._load_from_addr(addr, l_ty)
            rhs = self._emit_expr(stmt.value)
            res = self._emit_binop_values(
                stmt.op,
                cur,
                strip_atomic_st(l_ty),
                rhs,
                stmt.value.ty,
                stmt.common_ty,
                stmt.ptr_stride,
                0,
            )
            self._store_to_addr(addr, l_ty, res, stmt.common_ty)
            return

        if isinstance(stmt, SDrop):
            if stmt.exit_fn is not None and stmt.exit_fn in self._mod_fns:
                slot, vty = self._locals[stmt.var_name]
                ptr_arg: Value = self._load_from_addr(slot, vty) if isinstance(vty, RefSType) else slot
                self._emit_inline_sfn(
                    self._mod_fns[stmt.exit_fn],
                    b,
                    [ptr_arg],
                    label_prefix=self._fresh_lbl('drop_'),
                )
            return

        if isinstance(stmt, SReturn):
            ret_v: Value | None = None
            if stmt.value is not None:
                ev = self._emit_expr(stmt.value)
                if not isinstance(self._cur_ret_ty, VoidSType):
                    ret_v = self._convert(ev, stmt.value.ty, self._cur_ret_ty)
            self._emit_raii_down_to(0)
            if self._inline_exit is not None:
                if ret_v is not None:
                    self._inline_rets.append((self._cur_lbl, ret_v))
                b.jmp(self._inline_exit)
            else:
                b.ret(ret_v)
            self._terminated = True
            return

        if isinstance(stmt, SIf):
            cond = self._to_cond(self._emit_expr(stmt.cond), stmt.cond.ty)
            then_lbl = self._fresh_lbl('if_t_')
            end_lbl = self._fresh_lbl('if_e_')
            if stmt.orelse:
                else_lbl = self._fresh_lbl('if_f_')
                b.jnz(cond, then_lbl, else_lbl)
                self._switch(then_lbl, cold=(stmt.hint == 'unlikely'))
                for s in stmt.body:
                    if self._terminated:
                        break
                    self._emit_stmt(s)
                if not self._terminated:
                    b.jmp(end_lbl)
                self._switch(else_lbl, cold=(stmt.hint == 'likely'))
                for s in stmt.orelse:
                    if self._terminated:
                        break
                    self._emit_stmt(s)
                if not self._terminated:
                    b.jmp(end_lbl)
            else:
                b.jnz(cond, then_lbl, end_lbl)
                self._switch(then_lbl, cold=(stmt.hint == 'unlikely'))
                for s in stmt.body:
                    if self._terminated:
                        break
                    self._emit_stmt(s)
                if not self._terminated:
                    b.jmp(end_lbl)
            self._switch(end_lbl)
            return

        if isinstance(stmt, SWhile):
            cond_lbl = self._fresh_lbl('wh_c_')
            body_lbl = self._fresh_lbl('wh_b_')
            end_lbl = self._fresh_lbl('wh_e_')
            b.jmp(cond_lbl)
            self._switch(cond_lbl)
            cond = self._to_cond(self._emit_expr(stmt.cond), stmt.cond.ty)
            b.jnz(cond, body_lbl, end_lbl)
            depth = len(self._raii_scopes)
            self._break_stack.append((end_lbl, depth))
            self._continue_stack.append((cond_lbl, depth))
            try:
                self._switch(body_lbl)
                for s in stmt.body:
                    if self._terminated:
                        break
                    self._emit_stmt(s)
                if not self._terminated:
                    b.jmp(cond_lbl)
            finally:
                self._break_stack.pop()
                self._continue_stack.pop()
            self._switch(end_lbl)
            return

        if isinstance(stmt, SForRange):
            start_v = self._convert(self._emit_expr(stmt.start), stmt.start.ty, S_I64)
            stop_v = self._convert(self._emit_expr(stmt.stop), stmt.stop.ty, S_I64)
            step_v = self._convert(self._emit_expr(stmt.step), stmt.step.ty, S_I64)

            if stmt.var_name in self._locals:
                islot, ity = self._locals[stmt.var_name]
            else:
                ity = stmt.var_ty
                islot = self._alloc_entry(8)
                self._locals[stmt.var_name] = (islot, ity)
            self._store_to_addr(islot, ity, start_v, S_I64)

            cond_lbl = self._fresh_lbl('for_c_')
            body_lbl = self._fresh_lbl('for_b_')
            step_lbl = self._fresh_lbl('for_s_')
            end_lbl = self._fresh_lbl('for_e_')

            b.jmp(cond_lbl)
            self._switch(cond_lbl)
            cur_i = self._convert(self._load_from_addr(islot, ity), ity, S_I64)
            cmp_r = b.cmp('csgtl' if stmt.step_negative else 'csltl', cur_i, stop_v, ty=Ty.W)
            b.jnz(cmp_r, body_lbl, end_lbl)

            depth = len(self._raii_scopes)
            self._break_stack.append((end_lbl, depth))
            self._continue_stack.append((step_lbl, depth))
            try:
                self._switch(body_lbl)
                for s in stmt.body:
                    if self._terminated:
                        break
                    self._emit_stmt(s)
                if not self._terminated:
                    b.jmp(step_lbl)
            finally:
                self._break_stack.pop()
                self._continue_stack.pop()

            self._switch(step_lbl)
            cur_i2 = self._convert(self._load_from_addr(islot, ity), ity, S_I64)
            nxt = b.add(cur_i2, step_v, ty=Ty.L)
            self._store_to_addr(islot, ity, nxt, S_I64)
            b.jmp(cond_lbl)
            self._switch(end_lbl)
            return

        if isinstance(stmt, SMatch):
            subj = self._convert(self._emit_expr(stmt.subject), stmt.subject.ty, S_I64)
            end_lbl = self._fresh_lbl('m_end_')
            def_lbl = self._fresh_lbl('m_def_') if stmt.default_body is not None else end_lbl
            arms: list[tuple[str, tuple[SStmt, ...]]] = []
            checks: list[tuple[int, str]] = []
            for c in stmt.cases:
                lbl = self._fresh_lbl('m_c_')
                arms.append((lbl, c.body))
                for cv in c.values:
                    checks.append((cv, lbl))
            if stmt.default_body is not None:
                arms.append((def_lbl, stmt.default_body))
            if not checks:
                b.jmp(def_lbl)
            else:
                for ci, (cv, tgt_lbl) in enumerate(checks):
                    nxt_lbl = def_lbl if ci + 1 == len(checks) else self._fresh_lbl('m_sw_')
                    cm = b.cmp('ceql', subj, ScalarConst(cv), ty=Ty.W)
                    b.jnz(cm, tgt_lbl, nxt_lbl)
                    if ci + 1 < len(checks):
                        self._switch(nxt_lbl)
            for lbl, body in arms:
                self._switch(lbl)
                for s in body:
                    if self._terminated:
                        break
                    self._emit_stmt(s)
                if not self._terminated:
                    b.jmp(end_lbl)
            self._switch(end_lbl)
            return

        if isinstance(stmt, SEnumMatch):
            self._emit_enum_match(stmt)
            return

        if isinstance(stmt, SWith):
            self._raii_scopes.append([])
            saved_vars: dict[str, tuple[Temp, SType] | None] = {}
            try:
                for it in stmt.items:
                    gv = self._emit_expr(it.guard_expr)
                    sz = self._types.size_of(it.guard_ty)
                    gslot = self._alloc_entry(sz)
                    self._emit_copy_bytes(gslot, gv, sz)

                    if it.enter_fn is not None and it.enter_fn in self._mod_fns:
                        self._emit_inline_sfn(
                            self._mod_fns[it.enter_fn],
                            b,
                            [gslot],
                            label_prefix=self._fresh_lbl('ent_'),
                        )

                    if it.var_name is not None and it.var_ty is not None:
                        saved_vars[it.var_name] = self._locals.get(it.var_name)
                        pslot = self._alloc_entry(8)
                        b.store(gslot, pslot, ty=Ty.L)
                        self._locals[it.var_name] = (pslot, it.var_ty)

                    if it.exit_fn is not None:
                        self._raii_scopes[-1].append(_MirRaiiEntry(guard_slot=gslot, exit_fn=it.exit_fn))

                for s in stmt.body:
                    if self._terminated:
                        break
                    self._emit_stmt(s)

                if not self._terminated:
                    self._emit_raii_down_to(len(self._raii_scopes) - 1)
            finally:
                self._raii_scopes.pop()
                for vn, prev in saved_vars.items():
                    if prev is None:
                        self._locals.pop(vn, None)
                    else:
                        self._locals[vn] = prev
            return

        if isinstance(stmt, SBreak):
            lbl, depth = self._break_stack[-1]
            self._emit_raii_down_to(depth)
            b.jmp(lbl)
            self._terminated = True
            return

        if isinstance(stmt, SContinue):
            lbl, depth = self._continue_stack[-1]
            self._emit_raii_down_to(depth)
            b.jmp(lbl)
            self._terminated = True
            return

        raise LowerError(f'unsupported semantic statement in MirEmitter: {type(stmt).__name__}')

    def _emit_enum_match(self, stmt: SEnumMatch) -> None:
        b = self._cur_b()
        subj_ptr = self._emit_expr(stmt.subject)
        tag_val = self._convert(self._load_from_addr(subj_ptr, S_U32), S_U32, S_I64)

        end_lbl = self._fresh_lbl('em_end_')
        def_lbl = self._fresh_lbl('em_def_') if stmt.default_body is not None else end_lbl

        arm_entries: list[tuple[str, ta.Any]] = []
        checks: list[tuple[int, str]] = []
        for arm in stmt.arms:
            lbl = self._fresh_lbl(f'em_{arm.variant_name}_')
            arm_entries.append((lbl, arm))
            checks.append((arm.tag, lbl))

        if not checks:
            b.jmp(def_lbl)
        else:
            for ci, (tv, tgt_lbl) in enumerate(checks):
                nxt_lbl = def_lbl if ci + 1 == len(checks) else self._fresh_lbl('em_sw_')
                cm = b.cmp('ceql', tag_val, ScalarConst(tv), ty=Ty.W)
                b.jnz(cm, tgt_lbl, nxt_lbl)
                if ci + 1 < len(checks):
                    self._switch(nxt_lbl)

        for lbl, arm in arm_entries:
            self._switch(lbl)
            saved_binding: tuple[Temp, SType] | None = None

            if arm.binding_name is not None and arm.binding_ty is not None:
                saved_binding = self._locals.get(arm.binding_name)
                bslot = self._alloc_entry(self._types.size_of(arm.binding_ty))
                paddr = (
                    subj_ptr if arm.payload_offset == 0
                    else b.add(subj_ptr, ScalarConst(arm.payload_offset), ty=Ty.L)
                )
                pval = self._load_from_addr(paddr, arm.binding_ty)
                self._store_to_addr(bslot, arm.binding_ty, pval, arm.binding_ty)
                self._locals[arm.binding_name] = (bslot, arm.binding_ty)

            for s in arm.body:
                if self._terminated:
                    break
                self._emit_stmt(s)

            if arm.binding_name is not None:
                if saved_binding is None:
                    self._locals.pop(arm.binding_name, None)
                else:
                    self._locals[arm.binding_name] = saved_binding

            if not self._terminated:
                b.jmp(end_lbl)

        if stmt.default_body is not None:
            self._switch(def_lbl)
            for s in stmt.default_body:
                if self._terminated:
                    break
                self._emit_stmt(s)
            if not self._terminated:
                b.jmp(end_lbl)

        self._switch(end_lbl)

    ##
    # Expressions & lvalues.

    def _emit_lval_addr(self, expr: SExpr) -> tuple[Value, SType]:
        b = self._cur_b()

        if isinstance(expr, SVar):
            slot, ty = self._locals[expr.name]
            return slot, ty

        if isinstance(expr, SField):
            if expr.via_ptr:
                base_addr = self._emit_expr(expr.base)
            else:
                base_addr, _ = self._emit_lval_addr(expr.base)
            if expr.offset == 0:
                return base_addr, expr.ty
            return b.add(base_addr, ScalarConst(expr.offset), ty=Ty.L), expr.ty

        if isinstance(expr, SIndex):
            base_v = self._emit_expr(expr.base)
            idx_v = self._convert(self._emit_expr(expr.index), expr.index.ty, S_I64)
            off: Value = idx_v if expr.stride == 1 else b.mul(idx_v, ScalarConst(expr.stride), ty=Ty.L)
            return b.add(base_v, off, ty=Ty.L), expr.ty

        if isinstance(expr, SDeref):
            return self._emit_expr(expr.ptr), expr.ty

        raise LowerError(f'expression not addressable in MirEmitter: {type(expr).__name__}')

    def _load_from_addr(self, addr: Value, ty: SType) -> Value:
        b = self._cur_b()
        if isinstance(ty, (StructSType, ArraySType)):
            return addr
        is_atom = isinstance(ty, AtomicSType)
        raw = strip_atomic_st(ty)
        mty = check.not_none(self._mir_ty(raw))
        if is_atom:
            return b.load(addr, ty=mty, op=self._load_op(raw), atomic='acquire')
        return b.load(addr, ty=mty, op=self._load_op(raw))

    def _store_to_addr(self, addr: Value, dst_ty: SType, val: Value, src_ty: SType) -> None:
        b = self._cur_b()
        if isinstance(dst_ty, StructSType):
            self._emit_copy_bytes(addr, val, self._types.size_of(dst_ty))
            return
        is_atom = isinstance(dst_ty, AtomicSType)
        raw = strip_atomic_st(dst_ty)
        conv = self._convert(val, src_ty, raw)
        mty = check.not_none(self._mir_ty(raw))
        if is_atom:
            b.store(conv, addr, ty=mty, op=self._store_op(raw), atomic='release')
        else:
            b.store(conv, addr, ty=mty, op=self._store_op(raw))

    def _emit_zero(self, dst: Value, size: int) -> None:
        b = self._cur_b()
        off = 0
        while off + 8 <= size:
            a = dst if off == 0 else b.add(dst, ScalarConst(off), ty=Ty.L)
            b.store(ScalarConst(0), a, ty=Ty.L)
            off += 8
        while off < size:
            a = dst if off == 0 else b.add(dst, ScalarConst(off), ty=Ty.L)
            b.store(ScalarConst(0), a, ty=Ty.W, op='storeb')
            off += 1

    def _emit_copy_bytes(self, dst: Value, src: Value, size: int) -> None:
        b = self._cur_b()
        off = 0
        while off + 8 <= size:
            da = dst if off == 0 else b.add(dst, ScalarConst(off), ty=Ty.L)
            sa = src if off == 0 else b.add(src, ScalarConst(off), ty=Ty.L)
            w = b.load(sa, ty=Ty.L)
            b.store(w, da, ty=Ty.L)
            off += 8
        while off < size:
            da = dst if off == 0 else b.add(dst, ScalarConst(off), ty=Ty.L)
            sa = src if off == 0 else b.add(src, ScalarConst(off), ty=Ty.L)
            bv = b.load(sa, ty=Ty.W, op='loadub')
            b.store(bv, da, ty=Ty.W, op='storeb')
            off += 1

    def _emit_expr(self, expr: SExpr) -> Value:
        b = self._cur_b()

        if isinstance(expr, SConst):
            if isinstance(expr.value, float):
                mty = self._mir_ty(expr.ty)
                if mty is Ty.S:
                    return b.from_bits32(Const(_UNPACK_U32(_PACK_F32(expr.value))[0]))
                return b.from_bits(Const(_UNPACK_U64(_PACK_F64(expr.value))[0]))
            iv = 1 if (isinstance(expr.value, bool) and expr.value) else int(expr.value or 0)
            return Const(iv) if expr.is_addr else ScalarConst(iv)

        # Callsite `exact=` static-type provenance folding: `param.ob_type` -> constant type address!
        if (
            isinstance(expr, SField) and
            expr.field == 'ob_type' and
            isinstance(expr.base, SVar) and
            expr.base.name in self._exact_types
        ):
            return Const(self._exact_types[expr.base.name])

        if isinstance(expr, (SVar, SField, SIndex, SDeref)):
            addr, ty = self._emit_lval_addr(expr)
            return self._load_from_addr(addr, ty)

        if isinstance(expr, SAddrOf):
            if isinstance(expr.target, (SVar, SField, SIndex, SDeref)):
                addr, _ = self._emit_lval_addr(expr.target)
                return addr
            return self._emit_expr(expr.target)

        if isinstance(expr, SMove):
            return self._emit_expr(expr.target)

        if isinstance(expr, SUnary):
            ov = self._emit_expr(expr.operand)
            if expr.op is SUnaryOp.NOT:
                c = self._to_cond(ov, expr.operand.ty)
                return b.cmp('ceqw', c, ScalarConst(0), ty=Ty.W)
            mty = check.not_none(self._mir_ty(expr.ty))
            if expr.op is SUnaryOp.NEG:
                return b.sub(ScalarConst(0), ov, ty=mty)
            return b.xor(ov, ScalarConst(-1), ty=mty)

        if isinstance(expr, SBinOp):
            lv = self._emit_expr(expr.lhs)
            rv = self._emit_expr(expr.rhs)
            return self._emit_binop_values(
                expr.op,
                lv,
                expr.lhs.ty,
                rv,
                expr.rhs.ty,
                expr.ty,
                expr.ptr_stride,
                expr.ptr_diff_stride,
            )

        if isinstance(expr, SBoolOp):
            slot = self._alloc_entry(4)
            end_lbl = self._fresh_lbl('bo_e_')
            for idx, v_expr in enumerate(expr.values):
                c = self._to_cond(self._emit_expr(v_expr), v_expr.ty)
                b.store(c, slot, ty=Ty.W)
                if idx + 1 < len(expr.values):
                    nxt_lbl = self._fresh_lbl('bo_n_')
                    b.jnz(c, nxt_lbl, end_lbl) if expr.is_and else b.jnz(c, end_lbl, nxt_lbl)
                    self._switch(nxt_lbl)
            b.jmp(end_lbl)
            self._switch(end_lbl)
            return b.load(slot, ty=Ty.W)

        if isinstance(expr, SCompare):
            left_v = self._emit_expr(expr.operands[0])
            left_ty = expr.operands[0].ty
            acc: Value | None = None
            for op, r_expr, cty in zip(expr.ops, expr.operands[1:], expr.common_tys):
                right_v = self._emit_expr(r_expr)
                lc = self._convert(left_v, left_ty, cty)
                rc = self._convert(right_v, r_expr.ty, cty)
                r = b.cmp(self._cmp_op(op, cty), lc, rc, ty=Ty.W)
                acc = r if acc is None else b.and_(acc, r, ty=Ty.W)
                left_v = right_v
                left_ty = r_expr.ty
            return check.not_none(acc)

        if isinstance(expr, SIfExp):
            cond = self._to_cond(self._emit_expr(expr.cond), expr.cond.ty)
            t_lbl = self._fresh_lbl('ix_t_')
            f_lbl = self._fresh_lbl('ix_f_')
            e_lbl = self._fresh_lbl('ix_e_')
            slot = self._alloc_entry(self._types.size_of(expr.ty))
            b.jnz(cond, t_lbl, f_lbl)
            self._switch(t_lbl)
            tv = self._emit_expr(expr.if_true)
            self._store_to_addr(slot, expr.ty, tv, expr.if_true.ty)
            b.jmp(e_lbl)
            self._switch(f_lbl)
            fv = self._emit_expr(expr.if_false)
            self._store_to_addr(slot, expr.ty, fv, expr.if_false.ty)
            b.jmp(e_lbl)
            self._switch(e_lbl)
            return self._load_from_addr(slot, expr.ty)

        if isinstance(expr, SCall):
            if not expr.is_extern and expr.callee_name in self._mod_fns:
                arg_vs = [
                    self._convert(self._emit_expr(a), a.ty, expr.callee_sig.params[i][1])
                    if i < len(expr.callee_sig.params) else self._emit_expr(a)
                    for i, a in enumerate(expr.args)
                ]
                res = self._emit_inline_sfn(
                    self._mod_fns[expr.callee_name],
                    b,
                    arg_vs,
                    label_prefix=self._fresh_lbl(f'in_{expr.callee_name}_'),
                )
                return res if res is not None else ScalarConst(0)

            sym_addr = self._syms.get(expr.callee_name)
            if sym_addr is None:
                raise LowerError(f'unresolved external symbol {expr.callee_name!r} in MirEmitter')
            cargs: list[tuple[Ty, Value]] = []
            for idx, a in enumerate(expr.args):
                av = self._emit_expr(a)
                pty = expr.callee_sig.params[idx][1] if idx < len(expr.callee_sig.params) else decay_st(a.ty)
                cv = self._convert(av, a.ty, pty)
                cargs.append((check.not_none(self._mir_ty(pty)), cv))
            rty = self._mir_ty(expr.callee_sig.ret)
            res = b.call(Const(sym_addr), cargs, ty=rty)
            return res if res is not None else ScalarConst(0)

        if isinstance(expr, SIndirectCall):
            callee_v = self._emit_expr(expr.callee)
            cargs = []
            for idx, a in enumerate(expr.args):
                av = self._emit_expr(a)
                pty = expr.callee_sig.params[idx][1] if idx < len(expr.callee_sig.params) else decay_st(a.ty)
                cv = self._convert(av, a.ty, pty)
                cargs.append((check.not_none(self._mir_ty(pty)), cv))
            rty = self._mir_ty(expr.callee_sig.ret)
            res = b.call(callee_v, cargs, ty=rty)
            return res if res is not None else ScalarConst(0)

        if isinstance(expr, SStructInit):
            sz = self._types.size_of(expr.ty)
            slot = self._alloc_entry(sz)
            self._emit_zero(slot, sz)
            for fi in expr.field_inits:
                fv = self._emit_expr(fi.value)
                faddr: Value = slot if fi.offset == 0 else b.add(slot, ScalarConst(fi.offset), ty=Ty.L)
                self._store_to_addr(faddr, fi.ty, fv, fi.value.ty)
            return slot

        if isinstance(expr, SCast):
            return self._convert(self._emit_expr(expr.value), expr.value.ty, expr.ty)

        if isinstance(expr, SZeroInit):
            sz = self._types.size_of(expr.ty)
            slot = self._alloc_entry(sz)
            self._emit_zero(slot, sz)
            if isinstance(expr.ty, (StructSType, ArraySType)):
                return slot
            return self._load_from_addr(slot, expr.ty)

        if isinstance(expr, SStackAlloc):
            return self._alloc_entry(expr.size)

        if isinstance(expr, SAtomicOp):
            return self._emit_atomic(expr)

        if isinstance(expr, SIntrinsicCall):
            hook = self._hook_by_name.get(expr.name)
            if hook is None:
                raise LowerError(f'no MirIntrinsicHook registered for intrinsic {expr.name!r}')
            arg_vs = [self._emit_expr(a) for a in expr.args]
            hres = hook.emit(b, expr.name, arg_vs, expr.const_args)
            return hres if hres is not None else ScalarConst(0)

        raise LowerError(f'unsupported semantic expression in MirEmitter: {type(expr).__name__}')

    def _emit_binop_values(
            self,
            op: SBinOpKind,
            lv: Value,
            lty: SType,
            rv: Value,
            rty: SType,
            out_ty: SType,
            ptr_stride: int,
            ptr_diff_stride: int,
    ) -> Value:
        b = self._cur_b()

        if ptr_stride:
            idx = self._convert(rv, rty, S_I64)
            scaled: Value = idx if ptr_stride == 1 else b.mul(idx, ScalarConst(ptr_stride), ty=Ty.L)
            return b.sub(lv, scaled, ty=Ty.L) if op is SBinOpKind.SUB else b.add(lv, scaled, ty=Ty.L)

        if ptr_diff_stride:
            diff = b.sub(lv, rv, ty=Ty.L)
            return diff if ptr_diff_stride == 1 else b.div(diff, ScalarConst(ptr_diff_stride), ty=Ty.L)

        lc = self._convert(lv, lty, out_ty)
        rc = self._convert(rv, rty, out_ty)
        mty = check.not_none(self._mir_ty(out_ty))
        signed = self._is_signed(out_ty)

        if op is SBinOpKind.ADD:
            return b.add(lc, rc, ty=mty)

        if op is SBinOpKind.SUB:
            return b.sub(lc, rc, ty=mty)

        if op is SBinOpKind.MUL:
            return b.mul(lc, rc, ty=mty)

        if op is SBinOpKind.DIV:
            return b.div(lc, rc, ty=mty) if (signed or is_float_st(out_ty)) else b.udiv(lc, rc, ty=mty)

        if op is SBinOpKind.REM:
            return b.rem(lc, rc, ty=mty) if signed else b.urem(lc, rc, ty=mty)

        if op is SBinOpKind.AND:
            return b.and_(lc, rc, ty=mty)

        if op is SBinOpKind.OR:
            return b.or_(lc, rc, ty=mty)

        if op is SBinOpKind.XOR:
            return b.xor(lc, rc, ty=mty)

        if op is SBinOpKind.SHL:
            return b.shl(lc, rc, ty=mty)

        if op is SBinOpKind.SHR:
            return b.sar(lc, rc, ty=mty) if signed else b.shr(lc, rc, ty=mty)

        raise LowerError(f'unsupported binop in MirEmitter: {op}')

    def _emit_atomic(self, expr: SAtomicOp) -> Value:
        b = self._cur_b()
        if expr.kind is SAtomicKind.LOAD:
            pv = self._emit_expr(check.not_none(expr.ptr))
            mty = check.not_none(self._mir_ty(expr.ty))
            amode: ta.Literal['relaxed', 'acquire'] = 'relaxed' if expr.order is MemoryOrder.RELAXED else 'acquire'
            return b.load(pv, ty=mty, op=self._load_op(expr.ty), atomic=amode)

        if expr.kind is SAtomicKind.STORE:
            pe = check.not_none(expr.ptr)
            ve = check.not_none(expr.value)
            pv = self._emit_expr(pe)
            pt = decay_st(pe.ty)
            elem = strip_atomic_st(pt.elem) if isinstance(pt, (PtrSType, RefSType)) else ve.ty
            vv = self._convert(self._emit_expr(ve), ve.ty, elem)
            mty = check.not_none(self._mir_ty(elem))
            smode: ta.Literal['relaxed', 'release'] = 'relaxed' if expr.order is MemoryOrder.RELAXED else 'release'
            b.store(vv, pv, ty=mty, op=self._store_op(elem), atomic=smode)
            return ScalarConst(0)

        raise LowerError(f'atomic op {expr.kind.value!r} not yet supported directly in MirEmitter (use CirEmitter)')

    def _to_cond(self, val: Value, ty: SType) -> Value:
        b = self._cur_b()
        mty = check.not_none(self._mir_ty(decay_st(ty)))

        if mty is Ty.W:
            return b.cmp('cnew', val, ScalarConst(0), ty=Ty.W)

        if mty is Ty.L:
            return b.cmp('cnel', val, ScalarConst(0), ty=Ty.W)

        return b.cmp('cned', val, b.from_bits(Const(0)), ty=Ty.W)

    def _convert(self, val: Value, src_ty: SType, dst_ty: SType) -> Value:
        clean_src = strip_atomic_st(decay_st(src_ty))
        clean_dst = strip_atomic_st(dst_ty)

        if isinstance(clean_dst, (StructSType, VoidSType)):
            return val

        if is_bool_st(clean_dst):
            return self._to_cond(val, clean_src)

        sm = self._mir_ty(clean_src)
        dm = self._mir_ty(clean_dst)
        if sm is dm or sm is None or dm is None:
            return val

        b = self._cur_b()

        if sm is Ty.W and dm is Ty.L:
            d = b.tmp()
            b.emit(Conv(d, Ty.L, 'extsw' if self._is_signed(clean_src) else 'extuw', val))
            return d

        if sm is Ty.L and dm is Ty.W:
            d = b.tmp()
            b.emit(MirCopy(d, Ty.W, val))
            return d

        if dm is Ty.D and sm in (Ty.W, Ty.L):
            op = (
                ('sltof' if self._is_signed(clean_src) else 'ultof')
                if sm is Ty.L
                else ('swtof' if self._is_signed(clean_src) else 'uwtof')
            )
            d = b.tmp()
            b.emit(Conv(d, Ty.D, op, val))
            return d

        if sm is Ty.D and dm in (Ty.W, Ty.L):
            op = 'dtosi' if self._is_signed(clean_dst) else 'dtoui'
            d = b.tmp()
            b.emit(Conv(d, dm, op, val))
            return d

        raise LowerError(f'unsupported MIR conversion {clean_src!r} -> {clean_dst!r}')
