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

    from ..analysis import ssa
    from ..arch.amd64.targ import t_amd64_sysv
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

    from ..analysis import ssa
    from ..arch.amd64.targ import t_amd64_sysv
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


def test_gvn_is_dominator_scoped_and_does_not_hoist_across_jmptab_siblings():
    """
    GVN must CSE identical pure expressions when the earlier definition dominates the later one, but must NOT CSE
    across mutually non-dominating sibling arms of a `jmptab` switch (which would otherwise cause GCM to hoist
    speculative per-case arithmetic into the shared dispatch block and block `jmptab` tail duplication).
    """

    import io

    from .. import driver
    from ..arch.amd64.targ import t_amd64_sysv
    from ..ir.options import CompileOptions

    il = """
export function l $dispatch(w %op, l %arg, l %base) {
@start
    %dom_a =l mul %arg, 13
    jmp @disp
@disp
    jmptab %op, @c0, @c1, @c2, @c3
@c0
    %u0 =l mul %arg, 13
    %s0 =l shl %arg, 3
    %p0 =l add %base, %s0
    %r0 =l add %u0, %p0
    ret %r0
@c1
    %s1 =l shl %arg, 3
    %p1 =l add %base, %s1
    %r1 =l add %p1, 1
    ret %r1
@c2
    %s2 =l shl %arg, 3
    %p2 =l add %base, %s2
    %r2 =l add %p2, 2
    ret %r2
@c3
    %r3 =l add %dom_a, 1
    ret %r3
}
"""
    out = io.StringIO()
    drv = driver.Driver(t_amd64_sysv(), out, options=CompileOptions(trusted_ir=False))
    drv.parse(io.StringIO(il), '<test>')
    asm = out.getvalue()

    # The shared dispatch block before the indirect jump must NOT contain hoisted `shl $3` from @c0/@c1/@c2.
    fn_asm = asm.split('dispatch:', 1)[1]
    before_jmp = fn_asm.split('jmpq *', 1)[0]
    assert 'shlq $3' not in before_jmp
    assert 'leaq (,' not in before_jmp
    # Dominating `%dom_a =l mul %arg, 13` in @start MUST still be CSE'd with `%u0` in @c0 (only one `$13` multiply).
    assert fn_asm.count('$13') == 1


def test_gvn_rotate_unwraps_extuw() -> None:
    """32-bit `or (extuw (shr.w x, 7)), (shl.w x, 25)` simplifies to a hardware 32-bit rotate on amd64 and arm64."""

    import io

    from .. import driver
    from ..arch.amd64.targ import t_amd64_sysv
    from ..arch.arm64.targ import t_arm64
    from ..ir.options import CompileOptions

    il = """
export function l $rot32(l %x) {
@start
    %r =w shr %x, 7
    %re =l extuw %r
    %l =w shl %x, 25
    %o =w or %re, %l
    %res =l extuw %o
    ret %res
}

export function l $rot32_swapped(l %x) {
@start
    %r =w shr %x, 11
    %re =l extuw %r
    %l =w shl %x, 21
    %o =w or %l, %re
    %res =l extuw %o
    ret %res
}
"""
    out_x64 = io.StringIO()
    driver.Driver(t_amd64_sysv(), out_x64, options=CompileOptions(trusted_ir=False)).parse(io.StringIO(il), '<test>')
    asm_x64 = out_x64.getvalue()
    assert 'rorl $7' in asm_x64 or 'roll $25' in asm_x64, asm_x64
    assert 'rorl $11' in asm_x64 or 'roll $21' in asm_x64, asm_x64

    out_arm = io.StringIO()
    driver.Driver(t_arm64(), out_arm, options=CompileOptions(trusted_ir=False)).parse(io.StringIO(il), '<test>')
    asm_arm = out_arm.getvalue()
    assert 'ror\tw' in asm_arm and '#7' in asm_arm and '#11' in asm_arm, asm_arm
