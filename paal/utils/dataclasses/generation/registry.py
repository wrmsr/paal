import typing as ta

from ...cached import cached_nullary
from ...check import check
from ..processing.registry import SealableRegistry
from .base import Generator


GeneratorT = ta.TypeVar('GeneratorT', bound=Generator)


##


_GENERATOR_TYPES: SealableRegistry[type[Generator], type[Generator]] = SealableRegistry()


def register_generator_type(g_ty: type[GeneratorT]) -> type[GeneratorT]:
    check.issubclass(g_ty, Generator)
    _GENERATOR_TYPES[g_ty] = g_ty
    return g_ty


@cached_nullary
def all_generator_types() -> tuple[type[Generator], ...]:
    return tuple(sorted(
        (g for g, _ in _GENERATOR_TYPES.items()),
        key=lambda g_ty: (0 if g_ty.stage == 'pre_slots' else 1, g_ty.__name__),
    ))


@cached_nullary
def all_generators() -> tuple[Generator, ...]:
    return tuple(g_ty() for g_ty in all_generator_types())
