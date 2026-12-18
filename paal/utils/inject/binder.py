import functools
import inspect
import threading
import types
import typing as ta

from .. import check
from .. import dataclasses as dc
from .. import reflect as rfl
from ..injectinspect import injection_inspect
from .bindings import Binding
from .eagers import Eager
from .elements import Element
from .elements import Elements
from .keys import Key
from .keys import as_key
from .privates import Expose
from .providers import ConstProvider
from .providers import CtorProvider
from .providers import FnProvider
from .providers import LinkProvider
from .providers import Provider


T = ta.TypeVar('T')


##


_FN_TYPES_LOCK = threading.Lock()
_FN_TYPES: tuple[type, ...] = (
    types.FunctionType,
    types.MethodType,

    classmethod,
    staticmethod,

    functools.partial,
    functools.partialmethod,
)


def _is_fn(obj: ta.Any) -> bool:
    return isinstance(obj, _FN_TYPES)


def bind_as_fn(cls: type[T]) -> type[T]:
    check.isinstance(cls, type)
    global _FN_TYPES
    with _FN_TYPES_LOCK:
        if cls not in _FN_TYPES:
            _FN_TYPES = (*_FN_TYPES, cls)
    return cls


##


_BANNED_BIND_TYPES: tuple[type, ...] = (
    Element,
    Provider,
    Elements,
)


def bind(
        obj: ta.Any,
        *,
        tag: ta.Any = None,

        to_provider: Provider | None = None,
        to_fn: ta.Any = None,
        to_ctor: ta.Any = None,
        to_const: ta.Any = None,
        to_key: ta.Any = None,

        singleton: bool = False,

        eager: bool | int = False,
        expose: bool = False,
) -> Element | Elements:
    if obj is None or obj is inspect.Parameter.empty:
        raise TypeError(obj)
    if isinstance(obj, _BANNED_BIND_TYPES):
        raise TypeError(obj)

    ##

    has_to = (
        to_provider is not None or
        to_fn is not None or
        to_ctor is not None or
        to_const is not None or
        to_key is not None
    )
    if isinstance(obj, Key):
        key = obj
    elif isinstance(obj, type):
        if not has_to:
            to_ctor = obj
        key = as_key(obj)
    elif not isinstance(obj, str) and rfl.can_reflect_type(obj):
        key = as_key(obj)
    elif _is_fn(obj) and not has_to:
        insp = injection_inspect(obj)
        ret_ann = insp.type_hints.get('return', insp.signature.return_annotation)
        if ret_ann is inspect.Signature.empty:
            raise TypeError(f'Function binding requires a return annotation: {obj!r}')
        rty = rfl.reflect_type(ret_ann)
        to_fn = obj
        key = as_key(rty)
    else:
        if to_const is not None:
            raise TypeError('Cannot bind instance with to_const')
        to_const = obj
        key = as_key(type(obj))
    del has_to

    ##

    if tag is not None:
        if key.tag is not None:
            raise TypeError('Tag already set')
        key = dc.replace(key, tag=tag)

    ##

    providers: list[Provider] = []
    if to_provider is not None:
        providers.append(to_provider)
    if to_fn is not None:
        providers.append(FnProvider(to_fn))
    if to_ctor is not None:
        providers.append(CtorProvider(to_ctor))
    if to_const is not None:
        providers.append(ConstProvider(to_const))
    if to_key is not None:
        providers.append(LinkProvider(as_key(to_key)))
    if not providers:
        raise TypeError('Must specify provider')
    if len(providers) > 1:
        raise TypeError('May not specify multiple providers')
    provider, = providers

    ##

    binding = Binding(key, provider, singleton=singleton)

    ##

    elements: list[Element] = [binding]

    if eager is not False:
        elements.append(Eager(key, priority=eager if isinstance(eager, int) and not isinstance(eager, bool) else 0))
    if expose:
        elements.append(Expose(key))

    if len(elements) == 1:
        return elements[0]
    return Elements(tuple(elements))
