"""Reuse spill storage with exact interference coloring and frequency ordering, after regalloc (docs/67)."""
import array
import itertools

from .ops import O
from .ops import is_store
from .types import RMEM
from .types import RSLOT
from .types import SLOT
from .types import Blk
from .types import Fn
from .types import Ref
from .types import kwide
from .types import rsval


##


_WBITS = 58  # even (so 2-slot alignment never straddles a word boundary) and < HIR's 59-bit compact Rep.INT limit
_WMASK = (1 << _WBITS) - 1
_EVEN58 = _WMASK // 3  # 010101... across 58 bits: bit 0, 2, ..., 56


def _flow_step_1(
        in_w: array.array,
        out_w: array.array,
        use_w: array.array,
        kill_w: array.array,
        base: int,
        s1base: int,
        nw: int,
) -> bool:
    chg = False
    for k in range(nw):
        o = in_w[s1base + k]
        out_w[base + k] = o
        lv = use_w[base + k] | (o & ~kill_w[base + k])
        if lv != in_w[base + k]:
            in_w[base + k] = lv
            chg = True
    return chg


def _flow_step_2(
        in_w: array.array,
        out_w: array.array,
        use_w: array.array,
        kill_w: array.array,
        base: int,
        s1base: int,
        s2base: int,
        nw: int,
) -> bool:
    chg = False
    for k in range(nw):
        o = in_w[s1base + k] | in_w[s2base + k]
        out_w[base + k] = o
        lv = use_w[base + k] | (o & ~kill_w[base + k])
        if lv != in_w[base + k]:
            in_w[base + k] = lv
            chg = True
    return chg


def _flow_step_0(
        in_w: array.array,
        out_w: array.array,
        use_w: array.array,
        base: int,
        nw: int,
) -> bool:
    chg = False
    for k in range(nw):
        out_w[base + k] = 0
        lv = use_w[base + k]
        if lv != in_w[base + k]:
            in_w[base + k] = lv
            chg = True
    return chg


def _or_interf_row(interf_w: array.array, wbase: int, live_w: array.array, nw: int) -> None:
    for k in range(nw):
        v = live_w[k]
        if v != 0:
            interf_w[wbase + k] |= v


def _copy_slice(dst: array.array, src: array.array, base: int, nw: int) -> None:
    for k in range(nw):
        dst[k] = src[base + k]


def _reuse_slots_wide(
        fn: Fn,
        first_slot: int,
        prefer_high: bool,
        slots: list[int],
        indices: dict[int, int],
        widths: list[int],
        blocks: list[Blk],
) -> bool:
    """Dense 58-bit/word `array('q')` path for functions with `nslot > 58` (zero multi-digit PyLong bitwise ops)."""

    nslot = len(slots)
    nblk = fn.nblk
    nw = (nslot + _WBITS - 1) // _WBITS
    zero_all = bytes(nblk * nw * 8)
    zero_row = bytes(nw * 8)
    use_w = array.array('q', zero_all)
    kill_w = array.array('q', zero_all)
    used_arr = bytearray(nslot)
    hot_weight = [0] * nslot
    cold_weight = [0] * nslot
    mem = fn.mem

    # Per-block compact slot-op records: flat list of ints, 6 ints per touching instruction:
    # (r0, r1, k0, k1, w0, w1) with -1 for unused slots (at most to, a0, a1 -> <= 2 reads/kills/writes).
    blk_ops: list[list[int]] = [[] for _ in range(nblk)]
    blk_jmp = [-1] * nblk

    def check_mem_addr(m_idx: int) -> bool:
        m = mem[m_idx]
        mb = m.base
        if mb.type == RMEM or (mb.type == RSLOT and rsval(mb) >= first_slot):
            return False
        mi = m.index
        if mi.type == RMEM or (mi.type == RSLOT and rsval(mi) >= first_slot):
            return False
        return True

    for b in blocks:
        if b.phi is not None:
            return False
        bid = b.id
        base = bid * nw
        is_cold = b.name.endswith('.cold')
        w_blk = b.loop if b.loop > 1 else 1
        w_arr = cold_weight if is_cold else hot_weight
        ops_list = blk_ops[bid]
        for i in b.ins:
            to = i.to
            arg = i.arg
            a0 = arg[0]
            a1 = arg[1]
            to_t, a0_t, a1_t = to.type, a0.type, a1.type
            if (
                    to_t != RSLOT and to_t != RMEM and
                    a0_t != RSLOT and a0_t != RMEM and
                    a1_t != RSLOT and a1_t != RMEM
            ):
                continue

            op = i.op
            st = is_store(op)
            width = 2 if op in (O.storel, O.stored) else 1 if st else 1 + kwide(i.cls)
            r0 = r1 = k0 = k1 = w0 = w1 = -1

            if to_t == RMEM:
                if not check_mem_addr(to.val):
                    return False
            elif to_t == RSLOT:
                s = rsval(to)
                if s >= first_slot:
                    n = indices.get(s, -1)
                    if n == -1 or width > widths[n]:
                        return False
                    used_arr[n] = 1
                    w0 = n
                    if width == widths[n]:
                        k0 = n
                    else:
                        r0 = n

            for aidx, r in ((0, a0), (1, a1)):
                rt = r.type
                if rt == RMEM:
                    if not check_mem_addr(r.val):
                        return False
                elif rt == RSLOT:
                    s = rsval(r)
                    if s >= first_slot:
                        if op == O.addr:
                            return False
                        n = indices.get(s, -1)
                        if n == -1 or width > widths[n]:
                            return False
                        used_arr[n] = 1
                        is_wr = (st and aidx == 1) or op == O.swap
                        if is_wr:
                            if w0 == -1 or w0 == n:
                                w0 = n
                            else:
                                w1 = n
                            if width == widths[n]:
                                if k0 == -1 or k0 == n:
                                    k0 = n
                                else:
                                    k1 = n
                            else:
                                if r0 == -1 or r0 == n:
                                    r0 = n
                                elif r1 == -1 or r1 == n:
                                    r1 = n
                                else:
                                    return False
                            if op == O.swap:
                                if r0 == -1 or r0 == n:
                                    r0 = n
                                elif r1 == -1 or r1 == n:
                                    r1 = n
                                else:
                                    return False
                        else:
                            if r0 == -1 or r0 == n:
                                r0 = n
                            elif r1 == -1 or r1 == n:
                                r1 = n
                            else:
                                return False

            if r0 != -1 or w0 != -1:
                ops_list.extend((r0, r1, k0, k1, w0, w1))
                # Distinct touched slots get +w_blk once per instruction.
                t0 = r0 if r0 != -1 else w0
                w_arr[t0] += w_blk
                t1 = -1
                for cand in (r1, w0, w1):
                    if cand != -1 and cand != t0 and cand != t1:
                        w_arr[cand] += w_blk
                        if t1 == -1:
                            t1 = cand
                        else:
                            t0 = cand  # at most 3 distinct slots possible

                if r0 != -1:
                    wi = r0 // _WBITS
                    bit = 1 << (r0 - wi * _WBITS)
                    if not (kill_w[base + wi] & bit):
                        use_w[base + wi] |= bit
                if r1 != -1:
                    wi = r1 // _WBITS
                    bit = 1 << (r1 - wi * _WBITS)
                    if not (kill_w[base + wi] & bit):
                        use_w[base + wi] |= bit
                if k0 != -1:
                    wi = k0 // _WBITS
                    kill_w[base + wi] |= 1 << (k0 - wi * _WBITS)
                if k1 != -1:
                    wi = k1 // _WBITS
                    kill_w[base + wi] |= 1 << (k1 - wi * _WBITS)

        ja = b.jmp.arg
        if ja.type == RMEM:
            if not check_mem_addr(ja.val):
                return False
        elif ja.type == RSLOT:
            s = rsval(ja)
            if s >= first_slot:
                n = indices.get(s, -1)
                if n == -1 or 1 > widths[n]:
                    return False
                used_arr[n] = 1
                blk_jmp[bid] = n
                w_arr[n] += w_blk
                wi = n // _WBITS
                bit = 1 << (n - wi * _WBITS)
                if not (kill_w[base + wi] & bit):
                    use_w[base + wi] |= bit

    in_w = array.array('q', zero_all)
    out_w = array.array('q', zero_all)
    rpo = fn.rpo
    while True:
        changed = False
        for ri in range(nblk - 1, -1, -1):
            b = rpo[ri]
            bid = b.id
            base = bid * nw
            s1 = b.s1
            s2 = b.s2
            if s1 is not None:
                if s2 is not None:
                    if _flow_step_2(in_w, out_w, use_w, kill_w, base, s1.id * nw, s2.id * nw, nw):
                        changed = True
                elif _flow_step_1(in_w, out_w, use_w, kill_w, base, s1.id * nw, nw):
                    changed = True
            elif s2 is not None:
                if _flow_step_1(in_w, out_w, use_w, kill_w, base, s2.id * nw, nw):
                    changed = True
            elif _flow_step_0(in_w, out_w, use_w, base, nw):
                changed = True

        if not changed:
            break

    interf_w = array.array('q', bytes(nslot * nw * 8))
    live_w = array.array('q', zero_row)
    for b in blocks:
        bid = b.id
        _copy_slice(live_w, out_w, bid * nw, nw)
        jn = blk_jmp[bid]
        if jn != -1:
            wi = jn // _WBITS
            live_w[wi] |= 1 << (jn - wi * _WBITS)

        ops_list = blk_ops[bid]
        oi = len(ops_list)
        while oi > 0:
            oi -= 6
            r0 = ops_list[oi]
            r1 = ops_list[oi + 1]
            k0 = ops_list[oi + 2]
            k1 = ops_list[oi + 3]
            w0 = ops_list[oi + 4]
            w1 = ops_list[oi + 5]
            if w0 != -1:
                # live_w temporarily includes w0, w1, r0, r1 for interference; restore kills afterward.
                w0_wi = w0 // _WBITS
                w0_bit = 1 << (w0 - w0_wi * _WBITS)
                live_w[w0_wi] |= w0_bit
                if w1 != -1:
                    w1_wi = w1 // _WBITS
                    w1_bit = 1 << (w1 - w1_wi * _WBITS)
                    live_w[w1_wi] |= w1_bit
                if r0 != -1:
                    r0_wi = r0 // _WBITS
                    live_w[r0_wi] |= 1 << (r0 - r0_wi * _WBITS)
                if r1 != -1:
                    r1_wi = r1 // _WBITS
                    live_w[r1_wi] |= 1 << (r1 - r1_wi * _WBITS)

                wb0 = w0 * nw
                _or_interf_row(interf_w, wb0, live_w, nw)
                interf_w[wb0 + w0_wi] &= ~w0_bit
                if w1 != -1:
                    wb1 = w1 * nw
                    _or_interf_row(interf_w, wb1, live_w, nw)
                    interf_w[wb1 + w1_wi] &= ~w1_bit

            if k0 != -1:
                ki = k0 // _WBITS
                live_w[ki] &= ~(1 << (k0 - ki * _WBITS))
            if k1 != -1:
                ki = k1 // _WBITS
                live_w[ki] &= ~(1 << (k1 - ki * _WBITS))
            if r0 != -1:
                ri_ = r0 // _WBITS
                live_w[ri_] |= 1 << (r0 - ri_ * _WBITS)
            if r1 != -1:
                ri_ = r1 // _WBITS
                live_w[ri_] |= 1 << (r1 - ri_ * _WBITS)

    if fn.start is not None:
        _copy_slice(live_w, in_w, fn.start.id * nw, nw)
        for k in range(nw):
            m = live_w[k]
            if m != 0:
                off = k * _WBITS
                while m != 0:
                    bit = m & -m
                    n = off + bit.bit_length() - 1
                    nb = n * nw
                    _or_interf_row(interf_w, nb, live_w, nw)
                    interf_w[nb + k] &= ~bit
                    m &= m - 1

    # Symmetrize interference graph.
    for n in range(nslot):
        nb = n * nw
        ni = n // _WBITS
        nbit = 1 << (n - ni * _WBITS)
        for k in range(nw):
            m = interf_w[nb + k]
            if m != 0:
                off = k * _WBITS
                while m != 0:
                    bit = m & -m
                    other = off + bit.bit_length() - 1
                    interf_w[other * nw + ni] |= nbit
                    m &= m - 1

    extent = (fn.slot - first_slot + 1) & -2
    ew = (extent + _WBITS - 1) // _WBITS
    tail_bits = extent - (ew - 1) * _WBITS
    tail_mask1 = (1 << tail_bits) - 1 if tail_bits < _WBITS else _WMASK
    tail_mask2 = tail_mask1 // 3

    active_slots = [n for n in range(nslot) if used_arr[n]]
    active_slots.sort(key=lambda n: (-hot_weight[n], -cold_weight[n], n))

    placed_pos = [-1] * nslot
    colored_w = array.array('q', zero_row)
    busy_w = array.array('q', bytes(ew * 8))
    size = 0
    for n in active_slots:
        for ek in range(ew):
            busy_w[ek] = 0
        nb = n * nw
        for k in range(nw):
            m = interf_w[nb + k] & colored_w[k]
            if m != 0:
                off = k * _WBITS
                while m != 0:
                    bit = m & -m
                    other = off + bit.bit_length() - 1
                    p = placed_pos[other]
                    pw = widths[other]
                    pwi = p // _WBITS
                    busy_w[pwi] |= ((1 << pw) - 1) << (p - pwi * _WBITS)
                    m &= m - 1

        width = widths[n]
        pos = -1
        for ek in range(ew):
            bw = busy_w[ek]
            if width == 2:
                lim = tail_mask2 if ek == ew - 1 else _EVEN58
                free = (~bw) & (~(bw >> 1)) & lim
            else:
                lim = tail_mask1 if ek == ew - 1 else _WMASK
                free = (~bw) & lim
            if free != 0:
                pos = ek * _WBITS + (free & -free).bit_length() - 1
                break

        if pos < 0:
            return False
        placed_pos[n] = pos
        ni = n // _WBITS
        colored_w[ni] |= 1 << (n - ni * _WBITS)
        if pos + width > size:
            size = pos + width

    size = (size + 3) & -4
    if first_slot + size > fn.slot:
        return False

    locations: dict[int, int] = {}
    for n in active_slots:
        pos = placed_pos[n]
        if prefer_high:
            pos = size - pos - widths[n]
        locations[slots[n]] = first_slot + pos

    if first_slot + size == fn.slot and all(locations[s] == s for s in locations):
        return False

    for b in blocks:
        for i in b.ins:
            to = i.to
            if to.type == RSLOT:
                ns = locations.get(rsval(to))
                if ns is not None:
                    i.to = SLOT(ns)
            arg = i.arg
            a0 = arg[0]
            if a0.type == RSLOT:
                ns = locations.get(rsval(a0))
                if ns is not None:
                    arg[0] = SLOT(ns)
            a1 = arg[1]
            if a1.type == RSLOT:
                ns = locations.get(rsval(a1))
                if ns is not None:
                    arg[1] = SLOT(ns)

        ja = b.jmp.arg
        if ja.type == RSLOT:
            ns = locations.get(rsval(ja))
            if ns is not None:
                b.jmp.arg = SLOT(ns)

    for t in fn.tmp:
        if t.slot >= first_slot:
            t.slot = locations.get(t.slot, -1)

    fn.slot = first_slot + size
    return True


def reuse_slots(fn: Fn, first_slot: int, *, prefer_high: bool = False) -> bool:
    """
    Keep explicit allocations and incoming arguments fixed; reuse only the spiller's private, unaddressed slots.
    Exact block-level liveness builds a per-slot interference bitmask graph (immune to `.cold` block layout order
    and lifetime holes), and greedy coloring assigns storage in decreasing order of hot access weight. All sizes are
    in four-byte units.

    When ``prefer_high`` is set (amd64 frame-pointer functions, where offsets are ``-4 * (fn.slot - s)``), the
    assigned spill area is mirrored so the hottest slots sit closest to ``%rbp`` (1-byte ``disp8``).

    Unknown or address-taken spill locations leave the original layout intact. A partial write counts as a read of
    its whole slot rather than killing the remaining bytes. No instructions, register assignments or CFG edges move.
    """

    if fn.slot <= first_slot:
        return False
    sizes: dict[int, int] = {}
    for t in fn.tmp:
        if t.slot >= first_slot:
            sizes[t.slot] = max(sizes.get(t.slot, 0), 1 + kwide(t.cls))

    if not sizes:
        return False
    slots = sorted(sizes)
    if any(a + sizes[a] > b for a, b in itertools.pairwise(slots)):
        return False
    indices = {s: n for n, s in enumerate(slots)}
    widths = [sizes[s] for s in slots]
    nslot = len(slots)
    blocks: list[Blk] = []
    b_cur = fn.start
    while b_cur is not None:
        blocks.append(b_cur)
        b_cur = b_cur.link

    if nslot > _WBITS:
        return _reuse_slots_wide(fn, first_slot, prefer_high, slots, indices, widths, blocks)

    nblk = fn.nblk
    use = [0] * nblk
    kill = [0] * nblk
    used = 0
    hot_weight = [0] * nslot
    cold_weight = [0] * nslot
    unsupported = False

    def slot_index(r: Ref) -> int:
        nonlocal unsupported
        if r.type == RMEM:
            m = fn.mem[r.val]

            # Taking a spill location's address would defeat memory liveness. The spiller normally emits only
            # direct SLOT operands; leave unfamiliar nested addressing to the original layout.
            for a in (m.base, m.index):
                if a.type == RMEM or (a.type == RSLOT and rsval(a) >= first_slot):
                    unsupported = True

        elif r.type == RSLOT:
            s = rsval(r)
            if s >= first_slot:
                n = indices.get(s, -1)
                if n == -1:
                    unsupported = True
                return n

        return -1

    def access(r: Ref, width: int, write: bool = False) -> tuple[int, int, int]:
        nonlocal unsupported, used
        n = slot_index(r)
        if n == -1:
            return 0, 0, 0
        if width > widths[n]:
            unsupported = True
        bit = 1 << n
        used |= bit
        if write:
            return (0, bit, bit) if width == widths[n] else (bit, 0, bit)
        return bit, 0, 0

    blk_ins_ops: list[list[tuple[int, int, int]]] = [[] for _ in range(nblk)]
    blk_jmp_reads = [0] * nblk

    for b in blocks:
        if b.phi is not None:
            return False  # allocation must have resolved every phi
        bid = b.id
        is_cold = b.name.endswith('.cold')
        w_blk = max(1, b.loop)
        w_arr = cold_weight if is_cold else hot_weight
        u = k = 0
        ops_list = blk_ins_ops[bid]
        for i in b.ins:
            to = i.to
            arg = i.arg
            a0 = arg[0]
            a1 = arg[1]
            to_t, a0_t, a1_t = to.type, a0.type, a1.type
            if (
                    to_t != RSLOT and to_t != RMEM and
                    a0_t != RSLOT and a0_t != RMEM and
                    a1_t != RSLOT and a1_t != RMEM
            ):
                continue

            width = 2 if i.op in (O.storel, O.stored) else 1 if is_store(i.op) else 1 + kwide(i.cls)
            reads, kills, all_wr = access(to, width, True) if to_t in (RSLOT, RMEM) else (0, 0, 0)
            for aidx, r in ((0, a0), (1, a1)):
                rt = r.type
                if rt != RSLOT and rt != RMEM:
                    continue
                if i.op == O.addr and rt == RSLOT and rsval(r) >= first_slot:
                    return False
                is_wr = (is_store(i.op) and aidx == 1) or i.op == O.swap
                rd, kl, wr = access(r, width, is_wr)
                reads |= rd
                kills |= kl
                all_wr |= wr
                if i.op == O.swap:
                    reads |= wr  # swap reads both of the locations it writes

            touched = reads | all_wr
            if touched:
                ops_list.append((reads, kills, all_wr))
                m = touched
                while m:
                    bit = m & -m
                    w_arr[bit.bit_length() - 1] += w_blk
                    m ^= bit

            u |= reads & ~k
            k |= kills

        ja = b.jmp.arg
        jreads = access(ja, 1)[0] if (ja.type == RSLOT or ja.type == RMEM) else 0
        if jreads:
            blk_jmp_reads[bid] = jreads
            w_arr[jreads.bit_length() - 1] += w_blk

        use[bid] = u | (jreads & ~k)
        kill[bid] = k

    if unsupported:
        return False

    incoming = [0] * nblk
    outgoing = [0] * nblk
    while True:
        changed = False
        for b in reversed(fn.rpo):
            out = 0
            if b.s1 is not None:
                out |= incoming[b.s1.id]
            if b.s2 is not None:
                out |= incoming[b.s2.id]
            bid = b.id
            live = use[bid] | (out & ~kill[bid])
            changed |= live != incoming[bid]
            incoming[bid] = live
            outgoing[bid] = out

        if not changed:
            break

    # Exact interference graph: a written slot interferes with every slot live immediately after the instruction
    # (and any slot read/written by the same instruction). Pairwise-connect entry live-ins too in case of uninit reads.
    interf = [0] * nslot
    for b in blocks:
        bid = b.id
        live = outgoing[bid] | blk_jmp_reads[bid]
        for reads, kills, all_wr in reversed(blk_ins_ops[bid]):
            if all_wr:
                live_w = live | all_wr | reads
                m = all_wr
                while m:
                    bit = m & -m
                    w = bit.bit_length() - 1
                    interf[w] |= live_w ^ bit
                    m ^= bit

            live = (live & ~kills) | reads

    if fn.start is not None:
        entry_live = incoming[fn.start.id]
        m = entry_live
        while m:
            bit = m & -m
            n = bit.bit_length() - 1
            interf[n] |= entry_live ^ bit
            m ^= bit

    for n in range(nslot):
        m = interf[n]
        if m:
            bit_n = 1 << n
            while m:
                bit = m & -m
                interf[bit.bit_length() - 1] |= bit_n
                m ^= bit

    extent = (fn.slot - first_slot + 1) & -2
    even_positions = ((1 << extent) - 1) // 3  # 010101...: starts aligned for an eight-byte value
    active_slots = [n for n in range(nslot) if (used >> n) & 1]
    active_slots.sort(key=lambda n: (-hot_weight[n], -cold_weight[n], n))

    placed_pos = [-1] * nslot
    placed_mask = [0] * nslot
    colored = 0
    size = 0
    for n in active_slots:
        busy = 0
        nb = interf[n] & colored
        while nb:
            bit = nb & -nb
            busy |= placed_mask[bit.bit_length() - 1]
            nb ^= bit

        width = widths[n]
        mask = (1 << width) - 1
        free = ~busy
        if width == 2:
            free &= (free >> 1) & even_positions  # both chunks free, with an aligned start
        if not free:
            return False
        pos = (free & -free).bit_length() - 1
        placed_pos[n] = pos
        placed_mask[n] = mask << pos
        colored |= 1 << n
        if pos + width > size:
            size = pos + width

    # Preserve the spiller's 16-byte area alignment. ARM64 puts padding before the slots; changing the total's
    # parity relative to first_slot would misalign eight-byte spills despite their aligned relative positions.
    size = (size + 3) & -4
    if first_slot + size > fn.slot:
        return False

    locations: dict[int, int] = {}
    for n in active_slots:
        pos = placed_pos[n]
        if prefer_high:
            pos = size - pos - widths[n]
        locations[slots[n]] = first_slot + pos

    if first_slot + size == fn.slot and all(locations[s] == s for s in locations):
        return False

    for b in blocks:
        for i in b.ins:
            to = i.to
            if to.type == RSLOT:
                ns = locations.get(rsval(to))
                if ns is not None:
                    i.to = SLOT(ns)
            arg = i.arg
            a0 = arg[0]
            if a0.type == RSLOT:
                ns = locations.get(rsval(a0))
                if ns is not None:
                    arg[0] = SLOT(ns)
            a1 = arg[1]
            if a1.type == RSLOT:
                ns = locations.get(rsval(a1))
                if ns is not None:
                    arg[1] = SLOT(ns)

        ja = b.jmp.arg
        if ja.type == RSLOT:
            ns = locations.get(rsval(ja))
            if ns is not None:
                b.jmp.arg = SLOT(ns)

    for t in fn.tmp:
        if t.slot >= first_slot:
            t.slot = locations.get(t.slot, -1)

    fn.slot = first_slot + size
    return True
