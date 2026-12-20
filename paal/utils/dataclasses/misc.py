# ruff: noqa: SLF001
import dataclasses as dc
import typing as ta

from . import internals as dci
from .fields_ import _field_names
from .names import PACKED_CLS_ATTR
from .names import SOA_CLS_ATTR
from .names import STD_GENERATED_ATTR


T = ta.TypeVar('T')


##


def replace(obj: T, /, **changes: ta.Any) -> T:
    """`dataclasses.replace`: a new object of the same class (or owning dataclass for views), fields changed."""

    if not dci.is_dataclass_instance(obj):
        raise TypeError('replace() should be called on dataclass instances')

    cls = type(obj)
    if (gen_fn := cls.__dict__.get('__replace__')) is not None and getattr(gen_fn, STD_GENERATED_ATTR, False):
        return gen_fn(obj, **changes)

    target_cls = getattr(cls, SOA_CLS_ATTR, None) or getattr(cls, PACKED_CLS_ATTR, cls)
    fns = _field_names(cls)
    if fns.no_init:
        for name in changes:
            if name in fns.no_init:
                raise TypeError(f'field {name} is declared with init=False, it cannot be specified with replace()')
    for name in fns.init:
        if name not in changes:
            f = cls.__dataclass_fields__[name]  # type: ignore[attr-defined]
            if f._field_type is dci.FIELD_INITVAR and f.default is dc.MISSING:
                raise TypeError(f'InitVar {name!r} must be specified with replace()')
            changes[name] = getattr(obj, name)
    return target_cls(**changes)


def replace_(obj: T, /, **changes: ta.Any) -> T:
    """Just `replace` but bypassing static checks for `obj` being a dataclass."""

    return replace(obj, **changes)


##


def shallow_astuple(o: ta.Any) -> tuple[ta.Any, ...]:
    return tuple(getattr(o, f.name) for f in dc.fields(o))


def shallow_asdict(o: ta.Any) -> dict[str, ta.Any]:
    return {f.name: getattr(o, f.name) for f in dc.fields(o)}


##


def is_immediate_dataclass(cls: type) -> bool:
    if not isinstance(cls, type):
        raise TypeError(cls)
    return dci.FIELDS in cls.__dict__


##


def maybe_post_init(sup: ta.Any) -> bool:
    if not isinstance(sup, super):
        raise TypeError(sup)
    try:
        fn = sup.__post_init__  # type: ignore
    except AttributeError:
        return False
    fn()
    return True


##


def dataclass_descriptor_method(*bind_attrs: str, bind_owner: bool = False) -> ta.Callable:
    if not bind_attrs:
        def __get__(self, instance, owner=None):  # noqa
            return self

    elif bind_owner:
        def __get__(self, instance, owner=None):  # noqa
            # Guaranteed to return a new instance even with no attrs
            return replace(self, **{
                a: v.__get__(instance, owner) if (v := getattr(self, a)) is not None else None
                for a in bind_attrs
            })

    else:
        def __get__(self, instance, owner=None):  # noqa
            if instance is None:
                return self

            # Guaranteed to return a new instance even with no attrs
            return replace(self, **{
                a: v.__get__(instance, owner) if (v := getattr(self, a)) is not None else None
                for a in bind_attrs
            })

    return __get__
