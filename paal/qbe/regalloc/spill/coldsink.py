"""Cold-only spill-store sinking: defers hot spill stores whose slots are read only in `.cold` paths onto cold edges."""
import array
import typing as ta

from ....utils.collections.ints.bitset import BitIntSet
from ...analysis.cfg import uniq_blks
from ...ir.check import nn
from ...ir.ops import O
from ...ir.ops import is_store
from ...ir.ops import is_vstore
from ...ir.types import RMEM
from ...ir.types import RSLOT
from ...ir.types import RTMP
from ...ir.types import TMP0
from ...ir.types import Blk
from ...ir.types import Fn
from ...ir.types import ref_type
from ...ir.types import ref_val
from ...ir.types import rsval


##


def sink_cold_spills(
        fn: Fn,
        first_slot: int,
        *,
        check_abort: ta.Callable[[], None] | None = None,
) -> dict[tuple[int, int], list[int]]:
    """
    Sink hot spill stores whose spill slot is read only in `.cold` blocks (or on cold edges) onto the hot -> `.cold`
    entry edges where the spilled temporary is still live in a register (`b.out.has(tid)`).

    Runs immediately after `spill()` (before `rega()`), when every spill slot >= `first_slot` belongs to a single SSA
    temporary. Eliminates hot spill stores at defs without increasing hot register pressure; `rega()` emits the sunk
    stores at the start of each `.cold` edge block before parallel-move register shuffles.
    """

    if fn.start is None or fn.start.name.endswith('.cold'):
        return {}
    nblk = fn.nblk
    rpo = fn.rpo[:nblk]
    is_cold = [b.name.endswith('.cold') for b in rpo]
    if not any(is_cold):
        return {}

    slot_to_tmp: dict[int, int] = {}
    blocked = BitIntSet()
    max_slot = first_slot
    for tid in range(TMP0, fn.ntmp):
        s = fn.tmp[tid].slot
        if s >= first_slot:
            if s > max_slot:
                max_slot = s
            if s in slot_to_tmp:
                blocked.add(s - first_slot)
            else:
                slot_to_tmp[s] = tid

    if not slot_to_tmp:
        return {}

    cap = max_slot - first_slot + 1
    cold_use: list[BitIntSet | None] = [BitIntSet(capacity_bits=cap) if is_cold[i] else None for i in range(nblk)]
    cold_def: list[BitIntSet | None] = [BitIntSet(capacity_bits=cap) if is_cold[i] else None for i in range(nblk)]
    hot_store_cnt: dict[int, int] = {}

    u_set = BitIntSet(capacity_bits=cap)
    d_set = BitIntSet(capacity_bits=cap)
    for bi, b in enumerate(rpo):
        if check_abort is not None and (bi & 127) == 0:
            check_abort()
        cold = is_cold[b.id]
        p = b.phi
        while p is not None:
            if ref_type(p.to) == RSLOT and (s := rsval(p.to)) >= first_slot:
                si = s - first_slot
                if not cold:
                    blocked.add(si)
                else:
                    nn(cold_def[b.id]).add(si)
                    blocked.add(si)

            for u in range(p.narg):
                src = p.arg[u]
                pb = p.blk[u]
                if ref_type(src) == RTMP and ref_val(src) >= TMP0:
                    s = fn.tmp[ref_val(src)].slot
                    if s >= first_slot and not pb.out.has(ref_val(src)):
                        si = s - first_slot
                        if not is_cold[pb.id] and not cold:
                            blocked.add(si)

                        elif cold:
                            nn(cold_use[b.id]).add(si)

                        else:
                            nn(cold_use[pb.id]).add(si)

            p = p.link

        b_out_s = b.out.s
        succs_s: ta.Sequence[Blk | None] = uniq_blks(b.targets) if b.targets is not None else (b.s1, b.s2)
        for succ in succs_s:
            if succ is None or succ.in_.s.issubset(b_out_s):
                continue

            for tid in succ.in_.s.diff_to_list(b_out_s, TMP0):
                s = fn.tmp[tid].slot
                if s >= first_slot:
                    si = s - first_slot
                    if not cold and not is_cold[succ.id]:
                        blocked.add(si)

                    elif is_cold[succ.id]:
                        nn(cold_use[succ.id]).add(si)

                    else:
                        nn(cold_use[b.id]).add(si)

        if cold:
            u_set.clear()
            d_set.clear()
        for ins_idx, ins in enumerate(b.ins):
            op = ins.op
            if op == O.coldmap:
                site = fn.cold_sites[rsval(ins.arg0)]
                can_use_pred_reg = (
                    cold and
                    ins_idx == 0 and
                    b.phi is None and
                    site.is_ret and
                    b.npred == 1 and
                    not is_cold[b.pred[0].id]
                )
                for vr in site.vals:
                    if ref_type(vr) == RTMP and ref_val(vr) >= TMP0:
                        vt = ref_val(vr)
                        s = fn.tmp[vt].slot
                        if s >= first_slot:
                            if not cold:
                                blocked.add(s - first_slot)
                            elif not can_use_pred_reg or not b.pred[0].out.has(vt):
                                si = s - first_slot
                                if not d_set.has(si):
                                    u_set.add(si)
                continue

            is_st_op = is_store(op) or is_vstore(op)
            is_st = is_st_op or (op == O.copy and ref_type(ins.to) == RSLOT)
            r0 = ins.arg0
            r0t = ref_type(r0)
            if r0t == RSLOT:
                s = rsval(r0)
                if s >= first_slot:
                    si = s - first_slot
                    if not cold:
                        blocked.add(si)
                    elif not d_set.has(si):
                        u_set.add(si)
            elif r0t == RMEM:
                m = fn.mem[ref_val(r0)]
                mb = m.base
                if ref_type(mb) == RSLOT and (s := rsval(mb)) >= first_slot:
                    blocked.add(s - first_slot)
                mi = m.index
                if ref_type(mi) == RSLOT and (s := rsval(mi)) >= first_slot:
                    blocked.add(s - first_slot)

            r1 = ins.arg1
            r1t = ref_type(r1)
            if r1t == RSLOT:
                if not is_st_op:
                    s = rsval(r1)
                    if s >= first_slot:
                        si = s - first_slot
                        if not cold:
                            blocked.add(si)
                        elif not d_set.has(si):
                            u_set.add(si)
            elif r1t == RMEM:
                m = fn.mem[ref_val(r1)]
                mb = m.base
                if ref_type(mb) == RSLOT and (s := rsval(mb)) >= first_slot:
                    blocked.add(s - first_slot)
                mi = m.index
                if ref_type(mi) == RSLOT and (s := rsval(mi)) >= first_slot:
                    blocked.add(s - first_slot)

            if is_st:
                sr = ins.to if op == O.copy else r1
                if ref_type(sr) == RSLOT and (s := rsval(sr)) >= first_slot:
                    if not cold:
                        hot_store_cnt[s] = hot_store_cnt.get(s, 0) + 1
                    else:
                        si = s - first_slot
                        d_set.add(si)
                        blocked.add(si)

            if op == O.addr and r0t == RSLOT and (s := rsval(r0)) >= first_slot:
                blocked.add(s - first_slot)

        if ref_type(b.jmp.arg) == RSLOT and (s := rsval(b.jmp.arg)) >= first_slot:
            si = s - first_slot
            if not cold:
                blocked.add(si)

            elif not d_set.has(si):
                u_set.add(si)

        if cold:
            nn(cold_use[b.id]).union_update(u_set)
            nn(cold_def[b.id]).union_update(d_set)

    if not hot_store_cnt:
        return {}

    cand_bs = BitIntSet(capacity_bits=cap)
    si_to_tid = array.array('i', [-1]) * cap
    any_cand = False
    for s in hot_store_cnt:
        si = s - first_slot
        if not blocked.has(si) and s in slot_to_tmp:
            cand_bs.add(si)
            si_to_tid[si] = slot_to_tmp[s]
            any_cand = True
    if not any_cand:
        return {}

    live_in: list[BitIntSet | None] = [
        nn(cold_use[i]).copy() if is_cold[i] else None
        for i in range(nblk)
    ]
    cold_with_succ = [
        b for b in reversed(rpo)
        if is_cold[b.id] and (
            (b.s1 is not None and is_cold[b.s1.id]) or
            (b.s2 is not None and is_cold[b.s2.id]) or
            (b.targets is not None and any(is_cold[tb.id] for tb in b.targets))
        )
    ]
    if cold_with_succ:
        out_bs = BitIntSet(capacity_bits=cap)
        new_in = BitIntSet(capacity_bits=cap)
        changed = True
        while changed:
            if check_abort is not None:
                check_abort()
            changed = False
            for b in cold_with_succ:
                bid = b.id
                out_bs.clear()
                if b.targets is not None:
                    for tb in b.targets:
                        if is_cold[tb.id]:
                            out_bs.union_update(nn(live_in[tb.id]))
                else:
                    s1 = b.s1
                    if s1 is not None and is_cold[s1.id]:
                        out_bs.union_update(nn(live_in[s1.id]))
                    s2 = b.s2
                    if s2 is not None and is_cold[s2.id]:
                        out_bs.union_update(nn(live_in[s2.id]))

                new_in.copy_from(nn(cold_use[bid]))
                new_in.ior_sub(out_bs, nn(cold_def[bid]))
                cur_in = nn(live_in[bid])
                if not new_in.equal(cur_in):
                    cur_in.copy_from(new_in)
                    changed = True

    bad_bs = BitIntSet(capacity_bits=cap)
    hit_buf = array.array('i', bytes(cap * 4))
    si_edges: dict[int, list[tuple[int, int]]] = {}
    for b in rpo:
        if is_cold[b.id]:
            continue
        b_out_s = b.out.s
        succs_c: ta.Sequence[Blk | None] = uniq_blks(b.targets) if b.targets is not None else (b.s1, b.s2)
        for sc in succs_c:
            if sc is None or not is_cold[sc.id]:
                continue
            if b.targets is None and sc is b.s2 and b.s1 is b.s2:
                continue
            n_hit = nn(live_in[sc.id]).inter_diff_into(cand_bs, bad_bs, hit_buf)
            if n_hit == 0:
                continue
            edge = (b.id, sc.id)
            for kh in range(n_hit):
                si = hit_buf[kh]
                tid = si_to_tid[si]
                if not b_out_s.has(tid - TMP0):
                    bad_bs.add(si)
                else:
                    ed = si_edges.get(si)
                    if ed is None:
                        si_edges[si] = [edge]
                    else:
                        ed.append(edge)

    sunk_slots = BitIntSet(capacity_bits=cap)
    any_sunk = False
    edge_spills: dict[tuple[int, int], list[int]] = {}
    for s in hot_store_cnt:
        si = s - first_slot
        if bad_bs.has(si) or si not in si_edges:
            continue
        sunk_slots.add(si)
        any_sunk = True
        tid = si_to_tid[si]
        for e in si_edges[si]:
            edge_spills.setdefault(e, []).append(tid)

    if not any_sunk:
        return {}

    for b in rpo:
        if is_cold[b.id]:
            continue
        b.ins = [
            ins for ins in b.ins
            if not (
                (
                    (is_store(ins.op) or is_vstore(ins.op)) and
                    ref_type(ins.arg1) == RSLOT and
                    (sv := rsval(ins.arg1)) >= first_slot and
                    sunk_slots.has(sv - first_slot)
                ) or
                (
                    ins.op == O.copy and
                    ref_type(ins.to) == RSLOT and
                    (sv2 := rsval(ins.to)) >= first_slot and
                    sunk_slots.has(sv2 - first_slot)
                )
            )
        ]

    return edge_spills
