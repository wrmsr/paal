import abc
import threading
import typing as ta

from ...abstract import Abstract
from ._runtime import make_runtime
from .configs import ConfigRegistry
from .contexts import MarshalContext
from .contexts import MarshalFactoryContext
from .contexts import UnmarshalContext
from .contexts import UnmarshalFactoryContext
from .options import MarshalOptions
from .options import get_effective_options
from .runtime import Runtime
from .types import MarshalerFactory
from .types import UnmarshalerFactory
from .values import Value


T = ta.TypeVar('T')


##


class Marshaling(Abstract):
    @abc.abstractmethod
    def get_runtime(self) -> Runtime:
        raise NotImplementedError

    def _get_warm_runtime(self) -> Runtime:
        rt = self.get_runtime()
        rt.ensure_warm()
        return rt

    def new_marshal_factory_context(self, *, _rt: Runtime | None = None) -> MarshalFactoryContext:
        rt = _rt if _rt is not None else self._get_warm_runtime()
        return MarshalFactoryContext(runtime=rt)

    def new_unmarshal_factory_context(self, *, _rt: Runtime | None = None) -> UnmarshalFactoryContext:
        rt = _rt if _rt is not None else self._get_warm_runtime()
        return UnmarshalFactoryContext(runtime=rt)

    def new_marshal_context(
            self,
            options: MarshalOptions | None = None,
            *,
            _rt: Runtime | None = None,
    ) -> MarshalContext:
        rt = _rt if _rt is not None else self._get_warm_runtime()
        return MarshalContext(
            runtime=rt,
            options=get_effective_options(rt.config_registry.get, options),
        )

    def new_unmarshal_context(
            self,
            options: MarshalOptions | None = None,
            *,
            _rt: Runtime | None = None,
    ) -> UnmarshalContext:
        rt = _rt if _rt is not None else self._get_warm_runtime()
        return UnmarshalContext(
            runtime=rt,
            options=get_effective_options(rt.config_registry.get, options),
        )

    @ta.final
    def marshal(
            self,
            obj: ta.Any,
            ty: ta.Any | None = None,
            *,
            options: MarshalOptions | None = None,
    ) -> Value:
        rt = self._get_warm_runtime()
        mfc = self.new_marshal_factory_context(_rt=rt)
        mh = mfc.make_marshaler(ty if ty is not None else type(obj))
        mc = self.new_marshal_context(options, _rt=rt)
        return mh.marshal(mc, obj)

    @ta.overload
    def unmarshal(
            self,
            v: Value,
            ty: type[T],
            *,
            options: MarshalOptions | None = None,
    ) -> T:
        ...

    @ta.overload
    def unmarshal(
            self,
            v: Value,
            ty: ta.Any,
            *,
            options: MarshalOptions | None = None,
    ) -> ta.Any:
        ...

    @ta.final
    def unmarshal(
            self,
            v: Value,
            ty: ta.Any,
            *,
            options: MarshalOptions | None = None,
    ) -> ta.Any:
        rt = self._get_warm_runtime()
        ufc = self.new_unmarshal_factory_context(_rt=rt)
        uh = ufc.make_unmarshaler(ty if ty is not None else type(v))
        uc = self.new_unmarshal_context(options, _rt=rt)
        return uh.unmarshal(uc, v)


@ta.final
class SimpleMarshaling(Marshaling):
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
        self._init_lock = threading.Lock()
        self._runtime: Runtime | None = None

    @property
    def config_registry(self) -> ConfigRegistry:
        return self._config_registry

    @property
    def marshaler_factory(self) -> MarshalerFactory | None:
        return self._marshaler_factory

    @property
    def unmarshaler_factory(self) -> UnmarshalerFactory | None:
        return self._unmarshaler_factory

    def get_runtime(self) -> Runtime:
        if (rt := self._runtime) is not None:
            return rt
        with self._init_lock:
            if (rt := self._runtime) is None:
                rt = self._runtime = make_runtime(
                    config_registry=self._config_registry,
                    marshaler_factory=self._marshaler_factory,
                    unmarshaler_factory=self._unmarshaler_factory,
                )
            return rt


@ta.final
class RuntimeMarshaling(Marshaling):
    def __init__(self, runtime: Runtime) -> None:
        super().__init__()

        self._runtime = runtime

    def get_runtime(self) -> Runtime:
        return self._runtime

    @property
    def config_registry(self) -> ConfigRegistry:
        return self._runtime.config_registry

    @property
    def marshaler_factory(self) -> MarshalerFactory | None:
        return self._runtime.marshaler_factory

    @property
    def unmarshaler_factory(self) -> UnmarshalerFactory | None:
        return self._runtime.unmarshaler_factory
