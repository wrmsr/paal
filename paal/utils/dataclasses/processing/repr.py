# ruff: noqa: SLF001
import dataclasses as dc
import reprlib
import typing as ta

from ...cached import cached_nullary
from ..names import _RECURSIVE_REPR_LOCAL
from .base import _AspectProcessor
from .codegen import _FuncSrc
from .codegen import _GenFunc


##


class _ReprProcessor(_AspectProcessor):
    @cached_nullary
    def repr_fields(self) -> ta.Sequence[dc.Field]:
        return [f for f in self._ctx.instance_fields() if f.repr]

    def _build_src(self) -> _FuncSrc:
        flds = self.repr_fields()

        return _FuncSrc(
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
            decorator=f'@{_RECURSIVE_REPR_LOCAL}()',
        )

    def process(self) -> _AspectProcessor._ProcessResult | None:
        if not self._ctx.params.repr:
            return None

        return _AspectProcessor._ProcessResult(
            funcs=[
                _GenFunc(
                    '__repr__',
                    self._build_src,
                    locals={_RECURSIVE_REPR_LOCAL: reprlib.recursive_repr},
                ),
            ],
        )
