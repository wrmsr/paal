"""
Liveness analysis — the translation of qbe's ``live.c``.

Backward dataflow to a fixpoint over rpo, filling Blk.in_/out/gen and the per-class max-live counts nlive[2]. The low
bitset word t[0] carries the machine-register liveness (registers are bit indices 0..63), which is where the target's
rglob/retregs/argregs sets are folded in.
"""
import array
import sys

from ..utils.collections import BitIntSet
from ..utils.collections import SparseBitIntSet
from .bits import MASK64
from .check import check
from .check import nn
from .ops import O
from .types import RCALL
from .types import RMEM
from .types import RTMP
from .types import TMP0
from .types import Blk
from .types import BSet
from .types import Fn
from .types import Phi
from .types import kbase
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
            v.clr(p.to.val)
        p = p.link

    p = s.phi
    while p is not None:
        for a in range(p.narg):
            if p.blk[a] is b and rtype(p.arg[a]) == RTMP:
                v.set(p.arg[a].val)
                b.gen.set(p.arg[a].val)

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


def _fill_live_sparse(ctx: Context, f: Fn) -> None:
    """Sparse `SparseBitIntSet` liveness solver for large functions (`nw > _DENSE_MAX_NW`): O(live), zero-copy."""

    t_ = ctx.T
    tmp = f.tmp
    ntmp = f.ntmp
    mem = f.mem
    rglob = t_.rglob
    retregs = nn(t_.retregs)
    argregs = nn(t_.argregs)
    nrsave = t_.nrsave
    call = O.call
    nblk = f.nblk
    rpo = f.rpo

    use_r = [0] * nblk
    kill_r = [0] * nblk
    gen_r = [0] * nblk
    in_r = [0] * nblk
    out_r = [rglob] * nblk

    # All sparse bitsets store virtual temp indices shifted by `-TMP0`, matching `BSet.s` directly.
    use_s: list[SparseBitIntSet] = [SparseBitIntSet() for _ in range(nblk)]
    kill_s: list[SparseBitIntSet] = [SparseBitIntSet() for _ in range(nblk)]
    gen_s: list[SparseBitIntSet] = [SparseBitIntSet() for _ in range(nblk)]
    out_s: list[SparseBitIntSet] = [SparseBitIntSet() for _ in range(nblk)]

    has_phi = [False] * nblk
    phidef_r = [0] * nblk
    phidef_s: list[SparseBitIntSet | None] = [None] * nblk
    phiarg_r: dict[tuple[int, int], int] = {}
    phiarg_s: dict[tuple[int, int], SparseBitIntSet] = {}

    for n in range(nblk):
        b = rpo[n]
        bid = b.id
        if b.phi is not None:
            has_phi[bid] = True
            pdr = 0
            pds = SparseBitIntSet()
            ph: Phi | None = b.phi
            while ph is not None:
                if rtype(ph.to) == RTMP:
                    tv = ph.to.val
                    if tv >= TMP0:
                        pds.add(tv - TMP0)
                    else:
                        pdr |= 1 << tv

                for a in range(ph.narg):
                    pa = ph.arg[a]
                    if rtype(pa) == RTMP:
                        pbid = ph.blk[a].id
                        ekey = (pbid, bid)
                        pv = pa.val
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

            phidef_r[bid] = pdr
            phidef_s[bid] = pds or None

        ur = 0
        kr = 0
        gr = 0
        us = use_s[bid]
        ks = kill_s[bid]
        gs = gen_s[bid]
        ja = b.jmp.arg
        if ja.type == RCALL:
            ur |= retregs(ja, None)
        elif ja.type == RTMP and ja.val != 0:
            v = ja.val
            if v >= TMP0:
                iv = v - TMP0
                us.add(iv)
                gs.add(iv)
            else:
                ur |= 1 << v
                gr |= 1 << v

        ins = b.ins
        for idx in range(len(ins) - 1, -1, -1):
            i = ins[idx]
            arg = i.arg
            a0 = arg[0]
            a1 = arg[1]
            if i.op == call and a1.type == RCALL:
                m = retregs(a1, None)
                ur &= ~m
                kr |= m
                ur |= argregs(a1, None)

            to = i.to
            if to.type != RTMP:
                check(False)
            v = to.val
            if v != 0:
                if v >= TMP0:
                    iv = v - TMP0
                    us.discard(iv)
                    ks.add(iv)
                    gs.add(iv)
                else:
                    ur &= ~(1 << v)
                    kr |= 1 << v
                    gr |= 1 << v

            for r in (a0, a1):
                ty = r.type
                if ty == RTMP:
                    v = r.val
                    if v >= TMP0:
                        iv = v - TMP0
                        us.add(iv)
                        gs.add(iv)
                    elif v != 0:
                        ur |= 1 << v
                        gr |= 1 << v
                elif ty == RMEM:
                    ma = mem[r.val]
                    for r2 in (ma.base, ma.index):
                        if r2.type == RTMP:
                            v = r2.val
                            if v >= TMP0:
                                iv = v - TMP0
                                us.add(iv)
                                gs.add(iv)
                            elif v != 0:
                                ur |= 1 << v
                                gr |= 1 << v

        use_r[bid] = ur
        kill_r[bid] = kr
        gen_r[bid] |= gr

    # Monotonic fixpoint: `in_s` starts at `use_s` and grows only by `out_s - kill_s`; `out_s` grows only by union.
    in_s = use_s
    stamp = [0] * nblk
    seen1 = [-1] * nblk
    seen2 = [-1] * nblk
    chg = True
    while chg:
        chg = False
        for n in range(nblk - 1, -1, -1):
            b = rpo[n]
            bid = b.id
            s1 = b.s1
            s2 = b.s2
            first = seen1[bid] == -1
            if not first and (s1 is None or seen1[bid] == stamp[s1.id]) and \
                    (s2 is None or seen2[bid] == stamp[s2.id]):
                continue

            outr = out_r[bid]
            outs = out_s[bid]
            out_chg = False
            if s1 is not None:
                sid = s1.id
                seen1[bid] = stamp[sid]
                s_in = in_s[sid]
                if not has_phi[sid]:
                    outr |= in_r[sid]
                    if s_in and outs.union_update_changed(s_in):
                        out_chg = True
                else:
                    outr |= in_r[sid] & ~phidef_r[sid]
                    ekey = (bid, sid)
                    par = phiarg_r.get(ekey)
                    if par is not None:
                        outr |= par
                    if s_in:
                        pd = phidef_s[sid]
                        if pd is None:
                            if outs.union_update_changed(s_in):
                                out_chg = True
                        elif outs.ior_sub_changed(s_in, pd):
                            out_chg = True
                    pa_s = phiarg_s.get(ekey)
                    if pa_s and outs.union_update_changed(pa_s):
                        out_chg = True
            else:
                seen1[bid] = 0

            if s2 is not None:
                sid = s2.id
                seen2[bid] = stamp[sid]
                s_in = in_s[sid]
                if not has_phi[sid]:
                    outr |= in_r[sid]
                    if s_in and outs.union_update_changed(s_in):
                        out_chg = True
                else:
                    outr |= in_r[sid] & ~phidef_r[sid]
                    ekey = (bid, sid)
                    par = phiarg_r.get(ekey)
                    if par is not None:
                        outr |= par
                    if s_in:
                        pd = phidef_s[sid]
                        if pd is None:
                            if outs.union_update_changed(s_in):
                                out_chg = True
                        elif outs.ior_sub_changed(s_in, pd):
                            out_chg = True
                    pa_s = phiarg_s.get(ekey)
                    if pa_s and outs.union_update_changed(pa_s):
                        out_chg = True

            if first or outr != out_r[bid] or out_chg:
                out_r[bid] = outr
                nr = use_r[bid] | (outr & ~kill_r[bid])
                in_chg = first or nr != in_r[bid]
                if outs:
                    ins_b = in_s[bid]
                    ks = kill_s[bid]
                    if not ks:
                        if ins_b.union_update_changed(outs):
                            in_chg = True
                    elif ins_b.ior_sub_changed(outs, ks):
                        in_chg = True
                if in_chg:
                    in_r[bid] = nr
                    stamp[bid] += 1
                    chg = True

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

    m2 = [0, 0]
    for n in range(nblk):
        b = rpo[n]
        bid = b.id
        lr = out_r[bid]
        outs = out_s[bid]
        tot_s = len(outs)
        n1 = (lr & freg).bit_count()
        if has_f and outs:
            n1 += outs.inter_count_bitset(f_set)

        nlv = [lr.bit_count() + tot_s - n1, n1]
        over: dict[int, bool] = {}
        ja = b.jmp.arg
        if ja.type == RCALL:
            check(lr.bit_count() + tot_s == t_.nrglob and lr == rglob)
            lr |= retregs(ja, nlv)
        elif ja.type == RTMP and ja.val != 0:
            v = ja.val
            if v >= TMP0:
                if not outs.has(v - TMP0):
                    nlv[1 if kbase(tmp[v].cls) else 0] += 1
                    over[v] = True
            elif not (lr >> v) & 1:
                nlv[1 if kbase(tmp[v].cls) else 0] += 1
                lr |= 1 << v

        nl0, nl1 = nlv
        ins = b.ins
        for idx in range(len(ins) - 1, -1, -1):
            i = ins[idx]
            arg = i.arg
            a0 = arg[0]
            a1 = arg[1]
            if i.op == call and a1.type == RCALL:
                lr &= MASK64 ^ retregs(a1, m2)
                nlv[0] += nrsave[0] - m2[0]
                nlv[1] += nrsave[1] - m2[1]
                if nlv[0] > nl0:
                    nl0 = nlv[0]
                if nlv[1] > nl1:
                    nl1 = nlv[1]
                lr |= argregs(a1, m2)
                nlv[0] += m2[0] - nrsave[0]
                nlv[1] += m2[1] - nrsave[1]

            v = i.to.val
            if v != 0:
                if v >= TMP0:
                    live = over.get(v)
                    if live is None:
                        live = outs.has(v - TMP0)
                    if live:
                        nlv[1 if kbase(tmp[v].cls) else 0] -= 1
                    over[v] = False
                else:
                    if (lr >> v) & 1:
                        nlv[1 if kbase(tmp[v].cls) else 0] -= 1
                    lr &= ~(1 << v)

            for r in (a0, a1):
                ty = r.type
                if ty == RTMP:
                    v = r.val
                    if v >= TMP0:
                        live = over.get(v)
                        if live is None:
                            live = outs.has(v - TMP0)
                        if not live:
                            nlv[1 if kbase(tmp[v].cls) else 0] += 1
                            over[v] = True
                    elif v != 0 and not (lr >> v) & 1:
                        nlv[1 if kbase(tmp[v].cls) else 0] += 1
                        lr |= 1 << v
                elif ty == RMEM:
                    ma = mem[r.val]
                    for r2 in (ma.base, ma.index):
                        if r2.type == RTMP:
                            v = r2.val
                            if v >= TMP0:
                                live = over.get(v)
                                if live is None:
                                    live = outs.has(v - TMP0)
                                if not live:
                                    nlv[1 if kbase(tmp[v].cls) else 0] += 1
                                    over[v] = True
                            elif v != 0 and not (lr >> v) & 1:
                                nlv[1 if kbase(tmp[v].cls) else 0] += 1
                                lr |= 1 << v

            if nlv[0] > nl0:
                nl0 = nlv[0]
            if nlv[1] > nl1:
                nl1 = nlv[1]

        b.nlive[0] = nl0
        b.nlive[1] = nl1

    for n in range(nblk):
        b = rpo[n]
        bid = b.id
        b.in_.r = in_r[bid]
        b.in_.s = in_s[bid]
        b.out.r = out_r[bid]
        b.out.s = out_s[bid]
        b.gen.r = gen_r[bid]
        b.gen.s = gen_s[bid]


def fill_live(ctx: Context, f: Fn) -> None:
    """
    Liveness analysis; requires rpo computation.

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
    mem = f.mem
    rglob = t_.rglob
    retregs = nn(t_.retregs)
    argregs = nn(t_.argregs)
    nrsave = t_.nrsave
    call = O.call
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
        _fill_live_sparse(ctx, f)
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
                sys.stderr.write(f'{b_dbg.nlive[0]} {b_dbg.nlive[1]}\n')
                b_dbg = b_dbg.link
        return

    # per block (by id): register bitmasks (`_r`) and flat 32-bit/word temporary bitsets (`_w`)
    use_r = [0] * nblk
    kill_r = [0] * nblk
    gen_r = [0] * nblk
    in_r = [0] * nblk
    out_r = [rglob] * nblk

    zero_blk = bytes(nw * _U32_ITEMSIZE) if nw > 0 else b''
    zero_all = bytes(total * _U32_ITEMSIZE) if total > 0 else b''
    use_w = array.array('I', zero_all)
    kill_w = array.array('I', zero_all)
    gen_w = array.array('I', zero_all)
    in_w = array.array('I', zero_all)
    out_w = array.array('I', zero_all)

    # the phis of a block: what they define, and per predecessor what they read on that edge (liveon(), as bitsets)
    has_phi = [False] * nblk
    phidef_r = [0] * nblk
    phidef_w: list[array.array | None] = [None] * nblk
    phiarg_r: dict[tuple[int, int], int] = {}
    phiarg_w: dict[tuple[int, int], array.array] = {}

    for n in range(nblk):
        b = rpo[n]
        bid = b.id
        base = bid * nw
        if b.phi is not None:
            has_phi[bid] = True
            pdr = 0
            pdw = array.array('I', zero_blk) if nw > 0 else None
            ph: Phi | None = b.phi
            while ph is not None:
                if rtype(ph.to) == RTMP:
                    tv = ph.to.val
                    if tv >= TMP0:
                        iv = tv - TMP0
                        wi = iv >> 5
                        nn(pdw)[wi] |= 1 << (iv & 31)
                    else:
                        pdr |= 1 << tv

                for a in range(ph.narg):
                    pa = ph.arg[a]
                    if rtype(pa) == RTMP:
                        pb = ph.blk[a]
                        pbid = pb.id
                        ekey = (pbid, bid)
                        pv = pa.val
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

            phidef_r[bid] = pdr
            phidef_w[bid] = pdw

        ur = 0
        kr = 0
        gr = 0
        ja = b.jmp.arg
        if ja.type == RCALL:
            ur |= retregs(ja, None)

        elif ja.type == RTMP and ja.val != 0:
            v = ja.val
            if v >= TMP0:
                iv = v - TMP0
                wi = iv >> 5
                bit = 1 << (iv & 31)
                use_w[base + wi] |= bit
                gen_w[base + wi] |= bit
            else:
                ur |= 1 << v
                gr |= 1 << v

        ins = b.ins
        for idx in range(len(ins) - 1, -1, -1):
            i = ins[idx]
            arg = i.arg
            a0 = arg[0]
            a1 = arg[1]
            if i.op == call and a1.type == RCALL:
                m = retregs(a1, None)
                ur &= ~m
                kr |= m
                ur |= argregs(a1, None)

            to = i.to
            if to.type != RTMP:
                check(False)
            v = to.val
            if v != 0:  # not req(i.to, R)
                if v >= TMP0:
                    iv = v - TMP0
                    wi = iv >> 5
                    bit = 1 << (iv & 31)
                    use_w[base + wi] &= _U32_MASK ^ bit
                    kill_w[base + wi] |= bit
                    gen_w[base + wi] |= bit
                else:
                    ur &= ~(1 << v)
                    kr |= 1 << v
                    gr |= 1 << v

            for r in (a0, a1):
                ty = r.type
                if ty == RTMP:
                    v = r.val
                    if v >= TMP0:
                        iv = v - TMP0
                        wi = iv >> 5
                        bit = 1 << (iv & 31)
                        use_w[base + wi] |= bit
                        gen_w[base + wi] |= bit

                    elif v != 0:
                        ur |= 1 << v
                        gr |= 1 << v

                elif ty == RMEM:  # (rtype differs from .type only for the null ref, an RTMP)
                    ma = mem[r.val]
                    for r2 in (ma.base, ma.index):
                        if r2.type == RTMP:
                            v = r2.val
                            if v >= TMP0:
                                iv = v - TMP0
                                wi = iv >> 5
                                bit = 1 << (iv & 31)
                                use_w[base + wi] |= bit
                                gen_w[base + wi] |= bit

                            elif v != 0:
                                ur |= 1 << v
                                gr |= 1 << v

        use_r[bid] = ur
        kill_r[bid] = kr
        gen_r[bid] |= gr

    # the fixpoint. `stamp` counts the changes made to a block's `in`; a block is done again when a successor's has
    # moved on from what it last saw (-1: never done).
    stamp = [0] * nblk
    seen1 = [-1] * nblk
    seen2 = [-1] * nblk
    chg = True
    while chg:
        chg = False
        for n in range(nblk - 1, -1, -1):
            b = rpo[n]
            bid = b.id
            s1 = b.s1
            s2 = b.s2
            first = seen1[bid] == -1
            if not first and (s1 is None or seen1[bid] == stamp[s1.id]) and \
                    (s2 is None or seen2[bid] == stamp[s2.id]):
                continue

            base = bid * nw
            outr = out_r[bid]
            out_chg = False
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
                    ekey = (bid, sid)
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
                    ekey = (bid, sid)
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
                nr = use_r[bid] | (outr & ~kill_r[bid])
                in_chg = first or nr != in_r[bid]
                if nw > 0 and _update_in_words(in_w, out_w, use_w, kill_w, base, nw):
                    in_chg = True

                if in_chg:
                    in_r[bid] = nr
                    stamp[bid] += 1
                    chg = True

    # the most that are live at once in each block, per class: qbe's walk, with the final `out`. What is live is
    # `out` and, over it, what the walk has said so far of the temporaries the block mentions (`over`).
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

    m2 = [0, 0]
    for n in range(nblk):
        b = rpo[n]
        bid = b.id
        base = bid * nw
        lr = out_r[bid]
        n1 = (lr & freg).bit_count()
        tot_s = 0
        if nw > 0:
            if has_f:
                tot_s, nf = _count_words_f(out_w, f_w, base, nw)
                n1 += nf
            else:
                tot_s = _count_words(out_w, base, nw)

        nlv = [lr.bit_count() + tot_s - n1, n1]
        over: dict[int, bool] = {}
        ja = b.jmp.arg
        if ja.type == RCALL:
            check(lr.bit_count() + tot_s == t_.nrglob and lr == rglob)
            lr |= retregs(ja, nlv)

        elif ja.type == RTMP and ja.val != 0:
            v = ja.val
            if v >= TMP0:
                iv = v - TMP0
                if not ((out_w[base + (iv >> 5)] >> (iv & 31)) & 1):
                    nlv[1 if kbase(tmp[v].cls) else 0] += 1
                    over[v] = True

            elif not (lr >> v) & 1:
                nlv[1 if kbase(tmp[v].cls) else 0] += 1
                lr |= 1 << v

        nl0, nl1 = nlv
        ins = b.ins
        for idx in range(len(ins) - 1, -1, -1):
            i = ins[idx]
            arg = i.arg
            a0 = arg[0]
            a1 = arg[1]
            if i.op == call and a1.type == RCALL:
                lr &= MASK64 ^ retregs(a1, m2)

                # caller-save registers are used by the callee, in that sense, right in the middle of the call, they
                # are live:
                nlv[0] += nrsave[0] - m2[0]
                nlv[1] += nrsave[1] - m2[1]
                if nlv[0] > nl0:
                    nl0 = nlv[0]
                if nlv[1] > nl1:
                    nl1 = nlv[1]
                lr |= argregs(a1, m2)
                nlv[0] += m2[0] - nrsave[0]
                nlv[1] += m2[1] - nrsave[1]

            v = i.to.val
            if v != 0:  # not req(i.to, R)
                if v >= TMP0:
                    live = over.get(v)
                    if live is None:
                        iv = v - TMP0
                        live = ((out_w[base + (iv >> 5)] >> (iv & 31)) & 1) != 0
                    if live:
                        nlv[1 if kbase(tmp[v].cls) else 0] -= 1
                    over[v] = False
                else:
                    if (lr >> v) & 1:
                        nlv[1 if kbase(tmp[v].cls) else 0] -= 1
                    lr &= ~(1 << v)

            for r in (a0, a1):
                ty = r.type
                if ty == RTMP:
                    v = r.val
                    if v >= TMP0:
                        live = over.get(v)
                        if live is None:
                            iv = v - TMP0
                            live = ((out_w[base + (iv >> 5)] >> (iv & 31)) & 1) != 0

                        if not live:
                            nlv[1 if kbase(tmp[v].cls) else 0] += 1
                            over[v] = True

                    elif v != 0 and not (lr >> v) & 1:
                        nlv[1 if kbase(tmp[v].cls) else 0] += 1
                        lr |= 1 << v

                elif ty == RMEM:
                    ma = mem[r.val]
                    for r2 in (ma.base, ma.index):
                        if r2.type == RTMP:
                            v = r2.val
                            if v >= TMP0:
                                live = over.get(v)
                                if live is None:
                                    iv = v - TMP0
                                    live = ((out_w[base + (iv >> 5)] >> (iv & 31)) & 1) != 0

                                if not live:
                                    nlv[1 if kbase(tmp[v].cls) else 0] += 1
                                    over[v] = True

                            elif v != 0 and not (lr >> v) & 1:
                                nlv[1 if kbase(tmp[v].cls) else 0] += 1
                                lr |= 1 << v

            if nlv[0] > nl0:
                nl0 = nlv[0]
            if nlv[1] > nl1:
                nl1 = nlv[1]

        b.nlive[0] = nl0
        b.nlive[1] = nl1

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
            sys.stderr.write(f'{b_dbg.nlive[0]} {b_dbg.nlive[1]}\n')
            b_dbg = b_dbg.link
