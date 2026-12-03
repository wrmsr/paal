"""
Register allocation — the translation of qbe's ``rega.c``.

Maps spilled-and-limited temporaries onto physical registers block by block (loop nests inside-out), propagating
hints, resolving parallel moves at block boundaries into copy/swap chains, and inserting new blocks on edges that
need them.
"""
import sys
import typing as ta

from ..utils import dataclasses as dc
from . import dump
from .bits import bit
from .bits import wrap32
from .cfg import iter_blks
from .cfg import new_blk
from .check import check
from .check import die
from .check import nn
from .ops import NOP
from .ops import J
from .ops import O
from .ops import optab
from .types import RMEM
from .types import RSLOT
from .types import RTMP
from .types import SLOT
from .types import TMP
from .types import TMP0
from .types import Blk
from .types import Fn
from .types import Ins
from .types import Mem
from .types import R
from .types import Ref
from .types import Tmp
from .types import is_reg
from .types import kbase
from .types import req
from .types import rtype
from .util import Context
from .util import emit
from .util import emiti
from .util import idup
from .util import phicls


##


_NPM = 64  # max copies in a parallel move

_TWO_ADDR: ta.Sequence[bool] = tuple(
    op in (O.add, O.sub, O.and_, O.or_, O.xor, O.mul, O.shl, O.shr, O.sar, O.neg)
    for op in range(NOP)
)
_COMMUTES: ta.Sequence[bool] = tuple(bool(optab[op].commutes) for op in range(NOP))


class _RMap:
    __slots__ = (
        'tr',
        'rt',
        'w',
        'rmask',
    )

    def __init__(self) -> None:
        super().__init__()

        self.tr: dict[int, int] = {}  # insertion-ordered temp -> register (preserves qbe list order)
        self.rt: list[int] = [0] * TMP0  # register -> temp (for O(1) eviction in _move)
        self.w: list[int] = [0] * TMP0  # wait list, for unmatched hints
        self.rmask: int = 0  # bitmask of allocated registers

    @property
    def n(self) -> int:
        return len(self.tr)


@dc.dataclass(slots=True)
class _Pm:
    src: Ref = R
    dst: Ref = R
    cls: int = 0


_TO_MOVE = 0
_MOVING = 1
_MOVED = 2


class _RefSlot:
    """A C `Ref *` — a mutable slot holding a ref (instruction arg or addressing-mode field)."""

    __slots__ = (
        'obj',
        'key',
    )

    def __init__(self, obj: ta.Any, key: ta.Any) -> None:
        super().__init__()

        self.obj = obj
        self.key = key

    def get(self) -> Ref:
        if isinstance(self.key, int):
            return self.obj.arg[self.key]
        return getattr(self.obj, self.key)

    def set(self, r: Ref) -> None:
        if isinstance(self.key, int):
            self.obj.arg[self.key] = r
        else:
            setattr(self.obj, self.key, r)


class _Rega:
    def __init__(self, ctx: Context) -> None:
        super().__init__()

        self._ctx = ctx

        self._regu: int = 0  # registers used
        self._tmp: list[Tmp] = []  # function temporaries
        self._mem: list[Mem] = []  # function mem references

        self._pm: list[_Pm] = []  # parallel move constructed
        self._loop: int = 0  # current loop level

        self._stmov: int = 0  # stats: added moves
        self._stblk: int = 0  # stats: added blocks

        # the target's register ranges (read at every mapping added: a few hundred thousand times a large function)
        t_ = ctx.T
        self._gpr0 = t_.gpr0
        self._gpr1 = t_.gpr0 + t_.ngpr
        self._fpr0 = t_.fpr0
        self._fpr1 = t_.fpr0 + t_.nfpr
        self._nreg = t_.ngpr + t_.nfpr
        self._two_addr = t_.name.startswith('amd64')
        rsave_mask = 0
        for rs in t_.rsave:
            rsave_mask |= 1 << rs
        self._rsave_mask = rsave_mask & ~t_.rglob
        self._gpr_mask = ((1 << self._gpr1) - (1 << self._gpr0)) & ~t_.rglob
        self._fpr_mask = ((1 << self._fpr1) - (1 << self._fpr0)) & ~t_.rglob

    def _hint(self, t: int) -> int:
        tmp = self._tmp
        if tmp[t].phi:
            return tmp[phicls(t, tmp)].hint.r
        return tmp[t].hint.r

    def _sethint(self, t: int, r: int) -> None:
        p = self._tmp[phicls(t, self._tmp)]
        if p.hint.r == -1 or p.hint.w > self._loop:
            p.hint.r = r
            p.hint.w = self._loop
            self._tmp[t].visit = -1

    def _rcopy(self, ma: _RMap, mb: _RMap) -> None:
        ma.tr = mb.tr.copy()
        ma.rt = mb.rt.copy()
        ma.w = mb.w.copy()
        ma.rmask = mb.rmask

    def _rfind(self, m: _RMap, t: int) -> int:
        return m.tr.get(t, -1)

    def _rref(self, m: _RMap, t: int) -> Ref:
        r = m.tr.get(t, -1)
        if r == -1:
            s = self._tmp[t].slot
            check(s != -1, 'should have spilled')
            return SLOT(s)

        return TMP(r)

    def _radd(self, m: _RMap, t: int, r: int) -> None:
        tr = m.tr
        if not (t >= TMP0 or t == r):
            check(False, 'invalid temporary')
        if not ((self._gpr0 <= r < self._gpr1) or (self._fpr0 <= r < self._fpr1)):
            check(False, 'invalid register')
        if t in tr:
            check(False, 'temporary has mapping')
        if (m.rmask >> r) & 1:
            check(False, 'register already allocated')
        if len(tr) > self._nreg:
            check(False, 'too many mappings')
        tr[t] = r
        m.rt[r] = t
        m.rmask |= 1 << r

        self._regu |= 1 << r

    def _ralloctry(self, m: _RMap, t: int, try_: bool) -> Ref:
        rmask = m.rmask
        if t < TMP0:
            if not (rmask >> t) & 1:
                check(False)
            return TMP(t)

        r_cur = m.tr.get(t)
        if r_cur is not None:
            return TMP(r_cur)
        tmp = self._tmp
        r = tmp[t].visit
        # (a register, where it is one: `visit` and a hint's `r` are -1 or a register, of this class)
        if r == -1 or (rmask >> r) & 1:
            r = self._hint(t)

        # The registers something else takes at some point of this temporary's life (the spiller's record: every
        # caller-save register, for one that lives across a call; an argument register while a call's arguments
        # are set up). QBE looked at these only when the hinted register was busy. But a hint is where the value
        # came from or goes to once - a parameter's register, a call argument's - and a temporary kept there
        # across a call is moved off it before the call and back after, every time (docs/69: a quarter of the
        # instructions rote's code executed were register-to-register moves). So a register that is never taken
        # from under it is preferred to the hint; the hint decides among the rest.
        avoid = tmp[phicls(t, tmp)].hint.m
        if r == -1 or ((rmask | avoid) >> r) & 1:
            if kbase(tmp[t].cls) == 0:
                r0 = self._gpr0
                r1 = self._gpr1
            else:
                r0 = self._fpr0
                r1 = self._fpr1

            regs = avoid | rmask
            for rr in range(r0, r1):
                if not (regs >> rr) & 1:
                    r = rr
                    break
            else:
                if r == -1 or (rmask >> r) & 1:
                    if try_:
                        return R

                    for r in range(r0, r1):
                        if not (rmask >> r) & 1:
                            break
                    else:
                        return die('no more regs')

        self._radd(m, t, r)
        self._sethint(t, r)
        tmp[t].visit = r
        h = self._hint(t)
        if h != -1 and h != r and not (avoid >> h) & 1:
            m.w[h] = t
        return TMP(r)

    def _ralloc(self, m: _RMap, t: int) -> Ref:
        return self._ralloctry(m, t, False)

    def _rfree(self, m: _RMap, t: int) -> int:
        if not (t >= TMP0 or not (bit(t) & self._ctx.T.rglob)):
            check(False)
        r = m.tr.pop(t, -1)
        if r == -1:
            return -1
        m.rmask &= ~(1 << r)
        m.rt[r] = 0
        if not (t >= TMP0 or t == r):
            check(False)
        return r

    def _mdump(self, m: _RMap) -> None:
        for t, r in m.tr.items():
            if t >= TMP0:
                sys.stderr.write(f' ({self._tmp[t].name}, R{r})')

        sys.stderr.write('\n')

    def _pmadd(self, src: Ref, dst: Ref, k: int) -> None:
        if len(self._pm) == _NPM:
            die('no more pm slots')
        self._pm.append(_Pm(src, dst, k))

    def _pmrec(self, status: list[int], i: int, k: list[int], live_regs: int) -> int:
        # note, this routine might emit too many large instructions
        if req(self._pm[i].src, self._pm[i].dst):
            status[i] = _MOVED
            return -1

        check(kbase(self._pm[i].cls) == kbase(k[0]))
        k[0] |= self._pm[i].cls  # (Kw|Kl) == Kl and (Ks|Kd) == Kd
        for j in range(len(self._pm)):  # noqa: B007
            if req(self._pm[j].dst, self._pm[i].src):
                break
        else:
            j = len(self._pm)

        s = _MOVED if j == len(self._pm) else status[j]
        if s == _MOVING:
            # On 3-address RISC targets (arm64/rv64), O.swap expands to 3 movs via ip0, so a k-cycle (k >= 3)
            # broken with a free scratch register takes k+1 movs instead of 3*(k-1). Only pick a register that is
            # already used in the function or caller-saved so prologue/epilogue saves never grow.
            if not self._two_addr:
                cyc = [j]
                u = j
                while u != i:
                    for nxt in range(len(self._pm)):
                        if req(self._pm[nxt].dst, self._pm[u].src):
                            u = nxt
                            break

                    cyc.append(u)

                if len(cyc) >= 3:
                    bank = self._gpr_mask if kbase(k[0]) == 0 else self._fpr_mask
                    avail = (self._regu | self._rsave_mask) & bank & ~live_regs
                    if avail:
                        t_reg = (avail & -avail).bit_length() - 1
                        self._regu |= 1 << t_reg
                        c_last = self._pm[i].cls
                        emit(self._ctx, O.copy, c_last, self._pm[i].dst, TMP(t_reg), R)
                        for u in reversed(cyc[:-1]):
                            emit(self._ctx, O.copy, self._pm[u].cls, self._pm[u].dst, self._pm[u].src, R)
                        emit(self._ctx, O.copy, c_last, TMP(t_reg), self._pm[j].dst, R)
                        for u in cyc:
                            status[u] = _MOVED
                        return -(j + 2)

            c = j  # start of cycle
            emit(self._ctx, O.swap, k[0], R, self._pm[i].src, self._pm[i].dst)

        elif s == _TO_MOVE:
            status[i] = _MOVING
            c = self._pmrec(status, j, k, live_regs)
            if c <= -2:
                # Cycle already emitted via a scratch register; unwind silently until its entry node.
                return -1 if c == -(i + 2) else c

            if c == i:
                c = -1  # end of cycle

            elif c != -1:
                emit(self._ctx, O.swap, k[0], R, self._pm[i].src, self._pm[i].dst)

            else:
                emit(self._ctx, O.copy, self._pm[i].cls, self._pm[i].dst, self._pm[i].src, R)

        elif s == _MOVED:
            c = -1
            emit(self._ctx, O.copy, self._pm[i].cls, self._pm[i].dst, self._pm[i].src, R)

        else:
            c = die('unreachable')

        status[i] = _MOVED
        return c

    def _pmgen(self, live_regs: int = 0) -> None:
        used = live_regs | self._ctx.T.rglob
        for pm in self._pm:
            if pm.src.type == RTMP and 0 < pm.src.val < TMP0:
                used |= 1 << pm.src.val
            if pm.dst.type == RTMP and 0 < pm.dst.val < TMP0:
                used |= 1 << pm.dst.val

        status = [_TO_MOVE] * len(self._pm)
        for i in range(len(self._pm)):
            if status[i] == _TO_MOVE:
                self._pmrec(status, i, [self._pm[i].cls], used)

    def _move(self, r: int, to: Ref, m: _RMap) -> None:
        to_r = to.type == RTMP and to.val == 0  # req(to, R)
        rfreed = -1 if to_r else self._rfree(m, to.val)
        if (m.rmask >> r) & 1:
            # r is used and not by to
            check(rfreed != r)
            t = m.rt[r]
            self._rfree(m, t)
            m.rmask |= 1 << r
            self._ralloc(m, t)
            m.rmask &= ~(1 << r)

        t = r if to_r else to.val
        self._radd(m, t, r)

    def _regcpy(self, i: Ins) -> bool:
        return i.op == O.copy and is_reg(i.arg[0])

    def _dopm(self, b: Blk, idx: int, m: _RMap) -> int:
        t_ = self._ctx.T
        m0_tr = m.tr.copy()
        m0_rmask = m.rmask
        m0_n = len(m0_tr)
        i1 = idx + 1
        i = idx + 1
        while True:
            i -= 1
            ins = b.ins[i]
            self._move(ins.arg[0].val, ins.to, m)
            if not (i != 0 and self._regcpy(b.ins[i - 1])):
                break

        check(m0_n <= len(m.tr))
        if i != 0 and b.ins[i - 1].op == O.call:
            def_ = nn(t_.retregs)(b.ins[i - 1].arg[1], None) | t_.rglob
            for rs in t_.rsave:
                if not (bit(rs) & def_):
                    self._move(rs, R, m)

        self._pm.clear()
        tmp = self._tmp
        for t, r1 in m.tr.items():
            s = tmp[t].slot
            r = m0_tr.get(t, -1)
            if r != -1:
                self._pmadd(TMP(r1), TMP(r), tmp[t].cls)

            elif s != -1:
                self._pmadd(TMP(r1), SLOT(s), tmp[t].cls)

        for ip in range(i, i1):
            ins = b.ins[ip]
            if not req(ins.to, R):
                self._rfree(m, ins.to.val)
            r = ins.arg[0].val
            if r not in m.tr:
                self._radd(m, r, r)

        self._pmgen(m.rmask | m0_rmask)
        return i

    def _prio1(self, r1: Ref, r2: Ref) -> bool:
        # trivial heuristic to begin with, later we can use the distance to the definition instruction
        return self._hint(r1.val) != -1

    def _insert(self, r: _RefSlot, rs: list[_RefSlot], p: int) -> None:
        if p < len(rs):
            rs[p] = r
        else:
            rs.append(r)

        i = p
        while i > 0 and self._prio1(r.get(), rs[i - 1].get()):
            rs[i] = rs[i - 1]
            rs[i - 1] = r
            i -= 1

    def _carve(self, b: Blk) -> tuple[bool, int, int]:
        """Sort key to peel hot loop nests inside out before `.cold` blocks so cold hints don't pollute hot code."""

        return (b.name.endswith('.cold'), -b.loop, -b.id)

    def _seed(self, b: Blk, cur: _RMap, beg: list[_RMap], done: list[bool]) -> None:
        """
        Start a block's end-of-block map from what its successors, where already allocated, begin with: a temporary
        live out of `b` takes the register the successor has it in (a phi's argument, the phi's), when that register
        is free. QBE left this to each temporary's memory of its last register (`visit`) and to hints; a block
        allocated in between - a cold one, where the register was taken - changes that memory, and the next block
        disagrees with its own successor: a move on the edge, every time it is taken. The successor that is not
        cold is asked first, then the one deeper in loops.
        """

        succs = [x for x in (b.s1, b.s2) if x is not None and done[x.id]]
        if len(succs) == 2:
            if succs[0] is succs[1]:
                del succs[1]

            elif (succs[1].name.endswith('.cold'), -succs[1].loop) < (succs[0].name.endswith('.cold'), -succs[0].loop):
                succs.reverse()

        tmp = self._tmp
        cur_tr = cur.tr
        out = b.out
        for sb in succs:
            m = beg[sb.id]
            m_tr = m.tr
            p = sb.phi
            while p is not None:
                if rtype(p.to) == RTMP and (r := m_tr.get(p.to.val, -1)) != -1 and not (cur.rmask >> r) & 1:
                    for u in range(p.narg):
                        src = p.arg[u]
                        if p.blk[u] is b:
                            # (this block's argument to the phi: where it is live out, in a register and free to go)
                            if rtype(src) == RTMP and src.val >= TMP0 and src.val not in cur_tr and out.has(src.val):
                                self._radd(cur, src.val, r)
                                tmp[src.val].visit = r

                            break

                p = p.link

            for t, r in m_tr.items():
                if t >= TMP0 and t not in cur_tr and out.has(t) and not (cur.rmask >> r) & 1:
                    self._radd(cur, t, r)
                    tmp[t].visit = r

    def rega(self, fn: Fn, *, cold_spills: ta.Mapping[tuple[int, int], list[int]] | None = None) -> None:
        """Register allocation; depends on rpo, phi, cost, (and obviously spill)."""

        # 1. setup
        self._stmov = 0
        self._stblk = 0
        self._regu = 0
        self._tmp = fn.tmp
        self._mem = fn.mem
        end = [_RMap() for _ in range(fn.nblk)]
        beg = [_RMap() for _ in range(fn.nblk)]
        cur = _RMap()

        self._loop = 2**31 - 1
        for t in range(fn.ntmp):
            self._tmp[t].hint.r = t if t < TMP0 else -1
            self._tmp[t].hint.w = self._loop
            self._tmp[t].visit = -1

        blk = sorted(iter_blks(fn), key=self._carve)
        done = [False] * fn.nblk
        b0 = nn(fn.start)
        for i in b0.ins:
            if i.op != O.copy or not is_reg(i.arg[0]):
                break
            check(rtype(i.to) == RTMP)
            self._sethint(i.to.val, i.arg[0].val)

        # 2. assign registers
        tmp = self._tmp
        hint = self._hint

        def prio2_key(t: int) -> tuple[bool, bool, int]:
            return (tmp[t].visit == -1, hint(t) == -1, -tmp[t].cost)

        for b in blk:
            n = b.id
            self._loop = b.loop
            cur.tr.clear()
            cur.rt = [0] * TMP0
            cur.w = [0] * TMP0
            cur.rmask = 0
            rl = list(b.out.iter_from(TMP0))
            if len(rl) > 1:
                rl.sort(key=prio2_key)

            for r in b.out:
                if r >= TMP0:
                    break
                self._radd(cur, r, r)

            if b.name.endswith('.cold') and b.npred > 0:
                # All hot blocks are already allocated; seed visit from already-allocated predecessors so
                # `.cold` blocks keep incoming values in their hot registers and avoid hot->cold edge-copy blocks.
                hot_preds = [p for p in b.pred if done[p.id] and not p.name.endswith('.cold')]
                preds_done = hot_preds or [p for p in b.pred if done[p.id]]
                if len(preds_done) == 1:
                    for t_p, r_p in end[preds_done[0].id].tr.items():
                        if t_p >= TMP0:
                            self._tmp[t_p].visit = r_p
                elif preds_done:
                    # Majority vote per temp across done predecessors.
                    votes: dict[int, dict[int, int]] = {}
                    for pb in preds_done:
                        for t_p, r_p in end[pb.id].tr.items():
                            if t_p >= TMP0:
                                vt = votes.get(t_p)
                                if vt is None:
                                    votes[t_p] = {r_p: 1}
                                else:
                                    vt[r_p] = vt.get(r_p, 0) + 1
                    for t_p, vt in votes.items():
                        self._tmp[t_p].visit = max(vt, key=vt.__getitem__)
            elif b.npred > 1:
                # For loop headers whose back-edge predecessor is already allocated (inner-out carve order),
                # seed visit from the back-edge before `_seed` so loop-carried values avoid back-edge copies.
                back = next((p for p in b.pred if p.id >= b.id and done[p.id] and not p.name.endswith('.cold')), None)
                if back is not None:
                    bm = end[back.id].tr
                    for t_p, r_p in bm.items():
                        if t_p >= TMP0:
                            self._tmp[t_p].visit = r_p
                    p_phi = b.phi
                    while p_phi is not None:
                        if rtype(p_phi.to) == RTMP and p_phi.to.val >= TMP0:
                            for u in range(p_phi.narg):
                                if p_phi.blk[u] is back:
                                    src = p_phi.arg[u]
                                    if rtype(src) == RTMP and (r_p := bm.get(src.val, -1)) != -1:
                                        self._tmp[p_phi.to.val].visit = r_p
                                    break
                        p_phi = p_phi.link

            self._seed(b, cur, beg, done)
            for t in rl:
                self._ralloctry(cur, t, True)
            for t in rl:
                self._ralloc(cur, t)
            self._rcopy(end[n], cur)
            self._doblk(b, cur)
            b.in_.r = cur.rmask
            b.in_.s = {t for t in cur.tr if t >= TMP0}
            p = b.phi
            while p is not None:
                if rtype(p.to) == RTMP:
                    b.in_.clr(p.to.val)
                p = p.link

            self._rcopy(beg[n], cur)
            done[n] = True

        # 3. emit copies shared by multiple edges to the same block
        for s in iter_blks(fn):
            if s.npred <= 1:
                continue
            m = beg[s.id]
            m_tr = m.tr
            ignore_cold = not s.name.endswith('.cold') and any(not pb.name.endswith('.cold') for pb in s.pred)

            # rl maps a register that is live at the beginning of s to the one used in all predecessors (if any, -1
            # otherwise)
            rl2 = [0] * TMP0

            # to find the register of a phi in a predecessor, we have to find the corresponding argument
            p = s.phi
            while p is not None:
                if rtype(p.to) == RTMP and (r := m_tr.get(p.to.val, -1)) != -1:
                    for u in range(p.narg):
                        b = p.blk[u]
                        if ignore_cold and b.name.endswith('.cold'):
                            continue
                        src = p.arg[u]
                        if rtype(src) != RTMP:
                            continue
                        x = end[b.id].tr.get(src.val, -1)
                        if x == -1:  # spilled
                            continue
                        rl2[r] = x if (not rl2[r] or rl2[r] == x) else -1

                    if rl2[r] == 0:
                        rl2[r] = -1

                p = p.link

            # process non-phis temporaries
            for t, r in m_tr.items():
                if rl2[r] or t < TMP0:  # TODO, remove this
                    continue

                for pb in s.pred:
                    if ignore_cold and pb.name.endswith('.cold'):
                        continue
                    x = end[pb.id].tr.get(t, -1)
                    if x == -1:  # spilled
                        continue
                    rl2[r] = x if (not rl2[r] or rl2[r] == x) else -1

                if rl2[r] == 0:
                    rl2[r] = -1

            self._pm.clear()
            for t, r in m_tr.items():
                x = rl2[r]
                check(x != 0 or t < TMP0)  # TODO, ditto
                if x > 0 and not (m.rmask >> x) & 1:
                    self._pmadd(TMP(x), TMP(r), self._tmp[t].cls)
                    m_tr[t] = x
                    m.rmask |= 1 << x

            self._ctx.curi = 0
            self._pmgen(m.rmask)
            j = -self._ctx.curi
            if j == 0:
                continue
            self._stmov += j
            s.ins = [x2.copy() for x2 in self._ctx.get_ins()] + s.ins

        if self._ctx.debug['R']:
            sys.stderr.write('\n> Register mappings:\n')
            for n in range(fn.nblk):
                b = fn.rpo[n]
                sys.stderr.write(f'\t{b.name:<10} beg')
                self._mdump(beg[n])
                sys.stderr.write('\t           end')
                self._mdump(end[n])

            sys.stderr.write('\n')

        # 4. emit remaining copies in new blocks
        blist: Blk | None = None
        b = nn(fn.start)
        while True:
            for sel in (0, 1):
                sb = b.s1 if sel == 0 else b.s2
                if sb is None:
                    break
                s = sb
                self._pm.clear()
                p = s.phi
                while p is not None:
                    dst = p.to
                    check(rtype(dst) in (RSLOT, RTMP))
                    skip = False
                    if rtype(dst) == RTMP:
                        r = self._rfind(beg[s.id], dst.val)
                        if r == -1:
                            skip = True
                        else:
                            dst = TMP(r)

                    if not skip:
                        u = 0
                        while p.blk[u] is not b:
                            u += 1
                            check(u < p.narg)

                        src = p.arg[u]
                        if rtype(src) == RTMP:
                            src = self._rref(end[b.id], src.val)
                        self._pmadd(src, dst, p.cls)

                    p = p.link

                for t in s.in_.iter_from(TMP0):
                    src = self._rref(end[b.id], t)
                    dst = self._rref(beg[s.id], t)
                    self._pmadd(src, dst, self._tmp[t].cls)

                extra = cold_spills.get((b.id, s.id)) if cold_spills else None
                self._ctx.curi = 0
                self._pmgen(end[b.id].rmask | beg[s.id].rmask)
                if self._ctx.curi == 0 and not extra:
                    continue
                edge_ins: list[Ins] = []
                if extra:
                    for tid in extra:
                        r = self._rfind(end[b.id], tid)
                        check(r != -1, 'cold-sunk spill temp not in register at hot->cold edge')
                        t_obj = self._tmp[tid]
                        edge_ins.append(Ins(O.storew + t_obj.cls, 0, R, [TMP(r), SLOT(t_obj.slot)]))

                if self._ctx.curi != 0:
                    edge_ins.extend(self._ctx.get_ins())
                b1 = new_blk(fn)
                # C int arithmetic: the sum wraps and the division truncates toward zero
                lsum = wrap32(b.loop + s.loop)
                b1.loop = -(-lsum // 2) if lsum < 0 else lsum // 2
                b1.link = blist
                blist = b1
                fn.nblk += 1
                b1.name = f'{b.name}_{s.name}'
                if (b.name.endswith('.cold') or s.name.endswith('.cold')) and not b1.name.endswith('.cold'):
                    b1.name = f'{b1.name}.cold'
                self._stmov += len(edge_ins)
                self._stblk += 1
                idup(b1, edge_ins)
                b1.jmp.type = J.jmp
                b1.s1 = s
                if sel == 0:
                    b.s1 = b1
                else:
                    b.s2 = b1

            if b.link is None:
                b.link = blist
                break

            b = b.link

        for b in iter_blks(fn):
            b.phi = None
        fn.reg = self._regu

        if self._ctx.debug['R']:
            sys.stderr.write('\n> Register allocation statistics:\n')
            sys.stderr.write(f'\tnew moves:  {self._stmov}\n')
            sys.stderr.write(f'\tnew blocks: {self._stblk}\n')
            sys.stderr.write('\n> After register allocation:\n')
            dump.print_fn(self._ctx, fn, sys.stderr)

    def _doblk(self, b: Blk, cur: _RMap) -> None:
        ctx = self._ctx
        t_ = ctx.T
        rglob = t_.rglob
        insb = ctx.insb
        mem = self._mem
        call = O.call
        copy = O.copy
        casb = O.casb
        xcasb = O.xcasb
        if rtype(b.jmp.arg) == RTMP:
            b.jmp.arg = self._ralloc(cur, b.jmp.arg.val)
        ctx.curi = 0
        ins = b.ins
        idx = len(ins)
        while idx != 0:
            idx -= 1
            emiti(ctx, ins[idx], copy=False)
            ipos = ctx.curi
            i = insb[ipos]
            op = i.op
            arg = i.arg
            a0 = arg[0]
            rf = -1
            if op == call:
                rs = nn(t_.argregs)(arg[1], None) | rglob
                for rsv in t_.rsave:
                    if not ((rs >> rsv) & 1):
                        self._rfree(cur, rsv)

            elif op == copy and a0.type == RTMP and 0 < a0.val < TMP0:  # _regcpy(i)
                ctx.curi += 1
                idx = self._dopm(b, idx, cur)
                self._stmov += ipos + 1 - ctx.curi
                continue

            else:
                to = i.to
                r = to.val
                if to.type == RTMP:
                    if op == copy and 0 < r < TMP0 and a0.type == RTMP and a0.val != 0:  # is_reg(i.to), a temp copied
                        self._sethint(a0.val, r)

                    if r != 0 and not (r < TMP0 and ((rglob >> r) & 1)):  # not req(i.to, R)
                        rf = self._rfree(cur, r)
                        if rf == -1:
                            check(not r < TMP0)  # not is_reg(i.to)
                            if op in (casb, xcasb):
                                i.to = R
                            else:
                                ctx.curi += 1
                                continue
                        else:
                            i.to = TMP(rf)
                            if op == copy:
                                if (
                                        a0.type == RTMP
                                        and a0.val >= TMP0
                                        and a0.val not in cur.tr
                                        and self._tmp[a0.val].visit == -1
                                        and self._hint(a0.val) == -1
                                        and kbase(self._tmp[a0.val].cls) == kbase(i.cls)
                                        and not ((self._tmp[phicls(a0.val, self._tmp)].hint.m >> rf) & 1)
                                ):
                                    self._tmp[a0.val].visit = rf

                            elif self._two_addr and _TWO_ADDR[op]:
                                if (
                                        a0.type == RTMP
                                        and a0.val >= TMP0
                                        and a0.val not in cur.tr
                                        and self._tmp[a0.val].visit == -1
                                        and self._hint(a0.val) == -1
                                        and kbase(self._tmp[a0.val].cls) == kbase(i.cls)
                                        and not ((self._tmp[phicls(a0.val, self._tmp)].hint.m >> rf) & 1)
                                ):
                                    self._tmp[a0.val].visit = rf

                                elif (
                                        _COMMUTES[op]
                                        and arg[1].type == RTMP
                                        and arg[1].val >= TMP0
                                        and arg[1].val not in cur.tr
                                        and self._tmp[arg[1].val].visit == -1
                                        and self._hint(arg[1].val) == -1
                                        and kbase(self._tmp[arg[1].val].cls) == kbase(i.cls)
                                        and not ((self._tmp[phicls(arg[1].val, self._tmp)].hint.m >> rf) & 1)
                                ):
                                    self._tmp[arg[1].val].visit = rf
                else:
                    check(False)  # check(rtype(i.to) == RTMP), of a result that is not R

            a1 = arg[1]
            t0, t1 = a0.type, a1.type
            if t0 != RMEM and t1 != RMEM:
                has0 = t0 == RTMP and a0.val != 0
                has1 = t1 == RTMP and a1.val != 0
                if has0 and has1:
                    if self._hint(a1.val) != -1:
                        arg[1] = self._ralloc(cur, a1.val)
                        arg[0] = self._ralloc(cur, a0.val)
                    else:
                        arg[0] = self._ralloc(cur, a0.val)
                        arg[1] = self._ralloc(cur, a1.val)

                elif has0:
                    arg[0] = self._ralloc(cur, a0.val)

                elif has1:
                    arg[1] = self._ralloc(cur, a1.val)

                if op == copy and req(i.to, arg[0]):
                    ctx.curi += 1

                if rf != -1 and (t := cur.w[rf]) != 0:
                    if not ((cur.rmask >> rf) & 1) and self._hint(t) == rf and (rt2 := self._rfree(cur, t)) != -1:
                        self._tmp[t].visit = -1
                        self._ralloc(cur, t)
                        check((cur.rmask >> rf) & 1)
                        emit(self._ctx, O.copy, self._tmp[t].cls, TMP(rt2), TMP(rf), R)
                        self._stmov += 1
                        cur.w[rf] = 0
                        rt2_ref = TMP(rt2)
                        if has0 and req(arg[0], rt2_ref):
                            arg[0] = TMP(rf)
                        if has1 and req(arg[1], rt2_ref):
                            arg[1] = TMP(rf)

                continue

            ra: list[_RefSlot] = []
            nr = 0
            need_disjoint = rf != -1 and self._two_addr and arg[1].type == RMEM
            if need_disjoint:
                if arg[0].type == RTMP and arg[0].val != 0:
                    arg[0] = self._ralloc(cur, arg[0].val)
                need_disjoint = not req(arg[0], TMP(rf))
                m = mem[arg[1].val]
                if m.base.type == RTMP and m.base.val != 0:
                    self._insert(_RefSlot(m, 'base'), ra, nr)
                    nr += 1
                if m.index.type == RTMP and m.index.val != 0:
                    self._insert(_RefSlot(m, 'index'), ra, nr)
                    nr += 1
                if need_disjoint:
                    cur.rmask |= bit(rf)
                try:
                    for x in range(nr):
                        ra[x].set(self._ralloc(cur, ra[x].get().val))
                finally:
                    if need_disjoint:
                        cur.rmask &= ~bit(rf)
            else:
                for x in range(2):
                    a = arg[x]
                    rt = a.type
                    if rt == RMEM:  # (rtype differs from .type only for the null ref, an RTMP)
                        m = mem[a.val]
                        if m.base.type == RTMP and m.base.val != 0:
                            self._insert(_RefSlot(m, 'base'), ra, nr)
                            nr += 1

                        if m.index.type == RTMP and m.index.val != 0:
                            self._insert(_RefSlot(m, 'index'), ra, nr)
                            nr += 1

                    elif rt == RTMP and a.val != 0:
                        self._insert(_RefSlot(i, x), ra, nr)
                        nr += 1

                for x in range(nr):
                    ra[x].set(self._ralloc(cur, ra[x].get().val))

            if op == copy and req(i.to, arg[0]):
                ctx.curi += 1

            # try to change the register of a hinted temporary if rf is available
            if not need_disjoint and rf != -1 and (t := cur.w[rf]) != 0:
                if not ((cur.rmask >> rf) & 1) and self._hint(t) == rf and (rt2 := self._rfree(cur, t)) != -1:
                    self._tmp[t].visit = -1
                    self._ralloc(cur, t)
                    check((cur.rmask >> rf) & 1)
                    emit(self._ctx, O.copy, self._tmp[t].cls, TMP(rt2), TMP(rf), R)
                    self._stmov += 1
                    cur.w[rf] = 0
                    for x in range(nr):
                        if req(ra[x].get(), TMP(rt2)):
                            ra[x].set(TMP(rf))
                    # one could iterate this logic with the newly freed rt, but in this case the above loop must be
                    # changed

        b.ins = self._ctx.get_ins()


def rega(ctx: Context, fn: Fn, *, cold_spills: ta.Mapping[tuple[int, int], list[int]] | None = None) -> None:
    _Rega(ctx).rega(fn, cold_spills=cold_spills)
