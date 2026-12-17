"""`OrderGenerator`: generates `__lt__`, `__le__`, `__gt__`, `__ge__` (with flat `inline=True` tuple ordering)."""
from ...pygen import PyWriter
from ..generation.base import Generation
from ..generation.base import Generator
from ..generation.ops import AddMethodOp
from ..generation.ops import Op
from ..generation.registry import register_generator_type
from ..inline.planning import InlinePlans
from ..inline.rendering import render_inline_tuple_expr
from .base import ProcessingContext
from .fields import InstanceFields


##


_ORDER_METHODS: tuple[tuple[str, str, bool], ...] = (
    ('__lt__', '<', False),
    ('__le__', '<=', True),
    ('__gt__', '>', False),
    ('__ge__', '>=', True),
)

_OVERWRITE_SUFFIX = 'Consider using functools.total_ordering'


@register_generator_type
class OrderGenerator(Generator):
    cache_version = 1

    def check(self, ctx: ProcessingContext) -> None:
        if not ctx.cs.order:
            return
        for name, _, _ in _ORDER_METHODS:
            if name in ctx.cls.__dict__:
                raise TypeError(f'Cannot overwrite attribute {name} in class {ctx.cls.__name__} {_OVERWRITE_SUFFIX}')

    def generate(self, ctx: ProcessingContext) -> Generation | None:
        if not ctx.cs.order:
            return None

        ord_flds = [f for f in ctx[InstanceFields] if f.compare]
        inline_plans = ctx[InlinePlans]

        self_items: list[str] = []
        other_items: list[str] = []
        for f in ord_flds:
            if (ip := inline_plans.get(f.name)) is not None and ip.flat_order_tree is not None:
                self_items.append(f'{render_inline_tuple_expr(ip.flat_order_tree, "self")},')
                other_items.append(f'{render_inline_tuple_expr(ip.flat_order_tree, "other")},')
            else:
                self_items.append(f'self.{f.name},')
                other_items.append(f'other.{f.name},')

        ops: list[Op] = []
        for name, op, zv in _ORDER_METHODS:
            w = PyWriter()
            with w.def_(name, ('self', 'other')):
                with w.block('if other.__class__ is self.__class__:'):
                    if not ord_flds:
                        w.line(f'return {zv!r}')
                    else:
                        w.line('return (')
                        with w.indent():
                            for item in self_items:
                                w.line(item)
                        w.line(f') {op} (')
                        with w.indent():
                            for item in other_items:
                                w.line(item)
                        w.line(')')
                w.line('return NotImplemented')

            ops.append(AddMethodOp(
                name,
                tuple(w.get_lines()),
                if_present='raise',
                overwrite_error_suffix=_OVERWRITE_SUFFIX,
            ))

        return Generation(ops)
