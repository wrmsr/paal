"""
Spill-cost evaluation and spill-code insertion — the translation of qbe's ``spill.c``.

Walks blocks in reverse rpo keeping the set of temps that must be in registers, evicting the cheapest (loop-weighted)
ones to packed 4/8-byte stack slots when pressure exceeds the target's register counts, inserting reloads/stores.
Replaces in/out liveness with "in registers at block borders" sets.
"""
import sys

from ..utils.collections import BitIntSet
from . import dump
from .bits import MASK64
from .bits import wrap32
from .cfg import loopiter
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
from .types import Blk
from .types import BSet
from .types import Fn
from .types import Ins
from .types import R
from .types import Ref
from .types import Tmp
from .types import is_reg
from .types import kbase
from .types import kwide
from .types import req
from .types import rsval
from .types import rtype
from .util import Context
from .util import dumpts
from .util import emit
from .util import emiti
from .util import phicls


##


def _aggreg(hd: Blk, b: Blk) -> None:
    # aggregate looping information at loop headers; ignore .cold pads inside hot loops so cold helper/deopt
    # caller-save pressure does not evict hot loop-carried values
    if b.name.endswith('.cold') and not hd.name.endswith('.cold'):
        return
    hd.gen.union(b.gen)
    for k in range(2):
        if b.nlive[k] > hd.nlive[k]:
            hd.nlive[k] = b.nlive[k]


def _tmpuse(r: Ref, use: int, loop: int, fn: Fn) -> None:
    if rtype(r) == RMEM:
        m = fn.mem[r.val]
        _tmpuse(m.base, 1, loop, fn)
        _tmpuse(m.index, 1, loop, fn)

    elif rtype(r) == RTMP and r.val >= TMP0:
        t = fn.tmp[r.val]
        t.nuse += use
        t.ndef += not use
        c = t.cost + loop
        t.cost = 0x7FFFFFFF if c > 0x7FFFFFFF else c


def fill_cost(ctx: Context, fn: Fn) -> None:
    """Evaluate spill costs of temporaries; this also fills usage information. Requires rpo, preds."""

    loopiter(fn, _aggreg)
    if ctx.debug['S']:
        sys.stderr.write('\n> Loop information:\n')
        b_dbg = fn.start
        while b_dbg is not None:
            for pb in b_dbg.pred:
                if b_dbg.id <= pb.id:
                    sys.stderr.write(f'\t{b_dbg.name:<10}')
                    sys.stderr.write(f' ({b_dbg.nlive[0]: 3d} ')
                    sys.stderr.write(f'{b_dbg.nlive[1]: 3d}) ')
                    dumpts(b_dbg.gen, fn.tmp, sys.stderr)
                    break
            b_dbg = b_dbg.link

    for tn in range(fn.ntmp):
        t = fn.tmp[tn]
        t.cost = 0xFFFFFFFF if tn < TMP0 else 0
        t.nuse = 0
        t.ndef = 0

    tmp = fn.tmp
    mem = fn.mem
    b = fn.start
    while b is not None:
        p = b.phi
        while p is not None:
            t = tmp[p.to.val]
            _tmpuse(p.to, 0, 0, fn)
            for a in range(p.narg):
                pb = p.blk[a]
                n = 1 if pb.name.endswith('.cold') else min(pb.loop * 16, 0x10000000)
                c = t.cost + n
                t.cost = 0x7FFFFFFF if c > 0x7FFFFFFF else c
                pa = p.arg[a]
                if pa.type == RTMP and pa.val >= TMP0:
                    tu = tmp[pa.val]
                    tu.nuse += 1
                    tc = tu.cost + n
                    tu.cost = 0x7FFFFFFF if tc > 0x7FFFFFFF else tc

                elif pa.type == RMEM:
                    _tmpuse(pa, 1, n, fn)

            p = p.link

        n = 1 if b.name.endswith('.cold') else min(b.loop * 16, 0x10000000)
        for i in b.ins:
            to = i.to
            if to.type == RTMP and to.val >= TMP0:
                tu = tmp[to.val]
                tu.ndef += 1
                tc = tu.cost + n
                tu.cost = 0x7FFFFFFF if tc > 0x7FFFFFFF else tc

            elif to.type == RMEM:
                _tmpuse(to, 0, n, fn)

            for r in i.arg:
                rt = r.type
                if rt == RTMP:
                    if r.val >= TMP0:
                        tu = tmp[r.val]
                        tu.nuse += 1
                        tc = tu.cost + n
                        tu.cost = 0x7FFFFFFF if tc > 0x7FFFFFFF else tc

                elif rt == RMEM:
                    m = mem[r.val]
                    mb, mi = m.base, m.index
                    if mb.type == RTMP and mb.val >= TMP0:
                        tu = tmp[mb.val]
                        tu.nuse += 1
                        tc = tu.cost + n
                        tu.cost = 0x7FFFFFFF if tc > 0x7FFFFFFF else tc

                    elif mb.type == RMEM:
                        _tmpuse(mb, 1, n, fn)

                    if mi.type == RTMP and mi.val >= TMP0:
                        tu = tmp[mi.val]
                        tu.nuse += 1
                        tc = tu.cost + n
                        tu.cost = 0x7FFFFFFF if tc > 0x7FFFFFFF else tc

                    elif mi.type == RMEM:
                        _tmpuse(mi, 1, n, fn)

        ja = b.jmp.arg
        if ja.type == RTMP and ja.val >= TMP0:
            tu = tmp[ja.val]
            tu.nuse += 1
            tc = tu.cost + n
            tu.cost = 0x7FFFFFFF if tc > 0x7FFFFFFF else tc

        elif ja.type == RMEM:
            _tmpuse(ja, 1, n, fn)

        b = b.link

    if ctx.debug['S']:
        sys.stderr.write('\n> Spill costs:\n')
        for n in range(TMP0, fn.ntmp):
            # the C prints the uint cost with %d, so it shows up reinterpreted as signed
            sys.stderr.write(f'\t{fn.tmp[n].name:<10} {wrap32(fn.tmp[n].cost)}\n')

        sys.stderr.write('\n')


##


class _Spill:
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
        self._told: dict[int, BitIntSet] = {}  # _sethint: per register set, temporaries hinted with it (-TMP0)
        self._slotted: BitIntSet = BitIntSet()  # the temporaries that have a slot, shifted by -TMP0
        self._nt_virt: int = 0
        self._next_use: dict[int, int] = {}  # nearest following use in this block, by original instruction index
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

        b2 = BSet(len(self._tmp))
        b2.r = b1.r & self._freg
        if self._has_f:
            b2.s = b1.s.copy_inter_bitset(self._fset)
        b1.r &= self._gmask
        if b2.s:
            b1.s.diff_update(b2.s)
        self._limit(b1, t_.ngpr - k1, f)
        self._limit(b2, t_.nfpr - k2, f)
        b1.union(b2)

    def _sethint(self, u: BSet, r: int) -> None:
        # Every temporary in a register is told, at every instruction, which registers are taken (its phi class's
        # hint gains their bits). The registers rarely change from one instruction to the next and neither do most
        # of the temporaries, so what was told is remembered - per set of registers, the temporaries that have it -
        # and only the others are told. (In any order: a hint only gains bits. A phi class is what it was when this
        # pass began.)
        us = u.s
        if not us:
            return
        told = self._told.get(r)
        if told is None:
            if len(self._told) >= 32:
                self._told.clear()
            told = self._told[r] = BitIntSet(capacity_bits=self._nt_virt)
        elif us.issubset_bitset(told):
            return

        tmp = self._tmp
        for t in us.diff_and_add_to_bitset(told, TMP0):
            p = tmp[t].phi
            if p:
                p = phicls(t, tmp)
            else:
                p = t

            tmp[p].hint.m |= r

    def _reloads(self, u: BSet, v: BSet) -> None:
        """Reloads temporaries in u that are not in v from their slots."""

        us = u.s
        if not us:
            return
        vs = v.s
        if us.issubset(vs):
            return
        for t in us.diff_to_list(vs, TMP0):
            emit(self._ctx, O.load, self._tmp[t].cls, TMP(t), self._slot(t), R)

    def _store(self, r: Ref, s: int) -> None:
        if s != -1:
            emit(self._ctx, O.storew + self._tmp[r.val].cls, 0, R, r, SLOT(s))

    def _regcpy(self, i: Ins) -> bool:
        return i.op == O.copy and is_reg(i.arg[0])

    def _dopm(self, b: Blk, idx: int, v: BSet) -> int:
        u = BSet(len(self._tmp))

        # consecutive copies from registers need to be handled as one large instruction
        #
        # fixme: there is an assumption that calls are always followed by copy instructions here, this might not be
        # true if previous passes change
        i1 = idx + 1
        i = idx + 1
        while True:
            i -= 1
            ins = b.ins[i]
            t = ins.to.val
            if not req(ins.to, R) and v.has(t):
                v.clr(t)
                self._store(ins.to, self._tmp[t].slot)

            v.set(ins.arg[0].val)
            if not (i != 0 and self._regcpy(b.ins[i - 1])):
                break

        u.copy(v)
        t_ = self._ctx.T
        if i != 0 and b.ins[i - 1].op == O.call:
            v.r &= MASK64 ^ nn(t_.retregs)(b.ins[i - 1].arg[1], None)
            self._call_position = i - 1
            try:
                self._limit2(v, t_.nrsave[0], t_.nrsave[1], None)
            finally:
                self._call_position = -1

            r = 0
            for rs in t_.rsave:
                r |= 1 << rs
            v.r |= nn(t_.argregs)(b.ins[i - 1].arg[1], None)
        else:
            self._limit2(v, 0, 0, None)
            r = v.r

        self._sethint(v, r)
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
        self._told = {}
        nt_virt = ntmp - TMP0 if ntmp > TMP0 else 0
        self._nt_virt = nt_virt
        tmp = fn.tmp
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

        for bn in range(fn.nblk - 1, -1, -1):
            b = fn.rpo[bn]
            self._next_use = {}
            if b.jmp.arg.type == RTMP and b.jmp.arg.val >= TMP0:
                self._next_use[b.jmp.arg.val] = len(b.ins)
            # invariant: all blocks with bigger rpo got their in,out updated.

            # 1. find temporaries in registers at the end of the block (put them in v)
            s1 = b.s1
            s2 = b.s2
            hd: Blk | None = None
            if s1 is not None and s1.id <= b.id:
                hd = s1
            if s2 is not None and s2.id <= b.id and (hd is None or s2.id >= hd.id):
                hd = s2

            if hd is not None:
                # back-edge
                v.zero()
                hd.gen.r |= t_.rglob  # don't spill registers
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
                        l = hd.nlive[k]
                        self._limit(w, n - (l - j), None)
                        u.union(w)
                    else:
                        self._limit(u, n, None)

                    v.union(u)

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
                t = b.jmp.arg.val
                check(kbase(self._tmp[t].cls) == 0)
                v.set(t)
                self._limit2(v, 0, 0, None)
                if not v.has(t):
                    b.jmp.arg = self._slot(t)

            # (live out of the block and not in a register: in a slot - which most of them have by now)
            bouts = b.out.s
            if bouts:
                need = bouts.diff_bitset_to_list(v.s, self._slotted, TMP0)
                if need:
                    for t in need:
                        self._slot(t)

            b.out.copy(v)

            # 2. process the block instructions
            ctx = self._ctx
            ctx.curi = 0
            ins = b.ins
            mem = fn.mem
            memargs = nn(t_.memargs)
            copy = O.copy
            idx = len(ins)
            while idx != 0:
                idx -= 1
                i = ins[idx]
                arg = i.arg
                a0 = arg[0]
                if i.op == copy and a0.type == RTMP and 0 < a0.val < TMP0:  # _regcpy(i)
                    idx = self._dopm(b, idx, v)
                    continue

                w.zero()
                lvarg = [False, False]
                to = i.to
                tv = to.val
                if to.type != RTMP:  # check(rtype(i.to) == RTMP), of a result that is not R
                    check(False)

                keep_to = tv >= TMP0 and arg[1].type == RMEM
                if tv != 0:  # not req(i.to, R)
                    if keep_to:
                        # 2-addr ALU with RMEM in arg[1] may emit `mov arg[0], to` before reading arg[1];
                        # reserve a register for `to` alongside arg[1]'s base/index so rega keeps them disjoint.
                        v.set(tv)
                        w.set(tv)
                    elif v.has(tv):
                        v.clr(tv)
                    else:
                        # make sure we have a reg for the result
                        check(tv >= TMP0, 'dead reg')
                        v.set(tv)
                        w.set(tv)

                j = memargs(i.op)
                for n in range(2):
                    if arg[n].type == RMEM:  # (rtype differs from .type only for the null ref, an RTMP)
                        j -= 1

                for n in range(2):
                    a = arg[n]
                    rt = a.type
                    if rt == RMEM:
                        m = mem[a.val]
                        if m.base.type == RTMP and m.base.val != 0:
                            v.set(m.base.val)
                            w.set(m.base.val)
                            if m.base.val >= TMP0:
                                self._next_use[m.base.val] = idx

                        if m.index.type == RTMP and m.index.val != 0:
                            v.set(m.index.val)
                            w.set(m.index.val)
                            if m.index.val >= TMP0:
                                self._next_use[m.index.val] = idx

                    elif rt == RTMP and a.val != 0:
                        t = a.val
                        if t >= TMP0:
                            self._next_use[t] = idx
                        lvarg[n] = v.has(t)
                        v.set(t)
                        if j <= 0:
                            w.set(t)
                        j -= 1

                u.copy(v)
                self._limit2(v, 0, 0, w)
                if keep_to:
                    v.clr(tv)
                    u.clr(tv)
                for n in range(2):
                    a = arg[n]
                    if a.type == RTMP and a.val != 0:
                        t = a.val
                        if not v.has(t):
                            # do not reload if the argument is dead
                            if not lvarg[n]:
                                u.clr(t)
                            arg[n] = self._slot(t)

                self._reloads(u, v)
                if tv != 0:
                    self._store(to, self._tmp[tv].slot)
                    if tv >= TMP0:
                        # in case i.to was a dead temporary
                        v.clr(tv)

                emiti(ctx, i, copy=False)
                r = v.r  # Tmp0 is NBit
                if r:
                    self._sethint(v, r)

            if b is fn.start:
                check(v.r == (t_.rglob | fn.reg))
            else:
                check(v.r == t_.rglob)

            p = b.phi
            while p is not None:
                check(rtype(p.to) == RTMP)
                t = p.to.val
                if v.has(t):
                    v.clr(t)
                    self._store(p.to, self._tmp[t].slot)

                elif b.in_.has(t):
                    # only if the phi is live
                    p.to = self._slot(p.to.val)

                p = p.link

            b.in_.copy(v)
            b.ins = self._ctx.get_ins()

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


def sink_cold_spills(fn: Fn, first_slot: int) -> dict[tuple[int, int], list[int]]:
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
    for b in rpo:
        cold = is_cold[b.id]
        p = b.phi
        while p is not None:
            if p.to.type == RSLOT and (s := rsval(p.to)) >= first_slot:
                si = s - first_slot
                if not cold:
                    blocked.add(si)
                else:
                    nn(cold_def[b.id]).add(si)
                    blocked.add(si)

            for u in range(p.narg):
                src = p.arg[u]
                pb = p.blk[u]
                if src.type == RTMP and src.val >= TMP0:
                    s = fn.tmp[src.val].slot
                    if s >= first_slot and not pb.out.has(src.val):
                        si = s - first_slot
                        if not is_cold[pb.id] and not cold:
                            blocked.add(si)

                        elif cold:
                            nn(cold_use[b.id]).add(si)

                        else:
                            nn(cold_use[pb.id]).add(si)

            p = p.link

        for succ in (b.s1, b.s2):
            if succ is None:
                continue

            for tid in succ.in_.tmps():
                s = fn.tmp[tid].slot
                if s >= first_slot and not b.out.has(tid):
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
        for ins in b.ins:
            is_st = is_store(ins.op) or (ins.op == O.copy and ins.to.type == RSLOT)
            for idx_a, r in enumerate(ins.arg):
                if r.type == RSLOT and (s := rsval(r)) >= first_slot:
                    if is_store(ins.op) and idx_a == 1:
                        continue

                    si = s - first_slot
                    if not cold:
                        blocked.add(si)

                    elif not d_set.has(si):
                        u_set.add(si)

                elif r.type == RMEM:
                    m = fn.mem[r.val]
                    for ma in (m.base, m.index):
                        if ma.type == RSLOT and (s := rsval(ma)) >= first_slot:
                            blocked.add(s - first_slot)

            if is_st:
                sr = ins.to if ins.op == O.copy else ins.arg[1]
                if sr.type == RSLOT and (s := rsval(sr)) >= first_slot:
                    if not cold:
                        hot_store_cnt[s] = hot_store_cnt.get(s, 0) + 1
                    else:
                        si = s - first_slot
                        d_set.add(si)
                        blocked.add(si)

            if ins.op == O.addr and ins.arg[0].type == RSLOT and (s := rsval(ins.arg[0])) >= first_slot:
                blocked.add(s - first_slot)

        if b.jmp.arg.type == RSLOT and (s := rsval(b.jmp.arg)) >= first_slot:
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

    live_in: list[BitIntSet | None] = [
        nn(cold_use[i]).copy() if is_cold[i] else None
        for i in range(nblk)
    ]
    out_bs = BitIntSet(capacity_bits=cap)
    new_in = BitIntSet(capacity_bits=cap)
    changed = True
    while changed:
        changed = False
        for b in reversed(rpo):
            bid = b.id
            if not is_cold[bid]:
                continue
            out_bs.clear()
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

    hot_cold_edges: list[tuple[Blk, Blk]] = []
    for b in rpo:
        if is_cold[b.id]:
            continue

        for sc in (b.s1, b.s2):
            if sc is not None and is_cold[sc.id]:
                if sc is b.s2 and b.s1 is b.s2:
                    continue
                hot_cold_edges.append((b, sc))

    sunk_slots = BitIntSet(capacity_bits=cap)
    any_sunk = False
    edge_spills: dict[tuple[int, int], list[int]] = {}
    for s in hot_store_cnt:
        si = s - first_slot
        if blocked.has(si) or s not in slot_to_tmp:
            continue
        tid = slot_to_tmp[s]
        edges: list[tuple[int, int]] = []
        ok = True
        for b, sc in hot_cold_edges:
            if nn(live_in[sc.id]).has(si):
                if not b.out.has(tid):
                    ok = False
                    break

                edges.append((b.id, sc.id))

        if ok and edges:
            sunk_slots.add(si)
            any_sunk = True
            for e in edges:
                edge_spills.setdefault(e, []).append(tid)

    if not any_sunk:
        return {}

    for b in rpo:
        if is_cold[b.id]:
            continue
        b.ins = [
            ins for ins in b.ins
            if not (
                (is_store(ins.op) and ins.arg[1].type == RSLOT and (sv := rsval(ins.arg[1])) >= first_slot and
                 sunk_slots.has(sv - first_slot))
                or (ins.op == O.copy and ins.to.type == RSLOT and (sv2 := rsval(ins.to)) >= first_slot and
                    sunk_slots.has(sv2 - first_slot))
            )
        ]

    return edge_spills
