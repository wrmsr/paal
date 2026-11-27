"""
Per-compile watcher-driven dependency block: one native validity word shared by every elided global, type, and function
guard in a compiled artifact, zeroed atomically by CPython's dict/type/function watchers on mutation.
"""
import types
import typing as ta

from ... import _rt


##


class DepSet:
    """Owns one native `PaalDepBlock` and pins all watched objects until unregistered in `__del__`."""

    def __init__(self) -> None:
        super().__init__()

        self._addr: int = 0
        self._release = _rt.deps_release
        self._keep: list[object] = []
        self._globals: set[tuple[int, int, str, int]] = set()
        self._types: set[tuple[int, int]] = set()
        self._funcs: set[int] = set()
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
        key = (id(globals_), id(builtins_), name, id(expected))
        if key in self._globals:
            return True
        addr = self._ensure()
        if not _rt.deps_watch_global(addr, globals_, builtins_, name, expected):
            return False
        self._globals.add(key)
        self._keep.append((globals_, builtins_, expected))
        return True

    def watch_type(self, cls: type, version: int) -> bool:
        if not version:
            return False
        key = (id(cls), version)
        if key in self._types:
            return True
        addr = self._ensure()
        if not _rt.deps_watch_type(addr, cls, version):
            return False
        self._types.add(key)
        self._has_watched_type = True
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
        key = id(func)
        if key in self._funcs:
            return True
        addr = self._ensure()
        if not _rt.deps_watch_func(addr, func, code, defaults, kwdefaults, version):
            return False
        self._funcs.add(key)
        self._has_watched_func = True
        self._keep.append((func, code, defaults, kwdefaults))
        return True

    def release(self) -> None:
        addr = self._addr
        if addr:
            self._addr = 0
            self._release(addr)
            self._keep.clear()

    def __del__(self) -> None:
        addr = getattr(self, '_addr', 0)
        if addr:
            self._addr = 0
            release = getattr(self, '_release', None)
            if release is not None:
                release(addr)
            keep: ta.Any = getattr(self, '_keep', None)
            if keep is not None:
                keep.clear()
