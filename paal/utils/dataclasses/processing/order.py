# ruff: noqa: SLF001
import dataclasses as dc
import typing as ta

from ...cached import cached_nullary
from ..inline.inline import render_inline_tuple_expr
from .base import ProcessingAspect
from .codegen import FuncSrc
from .codegen import GenFunc


##


class OrderProcessor(ProcessingAspect):
    @cached_nullary
    def order_fields(self) -> ta.Sequence[dc.Field]:
        return [f for f in self._ctx.instance_fields() if f.compare]

    def _build_src(self, op: str, zv: bool) -> FuncSrc:
        flds = self.order_fields()
        inline_plans = self._ctx.inline_plans()

        self_tuple: list[str] = []
        other_tuple: list[str] = []
        for f in flds:
            if (ip := inline_plans.get(f.name)) is not None and ip.flat_order_tree is not None:
                self_tuple.append(f'                {render_inline_tuple_expr(ip.flat_order_tree, "self")},')
                other_tuple.append(f'                {render_inline_tuple_expr(ip.flat_order_tree, "other")},')
            else:
                self_tuple.append(f'                self.{f.name},')
                other_tuple.append(f'                other.{f.name},')

        if not flds:
            order_lines = [
                f'            return {zv!r}',
            ]
        else:
            order_lines = [
                f'            return (',
                *self_tuple,
                f'            ) {op} (',
                *other_tuple,
                f'            )',
            ]

        return FuncSrc(
            ('self', 'other'),
            [
                f'        if other.__class__ is self.__class__:',
                *order_lines,
                f'        return NotImplemented',
            ],
        )

    def process(self) -> ProcessingAspect._ProcessResult | None:
        if not self._ctx.params.order:
            return None

        funcs: list[GenFunc] = []

        # Create and set the ordering methods.
        for name, op, zv in [
            ('__lt__', '<', False),
            ('__le__', '<=', True),
            ('__gt__', '>', False),
            ('__ge__', '>=', True),
        ]:
            # Create a comparison function. If the fields in the object are named 'x' and 'y', then self_tuple is the
            # string '(self.x,self.y)' and other_tuple is the string '(other.x,other.y)'.
            funcs.append(GenFunc(
                name,
                (lambda op, zv: self._build_src(op, zv))(op, zv),  # noqa
                overwrite_error='Consider using functools.total_ordering',
            ))

        return ProcessingAspect._ProcessResult(
            funcs=funcs,
        )
