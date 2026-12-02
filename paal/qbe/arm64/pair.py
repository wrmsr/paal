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
from ..types import req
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

_PAIR_WINDOW = 6

_PURE_STOP_OPS: ta.AbstractSet[int] = frozenset((
    O.call,
    O.salloc,
    O.swap,
    O.dbgloc,
    O.ldarl,
    O.stlrl,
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


class _Access(ta.NamedTuple):
    is_store: bool
    cls: int
    reg: int      # register id or XZR_REG
    base: int
    off: int
    is_slot: bool


def _resolve_addr(
        ref: Ref,
        fn: Fn,
        slot_fn: ta.Callable[[Ref], int],
) -> tuple[int, int, bool] | None:
    rt = rtype(ref)
    if rt == RSLOT:
        return FP, slot_fn(ref), True
    if rt == RTMP and is_reg(ref) and R0 <= ref.val <= SP:
        return ref.val, 0, False

    if rt == RMEM:
        m = fn.mem[ref.val]
        if is_reg(m.base) and R0 <= m.base.val <= SP and m.offset.type == CBITS:
            return m.base.val, m.offset.bits, False

    return None


def _is_zero_con(ref: Ref, fn: Fn) -> bool:
    if ref.type != RCON:
        return False
    c = fn.con[ref.val]
    return c.type == CBITS and type(c.bits) is int and c.bits == 0


def _is_data_reg(ref: Ref, cls: int) -> bool:
    if not is_reg(ref):
        return False
    rv = ref.val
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
        addr = _resolve_addr(i.arg[0], fn, slot_fn)
        if addr is None:
            return None
        base, off, is_slot = addr
        if base != IP1 and (off & 7) == 0 and -512 <= off <= 512:
            return _Access(False, cls, i.to.val, base, off, is_slot)
        return None

    if op == O.copy and cls in (KL, KD) and not req(i.to, i.arg[0]):
        if _is_data_reg(i.to, cls) and i.arg[0].type == RSLOT:
            off = slot_fn(i.arg[0])
            if (off & 7) == 0 and -512 <= off <= 512:
                return _Access(False, cls, i.to.val, FP, off, True)
            return None

        if i.to.type == RSLOT:
            off = slot_fn(i.to)
            if (off & 7) != 0 or not -512 <= off <= 512:
                return None
            if _is_data_reg(i.arg[0], cls):
                return _Access(True, cls, i.arg[0].val, FP, off, True)
            if cls == KL and _is_zero_con(i.arg[0], fn):
                return _Access(True, KL, XZR_REG, FP, off, True)

        return None

    if op in (O.storel, O.stored):
        scls = KL if op == O.storel else KD
        if _is_data_reg(i.arg[0], scls):
            reg = i.arg[0].val

        elif scls == KL and _is_zero_con(i.arg[0], fn):
            reg = XZR_REG

        else:
            return None

        addr = _resolve_addr(i.arg[1], fn, slot_fn)
        if addr is None:
            return None
        base, off, is_slot = addr
        if base != IP1 and (off & 7) == 0 and -512 <= off <= 512:
            return _Access(True, scls, reg, base, off, is_slot)

    return None


def _slot_span(
        i: Ins,
        slot_fn: ta.Callable[[Ref], int],
) -> tuple[bool, int, int] | None:
    """If `i` is a direct RSLOT load or store (including copy to/from RSLOT), return (is_write, off, size)."""

    op = i.op
    if is_load(op) and i.arg[0].type == RSLOT:
        return False, slot_fn(i.arg[0]), loadsz(i)
    if is_store(op) and i.arg[1].type == RSLOT:
        return True, slot_fn(i.arg[1]), storesz(i)

    if op == O.copy:
        sz = 8 if kwide(i.cls) else 4
        if i.to.type == RSLOT and i.arg[0].type != RSLOT and i.arg[0].type != RMEM:
            return True, slot_fn(i.to), sz
        if i.arg[0].type == RSLOT and is_reg(i.to):
            return False, slot_fn(i.arg[0]), sz

    return None


def _is_pure_reg_op(i: Ins, fn: Fn) -> bool:
    op = i.op
    if op in _PURE_STOP_OPS or is_load(op) or is_store(op):
        return False
    if i.to.type in (RSLOT, RMEM):
        return False
    if op == O.addr:
        return True

    for a in i.arg:
        if a.type in (RSLOT, RMEM):
            return False
        if a.type == RCON and fn.con[a.val].type != CBITS:
            return False

    return True


def _ins_rw(i: Ins, fn: Fn) -> tuple[set[int], set[int]]:
    """Return (regs_read, regs_written) for a single post-RA instruction."""

    reads: set[int] = set()
    writes: set[int] = set()
    if is_reg(i.to):
        writes.add(i.to.val)

    elif i.to.type == RSLOT:
        reads.add(FP)

    for a in i.arg:
        if is_reg(a):
            reads.add(a.val)

        elif a.type == RSLOT:
            reads.add(FP)

        elif a.type == RMEM:
            m = fn.mem[a.val]
            if is_reg(m.base):
                reads.add(m.base.val)
            if is_reg(m.index):
                reads.add(m.index.val)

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

    return MemPair(c1.is_store, c1.cls, r1, r2, c1.base, lo)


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
                if not isinstance(wj, Ins):
                    break

                if j > k + 1:
                    c2 = _classify(wj, fn, slot_fn)
                    if c2 is not None and (mp := _make_pair(c1, c2)) is not None:
                        work[j] = mp
                        del work[k]
                        changed = True
                        paired = True
                        break

                # Can c1 sink past wj?
                _, writes = _ins_rw(wj, fn)
                if c1.base in writes or (c1.reg != XZR_REG and c1.reg in writes):
                    break
                if _is_pure_reg_op(wj, fn):
                    continue

                if c1.is_slot and (span := _slot_span(wj, slot_fn)) is not None:
                    _, off_m, sz_m = span
                    if off_m + sz_m <= c1.off or c1.off + 8 <= off_m:
                        continue

                break
        else:
            # Hoisting load c2 from work[j] up past work[k+1..j-1] to pair with c1 at work[k].
            mid_reads: set[int] = set()
            mid_writes: set[int] = set()
            mid_slot_writes: list[tuple[int, int]] = []
            for j in range(k + 1, limit):
                wj = work[j]
                if not isinstance(wj, Ins):
                    break

                if j > k + 1:
                    c2 = _classify(wj, fn, slot_fn)
                    if c2 is not None and (mp := _make_pair(c1, c2)) is not None:
                        if c2.reg not in mid_reads and c2.reg not in mid_writes:
                            slot_ok = True
                            if mid_slot_writes:
                                if not c2.is_slot:
                                    slot_ok = False
                                else:
                                    for off_m, sz_m in mid_slot_writes:
                                        if not (off_m + sz_m <= c2.off or c2.off + 8 <= off_m):
                                            slot_ok = False
                                            break

                            if slot_ok:
                                work[k] = mp
                                del work[j]
                                changed = True
                                paired = True
                                break

                # Can a future load c2 hoist past wj?
                reads, writes = _ins_rw(wj, fn)
                if c1.base in writes:
                    break

                if _is_pure_reg_op(wj, fn):
                    mid_reads |= reads
                    mid_writes |= writes
                    continue

                if (span := _slot_span(wj, slot_fn)) is not None:
                    is_wr, off_m, sz_m = span
                    if is_wr:
                        if not c1.is_slot:
                            break
                        mid_slot_writes.append((off_m, sz_m))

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
