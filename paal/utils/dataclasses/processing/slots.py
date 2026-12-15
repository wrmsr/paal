# ruff: noqa: SLF001 I001
import annotationlib
import dataclasses as dc
import inspect
import itertools
import types
import typing as ta

from dataclasses import (  # type: ignore[attr-defined]  # noqa
    _FIELDS,  # noqa
    _create_slots,  # noqa
    _dataclass_getstate,  # noqa
    _dataclass_setstate,  # noqa
    _get_slots,  # noqa
    _update_func_cell_for__class__,  # noqa
)

from ..names import _GENERATED_ATTR


##


def _get_inherited_slots(cls: type) -> set[str]:
    return set(itertools.chain.from_iterable(map(_get_slots, cls.__mro__[1:-1])))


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
    inherited_slots = _get_inherited_slots(cls)

    # Create a new dict for our new class.
    cls_dict = dict(cls.__dict__)

    for field_name in tuple(f.name for f in slot_fields):
        # Remove our attributes, if present. They'll still be  available in _MARKER.
        cls_dict.pop(field_name, None)

    # Remove __dict__ and `__weakref__` descriptors. They'll be added back if applicable.
    cls_dict.pop('__dict__', None)
    cls_dict.pop('__weakref__', None)  # gh-102069

    return _PreAddSlots(
        cls_dict,
        inherited_slots,
    )


def _add_slots(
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

    cls_dict['__slots__'] = _create_slots(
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
            setattr(newcls, '__getstate__', _dataclass_getstate)
        if '__setstate__' not in cls_dict:
            setattr(newcls, '__setstate__', _dataclass_setstate)

    # Fix up any closures which reference __class__.  This is used to fix zero argument super so that it points to the
    # correct class (the newly created one, which we're returning) and not the original class.  We can break out of this
    # loop as soon as we make an update, since all closures for a class will share a given cell.
    for member in newcls.__dict__.values():
        if isinstance(member, (classmethod, staticmethod)):
            member = member.__func__

        # If this is a wrapped function, unwrap it.
        if not isinstance(member, type) and hasattr(member, '__wrapped__'):
            member = inspect.unwrap(member)

        if isinstance(member, types.FunctionType):
            if _update_func_cell_for__class__(member, cls, newcls):
                break
        elif isinstance(member, property):
            if (
                    _update_func_cell_for__class__(member.fget, cls, newcls) or
                    _update_func_cell_for__class__(member.fset, cls, newcls) or
                    _update_func_cell_for__class__(member.fdel, cls, newcls)
            ):
                break

    newcls_ann = annotationlib.get_annotations(
        newcls,
        format=annotationlib.Format.FORWARDREF,
    )

    # Fix references in dataclass Fields
    for f in getattr(newcls, _FIELDS).values():
        try:
            ann = newcls_ann[f.name]
        except KeyError:
            pass
        else:
            f.type = ann

    # Fix the class reference in the __annotate__ method
    init = getattr(newcls, '__init__', None)
    if (init_annotate := getattr(init, '__annotate__', None)) is not None:
        if getattr(init_annotate, _GENERATED_ATTR, False):
            _update_func_cell_for__class__(init_annotate, cls, newcls)
