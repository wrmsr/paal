"""
Plain-MIR peepholes (docs/55): a compare consumed only by its block's branch moves next to it, so the backend
fuses the pair; one with another use, or consumed elsewhere, stays where it is.
"""
from ..builder import FunctionBuilder
from ..nodes import Cmp
from ..nodes import Temp
from ..nodes import Ty
from ..peephole import sink_compares
from ..render import render_function


def _fn():  # noqa: ANN202
    b = FunctionBuilder('f', ret=Ty.L, params=[(Ty.L, 'a'), (Ty.L, 'b')])
    a, bb = Temp('a'), Temp('b')
    b.block('start')
    c = b.cmp('ceql', a, bb, ty=Ty.W)       # only the branch uses it: sinks below the add
    s = b.add(a, 8)
    b.jnz(c, 'yes', 'no')
    b.block('yes')
    kept = b.cmp('ceql', s, bb, ty=Ty.W)    # used by the and as well: stays
    both = b.and_(kept, 1, ty=Ty.W)
    b.jnz(kept, 'no', 'out')
    b.block('no')
    last = b.cmp('cnel', a, 0, ty=Ty.W)     # already last: not moved
    b.jnz(last, 'out', 'out2')
    b.block('out')
    b.ret(s)
    b.block('out2')
    b.ret(a)
    return b.fn, c, kept, both, last


def test_a_compare_sinks_to_its_branch() -> None:
    fn, c, kept, both, last = _fn()
    before = render_function(fn)
    assert sink_compares(fn) == 1
    start, yes, no = fn.blocks[0], fn.blocks[1], fn.blocks[2]
    assert isinstance(start.insts[-1], Cmp) and start.insts[-1].dst == c
    assert [type(i).__name__ for i in start.insts] == ['Add', 'Cmp']
    assert isinstance(yes.insts[0], Cmp) and yes.insts[0].dst == kept  # (two uses: where it was)
    assert isinstance(no.insts[-1], Cmp) and no.insts[-1].dst == last
    after = render_function(fn)
    assert sorted(before.splitlines()) == sorted(after.splitlines())  # the same instructions, one moved
    assert sink_compares(fn) == 0  # (idempotent)
    assert both is not None
