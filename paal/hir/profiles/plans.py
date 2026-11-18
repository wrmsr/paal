"""
Where an attribute of a type is to be found, as a compile asks: the runtime's plans (paal._rt), which read the type
as it is now and give the version it is that at - the guard a typed read stands behind.
"""
import typing as ta

from ... import _rt
from ...baseline.codegen import _resolve_method


##


_TYPE = _rt.get_type_layout()


class FieldPlan(ta.NamedTuple):
    """An instance's own value of a name: at `offset` in the object, the type being at `version`."""

    version: int
    offset: int
    valid_offset: int  # where the object says its inline values are still its values; 0 for a __slots__ member


class MethodPlan(ta.NamedTuple):
    """What a type has of a name, which no instance shadows: a function, a C method."""

    member: object
    version: int
    # an ordinary class's instances can gain an attribute of the name: none has while the class's shared keys are at
    # this version and the instance's values are inline (`valid_offset`). 0 for a type whose instances have no dict.
    keys_version: int
    valid_offset: int


def plan_field(cls: type, name: str) -> FieldPlan | None:
    planned = _rt.plan_instance_attr(cls, name)
    if planned is not None:
        if len(planned) != 3:
            return None  # (a class default behind the instance value: the built-in engine's, docs/52 - not yet here)
        return FieldPlan(*planned)
    slot = _rt.plan_slot_attr(cls, name)
    if slot is not None:
        return FieldPlan(slot[0], slot[1], 0)
    return None


def plan_method(cls: type, name: str) -> MethodPlan | None:
    resolved = _resolve_method(cls, name, _TYPE['version_offset'], _TYPE['managed_dict_flag'])
    if resolved is not None:
        return MethodPlan(resolved[0], resolved[1], 0, 0)
    planned = _rt.plan_instance_method(cls, name)
    if planned is not None:
        return MethodPlan(*planned)
    return None
