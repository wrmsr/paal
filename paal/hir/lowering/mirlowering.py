"""
The graph to MIR.

A typed instruction is lowered here, on its values where they are. An instruction left as it is works on the frame
(lowering.generic): the frame is first made what the instruction's frame state says - each stack entry stored to
its slot unless the slot is known to hold it already, the stack pointer set - and what the instruction leaves in
the frame is what the `LoadStack`s after it read. What raises goes to the frame's exit, or through a landing pad
into a handler - a block of the graph, or, one the graph does not have, the interpreter taking the frame over at
the handler's first instruction.

Ownership is strictly acyclic (no `dispose()` needed):

    Layer 0: LowerTarget, LowerOptions, LowerVariant, LowerFeedback, LowerHooks, lowerrecords
    Layer 1: MirEmitter (MirState)
    Layer 2: RuntimeAssets, FrameAddressing
    Layer 3: DepsTracker, ArrayLocks, ValueMaterializer
    Layer 4: FrameSync, ExceptionPads
    Layer 5: GuardDeoptSink
    Layer 6: CalleeResumer, DeoptEmitter, FramelessHelper, CallOutCoordinator, CallDispatchHelper
    Layer 7: Rule families (arith, attributes, builtins, callc, calls, ends, fields, generic, leaves, loops,
             releases, typechecks)
    Top:     Lowerer (thin orchestrator wiring Layers 1-7; zero reference cycles)
"""
import ctypes as ct
import typing as ta

from ... import _rt
from ...cpy.builder import FrameFunctionBuilder
from ...cpy.conventions import DEOPT_SENTINEL
from ...cpy.conventions import PERIODIC_EVERY
from ...cpy.layout import object_layout
from ...llpy.astcache import AstCache
from ...llpy.compiler import LlpyCompiler
from ...mir import Ty
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Function
from ...mir.nodes import ScalarConst
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.graphs import Block
from ..ir.graphs import Dispatch
from ..ir.graphs import Return
from ..ir.graphs import Send
from ..ir.ops import ArrayUnlock
from ..ir.ops import BackEdge
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import CallBound
from ..ir.ops import CallGetter
from ..ir.ops import CallKnown
from ..ir.ops import Const
from ..ir.ops import FloatBinary
from ..ir.ops import Generic
from ..ir.ops import IntAbs
from ..ir.ops import IntBinary
from ..ir.ops import MaterializeLocal
from ..ir.ops import Op
from ..ir.ops import PopExcept
from ..ir.ops import Release
from ..ir.ops import StoreField
from ..ir.ops import StoreMember
from ..ir.ops import VirtualRangeIter
from ..ir.optraits import CAN_LEAVE_OPS
from ..ir.reps import Rep
from ..ir.states import StackEntry
from ..matching import CompiledMatcher
from ..matching import RuleSet
from ..matching import compile_matcher
from .arith import ArithLowering
from .arraylocks import ArrayLocks
from .arraylocks import StandardArrayLocks
from .assets import RuntimeAssets
from .assets import StandardRuntimeAssets
from .attributes import AttributeLowering
from .builtins import BuiltinLowering
from .callc import CallCLowering
from .callframeless import CallDispatchHelper
from .callouts import CallOutCoordinator
from .callouts import StandardCallOutCoordinator
from .calls import CallLowering
from .deoptemit import DeoptEmitter
from .depstracker import DepsTracker
from .depstracker import StandardDepsTracker
from .ends import EndsLowering
from .excpads import ExceptionPads
from .excpads import StandardExceptionPads
from .fields import FieldLowering
from .frameaddr import FrameAddressing
from .frameaddr import StandardFrameAddressing
from .frameless import FramelessHelper
from .frameless import frameless_active_plan
from .frameless import frameless_params
from .frameless import is_reachable_const_none
from .frameless import reachable_from
from .framesync import FrameSync
from .framesync import StandardFrameSync
from .generic import GenericLowering
from .guardsink import GuardDeoptSink
from .guardsink import StandardGuardDeoptSink
from .inputs import DEFAULT_LOWER_FEEDBACK
from .inputs import DEFAULT_LOWER_OPTIONS
from .inputs import DEFAULT_LOWER_VARIANT
from .inputs import NO_LOWER_HOOKS
from .inputs import LowerFeedback
from .inputs import LowerHooks
from .inputs import LowerOptions
from .inputs import LowerTarget
from .inputs import LowerVariant
from .leaves import LeafLowering
from .loops import LoopLowering
from .lowerrecords import OOM_MESSAGE
from .lowerrecords import SMALL_INT_COUNT
from .lowerrecords import SMALL_INT_HI
from .lowerrecords import SMALL_INT_LO
from .lowerrecords import SMALL_INT_STRIDE
from .lowerrecords import SMALL_INT_ZERO
from .lowerrecords import FramelessState
from .lowerrecords import LeavingRecord
from .materializer import StandardValueMaterializer
from .materializer import ValueMaterializer
from .mirstate import MirEmitter
from .mirstate import MirState
from .releases import ReleaseLowering
from .resuming import CalleeResumer
from .rules import SKIP_OUT
from .rules import LowerResult
from .termrules import TermLowerCtx
from .termrules import default_term_matcher
from .typechecks import TypecheckLowering


##


_OBJ = object_layout()
_FLOAT = _rt.get_float_layout()

_TY: ta.Mapping[Rep, Ty] = frozendict({
    Rep.REF: Ty.L,
    Rep.INT: Ty.L,
    Rep.FLOAT: Ty.D,
    Rep.BOOL: Ty.W,
})

SMALL_MAX_BLOCKS: int = 24
SMALL_MAX_OPS: int = 250
COMPACT_MAX_BLOCKS: int = 160
COMPACT_MAX_OPS: int = 400


_DEFAULT_LOWER_TABLE_FN: ta.Callable[
    [],
    ta.Mapping[type, ta.Callable[[ta.Any, ta.Any], LowerResult | None]],
] | None = None


def _get_default_lower_table() -> ta.Mapping[type, ta.Callable[[ta.Any, ta.Any], LowerResult | None]]:
    global _DEFAULT_LOWER_TABLE_FN
    fn = _DEFAULT_LOWER_TABLE_FN
    if fn is None:
        from .corerules import default_lower_table  # noqa: PLC0415

        _DEFAULT_LOWER_TABLE_FN = fn = default_lower_table
    return fn()


##
# Acyclic HIR -> MIR lowerer


class Lowerer:
    """
    Thin HIR -> MIR orchestrator composing layered lowering capabilities and narrow rule families.

    Holds zero reference cycles with its collaborators and frees immediately by refcounting without manual disposal.
    """

    def __init__(
            self,
            target: LowerTarget,
            options: LowerOptions = DEFAULT_LOWER_OPTIONS,
            variant: LowerVariant = DEFAULT_LOWER_VARIANT,
            feedback: LowerFeedback = DEFAULT_LOWER_FEEDBACK,
            *,
            hooks: LowerHooks = NO_LOWER_HOOKS,
            ast_cache: AstCache | None = None,
            rules: RuleSet[Lowerer, LowerResult] | None = None,
            matcher: CompiledMatcher[Lowerer, LowerResult] | None = None,
            term_matcher: CompiledMatcher[TermLowerCtx, None] | None = None,
    ) -> None:
        super().__init__()

        self._hooks = hooks
        self._has_hooks = hooks is not NO_LOWER_HOOKS
        self._owns_ast_cache = ast_cache is None
        self._ast_cache: AstCache = AstCache() if ast_cache is None else ast_cache
        self._check_abort = options.check_abort
        self._init_matchers(rules=rules, matcher=matcher, term_matcher=term_matcher)

        graph = target.graph
        code = target.code
        b = FrameFunctionBuilder(
            target.name,
            params=(
                frameless_params(code.co_argcount + code.co_kwonlyargcount, unboxed_sig=variant.unboxed_sig)
                if variant.frameless else None
            ),
        )
        if options.notes is not None:
            b.fn.meta['comments'] = True

        coro_order = reachable_from(variant.coro_start) if variant.coro_start is not None else None
        fl_state: FramelessState | None = None
        if variant.frameless:
            if coro_order is not None:
                fl_order: list[Block] = coro_order
                bailed_at: dict[Block, Op] = {}
            else:
                fl_order, bailed_at = frameless_active_plan(
                    graph,
                    id(code),
                    _rt.code_state_addr(code),
                )
            fl_state = FramelessState(
                graph=graph,
                code=code,
                b=b,
                coro_start=variant.coro_start,
                unboxed_sig=variant.unboxed_sig,
                active_order=fl_order,
                bailed_at=bailed_at,
            )

        order = coro_order if coro_order is not None else graph.reachable()

        # Layer 1-5 capabilities (strictly acyclic DAG).

        self._mir = MirState(
            target,
            options,
            variant,
            b,
            fl_state=fl_state,
            coro_order=coro_order,
            llpy=LlpyCompiler(arch=options.arch, ast_cache=self._ast_cache),
            hooks=hooks,
        )

        self._assets = StandardRuntimeAssets(
            self._mir,
            target.helpers,
            feedback,
            hooks=hooks,
        )

        self._addr = StandardFrameAddressing(self._mir)

        self._deps = StandardDepsTracker(
            self._mir,
            self._assets,
            options,
            variant,
            order,
            hooks=hooks,
        )

        self._locks = StandardArrayLocks(self._mir, self._assets)

        self._mat = StandardValueMaterializer(
            self._mir,
            self._assets,
            self._addr,
        )

        self._frames = StandardFrameSync(
            self._mir,
            self._addr,
            self._mat,
            self._locks,
        )

        self._exc = StandardExceptionPads(
            self._mir,
            self._assets,
            self._addr,
            self._locks,
        )

        self._guards = StandardGuardDeoptSink(
            self._mir,
            self._assets,
            self._frames,
            feedback,
        )

        # Layer 6 coordinators.

        self._resuming = CalleeResumer(
            self._mir,
            self._assets,
            self._addr,
            self._deps,
            self._locks,
            self._mat,
            self._frames,
            self._exc,
        )

        self._deopt_emit = DeoptEmitter(
            self._mir,
            self._assets,
            self._deps,
            self._locks,
            self._frames,
            self._resuming,
        )

        self._fl: FramelessHelper | None = (
            FramelessHelper(
                self._mir,
                self._assets,
                self._deps,
                self._locks,
                self._mat,
                self._frames,
                self._deopt_emit,
            )
            if variant.frameless else None
        )

        self._callouts = StandardCallOutCoordinator(
            self._mir,
            self._assets,
            self._addr,
            self._mat,
            self._frames,
            self._guards,
            self._resuming,
            self._fl,
        )

        self._dispatch = CallDispatchHelper(
            self._mir,
            self._assets,
            self._addr,
            self._deps,
            self._mat,
            self._frames,
            self._guards,
            self._exc,
            self._callouts,
        )

        # Layer 7 narrow rule families.

        self._arith = ArithLowering(
            self._mir,
            self._assets,
            self._guards,
        )

        self._attributes = AttributeLowering(
            self._mir,
            self._assets,
            self._deps,
            self._frames,
            self._guards,
            self._exc,
            self._callouts,
        )

        self._fields = FieldLowering(
            self._mir,
            self._assets,
            self._addr,
            self._deps,
            self._locks,
            self._mat,
            self._frames,
            self._guards,
            self._exc,
            self._callouts,
        )

        self._releases = ReleaseLowering(
            self._mir,
            self._assets,
            self._addr,
            self._deps,
            self._locks,
            self._mat,
            self._frames,
            self._resuming,
            self._deopt_emit,
            self._fl,
        )

        self._loops = LoopLowering(
            self._mir,
            self._assets,
            self._addr,
            self._deps,
            self._locks,
            self._mat,
            self._guards,
            self._exc,
            self._callouts,
        )

        self._generic = GenericLowering(
            self._mir,
            self._assets,
            self._addr,
            self._mat,
            self._frames,
            self._exc,
            self._callouts,
        )

        self._leaves = LeafLowering(
            self._mir,
            self._assets,
            self._addr,
            self._frames,
            self._guards,
            self._exc,
            self._callouts,
        )

        self._ends = EndsLowering(
            self._mir,
            self._assets,
            self._addr,
            self._exc,
        )

        self._typechecks = TypecheckLowering(
            self._mir,
            self._assets,
            self._frames,
            self._guards,
            self._exc,
            self._callouts,
        )

        self._calls = CallLowering(
            self._mir,
            self._assets,
            self._addr,
            self._deps,
            self._frames,
            self._guards,
            self._exc,
            self._callouts,
            self._dispatch,
            self._deopt_emit,
        )

        self._callc = CallCLowering(
            self._mir,
            self._assets,
            self._frames,
            self._guards,
            self._exc,
            self._callouts,
            self._dispatch,
        )

        self._builtins = BuiltinLowering(
            self._mir,
            self._assets,
            self._addr,
            self._locks,
            self._guards,
            self._exc,
            self._callouts,
        )

    def _init_matchers(
            self,
            *,
            rules: RuleSet[Lowerer, LowerResult] | None,
            matcher: CompiledMatcher[Lowerer, LowerResult] | None,
            term_matcher: CompiledMatcher[TermLowerCtx, None] | None,
    ) -> None:
        if matcher is not None:
            self._lower_table: ta.Mapping[type, ta.Callable[..., LowerResult | None]] = matcher.table
            self._lower_fallback: ta.Callable[..., LowerResult | None] | None = matcher.fallback

        elif rules is not None:
            cm = compile_matcher(rules)
            self._lower_table = cm.table
            self._lower_fallback = cm.fallback

        else:
            self._lower_table = _get_default_lower_table()
            self._lower_fallback = None

        self._term_matcher: CompiledMatcher[TermLowerCtx, None] = (
            term_matcher if term_matcher is not None else default_term_matcher()
        )
        self._term_table = self._term_matcher.table
        self._term_fallback = self._term_matcher.fallback

    #
    # Direct capability & rule-family accessors

    @property
    def mir(self) -> MirEmitter:
        return self._mir

    @property
    def assets(self) -> RuntimeAssets:
        return self._assets

    @property
    def addr(self) -> FrameAddressing:
        return self._addr

    @property
    def deps(self) -> DepsTracker:
        return self._deps

    @property
    def locks(self) -> ArrayLocks:
        return self._locks

    @property
    def mat(self) -> ValueMaterializer:
        return self._mat

    @property
    def frames(self) -> FrameSync:
        return self._frames

    @property
    def exc(self) -> ExceptionPads:
        return self._exc

    @property
    def guards(self) -> GuardDeoptSink:
        return self._guards

    @property
    def resuming(self) -> CalleeResumer:
        return self._resuming

    @property
    def deopt_emit(self) -> DeoptEmitter:
        return self._deopt_emit

    @property
    def frameless(self) -> FramelessHelper | None:
        return self._fl

    @property
    def callouts(self) -> CallOutCoordinator:
        return self._callouts

    @property
    def dispatch(self) -> CallDispatchHelper:
        return self._dispatch

    @property
    def arith(self) -> ArithLowering:
        return self._arith

    @property
    def attributes(self) -> AttributeLowering:
        return self._attributes

    @property
    def fields(self) -> FieldLowering:
        return self._fields

    @property
    def releases(self) -> ReleaseLowering:
        return self._releases

    @property
    def loops(self) -> LoopLowering:
        return self._loops

    @property
    def generic(self) -> GenericLowering:
        return self._generic

    @property
    def leaves(self) -> LeafLowering:
        return self._leaves

    @property
    def ends(self) -> EndsLowering:
        return self._ends

    @property
    def typechecks(self) -> TypecheckLowering:
        return self._typechecks

    @property
    def calls(self) -> CallLowering:
        return self._calls

    @property
    def callc(self) -> CallCLowering:
        return self._callc

    @property
    def builtins(self) -> BuiltinLowering:
        return self._builtins

    #
    # Terminator helpers (used by termrules)

    def emit_jump(self, block: Block, target: Block) -> None:
        mir = self._mir
        if target.phis:
            at = next(i for i, p in enumerate(target.preds) if p is block)
            if mir.is_direct_phi_block(target):
                cur_lbl = check.not_none(mir.b.cur_block).label
                for phi in target.phis:
                    mir.record_direct_phi_edge(phi, cur_lbl, mir.val(phi.incoming[at]))
            else:
                for phi in target.phis:
                    mir.b.store(mir.val(phi.incoming[at]), mir.homes[phi], ty=_TY[check.not_none(phi.rep)])

        mir.b.jmp(mir.label(target))

    def emit_return(self, term: Return) -> None:
        mir = self._mir
        b = mir.b
        v = term.value
        self._locks.emit_unlock_all_array_locks(hot=True)
        self._addr.set_frame_sp(0)

        if self._fl is not None and self._fl.unboxed_ret_int:
            if v.rep is Rep.INT:
                ub_ret: MirValue = mir.val(v)

            elif isinstance(v, Const) and type(v.obj) is int:
                ub_ret = MirConst(v.obj)

            elif isinstance(v, BoxInt):
                ub_ret = mir.val(v.args[0])
                if v not in self._fl.skip_return_mats and term.owned:
                    b.sr_xclose(mir.val(v))

            elif isinstance(v, MaterializeLocal):
                ub_ret = mir.val(v.args[0])

            else:
                raise TypeError(f'unexpected unboxed_ret_int return value: {v!r}')

            self._fl.emit_epilogue_cleanup()
            b.ret(ub_ret)
            return

        if self._fl is not None and self._fl.unboxed_ret_float:
            if v.rep is Rep.FLOAT:
                ub_flt: MirValue = mir.val(v)

            elif isinstance(v, Const) and type(v.obj) is float:
                ub_flt = b.load(id(v.obj) + _FLOAT['fval_offset'], ty=Ty.D)

            elif isinstance(v, BoxFloat):
                ub_flt = mir.val(v.args[0])
                if v not in self._fl.skip_return_mats and term.owned:
                    b.sr_xclose(mir.val(v))

            elif isinstance(v, MaterializeLocal):
                ub_flt = mir.val(v.args[0])

            else:
                raise TypeError(f'unexpected unboxed_ret_float return value: {v!r}')

            b.store(ub_flt, check.not_none(self._fl.out_buf), ty=Ty.D)
            self._fl.emit_epilogue_cleanup()
            b.ret(MirConst(0))
            return

        if self._fl is not None and self._fl.unboxed_ret_multi:
            self._fl.emit_epilogue_cleanup()
            b.ret(MirConst(0))
            return

        if v.rep is Rep.INT:
            raw = mir.val(v)
            if isinstance(raw, MirConst) and SMALL_INT_LO <= raw.value < SMALL_INT_HI:
                ret_v: MirValue = MirConst(_OBJ.small_int_addr(raw.value))
            else:
                fast, slow = mir.cont(), mir.cont(cold=True)
                b.jnz(b.cmp('cultl', b.sub(raw, SMALL_INT_LO), SMALL_INT_COUNT, ty=Ty.W), fast, slow)
                b.block(fast)
                r_f = b.add(SMALL_INT_ZERO, b.mul(raw, SMALL_INT_STRIDE))
                if self._fl is not None:
                    self._fl.emit_epilogue_cleanup()
                b.ret(r_f)
                b.block(slow, cold=True)
                r_s = self._mat.box(raw, Rep.INT)
                if self._fl is not None:
                    self._fl.emit_epilogue_cleanup()
                b.ret(r_s)
                return

        elif v.rep is Rep.FLOAT:
            ret_v = self._mat.box(mir.val(v), Rep.FLOAT)

        else:
            ret_v = b.sr_as_obj_steal(self._mat.frame_form(StackEntry(v, term.owned)))

        if self._fl is not None:
            self._fl.emit_epilogue_cleanup()
        b.ret(ret_v)

    #
    # Main lowering pipeline

    def _op_body(self, op: Op) -> None:
        mir = self._mir
        b = mir.b
        forced = False

        if op in self._deps.check_deps_before:
            b.heading('hir CheckDeps')
            self._guards.must(self._deps.deps_ok(), check.not_none(op.state))

        b.heading(f'hir Generic {op.instr.opinfo.name}' if isinstance(op, Generic) else f'hir {op.mnemonic}')
        can_leave = (
            type(op) in CAN_LEAVE_OPS or
            op.LEAVES or
            type(op) is VirtualRangeIter or
            (type(op) is IntAbs and op.checked)
        )
        if (
            op.state is not None and
            can_leave and
            not (type(op) is FloatBinary and op.op not in ('div', 'pow')) and
            not (type(op) is IntBinary and (op.op in ('min', 'max', 'and', 'or', 'xor') or not op.checked)) and
            not (type(op) is IntAbs and not op.checked) and
            not (type(op) is StoreField and op.fresh) and
            not (type(op) is StoreMember and not op.checked)
        ):
            forced = mir.leaves == mir.force_leave
            if forced and type(op) not in (Release, PopExcept):
                b.jmp(self._guards.leave(op.state))
                b.block(mir.cont())

            mir.leaves += 1

        if self._fl is not None and op in self._fl.skip_return_mats:
            return

        if self._fl is not None and op in self._fl.multi_ret_ctors:
            self._fl.emit_multi_ret_store(op, self._guards.leave)
            return

        mir.forced_leave = forced
        rule = self._lower_table.get(type(op))
        if rule is not None:
            res = rule(self, op)
        elif self._lower_fallback is not None:
            res = self._lower_fallback(self, op)
        else:
            raise TypeError(op)

        if res is SKIP_OUT:
            return

        if mir.active_callee is not None:
            self._resuming.end_call_out(op, res)

        self._frames.drain_call_out_made()

        if op.rep is not None:
            mir.set_val(op, check.not_none(res))

    def _op(self, op: Op) -> None:
        if not self._has_hooks:
            self._op_body(op)
            return

        b = self._mir.b
        graph = self._mir.graph
        token = self._hooks.before_op(op, b, graph)
        self._op_body(op)
        self._hooks.after_op(op, b, graph, token)

    def _try_batch_array_unlocks(self, ops: list[Op], i: int, bail_op: Op | None) -> int | None:
        n_ops = len(ops)
        if not (
            self._assets.can_resolve_helper('ll_unlock_array_slots') and
            i + 1 < n_ops and
            isinstance(ops[i + 1], ArrayUnlock)
        ):
            return None

        j = i + 1
        while j < n_ops and isinstance(ops[j], ArrayUnlock) and ops[j] is not bail_op:
            j += 1

        if j - i < 2:
            return None

        run_slots = [ta.cast(ArrayUnlock, ops[k]).slot for k in range(i, j)]
        if not all(0 <= s < self._locks.array_lock_count for s in run_slots):
            return None

        lo_s = min(run_slots)
        hi_s = max(run_slots)
        if hi_s - lo_s + 1 != len(run_slots) or len(set(run_slots)) != len(run_slots):
            return None

        self._mir.b.call(
            self._assets.helper('ll_unlock_array_slots'),
            [(Ty.L, self._locks.array_lock_slot(lo_s)), (Ty.L, MirConst(hi_s - lo_s + 1))],
            ty=None,
        )
        return j

    def _block(self, block: Block) -> None:
        mir = self._mir
        b = mir.b
        b.in_loop = block.loop
        b.heading('hir (block)', here=False)
        b.block(mir.label(block))
        self._frames.reset_held()
        check.state(not self._frames.call_out_made)

        if block.phis:
            if mir.is_direct_phi_block(block):
                mir.bind_direct_phi_block(block, check.not_none(b.cur_block))
            else:
                for phi in block.phis:
                    mir.set_val(phi, b.load(mir.homes[phi], ty=_TY[check.not_none(phi.rep)]))

        ops = block.ops[2:] if (self._fl is not None and block is self._fl.coro_start) else block.ops
        bail_op = self._fl.bailed_at.get(block) if self._fl is not None else None
        i = 0
        n_ops = len(ops)
        while i < n_ops:
            op = ops[i]
            if (
                self._fl is not None and
                self._fl.coro_sync and
                isinstance(op, Release) and
                not op.quiet and
                mir.coro_rset is not None and
                all(is_reachable_const_none(a, mir.coro_rset, mir.coro_phi_owner) for a in op.args)
            ):
                i += 1
                continue

            if self._fl is not None and op is bail_op:
                self._fl.emit_resume_exit(check.not_none(op.state))
                return

            if isinstance(op, ArrayUnlock):
                nxt_i = self._try_batch_array_unlocks(ops, i, bail_op)
                if nxt_i is not None:
                    i = nxt_i
                    continue

            self._deps.set_cur_cold_deps(op in self._deps.cold_deps_ops)
            self._op(op)
            i += 1

        self._deps.set_cur_cold_deps(block in self._deps.cold_deps_for_iter)
        term = block.term
        b.heading(f'hir {type(term).__name__}')
        tctx = TermLowerCtx(self, block)
        tfn = self._term_table.get(type(term))
        if tfn is not None:
            tfn(tctx, term)
        elif (tfb := self._term_fallback) is not None:
            tfb(tctx, term)

    def _handler(self, target: int) -> None:
        mir = self._mir
        mir.b.heading('hir (handler)', here=False)
        mir.b.block(f'bb{target}', cold=True)
        entry = mir.handler_entries.get(target)
        if entry is not None:
            mir.b.jmp(mir.label(entry))
        else:
            self._addr.hand_over(mir.first_at[target])

    def _emit_leaving(self, leaving: LeavingRecord, top_counts: ta.Mapping[ta.Any, int] | None = None) -> None:
        mir = self._mir
        b = mir.b
        state = leaving.state

        if self._fl is not None:
            b.heading('hir (frameless leave)', here=False)
            b.block(leaving.label, cold=True)
            self._fl.emit_resume_exit(state, miss_targets=leaving.miss_targets)
            return

        refill_t = (
            (
                leaving.refill.globals_addr,
                leaving.refill.builtins_addr,
                leaving.refill.name_addr,
                leaving.refill.cell,
            )
            if leaving.refill is not None else None
        )

        if state.callee is not None:
            if self._assets.use_deopt_vm:
                self._deopt_emit.emit_spliced_resuming(
                    leaving.label,
                    state,
                    leaving.held,
                    refill_t,
                    leaving.miss_targets,
                )
            else:
                self._resuming.emit_resuming(leaving.label, state, leaving.held, refill_t)
            return

        if self._assets.use_deopt_vm:
            self._deopt_emit.emit_framed_leave(
                leaving.label,
                state,
                leaving.held,
                refill_t,
                leaving.miss_targets,
            )
            return

        dynamic_off = False
        body_label = leaving.label
        leave_off_home = self._guards.leave_off_home
        if leaving.refill is None and leave_off_home is not None and top_counts is not None:
            bk = self._guards.top_leave_body_key(state, leaving.held, None)
            if top_counts.get(bk, 0) >= 2:
                shared = self._guards.shared_leave_bodies.get(bk)
                first = shared is None
                if shared is None:
                    shared = self._guards.shared_leave_bodies[bk] = mir.cont(cold=True)

                b.block(leaving.label, cold=True)
                b.store(MirConst(state.instr.resume_offset), leave_off_home, ty=Ty.L)
                b.jmp(shared)
                if not first:
                    return

                body_label = shared
                dynamic_off = True

        b.heading('hir (leave)', here=False)
        b.block(body_label, cold=True)
        self._locks.emit_unlock_all_array_locks()
        self._mat.begin_virt_cache()
        try:
            objects = self._frames.flush(state)
            forms: dict[int, MirValue] = {}
            for depth, entry in enumerate(state.stack):
                if leaving.held.get(mir.nlp + depth) != entry:
                    forms[depth] = self._mat.frame_form(entry, objects)
        finally:
            self._mat.end_virt_cache()

        for depth, form in forms.items():
            self._mat.store_viter_slot(mir.nlp + depth, state.stack[depth], form)

        self._addr.set_frame_sp(len(state.stack))
        if dynamic_off:
            off = b.load(check.not_none(leave_off_home), ty=Ty.L)
            b.store(b.add(b.bytecode, off), b.add(mir.caller_frame, _OBJ.frame_instr_ptr_offset), ty=Ty.L)
        else:
            b.set_instr_ptr(state.instr.resume_offset)

        if (refill := leaving.refill) is not None:
            b.call(
                self._assets.helper('rt_global_watch_refill_in'),
                [
                    (Ty.L, b.copy(refill.globals_addr)),
                    (Ty.L, b.copy(refill.builtins_addr)),
                    (Ty.L, MirConst(refill.name_addr)),
                    (Ty.L, MirConst(refill.cell)),
                ],
                ty=None,
            )

        self._mat.materialize_viter_slots(state)
        self._mat.close_owned_vrs(state)
        for v in state.drops:
            b.sr_xclose(mir.val(v))

        b.ret(DEOPT_SENTINEL)

    def _emit_entry_guards_and_arrays(self) -> None:
        mir = self._mir
        b = mir.b

        if self._fl is not None:
            self._fl.emit_prologue()
        else:
            if (watched := self._deps.watch_dicts) is not None:
                same_globals, same_builtins, other = mir.cont(), mir.cont(), mir.cont(cold=True)
                g = b.load(b.add(mir.caller_frame, _OBJ.frame_globals_offset), ty=Ty.L)
                b.jnz(b.cmp('ceql', g, watched[0], ty=Ty.W), same_globals, other)
                b.block(same_globals)
                bi = b.load(b.add(mir.caller_frame, _OBJ.frame_builtins_offset), ty=Ty.L)
                b.jnz(b.cmp('ceql', bi, watched[1], ty=Ty.W), same_builtins, other)
                b.block(other, cold=True)
                root = mir.graph.entry.term
                if isinstance(root, Dispatch) and root.resumes:
                    b.ret(DEOPT_SENTINEL)
                else:
                    self._addr.hand_over(mir.graph.decoded.instrs[0])

                b.block(same_builtins)

            if self._deps.deps.has_deps:
                deps_ok, deps_bad = mir.cont(), mir.cont(cold=True)
                b.jnz(self._deps.deps_ok(), deps_ok, deps_bad)
                b.block(deps_bad, cold=True)
                root = mir.graph.entry.term
                if isinstance(root, Dispatch) and root.resumes:
                    b.ret(DEOPT_SENTINEL)
                else:
                    self._addr.hand_over(mir.graph.decoded.instrs[0])

                b.block(deps_ok)

            mir.emit_tcs_lookup()

        self._locks.emit_entry_init()

    def _emit_cold_sections(self) -> None:
        mir = self._mir
        b = mir.b
        leaving_list = self._guards.leaving
        done: set[int] = set()
        emitted = 0

        top_counts: dict[ta.Any, int] = {}
        counted = 0
        while emitted < len(leaving_list) or len(done) < len(self._exc.pad_targets()):
            if self._guards.leave_off_home is not None and counted < len(leaving_list):
                for lv in leaving_list[counted:]:
                    if lv.state.callee is None and lv.refill is None:
                        bk = self._guards.top_leave_body_key(lv.state, lv.held, None)
                        top_counts[bk] = top_counts.get(bk, 0) + 1

                counted = len(leaving_list)

            for leaving in leaving_list[emitted:]:
                self._emit_leaving(leaving, top_counts)
                emitted += 1

            self._resuming.emit_shared_exits()
            for target in sorted(self._exc.pad_targets() - done):
                done.add(target)
                self._handler(target)

        self._exc.emit_all_pads_and_tramps(self._callouts.emit_frameless_throw)
        self._guards.emit_miss_tramps()

        if mir.has_ret_deopt is not None:
            b.block(mir.has_ret_deopt, cold=True)
            b.ret(DEOPT_SENTINEL)

        if mir.has_oom is not None:
            b.block(mir.has_oom, cold=True)
            b.call(self._assets.helper('Py_FatalError'), [(Ty.L, MirConst(ct.addressof(OOM_MESSAGE)))], ty=None)
            b.ret(0)

        if self._fl is not None:
            self._fl.emit_prologue_deopt_block()
        else:
            self._exc.emit_error_exit()

        self._assets.finalize_deopt_table()

    def _lower_body(self) -> Function:
        mir = self._mir
        b = mir.b
        order = self._fl.active_order if self._fl is not None else mir.graph.reachable()
        total_ops = sum(len(blk.ops) for blk in order)
        mir.set_size_flags(
            is_small=len(order) <= SMALL_MAX_BLOCKS and total_ops <= SMALL_MAX_OPS,
            is_compact=len(order) <= COMPACT_MAX_BLOCKS and total_ops <= COMPACT_MAX_OPS,
        )

        b.block('start')
        if mir.header is not None:
            b.comment(mir.header)

        if self._fl is not None:
            self._fl.init_slots(order)
        else:
            self._addr.init_framed_lp()

        mir.entry_ivers = b.and_(
            b.load(b.add(mir.tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed'),
            ScalarConst(~_OBJ.eval_events_mask),
        )

        mir.set_trips(None)
        if any(isinstance(op, BackEdge) for blk in order for op in blk.ops):
            trips = b.alloc8(8)
            mir.set_trips(trips)
            root = mir.graph.entry.term
            resumed = isinstance(root, Dispatch) and bool(root.resumes)
            b.store(PERIODIC_EVERY if resumed else 1, trips, ty=Ty.L)

        if any(isinstance(blk.term, Send) for blk in order):
            mir.set_send_home(b.alloc8(8))

        entry_blk = (
            self._fl.coro_start if self._fl is not None and self._fl.coro_start is not None else
            order[0] if self._fl is not None else
            mir.graph.entry
        )

        self._locks.init_for_order(order)
        mir.alloc_viter_and_phi_homes(order, entry_blk=entry_blk)
        mir.alloc_scratch_and_callee_homes(order)
        self._guards.init_leave_off_home(order)

        if self._fl is None and any(
                (
                    isinstance(op, CallKnown) and (
                        op.await_coro or
                        (op.unboxed_sig and op.rep in (Rep.INT, Rep.FLOAT)) or
                        (
                            mir.direct_entries and
                            op.exact and
                            not op.is_generator and
                            op.self_known and
                            not op.observed
                        )
                    )
                ) or
                (
                    isinstance(op, CallBound) and
                    not op.is_generator and (
                        (op.unboxed_sig and op.rep in (Rep.INT, Rep.FLOAT)) or
                        (mir.direct_entries and not op.observed)
                    )
                ) or
                (
                    isinstance(op, CallGetter) and
                    mir.direct_entries and
                    op.code_addr != 0 and
                    not op.observed
                )
                for block in order
                for op in block.ops
        ):
            mir.tcs_home = b.alloc8(8)

        self._emit_entry_guards_and_arrays()

        b.jmp(mir.label(entry_blk))

        check_abort = self._check_abort
        for block in order:
            if check_abort is not None:
                check_abort()
            self._block(block)

        b.in_loop = False
        self._emit_cold_sections()
        mir.finalize_direct_phis()
        mir.materialize_lazy_allocs()
        return b.fn

    def lower(self) -> Function:
        try:
            return self._lower_body()
        finally:
            if self._owns_ast_cache:
                self._ast_cache.clear()
            self._deps.finalize()
