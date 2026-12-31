"""
Tagged union (`@enum`) declarations and mypy-friendly variant base classes for `x.llpy2`.

Usage (concrete enum):
    @enum
    class Shape:
        class POINT(UnitVariant):
            pass

        class CIRCLE(Variant[f64]):
            pass

Usage (generic enum):
    @enum
    class Option[T]:
        class NONE(UnitVariant):
            pass

        @variant('T')
        class SOME[V](Variant[V]):
            pass

        @staticmethod
        def none() -> Option[T]:
            return Option.NONE()

        @staticmethod
        def some(val: T) -> Option[T]:
            return Option.SOME(val)
"""
import typing as ta

from paal.utils import dataclasses as dc

from .errors import TypeAnnotationError
from .types import LlGenericAlias


T = ta.TypeVar('T')
E = ta.TypeVar('E')


##
# Variant markers for `@enum` classes (100% mypy-sound for both construction and `match`).


_VARIANT_PAYLOAD_ATTR = '__llpy2_variant_payload__'
_ENUM_ATTR = '__llpy2_enum__'


class UnitVariant:
    """Base class for a payload-less tagged union variant."""

    __match_args__ = ()

    def __new__(cls) -> ta.Any:  # pragma: no cover - static AST constructor marker
        raise RuntimeError(f'enum unit variant {cls.__qualname__} cannot be instantiated from interpreted Python')


class Variant(ta.Generic[T]):
    """Base class for a payload-bearing tagged union variant."""

    __match_args__ = ('value',)
    value: T

    def __new__(cls, value: T) -> ta.Any:  # pragma: no cover - static AST constructor marker
        del value
        raise RuntimeError(f'enum variant {cls.__qualname__} cannot be instantiated from interpreted Python')


def variant(payload: ta.Any) -> ta.Callable[[type[T]], type[T]]:
    """Explicitly declare the payload type expression for a nested generic enum variant (e.g. `@variant('T')`)."""

    def _wrap(cls: type[T]) -> type[T]:
        setattr(cls, _VARIANT_PAYLOAD_ATTR, payload)
        return cls

    return _wrap


##
# Frozen metadata descriptors for `@enum`.


@dc.dataclass(frozen=True, slots=True)
class EnumVariantSpec:
    name: str
    tag: int
    payload_expr: ta.Any = None

    @property
    def is_unit(self) -> bool:
        return self.payload_expr is None


@dc.dataclass(frozen=True, slots=True)
class EnumSpec:
    name: str
    cls: type
    variants: tuple[EnumVariantSpec, ...]
    type_params: tuple[str, ...] = ()
    affine: bool = False
    borrow: bool = False
    methods: ta.Mapping[str, ta.Callable[..., ta.Any]] = dc.field(default_factory=dict)
    static_methods: ta.Mapping[str, ta.Callable[..., ta.Any]] = dc.field(default_factory=dict)

    def variant_by_name(self, name: str) -> EnumVariantSpec | None:
        for v in self.variants:
            if v.name == name:
                return v

        return None


##
# `@enum` class decorator.


def _extract_enum_type_params(target_cls: type) -> tuple[str, ...]:
    tparams = getattr(target_cls, '__type_params__', ())
    if not tparams:
        tparams = getattr(target_cls, '__parameters__', ())

    out: list[str] = []
    for tp in tparams:
        name = getattr(tp, '__name__', None)
        if isinstance(name, str) and name not in out:
            out.append(name)

    return tuple(out)


def _extract_variant_payload_expr(vcls: type) -> ta.Any:
    if hasattr(vcls, _VARIANT_PAYLOAD_ATTR):
        return getattr(vcls, _VARIANT_PAYLOAD_ATTR)

    for base in getattr(vcls, '__orig_bases__', ()):
        origin = ta.get_origin(base)
        if origin is Variant:
            args = ta.get_args(base)
            if len(args) == 1:
                return args[0]

    raise TypeAnnotationError(
        f'enum variant {vcls.__qualname__} inheriting Variant must specify a payload type '
        f'(either `class {vcls.__name__}(Variant[T]):` or `@variant(...)`)',
    )


def _collect_variants_and_methods(
        target_cls: type,
) -> tuple[
    tuple[EnumVariantSpec, ...],
    dict[str, ta.Callable[..., ta.Any]],
    dict[str, ta.Callable[..., ta.Any]],
]:
    variants: list[EnumVariantSpec] = []
    methods: dict[str, ta.Callable[..., ta.Any]] = {}
    static_methods: dict[str, ta.Callable[..., ta.Any]] = {}

    for attr_name, attr_val in target_cls.__dict__.items():
        if isinstance(attr_val, type) and issubclass(attr_val, UnitVariant) and attr_val is not UnitVariant:
            variants.append(EnumVariantSpec(name=attr_name, tag=len(variants), payload_expr=None))
            continue

        if isinstance(attr_val, type) and issubclass(attr_val, Variant) and attr_val is not Variant:
            payload_expr = _extract_variant_payload_expr(attr_val)
            variants.append(EnumVariantSpec(name=attr_name, tag=len(variants), payload_expr=payload_expr))
            continue

        if isinstance(attr_val, staticmethod):
            static_methods[attr_name] = attr_val.__func__
            continue

        if callable(attr_val) and not attr_name.startswith('__'):
            methods[attr_name] = attr_val
            continue

        if attr_name in ('__enter__', '__exit__') and callable(attr_val):
            methods[attr_name] = attr_val

    return tuple(variants), methods, static_methods


@ta.overload
def enum(cls: type[T]) -> type[T]: ...


@ta.overload
def enum(
        cls: None = None,
        *,
        affine: bool = False,
        borrow: bool = False,
) -> ta.Callable[[type[T]], type[T]]:
    ...


def enum(
        cls: type[T] | None = None,
        *,
        affine: bool = False,
        borrow: bool = False,
) -> ta.Any:
    """Decorate a Python class to define a C-ABI tagged union (`{u32 _tag; union { ... } _payload}`)."""

    def _wrap(target_cls: type[T]) -> type[T]:
        type_params = _extract_enum_type_params(target_cls)
        variants, methods, static_methods = _collect_variants_and_methods(target_cls)

        if not variants:
            raise TypeAnnotationError(f'@enum class {target_cls.__name__!r} must declare at least one variant')

        spec = EnumSpec(
            name=target_cls.__name__,
            cls=target_cls,
            variants=variants,
            type_params=type_params,
            affine=affine,
            borrow=borrow,
            methods=methods,
            static_methods=static_methods,
        )
        setattr(target_cls, _ENUM_ATTR, spec)

        if type_params:
            def _ll_class_getitem(cls_: type, item: ta.Any) -> LlGenericAlias:
                targs = item if isinstance(item, tuple) else (item,)
                return LlGenericAlias(origin=cls_, args=targs)

            setattr(target_cls, '__class_getitem__', classmethod(_ll_class_getitem))

        return target_cls

    return _wrap(cls) if cls is not None else _wrap


def get_enum_spec(obj: ta.Any) -> EnumSpec | None:
    return getattr(obj, _ENUM_ATTR, None)
