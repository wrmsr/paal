"""Parallel-move cycle breaking and call/boundary register shuffle emission for register allocation."""
from ...ir.bits import bit
from ...ir.check import check
from ...ir.check import nn
from ...ir.insbuf import emit
from ...ir.ops import O
from ...ir.types import KL
from ...ir.types import KV
from ...ir.types import RCALL
from ...ir.types import RSLOT
from ...ir.types import RTMP
from ...ir.types import SLOT
from ...ir.types import TMP
from ...ir.types import TMP0
from ...ir.types import Blk
from ...ir.types import Ins
from ...ir.types import R
from ...ir.types import Ref
from ...ir.types import Tmp
from ...ir.types import is_reg
from ...ir.types import kbase
from ...ir.types import ref_type
from ...ir.types import ref_val
from ...ir.types import req
from .state import U32_MASK
from .state import Pm
from .state import RMap
from .state import _Rega


##


def pmadd(ra: _Rega, src: Ref, dst: Ref, k: int) -> None:
    n = ra.npm
    if n == len(ra.pm):
        # An edge can have more spilled phi destinations than physical registers.
        ra.pm.append(Pm())
    pm = ra.pm[n]
    pm.src = src
    pm.dst = dst
    pm.cls = k
    ra.npm = n + 1


def pmcycle(ra: _Rega, path: list[Pm], start: int, used: int) -> None:
    # path[start:] is a cycle, with each source the next destination. A register swap
    # must preserve the widest value in the cycle. No target can swap two spill slots.
    k = path[start].cls
    spilled = False
    for j in range(start, len(path)):
        p = path[j]
        check(kbase(k) == kbase(p.cls))
        k |= p.cls
        if ref_type(p.dst) == RSLOT:
            spilled = True

    # On three-address targets a register cycle of length n >= 3 takes n+1 moves
    # through a scratch instead of 3*(n-1). Don't grow the set of callee saves.
    bank = ra.gpr_mask if kbase(k) == 0 else ra.fpr_mask
    regu = ra.regu_lo | (ra.regu_hi << 32)
    avail = (regu | ra.rsave_mask) & bank & ~used
    if not spilled and (ra.two_addr or len(path) - start == 2 or not avail):
        for j in range(len(path) - 1, start, -1):
            p = path[j]
            emit(ra.buf, O.swap, k, R, p.src, p.dst)
        return

    if avail:
        r = (avail & -avail).bit_length() - 1
        if r < 32:
            ra.regu_lo = (ra.regu_lo & U32_MASK) | (1 << r)
        else:
            ra.regu_hi = (ra.regu_hi & U32_MASK) | (1 << (r - 32))
        scratch = TMP(r)
    else:
        # Cycles never overlap in the emitted sequence. A single aligned slot per
        # function suffices (16 bytes for scalar/128-bit vector, vbytes for wider vectors),
        # even if the whole bank is live.
        fn = nn(ra.fn)
        if k == KV and ra.target.vbytes > 16:
            if ra.pm_vslot == R:
                ra.pm_vslot = SLOT(fn.slot)
                fn.tmp.append(Tmp(cls=KV, slot=fn.slot))  # include it in stack coloring
                fn.slot += ra.target.vbytes // 4  # keep the frame 16-byte aligned
            scratch = ra.pm_vslot
        else:
            if ra.pm_slot == R:
                ra.pm_slot = SLOT(fn.slot)
                ra.pm_slot_tid = len(fn.tmp)
                fn.tmp.append(Tmp(cls=KV if k == KV else KL, slot=fn.slot))  # include it in stack coloring
                fn.slot += 4  # keep the frame 16-byte aligned
            elif k == KV:
                fn.tmp[ra.pm_slot_tid].cls = KV
            scratch = ra.pm_slot

    last = path[-1]
    emit(ra.buf, O.copy, last.cls, last.dst, scratch, R)
    for j in range(len(path) - 2, start - 1, -1):
        p = path[j]
        emit(ra.buf, O.copy, p.cls, p.dst, p.src, R)
    emit(ra.buf, O.copy, last.cls, scratch, last.src, R)


def pmgen(ra: _Rega, live_regs: int = 0) -> None:
    npm = ra.npm
    if npm == 0:
        return
    pm = ra.pm
    if npm == 1:
        p = pm[0]
        if p.src != p.dst:
            emit(ra.buf, O.copy, p.cls, p.dst, p.src, R)
        return

    # Each destination has a single writer. Follow a chain of sources until it
    # reaches an external value, an earlier chain, or a cycle in this chain.
    pending: dict[Ref, Pm] = {}
    used = live_regs | ra.target.rglob
    for i in range(npm):
        p = pm[i]
        if 0 < p.src < TMP0:
            used |= 1 << p.src
        if 0 < p.dst < TMP0:
            used |= 1 << p.dst
        if p.src != p.dst:
            check(p.dst not in pending)
            pending[p.dst] = p

    path: list[Pm] = []
    for i in range(npm):
        dst = pm[i].dst
        if dst not in pending:
            continue
        path.clear()
        while (move := pending.pop(dst, None)) is not None:
            path.append(move)
            dst = move.src

        # emit() builds instructions backwards. Resolve any cycle first, so all
        # users of the original values execute before the cycle overwrites them.
        end = len(path)
        for j in range(end):
            if path[j].dst == dst:
                pmcycle(ra, path, j, used)
                end = j
                break
        for j in range(end - 1, -1, -1):
            p = path[j]
            emit(ra.buf, O.copy, p.cls, p.dst, p.src, R)


def move(ra: _Rega, r: int, to: Ref, m: RMap) -> None:
    to_r = ref_type(to) == RTMP and ref_val(to) == 0  # req(to, R)
    rfreed = -1 if to_r else ra.rfree(m, ref_val(to))
    if ((m.rmask_lo >> r) & 1) if r < 32 else ((m.rmask_hi >> (r - 32)) & 1):
        # r is used and not by to
        check(rfreed != r)
        t = m.rt[r]
        ra.rfree(m, t)
        if r < 32:
            bbit = 1 << r
            m.rmask_lo = (m.rmask_lo & U32_MASK) | bbit
            ra.ralloctry(m, t, False)
            m.rmask_lo = (m.rmask_lo & U32_MASK) & (U32_MASK ^ bbit)
        else:
            bbit = 1 << (r - 32)
            m.rmask_hi = (m.rmask_hi & U32_MASK) | bbit
            ra.ralloctry(m, t, False)
            m.rmask_hi = (m.rmask_hi & U32_MASK) & (U32_MASK ^ bbit)

    t = r if to_r else ref_val(to)
    ra.radd(m, t, r)


def regcpy(ra: _Rega, i: Ins) -> bool:
    return i.op == O.copy and is_reg(i.arg0)


def dopm(ra: _Rega, b: Blk, idx: int, m: RMap) -> int:
    t_ = ra.target
    reg = m.reg
    cts = m.ts
    m0_n = len(cts)
    m0_ts = ra.m0_ts
    m0_rs = ra.m0_rs
    for k in range(m0_n):
        t_k = cts[k]
        m0_ts[k] = t_k
        m0_rs[k] = reg[t_k]
    m0_rmask_lo = m.rmask_lo
    m0_rmask_hi = m.rmask_hi
    i1 = idx + 1
    i = idx + 1
    while True:
        i -= 1
        ins = b.ins[i]
        move(ra, ref_val(ins.arg0), ins.to, m)
        if not (i != 0 and regcpy(ra, b.ins[i - 1])):
            break

    check(m0_n <= len(cts))
    reserved = 0
    if i != 0 and (
            b.ins[i - 1].op == O.call or
            (b.ins[i - 1].op == O.coldmap and ref_type(b.ins[i - 1].arg1) == RCALL)
    ):
        call = b.ins[i - 1]
        call_clob = (
            t_.callclobber(call.arg1, None) & ~t_.rglob
            if (call.op == O.call and t_.callclobber is not None) else ra.rsave_mask
        )
        clobber = call_clob & ~nn(t_.retregs)(call.arg1, None)
        if clobber & (m.rmask_lo | (m.rmask_hi << 32)):
            # Evict live values in the original order, reserving each vacated register as we go.
            for rs in t_.rsave:
                if bit(rs) & clobber:
                    move(ra, rs, R, m)
        else:
            # No clobbered register holds a live value. Only arguments need mappings before
            # the call. Keep the rest reserved for parallel moves without adding and immediately
            # removing a mapping for every caller-save register.
            reserved = clobber
            ra.regu_lo |= clobber & U32_MASK
            ra.regu_hi |= clobber >> 32
            if call.op == O.call:
                args = nn(t_.argregs)(call.arg1, None) & clobber
                for rs in t_.rsave:
                    if not args:
                        break
                    if (args >> rs) & 1:
                        ra.radd(m, rs, rs)
                        args ^= 1 << rs

    ra.npm = 0
    tmp = ra.tmp
    for t in cts:
        r1 = reg[t]
        s = tmp[t].slot
        r = -1
        for k in range(m0_n):
            if m0_ts[k] == t:
                r = m0_rs[k]
                break
        if r != -1:
            if r1 != r:
                pmadd(ra, TMP(r1), TMP(r), tmp[t].cls)

        elif s != -1:
            pmadd(ra, TMP(r1), SLOT(s), tmp[t].cls)

    for ip in range(i, i1):
        ins = b.ins[ip]
        if not req(ins.to, R):
            ra.rfree(m, ref_val(ins.to))
        r = ref_val(ins.arg0)
        if reg[r] == -1:
            ra.radd(m, r, r)

    pmgen(ra, reserved | (m.rmask_lo | m0_rmask_lo) | ((m.rmask_hi | m0_rmask_hi) << 32))
    return i
