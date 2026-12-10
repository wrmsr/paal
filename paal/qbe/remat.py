"""Rebuild cheap addresses and integer constants after global scheduling, before selection (docs/67)."""
from .bits import wrap64
from .cfg import loopiter
from .load import loadsz
from .load import storesz
from .ops import O
from .ops import is_ext
from .ops import is_load
from .ops import is_store
from .ops import optab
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
from .types import R
from .types import Ref
from .types import is_reg
from .util import ISCMP
from .util import Context
from .util import get_con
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
    b = fn.start
    while b is not None:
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
        b = b.link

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
    has_loop = False
    if fn.nblk > 0 and len(fn.rpo) >= fn.nblk:
        b = fn.start
        while b is not None:
            if b.loop > 1:
                has_loop = True
                break
            b = b.link
    if has_loop:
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

    b = fn.start
    while b is not None:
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
                        prefix.append(fn.arena.alloc(Ins, d.op, d.cls, replacement, list(d.arg)))
                        local[r.val] = replacement

                    i.arg[n] = replacement

            out.extend(prefix)
            out.extend(group)
            if group[-1].op == O.call:
                local.clear()

        b.ins = out
        b = b.link

    remaining: set[int] = set()
    work: list[Ref] = []
    b = fn.start
    while b is not None:
        for i in b.ins:
            work.extend(i.arg)
        work.append(b.jmp.arg)
        pphi = b.phi
        while pphi is not None:
            work.extend(pphi.arg)
            pphi = pphi.link
        b = b.link

    while work:
        r = work.pop()
        if r.type == RTMP:
            remaining.add(r.val)

        elif r.type == RMEM:
            m = fn.mem[r.val]
            work.append(m.base)
            work.append(m.index)

    b = fn.start
    while b is not None:
        b.ins = [i for i in b.ins if i.to.val not in candidates or i.to.val in remaining]
        b = b.link
    return True


_WIDE_MAX_BASES = 6
_WIDE_MAX_DEPTH = 6


def _is_wide_con(r: Ref, fn: Fn) -> int | None:
    if r.type != RCON:
        return None
    c = fn.con[r.val]
    if c.type != CBITS or type(c.bits) is not int:
        return None
    v = c.bits
    if -(1 << 31) <= v <= 0xFFFFFFFF:
        return None
    return v


def _mem_offset_ok(op: int, delta: int, is_arm64: bool) -> bool:
    if not -4095 <= delta <= 4095:
        return False
    if not is_arm64:
        return True
    if op in (O.ldarl, O.stlrl, O.stlrb):
        return False
    sz = loadsz(Ins(op, KL, R, [R, R])) if is_load(op) else storesz(Ins(op, KL, R, [R, R]))
    return -256 <= delta <= 255 or (0 <= delta <= 4095 * sz and (delta % sz) == 0)


def share_wide_consts(ctx: Context, fn: Fn) -> bool:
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
    is_arm64 = ctx.T.name.startswith('arm64')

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
        ref = new_tmp(ctx, 'c64', KL, fn)
        _add_insert(entry[2], entry[3], Ins(O.copy, KL, ref, [entry[6], R]))
        entry[5].arg[entry[4]] = ref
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
                if op == O.copy and i.cls == KL and i.to.type == RTMP and i.to.val >= TMP0:
                    if (v := _is_wide_con(i.arg[0], fn)) is not None:
                        matched = None
                        for entry, _ in active:
                            if entry[0] == v:
                                matched = entry
                                break
                        if matched is not None:
                            i.arg[0] = _materialize(matched)
                            changed = True
                        else:
                            active.append(([v, i.to, bid, grp_start, 0, i, i.arg[0]], 0))
                            if len(active) > _WIDE_MAX_BASES:
                                del active[0]
                    continue

                acls = optab[op].argcls
                for n in (0, 1):
                    r = i.arg[n]
                    if r.type != RCON:
                        continue
                    v = _is_wide_con(r, fn)
                    if v is None:
                        continue
                    is_mem_addr = (is_load(op) and n == 0) or (is_store(op) and n == 1)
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
                        i.arg[n] = _materialize(exact)
                        changed = True
                        continue

                    # 2. Nearby base for a load/store address (folds into [base + delta] for 0 insns)
                    if is_mem_addr:
                        near = None
                        near_delta = 0
                        for entry, _ in active:
                            delta = v - entry[0]
                            if delta != 0 and _mem_offset_ok(op, delta, is_arm64):
                                if near is None or abs(delta) < abs(near_delta):
                                    near = entry
                                    near_delta = delta
                        if near is not None:
                            base_ref = _materialize(near)
                            addr_tmp = new_tmp(ctx, 'c64a', KL, fn)
                            _add_insert(bid, grp_start, Ins(O.add, KL, addr_tmp, [base_ref, get_con(near_delta, fn)]))
                            i.arg[n] = addr_tmp
                            changed = True
                            continue

                    # 3. Record as a candidate base for subsequent matches
                    active.append(([v, None, bid, grp_start, n, i, r], 0))
                    if len(active) > _WIDE_MAX_BASES:
                        del active[0]

            if ins[p - 1].op == O.call:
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


def _is_sinkable_cold_op(i: Ins, fn: Fn, defs: list[int]) -> bool:
    """True if `i` is a cheap, pure, <=1-register SSA op safe to clone into `.cold` blocks."""

    op = i.op
    if op not in _SINK_OPS and not is_ext(op) and not ISCMP[op][0]:
        return False
    if i.to.type != RTMP or i.to.val < TMP0 or defs[i.to.val] != 1:
        return False
    nreg = 0
    for a in i.arg:
        if a.type == RMEM:
            return False
        if a.type == RTMP and a.val != 0:
            if a.val < TMP0 or defs[a.val] != 1:
                return False
            nreg += 1
    return nreg <= 1


def _is_foldable_addr_op(i: Ins, fn: Fn, defs: list[int]) -> bool:
    """True if `i` is `base +/- small_imm` (KL) that folds into load/store addressing on amd64 and arm64."""

    if i.op not in (O.add, O.sub) or i.cls != KL:
        return False
    if i.to.type != RTMP or i.to.val < TMP0 or defs[i.to.val] != 1:
        return False
    a0, a1 = i.arg
    if i.op == O.add and a0.type == RCON:
        a0, a1 = a1, a0
    if a0.type != RTMP or a0.val < TMP0 or defs[a0.val] != 1 or a1.type != RCON:
        return False
    c = fn.con[a1.val]
    return c.type == CBITS and type(c.bits) is int and -256 <= c.bits <= 4095


def sink_cold_uses(ctx: Context, fn: Fn) -> bool:
    """
    Sink cheap <=1-register computations from hot blocks into `.cold` blocks when:
      1. Every use of the result is in `.cold` blocks (e.g. GCM placed the def at the hot LCA of multiple `.cold`
         pads), so cloning into `.cold` deletes the instruction and any hot spill completely; OR
      2. The instruction is a foldable `base +/- imm` address whose hot uses are all load/store addresses and whose
         non-address uses are all in `.cold` blocks, so cloning the `.cold` uses lets `isel` fold the hot uses into
         `[base + imm]` and delete the `add`/`sub` (and its spill) from the hot path.
    """

    has_cold = False
    b_scan = fn.start
    while b_scan is not None:
        if b_scan.name.endswith('.cold'):
            has_cold = True
            break
        b_scan = b_scan.link
    if not has_cold:
        return False

    any_changed = False
    for _ in range(2):
        ntmp = fn.ntmp
        defs = [0] * ntmp
        hot_defs: dict[int, tuple[Blk, Ins]] = {}
        phi_used: set[int] = set()
        hot_non_mem_used: set[int] = set()
        hot_mem_used: set[int] = set()
        cold_used_blks: dict[int, set[int]] = {}

        for b in fn.rpo[:fn.nblk]:
            is_cold = b.name.endswith('.cold')
            phi = b.phi
            while phi is not None:
                if phi.to.type == RTMP and phi.to.val >= TMP0:
                    defs[phi.to.val] += 1
                for a in phi.arg:
                    if a.type == RTMP and a.val >= TMP0:
                        phi_used.add(a.val)
                phi = phi.link

            for i in b.ins:
                if i.to.type == RTMP and i.to.val >= TMP0:
                    defs[i.to.val] += 1
                    if not is_cold:
                        hot_defs[i.to.val] = (b, i)

                op = i.op
                for n, a in enumerate(i.arg):
                    if a.type != RTMP or a.val < TMP0:
                        continue
                    v = a.val
                    if is_cold:
                        s = cold_used_blks.get(v)
                        if s is None:
                            cold_used_blks[v] = {b.id}
                        else:
                            s.add(b.id)
                    else:
                        is_mem = (is_load(op) and n == 0) or (
                            is_store(op) and n == 1 and not (i.arg[0].type == RTMP and i.arg[0].val == v)
                        )
                        if is_mem:
                            hot_mem_used.add(v)
                        else:
                            hot_non_mem_used.add(v)

            ja = b.jmp.arg
            if ja.type == RTMP and ja.val >= TMP0:
                if is_cold:
                    s = cold_used_blks.get(ja.val)
                    if s is None:
                        cold_used_blks[ja.val] = {b.id}
                    else:
                        s.add(b.id)
                else:
                    hot_non_mem_used.add(ja.val)

        # Select candidates to clone into `.cold` blocks.
        to_clone: dict[int, Ins] = {}
        to_delete: set[int] = set()
        for v, (_, di) in hot_defs.items():
            if v in phi_used or v not in cold_used_blks or v in hot_non_mem_used:
                continue
            if v not in hot_mem_used:
                if _is_sinkable_cold_op(di, fn, defs):
                    to_clone[v] = di
                    to_delete.add(v)
            elif _is_foldable_addr_op(di, fn, defs):
                to_clone[v] = di

        if not to_clone:
            break

        any_changed = True
        # Clone into each `.cold` block that uses a candidate, respecting parallel-copy and sel0/sel1 groups.
        for b in fn.rpo[:fn.nblk]:
            if not b.name.endswith('.cold'):
                continue
            ins = b.ins
            nins = len(ins)
            # Quick check whether this cold block references any candidate.
            touches = b.jmp.arg.type == RTMP and b.jmp.arg.val in to_clone
            if not touches:
                for i in ins:
                    if (i.arg[0].type == RTMP and i.arg[0].val in to_clone) or (
                            i.arg[1].type == RTMP and i.arg[1].val in to_clone
                    ):
                        touches = True
                        break
            if not touches:
                continue

            local: dict[int, Ref] = {}
            out: list[Ins] = []
            p = 0
            while p < nins:
                group = [ins[p]]
                p += 1
                if group[0].op == O.copy and is_reg(group[0].to):
                    while p < nins and ins[p].op == O.copy and is_reg(ins[p].to):
                        group.append(ins[p])
                        p += 1
                    if p < nins and ins[p].op == O.call:
                        group.append(ins[p])
                        p += 1
                elif group[0].op == O.sel0:
                    while p < nins and ins[p].op == O.sel1:
                        group.append(ins[p])
                        p += 1

                prefix: list[Ins] = []
                for gi in group:
                    for n, a in enumerate(gi.arg):
                        if a.type == RTMP and a.val in to_clone:
                            rep = local.get(a.val)
                            if rep is None:
                                d = to_clone[a.val]
                                rep = new_tmp(ctx, 'csnk', d.cls, fn)
                                prefix.append(fn.arena.alloc(Ins, d.op, d.cls, rep, list(d.arg)))
                                local[a.val] = rep
                            gi.arg[n] = rep
                out.extend(prefix)
                out.extend(group)

            if b.jmp.arg.type == RTMP and b.jmp.arg.val in to_clone:
                v = b.jmp.arg.val
                rep = local.get(v)
                if rep is None:
                    d = to_clone[v]
                    rep = new_tmp(ctx, 'csnk', d.cls, fn)
                    out.append(fn.arena.alloc(Ins, d.op, d.cls, rep, list(d.arg)))
                    local[v] = rep
                b.jmp.arg = rep

            b.ins = out

        if to_delete:
            for b in fn.rpo[:fn.nblk]:
                if b.name.endswith('.cold'):
                    continue
                if any(i.to.type == RTMP and i.to.val in to_delete for i in b.ins):
                    b.ins = [i for i in b.ins if not (i.to.type == RTMP and i.to.val in to_delete)]

    return any_changed
