"""Reference release (`Release`) and inline no-finalizer decref lowering."""
import typing as ta

from ... import _rt
from ...cpy.conventions import DEOPT_SENTINEL
from ...cpy.layout import object_layout
from ...mir.nodes import CC_DEFAULT
from ...mir.nodes import CC_PRESERVE_GPR
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import Release
from ..ir.ops import StoreField
from ..ir.ops import StoreListInt
from ..ir.ops import SwapLocal
from ..ir.optraits import VIRTUAL_VALUE_OPS
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Value
from .arraylocks import ArrayLocks
from .assets import RuntimeAssets
from .depstracker import DepsTracker
from .frameaddr import FrameAddressing
from .framesync import FrameSync
from .materializer import ValueMaterializer
from .mirstate import MirEmitter


if ta.TYPE_CHECKING:
    from .deoptemit import DeoptEmitter
    from .frameless import FramelessHelper
    from .resuming import CalleeResumer


##


_OBJ = object_layout()
_LL = _rt.get_ll_layout()


def release_val_type(val: Value) -> type | None:
    """
    Infer the likely type of a released reference for inline freelist selection (still type-checked at runtime):
    a `StoreListInt`, `SwapLocal`, or `StoreField` writing a `float` usually evicts a `float`.
    """

    if val.type is not None:
        return val.type
    if isinstance(val, StoreListInt) and len(val.args) >= 3 and val.args[2].type is float:
        return float
    if isinstance(val, SwapLocal) and val.args and val.args[0].type is float:
        return float
    if isinstance(val, StoreField) and len(val.args) >= 2 and val.args[1].type is float:
        return float
    return None


def emit_close_if_nofin(
        mir: MirEmitter,
        assets: RuntimeAssets,
        ref: MirValue,
        slow: str,
        cont: str,
        *,
        val_type: type | None = None,
) -> None:
    """
    Fast-path `Release` decref without flushing the frame: inline `sr_close_fast`, then (for statically-known
    `float` values in compact functions) inline `PyFloatObject` freelist recycle, then `ll_close_sr_if_nofin`
    for all other finalizer-free built-ins (including unknown-type floats via its own freelist fast path),
    falling through to `slow` only if a destructor might run Python.
    """

    b = mir.b
    check_nofin = mir.cont(cold=True)
    b.jnz(b.sr_close_fast(ref), check_nofin, cont)
    b.block(check_nofin, cold=True)
    if mir.is_compact and not mir.fast and val_type is float:
        # Direct MIR for `try_close_float_freelist_inline`: avoids `emit_inline`/`ast.parse` on every Release.
        call_nofin = mir.cont(cold=True)
        chk_tid, chk_loc, chk_sh, chk_tr, chk_fl, push_fl = (mir.cont(cold=True) for _ in range(6))
        obj = b.sr_as_obj_borrow(ref)
        tp = b.load(b.add(obj, _OBJ.ob_type_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', tp, _LL['float_type_addr'], ty=Ty.W), chk_tid, call_nofin)
        b.block(chk_tid, cold=True)
        otid = b.load(b.add(obj, _OBJ.ob_tid_offset), ty=Ty.L, atomic='relaxed')
        b.jnz(b.cmp('ceql', otid, b.tid, ty=Ty.W), chk_loc, call_nofin)
        b.block(chk_loc, cold=True)
        loc = b.load_u32(b.add(obj, _OBJ.ob_ref_local_offset), atomic='relaxed')
        b.jnz(b.cmp('ceqw', loc, 1, ty=Ty.W), chk_sh, call_nofin)
        b.block(chk_sh, cold=True)
        sh = b.load(b.add(obj, _OBJ.ob_ref_shared_offset), ty=Ty.L, op='ldarl')
        b.jnz(b.cmp('ceql', sh, 0, ty=Ty.W), chk_tr, call_nofin)
        b.block(chk_tr, cold=True)
        tr = b.load(MirConst(_LL['ref_tracer_func_addr']), ty=Ty.L)
        b.jnz(b.cmp('ceql', tr, 0, ty=Ty.W), chk_fl, call_nofin)
        b.block(chk_fl, cold=True)
        fl = b.add(mir.tstate, _LL['tstate_freelists_floats_offset'])
        sz = b.load(b.add(fl, _LL['freelist_size_offset']), ty=Ty.L)
        b.jnz(b.cmp('cultl', sz, _LL['floats_maxfreelist'], ty=Ty.W), push_fl, call_nofin)
        b.block(push_fl, cold=True)
        b.store(MirConst(0), b.add(obj, _OBJ.ob_ref_local_offset), ty=Ty.W, atomic='relaxed')
        b.store(b.load(fl, ty=Ty.L), obj, ty=Ty.L, atomic='relaxed')
        b.store(obj, fl, ty=Ty.L)
        b.store(b.add(sz, 1), b.add(fl, _LL['freelist_size_offset']), ty=Ty.L)
        b.jmp(cont)
        b.block(call_nofin, cold=True)
    use_pm = assets.can_resolve_helper('pm_gpr_ll_close_sr_if_nofin')
    need_leave = check.not_none(b.call(
        assets.helper('pm_gpr_ll_close_sr_if_nofin' if use_pm else 'll_close_sr_if_nofin'),
        [(Ty.L, ref), (Ty.L, mir.tstate), (Ty.L, b.tid)],
        ty=Ty.W,
        cc=CC_PRESERVE_GPR if use_pm else CC_DEFAULT,
    ))
    b.jnz(need_leave, slow, cont)


class ReleaseLowering:
    """Capability-injected lowering collaborator for `Release` ops across framed, spliced, and frameless modes."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            addr: FrameAddressing,
            deps: DepsTracker,
            locks: ArrayLocks,
            mat: ValueMaterializer,
            frames: FrameSync,
            resuming: CalleeResumer,
            deopt_emit: DeoptEmitter,
            frameless: FramelessHelper | None,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._addr = addr
        self._deps = deps
        self._locks = locks
        self._mat = mat
        self._frames = frames
        self._resuming = resuming
        self._deopt_emit = deopt_emit
        self._fl = frameless

    def _release_compact(self, op: Release, state: FrameState, ref: MirValue) -> None:
        # First-tier compact release (3 MIR blocks instead of 7): sync frame, delegate no-finalizer
        # decrefs (immortals, refcount > 1, ints/floats/strings/etc.) to `ll_close_sr_if_nofin`, and
        # only close + check `frame->frame_obj` when a destructor might actually run Python (avoiding
        # false deopts when `frame->frame_obj` was already materialized earlier, e.g. StopAsyncIteration).
        mir = self._mir
        assets = self._assets
        b = mir.b
        self._frames.sync(state)
        b.set_instr_ptr(op.at.offset)
        need = check.not_none(b.call(
            assets.helper('ll_close_sr_if_nofin'),
            [(Ty.L, ref), (Ty.L, mir.tstate), (Ty.L, b.tid)],
            ty=Ty.W,
        ))
        slow = mir.cont(cold=True)
        cont = mir.cont()
        b.jnz(need, slow, cont)
        b.block(slow, cold=True)
        if assets.use_deopt_vm:
            self._deopt_emit.emit_framed_release_compact_slow(op, state, cont)
        else:
            left = mir.cont(cold=True)
            b.sr_xclose(ref)
            frame_obj = b.load(b.add(b.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
            b.jnz_nonnull(frame_obj, left, cont)
            b.block(left, cold=True)
            self._locks.emit_unlock_all_array_locks()
            self._mat.materialize_viter_slots(state)
            for v in state.drops:
                b.sr_xclose(mir.val(v))
            for other in op.args[1:]:
                b.sr_xclose(mir.val(other))
            b.set_instr_ptr(state.instr.resume_offset)
            self._locks.emit_free_all_int_lists()
            b.ret(DEOPT_SENTINEL)
        b.block(cont)

    def _release_quiet(
            self,
            op: Release,
            state: FrameState,
            ref: MirValue,
            slow: str,
            cont: str,
            *,
            leave: bool,
    ) -> None:
        mir = self._mir
        assets = self._assets
        mat = self._mat
        frames = self._frames
        b = mir.b
        if leave or mir.sides == mir.force_side:
            b.jmp(slow)
        else:
            emit_close_if_nofin(mir, assets, ref, slow, cont, val_type=release_val_type(op.args[0]))

        mir.sides += 1
        b.block(slow, cold=True)
        if assets.use_deopt_vm:
            self._deopt_emit.emit_framed_release_quiet(op, state)
            b.block(cont)
            return

        self._locks.emit_unlock_all_array_locks()
        mat.begin_virt_cache()
        try:
            objects = frames.flush(state)
            for depth, entry in enumerate(state.stack):
                slot = mir.nlp + depth
                if frames.held.get(slot) == entry:
                    continue
                mat.store_viter_slot(slot, entry, mat.frame_form(entry, objects))
        finally:
            mat.end_virt_cache()

        self._addr.set_frame_sp(len(state.stack))
        b.set_instr_ptr(op.at.offset)
        mat.materialize_viter_slots(state, sliced_only=True)
        b.sr_xclose(ref)
        mat.materialize_viter_slots(state)
        mat.close_owned_vrs(state)
        for v in state.drops:
            b.sr_xclose(mir.val(v))
        for other in op.args[1:]:
            b.sr_xclose(mir.val(other))
        b.set_instr_ptr(state.instr.resume_offset)
        self._locks.emit_free_all_int_lists()
        b.ret(DEOPT_SENTINEL)
        b.block(cont)

    def _release_slow(
            self,
            op: Release,
            state: FrameState,
            ref: MirValue,
            slow: str,
            cont: str,
            *,
            leave: bool,
            check_frame_obj: bool = True,
    ) -> None:
        mir = self._mir
        assets = self._assets
        addr = self._addr
        mat = self._mat
        frames = self._frames
        b = mir.b
        if leave or mir.sides == mir.force_side:
            b.jmp(slow)
        else:
            emit_close_if_nofin(mir, assets, ref, slow, cont, val_type=release_val_type(op.args[0]))

        mir.sides += 1

        # The reference may be the object's last: its deallocation can run Python, which finds the frame as the
        # interpreter would have it - pending locals given their objects, the operand stack in its slots (a machine
        # number as an object made for the occasion), the instruction the one being run.
        b.block(slow, cold=True)
        if assets.use_deopt_vm:
            self._deopt_emit.emit_framed_release_slow(
                op,
                state,
                cont,
                leave=leave,
                check_frame_obj=check_frame_obj,
            )
            b.block(cont)
            return

        mat.begin_virt_cache()
        try:
            objects = frames.flush(state)
            made: list[MirValue] = []
            for depth, entry in enumerate(state.stack):
                slot = mir.nlp + depth
                if frames.held.get(slot) == entry:
                    continue
                form = mat.frame_form(entry, objects)
                b.store(form, addr.slot(slot), ty=Ty.L)
                if (
                    entry.dup or
                    type(entry.value) in VIRTUAL_VALUE_OPS or
                    (entry.local is None and entry.value.rep in (Rep.INT, Rep.FLOAT))
                ):
                    made.append(form)
        finally:
            mat.end_virt_cache()

        addr.set_frame_sp(len(state.stack))
        b.set_instr_ptr(op.at.offset)
        left = mir.cont(cold=True)
        back = mir.cont(cold=True)
        b.sr_xclose(ref)
        if leave:
            b.jmp(left)
        elif not check_frame_obj:
            b.jmp(back)
        else:
            # Python that ran can have written this frame's locals only through a frame object (docs/74)
            frame_obj = b.load(b.add(b.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
            b.jnz_nonnull(frame_obj, left, back)

        b.block(left, cold=True)
        self._locks.emit_unlock_all_array_locks()
        mat.materialize_viter_slots(state)
        mat.close_owned_vrs(state)
        for v in state.drops:
            b.sr_xclose(mir.val(v))
        for other in op.args[1:]:
            b.sr_xclose(mir.val(other))
        b.set_instr_ptr(state.instr.resume_offset)
        self._locks.emit_free_all_int_lists()
        b.ret(DEOPT_SENTINEL)
        b.block(back, cold=True)
        self._deps.emit_deps_cold_check(left)
        for form in made:
            b.sr_close(form)  # (the stack's machine numbers stay machine numbers)
        b.jmp(cont)
        b.block(cont)

    def emit_release(self, op: Release, *, leave: bool) -> None:
        """`leave`: for tests - the path that may run Python is always taken, and always ends in the interpreter."""

        mir = self._mir
        assets = self._assets
        mat = self._mat
        frames = self._frames
        b = mir.b
        state = check.not_none(op.state)
        if self._fl is not None:
            ref = mir.val(op.args[0])
            slow = mir.cont(cold=True)
            cont = mir.cont()
            if leave or mir.sides == mir.force_side:
                b.jmp(slow)
            else:
                emit_close_if_nofin(mir, assets, ref, slow, cont, val_type=release_val_type(op.args[0]))

            mir.sides += 1
            b.block(slow, cold=True)
            self._fl.emit_resume_exit(
                state,
                offset=op.at.offset,
                next_offset=state.instr.resume_offset,
                pending_drop=ref,
                extra_drops=[mir.val(o) for o in op.args[1:]],
            )
            b.block(cont)
            return

        if state.callee is not None:
            self._resuming.release_in_body(op, leave=leave)
            return

        ref = mir.val(op.args[0])
        if op.observed:
            # the frame in order first, whatever the reference is to; then it is given up, and the code goes on
            if leave:
                frames.sync(state)
            else:
                mat.begin_virt_cache()
                try:
                    frames.sync(state, made_out=frames.call_out_made)
                finally:
                    mat.end_virt_cache()
            b.set_instr_ptr(op.at.offset)
            b.sr_xclose(ref)
            if leave:
                self._locks.emit_unlock_all_array_locks()
                mat.close_owned_vrs(state)
                for v in state.drops:
                    b.sr_xclose(mir.val(v))
                for other in op.args[1:]:
                    b.sr_xclose(mir.val(other))
                b.set_instr_ptr(state.instr.resume_offset)
                self._locks.emit_free_all_int_lists()
                b.ret(DEOPT_SENTINEL)
                b.block(mir.cont())
            return

        if (
            mir.fast and
            not leave and
            op.check_frame and
            mir.force_side is None and
            not self._deps.deps.has_deps and
            not state.pending and
            not any(
                e.dup or
                type(e.value) in VIRTUAL_VALUE_OPS or
                (e.local is None and e.value.rep in (Rep.INT, Rep.FLOAT))
                for e in state.stack
            )
        ):
            self._release_compact(op, state, ref)
            return

        slow = mir.cont(cold=True)
        cont = mir.cont()
        if op.quiet:
            self._release_quiet(op, state, ref, slow, cont, leave=leave)
            return

        self._release_slow(
            op,
            state,
            ref,
            slow,
            cont,
            leave=leave,
            check_frame_obj=op.check_frame,
        )
