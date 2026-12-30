"""`SoaGenerator`: `post_slots`-stage pregen generator producing SoA view and columnar storage companion classes."""
import dataclasses as dc
import typing as ta

from ..generation.base import Generation
from ..generation.base import Generator
from ..generation.registry import register_generator_type
from ..processing.base import ProcessingContext
from .planning import SoaPlan
from .storage import build_storage_class_op
from .view import build_view_class_op


##


@dc.dataclass(frozen=True)
class _SoaCacheKey:
    plan: tuple[ta.Any, ...] | None


@register_generator_type
class SoaGenerator(Generator):
    stage = 'post_slots'
    cache_version = 1
    cache_schema = (_SoaCacheKey,)

    def cache_key(self, ctx: ProcessingContext) -> _SoaCacheKey:
        plan = ta.cast('SoaPlan | None', ctx[SoaPlan])
        return _SoaCacheKey(
            plan=plan.cache_key() if plan is not None else None,
        )

    def generate(self, ctx: ProcessingContext) -> Generation | None:
        plan = ta.cast('SoaPlan | None', ctx[SoaPlan])
        if plan is None:
            return None

        view_op, view_bindings = build_view_class_op(ctx, plan)
        storage_op = build_storage_class_op(plan)

        return Generation(
            [view_op, storage_op],
            bindings=view_bindings,
            stage='post_slots',
        )
