"""Reuse spill storage with exact interference coloring and frequency ordering, after regalloc (docs/67)."""
import array
import itertools
import typing as ta

from ..utils import dataclasses as dc
from .ops import O
from .ops import is_store
from .types import RMEM
from .types import RSLOT
from .types import SLOT
from .types import Addr
from .types import Blk
from .types import ColdSite
from .types import Fn
from .types import Ref
from .types import kwide
from .types import ref_type
from .types import ref_val
from .types import rsval


##


_WBITS = 58  # even (so 2-slot alignment never straddles a word boundary) and < HIR's 59-bit compact Rep.INT limit
_WMASK = (1 << _WBITS) - 1
_EVEN58 = _WMASK // 3  # 010101... across 58 bits: bit 0, 2, ..., 56


def _flow_step_1(
        in_w: array.array,
        use_w: array.array,
        kill_w: array.array,
        base: int,
        s1base: int,
        nw: int,
) -> bool:
    chg = False
    for k in range(nw):
        o = in_w[s1base + k]
        lv = use_w[base + k] | (o & ~kill_w[base + k])
        if lv != in_w[base + k]:
            in_w[base + k] = lv
            chg = True
    return chg


def _flow_step_2(
        in_w: array.array,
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
        lv = use_w[base + k] | (o & ~kill_w[base + k])
        if lv != in_w[base + k]:
            in_w[base + k] = lv
            chg = True
    return chg


def _flow_step_0(
        in_w: array.array,
        use_w: array.array,
        base: int,
        nw: int,
) -> bool:
    chg = False
    for k in range(nw):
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


def _or_copy_slice2(dst: array.array, src: array.array, b1: int, b2: int, nw: int) -> None:
    for k in range(nw):
        dst[k] = src[b1 + k] | src[b2 + k]


def _zero_slice(dst: array.array, nw: int) -> None:
    for k in range(nw):
        dst[k] = 0


def _check_mem_addr(mem: list[Addr], m_idx: int, first_slot: int) -> bool:
    m = mem[m_idx]
    mb = m.base
    mbt = ref_type(mb)
    if mbt == RMEM or (mbt == RSLOT and rsval(mb) >= first_slot):
        return False
    mi = m.index
    mit = ref_type(mi)
    if mit == RMEM or (mit == RSLOT and rsval(mi) >= first_slot):
        return False
    return True


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class _WideState:
    """
    Scratch state for `_reuse_slots_wide`, splitting per-block and per-slot hot loops into compact frameless methods
    so even the first large function promotes every inner loop to Tier 2 within its first ~26 blocks/slots.
    """

    first_slot: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    fn_slot: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    nw: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    ew: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    tail_mask1: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    tail_mask2: int = dc.field(default=0) | dc.field_options(unboxed='i64')
    cold_sites: list[ColdSite] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    mem: list[Addr] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    idx_arr: array.array = dc.field(default_factory=lambda: array.array('i')) | dc.field_options(repr_fn='short')
    widths_arr: array.array = dc.field(default_factory=lambda: array.array('i')) | dc.field_options(repr_fn='short')
    used_arr: bytearray = dc.field(default_factory=bytearray) | dc.field_options(repr_fn='short')
    use_w: array.array = dc.field(default_factory=lambda: array.array('q')) | dc.field_options(repr_fn='short')
    kill_w: array.array = dc.field(default_factory=lambda: array.array('q')) | dc.field_options(repr_fn='short')
    interf_w: array.array = dc.field(default_factory=lambda: array.array('q')) | dc.field_options(repr_fn='short')
    live_w: array.array = dc.field(default_factory=lambda: array.array('q')) | dc.field_options(repr_fn='short')
    slot_wi: array.array = dc.field(default_factory=lambda: array.array('i')) | dc.field_options(repr_fn='short')
    slot_bit: array.array = dc.field(default_factory=lambda: array.array('q')) | dc.field_options(repr_fn='short')
    all_ops: array.array = dc.field(default_factory=lambda: array.array('i')) | dc.field_options(repr_fn='short')
    blk_jmp: array.array = dc.field(default_factory=lambda: array.array('i')) | dc.field_options(repr_fn='short')
    colored_w: array.array = dc.field(default_factory=lambda: array.array('q')) | dc.field_options(repr_fn='short')
    placed_pos: array.array = dc.field(default_factory=lambda: array.array('i')) | dc.field_options(repr_fn='short')
    busy_w: array.array = dc.field(default_factory=lambda: array.array('q')) | dc.field_options(repr_fn='short')
    pos_wi: array.array = dc.field(default_factory=lambda: array.array('i')) | dc.field_options(repr_fn='short')
    pos_bit1: array.array = dc.field(default_factory=lambda: array.array('q')) | dc.field_options(repr_fn='short')
    pos_bit2: array.array = dc.field(default_factory=lambda: array.array('q')) | dc.field_options(repr_fn='short')
    loc_arr: array.array = dc.field(default_factory=lambda: array.array('i')) | dc.field_options(repr_fn='short')

    def scan_blk(self, b: Blk, w_arr: array.array, w_blk: int) -> bool:
        bid = b.id
        first_slot = self.first_slot
        fn_slot = self.fn_slot
        base = bid * self.nw
        mem = self.mem
        idx_arr = self.idx_arr
        widths_arr = self.widths_arr
        used_arr = self.used_arr
        use_w = self.use_w
        kill_w = self.kill_w
        slot_wi = self.slot_wi
        slot_bit = self.slot_bit
        all_ops = self.all_ops

        for i in b.ins:
            if i.op == O.coldmap:
                for vr in self.cold_sites[rsval(i.arg0)].vals:
                    if ref_type(vr) == RSLOT:
                        s = rsval(vr)
                        if s >= first_slot:
                            n = idx_arr[s - first_slot] if s < fn_slot else -1
                            if n == -1:
                                return False
                            used_arr[n] = 1
                            all_ops.append(n)
                            all_ops.append(-1)
                            all_ops.append(-1)
                            all_ops.append(-1)
                            all_ops.append(-1)
                            all_ops.append(-1)
                            w_arr[n] += w_blk
                            wi = slot_wi[n]
                            bit = slot_bit[n]
                            if not (kill_w[base + wi] & bit):
                                use_w[base + wi] |= bit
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

            op = i.op
            st = is_store(op)
            width = 2 if op in (O.storel, O.stored) else 1 if st else 1 + kwide(i.cls)
            r0 = r1 = k0 = k1 = w0 = w1 = -1

            if to_t == RMEM:
                if not _check_mem_addr(mem, ref_val(to), first_slot):
                    return False
            elif to_t == RSLOT:
                s = rsval(to)
                if s >= first_slot:
                    n = idx_arr[s - first_slot] if s < fn_slot else -1
                    if n == -1 or width > widths_arr[n]:
                        return False
                    used_arr[n] = 1
                    w0 = n
                    if width == widths_arr[n]:
                        k0 = n
                    else:
                        r0 = n

            if a0_t == RMEM:
                if not _check_mem_addr(mem, ref_val(a0), first_slot):
                    return False
            elif a0_t == RSLOT:
                s = rsval(a0)
                if s >= first_slot:
                    if op == O.addr:
                        return False
                    n = idx_arr[s - first_slot] if s < fn_slot else -1
                    if n == -1 or width > widths_arr[n]:
                        return False
                    used_arr[n] = 1
                    if op == O.swap:
                        if w0 == -1 or w0 == n:
                            w0 = n
                        else:
                            w1 = n
                        if width == widths_arr[n]:
                            if k0 == -1 or k0 == n:
                                k0 = n
                            else:
                                k1 = n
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

            if a1_t == RMEM:
                if not _check_mem_addr(mem, ref_val(a1), first_slot):
                    return False
            elif a1_t == RSLOT:
                s = rsval(a1)
                if s >= first_slot:
                    if op == O.addr:
                        return False
                    n = idx_arr[s - first_slot] if s < fn_slot else -1
                    if n == -1 or width > widths_arr[n]:
                        return False
                    used_arr[n] = 1
                    if st or op == O.swap:
                        if w0 == -1 or w0 == n:
                            w0 = n
                        else:
                            w1 = n
                        if width == widths_arr[n]:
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
                all_ops.append(r0)
                all_ops.append(r1)
                all_ops.append(k0)
                all_ops.append(k1)
                all_ops.append(w0)
                all_ops.append(w1)
                t0 = r0 if r0 != -1 else w0
                w_arr[t0] += w_blk
                t1 = -1
                if r1 != -1 and r1 != t0:
                    w_arr[r1] += w_blk
                    t1 = r1
                if w0 != -1 and w0 != t0 and w0 != t1:
                    w_arr[w0] += w_blk
                    if t1 == -1:
                        t1 = w0
                    else:
                        t0 = w0
                if w1 != -1 and w1 != t0 and w1 != t1:
                    w_arr[w1] += w_blk

                if r0 != -1:
                    wi = slot_wi[r0]
                    bit = slot_bit[r0]
                    if not (kill_w[base + wi] & bit):
                        use_w[base + wi] |= bit
                if r1 != -1:
                    wi = slot_wi[r1]
                    bit = slot_bit[r1]
                    if not (kill_w[base + wi] & bit):
                        use_w[base + wi] |= bit
                if k0 != -1:
                    kill_w[base + slot_wi[k0]] |= slot_bit[k0]
                if k1 != -1:
                    kill_w[base + slot_wi[k1]] |= slot_bit[k1]

        ja = b.jmp.arg
        if ref_type(ja) == RMEM:
            if not _check_mem_addr(mem, ref_val(ja), first_slot):
                return False
        elif ref_type(ja) == RSLOT:
            s = rsval(ja)
            if s >= first_slot:
                n = idx_arr[s - first_slot] if s < fn_slot else -1
                if n == -1 or 1 > widths_arr[n]:
                    return False
                used_arr[n] = 1
                self.blk_jmp[bid] = n
                w_arr[n] += w_blk
                wi = slot_wi[n]
                bit = slot_bit[n]
                if not (kill_w[base + wi] & bit):
                    use_w[base + wi] |= bit
        return True

    def interf_blk(self, ostart: int, oend: int) -> None:
        all_ops = self.all_ops
        live_w = self.live_w
        interf_w = self.interf_w
        slot_wi = self.slot_wi
        slot_bit = self.slot_bit
        nw = self.nw
        oi = oend
        while oi > ostart:
            oi -= 6
            r0 = all_ops[oi]
            r1 = all_ops[oi + 1]
            k0 = all_ops[oi + 2]
            k1 = all_ops[oi + 3]
            w0 = all_ops[oi + 4]
            w1 = all_ops[oi + 5]
            if w0 != -1:
                w0_wi = slot_wi[w0]
                w0_bit = slot_bit[w0]
                live_w[w0_wi] |= w0_bit
                if w1 != -1:
                    w1_wi = slot_wi[w1]
                    w1_bit = slot_bit[w1]
                    live_w[w1_wi] |= w1_bit
                if r0 != -1:
                    live_w[slot_wi[r0]] |= slot_bit[r0]
                if r1 != -1:
                    live_w[slot_wi[r1]] |= slot_bit[r1]

                wb0 = w0 * nw
                _or_interf_row(interf_w, wb0, live_w, nw)
                interf_w[wb0 + w0_wi] &= ~w0_bit
                if w1 != -1:
                    wb1 = w1 * nw
                    _or_interf_row(interf_w, wb1, live_w, nw)
                    interf_w[wb1 + w1_wi] &= ~w1_bit

            if k0 != -1:
                live_w[slot_wi[k0]] &= ~slot_bit[k0]
            if k1 != -1:
                live_w[slot_wi[k1]] &= ~slot_bit[k1]
            if r0 != -1:
                live_w[slot_wi[r0]] |= slot_bit[r0]
            if r1 != -1:
                live_w[slot_wi[r1]] |= slot_bit[r1]

    def color_slot(self, n: int) -> int:
        nw = self.nw
        ew = self.ew
        busy_w = self.busy_w
        interf_w = self.interf_w
        colored_w = self.colored_w
        placed_pos = self.placed_pos
        widths_arr = self.widths_arr
        pos_wi = self.pos_wi
        pos_bit1 = self.pos_bit1
        pos_bit2 = self.pos_bit2
        for ek in range(ew):
            busy_w[ek] = 0
        nb = n * nw
        ni = self.slot_wi[n]
        nbit = self.slot_bit[n]
        for k in range(nw):
            # Read each interference word once. Colored neighbors occupy positions. Uncolored
            # neighbors will need the reverse edge when their own positions are chosen.
            edges = interf_w[nb + k]
            if edges == 0:
                continue
            off = k * _WBITS
            colored = colored_w[k]
            m = edges & ~colored
            while m != 0:
                bit = m & -m
                other = off + bit.bit_length() - 1
                interf_w[other * nw + ni] |= nbit
                m &= m - 1

            m = edges & colored
            while m != 0:
                bit = m & -m
                other = off + bit.bit_length() - 1
                p = placed_pos[other]
                busy_w[pos_wi[p]] |= pos_bit2[p] if widths_arr[other] == 2 else pos_bit1[p]
                m &= m - 1

        width = widths_arr[n]
        pos = -1
        tail_mask1 = self.tail_mask1
        tail_mask2 = self.tail_mask2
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
            return -1
        placed_pos[n] = pos
        colored_w[ni] |= nbit
        return pos

    def rewrite_blk(self, b: Blk) -> None:
        first_slot = self.first_slot
        fn_slot = self.fn_slot
        loc_arr = self.loc_arr
        for i in b.ins:
            if i.op == O.coldmap:
                svals = self.cold_sites[rsval(i.arg0)].vals
                for vi in range(len(svals)):
                    vr = svals[vi]
                    if ref_type(vr) == RSLOT:
                        s = rsval(vr)
                        if first_slot <= s < fn_slot:
                            ns = loc_arr[s - first_slot]
                            if ns != -1:
                                svals[vi] = SLOT(ns)
                continue

            to = i.to
            if ref_type(to) == RSLOT:
                s = rsval(to)
                if first_slot <= s < fn_slot:
                    ns = loc_arr[s - first_slot]
                    if ns != -1:
                        i.to = SLOT(ns)
            a0 = i.arg0
            if ref_type(a0) == RSLOT:
                s = rsval(a0)
                if first_slot <= s < fn_slot:
                    ns = loc_arr[s - first_slot]
                    if ns != -1:
                        i.arg0 = SLOT(ns)
            a1 = i.arg1
            if ref_type(a1) == RSLOT:
                s = rsval(a1)
                if first_slot <= s < fn_slot:
                    ns = loc_arr[s - first_slot]
                    if ns != -1:
                        i.arg1 = SLOT(ns)

        ja = b.jmp.arg
        if ref_type(ja) == RSLOT:
            s = rsval(ja)
            if first_slot <= s < fn_slot:
                ns = loc_arr[s - first_slot]
                if ns != -1:
                    b.jmp.arg = SLOT(ns)


def _reuse_slots_wide(
        fn: Fn,
        first_slot: int,
        prefer_high: bool,
        slots: list[int],
        indices: dict[int, int],
        widths: list[int],
        blocks: list[Blk],
        check_abort: ta.Callable[[], None] | None = None,
) -> bool:
    """Dense 58-bit/word `array('q')` path for functions with `nslot > 58` (zero multi-digit PyLong bitwise ops)."""

    nslot = len(slots)
    nblk = fn.nblk
    fn_slot = fn.slot
    nw = (nslot + _WBITS - 1) // _WBITS
    zero_all = bytes(nblk * nw * 8)
    zero_row = bytes(nw * 8)
    use_w = array.array('q', zero_all)
    kill_w = array.array('q', zero_all)
    used_arr = bytearray(nslot)
    hot_weight = array.array('q', bytes(nslot * 8))
    cold_weight = array.array('q', bytes(nslot * 8))
    widths_arr = array.array('i', bytes(nslot * 4))
    idx_span = fn_slot - first_slot
    idx_arr = array.array('i', [-1]) * idx_span
    slot_wi = array.array('i', bytes(nslot * 4))
    slot_bit = array.array('q', bytes(nslot * 8))
    for n in range(nslot):
        widths_arr[n] = widths[n]
        idx_arr[slots[n] - first_slot] = n
        slot_wi[n] = n // _WBITS
        slot_bit[n] = 1 << (n % _WBITS)

    extent = (fn_slot - first_slot + 1) & -2
    ew = (extent + _WBITS - 1) // _WBITS
    tail_bits = extent - (ew - 1) * _WBITS
    tail_mask1 = (1 << tail_bits) - 1 if tail_bits < _WBITS else _WMASK
    tail_mask2 = tail_mask1 // 3

    all_ops = array.array('i')
    blk_ops_start = array.array('i', bytes(nblk * 4))
    blk_ops_end = array.array('i', bytes(nblk * 4))
    blk_jmp = array.array('i', [-1]) * nblk
    interf_w = array.array('q', bytes(nslot * nw * 8))
    live_w = array.array('q', zero_row)
    colored_w = array.array('q', zero_row)
    placed_pos = array.array('i', [-1]) * nslot
    busy_w = array.array('q', bytes(ew * 8))
    pos_wi = array.array('i', bytes(extent * 4))
    pos_bit1 = array.array('q', bytes(extent * 8))
    pos_bit2 = array.array('q', bytes(extent * 8))
    loc_arr = array.array('i', [-1]) * idx_span

    ws = _WideState(
        first_slot=first_slot,
        fn_slot=fn_slot,
        nw=nw,
        ew=ew,
        tail_mask1=tail_mask1,
        tail_mask2=tail_mask2,
        cold_sites=fn.cold_sites,
        mem=fn.mem,
        idx_arr=idx_arr,
        widths_arr=widths_arr,
        used_arr=used_arr,
        use_w=use_w,
        kill_w=kill_w,
        interf_w=interf_w,
        live_w=live_w,
        slot_wi=slot_wi,
        slot_bit=slot_bit,
        all_ops=all_ops,
        blk_jmp=blk_jmp,
        colored_w=colored_w,
        placed_pos=placed_pos,
        busy_w=busy_w,
        pos_wi=pos_wi,
        pos_bit1=pos_bit1,
        pos_bit2=pos_bit2,
        loc_arr=loc_arr,
    )

    for bi, b in enumerate(blocks):
        if check_abort is not None and (bi & 127) == 0:
            check_abort()
        if b.phi is not None:
            return False
        bid = b.id
        w_blk = b.loop if b.loop > 1 else 1
        w_arr = cold_weight if b.name.endswith('.cold') else hot_weight
        blk_ops_start[bid] = len(all_ops)
        if not ws.scan_blk(b, w_arr, w_blk):
            return False
        blk_ops_end[bid] = len(all_ops)

    in_w = array.array('q', zero_all)
    stamp = array.array('i', bytes(nblk * 4))
    seen1 = array.array('i', [-1]) * nblk
    seen2 = array.array('i', [-1]) * nblk
    rpo = fn.rpo
    while True:
        if check_abort is not None:
            check_abort()
        changed = False
        for ri in range(nblk - 1, -1, -1):
            if check_abort is not None and (ri & 127) == 0:
                check_abort()
            b = rpo[ri]
            bid = b.id
            targets = b.targets
            s1 = b.s1
            s2 = b.s2
            first = seen1[bid] == -1
            if (
                    targets is None and
                    not first and
                    (s1 is None or seen1[bid] == stamp[s1.id]) and
                    (s2 is None or seen2[bid] == stamp[s2.id])
            ):
                continue
            base = bid * nw
            blk_chg = False
            if targets is not None:
                seen1[bid] = 0
                for k in range(nw):
                    o = 0
                    for tb in targets:
                        o |= in_w[tb.id * nw + k]
                    lv = use_w[base + k] | (o & ~kill_w[base + k])
                    if lv != in_w[base + k]:
                        in_w[base + k] = lv
                        blk_chg = True
            elif s1 is not None:
                sid1 = s1.id
                seen1[bid] = stamp[sid1]
                if s2 is not None:
                    sid2 = s2.id
                    seen2[bid] = stamp[sid2]
                    blk_chg = _flow_step_2(in_w, use_w, kill_w, base, sid1 * nw, sid2 * nw, nw)
                else:
                    blk_chg = _flow_step_1(in_w, use_w, kill_w, base, sid1 * nw, nw)
            elif s2 is not None:
                seen1[bid] = 0
                sid2 = s2.id
                seen2[bid] = stamp[sid2]
                blk_chg = _flow_step_1(in_w, use_w, kill_w, base, sid2 * nw, nw)
            else:
                seen1[bid] = 0
                blk_chg = _flow_step_0(in_w, use_w, base, nw)
            if first or blk_chg:
                stamp[bid] += 1
                changed = True

        if not changed:
            break

    for bi, b in enumerate(blocks):
        if check_abort is not None and (bi & 127) == 0:
            check_abort()
        bid = b.id
        targets = b.targets
        s1 = b.s1
        s2 = b.s2
        if targets is not None:
            _zero_slice(live_w, nw)
            for tb in targets:
                tb_base = tb.id * nw
                for k in range(nw):
                    live_w[k] |= in_w[tb_base + k]
        elif s1 is not None:
            if s2 is not None:
                _or_copy_slice2(live_w, in_w, s1.id * nw, s2.id * nw, nw)
            else:
                _copy_slice(live_w, in_w, s1.id * nw, nw)
        elif s2 is not None:
            _copy_slice(live_w, in_w, s2.id * nw, nw)
        else:
            _zero_slice(live_w, nw)
        jn = blk_jmp[bid]
        if jn != -1:
            live_w[slot_wi[jn]] |= slot_bit[jn]
        ws.interf_blk(blk_ops_start[bid], blk_ops_end[bid])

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

    for p in range(extent):
        pos_wi[p] = p // _WBITS
        pb = p % _WBITS
        pos_bit1[p] = 1 << pb
        if pb < _WBITS - 1:
            pos_bit2[p] = 3 << pb

    active_slots = [n for n in range(nslot) if used_arr[n]]
    active_slots.sort(key=lambda n: (-hot_weight[n], -cold_weight[n], n))

    size = 0
    for idx_s, n in enumerate(active_slots):
        if check_abort is not None and (idx_s & 255) == 0:
            check_abort()
        pos = ws.color_slot(n)
        if pos < 0:
            return False
        end_pos = pos + widths_arr[n]
        if end_pos > size:
            size = end_pos

    size = (size + 3) & -4
    if first_slot + size > fn_slot:
        return False

    changed_any = first_slot + size != fn_slot
    for n in active_slots:
        pos = placed_pos[n]
        if prefer_high:
            pos = size - pos - widths_arr[n]
        new_s = first_slot + pos
        old_s = slots[n]
        loc_arr[old_s - first_slot] = new_s
        if new_s != old_s:
            changed_any = True

    if not changed_any:
        return False

    for b in blocks:
        ws.rewrite_blk(b)

    for t in fn.tmp:
        s = t.slot
        if first_slot <= s < fn_slot:
            t.slot = loc_arr[s - first_slot]

    fn.slot = first_slot + size
    return True


def reuse_slots(
        fn: Fn,
        first_slot: int,
        *,
        prefer_high: bool = False,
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

    if nslot > _WBITS or (fn.slot - first_slot + 1) > _WBITS:
        return _reuse_slots_wide(fn, first_slot, prefer_high, slots, indices, widths, blocks, check_abort)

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

            width = 2 if i.op in (O.storel, O.stored) else 1 if is_store(i.op) else 1 + kwide(i.cls)
            reads, kills, all_wr = access(to, width, True) if to_t in (RSLOT, RMEM) else (0, 0, 0)
            for aidx, r in ((0, a0), (1, a1)):
                rt = ref_type(r)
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
