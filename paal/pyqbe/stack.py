"""Reuse spill storage with conservative live intervals, after register allocation and block layout (docs/67)."""
import heapq
import itertools

from .cfg import iter_blks
from .ops import O
from .ops import is_store
from .types import RMEM
from .types import RSLOT
from .types import SLOT
from .types import Fn
from .types import Ref
from .types import kwide
from .types import rsval


##


def reuse_slots(fn: Fn, first_slot: int) -> bool:
    """
    Keep explicit allocations and incoming arguments fixed; reuse only the spiller's private, unaddressed slots.
    Exact block liveness extends first/last accesses across branches and loops. Intervals conservatively include
    lifetime holes, so a small linear scan suffices without an interference graph. All sizes are in four-byte units.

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
    blocks = list(iter_blks(fn))
    nblk = fn.nblk
    use = [0] * nblk
    kill = [0] * nblk
    begins = [0] * nblk
    ends = [0] * nblk
    first = [-1] * nslot
    last = [-1] * nslot
    point = 0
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

    def access(r: Ref, width: int, write: bool = False) -> tuple[int, int]:
        nonlocal unsupported
        n = slot_index(r)
        if n == -1:
            return 0, 0
        if width > widths[n]:
            unsupported = True
        if first[n] == -1:
            first[n] = point
        last[n] = point
        bit = 1 << n
        return (0, bit) if write and width == widths[n] else (bit, 0)

    for b in blocks:
        if b.phi is not None:
            return False  # allocation must have resolved every phi
        bid = b.id
        begins[bid] = point
        point += 1
        u = k = 0
        for i in b.ins:
            width = 2 if i.op in (O.storel, O.stored) else 1 if is_store(i.op) else 1 + kwide(i.cls)
            reads, writes = access(i.to, width, True)
            for arg, r in enumerate(i.arg):
                if i.op == O.addr and r.type == RSLOT and rsval(r) >= first_slot:
                    return False
                rd, wr = access(r, width, (is_store(i.op) and arg == 1) or i.op == O.swap)
                reads |= rd
                writes |= wr
                if i.op == O.swap:
                    reads |= wr  # swap reads both of the locations it writes
            u |= reads & ~k
            k |= writes
            point += 1
        reads, _ = access(b.jmp.arg, 1)
        use[bid] = u | (reads & ~k)
        kill[bid] = k
        ends[bid] = point
        point += 1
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
    # Only the earliest and latest live boundary can extend an interval. Enumerating every live bit in every block
    # is quadratic on large functions with many values live through their cold tails. Visit each location once in
    # each direction instead; accesses inside a block have already contributed their own first/last positions.
    seen = 0
    for b in blocks:
        for mask, pos in ((incoming[b.id], begins[b.id]), (outgoing[b.id], ends[b.id])):
            unseen = mask & ~seen
            seen |= mask
            while unseen:
                bit = unseen & -unseen
                n = bit.bit_length() - 1
                first[n] = min(first[n], pos) if first[n] != -1 else pos
                unseen ^= bit
    seen = 0
    for b in reversed(blocks):
        for mask, pos in ((outgoing[b.id], ends[b.id]), (incoming[b.id], begins[b.id])):
            unseen = mask & ~seen
            seen |= mask
            while unseen:
                bit = unseen & -unseen
                n = bit.bit_length() - 1
                last[n] = max(last[n], pos)
                unseen ^= bit

    active: list[tuple[int, int, int]] = []
    busy = 0
    size = 0
    locations: dict[int, int] = {}
    extent = (fn.slot - first_slot + 1) & -2
    even_positions = ((1 << extent) - 1) // 3  # 010101...: starts aligned for an eight-byte value
    for n in sorted((n for n in range(nslot) if first[n] != -1), key=lambda n: (first[n], n)):
        while active and active[0][0] < first[n]:
            _, pos, width = heapq.heappop(active)
            busy &= ~(((1 << width) - 1) << pos)
        width = widths[n]
        mask = (1 << width) - 1
        free = ~busy
        if width == 2:
            free &= (free >> 1) & even_positions  # both chunks free, with an aligned start
        if not free:
            return False
        pos = (free & -free).bit_length() - 1
        busy |= mask << pos
        size = max(size, pos + width)
        locations[slots[n]] = first_slot + pos
        heapq.heappush(active, (last[n], pos, width))
    # Preserve the spiller's 16-byte area alignment. ARM64 puts padding before the slots; changing the total's
    # parity relative to first_slot would misalign eight-byte spills despite their aligned relative positions.
    size = (size + 3) & -4
    if first_slot + size >= fn.slot:
        return False

    def rewrite(r: Ref) -> Ref:
        if r.type == RSLOT:
            s = rsval(r)
            if s in locations:
                return SLOT(locations[s])
        return r

    for b in blocks:
        for i in b.ins:
            i.to = rewrite(i.to)
            i.arg = [rewrite(r) for r in i.arg]
        b.jmp.arg = rewrite(b.jmp.arg)
    for t in fn.tmp:
        if t.slot >= first_slot:
            t.slot = locations.get(t.slot, -1)
    fn.slot = first_slot + size
    return True
