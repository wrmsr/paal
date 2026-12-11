"""
CodeBuffer accumulates assembled output as a sequence of pieces: literal bytes (with relocations), label bindings,
alignment padding, fixed-size patches (e.g. arm64 branches awaiting a label offset), and variable-size relaxable items
(e.g. amd64 jmp/jcc that may be rel8 or rel32). Literal bytes put one after another are one piece - a run - so the
layout walks the labels, branches and alignments of a buffer, not its every instruction.

`finish()` runs the classic grow-only relaxation fixpoint: lay every piece out, let each relaxable item grow if its
current form cannot reach its target, and repeat until stable. Growth monotonicity guarantees termination (and is
checked - a shrinking item is a bug, and we fail closed on it). Then everything is rendered into a Fragment.
"""
import abc
import itertools
import typing as ta

from ..utils import check
from ..utils.abstract import Abstract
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
    """A run of literal bytes: every `put` since the last piece of another kind."""

    def __init__(self) -> None:
        super().__init__()

        self.data = bytearray()
        # each with where in the run the data it came with starts: its offset is relative to that
        self.relocations: list[tuple[int, Relocation]] = []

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
        self._run: _BytesPiece | None = None  # the last piece, while that is literal bytes

    #

    def new_label(self, name: str | None = None) -> Label:
        return Label(name)

    def bind(self, label: Label) -> None:
        if label in self._bound:
            raise LabelError(f'label already bound: {label!r}')
        self._bound.add(label)
        self._pieces.append(_BindPiece(label))
        self._run = None

    def ensure_run_data(self) -> bytearray:
        run = self._run
        if run is None:
            run = self._run = _BytesPiece()
            self._pieces.append(run)
        return run.data

    def put(self, data: bytes, relocations: ta.Sequence[Relocation] = ()) -> None:
        if relocations:
            n = len(data)
            for r in relocations:
                check.arg(0 <= r.offset <= n, lambda: f'relocation offset {r.offset} outside data')
        if (run := self._run) is None:
            run = self._run = _BytesPiece()
            self._pieces.append(run)
        if relocations:
            start = len(run.data)
            run.relocations.extend([(start, r) for r in relocations])
        run.data += data if type(data) is bytes else bytes(data)

    def put_patch(self, length: int, encoder: PatchEncoder) -> None:
        check.arg(length > 0)

        self._pieces.append(_PatchPiece(length, encoder))
        self._run = None

    def put_relaxable(self, item: RelaxableItem) -> None:
        self._pieces.append(_RelaxablePiece(item))
        self._run = None

    def align(self, alignment: int, filler: AlignmentFiller = fill_zeros) -> None:
        check.arg(alignment > 0)

        self._pieces.append(_AlignmentPiece(alignment, filler))
        self._run = None

    #

    def _lay_out(self) -> tuple[list[int], dict[Label, int]]:
        pieces = self._pieces

        # What the passes below want of the pieces: each one's size (a relaxable's as last asked - it is asked again
        # whenever it has been offered the chance to grow), which piece each label is, the relaxables to offer, and the
        # pieces whose size is where they land (the alignments), to be asked for it every pass.
        sizes: list[int] = []
        binds: dict[Label, int] = {}
        relaxables: list[tuple[int, RelaxableItem]] = []
        placed: list[int] = []
        for i, p in enumerate(pieces):
            if isinstance(p, _BindPiece):
                sizes.append(0)
                binds[p.label] = i
            elif isinstance(p, _BytesPiece):
                sizes.append(len(p.data))
            elif isinstance(p, _RelaxablePiece):
                sizes.append(p.item.size())
                relaxables.append((i, p.item))
            elif isinstance(p, _PatchPiece):
                sizes.append(p.length)
            else:
                sizes.append(0)
                placed.append(i)

        offsets: list[int] = []

        def resolve(l: Label) -> int:
            try:
                return offsets[binds[l]]
            except KeyError:
                raise LabelError(f'label not bound in this buffer: {l!r}') from None

        while True:
            # each piece's offset is the sum of the sizes before it: a running sum from one placed piece to the next
            offsets.clear()
            pos = 0
            start = 0
            for i in placed:
                offsets.extend(itertools.accumulate(sizes[start:i], initial=pos))
                pos = offsets[-1]
                pos += pieces[i].size_at(pos)
                start = i + 1
            offsets.extend(itertools.accumulate(sizes[start:], initial=pos))
            offsets.pop()  # (where the buffer ends)

            changed = False
            for i, item in relaxables:
                if item.relax(offsets[i], resolve):
                    changed = True
                size = item.size()
                if size < sizes[i]:
                    check.state(False, 'relaxable items may only grow')
                sizes[i] = size

            if not changed:
                return offsets, {l: offsets[i] for l, i in binds.items()}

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
            if len(out) != off:
                check.state(False)

            if isinstance(p, _BindPiece):
                pass

            elif isinstance(p, _BytesPiece):
                out += p.data
                for start, r in p.relocations:
                    if isinstance(r.target, Label) and r.target not in label_offsets:
                        raise LabelError(f'relocation targets label not bound in this buffer: {r.target!r}')
                    relocations.append(r.shifted(off + start))

            elif isinstance(p, _RelaxablePiece):
                data = p.item.encode(off, resolve)
                check.state(len(data) == p.item.size(), 'relaxable item encoded wrong size')
                out += data

            elif isinstance(p, _PatchPiece):
                data = p.encoder(off, resolve)
                check.state(len(data) == p.length, 'patch encoder returned wrong size')
                out += data

            elif isinstance(p, _AlignmentPiece):
                pad = p.size_at(off)
                if pad:
                    fill = p.filler(pad)
                    check.state(len(fill) == pad, 'alignment filler returned wrong size')
                    out += fill

            else:
                raise TypeError(p)

        return Fragment(
            data=bytes(out),
            relocations=tuple(relocations),
            label_offsets=label_offsets,
            alignment=alignment,
        )
