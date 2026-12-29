"""
HIR-to-Deopt-Mini-VM emitters (`DeoptEmitter`) for framed leaves, spliced resuming exits, Release slow paths,
and frameless resume exits (docs/114).

Translates cold HIR `FrameState` materialization into compact `SiteProgram` bytecode executed by C++
`hir_deopt_vm(table, fp, reg_save, site_id)`, emitting a single `ColdExit` or `ColdCall` instruction per site.
Frameless resume exit encoding lives in `deoptfl.py`.
"""
import struct
import typing as ta

from ... import _rt
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.graphs import Leave
from ..ir.ops import BoxBool
from ..ir.ops import CheckBreaker
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import Null
from ..ir.ops import Release
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDict
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualFunc
from ..ir.ops import VirtualList
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTupleIter
from ..ir.optraits import NO_RELEASE_REF_OPS
from ..ir.optraits import VirtualValue
from ..ir.optraits import is_virtual_composite
from ..ir.optraits import is_virtual_ref_iter
from ..ir.optraits import is_virtual_value
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Value
from . import deoptfl
from .arraylocks import ArrayLocks
from .assets import RuntimeAssets
from .deoptvm import DEOPT_TABLE_PLACEHOLDER
from .deoptvm import REC_FIELD_F32
from .deoptvm import REC_FIELD_INLINE_OBJ
from .deoptvm import REC_FIELD_OBJ
from .deoptvm import REC_FIELD_U8
from .deoptvm import REC_FIELD_U16
from .deoptvm import REC_FIELD_U32
from .deoptvm import REC_FIELD_U64
from .deoptvm import RERUN_BINOP_ADD
from .deoptvm import RERUN_BINOP_GETITEM
from .deoptvm import RERUN_BINOP_MUL
from .deoptvm import RERUN_BINOP_SUB
from .deoptvm import RERUN_BINOP_TRUEDIV
from .deoptvm import RERUN_CALL
from .deoptvm import RERUN_CALL_EX
from .deoptvm import RERUN_CALL_KW
from .deoptvm import RERUN_COMPARE_OP
from .deoptvm import RERUN_CONTAINS_OP
from .deoptvm import RERUN_LOAD_ATTR_GENERIC
from .deoptvm import RERUN_LOAD_ATTR_GETTER
from .deoptvm import RERUN_STORE_ATTR
from .deoptvm import RERUN_STORE_SUBSCR
from .deoptvm import SR_SUB_AS_OBJ_BORROW
from .deoptvm import SR_SUB_DUP
from .deoptvm import SR_SUB_NEW_NULLABLE
from .deoptvm import SR_SUB_STEAL_OBJ
from .deoptvm import STORE_MODE_BORROW
from .deoptvm import STORE_MODE_DUP
from .deoptvm import STORE_MODE_RAW
from .deoptvm import STORE_MODE_STEAL_OBJ
from .deoptvm import V_DEOPT_SENTINEL
from .deoptvm import V_FALSE_SR
from .deoptvm import V_FRAME
from .deoptvm import V_NO_RESULT
from .deoptvm import V_NONE_SR
from .deoptvm import V_NULL
from .deoptvm import V_SR_NULL
from .deoptvm import V_TRUE_SR
from .deoptvm import V_TSTATE
from .deoptvm import VREF_NONE
from .deoptvm import SiteProgram
from .deoptvm import vref_local_borrow
from .deoptvm import vref_temp
from .depstracker import DepsTracker
from .framesync import FrameSync
from .lowerrecords import MissTarget
from .mirstate import MirEmitter


if ta.TYPE_CHECKING:
    from .resuming import CalleeResumer


##


_DISCARD_RESULT: int = 1 << 29
_PUSH_NULL: int = 1 << 30
_HAS_CTORS: int = 2

_F64_STRUCT = struct.Struct('<d')
_U64_STRUCT = struct.Struct('<Q')

_ALLOC_KIND_MAP: ta.Mapping[str, int] = frozendict({
    'obj': REC_FIELD_OBJ,
    'inline_obj': REC_FIELD_INLINE_OBJ,
    'bool': REC_FIELD_U8,
    'i8': REC_FIELD_U8,
    'u8': REC_FIELD_U8,
    'i16': REC_FIELD_U16,
    'u16': REC_FIELD_U16,
    'i32': REC_FIELD_U32,
    'u32': REC_FIELD_U32,
    'i64': REC_FIELD_U64,
    'u64': REC_FIELD_U64,
    'f64': REC_FIELD_U64,
    'f32': REC_FIELD_F32,
})

_BINOP_RERUN_KIND: ta.Mapping[int, int] = frozendict({
    0: RERUN_BINOP_ADD,
    5: RERUN_BINOP_MUL,
    10: RERUN_BINOP_SUB,
    11: RERUN_BINOP_TRUEDIV,
    26: RERUN_BINOP_GETITEM,
})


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
        self._locks = locks
        self._frames = frames
        self._resuming = resuming

    @property
    def mir(self) -> MirEmitter:
        return self._mir

    @property
    def assets(self) -> RuntimeAssets:
        return self._assets

    #
    # Shared value & virtual-object encoding primitives

    def hir_val(self, prog: SiteProgram, v: Value) -> int:
        if isinstance(v, Null):
            return V_SR_NULL

        if isinstance(v, Const):
            if v.obj is None:
                return V_NONE_SR
            if v.obj is True:
                return V_TRUE_SR
            if v.obj is False:
                return V_FALSE_SR
            mv = self._mir.val(v)
            return prog.val(mv, is_ptr=isinstance(mv, MirConst))

        if isinstance(v, ConstInt):
            if self._mir.relocating:
                return prog.const_scalar(v.value)
            return prog.const_u64(v.value)

        if isinstance(v, ConstBool):
            return prog.const_scalar(1) if v.value else V_NULL

        if isinstance(v, ConstFloat):
            bits = _U64_STRUCT.unpack(_F64_STRUCT.pack(v.obj))[0]
            return prog.const_scalar(bits)

        return prog.val(self._mir.val(v))

    def emit_unlock_arrays(self, prog: SiteProgram) -> None:
        locks = self._locks
        assets = self._assets
        n_locks = locks.array_lock_count
        n_caches = locks.array_cache_count
        if n_locks <= 0 and n_caches <= 0:
            return

        v_lbuf = prog.val(check.not_none(locks.array_lock_buf)) if n_locks > 0 else V_NULL
        if n_caches > 0 and assets.can_resolve_helper('ll_array_cache_clear'):
            v_cbuf = prog.val(locks.array_cache_buf)
            v_clr = prog.const_addr(assets.address('ll_array_cache_clear'))
            eff_caches = n_caches
        else:
            v_cbuf = V_NULL
            v_clr = V_NULL
            eff_caches = 0

        if n_locks > 0 or eff_caches > 0:
            prog.unlock_arrays(v_lbuf, n_locks, v_cbuf, eff_caches, v_clr)

    def emit_miss_targets(
            self,
            prog: SiteProgram,
            miss_targets: ta.Sequence[MissTarget],
    ) -> None:
        assets = self._assets
        for mt in miss_targets:
            v_obj = prog.val(mt.obj_val, is_ptr=isinstance(mt.obj_val, MirConst))
            if mt.is_sr:
                v_obj = prog.sr_op(v_obj, SR_SUB_AS_OBJ_BORROW)
            args = [prog.const_addr(mt.word_addr), v_obj]
            if mt.extra_word is not None:
                args.append(prog.const_addr(mt.extra_word) if mt.extra_word else V_NULL)
            prog.call_helper(prog.const_addr(assets.address(mt.helper_name)), args)

    def _prepare_elem_sr(
            self,
            prog: SiteProgram,
            a: Value,
            virt_cache: dict[Value, int] | None,
            elem_temps: list[int],
    ) -> int:
        if a.rep is Rep.INT:
            t = prog.box_int(self.hir_val(prog, a), as_sr=True)
            elem_temps.append(t)
            return t

        if a.rep is Rep.FLOAT:
            t = prog.box_float(self.hir_val(prog, a), as_sr=True)
            elem_temps.append(t)
            return t

        if a.rep is Rep.BOOL:
            return prog.box_bool(self.hir_val(prog, a), as_sr=True)

        if is_virtual_value(a):
            t = self.emit_materialize_virtual(prog, a, virt_cache)
            elem_temps.append(t)
            return t

        if isinstance(a, Null):
            return V_SR_NULL

        return self.hir_val(prog, a)

    def _emit_nullable_virtual(
            self,
            prog: SiteProgram,
            is_none_val: Value,
            build_fn: ta.Callable[[], int],
    ) -> int:
        out_t = prog.alloc_tmp()
        j_none = prog.jump_if_nonzero_placeholder(self.hir_val(prog, is_none_val))
        made_v = build_fn()
        prog.mov(out_t, made_v)
        j_end = prog.jump_placeholder()
        prog.patch_jump(j_none)
        prog.mov(out_t, V_NONE_SR)
        prog.patch_jump(j_end)
        return vref_temp(out_t)

    def _emit_mat_record_body(
            self,
            prog: SiteProgram,
            v: VirtualRecord,
            fargs: ta.Sequence[Value],
            vc: dict[Value, int] | None,
    ) -> int:
        assets = self._assets
        elem_temps: list[int] = []
        ctor = v.ctor
        if ctor is None:
            cls_t = check.not_none(v.type)
            fields: list[tuple[int, int, int]] = []
            for (off, kind, _), a in zip(v.alloc_stores, fargs, strict=True):
                fk = _ALLOC_KIND_MAP[kind]
                if fk in (REC_FIELD_OBJ, REC_FIELD_INLINE_OBJ):
                    va = self._prepare_elem_sr(prog, a, vc, elem_temps)
                else:
                    va = self.hir_val(prog, a)
                fields.append((off, fk, va))
            res_v = prog.mat_record_alloc(prog.const_addr(id(cls_t)), fields)
        else:
            f_vrefs = [self._prepare_elem_sr(prog, a, vc, elem_temps) for a in fargs]
            res_v = prog.mat_record_ctor(
                prog.const_addr(assets.address('ll_alloc_dataclass_unchecked')),
                self.hir_val(prog, v.args[0]),
                prog.const_addr(ctor.stores_addr),
                f_vrefs,
            )

        prog.xclose_many(elem_temps)
        return res_v

    def emit_materialize_virtual(
            self,
            prog: SiteProgram,
            v: VirtualValue,
            virt_cache: dict[Value, int] | None,
    ) -> int:
        if isinstance(v, VirtualEmptyDict):
            return prog.mat_dict(())

        if isinstance(v, VirtualBoundMethod):
            return prog.mat_bound_method(self.hir_val(prog, v.args[0]), self.hir_val(prog, v.args[1]))

        if isinstance(v, VirtualFunc):
            v_fobj = prog.val(self._mir.fl_state.func) if self._mir.fl_state is not None else VREF_NONE
            return prog.mat_func(
                self.hir_val(prog, v.args[0]),
                v_fobj,
                [self.hir_val(prog, c) for c in v.args[1:]],
            )

        if virt_cache is not None and v in virt_cache:
            return prog.sr_op(virt_cache[v], SR_SUB_DUP)

        if isinstance(v, VirtualRecord):
            if v.nullable:
                res = self._emit_nullable_virtual(
                    prog,
                    v.args[1],
                    lambda: self._emit_mat_record_body(prog, v, v.args[2:], None),
                )
            else:
                res = self._emit_mat_record_body(prog, v, v.args[1:], virt_cache)

        elif isinstance(v, VirtualList):
            def _mat_vl(elems: ta.Sequence[Value], vc: dict[Value, int] | None) -> int:
                elem_temps: list[int] = []
                el_vrefs = [self._prepare_elem_sr(prog, a, vc, elem_temps) for a in elems]
                res_v = prog.mat_list(el_vrefs)
                prog.xclose_many(elem_temps)
                return res_v

            if v.nullable:
                res = self._emit_nullable_virtual(prog, v.args[0], lambda: _mat_vl(v.args[1:], None))
            else:
                res = _mat_vl(v.args, virt_cache)

        elif isinstance(v, VirtualDict):
            def _mat_vd(kv_args: ta.Sequence[Value], vc: dict[Value, int] | None) -> int:
                elem_temps: list[int] = []
                kv_vrefs = [self._prepare_elem_sr(prog, a, vc, elem_temps) for a in kv_args]
                res_v = prog.mat_dict(kv_vrefs)
                prog.xclose_many(elem_temps)
                return res_v

            if v.nullable:
                res = self._emit_nullable_virtual(prog, v.args[0], lambda: _mat_vd(v.args[1:], None))
            else:
                res = _mat_vd(v.args, virt_cache)

        elif not v.args:
            res = prog.mat_tuple(())

        else:
            elem_temps_t: list[int] = []
            el_vrefs_t = [self._prepare_elem_sr(prog, a, virt_cache, elem_temps_t) for a in v.args]
            res = prog.mat_tuple(el_vrefs_t)
            prog.xclose_many(elem_temps_t)

        if virt_cache is not None:
            virt_cache[v] = res
        return res

    def _emit_flush(
            self,
            prog: SiteProgram,
            state: FrameState,
            virt_cache: dict[Value, int] | None,
    ) -> None:
        live = dict(state.live)
        for index, v in state.pending:
            if is_virtual_composite(v):
                if index in live:
                    j_skip = prog.jump_if_zero_placeholder(self.hir_val(prog, live[index]))
                    v_ref = self.emit_materialize_virtual(prog, v, None)
                    prog.flush_local_sr(index, v_ref)
                    prog.patch_jump(j_skip)
                else:
                    v_ref = self.emit_materialize_virtual(prog, v, virt_cache)
                    prog.flush_local_sr(index, v_ref)

            elif v.rep is Rep.INT:
                v_live = self.hir_val(prog, live[index]) if index in live else VREF_NONE
                prog.flush_local_int(index, self.hir_val(prog, v), v_live)

            else:
                v_live = self.hir_val(prog, live[index]) if index in live else VREF_NONE
                prog.flush_local_float(index, self.hir_val(prog, v), v_live)

    def _emit_unflush_virtual_pending(
            self,
            prog: SiteProgram,
            state: FrameState,
    ) -> None:
        """
        Clear virtual-composite `state.pending` locals flushed before a resuming `Release` slow path: once
        `check_frame_or_deps` confirms the frame was not observed, restoring NULL preserves PEA's `slot_has_real`
        invariant so a later folded `SwapLocal`/`StoreLocal` cannot leak the materialized container.
        """

        live = dict(state.live)
        for index, v in state.pending:
            if not is_virtual_composite(v):
                continue
            if index in live:
                j_skip = prog.jump_if_zero_placeholder(self.hir_val(prog, live[index]))
                prog.flush_local_sr(index, V_SR_NULL)
                prog.patch_jump(j_skip)
            else:
                prog.flush_local_sr(index, V_SR_NULL)

    def _emit_frame_form(
            self,
            prog: SiteProgram,
            entry: StackEntry,
            virt_cache: dict[Value, int] | None,
            *,
            track_made: bool,
    ) -> tuple[int, int, bool]:
        """Return `(vref, store_mode, is_made)` matching `ValueMaterializer.frame_form`."""

        if entry.local is not None:
            return vref_local_borrow(entry.local), STORE_MODE_RAW, False

        v = entry.value

        if is_virtual_value(v):
            return self.emit_materialize_virtual(prog, v, virt_cache), STORE_MODE_RAW, True

        if is_virtual_ref_iter(v):
            return self.hir_val(prog, v.args[0]), STORE_MODE_RAW, False

        if isinstance(v, (VirtualRangeIter, VirtualTupleIter)):
            return V_NONE_SR, STORE_MODE_RAW, False

        if v.rep is Rep.INT:
            return prog.box_int(self.hir_val(prog, v), as_sr=True), STORE_MODE_RAW, True

        if v.rep is Rep.FLOAT:
            return prog.box_float(self.hir_val(prog, v), as_sr=True), STORE_MODE_RAW, True

        if v.rep is Rep.BOOL:
            return prog.box_bool(self.hir_val(prog, v), as_sr=True), STORE_MODE_RAW, False

        if entry.dup:
            if track_made:
                return prog.sr_op(self.hir_val(prog, v), SR_SUB_DUP), STORE_MODE_RAW, True
            return self.hir_val(prog, v), STORE_MODE_DUP, False

        if entry.owned or isinstance(v, (Const, Null, BoxBool)):
            return self.hir_val(prog, v), STORE_MODE_RAW, False

        return self.hir_val(prog, v), STORE_MODE_BORROW, False

    #
    # Virtual-iterator preload & slot materialization

    def preload_viter_slots(
            self,
            stack: ta.Sequence[StackEntry],
            *,
            sliced_only: bool = False,
            non_sliced_only: bool = False,
            skip_sliced_idx: bool = False,
    ) -> dict[tuple[str, Value], MirValue]:
        """
        Emit `b.load` for `alloc8` virtual-iterator state before `ColdExit`/`ColdCall` so QBE's `promote()`
        keeps hot loop counters in SSA registers instead of forcing them to stay in stack memory.
        """

        mir = self._mir
        b = mir.b
        vi = mir.viter
        out: dict[tuple[str, Value], MirValue] = {}
        for entry in stack:
            v = entry.value
            is_sliced = isinstance(v, VirtualSeqIter) and v.sliced
            if sliced_only and not is_sliced:
                continue
            if non_sliced_only and is_sliced:
                continue

            if isinstance(v, (VirtualSeqIter, VirtualEnumIter)):
                if not (is_sliced and skip_sliced_idx) and ('idx', v) not in out:
                    out[('idx', v)] = b.load(vi.idx[v], ty=Ty.L)
                if isinstance(v, VirtualSeqIter) and v.sliced and ('end', v) not in out:
                    out[('end', v)] = b.load(vi.end[v], ty=Ty.L)

            elif isinstance(v, VirtualDictIter):
                if ('pos', v) not in out:
                    out[('pos', v)] = b.load(vi.dict_pos[v], ty=Ty.L)
                    out[('used', v)] = b.load(vi.dict_used[v], ty=Ty.L)
                    out[('rem', v)] = b.load(vi.dict_rem[v], ty=Ty.L)

            elif isinstance(v, VirtualSetIter):
                if ('pos', v) not in out:
                    out[('pos', v)] = b.load(vi.set_pos[v], ty=Ty.L)
                    out[('used', v)] = b.load(vi.set_used[v], ty=Ty.L)
                    out[('rem', v)] = b.load(vi.set_rem[v], ty=Ty.L)

            elif isinstance(v, VirtualTupleIter):
                if ('idx', v) not in out:
                    out[('idx', v)] = b.load(vi.idx[v], ty=Ty.L)

            elif isinstance(v, VirtualRangeIter):
                if ('cur', v) not in out:
                    out[('cur', v)] = b.load(vi.range_cur[v], ty=Ty.L)
                    out[('rem', v)] = b.load(vi.range_rem[v], ty=Ty.L)
                    if not isinstance(v.args[2], ConstInt):
                        out[('step', v)] = b.load(vi.range_step[v], ty=Ty.L)

        return out

    def _emit_store_viter_slot(
            self,
            prog: SiteProgram,
            slot: int,
            entry: StackEntry,
            v_form: int,
            mode: int,
            viter_loads: ta.Mapping[tuple[str, Value], MirValue],
            *,
            sliced_use_ptr: bool = False,
    ) -> None:
        v = entry.value
        if isinstance(v, VirtualSeqIter) and v.sliced:
            if sliced_use_ptr:
                v_idx = prog.deref_loc(self._mir.viter.idx[v])
            else:
                v_idx = prog.val(viter_loads[('idx', v)])
            j_skip = prog.jump_if_eq_i64_placeholder(v_idx, -2)
            prog.store_frame(slot, v_form, mode)
            prog.patch_jump(j_skip)
        else:
            prog.store_frame(slot, v_form, mode)

    def _emit_materialize_viter_one(
            self,
            prog: SiteProgram,
            depth: int,
            v: Value,
            viter_loads: ta.Mapping[tuple[str, Value], MirValue],
            *,
            write_minus2: bool,
    ) -> None:
        mir = self._mir
        assets = self._assets

        if isinstance(v, VirtualSeqIter) and v.sliced:
            if write_minus2:
                idx_alloc = mir.viter.idx[v]
                v_idx_ptr = prog.val(idx_alloc)
                v_idx = prog.deref_loc(idx_alloc)
            else:
                v_idx_ptr = V_NULL
                v_idx = prog.val(viter_loads[('idx', v)])

            j_skip = prog.jump_if_eq_i64_placeholder(v_idx, -2)
            v_end = prog.val(viter_loads[('end', v)])
            sl_helper = (
                'll_make_bytes_slice_iter_steal' if v.kind is bytes else
                'll_make_tuple_slice_iter_steal' if v.kind is tuple else
                'll_make_list_slice_iter_steal'
            )
            t_it = prog.call_helper(
                prog.const_addr(assets.address(sl_helper)),
                [self.hir_val(prog, v.args[0]), v_idx, v_end],
                want_result=True,
                oom_fatal=True,
                wrap_sr_steal=True,
            )
            if write_minus2:
                prog.store_mem_i64_imm(v_idx_ptr, -2)
            prog.store_frame(mir.nlp + depth, t_it, STORE_MODE_RAW)
            prog.patch_jump(j_skip)
            return

        if isinstance(v, (VirtualSeqIter, VirtualEnumIter)):
            v_idx = prog.val(viter_loads[('idx', v)])
            if isinstance(v, VirtualEnumIter):
                helper_name = 'll_make_enum_iter_steal'
            elif v.reverse:
                helper_name = 'll_make_rev_iter_steal'
            else:
                helper_name = 'll_make_seq_iter_steal'

            t_it = prog.call_helper(
                prog.const_addr(assets.address(helper_name)),
                [self.hir_val(prog, v.args[0]), v_idx],
                want_result=True,
                oom_fatal=True,
                wrap_sr_steal=True,
            )
            prog.store_frame(mir.nlp + depth, t_it, STORE_MODE_RAW)

        elif isinstance(v, VirtualDictIter):
            t_it = prog.call_helper(
                prog.const_addr(assets.address('ll_make_dict_iter_steal')),
                [
                    self.hir_val(prog, v.args[0]),
                    prog.const_scalar(v.mode | (4 if v.frozen else 0)),
                    prog.val(viter_loads[('pos', v)]),
                    prog.val(viter_loads[('used', v)]),
                    prog.val(viter_loads[('rem', v)]),
                ],
                want_result=True,
                oom_fatal=True,
                wrap_sr_steal=True,
            )
            prog.store_frame(mir.nlp + depth, t_it, STORE_MODE_RAW)

        elif isinstance(v, VirtualSetIter):
            t_it = prog.call_helper(
                prog.const_addr(assets.address('ll_make_set_iter_steal')),
                [
                    self.hir_val(prog, v.args[0]),
                    prog.val(viter_loads[('pos', v)]),
                    prog.val(viter_loads[('used', v)]),
                    prog.val(viter_loads[('rem', v)]),
                ],
                want_result=True,
                oom_fatal=True,
                wrap_sr_steal=True,
            )
            prog.store_frame(mir.nlp + depth, t_it, STORE_MODE_RAW)

        elif isinstance(v, VirtualTupleIter):
            v_idx = prog.val(viter_loads[('idx', v)])
            arg_vrefs = [self.hir_val(prog, a) for a in v.args]
            t_tup = prog.mat_tuple(arg_vrefs)
            # Framed VirtualTupleIter owns its element refs (ll_make_tuple_steal stole them); close them now.
            prog.xclose_many(arg_vrefs)
            helper_name = 'll_make_rev_iter_steal' if v.reverse else 'll_make_seq_iter_steal'
            t_it = prog.call_helper(
                prog.const_addr(assets.address(helper_name)),
                [t_tup, v_idx],
                want_result=True,
                oom_fatal=True,
                wrap_sr_steal=True,
            )
            prog.store_frame(mir.nlp + depth, t_it, STORE_MODE_RAW)

        elif isinstance(v, VirtualRangeIter):
            v_step = (
                self.hir_val(prog, v.args[2])
                if isinstance(v.args[2], ConstInt) else
                prog.val(viter_loads[('step', v)])
            )
            t_it = prog.call_helper(
                prog.const_addr(assets.address('ll_make_range_iter')),
                [prog.val(viter_loads[('cur', v)]), prog.val(viter_loads[('rem', v)]), v_step],
                want_result=True,
                oom_fatal=True,
                wrap_sr_steal=True,
            )
            prog.store_frame(mir.nlp + depth, t_it, STORE_MODE_RAW)

    def _emit_materialize_viter_slots(
            self,
            prog: SiteProgram,
            state: FrameState,
            viter_loads: ta.Mapping[tuple[str, Value], MirValue],
            *,
            limit: int | None = None,
            sliced_only: bool = False,
            non_sliced_only: bool = False,
            write_minus2: bool = False,
    ) -> None:
        stack = state.stack if limit is None else state.stack[:limit]
        for depth, entry in enumerate(stack):
            v = entry.value
            is_sliced = isinstance(v, VirtualSeqIter) and v.sliced
            if sliced_only and not is_sliced:
                continue
            if non_sliced_only and is_sliced:
                continue

            self._emit_materialize_viter_one(prog, depth, v, viter_loads, write_minus2=write_minus2)

    def _collect_owned_vr_closes(
            self,
            prog: SiteProgram,
            state: FrameState,
            *,
            stack_limit: int | None = None,
    ) -> list[int]:
        out: list[int] = []
        seen: set[int] = set()
        for _, v in state.pending:
            if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen:
                seen.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        out.append(self.hir_val(prog, a))

        stack = state.stack if stack_limit is None else state.stack[:stack_limit]
        for e in stack:
            v = e.value
            if e.owned and not e.dup and isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen:
                seen.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        out.append(self.hir_val(prog, a))

        return out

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
        b = mir.b
        b.heading('hir (leave)', here=False)
        b.block(label, cold=True)

        viter_loads = self.preload_viter_slots(state.stack)
        prog = assets.deopt_table.new_site()
        prog.set_ctx(prog.val(mir.tstate), prog.val(mir.caller_frame), prog.val(b.bytecode), mir.nlp)

        if miss_targets:
            self.emit_miss_targets(prog, miss_targets)
        self.emit_unlock_arrays(prog)

        virt_cache: dict[Value, int] = {}
        self._emit_flush(prog, state, virt_cache)
        for depth, entry in enumerate(state.stack):
            slot = mir.nlp + depth
            if held.get(slot) != entry:
                v_form, mode, _ = self._emit_frame_form(prog, entry, virt_cache, track_made=False)
                self._emit_store_viter_slot(prog, slot, entry, v_form, mode, viter_loads)

        prog.set_sp_ip(depth=len(state.stack), ip_off=state.instr.resume_offset)

        if refill is not None:
            g_addr, b_addr, nm_addr, cell_addr = refill
            prog.refill_global(
                prog.const_addr(g_addr),
                prog.const_addr(b_addr),
                prog.const_addr(nm_addr),
                prog.const_addr(cell_addr),
            )

        self._emit_materialize_viter_slots(prog, state, viter_loads)

        closes = self._collect_owned_vr_closes(prog, state)
        for dv in state.drops:
            closes.append(self.hir_val(prog, dv))
        prog.xclose_many(closes)
        prog.ret(V_DEOPT_SENTINEL)

        sid, svals = assets.deopt_table.finish_site(prog)
        b.cold_exit(sid, assets.address('hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals, sparse_regs=True)

    #
    # 2. Framed Release slow paths (quiet, non-quiet, first-tier compact)

    def emit_framed_release_quiet(self, op: Release, state: FrameState) -> None:
        mir = self._mir
        assets = self._assets
        held_map = self._frames.held
        b = mir.b
        viter_loads = self.preload_viter_slots(state.stack)
        prog = assets.deopt_table.new_site()
        prog.set_ctx(prog.val(mir.tstate), prog.val(mir.caller_frame), prog.val(b.bytecode), mir.nlp)

        self.emit_unlock_arrays(prog)
        virt_cache: dict[Value, int] = {}
        self._emit_flush(prog, state, virt_cache)
        for depth, entry in enumerate(state.stack):
            slot = mir.nlp + depth
            if held_map.get(slot) == entry:
                continue
            v_form, mode, _ = self._emit_frame_form(prog, entry, virt_cache, track_made=False)
            self._emit_store_viter_slot(prog, slot, entry, v_form, mode, viter_loads)

        prog.set_sp_ip(depth=len(state.stack), ip_off=op.at.offset)
        self._emit_materialize_viter_slots(prog, state, viter_loads, sliced_only=True)
        prog.xclose(self.hir_val(prog, op.args[0]))
        self._emit_materialize_viter_slots(prog, state, viter_loads, non_sliced_only=True)

        closes = self._collect_owned_vr_closes(prog, state)
        for dv in state.drops:
            closes.append(self.hir_val(prog, dv))
        for other in op.args[1:]:
            closes.append(self.hir_val(prog, other))
        prog.xclose_many(closes)
        prog.set_sp_ip(ip_off=state.instr.resume_offset)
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
        held_map = self._frames.held
        b = mir.b
        viter_loads = self.preload_viter_slots(state.stack)
        prog = assets.deopt_table.new_site()
        prog.set_ctx(prog.val(mir.tstate), prog.val(mir.caller_frame), prog.val(b.bytecode), mir.nlp)

        virt_cache: dict[Value, int] = {}
        self._emit_flush(prog, state, virt_cache)
        made: list[int] = []
        for depth, entry in enumerate(state.stack):
            slot = mir.nlp + depth
            if held_map.get(slot) == entry:
                continue
            v_form, mode, is_made = self._emit_frame_form(prog, entry, virt_cache, track_made=not leave)
            self._emit_store_viter_slot(prog, slot, entry, v_form, mode, viter_loads)
            if is_made:
                made.append(v_form)

        prog.set_sp_ip(depth=len(state.stack), ip_off=op.at.offset)
        prog.xclose(self.hir_val(prog, op.args[0]))

        if not leave:
            deps = self._deps
            v_dep = prog.const_addr(deps.deps.addr) if deps.has_deps else VREF_NONE
            if check_frame_obj or deps.has_deps:
                t_bad = prog.check_frame_or_deps(check_frame_obj=check_frame_obj, v_dep_valid=v_dep)
                j_left = prog.jump_if_nonzero_placeholder(t_bad)
                prog.xclose_many(made)
                self._emit_unflush_virtual_pending(prog, state)
                prog.ret(V_NULL)
                prog.patch_jump(j_left)
            else:
                prog.xclose_many(made)
                self._emit_unflush_virtual_pending(prog, state)
                prog.ret(V_NULL)
                sid, svals = assets.deopt_table.finish_site(prog)
                b.cold_call(sid, assets.address('hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals, sparse_regs=True)
                b.jmp(cont)
                return

        self.emit_unlock_arrays(prog)
        self._emit_materialize_viter_slots(prog, state, viter_loads)
        closes = self._collect_owned_vr_closes(prog, state)
        for dv in state.drops:
            closes.append(self.hir_val(prog, dv))
        for other in op.args[1:]:
            closes.append(self.hir_val(prog, other))
        prog.xclose_many(closes)
        prog.set_sp_ip(ip_off=state.instr.resume_offset)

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
        b = mir.b
        viter_loads = self.preload_viter_slots(state.stack)
        prog = assets.deopt_table.new_site()
        prog.set_ctx(prog.val(mir.tstate), prog.val(mir.caller_frame), prog.val(b.bytecode), mir.nlp)

        prog.xclose(self.hir_val(prog, op.args[0]))
        t_bad = prog.check_frame_or_deps(check_frame_obj=True)
        j_left = prog.jump_if_nonzero_placeholder(t_bad)
        prog.ret(V_NULL)
        prog.patch_jump(j_left)

        self.emit_unlock_arrays(prog)
        self._emit_materialize_viter_slots(prog, state, viter_loads)
        closes = [self.hir_val(prog, dv) for dv in state.drops]
        for other in op.args[1:]:
            closes.append(self.hir_val(prog, other))
        prog.xclose_many(closes)
        prog.set_sp_ip(ip_off=state.instr.resume_offset)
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
        held_map = self._frames.held
        b = mir.b
        prog = assets.deopt_table.new_site()
        prog.set_ctx(prog.val(mir.tstate), prog.val(mir.caller_frame), prog.val(b.bytecode), mir.nlp)

        virt_cache: dict[Value, int] = {}
        self._emit_flush(prog, state, virt_cache)
        made: list[int] = []
        made_slots: list[int] = []
        for depth, entry in enumerate(state.stack):
            slot = mir.nlp + depth
            if held_map.get(slot) == entry:
                continue
            v_form, mode, is_made = self._emit_frame_form(prog, entry, virt_cache, track_made=True)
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
        has_virt_pending = any(is_virtual_composite(v) for _, v in state.pending)
        if made or has_virt_pending:
            restore_sp = (max(held_map) - mir.nlp + 1) if held_map else 0
            j_raised = prog.jump_if_zero_placeholder(t_went)
            if made:
                prog.xclose_many(made)
                for slot in made_slots:
                    prog.store_frame(slot, V_SR_NULL, STORE_MODE_RAW)
            if has_virt_pending:
                self._emit_unflush_virtual_pending(prog, state)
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

    def _emit_own_value(
            self,
            prog: SiteProgram,
            v: Value,
            virt_cache: dict[Value, int] | None,
    ) -> int:
        if is_virtual_value(v):
            return self.emit_materialize_virtual(prog, v, virt_cache)

        if v.rep is Rep.INT:
            return prog.box_int(self.hir_val(prog, v), as_sr=True)

        if v.rep is Rep.FLOAT:
            return prog.box_float(self.hir_val(prog, v), as_sr=True)

        if v.rep is Rep.BOOL:
            return prog.box_bool(self.hir_val(prog, v), as_sr=True)

        if isinstance(v, Null):
            return V_SR_NULL

        return prog.sr_op(self.hir_val(prog, v), SR_SUB_NEW_NULLABLE)

    def _emit_callee_push_value(
            self,
            prog: SiteProgram,
            v: Value,
            virt_cache: dict[Value, int] | None,
            callee_temps: list[int],
    ) -> int:
        if is_virtual_value(v):
            t = self.emit_materialize_virtual(prog, v, virt_cache)
            callee_temps.append(t)
            return t

        if v.rep is Rep.INT:
            t = prog.box_int(self.hir_val(prog, v), as_sr=True)
            callee_temps.append(t)
            return t

        if v.rep is Rep.FLOAT:
            t = prog.box_float(self.hir_val(prog, v), as_sr=True)
            callee_temps.append(t)
            return t

        if v.rep is Rep.BOOL:
            return prog.box_bool(self.hir_val(prog, v), as_sr=True)

        if isinstance(v, Null):
            return V_SR_NULL

        return self.hir_val(prog, v)

    def _emit_finish_pushed_chain(
            self,
            prog: SiteProgram,
            v_ck_frame: int,
            chain: ta.Sequence[CalleeFrame],
            v_result: int,
            callee_drops: ta.Sequence[Value],
            *,
            leaf_start: bool,
            dst_tmp: int,
            virt_cache: dict[Value, int] | None = None,
    ) -> None:
        has_ctors = any(cf.ctor_inst is not None for cf in chain)
        active_ctors = [cf.ctor_inst for cf in chain if cf.ctor_inst is not None]
        skipped: set[int] = set()
        drop_vrefs: list[int] = []
        for v in callee_drops:
            if any(v is ci for ci in active_ctors) and id(v) not in skipped:
                skipped.add(id(v))
            else:
                drop_vrefs.append(self.hir_val(prog, v))

        levels: list[tuple[int, int]] = []
        for level, cf in enumerate(reversed(chain)):
            if level == 0 and leaf_start:
                raw = -1
            elif cf.next_offset >= 0:
                raw = (
                    cf.next_offset |
                    (_PUSH_NULL if cf.push_null else 0) |
                    (_DISCARD_RESULT if cf.discard_result else 0)
                )
            else:
                raw = -1

            v_off = prog.const_scalar(raw)
            if has_ctors and cf.ctor_inst is not None:
                v_ci = (
                    self.emit_materialize_virtual(prog, cf.ctor_inst, virt_cache)
                    if is_virtual_value(cf.ctor_inst) else
                    self.hir_val(prog, cf.ctor_inst)
                )
            else:
                v_ci = VREF_NONE
            levels.append((v_off, v_ci))

        prog.finish_pushed(
            v_ck_frame,
            v_result,
            pops=0,
            flags=_HAS_CTORS if has_ctors else 0,
            levels=levels,
            drops=drop_vrefs,
            dst_tmp=dst_tmp,
        )

    def _emit_spliced_rerun_undone(
            self,
            prog: SiteProgram,
            state: FrameState,
            callee: CalleeFrame,
            outermost: CalleeFrame,
            base: int,
            window: int,
            virt_cache: dict[Value, int],
            callee_drops: ta.Sequence[Value],
            res_tmp: int,
    ) -> None:
        mir = self._mir
        assets = self._assets
        call = state.instr
        made_win = [self._emit_own_value(prog, entry.value, virt_cache) for entry in state.stack[base:]]
        for at, ref_v in enumerate(made_win):
            prog.store_frame(mir.nlp + base + at, ref_v, STORE_MODE_RAW)
        prog.set_sp_ip(depth=len(state.stack))

        if not outermost.quiet:
            callee_sa = 0 if mir.is_forced else _rt.code_state_addr(callee.func.__code__)
            prog.note_resume(
                prog.const_addr(callee_sa) if callee_sa else V_NULL,
                callee.instr.offset if callee_sa else 0,
            )

        opname = call.opinfo.name
        if opname == 'CALL':
            prog.rerun_call(RERUN_CALL, base, window, call.oparg, dst_tmp=res_tmp)

        elif opname == 'CALL_KW':
            prog.rerun_call(RERUN_CALL_KW, base, window, call.oparg, dst_tmp=res_tmp)

        elif opname == 'CALL_FUNCTION_EX':
            prog.rerun_call(RERUN_CALL_EX, base, window, 0, dst_tmp=res_tmp)

        elif opname == 'STORE_ATTR':
            check.state(window == 2)
            prog.rerun_call(
                RERUN_STORE_ATTR,
                base,
                window,
                0,
                v_e0=prog.const_addr(id(mir.names[call.oparg])),
                dst_tmp=res_tmp,
            )

        elif opname == 'STORE_SUBSCR':
            check.state(window == 3)
            prog.rerun_call(RERUN_STORE_SUBSCR, base, window, 0, dst_tmp=res_tmp)

        elif opname == 'BINARY_OP' and (bkind := _BINOP_RERUN_KIND.get(call.oparg)) is not None:
            check.state(window == 2)
            prog.rerun_call(bkind, base, window, 0, dst_tmp=res_tmp)

        elif opname == 'COMPARE_OP':
            check.state(window == 2)
            prog.rerun_call(RERUN_COMPARE_OP, base, window, call.oparg, dst_tmp=res_tmp)

        elif opname == 'CONTAINS_OP':
            check.state(window == 2)
            prog.rerun_call(RERUN_CONTAINS_OP, base, window, call.oparg, dst_tmp=res_tmp)

        else:
            check.state(
                (opname == 'LOAD_ATTR' and window == 1) or
                (opname == 'LOAD_SUPER_ATTR' and window == 3),
            )
            entered_through = _rt.code_state_addr(outermost.func.__code__)
            if opname == 'LOAD_SUPER_ATTR':
                check.state(bool(entered_through))

            if entered_through:
                prog.rerun_call(
                    RERUN_LOAD_ATTR_GETTER,
                    base,
                    window,
                    1 if opname == 'LOAD_SUPER_ATTR' else 0,
                    v_e0=prog.const_addr(assets.address('ll_call_getter')),
                    v_e1=prog.const_addr(id(outermost.func)),
                    v_e2=prog.const_addr(entered_through),
                    dst_tmp=res_tmp,
                )
            else:
                prog.rerun_call(
                    RERUN_LOAD_ATTR_GENERIC,
                    base,
                    window,
                    call.oparg,
                    v_e0=prog.const_addr(assets.address('ll_getattr')),
                    v_e1=self.hir_val(prog, state.stack[base].value),
                    dst_tmp=res_tmp,
                )

        prog.xclose_many([self.hir_val(prog, dv) for dv in callee_drops])

    def _emit_spliced_push_done_chain(
            self,
            prog: SiteProgram,
            callee: CalleeFrame,
            chain: ta.Sequence[CalleeFrame],
            outermost: CalleeFrame,
            base: int,
            virt_cache: dict[Value, int],
            callee_drops: ta.Sequence[Value],
            res_tmp: int,
    ) -> None:
        mir = self._mir
        prog.set_sp_ip(depth=base)
        if not outermost.quiet:
            callee_sa = 0 if mir.is_forced else _rt.code_state_addr(callee.func.__code__)
            prog.note_resume(
                prog.const_addr(callee_sa) if callee_sa else V_NULL,
                callee.instr.offset if callee_sa else 0,
            )

        prev_tmp = prog.alloc_tmp()
        prog.mov(prev_tmp, V_FRAME)
        callee_temps: list[int] = []
        done_jumps: list[int] = []

        for idx, cf in enumerate(chain):
            off = cf.instr.resume_offset if idx == len(chain) - 1 else cf.instr.offset
            cf_vals: list[int] = []
            for lv in cf.locals:
                if lv is None:
                    cf_vals.append(V_SR_NULL)
                else:
                    cf_vals.append(self._emit_callee_push_value(prog, lv, virt_cache, callee_temps))

            for se in cf.stack:
                cf_vals.append(self._emit_callee_push_value(prog, se.value, virt_cache, callee_temps))

            shape = len(cf.locals) | (len(cf.stack) << 16) | (off << 32)
            t_pushed = prog.push_callee_frame(
                vref_temp(prev_tmp),
                prog.const_addr(id(cf.func)),
                prog.const_scalar(shape),
                cf_vals,
            )
            j_ok = prog.jump_if_nonzero_placeholder(t_pushed)
            if idx == 0:
                prog.mov(res_tmp, V_NULL)
                prog.xclose_many(callee_temps)
                prog.xclose_many([self.hir_val(prog, dv) for dv in callee_drops])
            else:
                self._emit_finish_pushed_chain(
                    prog,
                    vref_temp(prev_tmp),
                    chain[:idx],
                    V_NULL,
                    callee_drops,
                    leaf_start=False,
                    dst_tmp=res_tmp,
                    virt_cache=virt_cache,
                )
                prog.xclose_many(callee_temps)

            done_jumps.append(prog.jump_placeholder())
            prog.patch_jump(j_ok)
            prog.mov(prev_tmp, t_pushed)

        self._emit_finish_pushed_chain(
            prog,
            vref_temp(prev_tmp),
            chain,
            V_NO_RESULT,
            callee_drops,
            leaf_start=True,
            dst_tmp=res_tmp,
            virt_cache=virt_cache,
        )
        prog.xclose_many(callee_temps)
        for jp in done_jumps:
            prog.patch_jump(jp)

    def _emit_spliced_resumed_tail(
            self,
            prog: SiteProgram,
            state: FrameState,
            base: int,
            made: ta.Sequence[int],
            caller_drops: ta.Sequence[Value],
            viter_loads: ta.Mapping[tuple[str, Value], MirValue],
            res_tmp: int,
            *,
            check_fo_leave: bool,
    ) -> None:
        mir = self._mir
        call = state.instr

        # Unified resumed exit tail inside the VM:
        # - result == NULL -> leave `made` on frame stack for unwinder, return 0
        # - result != NULL & check_fo_leave & frame->frame_obj != NULL -> run leave_after_op & return DEOPT_SENTINEL
        # - otherwise -> close `made` and return `result`
        v_res = vref_temp(res_tmp)
        j_raised = prog.jump_if_zero_placeholder(v_res)

        if check_fo_leave:
            t_fo = prog.check_frame_or_deps(check_frame_obj=True)
            j_no_fo = prog.jump_if_zero_placeholder(t_fo)

            next_off = mir.next_offset_of(call.offset)
            fo_closes = [self.hir_val(prog, dv) for dv in caller_drops]
            fo_closes.extend(self._collect_owned_vr_closes(prog, state, stack_limit=base))
            drop_ids = {id(dv) for dv in state.drops}
            for entry in state.stack[base:]:
                ev = entry.value
                if isinstance(ev, VirtualBoundMethod):
                    if id(ev.args[0]) not in drop_ids:
                        fo_closes.append(self.hir_val(prog, ev.args[0]))
                    if ev.obj_owned and id(ev.args[1]) not in drop_ids:
                        fo_closes.append(self.hir_val(prog, ev.args[1]))

                elif isinstance(ev, VirtualRecord) and entry.owned and not entry.dup and ev.owned_mask:
                    for k, a in enumerate(ev.args[1:]):
                        if ev.owned_mask & (1 << k):
                            fo_closes.append(self.hir_val(prog, a))

                elif (
                    entry.owned and
                    not entry.dup and
                    ev.rep is Rep.REF and
                    type(ev) not in NO_RELEASE_REF_OPS
                ):
                    fo_closes.append(self.hir_val(prog, ev))

            self._emit_materialize_viter_slots(prog, state, viter_loads, limit=base, non_sliced_only=True)
            prog.xclose_many(fo_closes)
            if call.opinfo.pushes(call.oparg) == 1:
                prog.store_frame(mir.nlp + base, v_res, STORE_MODE_STEAL_OBJ)
                prog.set_sp_ip(depth=base + 1, ip_off=next_off)
            else:
                t_rsr = prog.sr_op(v_res, SR_SUB_STEAL_OBJ)
                prog.xclose(t_rsr)
                prog.set_sp_ip(depth=base, ip_off=next_off)

            prog.ret(V_DEOPT_SENTINEL)
            prog.patch_jump(j_no_fo)

        prog.xclose_many(made)
        prog.ret(v_res)

        prog.patch_jump(j_raised)
        prog.ret(V_NULL)

    def emit_spliced_resuming(
            self,
            label: str,
            state: FrameState,
            held: ta.Mapping[int, StackEntry],
            refill: tuple[int, int, int, int] | None,
            miss_targets: ta.Sequence[MissTarget] = (),
    ) -> None:
        mir = self._mir
        assets = self._assets
        b = mir.b
        resuming = self._resuming
        callee = check.not_none(state.callee)
        chain = callee.chain()
        outermost = chain[0]
        call = state.instr
        window = outermost.window
        base = len(state.stack) - window

        callee_drops, caller_drops = mir.resumed_liveness.split_drops(state, outermost)
        check_fo_leave = (
            mir.fl_state is None and
            bool(state.pending) and
            not isinstance(outermost.resumed.term, Leave) and
            call.opinfo.pushes(call.oparg) in (0, 1)
        )

        b.heading('hir (way out)', here=False)
        b.block(label, cold=True)

        # Preload sliced viter end slots (idx uses LOC_SLOT_ADDR so we can write -2 back), and non-sliced viters
        # below `base` if `check_fo_leave` may need them.
        viter_loads = self.preload_viter_slots(
            state.stack[:base],
            sliced_only=not check_fo_leave,
            skip_sliced_idx=True,
        )

        prog = assets.deopt_table.new_site()
        prog.set_ctx(prog.val(mir.tstate), prog.val(mir.caller_frame), prog.val(b.bytecode), mir.nlp)

        if miss_targets:
            self.emit_miss_targets(prog, miss_targets)
        self.emit_unlock_arrays(prog)

        virt_cache: dict[Value, int] = {}
        self._emit_flush(prog, state, virt_cache)

        made: list[int] = []
        for depth, entry in enumerate(state.stack[:base]):
            slot = mir.nlp + depth
            if held.get(slot) != entry:
                v_form, mode, is_made = self._emit_frame_form(prog, entry, virt_cache, track_made=True)
                self._emit_store_viter_slot(prog, slot, entry, v_form, mode, viter_loads, sliced_use_ptr=True)
                if is_made:
                    made.append(v_form)

        prog.set_sp_ip(ip_off=call.offset)
        self._emit_materialize_viter_slots(
            prog,
            state,
            viter_loads,
            limit=base,
            sliced_only=True,
            write_minus2=True,
        )

        if refill is not None:
            g_addr, b_addr, nm_addr, cell_addr = refill
            prog.set_sp_ip(depth=base)
            prog.refill_global(
                prog.const_addr(g_addr),
                prog.const_addr(b_addr),
                prog.const_addr(nm_addr),
                prog.const_addr(cell_addr),
            )

        res_tmp = prog.alloc_tmp()
        if not callee.done:
            self._emit_spliced_rerun_undone(
                prog,
                state,
                callee,
                outermost,
                base,
                window,
                virt_cache,
                callee_drops,
                res_tmp,
            )
        else:
            self._emit_spliced_push_done_chain(
                prog,
                callee,
                chain,
                outermost,
                base,
                virt_cache,
                callee_drops,
                res_tmp,
            )

        self._emit_spliced_resumed_tail(
            prog,
            state,
            base,
            made,
            caller_drops,
            viter_loads,
            res_tmp,
            check_fo_leave=check_fo_leave,
        )

        sid, svals = assets.deopt_table.finish_site(prog)
        res_mir = check.not_none(b.cold_call(
            sid, assets.address('hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals, sparse_regs=True,
        ))
        shared_lbl = resuming.shared_exit_label(state, outermost, caller_drops, vm_fo_handled=True)
        b.store(res_mir, check.not_none(mir.resumed_home), ty=Ty.L)
        b.jmp(shared_lbl)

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
            self,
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
