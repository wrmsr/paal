import functools
import inspect
import threading
import types
import typing as ta
import weakref


##


class InjectionInspection(ta.NamedTuple):
    obj: ta.Any
    unwrapped: ta.Any
    target: ta.Any

    signature: inspect.Signature
    type_hints: ta.Mapping[str, ta.Any]
    args_offset: int


class InjectionInspectionError(Exception):
    pass


##


_INJECTION_INSPECTION_CACHE_LOCK = threading.RLock()
_INJECTION_INSPECTION_CACHE: ta.MutableMapping[ta.Any, InjectionInspection] = weakref.WeakKeyDictionary()


def _safe_get_type_hints(obj: ta.Any) -> dict[str, ta.Any]:
    try:
        return ta.get_type_hints(obj, include_extras=True)
    except TypeError:
        return {}


def _do_injection_inspect(obj: ta.Any) -> InjectionInspection:
    tgt = obj

    uw = tgt
    has_partial = False
    while True:
        if isinstance(uw, functools.partial):
            uw = uw.func
            has_partial = True
        else:
            if (uw2 := inspect.unwrap(uw)) is uw:
                break
            uw = uw2

    has_args_offset = False

    if (
            isinstance(tgt, type) and
            tgt.__new__ is not object.__new__ and
            tgt.__init__ is not object.__init__  # type: ignore[misc]
    ):
        # Classes overriding both __new__(cls, *args, **kwargs) and __init__(self, ...) expose __new__'s signature from
        # inspect.signature(cls); inspect __init__ directly instead.
        tgt = tgt.__init__  # type: ignore[misc]
        has_args_offset = True

    if tgt in (object.__init__, object.__new__):
        # inspect strips self for types but not the underlying methods.
        def dummy(self):
            pass
        tgt = dummy
        has_args_offset = True

    if has_partial and has_args_offset:
        raise InjectionInspectionError(
            'Injector inspection does not currently support both an args offset and a functools.partial: '
            f'{obj}',
        )

    if isinstance(uw, type):
        # Type hints must come from the constructor function, not the class - get_type_hints on a class returns its
        # (mro-merged) class-attribute annotations, which can shadow ctor params by name and never cover string ctor
        # annotations (e.g. under `from __future__ import annotations`).
        uw_init: ta.Any = uw.__init__  # type: ignore[misc]
        uw_new: ta.Any = uw.__new__
        if uw_init is not object.__init__:
            type_hints = _safe_get_type_hints(uw_init)
        elif uw_new is not object.__new__:
            type_hints = _safe_get_type_hints(uw_new)
        else:
            type_hints = {}
    elif not callable(uw):
        type_hints = {}
    else:
        type_hints = _safe_get_type_hints(uw)
        if (
                not type_hints and
                not isinstance(
                    uw,
                    (
                        types.FunctionType,
                        types.MethodType,
                        types.BuiltinFunctionType,
                        types.BuiltinMethodType,
                    ),
                ) and
                callable(call := uw.__call__)
        ):
            type_hints = _safe_get_type_hints(call)

    return InjectionInspection(
        obj,
        uw,
        tgt,

        inspect.signature(tgt),
        type_hints,
        1 if has_args_offset else 0,
    )


def injection_inspect(obj: ta.Any) -> InjectionInspection:
    with _INJECTION_INSPECTION_CACHE_LOCK:
        try:
            return _INJECTION_INSPECTION_CACHE[obj]
        except TypeError:
            cacheable = False
        except KeyError:
            cacheable = True

    insp = _do_injection_inspect(obj)
    if cacheable:
        with _INJECTION_INSPECTION_CACHE_LOCK:
            return _INJECTION_INSPECTION_CACHE.setdefault(obj, insp)
    return insp
