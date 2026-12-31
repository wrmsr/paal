"""
Control-flow graph construction and manipulation - the translation of qbe's ``cfg.c``.

RPO numbering (pruning unreachable blocks), predecessors, Cooper-Harvey-Kennedy dominators, dominance frontiers,
loop nesting, dominator-tree depth/LCA, reachability, if-graph recognition, and the two jump simplification passes.
A ``Blk.id`` of -1 is the transient "unvisited/dead" marker (C's ``-1u``).
"""
import typing as ta

from ...utils import dataclasses as dc
from ..ir.check import check
from ..ir.check import nn
from ..ir.dump import IrDumper
from ..ir.ops import J
from ..ir.ops import O
from ..ir.types import Blk
from ..ir.types import Fn
from ..ir.types import Ins
from ..ir.types import Phi
from ..ir.types import R
from ..ir.types import Ref
from ..ir.types import req
from ..ir.util import add_bins
from ..ir.util import add_ins
from ..ir.util import phiarg
from ..ir.util import phiargn


##


def uniq_blks(blks: ta.Sequence[Blk]) -> list[Blk]:
    out: list[Blk] = []
    seen: set[int] = set()
    for b in blks:
        bid = id(b)
        if bid not in seen:
            seen.add(bid)
            out.append(b)
    return out


def new_blk(fn: Fn | None = None) -> Blk:
    b = Blk()
    if fn is not None:
        fn.blks.append(b)
    return b


def new_phi(
        fn: Fn | None = None,
        *,
        to: Ref = R,
        cls: int = 0,
        arg: list[Ref] | None = None,
        blk: list[Blk] | None = None,
        link: Phi | None = None,
) -> Phi:
    p = Phi(
        to=to,
        cls=cls,
        arg=[] if arg is None else arg,
        blk=[] if blk is None else blk,
        link=link,
    )
    if fn is not None:
        fn.phis.append(p)
    return p


def _free_blk(b: Blk) -> None:
    p = b.phi
    while p is not None:
        nxt = p.link
        p.blk.clear()
        p.arg.clear()
        p.link = None
        p = nxt
    b.phi = None
    b.s1 = None
    b.s2 = None
    b.targets = None
    b.link = None
    b.idom = None
    b.dom = None
    b.dlink = None
    b.pred.clear()
    if b.fron is not None:
        b.fron.clear()
        b.fron = None
    b.ins.clear()


def free_fn(fn: Fn) -> None:
    """Release the owned IR once its output has been emitted (also on a failed pass)."""

    fn.dispose()


def free_dead(fn: Fn) -> None:
    """
    Release owned, pruned blocks after the current pass is finished with its old CFG.

    This cannot run inside fill_rpo: GVN can still rescue instructions from the blocks it has just pruned.
    """

    for b in fn.blks:
        if b.id == -1:
            _free_blk(b)


def fix_phis(f: Fn) -> None:
    b = f.start
    while b is not None:
        check(b.id < f.nblk)
        p = b.phi
        while p is not None:
            n0 = 0
            for n in range(p.narg):
                bp = p.blk[n]
                if bp.id != -1 and (
                    bp.s1 is b
                    or bp.s2 is b
                    or (bp.targets is not None and b in bp.targets)
                ):
                    p.blk[n0] = bp
                    p.arg[n0] = p.arg[n]
                    n0 += 1

            check(n0 > 0)
            del p.blk[n0:]
            del p.arg[n0:]
            p = p.link
        b = b.link


def iter_blks(f: Fn) -> ta.Iterator[Blk]:
    """The ubiquitous `for (b=f->start; b; b=b->link)` walk."""

    b = f.start
    while b is not None:
        yield b
        b = b.link


def fill_preds(f: Fn) -> None:
    b = f.start
    while b is not None:
        b.pred.clear()
        b = b.link

    b = f.start
    while b is not None:
        if b.s1 is not None:
            b.s1.pred.append(b)
        if b.s2 is not None and b.s2 is not b.s1:
            b.s2.pred.append(b)
        if b.targets is not None:
            seen_t: set[int] = set()
            for tb in b.targets:
                tid = id(tb)
                if tid not in seen_t:
                    seen_t.add(tid)
                    tb.pred.append(b)
        b = b.link


def _porec(b: Blk | None, f: Fn) -> None:
    """
    Number the blocks reachable from `b` in postorder (f.nblk counts them) - qbe's recursion, as a loop: the walk is
    as deep as the function's longest path is long, and a function compiled on a thread of the program it is part of
    has that program's recursion limit, which a few hundred instructions in a row are past (docs/66). The order is
    the recursion's: a block is marked when reached, its successors walked - the one in the shallower loop first -
    and numbered after them.
    """

    if b is None or b.id != -1:
        return
    b.id = 0  # marker
    nblk = f.nblk
    # Parallel stacks: (block, remaining successor(s) still to walk - None once done, or a reversed list for jmptab).
    sb_stk: list[Blk] = []
    s2_stk: list[Blk | list[Blk] | None] = []
    while True:
        if b.targets is not None:
            rem: list[Blk] = list(reversed(b.targets))
            entered = False
            while rem:
                nxt = rem.pop()
                if nxt.id == -1:
                    sb_stk.append(b)
                    s2_stk.append(rem)
                    nxt.id = 0
                    b = nxt
                    entered = True
                    break
            if entered:
                continue
            s2: Blk | list[Blk] | None = None
        else:
            s1 = b.s1
            s2 = b.s2
            if s1 is not None and s2 is not None and s1.loop > s2.loop:
                s1, s2 = s2, s1

            if s1 is not None and s1.id == -1:
                sb_stk.append(b)
                s2_stk.append(s2)
                s1.id = 0
                b = s1
                continue

        while True:
            if isinstance(s2, list):
                entered = False
                while s2:
                    nxt = s2.pop()
                    if nxt.id == -1:
                        sb_stk.append(b)
                        s2_stk.append(s2)
                        nxt.id = 0
                        b = nxt
                        entered = True
                        break
                if entered:
                    break
            elif s2 is not None and s2.id == -1:
                sb_stk.append(b)
                s2_stk.append(None)
                s2.id = 0
                b = s2
                break

            b.id = nblk
            nblk += 1
            if not sb_stk:
                f.nblk = nblk
                return

            b = sb_stk.pop()
            s2 = s2_stk.pop()


def fill_rpo(f: Fn) -> None:
    b = f.start
    while b is not None:
        b.id = -1
        b = b.link
    f.nblk = 0
    _porec(f.start, f)
    f.rpo = ta.cast('list[Blk]', [None] * f.nblk)
    prev: Blk | None = None
    pb: Blk | None = f.start
    while pb is not None:
        if pb.id == -1:
            if prev is None:
                f.start = pb.link
            else:
                prev.link = pb.link
        else:
            pb.id = f.nblk - pb.id - 1
            f.rpo[pb.id] = pb
            prev = pb

        pb = pb.link


def fill_cfg(f: Fn) -> None:
    """Fill rpo, preds; prune dead blks."""

    fill_rpo(f)
    fill_preds(f)
    fix_phis(f)


# for dominators computation, read "A Simple, Fast Dominance Algorithm" by K. Cooper, T. Harvey, and K. Kennedy.


# (in the walks up the dominator tree below, `x.idom or nn(x.idom)` is nn(x.idom) that only makes the call when it is
# to raise: the walks are long, and there are many)


def _inter(b1: Blk, b2: Blk) -> Blk:
    while b1 is not b2:
        if b1.id < b2.id:
            b1, b2 = b2, b1
        id2 = b2.id
        while b1.id > id2:
            b1 = b1.idom or nn(b1.idom)

    return b1


def fill_dom(fn: Fn) -> None:
    b = fn.start
    while b is not None:
        b.idom = None
        b.dom = None
        b.dlink = None
        b = b.link

    rpo = fn.rpo
    start = fn.start
    while True:
        ch = 0
        for n in range(1, fn.nblk):
            b = rpo[n]
            d: Blk | None = None
            for p in b.pred:
                if p.idom is not None or p is start:
                    d = p if d is None else _inter(d, p)

            if d is not b.idom:
                ch += 1
                b.idom = d

        if not ch:
            break

    b = fn.start
    while b is not None:
        if (d := b.idom) is not None:
            check(d is not b)
            b.dlink = d.dom
            d.dom = b
        b = b.link


def sdom(b1: Blk, b2: Blk) -> bool:
    check(b1 is not None and b2 is not None)
    if b1 is b2:
        return False
    id1 = b1.id
    while b2.id > id1:
        b2 = b2.idom or nn(b2.idom)
    return b1 is b2


def dom(b1: Blk, b2: Blk) -> bool:
    return b1 is b2 or sdom(b1, b2)


def dom_spans(fn: Fn) -> tuple[list[int], list[int]] | None:
    """
    The dominator tree numbered so that dominance is two comparisons, not a walk: two lists by block id, (first, last),
    with which rpo[x] dominates rpo[y] exactly when first[x] <= first[y] <= last[x] - a block's own number, and the
    largest among the blocks it dominates.

    That is the answer of sdom()'s walk as long as every block of rpo has its index there for id and, all but the
    first, an idom earlier in rpo - what fill_dom() leaves, and what renumbering the blocks after it need not keep.
    When it does not hold there is no such numbering: None.
    """

    rpo = fn.rpo
    n = len(rpo)
    if n == 0 or rpo[0].id != 0:
        return None
    parent = [0] * n
    size = [1] * n  # the blocks a block dominates, itself included
    for x in range(n - 1, 0, -1):  # (a block's dominated blocks all come after it)
        b = rpo[x]
        d = b.idom
        if b.id != x or d is None:
            return None
        p = d.id
        if not 0 <= p < x or rpo[p] is not d:
            return None
        parent[x] = p
        size[p] += size[x]

    first = [0] * n
    free = [1] * n  # per block, the next number to give out among the blocks it dominates
    for x in range(1, n):
        p = parent[x]
        f = first[x] = free[p]
        free[p] = f + size[x]
        free[x] = f + 1

    return first, [f + sz - 1 for f, sz in zip(first, size)]


def _addfron(a: Blk, b: Blk) -> None:
    fr = a.fron
    if fr is None:
        a.fron = [b]
        return
    for f in fr:
        if f is b:
            return

    fr.append(b)


def fill_fron(fn: Fn) -> None:
    """Fill the dominance frontier."""

    b = fn.start
    while b is not None:
        b.fron = None
        b = b.link

    b = fn.start
    while b is not None:
        if b.s1 is not None:
            a = b
            while not sdom(a, b.s1):
                _addfron(a, b.s1)
                a = nn(a.idom)

        if b.s2 is not None:
            a = b
            while not sdom(a, b.s2):
                _addfron(a, b.s2)
                a = nn(a.idom)
        if b.targets is not None:
            seen_f: set[int] = set()
            for tb in b.targets:
                tid = id(tb)
                if tid in seen_f:
                    continue
                seen_f.add(tid)
                a = b
                while not sdom(a, tb):
                    _addfron(a, tb)
                    a = nn(a.idom)
        b = b.link


def _loopmark(hd: Blk, b: Blk, f: ta.Callable[[Blk, Blk], None]) -> None:
    # qbe's recursion over predecessors, as a loop (see _porec): the same blocks, `f` called on them in the same order
    hid = hd.id
    if b.id < hid or b.visit == hid:
        return
    b.visit = hid
    f(hd, b)
    stack = [iter(b.pred)]
    while stack:
        for p in stack[-1]:
            if p.id < hid or p.visit == hid:
                continue
            p.visit = hid
            f(hd, p)
            stack.append(iter(p.pred))
            break
        else:
            stack.pop()


def loopiter(fn: Fn, f: ta.Callable[[Blk, Blk], None]) -> None:
    b_walk = fn.start
    while b_walk is not None:
        b_walk.visit = -1
        b_walk = b_walk.link

    for n in range(fn.nblk):
        b = fn.rpo[n]
        for p in b.pred:
            if p.id >= n:
                _loopmark(b, p, f)


def fill_depth(fn: Fn) -> None:
    """Dominator tree depth."""

    b = fn.start
    while b is not None:
        b.depth = -1
        b = b.link

    nn(fn.start).depth = 0

    b = fn.start
    while b is not None:
        if b.depth != -1:
            b = b.link
            continue
        depth = 1
        d = nn(b.idom)
        while d.depth == -1:
            depth += 1
            d = nn(d.idom)

        depth += d.depth
        b.depth = depth
        d = nn(b.idom)
        while d.depth == -1:
            depth -= 1
            d.depth = depth
            d = nn(d.idom)
        b = b.link


def lca(b1: Blk | None, b2: Blk | None) -> Blk:
    """Least common ancestor in dom tree."""

    if b1 is None:
        return nn(b2)
    if b2 is None:
        return b1
    while b1.depth > b2.depth:
        b1 = b1.idom or nn(b1.idom)
    while b2.depth > b1.depth:
        b2 = b2.idom or nn(b2.idom)

    while b1 is not b2:
        b1 = b1.idom or nn(b1.idom)
        b2 = b2.idom or nn(b2.idom)

    return b1


def _multloop(hd: Blk, b: Blk) -> None:
    if b.loop < 100_000_000:
        b.loop *= 10


def fill_loop(fn: Fn) -> bool:
    """Compute loop nesting weights (`b.loop`); returns True iff any 2-way branch changed `s1.loop > s2.loop`."""

    rpo = fn.rpo
    nblk = fn.nblk
    old = [0] * nblk
    b = fn.start
    while b is not None:
        if 0 <= b.id < nblk:
            old[b.id] = b.loop
        b.loop = 1
        b = b.link
    loopiter(fn, _multloop)
    for n in range(nblk):
        rb = rpo[n]
        s1 = rb.s1
        s2 = rb.s2
        if s1 is not None and s2 is not None and 0 <= s1.id < nblk and 0 <= s2.id < nblk:
            if (old[s1.id] > old[s2.id]) != (s1.loop > s2.loop):
                return True
    return False


def _uffind(b: Blk, uf: list[Blk | None]) -> Blk:
    nxt = uf[b.id]
    if nxt is None:
        return b

    while True:
        nnxt = uf[nxt.id]
        if nnxt is None:
            root = nxt
            break
        nxt = nnxt

    cur = b
    while cur is not root:
        parent = nn(uf[cur.id])
        uf[cur.id] = root
        cur = parent
    return root


def simpl_jmp(fn: Fn) -> None:
    """Requires rpo and no phis, breaks cfg."""

    ret = new_blk(fn)
    ret.id = fn.nblk
    fn.nblk += 1
    ret.jmp.type = J.ret0
    uf: list[Blk | None] = [None] * fn.nblk  # union-find
    b_walk = fn.start
    while b_walk is not None:
        check(b_walk.phi is None)
        if b_walk.jmp.type == J.ret0:
            b_walk.jmp.type = J.jmp
            b_walk.s1 = ret

        if b_walk.nins == 0 and b_walk.jmp.type == J.jmp:
            b_walk.s1 = _uffind(nn(b_walk.s1), uf)
            if b_walk.s1 is not b_walk:
                uf[b_walk.id] = b_walk.s1
        b_walk = b_walk.link

    last: Blk | None = None
    b_walk = fn.start
    while b_walk is not None:
        if b_walk.s1 is not None:
            b_walk.s1 = _uffind(b_walk.s1, uf)
        if b_walk.s2 is not None:
            b_walk.s2 = _uffind(b_walk.s2, uf)
        if b_walk.targets is not None:
            b_walk.targets = [_uffind(tb, uf) for tb in b_walk.targets]

        if b_walk.s1 is not None and b_walk.s1 is b_walk.s2:
            b_walk.jmp.type = J.jmp
            b_walk.s2 = None

        last = b_walk
        b_walk = b_walk.link

    nn(last).link = ret

    # Merge single-predecessor unconditional-jump chains (a -> b) of matching hot/cold polarity (or into the sole
    # return block) so post-rega edge/trampoline blocks disappear instead of emitting extra jumps and labels.
    pred_cnt: dict[int, int] = {}
    b_walk = fn.start
    while b_walk is not None:
        if b_walk.s1 is not None:
            pred_cnt[b_walk.s1.id] = pred_cnt.get(b_walk.s1.id, 0) + 1
        if b_walk.s2 is not None:
            pred_cnt[b_walk.s2.id] = pred_cnt.get(b_walk.s2.id, 0) + 1
        if b_walk.targets is not None:
            for tb in b_walk.targets:
                pred_cnt[tb.id] = pred_cnt.get(tb.id, 0) + 2
        b_walk = b_walk.link

    absorbed: set[int] = set()
    a = fn.start
    while a is not None:
        if a.id in absorbed:
            a = a.link
            continue

        while a.jmp.type == J.jmp and a.s1 is not None:
            b = a.s1
            if (
                    b is a
                    or b is fn.start
                    or b.id in absorbed
                    or pred_cnt.get(b.id, 0) != 1
                    or (b is not ret and a.name.endswith('.cold') != b.name.endswith('.cold'))
            ):
                break

            if b.ins:
                a.ins.extend(b.ins)
            if b.comments:
                if a.comments is None:
                    a.comments = list(b.comments)
                else:
                    a.comments.extend(b.comments)
            a.jmp = b.jmp
            a.s1 = b.s1
            a.s2 = b.s2
            a.targets = b.targets
            absorbed.add(b.id)
        a = a.link


def _reach(b: Blk | None, to: Blk) -> bool:
    """Iterative DFS for reaches(): a linear chain of >1000 blocks must not overflow Python's recursion limit."""

    if b is to:
        return True
    if b is None or b.visit:
        return False

    b.visit = 1
    stk: list[Blk] | None = None
    cur: Blk | None = b
    while cur is not None:
        s1 = cur.s1
        s2 = cur.s2
        if s1 is to or s2 is to:
            return True

        next_b: Blk | None = None
        if cur.targets is not None:
            for tb in cur.targets:
                if tb is to:
                    return True
                if not tb.visit:
                    tb.visit = 1
                    if next_b is None:
                        next_b = tb
                    elif stk is None:
                        stk = [tb]
                    else:
                        stk.append(tb)
        else:
            if s1 is not None and not s1.visit:
                s1.visit = 1
                next_b = s1
            if s2 is not None and not s2.visit:
                s2.visit = 1
                if next_b is None:
                    next_b = s2
                elif stk is None:
                    stk = [s2]
                else:
                    stk.append(s2)

        if next_b is not None:
            cur = next_b
        elif stk:
            cur = stk.pop()
        else:
            return False
    return False


def reaches(fn: Fn, b: Blk, to: Blk) -> bool:
    """Blk.visit needs to be clear at entry."""

    check(to is not None)
    r = _reach(b, to)
    b1 = fn.start
    while b1 is not None:
        b1.visit = 0
        b1 = b1.link
    return r


def reachesnotvia(fn: Fn, b: Blk, to: Blk, excl: Blk) -> bool:
    """Can b reach 'to' not through excl; Blk.visit needs to be clear at entry."""

    excl.visit = 1
    return reaches(fn, b, to)


def if_graph(ifb: Blk) -> tuple[Blk, Blk, Blk] | None:
    """qbe ifgraph(): recognize an if-then[-else] graphlet, returning (thenb, elseb, joinb)."""

    if ifb.jmp.type != J.jnz:
        return None

    s1 = nn(ifb.s1)
    s2 = nn(ifb.s2)
    swapped = False
    if s1.id > s2.id:
        s1, s2 = s2, s1
        swapped = True

    if s1 is s2:
        return None

    if s1.jmp.type != J.jmp or s1.npred != 1:
        return None

    if s1.s1 is s2:
        # if-then / if-else
        if s2.npred != 2:
            return None
        thenb, elseb, joinb = s1, ifb, s2
        if swapped:
            return elseb, thenb, joinb
        return thenb, elseb, joinb

    if s2.jmp.type != J.jmp or s2.npred != 1:
        return None
    if s1.s1 is not s2.s1 or s1.s1 is None or s1.s1.npred != 2:
        return None

    check(s1.s1 is not ifb)
    thenb, elseb, joinb = s1, s2, s1.s1
    if swapped:
        return elseb, thenb, joinb
    return thenb, elseb, joinb


@dc.dataclass(slots=True)
@dc.class_options(no_gc=True, unboxed=True)
class _Jmp:
    type: int = dc.field(default=0) | dc.field_options(unboxed='i32')
    arg: Ref = R
    s1: Blk | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    s2: Blk | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    targets: list[Blk] | None = dc.field(default=None) | dc.field_options(repr_fn='short')


def _jmpeq(a: _Jmp, b: _Jmp) -> bool:
    return (
        a.type == b.type and
        req(a.arg, b.arg) and
        a.s1 is b.s1 and
        a.s2 is b.s2 and
        a.targets is None and
        b.targets is None
    )


def _jmpnophi(j: _Jmp) -> bool:
    if j.s1 is not None and j.s1.phi is not None:
        return False
    if j.s2 is not None and j.s2.phi is not None:
        return False
    if j.targets is not None and any(tb.phi is not None for tb in j.targets):
        return False
    return True


def simpl_cfg(fn: Fn, *, dumper: IrDumper | None = None) -> bool:
    """Require cfg rpo, breaks use. Returns True iff any CFG edge/block was modified and `fill_cfg` ran."""

    if dumper is not None and dumper.flags.cfg:
        dumper.print_fn(fn, '\n> Before CFG simplification:\n')

    b = fn.start
    while b is not None:
        if b.npred == 1:
            bb = b.pred[0]
            p = b.phi
            while p is not None:
                cpy = Ins(O.copy, p.cls, p.to, phiarg(p, bb), R)
                add_ins(bb.ins, cpy)
                p = p.link

            b.phi = None
        b = b.link

    jmp = [_Jmp() for _ in range(fn.nblk)]
    empty = [False] * fn.nblk
    b = fn.start
    while b is not None:
        jmp[b.id].type = b.jmp.type
        jmp[b.id].arg = b.jmp.arg
        jmp[b.id].s1 = b.s1
        jmp[b.id].s2 = b.s2
        jmp[b.id].targets = b.targets
        empty[b.id] = b.phi is None
        for i in b.ins:
            if i.op != O.nop and i.op != O.dbgloc:
                empty[b.id] = False
                break
        b = b.link

    cfg_changed = False
    while True:
        done = True
        b = fn.start
        while b is not None:
            if b.id == -1:
                b = b.link
                continue
            j = jmp[b.id]
            if j.type == J.jmp and j.s1 is not None and j.s1.npred == 1:
                check(j.s1.phi is None)
                add_bins(b.ins, j.s1)
                if j.s1.comments:
                    if b.comments is None:
                        b.comments = list(j.s1.comments)
                    else:
                        b.comments += j.s1.comments  # (options['comments']: the merged block's notes follow b's)
                empty[b.id] = empty[b.id] and empty[j.s1.id]
                jj = jmp[j.s1.id]
                succs_jj: ta.Sequence[Blk | None] = (
                    uniq_blks(jj.targets) if jj.targets is not None else (jj.s1, jj.s2)
                )
                for sb in succs_jj:
                    if sb is None:
                        break
                    p = sb.phi
                    while p is not None:
                        n = phiargn(p, j.s1)
                        check(n != -1)
                        p.blk[n] = b
                        p = p.link

                j.s1.id = -1
                j.type = jj.type
                j.arg = jj.arg
                j.s1 = jj.s1
                j.s2 = jj.s2
                j.targets = jj.targets
                done = False
                cfg_changed = True

            elif (
                    j.type == J.jnz and
                    j.s1 is not None and
                    j.s2 is not None and
                    empty[j.s1.id] and
                    empty[j.s2.id] and
                    _jmpeq(jmp[j.s1.id], jmp[j.s2.id]) and
                    _jmpnophi(jmp[j.s1.id])
            ):
                jj = jmp[j.s1.id]
                j.type = jj.type
                j.arg = jj.arg
                j.s1 = jj.s1
                j.s2 = jj.s2
                done = False
                cfg_changed = True
            b = b.link

        if done:
            break

    if cfg_changed:
        b = fn.start
        while b is not None:
            if b.id != -1:
                j = jmp[b.id]
                b.jmp.type = j.type
                b.jmp.arg = j.arg
                b.s1 = j.s1
                b.s2 = j.s2
                b.targets = j.targets
                check(j.s1 is None or j.s1.id != -1)
                check(j.s2 is None or j.s2.id != -1)
                check(j.targets is None or all(tb.id != -1 for tb in j.targets))
            b = b.link

        fill_cfg(fn)

    if dumper is not None and dumper.flags.cfg:
        dumper.print_fn(fn, '\n> After CFG simplification:\n')

    return cfg_changed
