"""
Internal lowering-rule dispatch context (`LowerRuleCtx`) for `corerules.py`, `termrules.py`, and `@lowers` rules.

Holds the lowering capabilities and narrow rule families with zero reference back to `Lowerer` so `Lowerer` exposes
only its narrow output API (`lower`, `leaves`, `sides`, `body_cells`, `dep_set`, `site_words`, `deferred_tuples`,
`deopt_table`, `release_deps`) while remaining strictly acyclic under GC-disabled refcounting.
"""
import typing as ta

from ... import _rt
from ...cpy.layout import object_layout
from ...mir import Ty
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.graphs import Block
from ..ir.graphs import Return
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import Const
from ..ir.ops import MaterializeLocal
from ..ir.reps import Rep
from ..ir.states import StackEntry
from .lowerrecords import SMALL_INT_COUNT
from .lowerrecords import SMALL_INT_HI
from .lowerrecords import SMALL_INT_LO
from .lowerrecords import SMALL_INT_STRIDE
from .lowerrecords import SMALL_INT_ZERO


if ta.TYPE_CHECKING:
    from .arith import ArithLowering
    from .arraylocks import ArrayLocks
    from .assets import RuntimeAssets
    from .attributes import AttributeLowering
    from .builtins import BuiltinLowering
    from .callc import CallCLowering
    from .callframeless import CallDispatchHelper
    from .callouts import CallOutCoordinator
    from .calls import CallLowering
    from .deoptemit import DeoptEmitter
    from .depstracker import DepsTracker
    from .ends import EndsLowering
    from .excpads import ExceptionPads
    from .fields import FieldLowering
    from .frameaddr import FrameAddressing
    from .frameless import FramelessHelper
    from .framesync import FrameSync
    from .generic import GenericLowering
    from .guardsink import GuardDeoptSink
    from .leaves import LeafLowering
    from .loops import LoopLowering
    from .materializer import ValueMaterializer
    from .mirstate import MirEmitter
    from .releases import ReleaseLowering
    from .resuming import CalleeResumer
    from .stripmining import StripMiningPlan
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


class LowerRuleCtx:
    """Internal dispatch context handed to core, terminator, and `@lowers` lowering rules."""

    __slots__ = (
        'mir',
        'assets',
        'addr',
        'deps',
        'locks',
        'mat',
        'frames',
        'exc',
        'guards',
        'resuming',
        'deopt_emit',
        'frameless',
        'callouts',
        'dispatch',
        'arith',
        'attributes',
        'fields',
        'releases',
        'loops',
        'generic',
        'leaves',
        'ends',
        'typechecks',
        'calls',
        'callc',
        'builtins',
        'stripmining',
        '__weakref__',
    )

    def __init__(
            self,
            *,
            mir: MirEmitter,
            assets: RuntimeAssets,
            addr: FrameAddressing,
            deps: DepsTracker,
            locks: ArrayLocks,
            mat: ValueMaterializer,
            frames: FrameSync,
            exc: ExceptionPads,
            guards: GuardDeoptSink,
            resuming: CalleeResumer,
            deopt_emit: DeoptEmitter,
            frameless: FramelessHelper | None,
            callouts: CallOutCoordinator,
            dispatch: CallDispatchHelper,
            arith: ArithLowering,
            attributes: AttributeLowering,
            fields: FieldLowering,
            releases: ReleaseLowering,
            loops: LoopLowering,
            generic: GenericLowering,
            leaves: LeafLowering,
            ends: EndsLowering,
            typechecks: TypecheckLowering,
            calls: CallLowering,
            callc: CallCLowering,
            builtins: BuiltinLowering,
            stripmining: StripMiningPlan | None = None,
    ) -> None:
        super().__init__()

        self.mir = mir
        self.assets = assets
        self.addr = addr
        self.deps = deps
        self.locks = locks
        self.mat = mat
        self.frames = frames
        self.exc = exc
        self.guards = guards
        self.resuming = resuming
        self.deopt_emit = deopt_emit
        self.frameless = frameless
        self.callouts = callouts
        self.dispatch = dispatch
        self.arith = arith
        self.attributes = attributes
        self.fields = fields
        self.releases = releases
        self.loops = loops
        self.generic = generic
        self.leaves = leaves
        self.ends = ends
        self.typechecks = typechecks
        self.calls = calls
        self.callc = callc
        self.builtins = builtins
        self.stripmining: StripMiningPlan | None = stripmining

    def emit_jump(self, block: Block, target: Block) -> None:
        mir = self.mir
        if target.phis:
            at = next(i for i, p in enumerate(target.preds) if p is block)
            if mir.is_direct_phi_block(target):
                cur_lbl = check.not_none(mir.b.cur_block).label
                for phi in target.phis:
                    mir.record_direct_phi_edge(phi, cur_lbl, mir.val(phi.incoming[at]))
            else:
                for phi in target.phis:
                    mir.b.store(mir.val(phi.incoming[at]), mir.homes[phi], ty=_TY[check.not_none(phi.rep)])

        sm_plan = self.stripmining
        if sm_plan is not None:
            if (sm := sm_plan.by_pre.get((block, target))) is not None:
                from .stripmining import emit_strip_mined_loop  # noqa: PLC0415

                mir.b.jmp(sm.guard_lbl)
                emit_strip_mined_loop(self, sm)
                return
            if (sm := sm_plan.by_backedge.get((block, target))) is not None:
                mir.b.jnz(
                    mir.b.load(check.not_none(sm.ok_home), ty=Ty.W),
                    sm.outer_lbl,
                    mir.label(target),
                )
                return

        mir.b.jmp(mir.label(target))

    def emit_return(self, term: Return) -> None:
        mir = self.mir
        b = mir.b
        v = term.value
        fl = self.frameless
        self.locks.emit_unlock_all_array_locks(hot=True)
        self.locks.emit_free_all_int_lists(hot=True)
        self.addr.set_frame_sp(0)

        if fl is not None and fl.unboxed_ret_int:
            if v.rep is Rep.INT:
                ub_ret: MirValue = mir.val(v)

            elif isinstance(v, Const) and type(v.obj) is int:
                ub_ret = MirConst(v.obj)

            elif isinstance(v, BoxInt):
                ub_ret = mir.val(v.args[0])
                if v not in fl.skip_return_mats and term.owned:
                    b.sr_xclose(mir.val(v))

            elif isinstance(v, MaterializeLocal):
                ub_ret = mir.val(v.args[0])

            else:
                raise TypeError(f'unexpected unboxed_ret_int return value: {v!r}')

            fl.emit_epilogue_cleanup()
            b.ret(ub_ret)
            return

        if fl is not None and fl.unboxed_ret_float:
            if v.rep is Rep.FLOAT:
                ub_flt: MirValue = mir.val(v)

            elif isinstance(v, Const) and type(v.obj) is float:
                ub_flt = b.load(id(v.obj) + _FLOAT['fval_offset'], ty=Ty.D)

            elif isinstance(v, BoxFloat):
                ub_flt = mir.val(v.args[0])
                if v not in fl.skip_return_mats and term.owned:
                    b.sr_xclose(mir.val(v))

            elif isinstance(v, MaterializeLocal):
                ub_flt = mir.val(v.args[0])

            else:
                raise TypeError(f'unexpected unboxed_ret_float return value: {v!r}')

            b.store(ub_flt, check.not_none(fl.out_buf), ty=Ty.D)
            fl.emit_epilogue_cleanup()
            b.ret(MirConst(0))
            return

        if fl is not None and fl.unboxed_ret_multi:
            fl.emit_epilogue_cleanup()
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
                if fl is not None:
                    fl.emit_epilogue_cleanup()
                b.ret(r_f)
                b.block(slow, cold=True)
                r_s = self.mat.box(raw, Rep.INT)
                if fl is not None:
                    fl.emit_epilogue_cleanup()
                b.ret(r_s)
                return

        elif v.rep is Rep.FLOAT:
            ret_v = self.mat.box(mir.val(v), Rep.FLOAT)

        else:
            ret_v = b.sr_as_obj_steal(self.mat.frame_form(StackEntry(v, term.owned)))

        if fl is not None:
            fl.emit_epilogue_cleanup()
        b.ret(ret_v)
