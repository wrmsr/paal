"""Lazy injector indirection for circular-dependency workarounds."""
import abc
import typing as ta
import weakref

from ... import check
from ... import reflect as rfl
from ...abstract import Abstract
from ..binder import bind
from ..elements import Elements
from ..elements import as_elements
from ..errors import DeadInjectorError
from ..injector import Injector
from ..inspect import KwargsTarget
from ..keys import Key
from ..keys import as_key


T = ta.TypeVar('T')


##


class Late(Abstract, ta.Generic[T]):
    @abc.abstractmethod
    def __call__(self) -> T:
        raise NotImplementedError


def _make_late_fn(i: Injector, key: Key) -> ta.Callable[[], ta.Any]:
    # Held weakly so a Late stored in a singleton never cycles with its injector.
    wr = weakref.ref(i)

    def late_fn() -> ta.Any:
        if (li := wr()) is None:
            raise DeadInjectorError
        return li.provide(key)

    return late_fn


def bind_late(inner: ta.Any, outer: ta.Any | None = None) -> Elements:
    inner_key = as_key(inner)

    outer_key: Key
    outer_fac: ta.Callable[[ta.Any], ta.Any]
    if outer is None:
        inner_ann = rfl.to_runtime_annotation(inner_key.rty)
        outer_ann = Late[inner_ann]  # type: ignore[valid-type]
        outer_key = Key(rfl.reflect_type(outer_ann), tag=inner_key.tag)
        outer_fac = lambda fn: fn
    else:
        outer_key = as_key(outer)
        outer_pty = check.isinstance(rfl.get_proper_type(outer_key.rty), rfl.Instance).type.runtime_object
        outer_fac = check.isinstance(outer_pty, type)

    return as_elements(
        bind(outer_key, to_fn=KwargsTarget.of(
            lambda i: outer_fac(_make_late_fn(i, inner_key)),
            i=Injector,
        )),
    )
