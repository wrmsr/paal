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
import bisect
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

    __slots__ = ()

    @abc.abstractmethod
    def size(self) -> int:
        raise NotImplementedError

    @abc.abstractmethod
    def relax(self, offset: int, resolve: LabelResolver) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def encode(self, offset: int, resolve: LabelResolver) -> bytes:
        raise NotImplementedError

    def is_fixed(self) -> bool:
        """Return True once this item has reached its maximum size and cannot grow on subsequent passes."""

        return False


##


class _Piece(Abstract):
    __slots__ = ()

    @abc.abstractmethod
    def size_at(self, offset: int) -> int:
        raise NotImplementedError


@ta.final
class _BytesPiece(_Piece):
    """A run of literal bytes: every `put` since the last piece of another kind."""

    __slots__ = ('data', 'relocations')

    def __init__(self) -> None:
        self.data = bytearray()
        # each with where in the run the data it came with starts: its offset is relative to that
        self.relocations: list[tuple[int, Relocation]] = []

    def size_at(self, offset: int) -> int:
        return len(self.data)


@ta.final
class _BindPiece(_Piece):
    __slots__ = ('label',)

    def __init__(self, label: Label) -> None:
        self.label = label

    def size_at(self, offset: int) -> int:
        return 0


@ta.final
class _AlignmentPiece(_Piece):
    __slots__ = ('alignment', 'filler')

    def __init__(self, alignment: int, filler: AlignmentFiller) -> None:
        self.alignment = alignment
        self.filler = filler

    def size_at(self, offset: int) -> int:
        return -offset % self.alignment


@ta.final
class _PatchPiece(_Piece):
    __slots__ = ('length', 'encoder')

    def __init__(self, length: int, encoder: PatchEncoder) -> None:
        self.length = length
        self.encoder = encoder

    def size_at(self, offset: int) -> int:
        return self.length


@ta.final
class _RelaxablePiece(_Piece):
    __slots__ = ('item',)

    def __init__(self, item: RelaxableItem) -> None:
        self.item = item

    def size_at(self, offset: int) -> int:
        return self.item.size()


##


class CodeBuffer:
    __slots__ = ('_pieces', '_bound', '_run')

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
                if not (0 <= r.offset <= n):
                    raise ValueError(f'relocation offset {r.offset} outside data')
            if (run := self._run) is None:
                run = self._run = _BytesPiece()
                self._pieces.append(run)
            start = len(run.data)
            run.relocations.extend((start, r) for r in relocations)
            run.data += data if type(data) is bytes else bytes(data)
            return
        if (run := self._run) is None:
            run = self._run = _BytesPiece()
            self._pieces.append(run)
        run.data += data if type(data) is bytes else bytes(data)

    def put_patch(self, length: int, encoder: PatchEncoder) -> None:
        if length <= 0:
            raise ValueError('patch length must be positive')

        self._pieces.append(_PatchPiece(length, encoder))
        self._run = None

    def put_relaxable(self, item: RelaxableItem) -> None:
        self._pieces.append(_RelaxablePiece(item))
        self._run = None

    def align(self, alignment: int, filler: AlignmentFiller = fill_zeros) -> None:
        if alignment <= 0:
            raise ValueError('alignment must be positive')

        self._pieces.append(_AlignmentPiece(alignment, filler))
        self._run = None

    #

    def _lay_out(self) -> tuple[list[int], dict[Label, int]]:  # noqa: C901
        pieces = self._pieces

        # Pass 0: compute initial offsets, sizes, label positions, and alignments in a single walk. Buffers without
        # relaxables (all of arm64) and buffers whose relaxables stay at initial size finish after pass 0.
        offsets: list[int] = []
        sizes: list[int] = []
        label_offsets: dict[Label, int] = {}
        binds_list: list[tuple[Label, int]] = []
        relaxables: list[tuple[int, RelaxableItem, int]] = []
        placed_idx: list[int] = []
        placed_align: list[int] = []
        pos = 0
        for i, p in enumerate(pieces):
            offsets.append(pos)
            if type(p) is _BytesPiece:
                sz = len(p.data)
                sizes.append(sz)
                pos += sz
            elif type(p) is _BindPiece:
                sizes.append(0)
                label_offsets[p.label] = pos
                binds_list.append((p.label, i))
            elif type(p) is _PatchPiece:
                sz = p.length
                sizes.append(sz)
                pos += sz
            elif type(p) is _RelaxablePiece:
                sz = p.item.size()
                sizes.append(sz)
                relaxables.append((i, p.item, sz))
                pos += sz
            elif type(p) is _AlignmentPiece:
                sizes.append(0)
                placed_idx.append(i)
                placed_align.append(p.alignment)
                pos += -pos % p.alignment
            else:
                sizes.append(0)
                placed_idx.append(i)
                placed_align.append(0)
                pos += p.size_at(pos)

        if not relaxables:
            return offsets, label_offsets

        def resolve0(l: Label) -> int:
            try:
                return label_offsets[l]
            except KeyError:
                raise LabelError(f'label not bound in this buffer: {l!r}') from None

        # Run pass 0 relaxation directly against label_offsets.
        changed = False
        n_pieces = len(pieces)
        first_changed = n_pieces
        active: list[tuple[int, RelaxableItem]] = []
        for i, item, old_sz in relaxables:
            if item.relax(offsets[i], resolve0):
                changed = True
                if i < first_changed:
                    first_changed = i
            sz = item.size()
            if sz < old_sz:
                check.state(False, 'relaxable items may only grow')
            if sz != old_sz:
                sizes[i] = sz
                if i < first_changed:
                    first_changed = i
            if not item.is_fixed():
                active.append((i, item))

        if not changed:
            return offsets, label_offsets

        binds: dict[Label, int] = dict(binds_list)

        def resolve(l: Label) -> int:
            try:
                return offsets[binds[l]]
            except KeyError:
                raise LabelError(f'label not bound in this buffer: {l!r}') from None

        while True:
            # Only pieces strictly after `first_changed` can have moved.
            start = first_changed + 1
            if start < n_pieces:
                pos = offsets[first_changed] + sizes[first_changed]
                del offsets[start:]
                if placed_idx:
                    pi = bisect.bisect_left(placed_idx, start)
                    for k in range(pi, len(placed_idx)):
                        idx = placed_idx[k]
                        offsets.extend(itertools.accumulate(sizes[start:idx], initial=pos))
                        pos = offsets[-1]
                        al = placed_align[k]
                        pos += (-pos % al) if al else pieces[idx].size_at(pos)
                        start = idx + 1
                offsets.extend(itertools.accumulate(sizes[start:], initial=pos))
                offsets.pop()

            changed = False
            first_changed = n_pieces
            next_active: list[tuple[int, RelaxableItem]] = []
            for i, item in active:
                old_sz = sizes[i]
                grew = item.relax(offsets[i], resolve)
                if grew:
                    changed = True
                    if i < first_changed:
                        first_changed = i
                sz = item.size()
                if sz < old_sz:
                    check.state(False, 'relaxable items may only grow')
                if sz != old_sz:
                    sizes[i] = sz
                    if i < first_changed:
                        first_changed = i
                if not grew or not item.is_fixed():
                    next_active.append((i, item))
            active = next_active

            if not changed:
                return offsets, {l: offsets[i] for l, i in binds_list}

    def finish(self, *, alignment: int = 1) -> Fragment:  # noqa: C901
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

            if type(p) is _BytesPiece:
                out += p.data
                if p.relocations:
                    for start, r in p.relocations:
                        if isinstance(r.target, Label) and r.target not in label_offsets:
                            raise LabelError(f'relocation targets label not bound in this buffer: {r.target!r}')
                        relocations.append(r.shifted(off + start))

            elif type(p) is _BindPiece:
                pass

            elif type(p) is _PatchPiece:
                data = p.encoder(off, resolve)
                if len(data) != p.length:
                    check.state(False, 'patch encoder returned wrong size')
                out += data

            elif type(p) is _RelaxablePiece:
                data = p.item.encode(off, resolve)
                if len(data) != p.item.size():
                    check.state(False, 'relaxable item encoded wrong size')
                out += data

            elif type(p) is _AlignmentPiece:
                pad = -off % p.alignment
                if pad:
                    fill = p.filler(pad)
                    if len(fill) != pad:
                        check.state(False, 'alignment filler returned wrong size')
                    out += fill

            else:
                raise TypeError(p)

        return Fragment(
            data=bytes(out),
            relocations=tuple(relocations),
            label_offsets=label_offsets,
            alignment=alignment,
        )
