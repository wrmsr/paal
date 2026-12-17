"""`EqGenerator`: generates `__eq__` (with flat backing-slot comparisons for `inline=True` fields)."""
import dataclasses as dc

from ...pygen import PyWriter
from ..generation.base import Generation
from ..generation.base import Generator
from ..generation.ops import AddMethodOp
from ..generation.registry import register_generator_type
from ..inline.planning import InlinePlans
from .base import ProcessingContext
from .fields import InstanceFields


##


@dc.dataclass(frozen=True)
class _EqCacheKey:
    has_own_eq: bool


@register_generator_type
class EqGenerator(Generator):
    cache_version = 1
    cache_schema = (_EqCacheKey,)

    def cache_key(self, ctx: ProcessingContext) -> _EqCacheKey:
        return _EqCacheKey(
            has_own_eq='__eq__' in ctx.cls.__dict__,
        )

    def generate(self, ctx: ProcessingContext) -> Generation | None:
        if not ctx.cs.eq or self.cache_key(ctx).has_own_eq:
            return None

        cmp_flds = [f for f in ctx[InstanceFields] if f.compare]
        inline_plans = ctx[InlinePlans]

        cmp_exprs: list[str] = []
        for f in cmp_flds:
            if (ip := inline_plans.get(f.name)) is not None and ip.flat_eq_slots is not None:
                for slot in ip.flat_eq_slots:
                    cmp_exprs.append(f'self.{slot} == other.{slot}')
            else:
                cmp_exprs.append(f'self.{f.name} == other.{f.name}')

        w = PyWriter()
        with w.def_('__eq__', ('self', 'other')):
            with w.block('if self is other:'):
                w.line('return True')
            with w.block('if other.__class__ is self.__class__:'):
                if not cmp_exprs:
                    w.line('return True')
                else:
                    with w.parens('return (', ')'):
                        for i, expr in enumerate(cmp_exprs):
                            suffix = ' and' if i < len(cmp_exprs) - 1 else ''
                            w.line(f'{expr}{suffix}')
            w.line('return NotImplemented')

        return Generation([
            AddMethodOp(
                '__eq__',
                tuple(w.get_lines()),
                if_present='skip',
            ),
        ])
