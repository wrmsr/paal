# ruff: noqa: SLF001
"""
Opt-in generated `__replace__` (`gen_replace=True`, default `False`) and generic fallback `ReplaceProcessor`.

When `gen_replace=True`, `ReplaceGenerator` emits a direct keyword-only `__replace__` method with zero intermediate
`dict` allocations or `getattr` lookups (splicing cleanly under HIR JIT). Otherwise `ReplaceProcessor` attaches the
shared generic `misc.replace` function via `set_new_attribute`.
"""
import dataclasses as dc

from ...pygen import PyWriter
from .. import internals as dci
from ..generation.base import Generation
from ..generation.base import Generator
from ..generation.globals import MISSING_GLOBAL
from ..generation.globals import TYPE_ERROR_GLOBAL
from ..generation.ops import AddMethodOp
from ..generation.ops import Ref
from ..generation.ops import add_ref
from ..generation.registry import register_generator_type
from ..misc import replace
from ..names import STD_SELF_PARAM
from .base import ProcessingContext
from .base import Processor
from .fields import AllInitFields
from .phases import ProcessorPhase
from .registry import register_processor_type


##


@dc.dataclass(frozen=True)
class _ReplaceCacheKey:
    has_own_replace: bool


@register_generator_type
class ReplaceGenerator(Generator):
    cache_version = 1
    cache_schema = (_ReplaceCacheKey,)

    def cache_key(self, ctx: ProcessingContext) -> _ReplaceCacheKey:
        return _ReplaceCacheKey(
            has_own_replace='__replace__' in ctx.cls.__dict__,
        )

    def generate(self, ctx: ProcessingContext) -> Generation | None:
        if not ctx.cs.gen_replace or self.cache_key(ctx).has_own_replace:
            return None

        all_init_flds = ctx[AllInitFields]
        init_flds = [f for f in all_init_flds if f.init]
        no_init_flds = [f for f in all_init_flds if not f.init]

        self_name = STD_SELF_PARAM if any(f.name == 'self' for f in all_init_flds) else 'self'

        refs: set[Ref] = set()
        params: list[str] = [self_name]
        kw_params: list[str] = []

        if init_flds or no_init_flds:
            missing_id = add_ref(MISSING_GLOBAL, refs).ident
            for f in init_flds:
                kw_params.append(f'{f.name}={missing_id}')
            for f in no_init_flds:
                kw_params.append(f'{f.name}={missing_id}')
            params.append('*')
            params.extend(kw_params)

        w = PyWriter()
        with w.def_('__replace__', params):
            if no_init_flds:
                missing_id = add_ref(MISSING_GLOBAL, refs).ident
                type_err_id = add_ref(TYPE_ERROR_GLOBAL, refs).ident
                for f in no_init_flds:
                    with w.block(f'if {f.name} is not {missing_id}:'):
                        w.line(
                            f'raise {type_err_id}('
                            f'"field {f.name} is declared with init=False, it cannot be specified with replace()"'
                            f')',
                        )

            for f in init_flds:
                if f._field_type is dci.FIELD_INITVAR and f.default is dc.MISSING:  # type: ignore[attr-defined]
                    missing_id = add_ref(MISSING_GLOBAL, refs).ident
                    type_err_id = add_ref(TYPE_ERROR_GLOBAL, refs).ident
                    with w.block(f'if {f.name} is {missing_id}:'):
                        w.line(
                            f'raise {type_err_id}('
                            f'"InitVar {f.name!r} must be specified with replace()"'
                            f')',
                        )

            if not init_flds:
                w.line(f'return {self_name}.__class__()')
            else:
                missing_id = add_ref(MISSING_GLOBAL, refs).ident
                with w.parens(f'return {self_name}.__class__(', ')'):
                    for f in init_flds:
                        if f._field_type is dci.FIELD_INITVAR and f.default is dc.MISSING:  # type: ignore[attr-defined]
                            w.line(f'{f.name}={f.name},')
                        else:
                            w.line(f'{f.name}={self_name}.{f.name} if {f.name} is {missing_id} else {f.name},')

        return Generation([
            AddMethodOp(
                '__replace__',
                tuple(w.get_lines()),
                frozenset(refs),
                if_present='skip',
            ),
        ])


##


@register_processor_type(phase=ProcessorPhase.POST_GENERATION)
class ReplaceProcessor(Processor):
    def process(self, cls: type) -> type:
        dci.set_new_attribute(cls, '__replace__', replace)
        return cls
