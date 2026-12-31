"""Sparse `SparseBitIntSet` liveness solver for large functions (`O(live)`, zero-copy)."""
import array
import typing as ta

from ....utils import dataclasses as dc
from ....utils.collections.ints.bitset import BitIntSet
from ....utils.collections.ints.bitset import SparseBitIntSet
from ...ir.check import check
from ...ir.check import nn
from ...ir.ops import O
from ...ir.types import RCALL
from ...ir.types import RMEM
from ...ir.types import RTMP
from ...ir.types import TMP0
from ...ir.types import TMP_LIMIT
from ...ir.types import Addr
from ...ir.types import Blk
from ...ir.types import ColdSite
from ...ir.types import Fn
from ...ir.types import Phi
from ...ir.types import Ref
from ...ir.types import Target
from ...ir.types import Tmp
from ...ir.types import kbase
from ...ir.types import ref_type
from ...ir.types import ref_val
from ...ir.types import rsval


##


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


def fill_live_sparse(
        f: Fn,
        target: Target,
        *,
        loops_only: bool,
        check_abort: ta.Callable[[], None] | None = None,
) -> None:
    """Sparse `SparseBitIntSet` liveness solver for large functions (`nw > _DENSE_MAX_NW`): O(live), zero-copy."""

    t_ = target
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

    abort = check_abort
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
