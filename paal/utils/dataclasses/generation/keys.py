"""
Fast literal-`repr` structural cache keys for dataclasses (Strategy 1 in `paal.utils.pygen.keys`).

Opaque runtime bindings (defaults, factories, annotations, repr_fns, metadata, docs) never participate in comparison or
serialization. Every non-excluded field on `ClassSpec` and `FieldSpec` participates automatically.
"""
import dataclasses as dc
import operator
import typing as ta

from ...cached import cached_nullary
from ...pygen import UncacheableKeyError
from ...pygen import implementation_key as pygen_implementation_key
from ...pygen import literal_key
from ...pygen import repr_key
from ...pygen import schema_stamp
from ..processing.base import ProcessingContext
from ..processing.registry import all_processing_context_item_factories
from ..processing.registry import ordered_processor_types
from ..specs import ClassSpec
from ..specs import FieldSpec
from .registry import all_generator_types


##


FORMAT_VERSION = 1


@cached_nullary
def _spec_getters() -> tuple[ta.Callable[..., ta.Any], ta.Callable[..., ta.Any]]:
    return tuple(  # type: ignore[return-value]
        operator.attrgetter(*[
            f.name
            for f in dc.fields(ty)
            if f.name not in special
        ])
        for ty, special in (
            (
                ClassSpec,
                {
                    'fields',
                    'fields_by_name',
                    'field_indexes_by_name',
                    'default_repr_fn',
                },
            ),
            (
                FieldSpec,
                {
                    'annotation',
                    'default',
                    'default_factory',
                    'metadata',
                    'doc',
                    'repr_fn',
                    'field_type',
                },
            ),
        )
    )


def _repr_fn_key(fn: ta.Any) -> str | bool:
    if fn is None:
        return False
    if isinstance(fn, str):
        return fn
    return True


def spec_key(cs: ClassSpec) -> tuple[ta.Any, ...]:
    get_class, get_field = _spec_getters()

    def _field_spec_key(f: FieldSpec) -> tuple[ta.Any, ...]:
        if f.default_factory is not dc.MISSING:
            dk = 'factory'
        elif f.default is not dc.MISSING:
            dk = 'value'
        else:
            dk = 'missing'

        return (
            literal_key(get_field(f)),
            f.field_type.value,
            dk,
            _repr_fn_key(f.repr_fn),
        )

    return (
        literal_key(get_class(cs)),
        tuple(_field_spec_key(f) for f in cs.fields),
        _repr_fn_key(cs.default_repr_fn),
    )


@cached_nullary
def implementation_key() -> str:
    return pygen_implementation_key(
        FORMAT_VERSION,
        schema_stamp(ClassSpec),
        schema_stamp(FieldSpec),
        tuple(
            (
                f'{g.__module__}.{g.__qualname__}',
                g.stage,
                g.__dict__.get('cache_version'),
                tuple(schema_stamp(t) for t in g.cache_schema),
            )
            for g in all_generator_types()
        ),
        tuple(
            f'{p.__module__}.{p.__qualname__}'
            for p in ordered_processor_types()
        ),
        tuple(sorted(
            k
            for k in all_processing_context_item_factories()
            if isinstance(k, str)
        )),
    )


def processing_key(
        ctx: ProcessingContext,
        *,
        allow_uncacheable: bool = False,
) -> str | None:
    generators = all_generator_types()
    if any(g.__dict__.get('cache_version') is None for g in generators):
        return None

    try:
        spec = spec_key(ctx.cs)
        concerns = tuple(literal_key(g().cache_key(ctx)) for g in generators)
    except UncacheableKeyError:
        if allow_uncacheable:
            return None
        raise

    return repr_key((spec, concerns))
