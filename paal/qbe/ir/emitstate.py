"""
Contents-agnostic, type-safe cross-function emission state store (`EmitState` / `EmitKey`).

Holds emitter-defined persistent state across functions in one compilation unit (local label counters, float-constant
stash, DWARF file table, instruction encoding memos) without `EmitState` knowing anything about its consumers.
"""
import typing as ta

from ...utils import dataclasses as dc


T = ta.TypeVar('T')
U = ta.TypeVar('U')


##


_NOT_SET = object()


class EmitKey(ta.Generic[T]):
    @dc.dataclass(frozen=True, slots=True)
    class Factory(ta.Generic[U]):
        fn: ta.Callable[[EmitState], U]

        def __call__(self, state: EmitState) -> U:
            return self.fn(state)

    _default: T | Factory[T] = ta.cast(ta.Any, _NOT_SET)

    @ta.final
    def __new__(cls):
        raise TypeError


class EmitState:
    """Contents-agnostic typed key/value store for cross-function emission state."""

    __slots__ = ('_storage',)

    def __init__(self) -> None:
        super().__init__()

        self._storage: dict[type[EmitKey], ta.Any] = {}

    def __getitem__(self, key: type[EmitKey[T]]) -> T:
        try:
            return self._storage[key]
        except KeyError:
            if (dfl := key._default) is _NOT_SET:  # noqa: SLF001
                raise
            if isinstance(dfl, EmitKey.Factory):
                dfl = dfl(self)
            self._storage[key] = dfl
            return dfl

    @ta.overload
    def get(self, key: type[EmitKey[T]], default: U) -> T | U: ...

    @ta.overload
    def get(self, key: type[EmitKey[T]]) -> T | None: ...

    def get(self, key, default=None):
        return self._storage.get(key, default)

    def __setitem__(self, key: type[EmitKey[T]], value: T) -> None:
        self._storage[key] = value

    def __delitem__(self, key: type[EmitKey[T]]) -> None:
        del self._storage[key]
