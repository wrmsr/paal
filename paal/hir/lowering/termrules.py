"""Compiled terminator and virtual-iterator lowering rules for `Lowerer._block`."""
import typing as ta

from ...cpy.conventions import DEOPT_SENTINEL
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.graphs import Block
from ..ir.graphs import Branch
from ..ir.graphs import Dispatch
from ..ir.graphs import ForIter
from ..ir.graphs import Jump
from ..ir.graphs import Leave
from ..ir.graphs import Raise
from ..ir.graphs import Return
from ..ir.graphs import Send
from ..ir.graphs import Term
from ..ir.graphs import Yield
from ..ir.ops import ConstInt
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTupleIter
from ..ir.states import StackEntry
from ..matching import RuleBuilder
from ..matching import RuleSet
from ..matching import define_matcher
from .ends import raise_varargs
from .ends import reraise
from .ends import send
from .ends import yield_value
from .loops import Step
from .loops import for_iter
from .loops import for_iter_virtual
from .loops import for_iter_virtual_dict
from .loops import for_iter_virtual_range
from .loops import for_iter_virtual_set
from .loops import for_iter_virtual_tuple


if ta.TYPE_CHECKING:
    from .mirlowering import Lowerer


##


_OBJ = object_layout()


class TermLowerCtx:
    __slots__ = ('lo', 'block')

    def __init__(self, lo: Lowerer, block: Block) -> None:
        self.lo = lo
        self.block = block


class VirtualIterLowerCtx:
    __slots__ = ('lo', 'term')

    def __init__(self, lo: Lowerer, term: ForIter) -> None:
        self.lo = lo
        self.term = term


##
# Virtual-iterator `ForIter` lowering rules


def _vi_seq_or_enum(ctx: VirtualIterLowerCtx, vsi: VirtualSeqIter | VirtualEnumIter) -> None:
    lo = ctx.lo
    term = ctx.term
    vi = lo.viter
    lo.note(term.instr)
    is_arr_int = isinstance(vsi, VirtualSeqIter) and vsi.unboxed_int
    for_iter_virtual(
        lo,
        vsi.kind,
        lo.obj(vsi.args[0]),
        vi.idx[vsi],
        lo.stack_slot(term.instr.stack_depth),
        lo.label(term.body),
        lo.label(term.exhausted),
        enum_idx_home=vi.enum_idx_home if isinstance(vsi, VirtualEnumIter) else None,
        reverse=isinstance(vsi, VirtualSeqIter) and vsi.reverse,
        end_home=vi.end.get(vsi) if isinstance(vsi, VirtualSeqIter) else None,
        range_idx_home=vi.range_idx_home if is_arr_int else None,
        leave_lbl=lo.leave(term.state) if is_arr_int else None,
    )


def _vi_tuple(ctx: VirtualIterLowerCtx, vti: VirtualTupleIter) -> None:
    lo = ctx.lo
    term = ctx.term
    lo.note(term.instr)
    for_iter_virtual_tuple(
        lo,
        [lo.val(a) for a in vti.args],
        lo.viter.idx[vti],
        lo.stack_slot(term.instr.stack_depth),
        lo.label(term.body),
        lo.label(term.exhausted),
        reverse=vti.reverse,
    )


def _vi_range(ctx: VirtualIterLowerCtx, vri: VirtualRangeIter) -> None:
    lo = ctx.lo
    term = ctx.term
    vi = lo.viter
    lo.note(term.instr)
    step_val: MirValue = (
        MirConst(vri.args[2].value)
        if isinstance(vri.args[2], ConstInt) else
        lo.b.load(vi.range_step[vri], ty=Ty.L)
    )
    for_iter_virtual_range(
        lo,
        vi.range_cur[vri],
        vi.range_rem[vri],
        step_val,
        check.not_none(vi.range_idx_home),
        lo.label(term.body),
        lo.label(term.exhausted),
    )


def _vi_dict(ctx: VirtualIterLowerCtx, vdi: VirtualDictIter) -> None:
    lo = ctx.lo
    term = ctx.term
    vi = lo.viter
    lo.note(term.instr)
    for_iter_virtual_dict(
        lo,
        vdi.mode,
        lo.obj(vdi.args[0]),
        vi.dict_pos[vdi],
        vi.dict_used[vdi],
        vi.dict_rem[vdi],
        lo.stack_slot(term.instr.stack_depth),
        vi.dict_val_home if vdi.mode == 2 else None,
        lo.label(term.body),
        lo.label(term.exhausted),
        lo.leave(term.state),
        frozen=vdi.frozen,
    )


def _vi_set(ctx: VirtualIterLowerCtx, vsi_s: VirtualSetIter) -> None:
    lo = ctx.lo
    term = ctx.term
    vi = lo.viter
    lo.note(term.instr)
    for_iter_virtual_set(
        lo,
        lo.obj(vsi_s.args[0]),
        vi.set_pos[vsi_s],
        vi.set_used[vsi_s],
        vi.set_rem[vsi_s],
        lo.stack_slot(term.instr.stack_depth),
        lo.label(term.body),
        lo.label(term.exhausted),
        lo.leave(term.state),
        frozen=vsi_s.frozen,
    )


def _viter_lower_rules() -> RuleSet[VirtualIterLowerCtx, None]:
    rb: RuleBuilder[VirtualIterLowerCtx, None] = RuleBuilder(name='lower_viter_for_iter')
    rb.dispatch((VirtualSeqIter, VirtualEnumIter), _vi_seq_or_enum)
    rb.dispatch(VirtualTupleIter, _vi_tuple)
    rb.dispatch(VirtualRangeIter, _vi_range)
    rb.dispatch(VirtualDictIter, _vi_dict)
    rb.dispatch(VirtualSetIter, _vi_set)
    return rb.build()


default_viter_lower_matcher = define_matcher(
    _viter_lower_rules,
    module=__name__,
    aot_module=f'{__package__}._matchers_viterlower',
)


##
# Block terminator lowering rules


def _t_jump(ctx: TermLowerCtx, term: Jump) -> None:
    ctx.lo.emit_jump(ctx.block, term.target)


def _t_branch(ctx: TermLowerCtx, term: Branch) -> None:
    lo = ctx.lo
    lo.b.jnz(lo.val(term.cond), lo.label(term.then), lo.label(term.orelse))


def _t_return(ctx: TermLowerCtx, term: Return) -> None:
    ctx.lo.emit_return(term)


def _t_leave(ctx: TermLowerCtx, term: Leave) -> None:
    lo = ctx.lo
    lo.b.jmp(lo.leave(term.state))


def _t_dispatch(ctx: TermLowerCtx, term: Dispatch) -> None:
    lo = ctx.lo
    b = lo.b
    if not term.resumes:
        b.jmp(lo.label(term.start))
        return

    ip = b.load(b.add(b.frame, _OBJ.frame_instr_ptr_offset), ty=Ty.L)
    at = b.sub(ip, b.bytecode)
    ways = [*((r.offset, r.block) for r in term.resumes), (term.start_offset, term.start)]
    if term.start_offset > 0:
        ways.append((0, term.start))
    for offset, target in ways:
        other = lo.cont()
        b.jnz(b.cmp('ceql', at, offset, ty=Ty.W), lo.label(target), other)
        b.block(other)

    b.ret(DEOPT_SENTINEL)


def _t_raise(ctx: TermLowerCtx, term: Raise) -> None:
    lo = ctx.lo
    if lo.frameless is not None:
        lo.frameless.emit_resume_exit(term.state, offset=term.instr.offset)
        return

    lo.sync(term.state)
    lo.note(term.instr)
    if term.instr.opinfo.control == 'reraise':
        reraise(lo, term.instr, term.state)
    else:
        raise_varargs(lo, term.instr, term.state)


def _t_yield(ctx: TermLowerCtx, term: Yield) -> None:
    lo = ctx.lo
    lo.sync(term.state)
    lo.note(term.instr)
    yield_value(lo, term.instr, term.state)


def _t_send(ctx: TermLowerCtx, term: Send) -> None:
    lo = ctx.lo
    lo.sync(term.state)
    lo.note(term.instr)
    send(lo, term.instr, term.state, lo.label(term.finished), lo.label(term.yielded))


def _t_for_iter(ctx: TermLowerCtx, term: ForIter) -> None:
    lo = ctx.lo
    if term.state.callee is not None:
        lo.resuming.for_iter_callee(term, lo)
        return

    if len(term.state.stack) >= 2:
        viter = term.state.stack[-2].value
        vfn = default_viter_lower_matcher().table.get(type(viter))
        if vfn is not None:
            vfn(VirtualIterLowerCtx(lo, term), viter)
            return

    made: list[tuple[int, StackEntry, MirValue]] = []
    lo.begin_virt_cache()
    try:
        lo.sync(term.state, made_out=made, close_limit=max(0, len(term.state.stack) - 2))
    finally:
        lo.end_virt_cache()
    lo.note(term.instr)
    exhausted, body = lo.label(term.exhausted), lo.label(term.body)
    ex_target, body_target = (lo.cont(), lo.cont()) if made else (exhausted, body)
    state = term.state

    def flush() -> None:
        lo.flush(state)

    for_iter(lo, Step(
        instr=term.instr,
        depth=term.instr.stack_depth,
        exhausted=ex_target,
        body=body_target,
        exhausted_at=term.exhausted_at,
        body_at=term.body_at,
        kind=term.kind,
        raised=lo.raised(term.instr, state),
        flush=None if lo.graph.observed else flush,
        state=state,
    ))
    if made:
        b = lo.b
        for tramp_lbl, dst_lbl in ((body_target, body), (ex_target, exhausted)):
            b.block(tramp_lbl)
            for slot, _, form in made:
                b.store(b.sr_null(), lo.slot(slot), ty=Ty.L)
                b.sr_close(form)
            b.jmp(dst_lbl)


def _t_default(ctx: TermLowerCtx, term: Term) -> None:
    raise TypeError(term)


def _term_lower_rules() -> RuleSet[TermLowerCtx, None]:
    rb: RuleBuilder[TermLowerCtx, None] = RuleBuilder(name='lower_terms', infallible=True)
    rb.dispatch(Jump, _t_jump)
    rb.dispatch(Branch, _t_branch)
    rb.dispatch(Return, _t_return)
    rb.dispatch(Leave, _t_leave)
    rb.dispatch(Dispatch, _t_dispatch)
    rb.dispatch(Raise, _t_raise)
    rb.dispatch(Yield, _t_yield)
    rb.dispatch(Send, _t_send)
    rb.dispatch(ForIter, _t_for_iter)
    rb.on_default()(_t_default)
    return rb.build()


default_term_matcher = define_matcher(_term_lower_rules, module=__name__)
