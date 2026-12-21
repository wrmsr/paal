# ruff: noqa: I001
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
import typing as ta

from typing import (  # type: ignore[attr-defined]  # noqa
    _caller,  # noqa
    _generic_class_getitem,  # noqa
    _make_eager_annotate,  # noqa
    _make_nmtuple,  # noqa
    _prohibited,  # noqa
    _special,  # noqa
    _type_check,  # noqa
)

from .. import check
from . import NamedTuple


##


class NamedTupleMeta(type):
    def __new__(cls, typename, bases, ns):
        check.in_(_NamedTuple, bases)

        if '__classcell__' in ns:
            raise TypeError('uses of super() and __class__ are unsupported in methods of NamedTuple subclasses')

        for base in bases:
            if base is not _NamedTuple and base is not ta.Generic:
                raise TypeError('can only inherit from a NamedTuple type and Generic')

        bases = tuple(tuple if base is _NamedTuple else base for base in bases)

        if '__annotations__' in ns:
            types = ns['__annotations__']
            field_names = list(types)
            annotate = _make_eager_annotate(types)

        elif (original_annotate := annotationlib.get_annotate_from_class_namespace(ns)) is not None:
            types = annotationlib.call_annotate_function(original_annotate, annotationlib.Format.FORWARDREF)
            field_names = list(types)

            # For backward compatibility, type-check all the types at creation time
            for typ in types.values():
                _type_check(typ, 'field annotation must be a type')

            def annotate(format):  # noqa
                annos = annotationlib.call_annotate_function(original_annotate, format)
                if format != annotationlib.Format.STRING:
                    return {
                        key: _type_check(val, f'field {key} annotation must be a type')
                        for key, val in annos.items()
                    }
                return annos

        else:
            # Empty NamedTuple
            field_names = []
            annotate = lambda format: {}  # noqa

        default_names = []
        for field_name in field_names:
            if field_name in ns:
                default_names.append(field_name)
            elif default_names:
                raise TypeError(
                    f"Non-default namedtuple field {field_name} cannot follow default field"
                    f"{'s' if len(default_names) > 1 else ''} {', '.join(default_names)}",
                )

        nm_tpl = _make_nmtuple(
            typename,
            field_names,
            annotate,
            defaults=[ns[n] for n in default_names],
            module=ns['__module__'],
        )

        nm_tpl.__bases__ = bases

        if ta.Generic in bases:
            class_getitem = _generic_class_getitem
            nm_tpl.__class_getitem__ = classmethod(class_getitem)

        # update from user namespace without overriding special namedtuple attributes
        for key, val in ns.items():
            if key in _prohibited:
                raise AttributeError('Cannot overwrite NamedTuple attribute ' + key)

            elif key not in _special:
                if key not in nm_tpl._fields:
                    setattr(nm_tpl, key, val)

                try:
                    set_name = type(val).__set_name__
                except AttributeError:
                    pass
                else:
                    try:
                        set_name(val, nm_tpl, key)
                    except BaseException as e:
                        e.add_note(
                            f'Error calling __set_name__ on {type(val).__name__!r} instance {key!r} in {typename!r}',
                        )
                        raise

        if ta.Generic in bases:
            nm_tpl.__init_subclass__()

        return nm_tpl


def make_namedtuple(typename, fields, /):  # noqa
    """
    Typed version of collections.namedtuple.

    Usage::

        class Employee(NamedTuple):
            name: str
            id: int

    This is equivalent to::

        Employee = collections.namedtuple('Employee', ['name', 'id'])

    The types for each field name can be retrieved by calling annotationlib.get_annotations(Employee). (The field names
    are also in the _fields attribute, which is part of the namedtuple API.) An alternative equivalent functional syntax
    is also accepted::

        Employee = NamedTuple('Employee', [('name', str), ('id', int)])
    """

    types = {
        n: _type_check(t, f'field {n} annotation must be a type')
        for n, t in fields
    }

    nt = _make_nmtuple(
        typename,
        types,
        _make_eager_annotate(types),
        module=_caller(2),
    )

    nt.__orig_bases__ = (NamedTuple,)

    return nt


_NamedTuple = type.__new__(NamedTupleMeta, 'NamedTuple', (), {})


def _namedtuple_mro_entries(bases):
    check.in_(NamedTuple, bases)

    return (_NamedTuple,)
