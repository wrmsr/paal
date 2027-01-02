"""
CPython keyword-argument & default-value IR emitters (`PyKwargsEmitter`):
  1. `METH_FASTCALL | METH_KEYWORDS` (`(self, args, nargs, kwnames)`) for `@pyfunc` & `@pymethod`.
  2. `(args_tuple, kwds_dict)` unpacker shared by `@pyclass.__init__` (`tp_new`) and `__call__` (`tp_call`).
"""
import typing as ta

from paal.tools.c.frontend.builder import FunctionIrBuilder
from paal.tools.c.ir import IR_I32
from paal.tools.c.ir import IR_I64
from paal.tools.c.ir import IR_PTR
from paal.tools.c.ir import BinOp
from paal.tools.c.ir import BinOpKind
from paal.tools.c.ir import Branch
from paal.tools.c.ir import Call
from paal.tools.c.ir import CallArg
from paal.tools.c.ir import CmpOp
from paal.tools.c.ir import CmpPred
from paal.tools.c.ir import IntConst
from paal.tools.c.ir import IrFunction
from paal.tools.c.ir import IrParam
from paal.tools.c.ir import Jump
from paal.tools.c.ir import Linkage
from paal.tools.c.ir import Load
from paal.tools.c.ir import PtrAdd
from paal.tools.c.ir import Reg
from paal.tools.c.ir import Return
from paal.tools.c.ir import ScalarKind
from paal.tools.c.ir import ScalarType
from paal.tools.c.ir import Store
from paal.tools.c.ir import SymAddr

from ...errors import GlueError
from ..types import PyParamSpec
from .abi import GlueStringPool
from .abi import PyCallableSpec
from .boxing import PyBoxingEmitter


##


def _scalar_size_align(ty: ScalarType) -> tuple[int, int]:
    if ty.kind in (ScalarKind.I8, ScalarKind.U8):
        return 1, 1
    if ty.kind in (ScalarKind.I16, ScalarKind.U16):
        return 2, 2
    if ty.kind in (ScalarKind.I32, ScalarKind.U32, ScalarKind.F32):
        return 4, 4
    return 8, 8


class PyKwargsEmitter:
    """Emits zero-allocation keyword-argument and default-value unpacking IR for CPython callables."""

    def __init__(self, *, boxing: PyBoxingEmitter | None = None) -> None:
        super().__init__()

        self._boxing = boxing if boxing is not None else PyBoxingEmitter()

    def build_fastcall_keywords_wrapper(
            self,
            wrapper_name: str,
            sp: PyCallableSpec,
            *,
            strings: GlueStringPool,
            externs: set[str],
    ) -> IrFunction:
        """Emit `PyObject *fn(PyObject *self, PyObject *const *args, Py_ssize_t nargs, PyObject *kwnames)`."""

        fb = FunctionIrBuilder(
            name=wrapper_name,
            ret_ty=IR_PTR,
            params=(
                IrParam('p_self', IR_PTR),
                IrParam('p_args', IR_PTR),
                IrParam('p_nargs', IR_I64),
                IrParam('p_kwnames', IR_PTR),
            ),
            linkage=Linkage.INTERNAL,
        )
        self_reg = Reg('p_self', IR_PTR)
        args_reg = Reg('p_args', IR_PTR)
        nargs_reg = Reg('p_nargs', IR_I64)
        kwnames_reg = Reg('p_kwnames', IR_PTR)

        user_params = sp.ir_func.params[1:] if sp.pass_self else sp.ir_func.params
        pspecs = sp.params if len(sp.params) == len(user_params) else tuple(
            PyParamSpec(name=p.name) for p in user_params
        )
        n_total = len(user_params)

        # Allocate NULL-initialized `PyObject *` slots for each user parameter.
        slots: list[Reg] = []
        for idx in range(n_total):
            sl = fb.alloca(8, 8, prefix=f'kwslot{idx}_')
            fb.emit(Store(sl, IntConst(0, IR_PTR), IR_PTR))
            slots.append(sl)

        # Validate positional count <= n_total.
        pos_ok = fb.fresh_label('pos_ok_')
        pos_bad = fb.fresh_label('pos_bad_')
        too_many = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(too_many, CmpPred.GT, nargs_reg, IntConst(n_total, IR_I64)))
        fb.terminate(Branch(too_many, pos_bad, pos_ok))

        fb.switch_to(pos_bad)
        self._boxing.emit_raise_type_error(
            fb,
            f'{sp.py_name}() takes at most {n_total} positional argument(s)',
            strings=strings,
            externs=externs,
        )

        fb.switch_to(pos_ok)
        for idx in range(n_total):
            has_pos = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(has_pos, CmpPred.LT, IntConst(idx, IR_I64), nargs_reg))
            fill_lbl = fb.fresh_label(f'pos_fill{idx}_')
            next_lbl = fb.fresh_label(f'pos_next{idx}_')
            fb.terminate(Branch(has_pos, fill_lbl, next_lbl))

            fb.switch_to(fill_lbl)
            elem_ptr = args_reg
            if idx > 0:
                ep = fb.fresh_reg(IR_PTR)
                fb.emit(PtrAdd(ep, args_reg, IntConst(idx * 8, IR_I64)))
                elem_ptr = ep
            pval = fb.fresh_reg(IR_PTR)
            fb.emit(Load(pval, elem_ptr, IR_PTR))
            fb.emit(Store(slots[idx], pval, IR_PTR))
            fb.terminate(Jump(next_lbl))
            fb.switch_to(next_lbl)

        # Unpack keyword arguments from `kwnames` tuple if non-NULL.
        kw_entry = fb.fresh_label('kw_entry_')
        kw_done = fb.fresh_label('kw_done_')
        has_kw = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(has_kw, CmpPred.NE, kwnames_reg, IntConst(0, IR_PTR)))
        fb.terminate(Branch(has_kw, kw_entry, kw_done))

        fb.switch_to(kw_entry)
        self._emit_kwnames_loop(
            fb,
            fn_display_name=sp.py_name,
            args_reg=args_reg,
            nargs_reg=nargs_reg,
            kwnames_reg=kwnames_reg,
            slots=slots,
            pspecs=pspecs,
            kw_done_lbl=kw_done,
            strings=strings,
            externs=externs,
        )

        fb.switch_to(kw_done)
        unboxed_args = self._finalize_slots(
            fb,
            fn_display_name=sp.py_name,
            slots=slots,
            ir_params=user_params,
            pspecs=pspecs,
            param_is_cstr=sp.param_is_cstr,
            strings=strings,
            externs=externs,
        )

        native_args: list[CallArg] = []
        if sp.pass_self:
            native_args.append(CallArg(self_reg, IR_PTR))
        native_args.extend(unboxed_args)

        ret_ty = sp.ir_func.ret_ty
        if not isinstance(ret_ty, ScalarType):
            raise GlueError(f'{sp.py_name!r} has non-scalar return type {ret_ty!r}')

        native_res = None if ret_ty.kind is ScalarKind.VOID else fb.fresh_reg(ret_ty, prefix='nres_')
        fb.emit(Call(native_res, SymAddr(sp.ir_name, extern=False), tuple(native_args), ret_ty))
        if ret_ty.kind is not ScalarKind.PTR or sp.ret_is_cstr:
            self._boxing.emit_err_check_always(fb, externs)

        boxed = self._boxing.emit_box(
            fb,
            native_res,
            ret_ty,
            externs,
            ret_is_bool=sp.ret_is_bool,
            ret_is_cstr=sp.ret_is_cstr,
        )
        fb.terminate(Return(boxed))
        return fb.finish()

    def _emit_kwnames_loop(
            self,
            fb: FunctionIrBuilder,
            *,
            fn_display_name: str,
            args_reg: Reg,
            nargs_reg: Reg,
            kwnames_reg: Reg,
            slots: ta.Sequence[Reg],
            pspecs: ta.Sequence[PyParamSpec],
            kw_done_lbl: str,
            strings: GlueStringPool,
            externs: set[str],
    ) -> None:
        externs.update(('PyTuple_Size', 'PyTuple_GetItem', 'PyUnicode_CompareWithASCIIString'))
        nkw = fb.fresh_reg(IR_I64, prefix='nkw_')
        fb.emit(Call(nkw, SymAddr('PyTuple_Size', extern=True), (CallArg(kwnames_reg, IR_PTR),), IR_I64))

        ki_slot = fb.alloca(8, 8, prefix='ki_slot_')
        fb.emit(Store(ki_slot, IntConst(0, IR_I64), IR_I64))

        loop_hdr = fb.fresh_label('kw_hdr_')
        loop_body = fb.fresh_label('kw_body_')
        loop_step = fb.fresh_label('kw_step_')
        fb.terminate(Jump(loop_hdr))

        fb.switch_to(loop_hdr)
        ki = fb.fresh_reg(IR_I64, prefix='ki_')
        fb.emit(Load(ki, ki_slot, IR_I64))
        cond = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(cond, CmpPred.LT, ki, nkw))
        fb.terminate(Branch(cond, loop_body, kw_done_lbl))

        fb.switch_to(loop_body)
        kw_name = fb.fresh_reg(IR_PTR, prefix='kwname_')
        fb.emit(Call(
            kw_name,
            SymAddr('PyTuple_GetItem', extern=True),
            (CallArg(kwnames_reg, IR_PTR), CallArg(ki, IR_I64)),
            IR_PTR,
        ))
        arg_idx = fb.fresh_reg(IR_I64)
        fb.emit(BinOp(arg_idx, BinOpKind.ADD, nargs_reg, ki))
        byte_off = fb.fresh_reg(IR_I64)
        fb.emit(BinOp(byte_off, BinOpKind.MUL, arg_idx, IntConst(8, IR_I64)))
        val_ptr = fb.fresh_reg(IR_PTR)
        fb.emit(PtrAdd(val_ptr, args_reg, byte_off))
        kw_val = fb.fresh_reg(IR_PTR, prefix='kwval_')
        fb.emit(Load(kw_val, val_ptr, IR_PTR))

        for idx, pspec in enumerate(pspecs):
            cmp_res = fb.fresh_reg(IR_I32)
            fb.emit(Call(
                cmp_res,
                SymAddr('PyUnicode_CompareWithASCIIString', extern=True),
                (CallArg(kw_name, IR_PTR), CallArg(SymAddr(strings.intern(pspec.name), extern=False), IR_PTR)),
                IR_I32,
            ))
            is_match = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(is_match, CmpPred.EQ, cmp_res, IntConst(0, IR_I32)))
            match_lbl = fb.fresh_label(f'kw_hit{idx}_')
            miss_lbl = fb.fresh_label(f'kw_miss{idx}_')
            fb.terminate(Branch(is_match, match_lbl, miss_lbl))

            fb.switch_to(match_lbl)
            prev = fb.fresh_reg(IR_PTR)
            fb.emit(Load(prev, slots[idx], IR_PTR))
            is_dup = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(is_dup, CmpPred.NE, prev, IntConst(0, IR_PTR)))
            dup_lbl = fb.fresh_label(f'kw_dup{idx}_')
            store_lbl = fb.fresh_label(f'kw_store{idx}_')
            fb.terminate(Branch(is_dup, dup_lbl, store_lbl))

            fb.switch_to(dup_lbl)
            self._boxing.emit_raise_type_error(
                fb,
                f'{fn_display_name}() got multiple values for argument {pspec.name!r}',
                strings=strings,
                externs=externs,
            )

            fb.switch_to(store_lbl)
            fb.emit(Store(slots[idx], kw_val, IR_PTR))
            fb.terminate(Jump(loop_step))

            fb.switch_to(miss_lbl)

        self._boxing.emit_raise_type_error(
            fb,
            f'{fn_display_name}() got an unexpected keyword argument',
            strings=strings,
            externs=externs,
        )

        fb.switch_to(loop_step)
        ki_cur = fb.fresh_reg(IR_I64)
        fb.emit(Load(ki_cur, ki_slot, IR_I64))
        ki_nxt = fb.fresh_reg(IR_I64)
        fb.emit(BinOp(ki_nxt, BinOpKind.ADD, ki_cur, IntConst(1, IR_I64)))
        fb.emit(Store(ki_slot, ki_nxt, IR_I64))
        fb.terminate(Jump(loop_hdr))

    def emit_tuple_kwds_unpack(
            self,
            fb: FunctionIrBuilder,
            *,
            fn_display_name: str,
            args_reg: Reg,
            kwds_reg: Reg,
            ir_params: ta.Sequence[IrParam],
            pspecs: ta.Sequence[PyParamSpec],
            param_is_cstr: ta.Sequence[bool],
            strings: GlueStringPool,
            externs: set[str],
    ) -> list[CallArg]:
        """Unpack `(PyObject *args_tuple, PyObject *kwds_dict)` with defaults and strict error checking."""

        externs.update(('PyTuple_Size', 'PyTuple_GetItem', 'PyDict_GetItemString', 'PyDict_Size'))
        n_total = len(ir_params)
        eff_specs = pspecs if len(pspecs) == n_total else tuple(PyParamSpec(name=p.name) for p in ir_params)

        slots: list[Reg] = []
        for idx in range(n_total):
            sl = fb.alloca(8, 8, prefix=f'tslot{idx}_')
            fb.emit(Store(sl, IntConst(0, IR_PTR), IR_PTR))
            slots.append(sl)

        nargs = fb.fresh_reg(IR_I64, prefix='nargs_')
        fb.emit(Call(nargs, SymAddr('PyTuple_Size', extern=True), (CallArg(args_reg, IR_PTR),), IR_I64))

        pos_ok = fb.fresh_label('tpos_ok_')
        pos_bad = fb.fresh_label('tpos_bad_')
        too_many = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(too_many, CmpPred.GT, nargs, IntConst(n_total, IR_I64)))
        fb.terminate(Branch(too_many, pos_bad, pos_ok))

        fb.switch_to(pos_bad)
        self._boxing.emit_raise_type_error(
            fb,
            f'{fn_display_name}() takes at most {n_total} positional argument(s)',
            strings=strings,
            externs=externs,
        )

        fb.switch_to(pos_ok)
        for idx in range(n_total):
            has_pos = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(has_pos, CmpPred.LT, IntConst(idx, IR_I64), nargs))
            fill_lbl = fb.fresh_label(f'tpos_fill{idx}_')
            next_lbl = fb.fresh_label(f'tpos_next{idx}_')
            fb.terminate(Branch(has_pos, fill_lbl, next_lbl))

            fb.switch_to(fill_lbl)
            item = fb.fresh_reg(IR_PTR)
            fb.emit(Call(
                item,
                SymAddr('PyTuple_GetItem', extern=True),
                (CallArg(args_reg, IR_PTR), CallArg(IntConst(idx, IR_I64), IR_I64)),
                IR_PTR,
            ))
            fb.emit(Store(slots[idx], item, IR_PTR))
            fb.terminate(Jump(next_lbl))
            fb.switch_to(next_lbl)

        # Look up known parameter names in `kwds` dict and check for duplicate / unknown keys.
        kw_entry = fb.fresh_label('tkw_entry_')
        kw_done = fb.fresh_label('tkw_done_')
        has_kw = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(has_kw, CmpPred.NE, kwds_reg, IntConst(0, IR_PTR)))
        fb.terminate(Branch(has_kw, kw_entry, kw_done))

        fb.switch_to(kw_entry)
        matched_slot = fb.alloca(8, 8, prefix='tkw_cnt_')
        fb.emit(Store(matched_slot, IntConst(0, IR_I64), IR_I64))

        for idx, pspec in enumerate(eff_specs):
            kval = fb.fresh_reg(IR_PTR, prefix=f'tkwv{idx}_')
            fb.emit(Call(
                kval,
                SymAddr('PyDict_GetItemString', extern=True),
                (CallArg(kwds_reg, IR_PTR), CallArg(SymAddr(strings.intern(pspec.name), extern=False), IR_PTR)),
                IR_PTR,
            ))
            found = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(found, CmpPred.NE, kval, IntConst(0, IR_PTR)))
            hit_lbl = fb.fresh_label(f'tkw_hit{idx}_')
            next_lbl = fb.fresh_label(f'tkw_next{idx}_')
            fb.terminate(Branch(found, hit_lbl, next_lbl))

            fb.switch_to(hit_lbl)
            prev = fb.fresh_reg(IR_PTR)
            fb.emit(Load(prev, slots[idx], IR_PTR))
            is_dup = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(is_dup, CmpPred.NE, prev, IntConst(0, IR_PTR)))
            dup_lbl = fb.fresh_label(f'tkw_dup{idx}_')
            set_lbl = fb.fresh_label(f'tkw_set{idx}_')
            fb.terminate(Branch(is_dup, dup_lbl, set_lbl))

            fb.switch_to(dup_lbl)
            self._boxing.emit_raise_type_error(
                fb,
                f'{fn_display_name}() got multiple values for argument {pspec.name!r}',
                strings=strings,
                externs=externs,
            )

            fb.switch_to(set_lbl)
            fb.emit(Store(slots[idx], kval, IR_PTR))
            c0 = fb.fresh_reg(IR_I64)
            fb.emit(Load(c0, matched_slot, IR_I64))
            c1 = fb.fresh_reg(IR_I64)
            fb.emit(BinOp(c1, BinOpKind.ADD, c0, IntConst(1, IR_I64)))
            fb.emit(Store(matched_slot, c1, IR_I64))
            fb.terminate(Jump(next_lbl))
            fb.switch_to(next_lbl)

        dict_sz = fb.fresh_reg(IR_I64, prefix='tkw_dsz_')
        fb.emit(Call(dict_sz, SymAddr('PyDict_Size', extern=True), (CallArg(kwds_reg, IR_PTR),), IR_I64))
        matched = fb.fresh_reg(IR_I64)
        fb.emit(Load(matched, matched_slot, IR_I64))
        extra_kw = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(extra_kw, CmpPred.NE, dict_sz, matched))
        unk_lbl = fb.fresh_label('tkw_unk_')
        fb.terminate(Branch(extra_kw, unk_lbl, kw_done))

        fb.switch_to(unk_lbl)
        self._boxing.emit_raise_type_error(
            fb,
            f'{fn_display_name}() got an unexpected keyword argument',
            strings=strings,
            externs=externs,
        )

        fb.switch_to(kw_done)
        return self._finalize_slots(
            fb,
            fn_display_name=fn_display_name,
            slots=slots,
            ir_params=ir_params,
            pspecs=eff_specs,
            param_is_cstr=param_is_cstr,
            strings=strings,
            externs=externs,
        )

    def _finalize_slots(
            self,
            fb: FunctionIrBuilder,
            *,
            fn_display_name: str,
            slots: ta.Sequence[Reg],
            ir_params: ta.Sequence[IrParam],
            pspecs: ta.Sequence[PyParamSpec],
            param_is_cstr: ta.Sequence[bool],
            strings: GlueStringPool,
            externs: set[str],
    ) -> list[CallArg]:
        out: list[CallArg] = []

        for idx, (param, pspec) in enumerate(zip(ir_params, pspecs)):
            if not isinstance(param.ty, ScalarType):
                raise GlueError(f'{fn_display_name!r} parameter {param.name!r} has non-scalar type {param.ty!r}')

            is_cstr = idx < len(param_is_cstr) and param_is_cstr[idx]
            py_val = fb.fresh_reg(IR_PTR, prefix=f'argp{idx}_')
            fb.emit(Load(py_val, slots[idx], IR_PTR))

            is_missing = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(is_missing, CmpPred.EQ, py_val, IntConst(0, IR_PTR)))
            miss_lbl = fb.fresh_label(f'arg_miss{idx}_')
            pres_lbl = fb.fresh_label(f'arg_pres{idx}_')

            if not pspec.has_default:
                fb.terminate(Branch(is_missing, miss_lbl, pres_lbl))

                fb.switch_to(miss_lbl)
                self._boxing.emit_raise_type_error(
                    fb,
                    f'{fn_display_name}() missing required argument {pspec.name!r}',
                    strings=strings,
                    externs=externs,
                )

                fb.switch_to(pres_lbl)
                unb = self._boxing.emit_unbox(fb, py_val, param.ty, externs, is_cstr=is_cstr)
                out.append(CallArg(unb, param.ty))
                continue

            # Optional argument with compile-time default: join unboxed value vs default through a typed local slot.
            sz, al = _scalar_size_align(param.ty)
            val_slot = fb.alloca(sz, al, prefix=f'argv{idx}_')
            done_lbl = fb.fresh_label(f'arg_done{idx}_')
            fb.terminate(Branch(is_missing, miss_lbl, pres_lbl))

            fb.switch_to(miss_lbl)
            def_val = self._boxing.emit_default_const(
                pspec.default_val,
                param.ty,
                is_cstr=is_cstr,
                strings=strings,
            )
            fb.emit(Store(val_slot, def_val, param.ty))
            fb.terminate(Jump(done_lbl))

            fb.switch_to(pres_lbl)
            unb = self._boxing.emit_unbox(fb, py_val, param.ty, externs, is_cstr=is_cstr)
            fb.emit(Store(val_slot, unb, param.ty))
            fb.terminate(Jump(done_lbl))

            fb.switch_to(done_lbl)
            loaded = fb.fresh_reg(param.ty, prefix=f'argf{idx}_')
            fb.emit(Load(loaded, val_slot, param.ty))
            out.append(CallArg(loaded, param.ty))

        return out
