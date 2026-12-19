"""
Pluggable JIT engines.

An *engine* is a way to turn a code object into native code behind the session's machinery: the eval-frame hook
(or none), the compile queue and compile threads, the code memory and the back end. The runtime hands the session's
engine each compile request it takes off the queue; what a request means - a first compile, a recompile the
runtime's counters asked for - and what to do about it is the engine's business.

Engines are imported lazily when first asked for, so an engine nobody installs costs nothing and is not even loaded.
"""
import importlib
import types
import typing as ta


if ta.TYPE_CHECKING:
    from .runtime import JitRuntime


##


DEFAULT_ENGINE = 'hir'


class Engine(ta.Protocol):
    """What the runtime asks of an engine. One instance serves every compile thread: it keeps no per-compile state."""

    @property
    def name(self) -> str: ...

    def compile_one(
            self,
            runtime: JitRuntime,
            code: types.CodeType,
            dicts: tuple[dict, dict] | None,
    ) -> None:
        """
        Serve one compile request for `code`: compile it and attach the result (`_rt.attach_code`), or mark it failed
        (`runtime.engine_failed`), or decide there is nothing to do. `dicts` are the globals and builtins the request's
        frame ran in, when the runtime found exactly one such pair (docs/63). Called on a compile thread; an exception
        out of it is recorded as an internal failure of this code and the thread goes on.
        """

        ...


_ROOT_PKG = __name__.partition('.')[0]

# Builtin default engine specs: name -> 'module:attribute' of a zero-argument callable that makes the engine.
DEFAULT_ENGINE_SPECS: ta.Mapping[str, str] = frozendict({
    'hir': f'{_ROOT_PKG}.hir.runtime.engine:HirEngine',
    'rote': f'{_ROOT_PKG}.rote.engine:RoteEngine',
})


class EngineRegistry:
    """Instance-owned lazy registry of pluggable JIT engines."""

    def __init__(self, specs: ta.Mapping[str, str] | None = None) -> None:
        super().__init__()

        self._specs: dict[str, str] = dict(DEFAULT_ENGINE_SPECS if specs is None else specs)
        self._made: dict[str, Engine] = {}

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._specs))

    def get(self, name: str) -> Engine:
        """Return the engine for `name`, constructing it lazily on first request."""

        try:
            return self._made[name]
        except KeyError:
            pass

        try:
            spec = self._specs[name]
        except KeyError:
            raise ValueError(f'no such engine: {name!r} (there are: {", ".join(self.names())})') from None

        mod_name, _, attr = spec.partition(':')
        engine = ta.cast(Engine, getattr(importlib.import_module(mod_name), attr)())
        return self._made.setdefault(name, engine)

    def register(self, name: str, engine: Engine, *, spec: str | None = None) -> None:
        """Register an already-constructed engine instance under `name`."""

        self._specs[name] = spec if spec is not None else f'{type(engine).__module__}:{type(engine).__qualname__}'
        self._made[name] = engine

    def clear(self) -> None:
        self._made.clear()


##
# Default-runtime convenience wrappers


def _default_registry() -> EngineRegistry:
    from .runtime import _RUNTIME  # noqa: PLC0415

    return _RUNTIME.engines


def engine_names() -> tuple[str, ...]:
    return _default_registry().names()


def get_engine(name: str) -> Engine:
    """The engine of that name on the default runtime - made once per runtime."""

    return _default_registry().get(name)


def register_engine(name: str, engine: Engine, *, spec: str | None = None) -> None:
    """Register an engine instance under `name` on the default runtime."""

    _default_registry().register(name, engine, spec=spec)
