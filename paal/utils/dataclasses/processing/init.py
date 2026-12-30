# ruff: noqa: SLF001
"""`InitGenerator`: generates `__init__` (with `inline=True` field unpacking and CPython 3.15 default validation)."""
import dataclasses as dc
import typing as ta

from ...pygen import Item
from ...pygen import PyWriter
from .. import internals as dci
from ..generation.base import Generation
from ..generation.base import Generator
from ..generation.globals import HAS_DEFAULT_FACTORY_GLOBAL
from ..generation.globals import OBJECT_SETATTR_GLOBAL
from ..generation.globals import TYPE_ERROR_GLOBAL
from ..generation.globals import TYPE_GLOBAL
from ..generation.ops import AddMethodOp
from ..generation.ops import OpRef
from ..generation.ops import Ref
from ..generation.ops import add_ref
from ..generation.registry import register_generator_type
from ..generation.values import ContextVal
from ..generation.values import SpecVal
from ..generation.values import Val
from ..inline.generator import inline_cls_op_ref
from ..inline.planning import InlinePlans
from ..names import IDENT_PREFIX
from ..names import STD_SELF_PARAM
from .base import ProcessingContext
from .fields import AllInitFields
from .fields import FieldsByName
from .fields import InitFields


##


@dc.dataclass(frozen=True)
class _InitCacheKey:
    has_own_init: bool
    has_post_init: bool


class _FieldInit(ta.NamedTuple):
    f: dc.Field
    value: str | None


def _check_defaults(ctx: ProcessingContext) -> None:
    # Make sure we don't have fields without defaults following fields with defaults. This actually would be caught
    # when exec-ing the function source code, but catching it here gives a better error message and runs even on pregen
    # hit or when the class defines its own __init__.
    seen_default: dc.Field | None = None
    for f in ctx[InitFields].std:
        if f.init:
            if not (f.default is dc.MISSING and f.default_factory is dc.MISSING):
                seen_default = f
            elif seen_default:
                raise TypeError(f'non-default argument {f.name!r} follows default argument {seen_default.name!r}')


@register_generator_type
class InitGenerator(Generator):
    cache_version = 1
    cache_schema = (_InitCacheKey,)

    def check(self, ctx: ProcessingContext) -> None:
        if not ctx.cs.init:
            return
        _check_defaults(ctx)

    def cache_key(self, ctx: ProcessingContext) -> _InitCacheKey:
        return _InitCacheKey(
            has_own_init='__init__' in ctx.cls.__dict__,
            has_post_init=hasattr(ctx.cls, dci.POST_INIT_NAME),
        )

    def _field_assign(
            self,
            w: PyWriter,
            self_name: str,
            attr_name: str,
            value: str,
            *,
            frozen: bool,
            refs: set[Ref],
    ) -> None:
        if frozen:
            setattr_id = add_ref(OBJECT_SETATTR_GLOBAL, refs).ident
            w.line(f'{setattr_id}({self_name}, {attr_name!r}, {value})')
        else:
            w.line(f'{self_name}.{attr_name} = {value}')

    def _plan_field_init(
            self,
            ctx: ProcessingContext,
            f: dc.Field,
            refs: set[Ref],
            bindings: dict[OpRef[ta.Any], Val],
    ) -> _FieldInit | None:
        idx = ctx.cs.field_indexes_by_name[f.name]
        value: str | None

        if f.default_factory is not dc.MISSING:
            fac_ref: OpRef[ta.Any] = OpRef(f'init.factory.{f.name}')
            bindings[fac_ref] = SpecVal(('fields', idx, 'default_factory'))
            fac_id = add_ref(fac_ref, refs).ident()

            if f.init:
                has_df_id = add_ref(HAS_DEFAULT_FACTORY_GLOBAL, refs).ident
                value = f'{fac_id}() if {f.name} is {has_df_id} else {f.name}'
            else:
                value = f'{fac_id}()'

        else:
            if f.init:
                if f.default is not dc.MISSING:
                    def_ref: OpRef[ta.Any] = OpRef(f'init.default.{f.name}')
                    bindings[def_ref] = SpecVal(('fields', idx, 'default'))
                    add_ref(def_ref, refs)
                value = f.name
            else:
                if ctx.cs.slots and f.default is not dc.MISSING:
                    def_ref = OpRef(f'init.default.{f.name}')
                    bindings[def_ref] = SpecVal(('fields', idx, 'default'))
                    value = add_ref(def_ref, refs).ident()
                else:
                    return None

        if f._field_type is dci.FIELD_INITVAR:  # type: ignore[attr-defined]
            value = None

        return _FieldInit(f, value)

    def _init_param(
            self,
            f: dc.Field,
            refs: set[Ref],
    ) -> str:
        if f.default is dc.MISSING and f.default_factory is dc.MISSING:
            return f.name

        if f.default is not dc.MISSING:
            def_id = add_ref(OpRef(f'init.default.{f.name}'), refs).ident()
            return f'{f.name}={def_id}'

        has_df_id = add_ref(HAS_DEFAULT_FACTORY_GLOBAL, refs).ident
        return f'{f.name}={has_df_id}'

    def generate(self, ctx: ProcessingContext) -> Generation | None:
        ck = self.cache_key(ctx)
        if not ctx.cs.init or ck.has_own_init:
            return None

        all_init_flds = ctx[AllInitFields]
        init_flds = ctx[InitFields]
        inline_plans = ctx[InlinePlans]
        frozen = ctx.cs.frozen

        self_name = STD_SELF_PARAM if 'self' in ctx[FieldsByName] else 'self'

        refs: set[Ref] = set()
        bindings: dict[OpRef[ta.Any], Val] = {}

        field_inits = [
            fi
            for f in all_init_flds
            if (fi := self._plan_field_init(ctx, f, refs, bindings)) is not None
        ]

        params: list[str] = [self_name]
        params.extend(self._init_param(f, refs) for f in init_flds.std)
        if init_flds.kw_only:
            params.append('*')
            params.extend(self._init_param(f, refs) for f in init_flds.kw_only)

        w = PyWriter()
        with w.def_('__init__', params):
            for fi in field_inits:
                if not (fi_value := fi.value):
                    continue

                if (ip := inline_plans.get(fi.f.name)) is not None:
                    cls_ref = inline_cls_op_ref(ip.cls_key)
                    bindings[cls_ref] = ContextVal.of(
                        InlinePlans,
                        (Item(ip.field_name), 'cls_locals', Item(ip.cls_key)),
                    )
                    cls_id = add_ref(cls_ref, refs).ident()
                    type_id = add_ref(TYPE_GLOBAL, refs).ident
                    type_err_id = add_ref(TYPE_ERROR_GLOBAL, refs).ident

                    if fi_value == fi.f.name:
                        val_var = fi.f.name
                    else:
                        val_var = f'{IDENT_PREFIX}inline_val__{fi.f.name}__'
                        w.line(f'{val_var} = {fi_value}')

                    if ip.nullable:
                        present_slot = ip.present_slot
                        if present_slot is None:
                            raise TypeError(f'nullable inline plan {ip.field_name!r} missing present_slot')

                        with w.block(f'if {val_var} is None:'):
                            self._field_assign(w, self_name, present_slot, 'False', frozen=frozen, refs=refs)
                            for leaf in ip.leaf_slots:
                                self._field_assign(
                                    w, self_name, leaf.slot_name, leaf.zero_expr, frozen=frozen, refs=refs,
                                )

                        with w.block('else:'):
                            with w.block(f'if {type_id}({val_var}) is not {cls_id}:'):
                                w.line(
                                    f'raise {type_err_id}('
                                    f'f"expected {{{cls_id}.__qualname__}} or None, '
                                    f'got {{{type_id}({val_var}).__qualname__}}"'
                                    f')',
                                )
                            self._field_assign(w, self_name, present_slot, 'True', frozen=frozen, refs=refs)
                            for leaf in ip.leaf_slots:
                                self._field_assign(
                                    w,
                                    self_name,
                                    leaf.slot_name,
                                    f'{val_var}.{leaf.source_attr}',
                                    frozen=frozen,
                                    refs=refs,
                                )

                    else:
                        with w.block(f'if {type_id}({val_var}) is not {cls_id}:'):
                            w.line(
                                f'raise {type_err_id}('
                                f'f"expected {{{cls_id}.__qualname__}}, '
                                f'got {{{type_id}({val_var}).__qualname__}}"'
                                f')',
                            )
                        for leaf in ip.leaf_slots:
                            self._field_assign(
                                w,
                                self_name,
                                leaf.slot_name,
                                f'{val_var}.{leaf.source_attr}',
                                frozen=frozen,
                                refs=refs,
                            )

                else:
                    self._field_assign(w, self_name, fi.f.name, fi_value, frozen=frozen, refs=refs)

            if ck.has_post_init:
                params_str = ', '.join(
                    f.name
                    for f in all_init_flds
                    if f._field_type is dci.FIELD_INITVAR  # type: ignore[attr-defined]
                )
                w.line(f'{self_name}.{dci.POST_INIT_NAME}({params_str})')

        annotation_flds = tuple(f.name for f in all_init_flds if f.init)

        return Generation(
            [
                AddMethodOp(
                    '__init__',
                    tuple(w.get_lines()),
                    frozenset(refs),
                    if_present='skip',
                    annotation_fields=annotation_flds,
                    return_type=None,
                ),
            ],
            bindings=bindings,
        )
