"""
Where inline refcount fast paths are expanded (docs/56, 67): the policy at the MIR level (a close in a straight
block, in a loop block, in a loop's cold arm), the lowering's marking of loop blocks, and how the three policies
expand loop vs straight-line blocks and assemble for amd64 and arm64.
"""
from ... import _rt
from ...bytecode.decoding import decode
from ...codeinfo import CodeInfo
from ...mir.backend import assemble
from ...mir.nodes import Call
from ...mir.nodes import Const
from ...mir.nodes import Load
from ...mir.nodes import Ty
from ...rote.lowering import lower
from ...symbols import SymbolTable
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
    code = _work.__code__
    ci = CodeInfo.from_raw(_rt.get_code_info(code))
    helpers = SymbolTable(_rt.get_helper_addrs())
    decoded = decode(code, refuse_instrumented=False)
    loop_blks: dict[object, int] = {}
    non_loop_blks: dict[object, int] = {}
    loads: dict[object, int] = {}
    sizes: dict[str, dict[object, int]] = {'amd64': {}, 'arm64': {}}
    for policy in (False, 'loops', True):
        ir = lower(decoded, nlocalsplus=ci.nlocalsplus, helpers=helpers, consts=code.co_consts, names=code.co_names)
        mir = legalize(ir, helpers, inline_refcounts=policy)
        flags = {blk.loop for blk in mir.blocks}
        assert flags == {True, False}            # the for loop's body, and the code around it
        assert not mir.blocks[0].loop            # the entry
        loop_blks[policy] = sum(blk.loop for blk in mir.blocks)
        non_loop_blks[policy] = sum(not blk.loop for blk in mir.blocks)
        loads[policy] = _count_loads(mir)
        for arch in sizes:
            sizes[arch][policy] = len(assemble(mir, arch))
    # 'loops' expands only loop blocks (leaving straight-line blocks as calls); True expands both
    assert loop_blks[False] < loop_blks['loops'] == loop_blks[True]
    assert non_loop_blks[False] == non_loop_blks['loops'] < non_loop_blks[True]
    assert loads[False] < loads['loops'] < loads[True]
    # On arm64, moving helper calls out of loop blocks into .cold slow paths can save more register-shuffle edge blocks
    # than the inline fast paths add, so sizes['loops'] may be <= sizes[False]; True always exceeds both.
    for arch in sizes:
        assert sizes[arch][False] < sizes[arch][True], arch
        assert sizes[arch]['loops'] < sizes[arch][True], arch
