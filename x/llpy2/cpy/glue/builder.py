"""
CPython PEP 489 / PEP 3121 module-definition glue builder (`PyExtensionGlueBuilder`) composing `PyBoxingEmitter`,
`PyKwargsEmitter`, and `PyClassGlueEmitter`.
"""
import typing as ta

from paal.tools.c.frontend.builder import FunctionIrBuilder
from paal.tools.c.ir import IR_PTR
from paal.tools.c.ir import Call
from paal.tools.c.ir import CallArg
from paal.tools.c.ir import DataZero
from paal.tools.c.ir import IrFunction
from paal.tools.c.ir import IrGlobal
from paal.tools.c.ir import IrModule
from paal.tools.c.ir import Linkage
from paal.tools.c.ir import Return
from paal.tools.c.ir import SymAddr
from paal.utils import dataclasses as dc

from ...cimport import CHeaderModule
from ...decls import get_fn_meta
from ...errors import GlueError
from ..types import PyClassMeta
from ..types import PyFuncMeta
from .abi import GlueStringPool
from .abi import PyCallableSpec
from .abi import PyModuleStateSpec
from .abi import StructImage
from .abi import param_anns_is_cstr
from .abi import ret_ann_is_bool
from .abi import ret_ann_is_cstr
from .boxing import PyBoxingEmitter
from .kwargs import PyKwargsEmitter
from .pyclass import PyClassGlueEmitter


##


class PyExtensionGlueBuilder:
    """
    Appends CPython `METH_FASTCALL` / `METH_KEYWORDS` wrappers, `@pyclass` `PyType_Spec` + slots + `PyGetSetDef`,
    `PyMethodDef`, `PyModuleDef_Slot` (`Py_mod_exec`, `Py_mod_multiple_interpreters`, `Py_mod_gil`), PEP-3121
    `PyModuleDef` (`m_size`, `m_traverse`, `m_clear`, `m_free`), and `PyInit_<name>` to an `IrModule`.
    """

    def __init__(
            self,
            *,
            boxing: PyBoxingEmitter | None = None,
            kwargs_emitter: PyKwargsEmitter | None = None,
            pyclass_emitter: PyClassGlueEmitter | None = None,
    ) -> None:
        super().__init__()

        self._boxing = boxing if boxing is not None else PyBoxingEmitter()
        self._kwargs = kwargs_emitter if kwargs_emitter is not None else PyKwargsEmitter(boxing=self._boxing)
        self._pyclass = (
            pyclass_emitter
            if pyclass_emitter is not None
            else PyClassGlueEmitter(boxing=self._boxing, kwargs_emitter=self._kwargs)
        )

    def attach_module_glue(
            self,
            ir_module: IrModule,
            *,
            py_module_name: str,
            py_funcs: ta.Sequence[PyFuncMeta],
            py_header: CHeaderModule,
            py_classes: ta.Sequence[tuple[PyClassMeta, int]] = (),
            module_doc: str = '',
            module_state: PyModuleStateSpec | None = None,
            multiple_interpreters: bool = True,
    ) -> IrModule:
        fn_by_name = {f.name: f for f in ir_module.functions}
        extra_globals: list[IrGlobal] = []
        extra_funcs: list[IrFunction] = []
        extra_externs: set[str] = set()
        strings = GlueStringPool(extra_globals)

        mod_specs = self._collect_module_specs(py_funcs, fn_by_name)
        methods_sym = self._boxing.emit_method_table(
            table_sym=f'__llpy2_methods_{py_module_name}',
            wrapper_prefix='__llpy2_pywrap_',
            specs=mod_specs,
            py_header=py_header,
            strings=strings,
            extra_globals=extra_globals,
            extra_funcs=extra_funcs,
            extra_externs=extra_externs,
            kwargs_emitter=self._kwargs,
        )

        existing_global_names = {g.name for g in ir_module.globals_}
        type_specs_to_reg: list[tuple[str, str, str]] = []
        for cls_meta, basicsize in py_classes:
            spec_sym = self._pyclass.emit_pyclass(
                py_module_name=py_module_name,
                cls_meta=cls_meta,
                basicsize=basicsize,
                fn_by_name=fn_by_name,
                py_header=py_header,
                strings=strings,
                extra_globals=extra_globals,
                extra_funcs=extra_funcs,
                extra_externs=extra_externs,
            )
            type_var_sym = f'__llpy2_cls_type_{cls_meta.cls.__name__}'
            if type_var_sym not in existing_global_names:
                extra_globals.append(IrGlobal(
                    name=type_var_sym,
                    align=8,
                    linkage=Linkage.INTERNAL,
                    readonly=False,
                    items=(DataZero(8),),
                ))
            type_specs_to_reg.append((cls_meta.py_name, spec_sym, type_var_sym))

        exec_hook_sym = module_state.exec_hook_sym if module_state is not None else None
        exec_sym: str | None = None
        if type_specs_to_reg or exec_hook_sym is not None:
            exec_sym = f'__llpy2_mod_exec_{py_module_name}'
            extra_funcs.append(self._pyclass.build_mod_exec(
                exec_sym=exec_sym,
                type_specs=type_specs_to_reg,
                strings=strings,
                externs=extra_externs,
                use_from_module_and_spec=('PyType_FromModuleAndSpec' in py_header.functions),
                exec_hook_sym=exec_hook_sym,
            ))

        is_ft = 'Py_GIL_DISABLED' in py_header.constants and py_header.constants['Py_GIL_DISABLED'] != 0
        slots_sym = self._emit_module_slots(
            py_module_name=py_module_name,
            exec_sym=exec_sym,
            is_ft=is_ft,
            multiple_interpreters=multiple_interpreters,
            py_header=py_header,
            extra_globals=extra_globals,
        )
        moddef_sym = self._emit_module_def(
            py_module_name=py_module_name,
            module_doc=module_doc,
            methods_sym=methods_sym,
            slots_sym=slots_sym,
            is_ft=is_ft,
            module_state=module_state,
            py_header=py_header,
            strings=strings,
            extra_globals=extra_globals,
        )

        extra_externs.add('PyModuleDef_Init')
        extra_funcs.append(self._build_pyinit(py_module_name=py_module_name, moddef_sym=moddef_sym))

        return dc.replace(
            ir_module,
            globals_=(*ir_module.globals_, *extra_globals),
            functions=(*ir_module.functions, *extra_funcs),
            extern_symbols=frozenset(ir_module.extern_symbols | extra_externs),
        )

    def _collect_module_specs(
            self,
            py_funcs: ta.Sequence[PyFuncMeta],
            fn_by_name: ta.Mapping[str, IrFunction],
    ) -> list[PyCallableSpec]:
        out: list[PyCallableSpec] = []
        for pm in py_funcs:
            fmeta = get_fn_meta(pm.fn)
            ir_name = (fmeta.symbol_name or pm.fn.__name__) if fmeta is not None else pm.fn.__name__
            ir_fn = fn_by_name.get(ir_name)
            if ir_fn is None:
                raise GlueError(f'@cpy.pyfunc {ir_name!r} not found in lowered IrModule')
            out.append(PyCallableSpec(
                ir_name=ir_name,
                py_name=pm.py_name,
                doc=pm.doc,
                ir_func=ir_fn,
                ret_is_bool=ret_ann_is_bool(pm.fn),
                ret_is_cstr=ret_ann_is_cstr(pm.fn),
                pass_self=pm.pass_module,
                use_keywords=pm.keywords,
                params=pm.params,
                param_is_cstr=param_anns_is_cstr(pm.fn, skip_first=pm.pass_module),
            ))
        return out

    def _emit_module_slots(
            self,
            *,
            py_module_name: str,
            exec_sym: str | None,
            is_ft: bool,
            multiple_interpreters: bool,
            py_header: CHeaderModule,
            extra_globals: list[IrGlobal],
    ) -> str | None:
        slot_sz = py_header.sizeof('PyModuleDef_Slot')
        slot_al = py_header.alignof('PyModuleDef_Slot')
        off_slot = py_header.offsetof('PyModuleDef_Slot', 'slot')
        off_val = py_header.offsetof('PyModuleDef_Slot', 'value')

        slot_entries: list[tuple[int, str | int]] = []
        if exec_sym is not None:
            slot_entries.append((py_header.const('Py_mod_exec'), exec_sym))
        if (
            multiple_interpreters and
            'Py_mod_multiple_interpreters' in py_header.constants and
            'Py_MOD_MULTIPLE_INTERPRETERS_SUPPORTED' in py_header.constants
        ):
            slot_entries.append((
                py_header.const('Py_mod_multiple_interpreters'),
                py_header.const('Py_MOD_MULTIPLE_INTERPRETERS_SUPPORTED'),
            ))
        if is_ft and 'Py_mod_gil' in py_header.constants and 'Py_MOD_GIL_NOT_USED' in py_header.constants:
            slot_entries.append((py_header.const('Py_mod_gil'), py_header.const('Py_MOD_GIL_NOT_USED')))

        if not slot_entries:
            return None

        slots_img = StructImage((len(slot_entries) + 1) * slot_sz)
        for idx, (s_id, s_val) in enumerate(slot_entries):
            base = idx * slot_sz
            slots_img.put_int(base + off_slot, 4, s_id)
            if isinstance(s_val, str):
                slots_img.put_sym(base + off_val, s_val)
            else:
                slots_img.put_int(base + off_val, 8, s_val)

        slots_sym = f'__llpy2_slots_{py_module_name}'
        extra_globals.append(IrGlobal(
            name=slots_sym,
            align=slot_al,
            linkage=Linkage.INTERNAL,
            readonly=False,
            items=slots_img.build(),
        ))
        return slots_sym

    def _emit_module_def(
            self,
            *,
            py_module_name: str,
            module_doc: str,
            methods_sym: str,
            slots_sym: str | None,
            is_ft: bool,
            module_state: PyModuleStateSpec | None,
            py_header: CHeaderModule,
            strings: GlueStringPool,
            extra_globals: list[IrGlobal],
    ) -> str:
        moddef_sz = py_header.sizeof('PyModuleDef')
        moddef_al = py_header.alignof('PyModuleDef')
        moddef_img = StructImage(moddef_sz)

        if is_ft:
            moddef_img.put_int(
                py_header.offsetof('PyObject', 'ob_flags'),
                2,
                py_header.const('_Py_STATICALLY_ALLOCATED_FLAG'),
            )
            moddef_img.put_int(
                py_header.offsetof('PyObject', 'ob_ref_local'),
                4,
                py_header.const('_Py_IMMORTAL_REFCNT_LOCAL'),
            )
        elif '_Py_STATIC_IMMORTAL_INITIAL_REFCNT' in py_header.constants:
            moddef_img.put_int(0, 8, py_header.const('_Py_STATIC_IMMORTAL_INITIAL_REFCNT'))

        moddef_img.put_sym(py_header.offsetof('PyModuleDef', 'm_name'), strings.intern(py_module_name))
        if module_doc:
            moddef_img.put_sym(py_header.offsetof('PyModuleDef', 'm_doc'), strings.intern(module_doc))

        m_size = module_state.state_size if module_state is not None else 0
        moddef_img.put_int(py_header.offsetof('PyModuleDef', 'm_size'), 8, m_size)
        moddef_img.put_sym(py_header.offsetof('PyModuleDef', 'm_methods'), methods_sym)
        if slots_sym is not None:
            moddef_img.put_sym(py_header.offsetof('PyModuleDef', 'm_slots'), slots_sym)

        if module_state is not None:
            if module_state.traverse_sym is not None:
                moddef_img.put_sym(py_header.offsetof('PyModuleDef', 'm_traverse'), module_state.traverse_sym)
            if module_state.clear_sym is not None:
                moddef_img.put_sym(py_header.offsetof('PyModuleDef', 'm_clear'), module_state.clear_sym)
            if module_state.free_sym is not None:
                moddef_img.put_sym(py_header.offsetof('PyModuleDef', 'm_free'), module_state.free_sym)

        moddef_sym = f'__llpy2_moddef_{py_module_name}'
        extra_globals.append(IrGlobal(
            name=moddef_sym,
            align=moddef_al,
            linkage=Linkage.INTERNAL,
            readonly=False,
            items=moddef_img.build(),
        ))
        return moddef_sym

    def _build_pyinit(self, *, py_module_name: str, moddef_sym: str) -> IrFunction:
        init_fb = FunctionIrBuilder(
            name=f'PyInit_{py_module_name}',
            ret_ty=IR_PTR,
            params=(),
            linkage=Linkage.EXTERNAL,
        )
        res = init_fb.fresh_reg(IR_PTR, prefix='mod_')
        init_fb.emit(Call(
            res,
            SymAddr('PyModuleDef_Init', extern=True),
            (CallArg(SymAddr(moddef_sym, extern=False), IR_PTR),),
            IR_PTR,
        ))
        init_fb.terminate(Return(res))
        return init_fb.finish()
