"""Plain-MIR peepholes, run on a function after its runtime ops are expanded and before it is rendered."""
import typing as ta

from ..utils.dataclasses import field_names
from .nodes import Arg
from .nodes import Cmp
from .nodes import Function
from .nodes import Inst
from .nodes import Jnz
from .nodes import Ret
from .nodes import Temp


##


def _temps(x: ta.Any) -> ta.Iterator[Temp]:
    if isinstance(x, Temp):
        yield x
    elif isinstance(x, Arg):
        yield from _temps(x.val)
    elif isinstance(x, tuple):
        for y in x:
            yield from _temps(y)


def inst_uses(inst: Inst) -> ta.Iterator[Temp]:
    """The temps an instruction reads (every operand field but its `dst`)."""

    for name in field_names(type(inst)):
        if name != 'dst':
            yield from _temps(getattr(inst, name))


def sink_compares(fn: Function) -> int:
    """
    Move each compare whose only use is its own block's branch to the end of that block (docs/55); returns how many
    moved. The backend fuses a compare into the conditional jump that consumes it - `cmp; jcc` - only when no other
    flag-setting instruction comes between them; the lowering often computes something else in between (a slot
    address for the path taken, the next guard's operand), and each such compare was materialized instead: `cmp;
    setcc; movzx; ...; cmp $0; jcc`. A compare reads only SSA values, each defined once and before it, so it can run
    anywhere later in its block.
    """

    uses: dict[Temp, int] = {}
    for blk in fn.blocks:
        for inst in blk.insts:
            for temp in inst_uses(inst):
                uses[temp] = uses.get(temp, 0) + 1
        term = blk.term
        if isinstance(term, Jnz) and isinstance(term.cond, Temp):
            uses[term.cond] = uses.get(term.cond, 0) + 1
        elif isinstance(term, Ret) and isinstance(term.value, Temp):
            uses[term.value] = uses.get(term.value, 0) + 1

    moved = 0
    for blk in fn.blocks:
        term = blk.term
        if not (isinstance(term, Jnz) and isinstance(term.cond, Temp) and uses.get(term.cond) == 1):
            continue
        for k in range(len(blk.insts) - 1, -1, -1):
            inst = blk.insts[k]
            if isinstance(inst, Cmp) and inst.dst == term.cond:
                if k != len(blk.insts) - 1:
                    del blk.insts[k]
                    blk.insts.append(inst)
                    moved += 1
                break
    return moved
