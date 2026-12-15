# ruff: noqa: SLF001 I001
import dataclasses as dc
import typing as ta

from dataclasses import (  # type: ignore[attr-defined]  # noqa
    _DataclassParams,  # noqa
    _FIELDS,  # noqa
    _FIELD_INITVAR,  # noqa
    _HAS_DEFAULT_FACTORY,  # noqa
    _PARAMS,  # noqa
    _POST_INIT_NAME,  # noqa
    _auto_docstring,  # noqa
    _hash_action,  # noqa
    _hash_add,  # noqa
    _hash_exception,  # noqa
    _hash_set_none,  # noqa
    _set_new_attribute,  # noqa
)

from ...cached import cached_nullary
from ..inline.inline import render_tuple_expr
from .base import _AspectProcessor
from .codegen import _FuncSrc
from .codegen import _GenFunc


##


class _OrderProcessor(_AspectProcessor):
    @cached_nullary
    def order_fields(self) -> ta.Sequence[dc.Field]:
        return [f for f in self._ctx.instance_fields() if f.compare]

    def _build_src(self, op: str, zv: bool) -> _FuncSrc:
        flds = self.order_fields()
        inline_plans = self._ctx.inline_plans()

        self_tuple: list[str] = []
        other_tuple: list[str] = []
        for f in flds:
            if (ip := inline_plans.get(f.name)) is not None and ip.flat_order_tree is not None:
                self_tuple.append(f'                {render_tuple_expr(ip.flat_order_tree, "self")},')
                other_tuple.append(f'                {render_tuple_expr(ip.flat_order_tree, "other")},')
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

        return _FuncSrc(
            ('self', 'other'),
            [
                f'        if other.__class__ is self.__class__:',
                *order_lines,
                f'        return NotImplemented',
            ],
        )

    def process(self) -> _AspectProcessor._ProcessResult:
        funcs: list[_GenFunc] = []

        # Create and set the ordering methods.
        for name, op, zv in [
            ('__lt__', '<', False),
            ('__le__', '<=', True),
            ('__gt__', '>', False),
            ('__ge__', '>=', True),
        ]:
            # Create a comparison function. If the fields in the object are named 'x' and 'y', then self_tuple is the
            # string '(self.x,self.y)' and other_tuple is the string '(other.x,other.y)'.
            funcs.append(_GenFunc(
                name,
                (lambda op, zv: self._build_src(op, zv))(op, zv),  # noqa
                overwrite_error='Consider using functools.total_ordering',
            ))

        return _AspectProcessor._ProcessResult(
            funcs=funcs,
        )
