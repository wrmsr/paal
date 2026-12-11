"""Dominance-indexed uses retain use-list order and include newly appended uses."""
import random

from .. import cfg
from ..cfg import dom_spans
from ..gvn import _Gvn
from ..ssa import add_use
from ..types import CON_Z
from ..types import TMP
from ..types import UJMP
from ..types import USE_BID_MASK
from ..types import Fn
from ..types import Tmp
from ..util import Context


def test_dominated_uses_match_the_ordered_walk():
    rng = random.Random(8723)
    fn = Fn()
    for n in range(100):
        b = cfg.new_blk(fn)
        b.id = n
        if n:
            b.idom = fn.blks[rng.randrange(n)]
        fn.rpo.append(b)
    fn.start = fn.rpo[0]
    fn.nblk = len(fn.rpo)
    tmp = Tmp(use_off=0, use_cap=0, nuse=0)
    fn.tmp.extend((Tmp(), tmp))
    for _ in range(80):
        add_use(fn, tmp, UJMP, fn.rpo[rng.randrange(fn.nblk)])
    gvn = _Gvn(Context())
    spans = dom_spans(fn)
    assert spans is not None
    gvn._first, gvn._last = spans
    for added in (0, 1, 1, 100):
        for _ in range(added):
            add_use(fn, tmp, UJMP, fn.rpo[rng.randrange(fn.nblk)])
        for b in fn.rpo:
            uoff = tmp.use_off
            want = [n for n in range(tmp.nuse) if cfg.dom(b, fn.rpo[fn.use_tag[uoff + n] & USE_BID_MASK])]
            assert list(gvn._dominated_uses(fn, 1, b)) == want
    # Eliminating a temporary resets nuse; add_use may then overwrite its old use-list prefix.
    gvn._replaceuses(fn, TMP(1), CON_Z)
    for _ in range(80):
        add_use(fn, tmp, UJMP, fn.rpo[rng.randrange(fn.nblk)])
    for b in fn.rpo:
        uoff = tmp.use_off
        want = [n for n in range(tmp.nuse) if cfg.dom(b, fn.rpo[fn.use_tag[uoff + n] & USE_BID_MASK])]
        assert list(gvn._dominated_uses(fn, 1, b)) == want
    cfg.free_fn(fn)


def test_defwidthle_does_not_poison_failed_phi_visits():
    """
    A failed `_dwl(phi, w1)` on one branch of `or`/`and` must not leave `phi.visit = w1` behind to make a sibling
    branch asking `_dwl(phi, w2)` with `w2 >= w1` falsely return True, and shifts by `>= bits` do not shrink width.
    """

    import io

    from .. import copy as qcopy
    from .. import parse
    from .. import ssa
    from .. import util
    from ..amd64.targ import t_amd64_sysv

    il = """
export function l $f(l %cond, l %a, l %b) {
@start
    jnz %cond, @t, @e
@t
    jmp @j
@e
    jmp @j
@j
    %p =l phi @t %a, @e %b
    %s1 =w shr %p, 24
    %e1 =l extuw %s1
    %e2 =l extsb %e1
    %m1 =w and %e2, 255
    %s2 =l shr %p, 24
    %m2 =w and %s2, 4294967040
    %comb =w or %m1, %m2
    %w =l extuw %comb
    %sh32 =w shr %a, 32
    %sh32l =l extuw %sh32
    %r =l add %w, %sh32l
    ret %r
}
"""
    ctx = util.Context()
    util.set_target(ctx, t_amd64_sysv())
    fns: list[Fn] = []
    parse.parse(ctx, io.StringIO(il), '-', lambda _: None, lambda _: None, fns.append)
    fn = fns[0]
    cfg.fill_cfg(fn)
    ssa.fill_use(fn)
    by_name = {t.name: TMP(idx) for idx, t in enumerate(fn.tmp) if t.name}
    # `%p` is an arbitrary 64-bit value, so `%comb` / `%w` can have bits above bit 7 set.
    assert not qcopy.defwidthle(fn, by_name['w'], 8)
    assert not qcopy.defwidthle(fn, by_name['w'], 31)
    # 32-bit `shr` by 32 masks count mod 32 (= 0), so it does not narrow `%a`.
    assert not qcopy.defwidthle(fn, by_name['sh32'], 1)
    cfg.free_fn(fn)
