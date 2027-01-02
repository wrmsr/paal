"""
Focused integration tests for the foundation: bits, Ref, BSet, and the op table against the snapshot of qbe's ops.h
as its C macros expanded it.
"""
import os.path

import pytest

from ..ir import bits
from ..ir import ops
from ..ir import types
from ..ir import util
from ..ir.ops import J
from ..ir.ops import O
from ..ir.types import CON_Z
from ..ir.types import INT
from ..ir.types import KD
from ..ir.types import KL
from ..ir.types import KS
from ..ir.types import KW
from ..ir.types import NCMPI
from ..ir.types import NINS
from ..ir.types import SLOT
from ..ir.types import TMP
from ..ir.types import UNDEF
from ..ir.types import BSet
from ..ir.types import R
from ..ir.types import bits_to_f32
from ..ir.types import bits_to_f64
from ..ir.types import f32_to_bits
from ..ir.types import f64_to_bits
from ..ir.types import is_reg
from ..ir.types import req
from ..ir.types import rsval
from ..ir.types import rtype
from ..lite.bits import wrap64
from ..opt import load


##


def test_load_slice_masks():
    # Partial overlaps can take any byte width, including non-powers of two.
    for w in range(1, 10):
        assert load._mask(w) == int.from_bytes(b'\xff' * min(w, 8))
    with pytest.raises(ValueError, match='negative shift count'):
        load._mask(0)


def test_bits():
    assert bits.wrap32(0xFFFFFFFF) == -1
    assert bits.wrap32(0x7FFFFFFF) == 0x7FFFFFFF
    assert wrap64((1 << 64) - 1) == -1
    assert wrap64(1 << 63) == -(1 << 63)
    assert bits.popcnt(0xF0F0) == 8
    assert bits.firstbit(0x8000) == 15
    assert bits.firstbit(1) == 0
    assert bits.ispow2(64)
    assert not bits.ispow2(0)
    assert not bits.ispow2(65)
    for n in range(64):
        assert bits.ulog2(1 << n) == n
    assert bits.bitwidth(0) == 0
    assert bits.bitwidth(1) == 1
    assert bits.bitwidth(2) == 2
    assert bits.bitwidth(3) == 2
    assert bits.bitwidth(4) == 3
    assert bits.bitwidth((1 << 64) - 1) == 64


def test_refs():
    assert req(R, TMP(0))
    assert rtype(R) == -1
    assert rtype(TMP(5)) == 0
    assert is_reg(TMP(5))
    assert not is_reg(TMP(64))
    assert not is_reg(R)
    assert rsval(SLOT(-1)) == -1
    assert rsval(SLOT(-12345)) == -12345
    assert rsval(SLOT(12345)) == 12345
    assert rsval(INT(-7)) == -7
    assert req(UNDEF, UNDEF)
    assert not req(UNDEF, CON_Z)
    assert TMP(3) == TMP(3)
    assert len({TMP(3), TMP(3), TMP(4)}) == 2


@pytest.mark.parametrize(('name', 'kind', 'signed'), [
    ('TMP', types.RTMP, False),
    ('CON', types.RCON, False),
    ('SLOT', types.RSLOT, True),
    ('TYPE', types.RTYPE, False),
    ('CALL', types.RCALL, False),
    ('MEM', types.RMEM, False),
    ('INT', types.RINT, True),
])
def test_ref_values_across_table_boundaries(name, kind, signed):
    make = getattr(types, name)
    for value in (-1, 0, 1, 63, 64, 255, 256, 511, 512, 1023, 1024, 4095, 4096, 8191, 8192,
                  16383, 16384, 43009, 100000, 1 << 29):
        want = types.make_ref(kind, value)
        got = make(value)
        assert got == want
        assert hash(got) == hash(want)
        assert types.ref_type(got) == kind
        assert types.ref_val(got) == (value & 0x1FFFFFFF)
        if signed and -0x10000000 <= value < 0x10000000:
            assert types.rsval(got) == value


def test_symbol_values_are_inlined_without_sharing_mutable_payloads():
    from ...utils import dataclasses as dc
    from ...utils.dataclasses.names import inline_slot_name

    assert 'sym' not in types.Con.__slots__
    assert inline_slot_name(('sym', 'type')) in types.Con.__slots__
    assert inline_slot_name(('sym', 'id')) in types.Con.__slots__
    assert 'sym' not in types.Alias.__slots__
    assert 'alias_sym' not in types.Tmp.__slots__

    a, b = types.Con(), types.Con()
    assert a.sym == b.sym == types.SYM_ZERO
    a.sym = types.Sym(types.STHR, 7)
    copied = a.copy()
    assert copied.sym == a.sym
    copied.sym = types.Sym(types.SEXT, 8)
    assert a.sym == types.Sym(types.STHR, 7)
    assert b.sym == types.Sym()
    with pytest.raises(dc.FrozenInstanceError):
        setattr(b.sym, 'id', 3)


def test_emission_buffer_grows_without_invalidating_saved_positions():
    from ..ir.insbuf import InsBuf
    from ..ir.insbuf import emit
    from ..lite.check import QbeDieError

    buf = InsBuf()
    assert buf.get_ins() == []
    emit(buf, O.copy, KL, TMP(64), TMP(65), R)
    position = buf.curi
    ins = buf.insb[position]
    for n in range(300):
        emit(buf, O.copy, KL, TMP(n + 66), R, R)
    assert buf.insb[position] is ins
    assert [i.to for i in buf.get_ins()] == [TMP(n + 66) for n in reversed(range(300))] + [TMP(64)]
    buf.curi = 0
    assert buf.get_ins() == []
    emit(buf, O.copy, KL, TMP(999), R, R)
    assert len(buf.get_ins()) == 1 and buf.get_ins()[0].to == TMP(999)
    with pytest.raises(QbeDieError, match='too many instructions'):
        buf.grow(NINS + 1)


def test_emission_instruction_ownership():
    from ..ir.insbuf import InsBuf
    from ..ir.insbuf import emiti
    from ..ir.types import Ins

    buf = InsBuf()
    source = Ins(O.copy, KL, TMP(64), TMP(65), R, 7)
    emiti(buf, source)
    copied = buf.get_ins()[0]
    assert copied is not source and copied.arg0 == source.arg0 and copied.arg1 == source.arg1
    assert copied.iid == 0
    copied.arg0 = TMP(66)
    assert source.arg0 == TMP(65)
    buf.curi = 0
    emiti(buf, source, copy=False)
    assert buf.get_ins()[0] is source and source.iid == 0


def test_float_bits():
    assert f64_to_bits(1.0) == 0x3FF0000000000000
    assert bits_to_f64(0x3FF0000000000000) == 1.0
    assert f32_to_bits(1.0) == 0x3F800000
    assert bits_to_f32(0x3F800000) == 1.0
    assert bits_to_f64(f64_to_bits(-0.5)) == -0.5
    assert bits_to_f32(f32_to_bits(-0.5)) == -0.5


def test_fold_single_preserves_nan_bits_and_rounds_long_once():
    from ..opt.fold import foldflt

    result = types.Con()
    zero = types.Con(type=types.CBITS)

    def folded(op, value):
        left = types.Con(type=types.CBITS, bits=wrap64(value))
        foldflt(result, op, False, left, zero)
        return result.bits

    assert folded(O.cast, 0x7F800001) == 0x7F800001
    assert folded(O.neg, 0xFF800001) == 0x7F800001
    assert folded(O.neg, 0) == 0x80000000
    for power in range(53, 64):
        base = 1 << power
        half = 1 << (power - 24)
        first = (127 + power) << 23
        # Both sides of an even/odd tie and of an odd/even tie.
        for extra, ulps in ((half - 1, 0), (half, 0), (half + 1, 1), (3 * half - 1, 1), (3 * half, 2)):
            assert folded(O.ultof, base + extra) == first + ulps
            if power < 63:
                assert folded(O.sltof, base + extra) == first + ulps
                assert folded(O.sltof, -base - extra) == (first + ulps) | 0x80000000


def test_bset():
    bs = BSet(200)
    assert bs.nt == 4
    for e in (0, 1, 63, 64, 65, 130, 199):
        bs.set(e)
    assert list(bs) == [0, 1, 63, 64, 65, 130, 199]
    assert bs.count() == 7
    assert list(bs.iter_from(64)) == [64, 65, 130, 199]
    assert list(bs.iter_from(66)) == [130, 199]
    bs.clr(64)
    assert not bs.has(64)
    assert bs.has(65)
    b2 = BSet(200)
    b2.copy(bs)
    assert b2.equal(bs)
    b2.diff(bs)
    assert b2.count() == 0
    b2.union(bs)
    assert b2.equal(bs)
    b2.inter(BSet(200))
    assert b2.count() == 0
    # mutation under iteration mirrors bsiter: clearing the current element doesn't derail the scan
    got = []
    for t in bs.iter_from(0):
        bs.clr(t)
        got.append(t)
    assert got == [0, 1, 63, 65, 130, 199]
    assert bs.count() == 0


def test_cmp_helpers():
    ok, k, c = util.is_cmp(O.csltw)
    assert ok and k == KW and c == 5  # Cislt
    ok, k, c = util.is_cmp(O.ceql)
    assert ok and k == KL and c == 0  # Cieq
    ok, k, c = util.is_cmp(O.cuos)
    assert ok and k == KS and c == NCMPI + 7  # Cfuo
    ok, k, c = util.is_cmp(O.cltd)
    assert ok and k == KD and c == NCMPI + 4  # Cflt
    ok, _, _ = util.is_cmp(O.add)
    assert not ok
    # swapping slt gives sgt; negating w-cmp slt gives sge
    assert util.cmpop(5) == 3  # Cislt -> Cisgt
    assert util.cmpwlneg(O.csltw) == O.csgew
    assert util.cmpwlneg(O.ceql) == O.cnel


def test_range_predicates():
    assert ops.is_store(O.storeb) and ops.is_store(O.stored)
    assert not ops.is_store(O.loadsb)
    assert ops.is_load(O.loadsb) and ops.is_load(O.load)
    assert ops.is_alloc(O.alloc4) and ops.is_alloc(O.alloc16)
    assert ops.is_ext(O.extsb) and ops.is_ext(O.extuw)
    assert ops.is_par(O.par) and ops.is_par(O.pare)
    assert ops.is_arg(O.arg) and ops.is_arg(O.argv)
    assert ops.is_parbh(O.parsb) and ops.is_parbh(O.paruh)
    assert ops.is_argbh(O.argsb) and ops.is_argbh(O.arguh)
    assert ops.is_xsel(O.xselieq) and ops.is_xsel(O.xselfuo)
    assert ops.is_ret(J.retw) and ops.is_ret(J.ret0)
    assert not ops.is_ret(J.jmp)
    assert ops.is_retbh(J.retsb) and ops.is_retbh(J.retuh)


def test_ops_table_matches_the_snapshot():
    """
    The op table against golden/ops.txt: qbe's ops.h as its own C macros expand it (name, argcls, the ten flags, the
    three X fields, V) - dumped by a C program compiled against the header when the translation was checked against
    the C sources, kept since as the record of what the table was.
    """

    with open(os.path.join(os.path.dirname(__file__), 'golden', 'ops.txt')) as f:
        out = f.read()

    lines = out.strip().splitlines()
    assert len(lines) == len(ops.OPS)

    letters = {'w': KW, 'l': KL, 's': KS, 'd': KD, 'x': -1, 'e': -2, 'm': KL}
    for line, (name, t, fl, x, v) in zip(lines, ops.OPS):
        parts = line.split()
        assert parts[0] == name
        nums = [int(p) for p in parts[1:]]
        assert nums[0:8] == [letters[c] for c in t], name
        assert nums[8:18] == [int(c) for c in fl], name
        assert tuple(nums[18:21]) == x, name
        assert nums[21] == v, name

    # and the built optab agrees with the enum
    assert len(ops.optab) == ops.NOP
    assert ops.optab[O.add].name == 'add'
    assert ops.optab[O.and_].name == 'and'
    assert ops.optab[O.xselfuo].name == 'xselfuo'
    assert ops.optab[O.add].commutes
    assert not ops.optab[O.sub].commutes
    assert ops.optab[O.ceqw].cmpeqwl and ops.optab[O.ceqw].eqval == 1
    assert ops.optab[O.cnew].cmpeqwl and ops.optab[O.cnew].eqval == 0
    assert ops.optab[O.storeb].pinned
    assert ops.optab[O.copy].argcls[0][:4] == (KW, KL, KS, KD)
    assert ops.optab[O.copy].argcls[0][types.KV] == types.KV


def test_a_wide_constant_is_not_folded_into_an_address():
    # docs/50: `loadl (add %p, BIG)` with BIG outside a 32-bit displacement must add in a register, not emit BIG(%p)
    from ...mir.backend import qbe_to_asm

    il = (
        'export function l $f(l %p) {\n'
        '@start\n'
        '\t%a =l add %p, 139639960681568\n'
        '\t%v =l loadl %a\n'
        '\tret %v\n'
        '}\n'
    )
    asm = qbe_to_asm(il, 'amd64')
    assert '139639960681568(%' not in asm and '0x7f0' not in asm, asm
    assert '139639960681568' in asm  # loaded into a register


def test_ref_sugar_helpers_optimize_away_in_hir():
    import types as _types

    from ... import _rt
    from ...hir.runtime.packaging import CompileReport
    from ...hir.testing import drive
    from ...hir.testing import hir_session
    from ..ir.types import CON
    from ..ir.types import RTMP
    from ..ir.types import SLOT
    from ..ir.types import TMP
    from ..ir.types import TMP0
    from ..ir.types import R
    from ..ir.types import is_reg
    from ..ir.types import make_ref
    from ..ir.types import ref_type
    from ..ir.types import ref_val
    from ..ir.types import req
    from ..ir.types import rsval
    from ..ir.types import rtype

    def ref_kernel(n: int) -> int:
        acc = 0
        for i in range(n):
            r = R if (i & 3) == 0 else make_ref(RTMP, i + 1)
            if rtype(r) == RTMP and not req(r, R):
                acc += ref_val(r)
            t = TMP(i + TMP0)
            if ref_type(t) == RTMP and not is_reg(t):
                acc += ref_val(t)
            reg = TMP((i & 15) + 1)
            if is_reg(reg):
                acc += ref_val(reg)
            c = CON(i)
            if not is_reg(c):
                acc += ref_val(c)
            s = SLOT(-((i & 31) + 1) if (i & 1) else (i & 31))
            acc += rsval(s)
        return acc

    reports: dict[_types.CodeType, CompileReport] = {}

    def on_compile(code: _types.CodeType, rep: CompileReport) -> None:
        if rep.tier == 'optimizing':
            reports[code] = rep

    with hir_session(on_compile=on_compile):
        drive(ref_kernel, [(50,)])
        rep = reports.get(ref_kernel.__code__)
        assert rep is not None, 'ref_kernel was not compiled to optimizing tier'
        assert rep.kind == 'hir' and rep.code_bytes > 0, rep
        assert rep.frameless, rep.graph_text
        assert rep.generic == 0 and rep.count('Leaf') == 0, rep.graph_text
        assert rep.count('Call') == 0 and rep.count('CallKnown') == 0, rep.graph_text
        assert rep.count('BoxInt') <= 1 and rep.count('Resumed') == 0, rep.graph_text
        d0 = _rt.get_code_state(ref_kernel.__code__)['deopts']
        assert ref_kernel(100) == sum(
            (0 if (i & 3) == 0 else (i + 1))
            + (i + TMP0)
            + ((i & 15) + 1)
            + i
            + (-((i & 31) + 1) if (i & 1) else (i & 31))
            for i in range(100)
        )
        assert _rt.get_code_state(ref_kernel.__code__)['deopts'] == d0


def test_ssa_single_tmp_live_matches_fill_live():
    """Per-candidate backward DFS liveness in `ssa._single_tmp_live` must match `live.fill_live` bit-for-bit."""

    import io as _io

    from ..analysis import cfg
    from ..analysis import live
    from ..analysis import ssa
    from ..arch.amd64.targ import t_amd64_sysv
    from ..frontend import parse
    from ..frontend.build import Builder
    from ..ir.check import nn
    from ..ir.insbuf import InsBuf
    from ..ir.strings import StringTable
    from ..ir.types import TMP0
    from ..opt import mem

    il = """
export function l $loop_mem(l %n, l %flag) {
@start
    %slot =l alloc8 8
    storel 1, %slot
    %i =l alloc8 8
    storel 0, %i
@hdr
    %iv =l loadl %i
    %c =w csltl %iv, %n
    jnz %c, @body, @done
@body
    %acc =l loadl %slot
    jnz %flag, @left, @right
@left
    %acc2 =l add %acc, %iv
    storel %acc2, %slot
    jmp @latch
@right
    %acc3 =l mul %acc, 2
    storel %acc3, %slot
    jmp @latch
@latch
    %iv2 =l add %iv, 1
    storel %iv2, %i
    jmp @hdr
@done
    %res =l loadl %slot
    ret %res
}
"""
    checked = 0

    def _check(fn):
        nonlocal checked
        nn(target.abi0)(fn, buf, None)
        cfg.fill_cfg(fn)
        ssa.fill_use(fn)
        mem.promote(fn)
        ssa.fill_use(fn)
        cfg.fill_dom(fn)
        live.fill_live(fn, target)

        defblks, phi_defids = ssa._defblks(fn)  # noqa: SLF001
        for t in range(TMP0, fn.ntmp):
            tm = fn.tmp[t]
            if tm.phi != 0 or tm.ndef == 0:
                continue
            live_in, live_out = ssa._single_tmp_live(  # noqa: SLF001
                fn,
                t,
                defblks.get(t, []),
                phi_defids.get(t, frozenset()),
            )
            exp_in = {blk.id for blk in fn.rpo[:fn.nblk] if blk.in_.has(t)}
            exp_out = {blk.id for blk in fn.rpo[:fn.nblk] if blk.out.has(t)}
            assert live_in == exp_in, (tm.name, live_in, exp_in)
            assert live_out == exp_out, (tm.name, live_out, exp_out)
            checked += 1

    il_phi = """
export function l $chained_phi(l %a, l %b, l %c1, l %c2) {
@start
    jnz %c1, @l1, @r1
@l1
    jmp @m1
@r1
    jmp @m1
@m1
    %p1 =l phi @l1 %a, @r1 %b
    jnz %c2, @m2, @alt
@alt
    jmp @m2
@m2
    %p2 =l phi @m1 %p1, @alt %b
    ret %p2
}
"""

    target = t_amd64_sysv()
    buf = InsBuf(1024)
    b = Builder(target, StringTable(), [], '<test>', dbgfile=lambda _: None, data=lambda _: None, func=_check)
    parse.Parser(b).parse(_io.StringIO(il + '\n' + il_phi), '<test>')
    b.close()
    assert checked >= 3


def test_driver_fast_preserves_gvn_and_gcm_invariants() -> None:
    """
    `fast=True` in `qbe.driver.Driver` must preserve both `gvn` (constant-first word-compare canonicalization
    expected by `amd64/isel._selcmp`) and `gcm` (hoisting `gvn`-deduped sibling pure ops to a common dominator so
    SSA dominance holds across multi-entry/diamond CFGs such as generators).
    """

    import io as _io

    from .. import driver
    from ..arch.amd64.targ import t_amd64_sysv
    from ..ir.options import CompileOptions

    il = """
export function l $fast_diamond_and_const_cmp(l %base, w %flag, w %x) {
@start
    %c =w csltw 1, %x
    jnz %flag, @left, @right
@left
    %p1 =l add %base, 112
    %v1 =l add %p1, 1
    jmp @join
@right
    %p2 =l add %base, 112
    %v2 =l add %p2, 2
    jmp @join
@join
    %v =l phi @left %v1, @right %v2
    %cl =l extsw %c
    %r =l add %v, %cl
    ret %r
}
"""
    opts = CompileOptions(fast=True, trusted_ir=False)  # enforces ssa.ssacheck after gvn+gcm
    out = _io.StringIO()
    drv = driver.Driver(t_amd64_sysv(), out, options=opts)
    drv.parse(_io.StringIO(il), '<test>')
    assert 'fast_diamond_and_const_cmp' in out.getvalue()


def test_cfg_reaches_and_simpl_jmp_deep_chain_under_default_recursion_limit() -> None:
    """
    `cfg.reaches` / `cfg.reachesnotvia` (called by `gvn._branchdom`) and `cfg.simpl_jmp` (`_uffind`) must handle
    CFGs deeper than Python's default recursion limit (1,000) without raising `RecursionError`.
    """

    import io as _io

    from ...testing import recursion_limit
    from .. import driver
    from ..analysis import cfg
    from ..arch.amd64.targ import t_amd64_sysv
    from ..arch.arm64.targ import t_arm64

    n = 1400
    fn = types.Fn()
    blks = [cfg.new_blk(fn) for _ in range(n)]
    for i, b in enumerate(blks):
        b.id = i
        if i + 1 < n:
            b.link = blks[i + 1]
            b.jmp.type = J.jmp
            b.s1 = blks[i + 1]
        else:
            b.jmp.type = J.ret0
    fn.start = blks[0]
    fn.nblk = n

    # Add a side branch halfway down that bypasses blks[700] to reach the tail via s2.
    blks[500].jmp.type = J.jnz
    blks[500].s2 = blks[900]

    with recursion_limit(1000):
        assert cfg.reaches(fn, blks[0], blks[-1]) is True
        assert cfg.reaches(fn, blks[-1], blks[0]) is False
        assert cfg.reaches(fn, blks[0], blks[0]) is True
        assert cfg.reachesnotvia(fn, blks[0], blks[-1], blks[700]) is True
        assert cfg.reachesnotvia(fn, blks[0], blks[-1], blks[400]) is False
        assert cfg.reachesnotvia(fn, blks[700], blks[700], blks[700]) is True
        assert all(b.visit == 0 for b in blks)

    # Empty jump chain of 1,400 blocks through simpl_jmp (_uffind).
    fn2 = types.Fn()
    blks2 = [cfg.new_blk(fn2) for _ in range(n)]
    for i, b in enumerate(blks2):
        b.id = i
        if i + 1 < n:
            b.link = blks2[i + 1]
            b.jmp.type = J.jmp
            b.s1 = blks2[i + 1]
        else:
            b.jmp.type = J.ret0
    fn2.start = blks2[0]
    fn2.nblk = n
    fn2.rpo = list(blks2)

    with recursion_limit(1000):
        cfg.simpl_jmp(fn2)
    assert fn2.start is not None
    assert fn2.start.s1 is not None
    assert fn2.start.s1.jmp.type == J.ret0

    # End-to-end QBE compile exercising gvn._branchdom -> cfg.reachesnotvia on a >1,000-block chain.
    n_chain = 1150
    lines = [
        'export function l $deep_gvn_chain(l %x, w %c) {',
        '@b0',
        '    jnz %c, @b1, @alt',
    ]
    for i in range(1, n_chain):
        lines.append(f'@b{i}')
        lines.append(f'    %t{i} =l add %x, {i}')
        lines.append(f'    jnz %c, @b{i + 1}, @cold{i}')
        lines.append(f'@cold{i}')
        lines.append('    ret 0')
    lines.extend([
        f'@b{n_chain}',
        f'    ret %t{n_chain - 1}',
        '@alt',
        '    ret 1',
        '}',
    ])
    il = '\n'.join(lines) + '\n'

    for mk_targ in (t_amd64_sysv, t_arm64):
        with recursion_limit(1000):
            out = _io.StringIO()
            driver.Driver(mk_targ(), out).parse(_io.StringIO(il), '<test>')
        assert 'deep_gvn_chain' in out.getvalue()


def test_gcm_copy_and_load_deep_chains_under_default_recursion_limit() -> None:
    """
    `gcm` (`_schedlate`/`_schedins`), `copy` (`_uwl`/`_dwl`), and `load` (`_def` across single-pred and diamond
    chains) must compile >1,000-deep chains cleanly at Python's default recursion limit (1,000).
    """

    import io as _io

    from ...testing import recursion_limit
    from .. import driver
    from ..arch.amd64.targ import t_amd64_sysv
    from ..arch.arm64.targ import t_arm64

    n = 1150

    # 1. Deep single-block SSA & bitwise chain (exercises gcm._schedlate, gcm._schedins, copy._uwl, copy._dwl).
    ssa_lines = [
        'export function l $deep_ssa_and_copy(l %x) {',
        '@start',
        '    %v0 =l and %x, 255',
    ]
    for i in range(1, n):
        if i % 3 == 0:
            ssa_lines.append(f'    %v{i} =l copy %v{i - 1}')
        elif i % 3 == 1:
            ssa_lines.append(f'    %v{i} =l or %v{i - 1}, 1')
        else:
            ssa_lines.append(f'    %v{i} =l add %v{i - 1}, 1')
    ssa_lines.extend([
        f'    %r =l and %v{n - 1}, 255',
        '    ret %r',
        '}',
    ])

    # 2. Deep single-predecessor block chain for load._def tail walk.
    ld_lines = [
        'export function l $deep_load_single_pred(l %p, l %v) {',
        '@b0',
        '    storel %v, %p',
        '    jmp @b1',
    ]
    for i in range(1, n):
        ld_lines.append(f'@b{i}')
        ld_lines.append(f'    jmp @b{i + 1}')
    ld_lines.extend([
        f'@b{n}',
        '    %r =l loadl %p',
        '    ret %r',
        '}',
    ])

    # 3. Deep multi-predecessor diamond chain for load._def phi-stack walk.
    n_dia = 550
    dia_lines = [
        'export function l $deep_load_diamonds(l %p, l %v, w %c) {',
        '@j0',
        '    storel %v, %p',
        '    jnz %c, @l0, @r0',
    ]
    for i in range(n_dia):
        dia_lines.extend([
            f'@l{i}',
            f'    jmp @j{i + 1}',
            f'@r{i}',
            f'    jmp @j{i + 1}',
            f'@j{i + 1}',
        ])
        if i + 1 < n_dia:
            dia_lines.append(f'    jnz %c, @l{i + 1}, @r{i + 1}')
    dia_lines.extend([
        '    %r =l loadl %p',
        '    ret %r',
        '}',
    ])

    il = '\n'.join([*ssa_lines, '', *ld_lines, '', *dia_lines]) + '\n'
    for mk_targ in (t_amd64_sysv, t_arm64):
        with recursion_limit(1000):
            out = _io.StringIO()
            driver.Driver(mk_targ(), out).parse(_io.StringIO(il), '<test>')
        asm = out.getvalue()
        assert 'deep_ssa_and_copy' in asm
        assert 'deep_load_single_pred' in asm
        assert 'deep_load_diamonds' in asm
