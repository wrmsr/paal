"""Address rematerialization preserves ABI parallel copies and uses outside ordinary instruction operands."""
import pytest

from .. import cfg
from .. import remat
from ..amd64.types import RAX
from ..amd64.types import RDI
from ..amd64.types import RSI
from ..ops import J
from ..ops import O
from ..types import CALL
from ..types import KL
from ..types import MEM
from ..types import TMP
from ..types import TMP0
from ..types import Fn
from ..types import Ins
from ..types import Mem
from ..types import Phi
from ..types import R
from ..types import Tmp
from ..util import Context
from ..util import get_con
from ..util import new_tmp


@pytest.fixture
def function():
    ctx = Context()
    fn = Fn(tmp=[Tmp() for _ in range(TMP0)])
    fn.start = cfg.new_blk(fn)
    try:
        yield ctx, fn
    finally:
        cfg.free_fn(fn)


def test_addresses_are_built_before_parallel_copies_and_indirect_call(function):
    ctx, fn = function
    base = new_tmp(ctx, 'base', KL, fn)
    address = new_tmp(ctx, 'address', KL, fn)
    result = new_tmp(ctx, 'result', KL, fn)
    definition = Ins(O.add, KL, address, [base, get_con(8, fn)])
    first = Ins(O.copy, KL, TMP(RDI), [address, R])
    second = Ins(O.copy, KL, TMP(RSI), [address, R])
    call = Ins(O.call, KL, R, [address, CALL(0)])
    after = Ins(O.add, KL, result, [address, TMP(RAX)])
    fn.start.ins = [definition, first, second, call, after]

    assert remat.rematerialize(ctx, fn, {base.val})
    assert definition not in fn.start.ins
    assert fn.start.ins[1:4] == [first, second, call]
    assert first.arg[0] == second.arg[0] == call.arg[0] == fn.start.ins[0].to
    assert fn.start.ins[4].op == O.add
    assert after.arg[0] == fn.start.ins[4].to != first.arg[0]


def test_phi_branch_and_memory_uses_keep_the_original_definition(function):
    ctx, fn = function
    base = new_tmp(ctx, 'base', KL, fn)
    address = new_tmp(ctx, 'address', KL, fn)
    a = new_tmp(ctx, 'a', KL, fn)
    b = new_tmp(ctx, 'b', KL, fn)
    merged = new_tmp(ctx, 'merged', KL, fn)
    loaded = new_tmp(ctx, 'loaded', KL, fn)
    start = fn.start
    join = cfg.new_blk(fn)
    start.link = start.s1 = join
    start.jmp.type = J.jnz
    start.jmp.arg = address
    join.phi = Phi(cls=KL, to=merged, arg=[address], blk=[start])
    fn.mem.append(Mem(base=address))
    definition = Ins(O.sub, KL, address, [base, get_con(8, fn)])
    first = Ins(O.copy, KL, a, [address, R])
    second = Ins(O.add, KL, b, [a, address])
    memory = Ins(O.load, KL, loaded, [MEM(0), R])
    start.ins = [definition, first, second, memory]

    assert remat.rematerialize(ctx, fn, {base.val})
    assert definition in start.ins
    assert first.arg[0] == second.arg[1] != address
    assert start.jmp.arg == join.phi.arg[0] == fn.mem[0].base == address


@pytest.mark.parametrize(('offset', 'parameter'), [(1 << 40, True), (8, False)])
def test_wide_offsets_and_unrelated_bases_are_left_alone(function, offset, parameter):
    ctx, fn = function
    base = new_tmp(ctx, 'base', KL, fn)
    address = new_tmp(ctx, 'address', KL, fn)
    result = new_tmp(ctx, 'result', KL, fn)
    fn.start.ins = [
        Ins(O.add, KL, address, [base, get_con(offset, fn)]),
        Ins(O.add, KL, result, [address, address]),
    ]
    before = list(fn.start.ins)
    assert not remat.rematerialize(ctx, fn, {base.val} if parameter else set())
    assert fn.start.ins == before


def test_integer_constants_are_rebuilt_across_calls_without_parameter_bases(function):
    ctx, fn = function
    value = new_tmp(ctx, 'constant', KL, fn)
    result = new_tmp(ctx, 'result', KL, fn)
    constant = get_con(0x123456789ABCDEF0, fn)
    definition = Ins(O.copy, KL, value, [constant, R])
    first = Ins(O.copy, KL, TMP(RDI), [value, R])
    call = Ins(O.call, KL, R, [TMP(RAX), CALL(0)])
    after = Ins(O.add, KL, result, [value, TMP(RAX)])
    fn.start.ins = [definition, first, call, after]
    assert remat.rematerialize(ctx, fn, set())
    assert definition not in fn.start.ins
    copies = [i for i in fn.start.ins if i.op == O.copy and i.arg[0] == constant]
    assert len(copies) == 2
    assert first.arg[0] == copies[0].to
    assert after.arg[0] == copies[1].to


def test_a_redefined_temporary_is_not_treated_as_a_constant(function):
    ctx, fn = function
    value = new_tmp(ctx, 'value', KL, fn)
    result = new_tmp(ctx, 'result', KL, fn)
    fn.start.ins = [
        Ins(O.copy, KL, value, [get_con(7, fn), R]),
        Ins(O.copy, KL, TMP(RDI), [value, R]),
        Ins(O.copy, KL, value, [get_con(11, fn), R]),
        Ins(O.add, KL, result, [value, TMP(RAX)]),
    ]
    before = list(fn.start.ins)
    assert not remat.rematerialize(ctx, fn, set())
    assert fn.start.ins == before


def test_select_groups_stay_contiguous(function):
    ctx, fn = function
    cond = new_tmp(ctx, 'cond', KL, fn)
    const = new_tmp(ctx, 'const', KL, fn)
    r0 = new_tmp(ctx, 'r0', KL, fn)
    r1 = new_tmp(ctx, 'r1', KL, fn)
    c = get_con(42, fn)
    defn = Ins(O.copy, KL, const, [c, R])
    sel0 = Ins(O.sel0, KL, R, [cond, R])
    sel1a = Ins(O.sel1, KL, r0, [const, cond])
    sel1b = Ins(O.sel1, KL, r1, [cond, const])
    fn.start.ins = [defn, sel0, sel1a, sel1b]
    assert remat.rematerialize(ctx, fn, set())
    ops_order = [i.op for i in fn.start.ins]
    # sel0 must remain immediately followed by both sel1 instructions
    idx = ops_order.index(O.sel0)
    assert ops_order[idx:idx + 3] == [O.sel0, O.sel1, O.sel1]


def test_call_free_inner_loop_keeps_hoisted_constant(function):
    ctx, fn = function
    val = new_tmp(ctx, 'const', KL, fn)
    x = new_tmp(ctx, 'x', KL, fn)
    y = new_tmp(ctx, 'y', KL, fn)
    c = get_con(0x123456789ABCDEF0, fn)
    start = fn.start
    loop = cfg.new_blk(fn)
    done = cfg.new_blk(fn)
    start.link = start.s1 = loop
    start.jmp.type = J.jmp
    start.loop = 1
    start.ins = [Ins(O.copy, KL, val, [c, R]), Ins(O.add, KL, x, [val, val])]
    loop.link = loop.s2 = done
    loop.s1 = loop
    loop.jmp.type = J.jnz
    loop.jmp.arg = x
    loop.loop = 10
    loop.ins = [Ins(O.add, KL, y, [x, val])]
    done.jmp.type = J.ret0
    done.loop = 1
    cfg.fill_cfg(fn)
    assert remat.rematerialize(ctx, fn, set())
    # Loop body must still reference the hoisted definition rather than cloning the constant inside the loop.
    assert [i.op for i in loop.ins] == [O.add]
    assert loop.ins[0].arg[1] == val
