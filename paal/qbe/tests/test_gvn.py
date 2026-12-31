"""Dominance-indexed uses retain use-list order and include newly appended uses."""
import random

from ..analysis import cfg
from ..analysis.cfg import dom_spans
from ..analysis.ssa import add_use
from ..ir.types import CON_Z
from ..ir.types import TMP
from ..ir.types import UJMP
from ..ir.types import USE_BID_MASK
from ..ir.types import Fn
from ..ir.types import Target
from ..ir.types import Tmp
from ..opt.gvn.engine import _Gvn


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
    gvn = _Gvn(Target(name='amd64_sysv'))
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

    from ..amd64.targ import t_amd64_sysv
    from ..analysis import ssa
    from ..frontend import parse
    from ..ir.strings import StringTable
    from ..opt import copy as qcopy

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
    fns: list[Fn] = []
    parse.parse(t_amd64_sysv(), StringTable(), [], io.StringIO(il), '-', lambda _: None, lambda _: None, fns.append)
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


def test_defwidthle_is_linear_on_phi_and_bitwise_dags_and_sound_on_nested_cycles():
    """
    `defwidthle` must not blow up exponentially on phi or bitwise (`or`/`xor`) DAGs, and must not cache a
    speculative cycle-dependent `True` across a sibling branch when the outer cycle phi fails.
    """

    import io

    from ..amd64.targ import t_amd64_sysv
    from ..analysis import ssa
    from ..frontend import parse
    from ..ir.strings import StringTable
    from ..opt import copy as qcopy

    # 1. 40-stage diamond phi DAG (2^40 paths without memoization) + 32-stage `or` DAG.
    lines = ['export function l $dag(l %c, l %a) {', '@b0', '    %p0 =l copy %a']
    for k in range(40):
        lines.extend([
            f'    jnz %c, @t{k}, @e{k}',
            f'@t{k}',
            f'    %u{k} =l or %p{k}, 1',
            f'    jmp @j{k}',
            f'@e{k}',
            f'    %v{k} =l or %p{k}, 2',
            f'    jmp @j{k}',
            f'@j{k}',
            f'    %p{k + 1} =l phi @t{k} %u{k}, @e{k} %v{k}',
        ])
    lines.append('    %d0 =l copy %p40')
    for k in range(32):
        lines.append(f'    %d{k + 1} =l or %d{k}, %d{k}')
    lines.extend(['    ret %d32', '}'])
    dag_il = '\n'.join(lines) + '\n'

    target = t_amd64_sysv()
    strings = StringTable()
    fns: list[Fn] = []
    parse.parse(target, strings, [], io.StringIO(dag_il), '-', lambda _: None, lambda _: None, fns.append)
    fn = fns[0]
    cfg.fill_cfg(fn)
    ssa.fill_use(fn)
    by_name = {t.name: TMP(idx) for idx, t in enumerate(fn.tmp) if t.name}
    assert not qcopy.defwidthle(fn, by_name['d32'], 8)
    cfg.free_fn(fn)

    # 2. Nested cycle soundness: `p1` (outer) fails on `%wide`, while `p2` (inner) loops back to `p1`.
    # Sibling `or` branch checks `p2` directly: `p2` must NOT have been cached as True when `p1` failed!
    cyc_il = """
export function l $cyc(l %c, l %wide) {
@start
    jmp @h1
@h1
    %p1 =l phi @start %wide, @b2 %p2
    jnz %c, @h2, @exit
@h2
    %p2 =l phi @h1 %p1, @b2 %p2
    jnz %c, @b2, @done
@b2
    jnz %c, @h1, @h2
@done
    %res =l and %p1, %p2
    ret %res
@exit
    ret 0
}
"""
    fns2: list[Fn] = []
    parse.parse(target, strings, [], io.StringIO(cyc_il), '-', lambda _: None, lambda _: None, fns2.append)
    fn2 = fns2[0]
    cfg.fill_cfg(fn2)
    ssa.fill_use(fn2)
    by_name2 = {t.name: TMP(idx) for idx, t in enumerate(fn2.tmp) if t.name}
    assert not qcopy.defwidthle(fn2, by_name2['res'], 8)
    assert not qcopy.defwidthle(fn2, by_name2['p2'], 8)
    cfg.free_fn(fn2)
