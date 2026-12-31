"""
amd64 instruction-selection folding helpers: load-into-memory operand folding, RMW folding, byte-zero and test fusion.
"""
import typing as ta

from ....ir.insbuf import InsBuf
from ....ir.insbuf import emit
from ....ir.ops import O
from ....ir.types import CBITS
from ....ir.types import CIEQ
from ....ir.types import CINE
from ....ir.types import KL
from ....ir.types import KW
from ....ir.types import MEM
from ....ir.types import RCON
from ....ir.types import RMEM
from ....ir.types import RTMP
from ....ir.types import TMP0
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
from ....ir.util import Num
from ....ir.util import get_con
from ....ir.util import new_tmp
from ....ir.util import nopify
from .matchers import MEM_CLOBBER
from .matchers import RMW_ALU_MAP
from .matchers import ZFLAG


##


class Amd64FoldHost(ta.Protocol):
    buf: InsBuf

    def seladdr(self, r0: Ref, tn: ta.Mapping[int, Num], fn: Fn) -> Ref: ...

    def fixarg_at(self, ins: Ins, n: int, k: int, fn: Fn) -> None: ...

    def emit_table(self, i: Ins, fn: Fn) -> None: ...


def load_matches(li: Ins, k: int, byte_ok: bool) -> bool:
    op = li.op
    if byte_ok:
        return (
            op in (O.loadub, O.loadsb, O.loaduh, O.loadsh, O.loaduw, O.loadsw) or
            (op == O.load and li.cls in (KW, KL))
        )
    if op == O.load:
        return li.cls == k or (k == KW and li.cls == KL)
    if k == KW and op in (O.loaduw, O.loadsw):
        return True
    return False


def try_fold_load(
        host: Amd64FoldHost,
        target: Ins,
        arg_idx: int,
        k: int,
        b: Blk,
        emit_pos: int,
        tn: ta.Mapping[int, Num],
        fn: Fn,
        *,
        byte_ok: bool = False,
) -> bool:
    """Fold a single-use same-block load into an amd64 memory operand when no memory barrier intervenes."""

    r = target.arg0 if arg_idx == 0 else target.arg1
    if ref_type(r) != RTMP or ref_val(r) < TMP0:
        return False
    t = fn.tmp[ref_val(r)]
    if t.nuse != 1 or t.bid != b.id or t.slot != -1 or t.def_ is None:
        return False
    li = t.def_
    if not load_matches(li, k, byte_ok):
        return False
    la = li.arg0
    use_con64 = False
    if ref_type(la) == RTMP and ref_val(la) >= TMP0:
        pass
    elif ref_type(la) == RCON:
        con = fn.con[ref_val(la)]
        if con.type == CBITS and type(con.bits) is int and (con.bits < -(1 << 31) or con.bits > (1 << 31) - 1):
            use_con64 = True
        else:
            return False
    else:
        return False

    ins = b.ins
    found = False
    for j in range(emit_pos - 1, -1, -1):
        ins_j = ins[j]
        if ins_j is li:
            found = True
            break
        if MEM_CLOBBER[ins_j.op]:
            return False

    if not found:
        return False

    if use_con64:
        rbase = new_tmp('isel', KL, fn)
        emit(host.buf, O.copy, KL, rbase, la, R)
        fn.mem.append(Addr(Con(), rbase, R, 1))
        mref = MEM(len(fn.mem) - 1)
    else:
        mref = host.seladdr(la, tn, fn)
        if ref_type(mref) != RMEM:
            return False
    if arg_idx == 0:
        target.arg0 = mref
    else:
        target.arg1 = mref
    t.nuse = 0
    nopify(li)
    return True


def try_fold_rmw(
        host: Amd64FoldHost,
        i: Ins,
        b: Blk,
        idx: int,
        tn: ta.Mapping[int, Num],
        fn: Fn,
) -> bool:
    """
    Fold a single-use same-block `load; add/sub/and/or/xor; store` to the same address into one amd64
    memory-destination RMW instruction (`addq $1, 16(%rdi)` etc.).
    """

    if i.op not in (O.storew, O.storel):
        return False

    k = KW if i.op == O.storew else KL
    r1 = i.arg0
    if ref_type(r1) != RTMP or ref_val(r1) < TMP0:
        return False

    tmp = fn.tmp
    t1 = tmp[ref_val(r1)]
    if t1.nuse != 1 or t1.bid != b.id or t1.slot != -1 or t1.def_ is None:
        return False

    ai = t1.def_
    if ai.cls != k:
        return False

    xop = RMW_ALU_MAP.get(ai.op)
    if xop is None:
        return False

    # Locate `ai` before `i` with no memory clobber or flag-setting instruction in between.
    bins = b.ins
    ai_idx = -1
    for j in range(idx - 1, -1, -1):
        ins_j = bins[j]
        if ins_j is ai:
            ai_idx = j
            break

        op_j = ins_j.op
        if MEM_CLOBBER[op_j] or ZFLAG[op_j] or ISCMP[op_j][0]:
            return False

    if ai_idx < 0:
        return False

    # Find which operand of `ai` is the single-use matching load from `i.arg1`.
    addr = i.arg1
    candidates: tuple[tuple[Ref, Ref], ...] = (
        ((ai.arg0, ai.arg1),)
        if ai.op == O.sub else
        ((ai.arg0, ai.arg1), (ai.arg1, ai.arg0))
    )
    matched: tuple[Ins, int, Ref] | None = None
    for r0, rhs in candidates:
        if req(r0, rhs) or ref_type(r0) != RTMP or ref_val(r0) < TMP0:
            continue

        t0 = tmp[ref_val(r0)]
        if t0.nuse != 1 or t0.bid != b.id or t0.slot != -1 or t0.def_ is None:
            continue

        li = t0.def_
        if k == KL:
            if li.op != O.load or li.cls != KL:
                continue

        else:
            if li.op not in (O.load, O.loadsw, O.loaduw) or li.cls != KW:
                continue

        if not req(li.arg0, addr):
            continue

        if ref_type(rhs) == RTMP and 0 < ref_val(rhs) < TMP0:
            continue

        if ref_type(rhs) == RCON and fn.con[ref_val(rhs)].type != CBITS:
            continue

        matched = (li, ref_val(r0), rhs)
        break

    if matched is None:
        return False

    li, r0_val, rhs = matched

    # Verify `li` precedes `ai` with no intervening memory clobber.
    found_li = False
    for j in range(ai_idx - 1, -1, -1):
        ins_j = bins[j]
        if ins_j is li:
            found_li = True
            break

        if MEM_CLOBBER[ins_j.op]:
            return False

    if not found_li:
        return False

    mref = host.seladdr(addr, tn, fn)
    rmw = Ins(xop, k, R, rhs, mref)
    host.emit_table(rmw, fn)

    tmp[r0_val].nuse = 0
    t1.nuse = 0
    if ref_type(addr) == RTMP and ref_val(addr) >= TMP0:
        tmp[ref_val(addr)].nuse -= 1

    nopify(ai)
    nopify(li)
    return True


def try_sel_byte_zero(
        host: Amd64FoldHost,
        b: Blk,
        r: Ref,
        c: int,
        emit_pos: int,
        tn: ta.Mapping[int, Num],
        fn: Fn,
) -> bool:
    """Fuse single-use same-block loadub/loadsb == 0 / != 0 into `cmpb $0, mem` (via xtest $0xFF, mem)."""

    if c not in (CIEQ, CINE) or ref_type(r) != RTMP or ref_val(r) < TMP0:
        return False
    t = fn.tmp[ref_val(r)]
    if t.nuse != 1 or t.bid != b.id or t.slot != -1 or t.def_ is None:
        return False
    if t.def_.op not in (O.loadub, O.loadsb):
        return False
    emit(host.buf, O.xtest, KW, R, get_con(0xFF, fn), r)
    itest = host.buf.insb[host.buf.curi]
    if not try_fold_load(host, itest, 1, KW, b, emit_pos, tn, fn, byte_ok=True):
        host.buf.curi += 1
        return False
    host.fixarg_at(itest, 0, KW, fn)
    host.fixarg_at(itest, 1, KW, fn)
    return True


def find_and_test(
        b: Blk,
        r: Ref,
        k: int,
        c: int,
        limit: int,
        fn: Fn,
) -> tuple[Ins, int, Ref, Ref] | None:
    """Find a single-use same-block `and` tested against zero that lowers directly to `xtest`."""

    if c not in (CIEQ, CINE) or k not in (KW, KL) or ref_type(r) != RTMP or ref_val(r) < TMP0:
        return None
    t = fn.tmp[ref_val(r)]
    if t.nuse != 1 or t.bid != b.id or t.def_ is None or t.def_.op != O.and_:
        return None
    di = t.def_
    # Locate di in b.ins[:limit] without crossing a call (which would extend operands across a call boundary).
    found = False
    for j in range(limit - 1, -1, -1):
        ins_j = b.ins[j]
        if ins_j is di:
            found = True
            break

        if ins_j.op in (O.call, O.coldmap):
            return None

    if not found:
        return None
    a0, a1 = di.arg0, di.arg1
    if (ref_type(a0) == RTMP and 0 < ref_val(a0) < TMP0) or (ref_type(a1) == RTMP and 0 < ref_val(a1) < TMP0):
        return None
    if ref_type(a0) != RTMP and ref_type(a1) != RTMP:
        return None
    if ref_type(a1) == RCON:
        a0, a1 = a1, a0

    if ref_type(a0) == RCON:
        con = fn.con[ref_val(a0)]
        if con.type != CBITS:
            return None

        if di.cls == KL and k == KW:
            if not 0 <= con.bits <= 0x7FFFFFFF:
                return None
            tk = KW

        elif di.cls == k:
            tk = KW if 0 <= con.bits <= 0x7FFFFFFF else k

        else:
            return None
    else:
        if di.cls != k:
            return None
        tk = k

    return di, tk, a0, a1


def try_sel_and_test(
        host: Amd64FoldHost,
        b: Blk,
        r: Ref,
        k: int,
        c: int,
        limit: int,
        emit_pos: int,
        tn: ta.Mapping[int, Num],
        fn: Fn,
) -> bool:
    """Fuse a single-use same-block `and` tested against zero into `xtest` (including KL `and` + KW test)."""

    res = find_and_test(b, r, k, c, limit, fn)
    if res is None:
        return False
    di, tk, a0, a1 = res
    emit(host.buf, O.xtest, tk, R, a0, a1)
    itest = host.buf.insb[host.buf.curi]
    byte_ok = (
        ref_type(itest.arg0) == RCON
        and fn.con[ref_val(itest.arg0)].type == CBITS
        and 0 <= fn.con[ref_val(itest.arg0)].bits <= 127
    )
    if ref_type(itest.arg1) == RTMP and ref_val(itest.arg1) >= TMP0:
        if not try_fold_load(host, itest, 1, tk, b, emit_pos, tn, fn, byte_ok=byte_ok):
            if not byte_ok and ref_type(itest.arg0) == RTMP and ref_val(itest.arg0) >= TMP0:
                if try_fold_load(host, itest, 0, tk, b, emit_pos, tn, fn):
                    itest.arg0, itest.arg1 = itest.arg1, itest.arg0
    host.fixarg_at(itest, 0, tk, fn)
    host.fixarg_at(itest, 1, tk, fn)
    nopify(di)
    return True
