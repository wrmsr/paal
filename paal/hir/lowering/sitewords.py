"""
Words of memory that are a compile's own: named in its code by address, kept for as long as that code. A site's
cache - which the code reads in line, and the runtime fills where the code missed.

The memory never moves: a word's address is good from the moment it is given until the last reference to this
object goes, which is when the compiled code's metadata does.
"""
import ctypes


##


_WORD = 8
_BLOCK_WORDS = 64


class SiteWords:
    __slots__ = (
        '_blocks',
        '_free',
        '_next',
        '_count',
    )

    def __init__(self) -> None:
        super().__init__()

        self._blocks: list[bytearray] = []
        self._free = 0
        self._next = 0
        self._count = 0

    def words(self, count: int = 1, initial: int = 0) -> int:
        """The address of `count` new words, one after another, each holding `initial`."""

        if count > self._free:
            size = max(count, _BLOCK_WORDS)
            # Private non-resized bytearray: fixed C buffer address, zero GC-tracked objects.
            block = bytearray(size * _WORD)
            self._blocks.append(block)
            self._next = ctypes.addressof(ctypes.c_char.from_buffer(block))
            self._free = size

        addr = self._next
        self._next += count * _WORD
        self._free -= count
        self._count += count
        if initial:
            for at in range(count):
                ctypes.c_uint64.from_address(addr + at * _WORD).value = initial

        return addr

    def detach(self) -> bytearray | list[bytearray] | None:
        """
        Release the backing buffer(s) as a minimal GC-free keepalive: `None` if unused, the bare `bytearray`
        (non-GC-tracked) for the common single-block case, or a clean-heap list of `bytearray`s.
        """

        n = len(self._blocks)
        if n == 0:
            return None
        if n == 1:
            return self._blocks[0]
        return list(self._blocks)

    def adopt_clean(self) -> bytearray | list[bytearray] | None:
        return self.detach()

    def __len__(self) -> int:
        return self._count
