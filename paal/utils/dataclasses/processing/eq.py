# ruff: noqa: SLF001
import dataclasses as dc
import typing as ta

from ...cached import cached_nullary
from .base import _AspectProcessor
from .codegen import _FuncSrc
from .codegen import _GenFunc


##


class _EqProcessor(_AspectProcessor):
    @cached_nullary
    def cmp_fields(self) -> ta.Sequence[dc.Field]:
        return [f for f in self._ctx.instance_fields() if f.compare]

    def _build_src(self) -> _FuncSrc:
        flds = self.cmp_fields()
        inline_plans = self._ctx.inline_plans()
        cmp_exprs: list[str] = []
        for f in flds:
            if (ip := inline_plans.get(f.name)) is not None and ip.flat_eq_slots is not None:
                for slot in ip.flat_eq_slots:
                    cmp_exprs.append(f'self.{slot} == other.{slot}')
            else:
                cmp_exprs.append(f'self.{f.name} == other.{f.name}')

        if not cmp_exprs:
            field_comparisons = [
                f'            return True',
            ]
        else:
            field_comparisons = [
                f'            return (',
                *[
                    f'                {expr}{" and" if i < len(cmp_exprs) - 1 else ""}'
                    for i, expr in enumerate(cmp_exprs)
                ],
                f'            )',
            ]

        return _FuncSrc(
            ('self', 'other'),
            [
                f'        if self is other:',
                f'            return True',
                f'        if other.__class__ is self.__class__:',
                *field_comparisons,
                f'        return NotImplemented',
            ],
        )

    def process(self) -> _AspectProcessor._ProcessResult | None:
        if not self._ctx.params.eq:
            return None

        # Create __eq__ method. There's no need for a __ne__ method, since python will call __eq__ and negate it.
        return _AspectProcessor._ProcessResult(
            funcs=[
                _GenFunc(
                    '__eq__',
                    self._build_src,
                ),
            ],
        )
