"""
The type each operand of an instruction has had: one type, or several.

For the instructions whose typed forms the lifter chooses by what their operands are - arithmetic and subscripts
(BINARY_OP), compares, truth tests, containment, attribute stores and deletes, `super()` reads, subscript stores,
loops made over an iterable. One word an operand.
"""
import dataclasses as dc
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ...ir.values import Value
from ...lowering.rules import Emitter
from ..emitting import NUMBER
from ..emitting import SEVERAL
from ..emitting import one_or_several
from ..emitting import record_now
from ..emitting import static_type
from ..emitting import type_of
from ..probes import Lookup
from ..probes import Probe
from ..probes import kind
from ..probes import single_operands


##


@dc.dataclass(frozen=True)
class Seen:
    """What one operand has been."""

    types: int  # how many: 0 (never run), 1, or 2 for more than one
    cls: type | None = None  # the one type, where there was one and it still lives
    number: bool = False  # True when types == 2 and only exact int and exact float were seen

    @property
    def one(self) -> type | None:
        return self.cls if self.types == 1 else None


WATCHED: frozenset[str] = frozenset({
    'BINARY_OP',
    'BINARY_SLICE',
    'COMPARE_OP',
    'UNARY_NEGATIVE',
    'UNARY_INVERT',
    'UNARY_NOT',
    'IS_OP',
    'CONTAINS_OP',
    'DELETE_ATTR',  # (owner)
    'LOAD_SUPER_ATTR',  # (the global `super`, the class, self)
    'STORE_SUBSCR',  # (value, container, key)
    'GET_ITER',  # (iterable)
    'UNPACK_SEQUENCE',  # (sequence)
    'FORMAT_SIMPLE',  # (value)
    'CONVERT_VALUE',  # (value)
})


@kind
class OperandTypes(Probe[tuple[Seen, ...]]):
    name = 'operand_types'

    def watches(self, instr: DecodedInstr) -> ta.Sequence[int] | None:
        if instr.opinfo.name == 'CALL' and instr.oparg in (1, 2):
            return (2,) if instr.oparg == 1 else (2, 3)
        if instr.opinfo.name not in WATCHED:
            return None
        return single_operands(instr) or None

    def record(self, e: Emitter, seen: ta.Sequence[Value], words: int) -> None:
        for k, v in enumerate(seen):
            word = words + 8 * k
            known = static_type(v)
            if known is not None:
                record_now(word, known)  # (a constant, a machine number: nothing to find out as the code runs)
            else:
                one_or_several(e, word, type_of(e, v), a_type=True)

    def read(self, words: ta.Sequence[int], look: Lookup) -> tuple[Seen, ...]:
        return tuple(
            Seen(0) if w == 0 else
            Seen(2) if w == SEVERAL else
            Seen(2, number=True) if w == NUMBER else
            Seen(1, look.type(w))
            for w in words
        )
