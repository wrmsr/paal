"""
Layer-3 lowering capability: `ArrayLocks` interface and `StandardArrayLocks` implementation.

Owns loop-scoped `array.array` `ob_mutex` lock slots and reloadable stack-resident `ArrayCache` slots, plus
zero-overhead lock release and batch unlock helpers.
"""
import abc

from ... import _rt
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ...utils.abstract import Abstract
from ..ir.graphs import Block
from ..ir.ops import ArrayBuf
from ..ir.ops import ArrayCacheLoad
from ..ir.ops import BuildIntList
from ..ir.ops import ObjectLock
from .assets import RuntimeAssets
from .mirstate import MirEmitter


##


_LL = _rt.get_ll_layout()
_OB_MUTEX_OFF: int = _LL['ob_mutex_offset']

RAW_INT_LIST_INLINE_CAP: int = 64
RAW_INT_LIST_INLINE_OFF: int = 24
RAW_INT_LIST_SLOT_SIZE: int = RAW_INT_LIST_INLINE_OFF + 8 * RAW_INT_LIST_INLINE_CAP  # 536 bytes


class ArrayLocks(Abstract):
    """Per-function loop-scoped `array.array` mutex slots and reloadable `ArrayCache` buffer management."""

    @property
    @abc.abstractmethod
    def array_lock_count(self) -> int:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def array_lock_buf(self) -> Temp | None:
        raise NotImplementedError

    @abc.abstractmethod
    def array_lock_slot(self, slot: int) -> MirValue:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def array_cache_count(self) -> int:
        raise NotImplementedError

    @property
    def has_raw_locks(self) -> bool:
        """True if this frame has any raw `ob_mutex` lock slots (`ArrayBuf`/`ObjectLock`) or `ArrayCache` slots."""

        return self.array_lock_count > 0 or self.array_cache_count > 0

    @property
    @abc.abstractmethod
    def array_cache_buf(self) -> Temp:
        raise NotImplementedError

    @abc.abstractmethod
    def array_cache_slot(self, slot: int) -> MirValue:
        raise NotImplementedError

    @abc.abstractmethod
    def emit_clear_array_cache(self, lo: int, count: int) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def emit_unlock_array_slot(self, slot: int) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def emit_has_any_array_lock(self) -> MirValue:
        raise NotImplementedError

    @abc.abstractmethod
    def emit_unlock_all_array_locks(self, *, hot: bool = False) -> None:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def int_list_count(self) -> int:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def int_list_buf(self) -> Temp | None:
        raise NotImplementedError

    @abc.abstractmethod
    def int_list_slot(self, slot: int) -> MirValue:
        raise NotImplementedError

    @abc.abstractmethod
    def emit_free_all_int_lists(self, *, hot: bool = False) -> None:
        raise NotImplementedError


class StandardArrayLocks(ArrayLocks):
    """Concrete Layer-3 `ArrayLocks` depending strictly downward on `MirEmitter` and `RuntimeAssets`."""

    def __init__(self, mir: MirEmitter, assets: RuntimeAssets) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._array_lock_buf: Temp | None = None
        self._array_lock_count: int = 0
        self._array_cache_buf: Temp | None = None
        self._array_cache_count: int = 0
        self._int_list_buf: Temp | None = None
        self._int_list_count: int = 0

    def init_for_order(self, order: list[Block]) -> None:
        b = self._mir.b
        max_alock = max(
            (
                op.lock_slot if isinstance(op, ArrayBuf) else op.slot
                for blk in order
                for op in blk.ops
                if (isinstance(op, ArrayBuf) and op.lock_slot >= 0) or isinstance(op, ObjectLock)
            ),
            default=-1,
        )
        if max_alock >= 0 and self._assets.can_resolve_helper('PyMutex_Unlock'):
            self._array_lock_count = max_alock + 1
            self._array_lock_buf = b.alloc8(8 * self._array_lock_count)

        max_acache = max(
            (s for blk in order for op in blk.ops if isinstance(op, ArrayCacheLoad) for s, _, _, _ in op.specs),
            default=-1,
        )
        if max_acache >= 0 and self._assets.can_resolve_helper('ll_array_cache_load_batch'):
            self._array_cache_count = max_acache + 1
            self._array_cache_buf = b.alloc8(8 + 24 * self._array_cache_count)

        max_il = max(
            (max(op.slot, op.alt_slot) for blk in order for op in blk.ops if isinstance(op, BuildIntList)),
            default=-1,
        )
        if max_il >= 0:
            self._int_list_count = max_il + 1
            self._int_list_buf = b.alloc8(RAW_INT_LIST_SLOT_SIZE * self._int_list_count)

    def emit_entry_init(self) -> None:
        b = self._mir.b
        for slot in range(self._array_lock_count):
            b.store(0, self.array_lock_slot(slot), ty=Ty.L)

        if self._array_cache_count > 0:
            cbuf = check.not_none(self._array_cache_buf)
            b.store(0, cbuf, ty=Ty.L)
            for slot in range(self._array_cache_count):
                sp = self.array_cache_slot(slot)
                b.store(0, sp, ty=Ty.L)
                b.store(0, b.add(sp, 8), ty=Ty.L)
                b.store(0, b.add(sp, 16), ty=Ty.L)

        for slot in range(self._int_list_count):
            sp = self.int_list_slot(slot)
            b.store(b.add(sp, RAW_INT_LIST_INLINE_OFF), sp, ty=Ty.L)
            b.store(0, b.add(sp, 8), ty=Ty.L)
            b.store(RAW_INT_LIST_INLINE_CAP, b.add(sp, 16), ty=Ty.L)

    @property
    def array_lock_count(self) -> int:
        return self._array_lock_count

    @property
    def array_lock_buf(self) -> Temp | None:
        return self._array_lock_buf

    def array_lock_slot(self, slot: int) -> MirValue:
        buf = check.not_none(self._array_lock_buf)
        return buf if slot == 0 else self._mir.b.add(buf, 8 * slot)

    @property
    def array_cache_count(self) -> int:
        return self._array_cache_count

    @property
    def array_cache_buf(self) -> Temp:
        return check.not_none(self._array_cache_buf)

    def array_cache_slot(self, slot: int) -> MirValue:
        return self._mir.b.add(check.not_none(self._array_cache_buf), 8 + 24 * slot)

    def emit_clear_array_cache(self, lo: int, count: int) -> None:
        if (
            self._array_cache_count <= 0 or
            count <= 0 or
            not self._assets.can_resolve_helper('ll_array_cache_clear')
        ):
            return

        mir = self._mir
        b = mir.b
        cbuf = check.not_none(self._array_cache_buf)
        do_c, done_c = mir.cont(cold=True), mir.cont()
        b.jnz_nonnull(b.load(cbuf, ty=Ty.L), do_c, done_c)
        b.block(do_c, cold=True)
        b.call(
            self._assets.helper('ll_array_cache_clear'),
            [(Ty.L, cbuf), (Ty.L, MirConst(lo)), (Ty.L, MirConst(count)), (Ty.L, b.tid)],
            ty=None,
        )
        b.jmp(done_c)
        b.block(done_c)

    def emit_unlock_array_slot(self, slot: int) -> None:
        if slot < 0 or slot >= self._array_lock_count:
            return

        mir = self._mir
        b = mir.b
        ls = self.array_lock_slot(slot)
        p = b.load(ls, ty=Ty.L)
        do_u, done_u = mir.cont(cold=True), mir.cont()
        b.jnz_nonnull(p, do_u, done_u)
        b.block(do_u, cold=True)
        b.store(0, ls, ty=Ty.L)
        maddr = b.add(p, _OB_MUTEX_OFF)
        slow_u = mir.cont(cold=True)
        b.jnz(b.casb(maddr, 1, 0), done_u, slow_u)
        b.block(slow_u, cold=True)
        b.call(self._assets.helper('PyMutex_Unlock'), [(Ty.L, maddr)], ty=None)
        b.jmp(done_u)
        b.block(done_u)

    def emit_has_any_array_lock(self) -> MirValue:
        if self._array_lock_count <= 0:
            return MirConst(0)

        b = self._mir.b
        acc: MirValue = b.load(self.array_lock_slot(0), ty=Ty.L)
        for slot in range(1, self._array_lock_count):
            acc = b.or_(acc, b.load(self.array_lock_slot(slot), ty=Ty.L))
        return acc

    def emit_unlock_all_array_locks(self, *, hot: bool = False) -> None:
        n = self._array_lock_count
        if n > 0:
            mir = self._mir
            b = mir.b
            if self._assets.can_resolve_helper('ll_unlock_array_slots'):
                buf = check.not_none(self._array_lock_buf)
                if hot:
                    do_u, done_u = mir.cont(cold=True), mir.cont()
                    b.jnz_nonnull(self.emit_has_any_array_lock(), do_u, done_u)
                    b.block(do_u, cold=True)
                    b.call(self._assets.helper('ll_unlock_array_slots'), [(Ty.L, buf), (Ty.L, MirConst(n))], ty=None)
                    b.jmp(done_u)
                    b.block(done_u)
                else:
                    b.call(self._assets.helper('ll_unlock_array_slots'), [(Ty.L, buf), (Ty.L, MirConst(n))], ty=None)
            else:
                for slot in range(n - 1, -1, -1):
                    self.emit_unlock_array_slot(slot)

        if self._array_cache_count > 0:
            self.emit_clear_array_cache(0, self._array_cache_count)

    @property
    def int_list_count(self) -> int:
        return self._int_list_count

    @property
    def int_list_buf(self) -> Temp | None:
        return self._int_list_buf

    def int_list_slot(self, slot: int) -> MirValue:
        buf = check.not_none(self._int_list_buf)
        return buf if slot == 0 else self._mir.b.add(buf, RAW_INT_LIST_SLOT_SIZE * slot)

    def emit_free_all_int_lists(self, *, hot: bool = False) -> None:
        n = self._int_list_count
        if n <= 0:
            return

        mir = self._mir
        b = mir.b
        buf = check.not_none(self._int_list_buf)
        if hot:
            sp0 = self.int_list_slot(0)
            any_heap: MirValue = b.cmp('cnel', b.load(sp0, ty=Ty.L), b.add(sp0, RAW_INT_LIST_INLINE_OFF), ty=Ty.W)
            for slot in range(1, n):
                sp = self.int_list_slot(slot)
                is_heap = b.cmp('cnel', b.load(sp, ty=Ty.L), b.add(sp, RAW_INT_LIST_INLINE_OFF), ty=Ty.W)
                any_heap = b.or_(any_heap, is_heap, ty=Ty.W)
            do_f, done_f = mir.cont(cold=True), mir.cont()
            b.jnz(any_heap, do_f, done_f)
            b.block(do_f, cold=True)
            b.call(
                self._assets.helper('ll_raw_int_list_free_all'),
                [(Ty.L, buf), (Ty.L, MirConst(n))],
                ty=None,
            )
            b.jmp(done_f)
            b.block(done_f)
        else:
            b.call(
                self._assets.helper('ll_raw_int_list_free_all'),
                [(Ty.L, buf), (Ty.L, MirConst(n))],
                ty=None,
            )
