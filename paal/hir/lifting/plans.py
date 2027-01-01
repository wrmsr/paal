"""
Where an attribute of a type is to be found, as a compile asks: the runtime's plans (paal._rt) and the planners every
engine shares (paal.sites), which read the type as it is now and give the version it is that at - the guard a typed
read stands behind.
"""
import enum
import re
import sys
import types
import typing as ta

from ... import _rt
from ...clean import EMPTY_DICT
from ...clean import adopt_clean_if_adoptable
from ...clean import clone_clean
from ...sites.attributes import class_member
from ...sites.attributes import instance_method
from ...sites.caches import BuiltinCall
from ...sites.caches import CCall
from ...sites.caches import KnownCall
from ...sites.caches import RecordCtor
from ...utils import dataclasses as dc


##


class FieldPlan(ta.NamedTuple):
    """An instance's own value of a name: at `offset` in the object, the type being at `version`."""

    version: int
    offset: int
    valid_offset: int  # where the object says its inline values are still its values; 0 for a __slots__ member

    # The class has something of the name too, which the instance's value shadows - a dataclass field's default.
    # `default` is that; `default_version`, where its type is one that can change, is the version to hold that type
    # to (given a `__set__` it would win over the instance's value); `fallback`: it is a plain value, which an
    # instance that never set its own reads.
    has_default: bool = False
    default: ta.Any = None
    default_version: int = 0
    fallback: bool = False

    # a NamedTuple's field: the item it is (the offsets mean nothing); -1 otherwise
    tuple_index: int = -1


class MethodPlan(ta.NamedTuple):
    """What a type has of a name, which no instance shadows: a function, a C method, or a classmethod."""

    member: object
    version: int
    # an ordinary class's instances can gain an attribute of the name: none has while the class's shared keys are at
    # this version and the instance's values are inline (`valid_offset`). 0 for a type whose instances have no dict.
    keys_version: int
    valid_offset: int
    bound_cls: type | None = None  # non-None for @classmethod called on an instance: receiver is `bound_cls`


class ClassMemberPlan(ta.NamedTuple):
    """
    What a class - the owner being the class itself - has of a name, for a call: `Config.make(x)`. `bound`: a
    classmethod's function, called with the class; otherwise a function, a staticmethod's function, a nested class
    or a C method as the class hands it back, called with what follows.
    """

    member: object
    version: int       # the class's own
    meta_version: int  # its metaclass's, where that is not `type`; else 0
    bound: bool


class ClassAttrPlan(ta.NamedTuple):
    """What a class - the owner being the class itself - has of a name, read: `Color.RED`."""

    value: object
    version: int        # the class's own
    meta_version: int   # its metaclass's, where that can change; else 0
    value_version: int  # the value's type's, where that can change (given a `__get__`, the read is another's); else 0


class ClassValuePlan(ta.NamedTuple):
    """A plain value a class has of a name, read through an instance that has none of its own: `self.LIMIT`."""

    value: object
    version: int
    keys_version: int  # as a MethodPlan's: no instance has gained the name
    valid_offset: int
    value_version: int = 0  # non-zero when value's type is mutable (guard it does not gain __get__/__set__)


class GetSetPlan(ta.NamedTuple):
    """A pure, infallible C `getset_descriptor` read (`getter(owner, closure)`) behind the type's version."""

    version: int
    getter_addr: int
    closure_addr: int


class MemberPlan(ta.NamedTuple):
    """A primitive C `PyMemberDef` scalar field (`i8`..`u64`, `f32`, `f64`, `bool`) at `offset`."""

    version: int
    offset: int
    kind: str


_PURE_GETSETS: frozenset[tuple[type, str]] = frozenset({
    (re.Match, 'lastindex'),
    (re.Match, 'lastgroup'),
})

# Pure, infallible C `getset_descriptor` attributes on lazily imported stdlib C extension types (matched via
# `sys.modules` without eagerly importing the module).
_ASYNCIO_FUTURE_GETSETS: frozenset[str] = frozenset({
    '_source_traceback',
    '_state',
    '_loop',
    '_log_traceback',
    '_asyncio_future_blocking',
})
_ASYNCIO_TASK_GETSETS: frozenset[str] = _ASYNCIO_FUTURE_GETSETS | frozenset({
    '_must_cancel',
    '_log_destroy_pending',
})


def _is_pure_getset(cls: type, name: str) -> bool:
    if (cls, name) in _PURE_GETSETS:
        return True
    mod = sys.modules.get('_asyncio')
    if mod is not None:
        if cls is getattr(mod, 'Future', None):
            return name in _ASYNCIO_FUTURE_GETSETS
        if cls is getattr(mod, 'Task', None):
            return name in _ASYNCIO_TASK_GETSETS

    return False


def plan_getset(cls: type, name: str) -> GetSetPlan | None:
    if not _is_pure_getset(cls, name):
        return None
    planned = _rt.plan_getset_attr(cls, name)
    return GetSetPlan(*planned) if planned is not None else None


def plan_member(cls: type, name: str) -> MemberPlan | None:
    planned = _rt.plan_member_attr(cls, name)
    if planned is None:
        return None
    return MemberPlan(planned[0], planned[1], sys.intern(planned[2]))


def plan_member_store(cls: type, name: str, via_object_setattr: bool = False) -> MemberPlan | None:
    planned = _rt.plan_member_store(cls, name, via_object_setattr)
    if planned is None:
        return None
    return MemberPlan(planned[0], planned[1], sys.intern(planned[2]))


def plan_field(cls: type, name: str) -> FieldPlan | None:
    planned = _rt.plan_instance_attr(cls, name)
    if planned is not None:
        if len(planned) == 3:
            return FieldPlan(*planned)
        version, offset, valid_offset, default, default_version, fallback = planned
        return FieldPlan(version, offset, valid_offset, True, default, default_version, bool(fallback))

    slot = _rt.plan_slot_attr(cls, name)
    if slot is not None:
        return FieldPlan(slot[0], slot[1], 0)
    item = _rt.plan_tuple_field(cls, name)
    if item is not None:
        return FieldPlan(item[0], 0, 0, tuple_index=item[1])
    return None


def plan_own_value(cls: type, name: str) -> FieldPlan | None:
    """
    `obj.__dict__[name]` for an `obj` that is exactly a `cls`: the instance's own value of the name, whatever the
    class has of it (a property that shadows its field reads the field so). Its place, as a field's.
    """

    planned = _rt.plan_own_value(cls, name)
    return FieldPlan(*planned) if planned is not None else None


def plan_method(cls: type, name: str) -> MethodPlan | None:
    planned = instance_method(cls, name)
    if planned is not None:
        entry, member = planned
        return MethodPlan(member, entry.version, entry.keys_version, entry.valid_offset)

    cm = _rt.plan_instance_method(cls, name, True)
    if cm is not None and len(cm) == 5 and cm[4]:
        member, version, keys_version, valid_offset, _ = cm
        return MethodPlan(member, version, keys_version, valid_offset, bound_cls=cls)

    return None


class LazyDictMethodPlan(ta.NamedTuple):
    """
    A method of a type whose instances have a dict made on first use - a C type with a dict slot: `io.StringIO`.
    What a read of the name finds is the type's method for as long as the instance has no dict yet: the word at
    `dict_offset` in it is nothing (CPython's LOAD_ATTR_METHOD_LAZY_DICT).
    """

    member: object
    version: int
    dict_offset: int


_TYPE_LAYOUT = _rt.get_type_layout()
_MANAGED_DICT = _TYPE_LAYOUT['managed_dict_flag']
_INLINE_VALUES = _TYPE_LAYOUT['inline_values_flag']
_MANAGED_DICT_OFFSET = _TYPE_LAYOUT['managed_dict_offset']


def plan_method_behind_dict(cls: type, name: str) -> LazyDictMethodPlan | None:
    flags = cls.__flags__
    if (flags & _MANAGED_DICT) and not (flags & _INLINE_VALUES):
        offset = _MANAGED_DICT_OFFSET
    else:
        offset = getattr(cls, '__dictoffset__', 0)
        if offset <= 0 or (flags & _MANAGED_DICT):
            return None

    if not _rt.has_generic_getattr(cls):
        return None
    member = next((k.__dict__[name] for k in cls.__mro__ if name in k.__dict__), None)
    if type(member) is not types.FunctionType and type(member) is not types.MethodDescriptorType:
        return None  # (a data descriptor, a classmethod, a slot wrapper: not a plain method call)
    version = _rt.type_version(cls)
    if not version:
        return None
    return LazyDictMethodPlan(member, version, offset)


def plan_class_member(cls: type, name: str) -> ClassMemberPlan | None:
    planned = class_member(cls, name)
    if planned is None:
        return None
    entry, member = planned
    return ClassMemberPlan(member, entry.version, entry.keys_version, entry.class_receiver == 1)


def plan_class_attr(cls: type, name: str) -> ClassAttrPlan | None:
    planned = _rt.plan_class_attr(cls, name)
    if planned is None:
        return None
    version, meta_version, value, value_version = planned
    return ClassAttrPlan(value, version, meta_version, value_version)


def plan_class_value(cls: type, name: str) -> ClassValuePlan | None:
    planned = _rt.plan_class_value(cls, name, True)
    if planned is None:
        return None
    version, keys_version, valid_offset, value, value_version = planned
    return ClassValuePlan(value, version, keys_version, valid_offset, value_version)


class PropertySetterPlan(ta.NamedTuple):
    """A property setter a type has under a name, written on an instance: `prop.fset(owner, value)`."""

    setter: ta.Any
    version: int


def plan_property_setter(cls: type, name: str) -> PropertySetterPlan | None:
    found: object = None
    for k in cls.__mro__:
        d = k.__dict__
        if k is not object and '__setattr__' in d:
            return None
        if found is None and name in d:
            found = d[name]

    if type(found) is not property:
        return None
    setter = found.fset
    if type(setter) is not types.FunctionType:
        return None
    version = _rt.type_version(cls)
    if not version:
        return None
    return PropertySetterPlan(setter, version)


_ENUM_PROP_GET = enum.property.__get__
_HEAPTYPE = 1 << 9
_OBJECT_CLASS_DESCR = object.__dict__['__class__']


def uses_object_class(cls: type) -> bool:
    """Whether `obj.__class__` on an exact instance of `cls` resolves directly to `object.__class__` (i.e. `cls`)."""

    for k in cls.__mro__:
        d = k.__dict__
        if k is not object and ('__getattribute__' in d or '__getattr__' in d):
            return False
        if '__class__' in d:
            return d['__class__'] is _OBJECT_CLASS_DESCR

    return False


class SpecialMethodPlan(ta.NamedTuple):
    """What a type has of a special method (`LOAD_SPECIAL`: `__enter__`/`__exit__`/`__aenter__`/`__aexit__`)."""

    member: object
    version: int
    receiver: str  # 'self' (method descriptor), 'class' (classmethod), or 'null' (staticmethod)


def plan_special_method(cls: type, name: str) -> SpecialMethodPlan | None:
    found = next((k.__dict__[name] for k in cls.__mro__ if name in k.__dict__), None)
    if found is None:
        return None
    ft = type(found)
    if ft is types.FunctionType or ft is types.MethodDescriptorType or ft is types.WrapperDescriptorType:
        member: object = found
        receiver = 'self'

    elif ft is classmethod and (
            (fft := type(found.__func__)) is types.FunctionType or
            fft is types.MethodDescriptorType or
            fft is types.BuiltinFunctionType
    ):
        member = found.__func__
        receiver = 'class'

    elif ft is staticmethod:
        member = found.__func__
        receiver = 'null'

    else:
        return None

    version = _rt.type_version(cls)
    if not version:
        return None
    return SpecialMethodPlan(member, version, receiver)


class DunderMethodPlan(ta.NamedTuple):
    """A Python dunder method (e.g. `__getitem__`) on a heap class: `func(self, ...)` behind the type's version."""

    func: ta.Any
    version: int


def exact_plain_params(code: types.CodeType, nargs: int) -> bool:
    """Whether `code` is a plain non-generator function taking exactly `nargs` positional parameters."""

    return (
        (code.co_flags & 0x0D) == 0x01 and
        not (code.co_flags & 0x3A0) and
        code.co_argcount == nargs and
        not code.co_kwonlyargcount
    )


def plan_dunder_method(cls: type, name: str) -> DunderMethodPlan | None:
    if not (cls.__flags__ & _HEAPTYPE):
        return None
    found = next((k.__dict__[name] for k in cls.__mro__ if name in k.__dict__), None)
    if type(found) is not types.FunctionType:
        return None
    version = _rt.type_version(cls)
    if not version:
        return None
    return DunderMethodPlan(found, version)


class PropertyPlan(ta.NamedTuple):
    """
    A property a type has under a name, read off an instance: its getter - a plain function - called with the
    instance (CPython's LOAD_ATTR_PROPERTY). The type's version pins it: a property is a data descriptor, which
    no instance shadows, and its getter cannot be assigned. Also supports `enum.property` (guarded by `enum.property`
    version and `fget` identity).
    """

    getter: ta.Any  # (the function: typed so, a checker reads the field as a method of the record)
    version: int
    prop_obj: object = None
    prop_version: int = 0
    fget_offset: int = 0
    fget_valid_offset: int = 0


def plan_property(cls: type, name: str) -> PropertyPlan | None:
    found: object = None
    for k in cls.__mro__:
        d = k.__dict__
        # (a class that answers attribute reads itself - or again, after an AttributeError - is not read this way)
        if k is not object and ('__getattribute__' in d or '__getattr__' in d):
            return None
        if found is None and name in d:
            found = d[name]

    if type(found) is property:
        getter = found.fget
        if type(getter) is not types.FunctionType:
            return None
        version = _rt.type_version(cls)
        if not version:
            return None
        return PropertyPlan(getter, version)

    if type(found) is enum.property and enum.property.__get__ is _ENUM_PROP_GET:
        getter = getattr(found, 'fget', None)
        if type(getter) is not types.FunctionType:
            return None
        fget_plan = _rt.plan_instance_attr(enum.property, 'fget')
        if fget_plan is None or len(fget_plan) != 3:
            return None
        version = _rt.type_version(cls)
        if not version:
            return None
        prop_ver, fget_off, fget_valid = fget_plan
        return PropertyPlan(getter, version, found, prop_ver, fget_off, fget_valid)

    return None


class SuperPlan(ta.NamedTuple):
    """
    What `super().name` finds, in a method whose self is of one type: the class the method is defined on - what
    `super()` names - and the first `name` after that class in the type's MRO, which holds for as long as the type
    is at `version` (a change to any class of the MRO moves it).
    """

    owner: type
    version: int
    found: object


# Py_TPFLAGS_METHOD_DESCRIPTOR: what a method-form read pushes beside its self - a function, a slot wrapper, a C
# method
_METHOD_DESCRIPTOR = 1 << 17


class SuperAttrPlan(ta.NamedTuple):
    """
    Non-method `super().name` or `super(Owner, self).name` resolved past `owner` in `cls.__mro__`:
    either a `@property` (`getter` is a Python `FunctionType`, or `enum.property` with `prop_obj` guarded)
    or a plain non-descriptor class constant (`getter` is None, `found` is the constant value).
    """

    owner: type
    version: int
    found: object
    getter: ta.Any = None


def _owns_code(val: object, code: types.CodeType) -> bool:
    if type(val) is types.FunctionType:
        return val.__code__ is code
    if type(val) is property:
        return any(type(f) is types.FunctionType and f.__code__ is code for f in (val.fget, val.fset, val.fdel))
    if type(val) is classmethod or type(val) is staticmethod:
        f = val.__func__
        return type(f) is types.FunctionType and f.__code__ is code
    return False


def _super_owner(cls: type, code: types.CodeType, explicit_owner: type | None) -> type | None:
    mro = cls.__mro__
    if explicit_owner is not None:
        return explicit_owner if explicit_owner in mro else None
    return next((k for k in mro if any(_owns_code(v, code) for v in k.__dict__.copy().values())), None)


def plan_super_for_owner(cls: type, owner: type, name: str) -> SuperPlan | None:
    """Resolve method-form `super(owner, self).name` for exact receiver type `cls`."""

    if issubclass(cls, type) or name == '__class__':
        return None
    mro = cls.__mro__
    if owner not in mro:
        return None
    found = next((k.__dict__[name] for k in mro[mro.index(owner) + 1:] if name in k.__dict__), None)
    if found is None or not (type(found).__flags__ & _METHOD_DESCRIPTOR):
        return None
    version = _rt.type_version(cls)
    if not version:
        return None
    return SuperPlan(owner, version, found)


def plan_super(
        cls: type,
        code: types.CodeType,
        name: str,
        *,
        explicit_owner: type | None = None,
) -> SuperPlan | None:
    """
    The method-form `super().name` or `super(Owner, self).name` for a self that is exactly a `cls`
    (CPython's LOAD_SUPER_ATTR_METHOD, with its lookup done now: paal.sites.attributes.plan_super_attrs' terms).
    """

    if issubclass(cls, type):
        return None
    owner = _super_owner(cls, code, explicit_owner)
    if owner is None:
        return None
    return plan_super_for_owner(cls, owner, name)


def plan_super_attr_for_owner(cls: type, owner: type, name: str) -> SuperAttrPlan | None:
    """Resolve non-method `super(owner, self).name` for exact receiver type `cls`."""

    if issubclass(cls, type) or name == '__class__':
        return None
    mro = cls.__mro__
    if owner not in mro:
        return None
    found = next((k.__dict__[name] for k in mro[mro.index(owner) + 1:] if name in k.__dict__), None)
    if found is None:
        return None
    version = _rt.type_version(cls)
    if not version:
        return None
    if type(found) is property:
        getter = found.fget
        if type(getter) is not types.FunctionType:
            return None
        return SuperAttrPlan(owner, version, found, getter=getter)
    if not hasattr(type(found), '__get__'):
        return SuperAttrPlan(owner, version, found)
    return None


def plan_super_attr(
        cls: type,
        code: types.CodeType,
        name: str,
        *,
        explicit_owner: type | None = None,
) -> SuperAttrPlan | None:
    """
    Non-method `super().name` or `super(Owner, self).name` for a `self` of exact type `cls`:
    resolves a `@property` (with Python `fget`) or plain non-descriptor class constant past `owner` in `cls.__mro__`.
    """

    if issubclass(cls, type):
        return None
    owner = _super_owner(cls, code, explicit_owner)
    if owner is None:
        return None
    return plan_super_attr_for_owner(cls, owner, name)


class StorePlan(ta.NamedTuple):
    """Where a store of a name into an instance goes: its inline value, or its __slots__ member (`slot`)."""

    slot: bool
    version: int
    offset: int


class DeletePlan(ta.NamedTuple):
    """An instance's own value of a name, to delete: as a FieldPlan's, with nothing of the name on the class."""

    version: int
    offset: int
    valid_offset: int


def plan_store(cls: type, name: str) -> StorePlan | None:
    planned = _rt.plan_store_attr(cls, name)
    if planned is None:
        return None
    kind, version, offset = planned
    return StorePlan(kind == 'slot', version, offset)


def plan_delete(cls: type, name: str) -> DeletePlan | None:
    # (the generic setattr, the name in no class of the MRO, the value among the inline ones: the read's plan and
    # the store's agree on where)
    read = _rt.plan_instance_attr(cls, name)
    store = _rt.plan_store_attr(cls, name)
    if read is None or len(read) != 3 or store is None or store[0] != 'values' or (store[1], store[2]) != read[:2]:
        return None
    return DeletePlan(*read)


def plan_delete_via_object(cls: type, name: str) -> DeletePlan | None:
    """`object.__delattr__(obj, name)` for an inline-values instance (including frozen classes)."""

    read = _rt.plan_instance_attr(cls, name)
    store = _rt.plan_field_store(cls, name, True)
    if read is None or len(read) != 3 or store is None or store[0] != 'values' or (store[1], store[2]) != read[:2]:
        return None
    return DeletePlan(*read)


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(default_repr_fn='short')
class CallPlans:
    """
    What the planners every engine shares (paal.sites.calls) made of a function's CALLs, by the instruction's
    offset: the sites that settled on one function, on a C callable, on a builtin whose work is one step, on an
    instance whose type's `__call__` is a plain function. A CALL none of them covers is a plain call of the
    graph's (ops.Call).
    """

    known: ta.Mapping[int, KnownCall]
    c: ta.Mapping[int, CCall]
    builtin: ta.Mapping[int, BuiltinCall]
    # the CALLs whose callable stayed an instance of one type whose `__call__` - found on the type, as the
    # interpreter finds a special method - is a plain function (paal.sites.calls.plan_dunder_calls): the type, its
    # version, the function
    dunder: ta.Mapping[int, tuple[type, int, types.FunctionType]] = frozendict()
    # the CALLs whose callable stayed one NamedTuple class, called with exactly its fields
    # (paal.sites.records.plan_record_ctors): the plan, and the address of the cell the runtime's check of the
    # class's `__new__` goes through
    records: ta.Mapping[int, tuple[RecordCtor, int]] = frozendict()

    def adopt_clean(self) -> CallPlans:
        if not (self.known or self.c or self.builtin or self.dunder or self.records):
            return NO_CALL_PLANS
        return CallPlans(
            clone_clean(self.known),
            clone_clean(self.c),
            clone_clean(self.builtin),
            clone_clean(self.dunder),
            clone_clean(self.records),
        )


NO_CALL_PLANS = CallPlans(EMPTY_DICT, EMPTY_DICT, EMPTY_DICT, EMPTY_DICT, EMPTY_DICT)


@dc.dataclass(frozen=True, slots=True)
class SitePlans:
    """
    What is planned of a function's instructions before it is lifted (runtime.compiling.plan_sites), and kept with
    the code made from it: its calls, and the one pair of globals and builtins dicts the code is compiled for, by
    address, where the runtime found one (docs/55: a global the code reads is then a constant behind a watched
    word, and the entry checks that the frame runs with that pair). `keepalive`: what the plans name by address.
    """

    calls: CallPlans = dc.field() | dc.field_options(repr_fn='short')
    watch_dicts: tuple[int, int] | None = dc.field() | dc.field_options(repr_fn='or_none')
    keepalive: ta.Sequence[object] = dc.field() | dc.field_options(repr_fn='short')

    def adopt_clean(self) -> SitePlans:
        cp = self.calls
        if not (
            cp.known or
            cp.c or
            cp.builtin or
            cp.dunder or
            cp.records or
            self.watch_dicts or
            self.keepalive
        ):
            return NO_SITE_PLANS
        wd = self.watch_dicts
        clean_wd = (
            (
                (wd[0] + 1) - 1 if wd[0] > 256 else
                wd[0], (wd[1] + 1) - 1 if wd[1] > 256 else
                wd[1],
            )
            if wd is not None else None
        )
        return SitePlans(
            clone_clean(cp),
            clean_wd,
            tuple(
                adopt_clean_if_adoptable(x)
                for x in self.keepalive
            ) if self.keepalive else (),
        )


NO_SITE_PLANS = SitePlans(NO_CALL_PLANS, None, ())
