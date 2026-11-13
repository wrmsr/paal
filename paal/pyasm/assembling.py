"""
The shared assembler base: a CodeBuffer plus label management. Arch assemblers add an `emit(...)` that encodes one
instruction into the buffer and the named mnemonic conveniences; branch-to-label handling (fixed-width patches on arm64,
rel8/rel32 relaxation on amd64) is arch-specific and lives in the subclasses.
"""
import typing as ta

from .buffers import CodeBuffer
from .fragments import Fragment
from .labels import Label
from .relocations import Relocation


##


class AssemblerBase:
    def __init__(self) -> None:
        super().__init__()

        self._buf = CodeBuffer()

    @property
    def buffer(self) -> CodeBuffer:
        return self._buf

    def label(self, name: str | None = None) -> Label:
        return self._buf.new_label(name)

    def bind(self, label: Label | None = None, name: str | None = None) -> Label:
        if label is None:
            label = self._buf.new_label(name)
        self._buf.bind(label)
        return label

    def put_bytes(self, data: bytes, relocations: ta.Sequence[Relocation] = ()) -> None:
        self._buf.put(data, relocations)

    def align(self, alignment: int) -> None:
        # Standard fillers are static: a bound callback here would make the buffer own its assembler in a cycle.
        self._buf.align(alignment, self._alignment_filler)

    @staticmethod
    def _alignment_filler(size: int) -> bytes:
        return bytes(size)

    def finish(self, *, alignment: int = 1) -> Fragment:
        return self._buf.finish(alignment=alignment)
