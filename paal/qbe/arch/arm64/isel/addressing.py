"""arm64 immediate classification, logical-immediate recognition, address-mode folding (`seladdr`), and test helpers."""
import typing as ta

from ....ir.bits import MASK32
from ....ir.bits import MASK64
from ....ir.bits import wrap32
from ....ir.check import nn
from ....ir.ops import NOP
from ....ir.ops import OALLOC
from ....ir.ops import OALLOC1
from ....ir.ops import J
from ....ir.ops import O
from ....ir.ops import is_atomic_op
from ....ir.ops import is_load
from ....ir.ops import is_store
from ....ir.types import CBITS
from ....ir.types import CIEQ
from ....ir.types import CINE
from ....ir.types import KL
from ....ir.types import KW
from ....ir.types import MEM
from ....ir.types import RCON
from ....ir.types import RTMP
from ....ir.types import SLOT
from ....ir.types import TMP0
from ....ir.types import UINS
from ....ir.types import USE_TY_SHIFT
from ....ir.types import Addr
from ....ir.types import Blk
from ....ir.types import Con
from ....ir.types import Fn
from ....ir.types import Ins
from ....ir.types import R
from ....ir.types import Ref
from ....ir.types import ref_type
from ....ir.types import ref_val
from ....ir.types import req
from ....ir.util import ISCMP
from ....ir.util import get_con
from ....ir.util import nopify
from ....lite.bits import wrap64
from ....opt.load import loadsz
from ....opt.load import storesz


##


IOTHER = 0
IPLO12 = 1
IPHI12 = 2
IPLO24 = 3
INLO12 = 4
INHI12 = 5
INLO24 = 6


def imm(c: Con, k: int) -> tuple[int, int]:
    """qbe imm(): (classification, normalized value)."""

    if c.type != CBITS:
        return IOTHER, 0
    n = c.bits
    if k == KW:
        n = wrap32(n)
    i = IPLO12
    if n < 0:
        i = INLO12
        n = wrap64(-n)  # n = -(uint64_t)n

    if (n & 0x000FFF) == n:
        return i, n
    if (n & 0xFFF000) == n:
        return i + 1, n
    if (n & 0xFFFFFF) == n:
        return i + 2, n
    return IOTHER, n


def arm64_logimm(x: int, k: int) -> bool:
    x &= MASK64
    if k == KW:
        x = (x & 0xFFFFFFFF) | (x << 32)
    x &= MASK64
    if x & 1:
        x = x ^ MASK64
    if x == 0:
        return False
    if x == 0xAAAAAAAAAAAAAAAA:
        return True
    n = x & 0xF
    if (0x1111111111111111 * n) & MASK64 == x:
        pass
    else:
        n = x & 0xFF
        if (0x0101010101010101 * n) & MASK64 == x:
            pass
        else:
            n = x & 0xFFFF
            if (0x0001000100010001 * n) & MASK64 == x:
                pass
            else:
                n = x & 0xFFFFFFFF
                if (0x0000000100000001 * n) & MASK64 == x:
                    pass
                else:
                    n = x

    return (n & ((n + (n & ((-n) & MASK64))) & MASK64)) & MASK64 == 0


# What _sel does with an instruction, per op.
SEMIT = 0  # emitted as it is, its arguments fixed
SNOP = 1
SCMP = 2
SALLOC = 3
SCALL = 4
SCASB = 5
SCMPXCHG = 6
SROT = 7
SPOPCNT = 8

SELKIND: ta.Sequence[int] = tuple(
    SALLOC if OALLOC <= op <= OALLOC1 else
    SCMP if ISCMP[op][0] else
    SCALL if op == O.call else
    SCASB if op == O.casb else
    SCMPXCHG if O.cmpxchgb <= op <= O.cmpxchgl else
    SROT if op in (O.rotl, O.rotr) else
    SPOPCNT if op == O.popcnt else
    SNOP if op == O.nop else
    SEMIT
    for op in range(NOP)
)

ARM64_CMPXCHG_MAP: ta.Mapping[int, tuple[int, int, int, int]] = frozendict({
    O.cmpxchgb: (O.xcmpxchgb, O.loadub, KW, 1),
    O.cmpxchgh: (O.xcmpxchgh, O.loaduh, KW, 2),
    O.cmpxchgw: (O.xcmpxchgw, O.loaduw, KW, 4),
    O.cmpxchgl: (O.xcmpxchgl, O.load, KL, 8),
})

# The jump an integer's (in)equality with zero is, by the compare's class and its condition: jnz and its kin (ops.J).
JZERO: ta.Mapping[int, ta.Mapping[int, int]] = frozendict({
    KW: frozendict({
        CIEQ: J.jz,
        CINE: J.jnz,
    }),
    KL: frozendict({
        CIEQ: J.jzl,
        CINE: J.jnzl,
    }),
})

# The integer instructions that take a constant second argument as an immediate - not in qbe, which moves every
# constant but a compare's into a register first - and which of its immediate forms each takes.
IMM_NONE = 0
IMM_ADD = 1  # a 12-bit immediate, or one shifted left by 12; of a negative constant, the sub of its positive
IMM_SUB = 2  # the same, the other way
IMM_LOGICAL = 3  # a bitmask immediate (arm64_logimm)
IMM_SHIFT = 4  # the amount, which a register's low bits would be

IMMKIND: ta.Sequence[int] = tuple(
    IMM_ADD if op == O.add else
    IMM_SUB if op == O.sub else
    IMM_LOGICAL if op in (O.and_, O.or_, O.xor) else
    IMM_SHIFT if op in (O.shl, O.shr, O.sar, O.rotr) else
    IMM_NONE
    for op in range(NOP)
)


def zerocmp(x: Ref, r: Ref, k: int, fn: Fn) -> Ref | None:
    """What an integer (in)equality compares with zero, where that is a temporary a branch can test - or None."""

    if ref_type(r) != RCON:
        x, r = r, x
        if ref_type(r) != RCON:
            return None

    if ref_type(x) != RTMP or ref_val(x) < TMP0 or fn.tmp[ref_val(x)].slot != -1:
        return None
    c = fn.con[ref_val(r)]
    bits = c.bits
    if c.type != CBITS or type(bits) is not int or (wrap32(bits) if k == KW else bits) != 0:
        return None
    return x


def find_and_test(
        b: Blk,
        r: Ref,
        k: int,
        limit: int,
        fn: Fn,
) -> tuple[Ins, int, Ref, Ref] | None:
    """Find a single-use same-block `and` defining `r` before `limit` that lowers directly to `tst`."""

    if k not in (KW, KL) or ref_type(r) != RTMP or ref_val(r) < TMP0:
        return None
    t = fn.tmp[ref_val(r)]
    if t.nuse != 1 or t.bid != b.id or t.def_ is None or t.def_.op != O.and_:
        return None
    di = t.def_
    found = False
    for j in range(limit - 1, -1, -1):
        ins_j = b.ins[j]
        if ins_j is di:
            found = True
            break

        if ins_j.op in (O.call, O.coldmap) or is_atomic_op(ins_j.op):
            return None

    if not found:
        return None
    a0, a1 = di.arg0, di.arg1
    if (ref_type(a0) == RTMP and 0 < ref_val(a0) < TMP0) or (ref_type(a1) == RTMP and 0 < ref_val(a1) < TMP0):
        return None
    if ref_type(a0) == RCON:
        a0, a1 = a1, a0
    if ref_type(a0) != RTMP or ref_val(a0) < TMP0 or fn.tmp[ref_val(a0)].slot != -1:
        return None

    if ref_type(a1) == RCON:
        con = fn.con[ref_val(a1)]
        if con.type != CBITS or type(con.bits) is not int:
            return None
        mask = con.bits & (MASK64 if di.cls == KL else MASK32)
        if di.cls == k or (di.cls == KL and k == KW and mask <= MASK32):
            tk = KW if (mask <= MASK32 and arm64_logimm(mask, KW)) else di.cls
            if arm64_logimm(mask, tk):
                return di, tk, a0, get_con(mask, fn)

        return None

    if ref_type(a1) == RTMP and ref_val(a1) >= TMP0 and fn.tmp[ref_val(a1)].slot == -1 and di.cls == k:
        return di, k, a0, a1
    return None


def is_zero_const(r: Ref, k: int, fn: Fn) -> bool:
    if ref_type(r) != RCON:
        return False
    c = fn.con[ref_val(r)]
    bits = c.bits
    return c.type == CBITS and type(bits) is int and (wrap32(bits) if k == KW else bits) == 0


def seladdr(fn: Fn) -> None:
    """
    Not in qbe, whose arm64 selection leaves every address in a register (its amd64 one has the like). Folds:
    1. `add base, offset` / `sub base, offset` (when every use is a non-atomic load/store whose access size can
       encode the offset as scaled uimm12 or unscaled simm9, or a fast-local slot offset) into `[base, #offset]`
       or `SLOT(...)`.
    2. `add base, idx` and `shl idx, #k; add base, shifted` (when every use is a non-atomic load/store matching
       `scale = 1 << k` for `scale in (2, 4, 8)`, or unscaled `scale = 1` for any `sz in (1, 2, 4, 8)`) into
       ARM64 register-offset addressing `[base, idx{, lsl #k}]`.
    Requires uses.
    """

    tmp = fn.tmp
    con = fn.con
    mem = fn.mem
    add = O.add
    sub = O.sub
    use_tag = fn.use_tag
    use_obj = fn.use_obj
    b = fn.start
    while b is not None:
        for i in b.ins:
            op = i.op
            if (op != add and op != sub) or i.cls != KL:
                continue
            to = i.to
            if ref_type(to) != RTMP or ref_val(to) < TMP0:
                continue
            t = tmp[ref_val(to)]
            nuse = t.nuse
            uoff = t.use_off
            if t.ndef != 1 or nuse == 0 or uoff < 0:
                continue
            uend = uoff + nuse

            # Case 1: constant-offset `[base, #off]` or fast-local `SLOT(...)`
            base, r = i.arg0, i.arg1
            has_con = False
            if op == add:
                if ref_type(r) == RCON:
                    has_con = True
                elif ref_type(base) == RCON:
                    base, r = r, base
                    has_con = True
            elif ref_type(r) == RCON:
                has_con = True

            if has_con:
                if ref_type(base) != RTMP or ref_val(base) < TMP0:
                    continue
                tb = tmp[ref_val(base)]
                if tb.ndef != 1:
                    continue
                c = con[ref_val(r)]
                raw = c.bits
                if c.type != CBITS or type(raw) is not int:
                    continue
                off = -raw if op == sub else raw
                if not -256 <= off <= 4095 * 16:
                    continue
                is_local = tb.slot != -1
                if is_local and (off < 0 or off % 4 != 0 or tb.slot + off // 4 >= fn.slot):
                    continue

                for uidx in range(uoff, uend):
                    ui = use_obj[uidx]
                    if (use_tag[uidx] >> USE_TY_SHIFT) != UINS or ui is None:
                        break
                    ui = ta.cast(Ins, ui)

                    if is_load(ui.op) or ui.op == O.vload:
                        sz = loadsz(ui)
                        if not req(ui.arg0, to):
                            break

                    elif is_store(ui.op) or ui.op == O.vstore:
                        sz = storesz(ui)
                        if not req(ui.arg1, to) or req(ui.arg0, to):
                            break

                    else:
                        break

                    if not is_local:
                        scaled_ok = off >= 0 and (off % sz) == 0 and off // sz <= 4095
                        unscaled_ok = -256 <= off <= 255
                        if not scaled_ok and not unscaled_ok:
                            break
                else:
                    if is_local:
                        slot_ref = SLOT(tb.slot + off // 4)
                        for uidx in range(uoff, uend):
                            ui = ta.cast(Ins, nn(use_obj[uidx]))
                            if is_load(ui.op) or ui.op == O.vload:
                                ui.arg0 = slot_ref
                            else:
                                ui.arg1 = slot_ref
                    else:
                        for uidx in range(uoff, uend):
                            ui = ta.cast(Ins, nn(use_obj[uidx]))
                            mem.append(Addr(Con(CBITS, bits=off), base, R, 1))
                            mref = MEM(len(mem) - 1)
                            if is_load(ui.op) or ui.op == O.vload:
                                ui.arg0 = mref
                            else:
                                ui.arg1 = mref

                    nopify(i)
                continue

            # Case 2: register-offset `[base, idx]` or `[base, idx, lsl #k]` (add only)
            if op != add:
                continue
            a0, a1 = i.arg0, i.arg1
            if (
                    ref_type(a0) != RTMP or ref_val(a0) < TMP0 or
                    ref_type(a1) != RTMP or ref_val(a1) < TMP0
            ):
                continue
            t0 = tmp[ref_val(a0)]
            t1 = tmp[ref_val(a1)]
            if t0.ndef != 1 or t1.ndef != 1 or t0.slot != -1 or t1.slot != -1:
                continue

            # Verify every use is a non-atomic load or store of size in (1, 2, 4, 8, 16) using `to` solely as address.
            common_sz = 0
            all_same_sz = True
            for uidx in range(uoff, uend):
                ui = use_obj[uidx]
                if (use_tag[uidx] >> USE_TY_SHIFT) != UINS or ui is None:
                    break
                ui = ta.cast(Ins, ui)
                if is_load(ui.op) or ui.op == O.vload:
                    sz = loadsz(ui)
                    if not req(ui.arg0, to):
                        break
                elif is_store(ui.op) or ui.op == O.vstore:
                    sz = storesz(ui)
                    if not req(ui.arg1, to) or req(ui.arg0, to):
                        break
                else:
                    break
                if sz not in (1, 2, 4, 8, 16):
                    break
                if common_sz == 0:
                    common_sz = sz
                elif sz != common_sz:
                    all_same_sz = False
            else:
                # Check if either operand is a single-use `shl idx, #log2(common_sz)` that we can fold in too.
                reg_base = a0
                reg_idx = a1
                reg_scale = 1
                shl_def: Ins | None = None
                if all_same_sz and common_sz in (2, 4, 8, 16) and not req(a0, a1):
                    want_sh = common_sz.bit_length() - 1
                    for cand_base, cand_sh in ((a0, a1), (a1, a0)):
                        ts = tmp[ref_val(cand_sh)]
                        di = ts.def_
                        if (
                                ts.nuse == 1 and
                                di is not None and
                                di.op == O.shl and
                                di.cls == KL and
                                ref_type(di.arg0) == RTMP and
                                ref_val(di.arg0) >= TMP0 and
                                ref_type(di.arg1) == RCON
                        ):
                            csh = con[ref_val(di.arg1)]
                            t_raw = tmp[ref_val(di.arg0)]
                            if (
                                    csh.type == CBITS and
                                    type(csh.bits) is int and
                                    (csh.bits & 63) == want_sh and
                                    t_raw.ndef == 1 and
                                    t_raw.slot == -1
                            ):
                                reg_base = cand_base
                                reg_idx = di.arg0
                                reg_scale = common_sz
                                shl_def = di
                                break

                for uidx in range(uoff, uend):
                    ui = ta.cast(Ins, nn(use_obj[uidx]))
                    mem.append(Addr(Con(CBITS, bits=0), reg_base, reg_idx, reg_scale))
                    mref = MEM(len(mem) - 1)
                    if is_load(ui.op) or ui.op == O.vload:
                        ui.arg0 = mref
                    else:
                        ui.arg1 = mref

                nopify(i)
                if shl_def is not None:
                    nopify(shl_def)
        b = b.link
