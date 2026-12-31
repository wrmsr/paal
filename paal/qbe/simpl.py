"""
Late simplifications - the translation of qbe's ``simpl.c``: lower blits into load/store runs (or 8-byte copy loops
above `_MAX_INLINE_BLIT`), turn constant divisions/remainders into shifts or 64-bit magic multiplies, and simplify
constant multiplies by powers of two and `2^k +/- 1`.
"""
import typing as ta

from .bits import MASK32
from .bits import MASK64
from .bits import ispow2
from .bits import ulog2
from .bits import wrap32
from .cfg import new_blk
from .cfg import new_phi
from .check import check
from .ops import NOP
from .ops import J
from .ops import O
from .types import CBITS
from .types import CON_Z
from .types import KL
from .types import KW
from .types import RCON
from .types import Blk
from .types import Fn
from .types import Ins
from .types import R
from .types import Ref
from .types import kbase
from .types import ref_val
from .types import rsval
from .types import rtype
from .util import Context
from .util import emit
from .util import emiti
from .util import get_con
from .util import idup
from .util import new_tmp


##


_MAX_INLINE_BLIT = 128

_BLIT_TBL: ta.Sequence[tuple[int, int, int, int]] = (
    # (store op, load op, cls, size)
    (O.storel, O.load, KL, 8),
    (O.storew, O.load, KW, 4),
    (O.storeh, O.loaduh, KW, 2),
    (O.storeb, O.loadub, KW, 1),
)


# the ops _ins does something with (any op, once it has started a block anew: it emits the rest of it)
_SIMPL: ta.Sequence[bool] = tuple(op in (
    O.blit1,
    O.div,
    O.rem,
    O.udiv,
    O.urem,
    O.mul,
) for op in range(NOP))


def _magic_u32(d: int) -> tuple[int, int] | None:
    """
    Compute `(M, shift)` for unsigned 32-bit division by `d` (`3 <= d < 2^31`, not pow2):
    - If `M < 2^32`: `q = (uint64(x) * M) >> shift`.
    - If `M >= 2^32`: `m' = M - 2^32`, `hi = (uint64(x) * m') >> 32`, `q = (uint64(x) + hi) >> (shift - 32)`.
    """

    l = (d - 1).bit_length()
    nc = ((1 << 32) // d) * d - 1
    for s in (32 + l - 1, 32 + l):
        m = (1 << s) // d + 1
        if (m * d - (1 << s)) * nc < (1 << s):
            return m, s
    return None


def _magic_s32(d: int) -> tuple[int, int] | None:
    """
    Compute `(M, s)` for signed 32-bit division by `d` (`|d| >= 3`, not pow2, `|d| <= 0x7FFFFFFF`) with `0 < M < 2^32`.
    Because `|-2^31| * (2^32 - 1) < 2^63`, `int64(x) * (+/-M)` never overflows signed 64-bit arithmetic.
    """

    ad = abs(d)
    for s in range(32):
        sh = 32 + s
        m = (1 << sh) // ad + 1
        if m < (1 << 32) and (m * ad - (1 << sh)) * (1 << 31) < (1 << sh):
            return m, s
    return None


def _retarget_succ_phis(old_b: Blk, new_b: Blk) -> None:
    seen: set[int] = set()
    succs: list[Blk] = []
    if new_b.s1 is not None:
        succs.append(new_b.s1)
    if new_b.s2 is not None:
        succs.append(new_b.s2)
    if new_b.targets is not None:
        succs.extend(new_b.targets)

    for s in succs:
        sid = id(s)
        if sid in seen:
            continue
        seen.add(sid)
        p = s.phi
        while p is not None:
            for k in range(p.narg):
                if p.blk[k] is old_b:
                    p.blk[k] = new_b
            p = p.link


class _Simpl:
    def __init__(self, ctx: Context) -> None:
        super().__init__()

        self._ctx = ctx

    def _begin_new(self, idx: int, new: bool, b: Blk) -> bool:
        if not new:
            self._ctx.curi = 0
            ni = b.nins - (idx + 1)
            self._ctx.curi -= ni
            if ni > len(self._ctx.insb):
                self._ctx.grow_insb(ni)
            for k in range(ni):
                self._ctx.insb[self._ctx.curi + k] = b.ins[idx + 1 + k].copy()
        return True

    def _emit_seq(self, seq: ta.Sequence[Ins]) -> None:
        for ins in reversed(seq):
            emiti(self._ctx, ins)

    def _blit(self, s0: Ref, s1: Ref, sz: int, fn: Fn) -> None:
        fwd = sz >= 0
        sz = abs(sz)
        off = sz if fwd else 0
        for st, ld, cls, size in _BLIT_TBL:
            while sz >= size:
                sz -= size
                if fwd:
                    off -= size
                r = new_tmp(self._ctx, 'blt', KL, fn)
                if off == 0:
                    emit(self._ctx, st, 0, R, r, s1)
                    emit(self._ctx, ld, cls, r, s0, R)
                else:
                    ro = get_con(off, fn)
                    r1 = new_tmp(self._ctx, 'blt', KL, fn)
                    emit(self._ctx, st, 0, R, r, r1)
                    emit(self._ctx, O.add, KL, r1, s1, ro)
                    r1 = new_tmp(self._ctx, 'blt', KL, fn)
                    emit(self._ctx, ld, cls, r, r1, R)
                    emit(self._ctx, O.add, KL, r1, s0, ro)

                if not fwd:
                    off += size

    def _split_blit_loop(
            self,
            b: Blk,
            idx: int,
            new: bool,
            s0: Ref,
            s1: Ref,
            sz: int,
            fn: Fn,
    ) -> Blk:
        """
        Replace a large `blit` (`abs(sz) > _MAX_INLINE_BLIT`) at `b.ins[idx - 1 : idx + 1]` with an 8-byte word copy
        loop + scalar tail, splitting `b` into `b -> pre -> loop -> cont` and returning `cont`.
        """

        ctx = self._ctx
        suffix = ctx.get_ins() if new else [ins.copy() for ins in b.ins[idx + 1:]]
        del b.ins[idx - 1:]

        pre_b = new_blk(fn)
        pre_b.name = f'{b.name}.bltp'
        pre_b.loop = b.loop

        loop_b = new_blk(fn)
        loop_b.name = f'{b.name}.bltl'
        loop_b.loop = max(b.loop * 10, 10)

        cont_b = new_blk(fn)
        cont_b.name = f'{b.name}.bltc'
        cont_b.loop = b.loop

        # Transfer `b`'s original terminator and successors onto `cont_b`.
        cont_b.jmp.type = b.jmp.type
        cont_b.jmp.arg = b.jmp.arg
        cont_b.jmp.bit = b.jmp.bit
        cont_b.s1 = b.s1
        cont_b.s2 = b.s2
        cont_b.targets = b.targets
        _retarget_succ_phis(b, cont_b)

        old_link = b.link
        b.link = pre_b
        pre_b.link = loop_b
        loop_b.link = cont_b
        cont_b.link = old_link

        b.jmp.type = J.jmp
        b.jmp.arg = R
        b.jmp.bit = 0
        b.s1 = pre_b
        b.s2 = None
        b.targets = None

        fwd = sz >= 0
        total = abs(sz)
        nwords = total // 8
        rem = total % 8

        # Copy base pointers into fresh virtual temps in `pre_b` so `loop_b`'s phis never hold fast locals or symbols.
        s_base = new_tmp(ctx, 'blts', KL, fn)
        d_base = new_tmp(ctx, 'bltd', KL, fn)
        pre_b.ins.append(Ins(O.copy, KL, s_base, s0, R))
        pre_b.ins.append(Ins(O.copy, KL, d_base, s1, R))

        if fwd:
            s_init = s_base
            d_init = d_base
        else:
            # Copy top `rem` bytes in descending order before the downward 8-byte loop.
            hi_off = total
            for st, ld, cls, size in _BLIT_TBL[1:]:
                while rem >= size:
                    rem -= size
                    hi_off -= size
                    rs = new_tmp(ctx, 'blt', KL, fn)
                    rd = new_tmp(ctx, 'blt', KL, fn)
                    rv = new_tmp(ctx, 'blt', cls, fn)
                    co = get_con(hi_off, fn)
                    pre_b.ins.append(Ins(O.add, KL, rs, s_base, co))
                    pre_b.ins.append(Ins(ld, cls, rv, rs, R))
                    pre_b.ins.append(Ins(O.add, KL, rd, d_base, co))
                    pre_b.ins.append(Ins(st, 0, R, rv, rd))

            s_init = new_tmp(ctx, 'blts', KL, fn)
            d_init = new_tmp(ctx, 'bltd', KL, fn)
            co_end = get_con(nwords * 8, fn)
            pre_b.ins.append(Ins(O.add, KL, s_init, s_base, co_end))
            pre_b.ins.append(Ins(O.add, KL, d_init, d_base, co_end))

        pre_b.jmp.type = J.jmp
        pre_b.s1 = loop_b

        src_phi = new_tmp(ctx, 'blts', KL, fn)
        dst_phi = new_tmp(ctx, 'bltd', KL, fn)
        cnt_phi = new_tmp(ctx, 'bltn', KL, fn)
        src_nxt = new_tmp(ctx, 'blts', KL, fn)
        dst_nxt = new_tmp(ctx, 'bltd', KL, fn)
        cnt_nxt = new_tmp(ctx, 'bltn', KL, fn)
        val_t = new_tmp(ctx, 'bltv', KL, fn)

        p_cnt = new_phi(fn, to=cnt_phi, cls=KL, arg=[get_con(nwords, fn), cnt_nxt], blk=[pre_b, loop_b])
        p_dst = new_phi(fn, to=dst_phi, cls=KL, arg=[d_init, dst_nxt], blk=[pre_b, loop_b], link=p_cnt)
        p_src = new_phi(fn, to=src_phi, cls=KL, arg=[s_init, src_nxt], blk=[pre_b, loop_b], link=p_dst)
        loop_b.phi = p_src

        if fwd:
            loop_b.ins.extend((
                Ins(O.load, KL, val_t, src_phi, R),
                Ins(O.storel, 0, R, val_t, dst_phi),
                Ins(O.add, KL, src_nxt, src_phi, get_con(8, fn)),
                Ins(O.add, KL, dst_nxt, dst_phi, get_con(8, fn)),
                Ins(O.sub, KL, cnt_nxt, cnt_phi, get_con(1, fn)),
            ))
        else:
            loop_b.ins.extend((
                Ins(O.sub, KL, src_nxt, src_phi, get_con(8, fn)),
                Ins(O.sub, KL, dst_nxt, dst_phi, get_con(8, fn)),
                Ins(O.load, KL, val_t, src_nxt, R),
                Ins(O.storel, 0, R, val_t, dst_nxt),
                Ins(O.sub, KL, cnt_nxt, cnt_phi, get_con(1, fn)),
            ))

        loop_b.jmp.type = J.jnz
        loop_b.jmp.arg = cnt_nxt
        loop_b.s1 = loop_b
        loop_b.s2 = cont_b

        if fwd and rem > 0:
            off = 0
            for st, ld, cls, size in _BLIT_TBL[1:]:
                while rem >= size:
                    rem -= size
                    rv = new_tmp(ctx, 'bltv', cls, fn)
                    if off == 0:
                        cont_b.ins.append(Ins(ld, cls, rv, src_nxt, R))
                        cont_b.ins.append(Ins(st, 0, R, rv, dst_nxt))
                    else:
                        co = get_con(off, fn)
                        rs = new_tmp(ctx, 'blt', KL, fn)
                        rd = new_tmp(ctx, 'blt', KL, fn)
                        cont_b.ins.append(Ins(O.add, KL, rs, src_nxt, co))
                        cont_b.ins.append(Ins(ld, cls, rv, rs, R))
                        cont_b.ins.append(Ins(O.add, KL, rd, dst_nxt, co))
                        cont_b.ins.append(Ins(st, 0, R, rv, rd))
                    off += size

        cont_b.ins.extend(suffix)
        return cont_b

    def _sdiv_pow2_seq(self, cls: int, to: Ref, x: Ref, k: int, *, neg: bool, fn: Fn) -> list[Ins]:
        """Emit signed truncating division `x / (+/- 2^k)` (`1 <= k <= W - 2`)."""

        ctx = self._ctx
        bits = 64 if cls == KL else 32
        seq: list[Ins] = []
        if k == 1:
            t_bias = new_tmp(ctx, 'div', cls, fn)
            seq.append(Ins(O.shr, cls, t_bias, x, get_con(bits - 1, fn)))
        else:
            t1 = new_tmp(ctx, 'div', cls, fn)
            t_bias = new_tmp(ctx, 'div', cls, fn)
            seq.append(Ins(O.sar, cls, t1, x, get_con(k - 1, fn)))
            seq.append(Ins(O.shr, cls, t_bias, t1, get_con(bits - k, fn)))

        t_adj = new_tmp(ctx, 'div', cls, fn)
        seq.append(Ins(O.add, cls, t_adj, x, t_bias))
        if neg:
            t_q = new_tmp(ctx, 'div', cls, fn)
            seq.append(Ins(O.sar, cls, t_q, t_adj, get_con(k, fn)))
            seq.append(Ins(O.neg, cls, to, t_q, R))
        else:
            seq.append(Ins(O.sar, cls, to, t_adj, get_con(k, fn)))
        return seq

    def _srem_pow2_seq(self, cls: int, to: Ref, x: Ref, k: int, fn: Fn) -> list[Ins]:
        """Emit signed truncating remainder `x % (+/- 2^k)` (`1 <= k <= W - 2`)."""

        ctx = self._ctx
        bits = 64 if cls == KL else 32
        mask = MASK64 if cls == KL else MASK32
        seq: list[Ins] = []
        if k == 1:
            t_bias = new_tmp(ctx, 'rem', cls, fn)
            seq.append(Ins(O.shr, cls, t_bias, x, get_con(bits - 1, fn)))
        else:
            t1 = new_tmp(ctx, 'rem', cls, fn)
            t_bias = new_tmp(ctx, 'rem', cls, fn)
            seq.append(Ins(O.sar, cls, t1, x, get_con(k - 1, fn)))
            seq.append(Ins(O.shr, cls, t_bias, t1, get_con(bits - k, fn)))

        t_adj = new_tmp(ctx, 'rem', cls, fn)
        t_rnd = new_tmp(ctx, 'rem', cls, fn)
        seq.append(Ins(O.add, cls, t_adj, x, t_bias))
        seq.append(Ins(O.and_, cls, t_rnd, t_adj, get_con((-(1 << k)) & mask, fn)))
        seq.append(Ins(O.sub, cls, to, x, t_rnd))
        return seq

    def _udiv32_magic_seq(self, to: Ref, x: Ref, d: int, fn: Fn) -> list[Ins] | None:
        ctx = self._ctx
        if d >= 0x80000000:
            return [Ins(O.cugew, KW, to, x, get_con(d, fn))]

        mag = _magic_u32(d)
        if mag is None:
            return None

        m, sh = mag
        x64 = new_tmp(ctx, 'udv', KL, fn)
        if m < (1 << 32):
            prod = new_tmp(ctx, 'udv', KL, fn)
            q64 = new_tmp(ctx, 'udv', KL, fn)
            return [
                Ins(O.extuw, KL, x64, x, R),
                Ins(O.mul, KL, prod, x64, get_con(m, fn)),
                Ins(O.shr, KL, q64, prod, get_con(sh, fn)),
                Ins(O.copy, KW, to, q64, R),
            ]

        m2 = m - (1 << 32)
        prod = new_tmp(ctx, 'udv', KL, fn)
        hi = new_tmp(ctx, 'udv', KL, fn)
        s1 = new_tmp(ctx, 'udv', KL, fn)
        q64 = new_tmp(ctx, 'udv', KL, fn)
        return [
            Ins(O.extuw, KL, x64, x, R),
            Ins(O.mul, KL, prod, x64, get_con(m2, fn)),
            Ins(O.shr, KL, hi, prod, get_con(32, fn)),
            Ins(O.add, KL, s1, x64, hi),
            Ins(O.shr, KL, q64, s1, get_con(sh - 32, fn)),
            Ins(O.copy, KW, to, q64, R),
        ]

    def _sdiv32_magic_seq(self, to: Ref, x: Ref, d: int, fn: Fn) -> list[Ins] | None:
        ctx = self._ctx
        if d == -0x80000000:
            return [Ins(O.ceqw, KW, to, x, get_con(0x80000000, fn))]

        mag = _magic_s32(d)
        if mag is None:
            return None

        m, s = mag
        x64 = new_tmp(ctx, 'sdv', KL, fn)
        prod = new_tmp(ctx, 'sdv', KL, fn)
        t_hi = new_tmp(ctx, 'sdv', KL, fn)
        t_sg = new_tmp(ctx, 'sdv', KL, fn)
        q64 = new_tmp(ctx, 'sdv', KL, fn)
        if d > 0:
            return [
                Ins(O.extsw, KL, x64, x, R),
                Ins(O.mul, KL, prod, x64, get_con(m, fn)),
                Ins(O.sar, KL, t_hi, prod, get_con(32 + s, fn)),
                Ins(O.shr, KL, t_sg, x64, get_con(63, fn)),
                Ins(O.add, KL, q64, t_hi, t_sg),
                Ins(O.copy, KW, to, q64, R),
            ]

        return [
            Ins(O.extsw, KL, x64, x, R),
            Ins(O.mul, KL, prod, x64, get_con((-m) & MASK64, fn)),
            Ins(O.sar, KL, t_hi, prod, get_con(32 + s, fn)),
            Ins(O.shr, KL, t_sg, prod, get_con(63, fn)),
            Ins(O.add, KL, q64, t_hi, t_sg),
            Ins(O.copy, KW, to, q64, R),
        ]

    def _ins(self, idx: int, new: bool, b: Blk, fn: Fn) -> tuple[int, bool]:
        i = b.ins[idx]

        # simplify more instructions here; copy 0 into xor, bit rotations, etc.
        if i.op == O.blit1:
            check(idx > 0)
            check(b.ins[idx - 1].op == O.blit0)
            new = self._begin_new(idx, new, b)
            prev_i = b.ins[idx - 1]
            self._blit(prev_i.arg0, prev_i.arg1, rsval(i.arg0), fn)
            return idx - 1, new

        if i.op in (O.udiv, O.urem):
            r = i.arg1
            if kbase(i.cls) == 0 and rtype(r) == RCON:
                c = fn.con[ref_val(r)]
                if c.type == CBITS:
                    d = c.bits & (MASK64 if i.cls == KL else MASK32)
                    if d != 0 and ispow2(d):
                        n = ulog2(d)
                        if n == 0:
                            if i.op == O.urem:
                                i.op = O.copy
                                i.arg0 = CON_Z
                                i.arg1 = R
                            else:
                                i.op = O.copy
                                i.arg1 = R

                        elif i.op == O.urem:
                            i.op = O.and_
                            i.arg1 = get_con((1 << n) - 1, fn)

                        else:
                            i.op = O.shr
                            i.arg1 = get_con(n, fn)

                    elif i.cls == KW and d >= 3:
                        if i.op == O.udiv:
                            seq = self._udiv32_magic_seq(i.to, i.arg0, d, fn)
                            if seq is not None:
                                new = self._begin_new(idx, new, b)
                                self._emit_seq(seq)
                                return idx, new
                        else:
                            q_tmp = new_tmp(self._ctx, 'urm', KW, fn)
                            seq = self._udiv32_magic_seq(q_tmp, i.arg0, d, fn)
                            if seq is not None:
                                p_tmp = new_tmp(self._ctx, 'urm', KW, fn)
                                seq.append(Ins(O.mul, KW, p_tmp, q_tmp, get_con(d, fn)))
                                seq.append(Ins(O.sub, KW, i.to, i.arg0, p_tmp))
                                new = self._begin_new(idx, new, b)
                                self._emit_seq(seq)
                                return idx, new

        elif i.op in (O.div, O.rem):
            r = i.arg1
            if kbase(i.cls) == 0 and rtype(r) == RCON:
                c = fn.con[ref_val(r)]
                if c.type == CBITS:
                    bits = 64 if i.cls == KL else 32
                    d_s = c.bits if i.cls == KL else wrap32(c.bits)
                    if d_s == 1:
                        if i.op == O.rem:
                            i.op = O.copy
                            i.arg0 = CON_Z
                            i.arg1 = R
                        else:
                            i.op = O.copy
                            i.arg1 = R

                    elif d_s != 0 and d_s != -1:
                        ad = abs(d_s)
                        if ispow2(ad) and ad < (1 << (bits - 1)):
                            k_sh = ulog2(ad)
                            if i.op == O.div:
                                seq_p = self._sdiv_pow2_seq(i.cls, i.to, i.arg0, k_sh, neg=(d_s < 0), fn=fn)
                            else:
                                seq_p = self._srem_pow2_seq(i.cls, i.to, i.arg0, k_sh, fn)
                            new = self._begin_new(idx, new, b)
                            self._emit_seq(seq_p)
                            return idx, new

                        if i.cls == KW:
                            if i.op == O.div:
                                seq_m = self._sdiv32_magic_seq(i.to, i.arg0, d_s, fn)
                                if seq_m is not None:
                                    new = self._begin_new(idx, new, b)
                                    self._emit_seq(seq_m)
                                    return idx, new
                            else:
                                q_tmp = new_tmp(self._ctx, 'srm', KW, fn)
                                seq_m = self._sdiv32_magic_seq(q_tmp, i.arg0, d_s, fn)
                                if seq_m is not None:
                                    p_tmp = new_tmp(self._ctx, 'srm', KW, fn)
                                    seq_m.append(Ins(O.mul, KW, p_tmp, q_tmp, get_con(d_s & MASK32, fn)))
                                    seq_m.append(Ins(O.sub, KW, i.to, i.arg0, p_tmp))
                                    new = self._begin_new(idx, new, b)
                                    self._emit_seq(seq_m)
                                    return idx, new

        elif i.op == O.mul:
            r = i.arg1
            if kbase(i.cls) == 0 and rtype(r) == RCON:
                c = fn.con[ref_val(r)]
                if c.type == CBITS:
                    bits = 64 if i.cls == KL else 32
                    mask = MASK64 if i.cls == KL else MASK32
                    v = c.bits & mask
                    if v == 0:
                        i.op = O.copy
                        i.arg0 = CON_Z
                        i.arg1 = R

                    elif v == 1:
                        i.op = O.copy
                        i.arg1 = R

                    elif v == mask:
                        i.op = O.neg
                        i.arg1 = R

                    elif ispow2(v):
                        i.op = O.shl
                        i.arg1 = get_con(ulog2(v), fn)

                    elif v >= 3 and ispow2(v - 1) and not (v in (3, 5, 9) and self._ctx.T.name.startswith('amd64')):
                        sh = ulog2(v - 1)
                        if sh < bits:
                            t_sh = new_tmp(self._ctx, 'mul', i.cls, fn)
                            new = self._begin_new(idx, new, b)
                            self._emit_seq((
                                Ins(O.shl, i.cls, t_sh, i.arg0, get_con(sh, fn)),
                                Ins(O.add, i.cls, i.to, t_sh, i.arg0),
                            ))
                            return idx, new

                    elif v >= 7 and ispow2(v + 1):
                        sh = ulog2(v + 1)
                        if sh < bits:
                            t_sh = new_tmp(self._ctx, 'mul', i.cls, fn)
                            new = self._begin_new(idx, new, b)
                            self._emit_seq((
                                Ins(O.shl, i.cls, t_sh, i.arg0, get_con(sh, fn)),
                                Ins(O.sub, i.cls, i.to, t_sh, i.arg0),
                            ))
                            return idx, new

        if new:
            emiti(self._ctx, i)
        return idx, new

    def simpl(self, fn: Fn) -> bool:
        cfg_changed = False
        b = fn.start
        while b is not None:
            next_b = b.link
            new = False
            idx = len(b.ins)
            while idx != 0:
                idx -= 1
                ins = b.ins[idx]
                if ins.op == O.blit1 and abs(rsval(ins.arg0)) > _MAX_INLINE_BLIT:
                    check(idx > 0)
                    prev_i = b.ins[idx - 1]
                    check(prev_i.op == O.blit0)
                    self._split_blit_loop(b, idx, new, prev_i.arg0, prev_i.arg1, rsval(ins.arg0), fn)
                    cfg_changed = True
                    new = False
                    idx -= 1
                    continue

                if new or _SIMPL[ins.op]:
                    idx, new = self._ins(idx, new, b, fn)

            if new:
                idup(b, self._ctx.get_ins())
            b = next_b
        return cfg_changed


def simpl(ctx: Context, fn: Fn) -> bool:
    """Return whether CFG blocks or edges were modified (True when a large `blit` is lowered to a copy loop)."""

    return _Simpl(ctx).simpl(fn)
