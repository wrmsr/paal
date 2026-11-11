"""
Hot/cold block layout (docs/54): cold blocks render after every hot block, in their own order; every block carries
its own terminator, so the order is layout only.
"""
from ..builder import FunctionBuilder
from ..nodes import Ty
from ..render import layout
from ..render import render_function


def test_cold_blocks_render_last() -> None:
    b = FunctionBuilder('f', ret=Ty.L, params=[])
    b.block('start')
    v = b.copy(1)
    b.jnz(v, 'hit', 'miss')
    b.block('miss', cold=True)
    b.jmp('after')
    b.block('hit')
    b.jmp('after')
    b.block('after')
    b.ret(v)
    fn = b.fn
    assert [blk.label for blk in fn.blocks] == ['start', 'miss', 'hit', 'after']
    assert [blk.label for blk in layout(fn)] == ['start', 'hit', 'after', 'miss']
    text = render_function(fn)
    assert text.index('\n@hit\n') < text.index('\n@after\n') < text.index('\n@miss.cold\n')
    assert 'jnz %t1, @hit, @miss.cold' in text  # (the hint travels as label spelling: the text wall carries it)


def test_marked_labels_are_cold_when_opened() -> None:
    b = FunctionBuilder('g', ret=None, params=[])
    b.block('start')
    b.mark_cold('later')
    b.jmp('later')
    b.block('later')
    assert b.cur_cold
    b.ret()
    assert [blk.cold for blk in b.fn.blocks] == [False, True]
