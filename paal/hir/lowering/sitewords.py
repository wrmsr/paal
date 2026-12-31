"""
Words of memory that are a compile's own: named in its code by address, kept for as long as that code. A site's
cache - which the code reads in line, and the runtime fills where the code missed.

The memory never moves: a word's address is good from the moment it is given until the last reference to this
object goes, which is when the compiled code's metadata does.

Backed by non-GC `_rt.RawWords` (C `calloc` buffers with zero-copy `adopt_clean()` ownership transfer) so scratch
compiles never pin mimalloc `OBJ` segments with retained `bytearray` objects.
"""
from ... import _rt


##


_WORD = 8
_BLOCK_WORDS = 64


class SiteWords:
    __slots__ = (
        '_blocks',
        '_free',
        '_next',
        '_count',
        '_cur',
        '_cur_idx',
    )

    def __init__(self) -> None:
        super().__init__()

        self._blocks: list[_rt.RawWords] = []
        self._free = 0
        self._next = 0
        self._count = 0
        self._cur: _rt.RawWords | None = None
        self._cur_idx = 0

    def words(self, count: int = 1, initial: int = 0) -> int:
        """The address of `count` new words, one after another, each holding `initial`."""

        if count > self._free:
            size = max(count, _BLOCK_WORDS)
            block = _rt.RawWords(size)
            self._blocks.append(block)
            self._cur = block
            self._cur_idx = 0
            self._next = block.addr
            self._free = size

        addr = self._next
        idx = self._cur_idx
        self._next += count * _WORD
        self._cur_idx = idx + count
        self._free -= count
        self._count += count
        if initial and self._cur is not None:
            cur = self._cur
            for at in range(count):
                cur.write_u64(idx + at, initial)

        return addr

    def words_from(self, values: tuple[int, ...] | list[int]) -> int:
        """Allocate `len(values)` contiguous 64-bit words initialized from signed/unsigned `values`."""

        count = len(values)
        addr = self.words(count, 0)
        if count and self._cur is not None:
            cur = self._cur
            base_idx = self._cur_idx - count
            for at, v in enumerate(values):
                cur.write_u64(base_idx + at, v & 0xFFFFFFFFFFFFFFFF)
        return addr

    def detach(self) -> _rt.RawWords | tuple[_rt.RawWords, ...] | None:
        """
        Release the backing buffer(s) as a minimal GC-free keepalive: `None` if unused, the bare `_rt.RawWords`
        (non-GC) for the common single-block case, or a tuple of `_rt.RawWords`.
        """

        n = len(self._blocks)
        if n == 0:
            return None
        if n == 1:
            return self._blocks[0]
        return tuple(self._blocks)

    def adopt_clean(self) -> _rt.RawWords | tuple[_rt.RawWords, ...] | None:
        n = len(self._blocks)
        if n == 0:
            return None
        if n == 1:
            return self._blocks[0].adopt_clean()
        return tuple(b.adopt_clean() for b in self._blocks)

    def __len__(self) -> int:
        return self._count
