"""Pure-Python MIR intrinsics for pure-key `set` and `frozenset` operations."""
import typing as ta

from ..layouts import LL
from ..layouts import PyLong
from ..layouts import PyObj
from ..layouts import PySet
from ..types import NULL
from ..types import atomic_store_ptr_release
from ..types import bool_
from ..types import cpy
from ..types import decref
from ..types import i32
from ..types import i64
from ..types import incref
from ..types import load_i64
from ..types import load_ptr
from ..types import load_u32
from ..types import mir_fn
from ..types import mir_inline
from ..types import mutex_trylock
from ..types import mutex_unlock
from ..types import ptr
from ..types import sr_new
from ..types import sr_steal
from ..types import stack_alloc
from ..types import store_i64
from ..types import store_ptr
from ..types import store_sr
from ..types import store_u32
from ..types import u8
from ..types import u32
from ..types import u64
from ..types import unlikely
from .mappingcommon import FROZENSET_TYPE_ADDR
from .mappingcommon import GC_BITS_SHARED
from .mappingcommon import INT_TYPE_ADDR
from .mappingcommon import KEY_ANY
from .mappingcommon import KEY_INT
from .mappingcommon import KEY_STR
from .mappingcommon import LONG_BOTH_COMPACT_LIMIT
from .mappingcommon import SET_DUMMY_ADDR
from .mappingcommon import SET_TYPE_ADDR
from .mappingcommon import SETENTRY_HASH_OFF
from .mappingcommon import SETENTRY_KEY_OFF
from .mappingcommon import SETENTRY_SIZE
from .mappingcommon import STACKREF_NULL
from .mappingcommon import TUPLE_TYPE_ADDR
from .mappingcommon import _box_s59_for_set
from .mappingcommon import compact_int_hash_fast
from .mappingcommon import int_obj_eq_i64
from .mappingcommon import is_nofin_pure
from .mappingcommon import is_pure_key_elem
from .mappingcommon import is_thread_local_obj
from .mappingcommon import is_unique_unlocked
from .mappingcommon import pure_key_equal
from .mappingcommon import pure_key_equal_k
from .mappingcommon import pure_key_hash_any
from .mappingcommon import str_hash_fast
from .mappingcommon import unlock_pair


GC_BITS_TRACKED: int = LL['gc_bits_tracked']


# cpy: Objects/setobject.c:PySet_New, Objects/setobject.c:PyFrozenSet_New
@mir_inline
def _new_anyset(src: ptr, frozen: bool_) -> ptr:
    return cpy.PyFrozenSet_New(src) if frozen else cpy.PySet_New(src)


if ta.TYPE_CHECKING:
    from ..compiler import StubRegistry


##
# Set & frozenset ops (`probe`, `add`, `discard`, `binop`, `isdisjoint`, `compare`)


# cpy: none (PAAL set element purity scan; reads PySetObject.table)
@mir_inline
def set_all_nofin_pure(so_ptr: ptr) -> bool_:
    so = PySet(so_ptr)
    n: i64 = so.mask + 1
    tbl: ptr = so.table
    i: i64 = 0
    while i < n:
        k: ptr = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR and not is_nofin_pure(k):
            return False
        i += 1

    return True


# cpy: Objects/setobject.c:set_do_lookup, Objects/setobject.c:set_compare_entry_lock_held
@mir_inline
def set_probe_owned_kh(key_kind: i32, so_ptr: ptr, key: ptr, h: i64, hit_out: ptr) -> i32:
    so = PySet(so_ptr)
    if so.used == 0:
        return 0
    mask: u64 = u64(so.mask)
    perturb: u64 = u64(h)
    i: u64 = perturb & mask
    tbl: ptr = so.table
    while True:
        entry: ptr = tbl + i64(i) * SETENTRY_SIZE
        probes: i64 = 9 if i + 9 <= mask else 0
        while True:
            ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
            if ek == NULL:
                return 0

            if ek == key:
                if hit_out != NULL:
                    store_ptr(hit_out, entry)
                return 1

            if ek != SET_DUMMY_ADDR and load_i64(entry, SETENTRY_HASH_OFF) == h:
                eq: i32 = pure_key_equal_k(key_kind, ek, key)
                if eq == 1:
                    if hit_out != NULL:
                        store_ptr(hit_out, entry)
                    return 1

                if eq < 0:
                    return -1

            if probes == 0:
                break
            probes -= 1
            entry += SETENTRY_SIZE

        perturb >>= 5
        i = (i * 5 + 1 + perturb) & mask


# cpy: Objects/setobject.c:set_add_entry_takeref, Objects/setobject.c:set_add_entry
@mir_inline
def set_add_owned_kh(so_ptr: ptr, key: ptr, h: i64, tid: u64) -> i32:
    so = PySet(so_ptr)
    mask: u64 = u64(so.mask)
    perturb: u64 = u64(h)
    i: u64 = perturb & mask
    tbl: ptr = so.table
    freeslot: ptr = NULL
    while True:
        entry: ptr = tbl + i64(i) * SETENTRY_SIZE
        probes: i64 = 9 if i + 9 <= mask else 0
        while True:
            ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
            if ek == NULL:
                if (
                    PyObj(key).ob_type == TUPLE_TYPE_ADDR and
                    (PyObj(key).ob_gc_bits & u8(GC_BITS_TRACKED)) != u8(0) and
                    (so.ob_gc_bits & u8(GC_BITS_TRACKED)) == u8(0)
                ):
                    cpy.PyObject_GC_Track(so_ptr)
                if freeslot != NULL:
                    incref(key, tid)
                    store_i64(freeslot, SETENTRY_HASH_OFF, h)
                    atomic_store_ptr_release(freeslot + SETENTRY_KEY_OFF, key)
                    so.used = so.used + 1
                    return 1

                if u64(so.fill) * 5 < mask * 3:
                    incref(key, tid)
                    store_i64(entry, SETENTRY_HASH_OFF, h)
                    atomic_store_ptr_release(entry + SETENTRY_KEY_OFF, key)
                    so.fill = so.fill + 1
                    so.used = so.used + 1
                    return 1

                if unlikely(cpy.PySet_Add(so_ptr, key) < 0):
                    cpy.PyErr_Clear()
                    return 0

                return 1

            if ek == key:
                return 1

            if ek == SET_DUMMY_ADDR:
                if freeslot == NULL:
                    freeslot = entry

            elif load_i64(entry, SETENTRY_HASH_OFF) == h:
                eq: i32 = pure_key_equal(ek, key)
                if eq == 1:
                    return 1
                if eq < 0:
                    return 0

            if probes == 0:
                break
            probes -= 1
            entry += SETENTRY_SIZE

        perturb >>= 5
        i = (i * 5 + 1 + perturb) & mask


# cpy: Objects/setobject.c:set_do_lookup, Objects/setobject.c:set_contains_entry
@mir_inline
def set_probe0_i64_inline(anyset: ptr, k: i64, frozen: i32, tid: u64) -> i32:
    """Inline single-probe fast path for `k in set|frozenset` with unboxed s59 `i64` (`0`/`1`, `-1`=slow)."""

    h: i64 = -2 if k == -1 else k
    so = PySet(anyset)
    locked: bool_ = False
    if frozen == 0:
        if not (so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(anyset, tid)):
            if unlikely(not mutex_trylock(anyset)):
                return -1
            locked = True

    if so.used == 0:
        if locked:
            mutex_unlock(anyset)
        return 0

    idx: u64 = u64(h) & u64(so.mask)
    entry: ptr = so.table + i64(idx) * SETENTRY_SIZE
    ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
    if ek == NULL:
        if locked:
            mutex_unlock(anyset)
        return 0

    if ek != SET_DUMMY_ADDR and load_i64(entry, SETENTRY_HASH_OFF) == h:
        if int_obj_eq_i64(ek, k) == 1:
            if locked:
                mutex_unlock(anyset)
            return 1

    if locked:
        mutex_unlock(anyset)
    return -1


# cpy: Objects/setobject.c:set_do_lookup, Objects/setobject.c:set_contains_entry
@mir_inline
def set_probe0_str_inline(anyset: ptr, key: ptr, h: i64, frozen: i32, tid: u64) -> i32:
    """Inline single-probe fast path for `str in set|frozenset` (`0`/`1`, `-1`=slow)."""

    if unlikely(h == -1):
        return -1

    so = PySet(anyset)
    locked: bool_ = False
    if frozen == 0:
        if not (so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(anyset, tid)):
            if unlikely(not mutex_trylock(anyset)):
                return -1
            locked = True

    if so.used == 0:
        if locked:
            mutex_unlock(anyset)
        return 0

    mask: u64 = u64(so.mask)
    idx: u64 = u64(h) & mask
    tbl: ptr = so.table
    entry: ptr = tbl + i64(idx) * SETENTRY_SIZE
    ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
    if ek == NULL:
        if locked:
            mutex_unlock(anyset)
        return 0

    if ek == key:
        if locked:
            mutex_unlock(anyset)
        return 1

    # CPython's `set_do_lookup` performs `LINEAR_PROBES = 9` linear steps iff `idx + 9 <= mask`.
    # Check up to 3 linear neighbors inline when hash-mismatching (zero calls for non-colliding entries).
    if idx + u64(9) <= mask and load_i64(entry, SETENTRY_HASH_OFF) != h:
        p1: ptr = entry + SETENTRY_SIZE
        k1: ptr = load_ptr(p1, SETENTRY_KEY_OFF)
        if k1 == NULL:
            if locked:
                mutex_unlock(anyset)
            return 0
        if k1 == key:
            if locked:
                mutex_unlock(anyset)
            return 1
        if load_i64(p1, SETENTRY_HASH_OFF) != h:
            p2: ptr = p1 + SETENTRY_SIZE
            k2: ptr = load_ptr(p2, SETENTRY_KEY_OFF)
            if k2 == NULL:
                if locked:
                    mutex_unlock(anyset)
                return 0
            if k2 == key:
                if locked:
                    mutex_unlock(anyset)
                return 1
            if load_i64(p2, SETENTRY_HASH_OFF) != h:
                p3: ptr = p2 + SETENTRY_SIZE
                k3: ptr = load_ptr(p3, SETENTRY_KEY_OFF)
                if k3 == NULL:
                    if locked:
                        mutex_unlock(anyset)
                    return 0
                if k3 == key:
                    if locked:
                        mutex_unlock(anyset)
                    return 1

    if locked:
        mutex_unlock(anyset)
    return -1


# cpy: Objects/setobject.c:set_do_lookup, Objects/setobject.c:set_contains_entry
@mir_inline
def set_probe0_int_inline(anyset: ptr, key: ptr, h: i64, frozen: i32, tid: u64) -> i32:
    """Inline single-probe fast path for boxed `int in set|frozenset` (`0`/`1`, `-1`=slow)."""

    if unlikely(h == -1):
        return -1

    so = PySet(anyset)
    locked: bool_ = False
    if frozen == 0:
        if not (so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(anyset, tid)):
            if unlikely(not mutex_trylock(anyset)):
                return -1
            locked = True

    if so.used == 0:
        if locked:
            mutex_unlock(anyset)
        return 0

    idx: u64 = u64(h) & u64(so.mask)
    entry: ptr = so.table + i64(idx) * SETENTRY_SIZE
    ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
    if ek == NULL:
        if locked:
            mutex_unlock(anyset)
        return 0

    if ek == key:
        if locked:
            mutex_unlock(anyset)
        return 1

    if (
            ek != SET_DUMMY_ADDR and
            load_i64(entry, SETENTRY_HASH_OFF) == h and
            PyObj(ek).ob_type == INT_TYPE_ADDR
    ):
        tk: u64 = PyLong(key).lv_tag
        if (
                PyLong(ek).lv_tag == tk and
                tk < u64(LONG_BOTH_COMPACT_LIMIT) and
                PyLong(ek).ob_digit[0] == PyLong(key).ob_digit[0]
        ):
            if locked:
                mutex_unlock(anyset)
            return 1

    if locked:
        mutex_unlock(anyset)
    return -1


# cpy: Objects/setobject.c:set_add_entry_takeref
@mir_inline
def set_add_noresize_kh(so_ptr: ptr, key: ptr, h: i64, tid: u64) -> i32:
    """
    Insert `(key, h)` into `so_ptr` without resizing: `1` = already present or inserted,
    `2` = table load threshold reached (caller must resize unlocked), `0` = non-pure key error.
    """

    so = PySet(so_ptr)
    mask: u64 = u64(so.mask)
    perturb: u64 = u64(h)
    i: u64 = perturb & mask
    tbl: ptr = so.table
    freeslot: ptr = NULL
    while True:
        entry: ptr = tbl + i64(i) * SETENTRY_SIZE
        probes: i64 = 9 if i + 9 <= mask else 0
        while True:
            ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
            if ek == NULL:
                if freeslot != NULL:
                    incref(key, tid)
                    store_i64(freeslot, SETENTRY_HASH_OFF, h)
                    atomic_store_ptr_release(freeslot + SETENTRY_KEY_OFF, key)
                    so.used = so.used + 1
                    return 1

                if u64(so.fill) * 5 < mask * 3:
                    incref(key, tid)
                    store_i64(entry, SETENTRY_HASH_OFF, h)
                    atomic_store_ptr_release(entry + SETENTRY_KEY_OFF, key)
                    so.fill = so.fill + 1
                    so.used = so.used + 1
                    return 1

                return 2

            if ek == key:
                return 1

            if ek == SET_DUMMY_ADDR:
                if freeslot == NULL:
                    freeslot = entry

            elif load_i64(entry, SETENTRY_HASH_OFF) == h:
                eq: i32 = pure_key_equal(ek, key)
                if eq == 1:
                    return 1
                if eq < 0:
                    return 0

            if probes == 0:
                break
            probes -= 1
            entry += SETENTRY_SIZE

        perturb >>= 5
        i = (i * 5 + 1 + perturb) & mask


# cpy: Objects/setobject.c:set_contains_entry, Objects/setobject.c:set_do_lookup
@mir_fn
def ll_contains_set_int(anyset: ptr, k: i64, tid: u64) -> i32:
    h: i64 = -2 if k == -1 else k
    so = PySet(anyset)
    is_mut: bool_ = so.ob_type == SET_TYPE_ADDR
    need_lock: bool_ = is_mut and not (
        so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(anyset, tid)
    )
    if need_lock:
        if unlikely(not mutex_trylock(anyset)):
            return -1

    res: i32 = 0
    if so.used != 0:
        mask: u64 = u64(so.mask)
        perturb: u64 = u64(h)
        i: u64 = perturb & mask
        tbl: ptr = so.table
        done: bool_ = False
        while not done:
            entry: ptr = tbl + i64(i) * SETENTRY_SIZE
            probes: i64 = 9 if i + 9 <= mask else 0
            while True:
                ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
                if ek == NULL:
                    res = 0
                    done = True
                    break

                if ek != SET_DUMMY_ADDR and load_i64(entry, SETENTRY_HASH_OFF) == h:
                    eq: i32 = int_obj_eq_i64(ek, k)
                    if eq != 0:
                        res = eq
                        done = True
                        break

                if probes == 0:
                    break
                probes -= 1
                entry += SETENTRY_SIZE

            if not done:
                perturb >>= 5
                i = (i * 5 + 1 + perturb) & mask

    if need_lock:
        mutex_unlock(anyset)
    return res


# cpy: Objects/setobject.c:set_contains_key, Objects/setobject.c:PySet_Contains
@mir_fn
def ll_set_probe_pure(anyset: ptr, key: ptr, tid: u64) -> i32:
    hbuf: ptr = stack_alloc(8)
    sbuf: ptr = stack_alloc(4)
    if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
        return -1
    h: i64 = load_i64(hbuf)
    so = PySet(anyset)
    is_mut: bool_ = so.ob_type == SET_TYPE_ADDR
    need_lock: bool_ = is_mut and not (
        so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(anyset, tid)
    )
    if need_lock:
        if unlikely(not mutex_trylock(anyset)):
            return -1

    status: i32 = set_probe_owned_kh(KEY_ANY, anyset, key, h, NULL)
    if need_lock:
        mutex_unlock(anyset)
    return status


# cpy: Objects/setobject.c:set_contains_key, Objects/setobject.c:set_contains_entry
@mir_fn
def ll_set_probe_pure_typed(key_kind: i32, anyset: ptr, key: ptr, tid: u64) -> i32:
    h: i64 = str_hash_fast(key) if key_kind == KEY_STR else compact_int_hash_fast(key)
    if unlikely(h == -1):
        return -1
    so = PySet(anyset)
    is_mut: bool_ = so.ob_type == SET_TYPE_ADDR
    need_lock: bool_ = is_mut and not (
        so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(anyset, tid)
    )
    if need_lock:
        if unlikely(not mutex_trylock(anyset)):
            return -1

    status: i32 = set_probe_owned_kh(key_kind, anyset, key, h, NULL)
    if need_lock:
        mutex_unlock(anyset)
    return status


# cpy: Objects/setobject.c:set_contains_entry
@mir_fn
def ll_set_probe_pure_kh(key_kind: i32, anyset: ptr, key: ptr, h: i64, tid: u64) -> i32:
    so = PySet(anyset)
    is_mut: bool_ = so.ob_type == SET_TYPE_ADDR
    need_lock: bool_ = is_mut and not (
        so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(anyset, tid)
    )
    if need_lock:
        if unlikely(not mutex_trylock(anyset)):
            return -1

    status: i32 = set_probe_owned_kh(key_kind, anyset, key, h, NULL)
    if need_lock:
        mutex_unlock(anyset)
    return status


# cpy: Objects/setobject.c:set_add_entry_takeref, Objects/setobject.c:PySet_Add
@mir_fn
def ll_set_add_int(s_obj: ptr, k: i64, tstate: ptr, tid: u64) -> i32:
    """Pure C `set.add(k)` for unboxed s59 `i64`: zero boxing if already present!"""

    if unlikely(PyObj(s_obj).ob_type != SET_TYPE_ADDR):
        return 0
    h: i64 = -2 if k == -1 else k
    so = PySet(s_obj)
    owned: bool_ = so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(s_obj, tid)
    if not owned:
        if unlikely(not mutex_trylock(s_obj)):
            return 0

    mask: u64 = u64(so.mask)
    perturb: u64 = u64(h)
    i: u64 = perturb & mask
    tbl: ptr = so.table
    freeslot: ptr = NULL
    status: i32 = 0
    done: bool_ = False
    while not done:
        entry: ptr = tbl + i64(i) * SETENTRY_SIZE
        probes: i64 = 9 if i + 9 <= mask else 0
        while True:
            ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
            if ek == NULL:
                if freeslot != NULL:
                    kobj: ptr = _box_s59_for_set(k, tstate, tid)
                    if unlikely(kobj == NULL):
                        status = 0
                    else:
                        store_i64(freeslot, SETENTRY_HASH_OFF, h)
                        atomic_store_ptr_release(freeslot + SETENTRY_KEY_OFF, kobj)
                        so.used = so.used + 1
                        status = 1

                elif u64(so.fill) * 5 < mask * 3:
                    kobj2: ptr = _box_s59_for_set(k, tstate, tid)
                    if unlikely(kobj2 == NULL):
                        status = 0
                    else:
                        store_i64(entry, SETENTRY_HASH_OFF, h)
                        atomic_store_ptr_release(entry + SETENTRY_KEY_OFF, kobj2)
                        so.fill = so.fill + 1
                        so.used = so.used + 1
                        status = 1

                else:
                    status = 2

                done = True
                break

            if ek == SET_DUMMY_ADDR:
                if freeslot == NULL:
                    freeslot = entry

            elif load_i64(entry, SETENTRY_HASH_OFF) == h:
                eq: i32 = int_obj_eq_i64(ek, k)
                if eq == 1:
                    status = 1
                    done = True
                    break
                if eq < 0:
                    status = 0
                    done = True
                    break

            if probes == 0:
                break
            probes -= 1
            entry += SETENTRY_SIZE

        if not done:
            perturb >>= 5
            i = (i * 5 + 1 + perturb) & mask

    if not owned:
        mutex_unlock(s_obj)

    if status == 2:
        kobj3: ptr = _box_s59_for_set(k, tstate, tid)
        if unlikely(kobj3 == NULL):
            return 0
        rc_a: i32 = cpy.PySet_Add(s_obj, kobj3)
        decref(kobj3, tid)
        if unlikely(rc_a < 0):
            cpy.PyErr_Clear()
            return 0
        return 1

    return 1 if status == 1 else 0


# cpy: Objects/setobject.c:set_discard_entry
@mir_fn
def ll_set_discard_int(s_obj: ptr, k: i64, old_out: ptr, tid: u64) -> i32:
    """Pure C `set.discard(k)` for unboxed s59 `i64`: zero boxing ever!"""

    if unlikely(PyObj(s_obj).ob_type != SET_TYPE_ADDR):
        return 0
    h: i64 = -2 if k == -1 else k
    so = PySet(s_obj)
    owned: bool_ = so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(s_obj, tid)
    if not owned:
        if unlikely(not mutex_trylock(s_obj)):
            return 0

    store_sr(old_out, STACKREF_NULL)
    status: i32 = 1
    if so.used != 0:
        mask: u64 = u64(so.mask)
        perturb: u64 = u64(h)
        i: u64 = perturb & mask
        tbl: ptr = so.table
        done: bool_ = False
        while not done:
            entry: ptr = tbl + i64(i) * SETENTRY_SIZE
            probes: i64 = 9 if i + 9 <= mask else 0
            while True:
                ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
                if ek == NULL:
                    done = True
                    break

                if ek != SET_DUMMY_ADDR and load_i64(entry, SETENTRY_HASH_OFF) == h:
                    eq: i32 = int_obj_eq_i64(ek, k)
                    if eq == 1:
                        store_i64(entry, SETENTRY_HASH_OFF, -1)
                        so.used = so.used - 1
                        atomic_store_ptr_release(entry + SETENTRY_KEY_OFF, SET_DUMMY_ADDR)
                        store_sr(old_out, sr_steal(ek))
                        done = True
                        break
                    if eq < 0:
                        status = 0
                        done = True
                        break

                if probes == 0:
                    break
                probes -= 1
                entry += SETENTRY_SIZE

            if not done:
                perturb >>= 5
                i = (i * 5 + 1 + perturb) & mask

    if not owned:
        mutex_unlock(s_obj)
    return status


# cpy: Objects/setobject.c:set_add_entry, Objects/setobject.c:set_add_entry_takeref
@mir_inline
def set_add_dispatch(key_kind: i32, s_obj: ptr, key: ptr, h: i64, tid: u64) -> i32:
    so = PySet(s_obj)
    owned: bool_ = so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(s_obj, tid)
    if not owned:
        if unlikely(not mutex_trylock(s_obj)):
            return 0

    mask: u64 = u64(so.mask)
    perturb: u64 = u64(h)
    i: u64 = perturb & mask
    tbl: ptr = so.table
    freeslot: ptr = NULL
    status: i32 = 0
    done: bool_ = False
    while not done:
        entry: ptr = tbl + i64(i) * SETENTRY_SIZE
        probes: i64 = 9 if i + 9 <= mask else 0
        while True:
            ek: ptr = load_ptr(entry, SETENTRY_KEY_OFF)
            if ek == NULL:
                if freeslot != NULL:
                    incref(key, tid)
                    store_i64(freeslot, SETENTRY_HASH_OFF, h)
                    atomic_store_ptr_release(freeslot + SETENTRY_KEY_OFF, key)
                    so.used = so.used + 1
                    status = 1

                elif u64(so.fill) * 5 < mask * 3:
                    incref(key, tid)
                    store_i64(entry, SETENTRY_HASH_OFF, h)
                    atomic_store_ptr_release(entry + SETENTRY_KEY_OFF, key)
                    so.fill = so.fill + 1
                    so.used = so.used + 1
                    status = 1

                else:
                    status = 2

                done = True
                break

            if ek == key:
                status = 1
                done = True
                break

            if ek == SET_DUMMY_ADDR:
                if freeslot == NULL:
                    freeslot = entry

            elif load_i64(entry, SETENTRY_HASH_OFF) == h:
                eq: i32 = pure_key_equal_k(key_kind, ek, key)
                if eq == 1:
                    status = 1
                    done = True
                    break

                if eq < 0:
                    status = 0
                    done = True
                    break

            if probes == 0:
                break
            probes -= 1
            entry += SETENTRY_SIZE

        if not done:
            perturb >>= 5
            i = (i * 5 + 1 + perturb) & mask

    if not owned:
        mutex_unlock(s_obj)

    if status == 2:
        if unlikely(cpy.PySet_Add(s_obj, key) < 0):
            cpy.PyErr_Clear()
            return 0

        return 1

    return 1 if status == 1 else 0


# cpy: Objects/setobject.c:set_add_impl, Objects/setobject.c:PySet_Add
@mir_fn
def ll_set_add_pure(key_kind: i32, s_obj: ptr, key: ptr, tid: u64) -> i32:
    if unlikely(PyObj(s_obj).ob_type != SET_TYPE_ADDR):
        return 0
    if key_kind == KEY_STR:
        return set_add_dispatch(KEY_STR, s_obj, key, str_hash_fast(key), tid)
    if key_kind == KEY_INT:
        return set_add_dispatch(KEY_INT, s_obj, key, compact_int_hash_fast(key), tid)
    hbuf: ptr = stack_alloc(8)
    sbuf: ptr = stack_alloc(4)
    if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
        return 0
    return set_add_dispatch(KEY_ANY, s_obj, key, load_i64(hbuf), tid)


# cpy: Objects/setobject.c:set_add_entry
@mir_fn
def ll_set_add_pure_kh(key_kind: i32, s_obj: ptr, key: ptr, h: i64, tid: u64) -> i32:
    if unlikely(PyObj(s_obj).ob_type != SET_TYPE_ADDR):
        return 0
    return set_add_dispatch(key_kind, s_obj, key, h, tid)


# cpy: Objects/setobject.c:set_discard_entry
@mir_inline
def set_discard_dispatch(key_kind: i32, s_obj: ptr, key: ptr, h: i64, old_out: ptr, tid: u64) -> i32:
    so = PySet(s_obj)
    owned: bool_ = so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(s_obj, tid)
    if not owned:
        if unlikely(not mutex_trylock(s_obj)):
            return 0

    store_sr(old_out, STACKREF_NULL)
    hit_buf: ptr = stack_alloc(8)
    rc: i32 = set_probe_owned_kh(key_kind, s_obj, key, h, hit_buf)
    status: i32 = 1
    if rc == 1:
        hit: ptr = load_ptr(hit_buf)
        old_key: ptr = load_ptr(hit, SETENTRY_KEY_OFF)
        store_i64(hit, SETENTRY_HASH_OFF, -1)
        so.used = so.used - 1
        atomic_store_ptr_release(hit + SETENTRY_KEY_OFF, SET_DUMMY_ADDR)
        store_sr(old_out, sr_steal(old_key))

    elif rc < 0:
        status = 0

    if not owned:
        mutex_unlock(s_obj)
    return status


# cpy: Objects/setobject.c:set_discard_impl, Objects/setobject.c:set_discard_entry
@mir_fn
def ll_set_discard_pure(key_kind: i32, s_obj: ptr, key: ptr, old_out: ptr, tid: u64) -> i32:
    if unlikely(PyObj(s_obj).ob_type != SET_TYPE_ADDR):
        return 0
    if key_kind == KEY_STR:
        return set_discard_dispatch(KEY_STR, s_obj, key, str_hash_fast(key), old_out, tid)
    if key_kind == KEY_INT:
        return set_discard_dispatch(KEY_INT, s_obj, key, compact_int_hash_fast(key), old_out, tid)
    hbuf: ptr = stack_alloc(8)
    sbuf: ptr = stack_alloc(4)
    if unlikely(not pure_key_hash_any(key, hbuf, sbuf)):
        return 0
    return set_discard_dispatch(KEY_ANY, s_obj, key, load_i64(hbuf), old_out, tid)


# cpy: Objects/setobject.c:set_discard_entry
@mir_fn
def ll_set_discard_pure_kh(key_kind: i32, s_obj: ptr, key: ptr, h: i64, old_out: ptr, tid: u64) -> i32:
    if unlikely(PyObj(s_obj).ob_type != SET_TYPE_ADDR):
        return 0
    return set_discard_dispatch(key_kind, s_obj, key, h, old_out, tid)


# cpy: Objects/setobject.c:set_update_internal
@mir_inline
def _set_copy_pure_into(out: ptr, src: ptr, tid: u64) -> bool_:
    ss = PySet(src)
    n: i64 = ss.mask + 1
    tbl: ptr = ss.table
    i: i64 = 0
    while i < n:
        k: ptr = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            if not is_pure_key_elem(k) or set_add_owned_kh(
                    out, k, load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF), tid,
            ) == 0:
                return False
        i += 1
    return True


# cpy: Objects/setobject.c:set_or
@mir_inline
def _set_binop_or(a: ptr, b: ptr, need_a: bool_, need_b: bool_, a_frozen: bool_, tid: u64) -> ptr:
    sa = PySet(a)
    sb = PySet(b)
    if a_frozen and (sb.used == 0 or a == b):
        unlock_pair(need_a, a, need_b, b)
        incref(a, tid)
        return a

    if not need_a and not need_b:
        if sa.used == 0:
            out0: ptr = _new_anyset(b, a_frozen)
            if unlikely(out0 == NULL):
                cpy.PyErr_Clear()
            return out0

        if sb.used == 0 or a == b:
            out1: ptr = _new_anyset(a, a_frozen)
            if unlikely(out1 == NULL):
                cpy.PyErr_Clear()
            return out1

        small_p: ptr = a if sa.mask <= sb.mask else b
        big_o: ptr = b if small_p == a else a
        out: ptr = _new_anyset(big_o, a_frozen)
        if unlikely(out == NULL):
            cpy.PyErr_Clear()
            return NULL

        if not _set_copy_pure_into(out, small_p, tid):
            decref(out, tid)
            return NULL
        return out

    out_l: ptr = _new_anyset(NULL, a_frozen)
    if unlikely(out_l == NULL):
        cpy.PyErr_Clear()
        unlock_pair(need_a, a, need_b, b)
        return NULL

    if not _set_copy_pure_into(out_l, a, tid) or (a != b and not _set_copy_pure_into(out_l, b, tid)):
        unlock_pair(need_a, a, need_b, b)
        decref(out_l, tid)
        return NULL

    unlock_pair(need_a, a, need_b, b)
    return out_l


# cpy: Objects/setobject.c:set_and
@mir_inline
def _set_binop_and(a: ptr, b: ptr, need_a: bool_, need_b: bool_, a_frozen: bool_, tid: u64) -> ptr:
    sa = PySet(a)
    sb = PySet(b)
    small_p: ptr = a if sa.mask <= sb.mask else b
    big_p: ptr = b if small_p == a else a
    out: ptr = _new_anyset(NULL, a_frozen)
    if unlikely(out == NULL):
        cpy.PyErr_Clear()
        unlock_pair(need_a, a, need_b, b)
        return NULL

    small_s = PySet(small_p)
    if small_s.used == 0 or PySet(big_p).used == 0:
        unlock_pair(need_a, a, need_b, b)
        return out

    n: i64 = small_s.mask + 1
    tbl: ptr = small_s.table
    i: i64 = 0
    while i < n:
        k: ptr = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            if not is_pure_key_elem(k):
                unlock_pair(need_a, a, need_b, b)
                decref(out, tid)
                return NULL

            eh: i64 = load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
            found: i32 = set_probe_owned_kh(KEY_ANY, big_p, k, eh, NULL)
            if found < 0:
                unlock_pair(need_a, a, need_b, b)
                decref(out, tid)
                return NULL

            if found == 1 and set_add_owned_kh(out, k, eh, tid) == 0:
                unlock_pair(need_a, a, need_b, b)
                decref(out, tid)
                return NULL

        i += 1

    unlock_pair(need_a, a, need_b, b)
    return out


# cpy: Objects/setobject.c:set_sub, Objects/setobject.c:set_xor
@mir_inline
def _set_copy_diff_pure_into(out: ptr, src: ptr, other: ptr, tid: u64) -> bool_:
    ssrc = PySet(src)
    n: i64 = ssrc.mask + 1
    tbl: ptr = ssrc.table
    i: i64 = 0
    while i < n:
        k: ptr = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            if not is_pure_key_elem(k):
                return False

            eh: i64 = load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
            found: i32 = set_probe_owned_kh(KEY_ANY, other, k, eh, NULL)
            if found < 0:
                return False

            if found == 0 and set_add_owned_kh(out, k, eh, tid) == 0:
                return False

        i += 1
    return True


# cpy: Objects/setobject.c:set_sub
@mir_inline
def _set_binop_sub(a: ptr, b: ptr, need_a: bool_, need_b: bool_, a_frozen: bool_, tid: u64) -> ptr:
    sa = PySet(a)
    sb = PySet(b)
    if sa.used == 0 or a == b:
        unlock_pair(need_a, a, need_b, b)
        out_e: ptr = _new_anyset(NULL, a_frozen)
        if unlikely(out_e == NULL):
            cpy.PyErr_Clear()
        return out_e

    if a_frozen and sb.used == 0:
        unlock_pair(need_a, a, need_b, b)
        incref(a, tid)
        return a

    if not need_a and not need_b:
        if sb.used == 0:
            out_a: ptr = _new_anyset(a, a_frozen)
            if unlikely(out_a == NULL):
                cpy.PyErr_Clear()
            return out_a

        if sa.used > sb.used * 4:
            out: ptr = _new_anyset(a, a_frozen)
            if unlikely(out == NULL):
                cpy.PyErr_Clear()
                return NULL

            sout = PySet(out)
            hit_buf: ptr = stack_alloc(8)
            nb: i64 = sb.mask + 1
            btbl: ptr = sb.table
            i: i64 = 0
            while i < nb:
                k: ptr = load_ptr(btbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
                if k != NULL and k != SET_DUMMY_ADDR:
                    if not is_pure_key_elem(k):
                        decref(out, tid)
                        return NULL

                    found: i32 = set_probe_owned_kh(
                        KEY_ANY, out, k, load_i64(btbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF), hit_buf,
                    )
                    if found < 0:
                        decref(out, tid)
                        return NULL

                    if found == 1:
                        hit: ptr = load_ptr(hit_buf)
                        old_k: ptr = load_ptr(hit, SETENTRY_KEY_OFF)
                        store_i64(hit, SETENTRY_HASH_OFF, -1)
                        sout.used = sout.used - 1
                        atomic_store_ptr_release(hit + SETENTRY_KEY_OFF, SET_DUMMY_ADDR)
                        decref(old_k, tid)

                i += 1

            return out

    out2: ptr = _new_anyset(NULL, a_frozen)
    if unlikely(out2 == NULL):
        cpy.PyErr_Clear()
        unlock_pair(need_a, a, need_b, b)
        return NULL

    if sb.used == 0:
        if not _set_copy_pure_into(out2, a, tid):
            unlock_pair(need_a, a, need_b, b)
            decref(out2, tid)
            return NULL
        unlock_pair(need_a, a, need_b, b)
        return out2

    if not _set_copy_diff_pure_into(out2, a, b, tid):
        unlock_pair(need_a, a, need_b, b)
        decref(out2, tid)
        return NULL

    unlock_pair(need_a, a, need_b, b)
    return out2


# cpy: Objects/setobject.c:set_xor
@mir_inline
def _set_binop_xor(a: ptr, b: ptr, need_a: bool_, need_b: bool_, a_frozen: bool_, tid: u64) -> ptr:
    if a == b:
        unlock_pair(need_a, a, need_b, b)
        out_xe: ptr = _new_anyset(NULL, a_frozen)
        if unlikely(out_xe == NULL):
            cpy.PyErr_Clear()
        return out_xe

    out_x: ptr = _new_anyset(NULL, a_frozen)
    if unlikely(out_x == NULL):
        cpy.PyErr_Clear()
        unlock_pair(need_a, a, need_b, b)
        return NULL

    if not _set_copy_diff_pure_into(out_x, a, b, tid) or not _set_copy_diff_pure_into(out_x, b, a, tid):
        unlock_pair(need_a, a, need_b, b)
        decref(out_x, tid)
        return NULL

    unlock_pair(need_a, a, need_b, b)
    return out_x


# cpy: Objects/setobject.c:set_ior
@mir_inline
def _set_binop_ior(a: ptr, b: ptr, need_a: bool_, need_b: bool_, tid: u64) -> ptr:
    sa = PySet(a)
    sb = PySet(b)
    if sb.used == 0 or a == b:
        unlock_pair(need_a, a, need_b, b)
        incref(a, tid)
        return a

    # Empty target + >=5 source entries on thread-local sets: let CPython pre-size `a` once in
    # `set_update_internal` instead of triggering repeated 8 -> 32 -> 128 incremental resizes.
    if (
        sa.used == 0 and
        sb.used >= 5 and
        is_thread_local_obj(a, tid) and
        is_thread_local_obj(b, tid)
    ):
        unlock_pair(need_a, a, need_b, b)
        ior_empty: ptr = cpy.PyNumber_InPlaceOr(a, b)
        if unlikely(ior_empty == NULL):
            cpy.PyErr_Clear()
        return ior_empty

    # Validate pure keys in `b` and buffer up to 128 live slot indices so Pass 2 skips empty/dummy slots.
    n: i64 = sb.mask + 1
    tbl: ptr = sb.table
    live_idx: ptr = stack_alloc(512)
    live_cnt: i64 = 0
    i: i64 = 0
    while i < n:
        k: ptr = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            if not is_pure_key_elem(k):
                unlock_pair(need_a, a, need_b, b)
                return NULL
            if live_cnt < 128:
                store_u32(live_idx, live_cnt * 4, u32(i))
            live_cnt += 1
        i += 1

    if live_cnt <= 128:
        j_ior: i64 = 0
        while j_ior < live_cnt:
            slot_i: i64 = i64(load_u32(live_idx, j_ior * 4))
            k = load_ptr(tbl, slot_i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if unlikely(k in (NULL, SET_DUMMY_ADDR)):
                j_ior += 1
                continue

            eh_ior: i64 = load_i64(tbl, slot_i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
            arc: i32 = set_add_noresize_kh(a, k, eh_ior, tid)
            if unlikely(arc == 0):
                unlock_pair(need_a, a, need_b, b)
                return NULL

            if unlikely(arc == 2):
                if not need_a:
                    if unlikely(cpy.PySet_Add(a, k) < 0):
                        cpy.PyErr_Clear()
                        unlock_pair(need_a, a, need_b, b)
                        return NULL
                else:
                    both_local: bool_ = is_thread_local_obj(a, tid) and is_thread_local_obj(b, tid)
                    unlock_pair(need_a, a, need_b, b)
                    if not both_local:
                        ior_fb0: ptr = cpy.PyNumber_InPlaceOr(a, b)
                        if unlikely(ior_fb0 == NULL):
                            cpy.PyErr_Clear()
                        return ior_fb0

                    if unlikely(cpy.PySet_Add(a, k) < 0):
                        cpy.PyErr_Clear()
                        return NULL

                    if need_a and unlikely(not mutex_trylock(a)):
                        ior_fb: ptr = cpy.PyNumber_InPlaceOr(a, b)
                        if unlikely(ior_fb == NULL):
                            cpy.PyErr_Clear()
                        return ior_fb

                    if need_b and unlikely(not mutex_trylock(b)):
                        if need_a:
                            mutex_unlock(a)
                        ior_fb2: ptr = cpy.PyNumber_InPlaceOr(a, b)
                        if unlikely(ior_fb2 == NULL):
                            cpy.PyErr_Clear()
                        return ior_fb2

                    if unlikely(sb.table != tbl or sb.mask + 1 != n):
                        unlock_pair(need_a, a, need_b, b)
                        ior_fb3: ptr = cpy.PyNumber_InPlaceOr(a, b)
                        if unlikely(ior_fb3 == NULL):
                            cpy.PyErr_Clear()
                        return ior_fb3

            j_ior += 1

        unlock_pair(need_a, a, need_b, b)
        incref(a, tid)
        return a

    # Large `b` (>128 live entries): scan `b.table` directly; fall back to `PyNumber_InPlaceOr` on resize.
    i = 0
    while i < n:
        k = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            eh_ior2: i64 = load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
            arc2: i32 = set_add_noresize_kh(a, k, eh_ior2, tid)
            if unlikely(arc2 == 0):
                unlock_pair(need_a, a, need_b, b)
                return NULL

            if unlikely(arc2 == 2):
                if not need_a:
                    if unlikely(cpy.PySet_Add(a, k) < 0):
                        cpy.PyErr_Clear()
                        unlock_pair(need_a, a, need_b, b)
                        return NULL
                else:
                    unlock_pair(need_a, a, need_b, b)
                    ior_res: ptr = cpy.PyNumber_InPlaceOr(a, b)
                    if unlikely(ior_res == NULL):
                        cpy.PyErr_Clear()
                    return ior_res

        i += 1

    unlock_pair(need_a, a, need_b, b)
    incref(a, tid)
    return a


# cpy: Objects/setobject.c:set_iand
@mir_inline
def _set_binop_iand(a: ptr, b: ptr, need_a: bool_, need_b: bool_, tid: u64) -> ptr:
    sa = PySet(a)
    if sa.used == 0 or a == b:
        unlock_pair(need_a, a, need_b, b)
        incref(a, tid)
        return a

    n: i64 = sa.mask + 1
    tbl: ptr = sa.table
    i: i64 = 0
    while i < n:
        k: ptr = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            if (
                not is_nofin_pure(k) or
                set_probe_owned_kh(KEY_ANY, b, k, load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF), NULL) < 0
            ):
                unlock_pair(need_a, a, need_b, b)
                return NULL

        i += 1

    i = 0
    while i < n:
        k = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            if set_probe_owned_kh(KEY_ANY, b, k, load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF), NULL) == 0:
                store_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF, -1)
                sa.used = sa.used - 1
                atomic_store_ptr_release(tbl + i * SETENTRY_SIZE + SETENTRY_KEY_OFF, SET_DUMMY_ADDR)
                decref(k, tid)

        i += 1

    unlock_pair(need_a, a, need_b, b)
    incref(a, tid)
    return a


# cpy: Objects/setobject.c:set_isub
@mir_inline
def _set_binop_isub(a: ptr, b: ptr, need_a: bool_, need_b: bool_, tid: u64) -> ptr:
    sa = PySet(a)
    sb = PySet(b)
    if sa.used == 0 or sb.used == 0:
        unlock_pair(need_a, a, need_b, b)
        incref(a, tid)
        return a

    if a == b:
        if not set_all_nofin_pure(a):
            unlock_pair(need_a, a, need_b, b)
            return NULL
        if need_a:
            a_local: bool_ = is_thread_local_obj(a, tid)
            unlock_pair(need_a, a, need_b, b)
            if not a_local:
                return NULL
            cpy.PySet_Clear(a)
            incref(a, tid)
            return a
        cpy.PySet_Clear(a)
        incref(a, tid)
        return a

    n: i64 = sb.mask + 1
    tbl: ptr = sb.table
    hit_buf: ptr = stack_alloc(8)
    i: i64 = 0
    while i < n:
        k: ptr = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            if not is_pure_key_elem(k):
                unlock_pair(need_a, a, need_b, b)
                return NULL

            found: i32 = set_probe_owned_kh(
                KEY_ANY, a, k, load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF), hit_buf,
            )
            if found < 0:
                unlock_pair(need_a, a, need_b, b)
                return NULL

            if found == 1 and not is_nofin_pure(load_ptr(load_ptr(hit_buf), SETENTRY_KEY_OFF)):
                unlock_pair(need_a, a, need_b, b)
                return NULL

        i += 1

    i = 0
    while i < n:
        k = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            if set_probe_owned_kh(
                    KEY_ANY, a, k, load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF), hit_buf,
            ) == 1:
                hit: ptr = load_ptr(hit_buf)
                old_k: ptr = load_ptr(hit, SETENTRY_KEY_OFF)
                store_i64(hit, SETENTRY_HASH_OFF, -1)
                sa.used = sa.used - 1
                atomic_store_ptr_release(hit + SETENTRY_KEY_OFF, SET_DUMMY_ADDR)
                decref(old_k, tid)

        i += 1

    unlock_pair(need_a, a, need_b, b)
    incref(a, tid)
    return a


# cpy: Objects/setobject.c:set_ixor
@mir_inline
def _set_binop_ixor(a: ptr, b: ptr, need_a: bool_, need_b: bool_, tid: u64) -> ptr:
    sa = PySet(a)
    sb = PySet(b)
    if sb.used == 0:
        unlock_pair(need_a, a, need_b, b)
        incref(a, tid)
        return a

    if a == b:
        if not set_all_nofin_pure(a):
            unlock_pair(need_a, a, need_b, b)
            return NULL
        if not need_a:
            cpy.PySet_Clear(a)
            incref(a, tid)
            return a

        na: i64 = sa.mask + 1
        atbl: ptr = sa.table
        ia: i64 = 0
        while ia < na:
            ka: ptr = load_ptr(atbl, ia * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if ka != NULL and ka != SET_DUMMY_ADDR:
                store_i64(atbl, ia * SETENTRY_SIZE + SETENTRY_HASH_OFF, -1)
                sa.used = sa.used - 1
                atomic_store_ptr_release(atbl + ia * SETENTRY_SIZE + SETENTRY_KEY_OFF, SET_DUMMY_ADDR)
                decref(ka, tid)
            ia += 1
        unlock_pair(need_a, a, need_b, b)
        incref(a, tid)
        return a

    # Pass 1: validate all keys in `b` (and matching keys in `a` to be removed) before any mutation.
    n: i64 = sb.mask + 1
    tbl: ptr = sb.table
    hit_buf: ptr = stack_alloc(8)
    to_add: i64 = 0
    i: i64 = 0
    while i < n:
        k: ptr = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            if not is_pure_key_elem(k):
                unlock_pair(need_a, a, need_b, b)
                return NULL

            eh: i64 = load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
            found: i32 = set_probe_owned_kh(KEY_ANY, a, k, eh, hit_buf)
            if found < 0:
                unlock_pair(need_a, a, need_b, b)
                return NULL

            if found == 1:
                if not is_nofin_pure(load_ptr(load_ptr(hit_buf), SETENTRY_KEY_OFF)):
                    unlock_pair(need_a, a, need_b, b)
                    return NULL
            else:
                to_add += 1
        i += 1

    if need_a and to_add > 0 and (u64(sa.fill) + u64(to_add)) * u64(5) >= u64(sa.mask) * u64(3):
        unlock_pair(need_a, a, need_b, b)
        return NULL

    # Pass 2: toggle every key in `b` in-place on `a`.
    i = 0
    while i < n:
        k = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            eh2: i64 = load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
            found2: i32 = set_probe_owned_kh(KEY_ANY, a, k, eh2, hit_buf)
            if found2 == 1:
                hit: ptr = load_ptr(hit_buf)
                old_k: ptr = load_ptr(hit, SETENTRY_KEY_OFF)
                store_i64(hit, SETENTRY_HASH_OFF, -1)
                sa.used = sa.used - 1
                atomic_store_ptr_release(hit + SETENTRY_KEY_OFF, SET_DUMMY_ADDR)
                decref(old_k, tid)
            else:
                arc: i32 = set_add_noresize_kh(a, k, eh2, tid)
                if unlikely(arc == 2):
                    if unlikely(cpy.PySet_Add(a, k) < 0):
                        cpy.PyErr_Clear()
                        unlock_pair(need_a, a, need_b, b)
                        return NULL
        i += 1

    unlock_pair(need_a, a, need_b, b)
    incref(a, tid)
    return a


# cpy: Objects/setobject.c:set_or, Objects/setobject.c:set_and, Objects/setobject.c:set_sub
# cpy: Objects/setobject.c:set_xor, Objects/setobject.c:set_ior, Objects/setobject.c:set_iand
# cpy: Objects/setobject.c:set_isub, Objects/setobject.c:set_ixor
@mir_fn
def ll_set_binop_pure(kind: i32, a: ptr, b: ptr, tid: u64) -> ptr:
    sa = PySet(a)
    sb = PySet(b)
    sa_tp: ptr = sa.ob_type
    sb_tp: ptr = sb.ob_type
    a_frozen: bool_ = sa_tp == FROZENSET_TYPE_ADDR
    if kind >= 4:
        if unlikely(sa_tp != SET_TYPE_ADDR or (sb_tp != SET_TYPE_ADDR and sb_tp != FROZENSET_TYPE_ADDR)):
            return NULL
    else:
        if unlikely(
            (sa_tp != SET_TYPE_ADDR and not a_frozen) or
            (sb_tp != SET_TYPE_ADDR and sb_tp != FROZENSET_TYPE_ADDR),
        ):
            return NULL

    need_a: bool_ = (not a_frozen) and not (
        sa.ob_tid == tid and (sa.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(a, tid)
    )
    need_b: bool_ = sb_tp == SET_TYPE_ADDR and a != b and not (
        sb.ob_tid == tid and (sb.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(b, tid)
    )
    if need_a:
        if unlikely(not mutex_trylock(a)):
            return NULL
    if need_b:
        if unlikely(not mutex_trylock(b)):
            if need_a:
                mutex_unlock(a)
            return NULL

    if kind == 0:
        return _set_binop_or(a, b, need_a, need_b, a_frozen, tid)
    if kind == 1:
        return _set_binop_and(a, b, need_a, need_b, a_frozen, tid)
    if kind == 2:
        return _set_binop_sub(a, b, need_a, need_b, a_frozen, tid)
    if kind == 3:
        return _set_binop_xor(a, b, need_a, need_b, a_frozen, tid)
    if kind == 4:
        return _set_binop_ior(a, b, need_a, need_b, tid)
    if kind == 5:
        return _set_binop_iand(a, b, need_a, need_b, tid)
    if kind == 6:
        return _set_binop_isub(a, b, need_a, need_b, tid)
    if kind == 7:
        return _set_binop_ixor(a, b, need_a, need_b, tid)

    unlock_pair(need_a, a, need_b, b)
    return NULL


# cpy: Include/cpython/pylock.h:PyMutex_Unlock
@mir_inline
def _unlock_three(n0: bool_, p0: ptr, n1: bool_, p1: ptr, n2: bool_, p2: ptr) -> None:
    if n2:
        mutex_unlock(p2)
    if n1:
        mutex_unlock(p1)
    if n0:
        mutex_unlock(p0)


# cpy: Objects/setobject.c:set_ior, Objects/setobject.c:set_difference_untracked
@mir_fn
def ll_set_ior_sub(dst: ptr, a: ptr, b: ptr, tid: u64) -> ptr:
    """Fused zero-allocation `dst |= a - b` for exact `set`/`frozenset` pure keys; returns `dst` or NULL on deopt."""

    sd = PySet(dst)
    sa = PySet(a)
    sb = PySet(b)
    sa_tp: ptr = sa.ob_type
    sb_tp: ptr = sb.ob_type
    if unlikely(
        sd.ob_type != SET_TYPE_ADDR or
        (sa_tp != SET_TYPE_ADDR and sa_tp != FROZENSET_TYPE_ADDR) or
        (sb_tp != SET_TYPE_ADDR and sb_tp != FROZENSET_TYPE_ADDR),
    ):
        return NULL

    if a == b or dst == a:
        incref(dst, tid)
        return dst

    need_d: bool_ = not (
        sd.ob_tid == tid and (sd.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(dst, tid)
    )
    need_a: bool_ = sa_tp == SET_TYPE_ADDR and not (
        sa.ob_tid == tid and (sa.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(a, tid)
    )
    need_b: bool_ = sb_tp == SET_TYPE_ADDR and (b != dst) and not (
        sb.ob_tid == tid and (sb.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(b, tid)
    )

    # Lock distinct needed sets in ascending pointer order to avoid deadlock/livelock.
    p0: ptr = dst
    n0: bool_ = need_d
    p1: ptr = a
    n1: bool_ = need_a
    p2: ptr = b
    n2: bool_ = need_b
    if u64(p0) > u64(p1):
        tp_s: ptr = p0
        tn_s: bool_ = n0
        p0 = p1
        n0 = n1
        p1 = tp_s
        n1 = tn_s
    if u64(p1) > u64(p2):
        tp_s = p1
        tn_s = n1
        p1 = p2
        n1 = n2
        p2 = tp_s
        n2 = tn_s
    if u64(p0) > u64(p1):
        tp_s = p0
        tn_s = n0
        p0 = p1
        n0 = n1
        p1 = tp_s
        n1 = tn_s

    if n0:
        if unlikely(not mutex_trylock(p0)):
            return NULL
    if n1:
        if unlikely(not mutex_trylock(p1)):
            if n0:
                mutex_unlock(p0)
            return NULL
    if n2:
        if unlikely(not mutex_trylock(p2)):
            if n1:
                mutex_unlock(p1)
            if n0:
                mutex_unlock(p0)
            return NULL

    if sa.used == 0:
        _unlock_three(n0, p0, n1, p1, n2, p2)
        incref(dst, tid)
        return dst

    # Phase 1: validate all keys in `a` (zero mutation to `dst`), probe `b` and `dst` ONCE, and buffer up to 128
    # genuinely-new slot indices so Phase 2 never re-probes `b` or re-scans empty slots of `a`.
    na: i64 = sa.mask + 1
    atbl: ptr = sa.table
    new_idx: ptr = stack_alloc(512)
    to_add: i64 = 0
    b_skip: bool_ = (sb.used == 0) or (dst == b)
    i: i64 = 0
    while i < na:
        k: ptr = load_ptr(atbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            if not is_pure_key_elem(k):
                _unlock_three(n0, p0, n1, p1, n2, p2)
                return NULL
            eh: i64 = load_i64(atbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
            in_b: i32 = 0 if b_skip else set_probe_owned_kh(KEY_ANY, b, k, eh, NULL)
            if in_b < 0:
                _unlock_three(n0, p0, n1, p1, n2, p2)
                return NULL
            if in_b == 0:
                in_d: i32 = set_probe_owned_kh(KEY_ANY, dst, k, eh, NULL)
                if in_d < 0:
                    _unlock_three(n0, p0, n1, p1, n2, p2)
                    return NULL
                if in_d == 0:
                    if to_add < 128:
                        store_u32(new_idx, to_add * 4, u32(i))
                    to_add += 1
        i += 1

    if to_add == 0:
        _unlock_three(n0, p0, n1, p1, n2, p2)
        incref(dst, tid)
        return dst

    # Phase 2: insert ONLY genuinely new elements of `a - b` into `dst`.
    will_resize: bool_ = need_d and (u64(sd.fill) + u64(to_add)) * 5 >= u64(sd.mask) * 3
    if will_resize and not (is_thread_local_obj(dst, tid) and is_thread_local_obj(a, tid)):
        _unlock_three(n0, p0, n1, p1, n2, p2)
        diff_fb: ptr = cpy.PyNumber_Subtract(a, b)
        if unlikely(diff_fb == NULL):
            cpy.PyErr_Clear()
            return NULL
        ior_sub_fb: ptr = cpy.PyNumber_InPlaceOr(dst, diff_fb)
        decref(diff_fb, tid)
        if unlikely(ior_sub_fb == NULL):
            cpy.PyErr_Clear()
        return ior_sub_fb

    if to_add <= 128:
        j_sub: i64 = 0
        while j_sub < to_add:
            si_sub: i64 = i64(load_u32(new_idx, j_sub * 4))
            k = load_ptr(atbl, si_sub * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if unlikely(k in (NULL, SET_DUMMY_ADDR)):
                j_sub += 1
                continue
            eh = load_i64(atbl, si_sub * SETENTRY_SIZE + SETENTRY_HASH_OFF)
            arc_sub: i32 = set_add_noresize_kh(dst, k, eh, tid)
            if unlikely(arc_sub == 0):
                _unlock_three(n0, p0, n1, p1, n2, p2)
                return NULL
            if unlikely(arc_sub == 2):
                if not need_d:
                    if unlikely(cpy.PySet_Add(dst, k) < 0):
                        cpy.PyErr_Clear()
                        _unlock_three(n0, p0, n1, p1, n2, p2)
                        return NULL
                else:
                    # Unlock, grow `dst` once via `PySet_Add`, then re-lock and continue directly.
                    _unlock_three(n0, p0, n1, p1, n2, p2)
                    if unlikely(cpy.PySet_Add(dst, k) < 0):
                        cpy.PyErr_Clear()
                        return NULL
                    if n0 and unlikely(not mutex_trylock(p0)):
                        return NULL
                    if n1 and unlikely(not mutex_trylock(p1)):
                        if n0:
                            mutex_unlock(p0)
                        return NULL
                    if n2 and unlikely(not mutex_trylock(p2)):
                        if n1:
                            mutex_unlock(p1)
                        if n0:
                            mutex_unlock(p0)
                        return NULL
                    if unlikely(sa.table != atbl or sa.mask + 1 != na):
                        _unlock_three(n0, p0, n1, p1, n2, p2)
                        return NULL
            j_sub += 1

        _unlock_three(n0, p0, n1, p1, n2, p2)
        incref(dst, tid)
        return dst

    if not will_resize:
        i = 0
        while i < na:
            k = load_ptr(atbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
            if k != NULL and k != SET_DUMMY_ADDR:
                eh = load_i64(atbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
                if b_skip or set_probe_owned_kh(KEY_ANY, b, k, eh, NULL) == 0:
                    if set_add_owned_kh(dst, k, eh, tid) == 0:
                        _unlock_three(n0, p0, n1, p1, n2, p2)
                        return NULL
            i += 1

        _unlock_three(n0, p0, n1, p1, n2, p2)
        incref(dst, tid)
        return dst

    # Large resize (>128 new items): unlock and grow via `PySet_Add` (all 3 sets must be thread-local).
    all_local: bool_ = is_thread_local_obj(dst, tid) and is_thread_local_obj(a, tid) and is_thread_local_obj(b, tid)
    _unlock_three(n0, p0, n1, p1, n2, p2)
    if not all_local:
        return NULL

    i = 0
    while i < na:
        k = load_ptr(atbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            eh = load_i64(atbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
            if b_skip or set_probe_owned_kh(KEY_ANY, b, k, eh, NULL) == 0:
                if unlikely(cpy.PySet_Add(dst, k) < 0):
                    cpy.PyErr_Clear()
                    return NULL
        i += 1

    incref(dst, tid)
    return dst


# cpy: Objects/setobject.c:set_intersection
@mir_fn
def ll_set_and_len(a: ptr, b: ptr, tid: u64) -> i64:
    """Fused zero-allocation `len(a & b)` for exact `set`/`frozenset` pure keys; returns count >= 0 or -1 on deopt."""

    sa = PySet(a)
    sb = PySet(b)
    sa_tp: ptr = sa.ob_type
    sb_tp: ptr = sb.ob_type
    if unlikely(
        (sa_tp != SET_TYPE_ADDR and sa_tp != FROZENSET_TYPE_ADDR) or
        (sb_tp != SET_TYPE_ADDR and sb_tp != FROZENSET_TYPE_ADDR),
    ):
        return -1

    need_a: bool_ = (
        sa_tp == SET_TYPE_ADDR and
        not (
            sa.ob_tid == tid and
            (sa.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(a, tid)
        )
    )
    need_b: bool_ = (
        sb_tp == SET_TYPE_ADDR and
        a != b and
        not (
            sb.ob_tid == tid and
            (sb.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(b, tid)
        )
    )
    if need_a:
        if unlikely(not mutex_trylock(a)):
            return -1
    if need_b:
        if unlikely(not mutex_trylock(b)):
            if need_a:
                mutex_unlock(a)
            return -1

    if a == b:
        cnt_eq: i64 = sa.used
        unlock_pair(need_a, a, need_b, b)
        return cnt_eq

    if sa.used == 0 or sb.used == 0:
        unlock_pair(need_a, a, need_b, b)
        return 0

    small_p: ptr = a if sa.mask <= sb.mask else b
    big_p: ptr = b if small_p == a else a
    small_s = PySet(small_p)
    n: i64 = small_s.mask + 1
    tbl: ptr = small_s.table
    cnt: i64 = 0
    i: i64 = 0
    while i < n:
        k: ptr = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            if not is_pure_key_elem(k):
                unlock_pair(need_a, a, need_b, b)
                return -1
            eh: i64 = load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF)
            found: i32 = set_probe_owned_kh(KEY_ANY, big_p, k, eh, NULL)
            if found < 0:
                unlock_pair(need_a, a, need_b, b)
                return -1
            if found == 1:
                cnt += 1
        i += 1

    unlock_pair(need_a, a, need_b, b)
    return cnt


# cpy: Objects/setobject.c:setiter_iternext
@mir_inline
def set_iter_step_inline(
        set_obj: ptr,
        pos_ptr: ptr,
        used_ptr: ptr,
        rem_ptr: ptr,
        next_slot: ptr,
        tid: u64,
) -> i32:
    """
    Inline free-threaded step for `VirtualSetIter` on mutable `set` (`1`=hit, `0`=exhausted, `-1`=deopt).
    Lock-free when uniquely owned; inline `mutex_trylock`/`mutex_unlock` otherwise (zero stub-call overhead).
    """

    so = PySet(set_obj)
    locked: bool_ = False
    if not (so.ob_tid == tid and (so.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(set_obj, tid)):
        if unlikely(not mutex_trylock(set_obj)):
            return -1
        locked = True

    start_used: i64 = load_i64(used_ptr)
    if unlikely(so.used != start_used):
        if locked:
            mutex_unlock(set_obj)
        return -1

    if start_used == 0:
        store_i64(pos_ptr, -1)
        store_i64(rem_ptr, 0)
        if locked:
            mutex_unlock(set_obj)
        return 0

    mask: i64 = so.mask
    tbl: ptr = so.table
    pos: i64 = load_i64(pos_ptr)
    rem: i64 = load_i64(rem_ptr)
    while u64(pos) <= u64(mask):
        k: ptr = load_ptr(tbl, pos * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            store_i64(pos_ptr, pos + 1)
            store_i64(rem_ptr, rem - 1)
            store_sr(next_slot, sr_new(k, tid))
            if locked:
                mutex_unlock(set_obj)
            return 1
        pos += 1

    store_i64(pos_ptr, -1)
    store_i64(rem_ptr, 0)
    if locked:
        mutex_unlock(set_obj)
    return 0


# cpy: Objects/setobject.c:setiter_iternext
@mir_fn
def ll_set_iter_step(
        set_obj: ptr,
        pos_ptr: ptr,
        used_ptr: ptr,
        rem_ptr: ptr,
        next_slot: ptr,
        tid: u64,
) -> i32:
    """Free-threaded locked step for `VirtualSetIter` on mutable `set` (`1`=hit, `0`=exhausted, `-1`=deopt)."""

    if unlikely(not mutex_trylock(set_obj)):
        return -1

    so = PySet(set_obj)
    start_used: i64 = load_i64(used_ptr)
    if unlikely(so.used != start_used):
        mutex_unlock(set_obj)
        return -1

    if start_used == 0:
        store_i64(pos_ptr, -1)
        store_i64(rem_ptr, 0)
        mutex_unlock(set_obj)
        return 0

    mask: i64 = so.mask
    tbl: ptr = so.table
    pos: i64 = load_i64(pos_ptr)
    rem: i64 = load_i64(rem_ptr)
    while u64(pos) <= u64(mask):
        k: ptr = load_ptr(tbl, pos * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            store_i64(pos_ptr, pos + 1)
            store_i64(rem_ptr, rem - 1)
            store_sr(next_slot, sr_new(k, tid))
            mutex_unlock(set_obj)
            return 1
        pos += 1

    store_i64(pos_ptr, -1)
    store_i64(rem_ptr, 0)
    mutex_unlock(set_obj)
    return 0


# cpy: Objects/setobject.c:set_isdisjoint_impl
@mir_fn
def ll_set_isdisjoint_pure(a: ptr, b: ptr, tid: u64) -> i32:
    sa = PySet(a)
    sb = PySet(b)
    ta: ptr = sa.ob_type
    tb: ptr = sb.ob_type
    a_set: bool_ = ta == SET_TYPE_ADDR
    b_set: bool_ = tb == SET_TYPE_ADDR
    if unlikely((not a_set and ta != FROZENSET_TYPE_ADDR) or (not b_set and tb != FROZENSET_TYPE_ADDR)):
        return -1
    need_a: bool_ = a_set and not (
        sa.ob_tid == tid and (sa.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(a, tid)
    )
    need_b: bool_ = b_set and a != b and not (
        sb.ob_tid == tid and (sb.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(b, tid)
    )
    if need_a:
        if unlikely(not mutex_trylock(a)):
            return -1
    if need_b:
        if unlikely(not mutex_trylock(b)):
            if need_a:
                mutex_unlock(a)
            return -1
    if sa.used == 0 or sb.used == 0:
        unlock_pair(need_a, a, need_b, b)
        return 1
    if a == b:
        unlock_pair(need_a, a, need_b, b)
        return 0
    small_p: ptr = a if sa.mask <= sb.mask else b
    big_p: ptr = b if small_p == a else a
    small_s = PySet(small_p)
    n: i64 = small_s.mask + 1
    tbl: ptr = small_s.table
    i: i64 = 0
    while i < n:
        k: ptr = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            if not is_pure_key_elem(k):
                unlock_pair(need_a, a, need_b, b)
                return -1
            found: i32 = set_probe_owned_kh(
                KEY_ANY, big_p, k, load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF), NULL,
            )
            if found < 0:
                unlock_pair(need_a, a, need_b, b)
                return -1
            if found == 1:
                unlock_pair(need_a, a, need_b, b)
                return 0

        i += 1

    unlock_pair(need_a, a, need_b, b)
    return 1


# cpy: Objects/setobject.c:set_issubset, Objects/setobject.c:set_richcompare
@mir_fn
def ll_set_compare_pure(cond: i32, a: ptr, b: ptr, tid: u64) -> i32:
    """
    Pure-key `set`/`frozenset` comparison:
    `cond`: `0=le` (`<=` / `issubset`), `1=lt` (`<`), `2=eq` (`==`), `3=ne` (`!=`).
    Returns `1` (True), `0` (False), or `-1` (deopt to CPython).
    """

    sa = PySet(a)
    sb = PySet(b)
    ta: ptr = sa.ob_type
    tb: ptr = sb.ob_type
    a_set: bool_ = ta == SET_TYPE_ADDR
    b_set: bool_ = tb == SET_TYPE_ADDR
    if unlikely((not a_set and ta != FROZENSET_TYPE_ADDR) or (not b_set and tb != FROZENSET_TYPE_ADDR)):
        return -1

    need_a: bool_ = a_set and not (
        sa.ob_tid == tid and (sa.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(a, tid)
    )
    need_b: bool_ = b_set and a != b and not (
        sb.ob_tid == tid and (sb.ob_gc_bits & GC_BITS_SHARED) == 0 and is_unique_unlocked(b, tid)
    )
    if need_a:
        if unlikely(not mutex_trylock(a)):
            return -1
    if need_b:
        if unlikely(not mutex_trylock(b)):
            if need_a:
                mutex_unlock(a)
            return -1

    ua: i64 = sa.used
    ub: i64 = sb.used
    if cond == 0:
        if ua > ub:
            unlock_pair(need_a, a, need_b, b)
            return 0
        if ua == 0 or a == b:
            unlock_pair(need_a, a, need_b, b)
            return 1
    elif cond == 1:
        if ua >= ub or a == b:
            unlock_pair(need_a, a, need_b, b)
            return 0
        if ua == 0:
            unlock_pair(need_a, a, need_b, b)
            return 1
    else:
        if ua != ub:
            unlock_pair(need_a, a, need_b, b)
            return 1 if cond == 3 else 0
        if ua == 0 or a == b:
            unlock_pair(need_a, a, need_b, b)
            return 0 if cond == 3 else 1

    # For `eq`/`ne`, both sets have identical `used`: walk whichever table has fewer slots (`mask`).
    src_p: ptr = a
    dst_p: ptr = b
    if cond >= 2 and sb.mask < sa.mask:
        src_p = b
        dst_p = a
    ssrc = PySet(src_p)
    n: i64 = ssrc.mask + 1
    tbl: ptr = ssrc.table
    i: i64 = 0
    while i < n:
        k: ptr = load_ptr(tbl, i * SETENTRY_SIZE + SETENTRY_KEY_OFF)
        if k != NULL and k != SET_DUMMY_ADDR:
            if not is_pure_key_elem(k):
                unlock_pair(need_a, a, need_b, b)
                return -1
            found: i32 = set_probe_owned_kh(
                KEY_ANY, dst_p, k, load_i64(tbl, i * SETENTRY_SIZE + SETENTRY_HASH_OFF), NULL,
            )
            if found < 0:
                unlock_pair(need_a, a, need_b, b)
                return -1
            if found == 0:
                unlock_pair(need_a, a, need_b, b)
                return 1 if cond == 3 else 0

        i += 1

    unlock_pair(need_a, a, need_b, b)
    return 0 if cond == 3 else 1


##
# Registration


def register(reg: StubRegistry) -> None:
    reg.register('ll_set_iter_step', ll_set_iter_step)
    reg.register('ll_set_probe_pure', ll_set_probe_pure)
    reg.register('ll_contains_set_int', ll_contains_set_int)
    reg.register('ll_set_add_int', ll_set_add_int)
    reg.register('ll_set_discard_int', ll_set_discard_int)
    reg.register('ll_set_ior_sub', ll_set_ior_sub)
    reg.register('ll_set_and_len', ll_set_and_len)

    for suf, kk in (('', KEY_ANY), ('_str', KEY_STR), ('_int', KEY_INT)):
        reg.register(f'll_set_add_pure{suf}', ll_set_add_pure, spec={'key_kind': kk})
        reg.register(f'll_set_discard_pure{suf}', ll_set_discard_pure, spec={'key_kind': kk})

    for suf, kk in (('_str', KEY_STR), ('_int', KEY_INT)):
        reg.register(f'll_set_probe_pure{suf}', ll_set_probe_pure_typed, spec={'key_kind': kk})

    for suf, kk in (('_str_kh', KEY_STR), ('_int_kh', KEY_INT)):
        reg.register(f'll_set_probe_pure{suf}', ll_set_probe_pure_kh, spec={'key_kind': kk})
        reg.register(f'll_set_add_pure{suf}', ll_set_add_pure_kh, spec={'key_kind': kk})
        reg.register(f'll_set_discard_pure{suf}', ll_set_discard_pure_kh, spec={'key_kind': kk})

    for op_name, kind in (
            ('or', 0),
            ('and', 1),
            ('sub', 2),
            ('xor', 3),
            ('ior', 4),
            ('iand', 5),
            ('isub', 6),
            ('ixor', 7),
    ):
        reg.register(f'll_set_binop_{op_name}', ll_set_binop_pure, spec={'kind': kind})

    reg.register('ll_set_isdisjoint_pure', ll_set_isdisjoint_pure)

    for cmp_name, cmp_cond in (('le', 0), ('lt', 1), ('eq', 2), ('ne', 3)):
        reg.register(f'll_set_compare_{cmp_name}', ll_set_compare_pure, spec={'cond': cmp_cond})
