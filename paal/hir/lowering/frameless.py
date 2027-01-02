"""
Frameless register-passing compiled-to-compiled direct entries (`fast_frameless_entry`).

A qualifying optimizing-tier function gets a second entry point in its `CodeMemory`:

    fast_entry(tstate, func, tid, a0, ..., a_{n-1}) -> PyObject* | 2 (DEOPT) | 4 (RESUME)

On the hot path (normal return):
- Zero `_PyInterpreterFrame` allocation, initialization, linking, unlinking, or teardown.
- Zero `localsplus` zero-fill or `SrXClose` teardown loop: read-only argument locals live directly in
  argument registers as borrowed stackrefs (`a_i | Py_TAG_DEFERRED`), and only locals written by
  `StoreLocal`/`SwapLocal`/`MaterializeLocal` get QBE-promoted `alloc8` slots.
- Zero caller stack flush, zero `ll_local_int`/`ll_local_float` materialization, and zero
  `hir_push_callee`/`hir_leave_callee` when called from a spliced body.

Eligibility and signature planning live in `framelessplan.py`; this module holds MIR emission (`FramelessHelper`)
and re-exports the planning API for callers.
"""
import typing as ta

from ... import _rt
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import ScalarConst
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.graphs import Block
from ..ir.graphs import ForIter
from ..ir.graphs import Leave
from ..ir.graphs import Raise
from ..ir.graphs import Return
from ..ir.ops import UNBOXED_RET_OBJ  # noqa: F401
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import BuildTuple
from ..ir.ops import CallRecord
from ..ir.ops import Const
from ..ir.ops import ConstInt
from ..ir.ops import CopyFreeVars
from ..ir.ops import LoadLocal
from ..ir.ops import LoadStack
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import Op
from ..ir.ops import StoreLocal
from ..ir.ops import SwapLocal
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDictIter
from ..ir.ops import VirtualEnumIter
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualSetIter
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.ops import VirtualZipIter
from ..ir.ops import is_raw_int_list_val
from ..ir.ops import is_s59_int  # noqa: F401
from ..ir.ops import viter_owned_ref_args
from ..ir.optraits import NO_RELEASE_REF_OPS
from ..ir.optraits import NO_RELEASE_REF_OR_RANGE_OPS
from ..ir.optraits import VIRTUAL_NON_RANGE_ITER_OPS
from ..ir.optraits import is_virtual_ref_iter
from ..ir.optraits import is_virtual_value
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.values import Value
from .arraylocks import ArrayLocks
from .assets import RuntimeAssets
from .depstracker import DepsTracker
from .entries import emit_code_local_monitors_check
from .entrymeta import layout as entry_layout
from .framelessplan import FRAMELESS_DEOPT
from .framelessplan import FRAMELESS_RESUME
from .framelessplan import UNBOXED_INT_DEOPT
from .framelessplan import UNBOXED_INT_RESUME
from .framelessplan import analyze_multi_ret_plan
from .framelessplan import op_never_leaves as _op_never_leaves
from .framesync import FrameSync
from .lowerrecords import FramelessState
from .lowerrecords import MissTarget
from .materializer import ValueMaterializer
from .mirstate import MirEmitter


if ta.TYPE_CHECKING:
    from .deoptemit import DeoptEmitter


##


_DISCARD_RESULT: int = 1 << 29
_PUSH_NULL: int = 1 << 30
_OBJ = object_layout()
_TYPE = _rt.get_type_layout()
_FLOAT = _rt.get_float_layout()
_CELL_REF_OFF: int = _OBJ.cell_ref_offset
_OBJECT_SETATTR_ADDR: int = id(object.__setattr__)
_BASEOBJECT_ADDR: int = id(object)


class FramelessHelper:
    """Per-lowerer helper managing frameless register-passing entry prologue, locals, epilogue, and cold deopts."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            deps: DepsTracker,
            locks: ArrayLocks,
            mat: ValueMaterializer,
            frames: FrameSync,
            deopt_emit: DeoptEmitter,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._deps = deps
        self._locks = locks
        self._mat = mat
        self._frames = frames
        self._deopt_emit = deopt_emit
        self._st: FramelessState = check.not_none(mir.fl_state)

    #
    # Read-only state accessors

    @property
    def state(self) -> FramelessState:
        return self._st

    @property
    def coro_start(self) -> Block | None:
        return self._st.coro_start

    @property
    def coro_sync(self) -> bool:
        return self._st.coro_sync

    @property
    def argcount(self) -> int:
        return self._st.argcount

    @property
    def self_code_addr(self) -> int:
        return self._st.self_code_addr

    @property
    def self_state_addr(self) -> int:
        return self._st.self_state_addr

    @property
    def unboxed_sig(self) -> int:
        return self._st.unboxed_sig

    @property
    def unboxed_arg_mask(self) -> int:
        return self._st.unboxed_arg_mask

    @property
    def unboxed_arg_set(self) -> frozenset[int]:
        return self._st.unboxed_arg_set

    @property
    def unboxed_int_arg_set(self) -> frozenset[int]:
        return self._st.unboxed_int_arg_set

    @property
    def unboxed_float_arg_set(self) -> frozenset[int]:
        return self._st.unboxed_float_arg_set

    @property
    def unboxed_ret_int(self) -> bool:
        return self._st.unboxed_ret_int

    @property
    def unboxed_ret_float(self) -> bool:
        return self._st.unboxed_ret_float

    @property
    def unboxed_ret_multi(self) -> bool:
        return self._st.unboxed_ret_multi

    @property
    def unboxed_out_reps(self) -> tuple[Rep, ...]:
        return self._st.unboxed_out_reps

    @property
    def out_buf(self) -> Temp | None:
        return self._st.out_buf

    @property
    def multi_ret_ctors(self) -> dict[Op, tuple[Value, ...]]:
        return self._st.multi_ret_ctors

    @property
    def skip_return_mats(self) -> set[Op]:
        return self._st.skip_return_mats

    @property
    def active_order(self) -> list[Block]:
        return self._st.active_order

    @property
    def bailed_at(self) -> dict[Block, Op]:
        return self._st.bailed_at

    @property
    def func(self) -> Temp:
        return self._st.func

    @property
    def arg_params(self) -> tuple[Temp, ...]:
        return self._st.arg_params

    @property
    def written_locals(self) -> tuple[int, ...]:
        return self._st.written_locals

    @property
    def local_slots(self) -> dict[int, Temp]:
        return self._st.local_slots

    @property
    def stack_slots(self) -> dict[int, Temp]:
        return self._st.stack_slots

    @property
    def here(self) -> Temp:
        return self._st.here

    @property
    def deopt_buf(self) -> Temp:
        return self._st.deopt_buf

    def is_unboxed_load(self, v: Value) -> ta.TypeGuard[LoadLocal]:
        return self._st.is_unboxed_load(v)

    def is_unboxed_float_load(self, v: Value) -> ta.TypeGuard[LoadLocal]:
        return self._st.is_unboxed_float_load(v)

    def next_offset_of(self, offset: int) -> int:
        return self._st.next_offset_of(offset)

    def load_local(self, index: int) -> MirValue:
        return self._st.load_local(self._mir.b, index)

    def slot(self, index: int) -> Temp:
        return self._st.slot(index)

    #
    # Slot allocation, prologue, and epilogue

    def _record_state_slots(
            self,
            st: FrameState,
            written: set[int],
            max_slots: int,
    ) -> int:
        mir = self._mir
        for idx, _ in st.pending:
            written.add(idx)

        max_slots = max(max_slots, mir.nlp + len(st.stack))
        if st.callee is not None:
            for cf in st.callee.chain():
                max_slots = max(max_slots, len(cf.locals) + len(cf.stack))

        return max_slots

    def init_slots(self, order: ta.Sequence[ta.Any]) -> None:
        """Analyze written locals and allocate C-stack homes for them plus the cold deopt packing buffer."""

        mir = self._mir
        st = self._st
        b = mir.b

        # Compute skipped return materializations / multi-return plan FIRST so skipped dead local writes
        # do not allocate unused `local_slots`.
        if st.unboxed_ret_int:
            for blk in order:
                if blk not in st.bailed_at and isinstance(blk.term, Return) and blk.ops:
                    last_op = blk.ops[-1]
                    if last_op is blk.term.value and (
                        isinstance(last_op, BoxInt) or
                        (
                            isinstance(last_op, MaterializeLocal) and
                            len(last_op.args) == 1 and
                            last_op.args[0].rep is Rep.INT
                        )
                    ):
                        st.skip_return_mats.add(last_op)

        elif st.unboxed_ret_float:
            for blk in order:
                if blk not in st.bailed_at and isinstance(blk.term, Return) and blk.ops:
                    last_op = blk.ops[-1]
                    if last_op is blk.term.value and (
                        isinstance(last_op, BoxFloat) or
                        (
                            isinstance(last_op, MaterializeLocal) and
                            len(last_op.args) == 1 and
                            last_op.args[0].rep is Rep.FLOAT
                        )
                    ):
                        st.skip_return_mats.add(last_op)

        elif st.unboxed_ret_multi:
            mplan = check.not_none(
                analyze_multi_ret_plan(order, st.bailed_at, st.argcount, allow_record=True, make_shape=False),
            )
            st.multi_ret_ctors.update(mplan.ctor_slots)
            st.skip_return_mats.update(mplan.skip_ops)

        written: set[int] = set()
        stack_depths: set[int] = set()
        max_slots = mir.nlp

        for blk in order:
            bailed = False
            bail_op = st.bailed_at.get(blk)
            start_i = 2 if blk is st.coro_start else 0
            for op in blk.ops[start_i:]:
                if bail_op is not None and op is bail_op:
                    if (bst := op.state) is not None:
                        max_slots = self._record_state_slots(bst, written, max_slots)
                    bailed = True
                    break

                if op in st.skip_return_mats:
                    continue

                if isinstance(op, (StoreLocal, SwapLocal, MaterializeLocal)):
                    written.add(op.index)

                elif isinstance(op, CopyFreeVars):
                    for idx in range(op.base, op.base + op.count):
                        written.add(idx)

                elif isinstance(op, LoadStack):
                    stack_depths.add(mir.nlp + op.depth)

                if (op_st := op.state) is not None and not _op_never_leaves(op):
                    max_slots = self._record_state_slots(op_st, written, max_slots)

            term = blk.term
            if (
                isinstance(term, ForIter) and
                term.state.callee is None and
                len(term.state.stack) >= 2 and
                type(term.state.stack[-2].value) in VIRTUAL_NON_RANGE_ITER_OPS
            ):
                stack_depths.add(mir.nlp + term.instr.stack_depth)

            if not bailed and isinstance(term, (Leave, Raise, ForIter)) and (t_st := term.state) is not None:
                max_slots = self._record_state_slots(t_st, written, max_slots)

        st.written_locals = tuple(sorted(written))
        st.here = b.alloc8(8)
        if not self._assets.use_deopt_vm:
            st.deopt_buf = b.alloc8(8 * max(1, max_slots))

        for idx in st.written_locals:
            st.local_slots[idx] = b.alloc8(8)

        for sidx in sorted(stack_depths):
            st.stack_slots[sidx] = b.alloc8(8)

    def _prologue_deopt(self) -> str:
        if self._st.deopt_prologue_lbl is None:
            self._st.deopt_prologue_lbl = self._mir.cont(cold=True)
        return self._st.deopt_prologue_lbl

    def emit_prologue(self) -> None:
        """Emit compact frameless guards, commit recursion depth, and initialize written local slots."""

        mir = self._mir
        assets = self._assets
        deps = self._deps
        b = mir.b
        lay = entry_layout()
        miss = self._prologue_deopt()

        # 1. C stack soft limit
        c_ok = mir.cont()
        soft_lim = b.load(b.add(mir.tstate, lay.tstate_c_stack_soft_limit_offset), ty=Ty.L)
        b.jnz(
            b.cmp('cugel', self.here, soft_lim, ty=Ty.W),
            c_ok,
            miss,
        )
        b.block(c_ok)

        # 2. Python recursion depth remaining
        depth_at = b.add(mir.tstate, lay.tstate_py_recursion_remaining_offset)
        depth = b.load(depth_at, ty=Ty.W)
        d_ok = mir.cont()
        b.jnz(b.cmp('csgtw', depth, 0, ty=Ty.W), d_ok, miss)
        b.block(d_ok)

        # 3. Local code monitoring inactive
        emit_code_local_monitors_check(
            b,
            mir.cont,
            mir.tstate,
            id(mir.code),
            assets.helper('ll_code_local_monitors_active'),
            miss,
        )

        # 4. Watched globals/builtins match (checked on `func` directly, no `_PyInterpreterFrame`)
        if (watched := deps.watch_dicts) is not None:
            same_g, same_b = mir.cont(), mir.cont()
            g = b.load(b.add(self.func, lay.function_globals_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', g, watched[0], ty=Ty.W), same_g, miss)
            b.block(same_g)
            bi = b.load(b.add(self.func, lay.function_builtins_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', bi, watched[1], ty=Ty.W), same_b, miss)
            b.block(same_b)

        # 5. DepSet validity
        if deps.deps.has_deps:
            deps_ok = mir.cont()
            b.jnz(deps.deps_ok(), deps_ok, miss)
            b.block(deps_ok)

        # Commit: decrement py_recursion_remaining and initialize written local slots
        b.store(b.sub(depth, 1, ty=Ty.W), depth_at, ty=Ty.W)
        for idx in self.written_locals:
            slot = self.local_slots[idx]
            if idx < self.argcount and idx not in self.unboxed_arg_set:
                b.store(b.sr_borrow(self.arg_params[idx]), slot, ty=Ty.L)
            else:
                b.store(b.sr_null(), slot, ty=Ty.L)

    def emit_prologue_deopt_block(self) -> None:
        if self._st.deopt_prologue_lbl is not None:
            b = self._mir.b
            b.block(self._st.deopt_prologue_lbl, cold=True)
            b.ret(ScalarConst(UNBOXED_INT_DEOPT if self.unboxed_ret_int else FRAMELESS_DEOPT))

    def emit_epilogue_cleanup(self) -> None:
        """Close every written local slot and restore `tstate->py_recursion_remaining`."""

        mir = self._mir
        b = mir.b
        lay = entry_layout()
        for idx in self.written_locals:
            b.sr_xclose(b.load(self.local_slots[idx], ty=Ty.L))

        depth_at = b.add(mir.tstate, lay.tstate_py_recursion_remaining_offset)
        b.store(b.add(b.load(depth_at, ty=Ty.W), 1, ty=Ty.W), depth_at, ty=Ty.W)

    def _emit_multi_ret_record_guards(self, op: CallRecord, miss: str) -> None:
        mir = self._mir
        b = mir.b
        lay = entry_layout()
        ctor = op.ctor
        callee = mir.obj(op.args[0])

        # 1. Class version tag check
        cur_ok = mir.cont()
        ver = b.load_u32(b.add(callee, _TYPE['version_offset']), atomic='relaxed')
        b.jnz(b.cmp('ceqw', ver, ctor.version, ty=Ty.W), cur_ok, miss)
        b.block(cur_ok)

        # 2. `__init__` function code & plain vectorcall check
        init_fn = b.copy(ctor.new_fn_addr)
        code_ok = mir.cont()
        fc = b.load(b.add(init_fn, _OBJ.function_code_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', fc, ctor.new_code_addr, ty=Ty.W), code_ok, miss)
        b.block(code_ok)

        vc = b.load(b.add(init_fn, lay.function_vectorcall_offset), ty=Ty.L, atomic='relaxed')
        vc_ok, vc_rt = mir.cont(), mir.cont(cold=True)
        b.jnz(b.cmp('ceql', vc, lay.function_default_vectorcall_addr, ty=Ty.W), vc_ok, vc_rt)
        b.block(vc_rt, cold=True)
        b.jnz(b.cmp('ceql', vc, lay.function_rt_vectorcall_addr, ty=Ty.W), vc_ok, miss)
        b.block(vc_ok)

        # 3. Local monitors inactive on `__init__.__code__`
        emit_code_local_monitors_check(
            b,
            mir.cont,
            mir.tstate,
            ctor.new_code_addr,
            self._assets.helper('ll_code_local_monitors_active'),
            miss,
        )

        # 4. Frozen dataclass closure cell check (when present)
        if ctor.cell_addr:
            cell_obj = ctor.cell_addr & ~1
            want = _OBJECT_SETATTR_ADDR if (ctor.cell_addr & 1) else _BASEOBJECT_ADDR
            cell_ok = mir.cont()
            got_cell = b.load(b.copy(cell_obj + _CELL_REF_OFF), ty=Ty.L, op='ldarl')
            b.jnz(b.cmp('ceql', got_cell, want, ty=Ty.W), cell_ok, miss)
            b.block(cell_ok)

    def _raw_multi_slot_val(self, a: Value, slot_rep: Rep) -> MirValue:
        mir = self._mir
        b = mir.b
        if slot_rep is Rep.INT:
            if a.rep is Rep.INT:
                return mir.val(a)
            if isinstance(a, Const) and type(a.obj) is int:
                return MirConst(a.obj)
            if isinstance(a, (BoxInt, MaterializeLocal)):
                return mir.val(a.args[0])
            raise TypeError(f'unexpected INT multi-ret slot value: {a!r}')

        if slot_rep is Rep.FLOAT:
            if a.rep is Rep.FLOAT:
                return mir.val(a)
            if isinstance(a, Const) and type(a.obj) is float:
                return b.load(id(a.obj) + _FLOAT['fval_offset'], ty=Ty.D)
            if isinstance(a, (BoxFloat, MaterializeLocal)):
                return mir.val(a.args[0])
            raise TypeError(f'unexpected FLOAT multi-ret slot value: {a!r}')

        if slot_rep is Rep.BOOL:
            if a.rep is Rep.BOOL:
                return b.extuw(mir.val(a))
            if isinstance(a, Const) and type(a.obj) is bool:
                return MirConst(1 if a.obj else 0)
            if isinstance(a, BoxBool):
                return b.extuw(mir.val(a.args[0]))
            raise TypeError(f'unexpected BOOL multi-ret slot value: {a!r}')

        raise TypeError(f'unexpected scalar slot rep: {slot_rep!r}')

    def emit_multi_ret_store(self, op: Op, leave_fn: ta.Callable[[FrameState], str]) -> None:
        """Guard (for checked `CallRecord`) and populate `out_buf[0..n_out-1]` directly at `op`."""

        mir = self._mir
        b = mir.b
        buf = check.not_none(self.out_buf)
        fargs = self.multi_ret_ctors[op]
        out_reps = self.unboxed_out_reps

        if isinstance(op, CallRecord) and not op.unchecked:
            self._emit_multi_ret_record_guards(op, leave_fn(check.not_none(op.state)))

        is_tuple = isinstance(op, BuildTuple)
        owned_flags = op.owned if isinstance(op, BuildTuple) else ()

        for k, (a, rep) in enumerate(zip(fargs, out_reps, strict=True)):
            dst = b.add(buf, 8 * k) if k else buf
            if rep is Rep.REF:
                if is_tuple and owned_flags[k]:
                    obj_ptr = b.sr_as_obj_steal(mir.val(a))
                else:
                    obj_ptr = b.sr_as_obj_steal(b.sr_borrow(mir.val(a)))
                b.store(obj_ptr, dst, ty=Ty.L)
            else:
                raw_v = self._raw_multi_slot_val(a, rep)
                b.store(raw_v, dst, ty=Ty.D if rep is Rep.FLOAT else Ty.L)
                if is_tuple and owned_flags[k] and isinstance(a, (BoxInt, BoxFloat, BoxBool)) and a not in self.skip_return_mats:  # noqa: E501
                    b.sr_xclose(mir.val(a))

    #
    # Cold deopt value packing (non-deopt-VM fallback path)

    def _steal_nonnull(self, obj: MirValue, temps: list[MirValue]) -> MirValue:
        mir = self._mir
        b = mir.b
        ok = mir.cont(cold=True)
        b.jnz_nonnull(obj, ok, mir.oom())
        b.block(ok, cold=True)
        ref = b.sr_steal(obj)
        temps.append(ref)
        return ref

    def _pack_viter_int_list(self, v: Value, temps: list[MirValue]) -> MirValue:
        mat = self._mat
        b = self._mir.b
        vc = mat.virt_cache
        if vc is not None and v in vc:
            return mat.materialize_int_list(v)
        t = mat.materialize_int_list(v)
        if vc is not None:
            temps.append(t)
            return b.sr_borrow(t)
        return t

    def _pack_virtual_iter(self, v: Value, temps: list[MirValue]) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        b = mir.b
        vi = mir.viter

        if isinstance(v, VirtualSeqIter):
            idx = b.load(vi.idx[v], ty=Ty.L)
            if v.sliced:
                raw_seq = mir.val(v.args[0])
                end_v = b.load(vi.end[v], ty=Ty.L)
                sl_helper = (
                    'll_make_bytes_slice_iter_steal' if v.kind is bytes else
                    'll_make_tuple_slice_iter_steal' if v.kind is tuple else
                    'll_make_list_slice_iter_steal'
                )
                it = check.not_none(b.call(
                    assets.helper(sl_helper),
                    [(Ty.L, b.sr_borrow(raw_seq)), (Ty.L, idx), (Ty.L, end_v)],
                    ty=Ty.L,
                ))
            else:
                seq_sr = (
                    self._pack_viter_int_list(v.args[0], temps)
                    if is_raw_int_list_val(v.args[0]) else
                    b.sr_borrow(mir.val(v.args[0]))
                )
                helper = 'll_make_rev_iter_steal' if v.reverse else 'll_make_seq_iter_steal'
                it = check.not_none(b.call(
                    assets.helper(helper),
                    [(Ty.L, seq_sr), (Ty.L, idx)],
                    ty=Ty.L,
                ))
            return self._steal_nonnull(it, temps)

        if isinstance(v, VirtualEnumIter):
            raw_seq = mir.val(v.args[0])
            idx = b.load(vi.idx[v], ty=Ty.L)
            it = check.not_none(b.call(
                assets.helper('ll_make_enum_iter_steal'),
                [(Ty.L, b.sr_borrow(raw_seq)), (Ty.L, idx)],
                ty=Ty.L,
            ))
            return self._steal_nonnull(it, temps)

        if isinstance(v, VirtualDictIter):
            raw_d = mir.val(v.args[0])
            pos = b.load(vi.dict_pos[v], ty=Ty.L)
            used = b.load(vi.dict_used[v], ty=Ty.L)
            rem = b.load(vi.dict_rem[v], ty=Ty.L)
            it = check.not_none(b.call(
                assets.helper('ll_make_dict_iter_steal'),
                [
                    (Ty.L, b.sr_borrow(raw_d)),
                    (Ty.W, MirConst(v.mode | (4 if v.frozen else 0))),
                    (Ty.L, pos),
                    (Ty.L, used),
                    (Ty.L, rem),
                ],
                ty=Ty.L,
            ))
            return self._steal_nonnull(it, temps)

        if isinstance(v, VirtualSetIter):
            raw_s = mir.val(v.args[0])
            pos = b.load(vi.set_pos[v], ty=Ty.L)
            used = b.load(vi.set_used[v], ty=Ty.L)
            rem = b.load(vi.set_rem[v], ty=Ty.L)
            it = check.not_none(b.call(
                assets.helper('ll_make_set_iter_steal'),
                [(Ty.L, b.sr_borrow(raw_s)), (Ty.L, pos), (Ty.L, used), (Ty.L, rem)],
                ty=Ty.L,
            ))
            return self._steal_nonnull(it, temps)

        if isinstance(v, VirtualTupleIter):
            idx = b.load(vi.idx[v], ty=Ty.L)
            if v.args:
                scratch = mir.scratch
                for k, a in enumerate(v.args):
                    b.store(b.sr_borrow(mir.val(a)), b.add(scratch, 8 * k), ty=Ty.L)
                sc_arg: MirValue = scratch
            else:
                sc_arg = MirConst(0)

            tup = check.not_none(b.call(
                assets.helper('ll_make_tuple_steal'),
                [(Ty.L, sc_arg), (Ty.L, MirConst(len(v.args))), (Ty.L, mir.tstate), (Ty.L, b.tid)],
                ty=Ty.L,
            ))
            tup_ok = mir.cont(cold=True)
            b.jnz_nonnull(tup, tup_ok, mir.oom())
            b.block(tup_ok, cold=True)
            helper = 'll_make_rev_iter_steal' if v.reverse else 'll_make_seq_iter_steal'
            it = check.not_none(b.call(
                assets.helper(helper),
                [(Ty.L, b.sr_steal(tup)), (Ty.L, idx)],
                ty=Ty.L,
            ))
            return self._steal_nonnull(it, temps)

        if isinstance(v, VirtualZipIter):
            idx = b.load(vi.idx[v], ty=Ty.L)
            seq_vals: list[MirValue] = []
            for a in v.args:
                if isinstance(a, VirtualTuple):
                    seq_vals.append(self._mat.materialize_virtual(a))
                elif is_raw_int_list_val(a):
                    seq_vals.append(self._pack_viter_int_list(a, temps))
                else:
                    seq_vals.append(b.sr_borrow(mir.val(a)))
            while len(seq_vals) < 4:
                seq_vals.append(b.sr_null())
            flags = len(v.args) | (8 if v.strict else 0)
            it = check.not_none(b.call(
                assets.helper('ll_make_zip_iter_steal'),
                [
                    (Ty.L, seq_vals[0]),
                    (Ty.L, seq_vals[1]),
                    (Ty.L, seq_vals[2]),
                    (Ty.L, seq_vals[3]),
                    (Ty.L, idx),
                    (Ty.L, MirConst(flags)),
                ],
                ty=Ty.L,
            ))
            return self._steal_nonnull(it, temps)

        if isinstance(v, VirtualRangeIter):
            cur = b.load(vi.range_cur[v], ty=Ty.L)
            rem = b.load(vi.range_rem[v], ty=Ty.L)
            step_v: MirValue = (
                MirConst(v.args[2].value)
                if isinstance(v.args[2], ConstInt) else
                b.load(vi.range_step[v], ty=Ty.L)
            )
            it = check.not_none(b.call(
                assets.helper('ll_make_range_iter'),
                [(Ty.L, cur), (Ty.L, rem), (Ty.L, step_v)],
                ty=Ty.L,
            ))
            return self._steal_nonnull(it, temps)

        return None

    def _pack_value(self, v: Value, temps: list[MirValue]) -> MirValue:
        mir = self._mir
        mat = self._mat
        b = mir.b

        if is_virtual_value(v):
            ref = mat.materialize_virtual(v)
            temps.append(ref)
            return ref

        if is_raw_int_list_val(v):
            ref = mat.materialize_int_list(v)
            temps.append(ref)
            return ref

        if (viter_ref := self._pack_virtual_iter(v, temps)) is not None:
            return viter_ref

        if isinstance(v, LoadLocal) and v.index in self.unboxed_int_arg_set:
            ref = mat.box_int_sr(self.arg_params[v.index])
            temps.append(ref)
            return ref

        if isinstance(v, LoadLocal) and v.index in self.unboxed_float_arg_set:
            ref = b.sr_steal(mat.box(self.arg_params[v.index], Rep.FLOAT))
            temps.append(ref)
            return ref

        if isinstance(v, (BoxInt, BoxFloat, BoxBool)) and v in self.skip_return_mats:
            inner = v.args[0]
            if inner.rep is Rep.BOOL:
                return mir.bool_ref(mir.val(inner))
            ref = b.sr_steal(mat.box(mir.val(inner), check.not_none(inner.rep)))
            temps.append(ref)
            return ref

        if v.rep is Rep.INT or v.rep is Rep.FLOAT:
            ref = b.sr_steal(mat.box(mir.val(v), v.rep))
            temps.append(ref)
            return ref

        if v.rep is Rep.BOOL:
            return mir.bool_ref(mir.val(v))

        if isinstance(v, Null):
            return b.sr_null()

        return mir.val(v)

    def _pack_and_push_callee(
            self,
            cf: CalleeFrame,
            offset: int,
            *,
            is_leaf: bool,
            next_offset: int,
            pending_drop: MirValue,
            pop_stack: int = 0,
    ) -> None:
        mir = self._mir
        b = mir.b
        buf = self.deopt_buf
        temps: list[MirValue] = []
        at = 0

        for v in cf.locals:
            if v is None:
                b.store(b.sr_null(), b.add(buf, 8 * at), ty=Ty.L)
            else:
                b.store(self._pack_value(v, temps), b.add(buf, 8 * at), ty=Ty.L)
            at += 1

        stk = cf.stack[:len(cf.stack) - pop_stack] if pop_stack else cf.stack
        for entry in stk:
            b.store(self._pack_value(entry.value, temps), b.add(buf, 8 * at), ty=Ty.L)
            at += 1

        shape = len(cf.locals) | (len(stk) << 16) | (offset << 32) | ((1 << 63) if is_leaf else 0)
        b.call(
            self._assets.helper('hir_frameless_push_deopt'),
            [
                (Ty.L, mir.tstate),
                (Ty.L, b.copy(id(cf.func))),
                (Ty.L, buf),
                (Ty.L, ScalarConst(shape)),
                (Ty.L, ScalarConst(next_offset)),
                (Ty.L, pending_drop),
            ],
            ty=None,
        )
        for t in temps:
            b.sr_close(t)

    def _pack_and_push_self(
            self,
            state: FrameState,
            offset: int,
            *,
            is_leaf: bool,
            next_offset: int,
            pending_drop: MirValue,
            pop_stack: int = 0,
    ) -> None:
        mir = self._mir
        mat = self._mat
        b = mir.b
        buf = self.deopt_buf
        temps: list[MirValue] = []

        # For unboxed int params that have a `local_slots[idx]` (solely due to `state.pending` writes), lazily seed
        # `local_slots[idx]` with the boxed initial arg before `frames.flush(state)` whenever `idx` is not
        # unconditionally overwritten by `state.pending` (closed by `emit_epilogue_cleanup` after
        # `hir_frameless_push_deopt`).
        if self.unboxed_arg_set:
            pending_set = {i for i, _ in state.pending}
            live_set = {i for i, _ in state.live}
            for idx in self.written_locals:
                if idx in self.unboxed_int_arg_set and (idx not in pending_set or idx in live_set):
                    b.store(mat.box_int_sr(self.arg_params[idx]), self.local_slots[idx], ty=Ty.L)
                elif idx in self.unboxed_float_arg_set and (idx not in pending_set or idx in live_set):
                    b.store(b.sr_steal(mat.box(self.arg_params[idx], Rep.FLOAT)), self.local_slots[idx], ty=Ty.L)

        # Flush pending numeric locals into self.local_slots first so deopt_buf[idx] has exact values.
        objects = self._frames.flush(state)
        for idx in range(mir.nlp):
            if idx in objects:
                b.store(objects[idx], b.add(buf, 8 * idx), ty=Ty.L)

            elif idx in self.unboxed_int_arg_set and idx not in self.local_slots:
                ref = mat.box_int_sr(self.arg_params[idx])
                temps.append(ref)
                b.store(ref, b.add(buf, 8 * idx), ty=Ty.L)

            elif idx in self.unboxed_float_arg_set and idx not in self.local_slots:
                ref = b.sr_steal(mat.box(self.arg_params[idx], Rep.FLOAT))
                temps.append(ref)
                b.store(ref, b.add(buf, 8 * idx), ty=Ty.L)

            else:
                b.store(self.load_local(idx), b.add(buf, 8 * idx), ty=Ty.L)

        stk = state.stack[:len(state.stack) - pop_stack] if pop_stack else state.stack
        for depth, entry in enumerate(stk):
            if entry.local is not None:
                ref = b.sr_borrow(objects[entry.local])
            else:
                ref = self._pack_value(entry.value, temps)

            b.store(ref, b.add(buf, 8 * (mir.nlp + depth)), ty=Ty.L)

        shape = mir.nlp | (len(stk) << 16) | (offset << 32) | ((1 << 63) if is_leaf else 0)
        b.call(
            self._assets.helper('hir_frameless_push_deopt'),
            [
                (Ty.L, mir.tstate),
                (Ty.L, self.func),
                (Ty.L, buf),
                (Ty.L, ScalarConst(shape)),
                (Ty.L, ScalarConst(next_offset)),
                (Ty.L, pending_drop),
            ],
            ty=None,
        )
        for t in temps:
            b.sr_close(t)

    #
    # Cold resume exit orchestration

    def _emit_coro_sync_deopt(
            self,
            state: FrameState,
            pending_drop: MirValue | None,
            extra_drops: ta.Sequence[MirValue],
    ) -> None:
        # Pure sync-await coroutine entry: zero heap/global mutations occurred, so close live owned values
        # on the virtual stack + drops + written locals, restore recursion depth, and return FRAMELESS_DEOPT
        # so the outermost framed caller falls back to normal coroutine creation (`CALL -> GET_AWAITABLE -> SEND`).
        mir = self._mir
        b = mir.b
        seen_vr: set[int] = set()
        drop_ids = {id(dv) for dv in state.drops}
        for entry in state.stack:
            v = entry.value
            if isinstance(v, VirtualBoundMethod):
                if id(v.args[0]) not in drop_ids:
                    b.sr_xclose(mir.val(v.args[0]))
                if v.obj_owned and id(v.args[1]) not in drop_ids:
                    b.sr_xclose(mir.val(v.args[1]))

            elif (
                entry.owned and
                not entry.dup and
                isinstance(v, VirtualRecord) and
                v.owned_mask and
                id(v) not in seen_vr
            ):
                seen_vr.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(mir.val(a))

            elif (
                entry.owned and
                not entry.dup and
                entry.local is None and
                v.rep is Rep.REF and
                type(v) not in NO_RELEASE_REF_OPS and
                not is_raw_int_list_val(v)
            ):
                b.sr_xclose(mir.val(v))

        for _, v in state.pending:
            if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen_vr:
                seen_vr.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(mir.val(a))

        for v in state.drops:
            b.sr_xclose(mir.val(v))

        if pending_drop is not None:
            b.sr_xclose(pending_drop)

        for d in extra_drops:
            b.sr_xclose(d)

        self.emit_epilogue_cleanup()
        self._locks.emit_free_all_int_lists()
        b.ret(MirConst(FRAMELESS_DEOPT))

    def _emit_push_deopt_frames(
            self,
            state: FrameState,
            *,
            offset: int | None,
            next_offset: int,
            pending_drop: MirValue | None,
            pop_stack: int,
            is_leaf: bool,
    ) -> None:
        b = self._mir.b
        mat = self._mat
        drop_sr: MirValue = pending_drop if pending_drop is not None else b.sr_null()

        mat.begin_virt_cache()
        try:
            if (
                state.callee is not None and
                not state.callee.done and
                is_leaf and
                offset is None and
                pending_drop is None and
                pop_stack == 0
            ):
                # Nothing in the spliced body has taken visible effect yet: resume `self` at the call itself.
                self._pack_and_push_self(
                    state,
                    state.instr.offset,
                    is_leaf=True,
                    next_offset=-1,
                    pending_drop=b.sr_null(),
                    pop_stack=0,
                )

            elif state.callee is not None:
                chain = state.callee.chain()
                outermost = chain[0]

                # Push innermost -> outermost callee, then self (hir_frameless_finish pops outermost first).
                for rev_i, cf in enumerate(reversed(chain)):
                    cf_leaf = is_leaf and rev_i == 0
                    if rev_i == 0:
                        cf_off = offset if offset is not None else cf.instr.resume_offset
                        cf_next = (
                            (next_offset | (_PUSH_NULL if cf.push_null else 0))
                            if next_offset >= 0 else next_offset
                        )
                        cf_drop = drop_sr
                        cf_pop = pop_stack
                    else:
                        cf_off = cf.instr.offset
                        cf_next = (
                            cf.next_offset |
                            (_PUSH_NULL if cf.push_null else 0) |
                            (_DISCARD_RESULT if cf.discard_result else 0)
                        ) if cf.next_offset >= 0 else -1
                        cf_drop = b.sr_null()
                        cf_pop = 0

                    self._pack_and_push_callee(
                        cf,
                        cf_off,
                        is_leaf=cf_leaf,
                        next_offset=cf_next,
                        pending_drop=cf_drop,
                        pop_stack=cf_pop,
                    )

                self_next = self.next_offset_of(state.instr.offset)
                if self_next >= 0:
                    sname = state.instr.opinfo.name
                    if sname in ('STORE_ATTR', 'STORE_SUBSCR'):
                        self_next |= _DISCARD_RESULT
                    elif sname == 'LOAD_ATTR' and bool(state.instr.oparg & 1):
                        self_next |= _PUSH_NULL

                self._pack_and_push_self(
                    state,
                    state.instr.offset,
                    is_leaf=False,
                    next_offset=self_next,
                    pending_drop=b.sr_null(),
                    pop_stack=outermost.window,
                )

            else:
                self_off = offset if offset is not None else state.instr.resume_offset
                self._pack_and_push_self(
                    state,
                    self_off,
                    is_leaf=is_leaf,
                    next_offset=next_offset,
                    pending_drop=drop_sr,
                    pop_stack=pop_stack,
                )
        finally:
            mat.end_virt_cache()

    def _emit_close_deopt_stack(
            self,
            state: FrameState,
            *,
            pop_stack: int,
            close_popped: bool,
            extra_drops: ta.Sequence[MirValue],
    ) -> None:
        mir = self._mir
        b = mir.b
        drop_ids: set[int] = {id(v) for v in state.drops}
        stack_to_close = (
            state.stack[:len(state.stack) - pop_stack]
            if (state.callee is None and pop_stack > 0 and not close_popped) else
            state.stack
        )
        seen_vr_n: set[int] = set()
        seen_viter: set[int] = set()

        for _, v in state.pending:
            if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen_vr_n:
                seen_vr_n.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if (v.owned_mask & (1 << k)) and id(a) not in drop_ids:
                        b.sr_xclose(mir.val(a))

        for entry in stack_to_close:
            v = entry.value
            if isinstance(v, VirtualBoundMethod):
                if id(v.args[0]) not in drop_ids:
                    b.sr_xclose(mir.val(v.args[0]))
                if v.obj_owned and id(v.args[1]) not in drop_ids:
                    b.sr_xclose(mir.val(v.args[1]))

            elif (
                entry.owned and
                not entry.dup and
                isinstance(v, VirtualRecord) and
                v.owned_mask and
                id(v) not in seen_vr_n
            ):
                seen_vr_n.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if (v.owned_mask & (1 << k)) and id(a) not in drop_ids:
                        b.sr_xclose(mir.val(a))

            elif (
                entry.owned and
                not entry.dup and
                is_virtual_ref_iter(v) and
                id(v) not in seen_viter
            ):
                seen_viter.add(id(v))
                if not is_raw_int_list_val(v.args[0]) and id(v.args[0]) not in drop_ids:
                    b.sr_xclose(mir.val(v.args[0]))

            elif (
                entry.owned and
                not entry.dup and
                isinstance(v, (VirtualTupleIter, VirtualZipIter)) and
                id(v) not in seen_viter
            ):
                seen_viter.add(id(v))
                for a in viter_owned_ref_args(v):
                    if id(a) not in drop_ids:
                        b.sr_xclose(mir.val(a))

            elif (
                entry.owned and
                not entry.dup and
                entry.local is None and
                v.rep is Rep.REF and
                id(v) not in drop_ids and
                not (isinstance(v, LoadLocal) and v.index in self.unboxed_arg_set) and
                v not in self.skip_return_mats and
                type(v) not in NO_RELEASE_REF_OR_RANGE_OPS and
                not is_raw_int_list_val(v)
            ):
                b.sr_xclose(mir.val(v))

        for v in state.drops:
            b.sr_xclose(mir.val(v))

        for d in extra_drops:
            b.sr_xclose(d)

    def emit_resume_exit(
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
        """
        Push this frameless function's live state (and any spliced callee chain) onto the per-thread frameless deopt
        stack, close owned local slots and drops, restore `py_recursion_remaining`, and return `FRAMELESS_RESUME`.
        """

        if self._assets.use_deopt_vm:
            self._deopt_emit.emit_frameless_resume_exit(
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
            return

        self._locks.emit_unlock_all_array_locks()
        if self.coro_sync:
            self._emit_coro_sync_deopt(state, pending_drop, extra_drops)
            return

        self._emit_push_deopt_frames(
            state,
            offset=offset,
            next_offset=next_offset,
            pending_drop=pending_drop,
            pop_stack=pop_stack,
            is_leaf=is_leaf,
        )
        self._emit_close_deopt_stack(
            state,
            pop_stack=pop_stack,
            close_popped=close_popped,
            extra_drops=extra_drops,
        )
        self.emit_epilogue_cleanup()
        self._locks.emit_free_all_int_lists()
        self._mir.b.ret(ScalarConst(UNBOXED_INT_RESUME if self.unboxed_ret_int else FRAMELESS_RESUME))
