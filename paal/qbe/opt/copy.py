"""
Copy/extension detection helpers - the translation of qbe's ``copy.c``.

Not a standalone pass in this qbe version: exports ``copyref``/``phicopyref`` (consumed by GVN) and ``narrowpars``
(inserts early zero-extensions for narrowly-used parameters, helping extension hoisting out of loops). Built on two
bit-width analyses: ``usewidthle`` (forward, over uses) and ``defwidthle`` (backward, over defs).
"""
import typing as ta

from ...utils import dataclasses as dc
from ..ir.bits import bit
from ..ir.bits import bitwidth
from ..ir.check import check
from ..ir.check import nn
from ..ir.ops import NOP
from ..ir.ops import J
from ..ir.ops import O
from ..ir.ops import is_ext
from ..ir.ops import is_par
from ..ir.ops import optab
from ..ir.types import CON_Z
from ..ir.types import KL
from ..ir.types import KW
from ..ir.types import RTMP
from ..ir.types import UINS
from ..ir.types import UPHI
from ..ir.types import USE_TY_SHIFT
from ..ir.types import WSB
from ..ir.types import WSH
from ..ir.types import WSW
from ..ir.types import WUB
from ..ir.types import WUH
from ..ir.types import WUW
from ..ir.types import Blk
from ..ir.types import Fn
from ..ir.types import Ins
from ..ir.types import Phi
from ..ir.types import R
from ..ir.types import Ref
from ..ir.types import kbase
from ..ir.types import kwide
from ..ir.types import ref_val
from ..ir.types import req
from ..ir.types import rtype
from ..ir.util import ISCMP
from ..ir.util import is_con_bits
from ..ir.util import new_tmp
from ..ir.util import phiarg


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


# the extension an op is, per op (None: it is not one)
_EXT_OF: ta.Sequence[_Ext | None] = tuple(_EXT_TBL[op - O.extsb] if is_ext(op) else None for op in range(NOP))


def _visit(fn: Fn, r: Ref, w: int, f: ta.Callable[[Fn, Ref, int, list[Phi]], bool]) -> bool:
    # (the walk marks the phis it visits, and they are unmarked for the next one: every phi starts unmarked - gvn sees
    # to it before the first walk)
    seen: list[Phi] = []
    ret = f(fn, r, w, seen)
    for p in seen:
        p.visit = 0
    return ret


def _uwl(fn: Fn, r: Ref, w: int, seen: list[Phi]) -> bool:
    use_tag = fn.use_tag
    use_obj = fn.use_obj
    tmp = fn.tmp
    stk: list[Ref] = [r]
    while stk:
        cur = stk.pop()
        check(rtype(cur) == RTMP)
        t = tmp[ref_val(cur)]
        uoff = t.use_off
        for uidx in range(uoff, uoff + t.nuse):
            utype = use_tag[uidx] >> USE_TY_SHIFT
            if utype == UPHI:
                p = ta.cast(Phi, nn(use_obj[uidx]))

                # during gvn, phi nodes may be replaced by other temps; in this case, the replaced phi uses are added to
                # the replacement temp uses and Phi.to is set to R
                if p.visit or req(p.to, R):
                    continue
                p.visit = 1
                seen.append(p)
                stk.append(p.to)
                continue

            if utype == UINS:
                i = ta.cast(Ins, nn(use_obj[uidx]))
                if i.op == O.copy:
                    stk.append(i.to)
                    continue

                if (e := _EXT_OF[i.op]) is not None:
                    if e.usew <= w:
                        continue
                    stk.append(i.to)
                    continue

                if i.op == O.and_:
                    if req(cur, i.arg0):
                        rc = i.arg1
                    else:
                        check(req(cur, i.arg1))
                        rc = i.arg0

                    if (v := is_con_bits(fn, rc)) is not None and bitwidth(v) <= w:
                        continue

                if i.op in (O.storeb, O.storeh, O.storew) and req(cur, i.arg0) and not req(cur, i.arg1):
                    sw = 8 if i.op == O.storeb else 16 if i.op == O.storeh else 32
                    if sw <= w:
                        continue

            return False

    return True


def usewidthle(fn: Fn, r: Ref, w: int) -> bool:
    """No more than w bits are used."""

    return _visit(fn, r, w, _uwl)


_DWL_INF = 1 << 30
_DWL_PHI = 0
_DWL_UNARY = 1
_DWL_AND = 2
_DWL_OR_XOR = 3


def _dwl_iter(fn: Fn, root_r: Ref, root_w: int) -> int:
    """Iterative cycle-aware defwidthle() walk safe under Python's default recursion limit."""

    active_depth: dict[int, int] = {}
    pass_w: dict[int, int] = {}
    fail_w: dict[int, int] = {}

    tmp = fn.tmp
    rpo = fn.rpo

    # Parallel frame stacks.
    stk_kind: list[int] = []
    stk_rv: list[int] = []
    stk_w: list[int] = []
    stk_depth: list[int] = []
    stk_phi: list[Phi | None] = []
    stk_pvisit: list[int] = []
    stk_pdepth: list[int] = []
    stk_idx: list[int] = []
    stk_mind: list[int] = []
    stk_arg1: list[Ref] = []

    def _enter(r: Ref, w: int, depth: int) -> int | None:
        """Evaluate leaf immediately (returning int) or push a frame and return None."""

        while True:
            if (v := is_con_bits(fn, r)) is not None and bitwidth(v) <= w:
                return _DWL_INF
            if w <= 0 or rtype(r) != RTMP:
                return 0
            rv = ref_val(r)
            pw = pass_w.get(rv)
            if pw is not None and pw <= w:
                return _DWL_INF
            fw = fail_w.get(rv)
            if fw is not None and fw >= w:
                return 0
            t = tmp[rv]
            if t.cls not in (KW, KL):
                return 0
            bits = 64 if t.cls == KL else 32

            if t.def_ is None:
                p = rpo[t.bid].phi
                while p is not None:
                    if req(p.to, r):
                        break
                    p = p.link

                check(p is not None)
                p = nn(p)
                if p.visit and p.visit <= w:
                    return active_depth[rv]
                prev_visit = p.visit
                prev_depth = active_depth.get(rv, 0)
                my_depth = depth + 1
                p.visit = w
                active_depth[rv] = my_depth
                if p.narg == 0:
                    p.visit = prev_visit
                    if prev_depth:
                        active_depth[rv] = prev_depth
                    else:
                        del active_depth[rv]
                    if pw is None or w < pw:
                        pass_w[rv] = w
                    return _DWL_INF
                stk_kind.append(_DWL_PHI)
                stk_rv.append(rv)
                stk_w.append(w)
                stk_depth.append(depth)
                stk_phi.append(p)
                stk_pvisit.append(prev_visit)
                stk_pdepth.append(prev_depth)
                stk_idx.append(0)
                stk_mind.append(_DWL_INF)
                stk_arg1.append(R)
                r = p.arg[0]
                depth = my_depth
                continue

            i = t.def_
            if i.op == O.copy:
                stk_kind.append(_DWL_UNARY)
                stk_rv.append(rv)
                stk_w.append(w)
                stk_depth.append(depth)
                stk_phi.append(None)
                stk_pvisit.append(0)
                stk_pdepth.append(0)
                stk_idx.append(0)
                stk_mind.append(_DWL_INF)
                stk_arg1.append(R)
                r = i.arg0
                continue

            if i.op in (O.shr, O.sar):
                nw = w
                if (v := is_con_bits(fn, i.arg1)) is not None and 0 < v < bits:
                    if i.op == O.shr and w + v >= bits:
                        if pw is None or w < pw:
                            pass_w[rv] = w
                        return _DWL_INF
                    if nw < bits:
                        if i.op == O.sar:
                            nw = min(bits - 1, nw + v)
                        else:
                            nw = min(bits, nw + v)
                stk_kind.append(_DWL_UNARY)
                stk_rv.append(rv)
                stk_w.append(w)
                stk_depth.append(depth)
                stk_phi.append(None)
                stk_pvisit.append(0)
                stk_pdepth.append(0)
                stk_idx.append(0)
                stk_mind.append(_DWL_INF)
                stk_arg1.append(R)
                r = i.arg0
                w = nw
                continue

            if ISCMP[i.op][0]:
                res = _DWL_INF if w >= 1 else 0
            elif i.op == O.loadub:
                res = _DWL_INF if w >= 8 else 0
            elif i.op == O.loaduh:
                res = _DWL_INF if w >= 16 else 0
            elif i.op == O.loaduw:
                res = _DWL_INF if w >= 32 else 0
            elif i.op == O.and_:
                stk_kind.append(_DWL_AND)
                stk_rv.append(rv)
                stk_w.append(w)
                stk_depth.append(depth)
                stk_phi.append(None)
                stk_pvisit.append(0)
                stk_pdepth.append(0)
                stk_idx.append(0)
                stk_mind.append(_DWL_INF)
                stk_arg1.append(i.arg1)
                r = i.arg0
                continue
            elif i.op in (O.or_, O.xor):
                stk_kind.append(_DWL_OR_XOR)
                stk_rv.append(rv)
                stk_w.append(w)
                stk_depth.append(depth)
                stk_phi.append(None)
                stk_pvisit.append(0)
                stk_pdepth.append(0)
                stk_idx.append(0)
                stk_mind.append(_DWL_INF)
                stk_arg1.append(i.arg1)
                r = i.arg0
                continue
            elif (e := _EXT_OF[i.op]) is not None:
                if e.zext and e.usew <= w:
                    res = _DWL_INF
                else:
                    stk_kind.append(_DWL_UNARY)
                    stk_rv.append(rv)
                    stk_w.append(w)
                    stk_depth.append(depth)
                    stk_phi.append(None)
                    stk_pvisit.append(0)
                    stk_pdepth.append(0)
                    stk_idx.append(0)
                    stk_mind.append(_DWL_INF)
                    stk_arg1.append(R)
                    r = i.arg0
                    w = min(w, e.nopw)
                    continue
            else:
                res = 0

            if not res:
                if fw is None or w > fw:
                    fail_w[rv] = w
                return 0
            if res > depth:
                if pw is None or w < pw:
                    pass_w[rv] = w
                return _DWL_INF
            return res

    res = _enter(root_r, root_w, 0)
    check(res is not None)
    val = nn(res)

    while stk_kind:
        kind = stk_kind[-1]
        rv = stk_rv[-1]
        w = stk_w[-1]
        depth = stk_depth[-1]

        if kind == _DWL_PHI:
            p = nn(stk_phi[-1])
            if not val:
                ok = False
                final_d = 0
            else:
                mind = stk_mind[-1]
                if val < mind:
                    mind = val
                    stk_mind[-1] = mind
                nxt_idx = stk_idx[-1] + 1
                if nxt_idx < p.narg:
                    stk_idx[-1] = nxt_idx
                    child_res = _enter(p.arg[nxt_idx], w, depth + 1)
                    check(child_res is not None)
                    val = nn(child_res)
                    continue
                ok = True
                final_d = mind

            p.visit = stk_pvisit.pop()
            prev_depth = stk_pdepth.pop()
            if prev_depth:
                active_depth[rv] = prev_depth
            else:
                del active_depth[rv]
            stk_kind.pop()
            stk_rv.pop()
            stk_w.pop()
            stk_depth.pop()
            stk_phi.pop()
            stk_idx.pop()
            stk_mind.pop()
            stk_arg1.pop()

            if not ok:
                fw = fail_w.get(rv)
                if fw is None or w > fw:
                    fail_w[rv] = w
                val = 0
            elif final_d > depth:
                pw = pass_w.get(rv)
                if pw is None or w < pw:
                    pass_w[rv] = w
                val = _DWL_INF
            else:
                val = final_d
            continue

        if kind == _DWL_AND:
            if stk_idx[-1] == 0 and not val:
                stk_idx[-1] = 1
                child_res = _enter(stk_arg1[-1], w, depth)
                check(child_res is not None)
                val = nn(child_res)
                continue
        elif kind == _DWL_OR_XOR:
            if stk_idx[-1] == 0:
                if val:
                    stk_idx[-1] = 1
                    stk_mind[-1] = val
                    child_res = _enter(stk_arg1[-1], w, depth)
                    check(child_res is not None)
                    val = nn(child_res)
                    continue
            else:
                if val:
                    d0 = stk_mind[-1]
                    val = d0 if d0 < val else val

        stk_kind.pop()
        stk_rv.pop()
        stk_w.pop()
        stk_depth.pop()
        stk_phi.pop()
        stk_pvisit.pop()
        stk_pdepth.pop()
        stk_idx.pop()
        stk_mind.pop()
        stk_arg1.pop()

        if not val:
            fw = fail_w.get(rv)
            if fw is None or w > fw:
                fail_w[rv] = w
            val = 0
        elif val > depth:
            pw = pass_w.get(rv)
            if pw is None or w < pw:
                pass_w[rv] = w
            val = _DWL_INF

    return val


def defwidthle(fn: Fn, r: Ref, w: int) -> bool:
    """Is the ref narrower than w bits."""

    return bool(_dwl_iter(fn, r, w))


def _isw1(fn: Fn, r: Ref) -> bool:
    return defwidthle(fn, r, 1)


def narrowpars(fn: Fn, *, debug_ssa: bool = False) -> bool:
    """
    Insert early extub/extuh instructions for pars used only narrowly; this helps factoring extensions out of loops.
    Needs use; breaks use. Returns True iff any parameter was narrowed.
    """

    # only useful for functions with loops
    loop = False
    b_scan = fn.start
    while b_scan is not None:
        if b_scan.loop > 1:
            loop = True
            break
        b_scan = b_scan.link

    if not loop:
        return False

    b = nn(fn.start)

    npar = 0
    narrow: list[tuple[int, O]] = []
    for i in b.ins:
        if not is_par(i.op):
            break

        if i.cls == KW and usewidthle(fn, i.to, 16):
            op = O.extub if usewidthle(fn, i.to, 8) else O.extuh
            narrow.append((npar, op))

        npar += 1

    if not narrow and not debug_ssa:
        return False

    ins = (
        [Ins((x := b.ins[j]).op, x.cls, x.to, x.arg0, x.arg1, x.iid) for j in range(npar)] +
        [Ins(O.nop, 0, R, R, R) for _ in range(npar)] +
        [Ins((x := b.ins[j]).op, x.cls, x.to, x.arg0, x.arg1, x.iid) for j in range(npar, b.nins)]
    )
    b.ins = ins

    for j, op in narrow:
        i = b.ins[j]
        r = new_tmp('vw', i.cls, fn)
        b.ins[j + npar] = Ins(op, i.cls, i.to, r, R)
        i.to = r

    return True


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
    # a temp of a narrower class than `cls`. A copy may not name one as the result (the typing parse's usecheck enforces
    # on the input: a word is no long): `%l =l cnew %w, 0` naming the word flag %w as the long gives the long's uses a
    # word temp - whose spill slot is four bytes, read as eight by a long instruction that takes the slot as its memory
    # operand. (Upstream qbe's copy.c has this; the reference build is patched alike - qbe/patches.)
    return rtype(r) == RTMP and bool(kwide(cls)) and not kwide(fn.tmp[ref_val(r)].cls)


# the ops copyref has a rule for (but copy, which it takes first): every other op's result is no copy of anything
_COPYREF: ta.Sequence[bool] = tuple(
    (o := optab[op]).hasid or o.idemp or o.cmpeqwl or o.cmplgtewl or op == O.and_ or is_ext(op)
    for op in range(NOP)
)

_OCOPY = int(O.copy)


def copyref(
        fn: Fn,
        b: Blk,
        i: Ins,
        con01: list[Ref],
        zeroval: ta.Callable[[Fn, Blk, Ref, int], tuple[bool, int]],
) -> Ref:
    """
    qbe copyref(): the ref i's result is a copy of, or R. `zeroval` is gvn's inference of a value's being zero or not
    from the jumps that dominate a block.
    """

    op = i.op
    if op == _OCOPY:
        return i.arg0
    if not _COPYREF[op]:
        return R
    o = optab[op]
    a0, a1 = i.arg0, i.arg1
    same = a0 == a1

    # op identity value
    if (
            o.hasid and
            kbase(i.cls) == 0 and  # integer only - fp NaN!
            req(a1, con01[o.idval]) and
            (not o.cmpeqwl or _isw1(fn, a0)) and
            not _narrower(fn, a0, i.cls)
    ):
        return a0

    # idempotent op with identical args
    if o.idemp and same:
        return a0

    # integer self-cancelling ops (x - x == 0, x ^ x == 0) and absorbing zero (x * 0 == 0, x & 0 == 0)
    if kbase(i.cls) == 0:
        if same and (op == O.sub or op == O.xor):
            return CON_Z
        if (op == O.mul or op == O.and_) and req(a1, CON_Z):
            return CON_Z

    # integer cmp with identical args
    if (o.cmpeqwl or o.cmplgtewl) and same:
        return con01[o.eqval]

    # cmpeq/ne 0 with 0/non-0 inference
    if o.cmpeqwl and req(a1, CON_Z):
        ok, z = zeroval(fn, b, a0, o.argcls[0][i.cls])
        if ok:
            return con01[o.eqval ^ z ^ 1]

    # redundant and mask
    if op == O.and_ and (v := is_con_bits(fn, a1)) is not None and not _narrower(fn, a0, i.cls):
        all_ones = -1 if i.cls == KL else 0xFFFFFFFF
        if v == all_ones or (v > 0 and ((v + 1) & v) == 0 and defwidthle(fn, a0, bitwidth(v))):
            return a0

    if i.cls == KW and op in (O.extsw, O.extuw):
        return a0

    if (e := _EXT_OF[op]) is not None and rtype(a0) == RTMP:
        t = fn.tmp[ref_val(i.arg0)]
        check(kbase(t.cls) == 0)

        # do not break typing by returning a narrower temp
        if kwide(i.cls) > kwide(t.cls):
            return R

        w = WSB + (i.op - O.extsb)
        if bit(w) & _EXTCPY[t.width]:
            return i.arg0

        # avoid eliding extensions of params inserted in the start block; their point is to make further extensions
        # redundant
        if (t.def_ is None or not is_par(t.def_.op)) and usewidthle(fn, i.to, e.usew):
            return i.arg0

        if defwidthle(fn, i.arg0, e.nopw):
            return i.arg0

    return R


def _phieq(pa: Phi, pb: Phi) -> bool:
    if pa.cls != pb.cls:
        return False
    check(pa.narg == pb.narg)
    for n in range(pa.narg):
        r = phiarg(pb, pa.blk[n])
        if not req(pa.arg[n], r):
            return False

    return True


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
    if (
            p.narg != 2 or
            d.jmp.type != J.jnz or
            kbase(p.cls) != 0 or
            _narrower(fn, d.jmp.arg, p.cls) or
            not _isw1(fn, d.jmp.arg)
    ):
        return R

    s: list[Blk | None] = [None, None]
    for n in range(2):
        for c in range(2):
            if req(p.arg[n], con01[c]):
                s[c] = p.blk[n]

    # if s1 ends with a jnz on either b or s2; the inference below is wrong without the jump type checks
    if (
            d.s1 is s[1] and
            d.s2 is s[0] and
            nn(d.s1).jmp.type == J.jmp and
            nn(d.s2).jmp.type == J.jmp
    ):
        return d.jmp.arg

    return R
