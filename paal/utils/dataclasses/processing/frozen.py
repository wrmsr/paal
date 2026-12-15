# ruff: noqa: SLF001 I001
import dataclasses as dc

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
from .base import _AspectProcessor
from .codegen import _FuncSrc
from .codegen import _GenFunc


##


class _FrozenProcessor(_AspectProcessor):
    @cached_nullary
    def _condition(self) -> str:
        flds = self._ctx.instance_fields()

        condition = 'type(self) is __class__'
        if flds:
            condition += ' or name in frozen_field_names'
        return condition

    def _build_setattr_src(self) -> _FuncSrc:
        return _FuncSrc(
            ('self', 'name', 'value'),
            [
                f'        if {self._condition()}:',
                f'            raise FrozenInstanceError(f"cannot assign to field {{name!r}}")',
                f'        super(__class__, self).__setattr__(name, value)',
            ],
        )

    def _build_delattr_src(self) -> _FuncSrc:
        return _FuncSrc(
            ('self', 'name'),
            [
                f'        if {self._condition()}:',
                f'            raise FrozenInstanceError(f"cannot delete field {{name!r}}")',
                f'        super(__class__, self).__delattr__(name)',
            ],
        )

    def process(self) -> _AspectProcessor._ProcessResult:
        flds = self._ctx.instance_fields()
        inline_slots = [
            slot_name
            for ip in self._ctx.inline_plans().values()
            for slot_name in ip.all_slot_names()
        ]

        fn_locals = {
            '__class__': self._ctx._cls,
            'FrozenInstanceError': dc.FrozenInstanceError,
            'frozen_field_names': frozenset([*(f.name for f in flds), *inline_slots]),
        }

        return _AspectProcessor._ProcessResult(
            funcs=[
                _GenFunc(
                    '__setattr__',
                    self._build_setattr_src,
                    locals=fn_locals,
                    overwrite_error=True,
                ),

                _GenFunc(
                    '__delattr__',
                    self._build_delattr_src,
                    locals=fn_locals,
                    overwrite_error=True,
                ),
            ],
        )
