"""
Use-list filling and SSA construction — the translation of qbe's ``ssa.c``.

``fill_use`` also stamps each instruction's per-block index into ``Ins.iid``, this port's stand-in for C pointer
order between instructions of one block (used by ssacheck, mem.coalesce, and gcm).
"""
import array
import sys

from ..utils import dataclasses as dc
from . import dump
from .cfg import dom
from .cfg import dom_spans
from .cfg import fill_dom
from .cfg import fill_fron
from .cfg import new_phi
from .cfg import sdom
from .check import check
from .check import die
from .check import err
from .check import nn
from .live import fill_live
from .ops import NOP
from .ops import O
from .ops import is_ext
from .ops import is_load
from .ops import is_parbh
from .types import KW
from .types import KX
from .types import RTMP
from .types import TMP
from .types import TMP0
from .types import UINS
from .types import UINS_TAG
from .types import UJMP
from .types import UJMP_TAG
from .types import UNDEF
from .types import UPHI
from .types import UPHI_TAG
from .types import USE_BID_MASK
from .types import USE_TY_SHIFT
from .types import WFULL
from .types import WSB
from .types import WSW
from .types import WUB
from .types import WUW
from .types import Blk
from .types import Fn
from .types import Ins
from .types import Phi
from .types import R
from .types import Ref
from .types import Tmp
from .types import ref_type
from .types import ref_val
from .types import req
from .types import rsval
from .types import rtype
from .util import Context
from .util import clsmerge
from .util import is_cmp
from .util import new_tmp
from .util import phicls


##


def add_use(
        fn: Fn,
        tmp: Tmp,
        ty: int,
        b: Blk,
        *,
        ins: Ins | None = None,
        phi: Phi | None = None,
) -> None:
    off = tmp.use_off
    if off < 0:
        return
    if ty == UPHI:
        obj: Ins | Phi | None = nn(phi)
    elif ty == UINS:
        obj = nn(ins)
    elif ty == UJMP:
        obj = None
    else:
        die('unreachable')

    n = tmp.nuse
    cap = tmp.use_cap
    use_tag = fn.use_tag
    use_obj = fn.use_obj
    tag = (ty << USE_TY_SHIFT) | b.id
    if n < cap:
        idx = off + n
        use_tag[idx] = tag
        use_obj[idx] = obj
        tmp.nuse = n + 1
        return

    if n != cap:
        check(False)
    new_off = fn.use_len
    new_cap = n * 2 if n >= 2 else 4
    need = new_off + new_cap
    cur = len(use_tag)
    if need > cur:
        grow = cur * 2 + 16
        if grow < need:
            grow = need
        pad = grow - cur
        use_tag.frombytes(bytes(pad * 4))
        use_obj.extend([None] * pad)
    for k in range(n):
        use_tag[new_off + k] = use_tag[off + k]
        use_obj[new_off + k] = use_obj[off + k]
    use_tag[new_off + n] = tag
    use_obj[new_off + n] = obj
    tmp.use_off = new_off
    tmp.use_cap = new_cap
    tmp.nuse = n + 1
    fn.use_len = need


def _op_width(op: int) -> int:
    w = WFULL
    if is_parbh(op):
        w = WSB + (op - O.parsb)
    if is_load(op) and op != O.load:
        w = WSB + (op - O.loadsb)
    if is_ext(op):
        w = WSB + (op - O.extsb)
    if is_cmp(op)[0]:
        w = WUB
    return w


# Tmp.width by the op defining the temporary: flat table indexed by `op` for non-Kw classes and `op + NOP` for Kw
# (where a word is the full width), so `fill_use` uses a single branchless tuple subscript site.
_WIDTHS = tuple(_op_width(op) for op in range(NOP))
_WIDTHS_KW = tuple(WFULL if w in (WSW, WUW) else w for w in _WIDTHS)
_WIDTHS_FLAT = _WIDTHS + _WIDTHS_KW


def _count_use_phi(b: Blk, tmp: list[Tmp]) -> None:
    bid = b.id
    p = b.phi
    while p is not None:
        to = p.to
        if ref_type(to) != RTMP or ref_val(to) == 0:  # check(rtype(p.to) == RTMP)
            check(False)
            return
        tp = ref_val(to)
        tm = tmp[tp]
        tm.bid = bid
        tm.ndef += 1
        tm.cls = p.cls
        if tm.phi:
            tp = phicls(tp, tmp)

        for pa in p.arg:
            t = ref_val(pa)
            if ref_type(pa) == RTMP and t != 0:  # rtype(pa) == RTMP
                tm_a = tmp[t]
                if t >= TMP0:
                    tm_a.nuse += 1
                if tm_a.phi:
                    t = phicls(t, tmp)
                if t != tp:
                    tmp[t].phi = tp

        p = p.link


def _count_use_ins_all(start: Blk | None, tmp: list[Tmp], cold_sites: list | None = None) -> bool:
    widths = _WIDTHS_FLAT
    nop = NOP
    kw = KW
    ocoldmap = int(O.coldmap)
    has_phi = False
    b = start
    while b is not None:
        if b.phi is not None:
            has_phi = True
        bid = b.id
        ins = b.ins
        for idx in range(len(ins)):
            i = ins[idx]
            i.iid = idx
            a = i.to
            if ref_type(a) != RTMP:  # check(rtype(i.to) == RTMP), for any but the null ref
                check(False)
                return has_phi
            t = ref_val(a)
            if t != 0:
                tm = tmp[t]
                icls = i.cls
                tm.width = widths[i.op + (nop if icls == kw else 0)]
                tm.def_ = i
                tm.bid = bid
                tm.ndef += 1
                tm.cls = icls

            if i.op == ocoldmap and cold_sites:
                for vr in cold_sites[rsval(i.arg0)].vals:
                    if ref_type(vr) == RTMP:
                        vt = ref_val(vr)
                        if vt >= TMP0:
                            tmp[vt].nuse += 1
                continue

            a = i.arg0
            if ref_type(a) == RTMP:
                t = ref_val(a)
                if t >= TMP0:
                    tmp[t].nuse += 1

            a = i.arg1
            if ref_type(a) == RTMP:
                t = ref_val(a)
                if t >= TMP0:
                    tmp[t].nuse += 1

        a = b.jmp.arg
        if ref_type(a) == RTMP:
            t = ref_val(a)
            if t >= TMP0:
                tmp[t].nuse += 1
        b = b.link
    return has_phi


def _scatter_use_phi(
        b: Blk,
        tmp: list[Tmp],
        use_tag: array.array[int],
        use_obj: list[Ins | Phi | None],
) -> None:
    tag = UPHI_TAG | b.id
    p = b.phi
    while p is not None:
        for pa in p.arg:
            if ref_type(pa) == RTMP:
                t = ref_val(pa)
                if t >= TMP0:
                    tm_a = tmp[t]
                    c = tm_a.nuse
                    tm_a.nuse = c + 1
                    pos = tm_a.use_off + c
                    use_tag[pos] = tag
                    use_obj[pos] = p
        p = p.link


def _scatter_use_ins_all(
        start: Blk | None,
        tmp: list[Tmp],
        use_tag: array.array[int],
        use_obj: list[Ins | Phi | None],
        cold_sites: list | None = None,
) -> None:
    ocoldmap = int(O.coldmap)
    b = start
    while b is not None:
        bid = b.id
        ins = b.ins
        tag_ins = UINS_TAG | bid
        for idx in range(len(ins)):
            i = ins[idx]
            if i.op == ocoldmap and cold_sites:
                for vr in cold_sites[rsval(i.arg0)].vals:
                    if ref_type(vr) == RTMP:
                        t = ref_val(vr)
                        if t >= TMP0:
                            tm = tmp[t]
                            c = tm.nuse
                            tm.nuse = c + 1
                            pos = tm.use_off + c
                            use_tag[pos] = tag_ins
                            use_obj[pos] = i
                continue

            a = i.arg0
            if ref_type(a) == RTMP:
                t = ref_val(a)
                if t >= TMP0:
                    tm = tmp[t]
                    c = tm.nuse
                    tm.nuse = c + 1
                    pos = tm.use_off + c
                    use_tag[pos] = tag_ins
                    use_obj[pos] = i

            a = i.arg1
            if ref_type(a) == RTMP:
                t = ref_val(a)
                if t >= TMP0:
                    tm = tmp[t]
                    c = tm.nuse
                    tm.nuse = c + 1
                    pos = tm.use_off + c
                    use_tag[pos] = tag_ins
                    use_obj[pos] = i

        a = b.jmp.arg
        if ref_type(a) == RTMP:
            t = ref_val(a)
            if t >= TMP0:
                tm = tmp[t]
                c = tm.nuse
                tm.nuse = c + 1
                pos = tm.use_off + c
                use_tag[pos] = UJMP_TAG | bid
                use_obj[pos] = None
        b = b.link


def fill_use(fn: Fn) -> None:
    """Fill usage, width, phi, and class information into flat CSR arrays; must not change .visit fields."""

    tmp = fn.tmp
    ntmp = len(tmp)

    for t in range(TMP0, ntmp):
        tm = tmp[t]
        tm.def_ = None
        tm.bid = -1
        tm.ndef = 0
        tm.nuse = 0
        tm.cls = 0
        tm.phi = 0
        tm.width = WFULL

    start = fn.start
    has_phi = _count_use_ins_all(start, tmp, fn.cold_sites or None)
    if has_phi:
        b = start
        while b is not None:
            if b.phi is not None:
                _count_use_phi(b, tmp)
            b = b.link

    off = 0
    for t in range(TMP0, ntmp):
        tm = tmp[t]
        c = tm.nuse
        tm.use_off = off
        tm.use_cap = c
        tm.nuse = 0
        off += c

    use_tag = fn.use_tag
    use_obj = fn.use_obj
    cur = len(use_tag)
    if off > cur:
        pad = off - cur
        use_tag.frombytes(bytes(pad * 4))
        use_obj.extend([None] * pad)
    fn.use_len = off

    if off:
        if has_phi:
            b = start
            while b is not None:
                if b.phi is not None:
                    _scatter_use_phi(b, tmp, use_tag, use_obj)
                b = b.link
        _scatter_use_ins_all(start, tmp, use_tag, use_obj, fn.cold_sites or None)


def _refindex(ctx: Context, t: int, fn: Fn) -> Ref:
    return new_tmp(ctx, fn.tmp[t].name, fn.tmp[t].cls, fn)


def _defblks(fn: Fn) -> dict[int, list[Blk]]:
    """The blocks holding an instruction that defines it, per temporary - in layout order."""

    defblks: dict[int, list[Blk]] = {}
    b = fn.start
    while b is not None:
        for i in b.ins:
            to = i.to
            if ref_type(to) == RTMP and ref_val(to) >= TMP0:
                bs = defblks.get(ref_val(to))
                if bs is None:
                    defblks[ref_val(to)] = [b]

                elif bs[-1] is not b:
                    bs.append(b)
        b = b.link

    return defblks


def _phiins(ctx: Context, fn: Fn) -> None:
    ssa_input = ctx.options['ssa_input']
    tmp = fn.tmp
    rpo = fn.rpo
    use_tag = fn.use_tag

    # qbe walks every instruction of the function for each temporary that gets this far - and each temporary without a
    # definition does, of which a function can have thousands. The walk zeroes every block's visit count and acts on
    # the blocks defining the temporary. Here those blocks come from an index made at the first walk (a walk changes
    # the definitions of its own temporary only), and from the second walk on the only counts to zero are the ones
    # the walk before raised (`counted`).
    defblks: dict[int, list[Blk]] | None = None
    counted: list[Blk] = []
    u: set[int] = set()  # the ids of the blocks on stk
    for t in range(TMP0, fn.ntmp):
        tm = tmp[t]
        tm.visit = 0
        if tm.phi != 0 or tm.ndef == 0:
            continue

        if tm.ndef == 1:
            nuse = tm.nuse
            if nuse == 0:
                continue
            defb = tm.bid
            uoff = tm.use_off
            uend = uoff + nuse

            for uidx in range(uoff, uend):
                if (use_tag[uidx] & USE_BID_MASK) != defb:
                    break
            else:
                continue

            if defb == nn(fn.start).id:
                continue

            # paal extension (opt-in, util.options['ssa_input']): a single definition whose block dominates every use is
            # already SSA - no phi can be needed (the temp cannot be live into any block of its def's dominance
            # frontier). Upstream only recognizes the same-block and start-block cases and otherwise rescans the whole
            # function for this temp, which makes SSA construction quadratic on input that is already SSA.
            if ssa_input:
                def_blk = rpo[defb]
                for uidx in range(uoff, uend):
                    tag = use_tag[uidx]
                    if (tag >> USE_TY_SHIFT) == UPHI or not dom(def_blk, rpo[tag & USE_BID_MASK]):
                        break
                else:
                    continue

        if defblks is None:
            fill_fron(fn)
            fill_live(ctx, fn)
            defblks = _defblks(fn)
            b_clr = fn.start
            while b_clr is not None:
                b_clr.visit = 0
                b_clr = b_clr.link
        else:
            for b in counted:
                b.visit = 0
            counted.clear()

        k = KX
        stk: list[Blk] = []
        for b in defblks.get(t, ()):
            r: Ref | None = None
            for i in b.ins:
                if r is not None:
                    a = i.arg0
                    if ref_type(a) == RTMP and ref_val(a) == t:
                        i.arg0 = r
                    a = i.arg1
                    if ref_type(a) == RTMP and ref_val(a) == t:
                        i.arg1 = r

                to = i.to
                if ref_type(to) == RTMP and ref_val(to) == t:
                    if not b.out.has(t):
                        r = _refindex(ctx, t, fn)
                        i.to = r
                    else:
                        if b.id not in u:
                            u.add(b.id)
                            stk.append(b)

                        k, bad = clsmerge(k, i.cls)
                        if bad:
                            die('invalid input')

            if r is not None:
                a = b.jmp.arg
                if ref_type(a) == RTMP and ref_val(a) == t:
                    b.jmp.arg = r

        defs = frozenset(u)
        while stk:
            tm.visit = t
            b = stk.pop()
            u.discard(b.id)
            if b.fron is not None:
                for fb in b.fron:
                    fb.visit += 1
                    if fb.visit == 1:
                        counted.append(fb)
                        if fb.in_.has(t):
                            fb.phi = new_phi(fn, cls=k, to=TMP(t), link=fb.phi)
                            if fb.id not in defs and fb.id not in u:
                                u.add(fb.id)
                                stk.append(fb)


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True)
class _Name:
    r: Ref
    b: Blk = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    up: _Name | None = dc.field(default=None) | dc.field_options(repr_fn='short')


def _rendef(ctx: Context, r: Ref, b: Blk, stk: list[_Name | None], fn: Fn) -> Ref:
    t = ref_val(r)
    if req(r, R) or not fn.tmp[t].visit:
        return r
    r1 = _refindex(ctx, t, fn)
    fn.tmp[ref_val(r1)].visit = t
    stk[t] = _Name(r1, b, stk[t])
    return r1


def _getstk(t: int, b: Blk, stk: list[_Name | None]) -> Ref:
    n = stk[t]
    while n is not None and not dom(n.b, b):
        n = n.up
    stk[t] = n
    if n is None:
        # uh, oh, warn
        return UNDEF

    return n.r


def _renblk1(ctx: Context, b: Blk, stk: list[_Name | None], fn: Fn) -> None:
    p = b.phi
    while p is not None:
        p.to = _rendef(ctx, p.to, b, stk, fn)
        p = p.link

    for i in b.ins:
        if i.op == O.coldmap:
            site = fn.cold_sites[rsval(i.arg0)]
            svals = site.vals
            for vi in range(len(svals)):
                vr = svals[vi]
                vt = ref_val(vr)
                if rtype(vr) == RTMP and fn.tmp[vt].visit:
                    svals[vi] = _getstk(vt, b, stk)
            i.to = _rendef(ctx, i.to, b, stk, fn)
            continue

        a0 = i.arg0
        t = ref_val(a0)
        if rtype(a0) == RTMP and fn.tmp[t].visit:
            i.arg0 = _getstk(t, b, stk)
        a1 = i.arg1
        t = ref_val(a1)
        if rtype(a1) == RTMP and fn.tmp[t].visit:
            i.arg1 = _getstk(t, b, stk)

        i.to = _rendef(ctx, i.to, b, stk, fn)

    t = ref_val(b.jmp.arg)
    if rtype(b.jmp.arg) == RTMP and fn.tmp[t].visit:
        b.jmp.arg = _getstk(t, b, stk)
    succ = [b.s1, None if b.s2 is b.s1 else b.s2]
    for s in succ:
        if s is None:
            break
        p = s.phi
        while p is not None:
            t = ref_val(p.to)
            t = fn.tmp[t].visit
            if t:
                p.arg.append(_getstk(t, b, stk))
                p.blk.append(b)

            p = p.link


def _renblk(ctx: Context, b: Blk, stk: list[_Name | None], fn: Fn) -> None:
    # qbe's recursion down the dominator tree, as a loop (cfg._porec says why): each block renamed before the blocks
    # it dominates, those in their order - nothing is undone on the way back up (_getstk looks past the names of
    # blocks that do not dominate), so there is no way back up to keep
    todo = [b]
    while todo:
        b = todo.pop()
        _renblk1(ctx, b, stk, fn)
        at = len(todo)
        s1 = b.dom
        while s1 is not None:
            todo.insert(at, s1)  # (the first of them on top: the next one renamed)
            s1 = s1.dlink


def ssa(ctx: Context, fn: Fn) -> bool:
    """Require rpo and use."""

    nt = fn.ntmp
    stk: list[_Name | None] = [None] * nt
    d = ctx.debug['L']
    ctx.debug['L'] = False
    fill_dom(fn)
    if ctx.debug['N']:
        sys.stderr.write('\n> Dominators:\n')
        b1 = fn.start
        while b1 is not None:
            if b1.dom is not None:
                sys.stderr.write(f'{b1.name:>10}:')
                db: Blk | None = b1.dom
                while db is not None:
                    sys.stderr.write(f' {db.name}')
                    db = db.dlink

                sys.stderr.write('\n')
            b1 = b1.link

    _phiins(ctx, fn)

    # _renblk renames the temporaries _phiins left a visit mark on, and tests every reference in the function to find
    # them: with no mark on any temporary - the usual case for code that came in SSA form - it has nothing to do
    renamed = False
    for t_vis in fn.tmp:
        if t_vis.visit:
            renamed = True
            break
    if renamed:
        _renblk(ctx, nn(fn.start), stk, fn)
    ctx.debug['L'] = d
    if ctx.debug['N']:
        sys.stderr.write('\n> After SSA construction:\n')
        dump.print_fn(ctx, fn, sys.stderr)

    return renamed or fn.ntmp != nt


def _phicheck(p: Phi, b: Blk, t: Ref) -> bool:
    for n in range(p.narg):
        if req(p.arg[n], t):
            b1 = p.blk[n]
            if b1 is not b and not sdom(b, b1):
                return True

    return False


def _usecheck(ctx: Context, fn: Fn, t: Tmp, b: Blk, r: Ref, i: Ins | None) -> None:
    """ssacheck's check of each use of one definition: of r (the temporary t), in b, by the instruction i or a phi."""

    use_tag = fn.use_tag
    use_obj = fn.use_obj
    uoff = t.use_off
    for uidx in range(uoff, uoff + t.nuse):
        tag = use_tag[uidx]
        ty = tag >> USE_TY_SHIFT
        bu = fn.rpo[tag & USE_BID_MASK]
        if ty == UPHI:
            if _phicheck(nn(use_obj[uidx]), b, r):  # type: ignore[arg-type]
                _ssa_err(ctx, t, bu)

        elif bu is b:
            if i is not None and ty == UINS and nn(use_obj[uidx]).iid <= i.iid:  # type: ignore[union-attr]
                _ssa_err(ctx, t, bu)

        elif not sdom(b, bu):
            _ssa_err(ctx, t, bu)


def ssacheck(ctx: Context, fn: Fn) -> None:
    """Require use and ssa."""

    tmp = fn.tmp
    rpo = fn.rpo
    use_tag = fn.use_tag
    use_obj = fn.use_obj
    for t in tmp[TMP0:]:
        if t.ndef > 1:
            err(ctx, f'ssa temporary %{t.name} defined more than once')

        if t.nuse > 0 and t.ndef == 0:
            bu = rpo[use_tag[t.use_off] & USE_BID_MASK]
            _ssa_err(ctx, t, bu)

    # Whether the defining block dominates the block of a use is asked of sdom() in qbe, once per use: a walk up the
    # dominator tree from the use, to the root for what the start block defines. For an instruction's result the
    # question is answered here from a numbering of the tree (dom_spans) - the same checks in the same order, as
    # _usecheck spells them. Where the numbering does not stand for sdom(), _usecheck does the work.
    first, last = dom_spans(fn) or ([], [])
    nrpo = len(first)
    b = fn.start
    while b is not None:
        p = b.phi
        while p is not None:
            r = p.to
            _usecheck(ctx, fn, tmp[ref_val(r)], b, r, None)
            p = p.link

        bid = b.id
        numbered = 0 <= bid < nrpo and rpo[bid] is b
        lo = first[bid] if numbered else -1
        hi = last[bid] if numbered else -1
        for i in b.ins:
            r = i.to
            if ref_type(r) != RTMP or ref_val(r) == 0:  # rtype(i.to) != RTMP
                continue
            t = tmp[ref_val(r)]
            nuse = t.nuse
            if nuse == 0:
                continue
            uoff = t.use_off
            if not numbered or uoff < 0:
                _usecheck(ctx, fn, t, b, r, i)
                continue

            iid = i.iid
            for uidx in range(uoff, uoff + nuse):
                tag = use_tag[uidx]
                ubid = tag & USE_BID_MASK
                fu = first[ubid]
                ty = tag >> USE_TY_SHIFT
                if ty == UPHI:
                    if _phicheck(nn(use_obj[uidx]), b, r):  # type: ignore[arg-type]
                        _ssa_err(ctx, t, rpo[ubid])

                elif fu == lo:  # in b
                    if ty == UINS and nn(use_obj[uidx]).iid <= iid:  # type: ignore[union-attr]
                        _ssa_err(ctx, t, rpo[ubid])

                elif not lo < fu <= hi:
                    _ssa_err(ctx, t, rpo[ubid])
        b = b.link


def _ssa_err(ctx: Context, t: Tmp, bu: Blk) -> None:
    if t.visit:
        die(f'%{t.name} violates ssa invariant')
    else:
        err(ctx, f'ssa temporary %{t.name} is used undefined in @{bu.name}')
