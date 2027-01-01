"""Reducer/consumer yield accumulation, latch phi joining, and result finalization for `<genexpr>` fusion."""
import typing as ta

from .....bytecode.decoding import DecodedInstr
from .....utils import check
from ....ir.graphs import Block
from ....ir.graphs import Branch
from ....ir.graphs import Jump
from ....ir.graphs import Leave
from ....ir.ops import BoolOf
from ....ir.ops import BoxBool
from ....ir.ops import BuildEmptySet
from ....ir.ops import BuildList
from ....ir.ops import Close
from ....ir.ops import Const
from ....ir.ops import ConstBool
from ....ir.ops import ConstFloat
from ....ir.ops import ConstInt
from ....ir.ops import Dup
from ....ir.ops import FloatAbs
from ....ir.ops import FloatBinary
from ....ir.ops import FloatCompare
from ....ir.ops import IntBinary
from ....ir.ops import IntCompare
from ....ir.ops import IsTrue
from ....ir.ops import ListAppend
from ....ir.ops import ListToTuple
from ....ir.ops import Null
from ....ir.ops import Release
from ....ir.ops import SetAdd
from ....ir.ops import Truth
from ....ir.ops import VirtualBoundMethod
from ....ir.ops import VirtualDict
from ....ir.ops import VirtualEmptyDict
from ....ir.ops import VirtualFunc
from ....ir.ops import VirtualTuple
from ....ir.reps import Rep
from ....ir.states import FrameState
from ....ir.values import Phi
from ....ir.values import Value
from ...capabilities.coercer import ValueCoercer
from ...capabilities.framemodel import FrameStateModel
from ...capabilities.graphemit import GraphEmitter
from ...capabilities.scopes import LiftScopeStack
from ...tracking import NO_FINALIZER
from ...tracking import Entry
from ...tracking import Inline
from ...tracking import NotInlinedError
from ...tracking import State
from ...tracking import type_in
from .planning import SET_PURE_STATIC
from .planning import RetryFloatError
from .planning import state_with_drops


LatchEdge = tuple[Block, Value | None, Value | None, Value | None]


##


def yield_leave_state(
        st_r: State,
        ctx_r: Inline,
        loop_state: FrameState,
        extra_owned: Value | None = None,
) -> FrameState:
    extra: list[Value] = []
    for v_d in ctx_r.deferred:
        if not isinstance(v_d, (Const, Null, BoxBool)):
            extra.append(v_d)
    for li in sorted(ctx_r.owned_locals):
        lv = st_r.locals[li]
        if isinstance(lv, Value) and lv.rep is Rep.REF and not isinstance(lv, (Const, Null, BoxBool)):
            extra.append(lv)
    if extra_owned is not None and not isinstance(extra_owned, (Const, Null, BoxBool)):
        extra.append(extra_owned)
    return state_with_drops(loop_state, extra)


def release_body_locals(
        graph: GraphEmitter,
        scopes: LiftScopeStack,
        frames: FrameStateModel,
        blk_r: Block,
        st_r: State,
        ctx_r: Inline,
        loop_state: FrameState,
        *,
        extra_drop: Value | None = None,
) -> None:
    graph.cur, frames.state, scopes.inline = blk_r, st_r, ctx_r
    refs: list[Value] = []
    for v_d in ctx_r.deferred:
        if not isinstance(v_d, (Const, Null, BoxBool)):
            if type_in(frames.known_type(v_d), NO_FINALIZER):
                graph.emit_at(Close(args=[v_d]))
            else:
                refs.append(v_d)
    ctx_r.deferred.clear()

    for li in sorted(ctx_r.owned_locals):
        lv = st_r.locals[li]
        if isinstance(lv, Value) and lv.rep is Rep.REF and not isinstance(lv, (Const, Null, BoxBool)):
            if type_in(frames.known_type(lv), NO_FINALIZER):
                graph.emit_at(Close(args=[lv]))
            else:
                refs.append(lv)
    ctx_r.owned_locals.clear()

    if refs:
        st_rel = loop_state
        if extra_drop is not None and not isinstance(extra_drop, (Const, Null, BoxBool)):
            st_rel = state_with_drops(st_rel, (extra_drop,))
        for at in range(len(refs)):
            graph.emit_at(Release(
                args=refs[at:],
                state=st_rel,
                at=st_rel.instr,
                observed=False,
                quiet=True,
            ))


class GenexprConsumer:
    """Reducer-specific yield lowering, accumulator state, short-circuit cleanup, and final result emission."""

    __slots__ = (
        '__weakref__',
        '_branch_targets',
        '_coercer',
        '_container',
        '_default_entry',
        '_default_owned_ref',
        '_first_ins',
        '_frames',
        '_graph',
        '_reducer',
        '_scopes',
        '_short_in',
        '_short_vals',
        '_start_blk',
    )

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            frames: FrameStateModel,
            coercer: ValueCoercer,
            first_ins: DecodedInstr,
            reducer: object,
            branch_targets: tuple[str, str] | None,
            start_blk: Block,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._frames = frames
        self._coercer = coercer
        self._first_ins = first_ins
        self._reducer = reducer
        self._branch_targets = branch_targets
        self._start_blk = start_blk
        self._container: Value | None = None
        self._default_entry: Entry | None = None
        self._default_owned_ref: Value | None = None
        self._short_in: list[tuple[Block, bool]] = []
        self._short_vals: list[tuple[Block, Value]] = []

    def reset(self, start_blk: Block) -> None:
        self._start_blk = start_blk
        self._container = None
        self._default_entry = None
        self._default_owned_ref = None
        self._short_in = []
        self._short_vals = []

    def tracks_has(self, sum_rep: Rep) -> bool:
        return self._reducer in (min, max) or (self._reducer is sum and sum_rep is Rep.FLOAT)

    def tracks_comp(self, sum_rep: Rep) -> bool:
        return self._reducer is sum and sum_rep is Rep.FLOAT

    def set_default(self, def_entry: Entry, extra_drops: list[Value]) -> None:
        self._default_entry = def_entry
        if (
            def_entry.owned and
            def_entry.value.rep is Rep.REF and
            not isinstance(def_entry.value, (Const, Null, BoxBool))
        ):
            self._default_owned_ref = def_entry.value
            extra_drops.append(def_entry.value)

    def init_container(self, extra_drops: list[Value]) -> None:
        self._container = None
        if self._reducer is tuple or self._reducer is list:
            self._container = self._graph.emit_at(BuildList(args=[], owned=()))
            extra_drops.append(self._container)

        elif self._reducer is set:
            self._container = self._graph.emit_at(BuildEmptySet())
            extra_drops.append(self._container)

    def init_accumulators(self, sum_rep: Rep) -> tuple[Value | None, Value | None, Value | None]:
        if self._reducer is not sum and self._reducer is not min and self._reducer is not max:
            return None, None, None

        graph = self._graph
        cur_acc: Value = (
            graph.emit_at(ConstFloat(obj=0.0))
            if sum_rep is Rep.FLOAT else
            graph.emit_at(ConstInt(value=0))
        )
        cur_has = graph.emit_at(ConstBool(value=False)) if self.tracks_has(sum_rep) else None
        cur_comp = graph.emit_at(ConstFloat(obj=0.0)) if self.tracks_comp(sum_rep) else None
        return cur_acc, cur_has, cur_comp

    def bool_of_entry(self, en: Entry, leave_state: FrameState) -> Value:
        graph = self._graph
        v = en.value
        if isinstance(v, VirtualTuple):
            return graph.emit_at(ConstBool(value=bool(v.args)))
        if v.rep is Rep.BOOL:
            return v
        if v.rep is Rep.INT:
            z = graph.emit_at(ConstInt(value=0))
            return graph.emit_at(IntCompare(cond='ne', args=[v, z]))
        if v.rep is Rep.FLOAT:
            z_f = graph.emit_at(ConstFloat(obj=0.0))
            return graph.emit_at(FloatCompare(cond='ne', args=[v, z_f]))
        if isinstance(v, Const) and type_in(type(v.obj), (bool, int, float, str, type(None))):
            return graph.emit_at(ConstBool(value=bool(v.obj)))
        kt_y = self._frames.known_type(v)
        if kt_y is bool:
            return graph.emit_at(IsTrue(args=[v]))
        if type_in(kt_y, (int, float, str, list, tuple, dict, set, bytes)):
            return graph.emit_at(Truth(kind=kt_y, args=[v]))
        return graph.emit_at(BoolOf(args=[v], state=leave_state))

    def emit_short_cleanup(self, short_b: Block, active_d_own: Value | None) -> None:
        graph = self._graph
        if active_d_own is not None:
            graph.emit_at(Close(args=[active_d_own]), block=short_b)
        if self._default_owned_ref is not None:
            graph.emit_at(Close(args=[self._default_owned_ref]), block=short_b)

    def emit_yield(
            self,
            ctx_cur: Inline,
            sum_rep: Rep,
            cur_acc: Value | None,
            cur_has: Value | None,
            cur_comp: Value | None,
            loop_state: FrameState,
            active_d_own: Value | None,
            latch_in: list[LatchEdge],
            *,
            in_loop: bool,
    ) -> None:
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        if ctx_cur.ran_python or ctx_cur.done or ctx_cur.callouts > 0:
            raise NotInlinedError('genexpr body not pure')

        y_entry = frames.state.stack.pop()
        hb_now = graph.cur
        y_owned_ref = (
            y_entry.value
            if y_entry.owned and y_entry.value.rep is Rep.REF else
            None
        )
        y_state = yield_leave_state(frames.state, ctx_cur, loop_state, y_owned_ref)

        if self._reducer is next:
            self._emit_yield_next(hb_now, ctx_cur, y_entry, loop_state, active_d_own)
            return

        if self._reducer is tuple or self._reducer is list:
            if isinstance(y_entry.value, (VirtualBoundMethod, VirtualFunc)):
                raise NotInlinedError('genexpr tuple/list bound method')
            obj_e = frames.as_object(y_entry)
            graph.emit_at(ListAppend(
                args=[check.not_none(self._container), obj_e.value],
                owned=obj_e.owned,
            ))
            release_body_locals(graph, scopes, frames, hb_now, frames.state, ctx_cur, loop_state)
            latch_in.append((hb_now, None, None, None))
            return

        if self._reducer is set:
            self._emit_yield_set(hb_now, ctx_cur, y_entry, y_state, loop_state, latch_in)
            return

        if self._reducer in (sum, min, max):
            self._emit_yield_numeric(
                hb_now,
                ctx_cur,
                y_entry,
                y_state,
                sum_rep,
                cur_acc,
                cur_has,
                cur_comp,
                loop_state,
                latch_in,
                in_loop=in_loop,
            )
            return

        bcond = self.bool_of_entry(y_entry, y_state)
        if (
            y_entry.owned and
            y_entry.value.rep is Rep.REF and
            not isinstance(y_entry.value, (Const, Null, BoxBool))
        ):
            graph.emit_at(Close(args=[y_entry.value]))

        release_body_locals(graph, scopes, frames, hb_now, frames.state, ctx_cur, loop_state)
        short_b = graph.graph.new_block('gx_short')
        short_b.loop = self._start_blk.loop
        short_b.preds = [hb_now]
        self.emit_short_cleanup(short_b, active_d_own)
        cont_b = graph.graph.new_block('gx_cont')
        cont_b.loop = in_loop
        cont_b.preds = [hb_now]
        if self._reducer is any:
            hb_now.term = Branch(cond=bcond, then=short_b, orelse=cont_b)
            self._short_in.append((short_b, True))
        else:
            hb_now.term = Branch(cond=bcond, then=cont_b, orelse=short_b)
            self._short_in.append((short_b, False))

        latch_in.append((cont_b, None, None, None))

    def _emit_yield_next(
            self,
            hb_now: Block,
            ctx_cur: Inline,
            y_entry: Entry,
            loop_state: FrameState,
            active_d_own: Value | None,
    ) -> None:
        graph = self._graph
        frames = self._frames
        if isinstance(y_entry.value, (VirtualBoundMethod, VirtualFunc)):
            raise NotInlinedError('genexpr next virtual callable')

        if isinstance(y_entry.value, VirtualTuple):
            y_entry = frames.as_object(y_entry)

        if y_entry.value.rep is not Rep.REF:
            y_obj = frames.as_object(y_entry)
            y_val = y_obj.value
            if isinstance(y_val, (Const, Null, BoxBool)):
                y_val = graph.emit_at(Dup(args=[y_val]))

        elif y_entry.owned:
            y_val = y_entry.value
            if isinstance(y_val, (Const, Null, BoxBool)):
                y_val = graph.emit_at(Dup(args=[y_val]))

        else:
            stolen_li: int | None = None
            for li in sorted(ctx_cur.owned_locals):
                if (
                    frames.state.locals[li] is y_entry.value and
                    y_entry.value not in ctx_cur.deferred and
                    sum(1 for li2 in ctx_cur.owned_locals if frames.state.locals[li2] is y_entry.value) == 1
                ):
                    stolen_li = li
                    break
            if stolen_li is not None:
                ctx_cur.owned_locals.remove(stolen_li)
                y_val = y_entry.value
            else:
                y_val = graph.emit_at(Dup(args=[y_entry.value]))

        release_body_locals(graph, self._scopes, frames, hb_now, frames.state, ctx_cur, loop_state, extra_drop=y_val)
        self.emit_short_cleanup(hb_now, active_d_own)
        self._short_vals.append((hb_now, y_val))

    def _emit_yield_set(
            self,
            hb_now: Block,
            ctx_cur: Inline,
            y_entry: Entry,
            y_state: FrameState,
            loop_state: FrameState,
            latch_in: list[LatchEdge],
    ) -> None:
        graph = self._graph
        frames = self._frames
        if y_entry.value.rep is Rep.INT:
            graph.emit_at(SetAdd(
                key_type=int,
                args=[check.not_none(self._container), y_entry.value],
                state=y_state,
            ))
        else:
            if isinstance(y_entry.value, (VirtualEmptyDict, VirtualDict, VirtualBoundMethod, VirtualFunc)):
                raise NotInlinedError('genexpr set unhashable virtual')
            obj_e = frames.as_object(y_entry)
            kt_s = frames.known_type(obj_e.value)
            if kt_s is not None and not type_in(kt_s, SET_PURE_STATIC):
                raise NotInlinedError('genexpr set non-pure static key')
            obj_state = yield_leave_state(
                frames.state,
                ctx_cur,
                loop_state,
                obj_e.value if obj_e.owned and obj_e.value.rep is Rep.REF else None,
            )
            key_t = kt_s if (kt_s is int or kt_s is str) else None
            graph.emit_at(SetAdd(
                key_type=key_t,
                args=[check.not_none(self._container), obj_e.value],
                state=obj_state,
            ))
            if (
                obj_e.owned and
                obj_e.value.rep is Rep.REF and
                not isinstance(obj_e.value, (Const, Null, BoxBool))
            ):
                graph.emit_at(Close(args=[obj_e.value]))

        release_body_locals(graph, self._scopes, frames, hb_now, frames.state, ctx_cur, loop_state)
        latch_in.append((hb_now, None, None, None))

    def _emit_yield_numeric(
            self,
            hb_now: Block,
            ctx_cur: Inline,
            y_entry: Entry,
            y_state: FrameState,
            sum_rep: Rep,
            cur_acc: Value | None,
            cur_has: Value | None,
            cur_comp: Value | None,
            loop_state: FrameState,
            latch_in: list[LatchEdge],
            *,
            in_loop: bool,
    ) -> None:
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        coercer = self._coercer

        if isinstance(y_entry.value, VirtualTuple):
            raise NotInlinedError('genexpr numeric virtual tuple')

        if self._reducer is min or self._reducer is max:
            kt_m = frames.known_type(y_entry.value)
            if y_entry.value.rep is Rep.REF and kt_m is not int and kt_m is not float and kt_m is not None:
                raise NotInlinedError('genexpr minmax non-numeric static')
            if (
                y_entry.value.rep is Rep.REF and
                kt_m is None and
                self._first_ins.offset in scopes.despecialized
            ):
                raise NotInlinedError('genexpr minmax despecialized')

        if sum_rep is Rep.INT:
            if y_entry.value.rep is Rep.FLOAT or frames.known_type(y_entry.value) is float:
                raise RetryFloatError
            yv = coercer.int_of(y_entry, y_state)
            coercer.release_number(y_entry)
            y_state_after = yield_leave_state(frames.state, ctx_cur, loop_state)
            if self._reducer is sum:
                acc_next: Value = graph.emit_at(IntBinary(
                    op='add', args=[check.not_none(cur_acc), yv], state=y_state_after,
                ))
                release_body_locals(graph, scopes, frames, hb_now, frames.state, ctx_cur, loop_state)
                latch_in.append((hb_now, acc_next, None, None))
                return
        else:
            if self._reducer is sum and (
                y_entry.value.rep is Rep.INT or frames.known_type(y_entry.value) is int
            ):
                raise NotInlinedError('genexpr mixed int/float sum')
            yv = coercer.float_of(y_entry, float, y_state)
            coercer.release_number(y_entry)
            if self._reducer is sum:
                # Match CPython 3.15 Python/bltinmodule.c:cs_add (Neumaier compensated float summation).
                hi_p = check.not_none(cur_acc)
                lo_p = check.not_none(cur_comp)
                t_v = graph.emit_at(FloatBinary(op='add', args=[hi_p, yv]), block=hb_now)
                abs_hi = graph.emit_at(FloatAbs(args=[hi_p]), block=hb_now)
                abs_yv = graph.emit_at(FloatAbs(args=[yv]), block=hb_now)
                hi_ge = graph.emit_at(FloatCompare(cond='ge', args=[abs_hi, abs_yv]), block=hb_now)
                true_s = graph.emit_at(ConstBool(value=True), block=hb_now)
                release_body_locals(graph, scopes, frames, hb_now, frames.state, ctx_cur, loop_state)

                ge_blk = graph.graph.new_block('gx_cs_ge')
                ge_blk.loop = in_loop
                ge_blk.preds = [hb_now]
                lt_blk = graph.graph.new_block('gx_cs_lt')
                lt_blk.loop = in_loop
                lt_blk.preds = [hb_now]
                hb_now.term = Branch(cond=hi_ge, then=ge_blk, orelse=lt_blk)

                d_ge = graph.emit_at(FloatBinary(op='sub', args=[hi_p, t_v]), block=ge_blk)
                e_ge = graph.emit_at(FloatBinary(op='add', args=[d_ge, yv]), block=ge_blk)
                lo_ge = graph.emit_at(FloatBinary(op='add', args=[lo_p, e_ge]), block=ge_blk)

                d_lt = graph.emit_at(FloatBinary(op='sub', args=[yv, t_v]), block=lt_blk)
                e_lt = graph.emit_at(FloatBinary(op='add', args=[d_lt, hi_p]), block=lt_blk)
                lo_lt = graph.emit_at(FloatBinary(op='add', args=[lo_p, e_lt]), block=lt_blk)

                latch_in.append((ge_blk, t_v, true_s, lo_ge))
                latch_in.append((lt_blk, t_v, true_s, lo_lt))
                return

        # `min` / `max`: update accumulator when `not cur_has` or `yv < cur_acc` / `yv > cur_acc`.
        release_body_locals(graph, scopes, frames, hb_now, frames.state, ctx_cur, loop_state)
        acc_p = check.not_none(cur_acc)
        has_p = check.not_none(cur_has)
        true_v = graph.emit_at(ConstBool(value=True), block=hb_now)
        cmp_blk = graph.graph.new_block('gx_mm_cmp')
        cmp_blk.loop = in_loop
        cmp_blk.preds = [hb_now]
        take_blk = graph.graph.new_block('gx_mm_take')
        take_blk.loop = in_loop
        keep_blk = graph.graph.new_block('gx_mm_keep')
        keep_blk.loop = in_loop
        hb_now.term = Branch(cond=has_p, then=cmp_blk, orelse=take_blk)
        cmp_op = 'lt' if self._reducer is min else 'gt'
        if sum_rep is Rep.INT:
            better: Value = graph.emit_at(IntCompare(cond=cmp_op, args=[yv, acc_p]), block=cmp_blk)
        else:
            better = graph.emit_at(FloatCompare(cond=cmp_op, args=[yv, acc_p]), block=cmp_blk)
        cmp_blk.term = Branch(cond=better, then=take_blk, orelse=keep_blk)
        take_blk.preds = [hb_now, cmp_blk]
        keep_blk.preds = [cmp_blk]
        latch_in.append((take_blk, yv, true_v, None))
        latch_in.append((keep_blk, acc_p, true_v, None))

    def join_latch(
            self,
            sum_rep: Rep,
            target_blk: Block,
            latch_in: ta.Sequence[LatchEdge],
            *,
            tracks_has: bool,
            tracks_comp: bool,
    ) -> tuple[Value | None, Value | None, Value | None]:
        graph = self._graph
        target_blk.preds = [b_l for b_l, _, _, _ in latch_in]
        for b_l, _, _, _ in latch_in:
            b_l.term = Jump(target=target_blk)

        acc_out: Value | None = None
        has_out: Value | None = None
        comp_out: Value | None = None
        if self._reducer in (sum, min, max):
            if len(latch_in) == 1:
                acc_out = check.not_none(latch_in[0][1])
            else:
                acc_lphi = ta.cast(Phi, graph.graph.add(Phi(rep=sum_rep)))
                acc_lphi.incoming.extend(check.not_none(v_a) for _, v_a, _, _ in latch_in)
                target_blk.phis.append(acc_lphi)
                acc_out = acc_lphi
            if tracks_has:
                if len(latch_in) == 1:
                    has_out = check.not_none(latch_in[0][2])
                else:
                    has_lphi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.BOOL)))
                    has_lphi.incoming.extend(check.not_none(v_h) for _, _, v_h, _ in latch_in)
                    target_blk.phis.append(has_lphi)
                    has_out = has_lphi
            if tracks_comp:
                if len(latch_in) == 1:
                    comp_out = check.not_none(latch_in[0][3])
                else:
                    comp_lphi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.FLOAT)))
                    comp_lphi.incoming.extend(check.not_none(v_c) for _, _, _, v_c in latch_in)
                    target_blk.phis.append(comp_lphi)
                    comp_out = comp_lphi
        return acc_out, has_out, comp_out

    def merge_short_block(self) -> Block | None:
        if not self._short_in:
            return None
        if len(self._short_in) == 1:
            return self._short_in[0][0]
        short_blk = self._graph.graph.new_block('genexpr short')
        short_blk.loop = self._start_blk.loop
        short_blk.preds = [sb for sb, _ in self._short_in]
        for sb, _ in self._short_in:
            sb.term = Jump(target=short_blk)
        return short_blk

    def finalize_result(
            self,
            call0_state: FrameState,
            base_loop_state: FrameState,
            sum_rep: Rep,
            exhausted_blk: Block | None,
            final_acc: Value | None,
            final_has: Value | None,
            final_comp: Value | None,
    ) -> tuple[Block | None, Value | None]:
        graph = self._graph
        if self._branch_targets is not None:
            return exhausted_blk, None

        if self._reducer is next:
            arms: list[tuple[Block, Value]] = list(self._short_vals)
            if self._default_entry is None:
                if exhausted_blk is not None:
                    exhausted_blk.term = Leave(state=call0_state)
                if not arms:
                    raise NotInlinedError('next genexpr always exhausted')

            elif exhausted_blk is not None:
                graph.cur = exhausted_blk
                def_e = self._default_entry
                if def_e.value.rep is not Rep.REF:
                    def_obj = self._frames.as_object(def_e).value
                    if isinstance(def_obj, (Const, Null, BoxBool)):
                        def_obj = graph.emit_at(Dup(args=[def_obj]), block=exhausted_blk)

                elif def_e.owned:
                    def_obj = def_e.value
                    if isinstance(def_obj, (Const, Null, BoxBool)):
                        def_obj = graph.emit_at(Dup(args=[def_obj]), block=exhausted_blk)

                else:
                    def_obj = graph.emit_at(Dup(args=[def_e.value]), block=exhausted_blk)
                arms.append((exhausted_blk, def_obj))

            if len(arms) == 1:
                return arms[0][0], arms[0][1]

            done_n = graph.graph.new_block('genexpr next join')
            done_n.loop = self._start_blk.loop
            res_phi_n = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.REF)))
            for ab, av in arms:
                ab.term = Jump(target=done_n)
                done_n.preds.append(ab)
                res_phi_n.incoming.append(av)
            done_n.phis.append(res_phi_n)
            return done_n, res_phi_n

        ex_b = check.not_none(exhausted_blk)
        if self._reducer is sum:
            if sum_rep is Rep.FLOAT:
                done_sf = graph.graph.new_block('genexpr sum float ok')
                done_sf.loop = ex_b.loop
                done_sf.preds = [ex_b]
                empty_sf = graph.graph.new_block('genexpr empty float')
                empty_sf.loop = ex_b.loop
                empty_sf.preds = [ex_b]
                empty_sf.term = Leave(state=call0_state)
                ex_b.term = Branch(cond=check.not_none(final_has), then=done_sf, orelse=empty_sf)

                # Match CPython 3.15 Python/bltinmodule.c:cs_to_double(hi, lo):
                #   if lo != 0.0 and isfinite(lo): return hi + lo; else return hi
                hi_f = check.not_none(final_acc)
                lo_f = check.not_none(final_comp)
                abs_lo = graph.emit_at(FloatAbs(args=[lo_f]), block=done_sf)
                z_f = graph.emit_at(ConstFloat(obj=0.0), block=done_sf)
                inf_obj = float('inf')
                graph.pin(inf_obj)
                inf_f = graph.emit_at(ConstFloat(obj=inf_obj), block=done_sf)
                gt_zero = graph.emit_at(FloatCompare(cond='gt', args=[abs_lo, z_f]), block=done_sf)

                chk_fin = graph.graph.new_block('genexpr sum float fin')
                chk_fin.loop = ex_b.loop
                chk_fin.preds = [done_sf]
                add_lo = graph.graph.new_block('genexpr sum float addlo')
                add_lo.loop = ex_b.loop
                keep_hi = graph.graph.new_block('genexpr sum float keep')
                keep_hi.loop = ex_b.loop
                join_sf = graph.graph.new_block('genexpr sum float ret')
                join_sf.loop = ex_b.loop

                done_sf.term = Branch(cond=gt_zero, then=chk_fin, orelse=keep_hi)
                lt_inf = graph.emit_at(FloatCompare(cond='lt', args=[abs_lo, inf_f]), block=chk_fin)
                chk_fin.term = Branch(cond=lt_inf, then=add_lo, orelse=keep_hi)
                add_lo.preds = [chk_fin]
                summed = graph.emit_at(FloatBinary(op='add', args=[hi_f, lo_f]), block=add_lo)
                add_lo.term = Jump(target=join_sf)
                keep_hi.preds = [done_sf, chk_fin]
                keep_hi.term = Jump(target=join_sf)
                join_sf.preds = [keep_hi, add_lo]
                ret_phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.FLOAT)))
                ret_phi.incoming.extend((hi_f, summed))
                join_sf.phis.append(ret_phi)
                return join_sf, ret_phi
            return ex_b, check.not_none(final_acc)

        if self._reducer in (min, max):
            done_mm = graph.graph.new_block('genexpr minmax ok')
            done_mm.loop = ex_b.loop
            done_mm.preds = [ex_b]
            empty_mm = graph.graph.new_block('genexpr minmax empty')
            empty_mm.loop = ex_b.loop
            empty_mm.preds = [ex_b]
            empty_mm.term = Leave(state=call0_state)
            ex_b.term = Branch(cond=check.not_none(final_has), then=done_mm, orelse=empty_mm)
            return done_mm, check.not_none(final_acc)

        if self._reducer is set or self._reducer is list:
            return ex_b, check.not_none(self._container)

        if self._reducer is tuple:
            lst = check.not_none(self._container)
            tup = graph.emit_at(ListToTuple(args=[lst], state=base_loop_state), block=ex_b)
            graph.emit_at(Close(args=[lst]), block=ex_b)
            return ex_b, tup

        if not self._short_in:
            res_val = graph.emit_at(ConstBool(value=(self._reducer is all)), block=ex_b)
            return ex_b, res_val

        done_blk = graph.graph.new_block('genexpr join')
        done_blk.loop = self._start_blk.loop
        ex_val = graph.emit_at(ConstBool(value=(self._reducer is all)), block=ex_b)
        ex_b.term = Jump(target=done_blk)
        done_blk.preds = [ex_b]
        res_phi = ta.cast(Phi, graph.graph.add(Phi(rep=Rep.BOOL)))
        res_phi.incoming.append(ex_val)
        for sb, sval in self._short_in:
            sv = graph.emit_at(ConstBool(value=sval), block=sb)
            sb.term = Jump(target=done_blk)
            done_blk.preds.append(sb)
            res_phi.incoming.append(sv)
        done_blk.phis.append(res_phi)
        return done_blk, res_phi
