"""
Thin, constructor-DI-ready orchestrator (`SemaBuilder`) wiring the `x.llpy2.sema.build` pipeline into an `SModule`.
"""
import types as pytypes
import typing as ta

from paal.tools.c.targets import TargetSpec
from paal.tools.c.targets import host_target
from paal.tools.c.types import LayoutCalculator
from paal.tools.c.types import RecordRegistry

from ...cimport import CHeaderModule
from ...decls import ExternFn
from ...decls import FnMeta
from ...decls import GlobalVar
from ...decls import get_fn_meta
from ...enums import get_enum_spec
from ...errors import SemaError
from ...types import get_struct_spec
from ..astcache import AstSourceCache
from ..astcache import span_of
from ..enums import EnumInstantiator
from ..enums import EnumMatchValidator
from ..generics import extract_fn_type_params
from ..nodes import SFn
from ..nodes import SIntrinsicSpec
from ..nodes import SModule
from ..nodes import SParam
from ..nodes import SStruct
from ..nodes import SStructField
from ..types import S_U32
from ..types import SemaTypeSystem
from ..unions import SumTypeRegistry
from .calls import CallBuilder
from .exprs import ExprBuilder
from .intrinsics import IntrinsicBuilder
from .patch import patch_mutates_calls
from .registry import FnWorkItem
from .registry import FunctionScope
from .registry import ModuleRegistry
from .registry import load_cheader_tables
from .stmts import StmtBuilder
from .typeann import TypeAnnotationResolver
from .typeann import build_fn_ns
from .typeann import enum_module_ns
from .typeann import struct_module_ns


##


class SemaBuilder:
    """Lowers Python `@fn` / `@struct` / `@enum` / globals / C headers into a monomorphized, typed `SModule`."""

    def __init__(
            self,
            *,
            target: TargetSpec | None = None,
            cheaders: ta.Sequence[CHeaderModule] = (),
            intrinsics: ta.Mapping[str, SIntrinsicSpec] = (),  # type: ignore[assignment]
            ast_cache: AstSourceCache | None = None,
            match_validator: EnumMatchValidator | None = None,
    ) -> None:
        super().__init__()

        self._target = target if target is not None else host_target()
        self._records = cheaders[0].records if cheaders else RecordRegistry()
        self._layout = LayoutCalculator(self._target, self._records)
        self._types = SemaTypeSystem(self._records, self._layout)
        self._ast_cache = ast_cache if ast_cache is not None else AstSourceCache()

        c_funcs, c_consts = load_cheader_tables(cheaders, self._types)

        self._enums = EnumInstantiator(
            records=self._records,
            layout=self._layout,
            to_ctype=self._types.to_ctype,
            field_stypes_of=self._types.field_stypes_of,
        )
        self._sums = SumTypeRegistry(
            records=self._records,
            layout=self._layout,
            to_ctype=self._types.to_ctype,
            field_stypes_of=self._types.field_stypes_of,
            is_empty_struct=lambda sname: (
                (inst := self._types.get_instantiated(sname)) is not None and len(inst.fields) == 0
            ),
        )
        self._type_ann = TypeAnnotationResolver(
            types=self._types,
            enums=self._enums,
            sums=self._sums,
            c_consts=c_consts,
        )
        self._types.set_enum_descriptor_resolver(self._type_ann.resolve_enum_descriptor)
        self._types.set_sum_descriptor_resolver(self._sums.make_union)

        self._registry = ModuleRegistry(
            types=self._types,
            sums=self._sums,
            type_ann=self._type_ann,
            ast_cache=self._ast_cache,
            c_funcs=c_funcs,
            c_consts=c_consts,
            intrinsics=intrinsics,
        )
        self._types.add_instantiation_callback(self._registry.on_struct_instantiated)
        self._enums.add_instantiation_callback(self._registry.on_enum_instantiated)
        self._sums.add_instantiation_callback(self._registry.on_sum_instantiated)

        self._intrinsic_builder = IntrinsicBuilder(
            types=self._types,
            type_ann=self._type_ann,
        )
        self._calls = CallBuilder(
            types=self._types,
            enums=self._enums,
            sums=self._sums,
            registry=self._registry,
            type_ann=self._type_ann,
            ast_cache=self._ast_cache,
            intrinsics=self._intrinsic_builder,
        )
        self._exprs = ExprBuilder(
            types=self._types,
            sums=self._sums,
            registry=self._registry,
            type_ann=self._type_ann,
            ast_cache=self._ast_cache,
            calls=self._calls,
        )
        self._stmts = StmtBuilder(
            types=self._types,
            enums=self._enums,
            sums=self._sums,
            match_validator=match_validator if match_validator is not None else EnumMatchValidator(),
            registry=self._registry,
            type_ann=self._type_ann,
            exprs=self._exprs,
            calls=self._calls,
        )

    @property
    def target(self) -> TargetSpec:
        return self._target

    @property
    def types(self) -> SemaTypeSystem:
        return self._types

    @property
    def sums(self) -> SumTypeRegistry:
        return self._sums

    @property
    def enums(self) -> EnumInstantiator:
        return self._enums

    @property
    def layout(self) -> LayoutCalculator:
        return self._layout

    def build_module(
            self,
            *,
            module_name: str,
            structs: ta.Sequence[type] = (),
            globals_: ta.Sequence[GlobalVar] = (),
            externs: ta.Sequence[ExternFn] = (),
            functions: ta.Sequence[ta.Callable[..., ta.Any]] = (),
            specs: ta.Mapping[str, ta.Mapping[str, int | float | bool]] | None = None,
    ) -> SModule:
        """Build a complete, monomorphized `SModule` ready for ownership checking and codegen."""

        self._register_types(structs)

        for ext in externs:
            self._registry.register_extern_fn(ext, {})

        for gv in globals_:
            self._registry.register_global(gv, {})

        self._register_functions(functions, specs or {})

        wi = 0
        while wi < len(self._registry.worklist):
            item = self._registry.worklist[wi]
            wi += 1
            sfn = self._build_function(item)
            self._registry.record_defined_fn(sfn)

        defined_fns = self._registry.defined_fns
        final_fns = tuple(
            patch_mutates_calls(defined_fns[name], defined_fns)
            for name in self._registry.defined_order
        )

        s_structs = self._collect_structs()

        return SModule(
            name=module_name,
            target=self._target,
            records=self._records,
            layout=self._layout,
            structs=s_structs,
            globals_=self._registry.ordered_globals(),
            functions=final_fns,
            extern_sigs=dict(self._registry.extern_sigs),
            extern_symbols=self._registry.extern_only_symbols(),
        )

    def _register_types(self, structs: ta.Sequence[type]) -> None:
        for scls in structs:
            if (esp := get_enum_spec(scls)) is not None:
                self._enums.register_template(esp)
                if not esp.type_params:
                    self._type_ann.instantiate_enum(esp, (), enum_module_ns(esp))
                continue

            sp = get_struct_spec(scls)
            if sp is None:
                raise SemaError(f'{scls!r} is not decorated with @ll.struct or @ll.enum')

            self._types.register_template(sp)
            if not sp.type_params:
                self._type_ann.instantiate_struct(sp, (), struct_module_ns(sp))

    def _register_functions(
            self,
            functions: ta.Sequence[ta.Callable[..., ta.Any]],
            spec_by_fn: ta.Mapping[str, ta.Mapping[str, int | float | bool]],
    ) -> None:
        for fn_obj in functions:
            if not isinstance(fn_obj, pytypes.FunctionType):
                raise SemaError(f'expected @ll.fn function, got {fn_obj!r}')

            meta = get_fn_meta(fn_obj) or FnMeta(fn=fn_obj)
            fdef, filename = self._ast_cache.get(meta.fn)
            ns = build_fn_ns(meta.fn)

            if extract_fn_type_params(fdef, ns):
                self._registry.register_fn_template(meta.fn.__name__, meta.fn)
                if meta.symbol_name:
                    self._registry.register_fn_template(meta.symbol_name, meta.fn)
                continue

            ir_name = meta.symbol_name or meta.fn.__name__
            fn_spec = dict(spec_by_fn.get(ir_name, spec_by_fn.get(meta.fn.__name__, {})))
            self._registry.enqueue_fn(
                ir_name=ir_name,
                fn_obj=meta.fn,
                fdef=fdef,
                filename=filename,
                ns=ns,
                type_env={},
                meta=meta,
                fn_spec=fn_spec,
                is_method=False,
                is_raii_exit=False,
                default_self_ty=None,
            )

    def _build_function(self, item: FnWorkItem) -> SFn:
        type_env = dict(item.type_env)
        type_env.update(item.type_param_aliases)

        locals_map = {}
        params: list[SParam] = []
        for idx, (pname, pty) in enumerate(item.sig.params):
            eff_name = pname or f'p_{idx}'
            params.append(SParam(name=eff_name, ty=pty))
            locals_map[eff_name] = pty

        scope = FunctionScope(
            ns=item.ns,
            type_env=type_env,
            filename=item.filename,
            ret_ty=item.sig.ret,
            is_method=item.is_method,
            mutates_self=item.self_is_mut,
            locals=locals_map,
            const_locals=dict(item.fn_spec),
            raises=item.sig.raises,
        )

        body = self._stmts.build_stmt_list(item.fdef.body, scope)

        return SFn(
            name=item.ir_name,
            params=tuple(params),
            ret_ty=item.sig.ret,
            body=body,
            span=span_of(item.fdef, item.filename),
            export=item.meta.export and not item.sig.raises,
            inline=item.meta.inline,
            constructor=item.meta.constructor,
            constructor_priority=item.meta.constructor_priority,
            destructor=item.meta.destructor,
            destructor_priority=item.meta.destructor_priority,
            is_method=item.is_method,
            consumes_self=item.meta.consumes_self,
            mutates_self=scope.mutates_self,
            borrows_from=item.borrows_from,
            raises=item.sig.raises,
        )

    def _collect_structs(self) -> tuple[SStruct, ...]:
        struct_entries = tuple(
            SStruct(
                name=inst.name,
                stype=inst.stype,
                size=self._types.size_of(inst.stype),
                align=self._types.align_of(inst.stype),
                fields=tuple(SStructField(name=fn_, offset=off, ty=fty) for fn_, off, fty in inst.fields),
            )
            for inst in self._types.instantiated_structs
        )

        enum_entries = tuple(
            SStruct(
                name=einst.name,
                stype=einst.stype,
                size=einst.size,
                align=einst.align,
                fields=(SStructField(name='_tag', offset=0, ty=S_U32),),
            )
            for einst in self._enums.instantiated_enums
        )

        sum_entries = tuple(
            SStruct(
                name=sinst.name,
                stype=sinst.stype,
                size=sinst.size,
                align=sinst.align,
                fields=(SStructField(name='_tag', offset=0, ty=S_U32),),
            )
            for sinst in self._sums.instantiated_sums
        )

        return struct_entries + enum_entries + sum_entries
