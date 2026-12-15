# ruff: noqa: SLF001
import dataclasses as dc

from .. import internals as dci
from ..fields_ import make_field
from ..inline.inline import render_inline_tuple_expr
from ..names import _CACHED_HASH_ATTR
from ..names import _COMPUTE_HASH_ATTR
from ..names import _OBJECT_SETATTR_LOCAL
from ..structs import field_struct_options
from .base import AspectProcessor
from .codegen import FuncSrc
from .codegen import GenFunc


##


class HashProcessor(AspectProcessor):
    def _build_src(self, *, use_struct_cache: bool = False) -> FuncSrc:
        flds = [f for f in self._ctx.instance_fields() if (f.compare if f.hash is None else f.hash)]
        inline_plans = self._ctx.inline_plans()

        hash_exprs: list[str] = []
        for f in flds:
            if (ip := inline_plans.get(f.name)) is not None and ip.flat_hash_tree is not None:
                hash_exprs.append(render_inline_tuple_expr(ip.flat_hash_tree, 'self'))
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

        return FuncSrc(
            ('self',),
            body,
        )

    def process(self) -> AspectProcessor._ProcessResult | None:
        ctx = self._ctx
        cls = ctx._cls
        params = ctx._params

        # Was this class defined with an explicit __hash__? Note that if __eq__ is defined in this class, then python
        # will automatically set __hash__ to None. This is a heuristic, as it's possible that such a __hash__ == None
        # was not auto-generated, but it's close enough.
        class_hash = cls.__dict__.get('__hash__', dc.MISSING)
        has_explicit_hash = not (class_hash is dc.MISSING or (class_hash is None and '__eq__' in cls.__dict__))

        # Decide if/how we're going to create a hash function.
        hash_action = dci.hash_action[
            bool(params.unsafe_hash),
            bool(params.eq),
            bool(params.frozen),
            has_explicit_hash,
        ]

        funcs: list[GenFunc] = []

        if not hash_action:
            return None

        elif hash_action is dci.hash_set_none:
            # It's sort of a hack that I'm setting this here, instead of at func_builder.add_fns_to_class time, but
            # since this is an exceptional case (it's not setting an attribute to a function, but to a scalar value),
            # just do it directly here. I might come to regret this.
            cls.__hash__ = None  # type: ignore
            return None

        elif hash_action is dci.hash_exception:
            # Raise an exception.
            raise TypeError(f'Cannot overwrite attribute __hash__ in class {cls.__name__}')

        elif hash_action is not dci.hash_add:
            raise ValueError(hash_action)

        use_cache = bool(ctx.class_extra_options().cache_hash)
        if use_cache and ctx.use_struct_cache_hash():
            funcs.append(GenFunc(
                _COMPUTE_HASH_ATTR,
                lambda: self._build_src(use_struct_cache=True),
                unconditional_add=True,
            ))

            return AspectProcessor._ProcessResult(
                funcs=funcs,
                use_struct_cache_hash=True,
            )

        funcs.append(GenFunc(
            '__hash__',
            self._build_src,
            locals={_OBJECT_SETATTR_LOCAL: object.__setattr__} if use_cache else None,
            unconditional_add=True,
        ))

        cls.__hash__ = None  # type: ignore

        return AspectProcessor._ProcessResult(
            funcs=funcs,
            extra_slots=(
                [field_struct_options(unboxed=False)(make_field(_CACHED_HASH_ATTR, int))] if use_cache else None
            ),
        )
