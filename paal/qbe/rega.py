"""
Register allocation - the translation of qbe's ``rega.c``.

Maps spilled-and-limited temporaries onto physical registers block by block (loop nests inside-out), propagating
hints, resolving parallel moves at block boundaries into copy/swap chains, and inserting new blocks on edges that
need them.
"""
import array
import sys
import typing as ta

from ..utils import dataclasses as dc
from . import dump
from .bits import bit
from .bits import wrap32
from .cfg import new_blk
from .cfg import uniq_blks
from .check import check
from .check import die
from .check import nn
from .ops import NOP
from .ops import J
from .ops import O
from .ops import is_atomic_load
from .ops import is_atomic_rmw
from .ops import optab
from .types import KL
from .types import RCALL
from .types import RCON
from .types import RMEM
from .types import RSLOT
from .types import RTMP
from .types import SLOT
from .types import TMP
from .types import TMP0
from .types import TMP_LIMIT
from .types import Blk
from .types import Fn
from .types import Ins
from .types import Mem
from .types import R
from .types import Ref
from .types import Tmp
from .types import is_reg
from .types import kbase
from .types import ref_type
from .types import ref_val
from .types import req
from .types import rsval
from .types import rtype
from .util import Context
from .util import emit
from .util import emiti
from .util import idup
from .util import phicls


##


_U32_MASK = 0xFFFFFFFF

_TWO_ADDR: ta.Sequence[bool] = tuple(
    op in (O.add, O.sub, O.and_, O.or_, O.xor, O.mul, O.shl, O.shr, O.sar, O.neg)
    for op in range(NOP)
)
_COMMUTES: ta.Sequence[bool] = tuple(bool(optab[op].commutes) for op in range(NOP))


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class _SavedMap:
    """Compact POD boundary map referencing slices of `_Rega._snap_ts` / `_Rega._snap_rs`."""

    off: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    n: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    rmask_lo: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    rmask_hi: int = dc.field(default=0) | dc.field_options(unboxed='u32')


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class _RMap:
    """Bidirectional register map plus the active temporaries in insertion order (at most one per register)."""

    reg: array.array = dc.field() | dc.field_options(repr_fn='short')
    ts: list[int] = dc.field() | dc.field_options(repr_fn='short')
    rt: array.array = dc.field() | dc.field_options(repr_fn='short')
    w: array.array = dc.field() | dc.field_options(repr_fn='short')
    wmask_lo: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    wmask_hi: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    rmask_lo: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    rmask_hi: int = dc.field(default=0) | dc.field_options(unboxed='u32')


def _make_rmap(ntmp: int) -> _RMap:
    return _RMap(
        reg=array.array('i', [-1]) * ntmp,
        ts=[],
        rt=array.array('i', bytes(TMP0 * 4)),
        w=array.array('i', bytes(TMP0 * 4)),
    )


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class _Pm:
    src: Ref = dc.field(default=R) | dc.field_options(unboxed='u32')
    dst: Ref = dc.field(default=R) | dc.field_options(unboxed='u32')
    cls: int = dc.field(default=0) | dc.field_options(unboxed='i32')


def _sfind(snap_ts: array.array, snap_rs: array.array, off: int, n: int, t: int) -> int:
    end = off + n
    for k in range(off, end):
        if snap_ts[k] == t:
            return snap_rs[k]
    return -1


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class _Rega:
    _ctx: Context = dc.field() | dc.field_options(repr_fn='short')
    _tmp: list[Tmp] = dc.field() | dc.field_options(repr_fn='short')
    _mem: list[Mem] = dc.field() | dc.field_options(repr_fn='short')
    _pm: list[_Pm] = dc.field() | dc.field_options(repr_fn='short')
    _m0_ts: array.array = dc.field() | dc.field_options(repr_fn='short')
    _m0_rs: array.array = dc.field() | dc.field_options(repr_fn='short')
    _ra_k: array.array = dc.field() | dc.field_options(repr_fn='short')
    _ra_v: array.array = dc.field() | dc.field_options(repr_fn='short')
    _prio_keys: array.array = dc.field() | dc.field_options(repr_fn='short')
    _rl_buf: array.array = dc.field() | dc.field_options(repr_fn='short')
    _snap_ts: array.array = dc.field() | dc.field_options(repr_fn='short')
    _snap_rs: array.array = dc.field() | dc.field_options(repr_fn='short')
    _rsave_mask: int = dc.field(default=0) | dc.field_options(unboxed=False)
    _gpr_mask: int = dc.field(default=0) | dc.field_options(unboxed=False)
    _fpr_mask: int = dc.field(default=0) | dc.field_options(unboxed=False)
    _regu_lo: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    _regu_hi: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    _npm: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    _pm_slot: Ref = dc.field(default=R) | dc.field_options(unboxed='u32')
    _snap_pos: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    _loop: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    _stmov: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    _stblk: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    _gpr0: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    _gpr1: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    _fpr0: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    _fpr1: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    _nreg: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    _gpr_lo: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    _gpr_hi: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    _fpr_lo: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    _fpr_hi: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    _two_addr: bool = dc.field(default=False) | dc.field_options(unboxed='bool')
    _fn: Fn | None = dc.field(default=None) | dc.field_options(repr_fn='short')

    @classmethod
    def create(cls, ctx: Context) -> _Rega:
        t_ = ctx.T
        gpr0 = t_.gpr0
        gpr1 = t_.gpr0 + t_.ngpr
        fpr0 = t_.fpr0
        fpr1 = t_.fpr0 + t_.nfpr
        rsave_mask = 0
        for rs in t_.rsave:
            rsave_mask |= 1 << rs
        gpr_range = (1 << gpr1) - (1 << gpr0)
        fpr_range = (1 << fpr1) - (1 << fpr0)
        return cls(
            _ctx=ctx,
            _tmp=[],
            _mem=[],
            _pm=[],
            _m0_ts=array.array('i', bytes(TMP0 * 4)),
            _m0_rs=array.array('i', bytes(TMP0 * 4)),
            _ra_k=array.array('i', [0, 0, 0, 0]),
            _ra_v=array.array('i', [0, 0, 0, 0]),
            _prio_keys=array.array('q', [0]) * 64,
            _rl_buf=array.array('i', bytes(64 * 4)),
            _snap_ts=array.array('i'),
            _snap_rs=array.array('i'),
            _rsave_mask=rsave_mask & ~t_.rglob,
            _gpr_mask=gpr_range & ~t_.rglob,
            _fpr_mask=fpr_range & ~t_.rglob,
            _gpr0=gpr0,
            _gpr1=gpr1,
            _fpr0=fpr0,
            _fpr1=fpr1,
            _nreg=t_.ngpr + t_.nfpr,
            _gpr_lo=gpr_range & _U32_MASK,
            _gpr_hi=gpr_range >> 32,
            _fpr_lo=fpr_range & _U32_MASK,
            _fpr_hi=fpr_range >> 32,
            _two_addr=t_.name.startswith('amd64'),
        )

    def _hint(self, t: int) -> int:
        tmp = self._tmp
        tm = tmp[t]
        if tm.phi:
            return tmp[phicls(t, tmp)].hint_r
        return tm.hint_r

    def _sethint(self, t: int, r: int) -> None:
        p = self._tmp[phicls(t, self._tmp)]
        if p.hint_r == -1 or p.hint_w > self._loop:
            p.hint_r = r
            p.hint_w = self._loop
            self._tmp[t].visit = -1

    def _save(self, cur: _RMap) -> _SavedMap:
        n = len(cur.ts)
        pos = self._snap_pos
        sts = self._snap_ts
        srs = self._snap_rs
        if pos + n > len(sts):
            add = max(n + 256, len(sts))
            pad = bytes(add * 4)
            sts.frombytes(pad)
            srs.frombytes(pad)
        cts = cur.ts
        reg = cur.reg
        for k in range(n):
            t = cts[k]
            sts[pos + k] = t
            srs[pos + k] = reg[t]
        self._snap_pos = pos + n
        return _SavedMap(pos, n, cur.rmask_lo, cur.rmask_hi)

    def _rref(self, m: _SavedMap, t: int) -> Ref:
        r = _sfind(self._snap_ts, self._snap_rs, m.off, m.n, t)
        if r == -1:
            s = self._tmp[t].slot
            check(s != -1, 'should have spilled')
            return SLOT(s)

        return TMP(r)

    def _radd(self, m: _RMap, t: int, r: int) -> None:
        reg = m.reg
        if not (t >= TMP0 or t == r):
            check(False, 'invalid temporary')
        if not ((self._gpr0 <= r < self._gpr1) or (self._fpr0 <= r < self._fpr1)):
            check(False, 'invalid register')
        if reg[t] != -1:
            check(False, 'temporary has mapping')
        if r < 32:
            bbit = 1 << r
            if m.rmask_lo & bbit:
                check(False, 'register already allocated')
        else:
            bbit = 1 << (r - 32)
            if m.rmask_hi & bbit:
                check(False, 'register already allocated')
        if len(m.ts) >= self._nreg:
            check(False, 'too many mappings')
        reg[t] = r
        m.ts.append(t)
        m.rt[r] = t
        if r < 32:
            m.rmask_lo = (m.rmask_lo & _U32_MASK) | bbit
            self._regu_lo = (self._regu_lo & _U32_MASK) | bbit
        else:
            m.rmask_hi = (m.rmask_hi & _U32_MASK) | bbit
            self._regu_hi = (self._regu_hi & _U32_MASK) | bbit

    def _ralloctry(self, m: _RMap, t: int, try_: bool) -> Ref:
        rlo = m.rmask_lo
        rhi = m.rmask_hi
        if t < TMP0:
            if not (((rlo >> t) & 1) if t < 32 else ((rhi >> (t - 32)) & 1)):
                check(False)
            return TMP(t)

        r_cur = m.reg[t]
        if r_cur != -1:
            return TMP(r_cur)
        tmp = self._tmp
        r = tmp[t].visit
        # (a register, where it is one: `visit` and a hint's `r` are -1 or a register, of this class)
        if r == -1 or (((rlo >> r) & 1) if r < 32 else ((rhi >> (r - 32)) & 1)):
            r = self._hint(t)

        # The registers something else takes at some point of this temporary's life (the spiller's record: every
        # caller-save register, for one that lives across a call; an argument register while a call's arguments
        # are set up). QBE looked at these only when the hinted register was busy. But a hint is where the value
        # came from or goes to once - a parameter's register, a call argument's - and a temporary kept there
        # across a call is moved off it before the call and back after, every time (docs/69: a quarter of the
        # instructions rote's code executed were register-to-register moves). So a register that is never taken
        # from under it is preferred to the hint; the hint decides among the rest.
        hint_p = tmp[phicls(t, tmp)]
        alo = hint_p.hint_m_lo
        ahi = hint_p.hint_m_hi
        if r == -1 or ((((rlo | alo) >> r) & 1) if r < 32 else (((rhi | ahi) >> (r - 32)) & 1)):
            if kbase(tmp[t].cls) == 0:
                clo = self._gpr_lo
                chi = self._gpr_hi
            else:
                clo = self._fpr_lo
                chi = self._fpr_hi
            free_lo = clo & (_U32_MASK ^ (alo | rlo))
            if free_lo != 0:
                r = (free_lo & -free_lo).bit_length() - 1
            else:
                free_hi = chi & (_U32_MASK ^ (ahi | rhi))
                if free_hi != 0:
                    r = 32 + (free_hi & -free_hi).bit_length() - 1
                elif r == -1 or (((rlo >> r) & 1) if r < 32 else ((rhi >> (r - 32)) & 1)):
                    if try_:
                        return R
                    free2_lo = clo & (_U32_MASK ^ rlo)
                    if free2_lo != 0:
                        r = (free2_lo & -free2_lo).bit_length() - 1
                    else:
                        free2_hi = chi & (_U32_MASK ^ rhi)
                        if free2_hi != 0:
                            r = 32 + (free2_hi & -free2_hi).bit_length() - 1
                        else:
                            return die('no more regs')

        self._radd(m, t, r)
        self._sethint(t, r)
        tmp[t].visit = r
        h = self._hint(t)
        if h != -1 and h != r:
            if h < 32:
                if not ((alo >> h) & 1):
                    m.w[h] = t
                    m.wmask_lo = (m.wmask_lo & _U32_MASK) | (1 << h)
            elif not ((ahi >> (h - 32)) & 1):
                m.w[h] = t
                m.wmask_hi = (m.wmask_hi & _U32_MASK) | (1 << (h - 32))
        return TMP(r)

    def _ralloc(self, m: _RMap, t: int) -> Ref:
        return self._ralloctry(m, t, False)

    def _rfree(self, m: _RMap, t: int) -> int:
        if not (t >= TMP0 or not (bit(t) & self._ctx.T.rglob)):
            check(False)
        reg = m.reg
        r = reg[t]
        if r == -1:
            return -1
        reg[t] = -1
        # Preserve allocation order for snapshots, parallel moves and spill selection.
        m.ts.remove(t)
        if r < 32:
            m.rmask_lo = (m.rmask_lo & _U32_MASK) & (_U32_MASK ^ (1 << r))
        else:
            m.rmask_hi = (m.rmask_hi & _U32_MASK) & (_U32_MASK ^ (1 << (r - 32)))
        m.rt[r] = 0
        if not (t >= TMP0 or t == r):
            check(False)
        return r

    def _mdump(self, m: _SavedMap) -> None:
        sts = self._snap_ts
        srs = self._snap_rs
        for k in range(m.off, m.off + m.n):
            t = sts[k]
            if t >= TMP0:
                sys.stderr.write(f' ({self._tmp[t].name}, R{srs[k]})')

        sys.stderr.write('\n')

    def _pmadd(self, src: Ref, dst: Ref, k: int) -> None:
        n = self._npm
        if n == len(self._pm):
            # An edge can have more spilled phi destinations than physical registers.
            self._pm.append(_Pm())
        pm = self._pm[n]
        pm.src = src
        pm.dst = dst
        pm.cls = k
        self._npm = n + 1

    def _pmcycle(self, path: list[_Pm], start: int, used: int) -> None:
        # path[start:] is a cycle, with each source the next destination. A register swap
        # must preserve the widest value in the cycle. No target can swap two spill slots.
        k = path[start].cls
        spilled = False
        for j in range(start, len(path)):
            p = path[j]
            check(kbase(k) == kbase(p.cls))
            k |= p.cls
            if ref_type(p.dst) == RSLOT:
                spilled = True

        # On three-address targets a register cycle of length n >= 3 takes n+1 moves
        # through a scratch instead of 3*(n-1). Don't grow the set of callee saves.
        bank = self._gpr_mask if kbase(k) == 0 else self._fpr_mask
        regu = self._regu_lo | (self._regu_hi << 32)
        avail = (regu | self._rsave_mask) & bank & ~used
        if not spilled and (self._two_addr or len(path) - start == 2 or not avail):
            for j in range(len(path) - 1, start, -1):
                p = path[j]
                emit(self._ctx, O.swap, k, R, p.src, p.dst)
            return

        if avail:
            r = (avail & -avail).bit_length() - 1
            if r < 32:
                self._regu_lo = (self._regu_lo & _U32_MASK) | (1 << r)
            else:
                self._regu_hi = (self._regu_hi & _U32_MASK) | (1 << (r - 32))
            scratch = TMP(r)
        else:
            # Cycles never overlap in the emitted sequence. A single aligned eight-byte
            # slot per function suffices, even if the whole register bank is live.
            if self._pm_slot == R:
                fn = nn(self._fn)
                self._pm_slot = SLOT(fn.slot)
                fn.tmp.append(Tmp(cls=KL, slot=fn.slot))  # include it in stack coloring
                fn.slot += 4  # keep the frame 16-byte aligned
            scratch = self._pm_slot

        last = path[-1]
        emit(self._ctx, O.copy, last.cls, last.dst, scratch, R)
        for j in range(len(path) - 2, start - 1, -1):
            p = path[j]
            emit(self._ctx, O.copy, p.cls, p.dst, p.src, R)
        emit(self._ctx, O.copy, last.cls, scratch, last.src, R)

    def _pmgen(self, live_regs: int = 0) -> None:
        npm = self._npm
        if npm == 0:
            return
        pm = self._pm
        if npm == 1:
            p = pm[0]
            if p.src != p.dst:
                emit(self._ctx, O.copy, p.cls, p.dst, p.src, R)
            return

        # Each destination has a single writer. Follow a chain of sources until it
        # reaches an external value, an earlier chain, or a cycle in this chain.
        pending: dict[Ref, _Pm] = {}
        used = live_regs | self._ctx.T.rglob
        for i in range(npm):
            p = pm[i]
            if 0 < p.src < TMP0:
                used |= 1 << p.src
            if 0 < p.dst < TMP0:
                used |= 1 << p.dst
            if p.src != p.dst:
                check(p.dst not in pending)
                pending[p.dst] = p

        path: list[_Pm] = []
        for i in range(npm):
            dst = pm[i].dst
            if dst not in pending:
                continue
            path.clear()
            while (move := pending.pop(dst, None)) is not None:
                path.append(move)
                dst = move.src

            # emit() builds instructions backwards. Resolve any cycle first, so all
            # users of the original values execute before the cycle overwrites them.
            end = len(path)
            for j in range(end):
                if path[j].dst == dst:
                    self._pmcycle(path, j, used)
                    end = j
                    break
            for j in range(end - 1, -1, -1):
                p = path[j]
                emit(self._ctx, O.copy, p.cls, p.dst, p.src, R)

    def _move(self, r: int, to: Ref, m: _RMap) -> None:
        to_r = ref_type(to) == RTMP and ref_val(to) == 0  # req(to, R)
        rfreed = -1 if to_r else self._rfree(m, ref_val(to))
        if ((m.rmask_lo >> r) & 1) if r < 32 else ((m.rmask_hi >> (r - 32)) & 1):
            # r is used and not by to
            check(rfreed != r)
            t = m.rt[r]
            self._rfree(m, t)
            if r < 32:
                bbit = 1 << r
                m.rmask_lo = (m.rmask_lo & _U32_MASK) | bbit
                self._ralloctry(m, t, False)
                m.rmask_lo = (m.rmask_lo & _U32_MASK) & (_U32_MASK ^ bbit)
            else:
                bbit = 1 << (r - 32)
                m.rmask_hi = (m.rmask_hi & _U32_MASK) | bbit
                self._ralloctry(m, t, False)
                m.rmask_hi = (m.rmask_hi & _U32_MASK) & (_U32_MASK ^ bbit)

        t = r if to_r else ref_val(to)
        self._radd(m, t, r)

    def _regcpy(self, i: Ins) -> bool:
        return i.op == O.copy and is_reg(i.arg0)

    def _dopm(self, b: Blk, idx: int, m: _RMap) -> int:
        t_ = self._ctx.T
        reg = m.reg
        cts = m.ts
        m0_n = len(cts)
        m0_ts = self._m0_ts
        m0_rs = self._m0_rs
        for k in range(m0_n):
            t_k = cts[k]
            m0_ts[k] = t_k
            m0_rs[k] = reg[t_k]
        m0_rmask_lo = m.rmask_lo
        m0_rmask_hi = m.rmask_hi
        i1 = idx + 1
        i = idx + 1
        while True:
            i -= 1
            ins = b.ins[i]
            self._move(ref_val(ins.arg0), ins.to, m)
            if not (i != 0 and self._regcpy(b.ins[i - 1])):
                break

        check(m0_n <= len(cts))
        reserved = 0
        if i != 0 and (
                b.ins[i - 1].op == O.call or
                (b.ins[i - 1].op == O.coldmap and ref_type(b.ins[i - 1].arg1) == RCALL)
        ):
            call = b.ins[i - 1]
            call_clob = (
                t_.callclobber(call.arg1, None) & ~t_.rglob
                if (call.op == O.call and t_.callclobber is not None) else self._rsave_mask
            )
            clobber = call_clob & ~nn(t_.retregs)(call.arg1, None)
            if clobber & (m.rmask_lo | (m.rmask_hi << 32)):
                # Evict live values in the original order, reserving each vacated register as we go.
                for rs in t_.rsave:
                    if bit(rs) & clobber:
                        self._move(rs, R, m)
            else:
                # No clobbered register holds a live value. Only arguments need mappings before
                # the call. Keep the rest reserved for parallel moves without adding and immediately
                # removing a mapping for every caller-save register.
                reserved = clobber
                self._regu_lo |= clobber & _U32_MASK
                self._regu_hi |= clobber >> 32
                if call.op == O.call:
                    args = nn(t_.argregs)(call.arg1, None) & clobber
                    for rs in t_.rsave:
                        if not args:
                            break
                        if (args >> rs) & 1:
                            self._radd(m, rs, rs)
                            args ^= 1 << rs

        self._npm = 0
        tmp = self._tmp
        for t in cts:
            r1 = reg[t]
            s = tmp[t].slot
            r = -1
            for k in range(m0_n):
                if m0_ts[k] == t:
                    r = m0_rs[k]
                    break
            if r != -1:
                if r1 != r:
                    self._pmadd(TMP(r1), TMP(r), tmp[t].cls)

            elif s != -1:
                self._pmadd(TMP(r1), SLOT(s), tmp[t].cls)

        for ip in range(i, i1):
            ins = b.ins[ip]
            if not req(ins.to, R):
                self._rfree(m, ref_val(ins.to))
            r = ref_val(ins.arg0)
            if reg[r] == -1:
                self._radd(m, r, r)

        self._pmgen(reserved | (m.rmask_lo | m0_rmask_lo) | ((m.rmask_hi | m0_rmask_hi) << 32))
        return i

    def _seed(self, b: Blk, cur: _RMap, beg: list[_SavedMap | None], done: list[bool], is_cold: bytearray) -> None:
        """
        Start a block's end-of-block map from what its successors, where already allocated, begin with: a temporary
        live out of `b` takes the register the successor has it in (a phi's argument, the phi's), when that register
        is free. QBE left this to each temporary's memory of its last register (`visit`) and to hints; a block
        allocated in between - a cold one, where the register was taken - changes that memory, and the next block
        disagrees with its own successor: a move on the edge, every time it is taken. The successor that is not
        cold is asked first, then the one deeper in loops.
        """

        targets = b.targets
        if targets is not None:
            seed_blks: list[Blk] = [tb for tb in uniq_blks(targets) if done[tb.id]]
            if not seed_blks:
                return
            seed_blks.sort(key=lambda tb: (is_cold[tb.id], -tb.loop))
        else:
            s1 = b.s1
            s2 = b.s2
            sb0: Blk | None = s1 if (s1 is not None and done[s1.id]) else None
            sb1: Blk | None = s2 if (s2 is not None and done[s2.id] and s2 is not s1) else None
            if sb0 is None:
                sb0 = sb1
                sb1 = None
            elif sb1 is not None:
                c0 = is_cold[sb0.id]
                c1 = is_cold[sb1.id]
                if c1 < c0 or (c1 == c0 and sb1.loop > sb0.loop):
                    sb0, sb1 = sb1, sb0
            if sb0 is None:
                return
            seed_blks = [sb0] if sb1 is None else [sb0, sb1]

        cur_reg = cur.reg
        outs = b.out.s
        sts = self._snap_ts
        srs = self._snap_rs
        for sb in seed_blks:
            m = nn(beg[sb.id])
            moff = m.off
            mn = m.n
            p = sb.phi
            while p is not None:
                pto = p.to
                if ref_type(pto) == RTMP and ref_val(pto) != 0:
                    r = _sfind(sts, srs, moff, mn, ref_val(pto))
                    if r != -1 and not (((cur.rmask_lo >> r) & 1) if r < 32 else ((cur.rmask_hi >> (r - 32)) & 1)):
                        for u in range(p.narg):
                            if p.blk[u] is b:
                                # (this block's argument to the phi: where it is live out, in a register and free to go)
                                src = p.arg[u]
                                if ref_type(src) == RTMP:
                                    sv = ref_val(src)
                                    if sv >= TMP0 and cur_reg[sv] == -1 and outs.has(sv - TMP0):
                                        self._radd(cur, sv, r)
                                break

                p = p.link

            mend = moff + mn
            for k in range(moff, mend):
                t = sts[k]
                if t >= TMP0 and cur_reg[t] == -1:
                    r = srs[k]
                    if (
                            not (((cur.rmask_lo >> r) & 1) if r < 32 else ((cur.rmask_hi >> (r - 32)) & 1)) and
                            outs.has(t - TMP0)
                    ):
                        self._radd(cur, t, r)

    def _seed_copy_hints(self, blk: list[Blk], start: int, stop: int, entry_regs: int) -> None:
        """
        Seed conflict-free ABI register hints from fixed-register copies (`copy R, %t` and `copy %t, R`) in priority
        order before allocating a region (hot blocks first; cold-only temporaries after hot blocks are finalized).
        """

        rglob = self._ctx.T.rglob
        tmp = self._tmp
        copy = O.copy
        for idx in range(start, stop):
            b = blk[idx]
            avoid_entry = entry_regs if b.loop <= 1 else 0
            for i in b.ins:
                if i.op != copy:
                    continue
                to = i.to
                a0 = i.arg0
                if 0 < to < TMP0 <= a0 < TMP_LIMIT:
                    t = a0
                    r = to
                elif 0 < a0 < TMP0 <= to < TMP_LIMIT:
                    t = to
                    r = a0
                else:
                    continue
                if ((rglob | avoid_entry) >> r) & 1:
                    continue
                if kbase(tmp[t].cls) != kbase(tmp[r].cls):
                    continue
                p = tmp[phicls(t, tmp)]
                if p.hint_r != -1:
                    continue
                if (((p.hint_m_lo >> r) & 1) if r < 32 else ((p.hint_m_hi >> (r - 32)) & 1)):
                    continue
                p.hint_r = r

    def rega(self, fn: Fn, *, cold_spills: ta.Mapping[tuple[int, int], list[int]] | None = None) -> bool:
        """Register allocation; depends on rpo, phi, cost, (and obviously spill). Returns True iff blocks were added."""

        # 1. setup
        self._stmov = 0
        self._stblk = 0
        self._regu_lo = 0
        self._regu_hi = 0
        self._fn = fn
        self._pm_slot = R
        self._tmp = fn.tmp
        self._mem = fn.mem
        nblk = fn.nblk
        end: list[_SavedMap | None] = [None] * nblk
        beg: list[_SavedMap | None] = [None] * nblk
        snap_cap = max(256, nblk * 32)
        z_snap = bytes(snap_cap * 4)
        self._snap_ts = array.array('i', z_snap)
        self._snap_rs = array.array('i', z_snap)
        self._snap_pos = 0
        cur = _make_rmap(fn.ntmp)
        cur_reg = cur.reg

        self._loop = 2**31 - 1
        for t in range(fn.ntmp):
            tm_init = self._tmp[t]
            tm_init.hint_r = t if t < TMP0 else -1
            tm_init.hint_w = self._loop
            tm_init.visit = -1

        blk: list[Blk] = []
        is_cold = bytearray(nblk)
        b_cur = fn.start
        while b_cur is not None:
            blk.append(b_cur)
            if b_cur.name.endswith('.cold'):
                is_cold[b_cur.id] = 1
            b_cur = b_cur.link
        if nblk < 0x1000000:
            blk.sort(key=lambda b_: (is_cold[b_.id] << 55) | ((0x7FFFFFFF - b_.loop) << 24) | (0xFFFFFF - b_.id))
        else:
            blk.sort(key=lambda b_: (is_cold[b_.id], -b_.loop, -b_.id))

        done = [False] * nblk
        b0 = nn(fn.start)
        entry_regs = 0
        for i in b0.ins:
            if i.op != O.copy or not is_reg(i.arg0):
                break
            check(rtype(i.to) == RTMP)
            ar = ref_val(i.arg0)
            entry_regs |= 1 << ar
            self._sethint(ref_val(i.to), ar)

        first_cold = nblk
        for idx_c in range(nblk):
            if is_cold[blk[idx_c].id]:
                first_cold = idx_c
                break
        self._seed_copy_hints(blk, 0, first_cold, entry_regs)

        # 2. assign registers
        tmp = self._tmp
        pkeys = self._prio_keys
        cts = cur.ts
        abort = self._ctx.check_abort

        for idx_b, b in enumerate(blk):
            if abort is not None and (idx_b & 127) == 0:
                abort()
            if idx_b == first_cold:
                self._seed_copy_hints(blk, first_cold, nblk, 0)
            n = b.id
            self._loop = b.loop

            # O(live) reset of active map `cur` (zero dict/list allocations per block)
            for t_old in cts:
                cur.rt[cur_reg[t_old]] = 0
                cur_reg[t_old] = -1
            cts.clear()
            cur.rmask_lo = 0
            cur.rmask_hi = 0
            wm = cur.wmask_lo
            while wm:
                bit_w = wm & -wm
                cur.w[bit_w.bit_length() - 1] = 0
                wm &= wm - 1
            wm = cur.wmask_hi
            while wm:
                bit_w = wm & -wm
                cur.w[32 + bit_w.bit_length() - 1] = 0
                wm &= wm - 1
            cur.wmask_lo = 0
            cur.wmask_hi = 0

            outr = b.out.r
            while outr:
                bit_r = outr & -outr
                r = bit_r.bit_length() - 1
                self._radd(cur, r, r)
                outr &= outr - 1

            # _seed only adds live-out temporaries. Don't rank or retry the ones that already have
            # their successor's register. Most blocks have no unresolved live-outs at all.
            fixed = len(cts)
            self._seed(b, cur, beg, done, is_cold)
            rl = self._rl_buf
            n_rl = 0
            if len(cts) - fixed < len(b.out.s):
                count = b.out.s.to_array_into(rl, TMP0)
                if count < 0:
                    rl = self._rl_buf = array.array('i', bytes((len(b.out.s) + 16) * 4))
                    count = b.out.s.to_array_into(rl, TMP0)
                for ii in range(count):
                    t_i = rl[ii]
                    if cur_reg[t_i] == -1:
                        rl[n_rl] = t_i
                        n_rl += 1
            if n_rl > 1:
                if n_rl > len(pkeys):
                    pkeys = self._prio_keys = array.array('q', [0]) * (n_rl + 16)
                for ii in range(n_rl):
                    t_i = rl[ii]
                    tm_i = tmp[t_i]
                    h_i = tmp[phicls(t_i, tmp)].hint_r if tm_i.phi else tm_i.hint_r
                    pkeys[ii] = (
                        ((0 if tm_i.visit != -1 else 1) << 33)
                        | ((0 if h_i != -1 else 1) << 32)
                        | (0xFFFFFFFF - tm_i.cost)
                    )
                for ii in range(1, n_rl):
                    kt = pkeys[ii]
                    tt = rl[ii]
                    jj = ii - 1
                    while jj >= 0 and pkeys[jj] > kt:
                        pkeys[jj + 1] = pkeys[jj]
                        rl[jj + 1] = rl[jj]
                        jj -= 1
                    pkeys[jj + 1] = kt
                    rl[jj + 1] = tt

            # Preserve the original visit order: rank using old visits, apply predecessor hints,
            # then let the successor's mapping win for each temporary assigned by _seed.
            if (is_cold[n] and b.npred > 0) or b.npred > 1:
                self._seed_visit_from_preds(b, end, done, is_cold)
            for ii in range(fixed, len(cts)):
                t_i = cts[ii]
                tmp[t_i].visit = cur_reg[t_i]

            retry = 0
            for ii in range(n_rl):
                t_i = rl[ii]
                if self._ralloctry(cur, t_i, True) == R:
                    rl[retry] = t_i
                    retry += 1
            for ii in range(retry):
                self._ralloctry(cur, rl[ii], False)
            end[n] = self._save(cur)
            pred_end = end[b.pred[0].id] if (b.npred == 1 and done[b.pred[0].id]) else None
            self._doblk(b, cur, pred_end)
            b.in_.r = cur.rmask_lo | (cur.rmask_hi << 32)
            bs = b.in_.s
            bs.clear()
            for t in cts:
                if t >= TMP0:
                    bs.add(t - TMP0)
            p = b.phi
            while p is not None:
                if rtype(p.to) == RTMP:
                    b.in_.clr(ref_val(p.to))
                p = p.link

            beg[n] = self._save(cur)
            done[n] = True

        # 3. emit copies (and unanimous cold reloads / sunk cold spills) shared by multiple edges to the same block
        if abort is not None:
            abort()
        mut_cold_spills: dict[tuple[int, int], list[int]] | None = dict(cold_spills) if cold_spills else None
        self._emit_shared_edge_copies(fn, beg, end, is_cold, mut_cold_spills)

        if self._ctx.debug['R']:
            sys.stderr.write('\n> Register mappings:\n')
            for n in range(fn.nblk):
                b = fn.rpo[n]
                sys.stderr.write(f'\t{b.name:<10} beg')
                self._mdump(nn(beg[n]))
                sys.stderr.write('\t           end')
                self._mdump(nn(end[n]))

            sys.stderr.write('\n')

        # 4. emit remaining copies in new blocks (inlining single-predecessor `.cold` edge blocks into their target)
        if abort is not None:
            abort()
        self._emit_edge_blocks(fn, beg, end, is_cold, mut_cold_spills)

        b_clr = fn.start
        while b_clr is not None:
            b_clr.phi = None
            b_clr = b_clr.link
        fn.reg = self._regu_lo | (self._regu_hi << 32)

        if self._ctx.debug['R']:
            sys.stderr.write('\n> Register allocation statistics:\n')
            sys.stderr.write(f'\tnew moves:  {self._stmov}\n')
            sys.stderr.write(f'\tnew blocks: {self._stblk}\n')
            sys.stderr.write('\n> After register allocation:\n')
            dump.print_fn(self._ctx, fn, sys.stderr)
        self._fn = None
        return bool(self._stblk)

    def _seed_visit_from_preds(
            self,
            b: Blk,
            end: list[_SavedMap | None],
            done: list[bool],
            is_cold: bytearray,
    ) -> None:
        tmp = self._tmp
        sts = self._snap_ts
        srs = self._snap_rs
        if is_cold[b.id] and b.npred > 0:
            # All hot blocks are already allocated; seed visit from already-allocated predecessors so
            # `.cold` blocks keep incoming values in their hot registers and avoid hot->cold edge-copy blocks.
            hot_preds = [p for p in b.pred if done[p.id] and not is_cold[p.id]]
            preds_done = hot_preds or [p for p in b.pred if done[p.id]]
            if len(preds_done) == 1:
                em = nn(end[preds_done[0].id])
                for k in range(em.off, em.off + em.n):
                    t_p = sts[k]
                    if t_p >= TMP0:
                        tmp[t_p].visit = srs[k]
            elif preds_done:
                # Majority vote per temp across done predecessors.
                votes: dict[int, dict[int, int]] = {}
                for pb in preds_done:
                    em = nn(end[pb.id])
                    for k in range(em.off, em.off + em.n):
                        t_p = sts[k]
                        if t_p >= TMP0:
                            r_p = srs[k]
                            vt = votes.get(t_p)
                            if vt is None:
                                votes[t_p] = {r_p: 1}
                            else:
                                vt[r_p] = vt.get(r_p, 0) + 1
                for t_p, vt in votes.items():
                    tmp[t_p].visit = max(vt, key=vt.__getitem__)
        elif b.npred > 1:
            # For loop headers whose back-edge predecessor is already allocated (inner-out carve order),
            # seed visit from the back-edge before `_seed` so loop-carried values avoid back-edge copies.
            back: Blk | None = None
            for pb_loop in b.pred:
                if pb_loop.id >= b.id and done[pb_loop.id] and not is_cold[pb_loop.id]:
                    back = pb_loop
                    break
            if back is not None:
                bm = nn(end[back.id])
                for k in range(bm.off, bm.off + bm.n):
                    t_p = sts[k]
                    if t_p >= TMP0:
                        tmp[t_p].visit = srs[k]
                p_phi = b.phi
                while p_phi is not None:
                    if rtype(p_phi.to) == RTMP and ref_val(p_phi.to) >= TMP0:
                        for u in range(p_phi.narg):
                            if p_phi.blk[u] is back:
                                src = p_phi.arg[u]
                                if (
                                        rtype(src) == RTMP
                                        and (r_p := _sfind(sts, srs, bm.off, bm.n, ref_val(src))) != -1
                                ):
                                    tmp[ref_val(p_phi.to)].visit = r_p
                                break
                    p_phi = p_phi.link

    def _emit_shared_edge_copies(
            self,
            fn: Fn,
            beg: list[_SavedMap | None],
            end: list[_SavedMap | None],
            is_cold: bytearray,
            cold_spills: dict[tuple[int, int], list[int]] | None = None,
    ) -> None:
        sts = self._snap_ts
        srs = self._snap_rs
        rl2 = array.array('i', bytes(TMP0 * 4))
        s_blk = fn.start
        while s_blk is not None:
            s = s_blk
            s_blk = s_blk.link
            if s.npred <= 1:
                continue
            m = nn(beg[s.id])
            moff = m.off
            mend = moff + m.n
            cold_s = bool(is_cold[s.id])
            ignore_cold = False
            if not cold_s:
                for pb_c in s.pred:
                    if not is_cold[pb_c.id]:
                        ignore_cold = True
                        break

            # rl2 maps a register that is live at the beginning of s to the one used in all predecessors (if any, -1
            # otherwise)
            for k_z in range(TMP0):
                rl2[k_z] = 0

            # to find the register of a phi in a predecessor, we have to find the corresponding argument
            p = s.phi
            while p is not None:
                if rtype(p.to) == RTMP and (r := _sfind(sts, srs, moff, m.n, ref_val(p.to))) != -1:
                    for u in range(p.narg):
                        b = p.blk[u]
                        if ignore_cold and is_cold[b.id]:
                            continue
                        src = p.arg[u]
                        if rtype(src) != RTMP:
                            continue
                        eb = nn(end[b.id])
                        x = _sfind(sts, srs, eb.off, eb.n, ref_val(src))
                        if x == -1:  # spilled
                            continue
                        rl2[r] = x if (not rl2[r] or rl2[r] == x) else -1

                    if rl2[r] == 0:
                        rl2[r] = -1

                p = p.link

            # process non-phis temporaries
            for k in range(moff, mend):
                t = sts[k]
                r = srs[k]
                if rl2[r] or t < TMP0:  # TODO, remove this
                    continue

                for pb in s.pred:
                    if ignore_cold and is_cold[pb.id]:
                        continue
                    epb = nn(end[pb.id])
                    x = _sfind(sts, srs, epb.off, epb.n, t)
                    if x == -1:  # spilled
                        continue
                    rl2[r] = x if (not rl2[r] or rl2[r] == x) else -1

                if rl2[r] == 0:
                    rl2[r] = -1

            self._npm = 0
            for k in range(moff, mend):
                t = sts[k]
                r = srs[k]
                x = rl2[r]
                check(x != 0 or t < TMP0)  # TODO, ditto
                if x > 0 and not (((m.rmask_lo >> x) & 1) if x < 32 else ((m.rmask_hi >> (x - 32)) & 1)):
                    self._pmadd(TMP(x), TMP(r), self._tmp[t].cls)
                    srs[k] = x
                    if x < 32:
                        m.rmask_lo = (m.rmask_lo & _U32_MASK) | (1 << x)
                    else:
                        m.rmask_hi = (m.rmask_hi & _U32_MASK) | (1 << (x - 32))

            self._ctx.curi = 0
            self._pmgen(m.rmask_lo | (m.rmask_hi << 32))
            reg_copies: list[Ins] = [x2.copy() for x2 in self._ctx.get_ins()] if self._ctx.curi != 0 else []

            hoisted_reloads: list[Ins] = []
            hoisted_spills: list[Ins] = []
            if cold_s:
                # Hoist unanimous RSLOT reloads into multi-predecessor `.cold` blocks: when every predecessor has `t`
                # spilled (and not pending a cold-sunk spill store), load `SLOT(t) -> r` once at the entry of `s`
                # instead of repeating the reload on every incoming edge block.
                for k in range(moff, mend):
                    t = sts[k]
                    if t < TMP0 or not s.in_.has(t):
                        continue
                    slot = self._tmp[t].slot
                    if slot == -1:
                        continue
                    all_spilled = True
                    for pb in s.pred:
                        epb = nn(end[pb.id])
                        if _sfind(sts, srs, epb.off, epb.n, t) != -1:
                            all_spilled = False
                            break
                        if cold_spills and (ex_pb := cold_spills.get((pb.id, s.id))) and t in ex_pb:
                            all_spilled = False
                            break
                    if not all_spilled:
                        continue
                    r = srs[k]
                    hoisted_reloads.append(Ins(O.copy, self._tmp[t].cls, TMP(r), SLOT(slot), R))
                    s.in_.clr(t)

                # Hoist unanimous cold-sunk spill stores into multi-predecessor `.cold` blocks: when every predecessor
                # holds `tid` in the exact same register `r_sp` and needs the same sunk spill store, emit the store
                # once at the very start of `s` (before `reg_copies` and `hoisted_reloads`) provided no incoming edge
                # overwrites `r_sp` for another live-in temp or phi destination.
                if cold_spills:
                    first_ex = cold_spills.get((s.pred[0].id, s.id))
                    if first_ex:
                        pred_extras: list[list[int]] = []
                        all_have_ex = True
                        for pb in s.pred:
                            ex_pb = cold_spills.get((pb.id, s.id))
                            if not ex_pb:
                                all_have_ex = False
                                break
                            pred_extras.append(ex_pb)

                        if all_have_ex:
                            # Registers written by incoming edges (for non-`tid` live-ins or any phi dst).
                            phi_dst_regs: set[int] = set()
                            p_chk = s.phi
                            while p_chk is not None:
                                if rtype(p_chk.to) == RTMP:
                                    rp = _sfind(sts, srs, moff, m.n, ref_val(p_chk.to))
                                    if rp != -1:
                                        phi_dst_regs.add(rp)
                                p_chk = p_chk.link

                            live_in_reg_owner: dict[int, int] = {}
                            for t_in in s.in_.tmps():
                                r_in = _sfind(sts, srs, moff, m.n, t_in)
                                if r_in != -1:
                                    live_in_reg_owner[r_in] = t_in

                            hoisted_tids: set[int] = set()
                            for tid in first_ex:
                                if not all(tid in ex_pb for ex_pb in pred_extras[1:]):
                                    continue
                                ep0 = nn(end[s.pred[0].id])
                                r_sp = _sfind(sts, srs, ep0.off, ep0.n, tid)
                                if r_sp == -1 or r_sp in phi_dst_regs:
                                    continue
                                owner = live_in_reg_owner.get(r_sp)
                                if owner is not None and owner != tid:
                                    continue
                                same_reg = True
                                for pb in s.pred[1:]:
                                    epb = nn(end[pb.id])
                                    if _sfind(sts, srs, epb.off, epb.n, tid) != r_sp:
                                        same_reg = False
                                        break
                                if not same_reg:
                                    continue
                                t_obj = self._tmp[tid]
                                hoisted_spills.append(
                                    Ins(O.storew + t_obj.cls, 0, R, TMP(r_sp), SLOT(t_obj.slot)),
                                )
                                hoisted_tids.add(tid)

                            if hoisted_tids:
                                seen_pids: set[int] = set()
                                for pb in s.pred:
                                    pid = pb.id
                                    if pid in seen_pids:
                                        continue
                                    seen_pids.add(pid)
                                    key = (pid, s.id)
                                    rem = [tid for tid in cold_spills[key] if tid not in hoisted_tids]
                                    if rem:
                                        cold_spills[key] = rem
                                    else:
                                        del cold_spills[key]

            if not hoisted_spills and not reg_copies and not hoisted_reloads:
                continue
            self._stmov += len(hoisted_spills) + len(reg_copies) + len(hoisted_reloads)
            s.ins = hoisted_spills + reg_copies + hoisted_reloads + s.ins

    def _emit_edge_blocks(
            self,
            fn: Fn,
            beg: list[_SavedMap | None],
            end: list[_SavedMap | None],
            is_cold: bytearray,
            cold_spills: ta.Mapping[tuple[int, int], list[int]] | None,
    ) -> None:
        sts = self._snap_ts
        srs = self._snap_rs
        # Index the outgoing snapshot once per predecessor. Indices outside the current slice belong
        # to earlier blocks, so there is no need to clear a function-sized array on every edge.
        out_idx = array.array('i', [-1]) * fn.ntmp
        moves: list[tuple[int, int, int]] = []
        blist: Blk | None = None
        b = nn(fn.start)
        while True:
            end_b = nn(end[b.id])
            start = end_b.off
            stop = start + end_b.n
            for k in range(start, stop):
                out_idx[sts[k]] = k
            b_targets = b.targets
            if b_targets is not None:
                edge_succs: list[tuple[int, Blk]] = [(-1, tb) for tb in uniq_blks(b_targets)]
            else:
                edge_succs = []
                if b.s1 is not None:
                    edge_succs.append((0, b.s1))
                    if b.s2 is not None:
                        edge_succs.append((1, b.s2))
            for sel, s in edge_succs:
                beg_s = nn(beg[s.id])
                self._npm = 0
                p = s.phi
                while p is not None:
                    dst = p.to
                    check(rtype(dst) in (RSLOT, RTMP))
                    skip = False
                    if rtype(dst) == RTMP:
                        r = _sfind(sts, srs, beg_s.off, beg_s.n, ref_val(dst))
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
                            src = self._rref(end_b, ref_val(src))
                        self._pmadd(src, dst, p.cls)

                    p = p.link

                # Most edges already agree. Only collect disagreements, excluding phi results
                # (handled above) and hoisted reloads. Keep the original increasing temporary order.
                for k in range(beg_s.off, beg_s.off + beg_s.n):
                    t = sts[k]
                    if t < TMP0:
                        continue
                    idx = out_idx[t]
                    r = srs[idx] if start <= idx < stop else -1
                    if r != srs[k] and s.in_.has(t):
                        if r == -1:
                            slot = self._tmp[t].slot
                            check(slot != -1, 'should have spilled')
                            r = SLOT(slot)
                        moves.append((t, r, srs[k]))
                if moves:
                    moves.sort()
                    for t, src, dst in moves:
                        self._pmadd(src, dst, self._tmp[t].cls)
                    moves.clear()

                extra = cold_spills.get((b.id, s.id)) if cold_spills else None
                self._ctx.curi = 0
                self._pmgen((end_b.rmask_lo | beg_s.rmask_lo) | ((end_b.rmask_hi | beg_s.rmask_hi) << 32))
                if self._ctx.curi == 0 and not extra:
                    continue
                edge_ins: list[Ins] = []
                if extra:
                    for tid in extra:
                        r = _sfind(sts, srs, end_b.off, end_b.n, tid)
                        check(r != -1, 'cold-sunk spill temp not in register at hot->cold edge')
                        t_obj = self._tmp[tid]
                        edge_ins.append(Ins(O.storew + t_obj.cls, 0, R, TMP(r), SLOT(t_obj.slot)))

                if self._ctx.curi != 0:
                    edge_ins.extend(self._ctx.get_ins())
                if (
                        sel >= 0 and
                        is_cold[s.id] and
                        s.npred == 1 and
                        s is not fn.start and
                        b.s1 is not b.s2
                ):
                    self._stmov += len(edge_ins)
                    s.ins = [ins.copy() for ins in edge_ins] + s.ins
                    continue

                b1 = new_blk(fn)
                # C int arithmetic: the sum wraps and the division truncates toward zero
                lsum = wrap32(b.loop + s.loop)
                b1.loop = -(-lsum // 2) if lsum < 0 else lsum // 2
                b1.link = blist
                blist = b1
                fn.nblk += 1
                b1.name = f'{b.name}_{s.name}'
                if (is_cold[b.id] or is_cold[s.id]) and not b1.name.endswith('.cold'):
                    b1.name = f'{b1.name}.cold'
                self._stmov += len(edge_ins)
                self._stblk += 1
                idup(b1, edge_ins)
                b1.jmp.type = J.jmp
                b1.s1 = s
                if sel == -1:
                    bt = nn(b_targets)
                    for ti, tb in enumerate(bt):
                        if tb is s:
                            bt[ti] = b1
                elif sel == 0:
                    b.s1 = b1
                else:
                    b.s2 = b1

            if b.link is None:
                b.link = blist
                break

            b = b.link

    def _resolve_coldmap(
            self,
            cur: _RMap,
            site_idx: int,
            pred_end: _SavedMap | None,
            has_earlier: bool,
    ) -> None:
        """
        Resolve every observed value in `fn.cold_sites[site_idx].vals` to its physical location (`TMP(r)`,
        `SLOT(s)`, or `RCON`) without forcing spilled values to reload or adding edge copies when already live
        in `pred_end`.
        """

        fn = nn(self._fn)
        site = fn.cold_sites[site_idx]
        svals = site.vals
        nvals = len(svals)
        site.val_cls = [KL] * nvals
        sts = self._snap_ts
        srs = self._snap_rs
        cur_reg = cur.reg
        tmp = self._tmp
        rglob = self._ctx.T.rglob
        forbid = 0 if site.is_ret else self._ctx.T.coldcall_clobber
        forbid_lo = forbid & _U32_MASK
        forbid_hi = forbid >> 32
        saved_flo = cur.rmask_lo & forbid_lo
        saved_fhi = cur.rmask_hi & forbid_hi
        live_regs = 0
        pinned_tids: set[int] = set()

        def _ensure_free_reg(cls: int) -> None:
            if kbase(cls) == 0:
                clo, chi = self._gpr_lo, self._gpr_hi
            else:
                clo, chi = self._fpr_lo, self._fpr_hi
            if (clo & ~cur.rmask_lo) != 0 or (chi & ~cur.rmask_hi) != 0:
                return
            # Evict a spilled live-through temp of the same class, reloading it immediately after `O.coldmap`.
            for t_ev in cur.ts:
                if t_ev >= TMP0 and t_ev not in pinned_tids and kbase(tmp[t_ev].cls) == kbase(cls):
                    s_ev = tmp[t_ev].slot
                    if s_ev != -1:
                        r_ev = self._rfree(cur, t_ev)
                        ctx = self._ctx
                        ctx.curi -= 1
                        if -ctx.curi > len(ctx.insb):
                            ctx.grow_insb(-ctx.curi)
                        ctx.insb[ctx.curi] = ctx.insb[ctx.curi + 1]
                        ctx.insb[ctx.curi + 1] = Ins(
                            O.copy, tmp[t_ev].cls, TMP(r_ev), SLOT(s_ev), R,
                        )
                        return

        if forbid:
            cur.rmask_lo = (cur.rmask_lo & _U32_MASK) | forbid_lo
            cur.rmask_hi = (cur.rmask_hi & _U32_MASK) | forbid_hi
        try:
            for vi in range(nvals):
                vr = svals[vi]
                rt = ref_type(vr)
                if rt in (RCON, RSLOT):
                    continue
                if rt == RTMP:
                    vt = ref_val(vr)
                    if vt == 0:
                        continue
                    if vt < TMP0:
                        check(not ((forbid >> vt) & 1))
                        live_regs |= 1 << vt
                        continue
                    t_obj = tmp[vt]
                    site.val_cls[vi] = t_obj.cls
                    r = cur_reg[vt]
                    if r != -1:
                        check(not ((forbid >> r) & 1))
                        svals[vi] = TMP(r)
                        live_regs |= 1 << r
                        pinned_tids.add(vt)
                        continue

                    if has_earlier and t_obj.slot != -1:
                        svals[vi] = SLOT(t_obj.slot)
                        continue

                    r_p = _sfind(sts, srs, pred_end.off, pred_end.n, vt) if pred_end is not None else -1
                    if r_p != -1 and not (((rglob | forbid) >> r_p) & 1):
                        busy = ((cur.rmask_lo >> r_p) & 1) if r_p < 32 else ((cur.rmask_hi >> (r_p - 32)) & 1)
                        if not busy:
                            self._radd(cur, vt, r_p)
                            svals[vi] = TMP(r_p)
                            live_regs |= 1 << r_p
                            pinned_tids.add(vt)
                        elif not site.is_ret and t_obj.slot != -1:
                            svals[vi] = SLOT(t_obj.slot)
                        else:
                            _ensure_free_reg(t_obj.cls)
                            r_new = ref_val(self._ralloctry(cur, vt, False))
                            svals[vi] = TMP(r_new)
                            live_regs |= 1 << r_new
                            pinned_tids.add(vt)
                    elif t_obj.slot != -1:
                        svals[vi] = SLOT(t_obj.slot)
                    else:
                        _ensure_free_reg(t_obj.cls)
                        r_new = ref_val(self._ralloctry(cur, vt, False))
                        svals[vi] = TMP(r_new)
                        live_regs |= 1 << r_new
                        pinned_tids.add(vt)
        finally:
            if forbid:
                cur.rmask_lo = ((cur.rmask_lo & _U32_MASK) & (_U32_MASK ^ forbid_lo)) | saved_flo
                cur.rmask_hi = ((cur.rmask_hi & _U32_MASK) & (_U32_MASK ^ forbid_hi)) | saved_fhi

        site.live_regs = live_regs

    def _doblk(self, b: Blk, cur: _RMap, pred_end: _SavedMap | None = None) -> None:
        ctx = self._ctx
        t_ = ctx.T
        rglob = t_.rglob
        insb = ctx.insb
        cur_reg = cur.reg
        call = O.call
        coldmap = O.coldmap
        copy = O.copy
        ja = b.jmp.arg
        if ref_type(ja) == RTMP and ref_val(ja) != 0:
            jv = ref_val(ja)
            jr = cur_reg[jv]
            b.jmp.arg = TMP(jr) if jr != -1 else self._ralloctry(cur, jv, False)
        ctx.curi = 0
        ins = b.ins
        idx = len(ins)
        while idx != 0:
            idx -= 1
            emiti(ctx, ins[idx], copy=False)
            ipos = ctx.curi
            i = insb[ipos]
            op = i.op
            a0 = i.arg0
            a1 = i.arg1
            t0 = ref_type(a0)
            v0 = ref_val(a0)
            rf = -1
            if op == call:
                rs = nn(t_.argregs)(a1, None) | rglob
                call_clob = (t_.callclobber(a1, None) & ~rglob) if t_.callclobber is not None else self._rsave_mask
                free = (cur.rmask_lo | (cur.rmask_hi << 32)) & call_clob & ~rs
                while free:
                    self._rfree(cur, (free & -free).bit_length() - 1)
                    free &= free - 1

            elif op == coldmap:
                if ref_type(a1) == RCALL:
                    free = (cur.rmask_lo | (cur.rmask_hi << 32)) & self._rsave_mask
                    while free:
                        self._rfree(cur, (free & -free).bit_length() - 1)
                        free &= free - 1
                self._resolve_coldmap(cur, rsval(a0), pred_end, idx > 0 or b.phi is not None)
                continue

            elif op == copy and t0 == RTMP and 0 < v0 < TMP0:  # _regcpy(i)
                ctx.curi += 1
                idx = self._dopm(b, idx, cur)
                self._stmov += ipos + 1 - ctx.curi
                continue

            else:
                to = i.to
                r = ref_val(to)
                if ref_type(to) == RTMP:
                    if op == copy and 0 < r < TMP0 and t0 == RTMP and v0 != 0:  # is_reg(i.to), a temp copied
                        self._sethint(v0, r)

                    if r != 0 and not (r < TMP0 and ((rglob >> r) & 1)):  # not req(i.to, R)
                        rf = self._rfree(cur, r)
                        if rf == -1:
                            check(not r < TMP0)  # not is_reg(i.to)
                            if is_atomic_load(op):
                                # Must-execute volatile/atomic loads need a real scratch destination register
                                # disjoint from live-after registers (`spill` already budgeted `dead_to`).
                                i.to = self._ralloc(cur, r)
                                self._rfree(cur, r)

                            elif is_atomic_rmw(op):
                                i.to = R

                            else:
                                ctx.curi += 1
                                continue
                        else:
                            i.to = TMP(rf)
                            if op == copy:
                                if (
                                        t0 == RTMP and
                                        v0 >= TMP0 and
                                        cur_reg[v0] == -1 and
                                        self._tmp[v0].visit == -1 and
                                        self._hint(v0) == -1 and
                                        kbase(self._tmp[v0].cls) == kbase(i.cls)
                                ):
                                    h0 = self._tmp[phicls(v0, self._tmp)]
                                    if not (
                                            ((h0.hint_m_lo >> rf) & 1) if rf < 32 else ((h0.hint_m_hi >> (rf - 32)) & 1)
                                    ):
                                        self._tmp[v0].visit = rf

                            elif self._two_addr and _TWO_ADDR[op]:
                                if (
                                        t0 == RTMP and
                                        v0 >= TMP0 and
                                        cur_reg[v0] == -1 and
                                        self._tmp[v0].visit == -1 and
                                        self._hint(v0) == -1 and
                                        kbase(self._tmp[v0].cls) == kbase(i.cls)
                                ):
                                    h0 = self._tmp[phicls(v0, self._tmp)]
                                    if not (
                                            ((h0.hint_m_lo >> rf) & 1) if rf < 32 else ((h0.hint_m_hi >> (rf - 32)) & 1)
                                    ):
                                        self._tmp[v0].visit = rf

                                elif (
                                        _COMMUTES[op] and
                                        ref_type(a1) == RTMP and
                                        ref_val(a1) >= TMP0 and
                                        cur_reg[ref_val(a1)] == -1 and
                                        self._tmp[ref_val(a1)].visit == -1 and
                                        self._hint(ref_val(a1)) == -1 and
                                        kbase(self._tmp[ref_val(a1)].cls) == kbase(i.cls)
                                ):
                                    h1 = self._tmp[phicls(ref_val(a1), self._tmp)]
                                    if not (
                                            ((h1.hint_m_lo >> rf) & 1) if rf < 32 else ((h1.hint_m_hi >> (rf - 32)) & 1)
                                    ):
                                        self._tmp[ref_val(a1)].visit = rf
                else:
                    check(False)  # check(rtype(i.to) == RTMP), of a result that is not R
                    return

            t1 = ref_type(a1)
            v1 = ref_val(a1)
            if t0 != RMEM and t1 != RMEM:
                has0 = t0 == RTMP and v0 != 0
                has1 = t1 == RTMP and v1 != 0
                if has0 and has1:
                    r0 = cur_reg[v0]
                    r1 = cur_reg[v1]
                    if r0 != -1 and r1 != -1:
                        a0 = TMP(r0)
                        a1 = TMP(r1)
                    elif r0 != -1:
                        a0 = TMP(r0)
                        a1 = self._ralloctry(cur, v1, False)
                    elif r1 != -1:
                        a1 = TMP(r1)
                        a0 = self._ralloctry(cur, v0, False)
                    elif self._hint(v1) != -1:
                        a1 = self._ralloctry(cur, v1, False)
                        a0 = self._ralloctry(cur, v0, False)
                    else:
                        a0 = self._ralloctry(cur, v0, False)
                        a1 = self._ralloctry(cur, v1, False)
                    i.arg0 = a0
                    i.arg1 = a1

                elif has0:
                    r0 = cur_reg[v0]
                    a0 = TMP(r0) if r0 != -1 else self._ralloctry(cur, v0, False)
                    i.arg0 = a0

                elif has1:
                    r1 = cur_reg[v1]
                    a1 = TMP(r1) if r1 != -1 else self._ralloctry(cur, v1, False)
                    i.arg1 = a1

                if op == copy and req(i.to, a0):
                    ctx.curi += 1

                if rf != -1 and (t := cur.w[rf]) != 0:
                    if (
                            not (((cur.rmask_lo >> rf) & 1) if rf < 32 else ((cur.rmask_hi >> (rf - 32)) & 1)) and
                            self._hint(t) == rf and
                            (rt2 := self._rfree(cur, t)) != -1
                    ):
                        self._tmp[t].visit = -1
                        self._ralloctry(cur, t, False)
                        check(((cur.rmask_lo >> rf) & 1) if rf < 32 else ((cur.rmask_hi >> (rf - 32)) & 1))
                        emit(self._ctx, O.copy, self._tmp[t].cls, TMP(rt2), TMP(rf), R)
                        self._stmov += 1
                        cur.w[rf] = 0
                        rt2_ref = TMP(rt2)
                        if has0 and req(a0, rt2_ref):
                            i.arg0 = TMP(rf)
                        if has1 and req(a1, rt2_ref):
                            i.arg1 = TMP(rf)

                continue

            self._doblk_rmem(cur, i, rf)

        b.ins = self._ctx.get_ins()

    def _doblk_rmem(self, cur: _RMap, i: Ins, rf: int) -> None:
        # RMEM path: at most 4 register operands (0=arg0, 1=arg1, 2=m0.base, 3=m0.index, 4=m1.base, 5=m1.index).
        # Zero list / `_RefSlot` allocations and zero `try/finally` inside the hot loop (enabling full unboxed
        # loop-header phis in HIR).
        ctx = self._ctx
        mem = self._mem
        cur_reg = cur.reg
        ra_k = self._ra_k
        ra_v = self._ra_v
        op = i.op
        a0 = i.arg0
        a1 = i.arg1
        t0 = ref_type(a0)
        v0 = ref_val(a0)
        t1 = ref_type(a1)
        v1 = ref_val(a1)
        nr = 0
        m0: Mem | None = None
        m1: Mem | None = None
        need_disjoint = rf != -1 and self._two_addr and t1 == RMEM

        if need_disjoint:
            if t0 == RTMP and v0 != 0:
                r0 = cur_reg[v0]
                a0 = TMP(r0) if r0 != -1 else self._ralloctry(cur, v0, False)
                i.arg0 = a0
            need_disjoint = not req(a0, TMP(rf))
            m1 = mem[v1]
            mb = m1.base
            if ref_type(mb) == RTMP and ref_val(mb) != 0:
                ra_k[0] = 4
                ra_v[0] = ref_val(mb)
                nr = 1

            mi = m1.index
            if ref_type(mi) == RTMP and ref_val(mi) != 0:
                miv = ref_val(mi)
                if nr > 0 and self._hint(miv) != -1:
                    ra_k[1] = ra_k[0]
                    ra_v[1] = ra_v[0]
                    ra_k[0] = 5
                    ra_v[0] = miv
                else:
                    ra_k[nr] = 5
                    ra_v[nr] = miv
                nr += 1

            if need_disjoint:
                if rf < 32:
                    cur.rmask_lo = (cur.rmask_lo & _U32_MASK) | (1 << rf)
                else:
                    cur.rmask_hi = (cur.rmask_hi & _U32_MASK) | (1 << (rf - 32))

            for x in range(nr):
                rvx = ra_v[x]
                rx = cur_reg[rvx]
                res = TMP(rx) if rx != -1 else self._ralloctry(cur, rvx, False)
                ra_v[x] = res
                if ra_k[x] == 4:
                    m1.base = res
                else:
                    m1.index = res

            if need_disjoint:
                if rf < 32:
                    cur.rmask_lo = (cur.rmask_lo & _U32_MASK) & (_U32_MASK ^ (1 << rf))
                else:
                    cur.rmask_hi = (cur.rmask_hi & _U32_MASK) & (_U32_MASK ^ (1 << (rf - 32)))

        else:
            if t0 == RMEM:  # (rtype differs from .type only for the null ref, an RTMP)
                m0 = mem[v0]
                mb = m0.base
                if ref_type(mb) == RTMP and ref_val(mb) != 0:
                    ra_k[0] = 2
                    ra_v[0] = ref_val(mb)
                    nr = 1
                mi = m0.index
                if ref_type(mi) == RTMP and ref_val(mi) != 0:
                    miv = ref_val(mi)
                    if nr > 0 and self._hint(miv) != -1:
                        ra_k[1] = ra_k[0]
                        ra_v[1] = ra_v[0]
                        ra_k[0] = 3
                        ra_v[0] = miv
                    else:
                        ra_k[nr] = 3
                        ra_v[nr] = miv
                    nr += 1

            elif t0 == RTMP and v0 != 0:
                ra_k[0] = 0
                ra_v[0] = v0
                nr = 1

            if t1 == RMEM:
                m1 = mem[v1]
                mb = m1.base
                if ref_type(mb) == RTMP and ref_val(mb) != 0:
                    mbv = ref_val(mb)
                    if nr > 0 and self._hint(mbv) != -1:
                        k_i = nr
                        while k_i > 0:
                            ra_k[k_i] = ra_k[k_i - 1]
                            ra_v[k_i] = ra_v[k_i - 1]
                            k_i -= 1
                        ra_k[0] = 4
                        ra_v[0] = mbv
                    else:
                        ra_k[nr] = 4
                        ra_v[nr] = mbv
                    nr += 1

                mi = m1.index
                if ref_type(mi) == RTMP and ref_val(mi) != 0:
                    miv = ref_val(mi)
                    if nr > 0 and self._hint(miv) != -1:
                        k_i = nr
                        while k_i > 0:
                            ra_k[k_i] = ra_k[k_i - 1]
                            ra_v[k_i] = ra_v[k_i - 1]
                            k_i -= 1
                        ra_k[0] = 5
                        ra_v[0] = miv
                    else:
                        ra_k[nr] = 5
                        ra_v[nr] = miv
                    nr += 1

            elif t1 == RTMP and v1 != 0:
                if nr > 0 and self._hint(v1) != -1:
                    k_i = nr
                    while k_i > 0:
                        ra_k[k_i] = ra_k[k_i - 1]
                        ra_v[k_i] = ra_v[k_i - 1]
                        k_i -= 1
                    ra_k[0] = 1
                    ra_v[0] = v1
                else:
                    ra_k[nr] = 1
                    ra_v[nr] = v1
                nr += 1

            for x in range(nr):
                rk = ra_k[x]
                rvx = ra_v[x]
                rx = cur_reg[rvx]
                res = TMP(rx) if rx != -1 else self._ralloctry(cur, rvx, False)
                ra_v[x] = res
                if rk == 0:
                    i.arg0 = res
                elif rk == 1:
                    i.arg1 = res
                elif rk == 2:
                    nn(m0).base = res
                elif rk == 3:
                    nn(m0).index = res
                elif rk == 4:
                    nn(m1).base = res
                else:
                    nn(m1).index = res

        if op == O.copy and req(i.to, i.arg0):
            ctx.curi += 1

        # try to change the register of a hinted temporary if rf is available
        if not need_disjoint and rf != -1 and (t := cur.w[rf]) != 0:
            if (
                    not (((cur.rmask_lo >> rf) & 1) if rf < 32 else ((cur.rmask_hi >> (rf - 32)) & 1)) and
                    self._hint(t) == rf and
                    (rt2 := self._rfree(cur, t)) != -1
            ):
                self._tmp[t].visit = -1
                self._ralloctry(cur, t, False)
                check(((cur.rmask_lo >> rf) & 1) if rf < 32 else ((cur.rmask_hi >> (rf - 32)) & 1))
                emit(self._ctx, O.copy, self._tmp[t].cls, TMP(rt2), TMP(rf), R)
                self._stmov += 1
                cur.w[rf] = 0
                rt2_ref = TMP(rt2)
                rf_ref = TMP(rf)
                for x in range(nr):
                    if req(ra_v[x], rt2_ref):
                        rk = ra_k[x]
                        if rk == 0:
                            i.arg0 = rf_ref
                        elif rk == 1:
                            i.arg1 = rf_ref
                        elif rk == 2:
                            nn(m0).base = rf_ref
                        elif rk == 3:
                            nn(m0).index = rf_ref
                        elif rk == 4:
                            nn(m1).base = rf_ref
                        else:
                            nn(m1).index = rf_ref
                # one could iterate this logic with the newly freed rt, but in this case the above loop must be
                # changed


def rega(ctx: Context, fn: Fn, *, cold_spills: ta.Mapping[tuple[int, int], list[int]] | None = None) -> bool:
    return _Rega.create(ctx).rega(fn, cold_spills=cold_spills)
