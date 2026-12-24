"""CFG ordering, block pattern recognizers, and block/terminator lifting."""
import typing as ta

from .... import _rt
from ....bytecode.decoding import Block as DecodedBlock
from ....bytecode.decoding import DecodedInstr
from ....sites.handlers import HandlerLandingInfo
from ....utils import check
from ...ir.graphs import Block
from ...ir.graphs import Branch
from ...ir.graphs import ForIter
from ...ir.graphs import Jump
from ...ir.graphs import Leave
from ...ir.graphs import Raise
from ...ir.graphs import ResumePoint
from ...ir.graphs import Return
from ...ir.graphs import Send
from ...ir.graphs import Term
from ...ir.graphs import Yield
from ...ir.ops import BackEdge
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import IsNone
from ...ir.ops import IsTrue
from ...ir.ops import LoadStack
from ...ir.reps import Rep
from ...ir.states import FrameState
from ...ir.values import Phi
from ...ir.values import Value
from ...matching import CompiledMatcher
from ...profiling.recording import Recorder
from ..errors import HirUnsupportedError
from ..inlining.common import LiftInstrFn
from ..tracking import NO_FINALIZER
from ..tracking import UNBOUND
from ..tracking import Entry
from ..tracking import State
from ..tracking import TypeFact
from .constants import _CODEUNIT
from .constants import _COMMON_CONSTANTS
from .constants import _ITER_ELEM_TYPES
from .constants import _VIRTUAL_CONTAINER_OPS
from .constants import _VIRTUAL_STACK_OPS
from .controlrules import default_control_matcher


if ta.TYPE_CHECKING:
    from ..inlining.core import Splicer
    from .context import LiftContext
    from .joins import JoinAndLoopLifter


##


class ControlLifter:
    """Layer-7 collaborator handling CFG traversal, block pattern fusion, and block terminators."""

    def __init__(
            self,
            ctx: LiftContext,
            joins: JoinAndLoopLifter,
            splicer: Splicer,
            recorder: Recorder | None,
            *,
            control_matcher: CompiledMatcher | None = None,
    ) -> None:
        super().__init__()

        self._ctx = ctx
        self._joins = joins
        self._splicer = splicer
        self._recorder = recorder
        matcher = control_matcher if control_matcher is not None else default_control_matcher()
        self._control_matcher = matcher
        self._control_table = matcher.table
        self._control_fallback = matcher.fallback

    # CFG ordering

    def order(self) -> list[DecodedBlock]:
        """The blocks reached from the entry - handlers too, from what they protect - in reverse postorder."""

        ctx = self._ctx
        entry = ctx.by_label[ctx.decoded.entry_label]
        seen = {entry.label}
        post: list[DecodedBlock] = []
        stack: list[tuple[DecodedBlock, int]] = [(entry, 0)]
        ways = {b.label: ctx.block_ways(b) for b in ctx.decoded.blocks}
        while stack:
            block, i = stack.pop()
            if i < len(ways[block.label]):
                stack.append((block, i + 1))
                nxt = ctx.by_label[ways[block.label][i]]
                if nxt.label not in seen:
                    seen.add(nxt.label)
                    stack.append((nxt, 0))
            else:
                post.append(block)

        post.reverse()
        return post

    # block pattern recognizers & lifting

    def await_target(self, block: DecodedBlock) -> str | None:
        """
        Recognize an immediate `await <call>` tail (`CALL`/`CALL_KW`, `GET_AWAITABLE`, `PUSH_NULL`,
        `LOAD_COMMON_CONSTANT None` / `LOAD_CONST None` -> `SEND(end, yield)` -> `YIELD_VALUE 1` ->
        `JUMP_BACKWARD_NO_INTERRUPT(send)` with `end` starting at `END_SEND`).
        """

        ctx = self._ctx
        if ctx.inline is not None or ctx.is_recording or ctx.observed:
            return None
        instrs = block.instrs
        if len(instrs) < 4 or len(block.successors) != 1 or instrs[-1].opinfo.control != 'next':
            return None

        call_ins, await_ins, null_ins, none_ins = instrs[-4], instrs[-3], instrs[-2], instrs[-1]
        none_ok = (
            (none_ins.opinfo.name == 'LOAD_COMMON_CONSTANT' and _COMMON_CONSTANTS[none_ins.oparg] is None) or
            (none_ins.opinfo.name == 'LOAD_CONST' and ctx.code.co_consts[none_ins.oparg] is None)
        )
        if (
                call_ins.opinfo.name not in ('CALL', 'CALL_KW') or
                await_ins.opinfo.name != 'GET_AWAITABLE' or
                await_ins.oparg not in (0, 1, 2) or
                null_ins.opinfo.name != 'PUSH_NULL' or
                not none_ok
        ):
            return None

        send_lbl = block.successors[0]
        send_blk = ctx.by_label.get(send_lbl)
        if (
                send_blk is None or
                len(send_blk.instrs) != 1 or
                send_blk.instrs[0].opinfo.name != 'SEND' or
                len(send_blk.successors) != 2 or
                ctx.cut(send_blk) is not None
        ):
            return None

        end_lbl, yield_lbl = send_blk.successors
        end_blk = ctx.by_label.get(end_lbl)
        yield_blk = ctx.by_label.get(yield_lbl)
        if (
                end_blk is None or
                not end_blk.instrs or
                end_blk.instrs[0].opinfo.name != 'END_SEND' or
                yield_blk is None or
                len(yield_blk.instrs) != 1 or
                yield_blk.instrs[0].opinfo.name != 'YIELD_VALUE' or
                yield_blk.instrs[0].oparg != 1 or
                len(yield_blk.successors) != 1
        ):
            return None

        res_blk = ctx.by_label.get(yield_blk.successors[0])
        if (
                res_blk is None or
                not res_blk.instrs or
                res_blk.instrs[-1].opinfo.name != 'JUMP_BACKWARD_NO_INTERRUPT' or
                res_blk.successors != (send_lbl,)
        ):
            return None

        if ctx.preds.get(send_lbl, 0) != 2:
            return None
        return end_lbl

    def any_all_genexpr_target(self, block: DecodedBlock) -> tuple[object, str, str] | None:
        """
        Recognize CPython 3.15's bytecode-inlined `any(<genexpr>)` / `all(<genexpr>)` loop immediately following
        `CALL 0; PUSH_NULL` at the end of `block`.
        """

        ctx = self._ctx
        if ctx.inline is not None or ctx.is_recording or ctx.observed:
            return None
        if (
                len(block.instrs) < 2 or
                block.instrs[-2].opinfo.name != 'CALL' or
                block.instrs[-2].oparg != 0 or
                block.instrs[-1].opinfo.name != 'PUSH_NULL'
        ):
            return None
        if len(block.successors) != 1 or block.instrs[-1].opinfo.control != 'next':
            return None

        for_lbl = block.successors[0]
        if ctx.preds.get(for_lbl, 0) != 2:
            return None
        for_blk = ctx.by_label.get(for_lbl)
        if (
                for_blk is None or
                len(for_blk.instrs) != 1 or
                for_blk.instrs[0].opinfo.name != 'FOR_ITER' or
                len(for_blk.successors) != 2 or
                ctx.cut(for_blk) is not None
        ):
            return None

        ex_lbl, body_lbl = for_blk.successors
        body_blk = ctx.by_label.get(body_lbl)
        if (
                body_blk is None or
                len(body_blk.instrs) != 2 or
                body_blk.instrs[0].opinfo.name != 'TO_BOOL' or
                body_blk.instrs[1].opinfo.name not in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE') or
                len(body_blk.successors) != 2
        ):
            return None

        short_lbl, back_lbl = body_blk.successors
        back_blk = ctx.by_label.get(back_lbl)
        if (
                back_blk is None or
                len(back_blk.instrs) != 1 or
                back_blk.instrs[0].opinfo.name != 'JUMP_BACKWARD' or
                back_blk.successors != (for_lbl,)
        ):
            return None

        reducer: object = any if body_blk.instrs[1].opinfo.name == 'POP_JUMP_IF_TRUE' else all
        return reducer, ex_lbl, short_lbl

    def block(self, block: DecodedBlock, lift_instr: LiftInstrFn) -> None:
        ctx = self._ctx
        if block.label not in ctx.joins and block.label not in ctx.entry_states:
            return
        target = ctx.blocks[block.label]
        ctx.cur = target
        ctx.state = st = (
            self._joins.open_join(block)
            if block.label in ctx.joins else
            ctx.entry_states.pop(block.label)
        )
        if len(st.stack) != block.entry_depth:
            raise HirUnsupportedError(
                'stack',
                f'{block.label} entered {len(st.stack)} deep, expected {block.entry_depth}',
            )

        cut = ctx.cut(block)
        if cut is not None:
            for instr in block.instrs[:cut]:
                lift_instr(instr)
            ctx.materialize_locals()
            ctx.materialize_stack()
            ctx.cur.term = Leave(state=ctx.frame_state(block.instrs[cut]))
            return

        if (end_lbl := self.await_target(block)) is not None:
            self._lift_await_block(block, end_lbl, lift_instr)
            return

        if (aa_info := self.any_all_genexpr_target(block)) is not None:
            self._lift_any_all_block(block, aa_info, lift_instr)
            return

        last = block.instrs[-1]
        control = last.opinfo.control
        instrs_body = block.instrs if (control == 'next' and self._recorder is None) else block.instrs[:-1]
        idx_i = 0
        while idx_i < len(instrs_body):
            ins = instrs_body[idx_i]
            if (
                    ctx.inline is None and
                    self._recorder is None and
                    ins.opinfo.name == 'CALL' and
                    ins.oparg == 0 and
                    idx_i + 1 < len(instrs_body) and
                    instrs_body[idx_i + 1].opinfo.name == 'CALL' and
                    instrs_body[idx_i + 1].oparg == 1 and
                    self._splicer.try_fuse_genexpr(ins, instrs_body[idx_i + 1], lift_instr=lift_instr)
            ):
                idx_i += 2
                continue

            lift_instr(ins)
            idx_i += 1

        if control != 'next' and self._recorder is not None:
            self._recorder.before(last)

        fn = self._control_table.get(control)
        if fn is None:
            fn = self._control_fallback
        ctx.cur.term = check.not_none(check.not_none(fn)((self, block, lift_instr), last))

    def _lift_await_block(self, block: DecodedBlock, end_lbl: str, lift_instr: LiftInstrFn) -> None:
        ctx = self._ctx
        for instr in block.instrs[:-4]:
            lift_instr(instr)
        ctx.await_end = ctx.by_label[end_lbl].instrs[0]
        ctx.await_done = False
        try:
            lift_instr(block.instrs[-4])
        finally:
            ctx.await_end = None

        if ctx.await_done:
            ctx.await_done = False
            ctx.cur.term = Jump(
                target=self._joins.edge(ctx.cur, end_lbl, ctx.state, two_way=False),
            )
            return

        lift_instr(block.instrs[-3])
        lift_instr(block.instrs[-2])
        lift_instr(block.instrs[-1])
        ctx.cur.term = Jump(
            target=self._joins.edge(ctx.cur, block.successors[0], ctx.state, two_way=False),
        )

    def _lift_any_all_block(
            self,
            block: DecodedBlock,
            aa_info: tuple[object, str, str],
            lift_instr: LiftInstrFn,
    ) -> None:
        ctx = self._ctx
        for ins in block.instrs[:-2]:
            lift_instr(ins)
        aa_reducer, aa_ex_lbl, aa_short_lbl = aa_info
        if self._splicer.try_fuse_any_all_genexpr(
                block.instrs[-2],
                aa_reducer,
                aa_ex_lbl,
                aa_short_lbl,
                lift_instr=lift_instr,
        ):
            return
        lift_instr(block.instrs[-2])
        lift_instr(block.instrs[-1])
        ctx.cur.term = Jump(
            target=self._joins.edge(ctx.cur, block.successors[0], ctx.state, two_way=False),
        )

    # control-rule terminator handlers

    def term_next(self, block: DecodedBlock, last: DecodedInstr, lift_instr: LiftInstrFn) -> Term:
        ctx = self._ctx
        if self._recorder is not None:
            lift_instr(last)
        return Jump(
            target=self._joins.edge(ctx.cur, block.successors[0], ctx.state, two_way=False),
        )

    def term_jump(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        ctx = self._ctx
        if last.opinfo.name == 'JUMP_BACKWARD':
            if ctx.observed:
                ctx.materialize_locals()
            ctx.materialize_stack()
            ctx.emit(BackEdge(instr=last, state=ctx.frame_state(last)))
            if ctx.observed:
                # `BackEdge` uses `call_out_aside` on its cold periodic path and does not sync operand stack slots on
                # its fast path; forget locals/types (which a signal handler could mutate via `f_locals`) while keeping
                # the live SSA operand stack intact.
                ctx.forget(keep_stack=True)

        return Jump(
            target=self._joins.edge(ctx.cur, block.successors[0], ctx.state, two_way=False),
        )

    def term_return(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        ctx = self._ctx
        entry = ctx.state.stack.pop()
        if entry.local is not None or type(entry.value) in _VIRTUAL_STACK_OPS:
            entry = ctx.boxed(entry)
        return Return(value=entry.value, owned=entry.owned)

    def term_raise(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        ctx = self._ctx
        ctx.materialize_locals()
        ctx.materialize_stack()
        return Raise(instr=last, state=ctx.frame_state(last))

    # complex terminators

    def branch(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        ctx = self._ctx
        st = ctx.state
        taken, fall = block.successors
        name = last.opinfo.name
        top = st.stack[-1]
        cond: Value
        when_set, when_clear = taken, fall
        ran = False
        given_up: Value | None = None
        close_on_hot: Value | None = None
        cold_way: int | None = None
        pre_state: FrameState | None = None

        if (
                name in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE') and
                top.value.rep in (Rep.BOOL, Rep.REF) and
                type(top.value) not in _VIRTUAL_STACK_OPS
        ):
            if name == 'POP_JUMP_IF_FALSE':
                when_set, when_clear = fall, taken
            if not isinstance(top.value, (Const, ConstBool)):
                cold_way = ctx.cold_branch_way(last, when_set, when_clear, ctx.by_label, in_inline=False)
                if cold_way is not None:
                    pre_state = ctx.frame_state(last)
            st.stack.pop()
            cond = top.value if top.value.rep is Rep.BOOL else ctx.emit(IsTrue(args=[top.value]))

        elif (
                name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE') and
                top.value.rep is Rep.REF and
                type(top.value) not in _VIRTUAL_STACK_OPS
        ):
            if name == 'POP_JUMP_IF_NOT_NONE':
                when_set, when_clear = fall, taken
            if not isinstance(top.value, (Const, ConstBool)) and type(top.value) not in _VIRTUAL_CONTAINER_OPS:
                cold_way = ctx.cold_branch_way(last, when_set, when_clear, ctx.by_label, in_inline=False)
                if cold_way is not None:
                    pre_state = ctx.frame_state(last)
            st.stack.pop()
            cond = ctx.emit(IsNone(args=[top.value]))
            if top.owned and ctx.type_of(top) not in NO_FINALIZER:
                given_up = top.value
            elif cold_way is not None and top.owned and top.value.rep is Rep.REF:
                close_on_hot = top.value
            else:
                ctx.release_number(top)

        else:
            cond = ctx.generic(last)
            ran = name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE')

        source = ctx.cur
        ways: list[Block] = []
        if ran and ctx.observed:
            ctx.forget()
            ran = False

        for way, label in enumerate((when_set, when_clear)):
            if way == cold_way and pre_state is not None:
                cold_blk = ctx.graph.new_block('cold branch')
                cold_blk.preds = [source]
                cold_blk.loop = source.loop
                cold_blk.term = Leave(state=pre_state)
                ways.append(cold_blk)

            elif ran:
                ways.append(self._guarded_edge(source, label, st.copy()))

            elif given_up is not None and way == 1:
                ways.append(self._releasing_edge(source, label, st.copy(), last, given_up))

            elif close_on_hot is not None and way == 1:
                edge = ctx.graph.new_block('edge')
                edge.preds = [source]
                edge.loop = source.loop
                ctx.emit_at(Close(args=[close_on_hot]), block=edge)
                edge.term = Jump(target=self._joins.edge(edge, label, st.copy(), two_way=False))
                ways.append(edge)

            else:
                ways.append(self._joins.edge(source, label, st.copy(), two_way=True))

        return Branch(cond=cond, then=ways[0], orelse=ways[1])

    def _releasing_edge(self, source: Block, label: str, state: State, at: DecodedInstr, value: Value) -> Block:
        ctx = self._ctx
        edge = ctx.graph.new_block('edge')
        edge.preds = [source]
        edge.loop = source.loop
        outer = (ctx.cur, ctx.state)
        ctx.cur, ctx.state = edge, state
        try:
            ctx.release(at, [value], then=ctx.by_label[label].instrs[0])
            ctx.cur.term = Jump(
                target=self._joins.edge(ctx.cur, label, ctx.state, two_way=False),
            )
        finally:
            ctx.cur, ctx.state = outer

        return edge

    def _guarded_edge(self, source: Block, label: str, state: State, *, note: str = 'edge') -> Block:
        ctx = self._ctx
        edge = ctx.graph.new_block(note)
        edge.preds = [source]
        edge.loop = source.loop
        ctx.ran_python_at(ctx.by_label[label].instrs[0], block=edge, state=state)
        edge.term = Jump(target=self._joins.edge(edge, label, state, two_way=False))
        return edge

    def yield_term(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        ctx = self._ctx
        ctx.materialize_locals()
        ctx.materialize_stack()
        state = ctx.frame_state(last)
        label = block.successors[0]
        check.not_none(ctx.dispatch).resumes.append(
            ResumePoint(last.offset + _CODEUNIT, self.enter_from_frame(label, 'resume')),
        )
        if last.opinfo.name == 'YIELD_VALUE':
            return Yield(instr=last, state=state)
        return Leave(state=state)

    def enter_from_frame(self, label: str, note: str) -> Block:
        ctx = self._ctx
        target = ctx.by_label[label]
        entry = ctx.graph.new_block(note)
        entry.preds = [check.not_none(ctx.dispatch_at)]
        entry.loop = ctx.blocks[label].loop
        state = State(
            [
                Entry(ctx.emit_at(LoadStack(depth=d), block=entry), owned=True)
                for d in range(target.entry_depth)
            ],
            [None] * ctx.nlocalsplus,
            {},
            {},
        )
        entry.term = Jump(target=self._joins.edge(entry, label, state, two_way=False))
        return entry

    def lift_stop_value_landing(
            self,
            entry: Block,
            body_blk: DecodedBlock,
            info: HandlerLandingInfo,
            lift_instr: LiftInstrFn,
    ) -> None:
        """
        Lift a dedicated `except StopIteration as e:` value-extracting landing block: `slot + 1` holds `e.value`
        directly (owned), avoiding `StopIteration` allocation, `STORE_FAST e`, `LOAD_ATTR value`, and `DELETE_FAST e`.
        """

        ctx = self._ctx
        ctx.cur = entry
        stack = [
            Entry(ctx.emit_at(LoadStack(depth=d), block=entry), owned=True)
            for d in range(body_blk.entry_depth)
        ]
        v_stop = stack.pop().value
        locals_: list[ta.Any] = [None] * ctx.nlocalsplus
        locals_[info.stop_exc_local] = UNBOUND
        ctx.state = State(stack, locals_, {}, {})
        if info.stop_val_needs_int and (iver := _rt.type_version(int)):
            ctx.state.types[v_stop] = TypeFact(int, iver)

        last = body_blk.instrs[-1]
        control = last.opinfo.control
        instrs_body = body_blk.instrs if (control == 'next' and self._recorder is None) else body_blk.instrs[:-1]

        idx_i = 0
        # Skip leading NOT_TAKEN and the initial `STORE_FAST e_idx` (already bound to `v_stop`).
        while idx_i < len(instrs_body) and instrs_body[idx_i].opinfo.name == 'NOT_TAKEN':
            idx_i += 1
        if idx_i < len(instrs_body) and instrs_body[idx_i].opinfo.name == 'STORE_FAST':
            idx_i += 1

        e_idx = info.stop_exc_local
        del_off = info.stop_delete_offset
        ctx.in_stopval_landing = True
        try:
            while idx_i < len(instrs_body):
                ins = instrs_body[idx_i]
                if ins.offset <= del_off:
                    opname = ins.opinfo.name
                    if opname in ('LOAD_FAST', 'LOAD_FAST_BORROW') and ins.oparg == e_idx:
                        ctx.state.stack.append(Entry(v_stop, owned=True))
                        idx_i += 2  # skip immediately following `LOAD_ATTR 'value'`
                        continue
                    if (
                            opname in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW') and
                            (ins.oparg & 15) == e_idx
                    ):
                        ctx.load_fast(ins.oparg >> 4, borrow=opname.endswith('BORROW'), instr=ins)
                        ctx.state.stack.append(Entry(v_stop, owned=True))
                        idx_i += 2  # skip immediately following `LOAD_ATTR 'value'`
                        continue
                    if opname == 'POP_EXCEPT':
                        lift_instr(ins)
                        idx_i += 4  # skip `LOAD None; STORE_FAST e_idx; DELETE_FAST e_idx`
                        continue
                lift_instr(ins)
                idx_i += 1
        finally:
            ctx.in_stopval_landing = False

        if control != 'next' and self._recorder is not None:
            self._recorder.before(last)

        fn = self._control_table.get(control)
        if fn is None:
            fn = self._control_fallback
        ctx.cur.term = check.not_none(check.not_none(fn)((self, body_blk, lift_instr), last))

    def send_term(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        ctx = self._ctx
        ctx.materialize_locals()
        ctx.materialize_stack()
        st = ctx.state
        st.clear_types()
        source = ctx.cur
        state = ctx.frame_state(last)
        finished_label, yielded_label = block.successors
        idx_mut = len(st.stack) >= 2 and not ctx.is_static_null(st.stack[-2].value)
        ways: list[Block] = []
        for label, note in ((finished_label, 'send finished'), (yielded_label, 'send yielded')):
            after = st.copy()
            edge = ctx.graph.new_block(note)
            edge.preds = [source]
            edge.loop = source.loop
            if idx_mut:
                after.stack[-2] = Entry(
                    ctx.emit_at(LoadStack(depth=len(st.stack) - 2), block=edge),
                    owned=True,
                )
            after.stack[-1] = Entry(
                ctx.emit_at(LoadStack(depth=len(st.stack) - 1), block=edge),
                owned=True,
            )
            ctx.ran_python_at(ctx.by_label[label].instrs[0], block=edge, state=after)
            edge.term = Jump(target=self._joins.edge(edge, label, after, two_way=False))
            ways.append(edge)

        return Send(instr=last, state=state, finished=ways[0], yielded=ways[1])

    def for_iter(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        ctx = self._ctx
        if ctx.observed:
            ctx.materialize_locals()
        ctx.materialize_stack()
        st = ctx.state
        st.clear_types()
        source = ctx.cur
        state = ctx.frame_state(last)
        exhausted_label, body_label = block.successors
        idx_mut = bool(st.stack) and not ctx.is_static_null(st.stack[-1].value)

        body_state = st.copy()
        body_edge = ctx.graph.new_block('for body')
        body_edge.preds = [source]
        body_edge.loop = source.loop
        if idx_mut:
            body_state.stack[-1] = Entry(
                ctx.emit_at(LoadStack(depth=len(st.stack) - 1), block=body_edge),
                owned=True,
            )

        elem_cls: type | None = None
        if not ctx.observed and len(st.stack) >= 2:
            it_v = st.stack[-2].value
            it_cls = it_v.type
            if (
                    it_cls is None and
                    isinstance(it_v, Phi) and
                    ctx.phi_home.get(it_v) == block.label and
                    block.label in ctx.loop_members and
                    block.label not in ctx.loop_reentered and
                    it_v.incoming and
                    (cand := it_v.incoming[0].type) is not None and
                    cand in _ITER_ELEM_TYPES and
                    all(inc.type is cand for inc in it_v.incoming)
            ):
                it_cls = cand
                ctx.typed_loop_phis[it_v] = cand
            if it_cls is not None:
                elem_cls = _ITER_ELEM_TYPES.get(it_cls)

        item_v = ctx.emit_at(
            LoadStack(depth=len(st.stack), non_null=True, type=elem_cls),
            block=body_edge,
        )
        body_state.stack.append(Entry(item_v, owned=True))
        if elem_cls is not None and (ever := _rt.type_version(elem_cls)):
            body_state.types[item_v] = TypeFact(elem_cls, ever)
        if ctx.observed:
            ctx.forget(block=body_edge, state=body_state)
        body_target = self._joins.edge(body_edge, body_label, body_state, two_way=False)
        body_edge.term = Jump(target=body_target)

        exhausted_edge = ctx.graph.new_block('for exhausted')
        exhausted_edge.preds = [source]
        exhausted_state = st.copy()
        if idx_mut:
            exhausted_state.stack[-1] = Entry(
                ctx.emit_at(LoadStack(depth=len(st.stack) - 1), block=exhausted_edge),
                owned=True,
            )
        if ctx.observed:
            ctx.forget(block=exhausted_edge, state=exhausted_state)
        exhausted_edge.term = Jump(
            target=self._joins.edge(exhausted_edge, exhausted_label, exhausted_state, two_way=False),
        )
        return ForIter(
            instr=last,
            state=state,
            exhausted=exhausted_edge,
            body=body_edge,
            exhausted_at=ctx.by_label[exhausted_label].instrs[0],
            body_at=ctx.by_label[body_label].instrs[0],
            kind=ctx.loop_kind(last),
        )
