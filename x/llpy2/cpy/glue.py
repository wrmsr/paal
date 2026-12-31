"""
CPython 3.15 / 3.15t C-extension glue emitted **directly** into `paal.tools.c.ir` (zero C source codegen!), strictly
layered on top of core `x.llpy2`.

Supports:
- `@cpy.pyfunc` -> `METH_FASTCALL` arity/type-checked boxing/unboxing wrappers + module `PyMethodDef[]`
- `@cpy.pyclass` -> `PyType_Spec` + `PyType_Slot[]` (`Py_tp_new`, `Py_tp_dealloc`, `Py_tp_methods`, `Py_tp_getset`,
  `Py_tp_doc`), `PyGetSetDef[]` properties, `METH_FASTCALL` methods, registered via PEP 489 `Py_mod_exec`!
- Free-threaded CPython 3.15t: `PyModuleDef_Slot[]` sets `Py_mod_gil = Py_MOD_GIL_NOT_USED` and exact
  `_Py_STATICALLY_ALLOCATED_FLAG` + `_Py_IMMORTAL_REFCNT_LOCAL` header fields from `<Python.h>` (live or snapshot!).
"""
import sysconfig
import typing as ta

from paal.tools.c.configs import CrtMode
from paal.tools.c.configs import LinkConfig
from paal.tools.c.configs import OptimizeConfig
from paal.tools.c.configs import OutputKind
from paal.tools.c.configs import PlatformBundle
from paal.tools.c.frontend.builder import FunctionIrBuilder
from paal.tools.c.ir import IR_F32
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
from paal.tools.c.ir import DataBytes
from paal.tools.c.ir import DataInt
from paal.tools.c.ir import DataItem
from paal.tools.c.ir import DataSymRef
from paal.tools.c.ir import DataZero
from paal.tools.c.ir import IntConst
from paal.tools.c.ir import IrFunction
from paal.tools.c.ir import IrGlobal
from paal.tools.c.ir import IrModule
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
from paal.tools.c.link import LinkInput
from paal.tools.c.link import LinkOutput
from paal.tools.c.probe import HostToolchainProber
from paal.utils import check
from paal.utils import dataclasses as dc

from ..backends.cir import CirEmitter
from ..cimport import CHeaderImporter
from ..cimport import CHeaderModule
from ..decls import ExternFn
from ..decls import GlobalVar
from ..decls import get_fn_meta
from ..driver import Llpy2Compiler
from ..driver import Llpy2CompileResult
from ..errors import GlueError
from ..types import bool_
from .types import PyClassMeta
from .types import PyFuncMeta
from .types import PyRef
from .types import get_pyclass_meta
from .types import get_pyfunc_meta


##


CPYTHON_GLUE_MACROS: tuple[str, ...] = (
    'METH_FASTCALL',
    'Py_mod_gil',
    'Py_MOD_GIL_NOT_USED',
    'Py_mod_exec',
    'Py_GIL_DISABLED',
    '_Py_STATICALLY_ALLOCATED_FLAG',
    '_Py_IMMORTAL_REFCNT_LOCAL',
    '_Py_STATIC_IMMORTAL_INITIAL_REFCNT',
    'Py_tp_new',
    'Py_tp_dealloc',
    'Py_tp_methods',
    'Py_tp_getset',
    'Py_tp_doc',
    'Py_TPFLAGS_DEFAULT',
)

CPYTHON_GLUE_STRUCTS: tuple[str, ...] = (
    'PyObject',
    'PyTypeObject',
    'PyType_Spec',
    'PyType_Slot',
    'PyGetSetDef',
    'PyMethodDef',
    'PyModuleDef',
    'PyModuleDef_Slot',
)

CPYTHON_GLUE_FUNCTIONS: tuple[str, ...] = (
    'PyModuleDef_Init',
    'PyType_FromSpec',
    'PyType_GenericAlloc',
    'PyTuple_Size',
    'PyTuple_GetItem',
    'PyModule_AddObjectRef',
    'Py_IncRef',
    'Py_DecRef',
    'PyErr_SetString',
    'PyErr_Occurred',
    'PyLong_AsLongLong',
    'PyLong_AsUnsignedLongLong',
    'PyFloat_AsDouble',
    'PyLong_FromLongLong',
    'PyLong_FromUnsignedLongLong',
    'PyFloat_FromDouble',
    'PyBool_FromLong',
)


def probe_cpython_header(
        *,
        bundle: PlatformBundle | None = None,
        python_include_dir: str | None = None,
        importer: CHeaderImporter | None = None,
        extra_macros: ta.Sequence[str] = (),
) -> CHeaderModule:
    """Introspect the host (or bundled target) `<Python.h>` via `x.llpy2.cimport`."""

    eff_bundle = bundle if bundle is not None else HostToolchainProber().probe()
    inc_py = python_include_dir or sysconfig.get_path('include')
    pp_cfg = dc.replace(
        eff_bundle.preprocess,
        include_dirs=(inc_py, *eff_bundle.preprocess.include_dirs),
    )
    eff_imp = importer if importer is not None else CHeaderImporter()
    return eff_imp.load_header(
        '#define PY_SSIZE_T_CLEAN\n#include <Python.h>\n',
        target=eff_bundle.target,
        preprocess=pp_cfg,
        vfs=eff_bundle.build_vfs(),
        filename='<Python.h>',
        const_macros=(*CPYTHON_GLUE_MACROS, *extra_macros),
    )


@dc.dataclass(frozen=True, slots=True)
class _PyCallableSpec:
    ir_name: str
    py_name: str
    doc: str
    ir_func: IrFunction
    ret_is_bool: bool = False
    pass_self: bool = False


class _StructImage:
    """Sparse static-struct byte/reloc builder producing flat `paal.tools.c.ir.DataItem` sequences."""

    def __init__(self, size: int) -> None:
        self._size = size
        self._writes: list[tuple[int, int, DataItem]] = []

    def put_int(self, offset: int, size: int, value: int) -> None:
        self._writes.append((offset, size, DataInt(size, value)))

    def put_sym(self, offset: int, symbol: str, addend: int = 0) -> None:
        self._writes.append((offset, 8, DataSymRef(symbol, addend)))

    def build(self) -> tuple[DataItem, ...]:
        self._writes.sort(key=lambda w: w[0])
        items: list[DataItem] = []
        cursor = 0
        for off, sz, item in self._writes:
            if off < cursor:
                raise GlueError(f'overlapping static struct write at offset {off} < {cursor}')
            if off > cursor:
                items.append(DataZero(off - cursor))
            items.append(item)
            cursor = off + sz
        if cursor < self._size:
            items.append(DataZero(self._size - cursor))
        return tuple(items)


def _ret_ann_is_bool(fn_obj: ta.Callable[..., ta.Any]) -> bool:
    ret_ann = getattr(fn_obj, '__annotations__', {}).get('return')
    return ret_ann in (bool_, bool, 'bool_', 'bool')


class PyExtensionGlueBuilder:
    """
    Appends CPython `METH_FASTCALL` wrappers, `@pyclass` `PyType_Spec` + `PyGetSetDef` + `tp_new`/`tp_dealloc`,
    `PyMethodDef`, `PyModuleDef_Slot` (`Py_mod_exec` + `Py_mod_gil`), `PyModuleDef`, and `PyInit_<name>` to an
    `IrModule` — strictly as a post-lowering layer on top of core `x.llpy2`!
    """

    def attach_module_glue(  # noqa: C901, PLR0912, PLR0915
            self,
            ir_module: IrModule,
            *,
            py_module_name: str,
            py_funcs: ta.Sequence[PyFuncMeta],
            py_header: CHeaderModule,
            py_classes: ta.Sequence[tuple[PyClassMeta, int]] = (),
            module_doc: str = '',
    ) -> IrModule:
        fn_by_name = {f.name: f for f in ir_module.functions}
        extra_globals: list[IrGlobal] = []
        extra_funcs: list[IrFunction] = []
        extra_externs: set[str] = set()
        str_pool: dict[bytes, str] = {}

        def intern_str(text: str) -> str:
            raw = text.encode('utf-8') + b'\x00'
            existing = str_pool.get(raw)
            if existing is not None:
                return existing
            sym = f'.Lpyglue_str_{len(str_pool)}'
            str_pool[raw] = sym
            extra_globals.append(IrGlobal(
                name=sym,
                align=1,
                linkage=Linkage.INTERNAL,
                readonly=True,
                items=(DataBytes(raw),),
            ))
            return sym

        # 1. Generate `METH_FASTCALL` wrappers + `PyMethodDef[]` for module-level `@cpy.pyfunc`s.
        mod_specs: list[_PyCallableSpec] = []
        for pm in py_funcs:
            fmeta = get_fn_meta(pm.fn)
            ir_name = (fmeta.symbol_name or pm.fn.__name__) if fmeta is not None else pm.fn.__name__
            ir_fn = fn_by_name.get(ir_name)
            if ir_fn is None:
                raise GlueError(f'@cpy.pyfunc {ir_name!r} not found in lowered IrModule')
            mod_specs.append(_PyCallableSpec(
                ir_name=ir_name,
                py_name=pm.py_name,
                doc=pm.doc,
                ir_func=ir_fn,
                ret_is_bool=_ret_ann_is_bool(pm.fn),
                pass_self=False,
            ))

        methods_sym = self._emit_method_table(
            table_sym=f'__llpy2_methods_{py_module_name}',
            wrapper_prefix='__llpy2_pywrap_',
            specs=mod_specs,
            py_header=py_header,
            intern_str=intern_str,
            extra_globals=extra_globals,
            extra_funcs=extra_funcs,
            extra_externs=extra_externs,
        )

        # 2. Generate `PyType_Spec` + `tp_new`/`tp_dealloc`/methods/getsets for each `@cpy.pyclass`.
        existing_global_names = {g.name for g in ir_module.globals_}
        type_specs_to_reg: list[tuple[str, str, str]] = []  # (py_name, spec_sym, type_var_sym)
        for cls_meta, basicsize in py_classes:
            spec_sym = self._emit_pyclass(
                py_module_name=py_module_name,
                cls_meta=cls_meta,
                basicsize=basicsize,
                fn_by_name=fn_by_name,
                py_header=py_header,
                intern_str=intern_str,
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

        # 3. Emit `Py_mod_exec` (if any `@cpy.pyclass`es need registration) + `PyModuleDef_Slot[]`.
        exec_sym: str | None = None
        if type_specs_to_reg:
            exec_sym = f'__llpy2_mod_exec_{py_module_name}'
            extra_funcs.append(self._build_mod_exec(
                exec_sym=exec_sym,
                type_specs=type_specs_to_reg,
                intern_str=intern_str,
                externs=extra_externs,
            ))

        slot_sz = py_header.sizeof('PyModuleDef_Slot')
        slot_al = py_header.alignof('PyModuleDef_Slot')
        off_slot = py_header.offsetof('PyModuleDef_Slot', 'slot')
        off_val = py_header.offsetof('PyModuleDef_Slot', 'value')
        is_ft = 'Py_GIL_DISABLED' in py_header.constants and py_header.constants['Py_GIL_DISABLED'] != 0

        slot_entries: list[tuple[int, str | int]] = []
        if exec_sym is not None:
            slot_entries.append((py_header.const('Py_mod_exec'), exec_sym))
        if is_ft and 'Py_mod_gil' in py_header.constants and 'Py_MOD_GIL_NOT_USED' in py_header.constants:
            slot_entries.append((py_header.const('Py_mod_gil'), py_header.const('Py_MOD_GIL_NOT_USED')))

        slots_sym: str | None = None
        if slot_entries:
            slots_img = _StructImage((len(slot_entries) + 1) * slot_sz)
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

        # 4. Emit `PyModuleDef` with exact `PyModuleDef_HEAD_INIT` flags for CPython 3.15 / 3.15t.
        moddef_sz = py_header.sizeof('PyModuleDef')
        moddef_al = py_header.alignof('PyModuleDef')
        moddef_img = _StructImage(moddef_sz)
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

        moddef_img.put_sym(py_header.offsetof('PyModuleDef', 'm_name'), intern_str(py_module_name))
        if module_doc:
            moddef_img.put_sym(py_header.offsetof('PyModuleDef', 'm_doc'), intern_str(module_doc))
        moddef_img.put_int(py_header.offsetof('PyModuleDef', 'm_size'), 8, 0)
        moddef_img.put_sym(py_header.offsetof('PyModuleDef', 'm_methods'), methods_sym)
        if slots_sym is not None:
            moddef_img.put_sym(py_header.offsetof('PyModuleDef', 'm_slots'), slots_sym)

        moddef_sym = f'__llpy2_moddef_{py_module_name}'
        extra_globals.append(IrGlobal(
            name=moddef_sym,
            align=moddef_al,
            linkage=Linkage.INTERNAL,
            readonly=False,
            items=moddef_img.build(),
        ))

        # 5. Emit exported `PyInit_<py_module_name>(void) -> PyObject *` calling `PyModuleDef_Init(&moddef)`.
        extra_externs.add('PyModuleDef_Init')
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
        extra_funcs.append(init_fb.finish())

        return dc.replace(
            ir_module,
            globals_=(*ir_module.globals_, *extra_globals),
            functions=(*ir_module.functions, *extra_funcs),
            extern_symbols=frozenset(ir_module.extern_symbols | extra_externs),
        )

    ##
    # `@cpy.pyclass` code generation (`tp_new`, `tp_dealloc`, `PyGetSetDef[]`, `PyMethodDef[]`, `PyType_Spec`).

    def _emit_pyclass(
            self,
            *,
            py_module_name: str,
            cls_meta: PyClassMeta,
            basicsize: int,
            fn_by_name: ta.Mapping[str, IrFunction],
            py_header: CHeaderModule,
            intern_str: ta.Callable[[str], str],
            extra_globals: list[IrGlobal],
            extra_funcs: list[IrFunction],
            extra_externs: set[str],
    ) -> str:
        cname = cls_meta.cls.__name__
        slots: list[tuple[int, str]] = []

        # 1. `tp_new`
        init_ir = fn_by_name.get(f'{cname}____init__') if cls_meta.init_fn is not None else None
        tp_new_sym = f'__llpy2_tp_new_{cname}'
        extra_funcs.append(self._build_tp_new(
            wrapper_name=tp_new_sym,
            cls_py_name=cls_meta.py_name,
            init_ir=init_ir,
            intern_str=intern_str,
            externs=extra_externs,
        ))
        slots.append((py_header.const('Py_tp_new'), tp_new_sym))

        # 2. `tp_dealloc`
        del_ir = fn_by_name.get(f'{cname}____del__') if cls_meta.del_fn is not None else None
        tp_dealloc_sym = f'__llpy2_tp_dealloc_{cname}'
        extra_funcs.append(self._build_tp_dealloc(
            wrapper_name=tp_dealloc_sym,
            del_ir=del_ir,
            py_header=py_header,
            externs=extra_externs,
        ))
        slots.append((py_header.const('Py_tp_dealloc'), tp_dealloc_sym))

        # 3. `tp_methods` (`@cpy.pymethod`)
        if cls_meta.methods:
            m_specs: list[_PyCallableSpec] = []
            for mm in cls_meta.methods:
                ir_name = f'{cname}__{mm.fn.__name__}'
                ir_fn = fn_by_name.get(ir_name)
                if ir_fn is None:
                    raise GlueError(f'@cpy.pymethod {ir_name!r} not found in lowered IrModule')
                m_specs.append(_PyCallableSpec(
                    ir_name=ir_name,
                    py_name=mm.py_name,
                    doc=mm.doc,
                    ir_func=ir_fn,
                    ret_is_bool=_ret_ann_is_bool(mm.fn),
                    pass_self=True,
                ))
            cls_meth_sym = self._emit_method_table(
                table_sym=f'__llpy2_cls_methods_{cname}',
                wrapper_prefix=f'__llpy2_mwrap_{cname}_',
                specs=m_specs,
                py_header=py_header,
                intern_str=intern_str,
                extra_globals=extra_globals,
                extra_funcs=extra_funcs,
                extra_externs=extra_externs,
            )
            slots.append((py_header.const('Py_tp_methods'), cls_meth_sym))

        # 4. `tp_getset` (`@cpy.pyprop`)
        if cls_meta.props:
            gs_sz = py_header.sizeof('PyGetSetDef')
            gs_al = py_header.alignof('PyGetSetDef')
            off_name = py_header.offsetof('PyGetSetDef', 'name')
            off_get = py_header.offsetof('PyGetSetDef', 'get')
            off_doc = py_header.offsetof('PyGetSetDef', 'doc')

            gs_img = _StructImage((len(cls_meta.props) + 1) * gs_sz)
            for idx, pp in enumerate(cls_meta.props):
                ir_name = f'{cname}__{pp.fn.__name__}'
                ir_fn = fn_by_name.get(ir_name)
                if ir_fn is None:
                    raise GlueError(f'@cpy.pyprop {ir_name!r} not found in lowered IrModule')
                gsym = f'__llpy2_get_{cname}_{pp.py_name}'
                extra_funcs.append(self._build_prop_getter(
                    wrapper_name=gsym,
                    ir_name=ir_name,
                    ir_fn=ir_fn,
                    ret_is_bool=_ret_ann_is_bool(pp.fn),
                    externs=extra_externs,
                ))
                base = idx * gs_sz
                gs_img.put_sym(base + off_name, intern_str(pp.py_name))
                gs_img.put_sym(base + off_get, gsym)
                if pp.doc:
                    gs_img.put_sym(base + off_doc, intern_str(pp.doc))

            gs_sym = f'__llpy2_cls_getset_{cname}'
            extra_globals.append(IrGlobal(
                name=gs_sym,
                align=gs_al,
                linkage=Linkage.INTERNAL,
                readonly=False,
                items=gs_img.build(),
            ))
            slots.append((py_header.const('Py_tp_getset'), gs_sym))

        # 5. `tp_doc`
        if cls_meta.doc:
            slots.append((py_header.const('Py_tp_doc'), intern_str(cls_meta.doc)))

        # 6. `PyType_Slot[]`
        ts_sz = py_header.sizeof('PyType_Slot')
        ts_al = py_header.alignof('PyType_Slot')
        off_ts_slot = py_header.offsetof('PyType_Slot', 'slot')
        off_ts_pfunc = py_header.offsetof('PyType_Slot', 'pfunc')
        ts_img = _StructImage((len(slots) + 1) * ts_sz)
        for idx, (sid, ssym) in enumerate(slots):
            base = idx * ts_sz
            ts_img.put_int(base + off_ts_slot, 4, sid)
            ts_img.put_sym(base + off_ts_pfunc, ssym)
        ts_sym = f'__llpy2_cls_slots_{cname}'
        extra_globals.append(IrGlobal(
            name=ts_sym,
            align=ts_al,
            linkage=Linkage.INTERNAL,
            readonly=False,
            items=ts_img.build(),
        ))

        # 7. `PyType_Spec`
        sp_sz = py_header.sizeof('PyType_Spec')
        sp_al = py_header.alignof('PyType_Spec')
        sp_img = _StructImage(sp_sz)
        sp_img.put_sym(py_header.offsetof('PyType_Spec', 'name'), intern_str(f'{py_module_name}.{cls_meta.py_name}'))
        sp_img.put_int(py_header.offsetof('PyType_Spec', 'basicsize'), 4, basicsize)
        sp_img.put_int(py_header.offsetof('PyType_Spec', 'itemsize'), 4, 0)
        sp_img.put_int(py_header.offsetof('PyType_Spec', 'flags'), 4, py_header.const('Py_TPFLAGS_DEFAULT'))
        sp_img.put_sym(py_header.offsetof('PyType_Spec', 'slots'), ts_sym)
        spec_sym = f'__llpy2_cls_spec_{cname}'
        extra_globals.append(IrGlobal(
            name=spec_sym,
            align=sp_al,
            linkage=Linkage.INTERNAL,
            readonly=False,
            items=sp_img.build(),
        ))
        return spec_sym

    def _build_tp_new(
            self,
            *,
            wrapper_name: str,
            cls_py_name: str,
            init_ir: IrFunction | None,
            intern_str: ta.Callable[[str], str],
            externs: set[str],
    ) -> IrFunction:
        """Emit `PyObject *tp_new(PyTypeObject *tp, PyObject *args, PyObject *kwds)` directly in `paal.tools.c.ir`."""

        externs.update(('PyTuple_Size', 'PyTuple_GetItem', 'PyType_GenericAlloc', 'PyErr_Occurred', 'Py_DecRef'))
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
        init_params = init_ir.params[1:] if init_ir is not None else ()
        expected = len(init_params)

        # Arity check on `args` tuple.
        nargs = fb.fresh_reg(IR_I64, prefix='nargs_')
        fb.emit(Call(nargs, SymAddr('PyTuple_Size', extern=True), (CallArg(args_reg, IR_PTR),), IR_I64))
        ok_arity = fb.fresh_label('new_arity_ok_')
        bad_arity = fb.fresh_label('new_arity_bad_')
        cmp_n = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(cmp_n, CmpPred.EQ, nargs, IntConst(expected, IR_I64)))
        fb.terminate(Branch(cmp_n, ok_arity, bad_arity))

        fb.switch_to(bad_arity)
        externs.update(('PyExc_TypeError', 'PyErr_SetString'))
        exc_ty = fb.fresh_reg(IR_PTR)
        fb.emit(Load(exc_ty, SymAddr('PyExc_TypeError', extern=True), IR_PTR))
        msg_sym = intern_str(f'{cls_py_name}() takes exactly {expected} argument(s)')
        fb.emit(Call(
            None,
            SymAddr('PyErr_SetString', extern=True),
            (CallArg(exc_ty, IR_PTR), CallArg(SymAddr(msg_sym, extern=False), IR_PTR)),
            IR_VOID,
        ))
        fb.terminate(Return(IntConst(0, IR_PTR)))

        fb.switch_to(ok_arity)
        unboxed_args: list[CallArg] = []
        for idx, param in enumerate(init_params):
            if not isinstance(param.ty, ScalarType):
                raise GlueError(f'@cpy.pyclass {cls_py_name}.__init__ param {param.name!r} must be scalar')
            item = fb.fresh_reg(IR_PTR, prefix=f'arg{idx}_')
            fb.emit(Call(
                item,
                SymAddr('PyTuple_GetItem', extern=True),
                (CallArg(args_reg, IR_PTR), CallArg(IntConst(idx, IR_I64), IR_I64)),
                IR_PTR,
            ))
            unb = self._emit_unbox(fb, item, param.ty, externs)
            unboxed_args.append(CallArg(unb, param.ty))

        # Allocate CPython object instance via `PyType_GenericAlloc(tp, 0)`.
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
            # If `__init__` raised an exception, decref `obj` and return NULL!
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

    def _build_tp_dealloc(
            self,
            *,
            wrapper_name: str,
            del_ir: IrFunction | None,
            py_header: CHeaderModule,
            externs: set[str],
    ) -> IrFunction:
        """Emit `void tp_dealloc(PyObject *obj)`: runs `__del__`, calls `tp->tp_free(obj)`, and `Py_DecRef(tp)`."""

        externs.add('Py_DecRef')
        fb = FunctionIrBuilder(
            name=wrapper_name,
            ret_ty=IR_VOID,
            params=(IrParam('p_obj', IR_PTR),),
            linkage=Linkage.INTERNAL,
        )
        obj_reg = Reg('p_obj', IR_PTR)
        if del_ir is not None:
            fb.emit(Call(None, SymAddr(del_ir.name, extern=False), (CallArg(obj_reg, IR_PTR),), IR_VOID))

        # Load `tp = obj->ob_type`
        off_ob_type = py_header.offsetof('PyObject', 'ob_type')
        tp_addr: IrValue = obj_reg
        if off_ob_type != 0:
            tp_addr_r = fb.fresh_reg(IR_PTR)
            fb.emit(PtrAdd(tp_addr_r, obj_reg, IntConst(off_ob_type, IR_I64)))
            tp_addr = tp_addr_r
        tp_reg = fb.fresh_reg(IR_PTR, prefix='tp_')
        fb.emit(Load(tp_reg, tp_addr, IR_PTR))

        # Load `free_fn = tp->tp_free` and invoke `free_fn(obj)`
        off_tp_free = py_header.offsetof('PyTypeObject', 'tp_free')
        free_addr_r = fb.fresh_reg(IR_PTR)
        fb.emit(PtrAdd(free_addr_r, tp_reg, IntConst(off_tp_free, IR_I64)))
        free_fn = fb.fresh_reg(IR_PTR, prefix='tp_free_')
        fb.emit(Load(free_fn, free_addr_r, IR_PTR))
        fb.emit(Call(None, free_fn, (CallArg(obj_reg, IR_PTR),), IR_VOID))

        # Heap types created via `PyType_FromSpec` own a reference to `tp` per instance.
        fb.emit(Call(None, SymAddr('Py_DecRef', extern=True), (CallArg(tp_reg, IR_PTR),), IR_VOID))
        fb.terminate(Return(None))
        return fb.finish()

    def _build_prop_getter(
            self,
            *,
            wrapper_name: str,
            ir_name: str,
            ir_fn: IrFunction,
            ret_is_bool: bool,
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
        boxed = self._emit_box(fb, res, ret_ty, externs, ret_is_bool=ret_is_bool)
        fb.terminate(Return(boxed))
        return fb.finish()

    def _build_mod_exec(
            self,
            *,
            exec_sym: str,
            type_specs: ta.Sequence[tuple[str, str, str]],
            intern_str: ta.Callable[[str], str],
            externs: set[str],
    ) -> IrFunction:
        """Emit PEP 489 `int mod_exec(PyObject *mod)` registering each `@cpy.pyclass` via `PyType_FromSpec`."""

        externs.update(('PyType_FromSpec', 'PyModule_AddObjectRef', 'Py_DecRef'))
        fb = FunctionIrBuilder(
            name=exec_sym,
            ret_ty=IR_I32,
            params=(IrParam('p_mod', IR_PTR),),
            linkage=Linkage.INTERNAL,
        )
        mod_reg = Reg('p_mod', IR_PTR)
        fail_lbl = fb.fresh_label('exec_fail_')

        for py_name, spec_sym, type_var_sym in type_specs:
            tp = fb.fresh_reg(IR_PTR, prefix=f'tp_{py_name}_')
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
                    CallArg(SymAddr(intern_str(py_name), extern=False), IR_PTR),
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

        fb.terminate(Return(IntConst(0, IR_I32)))
        fb.switch_to(fail_lbl)
        fb.terminate(Return(IntConst(-1, IR_I32)))
        return fb.finish()

    ##
    # `METH_FASTCALL` method table + boxing/unboxing helpers.

    def _emit_method_table(
            self,
            *,
            table_sym: str,
            wrapper_prefix: str,
            specs: ta.Sequence[_PyCallableSpec],
            py_header: CHeaderModule,
            intern_str: ta.Callable[[str], str],
            extra_globals: list[IrGlobal],
            extra_funcs: list[IrFunction],
            extra_externs: set[str],
    ) -> str:
        wrapper_names: dict[str, str] = {}
        for sp in specs:
            wname = f'{wrapper_prefix}{sp.py_name}'
            wrapper_names[sp.py_name] = wname
            extra_funcs.append(self._build_fastcall_wrapper(
                wname,
                sp,
                intern_str=intern_str,
                externs=extra_externs,
            ))

        mdef_sz = py_header.sizeof('PyMethodDef')
        mdef_al = py_header.alignof('PyMethodDef')
        off_ml_name = py_header.offsetof('PyMethodDef', 'ml_name')
        off_ml_meth = py_header.offsetof('PyMethodDef', 'ml_meth')
        off_ml_flags = py_header.offsetof('PyMethodDef', 'ml_flags')
        off_ml_doc = py_header.offsetof('PyMethodDef', 'ml_doc')
        meth_fastcall = py_header.const('METH_FASTCALL')

        methods_img = _StructImage((len(specs) + 1) * mdef_sz)
        for idx, sp in enumerate(specs):
            base = idx * mdef_sz
            methods_img.put_sym(base + off_ml_name, intern_str(sp.py_name))
            methods_img.put_sym(base + off_ml_meth, wrapper_names[sp.py_name])
            methods_img.put_int(base + off_ml_flags, 4, meth_fastcall)
            if sp.doc:
                methods_img.put_sym(base + off_ml_doc, intern_str(sp.doc))
        extra_globals.append(IrGlobal(
            name=table_sym,
            align=mdef_al,
            linkage=Linkage.INTERNAL,
            readonly=False,
            items=methods_img.build(),
        ))
        return table_sym

    def _build_fastcall_wrapper(
            self,
            wrapper_name: str,
            sp: _PyCallableSpec,
            *,
            intern_str: ta.Callable[[str], str],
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
        externs.update(('PyExc_TypeError', 'PyErr_SetString'))
        exc_ty = fb.fresh_reg(IR_PTR)
        fb.emit(Load(exc_ty, SymAddr('PyExc_TypeError', extern=True), IR_PTR))
        msg_sym = intern_str(f'{sp.py_name}() takes exactly {expected} argument(s)')
        fb.emit(Call(
            None,
            SymAddr('PyErr_SetString', extern=True),
            (CallArg(exc_ty, IR_PTR), CallArg(SymAddr(msg_sym, extern=False), IR_PTR)),
            IR_VOID,
        ))
        fb.terminate(Return(IntConst(0, IR_PTR)))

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
            unboxed = self._emit_unbox(fb, py_arg, param.ty, externs)
            native_args.append(CallArg(unboxed, param.ty))

        ret_ty = sp.ir_func.ret_ty
        if not isinstance(ret_ty, ScalarType):
            raise GlueError(f'{sp.py_name!r} has non-scalar return type {ret_ty!r}')
        native_res = None if ret_ty.kind is ScalarKind.VOID else fb.fresh_reg(ret_ty, prefix='nres_')
        fb.emit(Call(native_res, SymAddr(sp.ir_name, extern=False), tuple(native_args), ret_ty))
        if ret_ty.kind is not ScalarKind.PTR:
            # Propagate Python exceptions raised inside native `@cpy.pyfunc`/`@cpy.pymethod` (e.g. IndexError).
            self._emit_err_check_always(fb, externs)
        boxed = self._emit_box(fb, native_res, ret_ty, externs, ret_is_bool=sp.ret_is_bool)
        fb.terminate(Return(boxed))
        return fb.finish()

    def _emit_unbox(
            self,
            fb: FunctionIrBuilder,
            py_obj: Reg,
            dst_ty: ScalarType,
            externs: set[str],
    ) -> IrValue:
        k = dst_ty.kind
        if k is ScalarKind.PTR:
            return py_obj
        if k in (ScalarKind.I8, ScalarKind.I16, ScalarKind.I32, ScalarKind.I64):
            externs.update(('PyLong_AsLongLong', 'PyErr_Occurred'))
            raw = fb.fresh_reg(IR_I64, prefix='unb_i_')
            fb.emit(Call(raw, SymAddr('PyLong_AsLongLong', extern=True), (CallArg(py_obj, IR_PTR),), IR_I64))
            self._emit_err_check(fb, raw, IntConst(-1, IR_I64), externs)
            if k is ScalarKind.I64:
                return raw
            casted = fb.fresh_reg(dst_ty)
            fb.emit(Cast(casted, raw, dst_ty))
            return casted
        if k in (ScalarKind.U8, ScalarKind.U16, ScalarKind.U32, ScalarKind.U64):
            externs.update(('PyLong_AsUnsignedLongLong', 'PyErr_Occurred'))
            raw_u = fb.fresh_reg(IR_U64, prefix='unb_u_')
            fb.emit(Call(raw_u, SymAddr('PyLong_AsUnsignedLongLong', extern=True), (CallArg(py_obj, IR_PTR),), IR_U64))
            self._emit_err_check(fb, raw_u, IntConst(-1 & 0xFFFFFFFFFFFFFFFF, IR_U64), externs)
            if k is ScalarKind.U64:
                return raw_u
            casted_u = fb.fresh_reg(dst_ty)
            fb.emit(Cast(casted_u, raw_u, dst_ty))
            return casted_u
        if k in (ScalarKind.F32, ScalarKind.F64):
            externs.update(('PyFloat_AsDouble', 'PyErr_Occurred'))
            raw_f = fb.fresh_reg(IR_F64, prefix='unb_f_')
            fb.emit(Call(raw_f, SymAddr('PyFloat_AsDouble', extern=True), (CallArg(py_obj, IR_PTR),), IR_F64))
            self._emit_err_check_always(fb, externs)
            if k is ScalarKind.F64:
                return raw_f
            casted_f = fb.fresh_reg(IR_F32)
            fb.emit(Cast(casted_f, raw_f, IR_F32))
            return casted_f
        raise GlueError(f'unsupported CPython parameter type for unboxing: {dst_ty!r}')

    def _emit_err_check(
            self,
            fb: FunctionIrBuilder,
            val: Reg,
            err_val: IntConst,
            externs: set[str],
    ) -> None:
        check_lbl = fb.fresh_label('err_chk_')
        ok_lbl = fb.fresh_label('err_ok_')
        is_sent = fb.fresh_reg(IR_I32)
        fb.emit(CmpOp(is_sent, CmpPred.EQ, val, err_val))
        fb.terminate(Branch(is_sent, check_lbl, ok_lbl))
        fb.switch_to(check_lbl)
        self._emit_err_check_always(fb, externs, ok_lbl=ok_lbl)

    def _emit_err_check_always(
            self,
            fb: FunctionIrBuilder,
            externs: set[str],
            *,
            ok_lbl: str | None = None,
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
        fb.terminate(Return(IntConst(0, IR_PTR)))
        fb.switch_to(cont_lbl)

    def _emit_box(
            self,
            fb: FunctionIrBuilder,
            val: Reg | None,
            src_ty: ScalarType,
            externs: set[str],
            *,
            ret_is_bool: bool = False,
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
            return val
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


##
# DI-ready CPython extension compiler facade strictly composing core `Llpy2Compiler`.


class PyExtensionCompiler:
    """
    Compiles `@cpy.pyfunc` + `@cpy.pyclass` + core `@ll.fn`/`@ll.struct` into a live `dlopen()`-able CPython `.so`
    extension module, strictly layered ON TOP of core `Llpy2Compiler`!
    """

    def __init__(
            self,
            *,
            compiler: Llpy2Compiler | None = None,
            glue_builder: PyExtensionGlueBuilder | None = None,
            header_importer: CHeaderImporter | None = None,
    ) -> None:
        super().__init__()

        self._compiler = compiler if compiler is not None else Llpy2Compiler()
        self._glue = glue_builder if glue_builder is not None else PyExtensionGlueBuilder()
        self._importer = header_importer if header_importer is not None else CHeaderImporter()

    def build_extension(
            self,
            *,
            py_module_name: str,
            bundle: PlatformBundle | None = None,
            py_header: CHeaderModule | None = None,
            structs: ta.Sequence[type] = (),
            py_classes: ta.Sequence[type] = (),
            globals_: ta.Sequence[GlobalVar] = (),
            externs: ta.Sequence[ExternFn] = (),
            functions: ta.Sequence[ta.Callable[..., ta.Any]] = (),
            module_doc: str = '',
            optimize: OptimizeConfig | None = None,
            python_include_dir: str | None = None,
    ) -> tuple[Llpy2CompileResult, LinkOutput]:
        eff_bundle = bundle if bundle is not None else HostToolchainProber().probe()
        vfs = eff_bundle.build_vfs()

        # Accept either a pre-baked build-time ABI snapshot (`py_header=...`) OR probe `<Python.h>` live!
        eff_hdr = (
            py_header
            if py_header is not None
            else probe_cpython_header(
                bundle=eff_bundle,
                python_include_dir=python_include_dir,
                importer=self._importer,
            )
        )

        # Always include `PyRef` if referenced by user code alongside plain `@ll.struct`s and `@cpy.pyclass`es.
        all_structs: list[type] = list(structs)
        if PyRef not in all_structs:
            all_structs.append(PyRef)
        cls_metas: list[PyClassMeta] = []
        for cls in py_classes:
            cm = get_pyclass_meta(cls)
            if cm is None:
                raise GlueError(f'{cls!r} is not decorated with @cpy.pyclass')
            cls_metas.append(cm)
            if cls not in all_structs:
                all_structs.append(cls)

        # Lower through core `sema` + `OwnershipChecker` + `CirEmitter` (core knows NOTHING about CPython!).
        smod, type_sys = self._compiler.build_sema(
            module_name=py_module_name,
            target=eff_bundle.target,
            structs=all_structs,
            globals_=globals_,
            externs=externs,
            functions=functions,
            cheaders=(eff_hdr,),
        )
        raw_ir = CirEmitter(type_sys).emit_module(smod)

        # Query exact target ABI `basicsize` for each `@cpy.pyclass` directly from core `SemaTypeSystem`!
        cls_with_sizes: list[tuple[PyClassMeta, int]] = []
        for cm in cls_metas:
            st = check.not_none(type_sys.lookup_struct(cm.cls.__name__))
            basicsize = type_sys.size_of(st)
            cls_with_sizes.append((cm, basicsize))

        py_metas: list[PyFuncMeta] = []
        for fn_obj in functions:
            if (pm := get_pyfunc_meta(fn_obj)) is not None:
                py_metas.append(pm)

        glued_ir = self._glue.attach_module_glue(
            raw_ir,
            py_module_name=py_module_name,
            py_funcs=py_metas,
            py_classes=cls_with_sizes,
            py_header=eff_hdr,
            module_doc=module_doc,
        )
        opt_ir = self._compiler.optimize_ir(glued_ir, optimize=optimize)
        # Emit PIC + Initial-Exec TLS (`GOTTPOFF` + `DF_STATIC_TLS`) so `thread_local` works in `dlopen()`-ed `.so`s!
        comp = self._compiler.compile_object(opt_ir, optimize=optimize, pic=True)

        ext_suffix = sysconfig.get_config_var('EXT_SUFFIX') or '.so'
        so_name = f'{py_module_name}{ext_suffix}'
        link_cfg = LinkConfig(
            target=eff_bundle.target,
            output_kind=OutputKind.SHARED_LIB,
            library_dirs=eff_bundle.effective_link.library_dirs,
            libraries=('c',),
            crt_mode=CrtMode.NONE,
            soname=so_name,
            allow_undefined=True,
        )
        linked = self._compiler.link(
            [LinkInput(name=f'{py_module_name}.o', asm_module=comp.unit.asm_module)],
            config=link_cfg,
            vfs=vfs,
        )
        return comp, linked
