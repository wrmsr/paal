"""
What a site was planned against: the record a guarded fast path is compiled from - a receiver type and where its
attribute lives, a known callee, a global's cell. Planned from recorded feedback by this package's planners (with the
_rt layer's analysis of the real types), consumed by whichever engine lowers the site, and kept in the compiled
metadata for observability.
"""
import ctypes
import typing as ta

from ..pool import CleanPool
from ..pool import new_dict


##


class MethodCacheEntry(ta.NamedTuple):
    """A method-form LOAD_ATTR site's cached method."""

    type_addr: int
    version: int
    func_addr: int
    keys_version: int = 0
    valid_offset: int = 0
    class_receiver: int = 0

    @property
    def guards_shadowing(self) -> bool:
        return self.keys_version != 0 and self.class_receiver == 0


class BuiltinCall(ta.NamedTuple):
    """A CALL of a builtin function recorded by feedback (docs/50, 55)."""

    kind: str
    func_addr: int
    abc_meta_addr: int = 0
    abc_meta_version: int = 0
    abc_check_addr: int = 0


class KnownCall(ta.NamedTuple):
    """A CALL whose callee the plan pinned (docs/54, 55)."""

    code_addr: int
    state_addr: int
    expected_self: int
    is_generator: bool = False


class GlobalCell(ta.NamedTuple):
    """A readout of one LOAD_GLOBAL site's cell (docs/42, 55); see PaalGlobalCell in _rt/helpers.cc."""

    guard: int
    entry: int
    throttle: int
    ref: int = 0
    watch_throttle: int = 0

    @property
    def filled(self) -> bool:
        return self.guard != 0

    @property
    def watched(self) -> str | None:
        if self.ref == 0:
            return None
        return {1: 'immortal', 3: 'deferred'}.get(self.ref & 3, 'owned')

    @property
    def is_builtin(self) -> bool:
        return self.filled and (self.guard & 0xFFFF_FFFF) != 0


class RecordCtor(ta.NamedTuple):
    """A CALL constructing a NamedTuple or dataclass directly (docs/45, 86, 87)."""

    type_addr: int
    version: int
    nfields: int
    new_fn_addr: int
    new_code_addr: int
    kind: str = 'tuple'
    stores_addr: int = 0
    cell_addr: int = 0
    meta_addr: int = 0
    meta_version: int = 0
    field_map: tuple[tuple[int, int], ...] = ()
    field_names: frozenset[str] = frozenset()
    init_fn: ta.Any = None


class CCall(ta.NamedTuple):
    """A CALL of a C callable made directly from generated code (docs/54)."""

    kind: str
    nargs: int


class SuperAttrEntry(ta.NamedTuple):
    """A method-form LOAD_SUPER_ATTR resolved to a pinned method descriptor (docs/54)."""

    class_addr: int
    version: int
    attr_addr: int


class GlobalCacheCells:
    """
    The LOAD_GLOBAL / watched-cell cache array (docs/42, 55): five machine words per site (PaalGlobalCell), zeroed,
    whose addresses are baked into generated code. Kept alive by compiled metadata for the code's lifetime and
    unregistered from the dict watcher on release.
    """

    __slots__ = (
        '_index',
        '_nbytes',
        '_release',
        '_addr',
        '_buf',
    )

    _WORDS = 5
    _WORD = 8

    def __init__(
            self,
            offsets: ta.Iterable[int | tuple[int, int]],
            *,
            alloc: ta.Callable[[int], int] | None = None,
            release: ta.Callable[[int, int], None] | None = None,
    ) -> None:
        super().__init__()

        self._init_cells(offsets, alloc=alloc, release=release)

    def _init_cells(
            self,
            offsets: ta.Iterable[int | tuple[int, int]],
            *,
            alloc: ta.Callable[[int], int] | None = None,
            release: ta.Callable[[int, int], None] | None = None,
    ) -> None:
        index: dict[int | tuple[int, int], int] = new_dict()
        for off in offsets:
            if off not in index:
                index[off] = len(index)

        self._index = index
        self._nbytes = max(1, len(self._index)) * self._WORDS * self._WORD
        self._release: ta.Callable[[int, int], None] | None = None
        self._buf: bytearray | None = None
        if alloc is not None and release is not None:
            self._addr = alloc(self._nbytes)
            self._release = release
        else:
            self._buf = bytearray(self._nbytes)
            self._addr = ctypes.addressof(ctypes.c_char.from_buffer(self._buf))

    @classmethod
    def _empty_shell(cls) -> GlobalCacheCells:
        obj = object.__new__(cls)
        obj._index = {}
        obj._nbytes = 0
        obj._release = None
        obj._addr = 0
        obj._buf = None
        return obj

    @classmethod
    def pooled(
            cls,
            offsets: ta.Iterable[int | tuple[int, int]],
            *,
            alloc: ta.Callable[[int], int] | None = None,
            release: ta.Callable[[int, int], None] | None = None,
    ) -> GlobalCacheCells:
        obj = _CELLS_POOL.acquire()
        obj._init_cells(offsets, alloc=alloc, release=release)  # noqa: SLF001
        return obj

    def __del__(self) -> None:
        release, self._release = getattr(self, '_release', None), None
        if release is not None:
            release(self._addr, self._nbytes)

    @property
    def watchable(self) -> bool:
        return self._release is not None

    @property
    def offsets(self) -> ta.KeysView[int | tuple[int, int]]:
        return self._index.keys()

    def addr(self, offset: int | tuple[int, int]) -> int:
        return self._addr + self._index[offset] * self._WORDS * self._WORD

    def read(self, offset: int | tuple[int, int]) -> GlobalCell:
        raw = ctypes.string_at(self.addr(offset), self._WORDS * self._WORD)
        return GlobalCell(*(
            int.from_bytes(raw[k * self._WORD:(k + 1) * self._WORD], 'little') for k in range(self._WORDS)))


_CELLS_POOL: CleanPool[GlobalCacheCells] = CleanPool(GlobalCacheCells._empty_shell, batch=64)  # noqa: SLF001
