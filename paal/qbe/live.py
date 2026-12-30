"""
Liveness analysis - the translation of qbe's ``live.c``.

Backward dataflow to a fixpoint over rpo, filling Blk.in_/out/gen and the per-class max-live counts nlive[2]. The low
bitset word t[0] carries the machine-register liveness (registers are bit indices 0..63), which is where the target's
rglob/retregs/argregs sets are folded in.
"""
import array
import sys
import typing as ta

from ..utils import dataclasses as dc
from ..utils.collections.ints.bitset import BitIntSet
from ..utils.collections.ints.bitset import SparseBitIntSet
from .check import check
from .check import nn
from .ops import O
from .types import RCALL
from .types import RMEM
from .types import RTMP
from .types import TMP0
from .types import TMP_LIMIT
from .types import Addr
from .types import Blk
from .types import BSet
from .types import ColdSite
from .types import Fn
from .types import Phi
from .types import Ref
from .types import Tmp
from .types import kbase
from .types import ref_type
from .types import ref_val
from .types import rsval
from .types import rtype
from .util import Context
from .util import dumpts


##


# 32-bit unsigned words (`array('I')`) in the dense flat bitset: aligns 1:1 with `SparseBitIntSet`'s 32-bit chunks
# so finalization is a direct `load_u32_slice` copy with zero bit-unpacking, and keeps every word in `[0, 0xFFFFFFFF]`
# well inside HIR's unboxed compact `Rep.INT` range.
_WBITS = 32
_U32_MASK = 0xFFFFFFFF
_U32_ITEMSIZE = array.array('I').itemsize
# Dense flat bitsets win whenever a function's flat u32 table fits comfortably in L2 cache (`nw <= 96` ->
# `ntmp <= 3136` and `nblk * nw <= 65536` -> `<= 256 KB` per flat array: zero per-block allocations, zero binary
# search, zero merge). Above that (multi-thousand-block functions with 6k-43k temps where only ~15-50 temps are live
# per block), `SparseBitIntSet` stays O(live) instead of O(nblk * ntmp).
_DENSE_MAX_NW = 96
_DENSE_MAX_WORDS = 65536


def liveon(v: BSet, b: Blk, s: Blk) -> None:
    v.copy(s.in_)
    p = s.phi
    while p is not None:
        if rtype(p.to) == RTMP:
            v.clr(ref_val(p.to))
        p = p.link

    p = s.phi
    while p is not None:
        for a in range(p.narg):
            if p.blk[a] is b and rtype(p.arg[a]) == RTMP:
                v.set(ref_val(p.arg[a]))
                b.gen.set(ref_val(p.arg[a]))

        p = p.link


def _or_words(out_w: array.array, base: int, in_w: array.array, sbase: int, nw: int) -> bool:
    chg = False
    for k in range(nw):
        old = out_w[base + k]
        nv = old | in_w[sbase + k]
        if nv != old:
            out_w[base + k] = nv
            chg = True
    return chg


def _or_phi_words(
        out_w: array.array,
        base: int,
        in_w: array.array,
        sbase: int,
        pd: array.array,
        nw: int,
) -> bool:
    chg = False
    for k in range(nw):
        old = out_w[base + k]
        nv = old | (in_w[sbase + k] & (_U32_MASK ^ pd[k]))
        if nv != old:
            out_w[base + k] = nv
            chg = True
    return chg


def _or_phi_arg_words(
        out_w: array.array,
        base: int,
        in_w: array.array,
        sbase: int,
        pd: array.array,
        pa: array.array,
        nw: int,
) -> bool:
    chg = False
    for k in range(nw):
        old = out_w[base + k]
        nv = old | (in_w[sbase + k] & (_U32_MASK ^ pd[k])) | pa[k]
        if nv != old:
            out_w[base + k] = nv
            chg = True
    return chg


def _update_in_words(
        in_w: array.array,
        out_w: array.array,
        use_w: array.array,
        kill_w: array.array,
        base: int,
        nw: int,
) -> bool:
    chg = False
    for k in range(nw):
        nv = use_w[base + k] | (out_w[base + k] & (_U32_MASK ^ kill_w[base + k]))
        if nv != in_w[base + k]:
            in_w[base + k] = nv
            chg = True
    return chg


def _count_words(out_w: array.array, base: int, nw: int) -> int:
    tot = 0
    for k in range(nw):
        w = out_w[base + k]
        if w != 0:
            tot += w.bit_count()
    return tot


def _count_words_f(out_w: array.array, f_w: array.array, base: int, nw: int) -> tuple[int, int]:
    tot = 0
    nf = 0
    for k in range(nw):
        w = out_w[base + k]
        if w != 0:
            tot += w.bit_count()
            fw = w & f_w[k]
            if fw != 0:
                nf += fw.bit_count()
    return tot, nf


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class _SparseLive:
    tmp: list[Tmp] = dc.field() | dc.field_options(repr_fn='short')
    mem: list[Addr] = dc.field() | dc.field_options(repr_fn='short')
    cold_sites: list[ColdSite] = dc.field() | dc.field_options(repr_fn='short')
    retregs: ta.Callable[[Ref, list[int] | None], int]
    argregs: ta.Callable[[Ref, list[int] | None], int]
    callclobber: ta.Callable[[Ref, list[int] | None], int] | None
    use_r: list[int] = dc.field() | dc.field_options(repr_fn='short')
    kill_r: list[int] = dc.field() | dc.field_options(repr_fn='short')
    gen_r: list[int] = dc.field() | dc.field_options(repr_fn='short')
    in_r: list[int] = dc.field() | dc.field_options(repr_fn='short')
    out_r: list[int] = dc.field() | dc.field_options(repr_fn='short')
    use_s: list[SparseBitIntSet] = dc.field() | dc.field_options(repr_fn='short')
    kill_s: list[SparseBitIntSet | None] = dc.field() | dc.field_options(repr_fn='short')
    gen_s: list[SparseBitIntSet] = dc.field() | dc.field_options(repr_fn='short')
    out_s: list[SparseBitIntSet] = dc.field() | dc.field_options(repr_fn='short')
    has_phi: bytearray = dc.field() | dc.field_options(repr_fn='short')
    phidef_r: list[int] = dc.field() | dc.field_options(repr_fn='short')
    phidef_s: list[SparseBitIntSet | None] = dc.field() | dc.field_options(repr_fn='short')
    phiarg_r: dict[int, int] = dc.field() | dc.field_options(repr_fn='short')
    phiarg_s: dict[int, SparseBitIntSet] = dc.field() | dc.field_options(repr_fn='short')
    stamp: array.array = dc.field() | dc.field_options(repr_fn='short')
    seen1: array.array = dc.field() | dc.field_options(repr_fn='short')
    seen2: array.array = dc.field() | dc.field_options(repr_fn='short')
    f_set: BitIntSet = dc.field() | dc.field_options(repr_fn='short')
    over_state: bytearray = dc.field() | dc.field_options(repr_fn='short')
    over_stamp: array.array = dc.field() | dc.field_options(repr_fn='short')
    m2: list[int] = dc.field() | dc.field_options(repr_fn='short')
    nlv: list[int] = dc.field() | dc.field_options(repr_fn='short')
    rglob: int = dc.field() | dc.field_options(unboxed=False)
    freg: int = dc.field() | dc.field_options(unboxed=False)
    nblk: int = dc.field() | dc.field_options(unboxed='i32')
    nrglob: int = dc.field() | dc.field_options(unboxed='i32')
    nrsave0: int = dc.field() | dc.field_options(unboxed='i32')
    nrsave1: int = dc.field() | dc.field_options(unboxed='i32')
    has_f: bool = False

    def scan_blk(self, b: Blk) -> None:
        bid = b.id
        mem = self.mem
        nblk = self.nblk
        gen_s = self.gen_s
        gen_r = self.gen_r
        if b.phi is not None:
            self.has_phi[bid] = 1
            pdr = 0
            pds = SparseBitIntSet()
            phiarg_r = self.phiarg_r
            phiarg_s = self.phiarg_s
            ph: Phi | None = b.phi
            while ph is not None:
                if ref_type(ph.to) == RTMP:
                    tv = ref_val(ph.to)
                    if tv != 0:
                        if tv >= TMP0:
                            pds.add(tv - TMP0)
                        else:
                            pdr |= 1 << tv

                for a in range(ph.narg):
                    pa = ph.arg[a]
                    if ref_type(pa) == RTMP:
                        pv = ref_val(pa)
                        if pv != 0:
                            pbid = ph.blk[a].id
                            ekey = pbid * nblk + bid
                            if pv >= TMP0:
                                iv = pv - TMP0
                                es = phiarg_s.get(ekey)
                                if es is None:
                                    es = phiarg_s[ekey] = SparseBitIntSet()
                                es.add(iv)
                                gen_s[pbid].add(iv)
                            else:
                                phiarg_r[ekey] = phiarg_r.get(ekey, 0) | (1 << pv)
                                gen_r[pbid] |= 1 << pv

                ph = ph.link

            self.phidef_r[bid] = pdr
            self.phidef_s[bid] = None if pds.is_empty() else pds

        ur = 0
        kr = 0
        gr = 0
        us = self.use_s[bid]
        ks: SparseBitIntSet | None = None
        gs = gen_s[bid]
        ja = b.jmp.arg
        jty = ref_type(ja)
        if jty == RCALL:
            ur |= self.retregs(ja, None)
        elif jty == RTMP and ref_val(ja) != 0:
            v = ref_val(ja)
            if v >= TMP0:
                us.add(v - TMP0)
            else:
                ur |= 1 << v
                gr |= 1 << v

        call = O.call
        coldmap = O.coldmap
        cold_sites = self.cold_sites
        retregs = self.retregs
        argregs = self.argregs
        kill_s = self.kill_s
        ins = b.ins
        a0 = 0
        a1 = 0
        to = 0
        v = 0
        iv = 0
        r2 = 0
        for idx in range(len(ins) - 1, -1, -1):
            i = ins[idx]
            a0 = i.arg0
            a1 = i.arg1
            if i.op == coldmap:
                if ref_type(a1) == RCALL:
                    m = retregs(a1, None)
                    ur &= ~m
                    kr |= m
                    ur |= argregs(a1, None)
                for vr in cold_sites[rsval(a0)].vals:
                    if vr < TMP_LIMIT:
                        v = vr
                        if v >= TMP0:
                            us.add(v - TMP0)
                        elif v != 0:
                            ur |= 1 << v
                            gr |= 1 << v
                continue

            if i.op == call and ref_type(a1) == RCALL:
                m = retregs(a1, None)
                ur &= ~m
                kr |= m
                ur |= argregs(a1, None)

            to = i.to
            if to >= TMP_LIMIT:
                check(False)
                return
            v = to
            if v != 0:
                if v >= TMP0:
                    iv = v - TMP0
                    us.discard(iv)
                    if ks is None:
                        ks = kill_s[bid] = SparseBitIntSet()
                    ks.add(iv)
                else:
                    ur &= ~(1 << v)
                    kr |= 1 << v
                    gr |= 1 << v

            if a0 < TMP_LIMIT:
                v = a0
                if v >= TMP0:
                    us.add(v - TMP0)
                elif v != 0:
                    ur |= 1 << v
                    gr |= 1 << v
            elif ref_type(a0) == RMEM:
                ma = mem[ref_val(a0)]
                r2 = ma.base
                if r2 < TMP_LIMIT:
                    v = r2
                    if v >= TMP0:
                        us.add(v - TMP0)
                    elif v != 0:
                        ur |= 1 << v
                        gr |= 1 << v
                r2 = ma.index
                if r2 < TMP_LIMIT:
                    v = r2
                    if v >= TMP0:
                        us.add(v - TMP0)
                    elif v != 0:
                        ur |= 1 << v
                        gr |= 1 << v

            if a1 < TMP_LIMIT:
                v = a1
                if v >= TMP0:
                    us.add(v - TMP0)
                elif v != 0:
                    ur |= 1 << v
                    gr |= 1 << v
            elif ref_type(a1) == RMEM:
                ma = mem[ref_val(a1)]
                r2 = ma.base
                if r2 < TMP_LIMIT:
                    v = r2
                    if v >= TMP0:
                        us.add(v - TMP0)
                    elif v != 0:
                        ur |= 1 << v
                        gr |= 1 << v
                r2 = ma.index
                if r2 < TMP_LIMIT:
                    v = r2
                    if v >= TMP0:
                        us.add(v - TMP0)
                    elif v != 0:
                        ur |= 1 << v
                        gr |= 1 << v

        if not us.is_empty():
            gs.union_update(us)
        if ks is not None:
            gs.union_update(ks)
        self.use_r[bid] = ur
        self.kill_r[bid] = kr
        gen_r[bid] |= gr

    def fixpoint_blk(self, b: Blk) -> bool:
        bid = b.id
        targets = b.targets
        s1 = b.s1
        s2 = b.s2
        seen1 = self.seen1
        seen2 = self.seen2
        stamp = self.stamp
        first = seen1[bid] == -1
        if targets is None and not first and (s1 is None or seen1[bid] == stamp[s1.id]) and \
                (s2 is None or seen2[bid] == stamp[s2.id]):
            return False

        in_r = self.in_r
        in_s = self.use_s
        out_r = self.out_r
        outr = out_r[bid]
        outs = self.out_s[bid]
        has_phi = self.has_phi
        phidef_r = self.phidef_r
        phidef_s = self.phidef_s
        phiarg_r = self.phiarg_r
        phiarg_s = self.phiarg_s
        nblk = self.nblk
        out_chg = False

        if targets is not None:
            seen1[bid] = 0
            seen_t: set[int] = set()
            for tsucc in targets:
                sid = tsucc.id
                if sid in seen_t:
                    continue
                seen_t.add(sid)
                s_in = in_s[sid]
                if not has_phi[sid]:
                    outr |= in_r[sid]
                    if not s_in.is_empty() and outs.union_update_changed(s_in):
                        out_chg = True
                else:
                    outr |= in_r[sid] & ~phidef_r[sid]
                    ekey = bid * nblk + sid
                    par = phiarg_r.get(ekey)
                    if par is not None:
                        outr |= par
                    if not s_in.is_empty():
                        pd = phidef_s[sid]
                        if pd is None:
                            if outs.union_update_changed(s_in):
                                out_chg = True
                        elif outs.ior_sub_changed(s_in, pd):
                            out_chg = True
                    pa_s = phiarg_s.get(ekey)
                    if pa_s is not None and outs.union_update_changed(pa_s):
                        out_chg = True
        else:
            s_idx = 0
            while s_idx < 2:
                succ = s1 if s_idx == 0 else s2
                if succ is not None:
                    sid = succ.id
                    if s_idx == 0:
                        seen1[bid] = stamp[sid]
                    else:
                        seen2[bid] = stamp[sid]
                    s_in = in_s[sid]
                    if not has_phi[sid]:
                        outr |= in_r[sid]
                        if not s_in.is_empty() and outs.union_update_changed(s_in):
                            out_chg = True
                    else:
                        outr |= in_r[sid] & ~phidef_r[sid]
                        ekey = bid * nblk + sid
                        par = phiarg_r.get(ekey)
                        if par is not None:
                            outr |= par
                        if not s_in.is_empty():
                            pd = phidef_s[sid]
                            if pd is None:
                                if outs.union_update_changed(s_in):
                                    out_chg = True
                            elif outs.ior_sub_changed(s_in, pd):
                                out_chg = True
                        pa_s = phiarg_s.get(ekey)
                        if pa_s is not None and outs.union_update_changed(pa_s):
                            out_chg = True
                elif s_idx == 0:
                    seen1[bid] = 0
                s_idx += 1

        if first or outr != out_r[bid] or out_chg:
            out_r[bid] = outr
            nr = self.use_r[bid] | (outr & ~self.kill_r[bid])
            in_chg = first or nr != in_r[bid]
            if not outs.is_empty():
                ins_b = in_s[bid]
                ks = self.kill_s[bid]
                if ks is None:
                    if ins_b.union_update_changed(outs):
                        in_chg = True
                elif ins_b.ior_sub_changed(outs, ks):
                    in_chg = True
            if in_chg:
                in_r[bid] = nr
                stamp[bid] += 1
                return True
        return False

    def nlive_blk(self, b: Blk, cur_st: int) -> None:
        bid = b.id
        tmp = self.tmp
        mem = self.mem
        over_state = self.over_state
        over_stamp = self.over_stamp
        lr = self.out_r[bid]
        outs = self.out_s[bid]
        outs_empty = outs.is_empty()
        tot_s = 0 if outs_empty else len(outs)
        n1 = (lr & self.freg).bit_count()
        if self.has_f and not outs_empty:
            n1 += outs.inter_count_bitset(self.f_set)

        c0 = lr.bit_count() + tot_s - n1
        c1 = n1
        ja = b.jmp.arg
        jty = ref_type(ja)
        if jty == RCALL:
            check(lr.bit_count() + tot_s == self.nrglob and lr == self.rglob)
            nlv = self.nlv
            nlv[0] = c0
            nlv[1] = c1
            lr |= self.retregs(ja, nlv)
            c0 = nlv[0]
            c1 = nlv[1]
        elif jty == RTMP and ref_val(ja) != 0:
            v = ref_val(ja)
            if v >= TMP0:
                if not outs.has(v - TMP0):
                    if kbase(tmp[v].cls):
                        c1 += 1
                    else:
                        c0 += 1
                    over_stamp[v] = cur_st
                    over_state[v] = 1
            elif not (lr >> v) & 1:
                if kbase(tmp[v].cls):
                    c1 += 1
                else:
                    c0 += 1
                lr |= 1 << v

        nl0 = c0
        nl1 = c1
        call = O.call
        coldmap = O.coldmap
        cold_sites = self.cold_sites
        retregs = self.retregs
        argregs = self.argregs
        callclobber = self.callclobber
        m2 = self.m2
        nrsave0 = self.nrsave0
        nrsave1 = self.nrsave1
        ins = b.ins
        a0 = 0
        a1 = 0
        v = 0
        r2 = 0
        live = False
        for idx in range(len(ins) - 1, -1, -1):
            i = ins[idx]
            a0 = i.arg0
            a1 = i.arg1
            if i.op == coldmap:
                if ref_type(a1) == RCALL:
                    lr &= ~retregs(a1, m2)
                    c0 += nrsave0 - m2[0]
                    c1 += nrsave1 - m2[1]
                    if c0 > nl0:
                        nl0 = c0
                    if c1 > nl1:
                        nl1 = c1
                    lr |= argregs(a1, m2)
                    c0 += m2[0] - nrsave0
                    c1 += m2[1] - nrsave1
                for vr in cold_sites[rsval(a0)].vals:
                    if vr < TMP_LIMIT:
                        v = vr
                        if v >= TMP0:
                            live = (over_state[v] != 0) if over_stamp[v] == cur_st else outs.has(v - TMP0)
                            if not live:
                                if kbase(tmp[v].cls):
                                    c1 += 1
                                else:
                                    c0 += 1
                                over_stamp[v] = cur_st
                                over_state[v] = 1
                        elif v != 0 and not ((lr >> v) & 1):
                            if kbase(tmp[v].cls):
                                c1 += 1
                            else:
                                c0 += 1
                            lr |= 1 << v
                if c0 > nl0:
                    nl0 = c0
                if c1 > nl1:
                    nl1 = c1
                continue

            if i.op == call and ref_type(a1) == RCALL:
                if callclobber is not None:
                    callclobber(a1, m2)
                    nc0 = m2[0]
                    nc1 = m2[1]
                else:
                    nc0 = nrsave0
                    nc1 = nrsave1
                lr &= ~retregs(a1, m2)
                c0 += nc0 - m2[0]
                c1 += nc1 - m2[1]
                if c0 > nl0:
                    nl0 = c0
                if c1 > nl1:
                    nl1 = c1
                lr |= argregs(a1, m2)
                c0 += m2[0] - nc0
                c1 += m2[1] - nc1

            v = i.to
            if v != 0:
                if v >= TMP0:
                    live = (over_state[v] != 0) if over_stamp[v] == cur_st else outs.has(v - TMP0)
                    if live:
                        if kbase(tmp[v].cls):
                            c1 -= 1
                        else:
                            c0 -= 1
                    over_stamp[v] = cur_st
                    over_state[v] = 0
                else:
                    if (lr >> v) & 1:
                        if kbase(tmp[v].cls):
                            c1 -= 1
                        else:
                            c0 -= 1
                    lr &= ~(1 << v)

            if a0 < TMP_LIMIT:
                v = a0
                if v >= TMP0:
                    live = (over_state[v] != 0) if over_stamp[v] == cur_st else outs.has(v - TMP0)
                    if not live:
                        if kbase(tmp[v].cls):
                            c1 += 1
                        else:
                            c0 += 1
                        over_stamp[v] = cur_st
                        over_state[v] = 1
                elif v != 0 and not (lr >> v) & 1:
                    if kbase(tmp[v].cls):
                        c1 += 1
                    else:
                        c0 += 1
                    lr |= 1 << v
            elif ref_type(a0) == RMEM:
                ma = mem[ref_val(a0)]
                r2 = ma.base
                if r2 < TMP_LIMIT:
                    v = r2
                    if v >= TMP0:
                        live = (over_state[v] != 0) if over_stamp[v] == cur_st else outs.has(v - TMP0)
                        if not live:
                            if kbase(tmp[v].cls):
                                c1 += 1
                            else:
                                c0 += 1
                            over_stamp[v] = cur_st
                            over_state[v] = 1
                    elif v != 0 and not (lr >> v) & 1:
                        if kbase(tmp[v].cls):
                            c1 += 1
                        else:
                            c0 += 1
                        lr |= 1 << v
                r2 = ma.index
                if r2 < TMP_LIMIT:
                    v = r2
                    if v >= TMP0:
                        live = (over_state[v] != 0) if over_stamp[v] == cur_st else outs.has(v - TMP0)
                        if not live:
                            if kbase(tmp[v].cls):
                                c1 += 1
                            else:
                                c0 += 1
                            over_stamp[v] = cur_st
                            over_state[v] = 1
                    elif v != 0 and not (lr >> v) & 1:
                        if kbase(tmp[v].cls):
                            c1 += 1
                        else:
                            c0 += 1
                        lr |= 1 << v

            if a1 < TMP_LIMIT:
                v = a1
                if v >= TMP0:
                    live = (over_state[v] != 0) if over_stamp[v] == cur_st else outs.has(v - TMP0)
                    if not live:
                        if kbase(tmp[v].cls):
                            c1 += 1
                        else:
                            c0 += 1
                        over_stamp[v] = cur_st
                        over_state[v] = 1
                elif v != 0 and not (lr >> v) & 1:
                    if kbase(tmp[v].cls):
                        c1 += 1
                    else:
                        c0 += 1
                    lr |= 1 << v
            elif ref_type(a1) == RMEM:
                ma = mem[ref_val(a1)]
                r2 = ma.base
                if r2 < TMP_LIMIT:
                    v = r2
                    if v >= TMP0:
                        live = (over_state[v] != 0) if over_stamp[v] == cur_st else outs.has(v - TMP0)
                        if not live:
                            if kbase(tmp[v].cls):
                                c1 += 1
                            else:
                                c0 += 1
                            over_stamp[v] = cur_st
                            over_state[v] = 1
                    elif v != 0 and not (lr >> v) & 1:
                        if kbase(tmp[v].cls):
                            c1 += 1
                        else:
                            c0 += 1
                        lr |= 1 << v
                r2 = ma.index
                if r2 < TMP_LIMIT:
                    v = r2
                    if v >= TMP0:
                        live = (over_state[v] != 0) if over_stamp[v] == cur_st else outs.has(v - TMP0)
                        if not live:
                            if kbase(tmp[v].cls):
                                c1 += 1
                            else:
                                c0 += 1
                            over_stamp[v] = cur_st
                            over_state[v] = 1
                    elif v != 0 and not (lr >> v) & 1:
                        if kbase(tmp[v].cls):
                            c1 += 1
                        else:
                            c0 += 1
                        lr |= 1 << v

            if c0 > nl0:
                nl0 = c0
            if c1 > nl1:
                nl1 = c1

        b.nlive0 = nl0
        b.nlive1 = nl1


def _fill_live_sparse(ctx: Context, f: Fn, *, loops_only: bool) -> None:
    """Sparse `SparseBitIntSet` liveness solver for large functions (`nw > _DENSE_MAX_NW`): O(live), zero-copy."""

    t_ = ctx.T
    tmp = f.tmp
    ntmp = f.ntmp
    rglob = t_.rglob
    nblk = f.nblk
    rpo = f.rpo

    freg = 0
    for t in range(TMP0):
        if kbase(tmp[t].cls) != 0:
            freg |= 1 << t

    nt_virt = ntmp - TMP0 if ntmp > TMP0 else 0
    f_set = BitIntSet(capacity_bits=nt_virt)
    has_f = False
    for t in range(TMP0, ntmp):
        if kbase(tmp[t].cls) != 0:
            f_set.add(t - TMP0)
            has_f = True

    in_r = [0] * nblk
    out_r = [rglob] * nblk
    gen_r = [0] * nblk
    st = _SparseLive(
        tmp=tmp,
        mem=f.mem,
        cold_sites=f.cold_sites,
        retregs=nn(t_.retregs),
        argregs=nn(t_.argregs),
        callclobber=t_.callclobber,
        use_r=[0] * nblk,
        kill_r=[0] * nblk,
        gen_r=gen_r,
        in_r=in_r,
        out_r=out_r,
        # Reuse the already-initialized `Blk.{in_,out,gen}.s` sets directly (zero extra `SparseBitIntSet` allocs for
        # in/out/gen), and allocate `kill_s[bid]` lazily only for blocks that define at least one virtual temporary.
        use_s=[rpo[n].in_.s for n in range(nblk)],
        kill_s=[None] * nblk,
        gen_s=[rpo[n].gen.s for n in range(nblk)],
        out_s=[rpo[n].out.s for n in range(nblk)],
        has_phi=bytearray(nblk),
        phidef_r=[0] * nblk,
        phidef_s=[None] * nblk,
        phiarg_r={},
        phiarg_s={},
        stamp=array.array('i', bytes(nblk * 4)),
        seen1=array.array('i', [-1]) * nblk,
        seen2=array.array('i', [-1]) * nblk,
        f_set=f_set,
        over_state=bytearray(ntmp),
        over_stamp=array.array('i', bytes(ntmp * 4)),
        m2=[0, 0],
        nlv=[0, 0],
        rglob=rglob,
        freg=freg,
        nblk=nblk,
        nrglob=t_.nrglob,
        nrsave0=t_.nrsave[0],
        nrsave1=t_.nrsave[1],
        has_f=has_f,
    )

    abort = ctx.check_abort
    for n in range(nblk):
        if abort is not None and (n & 127) == 0:
            abort()
        st.scan_blk(rpo[n])

    # Monotonic fixpoint: `in_s` starts at `use_s` and grows only by `out_s - kill_s`; `out_s` grows only by union.
    chg = True
    while chg:
        if abort is not None:
            abort()
        chg = False
        for n in range(nblk - 1, -1, -1):
            if abort is not None and (n & 127) == 0:
                abort()
            if st.fixpoint_blk(rpo[n]):
                chg = True

    for n in range(nblk):
        if abort is not None and (n & 127) == 0:
            abort()
        b = rpo[n]
        if not loops_only or b.loop > 1:
            st.nlive_blk(b, n + 1)

    for n in range(nblk):
        b = rpo[n]
        bid = b.id
        b.in_.r = in_r[bid]
        b.out.r = out_r[bid]
        b.gen.r = gen_r[bid]


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class _DenseLive:
    tmp: list[Tmp] = dc.field() | dc.field_options(repr_fn='short')
    mem: list[Addr] = dc.field() | dc.field_options(repr_fn='short')
    cold_sites: list[ColdSite] = dc.field() | dc.field_options(repr_fn='short')
    retregs: ta.Callable[[Ref, list[int] | None], int]
    argregs: ta.Callable[[Ref, list[int] | None], int]
    callclobber: ta.Callable[[Ref, list[int] | None], int] | None
    use_r: list[int] = dc.field() | dc.field_options(repr_fn='short')
    kill_r: list[int] = dc.field() | dc.field_options(repr_fn='short')
    gen_r: list[int] = dc.field() | dc.field_options(repr_fn='short')
    in_r: list[int] = dc.field() | dc.field_options(repr_fn='short')
    out_r: list[int] = dc.field() | dc.field_options(repr_fn='short')
    use_w: array.array = dc.field() | dc.field_options(repr_fn='short')
    kill_w: array.array = dc.field() | dc.field_options(repr_fn='short')
    gen_w: array.array = dc.field() | dc.field_options(repr_fn='short')
    in_w: array.array = dc.field() | dc.field_options(repr_fn='short')
    out_w: array.array = dc.field() | dc.field_options(repr_fn='short')
    zero_blk: bytes = dc.field() | dc.field_options(repr_fn='short')
    has_phi: bytearray = dc.field() | dc.field_options(repr_fn='short')
    phidef_r: list[int] = dc.field() | dc.field_options(repr_fn='short')
    phidef_w: list[array.array | None] = dc.field() | dc.field_options(repr_fn='short')
    phiarg_r: dict[int, int] = dc.field() | dc.field_options(repr_fn='short')
    phiarg_w: dict[int, array.array] = dc.field() | dc.field_options(repr_fn='short')
    stamp: array.array = dc.field() | dc.field_options(repr_fn='short')
    seen1: array.array = dc.field() | dc.field_options(repr_fn='short')
    seen2: array.array = dc.field() | dc.field_options(repr_fn='short')
    f_w: array.array = dc.field() | dc.field_options(repr_fn='short')
    over_state: bytearray = dc.field() | dc.field_options(repr_fn='short')
    over_stamp: array.array = dc.field() | dc.field_options(repr_fn='short')
    m2: list[int] = dc.field() | dc.field_options(repr_fn='short')
    nlv: list[int] = dc.field() | dc.field_options(repr_fn='short')
    rglob: int = dc.field() | dc.field_options(unboxed=False)
    freg: int = dc.field() | dc.field_options(unboxed=False)
    nblk: int = dc.field() | dc.field_options(unboxed='i32')
    nw: int = dc.field() | dc.field_options(unboxed='i32')
    nrglob: int = dc.field() | dc.field_options(unboxed='i32')
    nrsave0: int = dc.field() | dc.field_options(unboxed='i32')
    nrsave1: int = dc.field() | dc.field_options(unboxed='i32')
    has_f: bool = False

    def scan_blk(self, b: Blk) -> None:
        bid = b.id
        nw = self.nw
        base = bid * nw
        mem = self.mem
        nblk = self.nblk
        use_w = self.use_w
        kill_w = self.kill_w
        gen_w = self.gen_w
        gen_r = self.gen_r
        if b.phi is not None:
            self.has_phi[bid] = 1
            pdr = 0
            zero_blk = self.zero_blk
            pdw = array.array('I', zero_blk) if nw > 0 else None
            phiarg_r = self.phiarg_r
            phiarg_w = self.phiarg_w
            ph: Phi | None = b.phi
            while ph is not None:
                if ref_type(ph.to) == RTMP:
                    tv = ref_val(ph.to)
                    if tv != 0:
                        if tv >= TMP0:
                            iv = tv - TMP0
                            nn(pdw)[iv >> 5] |= 1 << (iv & 31)
                        else:
                            pdr |= 1 << tv

                for a in range(ph.narg):
                    pa = ph.arg[a]
                    if ref_type(pa) == RTMP:
                        pv = ref_val(pa)
                        if pv != 0:
                            pbid = ph.blk[a].id
                            ekey = pbid * nblk + bid
                            if pv >= TMP0:
                                iv = pv - TMP0
                                wi = iv >> 5
                                bit = 1 << (iv & 31)
                                ew = phiarg_w.get(ekey)
                                if ew is None:
                                    ew = phiarg_w[ekey] = array.array('I', zero_blk)
                                ew[wi] |= bit
                                gen_w[pbid * nw + wi] |= bit
                            else:
                                phiarg_r[ekey] = phiarg_r.get(ekey, 0) | (1 << pv)
                                gen_r[pbid] |= 1 << pv

                ph = ph.link

            self.phidef_r[bid] = pdr
            self.phidef_w[bid] = pdw

        ur = 0
        kr = 0
        gr = 0
        ja = b.jmp.arg
        jty = ref_type(ja)
        if jty == RCALL:
            ur |= self.retregs(ja, None)
        elif jty == RTMP and ref_val(ja) != 0:
            v = ref_val(ja)
            if v >= TMP0:
                iv = v - TMP0
                use_w[base + (iv >> 5)] |= 1 << (iv & 31)
            else:
                ur |= 1 << v
                gr |= 1 << v

        call = O.call
        coldmap = O.coldmap
        cold_sites = self.cold_sites
        retregs = self.retregs
        argregs = self.argregs
        ins = b.ins
        a0 = 0
        a1 = 0
        to = 0
        v = 0
        iv = 0
        wi = 0
        bit = 0
        r2 = 0
        for idx in range(len(ins) - 1, -1, -1):
            i = ins[idx]
            a0 = i.arg0
            a1 = i.arg1
            if i.op == coldmap:
                if ref_type(a1) == RCALL:
                    m = retregs(a1, None)
                    ur &= ~m
                    kr |= m
                    ur |= argregs(a1, None)
                for vr in cold_sites[rsval(a0)].vals:
                    if vr < TMP_LIMIT:
                        v = vr
                        if v >= TMP0:
                            iv = v - TMP0
                            use_w[base + (iv >> 5)] |= 1 << (iv & 31)
                        elif v != 0:
                            ur |= 1 << v
                            gr |= 1 << v
                continue

            if i.op == call and ref_type(a1) == RCALL:
                m = retregs(a1, None)
                ur &= ~m
                kr |= m
                ur |= argregs(a1, None)

            to = i.to
            if to >= TMP_LIMIT:
                check(False)
                return
            v = to
            if v != 0:  # not req(i.to, R)
                if v >= TMP0:
                    iv = v - TMP0
                    wi = base + (iv >> 5)
                    bit = 1 << (iv & 31)
                    use_w[wi] &= _U32_MASK ^ bit
                    kill_w[wi] |= bit
                else:
                    ur &= ~(1 << v)
                    kr |= 1 << v
                    gr |= 1 << v

            if a0 < TMP_LIMIT:
                v = a0
                if v >= TMP0:
                    iv = v - TMP0
                    use_w[base + (iv >> 5)] |= 1 << (iv & 31)
                elif v != 0:
                    ur |= 1 << v
                    gr |= 1 << v
            elif ref_type(a0) == RMEM:
                ma = mem[ref_val(a0)]
                r2 = ma.base
                if r2 < TMP_LIMIT:
                    v = r2
                    if v >= TMP0:
                        iv = v - TMP0
                        use_w[base + (iv >> 5)] |= 1 << (iv & 31)
                    elif v != 0:
                        ur |= 1 << v
                        gr |= 1 << v
                r2 = ma.index
                if r2 < TMP_LIMIT:
                    v = r2
                    if v >= TMP0:
                        iv = v - TMP0
                        use_w[base + (iv >> 5)] |= 1 << (iv & 31)
                    elif v != 0:
                        ur |= 1 << v
                        gr |= 1 << v

            if a1 < TMP_LIMIT:
                v = a1
                if v >= TMP0:
                    iv = v - TMP0
                    use_w[base + (iv >> 5)] |= 1 << (iv & 31)
                elif v != 0:
                    ur |= 1 << v
                    gr |= 1 << v
            elif ref_type(a1) == RMEM:
                ma = mem[ref_val(a1)]
                r2 = ma.base
                if r2 < TMP_LIMIT:
                    v = r2
                    if v >= TMP0:
                        iv = v - TMP0
                        use_w[base + (iv >> 5)] |= 1 << (iv & 31)
                    elif v != 0:
                        ur |= 1 << v
                        gr |= 1 << v
                r2 = ma.index
                if r2 < TMP_LIMIT:
                    v = r2
                    if v >= TMP0:
                        iv = v - TMP0
                        use_w[base + (iv >> 5)] |= 1 << (iv & 31)
                    elif v != 0:
                        ur |= 1 << v
                        gr |= 1 << v

        for k in range(nw):
            bk = base + k
            gen_w[bk] |= use_w[bk] | kill_w[bk]
        self.use_r[bid] = ur
        self.kill_r[bid] = kr
        gen_r[bid] |= gr

    def fixpoint_blk(self, b: Blk) -> bool:
        bid = b.id
        targets = b.targets
        s1 = b.s1
        s2 = b.s2
        seen1 = self.seen1
        seen2 = self.seen2
        stamp = self.stamp
        first = seen1[bid] == -1
        if targets is None and not first and (s1 is None or seen1[bid] == stamp[s1.id]) and \
                (s2 is None or seen2[bid] == stamp[s2.id]):
            return False

        nw = self.nw
        base = bid * nw
        in_r = self.in_r
        out_r = self.out_r
        in_w = self.in_w
        out_w = self.out_w
        has_phi = self.has_phi
        phidef_r = self.phidef_r
        phidef_w = self.phidef_w
        phiarg_r = self.phiarg_r
        phiarg_w = self.phiarg_w
        nblk = self.nblk
        outr = out_r[bid]
        out_chg = False

        if targets is not None:
            seen1[bid] = 0
            seen_t_d: set[int] = set()
            for succ in targets:
                sid = succ.id
                if sid in seen_t_d:
                    continue
                seen_t_d.add(sid)
                sbase = sid * nw
                if not has_phi[sid]:
                    outr |= in_r[sid]
                    if nw > 0 and _or_words(out_w, base, in_w, sbase, nw):
                        out_chg = True
                else:
                    outr |= in_r[sid] & ~phidef_r[sid]
                    ekey = bid * nblk + sid
                    par = phiarg_r.get(ekey)
                    if par is not None:
                        outr |= par
                    if nw > 0:
                        pdt = nn(phidef_w[sid])
                        pat = phiarg_w.get(ekey)
                        if pat is None:
                            if _or_phi_words(out_w, base, in_w, sbase, pdt, nw):
                                out_chg = True
                        elif _or_phi_arg_words(out_w, base, in_w, sbase, pdt, pat, nw):
                            out_chg = True
        else:
            if s1 is not None:
                sid = s1.id
                seen1[bid] = stamp[sid]
                sbase = sid * nw
                if not has_phi[sid]:
                    outr |= in_r[sid]
                    if nw > 0 and _or_words(out_w, base, in_w, sbase, nw):
                        out_chg = True
                else:
                    outr |= in_r[sid] & ~phidef_r[sid]
                    ekey = bid * nblk + sid
                    par = phiarg_r.get(ekey)
                    if par is not None:
                        outr |= par
                    if nw > 0:
                        pd1 = nn(phidef_w[sid])
                        pa1 = phiarg_w.get(ekey)
                        if pa1 is None:
                            if _or_phi_words(out_w, base, in_w, sbase, pd1, nw):
                                out_chg = True
                        elif _or_phi_arg_words(out_w, base, in_w, sbase, pd1, pa1, nw):
                            out_chg = True
            else:
                seen1[bid] = 0

            if s2 is not None:
                sid = s2.id
                seen2[bid] = stamp[sid]
                sbase = sid * nw
                if not has_phi[sid]:
                    outr |= in_r[sid]
                    if nw > 0 and _or_words(out_w, base, in_w, sbase, nw):
                        out_chg = True
                else:
                    outr |= in_r[sid] & ~phidef_r[sid]
                    ekey = bid * nblk + sid
                    par = phiarg_r.get(ekey)
                    if par is not None:
                        outr |= par
                    if nw > 0:
                        pd2 = nn(phidef_w[sid])
                        pa2 = phiarg_w.get(ekey)
                        if pa2 is None:
                            if _or_phi_words(out_w, base, in_w, sbase, pd2, nw):
                                out_chg = True
                        elif _or_phi_arg_words(out_w, base, in_w, sbase, pd2, pa2, nw):
                            out_chg = True

        if first or outr != out_r[bid] or out_chg:
            out_r[bid] = outr
            nr = self.use_r[bid] | (outr & ~self.kill_r[bid])
            in_chg = first or nr != in_r[bid]
            if nw > 0 and _update_in_words(in_w, out_w, self.use_w, self.kill_w, base, nw):
                in_chg = True
            if in_chg:
                in_r[bid] = nr
                stamp[bid] += 1
                return True
        return False

    def nlive_blk(self, b: Blk, cur_st: int) -> None:
        bid = b.id
        nw = self.nw
        base = bid * nw
        tmp = self.tmp
        mem = self.mem
        out_w = self.out_w
        over_state = self.over_state
        over_stamp = self.over_stamp
        lr = self.out_r[bid]
        n1 = (lr & self.freg).bit_count()
        tot_s = 0
        if nw > 0:
            if self.has_f:
                tot_s, nf = _count_words_f(out_w, self.f_w, base, nw)
                n1 += nf
            else:
                tot_s = _count_words(out_w, base, nw)

        c0 = lr.bit_count() + tot_s - n1
        c1 = n1
        ja = b.jmp.arg
        jty = ref_type(ja)
        if jty == RCALL:
            check(lr.bit_count() + tot_s == self.nrglob and lr == self.rglob)
            nlv = self.nlv
            nlv[0] = c0
            nlv[1] = c1
            lr |= self.retregs(ja, nlv)
            c0 = nlv[0]
            c1 = nlv[1]
        elif jty == RTMP and ref_val(ja) != 0:
            v = ref_val(ja)
            if v >= TMP0:
                iv = v - TMP0
                if not ((out_w[base + (iv >> 5)] >> (iv & 31)) & 1):
                    if kbase(tmp[v].cls):
                        c1 += 1
                    else:
                        c0 += 1
                    over_stamp[v] = cur_st
                    over_state[v] = 1
            elif not (lr >> v) & 1:
                if kbase(tmp[v].cls):
                    c1 += 1
                else:
                    c0 += 1
                lr |= 1 << v

        nl0 = c0
        nl1 = c1
        call = O.call
        coldmap = O.coldmap
        cold_sites = self.cold_sites
        retregs = self.retregs
        argregs = self.argregs
        callclobber = self.callclobber
        m2 = self.m2
        nrsave0 = self.nrsave0
        nrsave1 = self.nrsave1
        ins = b.ins
        a0 = 0
        a1 = 0
        v = 0
        r2 = 0
        live = False

        for idx in range(len(ins) - 1, -1, -1):
            i = ins[idx]
            a0 = i.arg0
            a1 = i.arg1

            if i.op == coldmap:
                if ref_type(a1) == RCALL:
                    lr &= ~retregs(a1, m2)
                    c0 += nrsave0 - m2[0]
                    c1 += nrsave1 - m2[1]
                    if c0 > nl0:
                        nl0 = c0
                    if c1 > nl1:
                        nl1 = c1
                    lr |= argregs(a1, m2)
                    c0 += m2[0] - nrsave0
                    c1 += m2[1] - nrsave1
                for vr in cold_sites[rsval(a0)].vals:
                    if vr < TMP_LIMIT:
                        v = vr
                        if v >= TMP0:
                            if over_stamp[v] == cur_st:
                                live = over_state[v] != 0
                            else:
                                iv = v - TMP0
                                live = ((out_w[base + (iv >> 5)] >> (iv & 31)) & 1) != 0
                            if not live:
                                if kbase(tmp[v].cls):
                                    c1 += 1
                                else:
                                    c0 += 1
                                over_stamp[v] = cur_st
                                over_state[v] = 1
                        elif v != 0 and not ((lr >> v) & 1):
                            if kbase(tmp[v].cls):
                                c1 += 1
                            else:
                                c0 += 1
                            lr |= 1 << v
                if c0 > nl0:
                    nl0 = c0
                if c1 > nl1:
                    nl1 = c1
                continue

            if i.op == call and ref_type(a1) == RCALL:
                if callclobber is not None:
                    callclobber(a1, m2)
                    nc0 = m2[0]
                    nc1 = m2[1]
                else:
                    nc0 = nrsave0
                    nc1 = nrsave1
                lr &= ~retregs(a1, m2)
                # caller-save registers are used by the callee, in that sense, right in the middle of the call, they
                # are live:
                c0 += nc0 - m2[0]
                c1 += nc1 - m2[1]
                if c0 > nl0:
                    nl0 = c0
                if c1 > nl1:
                    nl1 = c1
                lr |= argregs(a1, m2)
                c0 += m2[0] - nc0
                c1 += m2[1] - nc1

            v = i.to
            if v != 0:  # not req(i.to, R)
                if v >= TMP0:
                    if over_stamp[v] == cur_st:
                        live = over_state[v] != 0
                    else:
                        iv = v - TMP0
                        live = ((out_w[base + (iv >> 5)] >> (iv & 31)) & 1) != 0
                    if live:
                        if kbase(tmp[v].cls):
                            c1 -= 1
                        else:
                            c0 -= 1
                    over_stamp[v] = cur_st
                    over_state[v] = 0

                else:
                    if (lr >> v) & 1:
                        if kbase(tmp[v].cls):
                            c1 -= 1
                        else:
                            c0 -= 1
                    lr &= ~(1 << v)

            if a0 < TMP_LIMIT:
                v = a0

                if v >= TMP0:
                    if over_stamp[v] == cur_st:
                        live = over_state[v] != 0
                    else:
                        iv = v - TMP0
                        live = ((out_w[base + (iv >> 5)] >> (iv & 31)) & 1) != 0
                    if not live:
                        if kbase(tmp[v].cls):
                            c1 += 1
                        else:
                            c0 += 1
                        over_stamp[v] = cur_st
                        over_state[v] = 1

                elif v != 0 and not (lr >> v) & 1:
                    if kbase(tmp[v].cls):
                        c1 += 1
                    else:
                        c0 += 1
                    lr |= 1 << v

            elif ref_type(a0) == RMEM:
                ma = mem[ref_val(a0)]

                r2 = ma.base
                if r2 < TMP_LIMIT:
                    v = r2
                    if v >= TMP0:
                        if over_stamp[v] == cur_st:
                            live = over_state[v] != 0
                        else:
                            iv = v - TMP0
                            live = ((out_w[base + (iv >> 5)] >> (iv & 31)) & 1) != 0
                        if not live:
                            if kbase(tmp[v].cls):
                                c1 += 1
                            else:
                                c0 += 1
                            over_stamp[v] = cur_st
                            over_state[v] = 1
                    elif v != 0 and not (lr >> v) & 1:
                        if kbase(tmp[v].cls):
                            c1 += 1
                        else:
                            c0 += 1
                        lr |= 1 << v

                r2 = ma.index
                if r2 < TMP_LIMIT:
                    v = r2
                    if v >= TMP0:
                        if over_stamp[v] == cur_st:
                            live = over_state[v] != 0
                        else:
                            iv = v - TMP0
                            live = ((out_w[base + (iv >> 5)] >> (iv & 31)) & 1) != 0
                        if not live:
                            if kbase(tmp[v].cls):
                                c1 += 1
                            else:
                                c0 += 1
                            over_stamp[v] = cur_st
                            over_state[v] = 1
                    elif v != 0 and not (lr >> v) & 1:
                        if kbase(tmp[v].cls):
                            c1 += 1
                        else:
                            c0 += 1
                        lr |= 1 << v

            if a1 < TMP_LIMIT:
                v = a1
                if v >= TMP0:
                    if over_stamp[v] == cur_st:
                        live = over_state[v] != 0
                    else:
                        iv = v - TMP0
                        live = ((out_w[base + (iv >> 5)] >> (iv & 31)) & 1) != 0
                    if not live:
                        if kbase(tmp[v].cls):
                            c1 += 1
                        else:
                            c0 += 1
                        over_stamp[v] = cur_st
                        over_state[v] = 1
                elif v != 0 and not (lr >> v) & 1:
                    if kbase(tmp[v].cls):
                        c1 += 1
                    else:
                        c0 += 1
                    lr |= 1 << v

            elif ref_type(a1) == RMEM:
                ma = mem[ref_val(a1)]

                r2 = ma.base
                if r2 < TMP_LIMIT:
                    v = r2
                    if v >= TMP0:
                        if over_stamp[v] == cur_st:
                            live = over_state[v] != 0
                        else:
                            iv = v - TMP0
                            live = ((out_w[base + (iv >> 5)] >> (iv & 31)) & 1) != 0
                        if not live:
                            if kbase(tmp[v].cls):
                                c1 += 1
                            else:
                                c0 += 1
                            over_stamp[v] = cur_st
                            over_state[v] = 1
                    elif v != 0 and not (lr >> v) & 1:
                        if kbase(tmp[v].cls):
                            c1 += 1
                        else:
                            c0 += 1
                        lr |= 1 << v

                r2 = ma.index
                if r2 < TMP_LIMIT:
                    v = r2
                    if v >= TMP0:
                        if over_stamp[v] == cur_st:
                            live = over_state[v] != 0
                        else:
                            iv = v - TMP0
                            live = ((out_w[base + (iv >> 5)] >> (iv & 31)) & 1) != 0
                        if not live:
                            if kbase(tmp[v].cls):
                                c1 += 1
                            else:
                                c0 += 1
                            over_stamp[v] = cur_st
                            over_state[v] = 1
                    elif v != 0 and not (lr >> v) & 1:
                        if kbase(tmp[v].cls):
                            c1 += 1
                        else:
                            c0 += 1
                        lr |= 1 << v

            if c0 > nl0:
                nl0 = c0
            if c1 > nl1:
                nl1 = c1

        b.nlive0 = nl0
        b.nlive1 = nl1


def fill_live(ctx: Context, f: Fn, *, loops_only: bool = False) -> None:
    """
    Liveness analysis. Requires RPO. With loops_only, also requires loop weights and only computes the
    peak register counts for loop blocks. Spill costs consume these counts at back edges, after combining
    the member blocks into the loop header. Live-in and live-out sets are always computed for all blocks.

    qbe walks every instruction of every block once per sweep of the fixpoint. Here a block is walked twice in all:
    once before the fixpoint, for what the walk does to any set of live temporaries - the ones it uses before
    defining (`use`), the ones it defines (`kill`), so that in = use + (out - kill) - and for `gen`; and once after
    it, with the block's final `out`, for the most that are live at once (`nlive`), counted as qbe counts them. The
    fixpoint itself runs on flat dense 32-bit/word `array('I')` bitsets with zero heap allocations, and a block none
    of whose successors changed is not looked at again. The sets it reaches are the same: `out` only grows and `in`
    grows with it, so there is one least fixpoint.
    """

    t_ = ctx.T
    tmp = f.tmp
    ntmp = f.ntmp
    rglob = t_.rglob
    nblk = f.nblk
    rpo = f.rpo

    b_init = f.start
    while b_init is not None:
        b_init.in_.init(ntmp)
        b_init.out.init(ntmp)
        b_init.gen.init(ntmp)
        b_init = b_init.link

    nt = ntmp - TMP0 if ntmp > TMP0 else 0
    nw = (nt + _WBITS - 1) >> 5 if nt > 0 else 0
    total = nblk * nw
    if nw > _DENSE_MAX_NW or total > _DENSE_MAX_WORDS:
        _fill_live_sparse(ctx, f, loops_only=loops_only)
        if ctx.debug['L']:
            sys.stderr.write('\n> Liveness analysis:\n')
            b_dbg = f.start
            while b_dbg is not None:
                sys.stderr.write(f'\t{b_dbg.name:<10}in:   ')
                dumpts(b_dbg.in_, f.tmp, sys.stderr)
                sys.stderr.write('\t          out:  ')
                dumpts(b_dbg.out, f.tmp, sys.stderr)
                sys.stderr.write('\t          gen:  ')
                dumpts(b_dbg.gen, f.tmp, sys.stderr)
                sys.stderr.write('\t          live: ')
                sys.stderr.write(f'{b_dbg.nlive0} {b_dbg.nlive1}\n')
                b_dbg = b_dbg.link
        return

    # per block (by id): register bitmasks (`_r`) and flat 32-bit/word temporary bitsets (`_w`)
    zero_blk = bytes(nw * _U32_ITEMSIZE) if nw > 0 else b''
    zero_all = bytes(total * _U32_ITEMSIZE) if total > 0 else b''
    in_r = [0] * nblk
    out_r = [rglob] * nblk
    gen_r = [0] * nblk
    in_w = array.array('I', zero_all)
    out_w = array.array('I', zero_all)
    gen_w = array.array('I', zero_all)

    freg = 0
    for t in range(TMP0):
        if kbase(tmp[t].cls) != 0:
            freg |= 1 << t

    f_w = array.array('I', zero_blk) if nw > 0 else array.array('I')
    has_f = False
    for t in range(TMP0, ntmp):
        if kbase(tmp[t].cls) != 0:
            iv = t - TMP0
            f_w[iv >> 5] |= 1 << (iv & 31)
            has_f = True

    st = _DenseLive(
        tmp=tmp,
        mem=f.mem,
        cold_sites=f.cold_sites,
        retregs=nn(t_.retregs),
        argregs=nn(t_.argregs),
        callclobber=t_.callclobber,
        use_r=[0] * nblk,
        kill_r=[0] * nblk,
        gen_r=gen_r,
        in_r=in_r,
        out_r=out_r,
        use_w=array.array('I', zero_all),
        kill_w=array.array('I', zero_all),
        gen_w=gen_w,
        in_w=in_w,
        out_w=out_w,
        zero_blk=zero_blk,
        has_phi=bytearray(nblk),
        phidef_r=[0] * nblk,
        phidef_w=[None] * nblk,
        phiarg_r={},
        phiarg_w={},
        stamp=array.array('i', bytes(nblk * 4)),
        seen1=array.array('i', [-1]) * nblk,
        seen2=array.array('i', [-1]) * nblk,
        f_w=f_w,
        over_state=bytearray(ntmp),
        over_stamp=array.array('i', bytes(ntmp * 4)),
        m2=[0, 0],
        nlv=[0, 0],
        rglob=rglob,
        freg=freg,
        nblk=nblk,
        nw=nw,
        nrglob=t_.nrglob,
        nrsave0=t_.nrsave[0],
        nrsave1=t_.nrsave[1],
        has_f=has_f,
    )

    abort = ctx.check_abort
    for n in range(nblk):
        if abort is not None and (n & 127) == 0:
            abort()
        st.scan_blk(rpo[n])

    # the fixpoint. `stamp` counts the changes made to a block's `in`; a block is done again when a successor's has
    # moved on from what it last saw (-1: never done).
    chg = True
    while chg:
        if abort is not None:
            abort()
        chg = False
        for n in range(nblk - 1, -1, -1):
            if abort is not None and (n & 127) == 0:
                abort()
            if st.fixpoint_blk(rpo[n]):
                chg = True

    # the most that are live at once in each block, per class: qbe's walk, with the final `out`. What is live is
    # `out` and, over it, what the walk has said so far of the temporaries the block mentions (`over`).
    for n in range(nblk):
        if abort is not None and (n & 127) == 0:
            abort()
        b = rpo[n]
        if not loops_only or b.loop > 1:
            st.nlive_blk(b, n + 1)

    # Materialize the converged bitsets into `b.in_`, `b.out`, `b.gen` once per block (direct 32-bit word copy).
    for n in range(nblk):
        b = rpo[n]
        bid = b.id
        base = bid * nw
        b.in_.r = in_r[bid]
        b.out.r = out_r[bid]
        b.gen.r = gen_r[bid]
        if nw > 0:
            b.in_.s.load_u32_slice(in_w, base, nw)
            b.out.s.load_u32_slice(out_w, base, nw)
            b.gen.s.load_u32_slice(gen_w, base, nw)

    if ctx.debug['L']:
        sys.stderr.write('\n> Liveness analysis:\n')
        b_dbg = f.start
        while b_dbg is not None:
            sys.stderr.write(f'\t{b_dbg.name:<10}in:   ')
            dumpts(b_dbg.in_, f.tmp, sys.stderr)
            sys.stderr.write('\t          out:  ')
            dumpts(b_dbg.out, f.tmp, sys.stderr)
            sys.stderr.write('\t          gen:  ')
            dumpts(b_dbg.gen, f.tmp, sys.stderr)
            sys.stderr.write('\t          live: ')
            sys.stderr.write(f'{b_dbg.nlive0} {b_dbg.nlive1}\n')
            b_dbg = b_dbg.link
