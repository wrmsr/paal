"""Block-body backward register allocator (`doblk`, `doblk_rmem`) and top-level `rega` driver."""
import array
import typing as ta

from ...ir.check import check
from ...ir.check import nn
from ...ir.dump import IrDumper
from ...ir.insbuf import InsBuf
from ...ir.insbuf import emit
from ...ir.insbuf import emiti
from ...ir.ops import O
from ...ir.ops import is_atomic_load
from ...ir.ops import is_atomic_rmw
from ...ir.types import RCALL
from ...ir.types import RMEM
from ...ir.types import RTMP
from ...ir.types import TMP
from ...ir.types import TMP0
from ...ir.types import Blk
from ...ir.types import Fn
from ...ir.types import Ins
from ...ir.types import Mem
from ...ir.types import R
from ...ir.types import Target
from ...ir.types import is_reg
from ...ir.types import kbase
from ...ir.types import ref_type
from ...ir.types import ref_val
from ...ir.types import req
from ...ir.types import rsval
from ...ir.types import rtype
from ...ir.util import phicls
from .edges import emit_edge_blocks
from .edges import emit_shared_edge_copies
from .edges import resolve_coldmap
from .edges import seed
from .edges import seed_copy_hints
from .edges import seed_visit_from_preds
from .pmoves import dopm
from .state import COMMUTES
from .state import TWO_ADDR
from .state import U32_MASK
from .state import RMap
from .state import SavedMap
from .state import _Rega
from .state import make_rmap


##


def doblk(ra: _Rega, b: Blk, cur: RMap, pred_end: SavedMap | None = None) -> None:
    buf = ra.buf
    t_ = ra.target
    rglob = t_.rglob
    insb = buf.insb
    cur_reg = cur.reg
    call = O.call
    coldmap = O.coldmap
    copy = O.copy
    ja = b.jmp.arg
    if ref_type(ja) == RTMP and ref_val(ja) != 0:
        jv = ref_val(ja)
        jr = cur_reg[jv]
        b.jmp.arg = TMP(jr) if jr != -1 else ra.ralloctry(cur, jv, False)
    buf.curi = 0
    ins = b.ins
    idx = len(ins)
    while idx != 0:
        idx -= 1
        emiti(buf, ins[idx], copy=False)
        ipos = buf.curi
        i = insb[ipos]
        op = i.op
        a0 = i.arg0
        a1 = i.arg1
        t0 = ref_type(a0)
        v0 = ref_val(a0)
        rf = -1
        if op == call:
            rs = nn(t_.argregs)(a1, None) | rglob
            call_clob = (t_.callclobber(a1, None) & ~rglob) if t_.callclobber is not None else ra.rsave_mask
            free = (cur.rmask_lo | (cur.rmask_hi << 32)) & call_clob & ~rs
            while free:
                ra.rfree(cur, (free & -free).bit_length() - 1)
                free &= free - 1

        elif op == coldmap:
            if ref_type(a1) == RCALL:
                free = (cur.rmask_lo | (cur.rmask_hi << 32)) & ra.rsave_mask
                while free:
                    ra.rfree(cur, (free & -free).bit_length() - 1)
                    free &= free - 1
            resolve_coldmap(ra, cur, rsval(a0), pred_end, idx > 0 or b.phi is not None)
            continue

        elif op == copy and t0 == RTMP and 0 < v0 < TMP0:  # _regcpy(i)
            buf.curi += 1
            idx = dopm(ra, b, idx, cur)
            ra.stmov += ipos + 1 - buf.curi
            continue

        else:
            to = i.to
            r = ref_val(to)
            if ref_type(to) == RTMP:
                if op == copy and 0 < r < TMP0 and t0 == RTMP and v0 != 0:  # is_reg(i.to), a temp copied
                    ra.sethint(v0, r)

                if r != 0 and not (r < TMP0 and ((rglob >> r) & 1)):  # not req(i.to, R)
                    rf = ra.rfree(cur, r)
                    if rf == -1:
                        check(not r < TMP0)  # not is_reg(i.to)
                        if is_atomic_load(op) or (not t_.lse and O.xaddb <= op <= O.xaddl):
                            # Must-execute volatile/atomic loads and ARM64 LL/SC xadd need a real scratch
                            # destination register disjoint from live-after registers (`spill` budgeted `keep_to`).
                            i.to = ra.ralloc(cur, r)
                            rf = ref_val(i.to)
                            ra.rfree(cur, r)

                        elif is_atomic_rmw(op):
                            i.to = R

                        else:
                            buf.curi += 1
                            continue
                    else:
                        i.to = TMP(rf)
                        if op == copy:
                            if (
                                    t0 == RTMP and
                                    v0 >= TMP0 and
                                    cur_reg[v0] == -1 and
                                    ra.tmp[v0].visit == -1 and
                                    ra.hint(v0) == -1 and
                                    kbase(ra.tmp[v0].cls) == kbase(i.cls)
                            ):
                                h0 = ra.tmp[phicls(v0, ra.tmp)]
                                if not (
                                        ((h0.hint_m_lo >> rf) & 1) if rf < 32 else ((h0.hint_m_hi >> (rf - 32)) & 1)
                                ):
                                    ra.tmp[v0].visit = rf

                        elif ra.two_addr and TWO_ADDR[op]:
                            if (
                                    t0 == RTMP and
                                    v0 >= TMP0 and
                                    cur_reg[v0] == -1 and
                                    ra.tmp[v0].visit == -1 and
                                    ra.hint(v0) == -1 and
                                    kbase(ra.tmp[v0].cls) == kbase(i.cls)
                            ):
                                h0 = ra.tmp[phicls(v0, ra.tmp)]
                                if not (
                                        ((h0.hint_m_lo >> rf) & 1) if rf < 32 else ((h0.hint_m_hi >> (rf - 32)) & 1)
                                ):
                                    ra.tmp[v0].visit = rf

                            elif (
                                    COMMUTES[op] and
                                    ref_type(a1) == RTMP and
                                    ref_val(a1) >= TMP0 and
                                    cur_reg[ref_val(a1)] == -1 and
                                    ra.tmp[ref_val(a1)].visit == -1 and
                                    ra.hint(ref_val(a1)) == -1 and
                                    kbase(ra.tmp[ref_val(a1)].cls) == kbase(i.cls)
                            ):
                                h1 = ra.tmp[phicls(ref_val(a1), ra.tmp)]
                                if not (
                                        ((h1.hint_m_lo >> rf) & 1) if rf < 32 else ((h1.hint_m_hi >> (rf - 32)) & 1)
                                ):
                                    ra.tmp[ref_val(a1)].visit = rf
            else:
                check(False)  # check(rtype(i.to) == RTMP), of a result that is not R
                return

        t1 = ref_type(a1)
        v1 = ref_val(a1)
        if t0 != RMEM and t1 != RMEM:
            early_clob = rf != -1 and not t_.lse and O.xchgb <= op <= O.xaddl
            if early_clob:
                if rf < 32:
                    cur.rmask_lo = (cur.rmask_lo & U32_MASK) | (1 << rf)
                else:
                    cur.rmask_hi = (cur.rmask_hi & U32_MASK) | (1 << (rf - 32))
            has0 = t0 == RTMP and v0 != 0
            has1 = t1 == RTMP and v1 != 0
            if has0 and has1:
                r0 = cur_reg[v0]
                r1 = cur_reg[v1]
                if r0 != -1 and r1 != -1:
                    a0 = TMP(r0)
                    a1 = TMP(r1)
                elif r0 != -1:
                    a0 = TMP(r0)
                    a1 = ra.ralloctry(cur, v1, False)
                elif r1 != -1:
                    a1 = TMP(r1)
                    a0 = ra.ralloctry(cur, v0, False)
                elif ra.hint(v1) != -1:
                    a1 = ra.ralloctry(cur, v1, False)
                    a0 = ra.ralloctry(cur, v0, False)
                else:
                    a0 = ra.ralloctry(cur, v0, False)
                    a1 = ra.ralloctry(cur, v1, False)
                i.arg0 = a0
                i.arg1 = a1

            elif has0:
                r0 = cur_reg[v0]
                a0 = TMP(r0) if r0 != -1 else ra.ralloctry(cur, v0, False)
                i.arg0 = a0

            elif has1:
                r1 = cur_reg[v1]
                a1 = TMP(r1) if r1 != -1 else ra.ralloctry(cur, v1, False)
                i.arg1 = a1

            if early_clob:
                if rf < 32:
                    cur.rmask_lo = (cur.rmask_lo & U32_MASK) & (U32_MASK ^ (1 << rf))
                else:
                    cur.rmask_hi = (cur.rmask_hi & U32_MASK) & (U32_MASK ^ (1 << (rf - 32)))

            if op == copy and req(i.to, a0):
                buf.curi += 1

            if not early_clob and rf != -1 and (t := cur.w[rf]) != 0:
                if (
                        not (((cur.rmask_lo >> rf) & 1) if rf < 32 else ((cur.rmask_hi >> (rf - 32)) & 1)) and
                        ra.hint(t) == rf and
                        (rt2 := ra.rfree(cur, t)) != -1
                ):
                    ra.tmp[t].visit = -1
                    ra.ralloctry(cur, t, False)
                    check(((cur.rmask_lo >> rf) & 1) if rf < 32 else ((cur.rmask_hi >> (rf - 32)) & 1))
                    emit(ra.buf, O.copy, ra.tmp[t].cls, TMP(rt2), TMP(rf), R)
                    ra.stmov += 1
                    cur.w[rf] = 0
                    rt2_ref = TMP(rt2)
                    if has0 and req(a0, rt2_ref):
                        i.arg0 = TMP(rf)
                    if has1 and req(a1, rt2_ref):
                        i.arg1 = TMP(rf)

            continue

        doblk_rmem(ra, cur, i, rf)

    b.ins = ra.buf.get_ins()


def doblk_rmem(ra: _Rega, cur: RMap, i: Ins, rf: int) -> None:
    # RMEM path: at most 4 register operands (0=arg0, 1=arg1, 2=m0.base, 3=m0.index, 4=m1.base, 5=m1.index).
    # Zero list / `_RefSlot` allocations and zero `try/finally` inside the hot loop (enabling full unboxed
    # loop-header phis in HIR).
    buf = ra.buf
    mem = ra.mem
    cur_reg = cur.reg
    ra_k = ra.ra_k
    ra_v = ra.ra_v
    op = i.op
    a0 = i.arg0
    a1 = i.arg1
    t0 = ref_type(a0)
    v0 = ref_val(a0)
    t1 = ref_type(a1)
    v1 = ref_val(a1)
    nr = 0
    m0: Mem | None = None
    m1: Mem | None = None
    need_disjoint = rf != -1 and ra.two_addr and t1 == RMEM

    if need_disjoint:
        if t0 == RTMP and v0 != 0:
            r0 = cur_reg[v0]
            a0 = TMP(r0) if r0 != -1 else ra.ralloctry(cur, v0, False)
            i.arg0 = a0
        need_disjoint = not req(a0, TMP(rf))
        m1 = mem[v1]
        mb = m1.base
        if ref_type(mb) == RTMP and ref_val(mb) != 0:
            ra_k[0] = 4
            ra_v[0] = ref_val(mb)
            nr = 1

        mi = m1.index
        if ref_type(mi) == RTMP and ref_val(mi) != 0:
            miv = ref_val(mi)
            if nr > 0 and ra.hint(miv) != -1:
                ra_k[1] = ra_k[0]
                ra_v[1] = ra_v[0]
                ra_k[0] = 5
                ra_v[0] = miv
            else:
                ra_k[nr] = 5
                ra_v[nr] = miv
            nr += 1

        if need_disjoint:
            if rf < 32:
                cur.rmask_lo = (cur.rmask_lo & U32_MASK) | (1 << rf)
            else:
                cur.rmask_hi = (cur.rmask_hi & U32_MASK) | (1 << (rf - 32))

        for x in range(nr):
            rvx = ra_v[x]
            rx = cur_reg[rvx]
            res = TMP(rx) if rx != -1 else ra.ralloctry(cur, rvx, False)
            ra_v[x] = res
            if ra_k[x] == 4:
                m1.base = res
            else:
                m1.index = res

        if need_disjoint:
            if rf < 32:
                cur.rmask_lo = (cur.rmask_lo & U32_MASK) & (U32_MASK ^ (1 << rf))
            else:
                cur.rmask_hi = (cur.rmask_hi & U32_MASK) & (U32_MASK ^ (1 << (rf - 32)))

    else:
        if t0 == RMEM:  # (rtype differs from .type only for the null ref, an RTMP)
            m0 = mem[v0]
            mb = m0.base
            if ref_type(mb) == RTMP and ref_val(mb) != 0:
                ra_k[0] = 2
                ra_v[0] = ref_val(mb)
                nr = 1
            mi = m0.index
            if ref_type(mi) == RTMP and ref_val(mi) != 0:
                miv = ref_val(mi)
                if nr > 0 and ra.hint(miv) != -1:
                    ra_k[1] = ra_k[0]
                    ra_v[1] = ra_v[0]
                    ra_k[0] = 3
                    ra_v[0] = miv
                else:
                    ra_k[nr] = 3
                    ra_v[nr] = miv
                nr += 1

        elif t0 == RTMP and v0 != 0:
            ra_k[0] = 0
            ra_v[0] = v0
            nr = 1

        if t1 == RMEM:
            m1 = mem[v1]
            mb = m1.base
            if ref_type(mb) == RTMP and ref_val(mb) != 0:
                mbv = ref_val(mb)
                if nr > 0 and ra.hint(mbv) != -1:
                    k_i = nr
                    while k_i > 0:
                        ra_k[k_i] = ra_k[k_i - 1]
                        ra_v[k_i] = ra_v[k_i - 1]
                        k_i -= 1
                    ra_k[0] = 4
                    ra_v[0] = mbv
                else:
                    ra_k[nr] = 4
                    ra_v[nr] = mbv
                nr += 1

            mi = m1.index
            if ref_type(mi) == RTMP and ref_val(mi) != 0:
                miv = ref_val(mi)
                if nr > 0 and ra.hint(miv) != -1:
                    k_i = nr
                    while k_i > 0:
                        ra_k[k_i] = ra_k[k_i - 1]
                        ra_v[k_i] = ra_v[k_i - 1]
                        k_i -= 1
                    ra_k[0] = 5
                    ra_v[0] = miv
                else:
                    ra_k[nr] = 5
                    ra_v[nr] = miv
                nr += 1

        elif t1 == RTMP and v1 != 0:
            if nr > 0 and ra.hint(v1) != -1:
                k_i = nr
                while k_i > 0:
                    ra_k[k_i] = ra_k[k_i - 1]
                    ra_v[k_i] = ra_v[k_i - 1]
                    k_i -= 1
                ra_k[0] = 1
                ra_v[0] = v1
            else:
                ra_k[nr] = 1
                ra_v[nr] = v1
            nr += 1

        for x in range(nr):
            rk = ra_k[x]
            rvx = ra_v[x]
            rx = cur_reg[rvx]
            res = TMP(rx) if rx != -1 else ra.ralloctry(cur, rvx, False)
            ra_v[x] = res
            if rk == 0:
                i.arg0 = res
            elif rk == 1:
                i.arg1 = res
            elif rk == 2:
                nn(m0).base = res
            elif rk == 3:
                nn(m0).index = res
            elif rk == 4:
                nn(m1).base = res
            else:
                nn(m1).index = res

    if op == O.copy and req(i.to, i.arg0):
        buf.curi += 1

    # try to change the register of a hinted temporary if rf is available
    if not need_disjoint and rf != -1 and (t := cur.w[rf]) != 0:
        if (
                not (((cur.rmask_lo >> rf) & 1) if rf < 32 else ((cur.rmask_hi >> (rf - 32)) & 1)) and
                ra.hint(t) == rf and
                (rt2 := ra.rfree(cur, t)) != -1
        ):
            ra.tmp[t].visit = -1
            ra.ralloctry(cur, t, False)
            check(((cur.rmask_lo >> rf) & 1) if rf < 32 else ((cur.rmask_hi >> (rf - 32)) & 1))
            emit(ra.buf, O.copy, ra.tmp[t].cls, TMP(rt2), TMP(rf), R)
            ra.stmov += 1
            cur.w[rf] = 0
            rt2_ref = TMP(rt2)
            rf_ref = TMP(rf)
            for x in range(nr):
                if req(ra_v[x], rt2_ref):
                    rk = ra_k[x]
                    if rk == 0:
                        i.arg0 = rf_ref
                    elif rk == 1:
                        i.arg1 = rf_ref
                    elif rk == 2:
                        nn(m0).base = rf_ref
                    elif rk == 3:
                        nn(m0).index = rf_ref
                    elif rk == 4:
                        nn(m1).base = rf_ref
                    else:
                        nn(m1).index = rf_ref


def run_rega(ra: _Rega, fn: Fn, *, cold_spills: ta.Mapping[tuple[int, int], list[int]] | None = None) -> bool:
    """Register allocation; depends on rpo, phi, cost, (and obviously spill). Returns True iff blocks were added."""

    # 1. setup
    ra.stmov = 0
    ra.stblk = 0
    ra.regu_lo = 0
    ra.regu_hi = 0
    ra.fn = fn
    ra.pm_slot = R
    ra.tmp = fn.tmp
    ra.mem = fn.mem
    nblk = fn.nblk
    end: list[SavedMap | None] = [None] * nblk
    beg: list[SavedMap | None] = [None] * nblk
    snap_cap = max(256, nblk * 32)
    z_snap = bytes(snap_cap * 4)
    ra.snap_ts = array.array('i', z_snap)
    ra.snap_rs = array.array('i', z_snap)
    ra.snap_pos = 0
    cur = make_rmap(fn.ntmp)
    cur_reg = cur.reg

    ra.loop = 2**31 - 1
    for t in range(fn.ntmp):
        tm_init = ra.tmp[t]
        tm_init.hint_r = t if t < TMP0 else -1
        tm_init.hint_w = ra.loop
        tm_init.visit = -1

    blk: list[Blk] = []
    is_cold = bytearray(nblk)
    b_cur = fn.start
    while b_cur is not None:
        blk.append(b_cur)
        if b_cur.name.endswith('.cold'):
            is_cold[b_cur.id] = 1
        b_cur = b_cur.link
    if nblk < 0x1000000:
        blk.sort(key=lambda b_: (is_cold[b_.id] << 55) | ((0x7FFFFFFF - b_.loop) << 24) | (0xFFFFFF - b_.id))
    else:
        blk.sort(key=lambda b_: (is_cold[b_.id], -b_.loop, -b_.id))

    done = [False] * nblk
    b0 = nn(fn.start)
    entry_regs = 0
    for i in b0.ins:
        if i.op != O.copy or not is_reg(i.arg0):
            break
        check(rtype(i.to) == RTMP)
        ar = ref_val(i.arg0)
        entry_regs |= 1 << ar
        ra.sethint(ref_val(i.to), ar)

    first_cold = nblk
    for idx_c in range(nblk):
        if is_cold[blk[idx_c].id]:
            first_cold = idx_c
            break
    seed_copy_hints(ra, blk, 0, first_cold, entry_regs)

    # 2. assign registers
    tmp = ra.tmp
    pkeys = ra.prio_keys
    cts = cur.ts
    abort = ra.check_abort

    for idx_b, b in enumerate(blk):
        if abort is not None and (idx_b & 127) == 0:
            abort()
        if idx_b == first_cold:
            seed_copy_hints(ra, blk, first_cold, nblk, 0)
        n = b.id
        ra.loop = b.loop

        # O(live) reset of active map `cur` (zero dict/list allocations per block)
        for t_old in cts:
            cur.rt[cur_reg[t_old]] = 0
            cur_reg[t_old] = -1
        cts.clear()
        cur.rmask_lo = 0
        cur.rmask_hi = 0
        wm = cur.wmask_lo
        while wm:
            bit_w = wm & -wm
            cur.w[bit_w.bit_length() - 1] = 0
            wm &= wm - 1
        wm = cur.wmask_hi
        while wm:
            bit_w = wm & -wm
            cur.w[32 + bit_w.bit_length() - 1] = 0
            wm &= wm - 1
        cur.wmask_lo = 0
        cur.wmask_hi = 0

        outr = b.out.r
        while outr:
            bit_r = outr & -outr
            r = bit_r.bit_length() - 1
            ra.radd(cur, r, r)
            outr &= outr - 1

        # _seed only adds live-out temporaries. Don't rank or retry the ones that already have
        # their successor's register. Most blocks have no unresolved live-outs at all.
        fixed = len(cts)
        seed(ra, b, cur, beg, done, is_cold)
        rl = ra.rl_buf
        n_rl = 0
        if len(cts) - fixed < len(b.out.s):
            count = b.out.s.to_array_into(rl, TMP0)
            if count < 0:
                rl = ra.rl_buf = array.array('i', bytes((len(b.out.s) + 16) * 4))
                count = b.out.s.to_array_into(rl, TMP0)
            for ii in range(count):
                t_i = rl[ii]
                if cur_reg[t_i] == -1:
                    rl[n_rl] = t_i
                    n_rl += 1
        if n_rl > 1:
            if n_rl > len(pkeys):
                pkeys = ra.prio_keys = array.array('q', [0]) * (n_rl + 16)
            for ii in range(n_rl):
                t_i = rl[ii]
                tm_i = tmp[t_i]
                h_i = tmp[phicls(t_i, tmp)].hint_r if tm_i.phi else tm_i.hint_r
                pkeys[ii] = (
                    ((0 if tm_i.visit != -1 else 1) << 33)
                    | ((0 if h_i != -1 else 1) << 32)
                    | (0xFFFFFFFF - tm_i.cost)
                )
            for ii in range(1, n_rl):
                kt = pkeys[ii]
                tt = rl[ii]
                jj = ii - 1
                while jj >= 0 and pkeys[jj] > kt:
                    pkeys[jj + 1] = pkeys[jj]
                    rl[jj + 1] = rl[jj]
                    jj -= 1
                pkeys[jj + 1] = kt
                rl[jj + 1] = tt

        # Preserve the original visit order: rank using old visits, apply predecessor hints,
        # then let the successor's mapping win for each temporary assigned by _seed.
        if (is_cold[n] and b.npred > 0) or b.npred > 1:
            seed_visit_from_preds(ra, b, end, done, is_cold)
        for ii in range(fixed, len(cts)):
            t_i = cts[ii]
            tmp[t_i].visit = cur_reg[t_i]

        retry = 0
        for ii in range(n_rl):
            t_i = rl[ii]
            if ra.ralloctry(cur, t_i, True) == R:
                rl[retry] = t_i
                retry += 1
        for ii in range(retry):
            ra.ralloctry(cur, rl[ii], False)
        end[n] = ra.save(cur)
        pred_end = end[b.pred[0].id] if (b.npred == 1 and done[b.pred[0].id]) else None
        doblk(ra, b, cur, pred_end)
        b.in_.r = cur.rmask_lo | (cur.rmask_hi << 32)
        bs = b.in_.s
        bs.clear()
        for t in cts:
            if t >= TMP0:
                bs.add(t - TMP0)
        p = b.phi
        while p is not None:
            if rtype(p.to) == RTMP:
                b.in_.clr(ref_val(p.to))
            p = p.link

        beg[n] = ra.save(cur)
        done[n] = True

    # 3. emit copies (and unanimous cold reloads / sunk cold spills) shared by multiple edges to the same block
    if abort is not None:
        abort()
    mut_cold_spills: dict[tuple[int, int], list[int]] | None = dict(cold_spills) if cold_spills else None
    emit_shared_edge_copies(ra, fn, beg, end, is_cold, mut_cold_spills)

    debug_rega = ra.dumper is not None and ra.dumper.flags.rega
    if debug_rega:
        out = nn(ra.dumper).out
        out.write('\n> Register mappings:\n')
        for n in range(fn.nblk):
            b = fn.rpo[n]
            out.write(f'\t{b.name:<10} beg')
            ra.mdump(nn(beg[n]), out)
            out.write('\t           end')
            ra.mdump(nn(end[n]), out)

        out.write('\n')

    # 4. emit remaining copies in new blocks (inlining single-predecessor `.cold` edge blocks into their target)
    if abort is not None:
        abort()
    emit_edge_blocks(ra, fn, beg, end, is_cold, mut_cold_spills)

    b_clr = fn.start
    while b_clr is not None:
        b_clr.phi = None
        b_clr = b_clr.link
    fn.reg = ra.regu_lo | (ra.regu_hi << 32)

    if debug_rega:
        out = nn(ra.dumper).out
        out.write('\n> Register allocation statistics:\n')
        out.write(f'\tnew moves:  {ra.stmov}\n')
        out.write(f'\tnew blocks: {ra.stblk}\n')
        nn(ra.dumper).print_fn(fn, '\n> After register allocation:\n')
    ra.fn = None
    return bool(ra.stblk)


def rega(
        fn: Fn,
        buf: InsBuf,
        target: Target,
        *,
        cold_spills: ta.Mapping[tuple[int, int], list[int]] | None = None,
        dumper: IrDumper | None = None,
        check_abort: ta.Callable[[], None] | None = None,
) -> bool:
    return run_rega(
        _Rega.create(buf, target, dumper=dumper, check_abort=check_abort),
        fn,
        cold_spills=cold_spills,
    )
