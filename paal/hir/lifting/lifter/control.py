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
from ..capabilities.branchpolicy import LandingBranchPolicy
from ..capabilities.cfgstate import CfgState
from ..capabilities.coercer import ValueCoercer
from ..capabilities.constants import _CODEUNIT
from ..capabilities.constants import _COMMON_CONSTANTS
from ..capabilities.constants import _ITER_ELEM_TYPES
from ..capabilities.constants import _VIRTUAL_CONTAINER_OPS
from ..capabilities.constants import _VIRTUAL_STACK_OPS
from ..capabilities.effects import FrameEffects
from ..capabilities.framemodel import FrameStateModel
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.policy import CompilePolicy
from ..capabilities.scopes import LiftScopeStack
from ..errors import HirUnsupportedError
from ..inlining.common import LiftInstrFn
from ..tracking import NO_FINALIZER
from ..tracking import UNBOUND
from ..tracking import Entry
from ..tracking import State
from ..tracking import TypeFact
from ..tracking import type_get
from ..tracking import type_in
from .controlrules import default_control_matcher
from .locals import LocalsLifter


if ta.TYPE_CHECKING:
    from ..inlining.core import Splicer
    from .joins import JoinAndLoopLifter


##


class ControlLifter:
    """Layer-7 collaborator handling CFG traversal, block pattern fusion, and block terminators."""

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            coercer: ValueCoercer,
            effects: FrameEffects,
            branches: LandingBranchPolicy,
            cfg: CfgState,
            locals_lifter: LocalsLifter,
            joins: JoinAndLoopLifter,
            splicer: Splicer,
            recorder: Recorder | None,
            *,
            control_matcher: CompiledMatcher | None = None,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._coercer = coercer
        self._effects = effects
        self._branches = branches
        self._cfg = cfg
        self._locals = locals_lifter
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

        cfg = self._cfg
        decoded = self._scopes.decoded
        entry = cfg.by_label[decoded.entry_label]
        seen = {entry.label}
        post: list[DecodedBlock] = []
        stack: list[tuple[DecodedBlock, int]] = [(entry, 0)]
        ways = {b.label: cfg.block_ways(b) for b in decoded.blocks}
        while stack:
            block, i = stack.pop()
            if i < len(ways[block.label]):
                stack.append((block, i + 1))
                nxt = cfg.by_label[ways[block.label][i]]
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

        scopes = self._scopes
        policy = self._policy
        cfg = self._cfg
        if scopes.inline is not None or policy.is_recording or policy.observed:
            return None
        instrs = block.instrs
        if len(instrs) < 4 or len(block.successors) != 1 or instrs[-1].opinfo.control != 'next':
            return None

        call_ins, await_ins, null_ins, none_ins = instrs[-4], instrs[-3], instrs[-2], instrs[-1]
        none_ok = (
            (none_ins.opinfo.name == 'LOAD_COMMON_CONSTANT' and _COMMON_CONSTANTS[none_ins.oparg] is None) or
            (none_ins.opinfo.name == 'LOAD_CONST' and scopes.code.co_consts[none_ins.oparg] is None)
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
        send_blk = cfg.by_label.get(send_lbl)
        if (
                send_blk is None or
                len(send_blk.instrs) != 1 or
                send_blk.instrs[0].opinfo.name != 'SEND' or
                len(send_blk.successors) != 2 or
                cfg.cut(send_blk) is not None
        ):
            return None

        end_lbl, yield_lbl = send_blk.successors
        end_blk = cfg.by_label.get(end_lbl)
        yield_blk = cfg.by_label.get(yield_lbl)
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

        res_blk = cfg.by_label.get(yield_blk.successors[0])
        if (
                res_blk is None or
                not res_blk.instrs or
                res_blk.instrs[-1].opinfo.name != 'JUMP_BACKWARD_NO_INTERRUPT' or
                res_blk.successors != (send_lbl,)
        ):
            return None

        if cfg.preds.get(send_lbl, 0) != 2:
            return None
        return end_lbl

    def any_all_genexpr_target(self, block: DecodedBlock) -> tuple[object, str, str] | None:
        """
        Recognize CPython 3.15's bytecode-inlined `any(<genexpr>)` / `all(<genexpr>)` loop immediately following
        `CALL 0; PUSH_NULL` at the end of `block`.
        """

        policy = self._policy
        cfg = self._cfg
        if self._scopes.inline is not None or policy.is_recording or policy.observed:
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
        if cfg.preds.get(for_lbl, 0) != 2:
            return None
        for_blk = cfg.by_label.get(for_lbl)
        if (
                for_blk is None or
                len(for_blk.instrs) != 1 or
                for_blk.instrs[0].opinfo.name != 'FOR_ITER' or
                len(for_blk.successors) != 2 or
                cfg.cut(for_blk) is not None
        ):
            return None

        ex_lbl, body_lbl = for_blk.successors
        body_blk = cfg.by_label.get(body_lbl)
        if (
                body_blk is None or
                len(body_blk.instrs) != 2 or
                body_blk.instrs[0].opinfo.name != 'TO_BOOL' or
                body_blk.instrs[1].opinfo.name not in ('POP_JUMP_IF_TRUE', 'POP_JUMP_IF_FALSE') or
                len(body_blk.successors) != 2
        ):
            return None

        short_lbl, back_lbl = body_blk.successors
        back_blk = cfg.by_label.get(back_lbl)
        if (
                back_blk is None or
                len(back_blk.instrs) != 1 or
                back_blk.instrs[0].opinfo.name != 'JUMP_BACKWARD' or
                back_blk.successors != (for_lbl,)
        ):
            return None

        reducer: object = any if body_blk.instrs[1].opinfo.name == 'POP_JUMP_IF_TRUE' else all
        return reducer, ex_lbl, short_lbl

    def container_genexpr_target(self, block: DecodedBlock) -> tuple[object, str] | None:
        """
        Recognize CPython 3.15's bytecode-inlined `list`/`tuple`/`set` `<genexpr>` loop immediately following
        `CALL 0; PUSH_NULL` at the end of `block` (`FOR_ITER -> {LIST_APPEND|SET_ADD} 3 -> JUMP_BACKWARD`).
        """

        policy = self._policy
        cfg = self._cfg
        if self._scopes.inline is not None or policy.is_recording or policy.observed:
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
        if cfg.preds.get(for_lbl, 0) != 2:
            return None
        for_blk = cfg.by_label.get(for_lbl)
        if (
                for_blk is None or
                len(for_blk.instrs) != 1 or
                for_blk.instrs[0].opinfo.name != 'FOR_ITER' or
                len(for_blk.successors) != 2 or
                cfg.cut(for_blk) is not None
        ):
            return None

        ex_lbl, body_lbl = for_blk.successors
        body_blk = cfg.by_label.get(body_lbl)
        if (
                body_blk is None or
                len(body_blk.instrs) != 2 or
                body_blk.instrs[0].opinfo.name not in ('LIST_APPEND', 'SET_ADD') or
                body_blk.instrs[0].oparg != 3 or
                body_blk.instrs[1].opinfo.name != 'JUMP_BACKWARD' or
                body_blk.successors != (for_lbl,)
        ):
            return None

        reducer: object = list if body_blk.instrs[0].opinfo.name == 'LIST_APPEND' else set
        return reducer, ex_lbl

    def block(self, block: DecodedBlock, lift_instr: LiftInstrFn) -> None:
        cfg = self._cfg
        graph = self._graph
        frames = self._frames
        if block.label not in cfg.joins and block.label not in cfg.entry_states:
            return
        target = cfg.blocks[block.label]
        graph.cur = target
        frames.state = st = (
            self._joins.open_join(block)
            if block.label in cfg.joins else
            cfg.entry_states.pop(block.label)
        )
        if len(st.stack) != block.entry_depth:
            raise HirUnsupportedError(
                'stack',
                f'{block.label} entered {len(st.stack)} deep, expected {block.entry_depth}',
            )

        cut = cfg.cut(block)
        if cut is not None:
            for instr in block.instrs[:cut]:
                lift_instr(instr)
            frames.materialize_locals()
            frames.materialize_stack()
            graph.cur.term = Leave(state=frames.frame_state(block.instrs[cut]))
            return

        if (end_lbl := self.await_target(block)) is not None:
            self._lift_await_block(block, end_lbl, lift_instr)
            return

        if (aa_info := self.any_all_genexpr_target(block)) is not None:
            self._lift_any_all_block(block, aa_info, lift_instr)
            return

        if (cg_info := self.container_genexpr_target(block)) is not None:
            self._lift_container_genexpr_block(block, cg_info, lift_instr)
            return

        last = block.instrs[-1]
        control = last.opinfo.control
        instrs_body = block.instrs if (control == 'next' and self._recorder is None) else block.instrs[:-1]
        idx_i = 0
        while idx_i < len(instrs_body):
            ins = instrs_body[idx_i]
            if (
                    self._scopes.inline is None and
                    self._recorder is None and
                    ins.opinfo.name == 'CALL' and
                    ins.oparg <= 4
            ):
                nxt_idx = self._try_fuse_body_genexpr(instrs_body, idx_i, lift_instr)
                if nxt_idx is not None:
                    idx_i = nxt_idx
                    continue

            lift_instr(ins)
            idx_i += 1

        if control != 'next' and self._recorder is not None:
            self._recorder.before(last)

        fn = self._control_table.get(control)
        if fn is None:
            fn = self._control_fallback
        graph.cur.term = check.not_none(check.not_none(fn)((self, block, lift_instr), last))

    @staticmethod
    def _genexpr_prefix_start(instrs: ta.Sequence[DecodedInstr], call0_idx: int) -> int:
        if (
                call0_idx >= 2 and
                instrs[call0_idx - 2].opinfo.name == 'CALL' and
                instrs[call0_idx - 2].oparg == 0 and
                instrs[call0_idx - 1].opinfo.name == 'CALL' and
                1 <= instrs[call0_idx - 1].oparg <= 4
        ):
            return call0_idx - 2
        if (
                call0_idx >= 1 and
                instrs[call0_idx - 1].opinfo.name == 'CALL' and
                instrs[call0_idx - 1].oparg <= 4
        ):
            return call0_idx - 1
        return call0_idx

    @staticmethod
    def _find_next2_call_idx(instrs_body: ta.Sequence[DecodedInstr], call0_idx: int) -> int | None:
        after_call0_depth = instrs_body[call0_idx].stack_depth - 1
        limit = min(len(instrs_body), call0_idx + 10)
        for j in range(call0_idx + 1, limit):
            d_ins = instrs_body[j]
            if d_ins.stack_depth < after_call0_depth:
                return None
            if (
                    j > call0_idx + 1 and
                    d_ins.opinfo.name == 'CALL' and
                    d_ins.oparg == 2 and
                    d_ins.stack_depth == after_call0_depth + 1
            ):
                return j
            if d_ins.opinfo.control != 'next' or d_ins.opinfo.name in ('SWAP', 'COPY'):
                return None
        return None

    def _try_fuse_body_genexpr(
            self,
            instrs_body: ta.Sequence[DecodedInstr],
            idx_i: int,
            lift_instr: LiftInstrFn,
    ) -> int | None:
        ins = instrs_body[idx_i]
        n = len(instrs_body)
        # Try longest elidable source prefix first: `CALL 0; CALL k; CALL 0` (2), `CALL k; CALL 0` (1), `CALL 0` (0).
        for prefix_len in (2, 1, 0):
            call0_idx = idx_i + prefix_len
            if call0_idx >= n:
                continue
            call0_ins = instrs_body[call0_idx]
            if call0_ins.opinfo.name != 'CALL' or call0_ins.oparg != 0:
                continue
            if prefix_len == 2:
                mid = instrs_body[idx_i + 1]
                if ins.oparg != 0 or mid.opinfo.name != 'CALL' or not (1 <= mid.oparg <= 4):
                    continue
            elif prefix_len == 0 and ins.oparg != 0:
                continue

            prefix_instrs = instrs_body[idx_i:call0_idx]
            if (
                    call0_idx + 1 < n and
                    instrs_body[call0_idx + 1].opinfo.name == 'CALL' and
                    instrs_body[call0_idx + 1].oparg == 1 and
                    self._splicer.try_fuse_genexpr(
                        ins,
                        instrs_body[call0_idx + 1],
                        prefix_instrs=prefix_instrs,
                        lift_instr=lift_instr,
                    )
            ):
                return call0_idx + 2

            call2_idx = self._find_next2_call_idx(instrs_body, call0_idx)
            if (
                    call2_idx is not None and
                    self._splicer.try_fuse_genexpr(
                        ins,
                        instrs_body[call2_idx],
                        prefix_instrs=prefix_instrs,
                        default_instrs=tuple(instrs_body[call0_idx + 1:call2_idx]),
                        lift_instr=lift_instr,
                    )
            ):
                return call2_idx + 1

        return None

    def _lift_await_block(self, block: DecodedBlock, end_lbl: str, lift_instr: LiftInstrFn) -> None:
        cfg = self._cfg
        graph = self._graph
        frames = self._frames
        for instr in block.instrs[:-4]:
            lift_instr(instr)
        cfg.await_end = cfg.by_label[end_lbl].instrs[0]
        cfg.await_done = False
        try:
            lift_instr(block.instrs[-4])
        finally:
            cfg.await_end = None

        if cfg.await_done:
            cfg.await_done = False
            graph.cur.term = Jump(
                target=self._joins.edge(graph.cur, end_lbl, frames.state, two_way=False),
            )
            return

        lift_instr(block.instrs[-3])
        lift_instr(block.instrs[-2])
        lift_instr(block.instrs[-1])
        graph.cur.term = Jump(
            target=self._joins.edge(graph.cur, block.successors[0], frames.state, two_way=False),
        )

    def _lift_any_all_block(
            self,
            block: DecodedBlock,
            aa_info: tuple[object, str, str],
            lift_instr: LiftInstrFn,
    ) -> None:
        graph = self._graph
        call0_idx = len(block.instrs) - 2
        first_idx = self._genexpr_prefix_start(block.instrs, call0_idx)
        for ins in block.instrs[:first_idx]:
            lift_instr(ins)
        aa_reducer, aa_ex_lbl, aa_short_lbl = aa_info
        for pos in range(first_idx, call0_idx + 1):
            if self._splicer.try_fuse_any_all_genexpr(
                    block.instrs[pos],
                    block.instrs[call0_idx],
                    aa_reducer,
                    aa_ex_lbl,
                    aa_short_lbl,
                    prefix_instrs=block.instrs[pos:call0_idx],
                    lift_instr=lift_instr,
            ):
                return
            if pos < call0_idx:
                lift_instr(block.instrs[pos])
        lift_instr(block.instrs[-2])
        lift_instr(block.instrs[-1])
        graph.cur.term = Jump(
            target=self._joins.edge(graph.cur, block.successors[0], self._frames.state, two_way=False),
        )

    def _lift_container_genexpr_block(
            self,
            block: DecodedBlock,
            cg_info: tuple[object, str],
            lift_instr: LiftInstrFn,
    ) -> None:
        graph = self._graph
        call0_idx = len(block.instrs) - 2
        first_idx = self._genexpr_prefix_start(block.instrs, call0_idx)
        for ins in block.instrs[:first_idx]:
            lift_instr(ins)
        cg_reducer, cg_ex_lbl = cg_info
        for pos in range(first_idx, call0_idx + 1):
            if self._splicer.try_fuse_container_genexpr(
                    block.instrs[pos],
                    block.instrs[call0_idx],
                    cg_reducer,
                    cg_ex_lbl,
                    prefix_instrs=block.instrs[pos:call0_idx],
                    lift_instr=lift_instr,
            ):
                return
            if pos < call0_idx:
                lift_instr(block.instrs[pos])
        lift_instr(block.instrs[-2])
        lift_instr(block.instrs[-1])
        graph.cur.term = Jump(
            target=self._joins.edge(graph.cur, block.successors[0], self._frames.state, two_way=False),
        )

    # control-rule terminator handlers

    def term_next(self, block: DecodedBlock, last: DecodedInstr, lift_instr: LiftInstrFn) -> Term:
        if self._recorder is not None:
            lift_instr(last)
        return Jump(
            target=self._joins.edge(self._graph.cur, block.successors[0], self._frames.state, two_way=False),
        )

    def term_jump(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        frames = self._frames
        policy = self._policy
        if last.opinfo.name == 'JUMP_BACKWARD':
            if policy.observed:
                frames.materialize_locals()
            frames.materialize_stack()
            self._graph.emit(BackEdge(instr=last, state=frames.frame_state(last)))
            if policy.observed:
                # `BackEdge` uses `call_out_aside` on its cold periodic path and does not sync operand stack slots on
                # its fast path; forget locals/types (which a signal handler could mutate via `f_locals`) while keeping
                # the live SSA operand stack intact.
                self._effects.forget(keep_stack=True)

        return Jump(
            target=self._joins.edge(self._graph.cur, block.successors[0], frames.state, two_way=False),
        )

    def term_return(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        frames = self._frames
        entry = frames.state.stack.pop()
        if entry.local is not None or type(entry.value) in _VIRTUAL_STACK_OPS:
            entry = frames.boxed(entry)
        return Return(value=entry.value, owned=entry.owned)

    def term_raise(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        frames = self._frames
        frames.materialize_locals()
        frames.materialize_stack()
        return Raise(instr=last, state=frames.frame_state(last))

    # complex terminators

    def branch(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        graph = self._graph
        frames = self._frames
        effects = self._effects
        branches = self._branches
        cfg = self._cfg
        st = frames.state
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
                cold_way = branches.cold_branch_way(last, when_set, when_clear, cfg.by_label, in_inline=False)
                if cold_way is not None:
                    pre_state = frames.frame_state(last)
            st.stack.pop()
            cond = top.value if top.value.rep is Rep.BOOL else graph.emit(IsTrue(args=[top.value]))

        elif (
                name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE') and
                top.value.rep is Rep.REF and
                type(top.value) not in _VIRTUAL_STACK_OPS
        ):
            if name == 'POP_JUMP_IF_NOT_NONE':
                when_set, when_clear = fall, taken
            if not isinstance(top.value, (Const, ConstBool)) and type(top.value) not in _VIRTUAL_CONTAINER_OPS:
                cold_way = branches.cold_branch_way(last, when_set, when_clear, cfg.by_label, in_inline=False)
                if cold_way is not None:
                    pre_state = frames.frame_state(last)
            st.stack.pop()
            cond = graph.emit(IsNone(args=[top.value]))
            if top.owned and not type_in(frames.type_of(top), NO_FINALIZER):
                given_up = top.value
            elif cold_way is not None and top.owned and top.value.rep is Rep.REF:
                close_on_hot = top.value
            else:
                self._coercer.release_number(top)

        else:
            cond = effects.generic(last)
            ran = name in ('POP_JUMP_IF_NONE', 'POP_JUMP_IF_NOT_NONE')

        source = graph.cur
        ways: list[Block] = []
        if ran and self._policy.observed:
            effects.forget()
            ran = False

        for way, label in enumerate((when_set, when_clear)):
            if way == cold_way and pre_state is not None:
                cold_blk = graph.graph.new_block('cold branch')
                cold_blk.preds = [source]
                cold_blk.loop = source.loop
                cold_blk.term = Leave(state=pre_state)
                ways.append(cold_blk)

            elif ran:
                ways.append(self._guarded_edge(source, label, st.copy()))

            elif given_up is not None and way == 1:
                ways.append(self._releasing_edge(source, label, st.copy(), last, given_up))

            elif close_on_hot is not None and way == 1:
                edge = graph.graph.new_block('edge')
                edge.preds = [source]
                edge.loop = source.loop
                graph.emit_at(Close(args=[close_on_hot]), block=edge)
                edge.term = Jump(target=self._joins.edge(edge, label, st.copy(), two_way=False))
                ways.append(edge)

            else:
                ways.append(self._joins.edge(source, label, st.copy(), two_way=True))

        return Branch(cond=cond, then=ways[0], orelse=ways[1])

    def _releasing_edge(self, source: Block, label: str, state: State, at: DecodedInstr, value: Value) -> Block:
        graph = self._graph
        frames = self._frames
        edge = graph.graph.new_block('edge')
        edge.preds = [source]
        edge.loop = source.loop
        outer = (graph.cur, frames.state)
        graph.cur, frames.state = edge, state
        try:
            self._effects.release(at, [value], then=self._cfg.by_label[label].instrs[0])
            graph.cur.term = Jump(
                target=self._joins.edge(graph.cur, label, frames.state, two_way=False),
            )
        finally:
            graph.cur, frames.state = outer

        return edge

    def _guarded_edge(self, source: Block, label: str, state: State, *, note: str = 'edge') -> Block:
        edge = self._graph.graph.new_block(note)
        edge.preds = [source]
        edge.loop = source.loop
        self._effects.ran_python_at(self._cfg.by_label[label].instrs[0], block=edge, state=state)
        edge.term = Jump(target=self._joins.edge(edge, label, state, two_way=False))
        return edge

    def yield_term(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        frames = self._frames
        frames.materialize_locals()
        frames.materialize_stack()
        state = frames.frame_state(last)
        label = block.successors[0]
        check.not_none(self._cfg.dispatch).resumes.append(
            ResumePoint(last.offset + _CODEUNIT, self.enter_from_frame(label, 'resume')),
        )
        if last.opinfo.name == 'YIELD_VALUE':
            return Yield(instr=last, state=state)
        return Leave(state=state)

    def enter_from_frame(self, label: str, note: str) -> Block:
        cfg = self._cfg
        graph = self._graph
        target = cfg.by_label[label]
        entry = graph.graph.new_block(note)
        entry.preds = [check.not_none(cfg.dispatch_at)]
        entry.loop = cfg.blocks[label].loop
        state = State(
            [
                Entry(graph.emit_at(LoadStack(depth=d), block=entry), owned=True)
                for d in range(target.entry_depth)
            ],
            [None] * self._policy.nlocalsplus,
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

        graph = self._graph
        frames = self._frames
        cfg = self._cfg
        graph.cur = entry
        stack = [
            Entry(graph.emit_at(LoadStack(depth=d), block=entry), owned=True)
            for d in range(body_blk.entry_depth)
        ]
        v_stop = stack.pop().value
        locals_: list[ta.Any] = [None] * self._policy.nlocalsplus
        locals_[info.stop_exc_local] = UNBOUND
        frames.state = State(stack, locals_, {}, {})
        if info.stop_val_needs_int and (iver := _rt.type_version(int)):
            frames.state.types[v_stop] = TypeFact(int, iver)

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
        cfg.in_stopval_landing = True
        try:
            while idx_i < len(instrs_body):
                ins = instrs_body[idx_i]
                if ins.offset <= del_off:
                    opname = ins.opinfo.name
                    if opname in ('LOAD_FAST', 'LOAD_FAST_BORROW') and ins.oparg == e_idx:
                        frames.state.stack.append(Entry(v_stop, owned=True))
                        idx_i += 2  # skip immediately following `LOAD_ATTR 'value'`
                        continue
                    if (
                            opname in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW') and
                            (ins.oparg & 15) == e_idx
                    ):
                        self._locals.load_fast(ins.oparg >> 4, borrow=opname.endswith('BORROW'), instr=ins)
                        frames.state.stack.append(Entry(v_stop, owned=True))
                        idx_i += 2  # skip immediately following `LOAD_ATTR 'value'`
                        continue
                    if opname == 'POP_EXCEPT':
                        lift_instr(ins)
                        idx_i += 4  # skip `LOAD None; STORE_FAST e_idx; DELETE_FAST e_idx`
                        continue
                lift_instr(ins)
                idx_i += 1
        finally:
            cfg.in_stopval_landing = False

        if control != 'next' and self._recorder is not None:
            self._recorder.before(last)

        fn = self._control_table.get(control)
        if fn is None:
            fn = self._control_fallback
        graph.cur.term = check.not_none(check.not_none(fn)((self, body_blk, lift_instr), last))

    def send_term(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        graph = self._graph
        frames = self._frames
        cfg = self._cfg
        frames.materialize_locals()
        frames.materialize_stack()
        st = frames.state
        st.clear_types()
        source = graph.cur
        state = frames.frame_state(last)
        finished_label, yielded_label = block.successors
        idx_mut = len(st.stack) >= 2 and not cfg.is_static_null(st.stack[-2].value, self._scopes.inline)
        ways: list[Block] = []
        for label, note in ((finished_label, 'send finished'), (yielded_label, 'send yielded')):
            after = st.copy()
            edge = graph.graph.new_block(note)
            edge.preds = [source]
            edge.loop = source.loop
            if idx_mut:
                after.stack[-2] = Entry(
                    graph.emit_at(LoadStack(depth=len(st.stack) - 2), block=edge),
                    owned=True,
                )
            after.stack[-1] = Entry(
                graph.emit_at(LoadStack(depth=len(st.stack) - 1), block=edge),
                owned=True,
            )
            self._effects.ran_python_at(cfg.by_label[label].instrs[0], block=edge, state=after)
            edge.term = Jump(target=self._joins.edge(edge, label, after, two_way=False))
            ways.append(edge)

        return Send(instr=last, state=state, finished=ways[0], yielded=ways[1])

    def for_iter(self, block: DecodedBlock, last: DecodedInstr) -> Term:
        graph = self._graph
        frames = self._frames
        policy = self._policy
        effects = self._effects
        cfg = self._cfg
        if policy.observed:
            frames.materialize_locals()
        frames.materialize_stack()
        st = frames.state
        st.clear_types()
        source = graph.cur
        state = frames.frame_state(last)
        exhausted_label, body_label = block.successors
        idx_mut = bool(st.stack) and not cfg.is_static_null(st.stack[-1].value, self._scopes.inline)

        body_state = st.copy()
        body_edge = graph.graph.new_block('for body')
        body_edge.preds = [source]
        body_edge.loop = source.loop
        if idx_mut:
            body_state.stack[-1] = Entry(
                graph.emit_at(LoadStack(depth=len(st.stack) - 1), block=body_edge),
                owned=True,
            )

        elem_cls: type | None = None
        if not policy.observed and len(st.stack) >= 2:
            it_v = st.stack[-2].value
            it_cls = it_v.type
            if (
                    it_cls is None and
                    isinstance(it_v, Phi) and
                    cfg.phi_home.get(it_v) == block.label and
                    block.label in cfg.loop_members and
                    block.label not in cfg.loop_reentered and
                    it_v.incoming and
                    (cand := it_v.incoming[0].type) is not None and
                    type_get(_ITER_ELEM_TYPES, cand) is not None and
                    all(inc.type is cand for inc in it_v.incoming)
            ):
                it_cls = cand
                cfg.typed_loop_phis[it_v] = cand
            if it_cls is not None:
                elem_cls = type_get(_ITER_ELEM_TYPES, it_cls)

        item_v = graph.emit_at(
            LoadStack(depth=len(st.stack), non_null=True, type=elem_cls),
            block=body_edge,
        )
        body_state.stack.append(Entry(item_v, owned=True))
        if elem_cls is not None and (ever := _rt.type_version(elem_cls)):
            body_state.types[item_v] = TypeFact(elem_cls, ever)
        if policy.observed:
            effects.forget(block=body_edge, state=body_state)
        body_target = self._joins.edge(body_edge, body_label, body_state, two_way=False)
        body_edge.term = Jump(target=body_target)

        exhausted_edge = graph.graph.new_block('for exhausted')
        exhausted_edge.preds = [source]
        exhausted_state = st.copy()
        if idx_mut:
            exhausted_state.stack[-1] = Entry(
                graph.emit_at(LoadStack(depth=len(st.stack) - 1), block=exhausted_edge),
                owned=True,
            )
        if policy.observed:
            effects.forget(block=exhausted_edge, state=exhausted_state)
        exhausted_edge.term = Jump(
            target=self._joins.edge(exhausted_edge, exhausted_label, exhausted_state, two_way=False),
        )
        return ForIter(
            instr=last,
            state=state,
            exhausted=exhausted_edge,
            body=body_edge,
            exhausted_at=cfg.by_label[exhausted_label].instrs[0],
            body_at=cfg.by_label[body_label].instrs[0],
            kind=self._branches.loop_kind(last),
        )
