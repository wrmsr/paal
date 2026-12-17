"""
HIR-to-Deopt-Mini-VM emitters (`DeoptEmitter`) for framed leaves, spliced resuming exits, Release slow paths,
and frameless resume exits (docs/114).

Translates cold HIR `FrameState` materialization into compact `SiteProgram` bytecode executed by C++
`paal_hir_deopt_vm(table, fp, reg_save, site_id)`, emitting a single `ColdExit` or `ColdCall` instruction per site.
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
from ..ir.ops import Const
from ..ir.ops import ConstBool
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import LoadLocal
from ..ir.ops import Null
from ..ir.ops import Release
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDict
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualList
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Value
from .deoptvm import DEOPT_TABLE_PLACEHOLDER
from .deoptvm import REC_FIELD_F32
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
from .deoptvm import RERUN_LOAD_ATTR_GENERIC
from .deoptvm import RERUN_LOAD_ATTR_GETTER
from .deoptvm import RERUN_STORE_ATTR
from .deoptvm import RERUN_STORE_SUBSCR
from .deoptvm import SR_SUB_AS_OBJ_BORROW
from .deoptvm import SR_SUB_BORROW
from .deoptvm import SR_SUB_DUP
from .deoptvm import SR_SUB_NEW_NULLABLE
from .deoptvm import SR_SUB_STEAL_OBJ
from .deoptvm import STORE_MODE_BORROW
from .deoptvm import STORE_MODE_DUP
from .deoptvm import STORE_MODE_RAW
from .deoptvm import STORE_MODE_STEAL_OBJ
from .deoptvm import V_DEOPT_SENTINEL
from .deoptvm import V_FALSE_SR
from .deoptvm import V_FL_DEOPT
from .deoptvm import V_FL_RESUME
from .deoptvm import V_FRAME
from .deoptvm import V_NO_RESULT
from .deoptvm import V_NONE_SR
from .deoptvm import V_NULL
from .deoptvm import V_SR_NULL
from .deoptvm import V_TRUE_SR
from .deoptvm import V_UB_INT_RESUME
from .deoptvm import VREF_NONE
from .deoptvm import SiteProgram
from .deoptvm import vref_local_borrow
from .deoptvm import vref_temp


if ta.TYPE_CHECKING:
    from .mirlowering import Lowerer


##


_DISCARD_RESULT: int = 1 << 29
_PUSH_NULL: int = 1 << 30
_HAS_CTORS: int = 2

_F64_STRUCT = struct.Struct('<d')
_U64_STRUCT = struct.Struct('<Q')

_ALLOC_KIND_MAP: ta.Mapping[str, int] = {
    'obj': REC_FIELD_OBJ,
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
}

_BINOP_RERUN_KIND: ta.Mapping[int, int] = {
    0: RERUN_BINOP_ADD,
    5: RERUN_BINOP_MUL,
    10: RERUN_BINOP_SUB,
    11: RERUN_BINOP_TRUEDIV,
    26: RERUN_BINOP_GETITEM,
}


class DeoptEmitter:
    """Emits `ColdExit`/`ColdCall` sites targeting `paal_hir_deopt_vm` for all cold HIR exit paths."""

    def __init__(self, lowerer: Lowerer) -> None:
        super().__init__()

        self._lo = lowerer

    # === Value & virtual-object encoding helpers ===

    def _hir_val(self, prog: SiteProgram, v: Value) -> int:
        if isinstance(v, Null):
            return V_SR_NULL
        if isinstance(v, Const):
            if v.obj is None:
                return V_NONE_SR
            if v.obj is True:
                return V_TRUE_SR
            if v.obj is False:
                return V_FALSE_SR
            mv = self._lo.val(v)
            return prog.val(mv, is_ptr=isinstance(mv, MirConst))
        if isinstance(v, ConstInt):
            return prog.const_u64(v.value)
        if isinstance(v, ConstBool):
            return prog.const_u64(1) if v.value else V_NULL
        if isinstance(v, ConstFloat):
            bits = _U64_STRUCT.unpack(_F64_STRUCT.pack(v.obj))[0]
            return prog.const_u64(bits)
        return prog.val(self._lo.val(v))

    def _emit_unlock_arrays(self, prog: SiteProgram) -> None:
        lo = self._lo
        n_locks = lo.array_lock_count
        n_caches = lo.array_cache_count
        if n_locks <= 0 and n_caches <= 0:
            return
        v_lbuf = prog.val(check.not_none(lo._array_lock_buf)) if n_locks > 0 else V_NULL  # noqa: SLF001
        if n_caches > 0 and lo.can_resolve_helper('ll_array_cache_clear'):
            v_cbuf = prog.val(lo.array_cache_buf)
            v_clr = prog.const_addr(lo.address('ll_array_cache_clear'))
            eff_caches = n_caches
        else:
            v_cbuf = V_NULL
            v_clr = V_NULL
            eff_caches = 0
        if n_locks > 0 or eff_caches > 0:
            prog.unlock_arrays(v_lbuf, n_locks, v_cbuf, eff_caches, v_clr)

    def _emit_miss_targets(
            self,
            prog: SiteProgram,
            miss_targets: ta.Sequence[tuple[str, int, MirValue, int | None, bool]],
    ) -> None:
        lo = self._lo
        for helper_name, word_addr, obj_val, extra_word, is_sr in miss_targets:
            v_obj = prog.val(obj_val, is_ptr=isinstance(obj_val, MirConst))
            if is_sr:
                v_obj = prog.sr_op(v_obj, SR_SUB_AS_OBJ_BORROW)
            args = [prog.const_addr(word_addr), v_obj]
            if extra_word is not None:
                args.append(prog.const_addr(extra_word) if extra_word else V_NULL)
            prog.call_helper(prog.const_addr(lo.address(helper_name)), args)

    def _prepare_elem_sr(
            self,
            prog: SiteProgram,
            a: Value,
            virt_cache: dict[Value, int] | None,
            elem_temps: list[int],
    ) -> int:
        if a.rep is Rep.INT:
            t = prog.box_int(self._hir_val(prog, a), as_sr=True)
            elem_temps.append(t)
            return t
        if a.rep is Rep.FLOAT:
            t = prog.box_float(self._hir_val(prog, a), as_sr=True)
            elem_temps.append(t)
            return t
        if a.rep is Rep.BOOL:
            return prog.box_bool(self._hir_val(prog, a), as_sr=True)
        if isinstance(a, (VirtualRecord, VirtualTuple, VirtualList, VirtualDict, VirtualEmptyDict, VirtualBoundMethod)):
            t = self._emit_materialize_virtual(prog, a, virt_cache)
            elem_temps.append(t)
            return t
        if isinstance(a, Null):
            return V_SR_NULL
        return self._hir_val(prog, a)

    def _emit_materialize_virtual(
            self,
            prog: SiteProgram,
            v: VirtualTuple | VirtualList | VirtualDict | VirtualEmptyDict | VirtualBoundMethod | VirtualRecord,
            virt_cache: dict[Value, int] | None,
    ) -> int:
        lo = self._lo
        if isinstance(v, VirtualEmptyDict):
            return prog.mat_dict(())

        if isinstance(v, VirtualBoundMethod):
            return prog.mat_bound_method(self._hir_val(prog, v.args[0]), self._hir_val(prog, v.args[1]))

        if virt_cache is not None and v in virt_cache:
            return prog.sr_op(virt_cache[v], SR_SUB_DUP)

        if isinstance(v, VirtualRecord):
            def _mat_vr_body(fargs: ta.Sequence[Value], vc: dict[Value, int] | None) -> int:
                elem_temps: list[int] = []
                ctor = v.ctor
                if ctor is None:
                    cls_t = check.not_none(v.type)
                    fields: list[tuple[int, int, int]] = []
                    for (off, kind, _), a in zip(v.alloc_stores, fargs, strict=True):
                        fk = _ALLOC_KIND_MAP[kind]
                        if fk == REC_FIELD_OBJ:
                            va = self._prepare_elem_sr(prog, a, vc, elem_temps)
                        else:
                            va = self._hir_val(prog, a)
                        fields.append((off, fk, va))
                    res_v = prog.mat_record_alloc(prog.const_addr(id(cls_t)), fields)
                else:
                    f_vrefs = [self._prepare_elem_sr(prog, a, vc, elem_temps) for a in fargs]
                    res_v = prog.mat_record_ctor(
                        prog.const_addr(lo.address('ll_alloc_dataclass_unchecked')),
                        self._hir_val(prog, v.args[0]),
                        prog.const_addr(ctor.stores_addr),
                        f_vrefs,
                    )
                prog.xclose_many(elem_temps)
                return res_v

            if v.nullable:
                out_t = prog.alloc_tmp()
                j_none = prog.jump_if_nonzero_placeholder(self._hir_val(prog, v.args[1]))
                made_v = _mat_vr_body(v.args[2:], None)
                prog.mov(out_t, made_v)
                j_end = prog.jump_placeholder()
                prog.patch_jump(j_none)
                prog.mov(out_t, V_NONE_SR)
                prog.patch_jump(j_end)
                res = vref_temp(out_t)
            else:
                res = _mat_vr_body(v.args[1:], virt_cache)
            if virt_cache is not None:
                virt_cache[v] = res
            return res

        if isinstance(v, VirtualList):
            def _mat_vl_body(elems: ta.Sequence[Value], vc: dict[Value, int] | None) -> int:
                elem_temps: list[int] = []
                el_vrefs = [self._prepare_elem_sr(prog, a, vc, elem_temps) for a in elems]
                res_v = prog.mat_list(el_vrefs)
                prog.xclose_many(elem_temps)
                return res_v

            if v.nullable:
                out_t = prog.alloc_tmp()
                j_none = prog.jump_if_nonzero_placeholder(self._hir_val(prog, v.args[0]))
                made_v = _mat_vl_body(v.args[1:], None)
                prog.mov(out_t, made_v)
                j_end = prog.jump_placeholder()
                prog.patch_jump(j_none)
                prog.mov(out_t, V_NONE_SR)
                prog.patch_jump(j_end)
                res = vref_temp(out_t)
            else:
                res = _mat_vl_body(v.args, virt_cache)
            if virt_cache is not None:
                virt_cache[v] = res
            return res

        if isinstance(v, VirtualDict):
            def _mat_vd_body(kv_args: ta.Sequence[Value], vc: dict[Value, int] | None) -> int:
                elem_temps: list[int] = []
                kv_vrefs = [self._prepare_elem_sr(prog, a, vc, elem_temps) for a in kv_args]
                res_v = prog.mat_dict(kv_vrefs)
                prog.xclose_many(elem_temps)
                return res_v

            if v.nullable:
                out_t = prog.alloc_tmp()
                j_none = prog.jump_if_nonzero_placeholder(self._hir_val(prog, v.args[0]))
                made_v = _mat_vd_body(v.args[1:], None)
                prog.mov(out_t, made_v)
                j_end = prog.jump_placeholder()
                prog.patch_jump(j_none)
                prog.mov(out_t, V_NONE_SR)
                prog.patch_jump(j_end)
                res = vref_temp(out_t)
            else:
                res = _mat_vd_body(v.args, virt_cache)
            if virt_cache is not None:
                virt_cache[v] = res
            return res

        # VirtualTuple
        if not v.args:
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
            if isinstance(v, (VirtualRecord, VirtualTuple, VirtualList, VirtualDict)):
                if index in live:
                    j_skip = prog.jump_if_zero_placeholder(self._hir_val(prog, live[index]))
                    v_ref = self._emit_materialize_virtual(prog, v, None)
                    prog.flush_local_sr(index, v_ref)
                    prog.patch_jump(j_skip)
                else:
                    v_ref = self._emit_materialize_virtual(prog, v, virt_cache)
                    prog.flush_local_sr(index, v_ref)
            elif v.rep is Rep.INT:
                v_live = self._hir_val(prog, live[index]) if index in live else VREF_NONE
                prog.flush_local_int(index, self._hir_val(prog, v), v_live)
            else:
                v_live = self._hir_val(prog, live[index]) if index in live else VREF_NONE
                prog.flush_local_float(index, self._hir_val(prog, v), v_live)

    def _emit_frame_form(
            self,
            prog: SiteProgram,
            entry: StackEntry,
            virt_cache: dict[Value, int] | None,
            *,
            track_made: bool,
    ) -> tuple[int, int, bool]:
        """Return `(vref, store_mode, is_made)` matching `Lowerer._frame_form`."""

        if entry.local is not None:
            return vref_local_borrow(entry.local), STORE_MODE_RAW, False
        v = entry.value
        if isinstance(v, (VirtualTuple, VirtualList, VirtualDict, VirtualEmptyDict, VirtualBoundMethod, VirtualRecord)):
            return self._emit_materialize_virtual(prog, v, virt_cache), STORE_MODE_RAW, True
        if isinstance(v, (VirtualSeqIter, VirtualEnumIter, VirtualDictIter, VirtualSetIter)):
            return self._hir_val(prog, v.args[0]), STORE_MODE_RAW, False
        if isinstance(v, (VirtualRangeIter, VirtualTupleIter)):
            return V_NONE_SR, STORE_MODE_RAW, False
        if v.rep is Rep.INT:
            return prog.box_int(self._hir_val(prog, v), as_sr=True), STORE_MODE_RAW, True
        if v.rep is Rep.FLOAT:
            return prog.box_float(self._hir_val(prog, v), as_sr=True), STORE_MODE_RAW, True
        if v.rep is Rep.BOOL:
            return prog.box_bool(self._hir_val(prog, v), as_sr=True), STORE_MODE_RAW, False
        if entry.dup:
            if track_made:
                return prog.sr_op(self._hir_val(prog, v), SR_SUB_DUP), STORE_MODE_RAW, True
            return self._hir_val(prog, v), STORE_MODE_DUP, False
        if entry.owned or isinstance(v, (Const, Null, BoxBool)):
            return self._hir_val(prog, v), STORE_MODE_RAW, False
        return self._hir_val(prog, v), STORE_MODE_BORROW, False

    def _preload_viter_slots(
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

        lo = self._lo
        b = lo.b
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
                    out[('idx', v)] = b.load(lo._viter_idx[v], ty=Ty.L)  # noqa: SLF001
                if isinstance(v, VirtualSeqIter) and v.sliced and ('end', v) not in out:
                    out[('end', v)] = b.load(lo._viter_end[v], ty=Ty.L)  # noqa: SLF001

            elif isinstance(v, VirtualDictIter):
                if ('pos', v) not in out:
                    out[('pos', v)] = b.load(lo._vdict_pos[v], ty=Ty.L)  # noqa: SLF001
                    out[('used', v)] = b.load(lo._vdict_used[v], ty=Ty.L)  # noqa: SLF001
                    out[('rem', v)] = b.load(lo._vdict_rem[v], ty=Ty.L)  # noqa: SLF001

            elif isinstance(v, VirtualSetIter):
                if ('pos', v) not in out:
                    out[('pos', v)] = b.load(lo._vset_pos[v], ty=Ty.L)  # noqa: SLF001
                    out[('used', v)] = b.load(lo._vset_used[v], ty=Ty.L)  # noqa: SLF001
                    out[('rem', v)] = b.load(lo._vset_rem[v], ty=Ty.L)  # noqa: SLF001

            elif isinstance(v, VirtualTupleIter):
                if ('idx', v) not in out:
                    out[('idx', v)] = b.load(lo._viter_idx[v], ty=Ty.L)  # noqa: SLF001

            elif isinstance(v, VirtualRangeIter):
                if ('cur', v) not in out:
                    out[('cur', v)] = b.load(lo._vrange_cur[v], ty=Ty.L)  # noqa: SLF001
                    out[('rem', v)] = b.load(lo._vrange_rem[v], ty=Ty.L)  # noqa: SLF001
                    if not isinstance(v.args[2], ConstInt):
                        out[('step', v)] = b.load(lo._vrange_step[v], ty=Ty.L)  # noqa: SLF001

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
                v_idx = prog.deref_loc(self._lo._viter_idx[v])  # noqa: SLF001
            else:
                v_idx = prog.val(viter_loads[('idx', v)])
            j_skip = prog.jump_if_eq_i64_placeholder(v_idx, -2)
            prog.store_frame(slot, v_form, mode)
            prog.patch_jump(j_skip)
        else:
            prog.store_frame(slot, v_form, mode)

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
        lo = self._lo
        stack = state.stack if limit is None else state.stack[:limit]
        for depth, entry in enumerate(stack):
            v = entry.value
            is_sliced = isinstance(v, VirtualSeqIter) and v.sliced
            if sliced_only and not is_sliced:
                continue
            if non_sliced_only and is_sliced:
                continue

            if isinstance(v, (VirtualSeqIter, VirtualEnumIter)):
                if is_sliced:
                    vsi_s = ta.cast(VirtualSeqIter, v)
                    if write_minus2:
                        idx_alloc = lo._viter_idx[vsi_s]  # noqa: SLF001
                        v_idx_ptr = prog.val(idx_alloc)
                        v_idx = prog.deref_loc(idx_alloc)
                    else:
                        v_idx_ptr = V_NULL
                        v_idx = prog.val(viter_loads[('idx', vsi_s)])
                    j_skip = prog.jump_if_eq_i64_placeholder(v_idx, -2)
                    v_end = prog.val(viter_loads[('end', vsi_s)])
                    sl_helper = (
                        'paal_make_bytes_slice_iter_steal' if vsi_s.kind is bytes else
                        'paal_make_tuple_slice_iter_steal' if vsi_s.kind is tuple else
                        'paal_make_list_slice_iter_steal'
                    )
                    t_it = prog.call_helper(
                        prog.const_addr(lo.address(sl_helper)),
                        [self._hir_val(prog, vsi_s.args[0]), v_idx, v_end],
                        want_result=True,
                        oom_fatal=True,
                        wrap_sr_steal=True,
                    )
                    if write_minus2:
                        prog.store_mem_i64_imm(v_idx_ptr, -2)
                    prog.store_frame(lo.nlp + depth, t_it, STORE_MODE_RAW)
                    prog.patch_jump(j_skip)
                    continue

                v_idx = prog.val(viter_loads[('idx', v)])
                if isinstance(v, VirtualEnumIter):
                    helper_name = 'paal_make_enum_iter_steal'
                elif v.reverse:
                    helper_name = 'paal_make_rev_iter_steal'
                else:
                    helper_name = 'paal_make_seq_iter_steal'
                t_it = prog.call_helper(
                    prog.const_addr(lo.address(helper_name)),
                    [self._hir_val(prog, v.args[0]), v_idx],
                    want_result=True,
                    oom_fatal=True,
                    wrap_sr_steal=True,
                )
                prog.store_frame(lo.nlp + depth, t_it, STORE_MODE_RAW)

            elif isinstance(v, VirtualDictIter):
                t_it = prog.call_helper(
                    prog.const_addr(lo.address('paal_make_dict_iter_steal')),
                    [
                        self._hir_val(prog, v.args[0]),
                        prog.const_u64(v.mode | (4 if v.frozen else 0)),
                        prog.val(viter_loads[('pos', v)]),
                        prog.val(viter_loads[('used', v)]),
                        prog.val(viter_loads[('rem', v)]),
                    ],
                    want_result=True,
                    oom_fatal=True,
                    wrap_sr_steal=True,
                )
                prog.store_frame(lo.nlp + depth, t_it, STORE_MODE_RAW)

            elif isinstance(v, VirtualSetIter):
                t_it = prog.call_helper(
                    prog.const_addr(lo.address('paal_make_set_iter_steal')),
                    [
                        self._hir_val(prog, v.args[0]),
                        prog.val(viter_loads[('pos', v)]),
                        prog.val(viter_loads[('used', v)]),
                        prog.val(viter_loads[('rem', v)]),
                    ],
                    want_result=True,
                    oom_fatal=True,
                    wrap_sr_steal=True,
                )
                prog.store_frame(lo.nlp + depth, t_it, STORE_MODE_RAW)

            elif isinstance(v, VirtualTupleIter):
                v_idx = prog.val(viter_loads[('idx', v)])
                arg_vrefs = [self._hir_val(prog, a) for a in v.args]
                t_tup = prog.mat_tuple(arg_vrefs)
                # Framed VirtualTupleIter owns its element refs (ll_make_tuple_steal stole them); close them now.
                prog.xclose_many(arg_vrefs)
                helper_name = 'paal_make_rev_iter_steal' if v.reverse else 'paal_make_seq_iter_steal'
                t_it = prog.call_helper(
                    prog.const_addr(lo.address(helper_name)),
                    [t_tup, v_idx],
                    want_result=True,
                    oom_fatal=True,
                    wrap_sr_steal=True,
                )
                prog.store_frame(lo.nlp + depth, t_it, STORE_MODE_RAW)

            elif isinstance(v, VirtualRangeIter):
                v_step = (
                    prog.const_u64(v.args[2].value)
                    if isinstance(v.args[2], ConstInt)
                    else prog.val(viter_loads[('step', v)])
                )
                t_it = prog.call_helper(
                    prog.const_addr(lo.address('paal_make_range_iter')),
                    [prog.val(viter_loads[('cur', v)]), prog.val(viter_loads[('rem', v)]), v_step],
                    want_result=True,
                    oom_fatal=True,
                    wrap_sr_steal=True,
                )
                prog.store_frame(lo.nlp + depth, t_it, STORE_MODE_RAW)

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
                        out.append(self._hir_val(prog, a))
        stack = state.stack if stack_limit is None else state.stack[:stack_limit]
        for e in stack:
            v = e.value
            if e.owned and not e.dup and isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen:
                seen.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        out.append(self._hir_val(prog, a))
        return out

    # === 1. Framed top-level leave ===

    def emit_framed_leave(
            self,
            label: str,
            state: FrameState,
            held: ta.Mapping[int, StackEntry],
            refill: tuple[int, int, int, int] | None,
            miss_targets: ta.Sequence[tuple[str, int, MirValue, int | None, bool]] = (),
    ) -> None:
        lo = self._lo
        b = lo.b
        b.heading('hir (leave)', here=False)
        b.block(label, cold=True)

        viter_loads = self._preload_viter_slots(state.stack)
        prog = lo.deopt_table.new_site()
        prog.set_ctx(prog.val(lo.tstate), prog.val(lo.caller_frame), prog.val(b.bytecode), lo.nlp)

        if miss_targets:
            self._emit_miss_targets(prog, miss_targets)
        self._emit_unlock_arrays(prog)

        virt_cache: dict[Value, int] = {}
        self._emit_flush(prog, state, virt_cache)

        forms: list[tuple[int, StackEntry, int, int]] = []
        for depth, entry in enumerate(state.stack):
            if held.get(lo.nlp + depth) != entry:
                v_form, mode, _ = self._emit_frame_form(prog, entry, virt_cache, track_made=False)
                forms.append((depth, entry, v_form, mode))

        for depth, entry, v_form, mode in forms:
            self._emit_store_viter_slot(prog, lo.nlp + depth, entry, v_form, mode, viter_loads)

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
            closes.append(self._hir_val(prog, dv))
        prog.xclose_many(closes)
        prog.ret(V_DEOPT_SENTINEL)

        sid, svals = lo.deopt_table.finish_site(prog)
        b.cold_exit(sid, lo.address('paal_hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals)

    # === 2. Framed Release slow paths (quiet, non-quiet, first-tier compact) ===

    def emit_framed_release_quiet(self, op: Release, state: FrameState) -> None:
        lo = self._lo
        b = lo.b
        viter_loads = self._preload_viter_slots(state.stack)
        prog = lo.deopt_table.new_site()
        prog.set_ctx(prog.val(lo.tstate), prog.val(lo.caller_frame), prog.val(b.bytecode), lo.nlp)

        self._emit_unlock_arrays(prog)
        virt_cache: dict[Value, int] = {}
        self._emit_flush(prog, state, virt_cache)
        for depth, entry in enumerate(state.stack):
            slot = lo.nlp + depth
            if lo.held.get(slot) == entry:
                continue
            v_form, mode, _ = self._emit_frame_form(prog, entry, virt_cache, track_made=False)
            self._emit_store_viter_slot(prog, slot, entry, v_form, mode, viter_loads)

        prog.set_sp_ip(depth=len(state.stack), ip_off=op.at.offset)
        self._emit_materialize_viter_slots(prog, state, viter_loads, sliced_only=True)
        prog.xclose(self._hir_val(prog, op.args[0]))
        self._emit_materialize_viter_slots(prog, state, viter_loads, non_sliced_only=True)

        closes = self._collect_owned_vr_closes(prog, state)
        for dv in state.drops:
            closes.append(self._hir_val(prog, dv))
        for other in op.args[1:]:
            closes.append(self._hir_val(prog, other))
        prog.xclose_many(closes)
        prog.set_sp_ip(ip_off=state.instr.resume_offset)
        prog.ret(V_DEOPT_SENTINEL)

        sid, svals = lo.deopt_table.finish_site(prog)
        b.cold_exit(sid, lo.address('paal_hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals)

    def emit_framed_release_slow(self, op: Release, state: FrameState, cont: str, *, leave: bool) -> None:
        lo = self._lo
        b = lo.b
        viter_loads = self._preload_viter_slots(state.stack)
        prog = lo.deopt_table.new_site()
        prog.set_ctx(prog.val(lo.tstate), prog.val(lo.caller_frame), prog.val(b.bytecode), lo.nlp)

        virt_cache: dict[Value, int] = {}
        self._emit_flush(prog, state, virt_cache)
        made: list[int] = []
        for depth, entry in enumerate(state.stack):
            slot = lo.nlp + depth
            if lo.held.get(slot) == entry:
                continue
            v_form, mode, is_made = self._emit_frame_form(prog, entry, virt_cache, track_made=not leave)
            self._emit_store_viter_slot(prog, slot, entry, v_form, mode, viter_loads)
            if is_made:
                made.append(v_form)

        prog.set_sp_ip(depth=len(state.stack), ip_off=op.at.offset)
        prog.xclose(self._hir_val(prog, op.args[0]))

        if not leave:
            v_dep = prog.const_addr(lo.deps.addr) if lo.has_deps else VREF_NONE
            t_bad = prog.check_frame_or_deps(check_frame_obj=True, v_dep_valid=v_dep)
            j_left = prog.jump_if_nonzero_placeholder(t_bad)
            prog.xclose_many(made)
            prog.ret(V_NULL)
            prog.patch_jump(j_left)

        self._emit_unlock_arrays(prog)
        self._emit_materialize_viter_slots(prog, state, viter_loads)
        closes = self._collect_owned_vr_closes(prog, state)
        for dv in state.drops:
            closes.append(self._hir_val(prog, dv))
        for other in op.args[1:]:
            closes.append(self._hir_val(prog, other))
        prog.xclose_many(closes)
        prog.set_sp_ip(ip_off=state.instr.resume_offset)

        if leave:
            prog.ret(V_DEOPT_SENTINEL)
            sid, svals = lo.deopt_table.finish_site(prog)
            b.cold_exit(sid, lo.address('paal_hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals)
        else:
            prog.ret(prog.const_u64(1))
            sid, svals = lo.deopt_table.finish_site(prog)
            rc = check.not_none(b.cold_call(sid, lo.address('paal_hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals))
            b.jnz(b.cmp('cnel', rc, 0, ty=Ty.W), lo.ret_deopt_label(), cont)

    def emit_framed_release_compact_slow(self, op: Release, state: FrameState, cont: str) -> None:
        lo = self._lo
        b = lo.b
        viter_loads = self._preload_viter_slots(state.stack)
        prog = lo.deopt_table.new_site()
        prog.set_ctx(prog.val(lo.tstate), prog.val(lo.caller_frame), prog.val(b.bytecode), lo.nlp)

        prog.xclose(self._hir_val(prog, op.args[0]))
        t_bad = prog.check_frame_or_deps(check_frame_obj=True)
        j_left = prog.jump_if_nonzero_placeholder(t_bad)
        prog.ret(V_NULL)
        prog.patch_jump(j_left)

        self._emit_unlock_arrays(prog)
        self._emit_materialize_viter_slots(prog, state, viter_loads)
        closes = [self._hir_val(prog, dv) for dv in state.drops]
        for other in op.args[1:]:
            closes.append(self._hir_val(prog, other))
        prog.xclose_many(closes)
        prog.set_sp_ip(ip_off=state.instr.resume_offset)
        prog.ret(prog.const_u64(1))

        sid, svals = lo.deopt_table.finish_site(prog)
        rc = check.not_none(b.cold_call(sid, lo.address('paal_hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals))
        b.jnz(b.cmp('cnel', rc, 0, ty=Ty.W), lo.ret_deopt_label(), cont)

    # === 3. Spliced callee resuming exit ===

    def _emit_own_value(
            self,
            prog: SiteProgram,
            v: Value,
            virt_cache: dict[Value, int] | None,
    ) -> int:
        if isinstance(v, (VirtualTuple, VirtualList, VirtualDict, VirtualEmptyDict, VirtualBoundMethod, VirtualRecord)):
            return self._emit_materialize_virtual(prog, v, virt_cache)
        if v.rep is Rep.INT:
            return prog.box_int(self._hir_val(prog, v), as_sr=True)
        if v.rep is Rep.FLOAT:
            return prog.box_float(self._hir_val(prog, v), as_sr=True)
        if v.rep is Rep.BOOL:
            return prog.box_bool(self._hir_val(prog, v), as_sr=True)
        if isinstance(v, Null):
            return V_SR_NULL
        return prog.sr_op(self._hir_val(prog, v), SR_SUB_NEW_NULLABLE)

    def _emit_callee_push_value(
            self,
            prog: SiteProgram,
            v: Value,
            virt_cache: dict[Value, int] | None,
            callee_temps: list[int],
    ) -> int:
        if isinstance(v, (VirtualTuple, VirtualList, VirtualDict, VirtualEmptyDict, VirtualBoundMethod, VirtualRecord)):
            t = self._emit_materialize_virtual(prog, v, virt_cache)
            callee_temps.append(t)
            return t
        if v.rep is Rep.INT:
            t = prog.box_int(self._hir_val(prog, v), as_sr=True)
            callee_temps.append(t)
            return t
        if v.rep is Rep.FLOAT:
            t = prog.box_float(self._hir_val(prog, v), as_sr=True)
            callee_temps.append(t)
            return t
        if v.rep is Rep.BOOL:
            return prog.box_bool(self._hir_val(prog, v), as_sr=True)
        if isinstance(v, Null):
            return V_SR_NULL
        return self._hir_val(prog, v)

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
    ) -> None:
        has_ctors = any(cf.ctor_inst is not None for cf in chain)
        active_ctors = [cf.ctor_inst for cf in chain if cf.ctor_inst is not None]
        skipped: set[int] = set()
        drop_vrefs: list[int] = []
        for v in callee_drops:
            if any(v is ci for ci in active_ctors) and id(v) not in skipped:
                skipped.add(id(v))
            else:
                drop_vrefs.append(self._hir_val(prog, v))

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
            v_off = prog.const_u64(raw)
            v_ci = self._hir_val(prog, cf.ctor_inst) if (has_ctors and cf.ctor_inst is not None) else VREF_NONE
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

    def emit_spliced_resuming(
            self,
            label: str,
            state: FrameState,
            held: ta.Mapping[int, StackEntry],
            refill: tuple[int, int, int, int] | None,
            miss_targets: ta.Sequence[tuple[str, int, MirValue, int | None, bool]] = (),
    ) -> None:
        lo = self._lo
        b = lo.b
        resuming = lo._resuming  # noqa: SLF001
        callee = check.not_none(state.callee)
        chain = callee.chain()
        outermost = chain[0]
        call = state.instr
        window = outermost.window
        base = len(state.stack) - window

        callee_drops, caller_drops = resuming._split_drops(state, outermost)  # noqa: SLF001
        check_fo_leave = (
            lo.frameless is None and
            bool(state.pending) and
            not isinstance(outermost.resumed.term, Leave) and
            call.opinfo.pushes(call.oparg) in (0, 1)
        )

        b.heading('hir (way out)', here=False)
        b.block(label, cold=True)

        # Preload sliced viter end slots (idx uses LOC_SLOT_ADDR so we can write -2 back), and non-sliced viters
        # below `base` if `check_fo_leave` may need them.
        viter_loads = self._preload_viter_slots(
            state.stack[:base],
            sliced_only=not check_fo_leave,
            skip_sliced_idx=True,
        )

        prog = lo.deopt_table.new_site()
        prog.set_ctx(prog.val(lo.tstate), prog.val(lo.caller_frame), prog.val(b.bytecode), lo.nlp)

        if miss_targets:
            self._emit_miss_targets(prog, miss_targets)
        self._emit_unlock_arrays(prog)

        virt_cache: dict[Value, int] = {}
        self._emit_flush(prog, state, virt_cache)

        made: list[int] = []
        for depth, entry in enumerate(state.stack[:base]):
            slot = lo.nlp + depth
            if held.get(slot) != entry:
                v_form, mode, is_made = self._emit_frame_form(prog, entry, virt_cache, track_made=True)
                self._emit_store_viter_slot(prog, slot, entry, v_form, mode, viter_loads, sliced_use_ptr=True)
                if is_made:
                    made.append(v_form)

        prog.set_sp_ip(ip_off=call.offset)
        self._emit_materialize_viter_slots(
            prog, state, viter_loads, limit=base, sliced_only=True, write_minus2=True,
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
            made_win = [self._emit_own_value(prog, entry.value, virt_cache) for entry in state.stack[base:]]
            for at, ref_v in enumerate(made_win):
                prog.store_frame(lo.nlp + base + at, ref_v, STORE_MODE_RAW)
            prog.set_sp_ip(depth=len(state.stack))

            if not outermost.quiet:
                callee_sa = 0 if lo.is_forced else _rt.code_state_addr(callee.func.__code__)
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
                    RERUN_STORE_ATTR, base, window, 0,
                    v_e0=prog.const_addr(id(lo.names[call.oparg])),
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
                        v_e0=prog.const_addr(lo.address('paal_call_getter')),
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
                        v_e0=prog.const_addr(lo.address('paal_getattr')),
                        v_e1=self._hir_val(prog, state.stack[base].value),
                        dst_tmp=res_tmp,
                    )

            prog.xclose_many([self._hir_val(prog, dv) for dv in callee_drops])
        else:
            prog.set_sp_ip(depth=base)
            if not outermost.quiet:
                callee_sa = 0 if lo.is_forced else _rt.code_state_addr(callee.func.__code__)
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
                    prog.const_u64(shape),
                    cf_vals,
                )
                j_ok = prog.jump_if_nonzero_placeholder(t_pushed)
                if idx == 0:
                    prog.mov(res_tmp, V_NULL)
                    prog.xclose_many(callee_temps)
                    prog.xclose_many([self._hir_val(prog, dv) for dv in callee_drops])
                else:
                    self._emit_finish_pushed_chain(
                        prog,
                        vref_temp(prev_tmp),
                        chain[:idx],
                        V_NULL,
                        callee_drops,
                        leaf_start=False,
                        dst_tmp=res_tmp,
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
            )
            prog.xclose_many(callee_temps)
            for jp in done_jumps:
                prog.patch_jump(jp)

        # Unified resumed exit tail inside the VM:
        # - result == NULL -> leave `made` on frame stack for unwinder, return 0
        # - result != NULL & check_fo_leave & frame->frame_obj != NULL -> run leave_after_op & return DEOPT_SENTINEL
        # - otherwise -> close `made` and return `result`
        v_res = vref_temp(res_tmp)
        j_raised = prog.jump_if_zero_placeholder(v_res)

        if check_fo_leave:
            t_fo = prog.check_frame_or_deps(check_frame_obj=True)
            j_no_fo = prog.jump_if_zero_placeholder(t_fo)

            next_off = lo.next_offset_of(call.offset)
            fo_closes = [self._hir_val(prog, dv) for dv in caller_drops]
            fo_closes.extend(self._collect_owned_vr_closes(prog, state, stack_limit=base))
            for entry in state.stack[base:]:
                ev = entry.value
                if isinstance(ev, VirtualBoundMethod):
                    fo_closes.append(self._hir_val(prog, ev.args[0]))
                    if ev.obj_owned:
                        fo_closes.append(self._hir_val(prog, ev.args[1]))
                elif isinstance(ev, VirtualRecord) and entry.owned and not entry.dup and ev.owned_mask:
                    for k, a in enumerate(ev.args[1:]):
                        if ev.owned_mask & (1 << k):
                            fo_closes.append(self._hir_val(prog, a))
                elif (
                        entry.owned and not entry.dup and ev.rep is Rep.REF and
                        not isinstance(
                            ev,
                            (
                                Const, Null, BoxBool,
                                VirtualTuple, VirtualList, VirtualDict, VirtualEmptyDict, VirtualRecord,
                            ),
                        )
                ):
                    fo_closes.append(self._hir_val(prog, ev))

            self._emit_materialize_viter_slots(prog, state, viter_loads, limit=base, non_sliced_only=True)
            prog.xclose_many(fo_closes)
            if call.opinfo.pushes(call.oparg) == 1:
                prog.store_frame(lo.nlp + base, v_res, STORE_MODE_STEAL_OBJ)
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

        sid, svals = lo.deopt_table.finish_site(prog)
        res_mir = check.not_none(b.cold_call(sid, lo.address('paal_hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals))
        shared_lbl = resuming._shared_exit_label(state, outermost, caller_drops, vm_fo_handled=True)  # noqa: SLF001
        b.store(res_mir, check.not_none(lo.resumed_home), ty=Ty.L)
        b.jmp(shared_lbl)

    # === 4. Frameless resume exit (`fl`, `ub`, `coro_sync`) ===

    def _emit_fl_pack_value(
            self,
            prog: SiteProgram,
            v: Value,
            virt_cache: dict[Value, int] | None,
            viter_loads: ta.Mapping[tuple[str, Value], MirValue],
            pack_temps: list[int],
    ) -> int:
        lo = self._lo
        fl = check.not_none(lo.frameless)

        if isinstance(v, (VirtualTuple, VirtualList, VirtualDict, VirtualEmptyDict, VirtualBoundMethod, VirtualRecord)):
            t = self._emit_materialize_virtual(prog, v, virt_cache)
            pack_temps.append(t)
            return t

        if isinstance(v, VirtualSeqIter):
            v_seq = prog.sr_op(self._hir_val(prog, v.args[0]), SR_SUB_BORROW)
            v_idx = prog.val(viter_loads[('idx', v)])
            if v.sliced:
                v_end = prog.val(viter_loads[('end', v)])
                sl_helper = (
                    'paal_make_bytes_slice_iter_steal' if v.kind is bytes else
                    'paal_make_tuple_slice_iter_steal' if v.kind is tuple else
                    'paal_make_list_slice_iter_steal'
                )
                t_it = prog.call_helper(
                    prog.const_addr(lo.address(sl_helper)),
                    [v_seq, v_idx, v_end],
                    want_result=True,
                    oom_fatal=True,
                    wrap_sr_steal=True,
                )
            else:
                helper = 'paal_make_rev_iter_steal' if v.reverse else 'paal_make_seq_iter_steal'
                t_it = prog.call_helper(
                    prog.const_addr(lo.address(helper)),
                    [v_seq, v_idx],
                    want_result=True,
                    oom_fatal=True,
                    wrap_sr_steal=True,
                )
            pack_temps.append(t_it)
            return t_it

        if isinstance(v, VirtualEnumIter):
            v_seq = prog.sr_op(self._hir_val(prog, v.args[0]), SR_SUB_BORROW)
            v_idx = prog.val(viter_loads[('idx', v)])
            t_it = prog.call_helper(
                prog.const_addr(lo.address('paal_make_enum_iter_steal')),
                [v_seq, v_idx],
                want_result=True,
                oom_fatal=True,
                wrap_sr_steal=True,
            )
            pack_temps.append(t_it)
            return t_it

        if isinstance(v, VirtualDictIter):
            v_d = prog.sr_op(self._hir_val(prog, v.args[0]), SR_SUB_BORROW)
            t_it = prog.call_helper(
                prog.const_addr(lo.address('paal_make_dict_iter_steal')),
                [
                    v_d,
                    prog.const_u64(v.mode | (4 if v.frozen else 0)),
                    prog.val(viter_loads[('pos', v)]),
                    prog.val(viter_loads[('used', v)]),
                    prog.val(viter_loads[('rem', v)]),
                ],
                want_result=True,
                oom_fatal=True,
                wrap_sr_steal=True,
            )
            pack_temps.append(t_it)
            return t_it

        if isinstance(v, VirtualSetIter):
            v_s = prog.sr_op(self._hir_val(prog, v.args[0]), SR_SUB_BORROW)
            t_it = prog.call_helper(
                prog.const_addr(lo.address('paal_make_set_iter_steal')),
                [
                    v_s,
                    prog.val(viter_loads[('pos', v)]),
                    prog.val(viter_loads[('used', v)]),
                    prog.val(viter_loads[('rem', v)]),
                ],
                want_result=True,
                oom_fatal=True,
                wrap_sr_steal=True,
            )
            pack_temps.append(t_it)
            return t_it

        if isinstance(v, VirtualTupleIter):
            v_idx = prog.val(viter_loads[('idx', v)])
            t_tup = prog.mat_tuple([self._hir_val(prog, a) for a in v.args])
            helper = 'paal_make_rev_iter_steal' if v.reverse else 'paal_make_seq_iter_steal'
            t_it = prog.call_helper(
                prog.const_addr(lo.address(helper)),
                [t_tup, v_idx],
                want_result=True,
                oom_fatal=True,
                wrap_sr_steal=True,
            )
            pack_temps.append(t_it)
            return t_it

        if isinstance(v, VirtualRangeIter):
            v_step = (
                prog.const_u64(v.args[2].value)
                if isinstance(v.args[2], ConstInt)
                else prog.val(viter_loads[('step', v)])
            )
            t_it = prog.call_helper(
                prog.const_addr(lo.address('paal_make_range_iter')),
                [prog.val(viter_loads[('cur', v)]), prog.val(viter_loads[('rem', v)]), v_step],
                want_result=True,
                oom_fatal=True,
                wrap_sr_steal=True,
            )
            pack_temps.append(t_it)
            return t_it

        if isinstance(v, LoadLocal) and v.index in fl.unboxed_arg_set:
            t = prog.box_int(prog.val(fl.arg_params[v.index]), as_sr=True)
            pack_temps.append(t)
            return t

        if v.rep is Rep.INT:
            t = prog.box_int(self._hir_val(prog, v), as_sr=True)
            pack_temps.append(t)
            return t

        if v.rep is Rep.FLOAT:
            t = prog.box_float(self._hir_val(prog, v), as_sr=True)
            pack_temps.append(t)
            return t

        if v.rep is Rep.BOOL:
            return prog.box_bool(self._hir_val(prog, v), as_sr=True)

        if isinstance(v, Null):
            return V_SR_NULL

        return self._hir_val(prog, v)

    def _emit_fl_pack_and_push_callee(
            self,
            prog: SiteProgram,
            cf: CalleeFrame,
            offset: int,
            *,
            is_leaf: bool,
            next_offset: int,
            v_pending_drop: int,
            pop_stack: int,
            virt_cache: dict[Value, int] | None,
            viter_loads: ta.Mapping[tuple[str, Value], MirValue],
    ) -> None:
        pack_temps: list[int] = []
        vals: list[int] = []
        for lv in cf.locals:
            if lv is None:
                vals.append(V_SR_NULL)
            else:
                vals.append(self._emit_fl_pack_value(prog, lv, virt_cache, viter_loads, pack_temps))
        stk = cf.stack[:len(cf.stack) - pop_stack] if pop_stack else cf.stack
        for se in stk:
            vals.append(self._emit_fl_pack_value(prog, se.value, virt_cache, viter_loads, pack_temps))

        shape = len(cf.locals) | (len(stk) << 16) | (offset << 32) | ((1 << 63) if is_leaf else 0)
        prog.fl_push_deopt(
            prog.const_addr(id(cf.func)),
            prog.const_u64(shape),
            prog.const_u64(next_offset),
            v_pending_drop,
            vals,
        )
        prog.xclose_many(pack_temps)

    def _emit_fl_pack_and_push_self(
            self,
            prog: SiteProgram,
            state: FrameState,
            offset: int,
            *,
            is_leaf: bool,
            next_offset: int,
            v_pending_drop: int,
            pop_stack: int,
            written_vals: ta.Mapping[int, MirValue],
            virt_cache: dict[Value, int] | None,
            viter_loads: ta.Mapping[tuple[str, Value], MirValue],
    ) -> None:
        lo = self._lo
        fl = check.not_none(lo.frameless)
        pack_temps: list[int] = []
        pending_map = dict(state.pending)
        live_map = dict(state.live)

        local_vrefs: list[int] = []
        for idx in range(lo.nlp):
            if idx in pending_map:
                pv = pending_map[idx]
                if idx in live_map:
                    out_t = prog.alloc_tmp()
                    own_t = prog.alloc_tmp()
                    prog.mov(own_t, V_SR_NULL)
                    j_not_live = prog.jump_if_zero_placeholder(self._hir_val(prog, live_map[idx]))
                    if isinstance(pv, (VirtualRecord, VirtualTuple, VirtualList, VirtualDict)):
                        v_mat = self._emit_materialize_virtual(prog, pv, None)
                    elif pv.rep is Rep.INT:
                        v_mat = prog.box_int(self._hir_val(prog, pv), as_sr=True)
                    else:
                        v_mat = prog.box_float(self._hir_val(prog, pv), as_sr=True)
                    prog.mov(out_t, v_mat)
                    prog.mov(own_t, v_mat)
                    j_done = prog.jump_placeholder()
                    prog.patch_jump(j_not_live)
                    if idx in fl.unboxed_arg_set:
                        v_ab = prog.box_int(prog.val(fl.arg_params[idx]), as_sr=True)
                        prog.mov(out_t, v_ab)
                        prog.mov(own_t, v_ab)
                    elif idx in written_vals:
                        prog.mov(out_t, prog.val(written_vals[idx]))
                    elif idx < fl.argcount:
                        prog.mov(out_t, prog.sr_op(prog.val(fl.arg_params[idx]), SR_SUB_BORROW))
                    else:
                        prog.mov(out_t, V_SR_NULL)
                    prog.patch_jump(j_done)
                    pack_temps.append(vref_temp(own_t))
                    local_vrefs.append(vref_temp(out_t))
                else:
                    if isinstance(pv, (VirtualRecord, VirtualTuple, VirtualList, VirtualDict)):
                        v_mat = self._emit_materialize_virtual(prog, pv, virt_cache)
                    elif pv.rep is Rep.INT:
                        v_mat = prog.box_int(self._hir_val(prog, pv), as_sr=True)
                    else:
                        v_mat = prog.box_float(self._hir_val(prog, pv), as_sr=True)
                    pack_temps.append(v_mat)
                    local_vrefs.append(v_mat)
            elif idx in fl.unboxed_arg_set:
                v_ab = prog.box_int(prog.val(fl.arg_params[idx]), as_sr=True)
                pack_temps.append(v_ab)
                local_vrefs.append(v_ab)
            elif idx in written_vals:
                local_vrefs.append(prog.val(written_vals[idx]))
            elif idx < fl.argcount:
                local_vrefs.append(prog.sr_op(prog.val(fl.arg_params[idx]), SR_SUB_BORROW))
            else:
                local_vrefs.append(V_SR_NULL)

        stk = state.stack[:len(state.stack) - pop_stack] if pop_stack else state.stack
        stk_vrefs: list[int] = []
        for entry in stk:
            if entry.local is not None:
                stk_vrefs.append(prog.sr_op(local_vrefs[entry.local], SR_SUB_BORROW))
            else:
                stk_vrefs.append(self._emit_fl_pack_value(prog, entry.value, virt_cache, viter_loads, pack_temps))

        shape = lo.nlp | (len(stk) << 16) | (offset << 32) | ((1 << 63) if is_leaf else 0)
        prog.fl_push_deopt(
            prog.val(fl.func),
            prog.const_u64(shape),
            prog.const_u64(next_offset),
            v_pending_drop,
            local_vrefs + stk_vrefs,
        )
        prog.xclose_many(pack_temps)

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
            miss_targets: ta.Sequence[tuple[str, int, MirValue, int | None, bool]] = (),
    ) -> None:
        lo = self._lo
        b = lo.b
        fl = check.not_none(lo.frameless)

        # Load written local slots & any virtual-iter slots before `ColdExit` so QBE `promote()` keeps them in regs!
        written_vals: dict[int, MirValue] = {idx: b.load(fl.local_slots[idx], ty=Ty.L) for idx in fl.written_locals}
        viter_loads: dict[tuple[str, Value], MirValue] = {}
        if not fl.coro_sync:
            all_stacks: list[StackEntry] = list(state.stack)
            if state.callee is not None:
                for cf in state.callee.chain():
                    all_stacks.extend(cf.stack)
            viter_loads = self._preload_viter_slots(all_stacks)

        prog = lo.deopt_table.new_site()
        prog.set_ctx(prog.val(lo.tstate), V_NULL, V_NULL, lo.nlp)

        if miss_targets:
            self._emit_miss_targets(prog, miss_targets)
        self._emit_unlock_arrays(prog)

        if fl.coro_sync:
            closes: list[int] = []
            seen_vr: set[int] = set()
            for entry in state.stack:
                v = entry.value
                if isinstance(v, VirtualBoundMethod):
                    closes.append(self._hir_val(prog, v.args[0]))
                    if v.obj_owned:
                        closes.append(self._hir_val(prog, v.args[1]))
                elif (
                        entry.owned and not entry.dup and isinstance(v, VirtualRecord) and
                        v.owned_mask and id(v) not in seen_vr
                ):
                    seen_vr.add(id(v))
                    for k, a in enumerate(v.args[1:]):
                        if v.owned_mask & (1 << k):
                            closes.append(self._hir_val(prog, a))
                elif (
                        entry.owned and not entry.dup and entry.local is None and v.rep is Rep.REF and
                        not isinstance(
                            v,
                            (
                                Const, Null, BoxBool,
                                VirtualTuple, VirtualList, VirtualDict, VirtualEmptyDict, VirtualRecord,
                            ),
                        )
                ):
                    closes.append(self._hir_val(prog, v))
            for _, v in state.pending:
                if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen_vr:
                    seen_vr.add(id(v))
                    for k, a in enumerate(v.args[1:]):
                        if v.owned_mask & (1 << k):
                            closes.append(self._hir_val(prog, a))
            for dv in state.drops:
                closes.append(self._hir_val(prog, dv))
            if pending_drop is not None:
                closes.append(prog.val(pending_drop))
            for ed in extra_drops:
                closes.append(prog.val(ed))
            for idx in fl.written_locals:
                closes.append(prog.val(written_vals[idx]))
            prog.xclose_many(closes)
            prog.inc_py_rec_depth()
            prog.ret(V_FL_DEOPT)
            sid, svals = lo.deopt_table.finish_site(prog)
            b.cold_exit(sid, lo.address('paal_hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals)
            return

        v_pdrop = prog.val(pending_drop) if pending_drop is not None else V_SR_NULL
        virt_cache: dict[Value, int] = {}

        if (
                state.callee is not None and
                not state.callee.done and
                is_leaf and
                offset is None and
                pending_drop is None and
                pop_stack == 0
        ):
            self._emit_fl_pack_and_push_self(
                prog,
                state,
                state.instr.offset,
                is_leaf=True,
                next_offset=-1,
                v_pending_drop=V_SR_NULL,
                pop_stack=0,
                written_vals=written_vals,
                virt_cache=virt_cache,
                viter_loads=viter_loads,
            )
        elif state.callee is not None:
            chain = state.callee.chain()
            outermost = chain[0]
            for rev_i, cf in enumerate(reversed(chain)):
                cf_leaf = is_leaf and rev_i == 0
                if rev_i == 0:
                    cf_off = offset if offset is not None else cf.instr.resume_offset
                    cf_next = (
                        (next_offset | (_PUSH_NULL if cf.push_null else 0))
                        if next_offset >= 0 else next_offset
                    )
                    cf_drop = v_pdrop
                    cf_pop = pop_stack
                else:
                    cf_off = cf.instr.offset
                    cf_next = (
                        cf.next_offset |
                        (_PUSH_NULL if cf.push_null else 0) |
                        (_DISCARD_RESULT if cf.discard_result else 0)
                    ) if cf.next_offset >= 0 else -1
                    cf_drop = V_SR_NULL
                    cf_pop = 0
                self._emit_fl_pack_and_push_callee(
                    prog,
                    cf,
                    cf_off,
                    is_leaf=cf_leaf,
                    next_offset=cf_next,
                    v_pending_drop=cf_drop,
                    pop_stack=cf_pop,
                    virt_cache=virt_cache,
                    viter_loads=viter_loads,
                )
            self_next = fl.next_offset_of(state.instr.offset)
            if self_next >= 0:
                sname = state.instr.opinfo.name
                if sname in ('STORE_ATTR', 'STORE_SUBSCR'):
                    self_next |= _DISCARD_RESULT
                elif sname == 'LOAD_ATTR' and bool(state.instr.oparg & 1):
                    self_next |= _PUSH_NULL
            self._emit_fl_pack_and_push_self(
                prog,
                state,
                state.instr.offset,
                is_leaf=False,
                next_offset=self_next,
                v_pending_drop=V_SR_NULL,
                pop_stack=outermost.window,
                written_vals=written_vals,
                virt_cache=virt_cache,
                viter_loads=viter_loads,
            )
        else:
            self_off = offset if offset is not None else state.instr.resume_offset
            self._emit_fl_pack_and_push_self(
                prog,
                state,
                self_off,
                is_leaf=is_leaf,
                next_offset=next_offset,
                v_pending_drop=v_pdrop,
                pop_stack=pop_stack,
                written_vals=written_vals,
                virt_cache=virt_cache,
                viter_loads=viter_loads,
            )

        drop_ids: set[int] = {id(v) for v in state.drops}
        stack_to_close = (
            state.stack[:len(state.stack) - pop_stack]
            if (state.callee is None and pop_stack > 0 and not close_popped) else
            state.stack
        )
        fl_closes: list[int] = []
        seen_vr_n: set[int] = set()
        seen_viter: set[int] = set()
        for _, v in state.pending:
            if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen_vr_n:
                seen_vr_n.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if (v.owned_mask & (1 << k)) and id(a) not in drop_ids:
                        fl_closes.append(self._hir_val(prog, a))

        for entry in stack_to_close:
            v = entry.value
            if isinstance(v, VirtualBoundMethod):
                if id(v.args[0]) not in drop_ids:
                    fl_closes.append(self._hir_val(prog, v.args[0]))
                if v.obj_owned and id(v.args[1]) not in drop_ids:
                    fl_closes.append(self._hir_val(prog, v.args[1]))
            elif (
                    entry.owned and not entry.dup and isinstance(v, VirtualRecord) and
                    v.owned_mask and id(v) not in seen_vr_n
            ):
                seen_vr_n.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if (v.owned_mask & (1 << k)) and id(a) not in drop_ids:
                        fl_closes.append(self._hir_val(prog, a))
            elif (
                    entry.owned and not entry.dup and
                    isinstance(v, (VirtualSeqIter, VirtualEnumIter, VirtualDictIter, VirtualSetIter)) and
                    id(v) not in seen_viter
            ):
                seen_viter.add(id(v))
                if id(v.args[0]) not in drop_ids:
                    fl_closes.append(self._hir_val(prog, v.args[0]))
            elif entry.owned and not entry.dup and isinstance(v, VirtualTupleIter) and id(v) not in seen_viter:
                seen_viter.add(id(v))
                for a in v.args:
                    if id(a) not in drop_ids:
                        fl_closes.append(self._hir_val(prog, a))
            elif (
                    entry.owned and not entry.dup and entry.local is None and v.rep is Rep.REF and
                    id(v) not in drop_ids and
                    not (isinstance(v, LoadLocal) and v.index in fl.unboxed_arg_set) and
                    not isinstance(
                        v,
                        (
                            Const, Null, BoxBool,
                            VirtualTuple, VirtualList, VirtualDict, VirtualEmptyDict, VirtualRecord, VirtualRangeIter,
                        ),
                    )
            ):
                fl_closes.append(self._hir_val(prog, v))

        for dv in state.drops:
            fl_closes.append(self._hir_val(prog, dv))
        for ed in extra_drops:
            fl_closes.append(prog.val(ed))
        for idx in fl.written_locals:
            fl_closes.append(prog.val(written_vals[idx]))

        prog.xclose_many(fl_closes)
        prog.inc_py_rec_depth()
        prog.ret(V_UB_INT_RESUME if fl.unboxed_ret_int else V_FL_RESUME)

        sid, svals = lo.deopt_table.finish_site(prog)
        b.cold_exit(sid, lo.address('paal_hir_deopt_vm'), DEOPT_TABLE_PLACEHOLDER, svals)
