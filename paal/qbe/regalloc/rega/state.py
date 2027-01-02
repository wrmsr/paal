"""
Register-allocator state (`_Rega`), boundary snapshots (`SavedMap`), bidirectional register map (`RMap`), and
core register allocation/freeing primitives.
"""
import array
import typing as ta

from ....utils import dataclasses as dc
from ...ir.bits import bit
from ...ir.check import check
from ...ir.check import die
from ...ir.dump import IrDumper
from ...ir.insbuf import InsBuf
from ...ir.ops import NOP
from ...ir.ops import O
from ...ir.ops import optab
from ...ir.types import SLOT
from ...ir.types import TMP
from ...ir.types import TMP0
from ...ir.types import Fn
from ...ir.types import Mem
from ...ir.types import R
from ...ir.types import Ref
from ...ir.types import Target
from ...ir.types import Tmp
from ...ir.types import kbase
from ...ir.util import phicls


##


U32_MASK = 0xFFFFFFFF

TWO_ADDR: ta.Sequence[bool] = tuple(
    op in (
        O.add, O.sub, O.and_, O.or_, O.xor, O.mul, O.shl, O.shr, O.sar, O.neg,
        O.vaddl, O.vsubl, O.vand, O.vor, O.vxor, O.vaddd, O.vsubd, O.vmuld, O.vdivd, O.vmind, O.vmaxd,
        O.vaddw, O.vsubw, O.vmulw, O.vminsw, O.vmaxsw, O.vminuw, O.vmaxuw,
        O.vadds, O.vsubs, O.vmuls, O.vdivs, O.vmins, O.vmaxs,
        O.vaddh, O.vsubh, O.vmulh, O.vminsh, O.vmaxsh, O.vminuh, O.vmaxuh,
        O.vaddb, O.vsubb, O.vminsb, O.vmaxsb, O.vminub, O.vmaxub,
        O.vshll, O.vshrl, O.vshlw, O.vshrw, O.vsarw, O.vshlh, O.vshrh, O.vsarh,
    )
    for op in range(NOP)
)
COMMUTES: ta.Sequence[bool] = tuple(bool(optab[op].commutes) for op in range(NOP))


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class SavedMap:
    """Compact POD boundary map referencing slices of `_Rega._snap_ts` / `_Rega._snap_rs`."""

    off: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    n: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    rmask_lo: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    rmask_hi: int = dc.field(default=0) | dc.field_options(unboxed='u32')


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class RMap:
    """Bidirectional register map plus the active temporaries in insertion order (at most one per register)."""

    reg: array.array = dc.field() | dc.field_options(repr_fn='short')
    ts: list[int] = dc.field() | dc.field_options(repr_fn='short')
    rt: array.array = dc.field() | dc.field_options(repr_fn='short')
    w: array.array = dc.field() | dc.field_options(repr_fn='short')
    wmask_lo: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    wmask_hi: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    rmask_lo: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    rmask_hi: int = dc.field(default=0) | dc.field_options(unboxed='u32')


def make_rmap(ntmp: int) -> RMap:
    return RMap(
        reg=array.array('i', [-1]) * ntmp,
        ts=[],
        rt=array.array('i', bytes(TMP0 * 4)),
        w=array.array('i', bytes(TMP0 * 4)),
    )


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class Pm:
    src: Ref = dc.field(default=R) | dc.field_options(unboxed='u32')
    dst: Ref = dc.field(default=R) | dc.field_options(unboxed='u32')
    cls: int = dc.field(default=0) | dc.field_options(unboxed='i32')


def sfind(snap_ts: array.array, snap_rs: array.array, off: int, n: int, t: int) -> int:
    end = off + n
    for k in range(off, end):
        if snap_ts[k] == t:
            return snap_rs[k]
    return -1


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class _Rega:
    buf: InsBuf = dc.field() | dc.field_options(repr_fn='short')
    target: Target = dc.field() | dc.field_options(repr_fn='short')
    tmp: list[Tmp] = dc.field() | dc.field_options(repr_fn='short')
    mem: list[Mem] = dc.field() | dc.field_options(repr_fn='short')
    pm: list[Pm] = dc.field() | dc.field_options(repr_fn='short')
    m0_ts: array.array = dc.field() | dc.field_options(repr_fn='short')
    m0_rs: array.array = dc.field() | dc.field_options(repr_fn='short')
    ra_k: array.array = dc.field() | dc.field_options(repr_fn='short')
    ra_v: array.array = dc.field() | dc.field_options(repr_fn='short')
    prio_keys: array.array = dc.field() | dc.field_options(repr_fn='short')
    rl_buf: array.array = dc.field() | dc.field_options(repr_fn='short')
    snap_ts: array.array = dc.field() | dc.field_options(repr_fn='short')
    snap_rs: array.array = dc.field() | dc.field_options(repr_fn='short')
    rsave_mask: int = dc.field(default=0) | dc.field_options(unboxed=False)
    gpr_mask: int = dc.field(default=0) | dc.field_options(unboxed=False)
    fpr_mask: int = dc.field(default=0) | dc.field_options(unboxed=False)
    regu_lo: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    regu_hi: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    npm: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    pm_slot: Ref = dc.field(default=R) | dc.field_options(unboxed='u32')
    pm_slot_tid: int = dc.field(default=-1) | dc.field_options(unboxed='i32')
    pm_vslot: Ref = dc.field(default=R) | dc.field_options(unboxed='u32')
    snap_pos: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    loop: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    stmov: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    stblk: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    gpr0: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    gpr1: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    fpr0: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    fpr1: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    nreg: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    gpr_lo: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    gpr_hi: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    fpr_lo: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    fpr_hi: int = dc.field(default=0) | dc.field_options(unboxed='u32')
    two_addr: bool = dc.field(default=False) | dc.field_options(unboxed='bool')
    fn: Fn | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    dumper: IrDumper | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    check_abort: ta.Callable[[], None] | None = dc.field(default=None) | dc.field_options(repr_fn='short')

    @classmethod
    def create(
            cls,
            buf: InsBuf,
            target: Target,
            *,
            dumper: IrDumper | None = None,
            check_abort: ta.Callable[[], None] | None = None,
    ) -> _Rega:
        t_ = target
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
            buf=buf,
            target=target,
            tmp=[],
            mem=[],
            pm=[],
            m0_ts=array.array('i', bytes(TMP0 * 4)),
            m0_rs=array.array('i', bytes(TMP0 * 4)),
            ra_k=array.array('i', [0, 0, 0, 0]),
            ra_v=array.array('i', [0, 0, 0, 0]),
            prio_keys=array.array('q', [0]) * 64,
            rl_buf=array.array('i', bytes(64 * 4)),
            snap_ts=array.array('i'),
            snap_rs=array.array('i'),
            rsave_mask=rsave_mask & ~t_.rglob,
            gpr_mask=gpr_range & ~t_.rglob,
            fpr_mask=fpr_range & ~t_.rglob,
            gpr0=gpr0,
            gpr1=gpr1,
            fpr0=fpr0,
            fpr1=fpr1,
            nreg=t_.ngpr + t_.nfpr,
            gpr_lo=gpr_range & U32_MASK,
            gpr_hi=gpr_range >> 32,
            fpr_lo=fpr_range & U32_MASK,
            fpr_hi=fpr_range >> 32,
            two_addr=t_.two_addr,
            dumper=dumper,
            check_abort=check_abort,
        )

    def hint(self, t: int) -> int:
        tmp = self.tmp
        tm = tmp[t]
        if tm.phi:
            return tmp[phicls(t, tmp)].hint_r
        return tm.hint_r

    def sethint(self, t: int, r: int) -> None:
        p = self.tmp[phicls(t, self.tmp)]
        if p.hint_r == -1 or p.hint_w > self.loop:
            p.hint_r = r
            p.hint_w = self.loop
            self.tmp[t].visit = -1

    def save(self, cur: RMap) -> SavedMap:
        n = len(cur.ts)
        pos = self.snap_pos
        sts = self.snap_ts
        srs = self.snap_rs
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
        self.snap_pos = pos + n
        return SavedMap(pos, n, cur.rmask_lo, cur.rmask_hi)

    def rref(self, m: SavedMap, t: int) -> Ref:
        r = sfind(self.snap_ts, self.snap_rs, m.off, m.n, t)
        if r == -1:
            s = self.tmp[t].slot
            check(s != -1, 'should have spilled')
            return SLOT(s)

        return TMP(r)

    def radd(self, m: RMap, t: int, r: int) -> None:
        reg = m.reg
        if not (t >= TMP0 or t == r):
            check(False, 'invalid temporary')
        if not ((self.gpr0 <= r < self.gpr1) or (self.fpr0 <= r < self.fpr1)):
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
        if len(m.ts) >= self.nreg:
            check(False, 'too many mappings')
        reg[t] = r
        m.ts.append(t)
        m.rt[r] = t
        if r < 32:
            m.rmask_lo = (m.rmask_lo & U32_MASK) | bbit
            self.regu_lo = (self.regu_lo & U32_MASK) | bbit
        else:
            m.rmask_hi = (m.rmask_hi & U32_MASK) | bbit
            self.regu_hi = (self.regu_hi & U32_MASK) | bbit

    def ralloctry(self, m: RMap, t: int, try_: bool) -> Ref:
        rlo = m.rmask_lo
        rhi = m.rmask_hi
        if t < TMP0:
            if not (((rlo >> t) & 1) if t < 32 else ((rhi >> (t - 32)) & 1)):
                check(False)
            return TMP(t)

        r_cur = m.reg[t]
        if r_cur != -1:
            return TMP(r_cur)
        tmp = self.tmp
        r = tmp[t].visit
        # (a register, where it is one: `visit` and a hint's `r` are -1 or a register, of this class)
        if r == -1 or (((rlo >> r) & 1) if r < 32 else ((rhi >> (r - 32)) & 1)):
            r = self.hint(t)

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
                clo = self.gpr_lo
                chi = self.gpr_hi
            else:
                clo = self.fpr_lo
                chi = self.fpr_hi
            free_lo = clo & (U32_MASK ^ (alo | rlo))
            if free_lo != 0:
                r = (free_lo & -free_lo).bit_length() - 1
            else:
                free_hi = chi & (U32_MASK ^ (ahi | rhi))
                if free_hi != 0:
                    r = 32 + (free_hi & -free_hi).bit_length() - 1
                elif r == -1 or (((rlo >> r) & 1) if r < 32 else ((rhi >> (r - 32)) & 1)):
                    if try_:
                        return R
                    free2_lo = clo & (U32_MASK ^ rlo)
                    if free2_lo != 0:
                        r = (free2_lo & -free2_lo).bit_length() - 1
                    else:
                        free2_hi = chi & (U32_MASK ^ rhi)
                        if free2_hi != 0:
                            r = 32 + (free2_hi & -free2_hi).bit_length() - 1
                        else:
                            return die('no more regs')

        self.radd(m, t, r)
        self.sethint(t, r)
        tmp[t].visit = r
        h = self.hint(t)
        if h != -1 and h != r:
            if h < 32:
                if not ((alo >> h) & 1):
                    m.w[h] = t
                    m.wmask_lo = (m.wmask_lo & U32_MASK) | (1 << h)
            elif not ((ahi >> (h - 32)) & 1):
                m.w[h] = t
                m.wmask_hi = (m.wmask_hi & U32_MASK) | (1 << (h - 32))
        return TMP(r)

    def ralloc(self, m: RMap, t: int) -> Ref:
        return self.ralloctry(m, t, False)

    def rfree(self, m: RMap, t: int) -> int:
        if not (t >= TMP0 or not (bit(t) & self.target.rglob)):
            check(False)
        reg = m.reg
        r = reg[t]
        if r == -1:
            return -1
        reg[t] = -1
        # Preserve allocation order for snapshots, parallel moves and spill selection.
        m.ts.remove(t)
        if r < 32:
            m.rmask_lo = (m.rmask_lo & U32_MASK) & (U32_MASK ^ (1 << r))
        else:
            m.rmask_hi = (m.rmask_hi & U32_MASK) & (U32_MASK ^ (1 << (r - 32)))
        m.rt[r] = 0
        if not (t >= TMP0 or t == r):
            check(False)
        return r

    def mdump(self, m: SavedMap, out: ta.TextIO) -> None:
        sts = self.snap_ts
        srs = self.snap_rs
        for k in range(m.off, m.off + m.n):
            t = sts[k]
            if t >= TMP0:
                out.write(f' ({self.tmp[t].name}, R{srs[k]})')

        out.write('\n')
