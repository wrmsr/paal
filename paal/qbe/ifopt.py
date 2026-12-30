"""
If-conversion — the translation of qbe's ``ifopt.c``: replace small if-then[-else] graphlets with sel instructions.
"""
import sys

from . import dump
from .bits import MASK32
from .bits import MASK64
from .cfg import if_graph
from .cfg import new_blk
from .check import check
from .gcm import pinned
from .ops import J
from .ops import O
from .ops import is_atomic_op
from .types import CBITS
from .types import KL
from .types import KW
from .types import RCON
from .types import RTMP
from .types import TMP0
from .types import TMP_LIMIT
from .types import Blk
from .types import Fn
from .types import Ins
from .types import R
from .types import kbase
from .types import ref_type
from .types import ref_val
from .util import Context
from .util import add_bins
from .util import add_ins
from .util import idup
from .util import is_cmp
from .util import phiarg


##


_MAX_INS = 2
_MAX_PHIS = 2


def fold_guarded_updates(fn: Fn) -> int:
    """
    Reuse flags from a guarded integer update after selection. For positive d, x < d+1 is
    exactly a borrow or a zero result from x-d (signed comparisons use the signed flags).
    Likewise x == -d is a zero result from x+d. Only hoist the arithmetic, never the store.
    Single-entry blocks leave the result available on every path to its original use.
    """

    changed = 0
    for b in fn.rpo:
        jt = b.jmp.type
        if jt not in (J.jfiult, J.jfislt, J.jfieq, J.jfine) or not b.ins:
            continue
        cmp = b.ins[-1]
        if cmp.op == O.xcmp:
            x, limit = cmp.arg1, cmp.arg0
        elif cmp.op in (O.acmp, O.acmn):
            x, limit = cmp.arg0, cmp.arg1
        else:
            continue
        if cmp.to != R or not TMP0 <= x < TMP_LIMIT or ref_type(limit) != RCON or b.s1 is b.s2:
            continue

        inc = jt == J.jfieq or jt == J.jfine
        s = b.s1 if jt == J.jfine else b.s2
        if s is None or s.npred != 1 or s.phi is not None:
            continue
        # An increment often has a second guard, e.g. a test for the owning thread.
        # Cross only a short comparison block and keep its flags and both edges intact.
        if inc and s.jmp.type == J.jfine:
            if not s.ins or s.ins[-1].op not in (O.xcmp, O.acmp):
                continue
            if len(s.ins) != 1 and not (len(s.ins) == 2 and s.ins[0].op == O.load and s.ins[0].to != x):
                continue
            s = s.s2
            if s is None or s.npred != 1 or s.phi is not None:
                continue
        if len(s.ins) != 2 or s.jmp.type != J.jmp:
            continue
        update, store = s.ins
        if (
                update.op != (O.add if inc else O.sub) or cmp.cls != update.cls or cmp.cls not in (KW, KL) or
                not TMP0 <= update.to < TMP_LIMIT or update.arg0 != x or ref_type(update.arg1) != RCON or
                store.op != (O.storew if cmp.cls == KW else O.storel) or store.arg0 != update.to
        ):
            continue

        threshold = fn.con[ref_val(limit)]
        d = fn.con[ref_val(update.arg1)]
        if threshold.type != CBITS or d.type != CBITS or not 0 < d.bits < 0x7fffffff:
            continue
        if inc:
            if cmp.op == O.xcmp:
                if (threshold.bits + d.bits) & (MASK32 if cmp.cls == KW else MASK64):
                    continue
            elif cmp.op != O.acmn or threshold.bits != d.bits:
                continue
        else:
            if cmp.op == O.acmn or threshold.bits != d.bits + 1:
                continue
            b.jmp.type = J.jfiule if jt == J.jfiult else J.jfisle

        if cmp.op != O.xcmp:
            # AArch64 cmp/cmn are subs/adds with the result discarded. Retain it for the store.
            update.op = cmp.op
        b.ins[-1] = update
        del s.ins[0]
        changed += 1
    return changed


def split_compare_branches(fn: Fn) -> int:
    """
    Branch on single-use integer comparisons directly instead of materializing both booleans,
    combining them and testing the result. Split only the final comparison. Operand evaluation
    (including every load) stays in the original block. Requires counts and breaks CFG and uses.
    """

    changed = 0
    tmp = fn.tmp
    for b in fn.rpo:
        if b.jmp.type != J.jnz or len(b.ins) < 3:
            continue
        combine = b.ins[-1]
        if combine.op not in (O.and_, O.or_) or combine.to != b.jmp.arg:
            continue
        a = combine.arg0
        c = combine.arg1
        if not all(TMP0 <= r < TMP_LIMIT and tmp[r].nuse == tmp[r].ndef == 1 for r in (a, c, combine.to)):
            continue
        last = b.ins[-2]
        if last.to == a:
            a, c = c, a
        if last.to != c or tmp[a].bid != b.id:
            continue
        first = tmp[a].def_
        if first is None:
            continue
        ok1, k1, _ = is_cmp(first.op)
        ok2, k2, _ = is_cmp(last.op)
        if not (ok1 and ok2 and k1 in (KW, KL) and k2 in (KW, KL)):
            continue
        if any(ref_type(r) != RCON and not TMP0 <= r < TMP_LIMIT for r in (last.arg0, last.arg1)):
            continue
        s1, s2 = b.s1, b.s2
        if s1 is None or s2 is None or s1 is s2 or s1.phi is not None or s2.phi is not None:
            continue

        # if (a & c) X else if (c) Y else Z  =>  if (!c) Z else if (a) X else Y.
        # The repeated comparison's block can test a instead. Both expressions' inputs are
        # still evaluated once in the original order.
        if (
                combine.op == O.and_ and b.ins[-3] is first and
                s2.npred == 1 and len(s2.ins) == 1 and s2.jmp.type == J.jnz and
                s2.s2 is not None and s2.s2.phi is None and
                all(ref_type(r) == RCON or TMP0 <= r < TMP_LIMIT for r in (first.arg0, first.arg1))
        ):
            repeat = s2.ins[0]
            if (
                    repeat.op == last.op and repeat.arg0 == last.arg0 and repeat.arg1 == last.arg1 and
                    repeat.to == s2.jmp.arg and TMP0 <= repeat.to < TMP_LIMIT and tmp[repeat.to].nuse == 1
            ):
                b.ins[-3:] = [last]
                b.jmp.arg = c
                b.s1, b.s2 = s2, s2.s2
                s2.ins[0] = first
                s2.jmp.arg = a
                s2.s1, s2.s2 = s1, s2.s1
                changed += 1
                continue

        other = new_blk(fn)
        other.name = f'cmp.{b.name}'
        other.loop = b.loop
        other.link = b.link
        b.link = other
        other.ins = [last]
        other.jmp.type = J.jnz
        other.jmp.arg = c
        other.s1, other.s2 = s1, s2
        del b.ins[-2:]
        b.jmp.arg = a
        if combine.op == O.and_:
            b.s1 = other
        else:
            b.s2 = other
        changed += 1
    return changed


def thread_phi_branches(fn: Fn) -> int:
    """
    Bypass a block that only merges a condition and branches on it. A constant input chooses
    the edge directly. Move a variable test only to a predecessor that has no test of its own.
    Walking backwards exposes chains of short-circuit expressions. Breaks CFG and uses.
    """

    changed = 0
    for b in reversed(fn.rpo):
        p = b.phi
        if p is None or p.link is not None or b.ins or b.jmp.type != J.jnz or b.jmp.arg != p.to:
            continue
        yes, no = b.s1, b.s2
        if (
                yes is None or no is None or yes.phi is not None or no.phi is not None or
                p.cls not in (KW, KL) or fn.tmp[p.to].nuse != 1
        ):
            continue
        for pred, r in zip(p.blk, p.arg):
            if pred.targets is not None:
                break
            if ref_type(r) == RCON and fn.con[ref_val(r)].type == CBITS:
                continue
            if pred.jmp.type != J.jmp or not TMP0 <= r < TMP_LIMIT:
                break
        else:
            for pred, r in zip(p.blk, p.arg):
                if ref_type(r) == RCON:
                    target = yes if fn.con[ref_val(r)].bits & MASK32 else no
                    if pred.s1 is b:
                        pred.s1 = target
                    if pred.s2 is b:
                        pred.s2 = target
                else:
                    pred.jmp.type = J.jnz
                    pred.jmp.arg = r
                    pred.s1, pred.s2 = yes, no
            changed += 1
    return changed


def place_compares(fn: Fn) -> int:
    """
    Restore branch-only integer compares to the end of their block after GCM/rematerialization (docs/67). Selection
    can then use flags directly, avoiding setcc/movzx/test. Requires fresh uses and instruction indices; preserves
    both. Do not carry operands across a call or move comparisons of physical registers or memory.
    """

    moved = 0
    b = fn.start
    while b is not None:
        r = b.jmp.arg
        if b.jmp.type != J.jnz or ref_type(r) != RTMP or ref_val(r) < TMP0:
            b = b.link
            continue
        t = fn.tmp[ref_val(r)]
        i = t.def_
        if t.nuse != 1 or t.ndef != 1 or t.bid != b.id or i is None:
            b = b.link
            continue
        ok, kind, _ = is_cmp(i.op)
        if not ok or kind not in (KW, KL) or i.iid == len(b.ins) - 1:
            b = b.link
            continue
        if any(ref_type(a) != RCON and (ref_type(a) != RTMP or ref_val(a) < TMP0) for a in (i.arg0, i.arg1)):
            b = b.link
            continue
        p = i.iid
        if any(j.op in (O.call, O.coldmap) or is_atomic_op(j.op) for j in b.ins[p + 1:]):
            b = b.link
            continue
        del b.ins[p]
        b.ins.append(i)
        for n in range(p, len(b.ins)):
            b.ins[n].iid = n
        moved += 1
        b = b.link

    return moved


class _Ifconvert:
    def __init__(self, ctx: Context) -> None:
        super().__init__()

        self._ctx = ctx

    def _okbranch(self, b: Blk) -> bool:
        n = 0
        for i in b.ins:
            if i.op != O.dbgloc:
                if pinned(i):
                    return False
                if i.op != O.nop:
                    n += 1

        return n <= _MAX_INS

    def _okjoin(self, b: Blk) -> bool:
        n = 0
        p = b.phi
        while p is not None:
            if kbase(p.cls) != 0:
                return False
            n += 1
            p = p.link

        return n <= _MAX_PHIS

    def _okgraph(self, ifb: Blk, thenb: Blk, elseb: Blk, joinb: Blk) -> bool:
        if joinb.npred != 2 or not self._okjoin(joinb):
            return False
        check(thenb is not elseb)
        if thenb is not ifb and (thenb.name.endswith('.cold') or not self._okbranch(thenb)):
            return False
        if elseb is not ifb and (elseb.name.endswith('.cold') or not self._okbranch(elseb)):
            return False
        return True

    def _convert(self, ifb: Blk, thenb: Blk, elseb: Blk, joinb: Blk) -> None:
        ins: list[Ins] = []
        add_bins(ins, ifb)
        if thenb is not ifb:
            add_bins(ins, thenb)
        if elseb is not ifb:
            add_bins(ins, elseb)
        check(joinb.npred == 2)
        if joinb.phi is not None:
            sel = Ins(O.sel0, KW, R, ifb.jmp.arg, R)
            add_ins(ins, sel)

        p = joinb.phi
        while p is not None:
            sel = Ins(O.sel1, p.cls, p.to, phiarg(p, thenb), phiarg(p, elseb))
            add_ins(ins, sel)
            p = p.link

        idup(ifb, ins)
        ifb.jmp.type = J.jmp
        ifb.jmp.arg = R
        ifb.s1 = joinb
        ifb.s2 = None
        joinb.pred = [ifb]
        joinb.phi = None

    def ifconvert(self, fn: Fn) -> bool:
        """Eliminate if-then[-else] graphlets using sel instructions. Needs RPO and preds, breaks CFG and uses."""

        if self._ctx.debug['K']:
            sys.stderr.write('\n> If-conversion:\n')

        changed = False
        ifb = fn.start
        while ifb is not None:
            r = if_graph(ifb)
            if r is not None:
                thenb, elseb, joinb = r
                if self._okgraph(ifb, thenb, elseb, joinb):
                    if self._ctx.debug['K']:
                        sys.stderr.write(f'    @{ifb.name} -> @{thenb.name}, @{elseb.name} -> @{joinb.name}\n')
                    self._convert(ifb, thenb, elseb, joinb)
                    changed = True
            ifb = ifb.link

        if self._ctx.debug['K']:
            sys.stderr.write('\n> After if-conversion:\n')
            dump.print_fn(self._ctx, fn, sys.stderr)

        return changed


def ifconvert(ctx: Context, fn: Fn) -> bool:
    return _Ifconvert(ctx).ifconvert(fn)
