"""Dominance-indexed uses retain use-list order and include newly appended uses."""
import random

from .. import cfg
from ..cfg import dom_spans
from ..gvn import _Gvn
from ..ssa import add_use
from ..types import CON_Z
from ..types import TMP
from ..types import UJMP
from ..types import Fn
from ..types import Tmp
from ..types import Use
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
    tmp = Tmp(use=[Use(UJMP, rng.randrange(fn.nblk)) for _ in range(80)], nuse=80)
    fn.tmp.extend((Tmp(), tmp))
    gvn = _Gvn(Context())
    spans = dom_spans(fn)
    assert spans is not None
    gvn._first, gvn._last = spans
    for added in (0, 1, 1, 100):
        for _ in range(added):
            add_use(tmp, UJMP, fn.rpo[rng.randrange(fn.nblk)])
        for b in fn.rpo:
            want = [n for n, u in enumerate((tmp.use or [])[:tmp.nuse]) if cfg.dom(b, fn.rpo[u.bid])]
            assert list(gvn._dominated_uses(fn, 1, b)) == want
    # Eliminating a temporary resets nuse; add_use may then overwrite its old use-list prefix.
    gvn._replaceuses(fn, TMP(1), CON_Z)
    for _ in range(80):
        add_use(tmp, UJMP, fn.rpo[rng.randrange(fn.nblk)])
    for b in fn.rpo:
        want = [n for n, u in enumerate((tmp.use or [])[:tmp.nuse]) if cfg.dom(b, fn.rpo[u.bid])]
        assert list(gvn._dominated_uses(fn, 1, b)) == want
    cfg.free_fn(fn)
