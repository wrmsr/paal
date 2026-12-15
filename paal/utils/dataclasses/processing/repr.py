# ruff: noqa: SLF001 I001
import dataclasses as dc
import reprlib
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

    def process(self) -> _AspectProcessor._ProcessResult:
        return _AspectProcessor._ProcessResult(
            funcs=[
                _GenFunc(
                    '__repr__',
                    self._build_src,
                    locals={_RECURSIVE_REPR_LOCAL: reprlib.recursive_repr},
                ),
            ],
        )
