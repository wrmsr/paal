"""
Shared HIR-to-Deopt-Mini-VM value encoding, virtual-object materialization, frame flushing, and virtual-iterator
slot materialization (`DeoptVirtualEmitter`).

Used downward by framed leaves (`DeoptEmitter`), spliced-callee resumes (`DeoptSplicedEmitter`), and frameless
resumes (`deoptfl.py`).
"""
import struct
import typing as ta

from ...mir.nodes import Const as MirConst
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import BoxBool
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import Null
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
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.ops import VirtualZipIter
from ..ir.ops import is_raw_float_list_val
from ..ir.ops import is_raw_int_list_val
from ..ir.optraits import VirtualValue
from ..ir.optraits import is_virtual_composite
from ..ir.optraits import is_virtual_ref_iter
from ..ir.optraits import is_virtual_value
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Value
from .arraylocks import ArrayLocks
from .assets import RuntimeAssets
from .deoptvm import REC_FIELD_F32
from .deoptvm import REC_FIELD_INLINE_OBJ
from .deoptvm import REC_FIELD_OBJ
from .deoptvm import REC_FIELD_U8
from .deoptvm import REC_FIELD_U16
from .deoptvm import REC_FIELD_U32
from .deoptvm import REC_FIELD_U64
from .deoptvm import SR_SUB_AS_OBJ_BORROW
from .deoptvm import SR_SUB_BORROW
from .deoptvm import SR_SUB_DUP
from .deoptvm import STORE_MODE_BORROW
from .deoptvm import STORE_MODE_DUP
from .deoptvm import STORE_MODE_RAW
from .deoptvm import V_FALSE_SR
from .deoptvm import V_NONE_SR
from .deoptvm import V_NULL
from .deoptvm import V_SR_NULL
from .deoptvm import V_TRUE_SR
from .deoptvm import VREF_NONE
from .deoptvm import SiteProgram
from .deoptvm import vref_local_borrow
from .deoptvm import vref_temp
from .lowerrecords import MissTarget
from .mirstate import MirEmitter


##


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


class DeoptVirtualEmitter:
    """Deopt-VM value, virtual-object, frame-flush, and virtual-iterator encoding primitives."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            locks: ArrayLocks,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._locks = locks

    @property
    def mir(self) -> MirEmitter:
        return self._mir

    @property
    def assets(self) -> RuntimeAssets:
        return self._assets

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

    def emit_free_int_lists(self, prog: SiteProgram) -> None:
        n_il = self._locks.int_list_count
        if n_il > 0:
            prog.free_int_lists(prog.val(check.not_none(self._locks.int_list_buf)), n_il)

    def emit_materialize_int_list(
            self,
            prog: SiteProgram,
            v: Value,
            virt_cache: dict[Value, int] | None,
    ) -> int:
        if virt_cache is not None and v in virt_cache:
            return prog.sr_op(virt_cache[v], SR_SUB_DUP)
        res = prog.mat_int_list(self.hir_val(prog, v), is_float=is_raw_float_list_val(v))
        if virt_cache is not None:
            virt_cache[v] = res
        return res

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

        if is_raw_int_list_val(a):
            t = self.emit_materialize_int_list(prog, a, virt_cache)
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

    def emit_flush(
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

            elif is_raw_int_list_val(v):
                if index in live:
                    j_skip = prog.jump_if_zero_placeholder(self.hir_val(prog, live[index]))
                    v_ref = self.emit_materialize_int_list(prog, v, None)
                    prog.flush_local_sr(index, v_ref)
                    prog.patch_jump(j_skip)
                else:
                    v_ref = self.emit_materialize_int_list(prog, v, virt_cache)
                    prog.flush_local_sr(index, v_ref)

            elif v.rep is Rep.INT:
                v_live = self.hir_val(prog, live[index]) if index in live else VREF_NONE
                prog.flush_local_int(index, self.hir_val(prog, v), v_live)

            else:
                v_live = self.hir_val(prog, live[index]) if index in live else VREF_NONE
                prog.flush_local_float(index, self.hir_val(prog, v), v_live)

    def emit_unflush_virtual_pending(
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
            if not is_virtual_composite(v) and not is_raw_int_list_val(v):
                continue
            if index in live:
                j_skip = prog.jump_if_zero_placeholder(self.hir_val(prog, live[index]))
                prog.flush_local_sr(index, V_SR_NULL)
                prog.patch_jump(j_skip)
            else:
                prog.flush_local_sr(index, V_SR_NULL)

    def emit_frame_form(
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

        if is_raw_int_list_val(v):
            return self.emit_materialize_int_list(prog, v, virt_cache), STORE_MODE_RAW, True

        if is_virtual_ref_iter(v):
            if is_raw_int_list_val(v.args[0]):
                return V_NONE_SR, STORE_MODE_RAW, False
            return self.hir_val(prog, v.args[0]), STORE_MODE_RAW, False

        if isinstance(v, (VirtualRangeIter, VirtualTupleIter, VirtualZipIter)):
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

            elif isinstance(v, (VirtualTupleIter, VirtualZipIter)):
                if ('idx', v) not in out:
                    out[('idx', v)] = b.load(vi.idx[v], ty=Ty.L)

            elif isinstance(v, VirtualRangeIter):
                if ('cur', v) not in out:
                    out[('cur', v)] = b.load(vi.range_cur[v], ty=Ty.L)
                    out[('rem', v)] = b.load(vi.range_rem[v], ty=Ty.L)
                    if not isinstance(v.args[2], ConstInt):
                        out[('step', v)] = b.load(vi.range_step[v], ty=Ty.L)

        return out

    def emit_store_viter_slot(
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

    def _mat_viter_int_list(
            self,
            prog: SiteProgram,
            v: Value,
            virt_cache: dict[Value, int] | None,
            viter_temps: list[int],
    ) -> int:
        if virt_cache is not None and v in virt_cache:
            return self.emit_materialize_int_list(prog, v, virt_cache)
        t = self.emit_materialize_int_list(prog, v, virt_cache)
        if virt_cache is not None:
            viter_temps.append(t)
            return prog.sr_op(t, SR_SUB_BORROW)
        return t

    def _emit_materialize_viter_one(
            self,
            prog: SiteProgram,
            depth: int,
            v: Value,
            viter_loads: ta.Mapping[tuple[str, Value], MirValue],
            *,
            write_minus2: bool,
            virt_cache: dict[Value, int] | None,
            viter_temps: list[int],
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

            v_seq = (
                self._mat_viter_int_list(prog, v.args[0], virt_cache, viter_temps)
                if is_raw_int_list_val(v.args[0]) else
                self.hir_val(prog, v.args[0])
            )
            t_it = prog.call_helper(
                prog.const_addr(assets.address(helper_name)),
                [v_seq, v_idx],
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

        elif isinstance(v, VirtualZipIter):
            v_idx = prog.val(viter_loads[('idx', v)])
            seq_vrefs: list[int] = []
            for a in v.args:
                if isinstance(a, VirtualTuple):
                    t_tup = self.emit_materialize_virtual(prog, a, None)
                    owned_refs = [
                        self.hir_val(prog, e)
                        for e in a.args
                        if e.rep is Rep.REF and not isinstance(e, (Const, Null, BoxBool))
                    ]
                    prog.xclose_many(owned_refs)
                    seq_vrefs.append(t_tup)
                elif is_raw_int_list_val(a):
                    seq_vrefs.append(self._mat_viter_int_list(prog, a, virt_cache, viter_temps))
                else:
                    seq_vrefs.append(self.hir_val(prog, a))
            while len(seq_vrefs) < 4:
                seq_vrefs.append(V_SR_NULL)
            flags = len(v.args) | (8 if v.strict else 0)
            t_it = prog.call_helper(
                prog.const_addr(assets.address('ll_make_zip_iter_steal')),
                [*seq_vrefs, v_idx, prog.const_scalar(flags)],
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

    def emit_materialize_viter_slots(
            self,
            prog: SiteProgram,
            state: FrameState,
            viter_loads: ta.Mapping[tuple[str, Value], MirValue],
            *,
            limit: int | None = None,
            sliced_only: bool = False,
            non_sliced_only: bool = False,
            write_minus2: bool = False,
            virt_cache: dict[Value, int] | None = None,
    ) -> None:
        stack = state.stack if limit is None else state.stack[:limit]
        viter_temps: list[int] = []
        for depth, entry in enumerate(stack):
            v = entry.value
            is_sliced = isinstance(v, VirtualSeqIter) and v.sliced
            if sliced_only and not is_sliced:
                continue
            if non_sliced_only and is_sliced:
                continue

            self._emit_materialize_viter_one(
                prog,
                depth,
                v,
                viter_loads,
                write_minus2=write_minus2,
                virt_cache=virt_cache,
                viter_temps=viter_temps,
            )
        prog.xclose_many(viter_temps)

    def collect_owned_vr_closes(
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
