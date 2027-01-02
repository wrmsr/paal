"""
The type each operand of an instruction has had: one type, or several.

For the instructions whose typed forms the lifter chooses by what their operands are - arithmetic and subscripts
(BINARY_OP), compares, truth tests, containment, attribute stores and deletes, `super()` reads, subscript stores,
loops made over an iterable. One word an operand.
"""
import array as _array
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ....utils import dataclasses as dc
from ...ir.values import Value
from ...lowering.assets import RuntimeAssets
from ...lowering.mirstate import MirEmitter
from ..emitting import record_operand_seen
from ..probes import Lookup
from ..probes import Probe
from ..probes import kind
from ..probes import single_operands
from ..tags import ARRAY_DBL
from ..tags import ARRAY_FLOAT
from ..tags import ARRAY_FLT
from ..tags import ARRAY_INT
from ..tags import ARRAY_INT_B
from ..tags import ARRAY_INT_H
from ..tags import ARRAY_INT_I
from ..tags import ARRAY_INT_Q
from ..tags import ARRAY_INT_U16
from ..tags import ARRAY_INT_U32
from ..tags import BIG_INT
from ..tags import IMPURE_TUPLE
from ..tags import NUMBER
from ..tags import SEVERAL


##


@dc.dataclass(frozen=True, slots=True)
class Seen:
    """What one operand has been."""

    types: int  # how many: 0 (never run), 1, or 2 for more than one
    cls: type | None = None  # the one type, where there was one and it still lives
    number: bool = False  # True when types == 2 and only exact int and exact float were seen
    big_int: bool = False  # True when types == 1, cls is int, and a >= 2**60 (3+ digit) int was seen
    array_elem: type | None = None  # int/float when types == 1, cls is array.array, and one element kind was seen
    array_tc: str = ''  # exact single array.array format ('i', 'I', 'q', 'B', 'd') when observed, else ''
    impure_tuple: bool = False  # True when types == 1, cls is tuple, and a non-pure-key tuple was seen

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
    'STORE_SLICE',  # (value, container, start, stop)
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
        if instr.opinfo.name == 'CALL_KW' and instr.oparg == 3:
            return (2, 3)
        if instr.opinfo.name == 'LIST_EXTEND':
            return (instr.oparg,)
        if instr.opinfo.name not in WATCHED:
            return None
        return single_operands(instr) or None

    def record(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            seen: ta.Sequence[Value],
            words: int,
    ) -> None:
        for k, v in enumerate(seen):
            record_operand_seen(mir, assets, words + 8 * k, v)

    def read(self, words: ta.Sequence[int], look: Lookup) -> tuple[Seen, ...]:
        return tuple(
            Seen(0) if w == 0 else
            Seen(2) if w == SEVERAL else
            Seen(2, number=True) if w == NUMBER else
            Seen(1, int, big_int=True) if w == BIG_INT else
            Seen(1, _array.array, array_elem=int) if w == ARRAY_INT else
            Seen(1, _array.array, array_elem=int, array_tc='i') if w == ARRAY_INT_I else
            Seen(1, _array.array, array_elem=int, array_tc='I') if w == ARRAY_INT_U32 else
            Seen(1, _array.array, array_elem=int, array_tc='q') if w == ARRAY_INT_Q else
            Seen(1, _array.array, array_elem=int, array_tc='B') if w == ARRAY_INT_B else
            Seen(1, _array.array, array_elem=int, array_tc='h') if w == ARRAY_INT_H else
            Seen(1, _array.array, array_elem=int, array_tc='H') if w == ARRAY_INT_U16 else
            Seen(1, _array.array, array_elem=float, array_tc='d') if w == ARRAY_DBL else
            Seen(1, _array.array, array_elem=float, array_tc='f') if w == ARRAY_FLT else
            Seen(1, _array.array, array_elem=float) if w == ARRAY_FLOAT else
            Seen(1, tuple, impure_tuple=True) if w == IMPURE_TUPLE else
            Seen(1, look.type(w))
            for w in words
        )
