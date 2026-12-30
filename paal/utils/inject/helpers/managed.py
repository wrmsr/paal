import contextlib
import typing as ta

from ..binder import bind
from ..elements import Elemental
from ..impl.inspect import build_kwargs_target
lazy from .. import injector as _injector


T = ta.TypeVar('T')


##


def create_managed_injector(
        *args: Elemental,
        parent: _injector.Injector | None = None,
        factory: ta.Callable[..., _injector.Injector] | None = None,
) -> ta.ContextManager[_injector.Injector]:
    if factory is None:
        factory = _injector.create_injector

    @contextlib.contextmanager
    def inner():
        with contextlib.ExitStack() as es:
            yield factory(  # noqa
                bind(contextlib.ExitStack, to_const=es),
                *args,
                parent=parent,
            )
    return inner()


def make_managed_provider(
        fac: ta.Callable[..., T],
        *fns: ta.Callable[[T], ta.ContextManager[T]],
) -> ta.Callable[..., T]:
    kt = build_kwargs_target(fac)

    def _provide(
            i: _injector.Injector,
            es: contextlib.ExitStack,
    ):
        obj = i.inject(kt)
        if not fns:
            obj = es.enter_context(obj)
        else:
            for fn in fns:
                es.enter_context(fn(obj))
        return obj

    return _provide
