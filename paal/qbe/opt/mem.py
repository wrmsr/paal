"""Memory optimizations - the translation of qbe's ``mem.c``: slot promotion and stack-slot coalescing."""
import functools
import typing as ta

from ...utils import dataclasses as dc
from ..analysis.alias import STORESZ
from ..analysis.cfg import loopiter
from ..analysis.cfg import uniq_blks
from ..ir.bits import MASK64
from ..ir.check import check
from ..ir.check import die
from ..ir.check import nn
from ..ir.dump import IrDumper
from ..ir.ops import NOP
from ..ir.ops import OALLOC
from ..ir.ops import OALLOC1
from ..ir.ops import J
from ..ir.ops import O
from ..ir.ops import is_arg
from ..ir.ops import is_load
from ..ir.ops import is_ret
from ..ir.ops import is_store
from ..ir.ops import is_vload
from ..ir.ops import is_vstore
from ..ir.ops import optab
from ..ir.types import ABOT
from ..ir.types import ALOC
from ..ir.types import CON_Z
from ..ir.types import INT
from ..ir.types import KL
from ..ir.types import KS
from ..ir.types import RCON
from ..ir.types import RINT
from ..ir.types import RTMP
from ..ir.types import TMP
from ..ir.types import TMP0
from ..ir.types import UINS
from ..ir.types import UJMP
from ..ir.types import UNDEF
from ..ir.types import USE_BID_MASK
from ..ir.types import USE_TY_SHIFT
from ..ir.types import WFULL
from ..ir.types import Blk
from ..ir.types import Fn
from ..ir.types import Ins
from ..ir.types import R
from ..ir.types import Ref
from ..ir.types import kbase
from ..ir.types import ref_type
from ..ir.types import ref_val
from ..ir.types import req
from ..ir.types import rsval
from ..ir.types import rtype
from ..ir.util import nopify
from .load import loadsz
from .load import storesz


##


def _slot_may_read_before_store(fn: Fn, uoff: int, nuse: int) -> bool:
    """True iff some CFG path from `fn.start` reaches a load of the slot before any store to it."""

    use_tag = fn.use_tag
    use_obj = fn.use_obj
    blk_first: dict[int, tuple[int, bool]] = {}
    has_load_first = False
    for uidx in range(uoff, uoff + nuse):
        bid = use_tag[uidx] & USE_BID_MASK
        ins = ta.cast(Ins, nn(use_obj[uidx]))
        iid = ins.iid
        prev = blk_first.get(bid)
        if prev is None or iid < prev[0]:
            blk_first[bid] = (iid, is_load(ins.op))

    start = nn(fn.start)
    start_first = blk_first.get(start.id)
    if start_first is not None:
        return start_first[1]

    for _, first_is_load in blk_first.values():
        if first_is_load:
            has_load_first = True
            break
    if not has_load_first:
        return False

    visited = {start.id}
    wl = [start]
    while wl:
        cur = wl.pop()
        succ = uniq_blks(cur.targets) if cur.targets is not None else (cur.s1, cur.s2)
        for s in succ:
            if s is None or s.id in visited:
                continue
            visited.add(s.id)
            s_first = blk_first.get(s.id)
            if s_first is not None:
                if s_first[1]:
                    return True
                continue
            wl.append(s)
    return False


def promote_ex(fn: Fn, *, dumper: IrDumper | None = None) -> tuple[bool, bool]:
    """
    Require use lists, maintains use counts. Return `(changed, uses_preserved)`: `uses_preserved` is True iff every
    removed allocation was a dead constant-size entry alloc (`nuse == 0`, `ndef == 1`, `phi == 0`) whose destination
    metadata was repaired locally (docs/137 §7.3).
    """

    changed = False
    uses_preserved = True
    # promote uniform stack slots to temporaries
    b = nn(fn.start)
    for i in b.ins:
        if OALLOC > i.op or i.op > OALLOC1:
            continue
        # specific to NAlign == 3
        check(rtype(i.to) == RTMP)
        t = fn.tmp[ref_val(i.to)]
        if t.ndef != 1:
            continue
        k = -1
        s = -1
        has_wide_int_load = False
        ok = True
        use_tag = fn.use_tag
        use_obj = fn.use_obj
        uoff = t.use_off
        nuse = t.nuse
        for uidx in range(uoff, uoff + nuse):
            if (use_tag[uidx] >> USE_TY_SHIFT) != UINS:
                ok = False
                break

            l = ta.cast(Ins, nn(use_obj[uidx]))
            if is_load(l.op) and (s == -1 or s == loadsz(l)):
                s = loadsz(l)
                if l.op in (O.loadsw, O.loaduw) and l.cls == KL:
                    has_wide_int_load = True
                continue

            if (
                    is_store(l.op) and
                    req(i.to, l.arg1) and
                    not req(i.to, l.arg0) and
                    (s == -1 or s == storesz(l)) and
                    (k == -1 or k == optab[l.op].argcls[0][0])
            ):
                s = storesz(l)
                k = optab[l.op].argcls[0][0]
                continue

            ok = False
            break

        # A single instruction cannot both bitcast `KS -> KW` and sign/zero-extend `KW -> KL`;
        # leave float-stored slots reloaded as 64-bit integers for `load_opt` / memory.
        if not ok or (k == KS and has_wide_int_load):
            continue
        # Record operands before `nopify` to verify dead-only local repair eligibility (docs/137 §7.3).
        dead_repairable = (
            nuse == 0 and
            ref_type(i.arg0) == RCON and
            i.arg1 == R and
            t.ndef == 1 and
            t.phi == 0 and
            t.def_ is i
        )
        # get rid of the alloc and replace uses
        changed = True
        if dead_repairable:
            nopify(i)
            t.ndef -= 1
            check(t.ndef == 0 and t.nuse == 0 and t.phi == 0)
            t.def_ = None
            t.bid = -1
            t.cls = 0
            t.width = WFULL
            continue

        uses_preserved = False
        if k == -1:
            # Slot is read (possibly on an untaken path) but never stored to: replace loads with UNDEF.
            nopify(i)
            t.ndef -= 1
            for uidx in range(uoff, uoff + nuse):
                l = ta.cast(Ins, nn(use_obj[uidx]))
                l.op = O.copy
                l.arg0 = UNDEF
                l.arg1 = R
                t.nuse -= 1
            continue

        if _slot_may_read_before_store(fn, uoff, nuse):
            # Seed the promoted SSA temporary with UNDEF in the entry block so reads preceding a store
            # (e.g. untaken short-circuit branches or bitfield read-modify-write) stay valid SSA.
            i.op = O.copy
            i.cls = k
            i.arg0 = UNDEF
            i.arg1 = R
        else:
            nopify(i)
            t.ndef -= 1

        for uidx in range(uoff, uoff + nuse):
            l = ta.cast(Ins, nn(use_obj[uidx]))
            if is_store(l.op):
                l.cls = k
                l.op = O.copy
                l.to = l.arg1
                l.arg1 = R
                t.nuse -= 1
                t.ndef += 1
            else:
                # try to turn loads into copies so we can eliminate them later
                if l.op in (O.loadsw, O.loaduw) and l.cls == KL:
                    l.op = O.extsb + (l.op - O.loadsb)

                elif l.op in (O.loadsw, O.loaduw, O.load):
                    if kbase(k) != kbase(l.cls):
                        l.op = O.cast
                    else:
                        l.op = O.copy

                else:
                    l.op = O.extsb + (l.op - O.loadsb)

    if dumper is not None and dumper.flags.mem:
        dumper.print_fn(fn, '\n> After slot promotion:\n')

    return changed, uses_preserved


def promote(fn: Fn, *, dumper: IrDumper | None = None) -> bool:
    """Require use, maintains use counts."""

    return promote_ex(fn, dumper=dumper)[0]


##


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class _Range:
    a: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    b: int = dc.field(default=0) | dc.field_options(unboxed='i32')


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class _Store:
    ip: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    i: Ins | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    i1: Ins | None = (
        dc.field(default=None) | dc.field_options(repr_fn='or_none')
    )  # the companion blit1, when i is a blit0 (C reaches it via i+1)


@dc.dataclass(slots=True, eq=False)
class _Slot:
    t: int = 0
    sz: int = 0
    m: int = 0
    l: int = 0
    r: _Range = dc.field(default_factory=_Range)
    s: _Slot | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    st: list[_Store] = dc.field(default_factory=list) | dc.field_options(repr_fn='short')

    @property
    def nst(self) -> int:
        return len(self.st)


def _rin(r: _Range, n: int) -> bool:
    return r.a <= n < r.b


def _rovlap(r0: _Range, r1: _Range) -> bool:
    return bool(r0.b and r1.b) and r0.a < r1.b and r1.a < r0.b


def _radd(r: _Range, n: int) -> None:
    if not r.b:
        r.a = n
        r.b = n + 1

    elif n < r.a:
        r.a = n

    elif n >= r.b:
        r.b = n + 1


def _slot(r: Ref, fn: Fn, sl: list[_Slot]) -> tuple[_Slot, int] | None:
    """qbe slot(): looks up the tracked slot and offset for ref r, or None."""

    # (alias.getalias of r, without the Alias it fills: only its type, base and offset are read)
    if ref_type(r) == RTMP and ref_val(r) != 0:
        tmp = fn.tmp
        a = tmp[ref_val(r)]
        ty = a.alias_type
        if ty & 1:  # astack
            ty = tmp[a.alias_slot].alias_type
        check(ty != ABOT)
        if ty != ALOC:
            return None
        t = tmp[a.alias_base]
        if t.visit < 0:
            return None
        return sl[t.visit], a.alias_offset

    if ref_type(r) != RCON:
        die('unreachable')
    return None  # (a constant's address or a symbol's: not a slot)


def _load(r: Ref, x: int, ip: int, fn: Fn, sl: list[_Slot]) -> None:
    if (so := _slot(r, fn, sl)) is not None:
        s, off = so
        s.l |= _shl64(x, off)
        s.l &= s.m
        if s.l:
            _radd(s.r, ip)


def _store(r: Ref, x: int, ip: int, i: Ins, i1: Ins | None, fn: Fn, sl: list[_Slot]) -> None:
    if (so := _slot(r, fn, sl)) is not None:
        s, off = so
        if s.l:
            _radd(s.r, ip)
            s.l &= MASK64 ^ _shl64(x, off)
        else:
            s.st.append(_Store(ip, i, i1))


def _shl64(x: int, off: int) -> int:
    # C shifts bits by an int64 offset; out-of-range shifts are UB there, defined-zero here
    if 0 <= off < 64:
        return (x << off) & MASK64
    return 0


def _scmp(a: _Slot, b: _Slot) -> int:
    if a.sz != b.sz:
        return b.sz - a.sz
    return a.r.a - b.r.a


def _maxrpo(hd: Blk, b: Blk) -> None:
    if hd.loop < b.id:
        hd.loop = b.id


# What the liveness scan below does with an instruction, per op.
_MXXX = 0  # nothing: it neither reads nor writes memory
_MARGC = 1
_MLOAD = 2
_MSTORE = 3
_MBLIT0 = 4
_MEMKIND: ta.Sequence[int] = tuple(
    _MARGC if op == O.argc else
    _MLOAD if is_load(op) or is_vload(op) else
    _MSTORE if is_store(op) or is_vstore(op) else
    _MBLIT0 if op == O.blit0 else
    _MXXX
    for op in range(NOP)
)


def coalesce(fn: Fn, *, dumper: IrDumper | None = None) -> bool:  # noqa: C901
    sl: list[_Slot] = []
    try:
        return _coalesce(fn, sl, dumper=dumper)
    finally:
        # Representatives point to themselves during coalescing. They are scratch records, so break those cycles
        # on both success and failure rather than leaving their instructions for the cyclic collector.
        for s in sl:
            s.s = None


def _coalesce(fn: Fn, sl: list[_Slot], *, dumper: IrDumper | None = None) -> bool:
    # minimize the stack usage by coalescing slots
    changed = False
    for n in range(TMP0, fn.ntmp):
        t = fn.tmp[n]
        t.visit = -1
        if (
                t.alias_type == ALOC and
                t.alias_slot == n and
                t.bid == nn(fn.start).id and
                t.alias_loc_sz != -1
        ):
            t.visit = len(sl)
            s = _Slot(
                t=n,
                sz=t.alias_loc_sz,
                m=t.alias_loc_m_lo | (t.alias_loc_m_hi << 32),
                s=None,
            )
            sl.append(s)

    debug_mem = dumper is not None and dumper.flags.mem
    if not sl and not debug_mem:
        return False

    # one-pass liveness analysis (temporarily borrows `b.loop` to hold max loop RPO id; restore after)
    saved_loops: list[tuple[Blk, int]] = []
    b_walk = fn.start
    while b_walk is not None:
        saved_loops.append((b_walk, b_walk.loop))
        b_walk.loop = -1
        b_walk = b_walk.link
    loopiter(fn, _maxrpo)
    bl: list[tuple[Ins, Ins]] = []
    br = [_Range() for _ in range(fn.nblk)]
    ip = 2**31 - 2  # INT_MAX - 1
    for n in range(fn.nblk - 1, -1, -1):
        b = fn.rpo[n]
        succ = uniq_blks(b.targets) if b.targets is not None else [b.s1, b.s2]
        br[n].b = ip
        ip -= 1
        for s in sl:
            s.l = 0
            for ps in succ:
                if ps is None:
                    continue
                m = ps.id
                if m > n and _rin(s.r, br[m].a):
                    s.l = s.m
                    _radd(s.r, ip)

        if b.jmp.type == J.retc:
            ip -= 1
            _load(b.jmp.arg, MASK64, ip, fn, sl)

        bins = b.ins
        for idx in range(len(bins) - 1, -1, -1):
            i = bins[idx]
            kind = _MEMKIND[i.op]
            if kind == _MXXX:
                continue
            if kind == _MARGC:
                ip -= 1
                _load(i.arg1, MASK64, ip, fn, sl)

            elif kind == _MLOAD:
                x = (1 << loadsz(i)) - 1
                ip -= 1
                _load(i.arg0, x, ip, fn, sl)

            elif kind == _MSTORE:
                x = (1 << STORESZ[i.op]) - 1
                _store(i.arg1, x, ip, i, None, fn, sl)
                ip -= 1

            else:
                i1 = bins[idx + 1]
                check(i1.op == O.blit1)
                check(rtype(i1.arg0) == RINT)
                sz = abs(rsval(i1.arg0))
                x = MASK64 if sz >= 64 else (1 << sz) - 1
                _store(i.arg1, x, ip, i, i1, fn, sl)
                ip -= 1
                _load(i.arg0, x, ip, fn, sl)
                bl.append((i, i1))

        for s in sl:
            if s.l:
                _radd(s.r, ip)
                if b.loop != -1:
                    check(b.loop >= n)
                    _radd(s.r, br[b.loop].b - 1)

        br[n].a = ip

    for blk, prev_loop in saved_loops:
        blk.loop = prev_loop

    # kill dead stores
    for s in sl:
        for st in s.st:
            if not _rin(s.r, st.ip):
                changed = True
                i = nn(st.i)
                if i.op == O.blit0:
                    nopify(nn(st.i1))
                nopify(i)

    # kill slots with an empty live range
    total = 0
    freed = 0
    stk: list[int] = []
    sl1: list[_Slot] = []
    for s in sl:
        total += s.sz
        if not s.r.b:
            stk.append(s.t)
            freed += s.sz
        else:
            sl1.append(s)

    sl = sl1
    if debug_mem:
        out = nn(dumper).out
        out.write('\n> Slot coalescing:\n')
        if stk:
            out.write('\tkill [')
            for t1 in stk:
                out.write(f' %{fn.tmp[t1].name}')
            out.write(' ]\n')

    while stk:
        changed = True
        t1 = stk.pop()
        t = fn.tmp[t1]
        check(t.ndef == 1 and t.def_ is not None)
        i = nn(t.def_)
        if is_load(i.op):
            i.op = O.copy
            i.arg0 = UNDEF
            continue

        nopify(i)
        use_tag = fn.use_tag
        use_obj = fn.use_obj
        uoff = t.use_off
        for uidx in range(uoff, uoff + t.nuse):
            tag = use_tag[uidx]
            utype = tag >> USE_TY_SHIFT
            ubid = tag & USE_BID_MASK
            if utype == UJMP:
                b = fn.rpo[ubid]
                check(is_ret(b.jmp.type))
                b.jmp.type = J.ret0
                b.jmp.arg = R
                continue

            check(utype == UINS)
            i = ta.cast(Ins, nn(use_obj[uidx]))
            if not req(i.to, R):
                check(rtype(i.to) == RTMP)
                stk.append(ref_val(i.to))

            elif is_arg(i.op):
                check(i.op == O.argc)
                i.arg1 = CON_Z  # crash

            else:
                if i.op == O.blit0:
                    nopify(fn.rpo[ubid].ins[i.iid + 1])
                nopify(i)

    # fuse slots by decreasing size
    sl.sort(key=functools.cmp_to_key(_scmp))
    fused = 0
    for n in range(len(sl)):
        s0 = sl[n]
        if s0.s is not None:
            continue
        s0.s = s0
        r = _Range(s0.r.a, s0.r.b)
        for s in sl[n + 1:]:
            if s.s is not None or not s.r.b:
                continue

            if _rovlap(r, s.r):
                # O(n); can be approximated by 'continue;' if need be
                ovlp = False
                for m in range(n, len(sl)):
                    if sl[m] is s:
                        break

                    if sl[m].s is s0 and _rovlap(sl[m].r, s.r):
                        ovlp = True
                        break

                if ovlp:
                    continue

            _radd(r, s.r.a)
            _radd(r, s.r.b - 1)
            s.s = s0
            changed = True
            fused += s.sz

    # substitute fused slots
    for s_idx, s in enumerate(sl):
        t = fn.tmp[s.t]
        # the visit link is stale, reset it before the _slot() calls below
        t.visit = s_idx
        check(t.ndef == 1 and t.def_ is not None)
        if s.s is s:
            continue
        i = nn(t.def_)
        nopify(i)
        ts = fn.tmp[nn(s.s).t]
        check(t.bid == ts.bid)
        if nn(t.def_).iid < nn(ts.def_).iid:
            # make sure the slot we selected has a def that dominates its new uses
            nn(t.def_).set_from(nn(ts.def_))
            nopify(nn(ts.def_))
            ts.def_ = t.def_

        use_tag = fn.use_tag
        use_obj = fn.use_obj
        uoff = t.use_off
        for uidx in range(uoff, uoff + t.nuse):
            tag = use_tag[uidx]
            utype = tag >> USE_TY_SHIFT
            if utype == UJMP:
                b = fn.rpo[tag & USE_BID_MASK]
                b.jmp.arg = TMP(nn(s.s).t)
                continue

            check(utype == UINS)
            ui = ta.cast(Ins, nn(use_obj[uidx]))
            old_t = TMP(s.t)
            new_t = TMP(nn(s.s).t)
            if req(ui.arg0, old_t):
                ui.arg0 = new_t
            if req(ui.arg1, old_t):
                ui.arg1 = new_t

    # fix newly overlapping blits
    for i, i1 in bl:
        if i.op == O.blit0:
            so0 = _slot(i.arg0, fn, sl)
            so1 = _slot(i.arg1, fn, sl)
            if so0 is not None and so1 is not None:
                s, off0 = so0
                s0, off1 = so1
                if s.s is s0.s:
                    if off0 < off1:
                        sz = rsval(i1.arg0)
                        check(sz >= 0)
                        i1.arg0 = INT(-sz)
                        changed = True

                    elif off0 == off1:
                        nopify(i)
                        nopify(i1)
                        changed = True

    if debug_mem:
        out = nn(dumper).out
        for s0 in sl:
            if s0.s is not s0:
                continue
            out.write(f'\tfuse ({s0.sz: 3d}b) [')
            for s in sl:
                if s.s is not s0:
                    continue
                out.write(f' %{fn.tmp[s.t].name}')
                if s.r.b:
                    out.write(f'[{s.r.a - ip},{s.r.b - ip})')
                else:
                    out.write('{}')

            out.write(' ]\n')

        out.write(f'\tsums {freed}/{fused}/{total} (killed/fused/total)\n\n')
        nn(dumper).print_fn(fn)

    return changed
