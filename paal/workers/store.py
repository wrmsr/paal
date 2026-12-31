"""
Generic typed lazy container for scope-bound resources (e.g. a scratch thread's burst lifetime).

`ScopedStore` intentionally has zero knowledge of what types live inside it or how they are constructed: owners create
and clear the store at a scope boundary, while consumers lazily request their own typed entry via `store[CacheType]`
or `store.get_or_create(CacheType, factory)`.
"""
import typing as ta


T = ta.TypeVar('T')


##


_MISSING: ta.Any = object()


class ScopedStore:
    """Typed lazy container keyed by resource class; `.clear()` invokes `.clear()` on entries that define it."""

    __slots__ = ('_items',)

    def __init__(self) -> None:
        super().__init__()

        self._items: dict[type, ta.Any] = {}

    def get(self, ty: type[T]) -> T | None:
        val = self._items.get(ty, _MISSING)
        if val is _MISSING:
            return None
        return ta.cast('T', val)

    def get_or_create(
            self,
            ty: type[T],
            factory: ta.Callable[[], T] | None = None,
    ) -> T:
        val = self._items.get(ty, _MISSING)
        if val is not _MISSING:
            return ta.cast('T', val)

        created = factory() if factory is not None else ty()
        self._items[ty] = created
        return created

    def __getitem__(self, ty: type[T]) -> T:
        return self.get_or_create(ty)

    def __contains__(self, ty: type) -> bool:
        return ty in self._items

    def __len__(self) -> int:
        return len(self._items)

    def clear(self) -> None:
        items = self._items
        if not items:
            return
        values = list(items.values())
        items.clear()
        for val in values:
            clear_fn = getattr(val, 'clear', None)
            if callable(clear_fn):
                clear_fn()
