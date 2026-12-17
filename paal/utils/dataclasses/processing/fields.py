"""Universal field-derived context items (`FieldsByName`, `InstanceFields`, `InitFields`, `SlotFields`)."""
import dataclasses as dc
import typing as ta

from .. import internals as dci
from .base import ProcessingContext
from .registry import ordered_slot_contributors
from .registry import register_processing_context_item_factory


##


FieldsByName = ta.NewType('FieldsByName', ta.Mapping[str, dc.Field])
InstanceFields = ta.NewType('InstanceFields', tuple[dc.Field, ...])
AllInitFields = ta.NewType('AllInitFields', tuple[dc.Field, ...])


@dc.dataclass(frozen=True)
class InitFields:
    std: tuple[dc.Field, ...]
    kw_only: tuple[dc.Field, ...]

    @property
    def all(self) -> tuple[dc.Field, ...]:
        return (*self.std, *self.kw_only)


SlotFields = ta.NewType('SlotFields', tuple[dc.Field, ...])
AllPhysicalSlotFields = ta.NewType('AllPhysicalSlotFields', tuple[dc.Field, ...])


##


@register_processing_context_item_factory(FieldsByName)
def _fields_by_name(ctx: ProcessingContext) -> FieldsByName:
    return FieldsByName(ctx._fields_by_name)  # noqa: SLF001


@register_processing_context_item_factory(InstanceFields)
def _instance_fields(ctx: ProcessingContext) -> InstanceFields:
    return InstanceFields(tuple(
        f
        for f in ctx[FieldsByName].values()
        if f._field_type is dci.FIELD  # type: ignore[attr-defined]  # noqa: SLF001
    ))


@register_processing_context_item_factory(AllInitFields)
def _all_init_fields(ctx: ProcessingContext) -> AllInitFields:
    return AllInitFields(tuple(
        f
        for f in ctx[FieldsByName].values()
        if f._field_type in (dci.FIELD, dci.FIELD_INITVAR)  # type: ignore[attr-defined]  # noqa: SLF001
    ))


@register_processing_context_item_factory(InitFields)
def _init_fields(ctx: ProcessingContext) -> InitFields:
    std_flds, kw_only_flds = dci.fields_in_init_order(list(ctx[AllInitFields]))
    return InitFields(
        std=tuple(std_flds),
        kw_only=tuple(kw_only_flds),
    )


@register_processing_context_item_factory(SlotFields)
def _slot_fields(ctx: ProcessingContext) -> SlotFields:
    flds = list(ctx[InstanceFields])
    for transform in ordered_slot_contributors():
        flds = transform(ctx, flds, 'class_slots')
    return SlotFields(tuple(flds))


@register_processing_context_item_factory(AllPhysicalSlotFields)
def _all_physical_slot_fields(ctx: ProcessingContext) -> AllPhysicalSlotFields:
    flds = list(ctx[InstanceFields])
    for transform in ordered_slot_contributors():
        flds = transform(ctx, flds, 'data_slots')
    return AllPhysicalSlotFields(tuple(flds))
