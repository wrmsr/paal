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

    # Collect only `Cmp` instructions that are not already last in their block and feed that block's `Jnz` directly.
    # Keyed by `Temp.name` (pre-hashed `str`) so we avoid hashing every `Temp` in the function or building a full
    # use-count map over non-candidate temps.
    cands: dict[str, tuple[ta.Any, int]] = {}
    for blk in fn.blocks:
        term = blk.term
        if type(term) is not Jnz or type(term.cond) is not Temp:
            continue
        insts = blk.insts
        n_insts = len(insts)
        if n_insts < 2:
            continue
        cond_name = term.cond.name
        last = insts[n_insts - 1]
        if type(last) is Cmp and last.dst.name == cond_name:
            continue
        for k in range(n_insts - 2, -1, -1):
            inst = insts[k]
            if type(inst) is Cmp and inst.dst.name == cond_name:
                cands[cond_name] = (blk, k)
                break

    if not cands:
        return 0

    temp_cls = Temp
    jnz_cls = Jnz
    ret_cls = Ret
    for blk in fn.blocks:
        for inst in blk.insts:
            if isinstance(inst, (Bin, Cmp)):
                lhs = inst.lhs
                if type(lhs) is temp_cls and lhs.name in cands:
                    cands.pop(lhs.name, None)
                rhs = inst.rhs
                if type(rhs) is temp_cls and rhs.name in cands:
                    cands.pop(rhs.name, None)

            elif isinstance(inst, Load):
                addr = inst.addr
                if type(addr) is temp_cls and addr.name in cands:
                    cands.pop(addr.name, None)

            elif isinstance(inst, Store):
                val = inst.val
                if type(val) is temp_cls and val.name in cands:
                    cands.pop(val.name, None)
                addr = inst.addr
                if type(addr) is temp_cls and addr.name in cands:
                    cands.pop(addr.name, None)

            elif isinstance(inst, (Copy, Conv)):
                src = inst.src
                if type(src) is temp_cls and src.name in cands:
                    cands.pop(src.name, None)

            elif isinstance(inst, Call):
                cfn = inst.fn
                if type(cfn) is temp_cls and cfn.name in cands:
                    cands.pop(cfn.name, None)
                for a in inst.args:
                    av = a.val
                    if type(av) is temp_cls and av.name in cands:
                        cands.pop(av.name, None)

            elif isinstance(inst, Phi):
                for _, pv in inst.incoming:
                    if type(pv) is temp_cls and pv.name in cands:
                        cands.pop(pv.name, None)

            elif isinstance(inst, CasB):
                addr = inst.addr
                if type(addr) is temp_cls and addr.name in cands:
                    cands.pop(addr.name, None)
                packed = inst.packed
                if type(packed) is temp_cls and packed.name in cands:
                    cands.pop(packed.name, None)

            elif isinstance(inst, Macro):
                for mv in inst.args:
                    if type(mv) is temp_cls and mv.name in cands:
                        cands.pop(mv.name, None)

            elif not isinstance(inst, (Alloc, Comment, RetAddr)):
                for temp in inst_uses(inst):
                    if temp.name in cands:
                        cands.pop(temp.name, None)

        term = blk.term
        if type(term) is jnz_cls:
            cond = term.cond
            if type(cond) is temp_cls and (hit := cands.get(cond.name)) is not None and hit[0] is not blk:
                cands.pop(cond.name, None)
        elif type(term) is ret_cls:
            rv = term.value
            if type(rv) is temp_cls and rv.name in cands:
                cands.pop(rv.name, None)

        if not cands:
            return 0

    moved = 0
    for blk, k in cands.values():
        inst = blk.insts.pop(k)
        blk.insts.append(inst)
        moved += 1
    return moved
