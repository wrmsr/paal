"""Abstract base `Arm64OperandField` and shared relocation/encoding helpers for arm64 operand fields."""
import abc
import typing as ta

from .....utils import dataclasses as dc
from .....utils.abstract import Abstract
from ....lite.relocations import RelocationKind
from ....relocations import Relocation
from ....relocations import SymbolRef


EncodedOperand: ta.TypeAlias = tuple[int, Relocation | None]


##


def reloc(kind: RelocationKind, ref: SymbolRef) -> Relocation:
    return Relocation(0, kind, ref.name, ref.addend)


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_options(no_gc=True)
class Arm64OperandField(Abstract):

    @property
    @abc.abstractmethod
    def bit_mask(self) -> int:
        raise NotImplementedError

    @abc.abstractmethod
    def matches(self, v: ta.Any) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def encode(self, v: ta.Any) -> EncodedOperand:
        raise NotImplementedError

    @abc.abstractmethod
    def decode(self, word: int) -> ta.Any:
        raise NotImplementedError
