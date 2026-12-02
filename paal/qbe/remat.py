"""Rebuild cheap addresses and integer constants after global scheduling, before selection (docs/67)."""
from .bits import wrap64
from .cfg import iter_blks
from .cfg import loopiter
from .ops import O
from .types import CBITS
from .types import KL
from .types import KW
from .types import RCON
from .types import RMEM
from .types import RTMP
from .types import TMP0
from .types import Blk
from .types import Fn
from .types import Ins
from .types import Ref
from .types import is_reg
from .util import Context
from .util import new_tmp


##


def rematerialize(ctx: Context, fn: Fn, parameters: set[int]) -> bool:
    """
    Share small base+offset expressions only within a block and between calls. GVN/GCM otherwise keep these cheap
    values alive across many calls, often spilling them while their parameter base is still needed anyway.

    Integer constants can be rebuilt too, without extending any base's lifetime. Parameters were identified before
    ABI lowering: no dependency on frontend names or physical argument registers.
    Phi, terminator and memory operands retain their original definitions. Requires SSA; invalidates use lists.
    """

    definitions: list[tuple[Ins, int]] = []
    uses = [0] * fn.ntmp
    defs = [0] * fn.ntmp
    for b in iter_blks(fn):
        phi = b.phi
        while phi is not None:
            defs[phi.to.val] += 1
            phi = phi.link

        for i in b.ins:
            if i.to.type == RTMP and i.to.val >= TMP0:
                defs[i.to.val] += 1
                if i.op in (O.add, O.sub, O.copy) and i.cls in (KW, KL):
                    definitions.append((i, b.loop))

            for r in i.arg:
                if r.type == RTMP and r.val >= TMP0:
                    uses[r.val] += 1

    candidates: dict[int, Ins] = {}
    def_loop: dict[int, int] = {}
    for i, bloop in definitions:
        t = i.to.val
        if defs[t] != 1 or uses[t] < 2:
            continue

        if (
                i.op == O.copy and
                i.arg[0].type == RCON and fn.con[i.arg[0].val].type == CBITS
        ):
            candidates[t] = i
            def_loop[t] = bloop
            continue

        if i.op not in (O.add, O.sub) or i.cls != KL:
            continue
        base, offset = i.arg
        if base.type != RTMP or base.val not in parameters or offset.type != RCON:
            continue
        if defs[base.val] > 1:
            continue
        con = fn.con[offset.val]

        # A single small-immediate add/sub on both amd64 and arm64; no symbol or wide-constant materialization.
        if con.type == CBITS and -4095 <= wrap64(con.bits) <= 4095:
            candidates[t] = i
            def_loop[t] = bloop

    if not candidates:
        return False

    loop_with_call: set[int] = set()
    if fn.nblk > 0 and len(fn.rpo) >= fn.nblk and any(b.loop > 1 for b in iter_blks(fn)):
        has_call = [any(i.op == O.call for i in b.ins) for b in fn.rpo[:fn.nblk]]
        hdr_has_call: set[int] = set()

        def _mark_hdr(hd: Blk, blk: Blk) -> None:
            if has_call[blk.id]:
                hdr_has_call.add(hd.id)

        loopiter(fn, _mark_hdr)
        if hdr_has_call:
            def _mark_blk(hd: Blk, blk: Blk) -> None:
                if hd.id in hdr_has_call:
                    loop_with_call.add(blk.id)

            loopiter(fn, _mark_blk)

    for b in iter_blks(fn):
        in_call_free_loop = b.loop > 1 and b.id not in loop_with_call
        out: list[Ins] = []
        local: dict[int, Ref] = {}
        p = 0
        while p < len(b.ins):
            group = [b.ins[p]]
            p += 1
            if group[0].op == O.copy and is_reg(group[0].to):
                # ABI argument copies are parallel: compute every new operand before the whole group, including
                # an indirect call target. Inserting an add between copies would break the group's constraints.
                while p < len(b.ins) and b.ins[p].op == O.copy and is_reg(b.ins[p].to):
                    group.append(b.ins[p])
                    p += 1

                if p < len(b.ins) and b.ins[p].op == O.call:
                    group.append(b.ins[p])
                    p += 1

            elif group[0].op == O.sel0:
                # sel0 and its following sel1 instructions form one contiguous select group for instruction selection.
                while p < len(b.ins) and b.ins[p].op == O.sel1:
                    group.append(b.ins[p])
                    p += 1

            prefix: list[Ins] = []
            for i in group:
                for n, r in enumerate(i.arg):
                    if r.type != RTMP or r.val not in candidates:
                        continue
                    if in_call_free_loop and b.loop > def_loop[r.val]:
                        continue
                    replacement = local.get(r.val)
                    if replacement is None:
                        d = candidates[r.val]
                        replacement = new_tmp(ctx, 'remat', d.cls, fn)
                        prefix.append(Ins(d.op, d.cls, replacement, list(d.arg)))
                        local[r.val] = replacement

                    i.arg[n] = replacement

            out.extend(prefix)
            out.extend(group)
            if group[-1].op == O.call:
                local.clear()

        b.ins = out

    remaining: set[int] = set()
    work: list[Ref] = []
    for b in iter_blks(fn):
        for i in b.ins:
            work.extend(i.arg)
        work.append(b.jmp.arg)
        pphi = b.phi
        while pphi is not None:
            work.extend(pphi.arg)
            pphi = pphi.link

    while work:
        r = work.pop()
        if r.type == RTMP:
            remaining.add(r.val)

        elif r.type == RMEM:
            m = fn.mem[r.val]
            work.append(m.base)
            work.append(m.index)

    for b in iter_blks(fn):
        b.ins = [i for i in b.ins if i.to.val not in candidates or i.to.val in remaining]
    return True
