"""
Spill-cost evaluation and spill-code insertion - the translation of qbe's ``spill.c``.

Walks blocks in reverse rpo keeping the set of temps that must be in registers, evicting the cheapest (loop-weighted)
ones to packed 4/8-byte stack slots when pressure exceeds the target's register counts, inserting reloads/stores.
Replaces in/out liveness with "in registers at block borders" sets.
"""
import array
import sys
import typing as ta

from ..utils.collections.ints.bitset import BitIntSet
from . import dump
from .bits import MASK64
from .bits import wrap32
from .cfg import loopiter
from .cfg import uniq_blks
from .check import check
from .check import nn
from .live import liveon
from .ops import O
from .ops import is_store
from .types import RCALL
from .types import RMEM
from .types import RSLOT
from .types import RTMP
from .types import SLOT
from .types import TMP
from .types import TMP0
from .types import TMP_LIMIT
from .types import Blk
from .types import BSet
from .types import Fn
from .types import Ins
from .types import Mem
from .types import R
from .types import Ref
from .types import Tmp
from .types import is_reg
from .types import kbase
from .types import kwide
from .types import ref_type
from .types import ref_val
from .types import req
from .types import rsval
from .types import rtype
from .util import Context
from .util import dumpts
from .util import emit
from .util import emiti
from .util import phicls


##


def _merge_loop_gen(hd: Blk, blocks: list[Blk]) -> None:
    # A large loop can grow the same sorted sparse array thousands of times. Compress
    # once instead, limiting dense scratch space to 32 bytes per loop block. The first
    # TMP0 bits of a BSet live in r, and cap is rounded to whole 64-bit words.
    nw = (hd.gen.cap - TMP0) // 32
    if len(blocks) < 64 or nw > 8 * len(blocks):
        for b in blocks:
            if b is not hd:
                hd.gen.union(b.gen)
        return

    words = array.array('I', [0]) * nw
    for b in blocks:
        hd.gen.r |= b.gen.r
        for t in b.gen.s:
            words[t >> 5] |= 1 << (t & 31)
    hd.gen.s.load_u32_slice(words, 0, nw)


def _aggregate_loops(fn: Fn) -> None:
    # loopiter visits all members of one header together. Finish it before starting
    # the next header, retaining only a single loop's block references at a time.
    header: Blk | None = None
    blocks: list[Blk] = []

    def visit(hd: Blk, b: Blk) -> None:
        nonlocal header
        # A cold helper or deoptimization must not evict the hot loop's carried values.
        if b.name.endswith('.cold') and not hd.name.endswith('.cold'):
            return
        if hd is not header:
            if header is not None:
                _merge_loop_gen(header, blocks)
                blocks.clear()
            header = hd
            blocks.append(hd)
        if b is not hd:
            blocks.append(b)
        if b.nlive0 > hd.nlive0:
            hd.nlive0 = b.nlive0
        if b.nlive1 > hd.nlive1:
            hd.nlive1 = b.nlive1

    loopiter(fn, visit)
    if header is not None:
        _merge_loop_gen(header, blocks)


def _add_cost(r: Ref, weight: int, fn: Fn) -> None:
    if TMP0 <= r < TMP_LIMIT:
        t = fn.tmp[r]
        c = t.cost + weight
        t.cost = 0x7FFFFFFF if c > 0x7FFFFFFF else c
    elif ref_type(r) == RMEM:
        m = fn.mem[ref_val(r)]
        _add_cost(m.base, weight, fn)
        _add_cost(m.index, weight, fn)


def fill_cost(ctx: Context, fn: Fn) -> None:
    """Compute loop-weighted spill costs. The last consumer of use counts was instruction selection."""

    _aggregate_loops(fn)
    if ctx.debug['S']:
        sys.stderr.write('\n> Loop information:\n')
        b_dbg = fn.start
        while b_dbg is not None:
            for pb in b_dbg.pred:
                if b_dbg.id <= pb.id:
                    sys.stderr.write(f'\t{b_dbg.name:<10}')
                    sys.stderr.write(f' ({b_dbg.nlive0: 3d} ')
                    sys.stderr.write(f'{b_dbg.nlive1: 3d}) ')
                    dumpts(b_dbg.gen, fn.tmp, sys.stderr)
                    break
            b_dbg = b_dbg.link

    tmp = fn.tmp
    for tn in range(fn.ntmp):
        tmp[tn].cost = 0xFFFFFFFF if tn < TMP0 else 0

    for b in fn.rpo:
        p = b.phi
        while p is not None:
            for pb, arg in zip(p.blk, p.arg):
                weight = 1 if pb.name.endswith('.cold') else min(pb.loop * 16, 0x10000000)
                _add_cost(p.to, weight, fn)
                _add_cost(arg, weight, fn)
            p = p.link

        weight = 1 if b.name.endswith('.cold') else min(b.loop * 16, 0x10000000)
        for i in b.ins:
            # A definition and a use cost the same. Remain on the hot path for plain temporaries.
            for r in (i.to, i.arg0, i.arg1):
                if TMP0 <= r < TMP_LIMIT:
                    t = tmp[r]
                    c = t.cost + weight
                    t.cost = 0x7FFFFFFF if c > 0x7FFFFFFF else c
                elif r >= TMP_LIMIT and ref_type(r) == RMEM:
                    _add_cost(r, weight, fn)
        _add_cost(b.jmp.arg, weight, fn)

    if ctx.debug['S']:
        sys.stderr.write('\n> Spill costs:\n')
        for n in range(TMP0, fn.ntmp):
            # the C prints the uint cost with %d, so it shows up reinterpreted as signed
            sys.stderr.write(f'\t{fn.tmp[n].name:<10} {wrap32(fn.tmp[n].cost)}\n')

        sys.stderr.write('\n')


##


class _Spill:
    __slots__ = (
        '_ctx',
        '_tmp',
        '_locs',
        '_slot4',
        '_slot8',
        '_gmask',
        '_freg',
        '_fset',
        '_has_f',
        '_phi_rep',
        '_hint_lo',
        '_hint_hi',
        '_slotted',
        '_nt_virt',
        '_next_use',
        '_nu_pos',
        '_nu_stamp',
        '_nu_cur',
        '_b2',
        '_u_pm',
        '_rsave_lo',
        '_rsave_hi',
        '_mc',
        '_call_position',
    )

    def __init__(self, ctx: Context) -> None:
        super().__init__()

        self._ctx = ctx

        self._tmp: list[Tmp] = []  # current temporaries
        self._locs: int = 0  # stack size used by locals
        self._slot4: int = 0  # next slot of 4 bytes
        self._slot8: int = 0  # ditto, 8 bytes
        self._gmask: int = 0  # the registers of mask 0, as bits
        self._freg: int = 0  # the registers of mask 1, as bits
        self._fset: BitIntSet = BitIntSet()  # the temporaries of mask 1, shifted by -TMP0
        self._has_f: bool = False
        self._phi_rep: array.array = array.array('i')  # precomputed phicls(t, tmp) per temp
        self._hint_lo: array.array = array.array('I')  # accumulated hint.m bits 0..31 per phi class
        self._hint_hi: array.array = array.array('I')  # accumulated hint.m bits 32..63 per phi class
        self._slotted: BitIntSet = BitIntSet()  # the temporaries that have a slot, shifted by -TMP0
        self._nt_virt: int = 0
        self._next_use: dict[int, int] = {}  # fallback dict for unit tests invoking `_limit` directly
        self._nu_pos: array.array = array.array('i')
        self._nu_stamp: array.array = array.array('i')
        self._nu_cur: int = 0
        self._b2: BSet = BSet()
        self._u_pm: BSet = BSet()
        rsave_mask = 0
        for rs in ctx.T.rsave:
            rsave_mask |= 1 << rs
        self._rsave_lo: int = rsave_mask & 0xFFFFFFFF
        self._rsave_hi: int = rsave_mask >> 32
        self._mc: list[int] = [0, 0]
        self._call_position: int = -1  # only call-boundary limits use the local tie breaker

    def _slot(self, t: int) -> Ref:
        check(t >= TMP0, 'cannot spill register')
        s = self._tmp[t].slot
        if s == -1:
            # specific to NAlign == 3; nice logic to pack stack slots on demand, there can be only one hole and slot4
            # points to it (invariant: slot4 <= slot8)
            if kwide(self._tmp[t].cls):
                s = self._slot8
                if self._slot4 == self._slot8:
                    self._slot4 += 2
                self._slot8 += 2
            else:
                s = self._slot4
                if self._slot4 == self._slot8:
                    self._slot8 += 2
                    self._slot4 += 1
                else:
                    self._slot4 = self._slot8

            s += self._locs
            self._tmp[t].slot = s
            self._slotted.add(t - TMP0)

        return SLOT(s)

    def _limit(self, b: BSet, k: int, f: BSet | None) -> None:
        """
        Restricts b to hold at most k temporaries, preferring those present in f (if given), then those with the largest
        spill cost. At a call, nearby uses break equal-cost ties.
        """

        nt = b.count()
        if nt <= k:
            return
        tmp = self._tmp
        tarr = b.iter_from(0)  # (in increasing order: the sort below is stable, and ties keep it)
        b.zero()
        if nt > 1:
            if f is None:
                if self._call_position < 0:
                    tarr.sort(key=lambda t: -tmp[t].cost)
                else:
                    # Preserve global/loop priorities, but prefer an equally valuable value needed soon after this
                    # call. Look only within 32 instructions of this block; no graph searches or extra live ranges.
                    # Physical registers must win even if a virtual's uint cost happens to saturate at UINT_MAX.
                    end = self._call_position + 33
                    nu_cur = self._nu_cur
                    if nu_cur > 0:
                        nu_pos = self._nu_pos
                        nu_stamp = self._nu_stamp
                        if end < 1048576:
                            tarr.sort(
                                key=lambda t: (
                                    ((1 if t >= TMP0 else 0) << 52) |
                                    ((0xFFFFFFFF - tmp[t].cost) << 20) |
                                    (nu_pos[t] if nu_stamp[t] == nu_cur and nu_pos[t] < end else end)
                                ),
                            )
                        else:
                            tarr.sort(
                                key=lambda t: (
                                    t >= TMP0,
                                    -tmp[t].cost,
                                    nu_pos[t] if nu_stamp[t] == nu_cur and nu_pos[t] < end else end,
                                ),
                            )
                    else:
                        next_use = self._next_use
                        if end < 1048576:
                            tarr.sort(
                                key=lambda t: (
                                    ((1 if t >= TMP0 else 0) << 52)
                                    | ((0xFFFFFFFF - tmp[t].cost) << 20)
                                    | min(next_use.get(t, end), end)
                                ),
                            )
                        else:
                            tarr.sort(key=lambda t: (t >= TMP0, -tmp[t].cost, min(next_use.get(t, end), end)))
            else:
                fst = f
                tarr.sort(key=lambda t: ((0 if fst.has(t) else (1 << 32)) | (0xFFFFFFFF - tmp[t].cost)))

        for i in range(min(k, nt)):
            b.set(tarr[i])

        for i in range(max(min(k, nt), 0), nt):
            t = tarr[i]
            if tmp[t].slot == -1:  # (the others have theirs: most of what a block boundary evicts was evicted before)
                self._slot(t)

    def _limit2(self, b1: BSet, k1: int, k2: int, f: BSet | None) -> None:
        """
        Spills temporaries to fit the target limits using the same preferences as _limit(); assumes that k1 gprs and k2
        fprs are currently in use.
        """

        t_ = self._ctx.T
        if not (b1.r & self._freg) and (not self._has_f or b1.s.isdisjoint_bitset(self._fset)):
            # nothing of the second class in it - the usual case: the second set is empty, and limiting it does nothing
            if b1.r.bit_count() + len(b1.s) > t_.ngpr - k1:
                self._limit(b1, t_.ngpr - k1, f)
            return

        b2 = self._b2
        if b2.cap != b1.cap:
            b2.init(len(self._tmp))
        b2.r = b1.r & self._freg
        if self._has_f:
            b2.s = b1.s.copy_inter_bitset(self._fset)
        else:
            b2.s.clear()
        b1.r &= self._gmask
        if b2.s:
            b1.s.diff_update(b2.s)
        self._limit(b1, t_.ngpr - k1, f)
        self._limit(b2, t_.nfpr - k2, f)
        b1.union(b2)

    def _sethint(self, u: BSet, r_lo: int, r_hi: int) -> None:
        # Every temporary in a register is told, at every instruction, which registers are taken (its phi class's
        # hint gains their bits). `u.s` is already register-limited (`<= ngpr + nfpr`), so accumulating directly into
        # flat `array('I')` buffers via precomputed `phi_rep` avoids all dict / BitIntSet / list allocations.
        if r_lo == 0 and r_hi == 0:
            return
        us = u.s
        r0 = us._r0  # noqa: SLF001
        r1 = us._r1  # noqa: SLF001
        n = us._n  # noqa: SLF001
        if r0 == 0 and r1 == 0 and n == 0:
            return
        phi_rep = self._phi_rep
        hlo = self._hint_lo
        hhi = self._hint_hi
        if r0 != 0:
            w = r0 & 0xFFFFFFFF
            while w != 0:
                lsb = w & -w
                p = phi_rep[TMP0 + lsb.bit_length() - 1]
                hlo[p] = (hlo[p] & 0xFFFFFFFF) | r_lo
                if r_hi != 0:
                    hhi[p] = (hhi[p] & 0xFFFFFFFF) | r_hi
                w &= w - 1
        if r1 != 0:
            w = r1 & 0xFFFFFFFF
            while w != 0:
                lsb = w & -w
                p = phi_rep[TMP0 + 32 + lsb.bit_length() - 1]
                hlo[p] = (hlo[p] & 0xFFFFFFFF) | r_lo
                if r_hi != 0:
                    hhi[p] = (hhi[p] & 0xFFFFFFFF) | r_hi
                w &= w - 1
        if n != 0:
            buf = us._buf  # noqa: SLF001
            i = 0
            while i < n:
                base = TMP0 + (buf[i] << 5)
                w = buf[i + 1] & 0xFFFFFFFF
                while w != 0:
                    lsb = w & -w
                    p = phi_rep[base + lsb.bit_length() - 1]
                    hlo[p] = (hlo[p] & 0xFFFFFFFF) | r_lo
                    if r_hi != 0:
                        hhi[p] = (hhi[p] & 0xFFFFFFFF) | r_hi
                    w &= w - 1
                i += 2

    def _reloads(self, u: BSet, v: BSet) -> None:
        """Reloads temporaries in u that are not in v from their slots."""

        us = u.s
        if us.is_empty():
            return
        vs = v.s
        if us.issubset(vs):
            return
        for t in us.diff_to_list(vs, TMP0):
            emit(self._ctx, O.load, self._tmp[t].cls, TMP(t), self._slot(t), R)

    def _store(self, r: Ref, s: int) -> None:
        if s != -1:
            emit(self._ctx, O.storew + self._tmp[ref_val(r)].cls, 0, R, r, SLOT(s))

    def _regcpy(self, i: Ins) -> bool:
        return i.op == O.copy and is_reg(i.arg0)

    def _dopm(self, b: Blk, idx: int, v: BSet) -> int:
        u = self._u_pm
        if u.cap != v.cap:
            u.init(len(self._tmp))

        # consecutive copies from registers need to be handled as one large instruction
        #
        # fixme: there is an assumption that calls are always followed by copy instructions here, this might not be
        # true if previous passes change
        i1 = idx + 1
        i = idx + 1
        while True:
            i -= 1
            ins = b.ins[i]
            t = ref_val(ins.to)
            if not req(ins.to, R) and v.has(t):
                v.clr(t)
                self._store(ins.to, self._tmp[t].slot)

            v.set(ref_val(ins.arg0))
            if not (i != 0 and self._regcpy(b.ins[i - 1])):
                break

        u.copy(v)
        t_ = self._ctx.T
        if i != 0 and (
                b.ins[i - 1].op == O.call or
                (b.ins[i - 1].op == O.coldmap and ref_type(b.ins[i - 1].arg1) == RCALL)
        ):
            call_ins = b.ins[i - 1]
            v.r &= ~nn(t_.retregs)(call_ins.arg1, None)
            self._call_position = i - 1
            if call_ins.op == O.call and t_.callclobber is not None:
                mc = self._mc
                cmask = t_.callclobber(call_ins.arg1, mc)
                self._limit2(v, mc[0], mc[1], None)
                r_lo = cmask & 0xFFFFFFFF
                r_hi = cmask >> 32
            else:
                self._limit2(v, t_.nrsave[0], t_.nrsave[1], None)
                r_lo = self._rsave_lo
                r_hi = self._rsave_hi
            self._call_position = -1
            v.r |= nn(t_.argregs)(call_ins.arg1, None)
        else:
            self._limit2(v, 0, 0, None)
            r_lo = v.r & 0xFFFFFFFF
            r_hi = v.r >> 32

        self._sethint(v, r_lo, r_hi)
        self._reloads(u, v)
        for ip in range(i1 - 1, i - 1, -1):
            emiti(self._ctx, b.ins[ip])
        return i

    def _merge(self, u: BSet, bu: Blk, v: BSet, bv: Blk) -> None:
        if bu.loop <= bv.loop and not (not bu.name.endswith('.cold') and bv.name.endswith('.cold')):
            u.union(v)
        else:
            for t in v:
                if self._tmp[t].slot == -1:
                    u.set(t)

    def _spill_blk_out(self, b: Blk, u: BSet, v: BSet, w: BSet, need_buf: array.array) -> None:
        # 1. find temporaries in registers at the end of the block (put them in v)
        t_ = self._ctx.T
        targets = b.targets
        s1 = b.s1
        s2 = b.s2
        hd: Blk | None = None
        if targets is not None:
            for tb in targets:
                if tb.id <= b.id and (hd is None or tb.id >= hd.id):
                    hd = tb
        else:
            if s1 is not None and s1.id <= b.id:
                hd = s1
            if s2 is not None and s2.id <= b.id and (hd is None or s2.id >= hd.id):
                hd = s2

        if hd is not None:
            # back-edge
            v.zero()
            hd.gen.r |= t_.rglob  # don't spill registers
            gmask = self._gmask
            freg = self._freg
            fset = self._fset
            has_f = self._has_f
            for k in range(2):
                n = t_.ngpr if k == 0 else t_.nfpr
                u.copy(b.out)
                if k == 0:
                    u.r &= gmask
                    if has_f and u.s:
                        u.s.diff_update_bitset(fset)
                else:
                    u.r &= freg
                    if u.s:
                        if has_f:
                            u.s.inter_update_bitset(fset)
                        else:
                            u.s.clear()
                w.copy(u)
                u.inter(hd.gen)
                w.diff(hd.gen)
                if u.count() < n:
                    j = w.count()  # live through
                    l = hd.nlive0 if k == 0 else hd.nlive1
                    self._limit(w, n - (l - j), None)
                    u.union(w)
                else:
                    self._limit(u, n, None)

                v.union(u)

        elif targets is not None:
            v.zero()
            utgts = uniq_blks(targets)
            liveon(w, b, utgts[0])
            self._merge(v, b, w, utgts[0])
            for tb in utgts[1:]:
                liveon(u, b, tb)
                self._merge(v, b, u, tb)
                w.inter(u)
            self._limit2(v, 0, 0, w)

        elif s1 is not None:
            # avoid reloading temporaries in the middle of loops; at a hot/cold branch protect the hot
            # successor's register set rather than intersecting with the cold pad
            v.zero()
            liveon(w, b, s1)
            self._merge(v, b, w, s1)
            if s2 is not None:
                liveon(u, b, s2)
                self._merge(v, b, u, s2)
                c1 = s1.name.endswith('.cold')
                c2 = s2.name.endswith('.cold')
                if not b.name.endswith('.cold') and c1 != c2:
                    if c1:
                        w.copy(u)
                else:
                    w.inter(u)

            self._limit2(v, 0, 0, w)

        else:
            v.copy(b.out)
            if rtype(b.jmp.arg) == RCALL:
                v.r |= nn(t_.retregs)(b.jmp.arg, None)

        if rtype(b.jmp.arg) == RTMP:
            t = ref_val(b.jmp.arg)
            check(kbase(self._tmp[t].cls) == 0)
            v.set(t)
            self._limit2(v, 0, 0, None)
            if not v.has(t):
                b.jmp.arg = self._slot(t)

        # (live out of the block and not in a register: in a slot - which most of them have by now)
        bouts = b.out.s
        if bouts:
            n_need = bouts.diff_bitset_into(v.s, self._slotted, need_buf, TMP0)
            if n_need:
                for k_need in range(n_need):
                    self._slot(need_buf[k_need])

        b.out.copy(v)

    def _spill_ins_slow(
            self,
            i: Ins,
            keep_to: bool,
            dead_to: bool,
            lvarg0: bool,
            lvarg1: bool,
            u: BSet,
            v: BSet,
            w: BSet,
            mem: list[Mem],
    ) -> None:
        # Slow path: register pressure may exceed target limit (or `keep_to` reserves `tv`).
        a0 = i.arg0
        a1 = i.arg1
        rt0 = ref_type(a0)
        rt1 = ref_type(a1)
        tv = ref_val(i.to)
        w.zero()
        if keep_to or dead_to:
            w.set(tv)
        j = nn(self._ctx.T.memargs)(i.op)
        if rt0 == RMEM:
            j -= 1
        if rt1 == RMEM:
            j -= 1
        if rt0 == RMEM:
            m = mem[ref_val(a0)]
            mb = m.base
            if ref_type(mb) == RTMP and ref_val(mb) != 0:
                w.set(ref_val(mb))
            mi = m.index
            if ref_type(mi) == RTMP and ref_val(mi) != 0:
                w.set(ref_val(mi))
        elif rt0 == RTMP and ref_val(a0) != 0:
            if j <= 0:
                w.set(ref_val(a0))
            j -= 1
        if rt1 == RMEM:
            m = mem[ref_val(a1)]
            mb = m.base
            if ref_type(mb) == RTMP and ref_val(mb) != 0:
                w.set(ref_val(mb))
            mi = m.index
            if ref_type(mi) == RTMP and ref_val(mi) != 0:
                w.set(ref_val(mi))
        elif rt1 == RTMP and ref_val(a1) != 0:
            if j <= 0:
                w.set(ref_val(a1))
            j -= 1

        u.copy(v)
        self._limit2(v, 0, 0, w)
        if keep_to:
            v.clr(tv)
            u.clr(tv)
        if rt0 == RTMP and ref_val(a0) != 0:
            t = ref_val(a0)
            if not v.has(t):
                # do not reload if the argument is dead
                if not lvarg0:
                    u.clr(t)
                i.arg0 = self._slot(t)
        if rt1 == RTMP and ref_val(a1) != 0:
            t = ref_val(a1)
            if not v.has(t):
                # do not reload if the argument is dead
                if not lvarg1:
                    u.clr(t)
                i.arg1 = self._slot(t)

        self._reloads(u, v)

    def spill(self, fn: Fn) -> None:
        """
        Spill code insertion; requires spill costs, rpo, liveness.

        Note: this will replace liveness information (in, out) with temporaries that must be in registers at block
        borders.

        Be careful with: Ocopy instructions to ensure register constraints.
        """

        t_ = self._ctx.T
        self._tmp = fn.tmp
        ntmp = fn.ntmp
        u = BSet(ntmp)
        v = BSet(ntmp)
        w = BSet(ntmp)
        self._locs = fn.slot
        self._slot4 = 0
        self._slot8 = 0
        nt_virt = ntmp - TMP0 if ntmp > TMP0 else 0
        self._nt_virt = nt_virt
        tmp = fn.tmp
        phi_rep = array.array('i', bytes(ntmp * 4))
        for t in range(TMP0, ntmp):
            p = tmp[t].phi
            phi_rep[t] = phicls(t, tmp) if p else t
        hint_lo = array.array('I', bytes(ntmp * 4))
        hint_hi = array.array('I', bytes(ntmp * 4))
        self._phi_rep = phi_rep
        self._hint_lo = hint_lo
        self._hint_hi = hint_hi
        slotted = BitIntSet(capacity_bits=nt_virt)
        for t in range(TMP0, ntmp):
            if tmp[t].slot != -1:
                slotted.add(t - TMP0)
        self._slotted = slotted
        freg = 0
        for t in range(min(TMP0, ntmp)):
            if t_.fpr0 <= t < t_.fpr0 + t_.nfpr:
                freg |= 1 << t

        # (kbase is 0 or 1 - or -1, of a temporary with no class, which indexes the second mask too)
        fset = BitIntSet(capacity_bits=nt_virt)
        has_f = False
        for t in range(TMP0, ntmp):
            if kbase(tmp[t].cls) != 0:
                fset.add(t - TMP0)
                has_f = True
        gmask = (MASK64 if ntmp >= TMP0 else (1 << ntmp) - 1) & ~freg
        self._gmask = gmask
        self._freg = freg
        self._fset = fset
        self._has_f = has_f
        self._b2.init(ntmp)
        self._u_pm.init(ntmp)
        nu_pos = array.array('i', bytes(ntmp * 4))
        need_buf = array.array('i', bytes(nt_virt * 4))
        nu_stamp = array.array('i', bytes(ntmp * 4))
        self._nu_pos = nu_pos
        self._nu_stamp = nu_stamp
        nu_cur = 0
        rglob = t_.rglob
        fast_lim = t_.ngpr if t_.ngpr < t_.nfpr else t_.nfpr

        abort = self._ctx.check_abort
        for bn in range(fn.nblk - 1, -1, -1):
            if abort is not None and (bn & 127) == 0:
                abort()
            b = fn.rpo[bn]
            nu_cur += 1
            self._nu_cur = nu_cur
            if ref_type(b.jmp.arg) == RTMP and ref_val(b.jmp.arg) >= TMP0:
                jv = ref_val(b.jmp.arg)
                nu_pos[jv] = len(b.ins)
                nu_stamp[jv] = nu_cur
            # invariant: all blocks with bigger rpo got their in,out updated.
            self._spill_blk_out(b, u, v, w, need_buf)

            # 2. process the block instructions
            ctx = self._ctx
            ctx.curi = 0
            ins = b.ins
            mem = fn.mem
            copy = O.copy
            idx = len(ins)

            while idx != 0:
                idx -= 1
                i = ins[idx]
                a0 = i.arg0
                a1 = i.arg1
                if i.op == copy and 0 < a0 < TMP0:  # _regcpy(i)
                    idx = self._dopm(b, idx, v)
                    continue

                if i.op == O.coldmap:
                    # Live-in observed temps that aren't already spilled keep their hot predecessor's registers
                    # directly up to `lim_gpr`/`lim_fpr`; when earlier instructions/phis exist in `b`, add those
                    # register-kept temps to `v` so the backward pass over `0..idx-1` budgets their pressure
                    # accurately without forcing unnecessary hot-path spills.
                    site = fn.cold_sites[rsval(a0)]
                    has_earlier = idx > 0 or b.phi is not None
                    in_gpr = (v.r & self._gmask).bit_count()
                    in_fpr = (v.r & self._freg).bit_count()
                    if not site.is_ret and t_.coldcall_clobber:
                        forbid = t_.coldcall_clobber & ~v.r
                        in_gpr += (forbid & self._gmask).bit_count()
                        in_fpr += (forbid & self._freg).bit_count()
                    for t_live in v.tmps():
                        if kbase(self._tmp[t_live].cls) == 0:
                            in_gpr += 1
                        else:
                            in_fpr += 1
                    lim_gpr = t_.ngpr - in_gpr
                    lim_fpr = t_.nfpr - in_fpr
                    seen_gpr = 0
                    seen_fpr = 0
                    seen_vts: set[int] = set()
                    for vr in site.vals:
                        if (
                                ref_type(vr) == RTMP and
                                (vt := ref_val(vr)) >= TMP0 and
                                not v.has(vt) and
                                vt not in seen_vts
                        ):
                            seen_vts.add(vt)
                            if not b.in_.has(vt):
                                self._slot(vt)
                            elif self._tmp[vt].slot == -1:
                                if kbase(self._tmp[vt].cls) == 0:
                                    seen_gpr += 1
                                    if seen_gpr > lim_gpr:
                                        self._slot(vt)
                                    elif has_earlier:
                                        v.set(vt)
                                else:
                                    seen_fpr += 1
                                    if seen_fpr > lim_fpr:
                                        self._slot(vt)
                                    elif has_earlier:
                                        v.set(vt)
                    emiti(ctx, i, copy=False)
                    continue

                dead_to = False
                lvarg0 = False
                lvarg1 = False
                to = i.to
                tv = to
                if to >= TMP_LIMIT:  # check(rtype(i.to) == RTMP), of a result that is not R
                    check(False)

                rt0 = ref_type(a0)
                rt1 = ref_type(a1)
                keep_to = tv >= TMP0 and rt1 == RMEM

                if tv != 0:  # not req(i.to, R)
                    if keep_to:
                        # 2-addr ALU with RMEM in arg[1] may emit `mov arg[0], to` before reading arg[1];
                        # reserve a register for `to` alongside arg[1]'s base/index so rega keeps them disjoint.
                        v.set(tv)
                    elif v.has(tv):
                        v.clr(tv)
                    else:
                        # make sure we have a reg for the result
                        check(tv >= TMP0, 'dead reg')
                        v.set(tv)
                        dead_to = True

                if rt0 == RMEM:
                    m = mem[ref_val(a0)]
                    mb = m.base
                    if 0 < mb < TMP_LIMIT:
                        mbv = mb
                        v.set(mbv)
                        if mbv >= TMP0:
                            nu_pos[mbv] = idx
                            nu_stamp[mbv] = nu_cur

                    mi = m.index
                    if 0 < mi < TMP_LIMIT:
                        miv = mi
                        v.set(miv)
                        if miv >= TMP0:
                            nu_pos[miv] = idx
                            nu_stamp[miv] = nu_cur
                elif rt0 == RTMP and a0 != 0:
                    t = a0
                    if t >= TMP0:
                        nu_pos[t] = idx
                        nu_stamp[t] = nu_cur
                    lvarg0 = v.has(t)
                    if not lvarg0:
                        v.set(t)

                if rt1 == RMEM:
                    m = mem[ref_val(a1)]
                    mb = m.base
                    if 0 < mb < TMP_LIMIT:
                        mbv = mb
                        v.set(mbv)
                        if mbv >= TMP0:
                            nu_pos[mbv] = idx
                            nu_stamp[mbv] = nu_cur

                    mi = m.index
                    if 0 < mi < TMP_LIMIT:
                        miv = mi
                        v.set(miv)
                        if miv >= TMP0:
                            nu_pos[miv] = idx
                            nu_stamp[miv] = nu_cur

                elif rt1 == RTMP and a1 != 0:
                    t = a1
                    if t >= TMP0:
                        nu_pos[t] = idx
                        nu_stamp[t] = nu_cur
                    lvarg1 = v.has(t)
                    if not lvarg1:
                        v.set(t)

                if keep_to or v.r.bit_count() + len(v.s) > fast_lim:
                    self._spill_ins_slow(i, keep_to, dead_to, lvarg0, lvarg1, u, v, w, mem)

                if tv != 0:
                    self._store(to, self._tmp[tv].slot)
                    if tv >= TMP0:
                        # in case i.to was a dead temporary
                        v.clr(tv)

                emiti(ctx, i, copy=False)
                r = v.r  # Tmp0 is NBit
                # Global registers are permanently reserved in rega. When no other physical register
                # is live, visiting every live temporary would only tell it about those same registers.
                if r != rglob:
                    self._sethint(v, r & 0xFFFFFFFF, r >> 32)

            if b is fn.start:
                check(v.r == (t_.rglob | fn.reg))
            else:
                check(v.r == t_.rglob)

            ph = b.phi
            while ph is not None:
                check(rtype(ph.to) == RTMP)
                t = ref_val(ph.to)
                if v.has(t):
                    v.clr(t)
                    self._store(ph.to, self._tmp[t].slot)

                elif b.in_.has(t):
                    # only if the phi is live
                    ph.to = self._slot(ref_val(ph.to))

                ph = ph.link

            b.in_.copy(v)
            b.ins = self._ctx.get_ins()

        for t in range(TMP0, ntmp):
            lo = hint_lo[t]
            hi = hint_hi[t]
            if lo != 0 or hi != 0:
                tm = tmp[t]
                tm.hint_m_lo = (tm.hint_m_lo & 0xFFFFFFFF) | lo
                if hi != 0:
                    tm.hint_m_hi = (tm.hint_m_hi & 0xFFFFFFFF) | hi

        # align the locals to a 16 byte boundary; specific to NAlign == 3
        self._slot8 += self._slot8 & 3
        fn.slot += self._slot8

        if self._ctx.debug['S']:
            sys.stderr.write('\n> Block information:\n')
            b_dbg2 = fn.start
            while b_dbg2 is not None:
                sys.stderr.write(f'\t{b_dbg2.name:<10} ({b_dbg2.loop: 5d}) ')
                dumpts(b_dbg2.out, fn.tmp, sys.stderr)
                b_dbg2 = b_dbg2.link

            sys.stderr.write('\n> After spilling:\n')
            dump.print_fn(self._ctx, fn, sys.stderr)


def spill(ctx: Context, fn: Fn) -> None:
    _Spill(ctx).spill(fn)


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

            is_st_op = is_store(op)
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
                    is_store(ins.op) and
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
