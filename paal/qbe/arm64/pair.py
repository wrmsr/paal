"""
Post-RA arm64 load/store pairing (`ldp`/`stp`) — not in C qbe.

Scans each basic block after register allocation and stack-slot reuse to pair 64-bit GPR (`KL`) and FPR (`KD`)
loads or stores targeting adjacent 8-byte offsets from the same base register (within `stp`/`ldp`'s 7-bit signed
scaled offset range `[-512, 504]`). Also pairs across a small window of pure register-only or disjoint stack-slot
instructions when data and memory dependencies allow (sinking the first store down to the second, or hoisting the
second load up to the first).
"""
import typing as ta

from ...utils import dataclasses as dc
from ..load import loadsz
from ..load import storesz
from ..ops import O
from ..ops import is_load
from ..ops import is_store
from ..types import CBITS
from ..types import KD
from ..types import KL
from ..types import RCON
from ..types import RMEM
from ..types import RSLOT
from ..types import RTMP
from ..types import Fn
from ..types import Ins
from ..types import Ref
from ..types import is_reg
from ..types import kwide
from ..types import ref_type
from ..types import ref_val
from ..types import req
from ..types import rsval
from ..types import rtype
from .types import FP
from .types import IP1
from .types import LR
from .types import R0
from .types import SP
from .types import V0
from .types import V30


##


XZR_REG = -1  # sentinel register id for xzr in 64-bit zero stores

_PAIR_WINDOW = 12

_PURE_STOP_OPS: ta.AbstractSet[int] = frozenset((
    O.call,
    O.coldmap,
    O.salloc,
    O.swap,
    O.dbgloc,
    O.ldarl,
    O.stlrl,
    O.stlrb,
    O.casb,
    O.xcasb,
))


@dc.dataclass(frozen=True, slots=True)
class MemPair:
    is_store: bool
    cls: int     # KL or KD
    r1: int      # register id at [base, off], or XZR_REG for xzr store
    r2: int      # register id at [base, off + 8], or XZR_REG for xzr store
    base: int    # base register id (R0..LR or SP)
    off: int     # 8-byte-aligned offset in [-512, 504]
    is_slot: bool = False
    is_spill: bool = False


class _Access(ta.NamedTuple):
    is_store: bool
    cls: int
    reg: int      # register id or XZR_REG
    base: int
    off: int
    is_slot: bool
    is_spill: bool


def _is_spill_slot(ref: Ref, fn: Fn) -> bool:
    return ref_type(ref) == RSLOT and fn.first_spill_slot >= 0 and rsval(ref) >= fn.first_spill_slot


def _resolve_addr(
        ref: Ref,
        fn: Fn,
        slot_fn: ta.Callable[[Ref], int],
) -> tuple[int, int, bool, bool] | None:
    rt = rtype(ref)
    if rt == RSLOT:
        return FP, slot_fn(ref), True, _is_spill_slot(ref, fn)
    if rt == RTMP and is_reg(ref) and R0 <= ref_val(ref) <= SP:
        return ref_val(ref), 0, False, False

    if rt == RMEM:
        m = fn.mem[ref_val(ref)]
        if is_reg(m.base) and R0 <= ref_val(m.base) <= SP and m.offset.type == CBITS:
            return ref_val(m.base), m.offset.bits, False, False

    return None


def _is_zero_con(ref: Ref, fn: Fn) -> bool:
    if ref_type(ref) != RCON:
        return False
    c = fn.con[ref_val(ref)]
    return c.type == CBITS and type(c.bits) is int and c.bits == 0


def _is_data_reg(ref: Ref, cls: int) -> bool:
    if not is_reg(ref):
        return False
    rv = ref_val(ref)
    if cls == KL:
        return R0 <= rv <= LR and rv != IP1
    return V0 <= rv <= V30


def _classify(
        i: Ins,
        fn: Fn,
        slot_fn: ta.Callable[[Ref], int],
) -> _Access | None:
    op = i.op
    cls = i.cls
    if op == O.load and cls in (KL, KD) and _is_data_reg(i.to, cls):
        addr = _resolve_addr(i.arg0, fn, slot_fn)
        if addr is None:
            return None
        base, off, is_slot, is_spill = addr
        if base != IP1 and (off & 7) == 0 and -512 <= off <= 512:
            return _Access(False, cls, ref_val(i.to), base, off, is_slot, is_spill)
        return None

    if op == O.copy and cls in (KL, KD) and not req(i.to, i.arg0):
        if _is_data_reg(i.to, cls) and ref_type(i.arg0) == RSLOT:
            off = slot_fn(i.arg0)
            if (off & 7) == 0 and -512 <= off <= 512:
                return _Access(False, cls, ref_val(i.to), FP, off, True, _is_spill_slot(i.arg0, fn))
            return None

        if ref_type(i.to) == RSLOT:
            off = slot_fn(i.to)
            if (off & 7) != 0 or not -512 <= off <= 512:
                return None
            is_spill = _is_spill_slot(i.to, fn)
            if _is_data_reg(i.arg0, cls):
                return _Access(True, cls, ref_val(i.arg0), FP, off, True, is_spill)
            if cls == KL and _is_zero_con(i.arg0, fn):
                return _Access(True, KL, XZR_REG, FP, off, True, is_spill)

        return None

    if op in (O.storel, O.stored):
        scls = KL if op == O.storel else KD
        if _is_data_reg(i.arg0, scls):
            reg = ref_val(i.arg0)

        elif scls == KL and _is_zero_con(i.arg0, fn):
            reg = XZR_REG

        else:
            return None

        addr = _resolve_addr(i.arg1, fn, slot_fn)
        if addr is None:
            return None
        base, off, is_slot, is_spill = addr
        if base != IP1 and (off & 7) == 0 and -512 <= off <= 512:
            return _Access(True, scls, reg, base, off, is_slot, is_spill)

    return None


def _mem_span(
        i: Ins,
        fn: Fn,
        slot_fn: ta.Callable[[Ref], int],
) -> tuple[bool, int, int, int, bool, bool] | None:
    """Return (is_write, base, off, size, is_slot, is_spill) for a memory load, store, or RSLOT copy."""

    op = i.op
    if is_load(op):
        addr = _resolve_addr(i.arg0, fn, slot_fn)
        if addr is not None:
            base, off, is_slot, is_spill = addr
            return False, base, off, loadsz(i), is_slot, is_spill
        return None

    if is_store(op):
        addr = _resolve_addr(i.arg1, fn, slot_fn)
        if addr is not None:
            base, off, is_slot, is_spill = addr
            return True, base, off, storesz(i), is_slot, is_spill
        return None

    if op == O.copy:
        sz = 8 if kwide(i.cls) else 4
        if ref_type(i.to) == RSLOT and ref_type(i.arg0) != RSLOT and ref_type(i.arg0) != RMEM:
            return True, FP, slot_fn(i.to), sz, True, _is_spill_slot(i.to, fn)
        if ref_type(i.arg0) == RSLOT and is_reg(i.to):
            return False, FP, slot_fn(i.arg0), sz, True, _is_spill_slot(i.arg0, fn)

    return None


def _spans_disjoint(
        base1: int,
        off1: int,
        sz1: int,
        is_slot1: bool,
        is_spill1: bool,
        base2: int,
        off2: int,
        sz2: int,
        is_slot2: bool,
        is_spill2: bool,
) -> bool:
    if base1 == base2 and is_slot1 == is_slot2:
        return off1 + sz1 <= off2 or off2 + sz2 <= off1
    if is_spill1 and not is_slot2:
        return True
    if is_spill2 and not is_slot1:
        return True
    return False


def _is_pure_reg_op(i: Ins, fn: Fn) -> bool:
    op = i.op
    if op in _PURE_STOP_OPS or is_load(op) or is_store(op):
        return False
    if ref_type(i.to) in (RSLOT, RMEM):
        return False
    if op == O.addr:
        return True

    a = i.arg0
    at = ref_type(a)
    if at in (RSLOT, RMEM):
        return False
    if at == RCON and fn.con[ref_val(a)].type != CBITS:
        return False
    a = i.arg1
    at = ref_type(a)
    if at in (RSLOT, RMEM):
        return False
    if at == RCON and fn.con[ref_val(a)].type != CBITS:
        return False

    return True


def _ins_rw(i: Ins, fn: Fn) -> tuple[set[int], set[int]]:
    """Return (regs_read, regs_written) for a single post-RA instruction."""

    reads: set[int] = set()
    writes: set[int] = set()
    if is_reg(i.to):
        writes.add(ref_val(i.to))

    elif ref_type(i.to) == RSLOT:
        reads.add(FP)

    a = i.arg0
    if is_reg(a):
        reads.add(ref_val(a))
    elif ref_type(a) == RSLOT:
        reads.add(FP)
    elif ref_type(a) == RMEM:
        m = fn.mem[ref_val(a)]
        if is_reg(m.base):
            reads.add(ref_val(m.base))
        if is_reg(m.index):
            reads.add(ref_val(m.index))

    a = i.arg1
    if is_reg(a):
        reads.add(ref_val(a))
    elif ref_type(a) == RSLOT:
        reads.add(FP)
    elif ref_type(a) == RMEM:
        m = fn.mem[ref_val(a)]
        if is_reg(m.base):
            reads.add(ref_val(m.base))
        if is_reg(m.index):
            reads.add(ref_val(m.index))

    if i.op in (O.rem, O.urem):
        writes.add(IP1)
    return reads, writes


def _make_pair(c1: _Access, c2: _Access) -> MemPair | None:
    if c1.is_store != c2.is_store or c1.cls != c2.cls or c1.base != c2.base:
        return None
    diff = c2.off - c1.off
    if diff == 8:
        lo = c1.off
        r1, r2 = c1.reg, c2.reg

    elif diff == -8:
        lo = c2.off
        r1, r2 = c2.reg, c1.reg

    else:
        return None

    if not -512 <= lo <= 504 or (lo & 7) != 0:
        return None

    if not c1.is_store:
        # ARM64 ldp is UNPREDICTABLE when Rt == Rt2; c1 overwriting base invalidates c2's address.
        if c1.reg == c2.reg or c1.reg == c1.base:
            return None

    return MemPair(
        c1.is_store,
        c1.cls,
        r1,
        r2,
        c1.base,
        lo,
        is_slot=c1.is_slot and c2.is_slot,
        is_spill=c1.is_spill and c2.is_spill,
    )


def pair_block(
        ins: list[Ins],
        fn: Fn,
        slot_fn: ta.Callable[[Ref], int],
) -> list[Ins | MemPair] | None:
    """
    Pair adjacent or nearby 64-bit loads/stores in `ins` into `MemPair` records.
    Returns None when no pairs are formed (so callers keep the original list untouched).
    """

    n = len(ins)
    if n < 2:
        return None
    work: list[Ins | MemPair] = list(ins)
    changed = False
    k = 0
    while k < len(work) - 1:
        item = work[k]
        if not isinstance(item, Ins):
            k += 1
            continue

        c1 = _classify(item, fn, slot_fn)
        if c1 is None:
            k += 1
            continue

        # Fast path: strictly adjacent instruction.
        nxt = work[k + 1]
        if isinstance(nxt, Ins) and (c2 := _classify(nxt, fn, slot_fn)) is not None:
            if (mp := _make_pair(c1, c2)) is not None:
                work[k] = mp
                del work[k + 1]
                changed = True
                k += 1
                continue

        # Windowed path: peek up to _PAIR_WINDOW instructions ahead.
        limit = min(len(work), k + 1 + _PAIR_WINDOW)
        paired = False
        if c1.is_store:
            # Sinking store c1 past work[k+1..j-1] to pair with c2 at work[j].
            for j in range(k + 1, limit):
                wj = work[j]
                if isinstance(wj, MemPair):
                    if not wj.is_store and (
                            c1.base in (wj.r1, wj.r2) or
                            (c1.reg != XZR_REG and c1.reg in (wj.r1, wj.r2))
                    ):
                        break
                    if _spans_disjoint(
                            c1.base,
                            c1.off,
                            8,
                            c1.is_slot,
                            c1.is_spill,
                            wj.base,
                            wj.off,
                            16,
                            wj.is_slot,
                            wj.is_spill,
                    ):
                        continue
                    break

                if j > k + 1:
                    c2 = _classify(wj, fn, slot_fn)
                    if c2 is not None and (mp := _make_pair(c1, c2)) is not None:
                        work[j] = mp
                        del work[k]
                        changed = True
                        paired = True
                        break

                if wj.op in _PURE_STOP_OPS:
                    break

                # Can c1 sink past wj?
                _, writes = _ins_rw(wj, fn)
                if c1.base in writes or (c1.reg != XZR_REG and c1.reg in writes):
                    break
                if _is_pure_reg_op(wj, fn):
                    continue

                if (ms := _mem_span(wj, fn, slot_fn)) is not None:
                    _, base_m, off_m, sz_m, is_slot_m, is_spill_m = ms
                    if _spans_disjoint(
                            c1.base,
                            c1.off,
                            8,
                            c1.is_slot,
                            c1.is_spill,
                            base_m,
                            off_m,
                            sz_m,
                            is_slot_m,
                            is_spill_m,
                    ):
                        continue

                break
        else:
            # Hoisting load c2 from work[j] up past work[k+1..j-1] to pair with c1 at work[k].
            mid_reads: set[int] = set()
            mid_writes: set[int] = set()
            mid_mem_writes: list[tuple[int, int, int, bool, bool]] = []
            for j in range(k + 1, limit):
                wj = work[j]
                if isinstance(wj, MemPair):
                    if not wj.is_store:
                        if c1.base in (wj.r1, wj.r2):
                            break
                        mid_reads.add(wj.base)
                        mid_writes.add(wj.r1)
                        mid_writes.add(wj.r2)
                        continue
                    if wj.base == c1.base or (c1.is_spill and not wj.is_slot) or (not c1.is_slot and wj.is_spill):
                        mid_mem_writes.append((wj.base, wj.off, 16, wj.is_slot, wj.is_spill))
                        mid_reads.add(wj.base)
                        if wj.r1 != XZR_REG:
                            mid_reads.add(wj.r1)
                        if wj.r2 != XZR_REG:
                            mid_reads.add(wj.r2)
                        continue
                    break

                if j > k + 1:
                    c2 = _classify(wj, fn, slot_fn)
                    if c2 is not None and (mp := _make_pair(c1, c2)) is not None:
                        if c2.reg not in mid_reads and c2.reg not in mid_writes:
                            mem_ok = all(
                                _spans_disjoint(
                                    c2.base,
                                    c2.off,
                                    8,
                                    c2.is_slot,
                                    c2.is_spill,
                                    bm,
                                    om,
                                    sm,
                                    ism,
                                    ispm,
                                )
                                for bm, om, sm, ism, ispm in mid_mem_writes
                            )
                            if mem_ok:
                                work[k] = mp
                                del work[j]
                                changed = True
                                paired = True
                                break

                if wj.op in _PURE_STOP_OPS:
                    break

                # Can a future load c2 hoist past wj?
                reads, writes = _ins_rw(wj, fn)
                if c1.base in writes:
                    break

                if _is_pure_reg_op(wj, fn):
                    mid_reads |= reads
                    mid_writes |= writes
                    continue

                if (ms := _mem_span(wj, fn, slot_fn)) is not None:
                    is_wr, base_m, off_m, sz_m, is_slot_m, is_spill_m = ms
                    if is_wr:
                        if not (
                                (base_m == c1.base and is_slot_m == c1.is_slot) or
                                (c1.is_spill and not is_slot_m) or
                                (not c1.is_slot and is_spill_m)
                        ):
                            break
                        mid_mem_writes.append((base_m, off_m, sz_m, is_slot_m, is_spill_m))

                    mid_reads |= reads
                    mid_writes |= writes
                    continue

                if is_load(wj.op):
                    mid_reads |= reads
                    mid_writes |= writes
                    continue

                break

        if not paired or not c1.is_store:
            k += 1

    return work if changed else None
