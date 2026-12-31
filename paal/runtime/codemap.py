"""Weak identity-keyed mapping for live `types.CodeType` objects (docs/42)."""
import threading
import types
import typing as ta
import weakref


V = ta.TypeVar('V')


##


class _CodeRef(weakref.ref):
    __slots__ = ('_key',)
    _key: int

    def __new__(
            cls,
            obj: types.CodeType,
            callback: ta.Callable[[weakref.ref], None],
            key: int,
    ) -> ta.Self:
        self = super().__new__(cls, obj, callback)
        self._key = key
        return self

    def __init__(
            self,
            obj: types.CodeType,
            callback: ta.Callable[[weakref.ref], None],
            key: int,
    ) -> None:
        pass


class CodeMap(ta.Generic[V]):
    """
    A weak mapping keyed by code object IDENTITY (docs/42). Code objects compare and hash by value: the same source
    exec'd twice, or two dataclasses' generated __init__ with the same fields, give distinct but equal code objects, and
    a WeakKeyDictionary keyed by them shares one entry between both - each one's compile overwriting the other's
    metadata, and the first to die deleting the entry the other still uses. Entries go away with their code object.
    """

    def __init__(self) -> None:
        super().__init__()

        # (re-entrant: _drop_ref is a weakref callback, and a collection can run one on a thread that is inside one of
        # the locked regions below - which, with a plain lock, then waits for itself)
        self._lock = threading.RLock()
        self._entries: dict[int, list[ta.Any]] = {}
        # Single bound callback shared across all entries (eliminates per-entry closure + cell allocations on GC heap).
        self._cb: ta.Callable[[weakref.ref], None] = self._drop_ref

    # Entries leave the dict under the lock but are released after it: releasing one can free metadata whose keepalives
    # held the last reference to another code object, whose callback then re-enters _drop_ref.

    def _drop_ref(self, ref: weakref.ref) -> None:
        # a dead code's callback: remove its entry - unless the address was already reused by a newer code's entry
        # (avoid module-global lookups like `ta.cast` here: weakref callbacks may run during interpreter shutdown)
        key = ref._key  # type: ignore[attr-defined]  # noqa: SLF001
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None and entry[0] is ref:
                del self._entries[key]
            else:
                entry = None
        del entry

    def get(self, code: types.CodeType) -> V | None:
        entry = self._entries.get(id(code))
        if entry is None or entry[0]() is not code:
            return None
        return ta.cast('V', entry[1])

    def __setitem__(self, code: types.CodeType, value: V) -> None:
        key = id(code)
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None and entry[0]() is code:
                old: ta.Any = entry[1]
                entry[1] = value
            else:
                old = entry
                self._entries[key] = [_CodeRef(code, self._cb, key), value]
        del old

    def pop(self, code: types.CodeType) -> V | None:
        key = id(code)
        with self._lock:
            entry = self._entries.get(key)
            if entry is None or entry[0]() is not code:
                return None
            del self._entries[key]
            return ta.cast('V', entry[1])

    def clear(self) -> None:
        with self._lock:
            old = self._entries
            self._entries = {}
        del old

    def __len__(self) -> int:
        return len(self._entries)

    def by_address(self, addr: int) -> types.CodeType | None:
        """The live code object at this address, if this map holds it - never a dereference of `addr` itself."""

        entry = self._entries.get(addr)
        if entry is None:
            return None
        code = entry[0]()
        return code if code is not None and id(code) == addr else None

    def codes(self) -> list[types.CodeType]:
        return [c for entry in list(self._entries.values()) if (c := entry[0]()) is not None]

    def reset_lock_after_fork(self) -> None:
        self._lock = threading.RLock()
