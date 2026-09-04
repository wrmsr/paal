"""
CodeBuffer accumulates assembled output as a sequence of pieces: literal bytes (with relocations), label bindings,
alignment padding, fixed-size patches (e.g. arm64 branches awaiting a label offset), and variable-size relaxable items
(e.g. amd64 jmp/jcc that may be rel8 or rel32).

`finish()` runs the classic grow-only relaxation fixpoint: lay every piece out, let each relaxable item grow if its
current form cannot reach its target, and repeat until stable. Growth monotonicity guarantees termination (and is
checked - a shrinking item is a bug, and we fail closed on it). Then everything is rendered into a Fragment.
"""
import abc
import typing as ta

from .._utils import check
from .._utils.abstract import Abstract
from .errors import LabelError
from .fragments import Fragment
from .labels import Label
from .relocations import Relocation


LabelResolver: ta.TypeAlias = ta.Callable[[Label], int]

# Called at finish time with (piece_offset, resolver); must return exactly the declared length.
PatchEncoder: ta.TypeAlias = ta.Callable[[int, LabelResolver], bytes]

# Called with a pad size; must return exactly that many bytes (e.g. arch nop sequences).
AlignmentFiller: ta.TypeAlias = ta.Callable[[int], bytes]


##


def fill_zeros(size: int) -> bytes:
    return bytes(size)


##


class RelaxableItem(Abstract):
    """
    A variable-size item. `relax` may only ever grow the item (returning True when it did); sizes shrinking between
    layout passes would break fixpoint termination.
    """

    @abc.abstractmethod
    def size(self) -> int:
        raise NotImplementedError

    @abc.abstractmethod
    def relax(self, offset: int, resolve: LabelResolver) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def encode(self, offset: int, resolve: LabelResolver) -> bytes:
        raise NotImplementedError


##


class _Piece(Abstract):
    @abc.abstractmethod
    def size_at(self, offset: int) -> int:
        raise NotImplementedError


class _BytesPiece(_Piece):
    def __init__(self, data: bytes, relocations: tuple[Relocation, ...]) -> None:
        super().__init__()

        self.data = data
        self.relocations = relocations

    def size_at(self, offset: int) -> int:
        return len(self.data)


class _BindPiece(_Piece):
    def __init__(self, label: Label) -> None:
        super().__init__()

        self.label = label

    def size_at(self, offset: int) -> int:
        return 0


class _AlignmentPiece(_Piece):
    def __init__(self, alignment: int, filler: AlignmentFiller) -> None:
        super().__init__()

        self.alignment = alignment
        self.filler = filler

    def size_at(self, offset: int) -> int:
        return -offset % self.alignment


class _PatchPiece(_Piece):
    def __init__(self, length: int, encoder: PatchEncoder) -> None:
        super().__init__()

        self.length = length
        self.encoder = encoder

    def size_at(self, offset: int) -> int:
        return self.length


class _RelaxablePiece(_Piece):
    def __init__(self, item: RelaxableItem) -> None:
        super().__init__()

        self.item = item

    def size_at(self, offset: int) -> int:
        return self.item.size()


##


class CodeBuffer:
    def __init__(self) -> None:
        super().__init__()

        self._pieces: list[_Piece] = []
        self._bound: set[Label] = set()

    #

    def new_label(self, name: str | None = None) -> Label:
        return Label(name)

    def bind(self, label: Label) -> None:
        if label in self._bound:
            raise LabelError(f'label already bound: {label!r}')
        self._bound.add(label)
        self._pieces.append(_BindPiece(label))

    def put(self, data: bytes, relocations: ta.Sequence[Relocation] = ()) -> None:
        for r in relocations:
            check.arg(0 <= r.offset <= len(data), lambda: f'relocation offset {r.offset} outside data')
        self._pieces.append(_BytesPiece(bytes(data), tuple(relocations)))

    def put_patch(self, length: int, encoder: PatchEncoder) -> None:
        check.arg(length > 0)

        self._pieces.append(_PatchPiece(length, encoder))

    def put_relaxable(self, item: RelaxableItem) -> None:
        self._pieces.append(_RelaxablePiece(item))

    def align(self, alignment: int, filler: AlignmentFiller = fill_zeros) -> None:
        check.arg(alignment > 0)

        self._pieces.append(_AlignmentPiece(alignment, filler))

    #

    def _lay_out(self) -> tuple[list[int], dict[Label, int]]:
        offsets: list[int] = [0] * len(self._pieces)
        label_offsets: dict[Label, int] = {}

        def resolve(l: Label) -> int:
            try:
                return label_offsets[l]
            except KeyError:
                raise LabelError(f'label not bound in this buffer: {l!r}') from None

        while True:
            pos = 0
            for i, p in enumerate(self._pieces):
                offsets[i] = pos
                pos += p.size_at(pos)
                if isinstance(p, _BindPiece):
                    label_offsets[p.label] = offsets[i]

            changed = False
            for i, p in enumerate(self._pieces):
                if isinstance(p, _RelaxablePiece):
                    before = p.item.size()
                    if p.item.relax(offsets[i], resolve):
                        changed = True
                    check.state(p.item.size() >= before, 'relaxable items may only grow')

            if not changed:
                return offsets, label_offsets

    def finish(self, *, alignment: int = 1) -> Fragment:
        offsets, label_offsets = self._lay_out()

        def resolve(l: Label) -> int:
            try:
                return label_offsets[l]
            except KeyError:
                raise LabelError(f'label not bound in this buffer: {l!r}') from None

        out = bytearray()
        relocations: list[Relocation] = []

        for p, off in zip(self._pieces, offsets):
            check.state(len(out) == off)

            if isinstance(p, _BytesPiece):
                out += p.data
                for r in p.relocations:
                    if isinstance(r.target, Label) and r.target not in label_offsets:
                        raise LabelError(f'relocation targets label not bound in this buffer: {r.target!r}')
                    relocations.append(r.shifted(off))

            elif isinstance(p, _BindPiece):
                pass

            elif isinstance(p, _AlignmentPiece):
                pad = p.size_at(off)
                if pad:
                    fill = p.filler(pad)
                    check.state(len(fill) == pad, 'alignment filler returned wrong size')
                    out += fill

            elif isinstance(p, _PatchPiece):
                data = p.encoder(off, resolve)
                check.state(len(data) == p.length, 'patch encoder returned wrong size')
                out += data

            elif isinstance(p, _RelaxablePiece):
                data = p.item.encode(off, resolve)
                check.state(len(data) == p.item.size(), 'relaxable item encoded wrong size')
                out += data

            else:
                raise TypeError(p)

        return Fragment(
            data=bytes(out),
            relocations=tuple(relocations),
            label_offsets=label_offsets,
            alignment=alignment,
        )
