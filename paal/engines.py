"""
Pluggable JIT engines.

paal's built-in engine is two tiers in one runtime: the baseline compiler and the optimizing compiler that recompiles
what the baseline profiled (paal.baseline). An *engine* is another way to turn a code object into native code behind
the same eval-frame hook, the same compile queue and compile threads, the same code memory and the same back end. The
runtime hands an installed engine each compile request it takes off the queue; what a request means - a first compile,
a recompile the runtime's counters asked for - and what to do about it is the engine's business.

    paal.install(engine='rote')

An engine is named here and imported when first asked for, so that one nobody installs costs nothing.
"""
import importlib
import types
import typing as ta


if ta.TYPE_CHECKING:
    from .runtime import JitRuntime


##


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


# name -> 'module:attribute' of a zero-argument callable that makes the engine
_ENGINES: dict[str, str] = {
    'builtin': 'paal.baseline.engine:BuiltinEngine',
    'rote': 'paal.rote.engine:RoteEngine',
    'hir': 'paal.hir.runtime.engine:HirEngine',
}

_MADE: dict[str, Engine] = {}


def engine_names() -> tuple[str, ...]:
    return tuple(sorted(_ENGINES))


def get_engine(name: str) -> Engine:
    """The engine of that name - made once per process."""

    try:
        return _MADE[name]
    except KeyError:
        pass
    try:
        spec = _ENGINES[name]
    except KeyError:
        raise ValueError(f'no such engine: {name!r} (there are: {", ".join(engine_names())})') from None
    mod_name, _, attr = spec.partition(':')
    engine = ta.cast(Engine, getattr(importlib.import_module(mod_name), attr)())
    return _MADE.setdefault(name, engine)
