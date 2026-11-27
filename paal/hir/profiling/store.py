"""
The words a code object's probes record into.

One store per code object, made with its first compile and kept with every compile after it (the compiled code's
metadata holds it: the words live as long as any code that writes them). A probe's words for an instruction are
handed out the first time they are asked for and stay where they are - their address is in machine code - so a
later compile that records the same thing goes on where the earlier one stopped, and one that records something
new simply asks for more.
"""
import ctypes
import threading
import typing as ta


##


_WORD = 8
_CHUNK_WORDS = 64
_CHUNK_ARRAY = ctypes.c_char * (_CHUNK_WORDS * _WORD)
_UINT64_ARRAYS: dict[int, ta.Any] = {n: ctypes.c_uint64 * n for n in range(1, 17)}


class Words(ta.NamedTuple):
    addr: int
    n: int


class ProfileStore:
    def __init__(self) -> None:
        super().__init__()

        self._lock = threading.Lock()
        # (probe's name, instruction's offset) -> its words
        self._index: dict[tuple[str, int], Words] = {}
        # the memory: blocks that never move or shrink, each pinned by a view over it
        self._chunks: list[ta.Any] = []
        self._free = 0  # words left in the last block
        self._next = 0  # ... and the address of the first of them

    def words(self, probe: str, offset: int, count: int) -> int:
        """The address of `probe`'s words for the instruction at `offset`: `count` of them, zero when first given."""

        key = (probe, offset)
        with self._lock:
            have = self._index.get(key)
            if have is not None:
                if have.n != count:
                    raise ValueError(f'{probe} at {offset} has {have.n} words, not {count}')
                return have.addr
            if count > self._free:
                size = max(count, _CHUNK_WORDS)
                block = bytearray(size * _WORD)
                arr_ty = _CHUNK_ARRAY if size == _CHUNK_WORDS else (ctypes.c_char * len(block))
                view = arr_ty.from_buffer(block)  # (pins the bytearray: it cannot be resized)
                self._chunks.append(view)
                self._next = ctypes.addressof(view)
                self._free = size
            addr = self._next
            self._next += count * _WORD
            self._free -= count
            self._index[key] = Words(addr, count)
            return addr

    def read(self, probe: str, offset: int) -> tuple[int, ...] | None:
        """The words as they stand - written meanwhile, perhaps; each read whole - or None where none were given."""

        with self._lock:
            have = self._index.get((probe, offset))
        if have is None:
            return None
        arr_ty = _UINT64_ARRAYS.get(have.n)
        if arr_ty is None:
            arr_ty = ctypes.c_uint64 * have.n
        return tuple(arr_ty.from_address(have.addr))

    def offsets(self, probe: str) -> list[int]:
        """The instructions `probe` has words for."""

        with self._lock:
            return sorted(offset for name, offset in self._index if name == probe)

    def __len__(self) -> int:
        with self._lock:
            return sum(w.n for w in self._index.values())
