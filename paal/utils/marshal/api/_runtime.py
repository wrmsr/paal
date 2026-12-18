"""
State-owning heart of a marshaling universe: one config registry, one reflection mirror, one pair of root factories,
and footprint-keyed handler caches under one lock.
"""
import threading
import typing as ta

from ... import check
from ... import reflect as rfl
from .configs import Config
from .configs import ConfigRegistry
from .configs import ConfigValues
from .configs import LazyInit
from .contexts import BaseFactoryContext
from .contexts import MarshalContext
from .contexts import MarshalFactoryContext
from .contexts import UnmarshalContext
from .contexts import UnmarshalFactoryContext
from .errors import UnhandledTypeError
from .reflect import make_context_mirror
from .runtime import Runtime
from .specs import InternalSpec
from .specs import Spec
from .types import Factory
from .types import Handler
from .types import Marshaler
from .types import MarshalerFactory
from .types import Unmarshaler
from .types import UnmarshalerFactory
from .values import Value


T = ta.TypeVar('T')
ConfigT = ta.TypeVar('ConfigT', bound=Config)
HandlerT = ta.TypeVar('HandlerT', bound=Handler)
FactoryT = ta.TypeVar('FactoryT', bound=Factory)
FactoryContextT = ta.TypeVar('FactoryContextT', bound=BaseFactoryContext)

type _DepKind = ta.Literal['single', 'all', 'coarse']
type _ConfigDepMapKey = tuple[int, bool | None, type | None, _DepKind]


##


class _ConfigDep(ta.NamedTuple):
    key: ta.Any
    identity: bool | None
    cls: type | None
    kind: _DepKind
    expected: ta.Any

    @property
    def map_key(self) -> _ConfigDepMapKey:
        return (
            id(self.key),
            self.identity,
            self.cls,
            self.kind,
        )


class _Frame:
    __slots__ = (
        'spec',
        'deps',
    )

    def __init__(self, *, spec: Spec | None = None) -> None:
        self.spec = spec
        self.deps: dict[_ConfigDepMapKey, _ConfigDep] = {}

    def record(
            self,
            key: ta.Any,
            identity: bool | None,
            cls: type | None,
            kind: _DepKind,
            expected: ta.Any,
    ) -> None:
        d = _ConfigDep(key, identity, cls, kind, expected)
        self.deps[d.map_key] = d

    def fold(self, deps: ta.Iterable[_ConfigDep]) -> None:
        for d in deps:
            self.deps[d.map_key] = d


def _validate_deps(cr: ConfigRegistry, deps: ta.Iterable[_ConfigDep]) -> bool:
    for d in deps:
        try:
            cvs = cr.get(d.key, identity=d.identity)
        except TypeError:
            return False

        cur: ta.Any
        if d.kind == 'single':
            cur = cvs.get(check.not_none(d.cls))
        elif d.kind == 'all':
            cur = cvs.get_all(check.not_none(d.cls))
        else:
            cur = cvs

        if cur is d.expected:
            continue

        try:
            eq = bool(cur == d.expected)
        except Exception:  # noqa: BLE001
            return False
        if not eq:
            return False

    return True


class _RecordingConfigValues:
    """Recording wrapper over ConfigValues that captures fine-grained (key, cls) dependencies."""

    __slots__ = (
        '_cr',
        '_frame',
        '_key',
        '_identity',
        '_cvs',
    )

    def __init__(
            self,
            cr: ConfigRegistry,
            frame: _Frame,
            key: ta.Any,
            identity: bool | None,
            cvs: ConfigValues,
    ) -> None:
        self._cr = cr
        self._frame = frame
        self._key = key
        self._identity = identity
        self._cvs = cvs

    def _record_coarse(self) -> None:
        if self._identity is None and self._key is not None:
            self._frame.record(self._key, False, None, 'coarse', self._cr.get(self._key, identity=False))
            self._frame.record(self._key, True, None, 'coarse', self._cr.get(self._key, identity=True))
        else:
            idn = False if self._key is None else bool(self._identity)
            self._frame.record(self._key, idn, None, 'coarse', self._cr.get(self._key, identity=idn))

    def __iter__(self) -> ta.Iterator[Config]:
        self._record_coarse()
        return iter(self._cvs)

    def __len__(self) -> int:
        self._record_coarse()
        return len(self._cvs)

    def __bool__(self) -> bool:
        self._record_coarse()
        return bool(self._cvs)

    def get(self, cls: type[ta.Any]) -> ta.Any:
        check.isinstance(cls, type)
        check.issubclass(cls, Config)
        raw = self._cvs.get(cls)
        self._frame.record(self._key, self._identity, cls, 'single', raw)
        return raw

    def get_all(self, cls: type[ConfigT]) -> tuple[ConfigT, ...]:
        check.isinstance(cls, type)
        check.issubclass(cls, Config)
        raw = self._cvs.get_all(cls)
        self._frame.record(self._key, self._identity, cls, 'all', raw)
        return raw


##


class _Proxy(ta.Generic[T]):
    __slots__ = ('_target',)

    def __init__(self) -> None:
        super().__init__()

        self._target: T | None = None

    @property
    def _obj(self) -> T:
        if self._target is None:
            raise TypeError('recursive proxy not set')
        return self._target

    def _set_obj(self, obj: T) -> None:
        if self._target is not None:
            raise TypeError('recursive proxy already set')
        self._target = obj

    def get_target(self) -> T:
        return self._obj

    @classmethod
    def _new(cls) -> tuple[ta.Any, ta.Callable[[ta.Any], None]]:
        p = cls()
        return (p, p._set_obj)


@ta.final
class RecursiveProxyMarshaler(_Proxy[Marshaler], Marshaler):
    def marshal(self, ctx: MarshalContext, o: ta.Any) -> Value:
        return self._obj.marshal(ctx, o)


@ta.final
class RecursiveProxyUnmarshaler(_Proxy[Unmarshaler], Unmarshaler):
    def unmarshal(self, ctx: UnmarshalContext, v: Value) -> ta.Any:
        return self._obj.unmarshal(ctx, v)


##


@ta.final
class RuntimeImpl(Runtime):
    class _ConstructionTls(threading.local):
        def __init__(self) -> None:
            super().__init__()

            self.frames: list[_Frame] = []

    class _WarmTls(threading.local):
        def __init__(self) -> None:
            super().__init__()

            self.running = False

    class _Entry(ta.Generic[HandlerT]):
        __slots__ = (
            'handler',
            'deps',
            'generation',
        )

        def __init__(
                self,
                handler: HandlerT | None,
                deps: tuple[_ConfigDep, ...],
                generation: int,
        ) -> None:
            self.handler = handler
            self.deps = deps
            self.generation = generation

    class _Side(ta.Generic[FactoryT, FactoryContextT, HandlerT]):
        def __init__(
                self,
                factory: FactoryT | None,
                new_proxy: ta.Callable[[], tuple[HandlerT, ta.Callable[[HandlerT], None]]],
                call: ta.Callable[[FactoryT, FactoryContextT, Spec], ta.Callable[[], HandlerT] | None],
        ) -> None:
            super().__init__()

            self.factory = factory
            self.new_proxy = new_proxy
            self.call = call
            self.entries: dict[ta.Any, RuntimeImpl._Entry[HandlerT]] = {}
            self.building: dict[ta.Any, tuple[HandlerT, ta.Callable[[HandlerT], None]]] = {}

    def __init__(
            self,
            *,
            config_registry: ConfigRegistry | None = None,
            marshaler_factory: MarshalerFactory | None = None,
            unmarshaler_factory: UnmarshalerFactory | None = None,
    ) -> None:
        super().__init__()

        self._config_registry = config_registry if config_registry is not None else ConfigRegistry()
        self._marshaler_factory = marshaler_factory
        self._unmarshaler_factory = unmarshaler_factory

        self._lock = threading.RLock()
        self._tl = self._ConstructionTls()
        self._mirror: rfl.Mirror | None = None

        self._m: RuntimeImpl._Side[MarshalerFactory, MarshalFactoryContext, Marshaler] = RuntimeImpl._Side(
            marshaler_factory,
            RecursiveProxyMarshaler._new,  # noqa: SLF001
            lambda fac, ctx, spec: fac.make_marshaler(check.isinstance(ctx, MarshalFactoryContext), spec),
        )
        self._u: RuntimeImpl._Side[UnmarshalerFactory, UnmarshalFactoryContext, Unmarshaler] = RuntimeImpl._Side(
            unmarshaler_factory,
            RecursiveProxyUnmarshaler._new,  # noqa: SLF001
            lambda fac, ctx, spec: fac.make_unmarshaler(check.isinstance(ctx, UnmarshalFactoryContext), spec),
        )

        self._warm_lock = threading.RLock()
        self._warm_tl = self._WarmTls()
        self._ran_lazy_inits: set[LazyInit] = set()
        self._last_global_configs: ConfigValues | None = None

    @property
    def config_registry(self) -> ConfigRegistry:
        return self._config_registry

    @property
    def marshaler_factory(self) -> MarshalerFactory | None:
        return self._marshaler_factory

    @property
    def unmarshaler_factory(self) -> UnmarshalerFactory | None:
        return self._unmarshaler_factory

    def get_factory_configs(
            self,
            key: ta.Any = None,
            *,
            identity: bool | None = None,
    ) -> ConfigValues:
        if not (frames := self._tl.frames):
            raise RuntimeError(
                'Cannot access factory_configs without an active factory frame. '
                'Use factory_context.make_marshaler/make_unmarshaler rather than calling factories directly.',
            )
        cr = self._config_registry
        return _RecordingConfigValues(
            cr,
            frames[-1],
            key,
            identity,
            cr.get(key, identity=identity),
        )  # type: ignore[return-value]

    def get_mirror(self) -> rfl.Mirror:
        if (m := self._mirror) is not None:
            return m
        with self._lock:
            if (m := self._mirror) is None:
                m = self._mirror = make_context_mirror(self._config_registry.get)
            return m

    def ensure_warm(self) -> None:
        if self._tl.frames:
            return

        gcs = self._config_registry.get()
        if gcs is self._last_global_configs:
            return

        if self._warm_tl.running:
            return

        with self._warm_lock:
            while True:
                gcs = self._config_registry.get()
                lis = gcs.get_all(LazyInit)
                pending = [li for li in lis if li not in self._ran_lazy_inits]
                if not pending:
                    self._last_global_configs = gcs
                    return

                self._warm_tl.running = True
                try:
                    for li in pending:
                        li.fn(self._config_registry)
                        self._ran_lazy_inits.add(li)
                finally:
                    self._warm_tl.running = False

    def flush(self) -> None:
        with self._lock:
            self._m.entries.clear()
            self._u.entries.clear()
            self._mirror = None

    def _hit(self, e: _Entry[HandlerT], spec: Spec) -> HandlerT:
        if (frames := self._tl.frames):
            frames[-1].fold(e.deps)

        if e.handler is None:
            raise UnhandledTypeError(spec)
        return e.handler

    def _make_locked(
            self,
            side: _Side[FactoryT, FactoryContextT, HandlerT],
            ctx: FactoryContextT,
            spec: Spec,
            ek: ta.Any,
    ) -> HandlerT:
        gen = self._config_registry.version

        if (e := side.entries.get(ek)) is not None:
            if e.generation == gen or _validate_deps(self._config_registry, e.deps):
                e.generation = gen
                return self._hit(e, spec)
            del side.entries[ek]

        if (px := side.building.get(ek)) is not None:
            return px[0]

        fac = check.not_none(side.factory)

        frames = self._tl.frames
        frame = _Frame(spec=spec)
        frames.append(frame)

        px = side.new_proxy()
        side.building[ek] = px

        h: HandlerT | None
        try:
            thunk = side.call(fac, ctx, spec)
            h = thunk() if thunk is not None else None
        finally:
            frames.pop()
            del side.building[ek]

        deps = tuple(frame.deps.values())
        if h is not None:
            # Resolve the recursive proxy BEFORE publishing into side.entries so concurrent readers never observe
            # an unset proxy!
            px[1](h)

        side.entries[ek] = RuntimeImpl._Entry(h, deps, gen)

        if frames:
            frames[-1].fold(deps)

        if h is None:
            raise UnhandledTypeError(spec)

        return h

    def _make(
            self,
            side: _Side[FactoryT, FactoryContextT, HandlerT],
            ctx: FactoryContextT,
            o: ta.Any,
    ) -> HandlerT:
        self.ensure_warm()

        spec: Spec = o if isinstance(o, (rfl.Type, InternalSpec)) else self.get_mirror().reflect_type(o)
        ek = spec.type_key() if isinstance(spec, rfl.Type) else spec

        if (e := side.entries.get(ek)) is not None and e.generation == self._config_registry.version:
            return self._hit(e, spec)

        with self._lock:
            return self._make_locked(side, ctx, spec, ek)

    def make_marshaler(self, ctx: MarshalFactoryContext, o: ta.Any) -> Marshaler:
        return self._make(self._m, ctx, o)

    def make_unmarshaler(self, ctx: UnmarshalFactoryContext, o: ta.Any) -> Unmarshaler:
        return self._make(self._u, ctx, o)


def make_runtime(
        *,
        config_registry: ConfigRegistry | None = None,
        marshaler_factory: MarshalerFactory | None = None,
        unmarshaler_factory: UnmarshalerFactory | None = None,
) -> Runtime:
    return RuntimeImpl(
        config_registry=config_registry,
        marshaler_factory=marshaler_factory,
        unmarshaler_factory=unmarshaler_factory,
    )
