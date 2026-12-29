"""
Which outcomes a conditional jump (`POP_JUMP_IF_*`) saw in first-tier execution.

Four words per branch instruction: counts of `None`, `False`, `True`, and any other object. For `POP_JUMP_IF_NONE`/
`POP_JUMP_IF_NOT_NONE`, `word[0]` vs `word[1]+word[2]+word[3]` is exact for every Python object. For
`POP_JUMP_IF_FALSE`/`POP_JUMP_IF_TRUE`, CPython 3.15 always precedes the branch with `TO_BOOL` or a bool-producing op
so `word[3]` stays 0 and `word[0]+word[1]` vs `word[2]` is exact; any nonzero `word[3]` keeps both arms live.
"""
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ....mir.nodes import Ty
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import VirtualBoundMethod
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualFunc
from ...ir.ops import VirtualTuple
from ...ir.reps import Rep
from ...ir.values import Value
from ...lowering.assets import RuntimeAssets
from ...lowering.mirstate import MirEmitter
from ..probes import Lookup
from ..probes import Probe
from ..probes import kind


##


_BRANCH_OPS = frozenset({
    'POP_JUMP_IF_FALSE',
    'POP_JUMP_IF_TRUE',
    'POP_JUMP_IF_NONE',
    'POP_JUMP_IF_NOT_NONE',
})


@kind
class Branches(Probe[tuple[int, int, int, int]]):
    name = 'branches'

    def watches(self, instr: DecodedInstr) -> ta.Sequence[int] | None:
        if instr.opinfo.name in _BRANCH_OPS:
            return (0,)
        return None

    def words(self, instr: DecodedInstr) -> int:
        return 4

    def record(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            seen: ta.Sequence[Value],
            words: int,
    ) -> None:
        b = mir.b
        v = seen[0]
        if isinstance(v, ConstBool):
            slot = b.copy(words + (16 if v.value else 8))
            b.store(b.add(b.load(slot, ty=Ty.L, atomic='relaxed'), 1), slot, ty=Ty.L, atomic='relaxed')

        elif v.rep is Rep.BOOL:
            # 0 -> word[1] (offset 8, False), 1 -> word[2] (offset 16, True); zero extra CFG blocks.
            slot = b.add(b.copy(words + 8), b.shl(b.extuw(mir.val(v)), 3))
            b.store(b.add(b.load(slot, ty=Ty.L, atomic='relaxed'), 1), slot, ty=Ty.L, atomic='relaxed')

        elif isinstance(v, Const):
            off = 0 if v.obj is None else (8 if v.obj is False else (16 if v.obj is True else 24))
            slot = b.copy(words + off)
            b.store(b.add(b.load(slot, ty=Ty.L, atomic='relaxed'), 1), slot, ty=Ty.L, atomic='relaxed')

        elif (
                v.rep in (Rep.INT, Rep.FLOAT) or
                isinstance(v, (VirtualBoundMethod, VirtualEmptyDict, VirtualFunc, VirtualTuple))
        ):
            slot = b.copy(words + 24)
            b.store(b.add(b.load(slot, ty=Ty.L, atomic='relaxed'), 1), slot, ty=Ty.L, atomic='relaxed')

        else:
            b.call(assets.helper('ll_profile_branch'), [(Ty.L, b.copy(words)), (Ty.L, mir.obj(v))], ty=None)

    def read(self, words: ta.Sequence[int], look: Lookup) -> tuple[int, int, int, int]:
        return (words[0], words[1], words[2], words[3])
