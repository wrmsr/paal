import typing as ta

from ... import dataclasses as dc
from ... import reflect as rfl
from .configs import ConfigsGetter
from .configs import UniqueConfig


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class ReflectOverride(UniqueConfig):
    """
    Substitutes the registered runtime object with `obj` wherever it occurs in an annotation being reflected. Overrides
    must be registered before first reflection through their config registry - the runtime's mirror bakes them in.
    """

    obj: ta.Any


def get_rty_config_key(rty: rfl.Type) -> ta.Any | None:
    if (obj := rfl.get_runtime_object_or_none(rty)) is not None:
        return obj

    if isinstance(rty, rfl.TypeAliasType) and (alias := rty.alias) is not None:
        return alias.runtime_object

    return None


def make_context_mirror(configs: ConfigsGetter) -> rfl.Mirror:
    def substitutor(obj: object) -> object | None:
        try:
            cvs = configs(obj)
        except TypeError:
            return None

        if (ovr := cvs.get(ReflectOverride)) is not None:
            return ovr.obj

        return None

    return rfl.MirrorImpl(
        type_reflect_substitutor=substitutor,
    )
