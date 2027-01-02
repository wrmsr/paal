"""Rebuild cheap addresses and integer constants after global scheduling, before selection (docs/67)."""
import array
import typing as ta

from ..analysis.cfg import loopiter
from ..ir.ops import O
from ..ir.ops import is_atomic_op
from ..ir.ops import is_ext
from ..ir.ops import is_load
from ..ir.ops import is_store
from ..ir.ops import is_vload
from ..ir.ops import is_vstore
from ..ir.ops import optab
from ..ir.types import CBITS
from ..ir.types import KL
from ..ir.types import KW
from ..ir.types import RCON
from ..ir.types import RMEM
from ..ir.types import RTMP
from ..ir.types import TMP0
from ..ir.types import Blk
from ..ir.types import Fn
from ..ir.types import Ins
from ..ir.types import R
from ..ir.types import Ref
from ..ir.types import Target
from ..ir.types import is_reg
from ..ir.types import ref_type
from ..ir.types import ref_val
from ..ir.types import rsval
from ..ir.util import ISCMP
from ..ir.util import get_con
from ..ir.util import new_tmp
from ..lite.bits import wrap64
from .load import loadsz
from .load import storesz


##


def rematerialize(
        fn: Fn,
        parameters: set[int],
        *,
        check_abort: ta.Callable[[], None] | None = None,
) -> bool:
    """
    Share small base+offset expressions only within a block and between calls. GVN/GCM otherwise keep these cheap
    values alive across many calls, often spilling them while their parameter base is still needed anyway.

    Integer constants can be rebuilt too, without extending any base's lifetime. Parameters were identified before
    ABI lowering: no dependency on frontend names or physical argument registers.
    Phi, terminator and memory operands retain their original definitions. Requires SSA; invalidates use lists.
    """

    ntmp = fn.ntmp
    def_ins: list[Ins] = []
    def_loops = array.array('i')
    z_ntmp = bytes(ntmp * 4)
    uses = array.array('i', z_ntmp)
    defs = array.array('i', z_ntmp)
    b = fn.start
    while b is not None:
        phi = b.phi
        while phi is not None:
            defs[ref_val(phi.to)] += 1
            phi = phi.link

        bloop = b.loop
        for i in b.ins:
            to = i.to
            if ref_type(to) == RTMP and ref_val(to) >= TMP0:
                defs[ref_val(to)] += 1
                op = i.op
                if (op == O.add or op == O.sub or op == O.copy) and (i.cls == KW or i.cls == KL):
                    def_ins.append(i)
                    def_loops.append(bloop)

            a0 = i.arg0
            if ref_type(a0) == RTMP and ref_val(a0) >= TMP0:
                uses[ref_val(a0)] += 1
            a1 = i.arg1
            if ref_type(a1) == RTMP and ref_val(a1) >= TMP0:
                uses[ref_val(a1)] += 1
        b = b.link

    candidates: dict[int, Ins] = {}
    def_loop: dict[int, int] = {}
    for di_idx in range(len(def_ins)):
        i = def_ins[di_idx]
        t = ref_val(i.to)
        if defs[t] != 1 or uses[t] < 2:
            continue

        if (
                i.op == O.copy and
                ref_type(i.arg0) == RCON and fn.con[ref_val(i.arg0)].type == CBITS
        ):
            candidates[t] = i
            def_loop[t] = def_loops[di_idx]
            continue

        if i.op not in (O.add, O.sub) or i.cls != KL:
            continue
        base, offset = i.arg0, i.arg1
        if ref_type(base) != RTMP or ref_val(base) not in parameters or ref_type(offset) != RCON:
            continue
        if defs[ref_val(base)] > 1:
            continue
        con = fn.con[ref_val(offset)]

        # A single small-immediate add/sub on both amd64 and arm64; no symbol or wide-constant materialization.
        if con.type == CBITS and -4095 <= wrap64(con.bits) <= 4095:
            candidates[t] = i
            def_loop[t] = def_loops[di_idx]

    if not candidates:
        return False

    loop_with_call = bytearray(fn.nblk)
    has_loop = False
    if fn.nblk > 0 and len(fn.rpo) >= fn.nblk:
        b = fn.start
        while b is not None:
            if b.loop > 1:
                has_loop = True
                break
            b = b.link
    if has_loop:
        has_call = bytearray(fn.nblk)
        rpo = fn.rpo
        for n in range(fn.nblk):
            for ci in rpo[n].ins:
                if ci.op in (O.call, O.coldmap):
                    has_call[n] = 1
                    break
        hdr_has_call = bytearray(fn.nblk)
        any_hdr_call = False

        def _mark_hdr(hd: Blk, blk: Blk) -> None:
            nonlocal any_hdr_call
            if has_call[blk.id]:
                hdr_has_call[hd.id] = 1
                any_hdr_call = True

        loopiter(fn, _mark_hdr)
        if any_hdr_call:
            def _mark_blk(hd: Blk, blk: Blk) -> None:
                if hdr_has_call[hd.id]:
                    loop_with_call[blk.id] = 1

            loopiter(fn, _mark_blk)

    abort = check_abort
    blk_i = 0
    b = fn.start
    while b is not None:
        if abort is not None and (blk_i & 127) == 0:
            abort()
        blk_i += 1
        in_call_free_loop = b.loop > 1 and not loop_with_call[b.id]
        bloop = b.loop
        ins = b.ins
        nins = len(ins)
        out: list[Ins] = []
        local: dict[int, Ref] = {}
        p = 0
        while p < nins:
            grp_start = p
            g0 = ins[p]
            p += 1
            if g0.op == O.copy and is_reg(g0.to):
                # ABI argument copies are parallel: compute every new operand before the whole group, including
                # an indirect call target. Inserting an add between copies would break the group's constraints.
                while p < nins and ins[p].op == O.copy and is_reg(ins[p].to):
                    p += 1

                if p < nins and ins[p].op == O.call:
                    p += 1

            elif g0.op == O.sel0:
                # sel0 and its following sel1 instructions form one contiguous select group for instruction selection.
                while p < nins and ins[p].op == O.sel1:
                    p += 1

            for idx in range(grp_start, p):
                i = ins[idx]
                r0 = i.arg0
                if ref_type(r0) == RTMP:
                    rv = ref_val(r0)
                    if rv in candidates and not (in_call_free_loop and bloop > def_loop[rv]):
                        replacement = local.get(rv)
                        if replacement is None:
                            d = candidates[rv]
                            replacement = new_tmp('remat', d.cls, fn)
                            out.append(Ins(d.op, d.cls, replacement, d.arg0, d.arg1))
                            local[rv] = replacement
                        i.arg0 = replacement
                r1 = i.arg1
                if ref_type(r1) == RTMP:
                    rv = ref_val(r1)
                    if rv in candidates and not (in_call_free_loop and bloop > def_loop[rv]):
                        replacement = local.get(rv)
                        if replacement is None:
                            d = candidates[rv]
                            replacement = new_tmp('remat', d.cls, fn)
                            out.append(Ins(d.op, d.cls, replacement, d.arg0, d.arg1))
                            local[rv] = replacement
                        i.arg1 = replacement

            for idx in range(grp_start, p):
                out.append(ins[idx])
            if ins[p - 1].op in (O.call, O.coldmap):
                local.clear()

        b.ins = out
        b = b.link

    remaining = bytearray(fn.ntmp)
    mem = fn.mem
    b = fn.start
    while b is not None:
        for i in b.ins:
            if i.op == O.coldmap:
                for vr in fn.cold_sites[rsval(i.arg0)].vals:
                    if ref_type(vr) == RTMP:
                        remaining[ref_val(vr)] = 1
                continue

            r0 = i.arg0
            rt0 = ref_type(r0)
            if rt0 == RTMP:
                remaining[ref_val(r0)] = 1
            elif rt0 == RMEM:
                m = mem[ref_val(r0)]
                if ref_type(m.base) == RTMP:
                    remaining[ref_val(m.base)] = 1
                if ref_type(m.index) == RTMP:
                    remaining[ref_val(m.index)] = 1
            r1 = i.arg1
            rt1 = ref_type(r1)
            if rt1 == RTMP:
                remaining[ref_val(r1)] = 1
            elif rt1 == RMEM:
                m = mem[ref_val(r1)]
                if ref_type(m.base) == RTMP:
                    remaining[ref_val(m.base)] = 1
                if ref_type(m.index) == RTMP:
                    remaining[ref_val(m.index)] = 1

        ja = b.jmp.arg
        jat = ref_type(ja)
        if jat == RTMP:
            remaining[ref_val(ja)] = 1
        elif jat == RMEM:
            m = mem[ref_val(ja)]
            if ref_type(m.base) == RTMP:
                remaining[ref_val(m.base)] = 1
            if ref_type(m.index) == RTMP:
                remaining[ref_val(m.index)] = 1

        pphi = b.phi
        while pphi is not None:
            for pa in pphi.arg:
                pat = ref_type(pa)
                if pat == RTMP:
                    remaining[ref_val(pa)] = 1
                elif pat == RMEM:
                    m = mem[ref_val(pa)]
                    if ref_type(m.base) == RTMP:
                        remaining[ref_val(m.base)] = 1
                    if ref_type(m.index) == RTMP:
                        remaining[ref_val(m.index)] = 1
            pphi = pphi.link
        b = b.link

    b = fn.start
    while b is not None:
        ins_b = b.ins
        has_dead = False
        for i in ins_b:
            tv = ref_val(i.to)
            if tv in candidates and not remaining[tv]:
                has_dead = True
                break
        if has_dead:
            b.ins = [i for i in ins_b if (tv := ref_val(i.to)) not in candidates or remaining[tv]]
        b = b.link
    return True


_WIDE_MAX_BASES = 6
_WIDE_MAX_DEPTH = 6


def _is_wide_con(r: Ref, fn: Fn) -> int | None:
    if ref_type(r) != RCON:
        return None
    c = fn.con[ref_val(r)]
    if c.type != CBITS or type(c.bits) is not int:
        return None
    v = c.bits
    # Check bit_length() first so 64-bit values >= 2**59 (e.g. IEEE-754 double bit patterns) short-circuit
    # without unboxing `v` into HIR's compact s59 range.
    if v.bit_length() <= 32 and -(1 << 31) <= v <= 0xFFFFFFFF:
        return None
    return v


def _mem_offset_ok(op: int, delta: int, is_arm64: bool) -> bool:
    if not -4095 <= delta <= 4095:
        return False
    if not is_arm64:
        return True
    if is_atomic_op(op) or (is_vload(op) and op != O.vload) or (is_vstore(op) and op != O.vstore):
        return False
    sz = loadsz(Ins(op, KL, R, R, R)) if (is_load(op) or op == O.vload) else storesz(Ins(op, KL, R, R, R))
    return -256 <= delta <= 255 or (0 <= delta <= 4095 * sz and (delta % sz) == 0)


def share_wide_consts(fn: Fn, target: Target) -> bool:
    """
    Share 64-bit integer constants (exact duplicates and nearby load/store addresses within +-4095) across
    call-free single-predecessor block chains before instruction selection.

    GVN folds `base_const + 8` into a separate 64-bit constant and replaces `copy $C` with bare constants,
    forcing `isel` to emit repeated 10-byte `movabsq` (amd64) or literal-pool loads (arm64). Reusing a base
    temp within a short call-free chain avoids repeated materializations and folds nearby addresses into
    `[base + disp]` with zero extra instructions, without extending lifetimes across calls or into `.cold` blocks.
    """

    if fn.nblk == 0:
        return False
    scaled_offsets = target.scaled_mem_offsets

    # Entry: [val, base_ref_or_None, def_blk_id, grp_start, arg_idx, def_ins, orig_con_ref]
    # Active state per block: list of (entry, depth) tuples (entry is shared across children so lazy
    # materialization inserts at most one copy in the defining block).
    out_state: dict[int, list[tuple[list, int]]] = {}
    inserts: dict[int, dict[int, list[Ins]]] = {}
    changed = False

    def _add_insert(bid: int, pos: int, ins: Ins) -> None:
        by_pos = inserts.get(bid)
        if by_pos is None:
            by_pos = inserts[bid] = {}
        lst = by_pos.get(pos)
        if lst is None:
            by_pos[pos] = [ins]
        else:
            lst.append(ins)

    def _materialize(entry: list) -> Ref:
        ref = entry[1]
        if ref is not None:
            return ref
        ref = new_tmp('c64', KL, fn)
        _add_insert(entry[2], entry[3], Ins(O.copy, KL, ref, entry[6], R))
        if entry[4] == 0:
            entry[5].arg0 = ref
        else:
            entry[5].arg1 = ref
        entry[1] = ref
        return ref

    for b in fn.rpo[:fn.nblk]:
        bid = b.id
        is_cold = b.name.endswith('.cold')
        active: list[tuple[list, int]] = []
        if b.npred == 1:
            pred = b.pred[0]
            if pred.id < bid and pred.name.endswith('.cold') == is_cold:
                prev = out_state.get(pred.id)
                if prev:
                    active = [(entry, depth + 1) for entry, depth in prev if depth < _WIDE_MAX_DEPTH]
        elif b.npred > 1 and all(p.id < bid and p.name.endswith('.cold') == is_cold for p in b.pred):
            # Call-free diamond join: keep entries common to every predecessor (guaranteed dominated & call-free).
            prev0 = out_state.get(b.pred[0].id)
            if prev0:
                other_sets = [
                    {id(e): d for e, d in out_state.get(p.id, ())}
                    for p in b.pred[1:]
                ]
                for entry, depth in prev0:
                    eid = id(entry)
                    max_d = depth
                    ok = True
                    for om in other_sets:
                        od = om.get(eid)
                        if od is None:
                            ok = False
                            break
                        if od > max_d:
                            max_d = od
                    if ok and max_d < _WIDE_MAX_DEPTH:
                        active.append((entry, max_d + 1))

        ins = b.ins
        nins = len(ins)
        p = 0
        while p < nins:
            grp_start = p
            g0 = ins[p]
            p += 1
            if g0.op == O.copy and is_reg(g0.to):
                while p < nins and ins[p].op == O.copy and is_reg(ins[p].to):
                    p += 1
                if p < nins and ins[p].op == O.call:
                    p += 1
            elif g0.op == O.sel0:
                while p < nins and ins[p].op == O.sel1:
                    p += 1

            for idx in range(grp_start, p):
                i = ins[idx]
                op = i.op
                if op == O.copy and i.cls == KL and ref_type(i.to) == RTMP and ref_val(i.to) >= TMP0:
                    if (v := _is_wide_con(i.arg0, fn)) is not None:
                        matched = None
                        for entry, _ in active:
                            if entry[0] == v:
                                matched = entry
                                break
                        if matched is not None:
                            i.arg0 = _materialize(matched)
                            changed = True
                        else:
                            active.append(([v, i.to, bid, grp_start, 0, i, i.arg0], 0))
                            if len(active) > _WIDE_MAX_BASES:
                                del active[0]
                    continue

                acls = optab[op].argcls
                for n in (0, 1):
                    r = i.arg0 if n == 0 else i.arg1
                    if ref_type(r) != RCON:
                        continue
                    v = _is_wide_con(r, fn)
                    if v is None:
                        continue
                    is_mem_addr = (
                        ((is_load(op) or is_vload(op)) and n == 0) or
                        ((is_store(op) or is_vstore(op)) and n == 1)
                    )
                    if not is_mem_addr:
                        if op == O.call:
                            if n != 0:
                                continue
                        elif acls[n][i.cls] != KL:
                            continue

                    # 1. Exact match in active bases
                    exact = None
                    for entry, _ in active:
                        if entry[0] == v:
                            exact = entry
                            break
                    if exact is not None:
                        if n == 0:
                            i.arg0 = _materialize(exact)
                        else:
                            i.arg1 = _materialize(exact)
                        changed = True
                        continue

                    # 2. Nearby base for a load/store address (folds into [base + delta] for 0 insns)
                    if is_mem_addr:
                        near = None
                        near_delta = 0
                        v_bl = v.bit_length()
                        for entry, _ in active:
                            ev = entry[0]
                            e_bl = ev.bit_length()
                            if (v_bl > 56 and e_bl <= 55) or (e_bl > 56 and v_bl <= 55):
                                continue
                            delta = v - ev
                            if delta != 0 and _mem_offset_ok(op, delta, scaled_offsets):
                                if near is None or abs(delta) < abs(near_delta):
                                    near = entry
                                    near_delta = delta
                        if near is not None:
                            base_ref = _materialize(near)
                            addr_tmp = new_tmp('c64a', KL, fn)
                            _add_insert(
                                bid,
                                grp_start,
                                Ins(O.add, KL, addr_tmp, base_ref, get_con(near_delta, fn)),
                            )
                            if n == 0:
                                i.arg0 = addr_tmp
                            else:
                                i.arg1 = addr_tmp
                            changed = True
                            continue

                    # 3. Record as a candidate base for subsequent matches
                    active.append(([v, None, bid, grp_start, n, i, r], 0))
                    if len(active) > _WIDE_MAX_BASES:
                        del active[0]

            if ins[p - 1].op in (O.call, O.coldmap):
                active.clear()

        if active:
            out_state[bid] = active

    if not changed:
        return False

    for bid, by_pos in inserts.items():
        b = fn.rpo[bid]
        new_ins: list[Ins] = []
        for idx, i in enumerate(b.ins):
            if (pre := by_pos.get(idx)) is not None:
                new_ins.extend(pre)
            new_ins.append(i)
        b.ins = new_ins

    return True


_SINK_OPS: frozenset[int] = frozenset((
    O.add,
    O.sub,
    O.and_,
    O.or_,
    O.xor,
    O.shl,
    O.shr,
    O.sar,
    O.copy,
    O.neg,
))


def _is_sinkable_cold_op(i: Ins, fn: Fn, defs: array.array) -> bool:
    """True if `i` is a cheap, pure, <=1-register SSA op safe to clone into `.cold` blocks."""

    op = i.op
    if op not in _SINK_OPS and not is_ext(op) and not ISCMP[op][0]:
        return False
    if ref_type(i.to) != RTMP or ref_val(i.to) < TMP0 or defs[ref_val(i.to)] != 1:
        return False
    nreg = 0
    a = i.arg0
    at = ref_type(a)
    if at == RMEM:
        return False
    if at == RTMP and ref_val(a) != 0:
        av = ref_val(a)
        if av < TMP0 or defs[av] != 1:
            return False
        nreg += 1
    a = i.arg1
    at = ref_type(a)
    if at == RMEM:
        return False
    if at == RTMP and ref_val(a) != 0:
        av = ref_val(a)
        if av < TMP0 or defs[av] != 1:
            return False
        nreg += 1
    return nreg <= 1


def _is_foldable_addr_op(i: Ins, fn: Fn, defs: array.array) -> bool:
    """True if `i` is `base +/- small_imm` (KL) that folds into load/store addressing on amd64 and arm64."""

    if i.op not in (O.add, O.sub) or i.cls != KL:
        return False
    if ref_type(i.to) != RTMP or ref_val(i.to) < TMP0 or defs[ref_val(i.to)] != 1:
        return False
    a0, a1 = i.arg0, i.arg1
    if i.op == O.add and ref_type(a0) == RCON:
        a0, a1 = a1, a0
    if ref_type(a0) != RTMP or ref_val(a0) < TMP0 or defs[ref_val(a0)] != 1 or ref_type(a1) != RCON:
        return False
    c = fn.con[ref_val(a1)]
    return c.type == CBITS and type(c.bits) is int and -256 <= c.bits <= 4095


def sink_cold_uses(
        fn: Fn,
        *,
        check_abort: ta.Callable[[], None] | None = None,
) -> bool:
    """
    Sink cheap <=1-register computations from hot blocks into `.cold` blocks when:
      1. Every use of the result is in `.cold` blocks (e.g. GCM placed the def at the hot LCA of multiple `.cold`
         pads), so cloning into `.cold` deletes the instruction and any hot spill completely; OR
      2. The instruction is a foldable `base +/- imm` address whose hot uses are all load/store addresses and whose
         non-address uses are all in `.cold` blocks, so cloning the `.cold` uses lets `isel` fold the hot uses into
         `[base + imm]` and delete the `add`/`sub` (and its spill) from the hot path.
    """

    nblk = fn.nblk
    rpo = fn.rpo
    is_cold_arr = bytearray(nblk)
    has_cold = False
    for bi in range(nblk):
        if rpo[bi].name.endswith('.cold'):
            is_cold_arr[bi] = 1
            has_cold = True
    if not has_cold:
        return False

    abort = check_abort
    any_changed = False
    # Bit flags per temp: 1=phi_used, 2=cold_used, 4=hot_non_mem_used, 8=hot_mem_used, 16=to_delete.
    for _ in range(2):
        ntmp = fn.ntmp
        defs = array.array('i', bytes(ntmp * 4))
        flags = bytearray(ntmp)
        hot_def_v: list[int] = []
        hot_def_i: list[Ins] = []

        for bi in range(nblk):
            if abort is not None and (bi & 127) == 0:
                abort()
            b = rpo[bi]
            is_cold = is_cold_arr[bi]
            phi = b.phi
            while phi is not None:
                if ref_type(phi.to) == RTMP and ref_val(phi.to) >= TMP0:
                    defs[ref_val(phi.to)] += 1
                for a in phi.arg:
                    if ref_type(a) == RTMP and ref_val(a) >= TMP0:
                        flags[ref_val(a)] |= 1
                phi = phi.link

            for i in b.ins:
                to = i.to
                if ref_type(to) == RTMP and ref_val(to) >= TMP0:
                    tv = ref_val(to)
                    defs[tv] += 1
                    if not is_cold:
                        hot_def_v.append(tv)
                        hot_def_i.append(i)

                op = i.op
                if op == O.coldmap:
                    # Observed stackmap values have zero register demand; never sink/delete their hot defs.
                    for vr in fn.cold_sites[rsval(i.arg0)].vals:
                        if ref_type(vr) == RTMP and ref_val(vr) >= TMP0:
                            flags[ref_val(vr)] |= 4
                    continue

                a0 = i.arg0
                a0_is_tmp = ref_type(a0) == RTMP and ref_val(a0) >= TMP0
                if a0_is_tmp:
                    v0 = ref_val(a0)
                    if is_cold:
                        flags[v0] |= 2
                    elif is_load(op) or is_vload(op):
                        flags[v0] |= 8
                    else:
                        flags[v0] |= 4
                a1 = i.arg1
                if ref_type(a1) == RTMP and ref_val(a1) >= TMP0:
                    v1 = ref_val(a1)
                    if is_cold:
                        flags[v1] |= 2
                    elif (is_store(op) or is_vstore(op)) and not (a0_is_tmp and ref_val(a0) == v1):
                        flags[v1] |= 8
                    else:
                        flags[v1] |= 4

            ja = b.jmp.arg
            if ref_type(ja) == RTMP and ref_val(ja) >= TMP0:
                flags[ref_val(ja)] |= 2 if is_cold else 4

        # Select candidates to clone into `.cold` blocks.
        to_clone: dict[int, Ins] = {}
        any_delete = False
        for k_hd in range(len(hot_def_v)):
            v = hot_def_v[k_hd]
            fl = flags[v]
            # Must have cold_used (2) and NOT phi_used (1) and NOT hot_non_mem_used (4).
            if (fl & 7) != 2:
                continue
            di = hot_def_i[k_hd]
            if not (fl & 8):
                if _is_sinkable_cold_op(di, fn, defs):
                    to_clone[v] = di
                    flags[v] |= 16
                    any_delete = True
            elif _is_foldable_addr_op(di, fn, defs):
                to_clone[v] = di

        if not to_clone:
            break

        any_changed = True
        # Clone into each `.cold` block that uses a candidate, respecting parallel-copy and sel0/sel1 groups.
        for bi in range(nblk):
            if not is_cold_arr[bi]:
                continue
            b = rpo[bi]
            ins = b.ins
            nins = len(ins)
            # Quick check whether this cold block references any candidate.
            touches = ref_type(b.jmp.arg) == RTMP and ref_val(b.jmp.arg) in to_clone
            if not touches:
                for i in ins:
                    if (
                            (ref_type(i.arg0) == RTMP and ref_val(i.arg0) in to_clone) or
                            (ref_type(i.arg1) == RTMP and ref_val(i.arg1) in to_clone)
                    ):
                        touches = True
                        break
            if not touches:
                continue

            local: dict[int, Ref] = {}
            out: list[Ins] = []
            p = 0
            while p < nins:
                grp_start = p
                g0 = ins[p]
                p += 1
                if g0.op == O.copy and is_reg(g0.to):
                    while p < nins and ins[p].op == O.copy and is_reg(ins[p].to):
                        p += 1
                    if p < nins and ins[p].op == O.call:
                        p += 1
                elif g0.op == O.sel0:
                    while p < nins and ins[p].op == O.sel1:
                        p += 1

                for idx in range(grp_start, p):
                    gi = ins[idx]
                    a0 = gi.arg0
                    if ref_type(a0) == RTMP and ref_val(a0) in to_clone:
                        av = ref_val(a0)
                        rep = local.get(av)
                        if rep is None:
                            d = to_clone[av]
                            rep = new_tmp('csnk', d.cls, fn)
                            out.append(Ins(d.op, d.cls, rep, d.arg0, d.arg1))
                            local[av] = rep
                        gi.arg0 = rep
                    a1 = gi.arg1
                    if ref_type(a1) == RTMP and ref_val(a1) in to_clone:
                        av = ref_val(a1)
                        rep = local.get(av)
                        if rep is None:
                            d = to_clone[av]
                            rep = new_tmp('csnk', d.cls, fn)
                            out.append(Ins(d.op, d.cls, rep, d.arg0, d.arg1))
                            local[av] = rep
                        gi.arg1 = rep

                for idx in range(grp_start, p):
                    out.append(ins[idx])

            if ref_type(b.jmp.arg) == RTMP and ref_val(b.jmp.arg) in to_clone:
                v = ref_val(b.jmp.arg)
                rep = local.get(v)
                if rep is None:
                    d = to_clone[v]
                    rep = new_tmp('csnk', d.cls, fn)
                    out.append(Ins(d.op, d.cls, rep, d.arg0, d.arg1))
                    local[v] = rep
                b.jmp.arg = rep

            b.ins = out

        if any_delete:
            for bi in range(nblk):
                if is_cold_arr[bi]:
                    continue
                b = rpo[bi]
                ins_b = b.ins
                has_del = False
                for i in ins_b:
                    to = i.to
                    if ref_type(to) == RTMP and (tv := ref_val(to)) < ntmp and (flags[tv] & 16):
                        has_del = True
                        break
                if has_del:
                    b.ins = [
                        i
                        for i in ins_b
                        if not (ref_type(i.to) == RTMP and (tv := ref_val(i.to)) < ntmp and (flags[tv] & 16))
                    ]

    return any_changed
