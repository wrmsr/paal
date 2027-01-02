"""
HIR-to-Deopt-Mini-VM emitters (`DeoptEmitter`) for framed leaves, Release slow paths, CheckBreaker exits,
spliced resuming exits (`DeoptSplicedEmitter`), and frameless resume exits (`deoptfl.py`, docs/114).

Translates cold HIR `FrameState` materialization into compact `SiteProgram` bytecode executed by C++
`hir_deopt_vm(table, fp, reg_save, site_id)`, emitting a single `ColdExit` or `ColdCall` instruction per site.
"""
import typing as ta

from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import CheckBreaker
from ..ir.ops import Release
from ..ir.ops import is_raw_int_list_val
from ..ir.optraits import is_virtual_composite
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Value
from . import deoptfl
from .arraylocks import ArrayLocks
from .assets import RuntimeAssets
from .deoptspliced import DeoptSplicedEmitter
from .deoptvirtuals import DeoptVirtualEmitter
from .deoptvm import DEOPT_TABLE_PLACEHOLDER
from .deoptvm import STORE_MODE_RAW
from .deoptvm import V_DEOPT_SENTINEL
from .deoptvm import V_NULL
from .deoptvm import V_SR_NULL
from .deoptvm import V_TSTATE
from .deoptvm import VREF_NONE
from .depstracker import DepsTracker
from .framesync import FrameSync
from .lowerrecords import MissTarget
from .mirstate import MirEmitter


if ta.TYPE_CHECKING:
    from .resuming import CalleeResumer


##


class DeoptEmitter:
    """Emits `ColdExit`/`ColdCall` sites targeting `hir_deopt_vm` for all cold HIR exit paths."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            deps: DepsTracker,
            locks: ArrayLocks,
            frames: FrameSync,
            resuming: CalleeResumer,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._deps = deps
        self._frames = frames
        self._virtuals = DeoptVirtualEmitter(mir, assets, locks)
        self._spliced = DeoptSplicedEmitter(mir, assets, self._virtuals, resuming)

    #
    # 1. Framed top-level leave

    def emit_framed_leave(
            self,
            label: str,
            state: FrameState,
            held: ta.Mapping[int, StackEntry],
            refill: tuple[int, int, int, int] | None,
            miss_targets: ta.Sequence[MissTarget] = (),
    ) -> None:
        mir = self._mir
        assets = self._assets
        virt = self._virtuals
        b = mir.b
        b.heading('hir (leave)', here=False)
        b.block(label, cold=True)

        viter_loads = virt.preload_viter_slots(state.stack)
        prog = assets.deopt_table.new_site()
        prog.set_ctx(prog.val(mir.tstate), prog.val(mir.caller_frame), prog.val(b.bytecode), mir.nlp)

        if miss_targets:
            virt.emit_miss_targets(prog, miss_targets)
        virt.emit_unlock_arrays(prog)

        virt_cache: dict[Value, int] = {}
        virt.emit_flush(prog, state, virt_cache)
        for depth, entry in enumerate(state.stack):
            slot = mir.nlp + depth
            if held.get(slot) != entry:
                v_form, mode, _ = virt.emit_frame_form(prog, entry, virt_cache, track_made=False)
                virt.emit_store_viter_slot(prog, slot, entry, v_form, mode, viter_loads)

        prog.set_sp_ip(depth=len(state.stack), ip_off=state.instr.resume_offset)

        if refill is not None:
            g_addr, b_addr, nm_addr, cell_addr = refill
            prog.refill_global(
                prog.const_addr(g_addr),
                prog.const_addr(b_addr),
                prog.const_addr(nm_addr),
                prog.const_addr(cell_addr),
            )

        virt.emit_materialize_viter_slots(prog, state, viter_loads, virt_cache=virt_cache)

        closes = virt.collect_owned_vr_closes(prog, state)
        for dv in state.drops:
            closes.append(virt.hir_val(prog, dv))
        prog.xclose_many(closes)
        virt.emit_free_int_lists(prog)
        prog.ret(V_DEOPT_SENTINEL)

        sid, svals = assets.deopt_table.finish_site(prog)
        b.cold_exit(sid, assets.address('hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals, sparse_regs=True)

    #
    # 2. Framed Release slow paths (quiet, non-quiet, first-tier compact)

    def emit_framed_release_quiet(self, op: Release, state: FrameState) -> None:
        mir = self._mir
        assets = self._assets
        virt = self._virtuals
        held_map = self._frames.held
        b = mir.b
        viter_loads = virt.preload_viter_slots(state.stack)
        prog = assets.deopt_table.new_site()
        prog.set_ctx(prog.val(mir.tstate), prog.val(mir.caller_frame), prog.val(b.bytecode), mir.nlp)

        virt.emit_unlock_arrays(prog)
        virt_cache: dict[Value, int] = {}
        virt.emit_flush(prog, state, virt_cache)
        for depth, entry in enumerate(state.stack):
            slot = mir.nlp + depth
            if held_map.get(slot) == entry:
                continue
            v_form, mode, _ = virt.emit_frame_form(prog, entry, virt_cache, track_made=False)
            virt.emit_store_viter_slot(prog, slot, entry, v_form, mode, viter_loads)

        prog.set_sp_ip(depth=len(state.stack), ip_off=op.at.offset)
        virt.emit_materialize_viter_slots(prog, state, viter_loads, sliced_only=True, virt_cache=virt_cache)
        prog.xclose(virt.hir_val(prog, op.args[0]))
        virt.emit_materialize_viter_slots(prog, state, viter_loads, non_sliced_only=True, virt_cache=virt_cache)

        closes = virt.collect_owned_vr_closes(prog, state)
        for dv in state.drops:
            closes.append(virt.hir_val(prog, dv))
        for other in op.args[1:]:
            closes.append(virt.hir_val(prog, other))
        prog.xclose_many(closes)
        prog.set_sp_ip(ip_off=state.instr.resume_offset)
        virt.emit_free_int_lists(prog)
        prog.ret(V_DEOPT_SENTINEL)

        sid, svals = assets.deopt_table.finish_site(prog)
        b.cold_exit(sid, assets.address('hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals, sparse_regs=True)

    def emit_framed_release_slow(
            self,
            op: Release,
            state: FrameState,
            cont: str,
            *,
            leave: bool,
            check_frame_obj: bool = True,
    ) -> None:
        mir = self._mir
        assets = self._assets
        virt = self._virtuals
        held_map = self._frames.held
        b = mir.b
        viter_loads = virt.preload_viter_slots(state.stack)
        prog = assets.deopt_table.new_site()
        prog.set_ctx(prog.val(mir.tstate), prog.val(mir.caller_frame), prog.val(b.bytecode), mir.nlp)

        virt_cache: dict[Value, int] = {}
        virt.emit_flush(prog, state, virt_cache)
        made: list[int] = []
        for depth, entry in enumerate(state.stack):
            slot = mir.nlp + depth
            if held_map.get(slot) == entry:
                continue
            v_form, mode, is_made = virt.emit_frame_form(prog, entry, virt_cache, track_made=not leave)
            virt.emit_store_viter_slot(prog, slot, entry, v_form, mode, viter_loads)
            if is_made:
                made.append(v_form)

        prog.set_sp_ip(depth=len(state.stack), ip_off=op.at.offset)
        prog.xclose(virt.hir_val(prog, op.args[0]))

        if not leave:
            deps = self._deps
            v_dep = prog.const_addr(deps.deps.addr) if deps.has_deps else VREF_NONE
            if check_frame_obj or deps.has_deps:
                t_bad = prog.check_frame_or_deps(check_frame_obj=check_frame_obj, v_dep_valid=v_dep)
                j_left = prog.jump_if_nonzero_placeholder(t_bad)
                prog.xclose_many(made)
                virt.emit_unflush_virtual_pending(prog, state)
                prog.ret(V_NULL)
                prog.patch_jump(j_left)
            else:
                prog.xclose_many(made)
                virt.emit_unflush_virtual_pending(prog, state)
                prog.ret(V_NULL)
                sid, svals = assets.deopt_table.finish_site(prog)
                b.cold_call(sid, assets.address('hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals, sparse_regs=True)
                b.jmp(cont)
                return

        virt.emit_unlock_arrays(prog)
        virt.emit_materialize_viter_slots(prog, state, viter_loads, virt_cache=virt_cache)
        closes = virt.collect_owned_vr_closes(prog, state)
        for dv in state.drops:
            closes.append(virt.hir_val(prog, dv))
        for other in op.args[1:]:
            closes.append(virt.hir_val(prog, other))
        prog.xclose_many(closes)
        prog.set_sp_ip(ip_off=state.instr.resume_offset)
        virt.emit_free_int_lists(prog)

        if leave:
            prog.ret(V_DEOPT_SENTINEL)
            sid, svals = assets.deopt_table.finish_site(prog)
            b.cold_exit(sid, assets.address('hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals, sparse_regs=True)
        else:
            prog.ret(prog.const_u64(1))
            sid, svals = assets.deopt_table.finish_site(prog)
            rc = check.not_none(b.cold_call(
                sid, assets.address('hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals, sparse_regs=True,
            ))
            b.jnz(b.cmp('cnel', rc, 0, ty=Ty.W), mir.ret_deopt_label(), cont)

    def emit_framed_release_compact_slow(self, op: Release, state: FrameState, cont: str) -> None:
        mir = self._mir
        assets = self._assets
        virt = self._virtuals
        b = mir.b
        viter_loads = virt.preload_viter_slots(state.stack)
        prog = assets.deopt_table.new_site()
        prog.set_ctx(prog.val(mir.tstate), prog.val(mir.caller_frame), prog.val(b.bytecode), mir.nlp)

        prog.xclose(virt.hir_val(prog, op.args[0]))
        t_bad = prog.check_frame_or_deps(check_frame_obj=True)
        j_left = prog.jump_if_nonzero_placeholder(t_bad)
        prog.ret(V_NULL)
        prog.patch_jump(j_left)

        virt.emit_unlock_arrays(prog)
        virt.emit_materialize_viter_slots(prog, state, viter_loads, virt_cache={})
        closes = [virt.hir_val(prog, dv) for dv in state.drops]
        for other in op.args[1:]:
            closes.append(virt.hir_val(prog, other))
        prog.xclose_many(closes)
        prog.set_sp_ip(ip_off=state.instr.resume_offset)
        virt.emit_free_int_lists(prog)
        prog.ret(prog.const_u64(1))

        sid, svals = assets.deopt_table.finish_site(prog)
        rc = check.not_none(b.cold_call(
            sid, assets.address('hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals, sparse_regs=True,
        ))
        b.jnz(b.cmp('cnel', rc, 0, ty=Ty.W), mir.ret_deopt_label(), cont)

    def emit_framed_check_breaker_pending(self, op: CheckBreaker, state: FrameState) -> MirValue:
        """
        Factor a framed post-call `CheckBreaker` mismatch into one resuming `hir_deopt_vm` call (docs/137 §5.4):
        flushes/orders frame state, runs `ll_check_pending_breaker(tstate, entry_breaker)`, and closes temporary
        `made` stackrefs + restores frame SP on non-raising outcomes (`1` continue / `2` leave), leaving them live
        on `0` (raised) for exception unwinding.
        """

        mir = self._mir
        assets = self._assets
        virt = self._virtuals
        held_map = self._frames.held
        b = mir.b
        prog = assets.deopt_table.new_site()
        prog.set_ctx(prog.val(mir.tstate), prog.val(mir.caller_frame), prog.val(b.bytecode), mir.nlp)

        virt_cache: dict[Value, int] = {}
        virt.emit_flush(prog, state, virt_cache)
        made: list[int] = []
        made_slots: list[int] = []
        for depth, entry in enumerate(state.stack):
            slot = mir.nlp + depth
            if held_map.get(slot) == entry:
                continue
            v_form, mode, is_made = virt.emit_frame_form(prog, entry, virt_cache, track_made=True)
            prog.store_frame(slot, v_form, mode)
            if is_made:
                made.append(v_form)
                made_slots.append(slot)

        prog.set_sp_ip(depth=len(state.stack), ip_off=op.instr.offset)
        t_went = prog.call_helper(
            prog.const_addr(assets.address('ll_check_pending_breaker')),
            [V_TSTATE, prog.val(mir.entry_breaker)],
            want_result=True,
        )
        has_virt_pending = any(is_virtual_composite(v) or is_raw_int_list_val(v) for _, v in state.pending)
        if made or has_virt_pending:
            restore_sp = (max(held_map) - mir.nlp + 1) if held_map else 0
            j_raised = prog.jump_if_zero_placeholder(t_went)
            if made:
                prog.xclose_many(made)
                for slot in made_slots:
                    prog.store_frame(slot, V_SR_NULL, STORE_MODE_RAW)
            if has_virt_pending:
                virt.emit_unflush_virtual_pending(prog, state)
            if restore_sp != len(state.stack):
                prog.set_sp_ip(depth=restore_sp)
            prog.patch_jump(j_raised)
        prog.ret(t_went)

        sid, svals = assets.deopt_table.finish_site(prog)
        return check.not_none(b.cold_call(
            sid, assets.address('hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals, sparse_regs=True,
        ))

    #
    # 3. Spliced callee resuming exit

    def emit_spliced_resuming(
            self,
            label: str,
            state: FrameState,
            held: ta.Mapping[int, StackEntry],
            refill: tuple[int, int, int, int] | None,
            miss_targets: ta.Sequence[MissTarget] = (),
    ) -> None:
        self._spliced.emit_spliced_resuming(label, state, held, refill, miss_targets)

    #
    # 4. Frameless resume exit (`fl`, `ub`, `coro_sync`)

    def emit_frameless_resume_exit(
            self,
            state: FrameState,
            *,
            offset: int | None = None,
            next_offset: int = -1,
            pending_drop: MirValue | None = None,
            pop_stack: int = 0,
            is_leaf: bool = True,
            extra_drops: ta.Sequence[MirValue] = (),
            close_popped: bool = False,
            miss_targets: ta.Sequence[MissTarget] = (),
    ) -> None:
        deoptfl.emit_frameless_resume_exit(
            self._virtuals,
            state,
            offset=offset,
            next_offset=next_offset,
            pending_drop=pending_drop,
            pop_stack=pop_stack,
            is_leaf=is_leaf,
            extra_drops=extra_drops,
            close_popped=close_popped,
            miss_targets=miss_targets,
        )
