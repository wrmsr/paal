# ruff: noqa: SLF001
import typing as ta

from .errors import ReflectionTypeError
from .errors import UnsupportedTypeOperationError
from .substitute import SubstitutionKey
from .substitute import SubstitutionMap
from .substitute import substitute_type
from .symbols import TypeInfo
from .types import Instance
from .types import Type
from .types import TypeVarLikeType


##


class TypeVarEnvFilter(ta.Protocol):
    def __call__(self, owner: Type, param: TypeVarLikeType, arg: Type) -> Type: ...


def _map_instance_to_base(
        left: Instance,
        right_info: TypeInfo,
        seen: set[TypeInfo],
        *,
        env_filter: TypeVarEnvFilter | None = None,
) -> Instance | None:
    if not left._type._bases:
        return None

    if left._type in seen:
        return None
    seen.add(left._type)

    if len(left._args) != len(left._type._type_vars):
        raise UnsupportedTypeOperationError(f'Cannot map generic base with mismatched args: {left!r}')

    env: dict[SubstitutionKey, Type] = {}
    for type_var, arg in zip(left._type._type_vars, left._args):
        if env_filter is not None:
            arg = env_filter(left, type_var, arg)
        env[type_var] = arg
        env[type_var._id] = arg

    for base in left._type._bases:
        expanded = substitute_type(base, env)
        if not isinstance(expanded, Instance):
            raise UnsupportedTypeOperationError(f'Non-instance base is not implemented: {base!r}')
        if expanded._type is right_info:
            return expanded
        mapped = _map_instance_to_base(
            expanded,
            right_info,
            seen,
            env_filter=env_filter,
        )
        if mapped is not None:
            return mapped

    return None


def get_base_instance(
        left: Instance,
        right_info: TypeInfo,
        *,
        env_filter: TypeVarEnvFilter | None = None,
) -> Instance | None:
    if left._type is right_info:
        return left

    if right_info not in left._type._mro:
        return None

    mapped = _map_instance_to_base(
        left,
        right_info,
        set(),
        env_filter=env_filter,
    )
    if mapped is not None:
        return mapped

    if right_info._type_vars:
        raise UnsupportedTypeOperationError(
            f'Generic base instance mapping is not implemented: {left!r} -> {right_info._fullname}',
        )

    return Instance(right_info, ())


def get_base_instance_or_none(left: Instance, right_info: TypeInfo) -> Instance | None:
    try:
        return get_base_instance(left, right_info)
    except UnsupportedTypeOperationError:
        return None


def get_base_args(left: Instance, right_info: TypeInfo) -> ta.Sequence[Type] | None:
    base = get_base_instance(left, right_info)
    if base is None:
        return None
    return base._args


def get_base_args_or_none(left: Instance, right_info: TypeInfo) -> ta.Sequence[Type] | None:
    base = get_base_instance_or_none(left, right_info)
    if base is None:
        return None
    return base._args


##


@ta.final
class MroEntry:
    __slots__ = (
        '_info',
        '_instance',
        '_args',
    )

    def __init__(self, instance: Instance) -> None:
        super().__init__()

        self._info = instance._type
        self._instance = instance
        self._args = instance._args

    @property
    def info(self) -> TypeInfo:
        return self._info

    @property
    def instance(self) -> Instance:
        return self._instance

    @property
    def args(self) -> tuple[Type, ...]:
        return self._args

    def get_substitution_map(self) -> SubstitutionMap:
        owner_type_vars = self._info._type_vars
        if not owner_type_vars:
            return {}

        if len(owner_type_vars) != len(self._args):
            raise UnsupportedTypeOperationError(
                f'Cannot build mro substitution map with mismatched mro owner args: {self._instance!r}',
            )

        return dict(zip(owner_type_vars, self._args))

    def substitute_type(self, raw_type: Type) -> Type:
        subst_map = self.get_substitution_map()
        if not subst_map:
            return raw_type

        return substitute_type(raw_type, subst_map)


@ta.final
class Mro(ta.Sequence[MroEntry]):
    __slots__ = (
        '_seq',
        '_by_info',
    )

    def __init__(self, entries: ta.Iterable[MroEntry]) -> None:
        super().__init__()

        self._seq = tuple(entries)
        self._by_info = {entry._info: entry for entry in self._seq}

    def __len__(self) -> int:
        return len(self._seq)

    def __iter__(self) -> ta.Iterator[MroEntry]:
        return iter(self._seq)

    def __contains__(self, entry: object) -> bool:
        return entry in self._seq

    @ta.overload
    def __getitem__(self, index: int, /) -> MroEntry: ...

    @ta.overload
    def __getitem__(self, index: slice, /) -> ta.Sequence[MroEntry]: ...

    def __getitem__(self, index, /):
        return self._seq[index]

    @property
    def by_info(self) -> ta.Mapping[TypeInfo, MroEntry]:
        return self._by_info


def get_mro_instances(
        left: Instance,
        *,
        env_filter: TypeVarEnvFilter | None = None,
) -> list[Instance]:
    instances: list[Instance] = []

    for info in left._type._mro:
        instance = get_base_instance(left, info, env_filter=env_filter)
        if instance is None:
            raise UnsupportedTypeOperationError(f'MRO entry is not mappable: {left!r} -> {info._fullname}')
        instances.append(instance)

    return instances


def get_mro_instances_or_none(left: Instance) -> list[Instance] | None:
    try:
        return get_mro_instances(left)
    except UnsupportedTypeOperationError:
        return None


def get_mro_entries(left: Instance) -> list[MroEntry]:
    return [
        MroEntry(instance)
        for instance in get_mro_instances(left)
    ]


def get_mro_entries_or_none(left: Instance) -> list[MroEntry] | None:
    instances = get_mro_instances_or_none(left)
    if instances is None:
        return None
    return [
        MroEntry(instance)
        for instance in instances
    ]


def get_mro(left: Type) -> Mro:
    if not isinstance(left, Instance):
        raise ReflectionTypeError(f'Unsupported MRO source: {left!r}')
    return Mro(get_mro_entries(left))
