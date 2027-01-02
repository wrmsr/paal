"""
CPython `METH_FASTCALL` wrapper, method-table, and scalar/C-string boxing/unboxing IR emitter (`PyBoxingEmitter`).
"""
import typing as ta

from paal.tools.c.frontend.builder import FunctionIrBuilder
from paal.tools.c.ir import IR_F64
from paal.tools.c.ir import IR_I32
from paal.tools.c.ir import IR_I64
from paal.tools.c.ir import IR_PTR
from paal.tools.c.ir import IR_U64
from paal.tools.c.ir import IR_VOID
from paal.tools.c.ir import Branch
from paal.tools.c.ir import Call
from paal.tools.c.ir import CallArg
from paal.tools.c.ir import Cast
from paal.tools.c.ir import CmpOp
from paal.tools.c.ir import CmpPred
from paal.tools.c.ir import FloatConst
from paal.tools.c.ir import IntConst
from paal.tools.c.ir import IrFunction
from paal.tools.c.ir import IrGlobal
from paal.tools.c.ir import IrParam
from paal.tools.c.ir import IrValue
from paal.tools.c.ir import Linkage
from paal.tools.c.ir import Load
from paal.tools.c.ir import PtrAdd
from paal.tools.c.ir import Reg
from paal.tools.c.ir import Return
from paal.tools.c.ir import ScalarKind
from paal.tools.c.ir import ScalarType
from paal.tools.c.ir import SymAddr
from paal.utils import check

from ...cimport import CHeaderModule
from ...errors import GlueError
from .abi import GlueStringPool
from .abi import PyCallableSpec
from .abi import StructImage


if ta.TYPE_CHECKING:
    from .kwargs import PyKwargsEmitter


##


class PyBoxingEmitter:
    """Stateless IR emitter for `METH_FASTCALL` wrappers, `PyMethodDef[]` tables, and scalar/C-str box/unbox."""

    def emit_method_table(
            self,
            *,
            table_sym: str,
            wrapper_prefix: str,
            specs: ta.Sequence[PyCallableSpec],
            py_header: CHeaderModule,
            strings: GlueStringPool,
            extra_globals: list[IrGlobal],
            extra_funcs: list[IrFunction],
            extra_externs: set[str],
            kwargs_emitter: PyKwargsEmitter | None = None,
    ) -> str:
        wrapper_names: dict[str, str] = {}
        wrapper_flags: dict[str, int] = {}
        meth_fastcall = py_header.const('METH_FASTCALL')
        meth_keywords = py_header.constants.get('METH_KEYWORDS', 0x0002)

        for sp in specs:
            wname = f'{wrapper_prefix}{sp.py_name}'
            wrapper_names[sp.py_name] = wname
            if sp.use_keywords:
                if kwargs_emitter is None:
                    raise GlueError(f'{sp.py_name!r} requires keywords/defaults but no PyKwargsEmitter was supplied')
                wrapper_flags[sp.py_name] = meth_fastcall | meth_keywords
                extra_funcs.append(kwargs_emitter.build_fastcall_keywords_wrapper(
                    wname,
                    sp,
                    strings=strings,
                    externs=extra_externs,
                ))
            else:
                wrapper_flags[sp.py_name] = meth_fastcall
                extra_funcs.append(self.build_fastcall_wrapper(
                    wname,
                    sp,
                    strings=strings,
                    externs=extra_externs,
                ))

        mdef_sz = py_header.sizeof('PyMethodDef')
        mdef_al = py_header.alignof('PyMethodDef')
        off_ml_name = py_header.offsetof('PyMethodDef', 'ml_name')
        off_ml_meth = py_header.offsetof('PyMethodDef', 'ml_meth')
        off_ml_flags = py_header.offsetof('PyMethodDef', 'ml_flags')
        off_ml_doc = py_header.offsetof('PyMethodDef', 'ml_doc')

        methods_img = StructImage((len(specs) + 1) * mdef_sz)
        for idx, sp in enumerate(specs):
            base = idx * mdef_sz
            methods_img.put_sym(base + off_ml_name, strings.intern(sp.py_name))
            methods_img.put_sym(base + off_ml_meth, wrapper_names[sp.py_name])
            methods_img.put_int(base + off_ml_flags, 4, wrapper_flags[sp.py_name])
            if sp.doc:
                methods_img.put_sym(base + off_ml_doc, strings.intern(sp.doc))

        extra_globals.append(IrGlobal(
            name=table_sym,
            align=mdef_al,
            linkage=Linkage.INTERNAL,
            readonly=False,
            items=methods_img.build(),
        ))
        return table_sym

    def emit_raise_type_error(
            self,
            fb: FunctionIrBuilder,
            msg: str,
            *,
            strings: GlueStringPool,
            externs: set[str],
            exc_sym: str = 'PyExc_TypeError',
            fail_val: IrValue | None = None,
    ) -> None:
        externs.update((exc_sym, 'PyErr_SetString'))
        exc_ty = fb.fresh_reg(IR_PTR)
        fb.emit(Load(exc_ty, SymAddr(exc_sym, extern=True), IR_PTR))
        msg_sym = strings.intern(msg)
        fb.emit(Call(
            None,
            SymAddr('PyErr_SetString', extern=True),
            (CallArg(exc_ty, IR_PTR), CallArg(SymAddr(msg_sym, extern=False), IR_PTR)),
            IR_VOID,
        ))
        fb.terminate(Return(fail_val if fail_val is not None else IntConst(0, IR_PTR)))

    def build_fastcall_wrapper(
            self,
            wrapper_name: str,
            sp: PyCallableSpec,
            *,
            strings: GlueStringPool,
            externs: set[str],
    ) -> IrFunction:
        fb = FunctionIrBuilder(
            name=wrapper_name,
            ret_ty=IR_PTR,
            params=(
                IrParam('p_self', IR_PTR),
                IrParam('p_args', IR_PTR),
                IrParam('p_nargs', IR_I64),
            ),
            linkage=Linkage.INTERNAL,
        )
        self_reg = Reg('p_self', IR_PTR)
        args_reg = Reg('p_args', IR_PTR)
        nargs_reg = Reg('p_nargs', IR_I64)
        user_params = sp.ir_func.params[1:] if sp.pass_self else sp.ir_func.params
        expected = len(user_params)

        ok_arity = fb.fresh_label('arity_ok_')
        bad_arity = fb.fresh_label('arity_bad_')
        cmp_n = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(cmp_n, CmpPred.EQ, nargs_reg, IntConst(expected, IR_I64)))
        fb.terminate(Branch(cmp_n, ok_arity, bad_arity))

        fb.switch_to(bad_arity)
        self.emit_raise_type_error(
            fb,
            f'{sp.py_name}() takes exactly {expected} argument(s)',
            strings=strings,
            externs=externs,
        )

        fb.switch_to(ok_arity)
        native_args: list[CallArg] = []
        if sp.pass_self:
            native_args.append(CallArg(self_reg, IR_PTR))

        for idx, param in enumerate(user_params):
            if not isinstance(param.ty, ScalarType):
                raise GlueError(f'{sp.py_name!r} parameter {param.name!r} has non-scalar type {param.ty!r}')

            elem_ptr: IrValue = args_reg
            if idx > 0:
                p_reg = fb.fresh_reg(IR_PTR)
                fb.emit(PtrAdd(p_reg, args_reg, IntConst(idx * 8, IR_I64)))
                elem_ptr = p_reg

            py_arg = fb.fresh_reg(IR_PTR, prefix=f'pya{idx}_')
            fb.emit(Load(py_arg, elem_ptr, IR_PTR))
            is_cstr = idx < len(sp.param_is_cstr) and sp.param_is_cstr[idx]
            unboxed = self.emit_unbox(fb, py_arg, param.ty, externs, is_cstr=is_cstr)
            native_args.append(CallArg(unboxed, param.ty))

        ret_ty = sp.ir_func.ret_ty
        if not isinstance(ret_ty, ScalarType):
            raise GlueError(f'{sp.py_name!r} has non-scalar return type {ret_ty!r}')

        native_res = None if ret_ty.kind is ScalarKind.VOID else fb.fresh_reg(ret_ty, prefix='nres_')
        fb.emit(Call(native_res, SymAddr(sp.ir_name, extern=False), tuple(native_args), ret_ty))
        if ret_ty.kind is not ScalarKind.PTR or sp.ret_is_cstr:
            self.emit_err_check_always(fb, externs)

        boxed = self.emit_box(
            fb,
            native_res,
            ret_ty,
            externs,
            ret_is_bool=sp.ret_is_bool,
            ret_is_cstr=sp.ret_is_cstr,
        )
        fb.terminate(Return(boxed))
        return fb.finish()

    def emit_default_const(
            self,
            default_val: object,
            dst_ty: ScalarType,
            *,
            is_cstr: bool,
            strings: GlueStringPool,
    ) -> IrValue:
        k = dst_ty.kind

        if is_cstr:
            if default_val is None:
                return IntConst(0, IR_PTR)
            if isinstance(default_val, str):
                return SymAddr(strings.intern(default_val), extern=False)
            raise GlueError(f'C-string default must be str or None, got {default_val!r}')

        if k is ScalarKind.PTR:
            if default_val is None or default_val == 0:
                return IntConst(0, IR_PTR)
            raise GlueError(f'pointer/PyObj default must be None or 0, got {default_val!r}')

        if k in (ScalarKind.F32, ScalarKind.F64):
            if not isinstance(default_val, (int, float)):
                raise GlueError(f'float default must be numeric, got {default_val!r}')
            return FloatConst(float(default_val), dst_ty)

        if isinstance(default_val, bool):
            return IntConst(1 if default_val else 0, dst_ty)

        if isinstance(default_val, int):
            return IntConst(default_val, dst_ty)

        raise GlueError(f'unsupported default value {default_val!r} for type {dst_ty!r}')

    def emit_unbox(
            self,
            fb: FunctionIrBuilder,
            py_obj: Reg,
            dst_ty: ScalarType,
            externs: set[str],
            *,
            is_cstr: bool = False,
            fail_val: IrValue | None = None,
    ) -> IrValue:
        k = dst_ty.kind
        err_ret = fail_val if fail_val is not None else IntConst(0, IR_PTR)

        if k is ScalarKind.PTR:
            if not is_cstr:
                return py_obj

            externs.add('PyUnicode_AsUTF8')
            s_ptr = fb.fresh_reg(IR_PTR, prefix='unb_s_')
            fb.emit(Call(s_ptr, SymAddr('PyUnicode_AsUTF8', extern=True), (CallArg(py_obj, IR_PTR),), IR_PTR))
            is_null = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(is_null, CmpPred.EQ, s_ptr, IntConst(0, IR_PTR)))
            fail_lbl = fb.fresh_label('cstr_null_')
            ok_lbl = fb.fresh_label('cstr_ok_')
            fb.terminate(Branch(is_null, fail_lbl, ok_lbl))
            fb.switch_to(fail_lbl)
            fb.terminate(Return(err_ret))
            fb.switch_to(ok_lbl)
            return s_ptr

        if k in (ScalarKind.I8, ScalarKind.I16, ScalarKind.I32, ScalarKind.I64):
            externs.update(('PyLong_AsLongLong', 'PyErr_Occurred'))
            raw = fb.fresh_reg(IR_I64, prefix='unb_i_')
            fb.emit(Call(raw, SymAddr('PyLong_AsLongLong', extern=True), (CallArg(py_obj, IR_PTR),), IR_I64))
            self.emit_err_check(fb, raw, IntConst(-1, IR_I64), externs, fail_val=err_ret)
            if k is ScalarKind.I64:
                return raw
            casted = fb.fresh_reg(dst_ty)
            fb.emit(Cast(casted, raw, dst_ty))
            return casted

        if k in (ScalarKind.U8, ScalarKind.U16, ScalarKind.U32, ScalarKind.U64):
            externs.update(('PyLong_AsUnsignedLongLong', 'PyErr_Occurred'))
            raw_u = fb.fresh_reg(IR_U64, prefix='unb_u_')
            fb.emit(Call(raw_u, SymAddr('PyLong_AsUnsignedLongLong', extern=True), (CallArg(py_obj, IR_PTR),), IR_U64))
            self.emit_err_check(fb, raw_u, IntConst(-1 & 0xFFFFFFFFFFFFFFFF, IR_U64), externs, fail_val=err_ret)
            if k is ScalarKind.U64:
                return raw_u
            casted_u = fb.fresh_reg(dst_ty)
            fb.emit(Cast(casted_u, raw_u, dst_ty))
            return casted_u

        if k in (ScalarKind.F32, ScalarKind.F64):
            externs.update(('PyFloat_AsDouble', 'PyErr_Occurred'))
            raw_f = fb.fresh_reg(IR_F64, prefix='unb_f_')
            fb.emit(Call(raw_f, SymAddr('PyFloat_AsDouble', extern=True), (CallArg(py_obj, IR_PTR),), IR_F64))
            self.emit_err_check_always(fb, externs, fail_val=err_ret)
            if k is ScalarKind.F64:
                return raw_f
            casted_f = fb.fresh_reg(dst_ty)
            fb.emit(Cast(casted_f, raw_f, dst_ty))
            return casted_f

        raise GlueError(f'unsupported CPython parameter type for unboxing: {dst_ty!r}')

    def emit_err_check(
            self,
            fb: FunctionIrBuilder,
            val: Reg,
            err_val: IntConst,
            externs: set[str],
            *,
            fail_val: IrValue | None = None,
    ) -> None:
        check_lbl = fb.fresh_label('err_chk_')
        ok_lbl = fb.fresh_label('err_ok_')
        is_sent = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(is_sent, CmpPred.EQ, val, err_val))
        fb.terminate(Branch(is_sent, check_lbl, ok_lbl))
        fb.switch_to(check_lbl)
        self.emit_err_check_always(fb, externs, ok_lbl=ok_lbl, fail_val=fail_val)

    def emit_err_check_always(
            self,
            fb: FunctionIrBuilder,
            externs: set[str],
            *,
            ok_lbl: str | None = None,
            fail_val: IrValue | None = None,
    ) -> None:
        externs.add('PyErr_Occurred')
        err = fb.fresh_reg(IR_PTR)
        fb.emit(Call(err, SymAddr('PyErr_Occurred', extern=True), (), IR_PTR))
        has_err = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(has_err, CmpPred.NE, err, IntConst(0, IR_PTR)))
        fail_lbl = fb.fresh_label('err_ret_')
        cont_lbl = ok_lbl if ok_lbl is not None else fb.fresh_label('err_ok_')
        fb.terminate(Branch(has_err, fail_lbl, cont_lbl))
        fb.switch_to(fail_lbl)
        fb.terminate(Return(fail_val if fail_val is not None else IntConst(0, IR_PTR)))
        fb.switch_to(cont_lbl)

    def emit_box(
            self,
            fb: FunctionIrBuilder,
            val: Reg | None,
            src_ty: ScalarType,
            externs: set[str],
            *,
            ret_is_bool: bool = False,
            ret_is_cstr: bool = False,
    ) -> IrValue:
        k = src_ty.kind
        if k is ScalarKind.VOID:
            externs.update(('_Py_NoneStruct', 'Py_IncRef'))
            none_addr = SymAddr('_Py_NoneStruct', extern=True)
            fb.emit(Call(None, SymAddr('Py_IncRef', extern=True), (CallArg(none_addr, IR_PTR),), IR_VOID))
            return none_addr

        val = check.not_none(val)
        if ret_is_bool:
            externs.add('PyBool_FromLong')
            v64_b: IrValue = val
            if k is not ScalarKind.I64:
                v64_b = fb.fresh_reg(IR_I64)
                fb.emit(Cast(v64_b, val, IR_I64))
            out_b = fb.fresh_reg(IR_PTR, prefix='box_b_')
            fb.emit(Call(out_b, SymAddr('PyBool_FromLong', extern=True), (CallArg(v64_b, IR_I64),), IR_PTR))
            return out_b

        if k is ScalarKind.PTR:
            if not ret_is_cstr:
                return val

            externs.add('PyUnicode_FromString')
            out_s = fb.fresh_reg(IR_PTR, prefix='box_s_')
            fb.emit(Call(out_s, SymAddr('PyUnicode_FromString', extern=True), (CallArg(val, IR_PTR),), IR_PTR))
            return out_s

        if k in (ScalarKind.I8, ScalarKind.I16, ScalarKind.I32, ScalarKind.I64):
            externs.add('PyLong_FromLongLong')
            v64: IrValue = val
            if k is not ScalarKind.I64:
                v64 = fb.fresh_reg(IR_I64)
                fb.emit(Cast(v64, val, IR_I64))
            out = fb.fresh_reg(IR_PTR, prefix='box_i_')
            fb.emit(Call(out, SymAddr('PyLong_FromLongLong', extern=True), (CallArg(v64, IR_I64),), IR_PTR))
            return out

        if k in (ScalarKind.U8, ScalarKind.U16, ScalarKind.U32, ScalarKind.U64):
            externs.add('PyLong_FromUnsignedLongLong')
            u64: IrValue = val
            if k is not ScalarKind.U64:
                u64 = fb.fresh_reg(IR_U64)
                fb.emit(Cast(u64, val, IR_U64))
            out_u = fb.fresh_reg(IR_PTR, prefix='box_u_')
            fb.emit(Call(out_u, SymAddr('PyLong_FromUnsignedLongLong', extern=True), (CallArg(u64, IR_U64),), IR_PTR))
            return out_u

        if k in (ScalarKind.F32, ScalarKind.F64):
            externs.add('PyFloat_FromDouble')
            fv: IrValue = val
            if k is ScalarKind.F32:
                fv = fb.fresh_reg(IR_F64)
                fb.emit(Cast(fv, val, IR_F64))
            out_f = fb.fresh_reg(IR_PTR, prefix='box_f_')
            fb.emit(Call(out_f, SymAddr('PyFloat_FromDouble', extern=True), (CallArg(fv, IR_F64),), IR_PTR))
            return out_f

        raise GlueError(f'unsupported CPython return type for boxing: {src_ty!r}')
