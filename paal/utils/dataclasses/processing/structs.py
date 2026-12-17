"""
Struct layout planning (`StructPlan`, `has_struct_layout`) and `_rt.make_struct_type` class builder.

`_rt` is imported lazily ONLY inside `make_struct_class` so the rest of `paal.utils.dataclasses` works without `_rt`
compiled or present.
"""
import dataclasses as dc
import typing as ta

from ..inline.planning import InlinePlans
from ..specs import get_field_options
from ..unboxed import UNBOXED_MEMBER_ALIGNS
from ..unboxed import infer_auto_unboxed
from .base import ProcessingContext
from .fields import InstanceFields
from .fields import SlotFields
from .registry import register_processing_context_item_factory
from .slots import _post_add_slots
from .slots import _pre_add_slots
from .slots import get_inherited_slots


##


@dc.dataclass(frozen=True, kw_only=True)
class StructPlan:
    own_names: ta.Sequence[str]
    packed_specs: ta.Sequence[tuple[str, str]]


def _resolve_field_kind(
        cls: type,
        f: dc.Field,
        *,
        class_unboxed: bool | ta.Literal['auto'] | None,
) -> str:
    fo = get_field_options(f)
    if class_unboxed is False or fo.unboxed is False:
        return 'obj'
    if isinstance(fo.unboxed, str):
        return fo.unboxed
    if class_unboxed == 'auto':
        return infer_auto_unboxed(cls, f)
    return 'obj'


def has_struct_layout(ctx: ProcessingContext) -> bool:
    """
    Return whether `ctx.cls` will be built as a `_rt` struct type.

    Depends only on `InstanceFields` and `InlinePlans` (never `SlotFields`) so `HashPlan` can query it without creating
    a cycle with `_hash_slot_contributor`.
    """

    if not ctx.cs.slots:
        return False
    if ctx.cs.no_gc:
        return True
    if ctx.cs.unboxed is False:
        return False

    plans = ctx[InlinePlans]
    inherited_slots = get_inherited_slots(ctx.cls)

    for f in ctx[InstanceFields]:
        if (ip := plans.get(f.name)) is not None:
            if not ip.own:
                continue
            candidates: ta.Iterable[dc.Field] = ip.all_slot_fields()
        else:
            candidates = (f,)

        for cf in candidates:
            if cf.name in inherited_slots:
                continue
            if _resolve_field_kind(ctx.cls, cf, class_unboxed=ctx.cs.unboxed) != 'obj':
                return True

    return False


def plan_struct(
        cls: type,
        defined_fields: ta.Sequence[dc.Field],
        *,
        no_gc: bool,
        unboxed: bool | ta.Literal['auto'] | None,
) -> StructPlan | None:
    fields_dict = {f.name: f for f in defined_fields}
    field_names = tuple(fields_dict)

    inherited_slots = get_inherited_slots(cls)

    own_names = tuple(n for n in field_names if n not in inherited_slots)

    own_specs: list[tuple[str, str]] = []
    has_unboxed = False
    for name in own_names:
        f = fields_dict[name]
        kind = _resolve_field_kind(cls, f, class_unboxed=unboxed)
        if kind != 'obj':
            has_unboxed = True
        own_specs.append((name, kind))

    if not no_gc and not has_unboxed:
        return None

    # Pack fields stably by descending natural alignment (8 -> 4 -> 2 -> 1) to eliminate padding waste while keeping
    # layout 100% deterministic across processes for Vault reload.
    packed_specs = tuple(sorted(
        own_specs,
        key=lambda kv: UNBOXED_MEMBER_ALIGNS[kv[1]],
        reverse=True,
    ))

    return StructPlan(
        own_names=own_names,
        packed_specs=packed_specs,
    )


@register_processing_context_item_factory(StructPlan)
def _struct_plan_factory(ctx: ProcessingContext) -> StructPlan | None:
    if not ctx.cs.slots:
        return None
    return plan_struct(
        ctx.cls,
        ctx[SlotFields],
        no_gc=ctx.cs.no_gc,
        unboxed=ctx.cs.unboxed,
    )


##


def make_struct_class(
        cls: type,
        slot_fields: ta.Sequence[dc.Field],
        plan: StructPlan,
        *,
        is_frozen: bool,
        weakref_slot: bool,
        no_gc: bool = False,  # noqa
        arena: bool = False,  # noqa
        cache_hash: bool = False,
) -> type:
    (
        cls_dict,
        inherited_slots,
    ) = _pre_add_slots(
        cls,
        slot_fields,
    )

    if cache_hash:
        cls_dict.pop('__hash__', None)

    #

    from .... import _rt  # noqa: PLC0415

    add_weakref = weakref_slot and '__weakref__' not in inherited_slots

    module = cls_dict.pop('__module__', None)
    spec_name = f'{module}.{cls.__name__}' if isinstance(module, str) and module else cls.__name__

    newcls = _rt.make_struct_type(
        spec_name,
        cls.__bases__,
        type(cls),
        plan.packed_specs,
        no_gc=no_gc,
        weakref=add_weakref,
        arena=arena,
        cache_hash=cache_hash,
    )

    if module is not None:
        newcls.__module__ = module  # noqa

    setattr(newcls, '__slots__', (*plan.own_names, *(('__weakref__',) if add_weakref else ())))

    for k, v in cls_dict.items():
        setattr(newcls, k, v)
        if k != '__doc__' and (set_name := getattr(type(v), '__set_name__', None)) is not None:
            set_name(v, newcls, k)  # noqa

    #

    _post_add_slots(
        cls,
        cls_dict,
        newcls,
        is_frozen=is_frozen,
    )

    return newcls
