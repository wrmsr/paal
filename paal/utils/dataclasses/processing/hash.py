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

from ..fields_ import make_field
from ..inline.inline import render_tuple_expr
from ..names import _CACHED_HASH_ATTR
from ..names import _COMPUTE_HASH_ATTR
from ..names import _OBJECT_SETATTR_LOCAL
from ..structs import field_struct_options
from .base import _AspectProcessor
from .codegen import _FuncSrc
from .codegen import _GenFunc


##


class _HashProcessor(_AspectProcessor):
    def _build_src(self, *, use_struct_cache: bool = False) -> _FuncSrc:
        flds = [f for f in self._ctx.instance_fields() if (f.compare if f.hash is None else f.hash)]
        inline_plans = self._ctx.inline_plans()

        hash_exprs: list[str] = []
        for f in flds:
            if (ip := inline_plans.get(f.name)) is not None and ip.flat_hash_tree is not None:
                hash_exprs.append(render_tuple_expr(ip.flat_hash_tree, 'self'))
            else:
                hash_exprs.append(f'self.{f.name}')

        if not hash_exprs:
            body = ['        return hash(())']

        elif self._ctx.class_extra_options().cache_hash and not use_struct_cache:
            body = [
                f'        try:',
                f'            return self.{_CACHED_HASH_ATTR}',
                f'        except AttributeError:',
                f'            pass',
                f'        h = hash((',
                *[f'            {expr},' for expr in hash_exprs],
                f'        ))',
                f'        {_OBJECT_SETATTR_LOCAL}(self, {_CACHED_HASH_ATTR!r}, h)',
                f'        return h',
            ]

        else:
            body = [
                '        return hash((',
                *[f'            {expr},' for expr in hash_exprs],
                '        ))',
            ]

        return _FuncSrc(
            ('self',),
            body,
        )

    def process(self) -> _AspectProcessor._ProcessResult | None:
        ctx = self._ctx
        cls = ctx._cls
        params = ctx._params

        # Was this class defined with an explicit __hash__? Note that if __eq__ is defined in this class, then python
        # will automatically set __hash__ to None. This is a heuristic, as it's possible that such a __hash__ == None
        # was not auto-generated, but it's close enough.
        class_hash = cls.__dict__.get('__hash__', dc.MISSING)
        has_explicit_hash = not (class_hash is dc.MISSING or (class_hash is None and '__eq__' in cls.__dict__))

        # Decide if/how we're going to create a hash function.
        hash_action = _hash_action[
            bool(params.unsafe_hash),
            bool(params.eq),
            bool(params.frozen),
            has_explicit_hash,
        ]

        funcs: list[_GenFunc] = []

        if not hash_action:
            return None

        elif hash_action is _hash_set_none:
            # It's sort of a hack that I'm setting this here, instead of at func_builder.add_fns_to_class time, but
            # since this is an exceptional case (it's not setting an attribute to a function, but to a scalar value),
            # just do it directly here. I might come to regret this.
            cls.__hash__ = None  # type: ignore
            return None

        elif hash_action is _hash_exception:
            # Raise an exception.
            raise TypeError(f'Cannot overwrite attribute __hash__ in class {cls.__name__}')

        elif hash_action is not _hash_add:
            raise ValueError(hash_action)

        use_cache = bool(ctx.class_extra_options().cache_hash)
        if use_cache and ctx.use_struct_cache_hash():
            funcs.append(_GenFunc(
                _COMPUTE_HASH_ATTR,
                lambda: self._build_src(use_struct_cache=True),
                unconditional_add=True,
            ))

            return _AspectProcessor._ProcessResult(
                funcs=funcs,
                use_struct_cache_hash=True,
            )

        funcs.append(_GenFunc(
            '__hash__',
            self._build_src,
            locals={_OBJECT_SETATTR_LOCAL: object.__setattr__} if use_cache else None,
            unconditional_add=True,
        ))

        cls.__hash__ = None  # type: ignore

        return _AspectProcessor._ProcessResult(
            funcs=funcs,
            extra_slots=(
                [field_struct_options(unboxed=False)(make_field(_CACHED_HASH_ATTR, int))] if use_cache else None
            ),
        )
