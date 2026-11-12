"""
Where the optimizing tier inlines refcount fast paths (docs/56): everywhere by default; with
codegen.INLINE_REFCOUNTS_SMALL set, throughout a small function, and in a larger one only in the blocks of its loops
that are not cold - a call into C everywhere else. The policy at the MIR level (a close in a straight block, in a
loop block, in a loop's cold arm), the lowering's marking of loop blocks, the three policies' code sizes for one
function, and the tier under the default and under a size.
"""
import dis
import sys

import pytest

from ...baseline import codegen as codegen_mod
from ...baseline.codegen import codegen
from ...mir.nodes import Call
from ...mir.nodes import Const
from ...mir.nodes import Load
from ...mir.nodes import Ty
from ...testing import drive_to_optimized
from ...testing import jit_session
from ...testing import native_backend
from ...testing import wait_jit_idle
from ..builder import FrameFunctionBuilder
from ..pipeline import legalize


##


_SYMS = {name: 0x1000 + i * 16 for i, name in enumerate((
    'Py_IncRef', 'Py_DecRef', 'paal_sr_dup', 'paal_sr_new', 'paal_sr_close', 'paal_sr_as_object_steal',
    'paal_try_incref_compare', 'paal_try_incref_compare_strong',
))}


def _three_closes():  # noqa: ANN202
    # a close of a stackref of unknown tag in a straight block, in a loop's block, and in that loop's cold arm
    b = FrameFunctionBuilder('t')
    b.block('start')
    lp = b.localsplus()
    b.sr_close(b.load(b.add(lp, 8), ty=Ty.L))
    b.jmp('body')
    b.in_loop = True
    b.block('body')
    b.sr_close(b.load(b.add(lp, 16), ty=Ty.L))
    b.jnz(b.load(b.add(lp, 32), ty=Ty.L), 'body', 'arm')
    b.block('arm', cold=True)
    b.sr_close(b.load(b.add(lp, 24), ty=Ty.L))
    b.jmp('out')
    b.in_loop = False
    b.block('out')
    b.ret(b.copy(0))
    return b.fn


def _close_calls(fn) -> int:  # noqa: ANN001
    return sum(
        isinstance(i, Call) and i.fn == Const(_SYMS['paal_sr_close'])
        for blk in fn.blocks for i in blk.insts)


def _count_loads(fn) -> int:  # noqa: ANN001
    return sum(isinstance(i, Load) for blk in fn.blocks for i in blk.insts)


def test_the_policy_at_each_kind_of_block() -> None:
    everywhere = legalize(_three_closes(), _SYMS, inline_refcounts=True)
    nowhere = legalize(_three_closes(), _SYMS, inline_refcounts=False)
    loops = legalize(_three_closes(), _SYMS, inline_refcounts='loops')
    assert _close_calls(everywhere) == 0
    assert _close_calls(nowhere) == 3
    assert _close_calls(loops) == 2              # the straight block's and the cold arm's; the loop block's is inline

    # the inline close is the loop block's: its expansion's blocks are loop blocks, and the count is read there
    by_label = {blk.label: blk for blk in loops.blocks}
    assert by_label['body'].loop and not by_label['start'].loop and not by_label['out'].loop
    assert by_label['arm'].loop and by_label['arm'].cold
    grown = [blk for blk in loops.blocks if blk.label not in ('start', 'body', 'arm', 'out')]
    assert grown and all(blk.loop for blk in grown)
    assert _count_loads(nowhere) < _count_loads(loops) < _count_loads(everywhere)
    assert len(nowhere.blocks) < len(loops.blocks) < len(everywhere.blocks)


def _work(items, flag):  # noqa: ANN001, ANN202
    head = items[0]
    label = str(head) if flag else repr(head)
    total = 0
    for it in items:
        total += len(str(it))
    tail = items[-1]
    return label, total, tail


def test_the_lowering_marks_loop_blocks() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    sizes = {}
    for policy in (False, 'loops', True):
        cg = codegen(_work.__code__, refuse_instrumented=False, inline_refcounts=policy)
        sizes[policy] = len(cg.code)
        flags = {blk.loop for blk in cg.mir.blocks}
        assert flags == {True, False}            # the for loop's body, and the code around it
        assert not cg.mir.blocks[0].loop         # the entry
    assert sizes[False] < sizes['loops'] < sizes[True]


_SRC = """
class Item:
    def __init__(self, name, qty):
        self.name = name
        self.qty = qty

def small(item):
    return (item.name, item.qty)

def large(items, flag):
    first = items[0]
    a = first.name
    b = first.qty
    c = (a, b)
    d = [a, b, c]
    e = {'a': a, 'b': b}
    f = str(b) if flag else repr(b)
    g = (a, f, d[0], e['a'])
    h = len(d) + len(e) + len(g)
    k = [first, first, items[-1]]
    m = (k[0].name, k[1].qty, k[2].name)
    n = a if flag else m[0]
    out = []
    for it in items:
        out.append((it.name, it.qty, n))
    p = out[0]
    q = (p[0], p[1], h, m, n, g)
    return q, out
"""


@pytest.mark.parametrize('small', [None, 64])
def test_the_tier_by_default_and_by_size(small: int | None, monkeypatch: pytest.MonkeyPatch) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    assert codegen_mod.INLINE_REFCOUNTS_SMALL is None  # (the default: inline throughout every function)
    monkeypatch.setattr(codegen_mod, 'INLINE_REFCOUNTS_SMALL', small)
    ns: dict = {}
    ref: dict = {}
    exec(compile(_SRC, '<refcount_policy>', 'exec'), ns)  # noqa: S102
    exec(compile(_SRC, '<refcount_policy>', 'exec'), ref)  # noqa: S102
    assert len(list(dis.get_instructions(ns['small']))) <= 64 < len(list(dis.get_instructions(ns['large'])))
    items = [ns['Item'](f'n{i}', 1000 + i) for i in range(5)]
    ritems = [ref['Item'](f'n{i}', 1000 + i) for i in range(5)]
    with jit_session(threshold=1, specialize=True):
        assert drive_to_optimized(ns['small'], items[0]).get('inline_refcounts') is True
        want = True if small is None else 'loops'
        assert drive_to_optimized(ns['large'], items, True).get('inline_refcounts') == want
        for flag in (True, False):
            assert ns['large'](items, flag) == ref['large'](ritems, flag)
        assert ns['small'](items[0]) == ('n0', 1000)

        # the counts of everything the two touch stay put under either policy
        for _ in range(200):
            ns['large'](items, True)
            ns['small'](items[0])
        wait_jit_idle()
        tracked = [*items, *(it.name for it in items), *(it.qty for it in items)]
        before = [sys.getrefcount(o) for o in tracked]
        for i in range(2000):
            ns['large'](items, bool(i & 1))
            ns['small'](items[i % 5])
        assert [sys.getrefcount(o) for o in tracked] == before
