"""
Register allocation — the translation of qbe's ``rega.c``.

Maps spilled-and-limited temporaries onto physical registers block by block (loop nests inside-out), propagating
hints, resolving parallel moves at block boundaries into copy/swap chains, and inserting new blocks on edges that
need them.
"""
import dataclasses as dc
import sys
import typing as ta

from . import util
from .bits import bit
from .bits import wrap32
from .cfg import iter_blks
from .cfg import new_blk
from .check import check
from .check import die
from .check import nn
from .ops import J
from .ops import O
from .types import NINS
from .types import RMEM
from .types import RSLOT
from .types import RTMP
from .types import SLOT
from .types import TMP
from .types import TMP0
from .types import Blk
from .types import BSet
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
from .util import debug
from .util import emit
from .util import emiti
from .util import idup
from .util import phicls


##

_NPM = 64  # max copies in a parallel move


class _RMap:
    __slots__ = ('t', 'r', 'w', 'b')

    def __init__(self, ntmp: int = 0) -> None:
        super().__init__()

        self.t: list[int] = []
        self.r: list[int] = []
        self.w: list[int] = [0] * TMP0  # wait list, for unmatched hints
        self.b = BSet(ntmp)

    @property
    def n(self) -> int:
        return len(self.t)


_regu: int = 0  # registers used
_tmp: list[Tmp] = []  # function temporaries
_mem: list[Mem] = []  # function mem references


@dc.dataclass(slots=True)
class _Pm:
    src: Ref = R
    dst: Ref = R
    cls: int = 0


_pm: list[_Pm] = []  # parallel move constructed
_loop: int = 0  # current loop level

_stmov: int = 0  # stats: added moves
_stblk: int = 0  # stats: added blocks


def _hint(t: int) -> int:
    return _tmp[phicls(t, _tmp)].hint.r


def _sethint(t: int, r: int) -> None:
    p = _tmp[phicls(t, _tmp)]
    if p.hint.r == -1 or p.hint.w > _loop:
        p.hint.r = r
        p.hint.w = _loop
        _tmp[t].visit = -1


def _rcopy(ma: _RMap, mb: _RMap) -> None:
    ma.t = list(mb.t)
    ma.r = list(mb.r)
    ma.w = list(mb.w)
    ma.b.copy(mb.b)


def _rfind(m: _RMap, t: int) -> int:
    for i in range(m.n):
        if m.t[i] == t:
            return m.r[i]
    return -1


def _rref(m: _RMap, t: int) -> Ref:
    r = _rfind(m, t)
    if r == -1:
        s = _tmp[t].slot
        check(s != -1, 'should have spilled')
        return SLOT(s)
    return TMP(r)


def _radd(m: _RMap, t: int, r: int) -> None:
    t_ = util.T
    # (the checks as before, each call folded away on the hot path - 150k of them a large compile)
    if not (t >= TMP0 or t == r):
        check(False, 'invalid temporary')
    if not ((t_.gpr0 <= r < t_.gpr0 + t_.ngpr) or (t_.fpr0 <= r < t_.fpr0 + t_.nfpr)):
        check(False, 'invalid register')
    if m.b.has(t):
        check(False, 'temporary has mapping')
    if m.b.has(r):
        check(False, 'register already allocated')
    if m.n > t_.ngpr + t_.nfpr:
        check(False, 'too many mappings')
    m.b.set(t)
    m.b.set(r)
    m.t.append(t)
    m.r.append(r)

    global _regu

    _regu |= bit(r)


def _ralloctry(m: _RMap, t: int, try_: bool) -> Ref:
    t_ = util.T
    if t < TMP0:
        check(m.b.has(t))
        return TMP(t)
    if m.b.has(t):
        r = _rfind(m, t)
        check(r != -1)
        return TMP(r)
    r = _tmp[t].visit
    if r == -1 or m.b.has(r):
        r = _hint(t)
    if r == -1 or m.b.has(r):
        if try_:
            return R
        regs = _tmp[phicls(t, _tmp)].hint.m
        regs |= m.b.t[0]
        if kbase(_tmp[t].cls) == 0:
            r0 = t_.gpr0
            r1 = r0 + t_.ngpr
        else:
            r0 = t_.fpr0
            r1 = r0 + t_.nfpr
        for r in range(r0, r1):
            if not (regs & bit(r)):
                break
        else:
            for r in range(r0, r1):
                if not m.b.has(r):
                    break
            else:
                return die('no more regs')
    _radd(m, t, r)
    _sethint(t, r)
    _tmp[t].visit = r
    h = _hint(t)
    if h != -1 and h != r:
        m.w[h] = t
    return TMP(r)


def _ralloc(m: _RMap, t: int) -> Ref:
    return _ralloctry(m, t, False)


def _rfree(m: _RMap, t: int) -> int:
    if not (t >= TMP0 or not (bit(t) & util.T.rglob)):
        check(False)
    if not m.b.has(t):
        return -1
    i = 0
    while m.t[i] != t:
        i += 1
        if i >= m.n:
            check(False)
    r = m.r[i]
    m.b.clr(t)
    m.b.clr(r)
    del m.t[i]
    del m.r[i]
    if not (t >= TMP0 or t == r):
        check(False)
    return r


def _mdump(m: _RMap) -> None:
    for i in range(m.n):
        if m.t[i] >= TMP0:
            sys.stderr.write(f' ({_tmp[m.t[i]].name}, R{m.r[i]})')
    sys.stderr.write('\n')


def _pmadd(src: Ref, dst: Ref, k: int) -> None:
    if len(_pm) == _NPM:
        die('no more pm slots')
    _pm.append(_Pm(src, dst, k))


_TO_MOVE = 0
_MOVING = 1
_MOVED = 2


def _pmrec(status: list[int], i: int, k: list[int]) -> int:
    # note, this routine might emit too many large instructions
    if req(_pm[i].src, _pm[i].dst):
        status[i] = _MOVED
        return -1
    check(kbase(_pm[i].cls) == kbase(k[0]))
    k[0] |= _pm[i].cls  # (Kw|Kl) == Kl and (Ks|Kd) == Kd
    for j in range(len(_pm)):  # noqa: B007
        if req(_pm[j].dst, _pm[i].src):
            break
    else:
        j = len(_pm)
    s = _MOVED if j == len(_pm) else status[j]
    if s == _MOVING:
        c = j  # start of cycle
        emit(O.swap, k[0], R, _pm[i].src, _pm[i].dst)
    elif s == _TO_MOVE:
        status[i] = _MOVING
        c = _pmrec(status, j, k)
        if c == i:
            c = -1  # end of cycle
        elif c != -1:
            emit(O.swap, k[0], R, _pm[i].src, _pm[i].dst)
        else:
            emit(O.copy, _pm[i].cls, _pm[i].dst, _pm[i].src, R)
    elif s == _MOVED:
        c = -1
        emit(O.copy, _pm[i].cls, _pm[i].dst, _pm[i].src, R)
    else:
        c = die('unreachable')
    status[i] = _MOVED
    return c


def _pmgen() -> None:
    status = [_TO_MOVE] * len(_pm)
    for i in range(len(_pm)):
        if status[i] == _TO_MOVE:
            _pmrec(status, i, [_pm[i].cls])


def _move(r: int, to: Ref, m: _RMap) -> None:
    rfreed = -1 if req(to, R) else _rfree(m, to.val)
    if m.b.has(r):
        # r is used and not by to
        check(rfreed != r)
        n = 0
        while m.r[n] != r:
            n += 1
            check(n < m.n)
        t = m.t[n]
        _rfree(m, t)
        m.b.set(r)
        _ralloc(m, t)
        m.b.clr(r)
    t = r if req(to, R) else to.val
    _radd(m, t, r)


def _regcpy(i: Ins) -> bool:
    return i.op == O.copy and is_reg(i.arg[0])


def _dopm(b: Blk, idx: int, m: _RMap) -> int:
    t_ = util.T
    # m0 snapshots the t/r mappings only (C copies the struct and nulls the bitset)
    m0_t = list(m.t)
    m0_r = list(m.r)
    m0_n = m.n
    i1 = idx + 1
    i = idx + 1
    while True:
        i -= 1
        ins = b.ins[i]
        _move(ins.arg[0].val, ins.to, m)
        if not (i != 0 and _regcpy(b.ins[i - 1])):
            break
    check(m0_n <= m.n)
    if i != 0 and b.ins[i - 1].op == O.call:
        def_ = nn(t_.retregs)(b.ins[i - 1].arg[1], None) | t_.rglob
        for rs in t_.rsave:
            if not (bit(rs) & def_):
                _move(rs, R, m)

    _pm.clear()
    for n in range(m.n):
        t = m.t[n]
        s = _tmp[t].slot
        r1 = m.r[n]
        r = _rfind_in(m0_t, m0_r, t)
        if r != -1:
            _pmadd(TMP(r1), TMP(r), _tmp[t].cls)
        elif s != -1:
            _pmadd(TMP(r1), SLOT(s), _tmp[t].cls)
    for ip in range(i, i1):
        ins = b.ins[ip]
        if not req(ins.to, R):
            _rfree(m, ins.to.val)
        r = ins.arg[0].val
        if _rfind(m, r) == -1:
            _radd(m, r, r)
    _pmgen()
    return i


def _rfind_in(ts: list[int], rs: list[int], t: int) -> int:
    for i in range(len(ts)):
        if ts[i] == t:
            return rs[i]
    return -1


def _prio1(r1: Ref, r2: Ref) -> bool:
    # trivial heuristic to begin with, later we can use the distance to the definition instruction
    return _hint(r1.val) != -1


class _RefSlot:
    """A C `Ref *` — a mutable slot holding a ref (instruction arg or addressing-mode field)."""

    __slots__ = ('obj', 'key')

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


def _insert(r: _RefSlot, rs: list[_RefSlot], p: int) -> None:
    if p < len(rs):
        rs[p] = r
    else:
        rs.append(r)
    i = p
    while i > 0 and _prio1(r.get(), rs[i - 1].get()):
        rs[i] = rs[i - 1]
        rs[i - 1] = r
        i -= 1


def _carve(b: Blk) -> tuple[int, int]:
    """Sort key to peel loop nests from inside out (qbe's carve qsort comparator)."""

    # TODO, evaluate if this order is really better than the simple postorder
    return (-b.loop, -b.id)


def _prio2(t1: int, t2: int) -> int:
    """Comparison to order temporaries for allocation at the end of blocks."""

    if (_tmp[t1].visit ^ _tmp[t2].visit) < 0:  # != signs
        return +1 if _tmp[t1].visit != -1 else -1
    if (_hint(t1) ^ _hint(t2)) < 0:
        return +1 if _hint(t1) != -1 else -1
    return _tmp[t1].cost - _tmp[t2].cost


def rega(fn: Fn) -> None:
    """Register allocation; depends on rpo, phi, cost, (and obviously spill)."""

    global _regu, _tmp, _mem, _loop, _stmov, _stblk

    # 1. setup
    _stmov = 0
    _stblk = 0
    _regu = 0
    _tmp = fn.tmp
    _mem = fn.mem
    end = [_RMap(fn.ntmp) for _ in range(fn.nblk)]
    beg = [_RMap(fn.ntmp) for _ in range(fn.nblk)]
    cur = _RMap(fn.ntmp)

    _loop = 2**31 - 1
    for t in range(fn.ntmp):
        _tmp[t].hint.r = t if t < TMP0 else -1
        _tmp[t].hint.w = _loop
        _tmp[t].visit = -1
    blk = sorted(iter_blks(fn), key=_carve)
    b0 = nn(fn.start)
    for i in b0.ins:
        if i.op != O.copy or not is_reg(i.arg[0]):
            break
        check(rtype(i.to) == RTMP)
        _sethint(i.to.val, i.arg[0].val)

    # 2. assign registers
    for b in blk:
        n = b.id
        _loop = b.loop
        cur.t = []
        cur.r = []
        cur.b.zero()
        cur.w = [0] * TMP0
        rl: list[int] = []
        for t in b.out.iter_from(TMP0):
            j = len(rl)
            rl.append(t)
            while j > 0 and _prio2(t, rl[j - 1]) > 0:
                rl[j] = rl[j - 1]
                rl[j - 1] = t
                j -= 1
        for r in b.out:
            if r >= TMP0:
                break
            _radd(cur, r, r)
        for t in rl:
            _ralloctry(cur, t, True)
        for t in rl:
            _ralloc(cur, t)
        _rcopy(end[n], cur)
        _doblk(b, cur)
        b.in_.copy(cur.b)
        p = b.phi
        while p is not None:
            if rtype(p.to) == RTMP:
                b.in_.clr(p.to.val)
            p = p.link
        _rcopy(beg[n], cur)

    # 3. emit copies shared by multiple edges to the same block
    for s in iter_blks(fn):
        if s.npred <= 1:
            continue
        m = beg[s.id]

        # rl maps a register that is live at the beginning of s to the one used in all predecessors (if any, -1
        # otherwise)
        rl2 = [0] * TMP0

        # to find the register of a phi in a predecessor, we have to find the corresponding argument
        p = s.phi
        while p is not None:
            if rtype(p.to) == RTMP and (r := _rfind(m, p.to.val)) != -1:
                for u in range(p.narg):
                    b = p.blk[u]
                    src = p.arg[u]
                    if rtype(src) != RTMP:
                        continue
                    x = _rfind(end[b.id], src.val)
                    if x == -1:  # spilled
                        continue
                    rl2[r] = x if (not rl2[r] or rl2[r] == x) else -1
                if rl2[r] == 0:
                    rl2[r] = -1
            p = p.link

        # process non-phis temporaries
        for j in range(m.n):
            t = m.t[j]
            r = m.r[j]
            if rl2[r] or t < TMP0:  # TODO, remove this
                continue
            for pb in s.pred:
                x = _rfind(end[pb.id], t)
                if x == -1:  # spilled
                    continue
                rl2[r] = x if (not rl2[r] or rl2[r] == x) else -1
            if rl2[r] == 0:
                rl2[r] = -1

        _pm.clear()
        for j in range(m.n):
            t = m.t[j]
            r = m.r[j]
            x = rl2[r]
            check(x != 0 or t < TMP0)  # TODO, ditto
            if x > 0 and not m.b.has(x):
                _pmadd(TMP(x), TMP(r), _tmp[t].cls)
                m.r[j] = x
                m.b.set(x)
        util.curi = NINS
        _pmgen()
        j = NINS - util.curi
        if j == 0:
            continue
        _stmov += j
        s.ins = [x2.copy() for x2 in util.insb[util.curi:NINS]] + s.ins

    if debug['R']:
        sys.stderr.write('\n> Register mappings:\n')
        for n in range(fn.nblk):
            b = fn.rpo[n]
            sys.stderr.write(f'\t{b.name:<10} beg')
            _mdump(beg[n])
            sys.stderr.write('\t           end')
            _mdump(end[n])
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
            _pm.clear()
            p = s.phi
            while p is not None:
                dst = p.to
                check(rtype(dst) in (RSLOT, RTMP))
                skip = False
                if rtype(dst) == RTMP:
                    r = _rfind(beg[s.id], dst.val)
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
                        src = _rref(end[b.id], src.val)
                    _pmadd(src, dst, p.cls)
                p = p.link
            for t in s.in_.iter_from(TMP0):
                src = _rref(end[b.id], t)
                dst = _rref(beg[s.id], t)
                _pmadd(src, dst, _tmp[t].cls)
            util.curi = NINS
            _pmgen()
            if util.curi == NINS:
                continue
            b1 = new_blk()
            # C int arithmetic: the sum wraps and the division truncates toward zero
            lsum = wrap32(b.loop + s.loop)
            b1.loop = -(-lsum // 2) if lsum < 0 else lsum // 2
            b1.link = blist
            blist = b1
            fn.nblk += 1
            b1.name = f'{b.name}_{s.name}'
            _stmov += NINS - util.curi
            _stblk += 1
            idup(b1, util.insb[util.curi:NINS])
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
    fn.reg = _regu

    if debug['R']:
        sys.stderr.write('\n> Register allocation statistics:\n')
        sys.stderr.write(f'\tnew moves:  {_stmov}\n')
        sys.stderr.write(f'\tnew blocks: {_stblk}\n')
        sys.stderr.write('\n> After register allocation:\n')
        from . import parse  # deferred to avoid import cycle headaches

        parse.print_fn(fn, sys.stderr)


def _doblk(b: Blk, cur: _RMap) -> None:

    global _stmov

    t_ = util.T
    if rtype(b.jmp.arg) == RTMP:
        b.jmp.arg = _ralloc(cur, b.jmp.arg.val)
    util.curi = NINS
    idx = b.nins
    while idx != 0:
        idx -= 1
        emiti(b.ins[idx])
        ipos = util.curi
        i = util.insb[ipos]
        rf = -1
        skip_args = False
        if i.op == O.call:
            rs = nn(t_.argregs)(i.arg[1], None) | t_.rglob
            for rsv in t_.rsave:
                if not (bit(rsv) & rs):
                    _rfree(cur, rsv)
        elif _regcpy(i):
            util.curi += 1
            idx = _dopm(b, idx, cur)
            _stmov += ipos + 1 - util.curi
            continue
        else:
            if i.op == O.copy and is_reg(i.to) and rtype(i.arg[0]) == RTMP:
                _sethint(i.arg[0].val, i.to.val)
            if not req(i.to, R):
                check(rtype(i.to) == RTMP)
                r = i.to.val
                if not (r < TMP0 and (bit(r) & t_.rglob)):
                    rf = _rfree(cur, r)
                    if rf == -1:
                        check(not is_reg(i.to))
                        util.curi += 1
                        skip_args = True
                    else:
                        i.to = TMP(rf)
        if skip_args:
            continue
        ra: list[_RefSlot] = []
        nr = 0
        for x in range(2):
            rt = rtype(i.arg[x])
            if rt == RMEM:
                m = _mem[i.arg[x].val]
                if rtype(m.base) == RTMP:
                    _insert(_RefSlot(m, 'base'), ra, nr)
                    nr += 1
                if rtype(m.index) == RTMP:
                    _insert(_RefSlot(m, 'index'), ra, nr)
                    nr += 1
            elif rt == RTMP:
                _insert(_RefSlot(i, x), ra, nr)
                nr += 1
        for x in range(nr):
            ra[x].set(_ralloc(cur, ra[x].get().val))
        if i.op == O.copy and req(i.to, i.arg[0]):
            util.curi += 1

        # try to change the register of a hinted temporary if rf is available
        if rf != -1 and (t := cur.w[rf]) != 0:
            if not cur.b.has(rf) and _hint(t) == rf and (rt2 := _rfree(cur, t)) != -1:
                _tmp[t].visit = -1
                _ralloc(cur, t)
                check(cur.b.has(rf))
                emit(O.copy, _tmp[t].cls, TMP(rt2), TMP(rf), R)
                _stmov += 1
                cur.w[rf] = 0
                for x in range(nr):
                    if req(ra[x].get(), TMP(rt2)):
                        ra[x].set(TMP(rf))
                # one could iterate this logic with the newly freed rt, but in this case the above loop must be
                # changed
    idup(b, util.insb[util.curi:NINS])
