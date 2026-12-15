# ruff: noqa: SLF001 I001
# https://github.com/python/cpython/blob/b703b2c5e704341d61e367b9b940b77ed11dded0/Lib/dataclasses.py
#
# PYTHON SOFTWARE FOUNDATION LICENSE VERSION 2
# --------------------------------------------
#
# 1. This LICENSE AGREEMENT is between the Python Software Foundation ("PSF"), and the Individual or Organization
# ("Licensee") accessing and otherwise using this software ("Python") in source or binary form and its associated
# documentation.
#
# 2. Subject to the terms and conditions of this License Agreement, PSF hereby grants Licensee a nonexclusive,
# royalty-free, world-wide license to reproduce, analyze, test, perform and/or display publicly, prepare derivative
# works, distribute, and otherwise use Python alone or in any derivative version, provided, however, that PSF's License
# Agreement and PSF's notice of copyright, i.e., "Copyright (c) 2001 Python Software Foundation; All Rights Reserved"
# are retained in Python alone or in any derivative version prepared by Licensee.
#
# 3. In the event Licensee prepares a derivative work that is based on or incorporates Python or any part thereof, and
# wants to make the derivative work available to others as provided herein, then Licensee hereby agrees to include in
# any such work a brief summary of the changes made to Python.
#
# 4. PSF is making Python available to Licensee on an "AS IS" basis. PSF MAKES NO REPRESENTATIONS OR WARRANTIES, EXPRESS
# OR IMPLIED. BY WAY OF EXAMPLE, BUT NOT LIMITATION, PSF MAKES NO AND DISCLAIMS ANY REPRESENTATION OR WARRANTY OF
# MERCHANTABILITY OR FITNESS FOR ANY PARTICULAR PURPOSE OR THAT THE USE OF PYTHON WILL NOT INFRINGE ANY THIRD PARTY
# RIGHTS.
#
# 5. PSF SHALL NOT BE LIABLE TO LICENSEE OR ANY OTHER USERS OF PYTHON FOR ANY INCIDENTAL, SPECIAL, OR CONSEQUENTIAL
# DAMAGES OR LOSS AS A RESULT OF MODIFYING, DISTRIBUTING, OR OTHERWISE USING PYTHON, OR ANY DERIVATIVE THEREOF, EVEN IF
# ADVISED OF THE POSSIBILITY THEREOF.
#
# 6. This License Agreement will automatically terminate upon a material breach of its terms and conditions.
#
# 7. Nothing in this License Agreement shall be deemed to create any relationship of agency, partnership, or joint
# venture between PSF and Licensee. This License Agreement does not grant permission to use PSF trademarks or trade name
# in a trademark sense to endorse or promote products or services of Licensee, or any third party.
#
# 8. By copying, installing or otherwise using Python, Licensee agrees to be bound by the terms and conditions of this
# License Agreement.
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
