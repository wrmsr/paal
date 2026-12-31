"""
Bytecode to the graph: thin acyclic `Lifter` orchestrator wiring the 10-layer lifting capability DAG.

Collaborator dependency DAG (strictly acyclic - zero back-edges, zero `dispose()` on collaborators):
  Layer 0: `LiftTarget`, `LiftFeedback`, `LiftEnvironment`, `LiftCallbacks`, `InliningConfig`,
           `InliningState`, `CfgState`
  Layer 1: `GraphEmitter` (`StandardGraphEmitter`), `LiftScopeStack` (`StandardLiftScopeStack`)
  Layer 2: `CompilePolicy` (`StandardCompilePolicy`), `FrameStateModel` (`StandardFrameStateModel`),
           `ArrayTypeInferrer`
  Layer 3: `ValueCoercer` (`StandardValueCoercer`), `FrameEffects` (`StandardFrameEffects`),
           `Recorder`, `LeafRules`
  Layer 4: `LandingBranchPolicy` (`StandardLandingBranchPolicy`), `LocalsLifter`, `JoinAndLoopLifter`
  Layer 5: `Splicer`
  Layer 6: `AttributeRules`, `BuiltinRules`, `CallRules`, `ArithLifter`, `ContainerAndOpLifter`
  Layer 7: `Inliner`
  Layer 8: `ControlLifter`
  Layer 9: `Lifter` (passes `self.lift_instr` at call time only; never stored on any collaborator)
"""
import typing as ta

from .... import _rt
from ....sites.handlers import HandlerLandingInfo
from ....utils import check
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
from ...profiling.recording import Recorder
from ..attributes import AttributeRules
from ..bigints import find_wide_chain_sites
from ..bigints import infer_profile_big_ints
from ..builtins import BuiltinRules
from ..calls import CallRules
from ..capabilities.branchpolicy import LandingBranchPolicy
from ..capabilities.branchpolicy import StandardLandingBranchPolicy
from ..capabilities.cfgstate import CfgState
from ..capabilities.coercer import StandardValueCoercer
from ..capabilities.coercer import ValueCoercer
from ..capabilities.constants import _CO_VARARGS
from ..capabilities.constants import _CO_VARKEYWORDS
from ..capabilities.constants import _phi_preserves_type
from ..capabilities.effects import FrameEffects
from ..capabilities.effects import StandardFrameEffects
from ..capabilities.framemodel import FrameStateModel
from ..capabilities.framemodel import StandardFrameStateModel
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.graphemit import StandardGraphEmitter
from ..capabilities.inliningstate import DEFAULT_INLINING_CONFIG
from ..capabilities.inliningstate import InliningState
from ..capabilities.inputs import DEFAULT_LIFT_CALLBACKS
from ..capabilities.inputs import DEFAULT_LIFT_ENVIRONMENT
from ..capabilities.inputs import DEFAULT_LIFT_FEEDBACK
from ..capabilities.inputs import LiftCallbacks
from ..capabilities.inputs import LiftEnvironment
from ..capabilities.inputs import LiftFeedback
from ..capabilities.inputs import LiftTarget
from ..capabilities.policy import CompilePolicy
from ..capabilities.policy import StandardCompilePolicy
from ..capabilities.scopes import LiftScope
from ..capabilities.scopes import LiftScopeStack
from ..capabilities.scopes import StandardLiftScopeStack
from ..errors import HirUnsupportedError
from ..inlining import Inliner
from ..inlining import Splicer
from ..inlining.planner import plan_caller_splices
from ..leaves import LeafRules
from ..tracking import UNBOUND
from ..tracking import Local
from ..tracking import State
from ..tracking import TypeFact
from .arith import ArithLifter
from .arrays import ArrayTypeInferrer
from .containers import ContainerAndOpLifter
from .control import ControlLifter
from .dispatch import InstrRuleCtx
from .instrrules import default_instr_matcher
from .joins import JoinAndLoopLifter
from .locals import LocalsLifter


##


class Lifter:
    """Thin Layer-9 orchestrator driving the strictly acyclic lifting capability DAG."""

    def __init__(
            self,
            target: LiftTarget,
            feedback: LiftFeedback = DEFAULT_LIFT_FEEDBACK,
            env: LiftEnvironment = DEFAULT_LIFT_ENVIRONMENT,
            callbacks: LiftCallbacks = DEFAULT_LIFT_CALLBACKS,
            *,
            instr_matcher: CompiledMatcher | None = None,
            control_matcher: CompiledMatcher | None = None,
    ) -> None:
        super().__init__()

        inlining_cfg = env.inlining if env.inlining is not None else DEFAULT_INLINING_CONFIG
        wide_sites = (
            find_wide_chain_sites(target.code, target.decoded, feedback.profile)
            if env.speculates and not env.observed else
            frozenset()
        )
        inferred_big = (
            infer_profile_big_ints(target.code, target.decoded, feedback.profile, wide_sites=wide_sites)
            if env.speculates else
            frozenset()
        )
        root_scope = LiftScope.make(
            code=target.code,
            decoded=target.decoded,
            profile=feedback.profile,
            call_plans=feedback.calls,
            big_ints=frozenset(feedback.big_ints) | inferred_big,
            wide_chain_sites=wide_sites,
            despecialized=frozenset(feedback.despecialized),
            managed_dict=frozenset(feedback.managed_dict),
        )

        # Layer 0

        self._inlining_state = InliningState()
        self._cfg = CfgState.for_decoded(target.decoded)

        # Layer 1

        self._graph: GraphEmitter = StandardGraphEmitter(self._inlining_state)
        self._scopes: LiftScopeStack = StandardLiftScopeStack(root_scope)

        # Layer 2

        self._policy: CompilePolicy = StandardCompilePolicy(
            target,
            feedback,
            env,
            callbacks,
            inlining_config=inlining_cfg,
            scopes=self._scopes,
        )

        self._frames: FrameStateModel = StandardFrameStateModel(
            self._graph,
            self._scopes,
            self._policy,
            self._cfg,
            self._inlining_state,
        )

        self._arrays = ArrayTypeInferrer(self._scopes)

        # Layer 3

        self._coercer: ValueCoercer = StandardValueCoercer(self._graph, self._frames)

        self._effects: FrameEffects = StandardFrameEffects(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._cfg,
            self._inlining_state,
        )

        self._recorder = (
            Recorder(self._graph, self._scopes, self._frames, feedback.recording)
            if self._policy.is_recording and feedback.recording is not None else
            None
        )

        self._leaves = LeafRules(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._effects,
        )

        # Layer 4

        self._branches: LandingBranchPolicy = StandardLandingBranchPolicy(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._effects,
            self._cfg,
        )

        self._locals = LocalsLifter(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._effects,
            self._cfg,
        )

        self._joins = JoinAndLoopLifter(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._effects,
            self._cfg,
            self._arrays,
        )

        # Layer 5

        self._splicer = Splicer(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._coercer,
            self._effects,
            self._branches,
            self._cfg,
            self._inlining_state,
            self._joins,
        )

        # Layer 6

        self._attributes = AttributeRules(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._coercer,
            self._effects,
            self._branches,
            self._splicer,
        )

        self._builtins = BuiltinRules(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._coercer,
            self._effects,
            self._branches,
            self._arrays,
            self._splicer,
        )

        self._calls = CallRules(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._coercer,
            self._effects,
            self._branches,
            self._cfg,
            self._splicer,
        )

        self._arith = ArithLifter(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._coercer,
            self._effects,
            self._splicer,
            self._builtins,
            self._leaves,
        )

        self._containers = ContainerAndOpLifter(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._coercer,
            self._effects,
            self._inlining_state,
            self._locals,
            self._builtins,
            self._leaves,
        )

        # Layer 7

        self._inliner = Inliner(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._effects,
            self._branches,
            self._cfg,
            self._inlining_state,
            self._joins,
            self._splicer,
            self._calls,
        )

        # Layer 8

        self._control = ControlLifter(
            self._graph,
            self._scopes,
            self._policy,
            self._frames,
            self._coercer,
            self._effects,
            self._branches,
            self._cfg,
            self._locals,
            self._joins,
            self._splicer,
            self._recorder,
            control_matcher=control_matcher,
        )

        # Layer 9 dispatch

        matcher = instr_matcher if instr_matcher is not None else default_instr_matcher()
        self._instr_matcher = matcher
        self._dispatch = InstrRuleCtx(
            graph=self._graph,
            scopes=self._scopes,
            policy=self._policy,
            frames=self._frames,
            effects=self._effects,
            locals_=self._locals,
            leaves=self._leaves,
            recorder=self._recorder,
            attributes=self._attributes,
            builtins=self._builtins,
            calls=self._calls,
            arith=self._arith,
            containers=self._containers,
            inliner=self._inliner,
            instr_table=matcher.table,
            instr_fallback=matcher.fallback,
        )

    # Driver & partial-graph exception cleanup

    def lift(self) -> Graph:
        graph_em = self._graph
        scopes = self._scopes
        policy = self._policy
        cfg = self._cfg
        ctrl = self._control
        code = scopes.code
        decoded = scopes.decoded
        order = ctrl.order()
        resumed = cfg.resumed = any(block.instrs[-1].opinfo.control == 'yield' for block in order)
        cfg.handlers = {
            f'bb{instr.handler.target}'
            for block in order for instr in block.instrs
            if instr.handler is not None and f'bb{instr.handler.target}' in cfg.by_label
        }
        send_resumes: set[str] = {
            block.successors[0]
            for block in order
            if (
                resumed and
                block.instrs[-1].opinfo.control == 'send' and
                cfg.cut(block) is None and
                block.successors[0] in cfg.by_label and
                cfg.by_label[block.successors[0]].instrs[0].opinfo.name == 'END_SEND'
            )
        }
        for block in order:
            for succ in block.successors if cfg.cut(block) is None else ():
                cfg.preds[succ] = cfg.preds.get(succ, 0) + 1

        for label in cfg.handlers:
            cfg.preds[label] = cfg.preds.get(label, 0) + 1
        for label in send_resumes:
            cfg.preds[label] = cfg.preds.get(label, 0) + 1
        self._branches.find_landings(order)
        landing_labels = {lbl for lbl, _, info in cfg.landings.values() if info.stop_exc_local < 0}
        stopval_landings = [
            (h_target, lbl, lbl.split(':', 1)[1], info)
            for h_target, (lbl, _, info) in sorted(cfg.landings.items())
            if info.stop_exc_local >= 0
        ]
        for label in landing_labels:
            cfg.preds[label] = cfg.preds.get(label, 0) + 1
        for _, _, orig_body_lbl, _ in stopval_landings:
            for succ in cfg.by_label[orig_body_lbl].successors:
                cfg.preds[succ] = cfg.preds.get(succ, 0) + 1

        entry_label = decoded.entry_label
        looped_entry = bool(cfg.preds.get(entry_label))
        if looped_entry:
            cfg.preds[entry_label] += 1

        argcount = (
            code.co_argcount +
            code.co_kwonlyargcount +
            (1 if code.co_flags & 0x04 else 0) +
            (1 if code.co_flags & 0x08 else 0)
        )
        never_called = frozenset(
            ins.offset
            for ins in decoded.instrs
            if ins.opinfo.name in ('CALL', 'CALL_KW') and
            (cal := scopes.profile.read(Callees, ins.offset)) is not None and
            cal.kind == 'never'
        ) if policy.speculates else frozenset()
        never_profiled = frozenset(
            ins.offset
            for ins in decoded.instrs
            if (
                ((rec := scopes.profile.read(Receivers, ins.offset)) is not None and rec.things == 0) or
                ((ot := scopes.profile.read(OperandTypes, ins.offset)) is not None and all(s.types == 0 for s in ot))
            )
        ) if policy.speculates else frozenset()
        graph = Graph(
            decoded=decoded,
            nlocalsplus=policy.nlocalsplus,
            entry=None,  # type: ignore[arg-type]
            argcount=argcount,
            observed=policy.observed,
            despecialized=scopes.despecialized,
            never_called=never_called,
            never_profiled=never_profiled,
        )
        graph_em.init_graph(graph)

        loops = [
            (i.target, i.offset)
            for i in decoded.instrs
            if i.target is not None and i.target <= i.offset
        ]
        for block in order:
            hb = graph.new_block(block.label)
            hb.loop = any(lo <= block.offset <= hi for lo, hi in loops)
            cfg.blocks[block.label] = hb

        graph.entry = cfg.blocks[entry_label]
        start: Block | None = None
        if looped_entry:
            start = graph.entry = graph.new_block('start')

        if resumed or cfg.handlers:
            first = cfg.by_label[entry_label].instrs[0]
            cfg.dispatch_at = graph.new_block('dispatch')
            cfg.dispatch = Dispatch(start=graph.entry, start_offset=first.resume_offset)
            cfg.dispatch_at.term = cfg.dispatch
            graph.entry.preds = [cfg.dispatch_at]
            graph.entry = cfg.dispatch_at

        self._joins.scan_loops(order)
        if policy.speculates and policy.inlining.enable_value_ranking:
            plan_caller_splices(
                code,
                decoded,
                order,
                scopes.profile,
                scopes.call_plans,
                policy.inlining,
                self._inlining_state,
                despecialized=scopes.despecialized,
                no_splice=policy.no_splice,
                allow_instrumented=policy.allow_instrumented,
            )
        for label in sorted(cfg.handlers):
            check.not_none(cfg.dispatch).handlers.append(
                ResumePoint(
                    cfg.by_label[label].offset,
                    ctrl.enter_from_frame(label, 'handler'),
                ),
            )

        for label in sorted(landing_labels):
            entry = cfg.landing_entries[label] = ctrl.enter_from_frame(label, 'landing')
            check.not_none(cfg.dispatch).landings.append(
                ResumePoint(
                    cfg.by_label[label].offset,
                    entry,
                ),
            )

        stopval_by_body: dict[str, list[tuple[Block, HandlerLandingInfo]]] = {}
        for _, key_lbl, orig_body_lbl, sinfo in stopval_landings:
            s_entry = cfg.landing_entries[key_lbl] = graph.new_block('landing_stopval')
            s_entry.preds = [check.not_none(cfg.dispatch_at)]
            s_entry.loop = cfg.blocks[orig_body_lbl].loop
            check.not_none(cfg.dispatch).landings.append(
                ResumePoint(
                    cfg.by_label[orig_body_lbl].offset,
                    s_entry,
                ),
            )
            stopval_by_body.setdefault(orig_body_lbl, []).append((s_entry, sinfo))

        for label in sorted(send_resumes):
            check.not_none(cfg.dispatch).resumes.append(
                ResumePoint(
                    cfg.by_label[label].offset,
                    ctrl.enter_from_frame(label, 'resume'),
                ),
            )

        graph_em.cur = start if start is not None else cfg.blocks[entry_label]
        nargs_fixed = code.co_argcount + code.co_kwonlyargcount
        has_varargs = bool(code.co_flags & _CO_VARARGS)
        has_varkw = bool(code.co_flags & _CO_VARKEYWORDS)
        nargs = nargs_fixed + has_varargs + has_varkw
        varargs_idx = nargs_fixed if has_varargs else -1
        varkw_idx = (nargs_fixed + has_varargs) if has_varkw else -1
        locals_: list[Local] = []
        entry_types: dict[ta.Any, TypeFact] = {}
        for index in range(policy.nlocalsplus):
            if index < nargs:
                lv = graph_em.emit(LoadLocal(index=index))
                locals_.append(lv)
                if not policy.observed:
                    if index == varargs_idx and (tver := _rt.type_version(tuple)):
                        entry_types[lv] = TypeFact(tuple, tver)
                    elif index == varkw_idx and (dver := _rt.type_version(dict)):
                        entry_types[lv] = TypeFact(dict, dver)
            elif index < code.co_nlocals:
                locals_.append(UNBOUND)
            else:
                locals_.append(None)

        entered = State([], locals_, {}, {}, entry_types)
        if start is not None:
            start.term = Jump(target=self._joins.edge(start, entry_label, entered, two_way=False))
        else:
            cfg.entry_states[entry_label] = entered

        normal_reach: set[str] = set()
        if cfg.handlers:
            work = [entry_label]
            while work:
                cur_lbl = work.pop()
                if cur_lbl in normal_reach or cur_lbl not in cfg.by_label:
                    continue
                normal_reach.add(cur_lbl)
                blk_c = cfg.by_label[cur_lbl]
                if cfg.cut(blk_c) is None:
                    for succ_lbl in blk_c.successors:
                        if succ_lbl not in normal_reach:
                            work.append(succ_lbl)
        handler_only = ({b.label for b in order} - normal_reach) if cfg.handlers else set()

        check_abort = policy.check_abort
        lift_instr = self._dispatch.lift_instr
        for block in order:
            if check_abort is not None:
                check_abort()
            cfg.in_handler = block.label in handler_only and not cfg.blocks[block.label].loop
            ctrl.block(block, lift_instr)
            cfg.in_handler = False
            if (sv_list := stopval_by_body.get(block.label)) is not None:
                for s_entry, sinfo in sv_list:
                    ctrl.lift_stop_value_landing(s_entry, block, sinfo, lift_instr)

        for phi, want_cls in cfg.typed_loop_phis.items():
            if not phi.incoming or not all(_phi_preserves_type(inc, phi, want_cls) for inc in phi.incoming):
                raise HirUnsupportedError('join', f'loop stack phi {phi.name} changed type')

        if self._inlining_state.spliced_records:
            graph.spliced_records = list(self._inlining_state.spliced_records)

        return graph

    def dispose_graph(self) -> None:
        """Dispose any partially constructed `Graph` when lifting aborts with an exception."""

        self._graph.dispose_graph()


def lift(
        target: LiftTarget,
        feedback: LiftFeedback = DEFAULT_LIFT_FEEDBACK,
        env: LiftEnvironment = DEFAULT_LIFT_ENVIRONMENT,
        callbacks: LiftCallbacks = DEFAULT_LIFT_CALLBACKS,
) -> Graph:
    lifter = Lifter(
        target,
        feedback,
        env,
        callbacks,
    )
    try:
        return lifter.lift()
    except BaseException:
        lifter.dispose_graph()
        raise
