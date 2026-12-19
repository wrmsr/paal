# ruff: noqa: SLF001
import abc
import annotationlib
import collections.abc as cabc
import enum
import sys
import threading
import types as pytypes
import typing as ta

from .. import dataclasses as dc
from ..abstract import Abstract
from .errors import FrozenMirrorReflectionError
from .errors import ReflectionValueError
from .errors import UnreflectableTypeError
from .known import _KnownBaseArg
from .known import get_known_registry
from .symbols import ArgKind
from .symbols import TypeAlias
from .symbols import TypeInfo
from .symbols import VarianceKind
from .typeops import make_union
from .types import _ANY_TYPE
from .types import _NONE_TYPE
from .types import _UNINHABITED_TYPE
from .types import AnnotatedType
from .types import CallableType
from .types import Instance
from .types import LiteralType
from .types import LiteralValue
from .types import ParamSpecType
from .types import TupleType
from .types import Type
from .types import TypeAliasType
from .types import TypeType
from .types import TypeVarId
from .types import TypeVarLikeType
from .types import TypeVarTupleType
from .types import TypeVarType
from .types import UnboundType
from .types import UnpackType
from .types import is_literal_value
from .visitors import BoolTypeQuery
from .visitors import BoolTypeQueryMode


type UnresolvedForwardRefPolicy = ta.Literal['unbound', 'raise']


##


@dc.dataclass(frozen=True, slots=True)
class ForwardRefResolution:
    obj: str | annotationlib.ForwardRef
    name: str
    resolve: ta.Callable[[], object]


class ForwardRefResolver(ta.Protocol):
    def __call__(self, frr: ForwardRefResolution, /) -> object: ...


class TypeReflectSubstitutor(ta.Protocol):
    """
    Consulted with each runtime object about to be reflected - at every level of descent, before cache consultation. A
    non-None result is reflected in the object's stead. The result itself is not re-substituted (so self-mapping cannot
    loop), but its constituents are as they are descended into. Must be pure and stable for the lifetime of its mirror.
    """

    def __call__(self, obj: object, /) -> object | None: ...


DEFAULT_UNRESOLVED_FORWARD_REF_POLICY: ta.Final[UnresolvedForwardRefPolicy] = 'unbound'


class Mirror(Abstract):
    """TypeInfo and Type objects strictly flow out of a mirror, never into."""

    @property
    @abc.abstractmethod
    def forward_ref_resolver(self) -> ForwardRefResolver | None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def unresolved_forward_ref_policy(self) -> UnresolvedForwardRefPolicy:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def type_reflect_substitutor(self) -> TypeReflectSubstitutor | None:
        raise NotImplementedError

    @abc.abstractmethod
    def get_type_info(self, obj: type | str | ta.NewType) -> TypeInfo:
        raise NotImplementedError

    @abc.abstractmethod
    def can_reflect_type(self, obj: object) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def reflect_type(self, obj: object) -> Type:
        raise NotImplementedError


##


class _ContainsAnyTypeAlias(BoolTypeQuery):
    def __init__(self, aliases: set[TypeAlias], seen: set[TypeAlias]) -> None:
        super().__init__(BoolTypeQueryMode.ANY)

        self.aliases = aliases
        self.seen = seen

    def visit_type_alias_type(self, typ: TypeAliasType) -> bool:
        if typ.alias is None:
            return self.query_types(typ.args)

        if typ.alias in self.aliases:
            return True

        if typ.alias in self.seen:
            return False

        self.seen.add(typ.alias)
        return self.query_types([*typ.args, typ.alias._target])


def _is_none_type(obj: object) -> bool:
    return obj is None or obj is type(None)


def _is_newtype(obj: object) -> bool:
    return isinstance(obj, ta.NewType)


def _is_forward_ref(obj: object) -> bool:
    return isinstance(obj, (str, annotationlib.ForwardRef))


def _get_runtime_bases(origin: type) -> tuple[object, ...]:
    orig_bases = getattr(origin, '__orig_bases__', None)
    if orig_bases is not None:
        return tuple(
            base
            for base in orig_bases
            if base is not ta.NamedTuple
            and ta.get_origin(base) not in (ta.Generic, ta.Protocol)
        )

    bases = getattr(origin, '__bases__', ())
    return tuple(
        base
        for base in bases
        if base is not object
    )


##


@ta.final
class _MirrorState:
    def __init__(self, *, parent: _MirrorState | None = None) -> None:
        super().__init__()

        if parent is not None and not parent.is_frozen:
            raise ReflectionValueError('Mirror parent must be frozen')

        self._parent = parent
        self._is_frozen = False

        self._fullnames_by_type: dict[object, str] = {}
        self._types_by_fullname: dict[str, object] = {}
        self._infos_by_fullname: dict[str, TypeInfo] = {}

        self._type_cache: dict[object, Type] = {}
        self._prepared_infos: set[type] = set()

        self._runtime_aliases: dict[ta.TypeAliasType, TypeAlias] = {}
        self._aliases_by_fullname: dict[str, ta.TypeAliasType] = {}
        self._unresolved_aliases: set[ta.TypeAliasType] = set()

        self._namespace = f'runtime:{id(self):x}'
        self._next_type_var_id: int = parent._next_type_var_id if parent is not None else 1

        if parent is None:
            reg = get_known_registry()
            self._fullnames_by_type.update(reg.fullnames_by_type)
            self._types_by_fullname.update(reg.types_by_fullname)

    @property
    def is_frozen(self) -> bool:
        return self._is_frozen

    def check_not_frozen(self) -> None:
        if self._is_frozen:
            raise FrozenMirrorReflectionError

    def get_fullname_for_type(self, obj: object) -> str | None:
        if (fullname := self._fullnames_by_type.get(obj)) is not None:
            return fullname
        if self._parent is not None:
            return self._parent.get_fullname_for_type(obj)
        return None

    def get_type_for_fullname(self, fullname: str) -> object | None:
        if (obj := self._types_by_fullname.get(fullname)) is not None:
            return obj
        if self._parent is not None:
            return self._parent.get_type_for_fullname(fullname)
        return None

    def intern_type_fullname(self, obj: object, fullname: str) -> None:
        self.check_not_frozen()
        self._fullnames_by_type[obj] = fullname
        self._types_by_fullname[fullname] = obj

    def get_info(self, fullname: str) -> TypeInfo | None:
        if (info := self._infos_by_fullname.get(fullname)) is not None:
            return info
        if self._parent is not None:
            return self._parent.get_info(fullname)
        return None

    def put_info(self, fullname: str, info: TypeInfo) -> None:
        self.check_not_frozen()
        self._infos_by_fullname[fullname] = info

    def is_info_prepared(self, origin: type) -> bool:
        if origin in self._prepared_infos:
            return True
        if self._parent is not None:
            return self._parent.is_info_prepared(origin)
        return False

    def mark_info_prepared(self, origin: type) -> None:
        self.check_not_frozen()
        self._prepared_infos.add(origin)

    def get_cached_reflected_type(self, obj: object) -> Type | None:
        try:
            return self._type_cache[obj]
        except KeyError:
            pass
        except TypeError:
            return None
        if self._parent is not None:
            return self._parent.get_cached_reflected_type(obj)
        return None

    def cache_reflected_type(self, obj: object, typ: Type) -> None:
        self.check_not_frozen()
        try:
            self._type_cache[obj] = typ
        except TypeError:
            return

    def get_runtime_alias(self, obj: ta.TypeAliasType) -> TypeAlias | None:
        if (alias := self._runtime_aliases.get(obj)) is not None:
            return alias
        if self._parent is not None:
            return self._parent.get_runtime_alias(obj)
        return None

    def has_alias_fullname(self, fullname: str) -> bool:
        if fullname in self._aliases_by_fullname:
            return True
        if self._parent is not None:
            return self._parent.has_alias_fullname(fullname)
        return False

    def put_runtime_alias(self, obj: ta.TypeAliasType, alias: TypeAlias) -> None:
        self.check_not_frozen()
        self._runtime_aliases[obj] = alias
        self._aliases_by_fullname[alias._fullname] = obj
        self._unresolved_aliases.add(obj)

    def is_alias_unresolved(self, obj: ta.TypeAliasType) -> bool:
        return obj in self._unresolved_aliases

    def mark_alias_resolved(self, obj: ta.TypeAliasType) -> None:
        self.check_not_frozen()
        self._unresolved_aliases.discard(obj)

    def new_type_var_id(self) -> TypeVarId:
        self.check_not_frozen()
        tv_id = TypeVarId(self._next_type_var_id, namespace=self._namespace)
        self._next_type_var_id += 1
        return tv_id


class _InternalMirror:
    def __init__(
            self,
            *,
            forward_ref_resolver: ForwardRefResolver | None = None,
            unresolved_forward_ref_policy: UnresolvedForwardRefPolicy | None = None,
            type_reflect_substitutor: TypeReflectSubstitutor | None = None,
            parent_state: _MirrorState | None = None,
    ) -> None:
        super().__init__()

        if unresolved_forward_ref_policy is None:
            unresolved_forward_ref_policy = DEFAULT_UNRESOLVED_FORWARD_REF_POLICY
        elif unresolved_forward_ref_policy not in ('raise', 'unbound'):
            raise ReflectionValueError(f'Unsupported unresolved forward ref policy: {unresolved_forward_ref_policy!r}')

        self.forward_ref_resolver = forward_ref_resolver
        self.unresolved_forward_ref_policy: UnresolvedForwardRefPolicy = unresolved_forward_ref_policy
        self.type_reflect_substitutor = type_reflect_substitutor

        self._state = _MirrorState(parent=parent_state)

        # Published lock-free read caches populated only after an outermost reflection call finishes preparing all
        # reachable symbols.
        self._fast_type_cache: dict[object, Type] = {}
        self._fast_info_cache: dict[object, TypeInfo] = {}
        self._pending_types: list[tuple[object, Type]] = []
        self._pending_infos: list[tuple[object, TypeInfo]] = []

    def publish_pending(self) -> None:
        if self._pending_infos:
            for key, info in self._pending_infos:
                try:
                    self._fast_info_cache[key] = info
                except TypeError:
                    pass
            self._pending_infos.clear()

        if self._pending_types:
            for key, typ in self._pending_types:
                try:
                    self._fast_type_cache[key] = typ
                except TypeError:
                    pass
            self._pending_types.clear()

    def discard_pending_types(self) -> None:
        self._pending_types.clear()

    def freeze(self) -> None:
        if self._state.is_frozen:
            raise FrozenMirrorReflectionError

        reflector = _TypeReflector(self)
        for alias_obj in list(self._state._unresolved_aliases):
            reflector._get_type_alias_symbol(alias_obj)

        if self._state._unresolved_aliases:
            raise ReflectionValueError(f'Failed to resolve all type aliases: {self._state._unresolved_aliases!r}')

        while True:
            pending = [
                obj
                for obj in list(self._state._fullnames_by_type)
                if isinstance(obj, type) and not self._state.is_info_prepared(obj)
            ]
            if not pending:
                break
            for obj in pending:
                reflector._prepare_runtime_type_info(obj, self.get_type_info_raw(obj))

        self.publish_pending()
        self._state._is_frozen = True

    #

    def _make_dynamic_type_name_hint(self, obj: type) -> str:
        module = getattr(obj, '__module__', None)
        qualname = getattr(obj, '__qualname__', None)
        if isinstance(module, str) and module and isinstance(qualname, str) and qualname:
            return qualname if module == 'builtins' else f'{module}.{qualname}'

        name = getattr(obj, '__name__', None)
        if isinstance(name, str) and name:
            return name

        return 'type'

    def _make_dynamic_type_fullname(self, obj: type) -> str:
        return f'{self._make_dynamic_type_name_hint(obj)}@{id(obj):x}'

    def _make_newtype_fullname(self, obj: object) -> str:
        module = getattr(obj, '__module__', None)
        qualname = getattr(obj, '__qualname__', None)
        if isinstance(module, str) and module and isinstance(qualname, str) and qualname:
            return qualname if module == 'builtins' else f'{module}.{qualname}'

        name = getattr(obj, '__name__', None)
        if isinstance(name, str) and name:
            return name

        return f'NewType@{id(obj):x}'

    def _make_type_var(
            self,
            fullname: str,
            index: int,
            variance: VarianceKind,
    ) -> TypeVarType:
        object_info = self.get_type_info_raw('builtins.object')
        object_type = Instance(object_info, ())
        name = f'T{index}'
        return TypeVarType(
            name,
            f'{fullname}.{name}',
            TypeVarId(index + 1),
            object_type,
            _ANY_TYPE,
            (),
            variance,
        )

    def _make_type_info(
            self,
            fullname: str,
            *,
            runtime_object: object | None = None,
    ) -> TypeInfo:
        name = fullname.rsplit('.', 1)[-1]
        known = get_known_registry().by_fullname.get(fullname)
        arity = known.arity if known is not None and known.arity is not None else 0
        if known is not None and known.variances is not None:
            variances = list(known.variances)
        else:
            variances = [VarianceKind.IN] * arity
        type_vars: list[TypeVarLikeType] = [
            self._make_type_var(fullname, index, variance)
            for index, variance in enumerate(variances)
        ]
        return TypeInfo(
            name,
            fullname,
            type_vars=type_vars,
            variances=variances,
            runtime_object=runtime_object,
        )

    def _make_known_base_arg(self, info: TypeInfo, arg_spec: _KnownBaseArg) -> Type:
        if isinstance(arg_spec, int):
            return info._type_vars[arg_spec]
        return Instance(self.get_type_info_raw(arg_spec), ())

    def _make_known_bases(self, info: TypeInfo) -> ta.Sequence[Type]:
        known = get_known_registry().by_fullname.get(info._fullname)
        specs = known.specs or () if known is not None else ()
        bases: list[Type] = []
        for target_fullname, arg_specs in specs:
            bases.append(Instance(
                self.get_type_info_raw(target_fullname),
                tuple(self._make_known_base_arg(info, arg_spec) for arg_spec in arg_specs),
            ))
        return bases

    def _make_known_mro(self, info: TypeInfo) -> ta.Sequence[TypeInfo] | None:
        known = get_known_registry().by_fullname.get(info._fullname)
        if known is None or (tail := known.mro_tail) is None:
            return None
        return [info, *[self.get_type_info_raw(fullname) for fullname in tail]]

    def get_type_info_raw(self, obj: type | str) -> TypeInfo:
        runtime_object: object
        if isinstance(obj, str):
            fullname = obj
            runtime_object = None
        else:
            runtime_object = obj
            if (ex_fullname := self._state.get_fullname_for_type(obj)) is not None:
                fullname = ex_fullname
            else:
                fullname = self._make_dynamic_type_fullname(obj)
                if (ex_ty := self._state.get_type_for_fullname(fullname)) is not None:
                    raise ReflectionValueError(
                        f'Dynamic fullname {fullname!r} for type {obj!r} already used by type {ex_ty!r}',
                    )
                self._state.intern_type_fullname(obj, fullname)

        if (ex_info := self._state.get_info(fullname)) is not None:
            return ex_info

        if runtime_object is None:
            runtime_object = self._state.get_type_for_fullname(fullname)

        info = self._make_type_info(fullname, runtime_object=runtime_object)
        self._state.put_info(fullname, info)
        info._bases = tuple(self._make_known_bases(info))
        if (mro := self._make_known_mro(info)) is not None:
            info._mro = tuple(mro)
        if (
                runtime_object is not None and
                isinstance(runtime_object, type) and
                issubclass(runtime_object, enum.Enum)
        ):
            info._is_enum = True
            info._enum_members = tuple(member.name for member in runtime_object)
        self._pending_infos.append((fullname, info))
        if runtime_object is not None:
            self._pending_infos.append((runtime_object, info))
        return info

    def get_type_info_prepared(self, obj: type | str | ta.NewType) -> TypeInfo:
        if isinstance(obj, ta.NewType):
            return self.get_newtype_info(obj)
        info = self.get_type_info_raw(obj)
        if isinstance(obj, type) and not self._state.is_info_prepared(obj):
            _TypeReflector(self)._prepare_runtime_type_info(obj, info)
        return info

    def get_newtype_info(self, obj: object, *, reflector: _TypeReflector | None = None) -> TypeInfo:
        if not isinstance(obj, ta.NewType):
            raise TypeError('get_newtype_info only accepts typing.NewType objects')

        if (ex_fullname := self._state.get_fullname_for_type(obj)) is not None:
            fullname = ex_fullname
        else:
            fullname = self._make_newtype_fullname(obj)
            if self._state.get_type_for_fullname(fullname) is not None:
                fullname = f'{fullname}@{id(obj):x}'
            self._state.intern_type_fullname(obj, fullname)

        if (ex_info := self._state.get_info(fullname)) is not None:
            return ex_info

        name = fullname.rsplit('.', 1)[-1]
        info = TypeInfo(name, fullname, runtime_object=obj)

        # Cached before supertype reflection so self-referential supertypes resolve to this info.
        self._state.put_info(fullname, info)

        if reflector is None:
            reflector = _TypeReflector(self)
        supertype = reflector.reflect_newtype_supertype(obj)
        info._newtype_supertype = supertype

        if isinstance(supertype, Instance):
            base = supertype
        else:
            base = Instance(self.get_type_info_raw('builtins.object'), ())
        info._bases = (base,)
        info._mro = (info, *base.type._mro)

        self._pending_infos.append((fullname, info))
        self._pending_infos.append((obj, info))
        return info

    def is_uncacheable_reflect_type(self, obj: object) -> bool:
        return _is_forward_ref(obj)

    def reflect_type(self, obj: object, *, skip_substitution: bool = False) -> Type:
        return _TypeReflector(self).reflect_type(obj, skip_substitution=skip_substitution)


class _TypeReflector:
    def __init__(self, mirror: _InternalMirror) -> None:
        super().__init__()

        self._mirror = mirror
        self._resolving_type_aliases: set[ta.TypeAliasType] = set()
        self._type_alias_stack: list[ta.TypeAliasType] = []
        self._resolving_forward_refs: set[str] = set()
        self._forward_ref_owner_stack: list[object] = []

    def reflect_type(self, obj: object, *, skip_substitution: bool = False) -> Type:
        if isinstance(obj, Type):
            return obj

        if not skip_substitution and (substitutor := self._mirror.type_reflect_substitutor) is not None:
            if (substituted := substitutor(obj)) is not None and substituted is not obj:
                obj = substituted
                if isinstance(obj, Type):
                    return obj

        if self._mirror.is_uncacheable_reflect_type(obj):
            return self._reflect_type_uncached(obj)

        if (cached := self._mirror._state.get_cached_reflected_type(obj)) is not None:
            return cached

        typ = self._reflect_type_uncached(obj)

        if not self._mirror._state.is_frozen:
            self._mirror._state.cache_reflected_type(obj, typ)
            self._mirror._pending_types.append((obj, typ))

        return typ

    #

    _CAN_REFLECT_OBJECT_IDS: ta.Final[ta.Mapping[int, ta.Any]] = frozendict({
        id(obj): obj
        for obj in (ta.Any, ta.Never, ta.NoReturn)
    })

    _CAN_REFLECT_OBJECT_TYPES: ta.Final[tuple[type, ...]] = (
        ta.TypeAliasType,
        ta.TypeVar,
        ta.ParamSpec,
        ta.TypeVarTuple,
        type,
    )

    _CAN_REFLECT_OBJECT_PREDICATES: ta.Final[tuple[ta.Callable[[object], bool], ...]] = (
        _is_none_type,
        _is_forward_ref,
        _is_newtype,
    )

    @classmethod
    def can_reflect_type(cls, obj: object) -> bool:
        return (
            id(obj) in cls._CAN_REFLECT_OBJECT_IDS or
            isinstance(obj, cls._CAN_REFLECT_OBJECT_TYPES) or
            ta.get_origin(obj) is not None or
            any(fn(obj) for fn in cls._CAN_REFLECT_OBJECT_PREDICATES)
        )

    #

    def _reflect_type_uncached(self, obj: object) -> Type:
        if obj is ta.Any:
            return _ANY_TYPE

        if obj is ta.Never or obj is ta.NoReturn:
            return _UNINHABITED_TYPE

        if _is_none_type(obj):
            return _NONE_TYPE

        if _is_forward_ref(obj):
            return self._reflect_forward_ref(obj)  # type: ignore[arg-type]

        if isinstance(obj, ta.TypeAliasType):
            return self._reflect_type_alias(obj, (), is_subscripted=False)

        if isinstance(obj, ta.TypeVar):
            return self._reflect_type_var(obj)

        if isinstance(obj, ta.ParamSpec):
            return self._reflect_param_spec(obj)

        if isinstance(obj, ta.TypeVarTuple):
            return self._reflect_type_var_tuple(obj)

        if _is_newtype(obj):
            return self._reflect_newtype(obj)

        origin = ta.get_origin(obj)

        if origin is not None:
            args = ta.get_args(obj)

            if origin is ta.Annotated:
                return self._reflect_annotated(args)

            if origin is ta.ClassVar or origin is ta.Final:
                return self._reflect_single_arg_wrapper(origin, args)

            if origin is ta.Unpack:
                return self._reflect_unpack(args)

            if origin is ta.Literal:
                return self._reflect_literal(args)

            if origin is ta.Union or origin is pytypes.UnionType:
                return self._reflect_union(args)

            if origin is cabc.Callable:
                return self._reflect_callable(args)

            if origin is type:
                return self._reflect_type_type(args)

            if origin is tuple:
                return self._reflect_tuple(args)

            if isinstance(origin, ta.TypeAliasType):
                return self._reflect_type_alias(origin, args, is_subscripted=True)

            if isinstance(origin, type):
                return self._reflect_instance(origin, args)

            raise UnreflectableTypeError(f'Unsupported generic origin: {origin!r} in {obj!r}')

        if isinstance(obj, type):
            return self._reflect_instance(obj, ())

        raise UnreflectableTypeError(f'Unsupported runtime type object: {obj!r}')

    class _PushedForwardRefOwner:
        __slots__ = ('_run', '_owner')

        def __init__(self, run: _TypeReflector, owner: object) -> None:
            self._run = run
            self._owner = owner

        def __enter__(self) -> None:
            if self._owner is not None:
                self._run._forward_ref_owner_stack.append(self._owner)

        def __exit__(
                self,
                et: type[BaseException] | None,
                e: BaseException | None,
                tb: pytypes.TracebackType | None,
        ) -> None:
            if self._owner is not None:
                self._run._forward_ref_owner_stack.pop()

    def _pushed_forward_ref_owner(self, owner: object) -> ta.ContextManager[None]:
        return self._PushedForwardRefOwner(self, owner)

    def _forward_ref_module_owner(self, obj: object) -> object | None:
        module_name = getattr(obj, '__module__', None)
        if not isinstance(module_name, str) or not module_name:
            return None
        return sys.modules.get(module_name)

    def _reflect_forward_ref(self, obj: str | annotationlib.ForwardRef) -> Type:
        name = obj if isinstance(obj, str) else obj.__forward_arg__

        for alias_obj in reversed(self._type_alias_stack):
            if name == alias_obj.__name__:
                return TypeAliasType(self._get_type_alias_symbol(alias_obj), ())
            if (alias_ref := self._reflect_type_alias_forward_ref(name, alias_obj)) is not None:
                return alias_ref

        if name in self._resolving_forward_refs:
            raise UnreflectableTypeError(f'Recursive forward reference resolution: {name!r}')

        self._resolving_forward_refs.add(name)
        try:
            try:
                resolved = self._resolve_forward_ref(obj, name)
            except UnreflectableTypeError:
                if self._mirror.unresolved_forward_ref_policy == 'unbound':
                    runtime_object = obj if isinstance(obj, annotationlib.ForwardRef) else None
                    return UnboundType(name, runtime_object=runtime_object)
                raise
            return self.reflect_type(resolved)
        finally:
            self._resolving_forward_refs.remove(name)

    def _resolve_forward_ref(self, obj: str | annotationlib.ForwardRef, name: str) -> object:
        def resolve() -> object:
            return self._resolve_forward_ref_in_owner(obj, name)

        if self._mirror.forward_ref_resolver is not None:
            return self._mirror.forward_ref_resolver(ForwardRefResolution(obj, name, resolve))

        return resolve()

    def _resolve_forward_ref_in_owner(self, obj: str | annotationlib.ForwardRef, name: str) -> object:
        if not self._forward_ref_owner_stack:
            raise UnreflectableTypeError(f'Unsupported unresolved forward reference: {obj!r}')

        owner = self._forward_ref_owner_stack[-1]
        forward_ref = obj if isinstance(obj, annotationlib.ForwardRef) else annotationlib.ForwardRef(name)

        try:
            return ta.evaluate_forward_ref(forward_ref, owner=owner)
        except NameError as e:
            raise UnreflectableTypeError(f'Unsupported unresolved forward reference: {obj!r}') from e

    def _reflect_type_alias_forward_ref(
            self,
            name: str,
            obj: ta.TypeAliasType,
    ) -> TypeAliasType | None:
        prefix = f'{obj.__name__}['
        if not name.startswith(prefix) or not name.endswith(']'):
            return None

        parameter_names = {
            type_param.__name__: type_param
            for type_param in obj.__type_params__
        }
        arg_names = [arg.strip() for arg in name[len(prefix):-1].split(',')]
        if not arg_names or any(not arg_name for arg_name in arg_names):
            raise UnreflectableTypeError(f'Unsupported type alias forward reference: {name!r}')

        try:
            args = tuple(self._reflect_type_alias_forward_ref_arg(arg_name, parameter_names) for arg_name in arg_names)
        except KeyError as e:
            raise UnreflectableTypeError(f'Unsupported type alias forward reference: {name!r}') from e

        return TypeAliasType(self._get_type_alias_symbol(obj), args)

    def _make_tuple_fallback(self) -> Instance:
        return Instance(self._mirror.get_type_info_raw(tuple), (_ANY_TYPE,))

    def _reflect_type_alias_forward_ref_arg(
            self,
            name: str,
            parameter_names: ta.Mapping[str, object],
    ) -> Type:
        if not name.startswith('*'):
            return self.reflect_type(parameter_names[name])

        parameter = parameter_names[name[1:]]
        if not isinstance(parameter, ta.TypeVarTuple):
            raise KeyError(name)

        type_var_tuple = self.reflect_type(parameter)
        if not isinstance(type_var_tuple, TypeVarTupleType):
            raise KeyError(name)

        return TupleType(
            (UnpackType(type_var_tuple),),
            self._make_tuple_fallback(),
        )

    def _reflect_type_alias(
            self,
            obj: ta.TypeAliasType,
            args: tuple[object, ...],
            *,
            is_subscripted: bool,
    ) -> Type:
        type_params = obj.__type_params__
        alias = self._get_type_alias_symbol(obj)
        alias_args = self._reflect_type_alias_args(obj, type_params, args, is_subscripted=is_subscripted)
        return TypeAliasType(alias, tuple(alias_args))

    def _reflect_variadic_type_args(
            self,
            obj_kind: str,
            obj: ta.Any,
            type_params: ta.Sequence[object],
            args: ta.Sequence[object],
            variadic_index: int,
    ) -> list[Type]:
        prefix_len = variadic_index
        suffix_len = len(type_params) - variadic_index - 1
        if len(args) < prefix_len + suffix_len:
            raise UnreflectableTypeError(f'Unsupported {obj_kind} arguments for {obj!r}: {args!r}')

        reflected_args: list[Type] = []
        reflected_args.extend(self.reflect_type(arg) for arg in args[:prefix_len])

        variadic_start = prefix_len
        variadic_end = len(args) - suffix_len
        reflected_args.append(TupleType(
            tuple(self.reflect_type(arg) for arg in args[variadic_start:variadic_end]),
            self._make_tuple_fallback(),
        ))

        if suffix_len:
            reflected_args.extend(self.reflect_type(arg) for arg in args[-suffix_len:])

        return reflected_args

    def _reflect_type_alias_args(
            self,
            obj: ta.TypeAliasType,
            type_params: tuple[object, ...],
            args: tuple[object, ...],
            *,
            is_subscripted: bool,
    ) -> list[Type]:
        if not args and not is_subscripted:
            return []

        type_var_tuple_indexes = [
            index
            for index, type_param in enumerate(type_params)
            if isinstance(type_param, ta.TypeVarTuple)
        ]
        if not type_var_tuple_indexes:
            if len(args) != len(type_params):
                raise UnreflectableTypeError(f'Unsupported type alias arguments for {obj!r}: {args!r}')
            return [self.reflect_type(arg) for arg in args]

        if len(type_var_tuple_indexes) > 1:
            raise UnreflectableTypeError(f'Unsupported type alias with multiple TypeVarTuple parameters: {obj!r}')

        return self._reflect_variadic_type_args(
            'type alias',
            obj,
            type_params,
            args,
            type_var_tuple_indexes[0],
        )

    def _get_type_alias_symbol(self, obj: ta.TypeAliasType) -> TypeAlias:
        if (alias := self._mirror._state.get_runtime_alias(obj)) is None:
            type_params = obj.__type_params__
            fullname = f'{obj.__module__}.{obj.__name__}'
            if self._mirror._state.has_alias_fullname(fullname):
                fullname = f'{fullname}@{id(obj):x}'
            alias = TypeAlias(
                obj.__name__,
                _ANY_TYPE,
                fullname=fullname,
                alias_tvars=[
                    self._reflect_type_var_like_parameter(type_param)
                    for type_param in type_params
                ],
                runtime_object=obj,
            )
            self._mirror._state.put_runtime_alias(obj, alias)

        if self._mirror._state.is_alias_unresolved(obj) and obj not in self._resolving_type_aliases:
            self._resolve_type_alias_target(obj, alias)

        return alias

    def _resolve_type_alias_target(self, obj: ta.TypeAliasType, alias: TypeAlias) -> None:
        self._resolving_type_aliases.add(obj)
        self._type_alias_stack.append(obj)
        try:
            with self._pushed_forward_ref_owner(self._forward_ref_module_owner(obj)):
                target = self.reflect_type(obj.__value__)
        finally:
            self._type_alias_stack.pop()
            self._resolving_type_aliases.remove(obj)

        alias._target = target
        self._mirror._state.mark_alias_resolved(obj)

        if TypeAliasType(alias, ()).is_recursive or self._contains_resolving_type_alias(target):
            alias._is_recursive = True

    def _contains_resolving_type_alias(self, typ: Type) -> bool:
        active_aliases = {
            alias
            for obj in self._resolving_type_aliases
            if (alias := self._mirror._state.get_runtime_alias(obj)) is not None
        }
        if not active_aliases:
            return False
        return typ.accept(_ContainsAnyTypeAlias(active_aliases, set()))

    def reflect_newtype_supertype(self, obj: object) -> Type:
        with self._pushed_forward_ref_owner(self._forward_ref_module_owner(obj)):
            return self.reflect_type(getattr(obj, '__supertype__'))

    def _reflect_newtype(self, obj: object) -> Instance:
        return Instance(self._mirror.get_newtype_info(obj, reflector=self), ())

    def _reflect_annotated(self, args: tuple[object, ...]) -> AnnotatedType:
        if len(args) < 2:
            raise UnreflectableTypeError(f'Unsupported Annotated arguments: {args!r}')
        return AnnotatedType(self.reflect_type(args[0]), tuple(args[1:]))

    def _reflect_unpack(self, args: tuple[object, ...]) -> UnpackType:
        if len(args) != 1:
            raise UnreflectableTypeError(f'Unsupported Unpack arguments: {args!r}')
        return UnpackType(self.reflect_type(args[0]))

    def _reflect_instance(self, origin: type, args: tuple[object, ...]) -> Instance:
        info = self._mirror.get_type_info_raw(origin)
        self._prepare_runtime_type_info(origin, info)
        reflected_args = self._reflect_instance_args(origin, info, args)

        if len(reflected_args) < len(info._type_vars):
            reflected_args.extend(_ANY_TYPE for _ in range(len(info._type_vars) - len(reflected_args)))

        return Instance(info, tuple(reflected_args))

    def _reflect_instance_args(
            self,
            origin: type,
            info: TypeInfo,
            args: tuple[object, ...],
    ) -> list[Type]:
        type_vars = info._type_vars
        if not args:
            return []

        type_var_tuple_indexes = [
            index
            for index, type_var in enumerate(type_vars)
            if isinstance(type_var, TypeVarTupleType)
        ]
        if not type_var_tuple_indexes:
            if len(args) > len(type_vars):
                raise UnreflectableTypeError(f'Unsupported generic arguments for {origin!r}: {args!r}')
            return [self.reflect_type(arg) for arg in args]

        if len(type_var_tuple_indexes) > 1:
            raise UnreflectableTypeError(f'Unsupported generic class with multiple TypeVarTuple parameters: {origin!r}')

        return self._reflect_variadic_type_args(
            'generic',
            origin,
            type_vars,
            args,
            type_var_tuple_indexes[0],
        )

    def _prepare_runtime_type_info(self, origin: type, info: TypeInfo) -> None:
        if self._mirror._state.is_info_prepared(origin):
            return
        self._mirror._state.mark_info_prepared(origin)

        with self._pushed_forward_ref_owner(origin):
            parameters = getattr(origin, '__parameters__', ())
            if parameters and not info._type_vars:
                info._type_vars = tuple(
                    self._reflect_type_var_like_parameter(parameter)
                    for parameter in parameters
                )
                info._variances = tuple(
                    type_var.variance if isinstance(type_var, TypeVarType) else VarianceKind.IN
                    for type_var in info._type_vars
                )

            mro = getattr(origin, '__mro__', None)
            if mro is not None and info._mro == (info,):
                mro_infos: list[TypeInfo] = []
                for cls in mro:
                    if isinstance(cls, type):
                        cinfo = self._mirror.get_type_info_raw(cls)
                        if cls is not origin:
                            self._prepare_runtime_type_info(cls, cinfo)
                        mro_infos.append(cinfo)
                info._mro = tuple(mro_infos)

            if info._bases:
                return

            runtime_bases = _get_runtime_bases(origin)
            info._bases = tuple(
                self._reflect_runtime_base(base)
                for base in runtime_bases
            )

    def _reflect_type_var_like_parameter(self, obj: object) -> TypeVarLikeType:
        type_var_like = self.reflect_type(obj)
        if not isinstance(type_var_like, TypeVarLikeType):
            raise UnreflectableTypeError(f'Unsupported generic parameter: {obj!r}')
        return type_var_like

    def _reflect_param_spec_parameter(self, obj: object) -> ParamSpecType:
        param_spec = self.reflect_type(obj)
        if not isinstance(param_spec, ParamSpecType):
            raise UnreflectableTypeError(f'Unsupported ParamSpec parameter: {obj!r}')
        return param_spec

    def _reflect_runtime_base(self, obj: object) -> Instance:
        base = self.reflect_type(obj)
        if not isinstance(base, Instance):
            raise UnreflectableTypeError(f'Unsupported runtime base: {obj!r}')
        return base

    def _reflect_tuple(self, args: tuple[object, ...]) -> Type:
        info = self._mirror.get_type_info_raw(tuple)

        if len(args) == 2 and args[1] is Ellipsis:
            return Instance(info, (self.reflect_type(args[0]),))

        fallback = Instance(info, (_ANY_TYPE,))
        return TupleType(tuple(self.reflect_type(arg) for arg in args), fallback)

    def _reflect_single_arg_wrapper(self, origin: object, args: tuple[object, ...]) -> Type:
        if len(args) != 1:
            raise UnreflectableTypeError(f'Unsupported wrapper arguments for {origin!r}: {args!r}')
        return self.reflect_type(args[0])

    def _reflect_type_type(self, args: tuple[object, ...]) -> TypeType:
        if len(args) != 1:
            raise UnreflectableTypeError(f'Unsupported type arguments: {args!r}')
        return TypeType(self.reflect_type(args[0]))

    def _reflect_union(self, args: tuple[object, ...]) -> Type:
        return make_union([self.reflect_type(arg) for arg in args])

    def _reflect_callable(self, args: tuple[object, ...]) -> CallableType:
        fallback = Instance(
            self._mirror.get_type_info_raw(cabc.Callable),  # type: ignore[arg-type]
            (_ANY_TYPE,),
        )

        if len(args) != 2:
            raise UnreflectableTypeError(f'Unsupported Callable arguments: {args!r}')

        arg_spec, ret_type = args
        if arg_spec is Ellipsis:
            return CallableType(
                (),
                (),
                (),
                self.reflect_type(ret_type),
                fallback,
                is_ellipsis_args=True,
            )

        if isinstance(arg_spec, ta.ParamSpec):
            param_spec = self._reflect_param_spec_parameter(arg_spec)
            return CallableType(
                (param_spec, param_spec),
                (ArgKind.STAR, ArgKind.STAR2),
                (None, None),
                self.reflect_type(ret_type),
                fallback,
                variables=(param_spec,),
            )

        if ta.get_origin(arg_spec) is ta.Concatenate:
            concatenate_args = ta.get_args(arg_spec)
            if len(concatenate_args) < 2 or not isinstance(concatenate_args[-1], ta.ParamSpec):
                raise UnreflectableTypeError(f'Unsupported Concatenate argument specification: {arg_spec!r}')

            param_spec = self._reflect_param_spec_parameter(concatenate_args[-1])
            prefix_types = tuple(self.reflect_type(arg) for arg in concatenate_args[:-1])
            return CallableType(
                (*prefix_types, param_spec, param_spec),
                (*(ArgKind.POS for _ in prefix_types), ArgKind.STAR, ArgKind.STAR2),
                (*(None for _ in prefix_types), None, None),
                self.reflect_type(ret_type),
                fallback,
                variables=(param_spec,),
            )

        if not isinstance(arg_spec, list):
            raise UnreflectableTypeError(f'Unsupported Callable argument specification: {arg_spec!r}')

        arg_types = tuple(self.reflect_type(arg) for arg in arg_spec)
        return CallableType(
            arg_types,
            tuple(ArgKind.POS for _ in arg_types),
            tuple(None for _ in arg_types),
            self.reflect_type(ret_type),
            fallback,
        )

    def _reflect_literal(self, args: tuple[object, ...]) -> Type:
        items = [self._reflect_literal_value(arg) for arg in args]
        if len(items) == 1:
            return items[0]
        return make_union(items)

    def _reflect_literal_value(self, obj: object) -> LiteralType:
        if isinstance(obj, enum.Enum):
            fallback = Instance(self._mirror.get_type_info_raw(obj.__class__), ())
            return LiteralType(obj.name, fallback)

        if not is_literal_value(obj):
            raise UnreflectableTypeError(f'Unsupported literal value: {obj!r}')

        fallback = Instance(self._mirror.get_type_info_raw(type(obj)), ())
        return LiteralType(ta.cast(LiteralValue, obj), fallback)

    def _reflect_type_var(self, obj: ta.TypeVar) -> TypeVarType:
        if obj.__covariant__:
            variance = VarianceKind.CO
        elif obj.__contravariant__:
            variance = VarianceKind.CONTRA
        else:
            variance = VarianceKind.IN

        with self._pushed_forward_ref_owner(self._forward_ref_module_owner(obj)):
            bound = obj.__bound__
            if bound is None:
                upper_bound: Type = Instance(self._mirror.get_type_info_raw(object), ())
            else:
                upper_bound = self.reflect_type(bound)

            default_obj = getattr(obj, '__default__', ta.NoDefault)
            if default_obj is ta.NoDefault:
                default: Type = _ANY_TYPE
            else:
                default = self.reflect_type(default_obj)

            values = tuple(self.reflect_type(value) for value in obj.__constraints__)

        return TypeVarType(
            obj.__name__,
            obj.__name__,
            self._mirror._state.new_type_var_id(),
            upper_bound,
            default,
            values,
            variance,
            runtime_object=obj,
        )

    def _reflect_param_spec(self, obj: ta.ParamSpec) -> ParamSpecType:
        upper_bound = Instance(self._mirror.get_type_info_raw(object), ())

        with self._pushed_forward_ref_owner(self._forward_ref_module_owner(obj)):
            default_obj = getattr(obj, '__default__', ta.NoDefault)
            if default_obj is ta.NoDefault:
                default: Type = _ANY_TYPE
            else:
                default = self.reflect_type(default_obj)

        return ParamSpecType(
            obj.__name__,
            obj.__name__,
            self._mirror._state.new_type_var_id(),
            upper_bound,
            default,
            runtime_object=obj,
        )

    def _reflect_type_var_tuple(self, obj: ta.TypeVarTuple) -> TypeVarTupleType:
        upper_bound = Instance(self._mirror.get_type_info_raw(object), ())

        with self._pushed_forward_ref_owner(self._forward_ref_module_owner(obj)):
            default_obj = getattr(obj, '__default__', ta.NoDefault)
            if default_obj is ta.NoDefault:
                default: Type = _ANY_TYPE
            else:
                default = self.reflect_type(default_obj)

        tuple_fallback = Instance(self._mirror.get_type_info_raw(tuple), (_ANY_TYPE,))
        return TypeVarTupleType(
            obj.__name__,
            obj.__name__,
            self._mirror._state.new_type_var_id(),
            upper_bound,
            default,
            tuple_fallback,
            runtime_object=obj,
        )


##


@ta.final
class MirrorImpl(Mirror):
    def __init__(
            self,
            *,
            forward_ref_resolver: ForwardRefResolver | None = None,
            unresolved_forward_ref_policy: UnresolvedForwardRefPolicy | None = None,
            type_reflect_substitutor: TypeReflectSubstitutor | None = None,
            parent: MirrorImpl | None = None,
    ) -> None:
        super().__init__()

        self._lock = threading.RLock()
        self._active_depth = 0
        self._internal: _InternalMirror = _InternalMirror(
            forward_ref_resolver=forward_ref_resolver,
            unresolved_forward_ref_policy=unresolved_forward_ref_policy,
            type_reflect_substitutor=type_reflect_substitutor,
            parent_state=parent._internal._state if parent is not None else None,
        )

        if parent is None:
            for known in get_known_registry().knowns:
                self.reflect_type(known.type)

    @property
    def forward_ref_resolver(self) -> ForwardRefResolver | None:
        return self._internal.forward_ref_resolver

    @property
    def unresolved_forward_ref_policy(self) -> UnresolvedForwardRefPolicy:
        return self._internal.unresolved_forward_ref_policy

    @property
    def type_reflect_substitutor(self) -> TypeReflectSubstitutor | None:
        return self._internal.type_reflect_substitutor

    @property
    def is_frozen(self) -> bool:
        return self._internal._state.is_frozen

    def freeze(self) -> None:
        with self._lock:
            self._internal.freeze()

    def get_type_info(self, obj: type | str | ta.NewType) -> TypeInfo:
        try:
            if (cached := self._internal._fast_info_cache.get(obj)) is not None:
                return cached
        except TypeError:
            pass

        if self._internal._state.is_frozen:
            return self._internal.get_type_info_prepared(obj)

        with self._lock:
            try:
                if (cached := self._internal._fast_info_cache.get(obj)) is not None:
                    return cached
            except TypeError:
                pass

            self._active_depth += 1
            try:
                info = self._internal.get_type_info_prepared(obj)
            except BaseException:
                if self._active_depth == 1:
                    self._internal.discard_pending_types()
                raise
            finally:
                self._active_depth -= 1

            if self._active_depth == 0:
                self._internal.publish_pending()

            return info

    def can_reflect_type(self, obj: object) -> bool:
        if (substitutor := self._internal.type_reflect_substitutor) is not None:
            if (substituted := substitutor(obj)) is not None and substituted is not obj:
                obj = substituted

        return isinstance(obj, (Type, type)) or _TypeReflector.can_reflect_type(obj)

    def reflect_type(self, obj: object) -> Type:
        if isinstance(obj, Type):
            return obj

        if (substitutor := self._internal.type_reflect_substitutor) is not None:
            if (substituted := substitutor(obj)) is not None and substituted is not obj:
                obj = substituted
                if isinstance(obj, Type):
                    return obj

        cacheable = not self._internal.is_uncacheable_reflect_type(obj)
        if cacheable:
            try:
                if (cached := self._internal._fast_type_cache.get(obj)) is not None:
                    return cached
            except TypeError:
                cacheable = False

        if self._internal._state.is_frozen:
            return self._internal.reflect_type(obj, skip_substitution=True)

        with self._lock:
            if cacheable:
                if (cached := self._internal._fast_type_cache.get(obj)) is not None:
                    return cached

            self._active_depth += 1
            try:
                typ = self._internal.reflect_type(obj, skip_substitution=True)
            except BaseException:
                if self._active_depth == 1:
                    self._internal.discard_pending_types()
                raise
            finally:
                self._active_depth -= 1

            if self._active_depth == 0:
                self._internal.publish_pending()

            return typ
