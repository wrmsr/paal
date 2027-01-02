"""
CPython `@cpy.pyclass` IR glue emitter (`PyClassGlueEmitter`): `tp_new` (with kwargs/defaults), `tp_dealloc` (with
optional `PyObject_GC_UnTrack`), `PyGetSetDef[]` (getters + setters), protocol & GC slots (`PyType_Slot[]`),
`PyType_Spec`, and PEP 489 `Py_mod_exec`.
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
from paal.tools.c.ir import CmpOp
from paal.tools.c.ir import CmpPred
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
from paal.tools.c.ir import Store
from paal.tools.c.ir import SymAddr

from ...cimport import CHeaderModule
from ...errors import GlueError
from ..types import PyClassMeta
from .abi import GlueStringPool
from .abi import PyCallableSpec
from .abi import StructImage
from .abi import param_anns_is_cstr
from .abi import ret_ann_is_bool
from .abi import ret_ann_is_cstr
from .boxing import PyBoxingEmitter
from .kwargs import PyKwargsEmitter
from .slots import PyClassSlotEmitter


##


class PyClassGlueEmitter:
    """Emits `PyType_Spec` / `PyType_Slot[]` / `tp_new` / `tp_dealloc` / `PyGetSetDef[]` and `Py_mod_exec`."""

    def __init__(
            self,
            *,
            boxing: PyBoxingEmitter | None = None,
            kwargs_emitter: PyKwargsEmitter | None = None,
            slot_emitter: PyClassSlotEmitter | None = None,
    ) -> None:
        super().__init__()

        self._boxing = boxing if boxing is not None else PyBoxingEmitter()
        self._kwargs = kwargs_emitter if kwargs_emitter is not None else PyKwargsEmitter(boxing=self._boxing)
        self._slots = (
            slot_emitter
            if slot_emitter is not None
            else PyClassSlotEmitter(boxing=self._boxing, kwargs_emitter=self._kwargs)
        )

    def emit_pyclass(
            self,
            *,
            py_module_name: str,
            cls_meta: PyClassMeta,
            basicsize: int,
            fn_by_name: ta.Mapping[str, IrFunction],
            py_header: CHeaderModule,
            strings: GlueStringPool,
            extra_globals: list[IrGlobal],
            extra_funcs: list[IrFunction],
            extra_externs: set[str],
            export_spec: bool = False,
            spec_sym_override: str | None = None,
            sym_prefix: str = '',
    ) -> str:
        cname = cls_meta.cls.__name__
        pfx = f'{sym_prefix}_' if sym_prefix else ''
        slots: list[tuple[int, str]] = []

        init_ir = fn_by_name.get(f'{cname}____init__') if cls_meta.init_fn is not None else None
        init_cstr = param_anns_is_cstr(cls_meta.init_fn, skip_first=True) if cls_meta.init_fn is not None else ()
        tp_new_sym = f'__llpy2_{pfx}tp_new_{cname}'
        extra_funcs.append(self.build_tp_new(
            wrapper_name=tp_new_sym,
            cls_py_name=cls_meta.py_name,
            init_ir=init_ir,
            init_params=cls_meta.init_params,
            init_is_cstr=init_cstr,
            strings=strings,
            externs=extra_externs,
        ))
        slots.append((py_header.const('Py_tp_new'), tp_new_sym))

        del_ir = fn_by_name.get(f'{cname}____del__') if cls_meta.del_fn is not None else None
        tp_dealloc_sym = f'__llpy2_{pfx}tp_dealloc_{cname}'
        extra_funcs.append(self.build_tp_dealloc(
            wrapper_name=tp_dealloc_sym,
            del_ir=del_ir,
            is_gc=cls_meta.gc,
            py_header=py_header,
            externs=extra_externs,
        ))
        slots.append((py_header.const('Py_tp_dealloc'), tp_dealloc_sym))

        if cls_meta.methods:
            m_specs: list[PyCallableSpec] = []
            for mm in cls_meta.methods:
                ir_name = f'{cname}__{mm.fn.__name__}'
                ir_fn = fn_by_name.get(ir_name)
                if ir_fn is None:
                    raise GlueError(f'@cpy.pymethod {ir_name!r} not found in lowered IrModule')
                m_specs.append(PyCallableSpec(
                    ir_name=ir_name,
                    py_name=mm.py_name,
                    doc=mm.doc,
                    ir_func=ir_fn,
                    ret_is_bool=ret_ann_is_bool(mm.fn),
                    ret_is_cstr=ret_ann_is_cstr(mm.fn),
                    pass_self=True,
                    use_keywords=mm.keywords,
                    params=mm.params,
                    param_is_cstr=param_anns_is_cstr(mm.fn, skip_first=True),
                ))
            cls_meth_sym = self._boxing.emit_method_table(
                table_sym=f'__llpy2_{pfx}cls_methods_{cname}',
                wrapper_prefix=f'__llpy2_{pfx}mwrap_{cname}_',
                specs=m_specs,
                py_header=py_header,
                strings=strings,
                extra_globals=extra_globals,
                extra_funcs=extra_funcs,
                extra_externs=extra_externs,
                kwargs_emitter=self._kwargs,
            )
            slots.append((py_header.const('Py_tp_methods'), cls_meth_sym))

        if cls_meta.props:
            gs_sym = self._emit_getset_table(
                cname=cname,
                cls_meta=cls_meta,
                fn_by_name=fn_by_name,
                py_header=py_header,
                strings=strings,
                extra_globals=extra_globals,
                extra_funcs=extra_funcs,
                extra_externs=extra_externs,
                pfx=pfx,
            )
            slots.append((py_header.const('Py_tp_getset'), gs_sym))

        self._append_protocol_slots(
            cname=cname,
            cls_meta=cls_meta,
            fn_by_name=fn_by_name,
            py_header=py_header,
            strings=strings,
            slots=slots,
            extra_funcs=extra_funcs,
            extra_externs=extra_externs,
            pfx=pfx,
        )

        if cls_meta.doc:
            slots.append((py_header.const('Py_tp_doc'), strings.intern(cls_meta.doc)))

        flags = py_header.const('Py_TPFLAGS_DEFAULT')
        if cls_meta.gc:
            flags |= py_header.const('Py_TPFLAGS_HAVE_GC')

        return self._emit_type_spec(
            py_module_name=py_module_name,
            cname=cname,
            py_name=cls_meta.py_name,
            basicsize=basicsize,
            flags=flags,
            slots=slots,
            py_header=py_header,
            strings=strings,
            extra_globals=extra_globals,
            export_spec=export_spec,
            spec_sym_override=spec_sym_override,
            pfx=pfx,
        )

    def _append_protocol_slots(
            self,
            *,
            cname: str,
            cls_meta: PyClassMeta,
            fn_by_name: ta.Mapping[str, IrFunction],
            py_header: CHeaderModule,
            strings: GlueStringPool,
            slots: list[tuple[int, str]],
            extra_funcs: list[IrFunction],
            extra_externs: set[str],
            pfx: str = '',
    ) -> None:
        if cls_meta.repr_fn is not None:
            ir_name = f'{cname}____repr__'
            ir_fn = fn_by_name[ir_name]
            wsym = f'__llpy2_{pfx}tp_repr_{cname}'
            extra_funcs.append(self._slots.build_tp_repr(
                wrapper_name=wsym,
                ir_name=ir_name,
                ir_fn=ir_fn,
                ret_is_cstr=ret_ann_is_cstr(cls_meta.repr_fn),
                externs=extra_externs,
            ))
            slots.append((py_header.const('Py_tp_repr'), wsym))

        if cls_meta.call_fn is not None:
            ir_name = f'{cname}____call__'
            ir_fn = fn_by_name[ir_name]
            wsym = f'__llpy2_{pfx}tp_call_{cname}'
            extra_funcs.append(self._slots.build_tp_call(
                wrapper_name=wsym,
                cls_py_name=cls_meta.py_name,
                ir_fn=ir_fn,
                call_params=cls_meta.call_params,
                param_is_cstr=param_anns_is_cstr(cls_meta.call_fn, skip_first=True),
                ret_is_bool=ret_ann_is_bool(cls_meta.call_fn),
                ret_is_cstr=ret_ann_is_cstr(cls_meta.call_fn),
                strings=strings,
                externs=extra_externs,
            ))
            slots.append((py_header.const('Py_tp_call'), wsym))

        if cls_meta.len_fn is not None:
            ir_name = f'{cname}____len__'
            ir_fn = fn_by_name[ir_name]
            wsym = f'__llpy2_{pfx}sq_len_{cname}'
            extra_funcs.append(self._slots.build_sq_length(
                wrapper_name=wsym,
                ir_name=ir_name,
                ir_fn=ir_fn,
                externs=extra_externs,
            ))
            slots.append((py_header.const('Py_sq_length'), wsym))

        if cls_meta.getitem_fn is not None:
            ir_name = f'{cname}____getitem__'
            ir_fn = fn_by_name[ir_name]
            wsym = f'__llpy2_{pfx}mp_sub_{cname}'
            g_cstr = param_anns_is_cstr(cls_meta.getitem_fn, skip_first=True)
            extra_funcs.append(self._slots.build_mp_subscript(
                wrapper_name=wsym,
                ir_name=ir_name,
                ir_fn=ir_fn,
                key_is_cstr=bool(g_cstr and g_cstr[0]),
                ret_is_bool=ret_ann_is_bool(cls_meta.getitem_fn),
                ret_is_cstr=ret_ann_is_cstr(cls_meta.getitem_fn),
                externs=extra_externs,
            ))
            slots.append((py_header.const('Py_mp_subscript'), wsym))

        if cls_meta.setitem_fn is not None:
            ir_name = f'{cname}____setitem__'
            ir_fn = fn_by_name[ir_name]
            wsym = f'__llpy2_{pfx}mp_ass_{cname}'
            s_cstr = param_anns_is_cstr(cls_meta.setitem_fn, skip_first=True)
            extra_funcs.append(self._slots.build_mp_ass_subscript(
                wrapper_name=wsym,
                ir_name=ir_name,
                ir_fn=ir_fn,
                key_is_cstr=bool(len(s_cstr) >= 1 and s_cstr[0]),
                val_is_cstr=bool(len(s_cstr) >= 2 and s_cstr[1]),
                strings=strings,
                externs=extra_externs,
            ))
            slots.append((py_header.const('Py_mp_ass_subscript'), wsym))

        if cls_meta.iter_fn is not None:
            ir_name = f'{cname}____iter__'
            ir_fn = fn_by_name[ir_name]
            wsym = f'__llpy2_{pfx}tp_iter_{cname}'
            extra_funcs.append(self._slots.build_tp_iter_or_next(
                wrapper_name=wsym,
                ir_name=ir_name,
                ir_fn=ir_fn,
                ret_is_bool=False,
                ret_is_cstr=False,
                externs=extra_externs,
            ))
            slots.append((py_header.const('Py_tp_iter'), wsym))

        if cls_meta.next_fn is not None:
            ir_name = f'{cname}____next__'
            ir_fn = fn_by_name[ir_name]
            wsym = f'__llpy2_{pfx}tp_iternext_{cname}'
            extra_funcs.append(self._slots.build_tp_iter_or_next(
                wrapper_name=wsym,
                ir_name=ir_name,
                ir_fn=ir_fn,
                ret_is_bool=ret_ann_is_bool(cls_meta.next_fn),
                ret_is_cstr=ret_ann_is_cstr(cls_meta.next_fn),
                externs=extra_externs,
            ))
            slots.append((py_header.const('Py_tp_iternext'), wsym))

        if cls_meta.traverse_fn is not None:
            ir_name = f'{cname}____traverse__'
            if ir_name not in fn_by_name:
                raise GlueError(f'__traverse__ {ir_name!r} not found in lowered IrModule')
            slots.append((py_header.const('Py_tp_traverse'), ir_name))

        if cls_meta.clear_fn is not None:
            ir_name = f'{cname}____clear__'
            if ir_name not in fn_by_name:
                raise GlueError(f'__clear__ {ir_name!r} not found in lowered IrModule')
            slots.append((py_header.const('Py_tp_clear'), ir_name))

    def _emit_getset_table(
            self,
            *,
            cname: str,
            cls_meta: PyClassMeta,
            fn_by_name: ta.Mapping[str, IrFunction],
            py_header: CHeaderModule,
            strings: GlueStringPool,
            extra_globals: list[IrGlobal],
            extra_funcs: list[IrFunction],
            extra_externs: set[str],
            pfx: str = '',
    ) -> str:
        gs_sz = py_header.sizeof('PyGetSetDef')
        gs_al = py_header.alignof('PyGetSetDef')
        off_name = py_header.offsetof('PyGetSetDef', 'name')
        off_get = py_header.offsetof('PyGetSetDef', 'get')
        off_set = py_header.offsetof('PyGetSetDef', 'set')
        off_doc = py_header.offsetof('PyGetSetDef', 'doc')

        gs_img = StructImage((len(cls_meta.props) + 1) * gs_sz)
        for idx, pp in enumerate(cls_meta.props):
            ir_name = f'{cname}__{pp.fn.__name__}'
            ir_fn = fn_by_name.get(ir_name)
            if ir_fn is None:
                raise GlueError(f'@cpy.pyprop {ir_name!r} not found in lowered IrModule')

            gsym = f'__llpy2_{pfx}get_{cname}_{pp.py_name}'
            extra_funcs.append(self.build_prop_getter(
                wrapper_name=gsym,
                ir_name=ir_name,
                ir_fn=ir_fn,
                ret_is_bool=ret_ann_is_bool(pp.fn),
                ret_is_cstr=ret_ann_is_cstr(pp.fn),
                externs=extra_externs,
            ))
            base = idx * gs_sz
            gs_img.put_sym(base + off_name, strings.intern(pp.py_name))
            gs_img.put_sym(base + off_get, gsym)

            if pp.setter_fn is not None:
                sir_name = f'{cname}__{pp.setter_fn.__name__}'
                sir_fn = fn_by_name.get(sir_name)
                if sir_fn is None:
                    raise GlueError(f'@cpy.pysetter {sir_name!r} not found in lowered IrModule')
                ssym = f'__llpy2_{pfx}set_{cname}_{pp.py_name}'
                s_cstr = param_anns_is_cstr(pp.setter_fn, skip_first=True)
                extra_funcs.append(self._slots.build_prop_setter(
                    wrapper_name=ssym,
                    prop_name=pp.py_name,
                    ir_name=sir_name,
                    ir_fn=sir_fn,
                    val_is_cstr=bool(s_cstr and s_cstr[0]),
                    strings=strings,
                    externs=extra_externs,
                ))
                gs_img.put_sym(base + off_set, ssym)

            if pp.doc:
                gs_img.put_sym(base + off_doc, strings.intern(pp.doc))

        gs_sym = f'__llpy2_{pfx}cls_getset_{cname}'
        extra_globals.append(IrGlobal(
            name=gs_sym,
            align=gs_al,
            linkage=Linkage.INTERNAL,
            readonly=False,
            items=gs_img.build(),
        ))
        return gs_sym

    def _emit_type_spec(
            self,
            *,
            py_module_name: str,
            cname: str,
            py_name: str,
            basicsize: int,
            flags: int,
            slots: ta.Sequence[tuple[int, str]],
            py_header: CHeaderModule,
            strings: GlueStringPool,
            extra_globals: list[IrGlobal],
            export_spec: bool = False,
            spec_sym_override: str | None = None,
            pfx: str = '',
    ) -> str:
        ts_sz = py_header.sizeof('PyType_Slot')
        ts_al = py_header.alignof('PyType_Slot')
        off_ts_slot = py_header.offsetof('PyType_Slot', 'slot')
        off_ts_pfunc = py_header.offsetof('PyType_Slot', 'pfunc')

        ts_img = StructImage((len(slots) + 1) * ts_sz)
        for idx, (sid, ssym) in enumerate(slots):
            base = idx * ts_sz
            ts_img.put_int(base + off_ts_slot, 4, sid)
            ts_img.put_sym(base + off_ts_pfunc, ssym)

        ts_sym = f'__llpy2_{pfx}cls_slots_{cname}'
        extra_globals.append(IrGlobal(
            name=ts_sym,
            align=ts_al,
            linkage=Linkage.INTERNAL,
            readonly=False,
            items=ts_img.build(),
        ))

        sp_sz = py_header.sizeof('PyType_Spec')
        sp_al = py_header.alignof('PyType_Spec')
        sp_img = StructImage(sp_sz)
        sp_img.put_sym(py_header.offsetof('PyType_Spec', 'name'), strings.intern(f'{py_module_name}.{py_name}'))
        sp_img.put_int(py_header.offsetof('PyType_Spec', 'basicsize'), 4, basicsize)
        sp_img.put_int(py_header.offsetof('PyType_Spec', 'itemsize'), 4, 0)
        sp_img.put_int(py_header.offsetof('PyType_Spec', 'flags'), 4, flags)
        sp_img.put_sym(py_header.offsetof('PyType_Spec', 'slots'), ts_sym)

        spec_sym = spec_sym_override if spec_sym_override is not None else f'__llpy2_{pfx}cls_spec_{cname}'
        extra_globals.append(IrGlobal(
            name=spec_sym,
            align=sp_al,
            linkage=Linkage.EXTERNAL if export_spec else Linkage.INTERNAL,
            readonly=False,
            items=sp_img.build(),
        ))
        return spec_sym

    def build_tp_new(
            self,
            *,
            wrapper_name: str,
            cls_py_name: str,
            init_ir: IrFunction | None,
            init_params: ta.Sequence[ta.Any],
            init_is_cstr: ta.Sequence[bool],
            strings: GlueStringPool,
            externs: set[str],
    ) -> IrFunction:
        """Emit `PyObject *tp_new(PyTypeObject *tp, PyObject *args, PyObject *kwds)` with kwargs & defaults."""

        externs.update(('PyType_GenericAlloc', 'PyErr_Occurred', 'Py_DecRef'))
        fb = FunctionIrBuilder(
            name=wrapper_name,
            ret_ty=IR_PTR,
            params=(
                IrParam('p_tp', IR_PTR),
                IrParam('p_args', IR_PTR),
                IrParam('p_kwds', IR_PTR),
            ),
            linkage=Linkage.INTERNAL,
        )
        tp_reg = Reg('p_tp', IR_PTR)
        args_reg = Reg('p_args', IR_PTR)
        kwds_reg = Reg('p_kwds', IR_PTR)

        ir_init_params = init_ir.params[1:] if init_ir is not None else ()
        unboxed_args = self._kwargs.emit_tuple_kwds_unpack(
            fb,
            fn_display_name=cls_py_name,
            args_reg=args_reg,
            kwds_reg=kwds_reg,
            ir_params=ir_init_params,
            pspecs=init_params,
            param_is_cstr=init_is_cstr,
            strings=strings,
            externs=externs,
        )

        obj = fb.fresh_reg(IR_PTR, prefix='obj_')
        fb.emit(Call(
            obj,
            SymAddr('PyType_GenericAlloc', extern=True),
            (CallArg(tp_reg, IR_PTR), CallArg(IntConst(0, IR_I64), IR_I64)),
            IR_PTR,
        ))
        alloc_ok = fb.fresh_label('alloc_ok_')
        alloc_fail = fb.fresh_label('alloc_fail_')
        is_nonnull = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(is_nonnull, CmpPred.NE, obj, IntConst(0, IR_PTR)))
        fb.terminate(Branch(is_nonnull, alloc_ok, alloc_fail))

        fb.switch_to(alloc_fail)
        fb.terminate(Return(IntConst(0, IR_PTR)))

        fb.switch_to(alloc_ok)
        if init_ir is not None:
            fb.emit(Call(
                None,
                SymAddr(init_ir.name, extern=False),
                (CallArg(obj, IR_PTR), *unboxed_args),
                IR_VOID,
            ))
            err = fb.fresh_reg(IR_PTR)
            fb.emit(Call(err, SymAddr('PyErr_Occurred', extern=True), (), IR_PTR))
            has_err = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(has_err, CmpPred.NE, err, IntConst(0, IR_PTR)))
            init_fail = fb.fresh_label('init_err_')
            init_ok = fb.fresh_label('init_ok_')
            fb.terminate(Branch(has_err, init_fail, init_ok))

            fb.switch_to(init_fail)
            fb.emit(Call(None, SymAddr('Py_DecRef', extern=True), (CallArg(obj, IR_PTR),), IR_VOID))
            fb.terminate(Return(IntConst(0, IR_PTR)))

            fb.switch_to(init_ok)

        fb.terminate(Return(obj))
        return fb.finish()

    def build_tp_dealloc(
            self,
            *,
            wrapper_name: str,
            del_ir: IrFunction | None,
            is_gc: bool,
            py_header: CHeaderModule,
            externs: set[str],
    ) -> IrFunction:
        """Emit `tp_dealloc(obj)`: optional GC untrack, `__del__`, `tp->tp_free(obj)`, and `Py_DecRef(tp)`."""

        externs.add('Py_DecRef')
        fb = FunctionIrBuilder(
            name=wrapper_name,
            ret_ty=IR_VOID,
            params=(IrParam('p_obj', IR_PTR),),
            linkage=Linkage.INTERNAL,
        )
        obj_reg = Reg('p_obj', IR_PTR)

        if is_gc:
            externs.add('PyObject_GC_UnTrack')
            fb.emit(Call(None, SymAddr('PyObject_GC_UnTrack', extern=True), (CallArg(obj_reg, IR_PTR),), IR_VOID))

        if del_ir is not None:
            fb.emit(Call(None, SymAddr(del_ir.name, extern=False), (CallArg(obj_reg, IR_PTR),), IR_VOID))

        off_ob_type = py_header.offsetof('PyObject', 'ob_type')
        tp_addr: IrValue = obj_reg
        if off_ob_type != 0:
            tp_addr_r = fb.fresh_reg(IR_PTR)
            fb.emit(PtrAdd(tp_addr_r, obj_reg, IntConst(off_ob_type, IR_I64)))
            tp_addr = tp_addr_r
        tp_reg = fb.fresh_reg(IR_PTR, prefix='tp_')
        fb.emit(Load(tp_reg, tp_addr, IR_PTR))

        off_tp_free = py_header.offsetof('PyTypeObject', 'tp_free')
        free_addr_r = fb.fresh_reg(IR_PTR)
        fb.emit(PtrAdd(free_addr_r, tp_reg, IntConst(off_tp_free, IR_I64)))
        free_fn = fb.fresh_reg(IR_PTR, prefix='tp_free_')
        fb.emit(Load(free_fn, free_addr_r, IR_PTR))
        fb.emit(Call(None, free_fn, (CallArg(obj_reg, IR_PTR),), IR_VOID))

        fb.emit(Call(None, SymAddr('Py_DecRef', extern=True), (CallArg(tp_reg, IR_PTR),), IR_VOID))
        fb.terminate(Return(None))
        return fb.finish()

    def build_prop_getter(
            self,
            *,
            wrapper_name: str,
            ir_name: str,
            ir_fn: IrFunction,
            ret_is_bool: bool,
            ret_is_cstr: bool,
            externs: set[str],
    ) -> IrFunction:
        """Emit `PyObject *getter(PyObject *obj, void *closure)` directly in `paal.tools.c.ir`."""

        fb = FunctionIrBuilder(
            name=wrapper_name,
            ret_ty=IR_PTR,
            params=(IrParam('p_obj', IR_PTR), IrParam('p_clos', IR_PTR)),
            linkage=Linkage.INTERNAL,
        )
        ret_ty = ir_fn.ret_ty
        if not isinstance(ret_ty, ScalarType):
            raise GlueError(f'@cpy.pyprop {ir_name!r} has non-scalar return type {ret_ty!r}')

        res = None if ret_ty.kind is ScalarKind.VOID else fb.fresh_reg(ret_ty, prefix='pval_')
        fb.emit(Call(res, SymAddr(ir_name, extern=False), (CallArg(Reg('p_obj', IR_PTR), IR_PTR),), ret_ty))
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

    def build_mod_exec(
            self,
            *,
            exec_sym: str,
            type_specs: ta.Sequence[tuple[str, str, str]],
            strings: GlueStringPool,
            externs: set[str],
            use_from_module_and_spec: bool = True,
            exec_hook_sym: str | None = None,
    ) -> IrFunction:
        """Emit PEP 489 `int mod_exec(PyObject *mod)` registering each `@cpy.pyclass` and optional user exec hook."""

        fb = FunctionIrBuilder(
            name=exec_sym,
            ret_ty=IR_I32,
            params=(IrParam('p_mod', IR_PTR),),
            linkage=Linkage.INTERNAL,
        )
        mod_reg = Reg('p_mod', IR_PTR)
        fail_lbl = fb.fresh_label('exec_fail_')

        if type_specs:
            externs.update(('PyModule_AddObjectRef', 'Py_DecRef'))
            if use_from_module_and_spec:
                externs.add('PyType_FromModuleAndSpec')
            else:
                externs.add('PyType_FromSpec')

        for py_name, spec_sym, type_var_sym in type_specs:
            tp = fb.fresh_reg(IR_PTR, prefix=f'tp_{py_name}_')
            if use_from_module_and_spec:
                fb.emit(Call(
                    tp,
                    SymAddr('PyType_FromModuleAndSpec', extern=True),
                    (
                        CallArg(mod_reg, IR_PTR),
                        CallArg(SymAddr(spec_sym, extern=False), IR_PTR),
                        CallArg(IntConst(0, IR_PTR), IR_PTR),
                    ),
                    IR_PTR,
                ))
            else:
                fb.emit(Call(
                    tp,
                    SymAddr('PyType_FromSpec', extern=True),
                    (CallArg(SymAddr(spec_sym, extern=False), IR_PTR),),
                    IR_PTR,
                ))

            ok_tp = fb.fresh_label(f'tp_ok_{py_name}_')
            is_nonnull = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(is_nonnull, CmpPred.NE, tp, IntConst(0, IR_PTR)))
            fb.terminate(Branch(is_nonnull, ok_tp, fail_lbl))

            fb.switch_to(ok_tp)
            fb.emit(Store(SymAddr(type_var_sym, extern=False), tp, IR_PTR))
            rc = fb.fresh_reg(IR_I32, prefix=f'add_{py_name}_')
            fb.emit(Call(
                rc,
                SymAddr('PyModule_AddObjectRef', extern=True),
                (
                    CallArg(mod_reg, IR_PTR),
                    CallArg(SymAddr(strings.intern(py_name), extern=False), IR_PTR),
                    CallArg(tp, IR_PTR),
                ),
                IR_I32,
            ))
            fb.emit(Call(None, SymAddr('Py_DecRef', extern=True), (CallArg(tp, IR_PTR),), IR_VOID))
            ok_add = fb.fresh_label(f'add_ok_{py_name}_')
            is_ok = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(is_ok, CmpPred.GE, rc, IntConst(0, IR_I32)))
            fb.terminate(Branch(is_ok, ok_add, fail_lbl))
            fb.switch_to(ok_add)

        if exec_hook_sym is not None:
            hrc = fb.fresh_reg(IR_I32, prefix='exec_hook_')
            fb.emit(Call(hrc, SymAddr(exec_hook_sym, extern=False), (CallArg(mod_reg, IR_PTR),), IR_I32))
            hook_ok = fb.fresh_label('exec_hook_ok_')
            is_hok = fb.fresh_reg(IR_I32)
            fb.emit(CmpOp(is_hok, CmpPred.GE, hrc, IntConst(0, IR_I32)))
            fb.terminate(Branch(is_hok, hook_ok, fail_lbl))
            fb.switch_to(hook_ok)

        fb.terminate(Return(IntConst(0, IR_I32)))
        fb.switch_to(fail_lbl)
        fb.terminate(Return(IntConst(-1, IR_I32)))
        return fb.finish()
