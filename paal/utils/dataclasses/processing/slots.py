"""`SlotsProcessor` and stdlib-aligned `add_slots` / `_pre_add_slots` / `_post_add_slots` helpers."""
import annotationlib
import dataclasses as dc
import inspect
import itertools
import types
import typing as ta

from ...rt import is_rt_available
from .. import internals as dci
from ..names import CLASS_SPEC_ATTR
from ..names import STD_GENERATED_ATTR
from .base import Processor
from .fields import SlotFields
from .phases import ProcessorPhase
from .registry import register_processor_type


##


def get_inherited_slots(cls: type) -> set[str]:
    return set(itertools.chain.from_iterable(map(dci.get_slots, cls.__mro__[1:-1])))


class _PreAddSlots(ta.NamedTuple):
    cls_dict: dict
    inherited_slots: set[str]


def _pre_add_slots(
        cls: type,
        slot_fields: ta.Sequence[dc.Field],
) -> _PreAddSlots:
    # Make sure __slots__ isn't already set.
    if '__slots__' in cls.__dict__:
        raise TypeError(f'{cls.__name__} already specifies __slots__')

    # Make sure slots don't overlap with those in base classes.
    inherited_slots = get_inherited_slots(cls)

    # Create a new dict for our new class.
    cls_dict = dict(cls.__dict__)

    for field_name in tuple(f.name for f in slot_fields):
        # Remove our attributes, if present. They'll still be available in _MARKER.
        cls_dict.pop(field_name, None)

    # Remove __dict__ and `__weakref__` descriptors. They'll be added back if applicable.
    cls_dict.pop('__dict__', None)
    cls_dict.pop('__weakref__', None)  # gh-102069

    return _PreAddSlots(
        cls_dict,
        inherited_slots,
    )


def add_slots(
        cls: type,
        slot_fields: ta.Sequence[dc.Field],
        *,
        is_frozen: bool,
        weakref_slot: bool,
) -> type:
    (
        cls_dict,
        inherited_slots,
    ) = _pre_add_slots(
        cls,
        slot_fields,
    )

    #

    fields_dict = {f.name: f for f in slot_fields}
    field_names = tuple(fields_dict)

    cls_dict['__slots__'] = dci.create_slots(
        fields_dict,
        inherited_slots,
        field_names,
        weakref_slot,
    )

    newcls = type(cls)(cls.__name__, cls.__bases__, cls_dict)

    #

    _post_add_slots(
        cls,
        cls_dict,
        newcls,
        is_frozen=is_frozen,
    )

    return newcls


_FUNC_TYPE = types.FunctionType
_SKIP_MEMBER_TYPES: frozenset[type] = frozenset((
    str,
    int,
    bool,
    tuple,
    dict,
    type(None),
    types.MemberDescriptorType,
    types.GetSetDescriptorType,
))


def _post_add_slots(
        cls: type,
        cls_dict: dict,
        newcls: type,
        *,
        is_frozen: bool,
) -> None:
    qualname = getattr(cls, '__qualname__', None)
    if qualname is not None:
        setattr(newcls, '__qualname__', qualname)

    if is_frozen:
        if '__getstate__' not in cls_dict:
            setattr(newcls, '__getstate__', dci.dataclass_getstate)
        if '__setstate__' not in cls_dict:
            setattr(newcls, '__setstate__', dci.dataclass_setstate)

    # Fix up any closures which reference __class__. This fixes both zero-arg super() in user methods AND generated
    # frozen __setattr__/__delattr__ (which live in a separate installer closure cell, so we must NOT break on first
    # match).
    skip_types = _SKIP_MEMBER_TYPES
    for member in newcls.__dict__.values():
        tp = type(member)
        if tp is _FUNC_TYPE:
            if member.__dict__ and '__wrapped__' in member.__dict__:
                member = inspect.unwrap(member)
            if type(member) is _FUNC_TYPE and member.__closure__ is not None:
                dci.update_func_cell_for__class__(member, cls, newcls)
            continue

        if tp in skip_types or isinstance(member, type):
            continue

        if isinstance(member, (classmethod, staticmethod)):
            member = member.__func__

        # If this is a wrapped function, unwrap it.
        if not isinstance(member, type) and hasattr(member, '__wrapped__'):
            member = inspect.unwrap(member)

        if isinstance(member, _FUNC_TYPE):
            dci.update_func_cell_for__class__(member, cls, newcls)
        elif isinstance(member, property):
            dci.update_func_cell_for__class__(member.fget, cls, newcls)
            dci.update_func_cell_for__class__(member.fset, cls, newcls)
            dci.update_func_cell_for__class__(member.fdel, cls, newcls)

    newcls_ann = annotationlib.get_annotations(
        newcls,
        format=annotationlib.Format.FORWARDREF,
    )

    # Fix references in dataclass Fields
    for f in getattr(newcls, dci.FIELDS).values():
        try:
            ann = newcls_ann[f.name]
        except KeyError:
            pass
        else:
            f.type = ann

    # Fix forward-ref owner references stored on ClassSpec so the pre-slots class can be GC'd (gh-135228).
    # Note `newcls.__annotate__` may hold a closure reference to the discarded `cls.__dict__`, so replace/clear it on
    # `cls` as well as `newcls`.
    if (cs := newcls.__dict__.get(CLASS_SPEC_ATTR)) is not None:
        if newcls_ann:
            changed = False
            new_flds_list = []
            for fs in cs.fields:
                if (ann := newcls_ann.get(fs.name, dc.MISSING)) is not dc.MISSING and ann is not fs.annotation:
                    new_flds_list.append(dc.replace(fs, annotation=ann))
                    changed = True
                else:
                    new_flds_list.append(fs)
            if changed:
                new_cs = dc.replace(cs, fields=tuple(new_flds_list))
                setattr(newcls, CLASS_SPEC_ATTR, new_cs)
        if CLASS_SPEC_ATTR in cls.__dict__:
            delattr(cls, CLASS_SPEC_ATTR)

    # Fix the class reference in the __annotate__ method
    init = getattr(newcls, '__init__', None)
    if (init_annotate := getattr(init, '__annotate__', None)) is not None:
        if getattr(init_annotate, STD_GENERATED_ATTR, False):
            dci.update_func_cell_for__class__(init_annotate, cls, newcls)


##


@register_processor_type(phase=ProcessorPhase.SLOTS)
class SlotsProcessor(Processor):
    def process(self, cls: type) -> type:
        if not self._ctx.cs.slots:
            return cls

        from .structs import StructPlan
        from .structs import make_struct_class

        slot_fields = self._ctx[SlotFields]
        struct_plan = ta.cast('StructPlan | None', self._ctx[StructPlan])

        if struct_plan is not None and is_rt_available():
            return make_struct_class(
                cls,
                slot_fields,
                struct_plan,
                is_frozen=self._ctx.cs.frozen,
                weakref_slot=self._ctx.cs.weakref_slot,
                no_gc=self._ctx.cs.no_gc,
            )

        return add_slots(
            cls,
            slot_fields,
            is_frozen=self._ctx.cs.frozen,
            weakref_slot=self._ctx.cs.weakref_slot,
        )
