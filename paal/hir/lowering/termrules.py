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
    lo._note(term.instr)  # noqa: SLF001
    is_arr_int = isinstance(vsi, VirtualSeqIter) and vsi.unboxed_int
    for_iter_virtual(
        lo,
        vsi.kind,
        lo.obj(vsi.args[0]),
        lo._viter_idx[vsi],  # noqa: SLF001
        lo.stack_slot(term.instr.stack_depth),
        lo._label(term.body),  # noqa: SLF001
        lo._label(term.exhausted),  # noqa: SLF001
        enum_idx_home=lo._enum_idx_home if isinstance(vsi, VirtualEnumIter) else None,  # noqa: SLF001
        reverse=isinstance(vsi, VirtualSeqIter) and vsi.reverse,
        end_home=lo._viter_end.get(vsi) if isinstance(vsi, VirtualSeqIter) else None,  # noqa: SLF001
        range_idx_home=lo._range_idx_home if is_arr_int else None,  # noqa: SLF001
        leave_lbl=lo.leave(term.state) if is_arr_int else None,
    )


def _vi_tuple(ctx: VirtualIterLowerCtx, vti: VirtualTupleIter) -> None:
    lo = ctx.lo
    term = ctx.term
    lo._note(term.instr)  # noqa: SLF001
    for_iter_virtual_tuple(
        lo,
        [lo.val(a) for a in vti.args],
        lo._viter_idx[vti],  # noqa: SLF001
        lo.stack_slot(term.instr.stack_depth),
        lo._label(term.body),  # noqa: SLF001
        lo._label(term.exhausted),  # noqa: SLF001
        reverse=vti.reverse,
    )


def _vi_range(ctx: VirtualIterLowerCtx, vri: VirtualRangeIter) -> None:
    lo = ctx.lo
    term = ctx.term
    lo._note(term.instr)  # noqa: SLF001
    step_val: MirValue = (
        MirConst(vri.args[2].value)
        if isinstance(vri.args[2], ConstInt) else
        lo.b.load(lo._vrange_step[vri], ty=Ty.L)  # noqa: SLF001
    )
    for_iter_virtual_range(
        lo,
        lo._vrange_cur[vri],  # noqa: SLF001
        lo._vrange_rem[vri],  # noqa: SLF001
        step_val,
        check.not_none(lo._range_idx_home),  # noqa: SLF001
        lo._label(term.body),  # noqa: SLF001
        lo._label(term.exhausted),  # noqa: SLF001
    )


def _vi_dict(ctx: VirtualIterLowerCtx, vdi: VirtualDictIter) -> None:
    lo = ctx.lo
    term = ctx.term
    lo._note(term.instr)  # noqa: SLF001
    for_iter_virtual_dict(
        lo,
        vdi.mode,
        lo.obj(vdi.args[0]),
        lo._vdict_pos[vdi],  # noqa: SLF001
        lo._vdict_used[vdi],  # noqa: SLF001
        lo._vdict_rem[vdi],  # noqa: SLF001
        lo.stack_slot(term.instr.stack_depth),
        lo._dict_val_home if vdi.mode == 2 else None,  # noqa: SLF001
        lo._label(term.body),  # noqa: SLF001
        lo._label(term.exhausted),  # noqa: SLF001
        lo.leave(term.state),
        frozen=vdi.frozen,
    )


def _vi_set(ctx: VirtualIterLowerCtx, vsi_s: VirtualSetIter) -> None:
    lo = ctx.lo
    term = ctx.term
    lo._note(term.instr)  # noqa: SLF001
    for_iter_virtual_set(
        lo,
        lo.obj(vsi_s.args[0]),
        lo._vset_pos[vsi_s],  # noqa: SLF001
        lo._vset_used[vsi_s],  # noqa: SLF001
        lo._vset_rem[vsi_s],  # noqa: SLF001
        lo.stack_slot(term.instr.stack_depth),
        lo._label(term.body),  # noqa: SLF001
        lo._label(term.exhausted),  # noqa: SLF001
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
    ctx.lo._jump(ctx.block, term.target)  # noqa: SLF001


def _t_branch(ctx: TermLowerCtx, term: Branch) -> None:
    lo = ctx.lo
    lo.b.jnz(lo.val(term.cond), lo._label(term.then), lo._label(term.orelse))  # noqa: SLF001


def _t_return(ctx: TermLowerCtx, term: Return) -> None:
    ctx.lo._return(term)  # noqa: SLF001


def _t_leave(ctx: TermLowerCtx, term: Leave) -> None:
    lo = ctx.lo
    lo.b.jmp(lo.leave(term.state))


def _t_dispatch(ctx: TermLowerCtx, term: Dispatch) -> None:
    lo = ctx.lo
    b = lo.b
    if not term.resumes:
        b.jmp(lo._label(term.start))  # noqa: SLF001
        return
    ip = b.load(b.add(b.frame, _OBJ.frame_instr_ptr_offset), ty=Ty.L)
    at = b.sub(ip, b.bytecode)
    ways = [*((r.offset, r.block) for r in term.resumes), (term.start_offset, term.start)]
    if term.start_offset > 0:
        ways.append((0, term.start))
    for offset, target in ways:
        other = lo.cont()
        b.jnz(b.cmp('ceql', at, offset, ty=Ty.W), lo._label(target), other)  # noqa: SLF001
        b.block(other)

    b.ret(DEOPT_SENTINEL)


def _t_raise(ctx: TermLowerCtx, term: Raise) -> None:
    lo = ctx.lo
    if lo._fl is not None:  # noqa: SLF001
        lo._fl.emit_resume_exit(term.state, offset=term.instr.offset)  # noqa: SLF001
        return
    lo._sync(term.state)  # noqa: SLF001
    lo._note(term.instr)  # noqa: SLF001
    if term.instr.opinfo.control == 'reraise':
        reraise(lo, term.instr, term.state)
    else:
        raise_varargs(lo, term.instr, term.state)


def _t_yield(ctx: TermLowerCtx, term: Yield) -> None:
    lo = ctx.lo
    lo._sync(term.state)  # noqa: SLF001
    lo._note(term.instr)  # noqa: SLF001
    yield_value(lo, term.instr, term.state)


def _t_send(ctx: TermLowerCtx, term: Send) -> None:
    lo = ctx.lo
    lo._sync(term.state)  # noqa: SLF001
    lo._note(term.instr)  # noqa: SLF001
    send(lo, term.instr, term.state, lo._label(term.finished), lo._label(term.yielded))  # noqa: SLF001


def _t_for_iter(ctx: TermLowerCtx, term: ForIter) -> None:
    lo = ctx.lo
    if term.state.callee is not None:
        lo._resuming.for_iter_callee(term)  # noqa: SLF001
        return

    if len(term.state.stack) >= 2:
        viter = term.state.stack[-2].value
        vfn = default_viter_lower_matcher().table.get(type(viter))
        if vfn is not None:
            vfn(VirtualIterLowerCtx(lo, term), viter)
            return

    lo._sync(term.state)  # noqa: SLF001
    lo._note(term.instr)  # noqa: SLF001
    exhausted, body = lo._label(term.exhausted), lo._label(term.body)  # noqa: SLF001
    state = term.state

    def flush() -> None:
        lo._flush(state)  # noqa: SLF001

    for_iter(lo, Step(
        instr=term.instr,
        depth=term.instr.stack_depth,
        exhausted=exhausted,
        body=body,
        exhausted_at=term.exhausted_at,
        body_at=term.body_at,
        kind=term.kind,
        raised=lo.raised(term.instr, state),
        flush=None if lo._graph.observed else flush,  # noqa: SLF001
        state=state,
    ))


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
