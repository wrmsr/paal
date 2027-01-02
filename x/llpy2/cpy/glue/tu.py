"""
Multi-TU CPython extension glue (`PyTuGlueBuilder` & `CompiledTu`) matching `paal/_rt/registry.h` and `_registry.c`.

Enables compiling individual `x.llpy2` translation units into standard relocatable PIC `.o` object files exporting:
  - `const PyMethodDef rt_method_reg_<py_name>` for each `@cpy.pyfunc`,
  - `const RtHelperReg rt_helper_reg_<c_sym>` (`{ const char *name; void (*fn)(void); }`) for each `@cpy.rt_helper`,
  - `PyType_Spec <spec_name>` for each `@cpy.pyclass`,
and linking arbitrary mixes of `x.llpy2` `.o`s, `paal.tools.c` `.o`s, host `cc` `.o`s, and a generated `_registry.o`
into a single `dlopen()`-able free-threaded CPython 3.15t `.so` extension.
"""
import typing as ta

from paal.tools.c.ir import DataInt
from paal.tools.c.ir import DataSymRef
from paal.tools.c.ir import IrFunction
from paal.tools.c.ir import IrGlobal
from paal.tools.c.ir import IrModule
from paal.tools.c.ir import Linkage
from paal.tools.c.link import LinkInput
from paal.tools.c.targets import TargetSpec
from paal.utils import dataclasses as dc

from ...cimport import CHeaderModule
from ...decls import get_fn_meta
from ...driver import Llpy2CompileResult
from ...errors import GlueError
from ..types import PyClassMeta
from ..types import PyFuncMeta
from ..types import RtHelperMeta
from .abi import GlueStringPool
from .abi import PyCallableSpec
from .abi import StructImage
from .abi import param_anns_is_cstr
from .abi import ret_ann_is_bool
from .abi import ret_ann_is_cstr
from .boxing import PyBoxingEmitter
from .kwargs import PyKwargsEmitter
from .pyclass import PyClassGlueEmitter


##


@dc.dataclass(frozen=True, slots=True)
class CompiledTu:
    """A single compiled PIC relocatable translation unit (`.o`) plus its `_rt`-style registration manifest."""

    tu_name: str
    compile_result: Llpy2CompileResult
    rt_method_regs: tuple[str, ...] = ()
    rt_helper_regs: tuple[str, ...] = ()
    type_spec_syms: ta.Mapping[str, str] = dc.field(default_factory=frozendict)
    exported_fns: tuple[str, ...] = ()
    exported_globals: tuple[str, ...] = ()

    @property
    def object_bytes(self) -> bytes:
        return self.compile_result.object_bytes

    def as_link_input(self, *, use_raw_bytes: bool = False) -> LinkInput:
        if use_raw_bytes:
            return LinkInput(name=f'{self.tu_name}.o', raw_bytes=self.compile_result.object_bytes)
        return LinkInput(name=f'{self.tu_name}.o', asm_module=self.compile_result.unit.asm_module)

    def emit_c_header(self) -> str:
        """Emit a C header snippet declaring `extern` registration structs and `PyType_Spec` symbols from this TU."""

        lines = [
            f'/* Auto-generated cross-TU declarations for x.llpy2 TU `{self.tu_name}`. */',
            '#pragma once',
            '',
        ]

        for sym in self.rt_method_regs:
            lines.append(f'extern const PyMethodDef {sym};')

        for sym in self.rt_helper_regs:
            lines.append(f'extern const RtHelperReg {sym};')

        for _, spec_sym in sorted(self.type_spec_syms.items()):
            lines.append(f'extern PyType_Spec {spec_sym};')

        lines.append('')
        return '\n'.join(lines)


class PyTuGlueBuilder:
    """Attaches per-TU `RT_METHOD`, `RT_HELPER`, and exported `PyType_Spec` glue (no `PyInit_*`), plus `_registry`."""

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

    def attach_tu_glue(
            self,
            ir_module: IrModule,
            *,
            tu_name: str,
            py_module_name: str,
            py_funcs: ta.Sequence[PyFuncMeta],
            rt_helpers: ta.Sequence[RtHelperMeta],
            py_header: CHeaderModule,
            py_classes: ta.Sequence[tuple[PyClassMeta, int]] = (),
    ) -> tuple[IrModule, tuple[str, ...], tuple[str, ...], dict[str, str]]:
        """
        Attach `rt_method_reg_<py_name>`, `rt_helper_reg_<c_sym>`, and exported `PyType_Spec` symbols to `ir_module`
        without emitting `PyModuleDef` or `PyInit_*`.
        """

        fn_by_name = {f.name: f for f in ir_module.functions}
        extra_globals: list[IrGlobal] = []
        extra_funcs: list[IrFunction] = []
        extra_externs: set[str] = set()
        strings = GlueStringPool(extra_globals, prefix=f'.Lpytu_{tu_name}_str_')

        method_reg_syms = self._emit_rt_method_regs(
            tu_name=tu_name,
            py_funcs=py_funcs,
            fn_by_name=fn_by_name,
            py_header=py_header,
            strings=strings,
            extra_globals=extra_globals,
            extra_funcs=extra_funcs,
            extra_externs=extra_externs,
        )
        helper_reg_syms = self._emit_rt_helper_regs(
            rt_helpers=rt_helpers,
            fn_by_name=fn_by_name,
            strings=strings,
            extra_globals=extra_globals,
        )

        type_spec_syms: dict[str, str] = {}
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
                export_spec=True,
                spec_sym_override=cls_meta.spec_name or f'{cls_meta.py_name.lower()}_spec',
                sym_prefix=tu_name,
            )
            type_spec_syms[cls_meta.py_name] = spec_sym

        glued = dc.replace(
            ir_module,
            globals_=(*ir_module.globals_, *extra_globals),
            functions=(*ir_module.functions, *extra_funcs),
            extern_symbols=frozenset(ir_module.extern_symbols | extra_externs),
        )
        return glued, tuple(method_reg_syms), tuple(helper_reg_syms), type_spec_syms

    def build_registry_ir(
            self,
            *,
            target: TargetSpec,
            rt_method_regs: ta.Sequence[str] = (),
            rt_helper_regs: ta.Sequence[str] = (),
            module_name: str = '_registry',
    ) -> IrModule:
        """
        Emit an `IrModule` equivalent to `paal/_rt/_registry.c`:
          - `const PyMethodDef *const rt_method_regs[]` + `const size_t rt_method_count`
          - `const RtHelperReg *const rt_helper_regs[]` + `const size_t rt_helper_count`
        """

        m_syms = tuple(sorted(dict.fromkeys(rt_method_regs)))
        h_syms = tuple(sorted(dict.fromkeys(rt_helper_regs)))
        externs: set[str] = set(m_syms) | set(h_syms)

        m_items = (*(DataSymRef(s, 0) for s in m_syms), DataInt(8, 0))
        h_items = (*(DataSymRef(s, 0) for s in h_syms), DataInt(8, 0))

        globals_ = (
            IrGlobal(
                name='rt_method_regs',
                align=8,
                linkage=Linkage.EXTERNAL,
                readonly=False,
                items=m_items,
            ),
            IrGlobal(
                name='rt_method_count',
                align=8,
                linkage=Linkage.EXTERNAL,
                readonly=True,
                items=(DataInt(8, len(m_syms)),),
            ),
            IrGlobal(
                name='rt_helper_regs',
                align=8,
                linkage=Linkage.EXTERNAL,
                readonly=False,
                items=h_items,
            ),
            IrGlobal(
                name='rt_helper_count',
                align=8,
                linkage=Linkage.EXTERNAL,
                readonly=True,
                items=(DataInt(8, len(h_syms)),),
            ),
        )
        return IrModule(
            name=module_name,
            target=target,
            globals_=globals_,
            functions=(),
            extern_symbols=frozenset(externs),
        )

    def _emit_rt_method_regs(
            self,
            *,
            tu_name: str,
            py_funcs: ta.Sequence[PyFuncMeta],
            fn_by_name: ta.Mapping[str, IrFunction],
            py_header: CHeaderModule,
            strings: GlueStringPool,
            extra_globals: list[IrGlobal],
            extra_funcs: list[IrFunction],
            extra_externs: set[str],
    ) -> list[str]:
        mdef_sz = py_header.sizeof('PyMethodDef')
        mdef_al = py_header.alignof('PyMethodDef')
        off_name = py_header.offsetof('PyMethodDef', 'ml_name')
        off_meth = py_header.offsetof('PyMethodDef', 'ml_meth')
        off_flags = py_header.offsetof('PyMethodDef', 'ml_flags')
        off_doc = py_header.offsetof('PyMethodDef', 'ml_doc')
        meth_fastcall = py_header.const('METH_FASTCALL')
        meth_keywords = py_header.constants.get('METH_KEYWORDS', 0x0002)

        reg_syms: list[str] = []
        for pm in py_funcs:
            fmeta = get_fn_meta(pm.fn)
            ir_name = (fmeta.symbol_name or pm.fn.__name__) if fmeta is not None else pm.fn.__name__
            ir_fn = fn_by_name.get(ir_name)
            if ir_fn is None:
                raise GlueError(f'@cpy.pyfunc {ir_name!r} not found in lowered IrModule')

            sp = PyCallableSpec(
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
            )
            wname = f'__llpy2_{tu_name}_pywrap_{sp.py_name}'
            if sp.use_keywords:
                flags = meth_fastcall | meth_keywords
                extra_funcs.append(self._kwargs.build_fastcall_keywords_wrapper(
                    wname,
                    sp,
                    strings=strings,
                    externs=extra_externs,
                ))
            else:
                flags = meth_fastcall
                extra_funcs.append(self._boxing.build_fastcall_wrapper(
                    wname,
                    sp,
                    strings=strings,
                    externs=extra_externs,
                ))

            img = StructImage(mdef_sz)
            img.put_sym(off_name, strings.intern(sp.py_name))
            img.put_sym(off_meth, wname)
            img.put_int(off_flags, 4, flags)
            if sp.doc:
                img.put_sym(off_doc, strings.intern(sp.doc))

            reg_sym = f'rt_method_reg_{sp.py_name}'
            extra_globals.append(IrGlobal(
                name=reg_sym,
                align=mdef_al,
                linkage=Linkage.EXTERNAL,
                readonly=False,
                items=img.build(),
            ))
            reg_syms.append(reg_sym)

        return reg_syms

    def _emit_rt_helper_regs(
            self,
            *,
            rt_helpers: ta.Sequence[RtHelperMeta],
            fn_by_name: ta.Mapping[str, IrFunction],
            strings: GlueStringPool,
            extra_globals: list[IrGlobal],
    ) -> list[str]:
        reg_syms: list[str] = []

        for hm in rt_helpers:
            if hm.c_sym not in fn_by_name:
                raise GlueError(f'@cpy.rt_helper {hm.c_sym!r} not found in lowered IrModule')

            # `typedef struct { const char *name; void (*fn)(void); } RtHelperReg;` (LP64: 16B, align 8).
            img = StructImage(16)
            img.put_sym(0, strings.intern(hm.helper_name))
            img.put_sym(8, hm.c_sym)

            reg_sym = f'rt_helper_reg_{hm.c_sym}'
            extra_globals.append(IrGlobal(
                name=reg_sym,
                align=8,
                linkage=Linkage.EXTERNAL,
                readonly=False,
                items=img.build(),
            ))
            reg_syms.append(reg_sym)

        return reg_syms
