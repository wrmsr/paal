"""
Sections are the closed set of output containers asm knows about - text, data, rodata, bss - as mutable accumulators
of bytes (or, for bss, zerofill space) plus relocations. Anything fancier than these is deliberately unrepresentable.

Relocations entering a section must already be in final symbol-plus-addend form (Label targets are a Fragment-level
transient; Module.place_fragment rewrites them).
"""
import enum
import typing as ta

from ..utils import check
from ..utils.enum import Enum
from .bits import align_up
from .labels import Label
from .lite.errors import RelocationError
from .relocations import Relocation


##


class SectionKind(Enum):
    TEXT = enum.auto()
    DATA = enum.auto()
    RODATA = enum.auto()
    BSS = enum.auto()
    TDATA = enum.auto()
    TBSS = enum.auto()
    TLV_VARS = enum.auto()
    INIT_ARRAY = enum.auto()
    FINI_ARRAY = enum.auto()
    DEBUG_LINE = enum.auto()
    DEBUG_ABBREV = enum.auto()
    DEBUG_INFO = enum.auto()
    EH_FRAME = enum.auto()

    @property
    def is_zerofill(self) -> bool:
        return self in (SectionKind.BSS, SectionKind.TBSS)


class Section:
    def __init__(self, kind: SectionKind, *, alignment: int = 1) -> None:
        super().__init__()

        check.arg(alignment > 0)

        self._kind = kind
        self._alignment = alignment
        self._data = bytearray()
        self._zerofill_size = 0
        self._relocations: list[Relocation] = []
        self._entry_priorities: dict[int, int] = {}

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}({self._kind.name}, size={self.size})'

    #

    @property
    def kind(self) -> SectionKind:
        return self._kind

    @property
    def alignment(self) -> int:
        return self._alignment

    @property
    def size(self) -> int:
        if self._kind.is_zerofill:
            return self._zerofill_size
        return len(self._data)

    @property
    def data(self) -> bytes:
        check.state(not self._kind.is_zerofill, 'zerofill sections have no data')

        return bytes(self._data)

    @property
    def relocations(self) -> ta.Sequence[Relocation]:
        return tuple(self._relocations)

    @property
    def entry_priorities(self) -> ta.Mapping[int, int]:
        return self._entry_priorities

    def set_entry_priority(self, offset: int, priority: int) -> None:
        check.arg(offset >= 0)
        check.arg(priority >= 0)
        self._entry_priorities[offset] = priority

    #

    def request_alignment(self, alignment: int) -> None:
        check.arg(alignment > 0)

        self._alignment = max(self._alignment, alignment)

    def align_to(self, alignment: int, *, fill: bytes = b'\x00') -> int:
        """
        Pads the section up to `alignment` (cycling `fill`), bumps the section alignment to at least `alignment`,
        and returns the resulting offset.
        """

        check.arg(alignment > 0)
        self.request_alignment(alignment)

        if self._kind.is_zerofill:
            self._zerofill_size = align_up(self._zerofill_size, alignment)
            return self._zerofill_size

        check.arg(len(fill) > 0)
        pad = -len(self._data) % alignment
        if pad:
            self._data += (fill * ((pad // len(fill)) + 1))[:pad]
        return len(self._data)

    def put(self, data: bytes, relocations: ta.Sequence[Relocation] = ()) -> int:
        """Appends data (with section-relative-to-`data` relocations), returning the offset it was placed at."""

        check.state(not self._kind.is_zerofill, 'cannot put data in a zerofill section')

        base = len(self._data)
        self._data += data
        for r in relocations:
            check.arg(0 <= r.offset <= len(data), lambda: f'relocation offset {r.offset} outside data')
            if isinstance(r.target, Label):
                raise RelocationError(f'section relocations must target symbols, not labels: {r!r}')
            self._relocations.append(r.shifted(base))
        return base

    def reserve(self, size: int, *, alignment: int = 1) -> int:
        """Reserves zerofill space (bss only), returning the offset of the reservation."""

        check.state(self._kind.is_zerofill, 'can only reserve space in a zerofill section')
        check.arg(size >= 0)

        off = self.align_to(alignment)
        self._zerofill_size = off + size
        return off
