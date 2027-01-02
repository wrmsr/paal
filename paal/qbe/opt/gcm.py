"""
Global code motion - the translation of qbe's ``gcm.c``.

Computes earliest (dominator-legal) and latest (use-legal) blocks per value, places each at the shallowest loop depth in
between, removes unused eliminable instructions, sinks cheap ops to their point of use, and re-schedules instructions
within blocks (dfs over the in-block dependencies, honoring igroup runs).
"""
import typing as ta

from ..analysis.cfg import dom
from ..analysis.cfg import fill_depth
from ..analysis.cfg import fill_loop
from ..analysis.ssa import count_use
from ..ir.check import check
from ..ir.check import die
from ..ir.check import nn
from ..ir.dump import IrDumper
from ..ir.insbuf import InsBuf
from ..ir.insbuf import emiti
from ..ir.ops import NOP
from ..ir.ops import O
from ..ir.ops import is_alloc
from ..ir.ops import is_load
from ..ir.ops import is_store
from ..ir.ops import is_vload
from ..ir.ops import is_vstore
from ..ir.ops import optab
from ..ir.types import RTMP
from ..ir.types import UINS
from ..ir.types import UJMP
from ..ir.types import UPHI
from ..ir.types import USE_BID_MASK
from ..ir.types import USE_TY_SHIFT
from ..ir.types import Blk
from ..ir.types import Fn
from ..ir.types import Ins
from ..ir.types import Phi
from ..ir.types import R
from ..ir.types import Ref
from ..ir.types import Tmp
from ..ir.types import kbase
from ..ir.types import ref_type
from ..ir.types import ref_val
from ..ir.types import req
from ..ir.types import rsval
from ..ir.types import rtype
from ..ir.util import GROUPED
from ..ir.util import ISCMP
from ..ir.util import add_ins
from ..ir.util import igroup
from ..ir.util import new_tmp
from ..ir.util import nopify


##


NOBID = -1


# Per op: 1 for one that is pinned to its place, 2 for a division - pinned when it is an integer one (it can trap).
PIN: ta.Sequence[int] = tuple(
    1 if optab[op].pinned else
    2 if op in (
        O.div,
        O.rem,
        O.udiv,
        O.urem,
    ) else
    0
    for op in range(NOP)
)

# Per op, likewise: a pinned instruction that can be eliminated if unused.
_ELIM: ta.Sequence[int] = tuple(
    1 if is_load(op) or is_vload(op) or is_alloc(op) else
    2 if op in (
        O.div,
        O.rem,
        O.udiv,
        O.urem,
    ) else
    0
    for op in range(NOP)
)

# Per op: the argument that is an address _sink looks at (a load's first, a store's second), or -1.
_ADDRARG: ta.Sequence[int] = tuple(
    0 if is_load(op) or is_vload(op) else
    1 if is_store(op) or is_vstore(op) else
    -1
    for op in range(NOP)
)

_CHEAP: ta.Sequence[bool] = tuple(
    op in (
        O.neg,
        O.add,
        O.sub,
        O.mul,
        O.and_,
        O.or_,
        O.xor,
        O.sar,
        O.shr,
        O.shl,
    ) or ISCMP[op][0]
    for op in range(NOP)
)

_ONOP = int(O.nop)


def pinned(i: Ins) -> bool:
    p = PIN[i.op]
    return p == 1 or (p == 2 and i.cls >> 1 == 0)


def _canelim(i: Ins) -> bool:
    """Pinned ins that can be eliminated if unused."""

    p = _ELIM[i.op]
    return p == 1 or (p == 2 and i.cls >> 1 == 0)


class _Gcm:
    def __init__(
            self,
            buf: InsBuf,
            *,
            dumper: IrDumper | None = None,
            check_abort: ta.Callable[[], None] | None = None,
    ) -> None:
        super().__init__()

        self._buf = buf
        self._dumper = dumper
        self._check_abort = check_abort

    def _schedearly(self, fn: Fn, r: Ref) -> int:
        if ref_type(r) != RTMP or ref_val(r) == 0:
            return 0

        tmp = fn.tmp
        t0 = tmp[ref_val(r)]
        if t0.gcmbid != NOBID:
            return t0.gcmbid

        rpo = fn.rpo
        d0 = t0.def_
        if d0 is None:
            # phis do not move
            t0.gcmbid = t0.bid
            return t0.gcmbid

        b0 = rpo[t0.bid]
        if not 0 <= d0.iid < len(b0.ins):
            check(False)
        t0.gcmbid = 0  # mark as visiting

        # Explicit DFS frames: (tmp, blk, def_ins, phase 0=arg0/1=arg1/2=done, b0_bid).
        stk_t: list[Tmp] = [t0]
        stk_b: list[Blk] = [b0]
        stk_d: list[Ins] = [d0]
        stk_ph: list[int] = [0]
        stk_b0: list[int] = [0]

        while stk_t:
            ph = stk_ph[-1]
            d = stk_d[-1]
            if ph == 0:
                cr = d.arg0
                stk_ph[-1] = 1
            elif ph == 1:
                cr = d.arg1
                stk_ph[-1] = 2
            else:
                cur_t = stk_t.pop()
                cur_b = stk_b.pop()
                cur_d = stk_d.pop()
                stk_ph.pop()
                eb = stk_b0.pop()
                res = cur_b.id if pinned(cur_d) else eb
                cur_t.gcmbid = res
                if not stk_t:
                    return res
                pph = stk_ph[-1]
                check(res != NOBID)
                if pph == 1:
                    stk_b0[-1] = res
                else:
                    pb0 = stk_b0[-1]
                    if rpo[pb0].depth < rpo[res].depth:
                        check(dom(rpo[pb0], rpo[res]))
                        stk_b0[-1] = res
                continue

            if ref_type(cr) != RTMP or ref_val(cr) == 0:
                cres = 0
            else:
                ct = tmp[ref_val(cr)]
                if ct.gcmbid != NOBID:
                    cres = ct.gcmbid
                elif ct.def_ is None:
                    ct.gcmbid = ct.bid
                    cres = ct.gcmbid
                else:
                    cd = ct.def_
                    cb = rpo[ct.bid]
                    if not 0 <= cd.iid < len(cb.ins):
                        check(False)
                    ct.gcmbid = 0  # mark as visiting
                    stk_t.append(ct)
                    stk_b.append(cb)
                    stk_d.append(cd)
                    stk_ph.append(0)
                    stk_b0.append(0)
                    continue

            check(cres != NOBID)
            if ph == 0:
                stk_b0[-1] = cres
            else:
                pb0 = stk_b0[-1]
                if rpo[pb0].depth < rpo[cres].depth:
                    check(dom(rpo[pb0], rpo[cres]))
                    stk_b0[-1] = cres

        return die('unreachable')

    def _earlyblk(self, fn: Fn, bid: int) -> None:
        tmp = fn.tmp
        early = self._schedearly
        b = fn.rpo[bid]
        p = b.phi
        while p is not None:
            for r in p.arg:
                early(fn, r)
            p = p.link

        for i in b.ins:
            if i.op == O.coldmap:
                for vr in fn.cold_sites[rsval(i.arg0)].vals:
                    if ref_type(vr) == RTMP and ref_val(vr) != 0 and tmp[ref_val(vr)].gcmbid == NOBID:
                        early(fn, vr)
                continue
            pin = PIN[i.op]
            if pin == 1 or (pin == 2 and i.cls >> 1 == 0):
                # (_schedearly has nothing to do for most: no temporary, or one it has placed)
                r, r1 = i.arg0, i.arg1
                if ref_type(r) == RTMP and ref_val(r) != 0 and tmp[ref_val(r)].gcmbid == NOBID:
                    early(fn, r)
                if ref_type(r1) == RTMP and ref_val(r1) != 0 and tmp[ref_val(r1)].gcmbid == NOBID:
                    early(fn, r1)

        early(fn, b.jmp.arg)

    def _lcabid(self, fn: Fn, bid1: int, bid2: int) -> int:
        """Least common ancestor in dom tree."""

        if bid1 == NOBID:
            return bid2
        if bid2 in (NOBID, bid1):
            return bid1

        # (cfg.lca, in place: each step is to a block's dominator, which every block this far down has)
        b1: ta.Any = fn.rpo[bid1]
        b2: ta.Any = fn.rpo[bid2]
        d1 = b1.depth
        d2 = b2.depth
        while d1 > d2:
            b1 = b1.idom
            d1 -= 1

        while d2 > d1:
            b2 = b2.idom
            d2 -= 1

        while b1 is not b2:
            b1 = b1.idom
            b2 = b2.idom

        return b1.id

    def _bestbid(self, fn: Fn, earlybid: int, latebid: int) -> int:
        if latebid == NOBID:
            return NOBID  # unused

        check(earlybid != NOBID)

        earlyb = fn.rpo[earlybid]
        curb = fn.rpo[latebid]
        bestb = curb
        check(dom(earlyb, curb))

        while curb is not earlyb:
            curb = nn(curb.idom)
            if bestb.name.endswith('.cold') and not curb.name.endswith('.cold'):
                continue
            if curb.loop < bestb.loop:
                bestb = curb

        return bestb.id

    def _schedlate(self, fn: Fn, r: Ref) -> int:
        """Return lca bid of ref uses (iterative postorder DFS to stay safe under default recursion limits)."""

        if ref_type(r) != RTMP or ref_val(r) == 0:
            return NOBID

        tmp = fn.tmp
        t0 = tmp[ref_val(r)]
        if t0.visit:
            return t0.gcmbid

        t0.visit = 1
        early0 = t0.gcmbid
        if early0 == NOBID:
            return NOBID  # not used

        # reuse gcmbid for late bid
        t0.gcmbid = t0.bid

        rpo = fn.rpo
        nblk = fn.nblk
        use_tag = fn.use_tag
        use_obj = fn.use_obj

        # Explicit DFS frames as parallel stacks (zero per-frame wrapper allocations).
        stk_r: list[Ref] = [r]
        stk_t: list[Tmp] = [t0]
        stk_early: list[int] = [early0]
        stk_late: list[int] = [NOBID]
        stk_uidx: list[int] = [t0.use_off]
        stk_uend: list[int] = [t0.use_off + t0.nuse]
        stk_pins: list[Ins | None] = [None]
        stk_pbid: list[int] = [NOBID]

        while stk_t:
            cur_r = stk_r[-1]
            cur_t = stk_t[-1]
            uidx = stk_uidx[-1]
            uend = stk_uend[-1]
            latebid = stk_late[-1]

            pushed = False
            while uidx < uend:
                tag = use_tag[uidx]
                ubid = tag & USE_BID_MASK
                if ubid >= nblk:
                    check(False)
                b = rpo[ubid]
                ut = tag >> USE_TY_SHIFT
                if ut == UINS:
                    ins = ta.cast(Ins, nn(use_obj[uidx]))
                    if not 0 <= ins.iid < len(b.ins):
                        check(False)
                    if ins.op != O.coldmap and ins.arg0 != cur_r and ins.arg1 != cur_r:
                        check(False)

                    cr = ins.to
                    if ref_type(cr) == RTMP and ref_val(cr) != 0:
                        ct = tmp[ref_val(cr)]
                        if not ct.visit:
                            ct.visit = 1
                            cearly = ct.gcmbid
                            if cearly == NOBID:
                                ins_lb = NOBID
                            else:
                                ct.gcmbid = ct.bid
                                stk_late[-1] = latebid
                                stk_uidx[-1] = uidx
                                stk_pins[-1] = ins
                                stk_pbid[-1] = b.id
                                stk_r.append(cr)
                                stk_t.append(ct)
                                stk_early.append(cearly)
                                stk_late.append(NOBID)
                                stk_uidx.append(ct.use_off)
                                stk_uend.append(ct.use_off + ct.nuse)
                                stk_pins.append(None)
                                stk_pbid.append(NOBID)
                                pushed = True
                                break
                        else:
                            ins_lb = ct.gcmbid
                    else:
                        ins_lb = NOBID

                    if ins.op == O.coldmap:
                        uselatebid = b.id
                    else:
                        pin = PIN[ins.op]
                        if pin == 1 or (pin == 2 and ins.cls >> 1 == 0):
                            uselatebid = NOBID if (ins_lb == NOBID and _canelim(ins)) else b.id
                        else:
                            uselatebid = ins_lb

                elif ut == UPHI:
                    p = ta.cast(Phi, nn(use_obj[uidx]))
                    if not p.narg:
                        uselatebid = NOBID
                    else:
                        phi_lb = NOBID
                        for n in range(p.narg):
                            if req(p.arg[n], cur_r):
                                phi_lb = self._lcabid(fn, phi_lb, p.blk[n].id)
                        check(phi_lb != NOBID)
                        uselatebid = phi_lb

                elif ut == UJMP:
                    if req(b.jmp.arg, R):
                        uselatebid = NOBID
                    else:
                        check(req(b.jmp.arg, cur_r))
                        uselatebid = b.id

                else:
                    uselatebid = die('unreachable')

                if latebid == NOBID:
                    latebid = uselatebid
                elif uselatebid != latebid:
                    latebid = self._lcabid(fn, latebid, uselatebid)

                uidx += 1

            if pushed:
                continue

            # latebid may be NOBID if the temp is used in fixed instructions that may be eliminated and are themselves
            # unused transitively
            earlybid = stk_early.pop()
            stk_r.pop()
            stk_t.pop()
            stk_late.pop()
            stk_uidx.pop()
            stk_uend.pop()
            stk_pins.pop()
            stk_pbid.pop()

            d = cur_t.def_
            if d is not None and not pinned(d):
                cur_t.gcmbid = self._bestbid(fn, earlybid, latebid)
            # else, keep the early one

            # now, gcmbid is the best bid
            res = cur_t.gcmbid
            if not stk_t:
                return res

            # Resume parent frame from the pending UINS child.
            pins = nn(stk_pins[-1])
            pbid = stk_pbid[-1]
            stk_pins[-1] = None
            if pins.op == O.coldmap:
                uselatebid = pbid
            else:
                pin = PIN[pins.op]
                if pin == 1 or (pin == 2 and pins.cls >> 1 == 0):
                    uselatebid = NOBID if (res == NOBID and _canelim(pins)) else pbid
                else:
                    uselatebid = res

            plate = stk_late[-1]
            if plate == NOBID:
                stk_late[-1] = uselatebid
            elif uselatebid != plate:
                stk_late[-1] = self._lcabid(fn, plate, uselatebid)
            stk_uidx[-1] += 1

        return die('unreachable')

    def _lateblk(self, fn: Fn, bid: int) -> bool:
        b = fn.rpo[bid]
        pruned = False
        prev: Phi | None = None
        p = b.phi
        while p is not None:
            if self._schedlate(fn, p.to) == NOBID:
                p.arg.clear()  # mark unused (narg = 0)
                p.blk.clear()
                pruned = True
                if prev is None:  # remove phi
                    b.phi = p.link
                else:
                    prev.link = p.link
            else:
                prev = p

            p = p.link

        late = self._schedlate
        for i in b.ins:
            pin = PIN[i.op]
            if pin == 1 or (pin == 2 and i.cls >> 1 == 0):
                late(fn, i.to)

        return pruned

    def _addgcmins(self, fn: Fn, vins: list[Ins]) -> None:
        """Append each instruction - itself: the caller gives it up - to the end of its target block."""

        for i in vins:
            check(rtype(i.to) == RTMP)
            t = fn.tmp[ref_val(i.to)]
            b = fn.rpo[t.gcmbid]
            if i.op != _ONOP:
                # The original instruction became a nop. Sinking and scheduling need the new defining
                # instruction and its position, but neither walks the use lists.
                t.def_ = i
                t.bid = b.id
                i.iid = len(b.ins)
                b.ins.append(i)

    def _gcmmove(self, fn: Fn) -> bool:
        """Move live instructions to the end of their target block; use-before-def errors are fixed by _schedblk."""

        vins: list[Ins] = []
        changed = False

        for t in fn.tmp:
            if t.def_ is None:
                continue
            if t.bid == t.gcmbid:
                continue
            i = t.def_
            if pinned(i) and not _canelim(i):
                continue
            check(rtype(i.to) == RTMP)
            check(t is fn.tmp[ref_val(i.to)])
            if t.gcmbid != NOBID:
                add_ins(vins, i)
            else:
                t.def_ = None
                t.bid = -1
                t.ndef = 0
            nopify(i)
            changed = True

        if vins:
            self._addgcmins(fn, vins)
        return changed

    def _schedins(self, fn: Fn, tmp: list[Tmp], b: Blk, done: bytearray, n: int, vins: list[Ins]) -> int:
        """
        Iterative DFS ordering; returns the index past the scheduled group. An instruction that igroup groups with its
        neighbours (GROUPED) is scheduled as qbe does it - a copy goes to vins and the instruction is made a nop, which
        is how igroup sees its group is gone. Any other is scheduled as it is and marked in `done`, which stands for
        the nop it would be.
        """

        ins = b.ins
        bid = b.id
        i0_top = ins[n]

        # Fast path for the common case: non-grouped single instruction whose same-block operands are already scheduled.
        if not GROUPED[i0_top.op]:
            if done[n]:
                return n + 1
            if i0_top.op != O.coldmap:
                r, r1 = i0_top.arg0, i0_top.arg1
                need0 = False
                if ref_type(r) == RTMP and ref_val(r) != 0:
                    t = tmp[ref_val(r)]
                    d = t.def_
                    need0 = t.bid == bid and d is not None and not done[d.iid]
                need1 = False
                if not need0 and ref_type(r1) == RTMP and ref_val(r1) != 0:
                    t = tmp[ref_val(r1)]
                    d = t.def_
                    need1 = t.bid == bid and d is not None and not done[d.iid]
                if not need0 and not need1:
                    done[n] = 1
                    if i0_top.op != _ONOP:
                        vins.append(i0_top)
                    return n + 1
            ret_next = n + 1
        else:
            _, ret_next = igroup(b, n)

        # Parallel stacks for DFS frames: (grouped, lo, hi, deps, dep_pos).
        stk_grp: list[bool] = []
        stk_lo: list[int] = []
        stk_hi: list[int] = []
        stk_deps: list[list[int]] = []
        stk_pos: list[int] = []

        # Expand a pending instruction here, then resume its parent after popping. Keeping the push in
        # this loop avoids creating a closure (and cells even on the single-instruction fast path).
        idx_in = n
        while idx_in >= 0 or stk_lo:
            if idx_in >= 0:
                ii = ins[idx_in]
                if not GROUPED[ii.op]:
                    deps: list[int] = []
                    if ii.op == O.coldmap:
                        for vr in fn.cold_sites[rsval(ii.arg0)].vals:
                            if ref_type(vr) == RTMP and ref_val(vr) != 0:
                                t = tmp[ref_val(vr)]
                                d = t.def_
                                if t.bid == bid and d is not None and not done[d.iid]:
                                    deps.append(d.iid)
                    else:
                        r, r1 = ii.arg0, ii.arg1
                        if ref_type(r) == RTMP and ref_val(r) != 0:
                            t = tmp[ref_val(r)]
                            d = t.def_
                            if t.bid == bid and d is not None and not done[d.iid]:
                                deps.append(d.iid)
                        if ref_type(r1) == RTMP and ref_val(r1) != 0:
                            t = tmp[ref_val(r1)]
                            d = t.def_
                            if t.bid == bid and d is not None and not done[d.iid]:
                                deps.append(d.iid)
                    stk_grp.append(False)
                    stk_lo.append(idx_in)
                    stk_hi.append(idx_in + 1)
                    stk_deps.append(deps)
                    stk_pos.append(0)
                else:
                    g0, g1 = igroup(b, idx_in)
                    deps = []
                    for gidx in range(g0, g1):
                        if done[gidx]:
                            continue
                        gi = ins[gidx]
                        r = gi.arg0
                        if ref_type(r) == RTMP and ref_val(r) != 0:
                            t = tmp[ref_val(r)]
                            d = t.def_
                            if t.bid == bid and d is not None and not done[d.iid]:
                                deps.append(d.iid)
                        r = gi.arg1
                        if ref_type(r) == RTMP and ref_val(r) != 0:
                            t = tmp[ref_val(r)]
                            d = t.def_
                            if t.bid == bid and d is not None and not done[d.iid]:
                                deps.append(d.iid)
                    stk_grp.append(True)
                    stk_lo.append(g0)
                    stk_hi.append(g1)
                    stk_deps.append(deps)
                    stk_pos.append(0)

                idx_in = -1

            deps = stk_deps[-1]
            pos = stk_pos[-1]
            while pos < len(deps):
                dep_iid = deps[pos]
                pos += 1
                if not done[dep_iid]:
                    stk_pos[-1] = pos
                    idx_in = dep_iid
                    break
            if idx_in >= 0:
                continue

            is_grp = stk_grp.pop()
            lo = stk_lo.pop()
            hi = stk_hi.pop()
            stk_deps.pop()
            stk_pos.pop()

            if not is_grp:
                if not done[lo]:
                    done[lo] = 1
                    ii = ins[lo]
                    if ii.op != _ONOP:
                        vins.append(ii)
            else:
                for gidx in range(lo, hi):
                    if done[gidx]:
                        continue
                    done[gidx] = 1
                    ii = ins[gidx]
                    if GROUPED[ii.op]:
                        add_ins(vins, ii)
                        nopify(ii)
                    elif ii.op != _ONOP:
                        vins.append(ii)

        return ret_next

    def _schedblk(self, fn: Fn) -> None:
        """Order ins within a block."""

        tmp = fn.tmp
        b = fn.start
        while b is not None:
            vins: list[Ins] = []
            nins = len(b.ins)
            done = bytearray(nins)
            n = 0
            while n < nins:
                n = self._schedins(fn, tmp, b, done, n, vins)
            for idx, i in enumerate(vins):
                i.iid = idx
            b.ins = vins
            b = b.link

    def _cheap(self, i: Ins) -> bool:
        if kbase(i.cls) != 0:
            return False
        return _CHEAP[i.op]

    def _can_sink_to(self, fn: Fn, b: Blk, r0: Ref, *, is_addr: bool) -> bool:
        if ref_type(r0) != RTMP or ref_val(r0) == 0:
            return False

        t = fn.tmp[ref_val(r0)]
        if t.def_ is None or t.bid == b.id or pinned(t.def_) or not self._cheap(t.def_):
            return False

        if b.loop > fn.rpo[t.bid].loop and not (is_addr and t.def_.op in (O.add, O.sub, O.shl)):
            return False

        return True

    def _sinkref(
            self,
            fn: Fn,
            b: Blk,
            r0: Ref,
            sunk: dict[int, Ref],
            can_die: set[int],
            is_addr: bool = False,
    ) -> Ref:
        if ref_type(r0) != RTMP or ref_val(r0) == 0:
            return r0

        rv = ref_val(r0)
        t = fn.tmp[rv]
        is_jmp_cmp = not is_addr and t.def_ is not None and ISCMP[t.def_.op][0]
        if not is_jmp_cmp and rv not in can_die:
            return r0

        prev = sunk.get(rv)
        if prev is not None:
            return prev

        if not self._can_sink_to(fn, b, r0, is_addr=is_addr):
            return r0

        # Sink only the leaf op (not recursive operand trees, which duplicated code) and share within block b.
        i = nn(t.def_).copy()
        r = new_tmp('snk', t.cls, fn)
        i.to = r
        fn.tmp[ref_val(r)].gcmbid = b.id
        emiti(self._buf, i)
        sunk[rv] = r
        return r

    def _sink(self, fn: Fn) -> bool:
        """
        Redistribute trivial ops to point of use only when every use of the original instruction can be sunk (so the
        original dies in `_dce_after_sink` rather than staying live and being duplicated). Requires RPO and definition
        locations, breaks use counts.
        """

        total_uses: dict[int, int] = {}
        sink_uses: dict[int, int] = {}
        cold_sites = fn.cold_sites

        b = fn.start
        while b is not None:
            p = b.phi
            while p is not None:
                for a in p.arg:
                    if ref_type(a) == RTMP and (rv := ref_val(a)) != 0:
                        total_uses[rv] = total_uses.get(rv, 0) + 1
                p = p.link

            for i in b.ins:
                op = i.op
                if op == _ONOP:
                    continue

                if op == O.coldmap:
                    for vr in cold_sites[rsval(i.arg0)].vals:
                        if ref_type(vr) == RTMP and (rv := ref_val(vr)) != 0:
                            total_uses[rv] = total_uses.get(rv, 0) + 1
                    continue

                a0, a1 = i.arg0, i.arg1
                if ref_type(a0) == RTMP and (rv0 := ref_val(a0)) != 0:
                    total_uses[rv0] = total_uses.get(rv0, 0) + 1

                if ref_type(a1) == RTMP and (rv1 := ref_val(a1)) != 0:
                    total_uses[rv1] = total_uses.get(rv1, 0) + 1

                m = _ADDRARG[op]
                if m == 0 and self._can_sink_to(fn, b, a0, is_addr=True):
                    rv0 = ref_val(a0)
                    sink_uses[rv0] = sink_uses.get(rv0, 0) + 1

                elif m == 1 and self._can_sink_to(fn, b, a1, is_addr=True):
                    rv1 = ref_val(a1)
                    sink_uses[rv1] = sink_uses.get(rv1, 0) + 1

            ja = b.jmp.arg
            if ref_type(ja) == RTMP and (rvj := ref_val(ja)) != 0:
                total_uses[rvj] = total_uses.get(rvj, 0) + 1
                if self._can_sink_to(fn, b, ja, is_addr=False):
                    sink_uses[rvj] = sink_uses.get(rvj, 0) + 1

            b = b.link

        can_die = {rv for rv, su in sink_uses.items() if su == total_uses.get(rv, 0)}
        has_jmp_cmp = False
        if not can_die:
            b = fn.start
            while b is not None:
                ja = b.jmp.arg
                if (
                        ref_type(ja) == RTMP and
                        (rvj := ref_val(ja)) != 0 and
                        (dj := fn.tmp[rvj].def_) is not None and
                        ISCMP[dj.op][0] and
                        self._can_sink_to(fn, b, ja, is_addr=False)
                ):
                    has_jmp_cmp = True
                    break
                b = b.link
            if not has_jmp_cmp:
                return False

        sinkref = self._sinkref
        b = fn.start
        while b is not None:
            sunk: dict[int, Ref] = {}
            for i in b.ins:
                m = _ADDRARG[i.op]
                if m == 0:
                    i.arg0 = sinkref(fn, b, i.arg0, sunk, can_die, True)
                elif m == 1:
                    i.arg1 = sinkref(fn, b, i.arg1, sunk, can_die, True)

            b.jmp.arg = sinkref(fn, b, b.jmp.arg, sunk, can_die, False)
            b = b.link

        if self._buf.curi == 0:
            return False
        self._addgcmins(fn, self._buf.get_ins())
        return True

    def _dce_after_sink(self, fn: Fn) -> bool:
        """Remove unpinned instructions left unused after sinking so they never enter spilling."""

        changed = False
        nuse = [t.nuse for t in fn.tmp]
        for b in reversed(fn.rpo[:fn.nblk]):
            for i in reversed(b.ins):
                if i.op == _ONOP or pinned(i):
                    continue
                to = i.to
                if ref_type(to) == RTMP and ref_val(to) != 0 and nuse[ref_val(to)] == 0:
                    a0 = i.arg0
                    if ref_type(a0) == RTMP and ref_val(a0) != 0:
                        nuse[ref_val(a0)] -= 1
                    a1 = i.arg1
                    if ref_type(a1) == RTMP and ref_val(a1) != 0:
                        nuse[ref_val(a1)] -= 1

                    nopify(i)
                    changed = True

        return changed

    def gcm_ex(self, fn: Fn) -> tuple[bool, bool]:
        """Requires use dom; maintains rpo pred dom; breaks use. Returns `(ir_changed, loop_weights_changed)`."""

        fill_depth(fn)
        loop_changed = fill_loop(fn)

        for t in fn.tmp:
            t.visit = 0
            t.gcmbid = NOBID

        abort = self._check_abort
        for bid in range(fn.nblk):
            if abort is not None and (bid & 127) == 0:
                abort()
            self._earlyblk(fn, bid)
        pruned = False
        for bid in range(fn.nblk):
            if abort is not None and (bid & 127) == 0:
                abort()
            if self._lateblk(fn, bid):
                pruned = True

        if abort is not None:
            abort()
        moved = self._gcmmove(fn)
        self._buf.curi = 0
        sunk = self._sink(fn)
        dced = False
        if sunk:
            count_use(fn)
            dced = self._dce_after_sink(fn)

        changed = moved or pruned or sunk or dced
        if changed:
            if abort is not None:
                abort()
            self._schedblk(fn)
        else:
            # No instructions moved or were inserted: SSA order is already valid; only strip any leftover nops.
            b = fn.start
            while b is not None:
                ins = b.ins
                if any(i.op == _ONOP for i in ins):
                    ins = [i for i in ins if i.op != _ONOP]
                    for idx, i in enumerate(ins):
                        i.iid = idx
                    b.ins = ins
                b = b.link

        if self._dumper is not None and self._dumper.flags.gvn:
            self._dumper.print_fn(fn, '\n> After GCM:\n')

        return changed, loop_changed

    def gcm(self, fn: Fn) -> bool:
        return self.gcm_ex(fn)[0]


def gcm_ex(
        fn: Fn,
        buf: InsBuf,
        *,
        dumper: IrDumper | None = None,
        check_abort: ta.Callable[[], None] | None = None,
) -> tuple[bool, bool]:
    return _Gcm(buf, dumper=dumper, check_abort=check_abort).gcm_ex(fn)


def gcm(
        fn: Fn,
        buf: InsBuf,
        *,
        dumper: IrDumper | None = None,
        check_abort: ta.Callable[[], None] | None = None,
) -> bool:
    return _Gcm(buf, dumper=dumper, check_abort=check_abort).gcm(fn)
