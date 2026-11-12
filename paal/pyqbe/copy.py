"""
Copy/extension detection helpers — the translation of qbe's ``copy.c``.

Not a standalone pass in this qbe version: exports ``copyref``/``phicopyref`` (consumed by GVN) and ``narrowpars``
(inserts early zero-extensions for narrowly-used parameters, helping extension hoisting out of loops). Built on two
bit-width analyses: ``usewidthle`` (forward, over uses) and ``defwidthle`` (backward, over defs).
"""
import dataclasses as dc
import typing as ta

from . import gvn
from .bits import bit
from .bits import bitwidth
from .cfg import iter_blks
from .check import check
from .check import nn
from .ops import J
from .ops import O
from .ops import is_ext
from .ops import is_par
from .ops import optab
from .types import CON_Z
from .types import KW
from .types import RTMP
from .types import UINS
from .types import UPHI
from .types import WSB
from .types import WSH
from .types import WSW
from .types import WUB
from .types import WUH
from .types import WUW
from .types import Blk
from .types import Fn
from .types import Ins
from .types import Phi
from .types import R
from .types import Ref
from .types import kbase
from .types import kwide
from .types import req
from .types import rtype
from .util import Context
from .util import argcls
from .util import is_cmp
from .util import is_con_bits
from .util import new_tmp


##


@dc.dataclass(frozen=True, slots=True)
class _Ext:
    zext: bool
    nopw: int  # is a no-op if arg width is <= nopw
    usew: int  # uses only the low usew bits of arg


_EXT_TBL: ta.Sequence[_Ext] = (
    _Ext(False, 7, 8),    # extsb
    _Ext(True, 8, 8),     # extub
    _Ext(False, 15, 16),  # extsh
    _Ext(True, 16, 16),   # extuh
    _Ext(False, 31, 32),  # extsw
    _Ext(True, 32, 32),   # extuw
)


def _ext(i: Ins) -> _Ext | None:
    if not is_ext(i.op):
        return None
    return _EXT_TBL[i.op - O.extsb]


def _visit(fn: Fn, r: Ref, w: int, f: ta.Callable[[Fn, Ref, int], bool]) -> bool:
    ret = f(fn, r, w)
    for b in iter_blks(fn):
        p = b.phi
        while p is not None:
            p.visit = 0
            p = p.link
    return ret


def _uwl(fn: Fn, r: Ref, w: int) -> bool:
    check(rtype(r) == RTMP)
    t = fn.tmp[r.val]
    for un in range(t.nuse):
        u = nn(t.use)[un]
        if u.type == UPHI:
            p = nn(u.u_phi)
            # during gvn, phi nodes may be replaced by other temps; in this case, the replaced phi uses are added
            # to the replacement temp uses and Phi.to is set to R
            if p.visit or req(p.to, R):
                continue
            p.visit = 1
            if _uwl(fn, p.to, w):
                continue
        elif u.type == UINS:
            i = nn(u.u_ins)
            if i.op == O.copy and _uwl(fn, i.to, w):
                continue
            if (e := _ext(i)) is not None:
                if e.usew <= w:
                    continue
                if _uwl(fn, i.to, w):
                    continue
            if i.op == O.and_:
                if req(r, i.arg[0]):
                    rc = i.arg[1]
                else:
                    check(req(r, i.arg[1]))
                    rc = i.arg[0]
                if (v := is_con_bits(fn, rc)) is not None and bitwidth(v) <= w:
                    continue
        return False
    return True


def usewidthle(fn: Fn, r: Ref, w: int) -> bool:
    """No more than w bits are used."""

    return _visit(fn, r, w, _uwl)


def _dwl(fn: Fn, r: Ref, w: int) -> bool:
    if (v := is_con_bits(fn, r)) is not None and bitwidth(v) <= w:
        return True
    if w <= 0:
        return False
    if rtype(r) != RTMP:
        return False
    t = fn.tmp[r.val]
    if t.cls != KW:
        return False

    if t.def_ is None:
        # phi def
        p = fn.rpo[t.bid].phi
        while p is not None:
            if req(p.to, r):
                break
            p = p.link
        check(p is not None)
        p = nn(p)
        if p.visit and p.visit <= w:
            return True
        p.visit = w
        return all(_dwl(fn, p.arg[n], w) for n in range(p.narg))

    i = t.def_
    if i.op == O.copy:
        return _dwl(fn, i.arg[0], w)
    if i.op in (O.shr, O.sar):
        if (v := is_con_bits(fn, i.arg[1])) is not None and 0 < v <= 32:
            if i.op == O.shr and w + v >= 32:
                return True
            if w < 32:
                if i.op == O.sar:
                    w = min(31, w + v)
                else:
                    w = min(32, w + v)
        return _dwl(fn, i.arg[0], w)
    if is_cmp(i.op)[0]:
        return w >= 1
    if i.op == O.and_:
        return _dwl(fn, i.arg[0], w) or _dwl(fn, i.arg[1], w)
    if i.op in (O.or_, O.xor):
        return _dwl(fn, i.arg[0], w) and _dwl(fn, i.arg[1], w)
    if (e := _ext(i)) is not None:
        if e.zext and e.usew <= w:
            return True
        w = min(w, e.nopw)
        return _dwl(fn, i.arg[0], w)

    return False


def defwidthle(fn: Fn, r: Ref, w: int) -> bool:
    """Is the ref narrower than w bits."""

    return _visit(fn, r, w, _dwl)


def _isw1(fn: Fn, r: Ref) -> bool:
    return defwidthle(fn, r, 1)


def narrowpars(ctx: Context, fn: Fn) -> None:
    """
    Insert early extub/extuh instructions for pars used only narrowly; this helps factoring extensions out of
    loops. Needs use; breaks use.
    """

    # only useful for functions with loops
    loop = False
    for b in iter_blks(fn):
        if b.loop > 1:
            loop = True
            break
    if not loop:
        return

    b = nn(fn.start)

    npar = 0
    for i in b.ins:
        if not is_par(i.op):
            break
        npar += 1
    if npar == 0:
        return

    ins = (
        [b.ins[j].copy() for j in range(npar)]
        + [Ins() for _ in range(npar)]
        + [b.ins[j].copy() for j in range(npar, b.nins)]
    )
    b.ins = ins

    for j in range(npar):
        i = b.ins[j]
        if not is_par(i.op):
            break
        exti = Ins(O.nop, 0, R, [R, R])
        if i.cls == KW and usewidthle(fn, i.to, 16):
            op = O.extuh
            if usewidthle(fn, i.to, 8):
                op = O.extub
            r = new_tmp(ctx, 'vw', i.cls, fn)
            exti = Ins(op, i.cls, i.to, [r, R])
            i.to = r
        b.ins[j + npar] = exti


# which extensions are copies for a given argument width
_EXTCPY: ta.Sequence[int] = (
    0,                                  # WFull
    bit(WSB) | bit(WSH) | bit(WSW),     # Wsb
    bit(WUB) | bit(WUH) | bit(WUW),     # Wub
    bit(WSH) | bit(WSW),                # Wsh
    bit(WUH) | bit(WUW),                # Wuh
    bit(WSW),                           # Wsw
    bit(WUW),                           # Wuw
)


def _narrower(fn: Fn, r: Ref, cls: int) -> bool:
    # a temp of a narrower class than `cls`. A copy may not name one as the result (the typing parse's usecheck
    # enforces on the input: a word is no long): `%l =l cnew %w, 0` naming the word flag %w as the long gives
    # the long's uses a word temp - whose spill slot is four bytes, read as eight by a long instruction that
    # takes the slot as its memory operand. (Upstream qbe's copy.c has this; the reference build is patched
    # alike - pyqbe/patches.)
    return rtype(r) == RTMP and bool(kwide(cls)) and not kwide(fn.tmp[r.val].cls)


def copyref(fn: Fn, b: Blk, i: Ins, con01: list[Ref]) -> Ref:
    if i.op == O.copy:
        return i.arg[0]

    # op identity value
    if (
            optab[i.op].hasid
            and kbase(i.cls) == 0  # integer only - fp NaN!
            and req(i.arg[1], con01[optab[i.op].idval])
            and (not optab[i.op].cmpeqwl or _isw1(fn, i.arg[0]))
            and not _narrower(fn, i.arg[0], i.cls)
    ):
        return i.arg[0]

    # idempotent op with identical args
    if optab[i.op].idemp and req(i.arg[0], i.arg[1]):
        return i.arg[0]

    # integer cmp with identical args
    if (optab[i.op].cmpeqwl or optab[i.op].cmplgtewl) and req(i.arg[0], i.arg[1]):
        return con01[optab[i.op].eqval]

    # cmpeq/ne 0 with 0/non-0 inference
    if optab[i.op].cmpeqwl and req(i.arg[1], CON_Z):
        ok, z = gvn.zeroval(fn, b, i.arg[0], argcls(i, 0))
        if ok:
            return con01[optab[i.op].eqval ^ z ^ 1]

    # redundant and mask
    if (
            i.op == O.and_
            and (v := is_con_bits(fn, i.arg[1])) is not None
            and (v > 0 and ((v + 1) & v) == 0)
            and defwidthle(fn, i.arg[0], bitwidth(v))
    ):
        return i.arg[0]

    if i.cls == KW and i.op in (O.extsw, O.extuw):
        return i.arg[0]

    if (e := _ext(i)) is not None and rtype(i.arg[0]) == RTMP:
        t = fn.tmp[i.arg[0].val]
        check(kbase(t.cls) == 0)

        # do not break typing by returning a narrower temp
        if kwide(i.cls) > kwide(t.cls):
            return R

        w = WSB + (i.op - O.extsb)
        if bit(w) & _EXTCPY[t.width]:
            return i.arg[0]

        # avoid eliding extensions of params inserted in the start block; their point is to make further
        # extensions redundant
        if (t.def_ is None or not is_par(t.def_.op)) and usewidthle(fn, i.to, e.usew):
            return i.arg[0]

        if defwidthle(fn, i.arg[0], e.nopw):
            return i.arg[0]

    return R


def _phieq(pa: Phi, pb: Phi) -> bool:
    check(pa.narg == pb.narg)
    for n in range(pa.narg):
        r = _phiarg_of(pb, pa.blk[n])
        if not req(pa.arg[n], r):
            return False
    return True


def _phiarg_of(p: Phi, b: Blk) -> Ref:
    from .util import phiarg

    return phiarg(p, b)


def phicopyref(fn: Fn, b: Blk, p: Phi, con01: list[Ref]) -> Ref:
    # identical args
    r = R
    broke = False
    for n in range(p.narg):
        if not req(p.arg[n], p.to):
            if req(r, R):
                r = p.arg[n]
            elif not req(p.arg[n], r):
                broke = True
                break
    if not broke:
        return r

    # same as a previous phi
    p1 = b.phi
    while p1 is not p:
        check(p1 is not None)
        p1 = nn(p1)
        if _phieq(p1, p):
            return p1.to
        p1 = p1.link

    # can be replaced by a dominating jnz arg
    d = nn(b.idom)
    if p.narg != 2 or d.jmp.type != J.jnz or not _isw1(fn, d.jmp.arg):
        return R

    s: list[Blk | None] = [None, None]
    for n in range(2):
        for c in range(2):
            if req(p.arg[n], con01[c]):
                s[c] = p.blk[n]

    # if s1 ends with a jnz on either b or s2; the inference below is wrong without the jump type checks
    if (
            d.s1 is s[1]
            and d.s2 is s[0]
            and nn(d.s1).jmp.type == J.jmp
            and nn(d.s2).jmp.type == J.jmp
    ):
        return d.jmp.arg

    return R
