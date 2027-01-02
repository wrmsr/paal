"""
Drop-in `paal/llpy` compiler adapter (`Llpy2JitAdapter`) built strictly on `x.llpy2` + `CpyMirIntrinsicHook`.

Matches `paal.llpy.compiler.LlpyCompiler`'s `compile_ast` and `emit_inline` contracts (including `exact: Mapping[str,
type]`, `(Value, MType)` argument tuples, `ScalarConst` argument folding into `spec=`, `CStrPinPool`, `SModuleCache`,
`PreserveWrapperCache`, and `paal.cpy.pipeline.legalize`) with zero mutable module-level globals.
"""
import types
import typing as ta

from paal.cpy.pipeline import legalize
from paal.mir.builder import FunctionBuilder
from paal.mir.nodes import Function as MirFunction
from paal.mir.nodes import ScalarConst
from paal.mir.nodes import Value
from paal.targets import get_native_target
from paal.utils import check

from ...backends.mir import MirSymResolver
from ...backends.mir import MirSymValue
from ...backends.mir import PreserveWrapperCache
from ...cimport import CHeaderModule
from ...decls import ExternFn
from ...driver import Llpy2Compiler
from ...sema import AstSourceCache
from ...sema import SModuleCache
from ..mirintrinsics import CpyMirIntrinsicHook
from .cstrpool import CStrPinPool
from .exact import resolve_exact_map


##


InlineArgInput: ta.TypeAlias = Value | tuple[Value, ta.Any]


def _unwrap_inline_arg(arg: InlineArgInput) -> Value:
    if isinstance(arg, tuple):
        return check.isinstance(arg[0], Value)
    return arg


class Llpy2JitAdapter:
    """
    Constructor-injected JIT adapter exposing a `paal.llpy.compiler.LlpyCompiler`-compatible surface backed by
    `x.llpy2`'s `SemaBuilder`, `SModuleCache`, `MirEmitter`, `PreserveWrapperCache`, and `CpyMirIntrinsicHook`.
    """

    def __init__(
            self,
            *,
            arch: str | None = None,
            compiler: Llpy2Compiler | None = None,
            ast_cache: AstSourceCache | None = None,
            smodule_cache: SModuleCache | None = None,
            hook: CpyMirIntrinsicHook | None = None,
            preserve_cache: PreserveWrapperCache | None = None,
            cstr_pool: CStrPinPool | None = None,
            default_structs: ta.Sequence[type] = (),
            default_cheaders: ta.Sequence[CHeaderModule] = (),
            default_externs: ta.Sequence[ExternFn] = (),
            sym_fallback: MirSymResolver | None = None,
            check_ownership: bool = True,
    ) -> None:
        super().__init__()

        self._arch = arch or get_native_target().arch
        self._compiler = (
            compiler
            if compiler is not None
            else Llpy2Compiler(
                ast_cache=ast_cache,
                smodule_cache=smodule_cache,
                check_ownership=check_ownership,
            )
        )
        self._hook = hook if hook is not None else CpyMirIntrinsicHook()
        self._preserve = preserve_cache if preserve_cache is not None else PreserveWrapperCache()
        self._cstr_pool = cstr_pool if cstr_pool is not None else CStrPinPool()
        self._default_structs = tuple(default_structs)
        self._default_cheaders = tuple(default_cheaders)
        self._default_externs = tuple(default_externs)
        self._sym_fallback = sym_fallback

    @property
    def arch(self) -> str:
        return self._arch

    @property
    def compiler(self) -> Llpy2Compiler:
        return self._compiler

    @property
    def ast_cache(self) -> AstSourceCache:
        return self._compiler.ast_cache

    @property
    def smodule_cache(self) -> SModuleCache:
        return self._compiler.smodule_cache

    @property
    def hook(self) -> CpyMirIntrinsicHook:
        return self._hook

    @property
    def preserve_cache(self) -> PreserveWrapperCache:
        return self._preserve

    @property
    def cstr_pool(self) -> CStrPinPool:
        return self._cstr_pool

    def _merge_structs(self, structs: ta.Sequence[type]) -> tuple[type, ...]:
        if not structs:
            return self._default_structs
        if not self._default_structs:
            return tuple(structs)
        return tuple(dict.fromkeys((*self._default_structs, *structs)))

    def _merge_cheaders(self, cheaders: ta.Sequence[CHeaderModule]) -> tuple[CHeaderModule, ...]:
        if not cheaders:
            return self._default_cheaders
        if not self._default_cheaders:
            return tuple(cheaders)
        return tuple(dict.fromkeys((*self._default_cheaders, *cheaders)))

    def _merge_externs(self, externs: ta.Sequence[ExternFn]) -> tuple[ExternFn, ...]:
        if not externs:
            return self._default_externs
        if not self._default_externs:
            return tuple(externs)
        return tuple(dict.fromkeys((*self._default_externs, *externs)))

    def _make_sym_resolver(
            self,
            syms: ta.Mapping[str, MirSymValue],
            extra_resolver: MirSymResolver | None = None,
    ) -> MirSymResolver:
        int_syms: dict[str, int] = {k: v for k, v in syms.items() if isinstance(v, int)}

        def _resolve(name: str) -> MirSymValue | None:
            if name in syms:
                return syms[name]

            if extra_resolver is not None:
                hit = extra_resolver(name)
                if hit is not None:
                    return hit

            if self._sym_fallback is not None:
                hit = self._sym_fallback(name)
                if hit is not None:
                    return hit

            pw = self._preserve.resolve(name, int_syms, arch=self._arch)
            if pw is not None:
                return pw

            return None

        return _resolve

    def compile_ast(
            self,
            fn: ta.Callable[..., ta.Any],
            syms: ta.Mapping[str, MirSymValue],
            *,
            name: str | None = None,
            spec: ta.Mapping[str, int | float | bool] | None = None,
            inline_refcounts: bool | ta.Literal['loops', 'hot'] = 'hot',
            sym_resolver: MirSymResolver | None = None,
            exact: ta.Mapping[str, type | int] | None = None,
            structs: ta.Sequence[type] = (),
            cheaders: ta.Sequence[CHeaderModule] = (),
            externs: ta.Sequence[ExternFn] = (),
            do_legalize: bool = True,
            use_cache: bool = True,
    ) -> MirFunction:
        """Compile an `@ll.fn` into a MIR `Function` (and optionally legalize CPython macros)."""

        mir_fn = self._compiler.compile_to_mir_fast(
            fn,
            structs=self._merge_structs(structs),
            cheaders=self._merge_cheaders(cheaders),
            externs=self._merge_externs(externs),
            spec=spec,
            syms=syms,
            sym_resolver=self._make_sym_resolver(syms, sym_resolver),
            cstr_pinner=self._cstr_pool,
            exact=resolve_exact_map(exact),
            hooks=(self._hook,),
            use_cache=use_cache,
        )

        if name is not None:
            mir_fn.name = name

        if not do_legalize:
            return mir_fn

        int_syms = {k: v for k, v in syms.items() if isinstance(v, int)}
        return legalize(mir_fn, int_syms, inline_refcounts=inline_refcounts)

    def emit_inline(
            self,
            fn: ta.Callable[..., ta.Any],
            b: FunctionBuilder,
            syms: ta.Mapping[str, MirSymValue],
            args: ta.Sequence[InlineArgInput],
            *,
            spec: ta.Mapping[str, int | float | bool] | None = None,
            label_prefix: str = 'inl_',
            sym_resolver: MirSymResolver | None = None,
            exact: ta.Mapping[str, type | int] | None = None,
            structs: ta.Sequence[type] = (),
            cheaders: ta.Sequence[CHeaderModule] = (),
            externs: ta.Sequence[ExternFn] = (),
            use_cache: bool = True,
    ) -> Value | None:
        """
        Emit an `@ll.fn` inline into an active `FunctionBuilder` / `FrameFunctionBuilder`:
          - Accepts either `Value` or `(Value, MType)` argument sequences.
          - Folds `ScalarConst` arguments automatically into `spec=` (pruning dead branches).
          - Validates `exact=` Python `type` mappings via `exact_type_addr` and propagates them transitively into
            nested inlined callees.
        """

        fn_obj = check.isinstance(fn, types.FunctionType)
        fdef, _ = self._compiler.ast_cache.get(fn_obj)

        eff_spec: dict[str, int | float | bool] = dict(spec) if spec else {}
        remaining_param_names = [a.arg for a in fdef.args.args if a.arg not in eff_spec]

        raw_vals = [_unwrap_inline_arg(a) for a in args]
        if len(raw_vals) != len(remaining_param_names):
            raise TypeError(
                f'emit_inline({fn_obj.__qualname__}) expected {len(remaining_param_names)} args, got {len(raw_vals)}',
            )

        runtime_args: list[Value] = []
        for pname, aval in zip(remaining_param_names, raw_vals):
            if isinstance(aval, ScalarConst):
                eff_spec[pname] = aval.value
            else:
                runtime_args.append(aval)

        return self._compiler.emit_mir_inline(
            fn_obj,
            b,
            runtime_args,
            structs=self._merge_structs(structs),
            cheaders=self._merge_cheaders(cheaders),
            externs=self._merge_externs(externs),
            spec=eff_spec or None,
            syms=syms,
            sym_resolver=self._make_sym_resolver(syms, sym_resolver),
            cstr_pinner=self._cstr_pool,
            exact=resolve_exact_map(exact),
            hooks=(self._hook,),
            label_prefix=label_prefix,
            use_cache=use_cache,
        )
