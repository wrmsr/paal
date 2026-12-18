"""Thread-safe copy-on-write config registry without typedvalues."""
import threading
import typing as ta

from ... import check
from ... import dataclasses as dc
from ...abstract import Abstract
from ...objects import Identity
from .errors import ConfigRegistrySealedError


T = ta.TypeVar('T')
ConfigT = ta.TypeVar('ConfigT', bound='Config')
UniqueConfigT = ta.TypeVar('UniqueConfigT', bound='UniqueConfig')

type LazyInitFn = ta.Callable[[ConfigRegistry], None]
type UpdateMode = ta.Literal['append', 'prepend', 'override', 'default']


##


class Config(Abstract):
    """Base class for entries stored in a ConfigRegistry."""


class UniqueConfig(Config, Abstract):
    """Marker for Config types that allow at most one active entry per registry key."""


##


@ta.final
class ConfigValues:
    """Immutable view over Config entries registered under a single key."""

    __slots__ = (
        '_items',
        '_by_type',
    )

    def __init__(self, items: ta.Iterable[Config] = ()) -> None:
        super().__init__()

        tup = tuple(items)
        by_type: dict[type, list[Config]] = {}
        for item in tup:
            check.isinstance(item, Config)
            by_type.setdefault(type(item), []).append(item)
        self._items = tup
        self._by_type: dict[type, tuple[Config, ...]] = {
            k: tuple(vs) for k, vs in by_type.items()
        }

    def __bool__(self) -> bool:
        return bool(self._items)

    def __len__(self) -> int:
        return len(self._items)

    def __iter__(self) -> ta.Iterator[Config]:
        return iter(self._items)

    def __eq__(self, other: object) -> bool:
        if self is other:
            return True
        if type(other) is not ConfigValues:
            return NotImplemented
        return self._items == other._items

    def __hash__(self) -> int:
        return hash(self._items)

    def __repr__(self) -> str:
        return f'ConfigValues({self._items!r})'

    @property
    def debug(self) -> tuple[Config, ...]:
        return self._items

    def get(self, cls: type[UniqueConfigT]) -> UniqueConfigT | None:
        vals = self._by_type.get(cls)
        if not vals:
            # Also support querying an abstract UniqueConfig base (e.g. Naming).
            matched = [x for x in self._items if isinstance(x, cls)]
            if not matched:
                return None
            return check.isinstance(matched[-1], cls)
        return check.isinstance(vals[-1], cls)

    def get_all(self, cls: type[ConfigT]) -> tuple[ConfigT, ...]:
        vals = self._by_type.get(cls)
        if vals is not None:
            return ta.cast('tuple[ConfigT, ...]', vals)
        return tuple(x for x in self._items if isinstance(x, cls))

    def update(
            self,
            *items: Config,
            discard: ta.Literal['all'] | ta.Iterable[type] | None = None,
            mode: UpdateMode = 'append',
    ) -> ConfigValues:
        if discard is None and not items:
            return self

        cur: list[Config]
        if discard == 'all':
            cur = []
        elif discard is not None:
            disc_tys = tuple(discard)
            cur = [x for x in self._items if not isinstance(x, disc_tys)]
        else:
            cur = list(self._items)

        for item in items:
            check.isinstance(item, Config)
            item_ty = type(item)
            if isinstance(item, UniqueConfig):
                existing = [x for x in cur if isinstance(x, item_ty)]
                if mode == 'default':
                    if existing:
                        continue
                    cur.append(item)
                elif mode == 'override':
                    cur = [x for x in cur if not isinstance(x, item_ty)]
                    cur.append(item)
                elif mode in ('append', 'prepend'):
                    if existing:
                        if len(existing) == 1 and existing[0] == item:
                            continue
                        raise ValueError(f'Conflicting UniqueConfig {item_ty.__name__}: {existing!r} vs {item!r}')
                    if mode == 'prepend':
                        cur.insert(0, item)
                    else:
                        cur.append(item)
                else:
                    raise ValueError(mode)
            else:
                if mode == 'default':
                    if any(type(x) is item_ty for x in cur):
                        continue
                    cur.append(item)
                elif mode == 'override':
                    cur = [x for x in cur if type(x) is not item_ty]
                    cur.append(item)
                elif mode == 'prepend':
                    cur.insert(0, item)
                elif mode == 'append':
                    cur.append(item)
                else:
                    raise ValueError(mode)

        return ConfigValues(cur)


EMPTY_CONFIG_VALUES: ta.Final = ConfigValues()


class ConfigsGetter(ta.Protocol):
    def __call__(
            self,
            key: ta.Any = None,
            *,
            identity: bool | None = None,
    ) -> ConfigValues:
        ...


##


@ta.final
class ConfigRegistry:
    class Token:
        pass

    @ta.final
    @dc.dataclass(frozen=True, kw_only=True, slots=True)
    class _Snapshot:
        dct: ta.Mapping[ta.Any, ConfigValues] = dc.field(default_factory=dict)
        version: int = 0
        token: ConfigRegistry.Token = dc.field(default_factory=lambda: ConfigRegistry.Token())
        has_identity_keys: bool = False

        @property
        def debug(self) -> dict[ta.Any, tuple[Config, ...]]:
            return {k: v.debug for k, v in self.dct.items()}

        def update(
                self,
                key: ta.Any,
                *items: Config,
                identity: bool = False,
                discard: ta.Literal['all'] | ta.Iterable[type] | None = None,
                mode: UpdateMode = 'append',
        ) -> ConfigRegistry._Snapshot:
            if not items and discard is None:
                return self

            if identity:
                key = Identity(key)

            xv = self.dct.get(key, EMPTY_CONFIG_VALUES)
            nr = xv.update(*items, discard=discard, mode=mode)
            return ConfigRegistry._Snapshot(
                dct={**self.dct, key: nr},
                version=self.version + 1,
                has_identity_keys=self.has_identity_keys or identity,
            )

        def get(
                self,
                key: ta.Any = None,
                *,
                identity: bool | None = None,
        ) -> ConfigValues:
            if key is None:
                check.state(identity is not True)
                identity = False

            if identity is None:
                if not self.has_identity_keys:
                    try:
                        return self.dct.get(key, EMPTY_CONFIG_VALUES)
                    except TypeError:
                        return EMPTY_CONFIG_VALUES

                idc = self.dct.get(Identity(key))
                if idc:
                    try:
                        base = self.dct.get(key, EMPTY_CONFIG_VALUES)
                    except TypeError:
                        base = EMPTY_CONFIG_VALUES
                    return base.update(*idc, mode='override') if base else idc

                try:
                    return self.dct.get(key, EMPTY_CONFIG_VALUES)
                except TypeError:
                    return EMPTY_CONFIG_VALUES

            if identity:
                key = Identity(key)

            try:
                return self.dct.get(key, EMPTY_CONFIG_VALUES)
            except TypeError:
                return EMPTY_CONFIG_VALUES

    def __init__(self, *, lock: threading.RLock | None = None) -> None:
        super().__init__()

        self._lock = lock if lock is not None else threading.RLock()
        self._snapshot: ConfigRegistry._Snapshot = self._Snapshot()
        self._sealed = False

    @property
    def version(self) -> int:
        return self._snapshot.version

    @property
    def token(self) -> object:
        return self._snapshot.token

    @property
    def debug(self) -> ta.Mapping[ta.Any, tuple[Config, ...]]:
        return self._snapshot.debug

    def copy(self, *, lock: threading.RLock | None = None) -> ConfigRegistry:
        ret = ConfigRegistry(lock=lock)
        ret._snapshot = self._snapshot  # noqa: SLF001
        return ret

    def is_sealed(self) -> bool:
        if self._sealed:
            return True
        with self._lock:
            return self._sealed

    def seal(self) -> ta.Self:
        with self._lock:
            if self._sealed:
                raise ConfigRegistrySealedError(self)
            self._sealed = True
        return self

    def update(
            self,
            key: ta.Any,
            *items: Config,
            identity: bool = False,
            discard: ta.Literal['all'] | ta.Iterable[type] | None = None,
            mode: UpdateMode = 'append',
    ) -> ta.Self:
        check.arg(not (key is None and identity))

        if not items and discard is None:
            return self

        with self._lock:
            if self._sealed:
                raise ConfigRegistrySealedError(self)

            self._snapshot = self._snapshot.update(
                key,
                *items,
                identity=identity,
                discard=discard,
                mode=mode,
            )

        return self

    def get(
            self,
            key: ta.Any = None,
            *,
            identity: bool | None = None,
    ) -> ConfigValues:
        return self._snapshot.get(key, identity=identity)

    def call_atomically(self, fn: ta.Callable[[ta.Self], T]) -> T:
        with self._lock:
            return fn(self)


##


@ta.final
@dc.dataclass(frozen=True, eq=False, slots=True)
class LazyInit(Config):
    fn: LazyInitFn
