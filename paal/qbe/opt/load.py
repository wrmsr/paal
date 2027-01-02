"""
Load elimination - the translation of qbe's ``load.c``.

For each load, ``_def`` walks backward through stores/loads/blits (and recursively across the CFG, creating phis)
trying to reassemble the loaded slice from known values, shifting/masking/casting partial overlaps together. New
instructions and phis are accumulated in an insertion log and spliced into the blocks at the end. A failed
reassembly rolls back the speculative temps and log entries (C truncates ntmp/nlog the same way).
"""
import typing as ta

from ...utils import dataclasses as dc
from ..analysis.alias import STORESZ
from ..analysis.alias import alias
from ..analysis.alias import escapes
from ..analysis.cfg import new_phi
from ..ir.bits import MASK64
from ..ir.check import check
from ..ir.check import die
from ..ir.check import nn
from ..ir.dump import IrDumper
from ..ir.ops import NOP
from ..ir.ops import O
from ..ir.ops import is_atomic_op
from ..ir.ops import is_load
from ..ir.ops import is_store
from ..ir.ops import is_vstore
from ..ir.types import ACON
from ..ir.types import AESC
from ..ir.types import ALOC
from ..ir.types import ASYM
from ..ir.types import AUNK
from ..ir.types import CADDR
from ..ir.types import KD
from ..ir.types import KL
from ..ir.types import KS
from ..ir.types import KV
from ..ir.types import KW
from ..ir.types import MAY_ALIAS
from ..ir.types import MUST_ALIAS
from ..ir.types import NO_ALIAS
from ..ir.types import RCON
from ..ir.types import RINT
from ..ir.types import RTMP
from ..ir.types import TMP
from ..ir.types import Blk
from ..ir.types import Con
from ..ir.types import Fn
from ..ir.types import Ins
from ..ir.types import Phi
from ..ir.types import R
from ..ir.types import Ref
from ..ir.types import kwide
from ..ir.types import ref_type
from ..ir.types import ref_val
from ..ir.types import req
from ..ir.types import rsval
from ..ir.types import rtype
from ..ir.util import get_con
from ..ir.util import new_con
from ..ir.util import new_tmp


##


LROOT = 0  # right above the original load
LLOAD = 1  # inserting a load is allowed
LNOLOAD = 2  # only scalar operations allowed


# A full-width slice needs a non-compact integer. Computing the mask in a compiled
# loop would overflow the compact representation even before subtracting one.
_BYTE_MASKS = tuple((1 << (8 * w)) - 1 for w in range(9))


def _mask(w: int) -> int:
    if 0 < w <= 8:
        return _BYTE_MASKS[w]
    return ((1 << (8 * w - 1)) * 2 - 1) & MASK64


@dc.dataclass(slots=True)
class _Loc:
    type: int = LROOT
    off: int = 0
    blk: Blk | None = dc.field(default=None) | dc.field_options(repr_fn='short')


@dc.dataclass(slots=True)
class _Slice:
    ref: Ref = R
    off: int = 0
    sz: int = 0
    cls: int = 0  # load class


@dc.dataclass(slots=True)
class _Insert:
    isphi: bool = False
    num: int = 0
    bid: int = 0
    off: int = 0
    ins: Ins | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    phi_m: _Slice | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')
    phi_p: Phi | None = dc.field(default=None) | dc.field_options(repr_fn='short')


# the bytes a load reads, per op (0: not a load); -1 for `load`, whose class says
_LOAD_SIZES: ta.Mapping[int, int] = frozendict({
    O.loadsb: 1,
    O.loadub: 1,
    O.loadsh: 2,
    O.loaduh: 2,
    O.loadsw: 4,
    O.loaduw: 4,
    O.load: -1,
    O.vload: 16,
    O.vloadzxbw: 8,
    O.vloadsxbw: 8,
    O.vloadzxbd: 4,
    O.vloadsxbd: 4,
    O.vloadzxwd: 8,
    O.vloadsxwd: 8,
    O.vloadzxbq: 2,
    O.vloadsxbq: 2,
    O.vloadzxwq: 4,
    O.vloadsxwq: 4,
    O.vloadzxdq: 8,
    O.vloadsxdq: 8,
    O.vloadsd: 8,
})
_LOADSZ: ta.Sequence[int] = tuple(_LOAD_SIZES.get(op, 0) for op in range(NOP))


def loadsz(l: Ins) -> int:
    sz = _LOADSZ[l.op]
    if sz > 0:
        return sz
    if sz:
        return 16 if l.cls == KV else (8 if kwide(l.cls) else 4)
    return die('unreachable')


def storesz(s: Ins) -> int:
    sz = STORESZ[s.op]
    if not sz:
        die('unreachable')
    return sz


_LD_BY_SZ: ta.Mapping[int, int] = frozendict({
    1: O.loadub,
    2: O.loaduh,
    4: O.loaduw,
    8: O.load,
})


# What a backward scan for a slice's contents sees in an instruction, per op.
_MXXX = 0  # nothing: it neither reads nor writes memory
_MLOAD = 1
_MSTORE = 2
_MBLIT1 = 3
_MBARRIER = 4
_MEMKIND: ta.Sequence[int] = tuple(
    _MLOAD if is_load(op) else
    _MSTORE if is_store(op) else
    _MBLIT1 if op == O.blit1 else
    _MBARRIER if op in (
        O.call,
        O.coldmap,
    ) or is_vstore(op) or is_atomic_op(op) else
    _MXXX
    for op in range(NOP)
)

_NOT_YET = -2


# Cap backward alias queries per `_def` call to prevent quadratic blowup on large straight-line blocks of loads at
# distinct offsets while preserving forwarding within ordinary windows.
_MAX_DEF_STEPS = 256


class _LoadOpt:
    def __init__(self, *, dumper: IrDumper | None = None) -> None:
        super().__init__()

        self._dumper = dumper

        self._curf: Fn = Fn()
        self._inum: int = 0  # current insertion number
        self._ilog: list[_Insert] = []  # global insertion log
        self._phi_by_bid: dict[int, list[_Insert]] = {}  # per-block index of phi entries in _ilog

    def _iins(self, cls: int, op: int, a0: Ref, a1: Ref, l: _Loc) -> Ref:
        ist = _Insert(
            isphi=False,
            num=self._inum,
            bid=nn(l.blk).id,
            off=l.off,
            ins=Ins(op, cls, R, a0, a1),
        )
        self._inum += 1
        self._ilog.append(ist)
        to = new_tmp('ld', cls, self._curf)
        nn(ist.ins).to = to
        return to

    def _cast(self, r: Ref, cls: int, l: _Loc) -> Ref:
        if ref_type(r) == RCON:
            return r
        check(rtype(r) == RTMP)
        cls0 = self._curf.tmp[ref_val(r)].cls
        if cls0 == cls or (cls == KW and cls0 == KL):
            return r

        if kwide(cls0) < kwide(cls):
            if cls0 == KS:
                r = self._iins(KW, O.cast, r, R, l)
            r = self._iins(KL, O.extuw, r, R, l)
            if cls == KD:
                r = self._iins(KD, O.cast, r, R, l)
        else:
            if cls0 == KD and cls != KL:
                r = self._iins(KL, O.cast, r, R, l)
            if cls0 != KD or cls != KW:
                r = self._iins(cls, O.cast, r, R, l)

        return r

    def _maskref(self, cls: int, r: Ref, msk: int, l: _Loc) -> Ref:
        r = self._cast(r, cls, l)
        return self._iins(cls, O.and_, r, get_con(msk, self._curf), l)

    def _load(self, sl: _Slice, msk: int, l: _Loc) -> Ref:
        ld = _LD_BY_SZ[sl.sz]
        all_ = msk == _mask(sl.sz)
        if all_:
            cls = sl.cls
        else:
            cls = KL if sl.sz > 4 else KW

        r = sl.ref

        # sl.ref might not be live here, but its alias base ref will be (see _killbase() below)
        if rtype(r) == RTMP:
            a = self._curf.tmp[ref_val(r)]
            at = a.alias_type
            if at == ALOC or at == AESC or at == AUNK:  # noqa: SIM109
                r = TMP(a.alias_base)
                off = a.alias_offset + sl.off
                if off:
                    r1 = get_con(off, self._curf)
                    r = self._iins(KL, O.add, r, r1, l)

            elif at == ACON or at == ASYM:  # noqa: SIM109
                c = Con(type=CADDR, sym=a.alias_sym, bits=a.alias_offset + sl.off)
                r = new_con(c, self._curf)

            else:
                die('unreachable')

        elif rtype(r) == RCON and sl.off:
            c0 = self._curf.con[ref_val(r)]
            c = Con(type=c0.type, sym=c0.sym, bits=c0.bits + sl.off)
            r = new_con(c, self._curf)

        r = self._iins(cls, ld, r, R, l)
        if not all_:
            r = self._maskref(cls, r, msk, l)
        return r

    def _rebase(self, sl: _Slice) -> None:
        if rtype(sl.ref) != RTMP:
            return
        a = self._curf.tmp[ref_val(sl.ref)]
        at = a.alias_type
        if -0x8000 <= a.alias_offset <= 0x7FFF and (at == ALOC or at == AESC or at == AUNK):  # noqa: SIM109
            sl.ref = TMP(a.alias_base)
            sl.off += a.alias_offset

    def _killbase(self, sl: _Slice) -> int:
        """
        qbe killsl(), as the temporary whose definition kills the slice (the base its address is computed from), or -1:
        nothing does.
        """

        if rtype(sl.ref) != RTMP:
            return -1
        a = self._curf.tmp[ref_val(sl.ref)]
        at = a.alias_type
        if at == ALOC or at == AESC or at == AUNK:  # noqa: SIM109
            return a.alias_base
        if at == ACON or at == ASYM:  # noqa: SIM109
            return -1
        return die('unreachable')

    def _bail(self, sl: _Slice, msk: int, il: _Loc, oldl: int, oldt: int) -> Ref:
        del self._curf.tmp[oldt:]
        ilog = self._ilog
        if oldl < len(ilog):
            phi_by_bid = self._phi_by_bid
            for idx in range(len(ilog) - 1, oldl - 1, -1):
                rem = ilog[idx]
                if rem.isphi:
                    phi_by_bid[rem.bid].pop()
            del ilog[oldl:]
        if il.type != LLOAD:
            return R
        return self._load(sl, msk, il)

    def _finish_must_alias(
            self,
            stk: list[tuple[ta.Any, ...]],
            f_sl: _Slice,
            f_msk: int,
            f_b: Blk,
            f_i: int,
            f_orig_il: _Loc,
            f_cur_l: _Loc,
            f_oldl: int,
            f_oldt: int,
            f_cls: int,
            f_msks: int,
            f_off: int,
            f_op: int,
            f_msk1: int,
            r_val: Ref,
    ) -> tuple[Ref | None, tuple[_Slice, int, Blk, int | None, _Loc] | None]:
        r = r_val
        if f_off:
            cls1 = f_cls
            if f_op == O.shr and f_off + f_sl.sz > 4:
                cls1 = KL
            r = self._cast(r, cls1, f_cur_l)
            r1 = get_con(8 * f_off, self._curf)
            r = self._iins(cls1, f_op, r, r1, f_cur_l)

        # (qbe masks only where `off + sz < sl.sz`: a supplier that begins inside the slice and ends short of
        # its end. One that begins *before* the slice and ends inside it - shifted right - leaves what was
        # above its own bytes in the slice's upper ones just the same: a sign-extending load's sign bits, or
        # whatever the stored temporary had above the bytes stored. So: wherever it does not supply the
        # slice whole.)
        if (f_msk1 & f_msk) != f_msk1 or f_msk1 != f_msks:
            r = self._maskref(f_cls, r, f_msk1 & f_msk, f_cur_l)

        rem = f_msk & (f_msk1 ^ MASK64)
        if rem != 0:
            stk.append((
                1,
                f_sl,
                f_msk,
                f_orig_il,
                f_cur_l,
                f_oldl,
                f_oldt,
                f_cls,
                f_msks,
                r,
            ))

            return None, (f_sl, rem, f_b, f_i, f_cur_l)

        if f_msk == f_msks:
            r = self._cast(r, f_sl.cls, f_cur_l)
        return r, None

    def _find_phi_hit(
            self,
            cur_b: Blk,
            cur_sl: _Slice,
            cur_msk: int,
            cls: int,
            msks: int,
            cur_l: _Loc,
    ) -> Ref | None:
        for ist in self._phi_by_bid.get(cur_b.id, ()):
            phi_m = nn(ist.phi_m)
            if (
                    req(phi_m.ref, cur_sl.ref) and
                    phi_m.off == cur_sl.off and
                    phi_m.sz == cur_sl.sz
            ):
                r = nn(ist.phi_p).to
                if cur_msk != msks:
                    return self._maskref(cls, r, cur_msk, cur_l)
                return self._cast(r, cur_sl.cls, cur_l)
        return None

    def _unwind_def(
            self,
            stk: list[tuple[ta.Any, ...]],
            val: Ref,
    ) -> tuple[Ref, tuple[_Slice, int, Blk, int | None, _Loc] | None]:
        """Unwind completed `val` through waiting explicit stack frames until another sub-call or root return."""

        while stk:
            frame = stk.pop()
            fkind = frame[0]

            if fkind == 0:
                (
                    _,
                    f_sl,
                    f_msk,
                    f_b,
                    f_i,
                    f_orig_il,
                    f_cur_l,
                    f_oldl,
                    f_oldt,
                    f_cls,
                    f_msks,
                    f_off,
                    f_op,
                    f_msk1,
                ) = frame

                if req(val, R):
                    val = self._bail(f_sl, f_msk, f_orig_il, f_oldl, f_oldt)
                    continue

                r_fin, nc = self._finish_must_alias(
                    stk,
                    f_sl,
                    f_msk,
                    f_b,
                    f_i,
                    f_orig_il,
                    f_cur_l,
                    f_oldl,
                    f_oldt,
                    f_cls,
                    f_msks,
                    f_off,
                    f_op,
                    f_msk1,
                    val,
                )
                if nc is not None:
                    return val, nc

                check(r_fin is not None)
                val = nn(r_fin)

            elif fkind == 1:
                (
                    _,
                    f_sl,
                    f_msk,
                    f_orig_il,
                    f_cur_l,
                    f_oldl,
                    f_oldt,
                    f_cls,
                    f_msks,
                    f_r,
                ) = frame

                if req(val, R):
                    val = self._bail(f_sl, f_msk, f_orig_il, f_oldl, f_oldt)
                    continue

                r_comb = self._iins(f_cls, O.or_, f_r, val, f_cur_l)
                if f_msk == f_msks:
                    r_comb = self._cast(r_comb, f_sl.cls, f_cur_l)
                val = r_comb

            else:
                (
                    _,
                    f_sl,
                    f_msk,
                    f_b,
                    f_orig_il,
                    f_cur_l,
                    f_oldl,
                    f_oldt,
                    f_cls,
                    f_msks,
                    f_r,
                    f_p,
                    f_np,
                ) = frame

                if req(val, R):
                    val = self._bail(f_sl, f_msk, f_orig_il, f_oldl, f_oldt)
                    continue

                f_p.arg.append(val)
                f_p.blk.append(f_b.pred[f_np])
                nxt_np = f_np + 1
                if nxt_np < f_b.npred:
                    bp = f_b.pred[nxt_np]
                    if (
                        bp.s2 is None and
                        bp.targets is None and
                        f_cur_l.type != LNOLOAD and
                        bp.loop < nn(f_cur_l.blk).loop
                    ):
                        ltype = LLOAD
                    else:
                        ltype = LNOLOAD

                    stk.append((
                        2,
                        f_sl,
                        f_msk,
                        f_b,
                        f_orig_il,
                        f_cur_l,
                        f_oldl,
                        f_oldt,
                        f_cls,
                        f_msks,
                        f_r,
                        f_p,
                        nxt_np,
                    ))

                    return val, (f_sl, f_msks, bp, None, _Loc(ltype, bp.nins, bp))

                if f_msk != f_msks:
                    val = self._maskref(f_cls, f_r, f_msk, f_cur_l)
                else:
                    val = f_r

        return val, None

    def _def(self, sl: _Slice, msk: int, b: Blk, iidx: int | None, il: _Loc) -> Ref:  # noqa: C901
        """
        Iterative search returning a ref containing the contents of the slice passed as argument; all the bits set to 0
        in the mask argument are zeroed in the result. The returned ref has an integer class when the mask does not
        cover all the bits of the slice, otherwise it has class sl.cls. Returns R on failure.
        """

        # invariants:
        # -1- b dominates il.blk; so we can use temporaries of b in il.blk
        # -2- if il.type != LNoLoad, then il.blk postdominates the original load; so it is safe to load in il.blk
        # -3- if il.type != LNoLoad, then b postdominates il.blk (and by 2, the original load)
        #
        # (-1- holds by construction - b is il.blk, or was reached from a block that dominates it through that block's
        # only predecessor - so it is not checked: the walk up the dominators would be as long as the search is deep,
        # at every step of it.)
        curf = self._curf
        ilog = self._ilog

        # Frame kinds for the explicit call stack (0 = blit0, 1 = partial mask remainder, 2 = multi-pred phi).
        # Single-predecessor walks (`b.npred == 1`) run as an inner loop in the same frame without pushing.
        stk: list[tuple[ta.Any, ...]] = []

        call_sl: _Slice = sl
        call_msk: int = msk
        call_b: Blk = b
        call_iidx: int | None = iidx
        call_il: _Loc = il
        steps = 0

        while True:
            # Enter a fresh `_def(call_sl, call_msk, call_b, call_iidx, call_il)` invocation.
            cur_sl = call_sl
            cur_msk = call_msk
            cur_b = call_b
            cur_iidx = call_iidx
            orig_il = call_il
            cur_l = call_il
            oldl = len(ilog)
            oldt = len(curf.tmp)
            cls = KL if cur_sl.sz > 4 else KW
            msks = _mask(cur_sl.sz)
            kb = _NOT_YET
            esc: bool | None = None

            ret: Ref | None = None
            next_call: tuple[_Slice, int, Blk, int | None, _Loc] | None = None

            # Inner tail-loop for single-predecessor (`npred == 1`) chains.
            while True:
                bins = cur_b.ins
                i = len(bins) if cur_iidx is None else cur_iidx
                cur_iidx = None

                found_action = False
                while i > 0:
                    i -= 1
                    ins = bins[i]
                    op = ins.op
                    if kb == _NOT_YET:
                        kb = self._killbase(cur_sl)
                    to = ins.to
                    if ref_val(to) == kb and ref_type(to) == RTMP:
                        ret = self._bail(cur_sl, cur_msk, orig_il, oldl, oldt)
                        found_action = True
                        break
                    kind = _MEMKIND[op]
                    if kind == _MXXX:
                        continue

                    if kind == _MBARRIER:
                        if esc is None:
                            esc = escapes(cur_sl.ref, curf)
                        if esc:
                            ret = self._bail(cur_sl, cur_msk, orig_il, oldl, oldt)
                            found_action = True
                            break
                        continue

                    ld = kind == _MLOAD
                    r = R
                    if ld:
                        sz = _LOADSZ[op]
                        if sz < 0:
                            sz = 8 if ins.cls & 1 else 4
                        r1 = ins.arg0
                        r = to

                    elif kind == _MSTORE:
                        sz = STORESZ[op]
                        r1 = ins.arg1
                        r = ins.arg0

                    else:
                        check(rtype(ins.arg0) == RINT)
                        sz = abs(rsval(ins.arg0))
                        check(i > 0)
                        i -= 1
                        ins = bins[i]
                        check(ins.op == O.blit0)
                        r1 = ins.arg1

                    steps += 1
                    if steps > _MAX_DEF_STEPS:
                        ret = self._bail(cur_sl, cur_msk, orig_il, oldl, oldt)
                        found_action = True
                        break

                    res, off = alias(cur_sl.ref, cur_sl.off, cur_sl.sz, r1, sz, curf)
                    if res == MUST_ALIAS:
                        sl1 = _Slice(cur_sl.ref, cur_sl.off, cur_sl.sz, cur_sl.cls)
                        if ins.op == O.blit0:
                            sl1.ref = ins.arg0
                            if off >= 0:
                                check(off < sz)
                                sl1.off = off
                                sz -= off
                                off = 0
                            else:
                                sl1.off = 0
                                sl1.sz += off

                            if sz > sl1.sz:
                                sz = sl1.sz
                            check(sz <= 8)
                            sl1.sz = sz

                        if off < 0:
                            off = -off
                            msk1 = (_mask(sz) << (8 * off)) & MASK64 & msks
                            sh_op = O.shl
                        else:
                            msk1 = (_mask(sz) >> (8 * off)) & msks
                            sh_op = O.shr

                        if (msk1 & cur_msk) == 0:
                            continue

                        if ins.op == O.blit0:
                            stk.append((
                                0,
                                cur_sl,
                                cur_msk,
                                cur_b,
                                i,
                                orig_il,
                                cur_l,
                                oldl,
                                oldt,
                                cls,
                                msks,
                                off,
                                sh_op,
                                msk1,
                            ))
                            next_call = (sl1, _mask(sz), cur_b, i, cur_l)
                            found_action = True
                            break

                        ret, next_call = self._finish_must_alias(
                            stk,
                            cur_sl,
                            cur_msk,
                            cur_b,
                            i,
                            orig_il,
                            cur_l,
                            oldl,
                            oldt,
                            cls,
                            msks,
                            off,
                            sh_op,
                            msk1,
                            r,
                        )
                        found_action = True
                        break

                    if res == MAY_ALIAS:
                        if ld:
                            continue
                        ret = self._bail(cur_sl, cur_msk, orig_il, oldl, oldt)
                        found_action = True
                        break

                    check(res == NO_ALIAS)

                if found_action:
                    break

                if (phi_r := self._find_phi_hit(cur_b, cur_sl, cur_msk, cls, msks, cur_l)) is not None:
                    ret = phi_r
                    break

                killed = False
                p = cur_b.phi
                while p is not None:
                    if kb == _NOT_YET:
                        kb = self._killbase(cur_sl)

                    if ref_val(p.to) == kb and ref_type(p.to) == RTMP:
                        # scanning predecessors in that case would be unsafe
                        ret = self._bail(cur_sl, cur_msk, orig_il, oldl, oldt)
                        killed = True
                        break

                    p = p.link
                if killed:
                    break

                if cur_b.npred == 0:
                    ret = self._bail(cur_sl, cur_msk, orig_il, oldl, oldt)
                    break

                if cur_b.npred == 1:
                    bp = cur_b.pred[0]
                    check(bp.loop >= nn(cur_l.blk).loop)
                    if (bp.s2 is not None or bp.targets is not None) and cur_l.type != LNOLOAD:
                        cur_l = _Loc(LNOLOAD, cur_l.off, cur_l.blk)
                    cur_b = bp
                    continue

                # cur_b.npred >= 2: insert phi and traverse predecessors iteratively via stack.
                r = new_tmp('ld', cur_sl.cls, curf)
                p = new_phi(curf, to=r, cls=cur_sl.cls)
                ist = _Insert(
                    isphi=True,
                    bid=cur_b.id,
                    phi_m=_Slice(cur_sl.ref, cur_sl.off, cur_sl.sz, cur_sl.cls),
                    phi_p=p,
                )
                ilog.append(ist)
                self._phi_by_bid.setdefault(cur_b.id, []).append(ist)
                bp0 = cur_b.pred[0]
                if bp0.s2 is None and bp0.targets is None and cur_l.type != LNOLOAD and bp0.loop < nn(cur_l.blk).loop:
                    ltype = LLOAD
                else:
                    ltype = LNOLOAD

                stk.append((
                    2,
                    cur_sl,
                    cur_msk,
                    cur_b,
                    orig_il,
                    cur_l,
                    oldl,
                    oldt,
                    cls,
                    msks,
                    r,
                    p,
                    0,
                ))

                next_call = (cur_sl, msks, bp0, None, _Loc(ltype, bp0.nins, bp0))
                break

            if next_call is not None:
                call_sl, call_msk, call_b, call_iidx, call_il = next_call
                continue

            check(ret is not None)
            val, resumed_call = self._unwind_def(stk, nn(ret))
            if resumed_call is not None:
                call_sl, call_msk, call_b, call_iidx, call_il = resumed_call
                continue

            return val

    def load_opt(self, fn: Fn) -> bool:
        """Require rpo ssa alias."""

        self._curf = fn
        ilog = self._ilog
        ilog.clear()
        self._phi_by_bid.clear()
        self._inum = 0
        found: list[Ins] = []  # the loads whose contents were found: their second argument has them
        b = fn.start
        while b is not None:
            for n, i in enumerate(b.ins):
                sz = _LOADSZ[i.op]
                if not sz or i.cls == KV:
                    continue
                if sz < 0:
                    sz = 8 if i.cls & 1 else 4
                sl = _Slice(i.arg0, 0, sz, i.cls)
                l = _Loc(LROOT, n, b)
                self._rebase(sl)
                i.arg1 = r = self._def(sl, _mask(sz), b, n, l)
                if ref_type(r) != RTMP or ref_val(r) != 0:
                    found.append(i)
            b = b.link

        changed = bool(found or ilog)
        for i in found:
            ext = O.extsb + (i.op - O.loadsb)
            if i.op in (O.loadsb, O.loadub, O.loadsh, O.loaduh):
                i.op = ext

            elif i.op in (O.loadsw, O.loaduw) and i.cls == KL:
                i.op = ext

            else:
                check(i.op in (O.loadsw, O.loaduw, O.load))
                i.op = O.copy

            i.arg0 = i.arg1
            i.arg1 = R

        # like C's qsort: phis of one block compare equal and keep insertion order (stable sort)
        ilog.sort(key=lambda ist: (ist.bid, 0, 0, 0) if ist.isphi else (ist.bid, 1, ist.off, ist.num))

        li = 0
        nlog = len(ilog)
        for n in range(fn.nblk):
            if li >= nlog:
                break
            if ilog[li].bid != n:
                continue  # (nothing goes in this block: it keeps its instructions as they are)
            b = fn.rpo[n]
            while li < nlog and ilog[li].bid == n and ilog[li].isphi:
                p = nn(ilog[li].phi_p)
                p.link = b.phi
                b.phi = p
                li += 1

            bins = b.ins
            nins = len(bins)
            ib: list[Ins] = []
            ni = 0
            while True:
                if li < nlog and ilog[li].bid == n and not ilog[li].isphi and ilog[li].off == ni:
                    ib.append(nn(ilog[li].ins))
                    li += 1
                else:
                    if ni == nins:
                        break
                    ib.append(bins[ni])
                    ni += 1

            b.ins = ib

        ilog.clear()
        self._phi_by_bid.clear()
        if self._dumper is not None and self._dumper.flags.mem:
            self._dumper.print_fn(fn, '\n> After load elimination:\n')

        return changed


def load_opt(fn: Fn, *, dumper: IrDumper | None = None) -> bool:
    return _LoadOpt(dumper=dumper).load_opt(fn)
