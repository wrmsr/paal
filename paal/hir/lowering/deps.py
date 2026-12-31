"""
Per-compile watcher-driven dependency block: one native validity word shared by every elided global, type, and function
guard in a compiled artifact, zeroed atomically by CPython's dict/type/function watchers on mutation.
"""
import types

from ... import _rt
from ...workers.threads import is_scratch_thread


##


class DepSet:
    """Owns one native `PaalDepBlock` and pins all watched objects until unregistered in `__del__`."""

    __slots__ = (
        '_addr',
        '_release',
        '_keep',
        '_globals',
        '_types',
        '_funcs',
        '_has_watched_func',
        '_has_watched_type',
    )

    def __init__(self) -> None:
        super().__init__()

        self._addr: int = 0
        self._release = _rt.deps_release
        self._keep: list[object] | tuple[object, ...] = ()
        self._globals: set[tuple[int, int, str, int]] | None = None
        self._types: set[tuple[int, int]] | None = None
        self._funcs: set[int] | None = None
        self._has_watched_func: bool = False
        self._has_watched_type: bool = False

    def _ensure(self) -> int:
        if not self._addr:
            self._addr = _rt.deps_alloc()
        return self._addr

    @property
    def addr(self) -> int:
        return self._addr

    @property
    def has_deps(self) -> bool:
        return bool(self._addr)

    @property
    def has_watched_func(self) -> bool:
        return self._has_watched_func

    @property
    def has_watched_type(self) -> bool:
        return self._has_watched_type

    def is_valid(self) -> bool:
        return not self._addr or _rt.deps_is_valid(self._addr)

    def watch_global(self, globals_: dict, builtins_: dict, name: str, expected: object) -> bool:
        if self._globals is None:
            self._globals = set()
        key = (id(globals_), id(builtins_), name, id(expected))
        if key in self._globals:
            return True
        addr = self._ensure()
        if not _rt.deps_watch_global(addr, globals_, builtins_, name, expected):
            return False
        self._globals.add(key)
        if not isinstance(self._keep, list):
            self._keep = list(self._keep)
        self._keep.extend((globals_, builtins_, expected))
        return True

    def watch_type(self, cls: type, version: int) -> bool:
        if not version:
            return False
        if self._types is None:
            self._types = set()
        key = (id(cls), version)
        if key in self._types:
            return True
        addr = self._ensure()
        if not _rt.deps_watch_type(addr, cls, version):
            return False
        self._types.add(key)
        self._has_watched_type = True
        if not isinstance(self._keep, list):
            self._keep = list(self._keep)
        self._keep.append(cls)
        return True

    def watch_func(
            self,
            func: types.FunctionType,
            code: types.CodeType,
            defaults: tuple | None,
            kwdefaults: dict | None,
            version: int,
    ) -> bool:
        if self._funcs is None:
            self._funcs = set()
        key = id(func)
        if key in self._funcs:
            return True
        addr = self._ensure()
        if not _rt.deps_watch_func(addr, func, code, defaults, kwdefaults, version):
            return False
        self._funcs.add(key)
        self._has_watched_func = True
        if not isinstance(self._keep, list):
            self._keep = list(self._keep)
        self._keep.append(func)
        self._keep.append(code)
        if defaults is not None:
            self._keep.append(defaults)
        if kwdefaults is not None:
            self._keep.append(kwdefaults)
        return True

    def finalize(self) -> None:
        """Drop compile-time deduplication sets once lowering is complete to shrink GC footprint."""

        self._globals = None
        self._types = None
        self._funcs = None
        if isinstance(self._keep, list):
            seen: set[int] = set()
            uniq: list[object] = []
            for obj in self._keep:
                oid = id(obj)
                if oid not in seen:
                    seen.add(oid)
                    uniq.append(obj)

            if is_scratch_thread():
                # Mutate the scratch list in place instead of allocating a new tuple on the compiler thread's heap.
                self._keep[:] = uniq
            else:
                self._keep = tuple(uniq) if uniq else ()

    def adopt_clean(self) -> DepSet:
        """Move ownership of this C watcher block into a fresh `DepSet` allocated on the current (clean) thread."""

        out = DepSet()
        out._addr = (self._addr + 1) - 1 if self._addr > 256 else self._addr
        out._release = self._release
        out._keep = tuple(self._keep) if self._keep else ()
        out._has_watched_func = self._has_watched_func
        out._has_watched_type = self._has_watched_type
        # Disarm the scratch shell's C finalizer ONLY; leave `_keep`/`_globals`/`_types`/`_funcs` intact so they are
        # freed on `paal-scratch` (via `ScratchRunner`'s `hold`), never pushing scratch lists/tuples into `paal-jit`'s
        # CPython freelists.
        self._addr = 0
        return out

    def release(self) -> None:
        addr = self._addr
        if addr:
            self._addr = 0
            self._release(addr)
            self._keep = ()

    def __del__(self) -> None:
        addr = getattr(self, '_addr', 0)
        if addr:
            self._addr = 0
            release = getattr(self, '_release', None)
            if release is not None:
                release(addr)
            self._keep = ()


def new_depset() -> DepSet:
    return DepSet()


def recycle_depset(ds: DepSet) -> None:
    if not ds.has_deps:
        ds._globals = None  # noqa: SLF001
        ds._types = None  # noqa: SLF001
        ds._funcs = None  # noqa: SLF001
        if isinstance(ds._keep, list):  # noqa: SLF001
            ds._keep.clear()  # noqa: SLF001
