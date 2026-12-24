"""
Bytecode to the graph: thin acyclic `Lifter` orchestrator wiring the 8-layer lifting collaborator DAG.

Collaborator dependency DAG (strictly acyclic — zero back-edges, zero `dispose()` needed):
  Layer 0: `InliningConfig`, `LiftInputs`, `_LiftState`
  Layer 1: `LiftContext(Lifting)`
  Layer 2: `ArrayTypeInferrer`, `Recorder`, `LeafRules`
  Layer 3: `JoinAndLoopLifter`
  Layer 4: `Splicer`
  Layer 5: `AttributeRules`, `BuiltinRules`, `CallRules`, `ArithLifter`, `ContainerAndOpLifter`
  Layer 6: `Inliner`
  Layer 7: `ControlLifter`
  Layer 8: `Lifter` (passes `self.lift_instr` at call time only; never stored on any collaborator)
"""
import sys
import types
import typing as ta

from ....bytecode.decoding import DecodedCode
from ....bytecode.decoding import DecodedInstr
from ....sites.handlers import HandlerLandingInfo
from ....utils import check
from ....utils import dataclasses as dc
from ...ir.graphs import Block
from ...ir.graphs import Dispatch
from ...ir.graphs import Graph
from ...ir.graphs import Jump
from ...ir.graphs import ResumePoint
from ...ir.ops import LoadLocal
from ...matching import CompiledMatcher
from ...profiling.kinds.callees import Callees
from ...profiling.kinds.operand_types import OperandTypes
from ...profiling.kinds.receivers import Receivers
from ...profiling.profile import Profile
from ...profiling.recording import Recorder
from ...profiling.recording import Recording
from ..attributes import AttributeRules
from ..bigints import infer_profile_big_ints
from ..builtins import BuiltinRules
from ..calls import CallRules
from ..errors import HirUnsupportedError
from ..inlining import DEFAULT_INLINING_CONFIG
from ..inlining import Inliner
from ..inlining import InliningConfig
from ..inlining import Splicer
from ..leaves import LeafRules
from ..plans import NO_CALL_PLANS
from ..plans import CallPlans
from ..tracking import NO_SPLICED_SITES
from ..tracking import UNBOUND
from ..tracking import Local
from ..tracking import NotInlinedError
from ..tracking import SplicedSites
from ..tracking import State
from .arith import ArithLifter
from .arrays import ArrayTypeInferrer
from .constants import _CO_VARARGS
from .constants import _CO_VARKEYWORDS
from .constants import _SPECULATED
from .constants import _phi_preserves_type
from .containers import ContainerAndOpLifter
from .context import LiftContext
from .context import LiftInputs
from .control import ControlLifter
from .instrrules import default_instr_matcher
from .joins import JoinAndLoopLifter


##


def _resolve_inlining_config(config: InliningConfig | None) -> InliningConfig:
    if config is not None:
        return config

    pkg = sys.modules.get(check.not_none(__package__))
    if pkg is None:
        return DEFAULT_INLINING_CONFIG

    d = DEFAULT_INLINING_CONFIG
    uncond = int(getattr(pkg, 'MAX_UNCONDITIONAL_CALLOUTS', d.max_unconditional_callouts))
    mono = int(getattr(pkg, 'MAX_MONO_CALLOUTS', d.max_mono_callouts))
    cond = int(getattr(pkg, 'MAX_CONDITIONAL_CALLOUTS', d.max_conditional_callouts))
    loop = int(getattr(pkg, 'MAX_LOOP_CALLOUTS', d.max_loop_callouts))
    varargs = int(getattr(pkg, 'MAX_VARARGS_WRAPPER_OPS', d.max_varargs_wrapper_ops))
    if (
            uncond == d.max_unconditional_callouts and
            mono == d.max_mono_callouts and
            cond == d.max_conditional_callouts and
            loop == d.max_loop_callouts and
            varargs == d.max_varargs_wrapper_ops
    ):
        return d

    return dc.replace(
        d,
        max_unconditional_callouts=uncond,
        max_mono_callouts=mono,
        max_conditional_callouts=cond,
        max_loop_callouts=loop,
        max_varargs_wrapper_ops=varargs,
    )


class Lifter:
    """Thin Layer-8 orchestrator driving the strictly acyclic lifting collaborator DAG."""

    def __init__(
            self,
            code: types.CodeType,
            decoded: DecodedCode,
            *,
            nlocalsplus: int,
            profile: Profile,
            profiles: ta.Callable[[types.CodeType], Profile | None] | None = None,
            observed: bool = False,
            dicts: tuple[dict, dict] | None = None,
            watched: bool = False,
            despecialize: ta.AbstractSet[int] = frozenset(),
            big_ints: ta.AbstractSet[int] = frozenset(),
            managed_dict: ta.AbstractSet[int] = frozenset(),
            calls: CallPlans = NO_CALL_PLANS,
            plan_callee: ta.Callable[
                [types.CodeType, Profile, DecodedCode],
                tuple[CallPlans, ta.Sequence[object]],
            ] | None = None,
            spliced: SplicedSites = NO_SPLICED_SITES,
            recording: Recording | None = None,
            speculates: bool = True,
            direct_entries: bool = True,
            runnable: ta.Callable[[DecodedInstr], bool] | None = None,
            calls_python: ta.Callable[[DecodedInstr], bool] | None = None,
            check_abort: ta.Callable[[], None] | None = None,
            frameless_cache: dict[int, bool] | None = None,
            unboxed_sig_cache: dict[int, int] | None = None,
            allow_instrumented: bool = False,
            inlining: InliningConfig | None = None,
            instr_matcher: CompiledMatcher | None = None,
            control_matcher: CompiledMatcher | None = None,
    ) -> None:
        super().__init__()

        has_recording = recording is not None and bool(recording.probes)
        counted_offsets: ta.AbstractSet[int] = (
            recording.only.get('executions', frozenset())
            if has_recording and recording is not None else
            frozenset()
        )
        inferred_big = infer_profile_big_ints(code, decoded, profile) if speculates else frozenset()
        inputs = LiftInputs(
            code=code,
            decoded=decoded,
            nlocalsplus=nlocalsplus,
            profile=profile,
            profiles=profiles,
            observed=observed,
            dicts=dicts,
            watched=watched,
            despecialized=frozenset(despecialize),
            big_ints=frozenset(big_ints) | inferred_big,
            managed_dict=frozenset(managed_dict),
            calls=calls,
            plan_callee=plan_callee,
            spliced=spliced,
            speculates=speculates,
            direct_entries=direct_entries,
            runnable=runnable,
            calls_python=calls_python,
            check_abort=check_abort,
            frameless_cache=frameless_cache,
            unboxed_sig_cache=unboxed_sig_cache,
            allow_instrumented=allow_instrumented,
            inlining=_resolve_inlining_config(inlining),
            is_recording=has_recording,
            counted_splice_offsets=counted_offsets,
        )

        # Layer 1
        ctx = LiftContext(inputs)
        self._ctx = ctx

        # Layer 2
        self._arrays = ArrayTypeInferrer(ctx)
        self._leaves = LeafRules(ctx)
        self._recorder = Recorder(ctx, recording) if has_recording and recording is not None else None

        # Layer 3
        self._joins = JoinAndLoopLifter(ctx, self._arrays)

        # Layer 4
        self._splicer = Splicer(ctx, self._joins)

        # Layer 5
        self._attributes = AttributeRules(ctx, self._splicer)
        self._builtins = BuiltinRules(ctx, self._arrays, self._splicer)
        self._calls = CallRules(ctx, self._splicer)
        self._arith = ArithLifter(ctx, self._splicer, self._builtins, self._leaves)
        self._containers = ContainerAndOpLifter(ctx, self._builtins, self._leaves)

        # Layer 6
        self._inliner = Inliner(ctx, self._joins, self._splicer, self._calls)

        # Layer 7
        self._control = ControlLifter(
            ctx,
            self._joins,
            self._splicer,
            self._recorder,
            control_matcher=control_matcher,
        )

        # Layer 8 dispatch
        matcher = instr_matcher if instr_matcher is not None else default_instr_matcher()
        self._instr_matcher = matcher
        self._instr_table = matcher.table
        self._instr_fallback = matcher.fallback

    # Public collaborator accessors (used by `instrrules.py`)

    @property
    def ctx(self) -> LiftContext:
        return self._ctx

    @property
    def leaves(self) -> LeafRules:
        return self._leaves

    @property
    def attributes(self) -> AttributeRules:
        return self._attributes

    @property
    def builtins(self) -> BuiltinRules:
        return self._builtins

    @property
    def calls(self) -> CallRules:
        return self._calls

    @property
    def arith(self) -> ArithLifter:
        return self._arith

    @property
    def containers(self) -> ContainerAndOpLifter:
        return self._containers

    @property
    def inliner(self) -> Inliner:
        return self._inliner

    # Instruction dispatch

    def lift_instr(self, instr: DecodedInstr) -> None:
        ctx = self._ctx
        name = instr.opinfo.name
        code_id = id(ctx.code)
        if ctx.null_done is not None:
            done, ctx.null_done = ctx.null_done, None
            if done != (code_id, instr.offset) or name != 'PUSH_NULL':
                raise HirUnsupportedError('fused', f'{name} at {instr.offset} follows a read that took its PUSH_NULL')
            return

        if (code_id, instr.offset) in ctx.taken:
            ctx.taken.discard((code_id, instr.offset))
            return

        if self._recorder is not None:
            self._recorder.before(instr)

        if ctx.inline is None and instr.offset in ctx.despecialized and name in _SPECULATED:
            if name == 'CALL' and self._calls.call(instr, self.lift_instr, speculate=False):
                return
            if name == 'CALL_KW' and self._calls.call_kw(instr):
                return
            self._leaves.as_itself(instr)
            return

        if ctx.inline is not None and instr.offset in ctx.callee_despecialized and name in _SPECULATED:
            if name == 'CALL' and self._calls.call(instr, self.lift_instr, speculate=False):
                return
            if name == 'CALL_KW' and self._calls.call_kw(instr):
                return
            raise NotInlinedError('callee site despecialized')

        fn = self._instr_table.get(name)
        if fn is not None:
            fn(self, instr)
        elif (fb := self._instr_fallback) is not None:
            fb(self, instr)

    # Driver & partial-graph exception cleanup

    def lift(self) -> Graph:
        ctx = self._ctx
        ctrl = self._control
        code = ctx.code
        order = ctrl.order()
        resumed = ctx.resumed = any(block.instrs[-1].opinfo.control == 'yield' for block in order)
        ctx.handlers = {
            f'bb{instr.handler.target}'
            for block in order for instr in block.instrs
            if instr.handler is not None and f'bb{instr.handler.target}' in ctx.by_label
        }
        send_resumes: set[str] = {
            block.successors[0]
            for block in order
            if (
                resumed and
                block.instrs[-1].opinfo.control == 'send' and
                ctx.cut(block) is None and
                block.successors[0] in ctx.by_label and
                ctx.by_label[block.successors[0]].instrs[0].opinfo.name == 'END_SEND'
            )
        }
        for block in order:
            for succ in block.successors if ctx.cut(block) is None else ():
                ctx.preds[succ] = ctx.preds.get(succ, 0) + 1

        for label in ctx.handlers:
            ctx.preds[label] = ctx.preds.get(label, 0) + 1
        for label in send_resumes:
            ctx.preds[label] = ctx.preds.get(label, 0) + 1
        ctx.find_landings(order)
        landing_labels = {lbl for lbl, _, info in ctx.landings.values() if info.stop_exc_local < 0}
        stopval_landings = [
            (h_target, lbl, lbl.split(':', 1)[1], info)
            for h_target, (lbl, _, info) in sorted(ctx.landings.items())
            if info.stop_exc_local >= 0
        ]
        for label in landing_labels:
            ctx.preds[label] = ctx.preds.get(label, 0) + 1
        for _, _, orig_body_lbl, _ in stopval_landings:
            for succ in ctx.by_label[orig_body_lbl].successors:
                ctx.preds[succ] = ctx.preds.get(succ, 0) + 1

        entry_label = ctx.decoded.entry_label
        looped_entry = bool(ctx.preds.get(entry_label))
        if looped_entry:
            ctx.preds[entry_label] += 1

        argcount = (
            code.co_argcount +
            code.co_kwonlyargcount +
            (1 if code.co_flags & 0x04 else 0) +
            (1 if code.co_flags & 0x08 else 0)
        )
        never_called = frozenset(
            ins.offset
            for ins in ctx.decoded.instrs
            if ins.opinfo.name in ('CALL', 'CALL_KW') and
            (cal := ctx.profile.read(Callees, ins.offset)) is not None and
            cal.kind == 'never'
        ) if ctx.speculates else frozenset()
        never_profiled = frozenset(
            ins.offset
            for ins in ctx.decoded.instrs
            if (
                ((rec := ctx.profile.read(Receivers, ins.offset)) is not None and rec.things == 0) or
                ((ot := ctx.profile.read(OperandTypes, ins.offset)) is not None and all(s.types == 0 for s in ot))
            )
        ) if ctx.speculates else frozenset()
        graph = Graph(
            decoded=ctx.decoded,
            nlocalsplus=ctx.nlocalsplus,
            entry=None,  # type: ignore[arg-type]
            argcount=argcount,
            observed=ctx.observed,
            despecialized=ctx.despecialized,
            never_called=never_called,
            never_profiled=never_profiled,
        )
        ctx.init_graph(graph)

        loops = [
            (i.target, i.offset)
            for i in ctx.decoded.instrs
            if i.target is not None and i.target <= i.offset
        ]
        for block in order:
            hb = graph.new_block(block.label)
            hb.loop = any(lo <= block.offset <= hi for lo, hi in loops)
            ctx.blocks[block.label] = hb

        graph.entry = ctx.blocks[entry_label]
        start: Block | None = None
        if looped_entry:
            start = graph.entry = graph.new_block('start')

        if resumed or ctx.handlers:
            first = ctx.by_label[entry_label].instrs[0]
            ctx.dispatch_at = graph.new_block('dispatch')
            ctx.dispatch = Dispatch(start=graph.entry, start_offset=first.resume_offset)
            ctx.dispatch_at.term = ctx.dispatch
            graph.entry.preds = [ctx.dispatch_at]
            graph.entry = ctx.dispatch_at

        self._joins.scan_loops(order)
        for label in sorted(ctx.handlers):
            check.not_none(ctx.dispatch).handlers.append(
                ResumePoint(
                    ctx.by_label[label].offset,
                    ctrl.enter_from_frame(label, 'handler'),
                ),
            )

        for label in sorted(landing_labels):
            entry = ctx.landing_entries[label] = ctrl.enter_from_frame(label, 'landing')
            check.not_none(ctx.dispatch).landings.append(
                ResumePoint(
                    ctx.by_label[label].offset,
                    entry,
                ),
            )

        stopval_by_body: dict[str, list[tuple[Block, HandlerLandingInfo]]] = {}
        for _, key_lbl, orig_body_lbl, sinfo in stopval_landings:
            s_entry = ctx.landing_entries[key_lbl] = ctx.graph.new_block('landing_stopval')
            s_entry.preds = [check.not_none(ctx.dispatch_at)]
            s_entry.loop = ctx.blocks[orig_body_lbl].loop
            check.not_none(ctx.dispatch).landings.append(
                ResumePoint(
                    ctx.by_label[orig_body_lbl].offset,
                    s_entry,
                ),
            )
            stopval_by_body.setdefault(orig_body_lbl, []).append((s_entry, sinfo))

        for label in sorted(send_resumes):
            check.not_none(ctx.dispatch).resumes.append(
                ResumePoint(
                    ctx.by_label[label].offset,
                    ctrl.enter_from_frame(label, 'resume'),
                ),
            )

        ctx.cur = start if start is not None else ctx.blocks[entry_label]
        nargs = (
            code.co_argcount +
            code.co_kwonlyargcount +
            bool(code.co_flags & _CO_VARARGS) +
            bool(code.co_flags & _CO_VARKEYWORDS)
        )
        locals_: list[Local] = []
        for index in range(ctx.nlocalsplus):
            if index < nargs:
                locals_.append(ctx.emit(LoadLocal(index=index)))
            elif index < code.co_nlocals:
                locals_.append(UNBOUND)
            else:
                locals_.append(None)

        entered = State([], locals_, {}, {})
        if start is not None:
            start.term = Jump(target=self._joins.edge(start, entry_label, entered, two_way=False))
        else:
            ctx.entry_states[entry_label] = entered

        check_abort = ctx.inputs.check_abort
        for block in order:
            if check_abort is not None:
                check_abort()
            ctrl.block(block, self.lift_instr)
            if (sv_list := stopval_by_body.get(block.label)) is not None:
                for s_entry, sinfo in sv_list:
                    ctrl.lift_stop_value_landing(s_entry, block, sinfo, self.lift_instr)

        for phi, want_cls in ctx.typed_loop_phis.items():
            if not phi.incoming or not all(_phi_preserves_type(inc, phi, want_cls) for inc in phi.incoming):
                raise HirUnsupportedError('join', f'loop stack phi {phi.name} changed type')

        return graph

    def dispose_graph(self) -> None:
        """Dispose any partially constructed `Graph` when lifting aborts with an exception."""

        self._ctx.dispose_graph()


def lift(
        code: types.CodeType,
        decoded: DecodedCode,
        *,
        nlocalsplus: int,
        profile: Profile,
        profiles: ta.Callable[[types.CodeType], Profile | None] | None = None,
        observed: bool = False,
        dicts: tuple[dict, dict] | None = None,
        watched: bool = False,
        despecialize: ta.AbstractSet[int] = frozenset(),
        big_ints: ta.AbstractSet[int] = frozenset(),
        managed_dict: ta.AbstractSet[int] = frozenset(),
        calls: CallPlans = NO_CALL_PLANS,
        plan_callee: ta.Callable[
            [
                types.CodeType,
                Profile,
                DecodedCode,
            ],
            tuple[
                CallPlans,
                ta.Sequence[object],
            ],
        ] | None = None,
        spliced: SplicedSites = NO_SPLICED_SITES,
        recording: Recording | None = None,
        speculates: bool = True,
        direct_entries: bool = True,
        runnable: ta.Callable[[DecodedInstr], bool] | None = None,
        calls_python: ta.Callable[[DecodedInstr], bool] | None = None,
        check_abort: ta.Callable[[], None] | None = None,
        frameless_cache: dict[int, bool] | None = None,
        unboxed_sig_cache: dict[int, int] | None = None,
        allow_instrumented: bool = False,
        inlining: InliningConfig | None = None,
) -> Graph:
    lifter = Lifter(
        code,
        decoded,
        nlocalsplus=nlocalsplus,
        profile=profile,
        profiles=profiles,
        observed=observed,
        dicts=dicts,
        watched=watched,
        despecialize=despecialize,
        big_ints=big_ints,
        managed_dict=managed_dict,
        calls=calls,
        plan_callee=plan_callee,
        spliced=spliced,
        recording=recording,
        speculates=speculates,
        direct_entries=direct_entries,
        runnable=runnable,
        calls_python=calls_python,
        check_abort=check_abort,
        frameless_cache=frameless_cache,
        unboxed_sig_cache=unboxed_sig_cache,
        allow_instrumented=allow_instrumented,
        inlining=inlining,
    )
    try:
        return lifter.lift()
    except BaseException:
        lifter.dispose_graph()
        raise
