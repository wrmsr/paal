"""
Focused integration tests for the foundation: bits, Ref, BSet, and — crucially — a differential check of the
transcribed op table against the real ops.h, compiled and dumped through the actual C macros.
"""
import os.path
import subprocess
import tempfile

from .. import bits
from .. import ops
from .. import util
from ..ops import J
from ..ops import O
from ..types import CON_Z
from ..types import INT
from ..types import KD
from ..types import KL
from ..types import KS
from ..types import KW
from ..types import NCMPI
from ..types import SLOT
from ..types import TMP
from ..types import UNDEF
from ..types import BSet
from ..types import R
from ..types import bits_to_f32
from ..types import bits_to_f64
from ..types import f32_to_bits
from ..types import f64_to_bits
from ..types import is_reg
from ..types import req
from ..types import rsval
from ..types import rtype


QBE_DIR = os.path.join(os.path.dirname(__file__), '..', '..', '..', 'ref', 'qbe')


##


def test_bits():
    assert bits.wrap32(0xFFFFFFFF) == -1
    assert bits.wrap32(0x7FFFFFFF) == 0x7FFFFFFF
    assert bits.wrap64((1 << 64) - 1) == -1
    assert bits.wrap64(1 << 63) == -(1 << 63)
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


def test_float_bits():
    assert f64_to_bits(1.0) == 0x3FF0000000000000
    assert bits_to_f64(0x3FF0000000000000) == 1.0
    assert f32_to_bits(1.0) == 0x3F800000
    assert bits_to_f32(0x3F800000) == 1.0
    assert bits_to_f64(f64_to_bits(-0.5)) == -0.5
    assert bits_to_f32(f32_to_bits(-0.5)) == -0.5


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


_OPS_DUMPER_C = r"""
#include <stdio.h>
enum { Kw, Kl, Ks, Kd };
enum { Kx = -1, Ke = -2, Km = Kl };
#define F(a,b,c,d,e,f,g,h,i,j) ,{a,b,c,d,e,f,g,h,i,j}
#define X(a,b,c) ,{a,b,c}
#define V(a) ,a},
#define O(name, t, f) {#name, t f
static struct Row {
    const char *name;
    int argcls[2][4];
    int flags[10];
    int x[3];
    int v;
} rows[] = {
#include "ops.h"
};
int main(void) {
    unsigned i;
    int n, k;
    for (i = 0; i < sizeof rows / sizeof rows[0]; i++) {
        struct Row *r = &rows[i];
        printf("%s", r->name);
        for (n = 0; n < 2; n++)
            for (k = 0; k < 4; k++)
                printf(" %d", r->argcls[n][k]);
        for (n = 0; n < 10; n++)
            printf(" %d", r->flags[n]);
        printf(" %d %d %d %d\n", r->x[0], r->x[1], r->x[2], r->v);
    }
    return 0;
}
"""


def test_ops_table_matches_c():
    """Compile a dumper against the real ops.h and diff the whole table."""

    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, 'dump.c')
        exe = os.path.join(td, 'dump')
        with open(src, 'w') as f:
            f.write(_OPS_DUMPER_C)
        subprocess.run(
            ['cc', '-std=c99', '-I', QBE_DIR, '-o', exe, src],
            check=True,
        )
        out = subprocess.run([exe], check=True, capture_output=True, text=True).stdout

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
    assert ops.optab[O.copy].argcls[0] == (KW, KL, KS, KD)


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
