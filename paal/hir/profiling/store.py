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

from ...pool import CleanPool


##


_WORD = 8
_CHUNK_WORDS = 64
_UINT64_ARRAYS: dict[int, ta.Any] = {n: ctypes.c_uint64 * n for n in range(1, 17)}
_PROBE_IDS: dict[str, int] = {
    'receivers': 0,
    'operand_types': 1,
    'callees': 2,
    'executions': 3,
    'branches': 4,
}


def _probe_id(probe: str) -> int:
    pid = _PROBE_IDS.get(probe)
    if pid is None:
        pid = len(_PROBE_IDS)
        _PROBE_IDS[probe] = pid

    return pid


class Words(ta.NamedTuple):
    addr: int
    n: int


class ProfileStore:
    __slots__ = (
        '_lock',
        '_index',
        '_chunks',
        '_free',
        '_next',
    )

    def __init__(self) -> None:
        super().__init__()

        self._lock = threading.Lock()

        # Packed int key `(offset << 4) | probe_id` -> packed int `(addr << 8) | count`
        # (zero GC-tracked inner tuples per probe site).
        self._index: dict[int, int] = {}
        # the memory: private non-resized bytearrays (fixed C buffer addresses, not GC-tracked)
        self._chunks: list[ta.Any] = []
        self._free = 0  # words left in the last block
        self._next = 0  # ... and the address of the first of them

    @property
    def has_entries(self) -> bool:
        return bool(self._index)

    def words(self, probe: str, offset: int, count: int) -> int:
        """The address of `probe`'s words for the instruction at `offset`: `count` of them, zero when first given."""

        key = (offset << 4) | _probe_id(probe)
        with self._lock:
            have = self._index.get(key)
            if have is not None:
                have_n = have & 0xFF
                if have_n != count:
                    raise ValueError(f'{probe} at {offset} has {have_n} words, not {count}')
                return have >> 8

            if count > self._free:
                size = max(count, _CHUNK_WORDS)
                block = bytearray(size * _WORD)
                self._chunks.append(block)
                self._next = ctypes.addressof(ctypes.c_char.from_buffer(block))
                self._free = size

            addr = self._next
            self._next += count * _WORD
            self._free -= count
            self._index[key] = (addr << 8) | count
            return addr

    def read(self, probe: str, offset: int) -> tuple[int, ...] | None:
        """The words as they stand - written meanwhile, perhaps; each read whole - or None where none were given."""

        pid = _PROBE_IDS.get(probe)
        if pid is None:
            return None
        with self._lock:
            have = self._index.get((offset << 4) | pid)
        if have is None:
            return None
        n = have & 0xFF
        addr = have >> 8
        arr_ty = _UINT64_ARRAYS.get(n)
        if arr_ty is None:
            arr_ty = ctypes.c_uint64 * n
        return tuple(arr_ty.from_address(addr))

    def read_bytes(self, probe: str, offset: int) -> bytes | None:
        """Raw little-endian word bytes for `(probe, offset)` (non-GC-tracked snapshot for fast equality checks)."""

        pid = _PROBE_IDS.get(probe)
        if pid is None:
            return None
        with self._lock:
            have = self._index.get((offset << 4) | pid)
        if have is None:
            return None
        return ctypes.string_at(have >> 8, (have & 0xFF) * _WORD)

    def address_and_count(self, probe: str, offset: int) -> tuple[int, int]:
        """The native address and word count of `(probe, offset)` if already allocated, else `(0, 0)`."""

        pid = _PROBE_IDS.get(probe)
        if pid is None:
            return (0, 0)
        with self._lock:
            have = self._index.get((offset << 4) | pid)
        return (have >> 8, have & 0xFF) if have is not None else (0, 0)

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

        pid = _PROBE_IDS.get(probe)
        if pid is None:
            return []
        with self._lock:
            return sorted(k >> 4 for k in self._index if (k & 0xF) == pid)

    def __len__(self) -> int:
        with self._lock:
            return sum(v & 0xFF for v in self._index.values())


_STORE_POOL: CleanPool[ProfileStore] = CleanPool(ProfileStore, batch=128)


def new_profile_store() -> ProfileStore:
    """Return a clean-heap `ProfileStore` so long-lived probe metadata never pins temporary compiler segments."""

    return _STORE_POOL.acquire()


def recycle_profile_store(store: ProfileStore) -> None:
    """Return an unused clean-heap `ProfileStore` (zero allocated probe words) to the pool."""

    if not store.has_entries and not store._chunks:  # noqa: SLF001
        _STORE_POOL.recycle(store)
