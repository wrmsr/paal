"""
Auto-generated CPython 3.15 / 3.15t C-extension glue emitted **directly** into `x.c.ir` (zero C source codegen!).

Uses `CHeaderModule` (introspected directly from the host's `<Python.h>` via `x.llpy2.cimport`) to lay out exact
target-accurate `PyMethodDef`, `PyModuleDef_Slot` (with `Py_mod_gil = Py_MOD_GIL_NOT_USED` on free-threaded builds),
`PyModuleDef` (with exact `PyModuleDef_HEAD_INIT` flags & immortal refcounts), `METH_FASTCALL` boxing/unboxing
wrappers, and exported `PyInit_<modname>` — all purely as `x.c.ir` globals and SSA functions!
"""
import typing as ta

from paal.utils import check
from paal.utils import dataclasses as dc

from ..c.frontend.builder import FunctionIrBuilder
from ..c.ir import IR_F32
from ..c.ir import IR_F64
from ..c.ir import IR_I32
from ..c.ir import IR_I64
from ..c.ir import IR_PTR
from ..c.ir import IR_U64
from ..c.ir import IR_VOID
from ..c.ir import Branch
from ..c.ir import Call
from ..c.ir import CallArg
from ..c.ir import Cast
from ..c.ir import CmpOp
from ..c.ir import CmpPred
from ..c.ir import DataBytes
from ..c.ir import DataInt
from ..c.ir import DataItem
from ..c.ir import DataSymRef
from ..c.ir import DataZero
from ..c.ir import IntConst
from ..c.ir import IrFunction
from ..c.ir import IrGlobal
from ..c.ir import IrModule
from ..c.ir import IrParam
from ..c.ir import IrValue
from ..c.ir import Linkage
from ..c.ir import Load
from ..c.ir import PtrAdd
from ..c.ir import Reg
from ..c.ir import Return
from ..c.ir import ScalarKind
from ..c.ir import ScalarType
from ..c.ir import SymAddr
from .cimport import CHeaderModule
from .decls import FnMeta
from .errors import GlueError
from .types import bool_


##
# Required CPython `#define` macros probed via `CHeaderImporter.load_header(..., const_macros=CPYTHON_GLUE_MACROS)`.


CPYTHON_GLUE_MACROS: tuple[str, ...] = (
    'METH_FASTCALL',
    'Py_mod_gil',
    'Py_MOD_GIL_NOT_USED',
    'Py_GIL_DISABLED',
    '_Py_STATICALLY_ALLOCATED_FLAG',
    '_Py_IMMORTAL_REFCNT_LOCAL',
    '_Py_STATIC_IMMORTAL_INITIAL_REFCNT',
)


@dc.dataclass(frozen=True, slots=True)
class PyFuncSpec:
    ir_name: str
    py_name: str
    doc: str
    ir_func: IrFunction
    ret_is_bool: bool = False


class _StructImage:
    """Sparse static-struct byte/reloc builder producing flat `x.c.ir.DataItem` sequences."""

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


class PyExtensionGlueBuilder:
    """Appends CPython `METH_FASTCALL` wrappers, `PyMethodDef`, `PyModuleDef`, and `PyInit_<name>` to an `IrModule`."""

    def attach_module_glue(
            self,
            ir_module: IrModule,
            *,
            py_module_name: str,
            py_funcs: ta.Sequence[FnMeta],
            py_header: CHeaderModule,
            module_doc: str = '',
    ) -> IrModule:
        fn_by_name = {f.name: f for f in ir_module.functions}
        specs: list[PyFuncSpec] = []
        for meta in py_funcs:
            ir_name = meta.symbol_name or meta.fn.__name__
            ir_fn = fn_by_name.get(ir_name)
            if ir_fn is None:
                raise GlueError(f'@ll.pyfunc {ir_name!r} not found in lowered IrModule')
            ret_ann = getattr(meta.fn, '__annotations__', {}).get('return')
            specs.append(PyFuncSpec(
                ir_name=ir_name,
                py_name=meta.py_name or meta.fn.__name__,
                doc=meta.py_doc,
                ir_func=ir_fn,
                ret_is_bool=(ret_ann in (bool_, bool, 'bool_', 'bool')),
            ))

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

        # 1. Generate `METH_FASTCALL` wrapper for each `@ll.pyfunc`.
        wrapper_names: dict[str, str] = {}
        for sp in specs:
            wname = f'__llpy2_pywrap_{sp.py_name}'
            wrapper_names[sp.py_name] = wname
            wfn = self._build_fastcall_wrapper(wname, sp, intern_str=intern_str, externs=extra_externs)
            extra_funcs.append(wfn)

        # 2. Emit `PyMethodDef[]` table (exact ABI layout from `<Python.h>`).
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
        methods_sym = f'__llpy2_methods_{py_module_name}'
        extra_globals.append(IrGlobal(
            name=methods_sym,
            align=mdef_al,
            linkage=Linkage.INTERNAL,
            readonly=False,
            items=methods_img.build(),
        ))

        # 3. Emit `PyModuleDef_Slot[]` (setting `Py_mod_gil = Py_MOD_GIL_NOT_USED` on free-threaded builds!).
        slot_sz = py_header.sizeof('PyModuleDef_Slot')
        slot_al = py_header.alignof('PyModuleDef_Slot')
        off_slot = py_header.offsetof('PyModuleDef_Slot', 'slot')
        off_val = py_header.offsetof('PyModuleDef_Slot', 'value')
        is_ft = 'Py_GIL_DISABLED' in py_header.constants and py_header.constants['Py_GIL_DISABLED'] != 0

        slots_sym: str | None = None
        if is_ft and 'Py_mod_gil' in py_header.constants and 'Py_MOD_GIL_NOT_USED' in py_header.constants:
            slots_img = _StructImage(2 * slot_sz)
            slots_img.put_int(off_slot, 4, py_header.const('Py_mod_gil'))
            slots_img.put_int(off_val, 8, py_header.const('Py_MOD_GIL_NOT_USED'))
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

        # 5. Emit exported `PyInit_<py_module_name>(void) -> PyObject *` calling `PyModuleDef_Init(&moddef)`!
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

    def _build_fastcall_wrapper(
            self,
            wrapper_name: str,
            sp: PyFuncSpec,
            *,
            intern_str: ta.Callable[[str], str],
            externs: set[str],
    ) -> IrFunction:
        """
        Emit `PyObject *wrapper(PyObject *self, PyObject *const *args, Py_ssize_t nargs)` directly in `x.c.ir`.
        """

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
        args_reg = Reg('p_args', IR_PTR)
        nargs_reg = Reg('p_nargs', IR_I64)
        expected = len(sp.ir_func.params)

        # Arity check: if nargs != expected -> PyErr_SetString(PyExc_TypeError, "..."); return NULL.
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
        for idx, param in enumerate(sp.ir_func.params):
            if not isinstance(param.ty, ScalarType):
                raise GlueError(f'@ll.pyfunc {sp.py_name!r} parameter {param.name!r} has non-scalar type {param.ty!r}')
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
            raise GlueError(f'@ll.pyfunc {sp.py_name!r} has non-scalar return type {ret_ty!r}')
        native_res = None if ret_ty.kind is ScalarKind.VOID else fb.fresh_reg(ret_ty, prefix='nres_')
        fb.emit(Call(native_res, SymAddr(sp.ir_name, extern=False), tuple(native_args), ret_ty))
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
        raise GlueError(f'unsupported @ll.pyfunc parameter type for unboxing: {dst_ty!r}')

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
        raise GlueError(f'unsupported @ll.pyfunc return type for boxing: {src_ty!r}')
