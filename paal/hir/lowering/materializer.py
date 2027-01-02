"""
Layer-3 lowering capability: `ValueMaterializer` interface and `StandardValueMaterializer` implementation.

Owns boxing machine ints/floats, virtual composite & virtual iterator materialization, per-site `virt_cache` scoping,
stack-entry `frame_form` conversion, local materialization, and closing owned `VirtualRecord` fields.
"""
import abc
import typing as ta

from ...cpy.layout import object_layout
from ...llpy.lib.containers import box_float_freelist_inline as _ll_box_float_freelist_inline
from ...llpy.lib.containers import box_int_freelist_inline as _ll_box_int_freelist_inline
from ...llpy.types import MTYPES as _LL_MTYPES
from ...mir import Ty
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Value as MirValue
from ...utils import check
from ...utils.abstract import Abstract
from ..ir.ops import BoxBool
from ..ir.ops import Const
from ..ir.ops import Null
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualDict
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualFunc
from ..ir.ops import VirtualList
from ..ir.ops import VirtualRangeIter
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualSeqIter
from ..ir.ops import VirtualTuple
from ..ir.ops import VirtualTupleIter
from ..ir.ops import VirtualZipIter
from ..ir.ops import is_raw_float_list_val
from ..ir.ops import is_raw_int_list_val
from ..ir.optraits import is_virtual_ref_iter
from ..ir.optraits import is_virtual_value
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Value
from . import virtuals
from .assets import RuntimeAssets
from .frameaddr import FrameAddressing
from .lowerrecords import SMALL_INT_COUNT
from .lowerrecords import SMALL_INT_HI
from .lowerrecords import SMALL_INT_LO
from .lowerrecords import SMALL_INT_STRIDE
from .lowerrecords import SMALL_INT_ZERO
from .mirstate import MirEmitter


##


_OBJ = object_layout()

VirtCache: ta.TypeAlias = dict[Value, MirValue]


class ValueMaterializer(Abstract):
    """Boxing, virtual composite/iterator materialization, and `StackEntry` -> stackref conversion."""

    @property
    @abc.abstractmethod
    def virt_cache(self) -> VirtCache | None:
        raise NotImplementedError

    @virt_cache.setter
    @abc.abstractmethod
    def virt_cache(self, value: VirtCache | None) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def begin_virt_cache(self) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def end_virt_cache(self) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def box(self, raw: MirValue, rep: Rep) -> MirValue:
        """A new object for a machine number: an owned `PyObject *`."""

        raise NotImplementedError

    @abc.abstractmethod
    def box_int_sr(self, raw: MirValue) -> MirValue:
        """Box a machine int into an owned `PyStackRef`, fast-pathing CPython's immortal small ints."""

        raise NotImplementedError

    @abc.abstractmethod
    def materialize_virtual(
            self,
            v: (
                VirtualTuple |
                VirtualList |
                VirtualDict |
                VirtualEmptyDict |
                VirtualBoundMethod |
                VirtualFunc |
                VirtualRecord
            ),
    ) -> MirValue:
        raise NotImplementedError

    @abc.abstractmethod
    def materialize_viter_slots(
            self,
            state: FrameState,
            *,
            limit: int | None = None,
            sliced_only: bool = False,
    ) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def store_viter_slot(self, slot: int, entry: StackEntry, form: MirValue) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def frame_form(self, entry: StackEntry, objects: ta.Mapping[int, MirValue] | None = None) -> MirValue:
        """
        A stack entry as its frame slot holds it: an owned reference as it is, a borrowed one tagged. `objects`: the
        references pending locals have just been given, for an entry that is a borrow of one.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def materialize_local(
            self,
            index: int,
            raw: MirValue,
            rep: Rep,
            live: MirValue | None = None,
            *,
            load_result: bool = True,
    ) -> MirValue | None:
        raise NotImplementedError

    @abc.abstractmethod
    def materialize_vr(
            self,
            index: int,
            vr: VirtualRecord | VirtualTuple | VirtualList | VirtualDict,
            live: MirValue | None = None,
    ) -> MirValue:
        raise NotImplementedError

    @abc.abstractmethod
    def materialize_int_list(self, v: Value) -> MirValue:
        raise NotImplementedError

    @abc.abstractmethod
    def materialize_local_int_list(
            self,
            index: int,
            v: Value,
            live: MirValue | None = None,
    ) -> MirValue:
        raise NotImplementedError

    @abc.abstractmethod
    def close_owned_vrs(self, state: FrameState) -> None:
        raise NotImplementedError


class StandardValueMaterializer(ValueMaterializer):
    """Concrete Layer-3 `ValueMaterializer` depending strictly on `MirEmitter`, `RuntimeAssets`, `FrameAddressing`."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            addr: FrameAddressing,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._addr = addr
        self._virt_cache: VirtCache | None = None

    @property
    def virt_cache(self) -> VirtCache | None:
        return self._virt_cache

    @virt_cache.setter
    def virt_cache(self, value: VirtCache | None) -> None:
        self._virt_cache = value

    def begin_virt_cache(self) -> None:
        self._virt_cache = {}

    def end_virt_cache(self) -> None:
        self._virt_cache = None

    def box(self, raw: MirValue, rep: Rep) -> MirValue:
        mir = self._mir
        assets = self._assets
        b = mir.b
        cold = bool(b.cur_block and b.cur_block.cold)
        if rep is Rep.INT:
            if isinstance(raw, MirConst) and SMALL_INT_LO <= raw.value < SMALL_INT_HI:
                return MirConst(_OBJ.small_int_addr(raw.value))

            obj = b.call(assets.helper('PyLong_FromSsize_t'), [(Ty.L, raw)], ty=Ty.L)

        elif not cold:
            if not mir.inline_fast and assets.can_resolve_helper('ll_box_float'):
                return check.not_none(b.call(
                    assets.helper('ll_box_float'),
                    [(Ty.D, raw), (Ty.L, mir.tstate), (Ty.L, b.tid)],
                    ty=Ty.L,
                ))

            fast = check.not_none(mir.emit_ll(
                _ll_box_float_freelist_inline,
                [
                    (raw, _LL_MTYPES['f64']),
                    (mir.tstate, _LL_MTYPES['ptr']),
                    (b.tid, _LL_MTYPES['u64']),
                ],
            ))
            fast_blk = check.not_none(b.cur_block).label
            done, slow = mir.cont(), mir.cont(cold=True)
            b.jnz_nonnull(fast, done, slow)
            b.block(slow, cold=True)
            slow_obj = check.not_none(b.call(assets.helper('PyFloat_FromDouble'), [(Ty.D, raw)], ty=Ty.L))
            ok = mir.cont(cold=True)
            b.jnz_nonnull(slow_obj, ok, mir.oom())
            b.block(ok, cold=True)
            b.jmp(done)
            b.block(done)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast_blk, fast), (ok, slow_obj))))
            return out

        else:
            obj = b.call(assets.helper('PyFloat_FromDouble'), [(Ty.D, raw)], ty=Ty.L)

        obj = check.not_none(obj)
        ok = mir.cont(cold=cold)
        b.jnz_nonnull(obj, ok, mir.oom())
        b.block(ok, cold=cold)
        return obj

    def box_int_sr(self, raw: MirValue) -> MirValue:
        mir = self._mir
        assets = self._assets
        b = mir.b
        if isinstance(raw, MirConst) and SMALL_INT_LO <= raw.value < SMALL_INT_HI:
            return b.sr_pinned(_OBJ.small_int_addr(raw.value), immortal=True)

        cold = bool(b.cur_block and b.cur_block.cold)
        fast, non_small, done = mir.cont(cold=cold), mir.cont(cold=True), mir.cont(cold=cold)
        b.jnz(b.cmp('cultl', b.sub(raw, SMALL_INT_LO), SMALL_INT_COUNT, ty=Ty.W), fast, non_small)
        b.block(fast, cold=cold)
        addr = b.add(SMALL_INT_ZERO, b.mul(raw, SMALL_INT_STRIDE))
        r_fast = b.or_(addr, _OBJ.stackref_tag_refcnt)
        b.jmp(done)
        b.block(non_small, cold=True)

        if assets.can_resolve_helper('ll_box_int_nonsmall'):
            r_slow = check.not_none(b.call(
                assets.helper('ll_box_int_nonsmall'),
                [(Ty.L, raw), (Ty.L, mir.tstate), (Ty.L, b.tid)],
                ty=Ty.L,
            ))
            b.jmp(done)
            b.block(done, cold=cold)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast, r_fast), (non_small, r_slow))))
            return out

        if not cold:
            fl_obj = check.not_none(mir.emit_ll(
                _ll_box_int_freelist_inline,
                [
                    (raw, _LL_MTYPES['i64']),
                    (mir.tstate, _LL_MTYPES['ptr']),
                    (b.tid, _LL_MTYPES['u64']),
                ],
                label_prefix=mir.cont(cold=True),
            ))
            fl_sr = b.sr_steal(fl_obj)
            fl_blk = check.not_none(b.cur_block).label
            slow_c = mir.cont(cold=True)
            b.jnz_nonnull(fl_obj, done, slow_c)
            b.block(slow_c, cold=True)
            obj = check.not_none(b.call(assets.helper('PyLong_FromSsize_t'), [(Ty.L, raw)], ty=Ty.L))
            ok = mir.cont(cold=True)
            b.jnz_nonnull(obj, ok, mir.oom())
            b.block(ok, cold=True)
            r_slow = b.sr_steal(obj)
            b.jmp(done)
            b.block(done, cold=cold)
            out = b.tmp()
            b.emit(MirPhi(out, Ty.L, ((fast, r_fast), (fl_blk, fl_sr), (ok, r_slow))))
            return out

        obj = check.not_none(b.call(assets.helper('PyLong_FromSsize_t'), [(Ty.L, raw)], ty=Ty.L))
        ok = mir.cont(cold=True)
        b.jnz_nonnull(obj, ok, mir.oom())
        b.block(ok, cold=True)
        r_slow = b.sr_steal(obj)
        b.jmp(done)
        b.block(done, cold=cold)
        out = b.tmp()
        b.emit(MirPhi(out, Ty.L, ((fast, r_fast), (ok, r_slow))))
        return out

    def materialize_virtual(
            self,
            v: (
                VirtualTuple |
                VirtualList |
                VirtualDict |
                VirtualEmptyDict |
                VirtualBoundMethod |
                VirtualFunc |
                VirtualRecord
            ),
    ) -> MirValue:
        return virtuals.materialize_virtual(self._mir, self._assets, self, v)

    def materialize_viter_slots(
            self,
            state: FrameState,
            *,
            limit: int | None = None,
            sliced_only: bool = False,
    ) -> None:
        virtuals.materialize_viter_slots(
            self._mir,
            self._assets,
            self._addr,
            self,
            state,
            limit=limit,
            sliced_only=sliced_only,
        )

    def store_viter_slot(self, slot: int, entry: StackEntry, form: MirValue) -> None:
        mir = self._mir
        b = mir.b
        if isinstance(entry.value, VirtualSeqIter) and entry.value.sliced:
            cold = bool(b.cur_block and b.cur_block.cold)
            do_st, done_st = mir.cont(cold=cold), mir.cont(cold=cold)
            idx = b.load(mir.viter.idx[entry.value], ty=Ty.L)
            b.jnz(b.cmp('cnel', idx, -2, ty=Ty.W), do_st, done_st)
            b.block(do_st, cold=cold)
            b.store(form, self._addr.slot(slot), ty=Ty.L)
            b.jmp(done_st)
            b.block(done_st, cold=cold)
        else:
            b.store(form, self._addr.slot(slot), ty=Ty.L)

    def frame_form(self, entry: StackEntry, objects: ta.Mapping[int, MirValue] | None = None) -> MirValue:
        mir = self._mir
        b = mir.b
        v = entry.value
        if entry.local is not None:
            return b.sr_borrow(check.not_none(objects)[entry.local])

        if is_virtual_value(v):
            return self.materialize_virtual(v)

        if is_raw_int_list_val(v):
            return self.materialize_int_list(v)

        if is_virtual_ref_iter(v):
            if is_raw_int_list_val(v.args[0]):
                return self._assets.const(None)
            return mir.val(v.args[0])

        if isinstance(v, (VirtualRangeIter, VirtualTupleIter, VirtualZipIter)):
            return self._assets.const(None)

        if v.rep is Rep.INT or v.rep is Rep.FLOAT:
            return b.sr_steal(self.box(mir.val(v), v.rep))

        if v.rep is Rep.BOOL:
            return mir.bool_ref(mir.val(v))

        if entry.dup:
            return b.sr_dup(mir.val(v))

        if entry.owned or isinstance(v, (Const, Null, BoxBool)):
            return mir.val(v)

        return b.sr_borrow(mir.val(v))

    def materialize_local(
            self,
            index: int,
            raw: MirValue,
            rep: Rep,
            live: MirValue | None = None,
            *,
            load_result: bool = True,
    ) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        b = mir.b
        addr = self._addr.slot(index)
        if live is not None:
            cold = bool(b.cur_block and b.cur_block.cold)
            is_live, done = mir.cont(cold=cold), mir.cont(cold=cold)
            b.jnz(live, is_live, done)
            b.block(is_live, cold=cold)
            if rep is Rep.INT:
                b.call(
                    assets.helper('ll_local_int'),
                    [(Ty.L, addr), (Ty.L, raw), (Ty.L, mir.tstate), (Ty.L, b.tid)],
                    ty=None,
                )
            else:
                b.call(
                    assets.helper('ll_local_float'),
                    [(Ty.L, addr), (Ty.D, raw), (Ty.L, mir.tstate), (Ty.L, b.tid)],
                    ty=None,
                )

            b.jmp(done)
            b.block(done, cold=cold)

        elif rep is Rep.INT:
            b.call(
                assets.helper('ll_local_int'),
                [(Ty.L, addr), (Ty.L, raw), (Ty.L, mir.tstate), (Ty.L, b.tid)],
                ty=None,
            )

        else:
            b.call(
                assets.helper('ll_local_float'),
                [(Ty.L, addr), (Ty.D, raw), (Ty.L, mir.tstate), (Ty.L, b.tid)],
                ty=None,
            )

        return b.load(addr, ty=Ty.L) if load_result else None

    def materialize_vr(
            self,
            index: int,
            vr: VirtualRecord | VirtualTuple | VirtualList | VirtualDict,
            live: MirValue | None = None,
    ) -> MirValue:
        mir = self._mir
        b = mir.b
        addr = self._addr.slot(index)
        if live is not None:
            cold = bool(b.cur_block and b.cur_block.cold)
            is_live, done = mir.cont(cold=cold), mir.cont(cold=cold)
            b.jnz(live, is_live, done)
            b.block(is_live, cold=cold)
            saved_vc = self._virt_cache
            self._virt_cache = None
            try:
                ref = self.materialize_virtual(vr)
            finally:
                self._virt_cache = saved_vc
            old = b.load(addr, ty=Ty.L)
            b.store(ref, addr, ty=Ty.L)
            b.sr_xclose(old)
            b.jmp(done)
            b.block(done, cold=cold)
            return b.load(addr, ty=Ty.L)

        ref = self.materialize_virtual(vr)
        old = b.load(addr, ty=Ty.L)
        b.store(ref, addr, ty=Ty.L)
        b.sr_xclose(old)
        return ref

    def materialize_int_list(self, v: Value) -> MirValue:
        mir = self._mir
        b = mir.b
        vc = self._virt_cache
        if vc is not None and v in vc:
            return b.sr_dup(vc[v])

        cold = bool(b.cur_block and b.cur_block.cold)
        helper_name = 'll_raw_float_list_mat' if is_raw_float_list_val(v) else 'll_raw_int_list_mat'
        res = check.not_none(b.call(
            self._assets.helper(helper_name),
            [(Ty.L, mir.val(v))],
            ty=Ty.L,
        ))
        ok = mir.cont(cold=cold)
        b.jnz_nonnull(res, ok, mir.oom())
        b.block(ok, cold=cold)
        if vc is not None:
            vc[v] = res
        return res

    def materialize_local_int_list(
            self,
            index: int,
            v: Value,
            live: MirValue | None = None,
    ) -> MirValue:
        mir = self._mir
        b = mir.b
        addr = self._addr.slot(index)
        if live is not None:
            cold = bool(b.cur_block and b.cur_block.cold)
            is_live, done = mir.cont(cold=cold), mir.cont(cold=cold)
            b.jnz(live, is_live, done)
            b.block(is_live, cold=cold)
            saved_vc = self._virt_cache
            self._virt_cache = None
            try:
                ref = self.materialize_int_list(v)
            finally:
                self._virt_cache = saved_vc
            old = b.load(addr, ty=Ty.L)
            b.store(ref, addr, ty=Ty.L)
            b.sr_xclose(old)
            b.jmp(done)
            b.block(done, cold=cold)
            return b.load(addr, ty=Ty.L)

        ref = self.materialize_int_list(v)
        old = b.load(addr, ty=Ty.L)
        b.store(ref, addr, ty=Ty.L)
        b.sr_xclose(old)
        return ref

    def close_owned_vrs(self, state: FrameState) -> None:
        mir = self._mir
        b = mir.b
        seen: set[int] = set()
        for _, v in state.pending:
            if isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen:
                seen.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(mir.val(a))

        for e in state.stack:
            v = e.value
            if e.owned and not e.dup and isinstance(v, VirtualRecord) and v.owned_mask and id(v) not in seen:
                seen.add(id(v))
                for k, a in enumerate(v.args[1:]):
                    if v.owned_mask & (1 << k):
                        b.sr_xclose(mir.val(a))
