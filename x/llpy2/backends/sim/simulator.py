"""
Pure-Python C-ABI Simulator / Mini-Miri facade (`Llpy2Simulator`) composing `SemaBuilder`, `OwnershipChecker`,
`SimMemory`, and `SimEvaluator`.
"""
import typing as ta

from paal.tools.c.targets import TargetSpec
from paal.tools.c.targets import host_target

from ...cimport import CHeaderModule
from ...decls import ExternFn
from ...decls import GlobalVar
from ...decls import get_fn_meta
from ...sema.astcache import AstSourceCache
from ...sema.build import SemaBuilder
from ...sema.check import OwnershipChecker
from ...sema.lower import SemaLowerer
from ...sema.nodes import SFn
from ...sema.nodes import SModule
from .eval import SimEvaluator
from .memory import SimMemory
from .memory import SimPtr


##


class Llpy2Simulator:
    """
    Executes `x.llpy2` functions directly in pure Python over `SModule` with exact C-ABI memory layouts,
    built-in Mini-Miri heap & stack safety checks, atomics, TLS, and optional static ownership checking.
    """

    def __init__(
            self,
            *,
            target: TargetSpec | None = None,
            structs: ta.Sequence[type] = (),
            globals_: ta.Sequence[GlobalVar] = (),
            externs: ta.Mapping[str, ta.Callable[..., ta.Any]] = (),  # type: ignore[assignment]
            extern_decls: ta.Sequence[ExternFn] = (),
            functions: ta.Sequence[ta.Callable[..., ta.Any]] = (),
            cheaders: ta.Sequence[CHeaderModule] = (),
            specs: ta.Mapping[str, ta.Mapping[str, int | float | bool]] | None = None,
            check_ownership: bool = True,
            ast_cache: AstSourceCache | None = None,
    ) -> None:
        super().__init__()

        self._target = target if target is not None else host_target()
        self._ast_cache = ast_cache if ast_cache is not None else AstSourceCache()
        self._builder = SemaBuilder(
            target=self._target,
            cheaders=cheaders,
            ast_cache=self._ast_cache,
        )
        self._mod = self._builder.build_module(
            module_name='<sim>',
            structs=structs,
            globals_=globals_,
            externs=extern_decls,
            functions=functions,
            specs=specs,
        )
        if check_ownership:
            OwnershipChecker().check_module(
                self._mod,
                sum_variants={
                    si.name: tuple(v.ty for v in si.variants)
                    for si in self._builder.sums.instantiated_sums
                },
                enum_payloads={
                    ei.name: tuple(v.payload_ty for v in ei.variants if v.payload_ty is not None)
                    for ei in self._builder.enums.instantiated_enums
                },
            )

        self._mod = SemaLowerer(
            types=self._builder.types,
            sums=self._builder.sums,
            enums=self._builder.enums,
        ).lower_module(self._mod)

        self._types = self._builder.types
        self._fns: dict[str, SFn] = {f.name: f for f in self._mod.functions}
        self._memory = SimMemory(types=self._types, globals_=self._mod.globals_)

        self._extern_hooks: dict[str, ta.Callable[..., ta.Any]] = dict(externs) if externs else {}
        for name, hook in self._memory.builtin_extern_hooks().items():
            self._extern_hooks.setdefault(name, hook)

        self._eval = SimEvaluator(
            memory=self._memory,
            types=self._types,
            fns=self._fns,
            extern_hooks=self._extern_hooks,
        )

        self._init_structs = tuple(structs)
        self._init_globals = tuple(globals_)
        self._init_extern_decls = tuple(extern_decls)
        self._init_cheaders = tuple(cheaders)
        self._check_ownership = check_ownership

    @property
    def module(self) -> SModule:
        return self._mod

    @property
    def layout(self) -> ta.Any:
        return self._types.layout

    @property
    def memory(self) -> SimMemory:
        return self._memory

    def alloc_struct(self, struct_name: str, **fields: ta.Any) -> SimPtr:
        return self._memory.alloc_struct(struct_name, **fields)

    def call(
            self,
            fn_or_name: str | ta.Callable[..., ta.Any],
            *args: ta.Any,
            spec: ta.Mapping[str, int | float | bool] | None = None,
    ) -> ta.Any:
        if isinstance(fn_or_name, str):
            sfn = self._fns[fn_or_name]
        else:
            meta = get_fn_meta(fn_or_name)
            fname = (meta.symbol_name or meta.fn.__name__) if meta is not None else fn_or_name.__name__
            if spec:
                sub_sim = Llpy2Simulator(
                    target=self._target,
                    structs=self._init_structs,
                    globals_=self._init_globals,
                    externs=self._extern_hooks,
                    extern_decls=self._init_extern_decls,
                    functions=(fn_or_name,),
                    cheaders=self._init_cheaders,
                    specs={fname: spec},
                    check_ownership=self._check_ownership,
                    ast_cache=self._ast_cache,
                )
                return sub_sim.call(fname, *args)
            sfn = self._fns[fname]

        return self._eval.exec_fn(sfn, list(args))
