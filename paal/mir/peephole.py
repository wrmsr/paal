"""Plain-MIR peepholes, run on a function after its runtime ops are expanded and before it is rendered."""
import typing as ta

from ..utils import dataclasses as dc
from .nodes import Alloc
from .nodes import Arg
from .nodes import Bin
from .nodes import Call
from .nodes import CasB
from .nodes import Cmp
from .nodes import Comment
from .nodes import Conv
from .nodes import Copy
from .nodes import Function
from .nodes import Inst
from .nodes import Jnz
from .nodes import Load
from .nodes import Macro
from .nodes import Phi
from .nodes import Ret
from .nodes import RetAddr
from .nodes import Store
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

    if isinstance(inst, (Bin, Cmp)):
        out: list[Temp] = []
        if isinstance(inst.lhs, Temp):
            out.append(inst.lhs)
        if isinstance(inst.rhs, Temp):
            out.append(inst.rhs)
        return iter(out)

    if isinstance(inst, Load):
        return iter((inst.addr,) if isinstance(inst.addr, Temp) else ())

    if isinstance(inst, Store):
        out = []
        if isinstance(inst.val, Temp):
            out.append(inst.val)
        if isinstance(inst.addr, Temp):
            out.append(inst.addr)
        return iter(out)

    if isinstance(inst, (Copy, Conv)):
        return iter((inst.src,) if isinstance(inst.src, Temp) else ())

    if isinstance(inst, Call):
        out = []
        if isinstance(inst.fn, Temp):
            out.append(inst.fn)
        for a in inst.args:
            if isinstance(a.val, Temp):
                out.append(a.val)
        return iter(out)

    if isinstance(inst, Phi):
        return iter([v for _, v in inst.incoming if isinstance(v, Temp)])

    if isinstance(inst, CasB):
        out = []
        if isinstance(inst.addr, Temp):
            out.append(inst.addr)
        if isinstance(inst.packed, Temp):
            out.append(inst.packed)
        return iter(out)

    if isinstance(inst, Macro):
        return iter([v for v in inst.args if isinstance(v, Temp)])

    if isinstance(inst, (Alloc, Comment, RetAddr)):
        return iter(())

    out = []
    for name in dc.field_names(type(inst)):
        if name != 'dst':
            out.extend(_temps(getattr(inst, name)))
    return iter(out)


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
            if isinstance(inst, (Bin, Cmp)):
                lhs = inst.lhs
                if isinstance(lhs, Temp):
                    uses[lhs] = uses.get(lhs, 0) + 1
                rhs = inst.rhs
                if isinstance(rhs, Temp):
                    uses[rhs] = uses.get(rhs, 0) + 1

            elif isinstance(inst, Load):
                addr = inst.addr
                if isinstance(addr, Temp):
                    uses[addr] = uses.get(addr, 0) + 1

            elif isinstance(inst, Store):
                val = inst.val
                if isinstance(val, Temp):
                    uses[val] = uses.get(val, 0) + 1
                addr = inst.addr
                if isinstance(addr, Temp):
                    uses[addr] = uses.get(addr, 0) + 1

            elif isinstance(inst, (Copy, Conv)):
                src = inst.src
                if isinstance(src, Temp):
                    uses[src] = uses.get(src, 0) + 1

            elif isinstance(inst, Call):
                cfn = inst.fn
                if isinstance(cfn, Temp):
                    uses[cfn] = uses.get(cfn, 0) + 1
                for a in inst.args:
                    av = a.val
                    if isinstance(av, Temp):
                        uses[av] = uses.get(av, 0) + 1

            elif isinstance(inst, Phi):
                for _, pv in inst.incoming:
                    if isinstance(pv, Temp):
                        uses[pv] = uses.get(pv, 0) + 1

            elif isinstance(inst, CasB):
                addr = inst.addr
                if isinstance(addr, Temp):
                    uses[addr] = uses.get(addr, 0) + 1
                packed = inst.packed
                if isinstance(packed, Temp):
                    uses[packed] = uses.get(packed, 0) + 1

            elif isinstance(inst, Macro):
                for mv in inst.args:
                    if isinstance(mv, Temp):
                        uses[mv] = uses.get(mv, 0) + 1

            elif not isinstance(inst, (Alloc, Comment, RetAddr)):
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
