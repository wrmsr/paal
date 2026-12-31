"""Late comparison placement keeps SSA metadata valid and leaves calls, shared values and non-SSA inputs alone."""
import io

import pytest

from ..analysis import cfg
from ..analysis import ssa
from ..arch.amd64.targ import t_amd64_sysv
from ..frontend import parse
from ..ir.strings import StringTable
from ..ir.types import TMP
from ..ir.types import ref_val
from ..opt import ifopt


@pytest.fixture
def function():
    functions: list = []

    def build(*, extra='', floating=False):
        ty, cmp = ('d', 'cltd') if floating else ('l', 'csltl')
        text = f"""
function w $f(l %base, {ty} %x, {ty} %y) {{
@start
    %cond =w {cmp} %x, %y
    %address =l add %base, 8
    {extra}
    jnz %cond, @yes, @no
@yes
    ret 1
@no
    ret 0
}}
"""
        parse.parse(
            t_amd64_sysv(),
            StringTable(),
            [],
            io.StringIO(text),
            '-',
            lambda _: None,
            lambda _: None,
            functions.append,
        )
        fn = functions[-1]
        cfg.fill_cfg(fn)
        cfg.fill_dom(fn)
        ssa.fill_use(fn)
        return fn

    try:
        yield build
    finally:
        for fn in functions:
            cfg.free_fn(fn)


def test_the_branch_compare_moves_after_address_arithmetic(function):
    fn = function()
    comparison = fn.tmp[ref_val(fn.start.jmp.arg)].def_
    assert ifopt.place_compares(fn) == 1
    assert fn.start.ins[-1] is comparison
    assert [i.iid for i in fn.start.ins] == list(range(len(fn.start.ins)))
    ssa.ssacheck(fn)
    assert ifopt.place_compares(fn) == 0


@pytest.mark.parametrize('extra', ['call $opaque()', '%other =w copy %cond'])
def test_calls_and_shared_comparisons_keep_their_original_positions(function, extra):
    fn = function(extra=extra)
    before = list(fn.start.ins)
    assert ifopt.place_compares(fn) == 0
    assert fn.start.ins == before


def test_floating_comparisons_keep_their_position(function):
    fn = function(floating=True)
    before = list(fn.start.ins)
    assert ifopt.place_compares(fn) == 0
    assert fn.start.ins == before


def test_physical_register_operands_keep_their_position(function):
    fn = function()
    comparison = fn.tmp[ref_val(fn.start.jmp.arg)].def_
    comparison.arg0 = TMP(1)
    before = list(fn.start.ins)
    assert ifopt.place_compares(fn) == 0
    assert fn.start.ins == before
