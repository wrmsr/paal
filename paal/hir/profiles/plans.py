"""
Where an attribute of a type is to be found, as a compile asks: the runtime's plans (paal._rt) and the planners every
engine shares (paal.sites), which read the type as it is now and give the version it is that at - the guard a typed
read stands behind.
"""
import types
import typing as ta

from ... import _rt
from ...sites.attributes import class_member
from ...sites.attributes import instance_method
from ...sites.caches import BuiltinCall
from ...sites.caches import CCall
from ...sites.caches import GlobalCacheCells
from ...sites.caches import KnownCall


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
    """What a type has of a name, which no instance shadows: a function, a C method."""

    member: object
    version: int
    # an ordinary class's instances can gain an attribute of the name: none has while the class's shared keys are at
    # this version and the instance's values are inline (`valid_offset`). 0 for a type whose instances have no dict.
    keys_version: int
    valid_offset: int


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


def plan_method(cls: type, name: str) -> MethodPlan | None:
    planned = instance_method(cls, name)
    if planned is None:
        return None
    entry, member = planned
    return MethodPlan(member, entry.version, entry.keys_version, entry.valid_offset)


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
    planned = _rt.plan_class_value(cls, name)
    if planned is None:
        return None
    version, keys_version, valid_offset, value = planned
    return ClassValuePlan(value, version, keys_version, valid_offset)


class PropertyPlan(ta.NamedTuple):
    """
    A property a type has under a name, read off an instance: its getter - a plain function - called with the
    instance (CPython's LOAD_ATTR_PROPERTY). The type's version pins it: a property is a data descriptor, which
    no instance shadows, and its getter cannot be assigned.
    """

    getter: ta.Any  # (the function: typed so, a checker reads the field as a method of the record)
    version: int


def plan_property(cls: type, name: str) -> PropertyPlan | None:
    found: object = None
    for k in cls.__mro__:
        d = k.__dict__
        # (a class that answers attribute reads itself - or again, after an AttributeError - is not read this way)
        if k is not object and ('__getattribute__' in d or '__getattr__' in d):
            return None
        if found is None and name in d:
            found = d[name]
    if type(found) is not property:
        return None
    getter = found.fget
    if type(getter) is not types.FunctionType:
        return None
    version = _rt.type_version(cls)
    if not version:
        return None
    return PropertyPlan(getter, version)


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


##


class CallPlans(ta.NamedTuple):
    """
    What the planners every engine shares (paal.sites.calls) made of a function's CALLs, by the instruction's
    offset: the sites that settled on one function, on a C callable, on a builtin whose work is one step. `others`:
    the CALLs under a plan this engine has no instruction of its own for yet - a body the built-in tier splices, a
    record built in place - which stay the bytecode instructions they are.
    """

    known: ta.Mapping[int, KnownCall]
    c: ta.Mapping[int, CCall]
    builtin: ta.Mapping[int, BuiltinCall]
    others: frozenset[int]
    # a CALL none of the plans here covers - a builtin of a kind with no instruction, more arguments than a C call
    # is made with - is a plain call of the graph's (True), not the bytecode instruction left as it is (docs/82)
    plain: bool = False
    # the CALLs whose callable stayed an instance of one type whose `__call__` - found on the type, as the
    # interpreter finds a special method - is a plain function (paal.sites.calls.plan_dunder_calls): the type, its
    # version, the function
    dunder: ta.Mapping[int, tuple[type, int, types.FunctionType]] = {}


NO_CALL_PLANS = CallPlans({}, {}, {}, frozenset())
# ... where nothing was planned at all: every CALL a plain call of the graph's
PLAIN_CALLS = CallPlans({}, {}, {}, frozenset(), plain=True)


class SitePlans(ta.NamedTuple):
    """
    What is planned of a function's instructions before it is lifted (runtime.compiling.plan_sites), and kept with
    the code made from it: its calls, and what its global reads go through - the cells (paal.sites.caches), the
    form each read was found in, and the one pair of globals and builtins dicts the code is compiled for, by
    address, where the runtime found one (docs/55: the cells are then read by their watched word, behind a check
    at entry that the frame runs with that pair). `keepalive`: what the plans name by address.
    """

    calls: CallPlans
    global_cells: GlobalCacheCells | None
    global_forms: ta.Mapping[int, str]
    watch_dicts: tuple[int, int] | None
    keepalive: tuple[object, ...]
