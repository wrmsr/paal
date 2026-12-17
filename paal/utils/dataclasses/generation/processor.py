"""
`GeneratorProcessor` (`GENERATION` phase) and `PostSlotsGeneratorProcessor` (`POST_SLOTS` phase).

Checks AOT `_dataclasses.py` modules BEFORE running any `Generator.generate()` method. On cache hit, invokes the
prebuilt installer with per-class `PyCodeObject` cloning (`fn_global_values(clone_code=True)`). On cache miss, compiles
via `OpCompiler`, executes once, and optionally invokes a codegen capture callback.
"""
import dataclasses as dc
import sys
import typing as ta
import warnings

from ...check import check
from ..processing.base import ProcessingContext
from ..processing.base import ProcessingOption
from ..processing.base import Processor
from ..processing.phases import ProcessorPhase
from ..processing.registry import register_processing_context_item_factory
from ..processing.registry import register_processor_type
from .base import Generator
from .compiler import CompiledInstaller
from .compiler import OpCompiler
from .globals import fn_global_values
from .keys import implementation_key
from .keys import processing_key
from .ops import Op
from .ops import OpRef
from .registry import all_generator_types
from .values import Bindings
from .values import Val


##


@dc.dataclass(frozen=True)
class PrepareOnly(ProcessingOption):
    b: bool


@dc.dataclass(frozen=True, kw_only=True)
class Verbosity(ProcessingOption):
    warn: bool = False
    debug: bool = False


class CompileCallback(ta.Protocol):
    def __call__(
            self,
            ctx: ProcessingContext,
            prepared: PreparedGeneration,
            comp: CompiledInstaller,
    ) -> None:
        ...


@dc.dataclass(frozen=True, kw_only=True)
class Codegen(ProcessingOption):
    force: bool = False
    callback: CompileCallback | None = None
    cache_mode: ta.Literal['checked', 'trusted'] | None = None


class CodegenMissingWarning(Warning):
    pass


##


@dc.dataclass(frozen=True)
class PreparedGeneration:
    pre_ops: tuple[Op, ...]
    pre_bindings: Bindings
    post_ops: tuple[Op, ...]
    post_bindings: Bindings
    spec_key: str | None


@dc.dataclass()
class _GenerationRunState:
    post_fn: ta.Callable[..., ta.Any] | None = None
    clone_code: bool = False


@register_processing_context_item_factory(_GenerationRunState)
def _generation_run_state(ctx: ProcessingContext) -> _GenerationRunState:
    return _GenerationRunState()


##


def _prepare_generation(ctx: ProcessingContext) -> PreparedGeneration:
    cg = ctx.option(Codegen)
    key = processing_key(ctx, allow_uncacheable=True) if (cg is not None and cg.callback is not None) else None

    pre_ops: list[Op] = []
    pre_bindings: dict[OpRef[ta.Any], Val] = {}
    post_ops: list[Op] = []
    post_bindings: dict[OpRef[ta.Any], Val] = {}

    for g_ty in all_generator_types():
        g: Generator = g_ty()
        if (gen := g.generate(ctx)) is None:
            continue

        target_ops = post_ops if gen.stage == 'post_slots' else pre_ops
        target_bindings = post_bindings if gen.stage == 'post_slots' else pre_bindings

        target_ops.extend(gen.ops)
        for k, v in (gen.bindings or {}).items():
            if k in target_bindings:
                check.equal(target_bindings[k], v)
            else:
                target_bindings[k] = v

    return PreparedGeneration(
        pre_ops=tuple(pre_ops),
        pre_bindings=pre_bindings,
        post_ops=tuple(post_ops),
        post_bindings=post_bindings,
        spec_key=key,
    )


##


@register_processor_type(phase=ProcessorPhase.GENERATION)
class GeneratorProcessor(Processor):
    def check(self) -> None:
        for g_ty in all_generator_types():
            g_ty().check(self._ctx)

    def _try_run_aot(self, cls: type) -> bool:
        cg_pkg = self._ctx.pkg_cfg.pkg
        if cg_pkg is None:
            return False

        cg_mod_spec = f'{cg_pkg}._dataclasses'
        try:
            __import__(cg_mod_spec)
        except ImportError:
            if (vo := self._ctx.option(Verbosity)) is not None and vo.warn:
                warnings.warn(
                    f'Codegen module missing for {cls.__module__}.{cls.__qualname__} at {cg_mod_spec}',
                    CodegenMissingWarning,
                )
            return False

        cg_mod = sys.modules[cg_mod_spec]
        if getattr(cg_mod, 'IMPLEMENTATION_KEY', None) != implementation_key():
            return False

        cg = self._ctx.option(Codegen)
        cache_mode = (cg.cache_mode if cg is not None else None) or self._ctx.pkg_cfg.cfg.codegen_mode
        if cache_mode == 'trusted':
            entry = cg_mod.REGISTRY_BY_CLS_NAME.get((cls.__module__, cls.__qualname__))
        else:
            key = processing_key(self._ctx, allow_uncacheable=True)
            entry = cg_mod.REGISTRY_BY_SPEC_KEY.get(key) if key is not None else None

        if entry is None:
            if (vo := self._ctx.option(Verbosity)) is not None and vo.warn:
                warnings.warn(
                    f'Codegen missing for {cls.__module__}.{cls.__qualname__} in {cg_mod_spec}',
                    CodegenMissingWarning,
                )
            return False

        _, factory = entry
        inst = factory()
        if isinstance(inst, tuple):
            pre_fn, post_fn = inst
        else:
            pre_fn, post_fn = inst, None

        aot_globals = fn_global_values(clone_code=True)
        pre_fn(cls, self._ctx.cs, self._ctx, aot_globals)

        run_state = self._ctx[_GenerationRunState]
        run_state.post_fn = post_fn
        run_state.clone_code = True
        return True

    def _run_jit(self, cls: type) -> None:
        prepared = _prepare_generation(self._ctx)
        comp = OpCompiler().compile(
            prepared.pre_ops,
            pre_bindings=prepared.pre_bindings,
            post_ops=prepared.post_ops,
            post_bindings=prepared.post_bindings,
        )

        comp_src = '\n'.join(comp.fn_lines)

        if (vo := self._ctx.option(Verbosity)) is not None and vo.debug:
            print(
                '\n\n'.join([
                    f'cache_key={processing_key(self._ctx, allow_uncacheable=True)!r}',
                    comp_src,
                    '',
                ]),
                file=sys.stderr,
            )

        mod = sys.modules.get(cls.__module__)
        exec_globals: dict[str, ta.Any] = mod.__dict__ if mod is not None else {}
        ns: dict[str, ta.Any] = {}
        exec(comp_src, exec_globals, ns)  # noqa: S102

        pre_fn = ns[comp.pre_fn_name]
        post_fn = ns[comp.post_fn_name] if comp.post_fn_name is not None else None

        jit_globals = fn_global_values(clone_code=False)
        pre_fn(cls, self._ctx.cs, self._ctx, jit_globals)

        run_state = self._ctx[_GenerationRunState]
        run_state.post_fn = post_fn
        run_state.clone_code = False

        if (cg := self._ctx.option(Codegen)) is not None and (cb := cg.callback) is not None:
            cb(self._ctx, prepared, comp)

    def process(self, cls: type) -> type:
        if (po := self._ctx.option(PrepareOnly)) is not None and po.b:
            _prepare_generation(self._ctx)
            return cls

        cg = self._ctx.option(Codegen)
        if not (cg is not None and cg.force) and self._ctx.pkg_cfg.cfg.codegen:
            if self._try_run_aot(cls):
                return cls

        self._run_jit(cls)
        return cls


@register_processor_type(phase=ProcessorPhase.POST_SLOTS)
class PostSlotsGeneratorProcessor(Processor):
    def process(self, cls: type) -> type:
        run_state = self._ctx[_GenerationRunState]
        if run_state.post_fn is not None:
            run_state.post_fn(
                cls,
                self._ctx.cs,
                self._ctx,
                fn_global_values(clone_code=run_state.clone_code),
            )
        return cls
