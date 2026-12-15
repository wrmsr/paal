# ruff: noqa: SLF001
import dataclasses as dc
import reprlib
import typing as ta

from ...cached import cached_nullary
from ..names import RECURSIVE_REPR_LOCAL
from .base import ProcessingAspect
from .codegen import FuncSrc
from .codegen import GenFunc


##


class ReprProcessor(ProcessingAspect):
    @cached_nullary
    def repr_fields(self) -> ta.Sequence[dc.Field]:
        return [f for f in self._ctx.instance_fields() if f.repr]

    def _build_src(self) -> FuncSrc:
        flds = self.repr_fields()

        return FuncSrc(
            ('self',),
            [
                f'        return f"{{self.__class__.__qualname__}}()"',
            ] if not flds else
            [
                f'        return (',
                f'            f"{{self.__class__.__qualname__}}("',
                *[
                    f'            f"{f.name}={{self.{f.name}!r}}{", " if i < len(flds) - 1 else ""}"'
                    for i, f in enumerate(flds)
                ],
                f'            ")"',
                f'        )',
            ],
            decorator=f'@{RECURSIVE_REPR_LOCAL}()',
        )

    def process(self) -> ProcessingAspect._ProcessResult | None:
        if not self._ctx.params.repr:
            return None

        return ProcessingAspect._ProcessResult(
            funcs=[
                GenFunc(
                    '__repr__',
                    self._build_src,
                    locals={RECURSIVE_REPR_LOCAL: reprlib.recursive_repr},
                ),
            ],
        )
