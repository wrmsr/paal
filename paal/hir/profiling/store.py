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

    def address_and_count(self, probe: str, offset: int) -> tuple[int, int]:
        """The native address and word count of `(probe, offset)` if already allocated, else `(0, 0)`."""

        with self._lock:
            have = self._index.get((probe, offset))
        return (have.addr, have.n) if have is not None else (0, 0)

    def merge_miss(self, miss_store: ProfileStore, probe: str, offset: int) -> bool:
        """
        Merge cold-path guard-miss observations for `(probe, offset)` from `miss_store` into this store.
        Returns `True` iff this store's words actually changed.
        """

        missed = miss_store.read(probe, offset)
        if not missed or not any(missed):
            return False
        n = len(missed)
        dst_addr = self.words(probe, offset, n)
        arr_ty = _UINT64_ARRAYS.get(n)
        if arr_ty is None:
            arr_ty = ctypes.c_uint64 * n
        dst = arr_ty.from_address(dst_addr)
        before = tuple(dst)
        if probe == 'receivers' and n == 6:
            cur = list(before)
            for w in missed:
                if w == 0:
                    continue
                if w == 1:  # SEVERAL
                    cur[5] = 1
                    break
                if w in cur:
                    continue
                for i in range(6):
                    if cur[i] == 0:
                        cur[i] = w
                        break
                    if cur[i] == 1:
                        break
                else:
                    cur[5] = 1
            after = tuple(cur)
        elif probe == 'operand_types':
            int_addr = id(int)
            float_addr = id(float)
            cur = list(before)
            for i in range(n):
                m = missed[i]
                c = cur[i]
                if m == 0 or m == c or c == 1:
                    continue
                if c == 0:
                    cur[i] = m
                elif m == 1:
                    cur[i] = 1
                elif c == 5:  # BIG_INT
                    cur[i] = 5 if m in (int_addr, 5) else 1
                elif m == 5:  # BIG_INT
                    cur[i] = 5 if c in (int_addr, 5) else 1
                elif c == 3:  # NUMBER (int | float)
                    cur[i] = 3 if m in (int_addr, float_addr, 3) else 1
                elif m == 3:
                    cur[i] = 3 if c in (int_addr, float_addr, 3) else 1
                elif {c, m} == {int_addr, float_addr}:
                    cur[i] = 3
                else:
                    cur[i] = 1
            after = tuple(cur)
        else:
            return False
        if after == before:
            return False
        for i, v in enumerate(after):
            dst[i] = v
        return True

    def offsets(self, probe: str) -> list[int]:
        """The instructions `probe` has words for."""

        with self._lock:
            return sorted(offset for name, offset in self._index if name == probe)

    def __len__(self) -> int:
        with self._lock:
            return sum(w.n for w in self._index.values())
