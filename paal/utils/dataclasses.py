# ruff: noqa: SLF001 I001
import abc
import annotationlib
import inspect
import reprlib
import sys
import typing as ta

from dataclasses import (  # type: ignore[attr-defined]  # noqa
    FrozenInstanceError,
    _HAS_DEFAULT_FACTORY_CLASS,  # noqa
    _HAS_DEFAULT_FACTORY,  # noqa

    _MISSING_TYPE,
    MISSING,

    _KW_ONLY_TYPE,  # noqa
    KW_ONLY,

    _EMPTY_METADATA,  # noqa

    _FIELD_BASE,  # noqa
    _FIELD,  # noqa
    _FIELD_CLASSVAR,  # noqa
    _FIELD_INITVAR,  # noqa

    _FIELDS,  # noqa
    _PARAMS,  # noqa
    _POST_INIT_NAME,  # noqa

    _ATOMIC_TYPES,  # noqa

    _ANY_MARKER,  # noqa

    InitVar,
    _DataclassParams,  # noqa

    Field,
    field,
    _fields_in_init_order,  # noqa
    _tuple_str,  # noqa
    _FuncBuilder,  # noqa
    _init_fn,  # noqa
    _frozen_set_del_attr,  # noqa
    _is_kw_only,  # noqa
    _is_type,  # noqa
    _get_field,  # noqa
    _set_new_attribute,  # noqa
    _hash_action,  # noqa
    _add_slots,  # noqa

    fields,
    is_dataclass,
    asdict,
    astuple,

    make_dataclass,

    # Overwritten
    replace,
    dataclass,
)


T = ta.TypeVar('T')


##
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


def _process_class(
        cls,
        init,
        repr,  # noqa
        eq,
        order,
        unsafe_hash,
        frozen,
        match_args,
        kw_only,
        slots,
        weakref_slot,
):
    # Now that dicts retain insertion order, there's no reason to use an ordered dict. I am leveraging that ordering
    # here, because derived class fields overwrite base class fields, but the order is defined by the base class, which
    # is found first.
    fields = {}

    if cls.__module__ in sys.modules:
        fn_globals = sys.modules[cls.__module__].__dict__
    else:
        # Theoretically this can happen if someone writes a custom string to cls.__module__. In which case such
        # dataclass won't be fully introspectable (w.r.t. typing.get_type_hints) but will still function correctly.
        fn_globals = {}

    setattr(
        cls,
        _PARAMS,
        _DataclassParams(
            init,
            repr,
            eq,
            order,
            unsafe_hash,
            frozen,
            match_args,
            kw_only,
            slots,
            weakref_slot,
        ),
    )

    # Find our base classes in reverse MRO order, and exclude ourselves. In reversed order so that more derived classes
    # override earlier field definitions in base classes. As long as we're iterating over them, see if all or any of
    # them are frozen.
    any_frozen_base = False
    # By default `all_frozen_bases` is `None` to represent a case, where some dataclasses does not have any bases with
    # `_FIELDS`
    all_frozen_bases = None
    has_dataclass_bases = False
    for b in cls.__mro__[-1:0:-1]:
        # Only process classes that have been processed by our decorator. That is, they have a _FIELDS attribute.
        base_fields = getattr(b, _FIELDS, None)
        if base_fields is not None:
            has_dataclass_bases = True
            for f in base_fields.values():
                fields[f.name] = f
            if all_frozen_bases is None:
                all_frozen_bases = True
            current_frozen = getattr(b, _PARAMS).frozen
            all_frozen_bases = all_frozen_bases and current_frozen
            any_frozen_base = any_frozen_base or current_frozen

    # Annotations defined specifically in this class (not in base classes).
    #
    # Fields are found from cls_annotations, which is guaranteed to be ordered. Default values are from class
    # attributes, if a field has a default. If the default value is a Field(), then it contains additional info beyond
    # (and possibly including) the actual default value. Pseudo-fields ClassVars and InitVars are included, despite the
    # fact that they're not real fields. That's dealt with later.
    cls_annotations = annotationlib.get_annotations(cls, format=annotationlib.Format.FORWARDREF)

    # Now find fields in our class. While doing so, validate some things, and set the default values (as class
    # attributes) where we can.
    cls_fields = []
    # Get a reference to this module for the _is_kw_only() test.
    kw_only_seen = False
    dataclasses = sys.modules[__name__]
    for name, ty in cls_annotations.items():
        # See if this is a marker to change the value of kw_only.
        if (
                _is_kw_only(ty, dataclasses) or
                (isinstance(ty, str) and _is_type(ty, cls, dataclasses, dataclasses.KW_ONLY, _is_kw_only))
        ):
            # Switch the default to kw_only=True, and ignore this annotation: it's not a real field.
            if kw_only_seen:
                raise TypeError(f'{name!r} is KW_ONLY, but KW_ONLY has already been specified')
            kw_only_seen = True
            kw_only = True
        else:
            # Otherwise it's a field of some type.
            cls_fields.append(_get_field(cls, name, ty, kw_only))

    for f in cls_fields:
        fields[f.name] = f

        # If the class attribute (which is the default value for this field) exists and is of type 'Field', replace it
        # with the real default. This is so that normal class introspection sees a real default value, not a Field.
        if isinstance(getattr(cls, f.name, None), Field):
            if f.default is MISSING:
                # If there's no default, delete the class attribute. This happens if we specify field(repr=False), for
                # example (that is, we specified a field object, but no default value). Also if we're using a default
                # factory. The class attribute should not be set at all in the post-processed class.
                delattr(cls, f.name)
            else:
                setattr(cls, f.name, f.default)

    # Do we have any Field members that don't also have annotations?
    for name, value in cls.__dict__.items():
        if isinstance(value, Field) and name not in cls_annotations:
            raise TypeError(f'{name!r} is a field but has no type annotation')

    # Check rules that apply if we are derived from any dataclasses.
    if has_dataclass_bases:
        # Raise an exception if any of our bases are frozen, but we're not.
        if any_frozen_base and not frozen:
            raise TypeError('cannot inherit non-frozen dataclass from a frozen one')

        # Raise an exception if we're frozen, but none of our bases are.
        if all_frozen_bases is False and frozen:
            raise TypeError('cannot inherit frozen dataclass from a non-frozen one')

    # Remember all of the fields on our class (including bases). This also marks this class as being a dataclass.
    setattr(cls, _FIELDS, fields)

    # Was this class defined with an explicit __hash__? Note that if __eq__ is defined in this class, then python will
    # automatically set __hash__ to None. This is a heuristic, as it's possible that such a __hash__ == None was not
    # auto-generated, but it's close enough.
    class_hash = cls.__dict__.get('__hash__', MISSING)
    has_explicit_hash = not (class_hash is MISSING or (class_hash is None and '__eq__' in cls.__dict__))

    # If we're generating ordering methods, we must be generating the
    # eq methods.
    if order and not eq:
        raise ValueError('eq must be true if order is true')

    # Include InitVars and regular fields (so, not ClassVars). This is initialized here, outside of the "if init:" test,
    # because std_init_fields is used with match_args, below.
    all_init_fields = [f for f in fields.values() if f._field_type in (_FIELD, _FIELD_INITVAR)]
    (std_init_fields, kw_only_init_fields) = _fields_in_init_order(all_init_fields)

    func_builder = _FuncBuilder(fn_globals)

    if init:
        # Does this class have a post-init function?
        has_post_init = hasattr(cls, _POST_INIT_NAME)

        _init_fn(
            all_init_fields,
            std_init_fields,
            kw_only_init_fields,
            frozen,
            has_post_init,
            # The name to use for the "self" param in __init__. Use "self" if possible.
            '__dataclass_self__' if 'self' in fields
            else 'self',
            func_builder,
            slots,
        )

    _set_new_attribute(cls, '__replace__', _replace)

    # Get the fields as a list, and include only real fields. This is used in all of the following methods.
    field_list = [f for f in fields.values() if f._field_type is _FIELD]

    if repr:
        flds = [f for f in field_list if f.repr]
        func_builder.add_fn(
            '__repr__',
            ('self',),
            [
                '  return f"{self.__class__.__qualname__}(' +
                ', '.join([f'{f.name}={{self.{f.name}!r}}' for f in flds]) + ')"',
            ],
            locals={'__dataclasses_recursive_repr': reprlib.recursive_repr},
            decorator='@__dataclasses_recursive_repr()',
        )

    if eq:
        # Create __eq__ method. There's no need for a __ne__ method, since python will call __eq__ and negate it.
        cmp_fields = (f for f in field_list if f.compare)
        terms = [f'self.{f.name}==other.{f.name}' for f in cmp_fields]
        field_comparisons = ' and '.join(terms) or 'True'
        func_builder.add_fn(
            '__eq__',
            ('self', 'other'),
            [
                '  if self is other:',
                '   return True',
                '  if other.__class__ is self.__class__:',
                f'   return {field_comparisons}',
                '  return NotImplemented',
            ],
        )

    if order:
        # Create and set the ordering methods.
        flds = [f for f in field_list if f.compare]
        self_tuple = _tuple_str('self', flds)
        other_tuple = _tuple_str('other', flds)
        for name, op in [
            ('__lt__', '<'),
            ('__le__', '<='),
            ('__gt__', '>'),
            ('__ge__', '>='),
        ]:
            # Create a comparison function. If the fields in the object are named 'x' and 'y', then self_tuple is the
            # string '(self.x,self.y)' and other_tuple is the string '(other.x,other.y)'.
            func_builder.add_fn(
                name,
                ('self', 'other'),
                [
                    '  if other.__class__ is self.__class__:',
                    f'   return {self_tuple}{op}{other_tuple}',
                    '  return NotImplemented',
                ],
                overwrite_error='Consider using functools.total_ordering',
            )

    if frozen:
        _frozen_set_del_attr(cls, field_list, func_builder)

    # Decide if/how we're going to create a hash function.
    hash_action = _hash_action[
        bool(unsafe_hash),
        bool(eq),
        bool(frozen),
        has_explicit_hash,
    ]
    if hash_action:
        cls.__hash__ = hash_action(cls, field_list, func_builder)

    # Generate the methods and add them to the class. This needs to be done before the __doc__ logic below, since
    # inspect will look at the __init__ signature.
    func_builder.add_fns_to_class(cls)

    if not getattr(cls, '__doc__'):
        # Create a class doc-string.
        try:
            # In some cases fetching a signature is not possible. But, we surely should not fail in this case.
            text_sig = str(inspect.signature(
                cls,
                annotation_format=annotationlib.Format.FORWARDREF,
            )).replace(' -> None', '')
        except (TypeError, ValueError):
            text_sig = ''
        cls.__doc__ = (cls.__name__ + text_sig)

    if match_args:
        # I could probably compute this once.
        _set_new_attribute(cls, '__match_args__', tuple(f.name for f in std_init_fields))

    # It's an error to specify weakref_slot if slots is False.
    if weakref_slot and not slots:
        raise TypeError('weakref_slot is True but slots is False')
    if slots:
        cls = _add_slots(cls, frozen, weakref_slot, fields)

    abc.update_abstractmethods(cls)

    return cls


def _dataclass(
        cls=None,
        /,
        *,
        init=True,
        repr=True,  # noqa
        eq=True,
        order=False,
        unsafe_hash=False,
        frozen=False,
        match_args=True,
        kw_only=False,
        slots=False,
        weakref_slot=False,
):
    """
    Add dunder methods based on the fields defined in the class.

    Examines PEP 526 __annotations__ to determine fields.

    If init is true, an __init__() method is added to the class. If repr is true, a __repr__() method is added. If order
    is true, rich comparison dunder methods are added. If unsafe_hash is true, a __hash__() method is added. If frozen
    is true, fields may not be assigned to after instance creation. If match_args is true, the __match_args__ tuple is
    added. If kw_only is true, then by default all fields are keyword-only. If slots is true, a new class with a
    __slots__ attribute is returned.
    """

    def wrap(cls):
        return _process_class(
            cls,
            init,
            repr,
            eq,
            order,
            unsafe_hash,
            frozen,
            match_args,
            kw_only,
            slots,
            weakref_slot,
        )

    # See if we're being called as @dataclass or @dataclass().
    if cls is None:
        # We're called with parens.
        return wrap

    # We're called as @dataclass without parens.
    return wrap(cls)


globals()['dataclass'] = _dataclass


##
# `dataclasses.fields` and `dataclasses.replace` without their per-call work (each walks and checks every Field
# object, in Python): the field names of a class are worked out once.


class _FieldNames(ta.NamedTuple):
    init: tuple[str, ...]  # the fields `__init__` takes
    no_init: frozenset[str]  # the fields it does not (init=False)
    all: tuple[str, ...]  # both, in order


_FIELD_NAMES: dict[type, _FieldNames] = {}


def _fields_of(cls: type) -> _FieldNames:
    try:
        return _FIELD_NAMES[cls]
    except KeyError:
        pass
    init: list[str] = []
    no_init: list[str] = []
    names: list[str] = []
    for f in cls.__dataclass_fields__.values():  # type: ignore[attr-defined]
        kind = f._field_type  # noqa: SLF001
        if kind is _FIELD_CLASSVAR:
            continue
        if kind is _FIELD_INITVAR:
            raise TypeError(f'{cls.__qualname__} has an InitVar: not a record `replace` can copy')
        names.append(f.name)
        (init if f.init else no_init).append(f.name)
    out = _FIELD_NAMES[cls] = _FieldNames(tuple(init), frozenset(no_init), tuple(names))
    return out


def field_names(cls: type) -> tuple[str, ...]:
    """The names of a dataclass's fields, in order (`dataclasses.fields`, less the Field objects)."""

    return _fields_of(cls).all


def _replace(obj: T, /, **changes: ta.Any) -> T:
    """`dataclasses.replace`: a new object of the same class, the named fields changed."""

    cls = type(obj)
    fields = _fields_of(cls)
    if fields.no_init:
        for name in changes:
            if name in fields.no_init:
                raise TypeError(f'field {name} is declared with init=False, it cannot be specified with replace()')
    for name in fields.init:
        if name not in changes:
            changes[name] = getattr(obj, name)
    return cls(**changes)


def replace_(obj: T, /, **changes: ta.Any) -> T:
    """Just `replace` but bypassing static checks for `obj` being a dataclass."""

    return _replace(obj, **changes)


globals()['replace'] = _replace


##


def shallow_astuple(o: ta.Any) -> tuple[ta.Any, ...]:
    return tuple(getattr(o, f.name) for f in fields(o))


def shallow_asdict(o: ta.Any) -> dict[str, ta.Any]:
    return {f.name: getattr(o, f.name) for f in fields(o)}


##


def is_immediate_dataclass(cls: type) -> bool:
    if not isinstance(cls, type):
        raise TypeError(cls)
    return _FIELDS in cls.__dict__


##


def _install_dataclass_fn(cls: type, fn: ta.Any, fn_name: str | None = None) -> None:
    if fn_name is None:
        fn_name = str(fn.__name__)
    setattr(cls, fn_name, fn)
    fn.__qualname__ = f'{cls.__qualname__}.{fn_name}'


##


def install_cache_hash(
        *,
        cached_hash_attr: str = '__dataclass_hash__',
) -> ta.Callable[[type[T]], type[T]]:
    def inner(cls: type[T]) -> type[T]:
        if not (isinstance(cls, type) and is_dataclass(cls)):
            raise TypeError(cls)

        # dict lookup, not attribute - an eq=True/frozen=False dataclass sets __hash__ to None in the class dict, which
        # is just as unusable here as an absent or inherited one.
        if (
                (real_hash := cls.__dict__.get('__hash__')) is None or
                real_hash is object.__hash__
        ):
            raise TypeError(cls)

        def cached_hash(self) -> int:
            try:
                return object.__getattribute__(self, cached_hash_attr)
            except AttributeError:
                object.__setattr__(self, cached_hash_attr, h := real_hash(self))
            return h

        _install_dataclass_fn(cls, cached_hash, '__hash__')

        return cls

    return inner


##


def maybe_post_init(sup: ta.Any) -> bool:
    if not isinstance(sup, super):
        raise TypeError(sup)
    try:
        fn = sup.__post_init__  # type: ignore
    except AttributeError:
        return False
    fn()
    return True


##


def dataclass_repr(
        obj: ta.Any,
        *,
        terse: bool = False,
        filter: ta.Union[  # noqa
            ta.Callable[[ta.Any, Field, ta.Any], bool],
            ta.Literal['omit_none', 'omit_falsey'],
            None,
        ] = None,
) -> str:
    if filter == 'omit_none':
        filter = lambda o, f, v: v is not None  # noqa
    elif filter == 'omit_falsey':
        filter = lambda o, f, v: bool(v)  # noqa

    lst: list[str] = [
        f'{obj.__class__.__qualname__}(',
    ]

    i = 0
    for f in fields(obj):
        if not f.repr:
            continue

        v = getattr(obj, f.name)

        if filter is not None and not filter(obj, f, v):
            continue

        if i:
            lst.append(', ')
        i += 1

        if not terse:
            lst.append(f.name)
            lst.append('=')

        lst.append(repr(v))

    lst.append(')')

    return ''.join(lst)


def dataclass_repr_omit_none(obj: ta.Any) -> str:
    return dataclass_repr(obj, filter='omit_none')


def dataclass_repr_omit_falsey(obj: ta.Any) -> str:
    return dataclass_repr(obj, filter='omit_falsey')


def install_repr(
        *,
        terse: bool = False,
        filter: ta.Union[  # noqa
            ta.Callable[[ta.Any, Field, ta.Any], bool],
            ta.Literal['omit_none', 'omit_falsey'],
            None,
        ] = None,
) -> ta.Callable[[type[T]], type[T]]:
    def inner(cls: type[T]) -> type[T]:
        if not (isinstance(cls, type) and is_dataclass(cls)):
            raise TypeError(cls)

        def repr_impl(self) -> str:
            return dataclass_repr(
                self,
                terse=terse,
                filter=filter,
            )

        _install_dataclass_fn(cls, repr_impl, '__repr__')

        return cls

    return inner


##


def dataclass_descriptor_method(*bind_attrs: str, bind_owner: bool = False) -> ta.Callable:
    if not bind_attrs:
        def __get__(self, instance, owner=None):  # noqa
            return self

    elif bind_owner:
        def __get__(self, instance, owner=None):  # noqa
            # Guaranteed to return a new instance even with no attrs
            return replace(self, **{
                a: v.__get__(instance, owner) if (v := getattr(self, a)) is not None else None
                for a in bind_attrs
            })

    else:
        def __get__(self, instance, owner=None):  # noqa
            if instance is None:
                return self

            # Guaranteed to return a new instance even with no attrs
            return replace(self, **{
                a: v.__get__(instance, owner) if (v := getattr(self, a)) is not None else None
                for a in bind_attrs
            })

    return __get__


##


@dataclass()
class DataclassFieldRequiredError(Exception):
    name: str


def dataclass_field_required(name: str) -> ta.Callable[[], ta.Any]:
    def inner() -> ta.NoReturn:
        raise DataclassFieldRequiredError(name)
    return inner
