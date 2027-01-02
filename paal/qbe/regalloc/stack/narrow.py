"""Single-word spill-slot coloring (`ns <= 58`) and top-level `reuse_slots` entry point (docs/67)."""
import itertools
import typing as ta

from ...ir.ops import O
from ...ir.ops import is_store
from ...ir.ops import is_vload
from ...ir.ops import is_vstore
from ...ir.types import KV
from ...ir.types import RMEM
from ...ir.types import RSLOT
from ...ir.types import SLOT
from ...ir.types import Blk
from ...ir.types import Fn
from ...ir.types import Ref
from ...ir.types import kwide
from ...ir.types import ref_type
from ...ir.types import ref_val
from ...ir.types import rsval
from .wide import WBITS
from .wide import reuse_slots_wide


##


def reuse_slots(
        fn: Fn,
        first_slot: int,
        *,
        prefer_high: bool = False,
        vbytes: int = 16,
        check_abort: ta.Callable[[], None] | None = None,
) -> bool:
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
    vw = max(4, vbytes // 4)
    sizes: dict[int, int] = {}
    for t in fn.tmp:
        if t.slot >= first_slot:
            w = vw if t.cls == KV else 1 + kwide(t.cls)
            sizes[t.slot] = max(sizes.get(t.slot, 0), w)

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

    if nslot > WBITS or (fn.slot - first_slot + 1) > WBITS:
        return reuse_slots_wide(fn, first_slot, prefer_high, slots, indices, widths, blocks, vw, check_abort)

    nblk = fn.nblk
    use = [0] * nblk
    kill = [0] * nblk
    used = 0
    hot_weight = [0] * nslot
    cold_weight = [0] * nslot
    unsupported = False

    def slot_index(r: Ref) -> int:
        nonlocal unsupported
        if ref_type(r) == RMEM:
            m = fn.mem[ref_val(r)]

            # Taking a spill location's address would defeat memory liveness. The spiller normally emits only
            # direct SLOT operands; leave unfamiliar nested addressing to the original layout.
            for a in (m.base, m.index):
                if ref_type(a) == RMEM or (ref_type(a) == RSLOT and rsval(a) >= first_slot):
                    unsupported = True

        elif ref_type(r) == RSLOT:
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

    for bi, b in enumerate(blocks):
        if check_abort is not None and (bi & 127) == 0:
            check_abort()
        if b.phi is not None:
            return False  # allocation must have resolved every phi
        bid = b.id
        is_cold = b.name.endswith('.cold')
        w_blk = max(1, b.loop)
        w_arr = cold_weight if is_cold else hot_weight
        u = k = 0
        ops_list = blk_ins_ops[bid]
        for i in b.ins:
            if i.op == O.coldmap:
                reads = 0
                for vr in fn.cold_sites[rsval(i.arg0)].vals:
                    if ref_type(vr) == RSLOT:
                        rd, _, _ = access(vr, 1, False)
                        reads |= rd
                if reads:
                    ops_list.append((reads, 0, 0))
                    m = reads
                    while m:
                        bit = m & -m
                        w_arr[bit.bit_length() - 1] += w_blk
                        m ^= bit
                    u |= reads & ~k
                continue

            to = i.to
            a0 = i.arg0
            a1 = i.arg1
            to_t, a0_t, a1_t = ref_type(to), ref_type(a0), ref_type(a1)
            if (
                    to_t != RSLOT and to_t != RMEM and
                    a0_t != RSLOT and a0_t != RMEM and
                    a1_t != RSLOT and a1_t != RMEM
            ):
                continue

            st = is_store(i.op) or is_vstore(i.op)
            width = (
                vw if is_vstore(i.op) or is_vload(i.op) or i.cls == KV else
                2 if i.op in (O.storel, O.stored) else
                1 if st else
                1 + kwide(i.cls)
            )
            reads, kills, all_wr = access(to, width, True) if to_t in (RSLOT, RMEM) else (0, 0, 0)
            for aidx, r in ((0, a0), (1, a1)):
                rt = ref_type(r)
                if rt != RSLOT and rt != RMEM:
                    continue
                if i.op == O.addr and rt == RSLOT and rsval(r) >= first_slot:
                    return False
                is_wr = (st and aidx == 1) or i.op == O.swap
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
        jreads = access(ja, 1)[0] if (ref_type(ja) == RSLOT or ref_type(ja) == RMEM) else 0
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
        if check_abort is not None:
            check_abort()
        changed = False
        for b in reversed(fn.rpo):
            out = 0
            if b.targets is not None:
                for tb in b.targets:
                    out |= incoming[tb.id]
            else:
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
    even_positions_w4 = even_positions & ((1 << max(0, extent - 2)) - 1)  # aligned starts with pos + 3 < extent
    even_positions_w8 = even_positions & ((1 << max(0, extent - 6)) - 1)  # aligned starts with pos + 7 < extent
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
        if width == 8:
            f2 = free & (free >> 1)
            f4 = f2 & (f2 >> 2)
            free = f4 & (f4 >> 4) & even_positions_w8
        elif width == 4:
            free &= (free >> 1) & (free >> 2) & (free >> 3) & even_positions_w4
        elif width == 2:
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
            if i.op == O.coldmap:
                svals = fn.cold_sites[rsval(i.arg0)].vals
                for vi in range(len(svals)):
                    vr = svals[vi]
                    if ref_type(vr) == RSLOT:
                        ns = locations.get(rsval(vr))
                        if ns is not None:
                            svals[vi] = SLOT(ns)
                continue

            to = i.to
            if ref_type(to) == RSLOT:
                ns = locations.get(rsval(to))
                if ns is not None:
                    i.to = SLOT(ns)
            a0 = i.arg0
            if ref_type(a0) == RSLOT:
                ns = locations.get(rsval(a0))
                if ns is not None:
                    i.arg0 = SLOT(ns)
            a1 = i.arg1
            if ref_type(a1) == RSLOT:
                ns = locations.get(rsval(a1))
                if ns is not None:
                    i.arg1 = SLOT(ns)

        ja = b.jmp.arg
        if ref_type(ja) == RSLOT:
            ns = locations.get(rsval(ja))
            if ns is not None:
                b.jmp.arg = SLOT(ns)

    for t in fn.tmp:
        if t.slot >= first_slot:
            t.slot = locations.get(t.slot, -1)

    fn.slot = first_slot + size
    return True
