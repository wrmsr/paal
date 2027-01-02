"""
Generic affine RAII open-addressed hash table `HashMap[K, V]` for `x.llpy2` (replacing `paal/_rt/htab.h`).

Uses an explicit `u8` states array (`0 = EMPTY`, `1 = OCCUPIED`, `2 = TOMBSTONE`) so EVERY key value (including `0`
and `-1`) is valid without reserved sentinels, paired with SplitMix64 mixing and automatic power-of-2 growth.
"""
from ..decls import cast
from ..decls import extern_fn
from ..decls import fn
from ..decls import sizeof
from ..types import MutRef
from ..types import Ptr
from ..types import Ref
from ..types import bool_
from ..types import i64
from ..types import struct
from ..types import u8
from ..types import u64
from ..types import void


##


_c_calloc = extern_fn('calloc', (u64, u64), Ptr[void])
_c_free = extern_fn('free', (Ptr[void],), void)

_SLOT_EMPTY: int = 0
_SLOT_OCCUPIED: int = 1
_SLOT_TOMBSTONE: int = 2


@fn(export=False, inline=True)
def _hash_u64(k: u64) -> u64:
    x: u64 = k
    x = (x ^ (x >> 30)) * u64(0xBF58476D1CE4E5B9)
    x = (x ^ (x >> 27)) * u64(0x94D049BB133111EB)
    return x ^ (x >> 31)


@struct(affine=True)
class HashMap[K, V]:
    """Owned open-addressed hash map with explicit state tags (supports all integer/pointer keys incl. 0 & -1)."""

    _states: Ptr[u8]
    _keys: Ptr[K]
    _vals: Ptr[V]
    _cap: i64
    _len: i64
    _used: i64

    @staticmethod
    def new(initial_cap: i64) -> HashMap[K, V]:
        cap: i64 = 16
        while cap < initial_cap:
            cap *= 2
        st = cast(Ptr[u8], _c_calloc(u64(cap), 1))
        ks = cast(Ptr[K], _c_calloc(u64(cap), sizeof('K')))
        vs = cast(Ptr[V], _c_calloc(u64(cap), sizeof('V')))
        return HashMap[K, V](st, ks, vs, cap, 0, 0)

    def len(self: Ref[HashMap[K, V]]) -> i64:
        return self._len

    def cap(self: Ref[HashMap[K, V]]) -> i64:
        return self._cap

    def _rehash(self: MutRef[HashMap[K, V]], new_cap: i64) -> void:
        old_states = self._states
        old_keys = self._keys
        old_vals = self._vals
        old_cap = self._cap

        new_states = cast(Ptr[u8], _c_calloc(u64(new_cap), 1))
        new_keys = cast(Ptr[K], _c_calloc(u64(new_cap), sizeof('K')))
        new_vals = cast(Ptr[V], _c_calloc(u64(new_cap), sizeof('V')))
        mask: u64 = u64(new_cap - 1)

        for i in range(old_cap):
            if old_states[i] == _SLOT_OCCUPIED:
                k = old_keys[i]
                v = old_vals[i]
                slot: i64 = i64(_hash_u64(cast(u64, k)) & mask)
                while new_states[slot] == _SLOT_OCCUPIED:
                    slot = i64(u64(slot + 1) & mask)
                new_states[slot] = u8(_SLOT_OCCUPIED)
                new_keys[slot] = k
                new_vals[slot] = v

        if cast(u64, old_states) != 0:
            _c_free(cast(Ptr[void], old_states))
            _c_free(cast(Ptr[void], old_keys))
            _c_free(cast(Ptr[void], old_vals))

        self._states = new_states
        self._keys = new_keys
        self._vals = new_vals
        self._cap = new_cap
        self._used = self._len

    def put(self: MutRef[HashMap[K, V]], key: K, val: V) -> bool_:
        if self._cap == 0 or (self._used + 1) * 10 >= self._cap * 7:
            nxt: i64 = 16 if self._cap == 0 else self._cap * 2
            self._rehash(nxt)

        mask: u64 = u64(self._cap - 1)
        slot: i64 = i64(_hash_u64(cast(u64, key)) & mask)
        first_tomb: i64 = -1

        while True:
            st = self._states[slot]
            if st == _SLOT_EMPTY:
                dst: i64 = first_tomb if first_tomb >= 0 else slot
                if first_tomb < 0:
                    self._used += 1
                self._states[dst] = u8(_SLOT_OCCUPIED)
                self._keys[dst] = key
                self._vals[dst] = val
                self._len += 1
                return True
            if st == _SLOT_OCCUPIED and self._keys[slot] == key:
                self._vals[slot] = val
                return False
            if st == _SLOT_TOMBSTONE and first_tomb < 0:
                first_tomb = slot
            slot = i64(u64(slot + 1) & mask)

    def contains(self: Ref[HashMap[K, V]], key: K) -> bool_:
        if self._cap == 0 or self._len == 0:
            return False
        mask: u64 = u64(self._cap - 1)
        slot: i64 = i64(_hash_u64(cast(u64, key)) & mask)
        while True:
            st = self._states[slot]
            if st == _SLOT_EMPTY:
                return False
            if st == _SLOT_OCCUPIED and self._keys[slot] == key:
                return True
            slot = i64(u64(slot + 1) & mask)

    def get(self: Ref[HashMap[K, V]], key: K) -> V | None:
        if self._cap == 0 or self._len == 0:
            return None
        mask: u64 = u64(self._cap - 1)
        slot: i64 = i64(_hash_u64(cast(u64, key)) & mask)
        while True:
            st = self._states[slot]
            if st == _SLOT_EMPTY:
                return None
            if st == _SLOT_OCCUPIED and self._keys[slot] == key:
                return self._vals[slot]
            slot = i64(u64(slot + 1) & mask)

    def get_or(self: Ref[HashMap[K, V]], key: K, default: V) -> V:
        if self._cap == 0 or self._len == 0:
            return default
        mask: u64 = u64(self._cap - 1)
        slot: i64 = i64(_hash_u64(cast(u64, key)) & mask)
        while True:
            st = self._states[slot]
            if st == _SLOT_EMPTY:
                return default
            if st == _SLOT_OCCUPIED and self._keys[slot] == key:
                return self._vals[slot]
            slot = i64(u64(slot + 1) & mask)

    def delete(self: MutRef[HashMap[K, V]], key: K) -> bool_:
        if self._cap == 0 or self._len == 0:
            return False
        mask: u64 = u64(self._cap - 1)
        slot: i64 = i64(_hash_u64(cast(u64, key)) & mask)
        while True:
            st = self._states[slot]
            if st == _SLOT_EMPTY:
                return False
            if st == _SLOT_OCCUPIED and self._keys[slot] == key:
                self._states[slot] = u8(_SLOT_TOMBSTONE)
                self._len -= 1
                return True
            slot = i64(u64(slot + 1) & mask)

    def __enter__(self: Ref[HashMap[K, V]]) -> Ref[HashMap[K, V]]:
        return self

    def __exit__(self: Ref[HashMap[K, V]], *exc: object) -> void:
        if cast(u64, self._states) != 0:
            _c_free(cast(Ptr[void], self._states))
            _c_free(cast(Ptr[void], self._keys))
            _c_free(cast(Ptr[void], self._vals))
            self._states = cast(Ptr[u8], 0)
            self._keys = cast(Ptr[K], 0)
            self._vals = cast(Ptr[V], 0)
            self._cap = 0
            self._len = 0
            self._used = 0
