"""
CPython `@cpy.pyclass` property-setter and protocol-slot wrapper emitters (`PyClassSlotEmitter`):
`PyGetSetDef.set`, `Py_tp_repr`, `Py_tp_call`, `Py_sq_length`, `Py_mp_subscript`, `Py_mp_ass_subscript`,
`Py_tp_iter`, and `Py_tp_iternext`.
"""
import typing as ta

from paal.tools.c.frontend.builder import FunctionIrBuilder
from paal.tools.c.ir import IR_I32
from paal.tools.c.ir import IR_I64
from paal.tools.c.ir import IR_PTR
from paal.tools.c.ir import IR_VOID
from paal.tools.c.ir import Branch
from paal.tools.c.ir import Call
from paal.tools.c.ir import CallArg
from paal.tools.c.ir import Cast
from paal.tools.c.ir import CmpOp
from paal.tools.c.ir import CmpPred
from paal.tools.c.ir import IntConst
from paal.tools.c.ir import IrFunction
from paal.tools.c.ir import IrParam
from paal.tools.c.ir import Linkage
from paal.tools.c.ir import Reg
from paal.tools.c.ir import Return
from paal.tools.c.ir import ScalarKind
from paal.tools.c.ir import ScalarType
from paal.tools.c.ir import SymAddr

from ...errors import GlueError
from ..types import PyParamSpec
from .abi import GlueStringPool
from .boxing import PyBoxingEmitter
from .kwargs import PyKwargsEmitter


##


class PyClassSlotEmitter:
    """Stateless IR emitter for `@cpy.pyclass` setters and protocol slots (`repr`, `call`, `len`, indexing, iter)."""

    def __init__(
            self,
            *,
            boxing: PyBoxingEmitter | None = None,
            kwargs_emitter: PyKwargsEmitter | None = None,
    ) -> None:
        super().__init__()

        self._boxing = boxing if boxing is not None else PyBoxingEmitter()
        self._kwargs = kwargs_emitter if kwargs_emitter is not None else PyKwargsEmitter(boxing=self._boxing)

    def build_prop_setter(
            self,
            *,
            wrapper_name: str,
            prop_name: str,
            ir_name: str,
            ir_fn: IrFunction,
            val_is_cstr: bool,
            strings: GlueStringPool,
            externs: set[str],
    ) -> IrFunction:
        """Emit `int setter(PyObject *obj, PyObject *value, void *closure)` directly in `paal.tools.c.ir`."""

        if len(ir_fn.params) != 2 or not isinstance(ir_fn.params[1].ty, ScalarType):
            raise GlueError(f'@cpy.pysetter {ir_name!r} must take (self, scalar_val)')

        fb = FunctionIrBuilder(
            name=wrapper_name,
            ret_ty=IR_I32,
            params=(
                IrParam('p_obj', IR_PTR),
                IrParam('p_val', IR_PTR),
                IrParam('p_clos', IR_PTR),
            ),
            linkage=Linkage.INTERNAL,
        )
        obj_reg = Reg('p_obj', IR_PTR)
        val_reg = Reg('p_val', IR_PTR)
        err_ret = IntConst(-1, IR_I32)

        is_del = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(is_del, CmpPred.EQ, val_reg, IntConst(0, IR_PTR)))
        del_lbl = fb.fresh_label('set_del_')
        ok_lbl = fb.fresh_label('set_ok_')
        fb.terminate(Branch(is_del, del_lbl, ok_lbl))

        fb.switch_to(del_lbl)
        self._boxing.emit_raise_type_error(
            fb,
            f'cannot delete attribute {prop_name!r}',
            strings=strings,
            externs=externs,
            exc_sym='PyExc_AttributeError',
            fail_val=err_ret,
        )

        fb.switch_to(ok_lbl)
        val_ty = ir_fn.params[1].ty
        unb = self._boxing.emit_unbox(fb, val_reg, val_ty, externs, is_cstr=val_is_cstr, fail_val=err_ret)
        fb.emit(Call(
            None,
            SymAddr(ir_name, extern=False),
            (CallArg(obj_reg, IR_PTR), CallArg(unb, val_ty)),
            IR_VOID,
        ))
        self._boxing.emit_err_check_always(fb, externs, fail_val=err_ret)
        fb.terminate(Return(IntConst(0, IR_I32)))
        return fb.finish()

    def build_tp_repr(
            self,
            *,
            wrapper_name: str,
            ir_name: str,
            ir_fn: IrFunction,
            ret_is_cstr: bool,
            externs: set[str],
    ) -> IrFunction:
        """Emit `PyObject *tp_repr(PyObject *obj)` calling native `__repr__` (`-> PyObj` or `-> ConstPtr[c_char]`)."""

        ret_ty = ir_fn.ret_ty
        if not isinstance(ret_ty, ScalarType) or ret_ty.kind is not ScalarKind.PTR:
            raise GlueError(f'__repr__ {ir_name!r} must return PyObj or ConstPtr[c_char]')

        fb = FunctionIrBuilder(
            name=wrapper_name,
            ret_ty=IR_PTR,
            params=(IrParam('p_obj', IR_PTR),),
            linkage=Linkage.INTERNAL,
        )
        res = fb.fresh_reg(IR_PTR, prefix='repr_')
        fb.emit(Call(res, SymAddr(ir_name, extern=False), (CallArg(Reg('p_obj', IR_PTR), IR_PTR),), IR_PTR))
        if ret_is_cstr:
            self._boxing.emit_err_check_always(fb, externs)
        boxed = self._boxing.emit_box(fb, res, ret_ty, externs, ret_is_cstr=ret_is_cstr)
        fb.terminate(Return(boxed))
        return fb.finish()

    def build_tp_call(
            self,
            *,
            wrapper_name: str,
            cls_py_name: str,
            ir_fn: IrFunction,
            call_params: ta.Sequence[PyParamSpec],
            param_is_cstr: ta.Sequence[bool],
            ret_is_bool: bool,
            ret_is_cstr: bool,
            strings: GlueStringPool,
            externs: set[str],
    ) -> IrFunction:
        """Emit `PyObject *tp_call(PyObject *self, PyObject *args, PyObject *kwds)` with kwargs & defaults."""

        fb = FunctionIrBuilder(
            name=wrapper_name,
            ret_ty=IR_PTR,
            params=(
                IrParam('p_self', IR_PTR),
                IrParam('p_args', IR_PTR),
                IrParam('p_kwds', IR_PTR),
            ),
            linkage=Linkage.INTERNAL,
        )
        self_reg = Reg('p_self', IR_PTR)
        args_reg = Reg('p_args', IR_PTR)
        kwds_reg = Reg('p_kwds', IR_PTR)

        unboxed_args = self._kwargs.emit_tuple_kwds_unpack(
            fb,
            fn_display_name=f'{cls_py_name}.__call__',
            args_reg=args_reg,
            kwds_reg=kwds_reg,
            ir_params=ir_fn.params[1:],
            pspecs=call_params,
            param_is_cstr=param_is_cstr,
            strings=strings,
            externs=externs,
        )

        ret_ty = ir_fn.ret_ty
        if not isinstance(ret_ty, ScalarType):
            raise GlueError(f'{cls_py_name}.__call__ has non-scalar return type {ret_ty!r}')

        res = None if ret_ty.kind is ScalarKind.VOID else fb.fresh_reg(ret_ty, prefix='cres_')
        fb.emit(Call(res, SymAddr(ir_fn.name, extern=False), (CallArg(self_reg, IR_PTR), *unboxed_args), ret_ty))
        if ret_ty.kind is not ScalarKind.PTR or ret_is_cstr:
            self._boxing.emit_err_check_always(fb, externs)

        boxed = self._boxing.emit_box(
            fb,
            res,
            ret_ty,
            externs,
            ret_is_bool=ret_is_bool,
            ret_is_cstr=ret_is_cstr,
        )
        fb.terminate(Return(boxed))
        return fb.finish()

    def build_sq_length(
            self,
            *,
            wrapper_name: str,
            ir_name: str,
            ir_fn: IrFunction,
            externs: set[str],
    ) -> IrFunction:
        """Emit `Py_ssize_t sq_length(PyObject *obj)` calling native `__len__`."""

        ret_ty = ir_fn.ret_ty
        if not isinstance(ret_ty, ScalarType) or ret_ty.kind is ScalarKind.VOID:
            raise GlueError(f'__len__ {ir_name!r} must return an integer scalar')

        fb = FunctionIrBuilder(
            name=wrapper_name,
            ret_ty=IR_I64,
            params=(IrParam('p_obj', IR_PTR),),
            linkage=Linkage.INTERNAL,
        )
        res = fb.fresh_reg(ret_ty, prefix='len_')
        fb.emit(Call(res, SymAddr(ir_name, extern=False), (CallArg(Reg('p_obj', IR_PTR), IR_PTR),), ret_ty))
        self._boxing.emit_err_check_always(fb, externs, fail_val=IntConst(-1, IR_I64))

        out_val = res
        if ret_ty.kind is not ScalarKind.I64:
            casted = fb.fresh_reg(IR_I64)
            fb.emit(Cast(casted, res, IR_I64))
            out_val = casted

        fb.terminate(Return(out_val))
        return fb.finish()

    def build_mp_subscript(
            self,
            *,
            wrapper_name: str,
            ir_name: str,
            ir_fn: IrFunction,
            key_is_cstr: bool,
            ret_is_bool: bool,
            ret_is_cstr: bool,
            externs: set[str],
    ) -> IrFunction:
        """Emit `PyObject *mp_subscript(PyObject *obj, PyObject *key)` calling native `__getitem__`."""

        if len(ir_fn.params) != 2 or not isinstance(ir_fn.params[1].ty, ScalarType):
            raise GlueError(f'__getitem__ {ir_name!r} must take (self, scalar_key)')

        ret_ty = ir_fn.ret_ty
        if not isinstance(ret_ty, ScalarType):
            raise GlueError(f'__getitem__ {ir_name!r} has non-scalar return type {ret_ty!r}')

        fb = FunctionIrBuilder(
            name=wrapper_name,
            ret_ty=IR_PTR,
            params=(IrParam('p_obj', IR_PTR), IrParam('p_key', IR_PTR)),
            linkage=Linkage.INTERNAL,
        )
        key_ty = ir_fn.params[1].ty
        unb_key = self._boxing.emit_unbox(fb, Reg('p_key', IR_PTR), key_ty, externs, is_cstr=key_is_cstr)

        res = None if ret_ty.kind is ScalarKind.VOID else fb.fresh_reg(ret_ty, prefix='gitem_')
        fb.emit(Call(
            res,
            SymAddr(ir_name, extern=False),
            (CallArg(Reg('p_obj', IR_PTR), IR_PTR), CallArg(unb_key, key_ty)),
            ret_ty,
        ))
        if ret_ty.kind is not ScalarKind.PTR or ret_is_cstr:
            self._boxing.emit_err_check_always(fb, externs)

        boxed = self._boxing.emit_box(
            fb,
            res,
            ret_ty,
            externs,
            ret_is_bool=ret_is_bool,
            ret_is_cstr=ret_is_cstr,
        )
        fb.terminate(Return(boxed))
        return fb.finish()

    def build_mp_ass_subscript(
            self,
            *,
            wrapper_name: str,
            ir_name: str,
            ir_fn: IrFunction,
            key_is_cstr: bool,
            val_is_cstr: bool,
            strings: GlueStringPool,
            externs: set[str],
    ) -> IrFunction:
        """Emit `int mp_ass_subscript(PyObject *obj, PyObject *key, PyObject *val)` calling native `__setitem__`."""

        if (
            len(ir_fn.params) != 3 or
            not isinstance(ir_fn.params[1].ty, ScalarType) or
            not isinstance(ir_fn.params[2].ty, ScalarType)
        ):
            raise GlueError(f'__setitem__ {ir_name!r} must take (self, scalar_key, scalar_val)')

        fb = FunctionIrBuilder(
            name=wrapper_name,
            ret_ty=IR_I32,
            params=(
                IrParam('p_obj', IR_PTR),
                IrParam('p_key', IR_PTR),
                IrParam('p_val', IR_PTR),
            ),
            linkage=Linkage.INTERNAL,
        )
        val_reg = Reg('p_val', IR_PTR)
        err_ret = IntConst(-1, IR_I32)

        is_del = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(is_del, CmpPred.EQ, val_reg, IntConst(0, IR_PTR)))
        del_lbl = fb.fresh_label('sitem_del_')
        ok_lbl = fb.fresh_label('sitem_ok_')
        fb.terminate(Branch(is_del, del_lbl, ok_lbl))

        fb.switch_to(del_lbl)
        self._boxing.emit_raise_type_error(
            fb,
            'item deletion is not supported',
            strings=strings,
            externs=externs,
            fail_val=err_ret,
        )

        fb.switch_to(ok_lbl)
        key_ty = ir_fn.params[1].ty
        val_ty = ir_fn.params[2].ty
        unb_key = self._boxing.emit_unbox(
            fb,
            Reg('p_key', IR_PTR),
            key_ty,
            externs,
            is_cstr=key_is_cstr,
            fail_val=err_ret,
        )
        unb_val = self._boxing.emit_unbox(
            fb,
            val_reg,
            val_ty,
            externs,
            is_cstr=val_is_cstr,
            fail_val=err_ret,
        )
        fb.emit(Call(
            None,
            SymAddr(ir_name, extern=False),
            (
                CallArg(Reg('p_obj', IR_PTR), IR_PTR),
                CallArg(unb_key, key_ty),
                CallArg(unb_val, val_ty),
            ),
            IR_VOID,
        ))
        self._boxing.emit_err_check_always(fb, externs, fail_val=err_ret)
        fb.terminate(Return(IntConst(0, IR_I32)))
        return fb.finish()

    def build_tp_iter_or_next(
            self,
            *,
            wrapper_name: str,
            ir_name: str,
            ir_fn: IrFunction,
            ret_is_bool: bool,
            ret_is_cstr: bool,
            externs: set[str],
    ) -> IrFunction:
        """Emit `PyObject *tp_iter(PyObject *obj)` or `PyObject *tp_iternext(PyObject *obj)`."""

        ret_ty = ir_fn.ret_ty
        if not isinstance(ret_ty, ScalarType) or ret_ty.kind is ScalarKind.VOID:
            raise GlueError(f'__iter__/__next__ {ir_name!r} must return a scalar or PyObj')

        fb = FunctionIrBuilder(
            name=wrapper_name,
            ret_ty=IR_PTR,
            params=(IrParam('p_obj', IR_PTR),),
            linkage=Linkage.INTERNAL,
        )
        res = fb.fresh_reg(ret_ty, prefix='iter_')
        fb.emit(Call(res, SymAddr(ir_name, extern=False), (CallArg(Reg('p_obj', IR_PTR), IR_PTR),), ret_ty))
        boxed = self._boxing.emit_box(
            fb,
            res,
            ret_ty,
            externs,
            ret_is_bool=ret_is_bool,
            ret_is_cstr=ret_is_cstr,
        )
        fb.terminate(Return(boxed))
        return fb.finish()
