"""
Post-RA arm64 load/store pairing (`ldp`/`stp`) - not in C qbe.

Scans each basic block after register allocation and stack-slot reuse to pair 64-bit GPR (`KL`) and FPR (`KD`)
loads or stores targeting adjacent 8-byte offsets from the same base register (within `stp`/`ldp`'s 7-bit signed
scaled offset range `[-512, 504]`). Also pairs across a small window of pure register-only or disjoint stack-slot
instructions when data and memory dependencies allow (sinking the first store down to the second, or hoisting the
second load up to the first).
"""
import typing as ta

from ....utils import dataclasses as dc
from ...ir.ops import NOP
from ...ir.ops import J
from ...ir.ops import O
from ...ir.ops import is_atomic_op
from ...ir.ops import is_load
from ...ir.ops import is_store
from ...ir.ops import is_vload
from ...ir.ops import is_vred
from ...ir.ops import is_vstore
from ...ir.types import CBITS
from ...ir.types import KD
from ...ir.types import KL
from ...ir.types import KS
from ...ir.types import KV
from ...ir.types import KW
from ...ir.types import RCON
from ...ir.types import RMEM
from ...ir.types import RSLOT
from ...ir.types import RTMP
from ...ir.types import Blk
from ...ir.types import Fn
from ...ir.types import Ins
from ...ir.types import R
from ...ir.types import Ref
from ...ir.types import is_reg
from ...ir.types import kwide
from ...ir.types import ref_type
from ...ir.types import ref_val
from ...ir.types import req
from ...ir.types import rsval
from ...ir.types import rtype
from ...opt.load import loadsz
from ...opt.load import storesz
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
    O.jtaddr,
    *(op for op in range(NOP) if is_vload(op) or is_vstore(op) or is_vred(op)),
    *(op for op in range(NOP) if is_atomic_op(op)),
))


@dc.dataclass(frozen=True, slots=True)
class MemPair:
    is_store: bool
    cls: int     # KL, KD, KW, or KS
    r1: int      # register id at [base, off], or XZR_REG for xzr/wzr store
    r2: int      # register id at [base, off + size], or XZR_REG for xzr/wzr store
    base: int    # base register id (R0..LR or SP)
    off: int     # aligned offset in [-512, 504] (8-byte) or [-256, 252] (4-byte)
    size: int = 8            # element size in bytes (4 or 8)
    signed_word: bool = False  # True -> `ldpsw` (32-bit sign-extended into KL)
    is_slot: bool = False
    is_spill: bool = False


@dc.dataclass(frozen=True, slots=True)
class MulAcc:
    """Post-RA `mul r, a, b; add/sub r, ...` fused into `madd`/`msub r, a, b, c`."""

    is_sub: bool
    cls: int     # KW or KL
    rd: int
    rn: int
    rm: int
    ra: int


class _Access(ta.NamedTuple):
    is_store: bool
    cls: int
    reg: int      # register id or XZR_REG
    base: int
    off: int
    size: int     # 4 or 8
    signed_word: bool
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
        if req(m.index, R) and is_reg(m.base) and R0 <= ref_val(m.base) <= SP and m.offset.type == CBITS:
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
    if cls in (KL, KW):
        return R0 <= rv <= LR and rv != IP1
    return V0 <= rv <= V30


def _off_ok(off: int, sz: int) -> bool:
    if sz == 8:
        return (off & 7) == 0 and -512 <= off <= 512
    return (off & 3) == 0 and -256 <= off <= 256


def _classify(
        i: Ins,
        fn: Fn,
        slot_fn: ta.Callable[[Ref], int],
) -> _Access | None:
    op = i.op
    cls = i.cls
    if op == O.load and cls in (KL, KD, KW, KS) and _is_data_reg(i.to, cls):
        addr = _resolve_addr(i.arg0, fn, slot_fn)
        if addr is None:
            return None
        base, off, is_slot, is_spill = addr
        sz = 8 if cls in (KL, KD) else 4
        if base != IP1 and _off_ok(off, sz):
            return _Access(False, cls, ref_val(i.to), base, off, sz, False, is_slot, is_spill)
        return None

    if op == O.loaduw and cls in (KW, KL) and _is_data_reg(i.to, KW):
        # 32-bit `ldp w1, w2` zero-extends both destinations into x1/x2 just like `ldr w`.
        addr = _resolve_addr(i.arg0, fn, slot_fn)
        if addr is None:
            return None
        base, off, is_slot, is_spill = addr
        if base != IP1 and _off_ok(off, 4):
            return _Access(False, KW, ref_val(i.to), base, off, 4, False, is_slot, is_spill)
        return None

    if op == O.loadsw and cls in (KW, KL) and _is_data_reg(i.to, cls):
        addr = _resolve_addr(i.arg0, fn, slot_fn)
        if addr is None:
            return None
        base, off, is_slot, is_spill = addr
        if base != IP1 and _off_ok(off, 4):
            return _Access(False, cls, ref_val(i.to), base, off, 4, cls == KL, is_slot, is_spill)
        return None

    if op == O.copy and cls in (KL, KD, KW, KS) and not req(i.to, i.arg0):
        sz = 8 if cls in (KL, KD) else 4
        if _is_data_reg(i.to, cls) and ref_type(i.arg0) == RSLOT:
            off = slot_fn(i.arg0)
            if _off_ok(off, sz):
                return _Access(False, cls, ref_val(i.to), FP, off, sz, False, True, _is_spill_slot(i.arg0, fn))
            return None

        if ref_type(i.to) == RSLOT:
            off = slot_fn(i.to)
            if not _off_ok(off, sz):
                return None
            is_spill = _is_spill_slot(i.to, fn)
            if _is_data_reg(i.arg0, cls):
                return _Access(True, cls, ref_val(i.arg0), FP, off, sz, False, True, is_spill)
            if cls in (KL, KW) and _is_zero_con(i.arg0, fn):
                return _Access(True, cls, XZR_REG, FP, off, sz, False, True, is_spill)

        return None

    if op in (O.storel, O.stored, O.storew, O.stores):
        scls = KL if op == O.storel else KD if op == O.stored else KW if op == O.storew else KS
        sz = 8 if scls in (KL, KD) else 4
        if _is_data_reg(i.arg0, scls):
            reg = ref_val(i.arg0)

        elif scls in (KL, KW) and _is_zero_con(i.arg0, fn):
            reg = XZR_REG

        else:
            return None

        addr = _resolve_addr(i.arg1, fn, slot_fn)
        if addr is None:
            return None
        base, off, is_slot, is_spill = addr
        if base != IP1 and _off_ok(off, sz):
            return _Access(True, scls, reg, base, off, sz, False, is_slot, is_spill)

    return None


def _mem_span(
        i: Ins,
        fn: Fn,
        slot_fn: ta.Callable[[Ref], int],
) -> tuple[bool, int, int, int, bool, bool] | None:
    """Return (is_write, base, off, size, is_slot, is_spill) for a memory load, store, or RSLOT copy."""

    op = i.op
    if is_load(op) or is_vload(op):
        addr = _resolve_addr(i.arg0, fn, slot_fn)
        if addr is not None:
            base, off, is_slot, is_spill = addr
            return False, base, off, loadsz(i), is_slot, is_spill
        return None

    if is_store(op) or is_vstore(op):
        addr = _resolve_addr(i.arg1, fn, slot_fn)
        if addr is not None:
            base, off, is_slot, is_spill = addr
            return True, base, off, storesz(i), is_slot, is_spill
        return None

    if op == O.copy:
        sz = 16 if i.cls == KV else (8 if kwide(i.cls) else 4)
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


def _add_regs(i: Ins, fn: Fn, blocked: set[int]) -> None:
    """A hoisted load must not overwrite a register read or written in the window."""

    if is_reg(i.to):
        blocked.add(i.to)
    elif ref_type(i.to) == RSLOT:
        blocked.add(FP)

    for a in (i.arg0, i.arg1):
        if is_reg(a):
            blocked.add(a)
        elif ref_type(a) == RSLOT:
            blocked.add(FP)
        elif ref_type(a) == RMEM:
            m = fn.mem[ref_val(a)]
            if is_reg(m.base):
                blocked.add(m.base)
            if is_reg(m.index):
                blocked.add(m.index)


def _make_pair(c1: _Access, c2: _Access) -> MemPair | None:
    if (
            c1.is_store != c2.is_store or
            c1.cls != c2.cls or
            c1.base != c2.base or
            c1.size != c2.size or
            c1.signed_word != c2.signed_word
    ):
        return None
    sz = c1.size
    diff = c2.off - c1.off
    if diff == sz:
        lo = c1.off
        r1, r2 = c1.reg, c2.reg

    elif diff == -sz:
        lo = c2.off
        r1, r2 = c2.reg, c1.reg

    else:
        return None

    if sz == 8:
        if not -512 <= lo <= 504 or (lo & 7) != 0:
            return None
    elif not -256 <= lo <= 252 or (lo & 3) != 0:
        return None

    if not c1.is_store:
        # ARM64 ldp/ldpsw is UNPREDICTABLE when Rt == Rt2; c1 overwriting base invalidates c2's address.
        if c1.reg == c2.reg or c1.reg == c1.base:
            return None

    return MemPair(
        c1.is_store,
        c1.cls,
        r1,
        r2,
        c1.base,
        lo,
        size=sz,
        signed_word=c1.signed_word,
        is_slot=c1.is_slot and c2.is_slot,
        is_spill=c1.is_spill and c2.is_spill,
    )


def _reg_dead_after(
        reg: int,
        work: list[Ins | MemPair | MulAcc],
        start: int,
        b: Blk | None,
        fn: Fn,
) -> bool:
    if reg == FP:
        return False
    for j in range(start, len(work)):
        wj = work[j]
        if isinstance(wj, MemPair):
            if wj.base == reg or (wj.is_store and reg in (wj.r1, wj.r2)):
                return False
            if not wj.is_store and reg in (wj.r1, wj.r2):
                return True
            continue
        if isinstance(wj, MulAcc):
            if reg in (wj.rn, wj.rm, wj.ra):
                return False
            if wj.rd == reg:
                return True
            continue
        if wj.op in (O.call, O.coldmap, O.swap, O.vastart, O.vaarg):
            return False
        for a in (wj.arg0, wj.arg1):
            if is_reg(a) and ref_val(a) == reg:
                return False
            if ref_type(a) == RMEM:
                m = fn.mem[ref_val(a)]
                if (is_reg(m.base) and ref_val(m.base) == reg) or (is_reg(m.index) and ref_val(m.index) == reg):
                    return False
        if is_reg(wj.to) and ref_val(wj.to) == reg:
            return True
    if b is None:
        return False
    jt = b.jmp.type
    if jt == J.ret0:
        return True
    if jt in (J.retw, J.retl, J.rets, J.retd):
        if is_reg(b.jmp.arg) and ref_val(b.jmp.arg) == reg:
            return False
        return reg != R0
    return False


def _try_mul_acc(
        i1: Ins,
        i2: Ins,
        work: list[Ins | MemPair | MulAcc],
        after_idx: int,
        b: Blk | None,
        fn: Fn,
) -> MulAcc | None:
    """Fuse adjacent `mul t, a, b; add/sub d, ...` into `madd`/`msub d, a, b, c` when `t` is dead after `i2`."""

    if i1.op != O.mul or i1.cls not in (KW, KL):
        return None
    if i2.op not in (O.add, O.sub) or i2.cls != i1.cls:
        return None
    if not (
            _is_data_reg(i1.to, i1.cls) and
            _is_data_reg(i1.arg0, i1.cls) and
            _is_data_reg(i1.arg1, i1.cls) and
            _is_data_reg(i2.to, i2.cls) and
            _is_data_reg(i2.arg0, i2.cls) and
            _is_data_reg(i2.arg1, i2.cls)
    ):
        return None
    if i2.op == O.add:
        if req(i2.arg0, i1.to) and not req(i2.arg1, i1.to):
            ra = ref_val(i2.arg1)
        elif req(i2.arg1, i1.to) and not req(i2.arg0, i1.to):
            ra = ref_val(i2.arg0)
        else:
            return None
        is_sub = False
    else:
        # `msub rd, rn, rm, ra` computes `ra - rn * rm` (so `i2` must be `sub d, ra, t`).
        if not (req(i2.arg1, i1.to) and not req(i2.arg0, i1.to)):
            return None
        ra = ref_val(i2.arg0)
        is_sub = True

    if not req(i2.to, i1.to) and not _reg_dead_after(ref_val(i1.to), work, after_idx, b, fn):
        return None
    return MulAcc(is_sub, i1.cls, ref_val(i2.to), ref_val(i1.arg0), ref_val(i1.arg1), ra)


def pair_block(
        ins: list[Ins],
        fn: Fn,
        slot_fn: ta.Callable[[Ref], int],
        b: Blk | None = None,
) -> list[Ins | MemPair | MulAcc] | None:
    """
    Pair adjacent or nearby 64-bit/32-bit loads/stores in `ins` into `MemPair` records and fuse adjacent
    `mul + add/sub` into `MulAcc` (`madd`/`msub`). Returns None when nothing changed.
    """

    n = len(ins)
    if n < 2:
        return None
    # Overlapping windows see the same accesses repeatedly. Classify once and keep the
    # list parallel to work, with None for instructions that cannot start another pair.
    accesses = [_classify(i, fn, slot_fn) for i in ins]
    has_mul = any(i.op == O.mul for i in ins)
    if not has_mul and accesses.count(None) > n - 2:
        return None
    work: list[Ins | MemPair | MulAcc] = list(ins)
    changed = False
    k = 0
    while k < len(work) - 1:
        c1 = accesses[k]
        if c1 is None:
            wk = work[k]
            wk1 = work[k + 1]
            if (
                    isinstance(wk, Ins) and
                    isinstance(wk1, Ins) and
                    (ma := _try_mul_acc(wk, wk1, work, k + 2, b, fn)) is not None
            ):
                work[k] = ma
                accesses[k] = None
                del work[k + 1]
                del accesses[k + 1]
                changed = True
            k += 1
            continue

        # Fast path: strictly adjacent instruction.
        c2 = accesses[k + 1]
        if c2 is not None and (mp := _make_pair(c1, c2)) is not None:
            work[k] = mp
            accesses[k] = None
            del work[k + 1]
            del accesses[k + 1]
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
                if isinstance(wj, MulAcc):
                    if wj.rd == c1.base or wj.rd == c1.reg:
                        break
                    continue
                if isinstance(wj, MemPair):
                    if not wj.is_store and (
                            c1.base in (wj.r1, wj.r2) or
                            (c1.reg != XZR_REG and c1.reg in (wj.r1, wj.r2))
                    ):
                        break
                    if _spans_disjoint(
                            c1.base,
                            c1.off,
                            c1.size,
                            c1.is_slot,
                            c1.is_spill,
                            wj.base,
                            wj.off,
                            2 * wj.size,
                            wj.is_slot,
                            wj.is_spill,
                    ):
                        continue
                    break

                if j > k + 1:
                    c2 = accesses[j]
                    if c2 is not None and (mp := _make_pair(c1, c2)) is not None:
                        work[j] = mp
                        accesses[j] = None
                        del work[k]
                        del accesses[k]
                        changed = True
                        paired = True
                        break

                if wj.op in _PURE_STOP_OPS:
                    break

                # Apart from the barriers above, only the explicit destination and IP1 can
                # be written. _classify excludes IP1 as both a data register and a base.
                if wj.to == c1.base or wj.to == c1.reg:
                    break
                if _is_pure_reg_op(wj, fn):
                    continue

                if (ms := _mem_span(wj, fn, slot_fn)) is not None:
                    _, base_m, off_m, sz_m, is_slot_m, is_spill_m = ms
                    if _spans_disjoint(
                            c1.base,
                            c1.off,
                            c1.size,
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
            blocked: set[int] = set()
            mid_mem_writes: list[tuple[int, int, int, bool, bool]] = []
            for j in range(k + 1, limit):
                wj = work[j]
                if isinstance(wj, MulAcc):
                    if wj.rd == c1.base:
                        break
                    blocked.add(wj.rd)
                    blocked.add(wj.rn)
                    blocked.add(wj.rm)
                    blocked.add(wj.ra)
                    continue
                if isinstance(wj, MemPair):
                    if not wj.is_store:
                        if c1.base in (wj.r1, wj.r2):
                            break
                        blocked.add(wj.base)
                        blocked.add(wj.r1)
                        blocked.add(wj.r2)
                        continue
                    if wj.base == c1.base or (c1.is_spill and not wj.is_slot) or (not c1.is_slot and wj.is_spill):
                        mid_mem_writes.append((wj.base, wj.off, 2 * wj.size, wj.is_slot, wj.is_spill))
                        blocked.add(wj.base)
                        if wj.r1 != XZR_REG:
                            blocked.add(wj.r1)
                        if wj.r2 != XZR_REG:
                            blocked.add(wj.r2)
                        continue
                    break

                if j > k + 1:
                    c2 = accesses[j]
                    if c2 is not None and (mp := _make_pair(c1, c2)) is not None:
                        if c2.reg not in blocked:
                            mem_ok = all(
                                _spans_disjoint(
                                    c2.base,
                                    c2.off,
                                    c2.size,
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
                                accesses[k] = None
                                del work[j]
                                del accesses[j]
                                changed = True
                                paired = True
                                break

                if wj.op in _PURE_STOP_OPS:
                    break

                # Can a future load c2 hoist past wj?
                if wj.to == c1.base:
                    break

                _add_regs(wj, fn, blocked)
                if _is_pure_reg_op(wj, fn):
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

                    continue

                if is_load(wj.op):
                    continue

                break

        if not paired or not c1.is_store:
            k += 1

    return work if changed else None
