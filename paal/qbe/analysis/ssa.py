"""
Use-list filling and SSA construction - the translation of qbe's ``ssa.c``.

``fill_use`` also stamps each instruction's per-block index into ``Ins.iid``, this port's stand-in for C pointer
order between instructions of one block (used by ssacheck, mem.coalesce, and gcm).
"""
import array

from ...utils import dataclasses as dc
from ..ir.check import check
from ..ir.check import die
from ..ir.check import err
from ..ir.check import nn
from ..ir.dump import IrDumper
from ..ir.ops import NOP
from ..ir.ops import O
from ..ir.ops import is_ext
from ..ir.ops import is_load
from ..ir.ops import is_parbh
from ..ir.types import KW
from ..ir.types import KX
from ..ir.types import RTMP
from ..ir.types import TMP
from ..ir.types import TMP0
from ..ir.types import TMP_LIMIT
from ..ir.types import UINS
from ..ir.types import UINS_TAG
from ..ir.types import UJMP
from ..ir.types import UJMP_TAG
from ..ir.types import UNDEF
from ..ir.types import UPHI
from ..ir.types import UPHI_TAG
from ..ir.types import USE_BID_MASK
from ..ir.types import USE_TY_SHIFT
from ..ir.types import WFULL
from ..ir.types import WSB
from ..ir.types import WSW
from ..ir.types import WUB
from ..ir.types import WUW
from ..ir.types import Blk
from ..ir.types import Fn
from ..ir.types import Ins
from ..ir.types import Phi
from ..ir.types import R
from ..ir.types import Ref
from ..ir.types import Target
from ..ir.types import Tmp
from ..ir.types import ref_type
from ..ir.types import ref_val
from ..ir.types import req
from ..ir.types import rsval
from ..ir.types import rtype
from ..ir.util import clsmerge
from ..ir.util import is_cmp
from ..ir.util import new_tmp
from ..ir.util import phicls
from .cfg import dom
from .cfg import dom_spans
from .cfg import fill_dom
from .cfg import fill_fron
from .cfg import new_phi
from .cfg import sdom
from .cfg import uniq_blks
from .live import fill_live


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
        if not 0 < to < TMP_LIMIT:
            check(False)
            return
        tp = to
        tm = tmp[tp]
        tm.bid = bid
        tm.ndef += 1
        tm.cls = p.cls
        if tm.phi:
            tp = phicls(tp, tmp)

        for pa in p.arg:
            if 0 < pa < TMP_LIMIT:
                t = pa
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
    tmp0 = TMP0
    tmp_lim = TMP_LIMIT
    has_phi = False
    b = start
    while b is not None:
        if b.phi is not None:
            has_phi = True
        bid = b.id
        ins = b.ins
        for idx, i in enumerate(ins):
            i.iid = idx
            a = i.to
            if a >= tmp_lim or a < 0:  # check(rtype(i.to) == RTMP), for any but the null ref
                check(False)
                return has_phi
            if a != 0:
                tm = tmp[a]
                icls = i.cls
                tm.width = widths[i.op + (nop if icls == kw else 0)]
                tm.def_ = i
                tm.bid = bid
                tm.ndef += 1
                tm.cls = icls

            if i.op == ocoldmap and cold_sites:
                for vr in cold_sites[rsval(i.arg0)].vals:
                    if tmp0 <= vr < tmp_lim:
                        tmp[vr].nuse += 1
                continue

            a = i.arg0
            if tmp0 <= a < tmp_lim:
                tmp[a].nuse += 1

            a = i.arg1
            if tmp0 <= a < tmp_lim:
                tmp[a].nuse += 1

        a = b.jmp.arg
        if tmp0 <= a < tmp_lim:
            tmp[a].nuse += 1
        b = b.link
    return has_phi


def _scatter_use_phi(
        b: Blk,
        tmp: list[Tmp],
        use_tag: array.array[int],
        use_obj: list[Ins | Phi | None],
) -> None:
    tag = UPHI_TAG | b.id
    tmp0 = TMP0
    tmp_lim = TMP_LIMIT
    p = b.phi
    while p is not None:
        for pa in p.arg:
            if tmp0 <= pa < tmp_lim:
                tm_a = tmp[pa]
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
    tmp0 = TMP0
    tmp_lim = TMP_LIMIT
    b = start
    while b is not None:
        bid = b.id
        tag_ins = UINS_TAG | bid
        for i in b.ins:
            if i.op == ocoldmap and cold_sites:
                for vr in cold_sites[rsval(i.arg0)].vals:
                    if tmp0 <= vr < tmp_lim:
                        tm = tmp[vr]
                        c = tm.nuse
                        tm.nuse = c + 1
                        pos = tm.use_off + c
                        use_tag[pos] = tag_ins
                        use_obj[pos] = i
                continue

            a = i.arg0
            if tmp0 <= a < tmp_lim:
                tm = tmp[a]
                c = tm.nuse
                tm.nuse = c + 1
                pos = tm.use_off + c
                use_tag[pos] = tag_ins
                use_obj[pos] = i

            a = i.arg1
            if tmp0 <= a < tmp_lim:
                tm = tmp[a]
                c = tm.nuse
                tm.nuse = c + 1
                pos = tm.use_off + c
                use_tag[pos] = tag_ins
                use_obj[pos] = i

        a = b.jmp.arg
        if tmp0 <= a < tmp_lim:
            tm = tmp[a]
            c = tm.nuse
            tm.nuse = c + 1
            pos = tm.use_off + c
            use_tag[pos] = UJMP_TAG | bid
            use_obj[pos] = None
        b = b.link


def count_use(fn: Fn) -> bool:
    """Refresh definitions, widths, phi classes and counts without building use lists. Return whether there are phis."""

    tmp = fn.tmp
    ntmp = len(tmp)

    fn.use_len = 0
    for t in range(TMP0, ntmp):
        tm = tmp[t]
        tm.use_off = -1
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

    return has_phi


def fill_use(fn: Fn) -> None:
    """Refresh counts and build flat use lists, leaving .visit fields alone."""

    scatter_use(fn, count_use(fn))


def scatter_use(fn: Fn, has_phi: bool) -> None:
    """Build the use lists from count_use on the same, unchanged function."""

    tmp = fn.tmp
    ntmp = len(tmp)
    start = fn.start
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


def _refindex(t: int, fn: Fn) -> Ref:
    return new_tmp(fn.tmp[t].name, fn.tmp[t].cls, fn)


def _defblks(
        fn: Fn,
        only: set[int] | frozenset[int] | None = None,
) -> tuple[dict[int, list[Blk]], dict[int, set[int]]]:
    """The blocks defining each temporary in `b.ins` (layout order) and via `b.phi` (block-id sets)."""

    defblks: dict[int, list[Blk]] = {}
    phi_defids: dict[int, set[int]] = {}
    b = fn.start
    while b is not None:
        p = b.phi
        while p is not None:
            to = p.to
            if ref_type(to) == RTMP:
                t = ref_val(to)
                if t >= TMP0 and (only is None or t in only):
                    ps = phi_defids.get(t)
                    if ps is None:
                        phi_defids[t] = {b.id}
                    else:
                        ps.add(b.id)
            p = p.link
        for i in b.ins:
            to = i.to
            if ref_type(to) == RTMP:
                t = ref_val(to)
                if t >= TMP0 and (only is None or t in only):
                    bs = defblks.get(t)
                    if bs is None:
                        defblks[t] = [b]
                    elif bs[-1] is not b:
                        bs.append(b)
        b = b.link

    return defblks, phi_defids


def _single_tmp_live(
        fn: Fn,
        t: int,
        def_blks: list[Blk],
        phi_def_ids: set[int] | frozenset[int] = frozenset(),
) -> tuple[set[int], set[int]]:
    """
    Exact per-temporary `(live_in_ids, live_out_ids)` via backward CFG DFS from uses, stopping at defining blocks.
    Avoids running a full-function bitset `fill_live` over tens of thousands of already-SSA temporaries when only a
    handful of promoted temporaries need phi insertion.
    """

    tm = fn.tmp[t]
    rpo = fn.rpo
    use_tag = fn.use_tag
    use_obj = fn.use_obj
    def_ids = {b.id for b in def_blks}
    live_in: set[int] = set()
    live_out: set[int] = set()
    wl: list[Blk] = []
    seen_use_blks: set[int] = set()
    cold_sites = fn.cold_sites
    ocoldmap = int(O.coldmap)

    uoff = tm.use_off
    for uidx in range(uoff, uoff + tm.nuse):
        tag = use_tag[uidx]
        ty = tag >> USE_TY_SHIFT
        if ty == UPHI:
            phi = use_obj[uidx]
            if not isinstance(phi, Phi):
                continue
            for a in range(phi.narg):
                pa = phi.arg[a]
                if ref_type(pa) == RTMP and ref_val(pa) == t:
                    pb = phi.blk[a]
                    pbid = pb.id
                    if pbid not in live_out:
                        live_out.add(pbid)
                        if pbid not in def_ids and pbid not in live_in:
                            live_in.add(pbid)
                            if pbid not in phi_def_ids:
                                wl.append(pb)
            continue

        bid = tag & USE_BID_MASK
        if bid in seen_use_blks or bid in live_in:
            continue
        seen_use_blks.add(bid)
        ub = rpo[bid]
        if bid not in def_ids:
            live_in.add(bid)
            if bid not in phi_def_ids:
                wl.append(ub)
            continue

        # Block both defines and uses `t`: upward-exposed iff a use precedes the first def in `ub.ins`.
        for i in ub.ins:
            if i.op == ocoldmap and cold_sites:
                for vr in cold_sites[rsval(i.arg0)].vals:
                    if ref_type(vr) == RTMP and ref_val(vr) == t:
                        live_in.add(bid)
                        if bid not in phi_def_ids:
                            wl.append(ub)
                        break
                else:
                    if ref_type(i.to) == RTMP and ref_val(i.to) == t:
                        break
                    continue
                break
            a0 = i.arg0
            if ref_type(a0) == RTMP and ref_val(a0) == t:
                live_in.add(bid)
                if bid not in phi_def_ids:
                    wl.append(ub)
                break
            a1 = i.arg1
            if ref_type(a1) == RTMP and ref_val(a1) == t:
                live_in.add(bid)
                if bid not in phi_def_ids:
                    wl.append(ub)
                break
            to = i.to
            if ref_type(to) == RTMP and ref_val(to) == t:
                break

    while wl:
        b = wl.pop()
        for p in b.pred:
            pbid = p.id
            if pbid not in live_out:
                live_out.add(pbid)
                if pbid not in def_ids and pbid not in live_in:
                    live_in.add(pbid)
                    if pbid not in phi_def_ids:
                        wl.append(p)

    return live_in, live_out


def _phiins(fn: Fn, target: Target, *, ssa_input: bool = False) -> None:
    tmp = fn.tmp
    rpo = fn.rpo
    use_tag = fn.use_tag
    start_id = nn(fn.start).id

    cands: list[int] = []
    for t in range(TMP0, fn.ntmp):
        tm = tmp[t]
        tm.visit = 0
        if tm.phi != 0 or tm.def_ is None:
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

            if defb == start_id:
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

        cands.append(t)

    if not cands:
        return

    fill_fron(fn)
    use_per_tmp_live = len(cands) <= 128
    if not use_per_tmp_live:
        fill_live(fn, target)
    defblks, phi_defids = _defblks(fn, set(cands))
    b_clr = fn.start
    while b_clr is not None:
        b_clr.visit = 0
        b_clr = b_clr.link

    counted: list[Blk] = []
    u: set[int] = set()  # the ids of the blocks on stk
    for t in cands:
        tm = tmp[t]
        if counted:
            for b in counted:
                b.visit = 0
            counted.clear()

        t_defblks = defblks.get(t, ())
        live_in: set[int] | None
        live_out: set[int] | None
        if use_per_tmp_live:
            live_in, live_out = _single_tmp_live(fn, t, list(t_defblks), phi_defids.get(t, frozenset()))
        else:
            live_in = None
            live_out = None

        k = KX
        stk: list[Blk] = []
        for b in t_defblks:
            r: Ref | None = None
            is_out = (b.id in live_out) if live_out is not None else b.out.has(t)
            for i in b.ins:
                if r is not None:
                    # A block-local definition is renamed here and never reaches _renblk1. Rename its
                    # observed values before processing a possible new definition at this same site.
                    if i.op == O.coldmap:
                        vals = fn.cold_sites[rsval(i.arg0)].vals
                        for vi, vr in enumerate(vals):
                            if vr == t:
                                vals[vi] = r
                    if i.arg0 == t:
                        i.arg0 = r
                    if i.arg1 == t:
                        i.arg1 = r

                if i.to == t:
                    if not is_out:
                        r = _refindex(t, fn)
                        i.to = r
                    else:
                        if b.id not in u:
                            u.add(b.id)
                            stk.append(b)

                        k, bad = clsmerge(k, i.cls)
                        if bad:
                            die('invalid input')

            if r is not None and b.jmp.arg == t:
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
                        is_in = (fb.id in live_in) if live_in is not None else fb.in_.has(t)
                        if is_in:
                            fb.phi = new_phi(fn, cls=k, to=TMP(t), link=fb.phi)
                            if fb.id not in defs and fb.id not in u:
                                u.add(fb.id)
                                stk.append(fb)


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True)
class _Name:
    r: Ref
    b: Blk = dc.field() | dc.field_options(repr_fn='short')
    up: _Name | None = dc.field(default=None) | dc.field_options(repr_fn='short')


def _rendef(r: Ref, b: Blk, stk: list[_Name | None], fn: Fn) -> Ref:
    t = ref_val(r)
    if req(r, R) or not fn.tmp[t].visit:
        return r
    r1 = _refindex(t, fn)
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


def _renblk1(b: Blk, stk: list[_Name | None], fn: Fn) -> None:
    p = b.phi
    while p is not None:
        p.to = _rendef(p.to, b, stk, fn)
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
            i.to = _rendef(i.to, b, stk, fn)
            continue

        a0 = i.arg0
        t = ref_val(a0)
        if rtype(a0) == RTMP and fn.tmp[t].visit:
            i.arg0 = _getstk(t, b, stk)
        a1 = i.arg1
        t = ref_val(a1)
        if rtype(a1) == RTMP and fn.tmp[t].visit:
            i.arg1 = _getstk(t, b, stk)

        i.to = _rendef(i.to, b, stk, fn)

    t = ref_val(b.jmp.arg)
    if rtype(b.jmp.arg) == RTMP and fn.tmp[t].visit:
        b.jmp.arg = _getstk(t, b, stk)
    succ = uniq_blks(b.targets) if b.targets is not None else [b.s1, None if b.s2 is b.s1 else b.s2]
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


def _renblk(b: Blk, stk: list[_Name | None], fn: Fn) -> None:
    # qbe's recursion down the dominator tree, as a loop (cfg._porec says why): each block renamed before the blocks
    # it dominates, those in their order - nothing is undone on the way back up (_getstk looks past the names of
    # blocks that do not dominate), so there is no way back up to keep
    todo = [b]
    while todo:
        b = todo.pop()
        _renblk1(b, stk, fn)
        at = len(todo)
        s1 = b.dom
        while s1 is not None:
            todo.insert(at, s1)  # (the first of them on top: the next one renamed)
            s1 = s1.dlink


def ssa(
        fn: Fn,
        target: Target,
        *,
        ssa_input: bool = False,
        dumper: IrDumper | None = None,
) -> bool:
    """Require rpo and use."""

    nt = fn.ntmp
    fill_dom(fn)
    debug_ssa = dumper is not None and dumper.flags.ssa
    if debug_ssa:
        out = nn(dumper).out
        out.write('\n> Dominators:\n')
        b1 = fn.start
        while b1 is not None:
            if b1.dom is not None:
                out.write(f'{b1.name:>10}:')
                db: Blk | None = b1.dom
                while db is not None:
                    out.write(f' {db.name}')
                    db = db.dlink

                out.write('\n')
            b1 = b1.link

    _phiins(fn, target, ssa_input=ssa_input)

    # _renblk renames the temporaries _phiins left a visit mark on, and tests every reference in the function to find
    # them: with no mark on any temporary - the usual case for code that came in SSA form - it has nothing to do
    renamed = False
    for t_vis in fn.tmp:
        if t_vis.visit:
            renamed = True
            break
    if renamed:
        _renblk(nn(fn.start), [None] * nt, fn)
    if debug_ssa:
        nn(dumper).print_fn(fn, '\n> After SSA construction:\n')

    return renamed or fn.ntmp != nt


def _phicheck(p: Phi, b: Blk, t: Ref) -> bool:
    for n in range(p.narg):
        if req(p.arg[n], t):
            b1 = p.blk[n]
            if b1 is not b and not sdom(b, b1):
                return True

    return False


def _usecheck(fn: Fn, t: Tmp, b: Blk, r: Ref, i: Ins | None) -> None:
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
                _ssa_err(t, bu)

        elif bu is b:
            if i is not None and ty == UINS and nn(use_obj[uidx]).iid <= i.iid:  # type: ignore[union-attr]
                _ssa_err(t, bu)

        elif not sdom(b, bu):
            _ssa_err(t, bu)


def ssacheck(fn: Fn) -> None:
    """Require use and ssa."""

    tmp = fn.tmp
    rpo = fn.rpo
    use_tag = fn.use_tag
    use_obj = fn.use_obj
    for t in tmp[TMP0:]:
        if t.ndef > 1:
            err(f'ssa temporary %{t.name} defined more than once')

        if t.nuse > 0 and t.ndef == 0:
            bu = rpo[use_tag[t.use_off] & USE_BID_MASK]
            _ssa_err(t, bu)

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
            _usecheck(fn, tmp[ref_val(r)], b, r, None)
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
                _usecheck(fn, t, b, r, i)
                continue

            iid = i.iid
            for uidx in range(uoff, uoff + nuse):
                tag = use_tag[uidx]
                ubid = tag & USE_BID_MASK
                fu = first[ubid]
                ty = tag >> USE_TY_SHIFT
                if ty == UPHI:
                    if _phicheck(nn(use_obj[uidx]), b, r):  # type: ignore[arg-type]
                        _ssa_err(t, rpo[ubid])

                elif fu == lo:  # in b
                    if ty == UINS and nn(use_obj[uidx]).iid <= iid:  # type: ignore[union-attr]
                        _ssa_err(t, rpo[ubid])

                elif not lo < fu <= hi:
                    _ssa_err(t, rpo[ubid])
        b = b.link


def _ssa_err(t: Tmp, bu: Blk) -> None:
    if t.visit:
        die(f'%{t.name} violates ssa invariant')
    else:
        err(f'ssa temporary %{t.name} is used undefined in @{bu.name}')
