"""Sealable registries for dataclass processors, context item factories, and slot contributors."""
import dataclasses as dc
import threading
import typing as ta

from ...cached import cached_nullary
from ...check import check
from .base import ProcessingContext
from .base import ProcessingContextItemFactory
from .base import Processor
from .phases import ProcessorPhase


K = ta.TypeVar('K')
V = ta.TypeVar('V')
ProcessorT = ta.TypeVar('ProcessorT', bound=Processor)


##


class SealableRegistry(ta.Generic[K, V]):
    """Simple registry that seals upon read so late registrations fail loudly."""

    def __init__(self) -> None:
        super().__init__()

        self._lock = threading.Lock()
        self._dct: dict[K, V] = {}
        self._sealed = False

    def __setitem__(self, k: K, v: V) -> None:
        with self._lock:
            check.state(not self._sealed, 'Registry is sealed')
            check.not_in(k, self._dct)
            self._dct[k] = v

    def items(self) -> tuple[tuple[K, V], ...]:
        with self._lock:
            self._sealed = True
            return tuple(self._dct.items())


##


_PROCESSING_CONTEXT_ITEM_FACTORIES: SealableRegistry[ta.Any, ProcessingContextItemFactory] = SealableRegistry()


def processing_context_item_name(ty: ta.Any) -> str:
    return f'{ty.__module__}.{ty.__qualname__}'


def register_processing_context_item_factory(
        i_ty: ta.Any,
) -> ta.Callable[[ProcessingContextItemFactory], ProcessingContextItemFactory]:
    def inner(fn: ProcessingContextItemFactory) -> ProcessingContextItemFactory:
        _PROCESSING_CONTEXT_ITEM_FACTORIES[i_ty] = fn
        return fn

    return inner


@cached_nullary
def all_processing_context_item_factories() -> ta.Mapping[ta.Any, ProcessingContextItemFactory]:
    factories: dict[ta.Any, ProcessingContextItemFactory] = dict(_PROCESSING_CONTEXT_ITEM_FACTORIES.items())
    for ty in list(factories):
        name = processing_context_item_name(ty)
        check.not_in(name, factories)
        factories[name] = lambda ctx, ty=ty: ctx[ty]  # type: ignore[misc]
    return factories


##


@dc.dataclass(frozen=True, kw_only=True)
class ProcessorTypeRegistration:
    phase: ProcessorPhase


_PROCESSOR_TYPES: SealableRegistry[type[Processor], ProcessorTypeRegistration] = SealableRegistry()


def register_processor_type(
        *,
        phase: ProcessorPhase,
) -> ta.Callable[[type[ProcessorT]], type[ProcessorT]]:
    reg = ProcessorTypeRegistration(phase=phase)

    def inner(ty: type[ProcessorT]) -> type[ProcessorT]:
        check.issubclass(ty, Processor)
        _PROCESSOR_TYPES[ty] = reg
        return ty

    return inner


@cached_nullary
def all_processor_types() -> ta.Mapping[type[Processor], ProcessorTypeRegistration]:
    return dict(_PROCESSOR_TYPES.items())


@cached_nullary
def ordered_processor_types() -> tuple[type[Processor], ...]:
    return tuple(
        t
        for t, _ in sorted(
            all_processor_types().items(),
            key=lambda t_r: (t_r[1].phase, t_r[0].__name__),
        )
    )


##
# Slot contributors allow extensions (inline fields, Python cached hash, future inline vectors) to transform or add
# physical slots cleanly without `ProcessingContext` or `SlotsProcessor` knowing about them.

SlotPurpose: ta.TypeAlias = ta.Literal['class_slots', 'data_slots']
SlotTransformFn: ta.TypeAlias = ta.Callable[[ProcessingContext, list[dc.Field], SlotPurpose], list[dc.Field]]


@dc.dataclass(frozen=True, kw_only=True)
class SlotContributorRegistration:
    priority: int
    fn: SlotTransformFn


_SLOT_CONTRIBUTORS: SealableRegistry[str, SlotContributorRegistration] = SealableRegistry()


def register_slot_contributor(
        name: str,
        *,
        priority: int = 50,
) -> ta.Callable[[SlotTransformFn], SlotTransformFn]:
    def inner(fn: SlotTransformFn) -> SlotTransformFn:
        _SLOT_CONTRIBUTORS[name] = SlotContributorRegistration(priority=priority, fn=fn)
        return fn

    return inner


@cached_nullary
def ordered_slot_contributors() -> tuple[SlotTransformFn, ...]:
    return tuple(
        reg.fn
        for _, reg in sorted(
            _SLOT_CONTRIBUTORS.items(),
            key=lambda kv: (kv[1].priority, kv[0]),
        )
    )
