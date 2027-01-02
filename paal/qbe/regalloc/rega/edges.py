"""
Block-boundary seeding, shared edge-copy merging, edge-block insertion, and coldmap location resolution for regalloc.
"""
import array
import typing as ta

from ...analysis.cfg import new_blk
from ...analysis.cfg import uniq_blks
from ...ir.bits import wrap32
from ...ir.check import check
from ...ir.check import nn
from ...ir.ops import J
from ...ir.ops import O
from ...ir.types import KL
from ...ir.types import KV
from ...ir.types import RCON
from ...ir.types import RSLOT
from ...ir.types import RTMP
from ...ir.types import SLOT
from ...ir.types import TMP
from ...ir.types import TMP0
from ...ir.types import TMP_LIMIT
from ...ir.types import Blk
from ...ir.types import Fn
from ...ir.types import Ins
from ...ir.types import R
from ...ir.types import kbase
from ...ir.types import ref_type
from ...ir.types import ref_val
from ...ir.types import rtype
from ...ir.util import idup
from ...ir.util import phicls
from .pmoves import pmadd
from .pmoves import pmgen
from .state import U32_MASK
from .state import RMap
from .state import SavedMap
from .state import _Rega
from .state import sfind


##


def seed(ra: _Rega, b: Blk, cur: RMap, beg: list[SavedMap | None], done: list[bool], is_cold: bytearray) -> None:
    """
    Start a block's end-of-block map from what its successors, where already allocated, begin with: a temporary
    live out of `b` takes the register the successor has it in (a phi's argument, the phi's), when that register
    is free. QBE left this to each temporary's memory of its last register (`visit`) and to hints; a block
    allocated in between - a cold one, where the register was taken - changes that memory, and the next block
    disagrees with its own successor: a move on the edge, every time it is taken. The successor that is not
    cold is asked first, then the one deeper in loops.
    """

    targets = b.targets
    if targets is not None:
        seed_blks: list[Blk] = [tb for tb in uniq_blks(targets) if done[tb.id]]
        if not seed_blks:
            return
        seed_blks.sort(key=lambda tb: (is_cold[tb.id], -tb.loop))
    else:
        s1 = b.s1
        s2 = b.s2
        sb0: Blk | None = s1 if (s1 is not None and done[s1.id]) else None
        sb1: Blk | None = s2 if (s2 is not None and done[s2.id] and s2 is not s1) else None
        if sb0 is None:
            sb0 = sb1
            sb1 = None
        elif sb1 is not None:
            c0 = is_cold[sb0.id]
            c1 = is_cold[sb1.id]
            if c1 < c0 or (c1 == c0 and sb1.loop > sb0.loop):
                sb0, sb1 = sb1, sb0
        if sb0 is None:
            return
        seed_blks = [sb0] if sb1 is None else [sb0, sb1]

    cur_reg = cur.reg
    outs = b.out.s
    sts = ra.snap_ts
    srs = ra.snap_rs
    for sb in seed_blks:
        m = nn(beg[sb.id])
        moff = m.off
        mn = m.n
        p = sb.phi
        while p is not None:
            pto = p.to
            if ref_type(pto) == RTMP and ref_val(pto) != 0:
                r = sfind(sts, srs, moff, mn, ref_val(pto))
                if r != -1 and not (((cur.rmask_lo >> r) & 1) if r < 32 else ((cur.rmask_hi >> (r - 32)) & 1)):
                    for u in range(p.narg):
                        if p.blk[u] is b:
                            # (this block's argument to the phi: where it is live out, in a register and free to go)
                            src = p.arg[u]
                            if ref_type(src) == RTMP:
                                sv = ref_val(src)
                                if sv >= TMP0 and cur_reg[sv] == -1 and outs.has(sv - TMP0):
                                    ra.radd(cur, sv, r)
                            break

            p = p.link

        mend = moff + mn
        for k in range(moff, mend):
            t = sts[k]
            if t >= TMP0 and cur_reg[t] == -1:
                r = srs[k]
                if (
                        not (((cur.rmask_lo >> r) & 1) if r < 32 else ((cur.rmask_hi >> (r - 32)) & 1)) and
                        outs.has(t - TMP0)
                ):
                    ra.radd(cur, t, r)


def seed_copy_hints(ra: _Rega, blk: list[Blk], start: int, stop: int, entry_regs: int) -> None:
    """
    Seed conflict-free ABI register hints from fixed-register copies (`copy R, %t` and `copy %t, R`) in priority
    order before allocating a region (hot blocks first; cold-only temporaries after hot blocks are finalized).
    """

    rglob = ra.target.rglob
    tmp = ra.tmp
    copy = O.copy
    for idx in range(start, stop):
        b = blk[idx]
        avoid_entry = entry_regs if b.loop <= 1 else 0
        for i in b.ins:
            if i.op != copy:
                continue
            to = i.to
            a0 = i.arg0
            if 0 < to < TMP0 <= a0 < TMP_LIMIT:
                t = a0
                r = to
            elif 0 < a0 < TMP0 <= to < TMP_LIMIT:
                t = to
                r = a0
            else:
                continue
            if ((rglob | avoid_entry) >> r) & 1:
                continue
            if kbase(tmp[t].cls) != kbase(tmp[r].cls):
                continue
            p = tmp[phicls(t, tmp)]
            if p.hint_r != -1:
                continue
            if (((p.hint_m_lo >> r) & 1) if r < 32 else ((p.hint_m_hi >> (r - 32)) & 1)):
                continue
            p.hint_r = r


def seed_visit_from_preds(
        ra: _Rega,
        b: Blk,
        end: list[SavedMap | None],
        done: list[bool],
        is_cold: bytearray,
) -> None:
    tmp = ra.tmp
    sts = ra.snap_ts
    srs = ra.snap_rs
    if is_cold[b.id] and b.npred > 0:
        # All hot blocks are already allocated; seed visit from already-allocated predecessors so
        # `.cold` blocks keep incoming values in their hot registers and avoid hot->cold edge-copy blocks.
        hot_preds = [p for p in b.pred if done[p.id] and not is_cold[p.id]]
        preds_done = hot_preds or [p for p in b.pred if done[p.id]]
        if len(preds_done) == 1:
            em = nn(end[preds_done[0].id])
            for k in range(em.off, em.off + em.n):
                t_p = sts[k]
                if t_p >= TMP0:
                    tmp[t_p].visit = srs[k]
        elif preds_done:
            # Majority vote per temp across done predecessors.
            votes: dict[int, dict[int, int]] = {}
            for pb in preds_done:
                em = nn(end[pb.id])
                for k in range(em.off, em.off + em.n):
                    t_p = sts[k]
                    if t_p >= TMP0:
                        r_p = srs[k]
                        vt = votes.get(t_p)
                        if vt is None:
                            votes[t_p] = {r_p: 1}
                        else:
                            vt[r_p] = vt.get(r_p, 0) + 1
            for t_p, vt in votes.items():
                tmp[t_p].visit = max(vt, key=vt.__getitem__)
    elif b.npred > 1:
        # For loop headers whose back-edge predecessor is already allocated (inner-out carve order),
        # seed visit from the back-edge before `_seed` so loop-carried values avoid back-edge copies.
        back: Blk | None = None
        for pb_loop in b.pred:
            if pb_loop.id >= b.id and done[pb_loop.id] and not is_cold[pb_loop.id]:
                back = pb_loop
                break
        if back is not None:
            bm = nn(end[back.id])
            for k in range(bm.off, bm.off + bm.n):
                t_p = sts[k]
                if t_p >= TMP0:
                    tmp[t_p].visit = srs[k]
            p_phi = b.phi
            while p_phi is not None:
                if rtype(p_phi.to) == RTMP and ref_val(p_phi.to) >= TMP0:
                    for u in range(p_phi.narg):
                        if p_phi.blk[u] is back:
                            src = p_phi.arg[u]
                            if (
                                    rtype(src) == RTMP
                                    and (r_p := sfind(sts, srs, bm.off, bm.n, ref_val(src))) != -1
                            ):
                                tmp[ref_val(p_phi.to)].visit = r_p
                            break
                p_phi = p_phi.link


def emit_shared_edge_copies(
        ra: _Rega,
        fn: Fn,
        beg: list[SavedMap | None],
        end: list[SavedMap | None],
        is_cold: bytearray,
        cold_spills: dict[tuple[int, int], list[int]] | None = None,
) -> None:
    sts = ra.snap_ts
    srs = ra.snap_rs
    rl2 = array.array('i', bytes(TMP0 * 4))
    s_blk = fn.start
    while s_blk is not None:
        s = s_blk
        s_blk = s_blk.link
        if s.npred <= 1:
            continue
        m = nn(beg[s.id])
        moff = m.off
        mend = moff + m.n
        cold_s = bool(is_cold[s.id])
        ignore_cold = False
        if not cold_s:
            for pb_c in s.pred:
                if not is_cold[pb_c.id]:
                    ignore_cold = True
                    break

        # rl2 maps a register that is live at the beginning of s to the one used in all predecessors (if any, -1
        # otherwise)
        for k_z in range(TMP0):
            rl2[k_z] = 0

        # to find the register of a phi in a predecessor, we have to find the corresponding argument
        p = s.phi
        while p is not None:
            if rtype(p.to) == RTMP and (r := sfind(sts, srs, moff, m.n, ref_val(p.to))) != -1:
                for u in range(p.narg):
                    b = p.blk[u]
                    if ignore_cold and is_cold[b.id]:
                        continue
                    src = p.arg[u]
                    if rtype(src) != RTMP:
                        continue
                    eb = nn(end[b.id])
                    x = sfind(sts, srs, eb.off, eb.n, ref_val(src))
                    if x == -1:  # spilled
                        continue
                    rl2[r] = x if (not rl2[r] or rl2[r] == x) else -1

                if rl2[r] == 0:
                    rl2[r] = -1

            p = p.link

        # process non-phis temporaries
        for k in range(moff, mend):
            t = sts[k]
            r = srs[k]
            if rl2[r] or t < TMP0:  # TODO, remove this
                continue

            for pb in s.pred:
                if ignore_cold and is_cold[pb.id]:
                    continue
                epb = nn(end[pb.id])
                x = sfind(sts, srs, epb.off, epb.n, t)
                if x == -1:  # spilled
                    continue
                rl2[r] = x if (not rl2[r] or rl2[r] == x) else -1

            if rl2[r] == 0:
                rl2[r] = -1

        ra.npm = 0
        for k in range(moff, mend):
            t = sts[k]
            r = srs[k]
            x = rl2[r]
            check(x != 0 or t < TMP0)  # TODO, ditto
            if x > 0 and not (((m.rmask_lo >> x) & 1) if x < 32 else ((m.rmask_hi >> (x - 32)) & 1)):
                pmadd(ra, TMP(x), TMP(r), ra.tmp[t].cls)
                srs[k] = x
                if x < 32:
                    m.rmask_lo = (m.rmask_lo & U32_MASK) | (1 << x)
                else:
                    m.rmask_hi = (m.rmask_hi & U32_MASK) | (1 << (x - 32))

        ra.buf.curi = 0
        pmgen(ra, m.rmask_lo | (m.rmask_hi << 32))
        reg_copies: list[Ins] = [x2.copy() for x2 in ra.buf.get_ins()] if ra.buf.curi != 0 else []

        hoisted_reloads: list[Ins] = []
        hoisted_spills: list[Ins] = []
        if cold_s:
            # Hoist unanimous RSLOT reloads into multi-predecessor `.cold` blocks: when every predecessor has `t`
            # spilled (and not pending a cold-sunk spill store), load `SLOT(t) -> r` once at the entry of `s`
            # instead of repeating the reload on every incoming edge block.
            for k in range(moff, mend):
                t = sts[k]
                if t < TMP0 or not s.in_.has(t):
                    continue
                slot = ra.tmp[t].slot
                if slot == -1:
                    continue
                all_spilled = True
                for pb in s.pred:
                    epb = nn(end[pb.id])
                    if sfind(sts, srs, epb.off, epb.n, t) != -1:
                        all_spilled = False
                        break
                    if cold_spills and (ex_pb := cold_spills.get((pb.id, s.id))) and t in ex_pb:
                        all_spilled = False
                        break
                if not all_spilled:
                    continue
                r = srs[k]
                hoisted_reloads.append(Ins(O.copy, ra.tmp[t].cls, TMP(r), SLOT(slot), R))
                s.in_.clr(t)

            # Hoist unanimous cold-sunk spill stores into multi-predecessor `.cold` blocks: when every predecessor
            # holds `tid` in the exact same register `r_sp` and needs the same sunk spill store, emit the store
            # once at the very start of `s` (before `reg_copies` and `hoisted_reloads`) provided no incoming edge
            # overwrites `r_sp` for another live-in temp or phi destination.
            if cold_spills:
                first_ex = cold_spills.get((s.pred[0].id, s.id))
                if first_ex:
                    pred_extras: list[list[int]] = []
                    all_have_ex = True
                    for pb in s.pred:
                        ex_pb = cold_spills.get((pb.id, s.id))
                        if not ex_pb:
                            all_have_ex = False
                            break
                        pred_extras.append(ex_pb)

                    if all_have_ex:
                        # Registers written by incoming edges (for non-`tid` live-ins or any phi dst).
                        phi_dst_regs: set[int] = set()
                        p_chk = s.phi
                        while p_chk is not None:
                            if rtype(p_chk.to) == RTMP:
                                rp = sfind(sts, srs, moff, m.n, ref_val(p_chk.to))
                                if rp != -1:
                                    phi_dst_regs.add(rp)
                            p_chk = p_chk.link

                        live_in_reg_owner: dict[int, int] = {}
                        for t_in in s.in_.tmps():
                            r_in = sfind(sts, srs, moff, m.n, t_in)
                            if r_in != -1:
                                live_in_reg_owner[r_in] = t_in

                        hoisted_tids: set[int] = set()
                        for tid in first_ex:
                            if not all(tid in ex_pb for ex_pb in pred_extras[1:]):
                                continue
                            ep0 = nn(end[s.pred[0].id])
                            r_sp = sfind(sts, srs, ep0.off, ep0.n, tid)
                            if r_sp == -1 or r_sp in phi_dst_regs:
                                continue
                            owner = live_in_reg_owner.get(r_sp)
                            if owner is not None and owner != tid:
                                continue
                            same_reg = True
                            for pb in s.pred[1:]:
                                epb = nn(end[pb.id])
                                if sfind(sts, srs, epb.off, epb.n, tid) != r_sp:
                                    same_reg = False
                                    break
                            if not same_reg:
                                continue
                            t_obj = ra.tmp[tid]
                            st_op = O.vstore if t_obj.cls == KV else O.storew + t_obj.cls
                            hoisted_spills.append(
                                Ins(st_op, 0, R, TMP(r_sp), SLOT(t_obj.slot)),
                            )
                            hoisted_tids.add(tid)

                        if hoisted_tids:
                            seen_pids: set[int] = set()
                            for pb in s.pred:
                                pid = pb.id
                                if pid in seen_pids:
                                    continue
                                seen_pids.add(pid)
                                key = (pid, s.id)
                                rem = [tid for tid in cold_spills[key] if tid not in hoisted_tids]
                                if rem:
                                    cold_spills[key] = rem
                                else:
                                    del cold_spills[key]

        if not hoisted_spills and not reg_copies and not hoisted_reloads:
            continue
        ra.stmov += len(hoisted_spills) + len(reg_copies) + len(hoisted_reloads)
        s.ins = hoisted_spills + reg_copies + hoisted_reloads + s.ins


def emit_edge_blocks(
        ra: _Rega,
        fn: Fn,
        beg: list[SavedMap | None],
        end: list[SavedMap | None],
        is_cold: bytearray,
        cold_spills: ta.Mapping[tuple[int, int], list[int]] | None,
) -> None:
    sts = ra.snap_ts
    srs = ra.snap_rs
    # Index the outgoing snapshot once per predecessor. Indices outside the current slice belong
    # to earlier blocks, so there is no need to clear a function-sized array on every edge.
    out_idx = array.array('i', [-1]) * fn.ntmp
    moves: list[tuple[int, int, int]] = []
    blist: Blk | None = None
    b = nn(fn.start)
    while True:
        end_b = nn(end[b.id])
        start = end_b.off
        stop = start + end_b.n
        for k in range(start, stop):
            out_idx[sts[k]] = k
        b_targets = b.targets
        if b_targets is not None:
            edge_succs: list[tuple[int, Blk]] = [(-1, tb) for tb in uniq_blks(b_targets)]
        else:
            edge_succs = []
            if b.s1 is not None:
                edge_succs.append((0, b.s1))
                if b.s2 is not None:
                    edge_succs.append((1, b.s2))
        for sel, s in edge_succs:
            beg_s = nn(beg[s.id])
            ra.npm = 0
            p = s.phi
            while p is not None:
                dst = p.to
                check(rtype(dst) in (RSLOT, RTMP))
                skip = False
                if rtype(dst) == RTMP:
                    r = sfind(sts, srs, beg_s.off, beg_s.n, ref_val(dst))
                    if r == -1:
                        skip = True
                    else:
                        dst = TMP(r)

                if not skip:
                    u = 0
                    while p.blk[u] is not b:
                        u += 1
                        check(u < p.narg)

                    src = p.arg[u]
                    if rtype(src) == RTMP:
                        src = ra.rref(end_b, ref_val(src))
                    pmadd(ra, src, dst, p.cls)

                p = p.link

            # Most edges already agree. Only collect disagreements, excluding phi results
            # (handled above) and hoisted reloads. Keep the original increasing temporary order.
            for k in range(beg_s.off, beg_s.off + beg_s.n):
                t = sts[k]
                if t < TMP0:
                    continue
                idx = out_idx[t]
                r = srs[idx] if start <= idx < stop else -1
                if r != srs[k] and s.in_.has(t):
                    if r == -1:
                        slot = ra.tmp[t].slot
                        check(slot != -1, 'should have spilled')
                        r = SLOT(slot)
                    moves.append((t, r, srs[k]))
            if moves:
                moves.sort()
                for t, src, dst in moves:
                    pmadd(ra, src, dst, ra.tmp[t].cls)
                moves.clear()

            extra = cold_spills.get((b.id, s.id)) if cold_spills else None
            ra.buf.curi = 0
            pmgen(ra, (end_b.rmask_lo | beg_s.rmask_lo) | ((end_b.rmask_hi | beg_s.rmask_hi) << 32))
            if ra.buf.curi == 0 and not extra:
                continue
            edge_ins: list[Ins] = []
            if extra:
                for tid in extra:
                    r = sfind(sts, srs, end_b.off, end_b.n, tid)
                    check(r != -1, 'cold-sunk spill temp not in register at hot->cold edge')
                    t_obj = ra.tmp[tid]
                    st_op = O.vstore if t_obj.cls == KV else O.storew + t_obj.cls
                    edge_ins.append(Ins(st_op, 0, R, TMP(r), SLOT(t_obj.slot)))

            if ra.buf.curi != 0:
                edge_ins.extend(ra.buf.get_ins())
            if (
                    sel >= 0 and
                    is_cold[s.id] and
                    s.npred == 1 and
                    s is not fn.start and
                    b.s1 is not b.s2
            ):
                ra.stmov += len(edge_ins)
                s.ins = [ins.copy() for ins in edge_ins] + s.ins
                continue

            b1 = new_blk(fn)
            # C int arithmetic: the sum wraps and the division truncates toward zero
            lsum = wrap32(b.loop + s.loop)
            b1.loop = -(-lsum // 2) if lsum < 0 else lsum // 2
            b1.link = blist
            blist = b1
            fn.nblk += 1
            b1.name = f'{b.name}_{s.name}'
            if (is_cold[b.id] or is_cold[s.id]) and not b1.name.endswith('.cold'):
                b1.name = f'{b1.name}.cold'
            ra.stmov += len(edge_ins)
            ra.stblk += 1
            idup(b1, edge_ins)
            b1.jmp.type = J.jmp
            b1.s1 = s
            if sel == -1:
                bt = nn(b_targets)
                for ti, tb in enumerate(bt):
                    if tb is s:
                        bt[ti] = b1
            elif sel == 0:
                b.s1 = b1
            else:
                b.s2 = b1

        if b.link is None:
            b.link = blist
            break

        b = b.link


def resolve_coldmap(
        ra: _Rega,
        cur: RMap,
        site_idx: int,
        pred_end: SavedMap | None,
        has_earlier: bool,
) -> None:
    """
    Resolve every observed value in `fn.cold_sites[site_idx].vals` to its physical location (`TMP(r)`,
    `SLOT(s)`, or `RCON`) without forcing spilled values to reload or adding edge copies when already live
    in `pred_end`.
    """

    fn = nn(ra.fn)
    site = fn.cold_sites[site_idx]
    svals = site.vals
    nvals = len(svals)
    site.val_cls = [KL] * nvals
    sts = ra.snap_ts
    srs = ra.snap_rs
    cur_reg = cur.reg
    tmp = ra.tmp
    rglob = ra.target.rglob
    forbid = 0 if site.is_ret else ra.target.coldcall_clobber
    forbid_lo = forbid & U32_MASK
    forbid_hi = forbid >> 32
    saved_flo = cur.rmask_lo & forbid_lo
    saved_fhi = cur.rmask_hi & forbid_hi
    live_regs = 0
    pinned_tids: set[int] = set()

    def _ensure_free_reg(cls: int) -> None:
        if kbase(cls) == 0:
            clo, chi = ra.gpr_lo, ra.gpr_hi
        else:
            clo, chi = ra.fpr_lo, ra.fpr_hi
        if (clo & ~cur.rmask_lo) != 0 or (chi & ~cur.rmask_hi) != 0:
            return
        # Evict a spilled live-through temp of the same class, reloading it immediately after `O.coldmap`.
        for t_ev in cur.ts:
            if t_ev >= TMP0 and t_ev not in pinned_tids and kbase(tmp[t_ev].cls) == kbase(cls):
                s_ev = tmp[t_ev].slot
                if s_ev != -1:
                    r_ev = ra.rfree(cur, t_ev)
                    buf = ra.buf
                    buf.curi -= 1
                    if -buf.curi > len(buf.insb):
                        buf.grow(-buf.curi)
                    buf.insb[buf.curi] = buf.insb[buf.curi + 1]
                    buf.insb[buf.curi + 1] = Ins(
                        O.copy, tmp[t_ev].cls, TMP(r_ev), SLOT(s_ev), R,
                    )
                    return

    if forbid:
        cur.rmask_lo = (cur.rmask_lo & U32_MASK) | forbid_lo
        cur.rmask_hi = (cur.rmask_hi & U32_MASK) | forbid_hi
    try:
        for vi in range(nvals):
            vr = svals[vi]
            rt = ref_type(vr)
            if rt in (RCON, RSLOT):
                continue
            if rt == RTMP:
                vt = ref_val(vr)
                if vt == 0:
                    continue
                if vt < TMP0:
                    check(not ((forbid >> vt) & 1))
                    live_regs |= 1 << vt
                    continue
                t_obj = tmp[vt]
                site.val_cls[vi] = t_obj.cls
                r = cur_reg[vt]
                if r != -1:
                    check(not ((forbid >> r) & 1))
                    svals[vi] = TMP(r)
                    live_regs |= 1 << r
                    pinned_tids.add(vt)
                    continue

                if has_earlier and t_obj.slot != -1:
                    svals[vi] = SLOT(t_obj.slot)
                    continue

                r_p = sfind(sts, srs, pred_end.off, pred_end.n, vt) if pred_end is not None else -1
                if r_p != -1 and not (((rglob | forbid) >> r_p) & 1):
                    busy = ((cur.rmask_lo >> r_p) & 1) if r_p < 32 else ((cur.rmask_hi >> (r_p - 32)) & 1)
                    if not busy:
                        ra.radd(cur, vt, r_p)
                        svals[vi] = TMP(r_p)
                        live_regs |= 1 << r_p
                        pinned_tids.add(vt)
                    elif not site.is_ret and t_obj.slot != -1:
                        svals[vi] = SLOT(t_obj.slot)
                    else:
                        _ensure_free_reg(t_obj.cls)
                        r_new = ref_val(ra.ralloctry(cur, vt, False))
                        svals[vi] = TMP(r_new)
                        live_regs |= 1 << r_new
                        pinned_tids.add(vt)
                elif t_obj.slot != -1:
                    svals[vi] = SLOT(t_obj.slot)
                else:
                    _ensure_free_reg(t_obj.cls)
                    r_new = ref_val(ra.ralloctry(cur, vt, False))
                    svals[vi] = TMP(r_new)
                    live_regs |= 1 << r_new
                    pinned_tids.add(vt)
    finally:
        if forbid:
            cur.rmask_lo = ((cur.rmask_lo & U32_MASK) & (U32_MASK ^ forbid_lo)) | saved_flo
            cur.rmask_hi = ((cur.rmask_hi & U32_MASK) & (U32_MASK ^ forbid_hi)) | saved_fhi

    site.live_regs = live_regs
