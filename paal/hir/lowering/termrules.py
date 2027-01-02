"""Compiled terminator and virtual-iterator lowering rules for `Lowerer._block`."""
import array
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
from ..ir.ops import VirtualZipIter
from ..ir.ops import is_raw_float_list_val
from ..ir.ops import is_raw_int_list_val
from ..ir.states import StackEntry
from ..matching import RuleBuilder
from ..matching import RuleSet
from ..matching import define_matcher
from .loops import Step


if ta.TYPE_CHECKING:
    from .context import LowerRuleCtx


##


_OBJ = object_layout()


class TermLowerCtx:
    __slots__ = ('lo', 'block')

    def __init__(self, lo: LowerRuleCtx, block: Block) -> None:
        self.lo = lo
        self.block = block


class VirtualIterLowerCtx:
    __slots__ = ('lo', 'term')

    def __init__(self, lo: LowerRuleCtx, term: ForIter) -> None:
        self.lo = lo
        self.term = term


##
# Virtual-iterator `ForIter` lowering rules


def _vi_seq_or_enum(ctx: VirtualIterLowerCtx, vsi: VirtualSeqIter | VirtualEnumIter) -> None:
    lo = ctx.lo
    mir = lo.mir
    term = ctx.term
    vi = mir.viter
    mir.note(term.instr)
    is_raw_list = isinstance(vsi, VirtualSeqIter) and is_raw_int_list_val(vsi.args[0])
    raw_is_float: bool | None = is_raw_float_list_val(vsi.args[0]) if is_raw_list else None
    is_arr_int = isinstance(vsi, VirtualSeqIter) and vsi.unboxed_int and vsi.kind is array.array
    is_arr_flt = isinstance(vsi, VirtualSeqIter) and vsi.unboxed_float and vsi.kind is array.array
    is_bytes_int = isinstance(vsi, VirtualSeqIter) and vsi.unboxed_int and vsi.kind is bytes
    need_leave = is_arr_int or is_arr_flt or (
        not is_raw_list and lo.locks.has_raw_locks and (vsi.kind is list or vsi.kind is None)
    )
    lo.loops.for_iter_virtual(
        vsi.kind,
        mir.val(vsi.args[0]) if is_raw_list else mir.obj(vsi.args[0]),
        vi.idx[vsi],
        lo.addr.stack_slot(term.instr.stack_depth),
        mir.label(term.body),
        mir.label(term.exhausted),
        enum_idx_home=vi.enum_idx_home if isinstance(vsi, VirtualEnumIter) else None,
        reverse=isinstance(vsi, VirtualSeqIter) and vsi.reverse,
        end_home=vi.end.get(vsi) if isinstance(vsi, VirtualSeqIter) else None,
        range_idx_home=vi.range_idx_home if (is_arr_int or is_bytes_int or raw_is_float is False) else None,
        float_iter_home=vi.float_iter_home if (is_arr_flt or raw_is_float is True) else None,
        raw_list_is_float=raw_is_float,
        leave_lbl=lo.guards.leave(term.state) if need_leave else None,
    )


def _vi_tuple(ctx: VirtualIterLowerCtx, vti: VirtualTupleIter) -> None:
    lo = ctx.lo
    mir = lo.mir
    term = ctx.term
    mir.note(term.instr)
    lo.loops.for_iter_virtual_tuple(
        [mir.val(a) for a in vti.args],
        mir.viter.idx[vti],
        lo.addr.stack_slot(term.instr.stack_depth),
        mir.label(term.body),
        mir.label(term.exhausted),
        reverse=vti.reverse,
    )


def _vi_range(ctx: VirtualIterLowerCtx, vri: VirtualRangeIter) -> None:
    lo = ctx.lo
    mir = lo.mir
    term = ctx.term
    vi = mir.viter
    mir.note(term.instr)
    step_val: MirValue = (
        MirConst(vri.args[2].value)
        if isinstance(vri.args[2], ConstInt) else
        mir.b.load(vi.range_step[vri], ty=Ty.L)
    )
    lo.loops.for_iter_virtual_range(
        vi.range_cur[vri],
        vi.range_rem[vri],
        step_val,
        check.not_none(vi.range_idx_home),
        mir.label(term.body),
        mir.label(term.exhausted),
    )


def _vi_dict(ctx: VirtualIterLowerCtx, vdi: VirtualDictIter) -> None:
    lo = ctx.lo
    mir = lo.mir
    term = ctx.term
    vi = mir.viter
    mir.note(term.instr)
    next_slot = (
        check.not_none(vi.dict_val_home)
        if term.viter is not None else
        lo.addr.stack_slot(term.instr.stack_depth)
    )
    lo.loops.for_iter_virtual_dict(
        vdi.mode,
        mir.obj(vdi.args[0]),
        vi.dict_pos[vdi],
        vi.dict_used[vdi],
        vi.dict_rem[vdi],
        next_slot,
        vi.dict_val_home if (term.viter is None and vdi.mode == 2) else None,
        mir.label(term.body),
        mir.label(term.exhausted),
        lo.guards.leave(term.state),
        frozen=vdi.frozen,
    )


def _vi_set(ctx: VirtualIterLowerCtx, vsi_s: VirtualSetIter) -> None:
    lo = ctx.lo
    mir = lo.mir
    term = ctx.term
    vi = mir.viter
    mir.note(term.instr)
    lo.loops.for_iter_virtual_set(
        mir.obj(vsi_s.args[0]),
        vi.set_pos[vsi_s],
        vi.set_used[vsi_s],
        vi.set_rem[vsi_s],
        lo.addr.stack_slot(term.instr.stack_depth),
        mir.label(term.body),
        mir.label(term.exhausted),
        lo.guards.leave(term.state),
        frozen=vsi_s.frozen,
    )


def _vi_zip(ctx: VirtualIterLowerCtx, vzi: VirtualZipIter) -> None:
    lo = ctx.lo
    mir = lo.mir
    term = ctx.term
    vi = mir.viter
    mir.note(term.instr)
    need_raw_leave = lo.locks.has_raw_locks and any(
        (k is list or k is None) and not is_raw_int_list_val(a)
        for k, a in zip(vzi.kinds, vzi.args)
    )
    need_kind_leave = any(k is range or k is array.array for k in vzi.kinds)
    leave_lbl = lo.guards.leave(term.state) if (need_raw_leave or need_kind_leave or vzi.strict) else None
    range_homes = [vi.zip_range.get((vzi, j)) for j in range(len(vzi.args))]
    lo.loops.for_iter_virtual_zip(
        vzi.kinds,
        vzi.args,
        vzi.unboxed_reps,
        range_homes,
        vi.idx[vzi],
        lo.addr.stack_slot(term.instr.stack_depth),
        vi.zip_val_homes[:len(vzi.args)],
        mir.label(term.body),
        mir.label(term.exhausted),
        strict=vzi.strict,
        has_raw_locks=lo.locks.has_raw_locks,
        leave_lbl=leave_lbl,
    )


def _viter_lower_rules() -> RuleSet[VirtualIterLowerCtx, None]:
    rb: RuleBuilder[VirtualIterLowerCtx, None] = RuleBuilder(name='lower_viter_for_iter')
    rb.dispatch((VirtualSeqIter, VirtualEnumIter), _vi_seq_or_enum)
    rb.dispatch(VirtualTupleIter, _vi_tuple)
    rb.dispatch(VirtualZipIter, _vi_zip)
    rb.dispatch(VirtualRangeIter, _vi_range)
    rb.dispatch(VirtualDictIter, _vi_dict)
    rb.dispatch(VirtualSetIter, _vi_set)
    return rb.build()


default_viter_lower_matcher = define_matcher(
    _viter_lower_rules,
    module=__name__,
    pregen_module=f'{__package__}._matchers_viterlower',
)


##
# Block terminator lowering rules


def _t_jump(ctx: TermLowerCtx, term: Jump) -> None:
    ctx.lo.emit_jump(ctx.block, term.target)


def _t_branch(ctx: TermLowerCtx, term: Branch) -> None:
    mir = ctx.lo.mir
    mir.b.jnz(mir.val(term.cond), mir.label(term.then), mir.label(term.orelse))


def _t_return(ctx: TermLowerCtx, term: Return) -> None:
    ctx.lo.emit_return(term)


def _t_leave(ctx: TermLowerCtx, term: Leave) -> None:
    ctx.lo.mir.b.jmp(ctx.lo.guards.leave(term.state))


def _t_dispatch(ctx: TermLowerCtx, term: Dispatch) -> None:
    mir = ctx.lo.mir
    b = mir.b
    if not term.resumes:
        b.jmp(mir.label(term.start))
        return

    ip = b.load(b.add(b.frame, _OBJ.frame_instr_ptr_offset), ty=Ty.L)
    at = b.sub(ip, b.bytecode)
    ways = [*((r.offset, r.block) for r in term.resumes), (term.start_offset, term.start)]
    if term.start_offset > 0:
        ways.append((0, term.start))
    for offset, target in ways:
        other = mir.cont()
        b.jnz(b.cmp('ceql', at, offset, ty=Ty.W), mir.label(target), other)
        b.block(other)

    b.ret(DEOPT_SENTINEL)


def _t_raise(ctx: TermLowerCtx, term: Raise) -> None:
    lo = ctx.lo
    if (fl := lo.callouts.frameless) is not None:
        fl.emit_resume_exit(term.state, offset=term.instr.offset)
        return

    lo.frames.sync(term.state)
    lo.mir.note(term.instr)
    if term.instr.opinfo.control == 'reraise':
        lo.ends.reraise(term.instr, term.state)
    else:
        lo.ends.raise_varargs(term.instr, term.state)


def _t_yield(ctx: TermLowerCtx, term: Yield) -> None:
    lo = ctx.lo
    lo.frames.sync(term.state)
    lo.mir.note(term.instr)
    lo.ends.yield_value(term.instr, term.state)


def _t_send(ctx: TermLowerCtx, term: Send) -> None:
    lo = ctx.lo
    mir = lo.mir
    lo.frames.sync(term.state)
    mir.note(term.instr)
    lo.ends.send(term.instr, term.state, mir.label(term.finished), mir.label(term.yielded))


def _t_for_iter(ctx: TermLowerCtx, term: ForIter) -> None:
    lo = ctx.lo
    mir = lo.mir
    if term.state.callee is not None:
        lo.resuming.for_iter_callee(term, guards=lo.guards)
        return

    if term.viter is not None:
        vfn = default_viter_lower_matcher().table.get(type(term.viter))
        if vfn is not None:
            vfn(VirtualIterLowerCtx(lo, term), term.viter)
            return

    if len(term.state.stack) >= 2:
        viter = term.state.stack[-2].value
        vfn = default_viter_lower_matcher().table.get(type(viter))
        if vfn is not None:
            vfn(VirtualIterLowerCtx(lo, term), viter)
            return

    made: list[tuple[int, StackEntry, MirValue]] = []
    lo.mat.begin_virt_cache()
    try:
        lo.frames.sync(term.state, made_out=made, close_limit=max(0, len(term.state.stack) - 2))
    finally:
        lo.mat.end_virt_cache()
    mir.note(term.instr)
    exhausted, body = mir.label(term.exhausted), mir.label(term.body)
    ex_target, body_target = (mir.cont(), mir.cont()) if made else (exhausted, body)
    state = term.state

    def flush() -> None:
        lo.frames.flush(state)

    lo.loops.for_iter(Step(
        instr=term.instr,
        depth=term.instr.stack_depth,
        exhausted=ex_target,
        body=body_target,
        exhausted_at=term.exhausted_at,
        body_at=term.body_at,
        kind=term.kind,
        raised=lo.exc.raised(term.instr, state),
        flush=None if mir.graph.observed else flush,
        state=state,
    ))
    if made:
        b = mir.b
        for tramp_lbl, dst_lbl in ((body_target, body), (ex_target, exhausted)):
            b.block(tramp_lbl)
            for slot, _, form in made:
                b.store(b.sr_null(), lo.addr.slot(slot), ty=Ty.L)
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
