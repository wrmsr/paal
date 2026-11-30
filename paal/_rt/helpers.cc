#include <cerrno>
#include <iterator>
#include <new>
#include <unordered_map>
#include <unordered_set>
#include <vector>
#include <unistd.h>

#include "helpers.hh"
#include "python.hh"
#include "rt.hh"

#include "internal/pycore_call.h"              // _PY_FASTCALL_SMALL_STACK
#include "internal/pycore_ceval.h"             // _PyObjectArray_*
#include "internal/pycore_critical_section.h"  // Py_BEGIN_CRITICAL_SECTION2 (global watch fill)
#include "internal/pycore_dict.h"              // DK_UNICODE_ENTRIES (global watch fill)
#include "internal/pycore_list.h"              // _PyList_AppendTakeRef (paal_call_c)
#include "internal/pycore_lock.h"              // PyMutex_LockFast / PyMutex_LockFlags
#include "internal/pycore_stackref.h"          // _PyStackRef and its ops
#include "internal/pycore_tuple.h"             // _PyTuple_ITEMS (paal_call_function_ex)
#include "internal/pycore_typeobject.h"        // _PyType_Lookup / _PyType_LookupRef
#include "internal/pycore_unicodeobject.h"     // _PyUnicode_Equal


static uint64_t
paal_helper_return_42()
{
    return 42;
}


static void
paal_helper_incref(PyObject *obj)
{
    Py_INCREF(obj);
}


static void
paal_helper_decref(PyObject *obj)
{
    Py_DECREF(obj);
}


static PyObject *
paal_helper_binary_add(PyThreadState *tstate, PyObject *lhs, PyObject *rhs)
{
    (void)tstate;
    return PyNumber_Add(lhs, rhs);
}


static PyObject *
paal_helper_load_fast_newref(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t index)
{
    (void)tstate;

    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (index >= static_cast<uint32_t>(code->co_nlocalsplus)) {
        PyErr_SetString(PyExc_IndexError, "local index is out of range");
        return nullptr;
    }

    _PyStackRef ref = _PyFrame_GetLocalsArray(frame)[index];
    if (PyStackRef_IsNull(ref)) {
        PyErr_SetString(PyExc_UnboundLocalError, "local is unbound");
        return nullptr;
    }

    PyObject *obj = PyStackRef_AsPyObjectBorrow(ref);
    return Py_NewRef(obj);
}


static PyObject *
paal_helper_load_const_newref(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t index)
{
    (void)tstate;

    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (index >= static_cast<uint32_t>(PyTuple_GET_SIZE(code->co_consts))) {
        PyErr_SetString(PyExc_IndexError, "const index is out of range");
        return nullptr;
    }

    PyObject *obj = PyTuple_GET_ITEM(code->co_consts, index);
    return Py_NewRef(obj);
}


static PyObject *
paal_helper_code_state_matches_frame(PyThreadState *tstate, _PyInterpreterFrame *frame, void *code_state_ptr)
{
    (void)tstate;
    if (code_state_ptr == nullptr) {
        Py_RETURN_FALSE;
    }

    PaalCodeState *code_state = static_cast<PaalCodeState *>(code_state_ptr);
    if (code_state->code == _PyFrame_GetCode(frame)) {
        Py_RETURN_TRUE;
    }

    Py_RETURN_FALSE;
}


// === Stackref & weakref helpers ===


// A reference to another thread's object given up only where that runs nothing here (docs/74): _Py_DecRefShared's
// decrement, made when it is neither the one that deallocates the object nor the one that queues it for its owner.
// 0: done. 1: nothing done, caller gives up the reference the ordinary way with its frame in order.
static intptr_t
paal_close_shared_quiet(PyObject *o)
{
    Py_ssize_t shared = _Py_atomic_load_ssize_relaxed(&o->ob_ref_shared);
    for (;;) {
        if (shared == 0 || shared == _Py_REF_MAYBE_WEAKREF) {
            return 1;
        }
        Py_ssize_t new_shared = shared - (1 << _Py_REF_SHARED_SHIFT);
        if (new_shared == _Py_REF_MERGED) {
            return 1;
        }
        if (_Py_atomic_compare_exchange_ssize(&o->ob_ref_shared, &shared, new_shared)) {
            return 0;
        }
    }
}


// LOAD_GLOBAL's self-filling inline cache, the optimizing tier's (docs/42). CPython's LOAD_GLOBAL_MODULE / _BUILTIN
// guard a dict's keys version and read the value from a cached entry index; paal compiles the same guards, reading
// the (version, entry) plan from a per-site cell that this slow path fills from the frame actually running - so no
// globals dict is needed at compile time, and a cell invalidated by a module still growing (an import in progress)
// is simply refilled. Each word is written whole, and each is self-validating: `guard` holds the versions the fast
// path compares with the live dicts, `entry` the version of the keys its offset was taken in. A keys version
// identifies one key layout, so whatever mix of old and new words a reader sees, a match on every version means the
// offset is right for the keys in hand; anything else misses.
struct PaalGlobalCell {
    // (globals keys version << 32) | builtins keys version, the latter 0 for a name found in globals; 0 = empty
    uint64_t guard;
    // (version of the keys holding the name << 32) | byte offset of its entry's me_value from those keys
    uint64_t entry;
    // refill throttle: (misses left to skip << 8) | backoff exponent
    uint64_t throttle;
    // the watched value (docs/55), 0 = none: the name's value while a dict watcher vouches for it - the object's
    // address, its two low bits its kind (1 immortal, 3 deferred refcounting, 0 any other: see "Watched globals")
    uint64_t ref;
    // the watched word's own refill throttle, encoded as `throttle`
    uint64_t watch_throttle;
};


// The entry index of `name` in a combined unicode-keyed table, or -1. Under the owning dict's critical section, so the
// entries cannot move; deleted entries have a NULL key. Comparing two exact str cannot run Python code.
static Py_ssize_t
paal_unicode_keys_index(PyDictKeysObject *keys, PyObject *name)
{
    PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(keys);
    Py_hash_t hash = PyObject_Hash(name);
    for (Py_ssize_t i = 0; i < keys->dk_nentries; i++) {
        PyObject *key = entries[i].me_key;
        if (key == name) {
            return i;
        }
        if (key != nullptr && PyUnicode_CheckExact(key) && PyObject_Hash(key) == hash &&
                PyUnicode_Compare(key, name) == 0) {
            return i;
        }
    }
    return -1;
}


// Watched globals (docs/55). The versioned cell above re-proves on every read what rarely changes: that the dicts'
// keys are the ones the entry offset was taken in. A dict watcher proves it once - CPython calls it, under the dict's
// critical section, BEFORE every change to the dict (the mechanism its own optimizer turns globals into constants
// with) - so a cell can hold the value itself: `ref`, written here under both dicts' critical sections, zeroed by the
// watcher before the name's value changes in the dict it was found in (or the name appears in the globals that
// shadowed it), before the dict is cleared, cloned over or deallocated. The generated code reads one word, whose two
// low bits (an object pointer has none) say what the value was when the cell filled:
//
//   - 1, immortal (None, a small int, an interned str - immortal for good): the word IS the stackref,
//     PyStackRef_FromPyObjectImmortal's; pushed as it stands.
//   - 3, deferred refcounting (a function, a class, a module): pushed tagged with no refcount, which is what
//     _Py_TryIncrefCompareStackRef makes of such a value - after the same test it makes, the object's deferred bit
//     read at the push. (CPython clears that bit in one place a live object can be: the collections of interpreter
//     shutdown. Read at the push, the cell depends on nothing about when that happens.) A reader that loaded the
//     word just before the watcher zeroed it holds what the name held a moment ago, and the object outlives the
//     read: a deferred object is freed only by a collection, which stops the world at a safepoint the reader has
//     not reached.
//   - 0, any other object, borrowed: the reader takes its reference by _Py_TryIncrefCompare against the cell word
//     itself - the watcher zeroes the word before the dict lets go of the object, so an increment that still finds
//     the word unchanged was taken while the dict held it (the object's memory staying valid meanwhile is QSBR's
//     guarantee, as for a dict entry read without the lock).
//
// Which dicts: the cell's code runs with exactly one globals/builtins pair - the generated code checks the frame's
// against the pair it was compiled for on entry, an inlined body names its function's - so a cell is only ever
// registered under that pair, and a registration ends with the dict (DEALLOCATED) or the cell block (released by its
// owner before it is freed: the block is allocated here for that reason).
//
// A name whose value keeps changing is not worth watching - every change costs the watcher a lookup, every read after
// it a refill: past PAAL_GLOBAL_WATCH_MAX_MUTATIONS events the name is left to the versioned cell, which a changed
// value never invalidates.
struct PaalWatchedName {
    PyObject *name;                       // an interned, immortal str: compared by identity, no reference held
    std::unordered_set<uint64_t *> refs;  // the `ref` word of every cell planned on the name in this dict
    uint32_t mutations;                   // watcher events seen for the name
};

struct PaalWatchedDict {
    std::unordered_map<Py_hash_t, std::vector<PaalWatchedName>> names;
};

static const size_t PAAL_WATCH_BLOOM_WORDS = 64;  // 4096 bits (512 bytes, fits in L1)

struct PaalGlobalWatch {
    // Lockless 4096-bit bloom filter of (dict, key_hash) pairs that currently have at least one active ref cell.
    // Rebuilt atomically word-by-word under `mutex` so live bits never observe transient 0s.
    uint64_t bloom[PAAL_WATCH_BLOOM_WORDS] = {};
    // never held across anything that can run Python, collect, or stop the world; taken without detaching, so a
    // holder of a dict's critical section keeps it while waiting
    PyMutex mutex;
    std::unordered_map<PyObject *, PaalWatchedDict> dicts;
};

static inline void
paal_watch_bloom_bits(PyObject *dict, Py_hash_t hash, size_t &b1, size_t &b2)
{
    uint64_t h = (reinterpret_cast<uintptr_t>(dict) * UINT64_C(0x9E3779B97F4A7C15)) ^
        (static_cast<uint64_t>(hash) * UINT64_C(0xBF58476D1CE4E5B9));
    h ^= h >> 30;
    h *= UINT64_C(0x94D049BB133111EB);
    b1 = static_cast<size_t>(h & 4095);
    b2 = static_cast<size_t>((h >> 12) & 4095);
}

static inline void
paal_watch_bloom_set(PaalGlobalWatch *w, PyObject *dict, Py_hash_t hash)
{
    size_t b1, b2;
    paal_watch_bloom_bits(dict, hash, b1, b2);
    uint64_t w1 = _Py_atomic_load_uint64_relaxed(&w->bloom[b1 >> 6]) | (UINT64_C(1) << (b1 & 63));
    _Py_atomic_store_uint64_release(&w->bloom[b1 >> 6], w1);
    uint64_t w2 = _Py_atomic_load_uint64_relaxed(&w->bloom[b2 >> 6]) | (UINT64_C(1) << (b2 & 63));
    _Py_atomic_store_uint64_release(&w->bloom[b2 >> 6], w2);
}

static inline bool
paal_watch_bloom_may_contain(const PaalGlobalWatch *w, PyObject *dict, Py_hash_t hash)
{
    size_t b1, b2;
    paal_watch_bloom_bits(dict, hash, b1, b2);
    return ((_Py_atomic_load_uint64_acquire(&w->bloom[b1 >> 6]) & (UINT64_C(1) << (b1 & 63))) != 0) &&
        ((_Py_atomic_load_uint64_acquire(&w->bloom[b2 >> 6]) & (UINT64_C(1) << (b2 & 63))) != 0);
}

static void
paal_watch_bloom_rebuild(PaalGlobalWatch *w)
{
    // Caller holds w->mutex. Build new mask on stack and publish word-by-word so any bit that stays 1 is never
    // transiently cleared for concurrent lockless readers.
    uint64_t tmp[PAAL_WATCH_BLOOM_WORDS] = {};
    for (const auto &d : w->dicts) {
        for (const auto &kv : d.second.names) {
            for (const PaalWatchedName &wn : kv.second) {
                if (!wn.refs.empty()) {
                    size_t b1, b2;
                    paal_watch_bloom_bits(d.first, kv.first, b1, b2);
                    tmp[b1 >> 6] |= UINT64_C(1) << (b1 & 63);
                    tmp[b2 >> 6] |= UINT64_C(1) << (b2 & 63);
                    break;
                }
            }
        }
    }
    for (size_t i = 0; i < PAAL_WATCH_BLOOM_WORDS; i++) {
        _Py_atomic_store_uint64_release(&w->bloom[i], tmp[i]);
    }
}

static const uint32_t PAAL_GLOBAL_WATCH_MAX_MUTATIONS = 8;
static const uint64_t PAAL_GLOBAL_REF_IMMORTAL = 1;  // (== Py_TAG_DEFERRED: the word is the stackref)
static const uint64_t PAAL_GLOBAL_REF_DEFERRED = 3;
static_assert(PAAL_GLOBAL_REF_IMMORTAL == Py_TAG_DEFERRED, "an immortal's cell word is its stackref");
static int paal_global_watcher_id = -1;
static PaalGlobalWatch *paal_global_watch = nullptr;  // allocated once, never freed (watchers fire to the very end)


static void
paal_watched_name_clear(PaalWatchedName &wn)
{
    for (uint64_t *ref : wn.refs) {
        _Py_atomic_store_uint64(ref, 0);  // (sequentially consistent: the compare half of a reader's increment sees it)
    }
}


static int
paal_global_watcher(PyDict_WatchEvent event, PyObject *dict, PyObject *key, PyObject *Py_UNUSED(new_value))
{
    PaalGlobalWatch *w = paal_global_watch;
    if (w == nullptr) {
        return 0;
    }
    bool keyed = (event == PyDict_EVENT_ADDED || event == PyDict_EVENT_MODIFIED || event == PyDict_EVENT_DELETED) &&
        key != nullptr && PyUnicode_CheckExact(key);
    Py_hash_t hash = keyed ? PyObject_Hash(key) : 0;  // (an exact str's: cached or computed, never Python)
    if (keyed && !paal_watch_bloom_may_contain(w, dict, hash)) {
        return 0;
    }
    PyMutex_LockFlags(&w->mutex, _Py_LOCK_DONT_DETACH);
    auto it = w->dicts.find(dict);
    bool rebuild = false;
    if (it != w->dicts.end()) {
        if (keyed) {
            auto names = it->second.names.find(hash);
            if (names != it->second.names.end()) {
                for (PaalWatchedName &wn : names->second) {
                    if (wn.name == key || PyUnicode_Equal(wn.name, key) == 1) {
                        paal_watched_name_clear(wn);
                        if (wn.mutations < PAAL_GLOBAL_WATCH_MAX_MUTATIONS) {
                            wn.mutations++;
                        }
                        if (wn.mutations >= PAAL_GLOBAL_WATCH_MAX_MUTATIONS && !wn.refs.empty()) {
                            wn.refs.clear();
                            rebuild = true;
                        }
                    }
                }
            }
        } else {
            // cleared, cloned over, deallocated - or a key that is not an exact str, which may equal any name
            for (auto &names : it->second.names) {
                for (PaalWatchedName &wn : names.second) {
                    paal_watched_name_clear(wn);
                }
            }
            if (event == PyDict_EVENT_DEALLOCATED) {
                w->dicts.erase(it);
                rebuild = true;
            }
        }
    }
    if (rebuild) {
        paal_watch_bloom_rebuild(w);
    }
    PyMutex_Unlock(&w->mutex);
    return 0;
}


// Under the registry's mutex and `dict`'s critical section: put the cell's word among those the watcher zeroes for
// `name` in `dict` (watching the dict from now on if it was not). False: the name is no longer watched, or the
// registry could not grow.
static bool
paal_global_watch_register(PaalGlobalWatch *w, PyObject *dict, PyObject *name, Py_hash_t hash, uint64_t *ref)
{
    try {
        auto [it, fresh] = w->dicts.try_emplace(dict);
        if (fresh && PyDict_Watch(paal_global_watcher_id, dict) < 0) {
            PyErr_Clear();
            w->dicts.erase(it);
            return false;
        }
        std::vector<PaalWatchedName> &names = it->second.names[hash];
        for (PaalWatchedName &wn : names) {
            if (wn.name == name) {
                if (wn.mutations >= PAAL_GLOBAL_WATCH_MAX_MUTATIONS) {
                    return false;
                }
                wn.refs.insert(ref);
                paal_watch_bloom_set(w, dict, hash);
                return true;
            }
        }
        names.push_back(PaalWatchedName{name, {ref}, 0});
        paal_watch_bloom_set(w, dict, hash);
        return true;
    } catch (...) {
        return false;
    }
}


// Fill the cell's watched word from the live dicts (see above), as paal_global_cell_fill plans the versioned words:
// under both critical sections, str-keyed combined tables only, the name in globals or - absent there - in builtins.
// Runs no Python.
static void
paal_global_watch_fill(PyDictObject *globals, PyDictObject *builtins, PyObject *name, PaalGlobalCell *cell)
{
    PaalGlobalWatch *w = paal_global_watch;
    if (w == nullptr || paal_global_watcher_id < 0 || !PyUnicode_CHECK_INTERNED(name) || !_Py_IsImmortal(name)) {
        return;
    }
    Py_hash_t hash = PyObject_Hash(name);
    Py_BEGIN_CRITICAL_SECTION2(reinterpret_cast<PyObject *>(globals), reinterpret_cast<PyObject *>(builtins));
    PyObject *value = nullptr;
    bool from_builtins = false;
    PyDictKeysObject *gk = globals->ma_keys;
    if (gk->dk_kind == DICT_KEYS_UNICODE) {
        Py_ssize_t ix = paal_unicode_keys_index(gk, name);
        if (ix >= 0) {
            value = DK_UNICODE_ENTRIES(gk)[ix].me_value;
        } else if (globals != builtins && builtins->ma_keys->dk_kind == DICT_KEYS_UNICODE) {
            PyDictKeysObject *bk = builtins->ma_keys;
            Py_ssize_t bix = paal_unicode_keys_index(bk, name);
            if (bix >= 0) {
                value = DK_UNICODE_ENTRIES(bk)[bix].me_value;
                from_builtins = true;
            }
        }
    }
    if (value != nullptr) {
        uint64_t bits = reinterpret_cast<uintptr_t>(value);
        if (_Py_IsImmortal(value)) {
            bits |= PAAL_GLOBAL_REF_IMMORTAL;
        }
        else if (_PyObject_HasDeferredRefcount(value)) {
            bits |= PAAL_GLOBAL_REF_DEFERRED;
        }
        PyMutex_LockFlags(&w->mutex, _Py_LOCK_DONT_DETACH);
        // (the builtin form is watched in both: the name appearing in globals shadows it)
        bool ok = paal_global_watch_register(w, reinterpret_cast<PyObject *>(globals), name, hash, &cell->ref) &&
            (!from_builtins ||
             paal_global_watch_register(w, reinterpret_cast<PyObject *>(builtins), name, hash, &cell->ref));
        PyMutex_Unlock(&w->mutex);
        if (ok) {
            // still under the critical sections: no change to either dict - so no watcher event - since the lookup
            _Py_atomic_store_uint64(&cell->ref, bits);
        }
    }
    Py_END_CRITICAL_SECTION2();
    PyErr_Clear();  // (as paal_global_cell_fill: the scan cannot fail, but never leak an error from it)
}


// The watched word's miss, from generated code: (re)fill it - throttled as the versioned words' refill is, so a name
// that left the watch (or dicts that never qualify) costs a countdown - and return; the generated code goes on to the
// versioned cell. Runs no Python. `_in` for explicit dicts (an inlined body's own), else the running frame's.
static void
paal_global_watch_refill_in(PyObject *globals, PyObject *builtins, PyObject *name, PaalGlobalCell *cell)
{
    uint64_t t = _Py_atomic_load_uint64_relaxed(&cell->watch_throttle);
    if ((t >> 8) != 0) {
        _Py_atomic_store_uint64_relaxed(&cell->watch_throttle, t - 256);
        return;
    }
    if (PyDict_CheckExact(globals) && PyDict_CheckExact(builtins) && PyUnicode_CheckExact(name)) {
        paal_global_watch_fill(reinterpret_cast<PyDictObject *>(globals),
                               reinterpret_cast<PyDictObject *>(builtins), name, cell);
    }
    uint64_t exp = t & 0xff;
    if (exp < 12) {
        exp++;
    }
    _Py_atomic_store_uint64_relaxed(&cell->watch_throttle, ((((uint64_t)1 << exp) - 1) << 8) | exp);
}


// A block of cells for the generated code of one compile (docs/55): zeroed, owned by the compiled metadata, and
// released through paal_global_cells_release - which first takes its words out of the watch registry, so the watcher
// never writes to freed memory. (A block never released is merely leaked.)
uintptr_t
paal_global_cells_alloc(size_t nbytes)
{
    return reinterpret_cast<uintptr_t>(PyMem_RawCalloc(1, nbytes == 0 ? 1 : nbytes));
}


void
paal_global_cells_release(uintptr_t addr, size_t nbytes)
{
    uint64_t *lo = reinterpret_cast<uint64_t *>(addr);
    uint64_t *hi = reinterpret_cast<uint64_t *>(addr + nbytes);
    PaalGlobalWatch *w = paal_global_watch;
    if (w != nullptr) {
        PyMutex_LockFlags(&w->mutex, _Py_LOCK_DONT_DETACH);
        for (auto &dict : w->dicts) {
            for (auto &names : dict.second.names) {
                for (PaalWatchedName &wn : names.second) {
                    for (auto ref = wn.refs.begin(); ref != wn.refs.end();) {
                        ref = (*ref >= lo && *ref < hi) ? wn.refs.erase(ref) : std::next(ref);
                    }
                }
            }
        }
        paal_watch_bloom_rebuild(w);
        PyMutex_Unlock(&w->mutex);
    }
    PyMem_RawFree(reinterpret_cast<void *>(addr));
}


// Whether globals can be watched at all: the interpreter had a dict watcher id to spare (asked for once).
bool
paal_global_watch_available(void)
{
    static PyMutex once;
    PyMutex_LockFlags(&once, _Py_LOCK_DONT_DETACH);
    if (paal_global_watch == nullptr) {
        PaalGlobalWatch *w = new (std::nothrow) PaalGlobalWatch();
        if (w != nullptr) {
            int id = PyDict_AddWatcher(paal_global_watcher);
            if (id < 0) {
                PyErr_Clear();
            }
            paal_global_watcher_id = id;
            paal_global_watch = w;
        }
    }
    PyMutex_Unlock(&once);
    return paal_global_watch != nullptr && paal_global_watcher_id >= 0;
}


// === Watcher-driven compile dependencies (dict keys, types, functions) ===
//
// Each compiled artifact that elides invariant guards owns one PaalDepBlock whose first word (`valid`, initialized to
// 1) is registered with CPython's dict, type, and function watchers. Any mutation of a watched dict key, type (or base
// type), or function atomically zeroes `valid` to 0. Compiled code checks `*(uint64_t *)addr != 0` at entry and after
// clobbering call-outs instead of executing per-site GuardGlobal / GuardFunction / GuardClassVersion / tp_version_tag
// checks.

struct PaalTypeWatch {
    PyMutex mutex;
    std::unordered_map<PyTypeObject *, std::unordered_set<uint64_t *>> types;
};

struct PaalFuncWatch {
    PyMutex mutex;
    std::unordered_map<PyFunctionObject *, std::unordered_set<uint64_t *>> funcs;
    uintptr_t count;  // relaxed fast-path gate for MODIFY_* events when empty
};

static int paal_type_watcher_id = -1;
static PaalTypeWatch *paal_type_watch = nullptr;
static int paal_func_watcher_id = -1;
static PaalFuncWatch *paal_func_watch = nullptr;


static int
paal_type_watcher(PyTypeObject *type)
{
    PaalTypeWatch *tw = paal_type_watch;
    if (tw == nullptr) {
        return 0;
    }
    PyMutex_LockFlags(&tw->mutex, _Py_LOCK_DONT_DETACH);
    auto it = tw->types.find(type);
    if (it != tw->types.end()) {
        for (uint64_t *ref : it->second) {
            _Py_atomic_store_uint64(ref, 0);
        }
        tw->types.erase(it);
    }
    PyMutex_Unlock(&tw->mutex);
    return 0;
}


static bool
paal_type_watch_available(void)
{
    static PyMutex once;
    PyMutex_LockFlags(&once, _Py_LOCK_DONT_DETACH);
    if (paal_type_watch == nullptr) {
        PaalTypeWatch *tw = new (std::nothrow) PaalTypeWatch();
        if (tw != nullptr) {
            int id = PyType_AddWatcher(paal_type_watcher);
            if (id < 0) {
                PyErr_Clear();
            }
            paal_type_watcher_id = id;
            paal_type_watch = tw;
        }
    }
    PyMutex_Unlock(&once);
    return paal_type_watch != nullptr && paal_type_watcher_id >= 0;
}


static int
paal_func_watcher(PyFunction_WatchEvent event, PyFunctionObject *func, PyObject *Py_UNUSED(new_value))
{
    // CREATE (0) and DESTROY (1): watched functions are pinned by DepSet until unregistered, so only MODIFY_* matter.
    if (__builtin_expect(event < PyFunction_EVENT_MODIFY_CODE, 1)) {
        return 0;
    }
    PaalFuncWatch *fw = paal_func_watch;
    if (fw == nullptr || _Py_atomic_load_uintptr_relaxed(&fw->count) == 0) {
        return 0;
    }
    PyMutex_LockFlags(&fw->mutex, _Py_LOCK_DONT_DETACH);
    auto it = fw->funcs.find(func);
    if (it != fw->funcs.end()) {
        for (uint64_t *ref : it->second) {
            _Py_atomic_store_uint64(ref, 0);
        }
        fw->funcs.erase(it);
        _Py_atomic_store_uintptr_relaxed(&fw->count, fw->funcs.size());
    }
    PyMutex_Unlock(&fw->mutex);
    return 0;
}


static bool
paal_func_watch_available(void)
{
    static PyMutex once;
    PyMutex_LockFlags(&once, _Py_LOCK_DONT_DETACH);
    if (paal_func_watch == nullptr) {
        PaalFuncWatch *fw = new (std::nothrow) PaalFuncWatch();
        if (fw != nullptr) {
            fw->count = 0;
            int id = PyFunction_AddWatcher(paal_func_watcher);
            if (id < 0) {
                PyErr_Clear();
            }
            paal_func_watcher_id = id;
            paal_func_watch = fw;
        }
    }
    PyMutex_Unlock(&once);
    return paal_func_watch != nullptr && paal_func_watcher_id >= 0;
}


struct PaalDepDictKey {
    PyObject *dict;
    Py_hash_t hash;
    PyObject *name;
};

struct PaalDepBlock {
    uint64_t valid;  // first field: address of block == address of valid word
    std::vector<PaalDepDictKey> dict_keys;
    std::vector<PyTypeObject *> types;
    std::vector<PyFunctionObject *> funcs;
};


uintptr_t
paal_deps_alloc(void)
{
    PaalDepBlock *b = new (std::nothrow) PaalDepBlock();
    if (b == nullptr) {
        return 0;
    }
    b->valid = 1;
    return reinterpret_cast<uintptr_t>(b);
}


void
paal_deps_release(uintptr_t addr)
{
    PaalDepBlock *b = reinterpret_cast<PaalDepBlock *>(addr);
    if (b == nullptr) {
        return;
    }
    uint64_t *ref = &b->valid;
    if (!b->dict_keys.empty() && paal_global_watch != nullptr) {
        PaalGlobalWatch *w = paal_global_watch;
        PyMutex_LockFlags(&w->mutex, _Py_LOCK_DONT_DETACH);
        for (const PaalDepDictKey &dk : b->dict_keys) {
            auto dit = w->dicts.find(dk.dict);
            if (dit == w->dicts.end()) {
                continue;
            }
            auto nit = dit->second.names.find(dk.hash);
            if (nit == dit->second.names.end()) {
                continue;
            }
            for (PaalWatchedName &wn : nit->second) {
                if (wn.name == dk.name) {
                    wn.refs.erase(ref);
                }
            }
        }
        paal_watch_bloom_rebuild(w);
        PyMutex_Unlock(&w->mutex);
    }
    if (!b->types.empty() && paal_type_watch != nullptr) {
        PaalTypeWatch *tw = paal_type_watch;
        PyMutex_LockFlags(&tw->mutex, _Py_LOCK_DONT_DETACH);
        for (PyTypeObject *cls : b->types) {
            auto it = tw->types.find(cls);
            if (it != tw->types.end()) {
                it->second.erase(ref);
                if (it->second.empty()) {
                    tw->types.erase(it);
                }
            }
        }
        PyMutex_Unlock(&tw->mutex);
    }
    if (!b->funcs.empty() && paal_func_watch != nullptr) {
        PaalFuncWatch *fw = paal_func_watch;
        PyMutex_LockFlags(&fw->mutex, _Py_LOCK_DONT_DETACH);
        for (PyFunctionObject *fn : b->funcs) {
            auto it = fw->funcs.find(fn);
            if (it != fw->funcs.end()) {
                it->second.erase(ref);
                if (it->second.empty()) {
                    fw->funcs.erase(it);
                }
            }
        }
        _Py_atomic_store_uintptr_relaxed(&fw->count, fw->funcs.size());
        PyMutex_Unlock(&fw->mutex);
    }
    delete b;
}


int
paal_deps_watch_global(uintptr_t addr, PyObject *globals, PyObject *builtins, PyObject *name, PyObject *expected)
{
    PaalDepBlock *b = reinterpret_cast<PaalDepBlock *>(addr);
    if (b == nullptr || !paal_global_watch_available() ||
            !PyDict_CheckExact(globals) || !PyDict_CheckExact(builtins) ||
            !PyUnicode_CheckExact(name) || !PyUnicode_CHECK_INTERNED(name) || !_Py_IsImmortal(name)) {
        return 0;
    }
    PaalGlobalWatch *w = paal_global_watch;
    Py_hash_t hash = PyObject_Hash(name);
    bool ok = false;
    bool from_builtins = false;
    Py_BEGIN_CRITICAL_SECTION2(globals, builtins);
    PyObject *value = nullptr;
    PyDictObject *gd = reinterpret_cast<PyDictObject *>(globals);
    PyDictObject *bd = reinterpret_cast<PyDictObject *>(builtins);
    if (gd->ma_keys->dk_kind == DICT_KEYS_UNICODE) {
        Py_ssize_t ix = paal_unicode_keys_index(gd->ma_keys, name);
        if (ix >= 0) {
            value = DK_UNICODE_ENTRIES(gd->ma_keys)[ix].me_value;
        }
        else if (globals != builtins && bd->ma_keys->dk_kind == DICT_KEYS_UNICODE) {
            Py_ssize_t bix = paal_unicode_keys_index(bd->ma_keys, name);
            if (bix >= 0) {
                value = DK_UNICODE_ENTRIES(bd->ma_keys)[bix].me_value;
                from_builtins = true;
            }
        }
    }
    if (value == expected) {
        PyMutex_LockFlags(&w->mutex, _Py_LOCK_DONT_DETACH);
        ok = paal_global_watch_register(w, globals, name, hash, &b->valid) &&
            (!from_builtins || paal_global_watch_register(w, builtins, name, hash, &b->valid));
        PyMutex_Unlock(&w->mutex);
    }
    Py_END_CRITICAL_SECTION2();
    PyErr_Clear();
    if (ok) {
        try {
            b->dict_keys.push_back(PaalDepDictKey{globals, hash, name});
            if (from_builtins) {
                b->dict_keys.push_back(PaalDepDictKey{builtins, hash, name});
            }
        } catch (...) {
            ok = false;
        }
    }
    return ok ? 1 : 0;
}


int
paal_deps_watch_type(uintptr_t addr, PyObject *cls_obj, uint32_t expected_version)
{
    PaalDepBlock *b = reinterpret_cast<PaalDepBlock *>(addr);
    if (b == nullptr || expected_version == 0 || !PyType_Check(cls_obj) || !paal_type_watch_available()) {
        return 0;
    }
    PyTypeObject *cls = reinterpret_cast<PyTypeObject *>(cls_obj);
    // Watch BEFORE locking tw->mutex to match CPython's lock order (PyType_Modified -> types.mutex -> tw->mutex).
    if (PyType_Watch(paal_type_watcher_id, cls_obj) < 0) {
        PyErr_Clear();
        return 0;
    }
    PaalTypeWatch *tw = paal_type_watch;
    bool ok = false;
    PyMutex_LockFlags(&tw->mutex, _Py_LOCK_DONT_DETACH);
    try {
        auto &refs = tw->types[cls];
        bool inserted = refs.insert(&b->valid).second;
        if (FT_ATOMIC_LOAD_UINT_RELAXED(cls->tp_version_tag) == expected_version) {
            ok = true;
            if (inserted) {
                b->types.push_back(cls);
            }
        }
        else if (inserted) {
            refs.erase(&b->valid);
            if (refs.empty()) {
                tw->types.erase(cls);
            }
        }
    } catch (...) {
        ok = false;
    }
    PyMutex_Unlock(&tw->mutex);
    return ok ? 1 : 0;
}


int
paal_deps_watch_func(
    uintptr_t addr,
    PyObject *func_obj,
    PyObject *expected_code,
    PyObject *expected_defaults,
    PyObject *expected_kwdefaults,
    uint32_t expected_version)
{
    PaalDepBlock *b = reinterpret_cast<PaalDepBlock *>(addr);
    if (b == nullptr || !PyFunction_Check(func_obj) || !paal_func_watch_available()) {
        return 0;
    }
    PyFunctionObject *fn = reinterpret_cast<PyFunctionObject *>(func_obj);
    PyObject *want_defs = expected_defaults == Py_None ? nullptr : expected_defaults;
    PyObject *want_kwdefs = expected_kwdefaults == Py_None ? nullptr : expected_kwdefaults;
    PaalFuncWatch *fw = paal_func_watch;
    bool ok = false;
    PyMutex_LockFlags(&fw->mutex, _Py_LOCK_DONT_DETACH);
    try {
        auto &refs = fw->funcs[fn];
        bool inserted = refs.insert(&b->valid).second;
        _Py_atomic_store_uintptr_relaxed(&fw->count, fw->funcs.size());
        if (fn->func_code == expected_code &&
                fn->func_defaults == want_defs &&
                fn->func_kwdefaults == want_kwdefs &&
                paal_function_is_plain(func_obj) &&
                (expected_version == 0 || fn->func_version == expected_version)) {
            ok = true;
            if (inserted) {
                b->funcs.push_back(fn);
            }
        }
        else if (inserted) {
            refs.erase(&b->valid);
            if (refs.empty()) {
                fw->funcs.erase(fn);
                _Py_atomic_store_uintptr_relaxed(&fw->count, fw->funcs.size());
            }
        }
    } catch (...) {
        ok = false;
    }
    PyMutex_Unlock(&fw->mutex);
    return ok ? 1 : 0;
}


int
paal_deps_is_valid(uintptr_t addr)
{
    PaalDepBlock *b = reinterpret_cast<PaalDepBlock *>(addr);
    return b != nullptr && _Py_atomic_load_uint64_relaxed(&b->valid) != 0 ? 1 : 0;
}


// ceval's STACKREFS_TO_PYOBJECTS (Python/ceval_macros.h, not an installed header), transcribed exactly: a scratch of
// MAX_STACKREF_SCRATCH + 1 entries passed from its second entry - _PyObjectArray_FromStackRefArray fills up to
// MAX_STACKREF_SCRATCH of them in place and mallocs (returning the block + 1) beyond that - and freed from one before.
// paal used a _PY_FASTCALL_SMALL_STACK (5) scratch and freed args_o itself: a 6-10 argument call overran the C stack,
// and an 11+ argument call freed an interior pointer (docs/39).
#define PAAL_MAX_STACKREF_SCRATCH 10
#define PAAL_STACKREFS_TO_PYOBJECTS(ARGS, ARG_COUNT, NAME) \
    PyObject *NAME##_temp[PAAL_MAX_STACKREF_SCRATCH + 1]; \
    PyObject **NAME = _PyObjectArray_FromStackRefArray(ARGS, ARG_COUNT, NAME##_temp + 1)
#define PAAL_STACKREFS_TO_PYOBJECTS_CLEANUP(NAME) \
    _PyObjectArray_Free((NAME) - 1, NAME##_temp)


// CALL (positional). `slots` points at the callable's operand-stack slot; the layout is [callable, self_or_null,
// arg0..arg{oparg-1}]. A non-null self_or_null is a bound-method receiver and becomes argument 0. We convert the
// stackref args to a borrowed PyObject* array (via the interpreter's own helper, which boxes where a build needs it)
// and vectorcall. We do NOT close the inputs: the generated code closes them on the success path, and on error leaves
// them live for frame teardown (as with binary ops), which keeps ownership correct without double-closing. Returns an
// owned result or NULL. We do not inline Python callees (unlike the interpreter's fast path) - always a general call.
static PyObject *
paal_call(PyThreadState *tstate, _PyStackRef *slots, int oparg)
{
    PyObject *callable = PyStackRef_AsPyObjectBorrow(slots[0]);

    _PyStackRef *arguments = slots + 2;
    int total_args = oparg;
    if (!PyStackRef_IsNull(slots[1])) {
        arguments = slots + 1;  // self becomes arguments[0]
        total_args += 1;
    }

    PAAL_STACKREFS_TO_PYOBJECTS(arguments, total_args, args_o);
    if (args_o == nullptr) {
        return nullptr;
    }

    // args_o[-1] is ours to clobber (the +1 in the scratch), so let the callee use it - as ceval's CALL does; a bound
    // method then prepends self in place instead of allocating a new argument array.
    PyObject *res = PyObject_Vectorcall(
        callable, args_o, static_cast<size_t>(total_args) | PY_VECTORCALL_ARGUMENTS_OFFSET, nullptr);
    PAAL_STACKREFS_TO_PYOBJECTS_CLEANUP(args_o);
    return res;
}


// ABC / _SpecialGenericAlias one-time setup state (docs/60, 93, 97). All runtime lookup, caching, and isinstance /
// issubclass / load_class fast paths live in pure-Python MIR stubs (`paal/ll/typechecks.py`), which read this state
// struct directly.
static PaalAbcSgaState paal_abc_sga_state = {
    nullptr, 0, 0, nullptr, nullptr, nullptr, nullptr, nullptr, -1,
};
static PyMutex paal_abc_setup_mutex;

// _abc.c's module state (CPython 3.14): the counter is its second field. paal_abc_setup checks both fields against
// what the module itself reports before the address is used.
struct PaalAbcModuleState {
    PyTypeObject *abc_data_type;
    uint64_t abc_invalidation_counter;
};

// (see helpers.hh)
bool
paal_abc_setup(
    PyTypeObject *meta,
    unsigned int version,
    PyObject *check,
    PyObject *abc_module,
    PyTypeObject *data_type,
    uint64_t token)
{
    PyMutex_Lock(&paal_abc_setup_mutex);
    if (paal_abc_sga_state.abc_meta == nullptr) {
        PaalAbcModuleState *state = PyModule_Check(abc_module) ?
            static_cast<PaalAbcModuleState *>(PyModule_GetState(abc_module)) : nullptr;
        if (state != nullptr && state->abc_data_type == data_type &&
                _Py_atomic_load_uint64(&state->abc_invalidation_counter) == token) {
            Py_INCREF(abc_module);  // (the state is the module's: kept for good)
            paal_abc_sga_state.abc_counter = &state->abc_invalidation_counter;
        }
        paal_abc_sga_state.abc_meta_version = version;
        paal_abc_sga_state.abc_check = Py_NewRef(check);
        PyObject *ni = PyUnicode_InternFromString("__instancecheck__");
        PyObject *ns = PyUnicode_InternFromString("__subclasscheck__");
        if (ni != nullptr && ns != nullptr) {
            paal_abc_sga_state.abc_instcheck_fn = _PyType_LookupRef(meta, ni);
            paal_abc_sga_state.abc_subcheck_fn = _PyType_LookupRef(meta, ns);
        }
        else {
            PyErr_Clear();
        }
        Py_XDECREF(ni);
        Py_XDECREF(ns);
        Py_INCREF(meta);
        _Py_atomic_store_ptr_release(&paal_abc_sga_state.abc_meta, meta);
    }
    bool remembering = paal_abc_sga_state.abc_counter != nullptr &&
        paal_abc_sga_state.abc_meta == meta &&
        paal_abc_sga_state.abc_meta_version == version &&
        paal_abc_sga_state.abc_check == check;
    PyMutex_Unlock(&paal_abc_setup_mutex);
    return remembering;
}


uintptr_t
paal_abc_counter_addr(void)
{
    return reinterpret_cast<uintptr_t>(paal_abc_sga_state.abc_counter);
}


uintptr_t
paal_abc_sga_state_addr(void)
{
    return reinterpret_cast<uintptr_t>(&paal_abc_sga_state);
}


bool
paal_sga_setup(PyTypeObject *sga_type, unsigned int version)
{
    if (sga_type == nullptr || version == 0) {
        return false;
    }
    PyMutex_Lock(&paal_abc_setup_mutex);
    if (paal_abc_sga_state.sga_type == nullptr) {
        PyObject *oname = PyUnicode_InternFromString("__origin__");
        if (oname != nullptr) {
            Py_ssize_t idx = -1;
            if ((sga_type->tp_flags & (Py_TPFLAGS_INLINE_VALUES | Py_TPFLAGS_HEAPTYPE)) ==
                    (Py_TPFLAGS_INLINE_VALUES | Py_TPFLAGS_HEAPTYPE)) {
                PyDictKeysObject *keys = reinterpret_cast<PyHeapTypeObject *>(sga_type)->ht_cached_keys;
                if (keys != nullptr && keys->dk_kind == DICT_KEYS_SPLIT) {
                    PyMutex_Lock(&keys->dk_mutex);
                    PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(keys);
                    for (Py_ssize_t i = 0; i < keys->dk_nentries; i++) {
                        if (entries[i].me_key == oname) {
                            idx = i;
                            break;
                        }
                    }
                    PyMutex_Unlock(&keys->dk_mutex);
                }
            }
            Py_DECREF(oname);
            paal_abc_sga_state.sga_version = version;
            paal_abc_sga_state.sga_origin_idx = idx;
            Py_INCREF(sga_type);
            _Py_atomic_store_ptr_release(&paal_abc_sga_state.sga_type, sga_type);
        }
        else {
            PyErr_Clear();
        }
    }
    bool ok = paal_abc_sga_state.sga_type == sga_type && paal_abc_sga_state.sga_version == version;
    PyMutex_Unlock(&paal_abc_setup_mutex);
    return ok;
}


bool
paal_sga_origin_layout(unsigned int *version_out, Py_ssize_t *value_off_out, Py_ssize_t *valid_off_out)
{
    PyTypeObject *sga = static_cast<PyTypeObject *>(_Py_atomic_load_ptr_acquire(&paal_abc_sga_state.sga_type));
    if (sga == nullptr || paal_abc_sga_state.sga_origin_idx < 0 || paal_abc_sga_state.sga_version == 0) {
        return false;
    }
    if (_Py_atomic_load_uint_relaxed(&sga->tp_version_tag) != paal_abc_sga_state.sga_version) {
        return false;
    }
    *version_out = paal_abc_sga_state.sga_version;
    *value_off_out = sga->tp_basicsize + static_cast<Py_ssize_t>(offsetof(PyDictValues, values))
        + paal_abc_sga_state.sga_origin_idx * static_cast<Py_ssize_t>(sizeof(PyObject *));
    *valid_off_out = sga->tp_basicsize + static_cast<Py_ssize_t>(offsetof(PyDictValues, valid));
    return true;
}


// Types noted as they are recorded (docs/63). A feedback word holds a borrowed type pointer - nothing on the recording
// path may touch a refcount - which may outlive its type, so a readout must not dereference one. It used to resolve an
// address by looking it up among every live type: the subclass graph walked from `object`, inside a stop-the-world
// pause (docs/45) - once per readout, nine readouts an optimizing compile, each as long as the program has classes.
// Instead the recording code says which types it records: on the one path that stores a type pointer into a word - a
// site seeing a type for the first time, taken once or twice per word in a code's life - it calls
// paal_feedback_note_type, and a readout resolves an address against what was noted: a type held weakly, alive or
// not. Nothing is searched for.
//
// The call is made mid-instruction, the frame not at a safepoint, so it does only what can neither collect, nor run
// Python, nor let go of the thread state: a mutex taken without detaching, a container insert, an incref - and no
// decref, not even of a reference that is not the last (see there). The weak reference - an allocation - is made
// later by a compile thread (paal_noted_types_settle), which then drops the strong one: the registry keeps a noted
// type alive for as long as that takes (the thread's poll), never longer. Immortal types - the static ones - are
// only marked.
//
// An address is a type's for as long as the type lives: an entry whose type died is another type's the next time
// that address is noted. (A word still holding a dead type's address is not noted again by a new type that landed on
// it - the recording code sees the same pointer - and reads back unresolved: a site not specialized, as with any
// type that is gone.)
struct PaalNotedType {
    PyObject *strong;  // the type, held until its weak reference is made
    PyObject *weak;    // a weakref.ref to it
    bool immortal;     // never freed: the address is the type
};

struct PaalNotedTypes {
    // never held across anything that can run Python, collect, or stop the world; taken without detaching
    PyMutex mutex;
    std::unordered_map<PyObject *, PaalNotedType> types;
    std::vector<PyObject *> unsettled;  // the addresses whose entry holds a strong reference
    std::vector<PyObject *> garbage;    // dead weak references, for a compile thread to let go of
    size_t sweep_at;                    // the size at which entries of dead types are next looked for
};

static const size_t PAAL_NOTED_TYPES_SWEEP_MIN = 1024;
static PaalNotedTypes *paal_noted_types = nullptr;  // allocated once, never freed (noted to the very end)


static PaalNotedTypes *
paal_noted_types_get(void)
{
    PaalNotedTypes *n = static_cast<PaalNotedTypes *>(_Py_atomic_load_ptr_acquire(&paal_noted_types));
    if (n != nullptr) {
        return n;
    }
    static PyMutex once;
    PyMutex_LockFlags(&once, _Py_LOCK_DONT_DETACH);
    n = static_cast<PaalNotedTypes *>(_Py_atomic_load_ptr_acquire(&paal_noted_types));
    if (n == nullptr) {
        n = new (std::nothrow) PaalNotedTypes();
        if (n != nullptr) {
            n->sweep_at = PAAL_NOTED_TYPES_SWEEP_MIN;
            _Py_atomic_store_ptr_release(&paal_noted_types, n);
        }
    }
    PyMutex_Unlock(&once);
    return n;
}


// Called by the generated code as it first stores `tagged` - a type, or a class as itself, possibly with a kind in
// its low bits (docs/43, 52, 53) - into a feedback word. The type is alive: the caller holds the object it is the
// type of. See above for what may be done here.
void
paal_feedback_note_type(PyObject *tagged)
{
    PyObject *type = reinterpret_cast<PyObject *>(reinterpret_cast<uintptr_t>(tagged) & ~static_cast<uintptr_t>(7));
    PaalNotedTypes *n = paal_noted_types_get();
    if (n == nullptr || type == nullptr) {
        return;
    }
    PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
    try {
        auto [it, fresh] = n->types.try_emplace(type, PaalNotedType{nullptr, nullptr, false});
        PaalNotedType &e = it->second;
        bool note = fresh;
        if (!fresh && !e.immortal && e.strong == nullptr) {
            // noted before, and settled: still this type's entry if its weak reference lives (a live object at this
            // address is this one), else a dead type's whose address this one has taken. Asked without taking a
            // reference: one let go of here, by a thread that does not own the type, may have to be queued for the
            // thread that does - behind a lock that is waited for detached, and this mutex is held.
            if (e.weak != nullptr && PyWeakref_IsDead(e.weak) == 0) {
                note = false;
            } else {
                if (e.weak != nullptr) {
                    n->garbage.push_back(e.weak);
                    e.weak = nullptr;
                }
                note = true;
            }
        }
        if (note) {
            if (_Py_IsImmortal(type)) {
                e.immortal = true;
            } else {
                n->unsettled.push_back(type);
                e.strong = Py_NewRef(type);
            }
        }
    } catch (...) {
        // (no memory to note it in: the entry, if made, is empty, and the word reads back unresolved)
    }
    PyMutex_Unlock(&n->mutex);
}


// A compile thread's part (see above), at rest: each type noted since the last call gets its weak reference and
// loses the registry's strong one - possibly the last, so outside the mutex - and what the recording threads set
// aside is let go of. Now and then, the entries of types that have died are dropped.
void
paal_noted_types_settle(void)
{
    PaalNotedTypes *n = static_cast<PaalNotedTypes *>(_Py_atomic_load_ptr_acquire(&paal_noted_types));
    if (n == nullptr) {
        return;
    }
    std::vector<PyObject *> todo;
    std::vector<PyObject *> garbage;
    PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
    todo.swap(n->unsettled);
    garbage.swap(n->garbage);
    bool sweep = n->types.size() >= n->sweep_at;
    PyMutex_Unlock(&n->mutex);

    for (PyObject *type : todo) {
        // (alive: its entry's strong reference is let go of only below - each address is in one thread's `todo`)
        PyObject *weak = PyWeakref_NewRef(type, nullptr);
        if (weak == nullptr) {
            PyErr_Clear();  // (the entry is left empty: unresolved, and noted again when a word next first sees it)
        }
        PyObject *strong = nullptr;
        PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
        auto it = n->types.find(type);
        if (it != n->types.end() && it->second.strong != nullptr) {
            strong = it->second.strong;
            it->second.strong = nullptr;
            it->second.weak = weak;
            weak = nullptr;
        }
        PyMutex_Unlock(&n->mutex);
        Py_XDECREF(weak);
        Py_XDECREF(strong);
    }
    for (PyObject *weak : garbage) {
        Py_DECREF(weak);
    }

    if (sweep) {
        // (no reference is taken to look, and the dead weak references are let go of after the mutex)
        std::vector<PyObject *> release;
        PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
        try {
            release.reserve(n->types.size());
            for (auto it = n->types.begin(); it != n->types.end();) {
                PaalNotedType &e = it->second;
                bool dead = !e.immortal && e.strong == nullptr;
                if (dead && e.weak != nullptr) {
                    if (PyWeakref_IsDead(e.weak) == 0) {
                        dead = false;
                    } else {
                        release.push_back(e.weak);  // (reserved above: cannot fail)
                    }
                }
                if (dead) {
                    it = n->types.erase(it);
                } else {
                    ++it;
                }
            }
        } catch (...) {
            // (no memory to set the references aside in: the dead entries wait for the next sweep)
        }
        size_t twice = n->types.size() * 2;
        n->sweep_at = twice > PAAL_NOTED_TYPES_SWEEP_MIN ? twice : PAAL_NOTED_TYPES_SWEEP_MIN;
        PyMutex_Unlock(&n->mutex);
        for (PyObject *o : release) {
            Py_DECREF(o);
        }
    }
}


// The live type noted at `addr`, a new reference - or null, no error set: never noted, or gone.
PyObject *
paal_noted_type(uintptr_t addr)
{
    PaalNotedTypes *n = static_cast<PaalNotedTypes *>(_Py_atomic_load_ptr_acquire(&paal_noted_types));
    if (n == nullptr) {
        return nullptr;
    }
    PyObject *key = reinterpret_cast<PyObject *>(addr);
    PyObject *result = nullptr;
    PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
    auto it = n->types.find(key);
    if (it != n->types.end()) {
        PaalNotedType &e = it->second;
        if (e.immortal) {
            result = Py_NewRef(key);
        } else if (e.strong != nullptr) {
            result = Py_NewRef(e.strong);
        } else if (e.weak != nullptr && PyWeakref_GetRef(e.weak, &result) < 0) {
            PyErr_Clear();
            result = nullptr;
        }
    }
    PyMutex_Unlock(&n->mutex);
    return result;
}


// How many types are noted (entries, dead or alive): observability, and the tests'.
size_t
paal_noted_types_count(void)
{
    PaalNotedTypes *n = static_cast<PaalNotedTypes *>(_Py_atomic_load_ptr_acquire(&paal_noted_types));
    if (n == nullptr) {
        return 0;
    }
    PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
    size_t count = n->types.size();
    PyMutex_Unlock(&n->mutex);
    return count;
}


// Check whether `tp` has plain object.__class__ (cached or computed in pure C without running Python).
// The C-function shapes CPython calls without vectorcall (docs/43): CALL_BUILTIN_O / _FAST / _FAST_WITH_KEYWORDS on a
// builtin function, CALL_METHOD_DESCRIPTOR_O / _NOARGS / _FAST / _FAST_WITH_KEYWORDS on a method descriptor whose self
// is exactly its type - guard for guard, flags compared exactly, the machine-stack soft limit checked as CPython does
// for every non-vectorcall C call. The arguments are borrowed straight off the stack (no conversion helper, no heap
// array). Returns the result (NULL with an exception set) or PAAL_NOT_HANDLED for the general path.
static PyObject *const PAAL_NOT_HANDLED = reinterpret_cast<PyObject *>(1);
static const int PAAL_FAST_ARGS = 8;

// `object.__setattr__` - the wrapper descriptor object's dict holds for the life of the process - and CPython's
// slot_tp_setattro, the setattro of every class defining a Python-level __setattr__ (static in typeobject.c: read off a
// probe class). Set once, when the helper table is first fetched - before any generated code runs; until then the
// fast path below simply never matches.
static PyObject *paal_object_setattr = nullptr;
static setattrofunc paal_slot_tp_setattro = nullptr;

static int
paal_setattr_probe_init()
{
    if (_Py_atomic_load_ptr_acquire(&paal_object_setattr) != nullptr) {
        return 0;
    }
    PyObject *probe = PyObject_CallFunction(
        reinterpret_cast<PyObject *>(&PyType_Type), "s(O){sO}", "_paal_setattr_probe", &PyBaseObject_Type,
        "__setattr__", Py_None);
    if (probe == nullptr) {
        return -1;
    }
    paal_slot_tp_setattro = reinterpret_cast<PyTypeObject *>(probe)->tp_setattro;
    Py_DECREF(probe);
    PyObject *descr = _PyType_Lookup(&PyBaseObject_Type, &_Py_ID(__setattr__));  // borrowed; object's dict keeps it
    if (descr == nullptr || !Py_IS_TYPE(descr, &PyWrapperDescr_Type)) {
        return 0;  // (never: leave the fast path off)
    }
    _Py_atomic_store_ptr_release(&paal_object_setattr, descr);
    return 0;
}

// wrap_setattr's hackcheck (typeobject.c) for object.__setattr__, in the case it passes plainly: every type on the
// instance's tp_base chain sets attributes generically or through a Python-level __setattr__ - a frozen dataclass, any
// ordinary class. Anything else (a C type overriding tp_setattro on the way) is left to the general path, which raises.
static bool
paal_generic_setattr_ok(PyTypeObject *tp)
{
    for (PyTypeObject *b = tp; b != nullptr; b = b->tp_base) {
        if (b->tp_setattro != PyObject_GenericSetAttr && b->tp_setattro != paal_slot_tp_setattro) {
            return false;
        }
    }
    return true;
}

bool
paal_object_setattr_plain(PyTypeObject *tp)
{
    return paal_slot_tp_setattro != nullptr && paal_generic_setattr_ok(tp);
}


static PyObject *
paal_call_c(PyThreadState *tstate, PyObject *callable, _PyStackRef *args, int total_args)
{
    PyTypeObject *tp = Py_TYPE(callable);
    if (callable == _Py_atomic_load_ptr_relaxed(&paal_object_setattr) && total_args == 3) {
        // object.__setattr__(self, name, value) - how a frozen dataclass's __init__ stores each field (docs/45): the
        // slot wrapper's own steps (wrapperdescr_call, wrap_setattr) without its argument tuple
        PyObject *self = PyStackRef_AsPyObjectBorrow(args[0]);
        if (paal_generic_setattr_ok(Py_TYPE(self)) && !_Py_ReachedRecursionLimit(tstate)) {
            if (PyObject_GenericSetAttr(
                    self, PyStackRef_AsPyObjectBorrow(args[1]), PyStackRef_AsPyObjectBorrow(args[2])) < 0) {
                return nullptr;
            }
            return Py_NewRef(Py_None);
        }
        return PAAL_NOT_HANDLED;
    }
    if (callable == tstate->interp->callable_cache.list_append && total_args == 2) {
        // CALL_LIST_APPEND (docs/45): the append itself under the list's lock, taken without blocking; contended, the
        // method descriptor's own path below (its critical section waits)
        PyObject *self = PyStackRef_AsPyObjectBorrow(args[0]);
        if (PyList_Check(self) && PyMutex_LockFast(&self->ob_mutex)) {
            int err = _PyList_AppendTakeRef(
                reinterpret_cast<PyListObject *>(self), Py_NewRef(PyStackRef_AsPyObjectBorrow(args[1])));
            PyMutex_Unlock(&self->ob_mutex);
            return err ? nullptr : Py_NewRef(Py_None);  // (a failed resize released the new reference)
        }
    }
    if (tp == &PyCFunction_Type) {
        // CALL_ISINSTANCE / CALL_LEN: the builtins themselves, known by the interpreter's own callable cache - their C
        // operation called directly, without the builtin's argument parsing or result boxing
        PyInterpreterState *interp = tstate->interp;
        if (callable == interp->callable_cache.isinstance && total_args == 2) {
            int r = PyObject_IsInstance(PyStackRef_AsPyObjectBorrow(args[0]), PyStackRef_AsPyObjectBorrow(args[1]));
            if (r < 0) {
                return nullptr;
            }
            return Py_NewRef(r ? Py_True : Py_False);
        }
        if (callable == interp->callable_cache.len && total_args == 1) {
            Py_ssize_t n = PyObject_Length(PyStackRef_AsPyObjectBorrow(args[0]));
            if (n < 0) {
                return nullptr;
            }
            return PyLong_FromSsize_t(n);
        }
        int flags = PyCFunction_GET_FLAGS(callable);
        PyObject *cself = PyCFunction_GET_SELF(callable);
        PyCFunction cfunc = PyCFunction_GET_FUNCTION(callable);
        if (flags == METH_O && total_args == 1) {
            if (_Py_ReachedRecursionLimit(tstate)) {
                return PAAL_NOT_HANDLED;
            }
            return cfunc(cself, PyStackRef_AsPyObjectBorrow(args[0]));
        }
        if ((flags == METH_FASTCALL || flags == (METH_FASTCALL | METH_KEYWORDS)) && total_args <= PAAL_FAST_ARGS) {
            PyObject *argv[PAAL_FAST_ARGS + 1];
            for (int i = 0; i < total_args; i++) {
                argv[i] = PyStackRef_AsPyObjectBorrow(args[i]);
            }
            if (flags == METH_FASTCALL) {
                return _PyCFunctionFast_CAST(cfunc)(cself, argv, total_args);
            }
            return _PyCFunctionFastWithKeywords_CAST(cfunc)(cself, argv, total_args, nullptr);
        }
        return PAAL_NOT_HANDLED;
    }
    if (PyType_Check(callable) && (reinterpret_cast<PyTypeObject *>(callable)->tp_flags & Py_TPFLAGS_IMMUTABLETYPE) &&
            reinterpret_cast<PyTypeObject *>(callable)->tp_vectorcall != nullptr && total_args <= PAAL_FAST_ARGS) {
        // CALL_BUILTIN_CLASS: a builtin type's own vectorcall (int(x), str(x), list(it), ...)
        PyObject *argv[PAAL_FAST_ARGS + 1];
        for (int i = 0; i < total_args; i++) {
            argv[i] = PyStackRef_AsPyObjectBorrow(args[i]);
        }
        return reinterpret_cast<PyTypeObject *>(callable)->tp_vectorcall(
            callable, argv, static_cast<size_t>(total_args), nullptr);
    }
    if (tp == &PyMethodDescr_Type && total_args >= 1) {
        PyMethodDescrObject *descr = reinterpret_cast<PyMethodDescrObject *>(callable);
        PyMethodDef *meth = descr->d_method;
        PyObject *self = PyStackRef_AsPyObjectBorrow(args[0]);
        if (!Py_IS_TYPE(self, descr->d_common.d_type)) {
            return PAAL_NOT_HANDLED;  // a subclass instance, or a wrong type (the general path raises TypeError)
        }
        int flags = meth->ml_flags;
        if (flags == METH_O && total_args == 2) {
            if (_Py_ReachedRecursionLimit(tstate)) {
                return PAAL_NOT_HANDLED;
            }
            return meth->ml_meth(self, PyStackRef_AsPyObjectBorrow(args[1]));
        }
        if (flags == METH_NOARGS && total_args == 1) {
            if (_Py_ReachedRecursionLimit(tstate)) {
                return PAAL_NOT_HANDLED;
            }
            return meth->ml_meth(self, nullptr);
        }
        if ((flags == METH_FASTCALL || flags == (METH_FASTCALL | METH_KEYWORDS)) && total_args <= PAAL_FAST_ARGS + 1) {
            PyObject *argv[PAAL_FAST_ARGS + 1];
            for (int i = 1; i < total_args; i++) {
                argv[i - 1] = PyStackRef_AsPyObjectBorrow(args[i]);
            }
            if (flags == METH_FASTCALL) {
                return _PyCFunctionFast_CAST(meth->ml_meth)(self, argv, total_args - 1);
            }
            return _PyCFunctionFastWithKeywords_CAST(meth->ml_meth)(self, argv, total_args - 1, nullptr);
        }
    }
    return PAAL_NOT_HANDLED;
}


// (PAAL_MAX_BOUND and paal_bind_args are declared in helpers.hh so rt.cc shares them.)


// Instantiating a plain class (docs/43): CPython's CALL_ALLOC_AND_ENTER_INIT, without its per-site cache. The class
// must be what specialize.c's get_init_for_simple_managed_python_class accepts - metaclass exactly `type`, object's
// tp_new, the generic allocator, a heap type - and not abstract (object_new's own check, which allocating directly
// would skip); its __init__ (found through the type cache, as slot_tp_init finds it) a plain function taking exactly
// self and these arguments. Then: allocate, push __init__'s frame with self and the arguments MOVED in, evaluate it,
// insist on None (EXIT_INIT_CHECK's TypeError), return self. On success or error the window is consumed (callable
// closed, arguments moved); PAAL_NOT_HANDLED leaves it untouched for the general path.
static PyObject *
paal_call_class(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    int oparg,
    _PyStackRef *kwnames_slot)
{
    PyTypeObject *tp = reinterpret_cast<PyTypeObject *>(PyStackRef_AsPyObjectBorrow(window[0]));
    if (!PyStackRef_IsNull(window[1]) || tp->tp_new != PyBaseObject_Type.tp_new ||
            tp->tp_alloc != PyType_GenericAlloc ||
            (tp->tp_flags & (Py_TPFLAGS_HEAPTYPE | Py_TPFLAGS_IS_ABSTRACT)) != Py_TPFLAGS_HEAPTYPE) {
        return PAAL_NOT_HANDLED;
    }
    PyObject *init = _PyType_LookupRef(tp, &_Py_ID(__init__));
    if (init == nullptr) {
        return PyErr_Occurred() ? nullptr : PAAL_NOT_HANDLED;  // (a lookup error leaves the window to the caller)
    }
    if (Py_TYPE(init) != &PyFunction_Type || !paal_function_is_plain(init)) {
        Py_DECREF(init);
        return PAAL_NOT_HANDLED;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(reinterpret_cast<PyFunctionObject *>(init)->func_code);
    if ((code->co_flags & (CO_VARARGS | CO_VARKEYWORDS | CO_OPTIMIZED)) != CO_OPTIMIZED ||
            (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0 ||
            !_PyThreadState_HasStackSpace(tstate, code->co_framesize)) {
        Py_DECREF(init);
        return PAAL_NOT_HANDLED;
    }
    PyObject *kwnames = kwnames_slot != nullptr ? PyStackRef_AsPyObjectBorrow(*kwnames_slot) : nullptr;
    int nkw = kwnames != nullptr ? static_cast<int>(PyTuple_GET_SIZE(kwnames)) : 0;
    int nparams = oparg + 1;
    bool exact = nkw == 0 && code->co_argcount == nparams && code->co_kwonlyargcount == 0;
    _PyStackRef bound[PAAL_MAX_BOUND];
    bool from_default[PAAL_MAX_BOUND];
    if (!exact) {
        // keywords or defaults (docs/43): bind [self, args...] - window[1], the NULL self_or_null slot, is contiguous
        // with the arguments; it holds an immortal placeholder while binding, so a keyword naming `self` is a
        // duplicate (the general path's TypeError) - and binding happens BEFORE allocating, so an abandoned
        // instance never meets its __del__ without its __init__
        window[1] = PyStackRef_None;
        bool ok = paal_bind_args(reinterpret_cast<PyFunctionObject *>(init), code, window + 1, 1 + oparg - nkw,
                                 kwnames, bound, from_default);
        window[1] = PyStackRef_NULL;
        if (!ok) {
            Py_DECREF(init);
            return PAAL_NOT_HANDLED;
        }
        nparams = code->co_argcount + code->co_kwonlyargcount;
    }

    PyObject *self = PyType_GenericAlloc(tp, 0);
    if (self == nullptr) {
        if (!exact) {
            for (int j = 1; j < nparams; j++) {
                if (from_default[j]) {
                    PyStackRef_CLOSE(bound[j]);
                }
            }
        }
        Py_DECREF(init);
        return nullptr;  // the window is still the caller's: the CALL helper closes it on this error path
    }
    _PyInterpreterFrame *callee = paal_frame_push(
        tstate, PyStackRef_FromPyObjectSteal(init), code, code->co_framesize, code->co_nlocalsplus, nparams, caller);
    callee->localsplus[0] = PyStackRef_FromPyObjectNew(self);
    for (int i = 1; i < nparams; i++) {
        callee->localsplus[i] = exact ? window[1 + i] : bound[i];
    }
    _PyStackRef cls = window[0];
    caller->stackpointer = window;  // the arguments now belong to __init__'s frame
    PyStackRef_CLOSE(cls);
    if (kwnames_slot != nullptr) {
        PyStackRef_XCLOSE(*kwnames_slot);
    }

    PyObject *res = paal_rt_eval_pushed_frame(tstate, callee);
    if (res == nullptr) {
        Py_DECREF(self);
        return nullptr;
    }
    if (res != Py_None) {
        PyErr_Format(PyExc_TypeError, "__init__() should return None, not '%.200s'", Py_TYPE(res)->tp_name);
        Py_DECREF(res);
        Py_DECREF(self);
        return nullptr;
    }
    Py_DECREF(res);
    return self;
}


// Bind a call's arguments to a plain function's parameters (docs/43): ceval's initialize_locals for the shapes with
// neither *args nor **kwargs - positional arguments in order, each keyword to its parameter (past the positional-only
// ones; interned names compare by pointer, others by value), every parameter left unfilled from __defaults__ /
// __kwdefaults__. The whole binding is planned before anything moves: `bound` gets each parameter's stackref - the
// caller's argument bits (to be moved on success) or a new reference to a default (marked in from_default_out, when
// given). Any irregularity - an unknown, duplicate or positional-only keyword, too many positional arguments, a
// parameter with no value - returns false with every default reference released and the arguments untouched, for the
// general path (which raises the interpreter's exact TypeError).

bool
paal_bind_args(
    PyFunctionObject *func,
    PyCodeObject *code,
    _PyStackRef *args,
    int npos,
    PyObject *kwnames,
    _PyStackRef *bound,
    bool *from_default_out)
{
    int argcount = code->co_argcount;
    int nparams = argcount + code->co_kwonlyargcount;
    if (nparams > PAAL_MAX_BOUND || npos > argcount) {
        return false;
    }
    bool from_default[PAAL_MAX_BOUND];
    for (int j = 0; j < nparams; j++) {
        bound[j] = PyStackRef_NULL;
        from_default[j] = false;
    }
    for (int j = 0; j < npos; j++) {
        bound[j] = args[j];
    }
    PyObject **varnames = reinterpret_cast<PyTupleObject *>(code->co_localsplusnames)->ob_item;
    Py_ssize_t nkw = kwnames != nullptr ? PyTuple_GET_SIZE(kwnames) : 0;
    for (Py_ssize_t i = 0; i < nkw; i++) {
        PyObject *keyword = PyTuple_GET_ITEM(kwnames, i);
        int found = -1;
        for (int j = code->co_posonlyargcount; j < nparams; j++) {
            if (varnames[j] == keyword) {
                found = j;
                break;
            }
        }
        if (found < 0 && PyUnicode_CheckExact(keyword)) {
            for (int j = code->co_posonlyargcount; j < nparams; j++) {
                if (PyUnicode_CheckExact(varnames[j]) && PyUnicode_Compare(varnames[j], keyword) == 0) {
                    found = j;
                    break;
                }
            }
            PyErr_Clear();  // (comparing two exact str cannot fail; never leak an error from the search)
        }
        if (found < 0 || !PyStackRef_IsNull(bound[found])) {
            goto fail;
        }
        bound[found] = args[npos + i];
    }
    if (npos < argcount) {
        PyObject *defaults = func->func_defaults;
        Py_ssize_t ndefaults = defaults != nullptr ? PyTuple_GET_SIZE(defaults) : 0;
        Py_ssize_t first_default = argcount - ndefaults;
        for (int j = npos; j < argcount; j++) {
            if (!PyStackRef_IsNull(bound[j])) {
                continue;
            }
            if (j < first_default) {
                goto fail;  // missing a required argument
            }
            bound[j] = PyStackRef_FromPyObjectNew(PyTuple_GET_ITEM(defaults, j - first_default));
            from_default[j] = true;
        }
    }
    for (int j = argcount; j < nparams; j++) {
        if (!PyStackRef_IsNull(bound[j])) {
            continue;
        }
        PyObject *def = nullptr;
        if (func->func_kwdefaults == nullptr || PyDict_GetItemRef(func->func_kwdefaults, varnames[j], &def) <= 0) {
            PyErr_Clear();
            goto fail;
        }
        bound[j] = PyStackRef_FromPyObjectSteal(def);
        from_default[j] = true;
    }
    if (from_default_out != nullptr) {
        for (int j = 0; j < nparams; j++) {
            from_default_out[j] = from_default[j];
        }
    }
    return true;
fail:
    for (int j = 0; j < nparams; j++) {
        if (from_default[j]) {
            PyStackRef_CLOSE(bound[j]);
        }
    }
    return false;
}


// A plain function called directly (docs/42, 43): its frame pushed and the arguments MOVED in - exactly its positional
// parameters (CPython's CALL_PY_EXACT_ARGS), or any binding paal_bind_args can do (keywords, defaults: CALL_KW_PY and
// CALL_PY_GENERAL). The window [callable, self_or_null, args... (, kwnames)] is consumed: the caller's stackpointer
// drops to its base before anything can run. PAAL_NOT_HANDLED (window untouched) when the shape is not one of these.
static PyObject *
paal_call_function_direct(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    _PyStackRef *args,
    int total_args,
    _PyStackRef *kwnames_slot)
{
    PyFunctionObject *func = reinterpret_cast<PyFunctionObject *>(PyStackRef_AsPyObjectBorrow(window[0]));
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(func->func_code);
    if ((code->co_flags & CO_OPTIMIZED) == 0) {
        return PAAL_NOT_HANDLED;
    }
    PyObject *kwnames = kwnames_slot != nullptr ? PyStackRef_AsPyObjectBorrow(*kwnames_slot) : nullptr;
    int nkw = kwnames != nullptr ? static_cast<int>(PyTuple_GET_SIZE(kwnames)) : 0;
    if ((code->co_flags & (CO_VARARGS | CO_VARKEYWORDS)) != 0) {
        int argcount = code->co_argcount;
        int has_varargs = (code->co_flags & CO_VARARGS) != 0 ? 1 : 0;
        int has_varkw = (code->co_flags & CO_VARKEYWORDS) != 0 ? 1 : 0;
        if (nkw == 0 && code->co_kwonlyargcount == 0 && total_args >= argcount &&
                (has_varargs || total_args == argcount) &&
                _PyThreadState_HasStackSpace(tstate, code->co_framesize)) {
            PyObject *kwdict = has_varkw ? PyDict_New() : nullptr;
            if (!has_varkw || kwdict != nullptr) {
                Py_ssize_t n_varargs = total_args - argcount;
                PyObject *vartuple = has_varargs ? PyTuple_New(n_varargs) : nullptr;
                if (!has_varargs || vartuple != nullptr) {
                    int nfilled = argcount + has_varargs + has_varkw;
                    _PyInterpreterFrame *callee = paal_frame_push(
                        tstate, window[0], code, code->co_framesize, code->co_nlocalsplus, nfilled, caller);
                    for (int i = 0; i < argcount; i++) {
                        callee->localsplus[i] = args[i];
                    }
                    int slot = argcount;
                    if (has_varargs) {
                        for (Py_ssize_t i = 0; i < n_varargs; i++) {
                            PyTuple_SET_ITEM(vartuple, i, PyStackRef_AsPyObjectSteal(args[argcount + i]));
                        }
                        callee->localsplus[slot++] = PyStackRef_FromPyObjectSteal(vartuple);
                    }
                    if (has_varkw) {
                        callee->localsplus[slot] = PyStackRef_FromPyObjectSteal(kwdict);
                    }
                    caller->stackpointer = window;
                    return paal_rt_eval_pushed_frame(tstate, callee);
                }
                Py_XDECREF(kwdict);
            }
            PyErr_Clear();
        }
        // A callee that takes *args or **kwargs (docs/72): ceval's _PY_FRAME_GENERAL and _PY_FRAME_KW, with the
        // interpreter's own binding - _PyEvalFramePushAndInit, which pushes the frame and runs initialize_locals:
        // the tuple and the dict made, each TypeError the interpreter's. It takes the callable's reference and
        // every argument's, on success and on failure alike, while the window is still on the caller's visible
        // stack (as in ceval, whose stack pointer drops after it); then the window is gone, and the kwnames closed.
        // Before this the call went to the function's vectorcall: an argument array made, a reference taken to
        // each argument and to the function, and the frame evaluated through the hook.
        _PyInterpreterFrame *callee = _PyEvalFramePushAndInit(
            tstate, window[0], nullptr, args, static_cast<size_t>(total_args - nkw), kwnames, caller);
        caller->stackpointer = window;
        if (kwnames_slot != nullptr) {
            PyStackRef_XCLOSE(*kwnames_slot);
        }
        if (callee == nullptr) {
            return nullptr;
        }
        return paal_rt_eval_pushed_frame(tstate, callee);
    }
    if (!_PyThreadState_HasStackSpace(tstate, code->co_framesize)) {
        return PAAL_NOT_HANDLED;
    }
    if (nkw == 0 && code->co_argcount == total_args && code->co_kwonlyargcount == 0) {
        // the callable's reference moves to f_funcobj, each argument's to the callee's local
        _PyInterpreterFrame *callee = paal_frame_push(
            tstate, window[0], code, code->co_framesize, code->co_nlocalsplus, total_args, caller);
        for (int i = 0; i < total_args; i++) {
            callee->localsplus[i] = args[i];
        }
        // the window now belongs to the callee: drop it from the caller's visible stack before anything can run
        // (CPython's stack_pointer -= 2 + oparg), so no GC sees a value twice or after the callee releases it
        caller->stackpointer = window;
        if (kwnames_slot != nullptr) {
            PyStackRef_XCLOSE(*kwnames_slot);
        }
        return paal_rt_eval_pushed_frame(tstate, callee);
    }
    _PyStackRef bound[PAAL_MAX_BOUND];
    if (!paal_bind_args(func, code, args, total_args - nkw, kwnames, bound, nullptr)) {
        return PAAL_NOT_HANDLED;
    }
    int nparams = code->co_argcount + code->co_kwonlyargcount;
    _PyInterpreterFrame *callee = paal_frame_push(
        tstate, window[0], code, code->co_framesize, code->co_nlocalsplus, nparams, caller);
    for (int j = 0; j < nparams; j++) {
        callee->localsplus[j] = bound[j];
    }
    caller->stackpointer = window;
    if (kwnames_slot != nullptr) {
        PyStackRef_XCLOSE(*kwnames_slot);
    }
    return paal_rt_eval_pushed_frame(tstate, callee);
}


static PyObject *paal_call_kw(PyThreadState *tstate, _PyStackRef *slots, int oparg);  // (defined below)

// CALL_KW in the optimizing tier (docs/43): like paal_call_py, the window [callable, self_or_null, args..., kwnames]
// consumed on every path - a plain function (or a bound method's) bound directly (CALL_KW_PY), anything else the
// general vectorcall with the window then closed CPython's way.
static PyObject *
paal_call_kw_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg)
{
    PyObject *callable = PyStackRef_AsPyObjectBorrow(window[0]);
    if (Py_TYPE(callable) == &PyMethod_Type && PyStackRef_IsNull(window[1])) {
        PyMethodObject *method = reinterpret_cast<PyMethodObject *>(callable);
        _PyStackRef bound = window[0];
        window[1] = PyStackRef_FromPyObjectNew(method->im_self);
        window[0] = PyStackRef_FromPyObjectNew(method->im_func);
        PyStackRef_CLOSE(bound);
        callable = PyStackRef_AsPyObjectBorrow(window[0]);
    }
    int has_self = !PyStackRef_IsNull(window[1]);
    int total_args = oparg + has_self;
    _PyStackRef *args = window + 2 - has_self;
    if (Py_TYPE(callable) == &PyFunction_Type && paal_function_is_plain(callable)) {
        PyObject *res = paal_call_function_direct(tstate, caller, window, args, total_args, &window[2 + oparg]);
        if (res != PAAL_NOT_HANDLED) {
            return res;
        }
    }
    if (Py_TYPE(callable) == &PyType_Type) {
        PyObject *res = paal_call_class(tstate, caller, window, oparg, &window[2 + oparg]);
        if (res != PAAL_NOT_HANDLED) {
            if (res == nullptr && caller->stackpointer != window) {
                // failed before the window was consumed (allocation, lookup): close it here
                for (int i = 3 + oparg - 1; i >= 0; i--) {
                    _PyStackRef tmp = window[i];
                    window[i] = PyStackRef_NULL;
                    PyStackRef_XCLOSE(tmp);
                }
                caller->stackpointer = window;
            }
            return res;
        }
    }
    PyObject *res = paal_call_kw(tstate, window, oparg);
    for (int i = 3 + oparg - 1; i >= 0; i--) {
        _PyStackRef tmp = window[i];
        window[i] = PyStackRef_NULL;
        PyStackRef_XCLOSE(tmp);
    }
    caller->stackpointer = window;
    return res;
}


PyObject *
paal_helpers_call_kw_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg)
{
    return paal_call_kw_py(tstate, caller, window, oparg);
}


// CALL in the optimizing tier (docs/42). A plain Python function called with exactly its positional parameters takes
// CPython's CALL_PY_EXACT_ARGS shape: push the callee's frame on the data stack and MOVE the arguments into it - no
// argument array, no refcount traffic, no vectorcall dispatch - then evaluate it through the installed eval-frame hook
// (paal's: native code if compiled). Anything else - another callable type, a function needing defaults, keywords or
// *args, no room left in the data-stack chunk - is the general vectorcall. Either way the window [callable,
// self_or_null, args...] is CONSUMED: on return, success or error, each slot has been moved or closed and the caller's
// stackpointer is the window's base. Returns an owned result or NULL.
static PyObject *
paal_call_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg)
{
    PyObject *callable = PyStackRef_AsPyObjectBorrow(window[0]);
    if (Py_TYPE(callable) == &PyMethod_Type && PyStackRef_IsNull(window[1])) {
        // a bound method (CPython's CALL_BOUND_METHOD_EXACT_ARGS / _EXPAND_METHOD): its function becomes the callable
        // and its self the self_or_null, each slot overwritten before the method is closed (docs/42)
        PyMethodObject *method = reinterpret_cast<PyMethodObject *>(callable);
        _PyStackRef bound = window[0];
        window[1] = PyStackRef_FromPyObjectNew(method->im_self);
        window[0] = PyStackRef_FromPyObjectNew(method->im_func);
        PyStackRef_CLOSE(bound);
        callable = PyStackRef_AsPyObjectBorrow(window[0]);
    }
    int has_self = !PyStackRef_IsNull(window[1]);
    int total_args = oparg + has_self;
    _PyStackRef *args = window + 2 - has_self;

    if (Py_TYPE(callable) == &PyType_Type) {
        PyObject *res = paal_call_class(tstate, caller, window, oparg, nullptr);
        if (res != PAAL_NOT_HANDLED) {
            if (res == nullptr && caller->stackpointer != window) {
                // failed before the window was consumed (allocation, lookup): close it here
                for (int i = 2 + oparg - 1; i >= 0; i--) {
                    _PyStackRef tmp = window[i];
                    window[i] = PyStackRef_NULL;
                    PyStackRef_XCLOSE(tmp);
                }
                caller->stackpointer = window;
            }
            return res;
        }
    }

    if (Py_TYPE(callable) == &PyFunction_Type && paal_function_is_plain(callable)) {
        PyObject *res = paal_call_function_direct(tstate, caller, window, args, total_args, nullptr);
        if (res != PAAL_NOT_HANDLED) {
            return res;
        }
    }

    PyObject *res = paal_call_c(tstate, callable, args, total_args);
    if (res == PAAL_NOT_HANDLED) {
        res = paal_call(tstate, window, oparg);
    }
    // close the window CPython's way (docs/42): each slot overwritten with NULL before its value is closed, while the
    // rest stay visible; then pop it
    for (int i = 2 + oparg - 1; i >= 0; i--) {
        _PyStackRef tmp = window[i];
        window[i] = PyStackRef_NULL;
        PyStackRef_XCLOSE(tmp);
    }
    caller->stackpointer = window;
    return res;
}


PyObject *
paal_helpers_call_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg)
{
    return paal_call_py(tstate, caller, window, oparg);
}


// CALL_KW: like paal_call, but the slot after the oparg args is a kwnames tuple. The last len(kwnames) of the argument
// window are the keyword values (named by kwnames); the rest are positional. Owned result or NULL.
static PyObject *
paal_call_kw(PyThreadState *tstate, _PyStackRef *slots, int oparg)
{
    (void)tstate;
    PyObject *callable = PyStackRef_AsPyObjectBorrow(slots[0]);
    PyObject *kwnames = PyStackRef_AsPyObjectBorrow(slots[2 + oparg]);

    _PyStackRef *arguments = slots + 2;
    int total_args = oparg;
    if (!PyStackRef_IsNull(slots[1])) {
        arguments = slots + 1;  // self becomes arguments[0]
        total_args += 1;
    }

    PAAL_STACKREFS_TO_PYOBJECTS(arguments, total_args, args_o);
    if (args_o == nullptr) {
        return nullptr;
    }

    Py_ssize_t nkw = PyTuple_GET_SIZE(kwnames);
    PyObject *res = PyObject_Vectorcall(
        callable, args_o,
        static_cast<size_t>(total_args - static_cast<int>(nkw)) | PY_VECTORCALL_ARGUMENTS_OFFSET, kwnames);
    PAAL_STACKREFS_TO_PYOBJECTS_CLEANUP(args_o);
    return res;
}


// CALL_FUNCTION_EX: f(*callargs, **kwargs). The window is a fixed four slots [func, null, callargs, kwargs]; kwargs is
// a PUSH_NULL when the call has no `**`. Folds in _MAKE_CALLARGS_A_TUPLE (coerce a non-tuple callargs to a tuple, with
// ceval's exact "argument after * must be iterable" rewrite) then PyObject_Call. Like paal_call, it leaves the input
// stackrefs live - the generated code closes them on success, frame teardown on error. Owned result or NULL.
//
// A Python function, or a bound method of one, called with a tuple and no keywords - `f(*args)`, and
// `f(*args, **kwargs)` with the dict empty - has its frame pushed here (docs/72): ceval's _PY_FRAME_EX, which ceval
// itself cannot take under an eval-frame hook, so that every such call went PyObject_Call -> the method's vectorcall
// -> the function's -> _PyEval_Vector -> the hook. The frame gets a reference of its own to the function, to a
// method's self and to each of the tuple's items (as _PyEvalFramePushAndInit_Ex gives it), bound by the
// interpreter's initialize_locals - so a callee with defaults, *args or **kwargs of its own is bound as the
// interpreter binds it, and a wrong count is its TypeError - and is evaluated as any frame we push is. The window
// is not touched: its contract with the generated code is the general path's.
static const Py_ssize_t PAAL_EX_ARGS = 8;

static PyObject *
paal_call_function_ex(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *slots)
{
    PyObject *func = PyStackRef_AsPyObjectBorrow(slots[0]);
    PyObject *callargs = PyStackRef_AsPyObjectBorrow(slots[2]);
    PyObject *kwargs = PyStackRef_IsNull(slots[3]) ? nullptr : PyStackRef_AsPyObjectBorrow(slots[3]);

    PyObject *const *items = nullptr;
    Py_ssize_t nargs = -1;
    if (PyTuple_CheckExact(callargs)) {
        Py_ssize_t sz = PyTuple_GET_SIZE(callargs);
        if (sz <= PAAL_EX_ARGS) {
            items = _PyTuple_ITEMS(callargs);
            nargs = sz;
        }
    }
    else if (PyList_CheckExact(callargs) &&
            _Py_IsOwnedByCurrentThread(callargs) && !_PyObject_GC_IS_SHARED(callargs)) {
        Py_ssize_t sz = PyList_GET_SIZE(callargs);
        if (sz <= PAAL_EX_ARGS) {
            items = _PyList_ITEMS(callargs);
            nargs = sz;
        }
    }
    if (nargs >= 0 &&
            (kwargs == nullptr || (PyDict_CheckExact(kwargs) && PyDict_GET_SIZE(kwargs) == 0))) {
        PyObject *target = func;
        PyObject *self = nullptr;
        if (Py_TYPE(func) == &PyMethod_Type) {
            target = reinterpret_cast<PyMethodObject *>(func)->im_func;
            self = reinterpret_cast<PyMethodObject *>(func)->im_self;
        }
        if (Py_TYPE(target) == &PyFunction_Type && paal_function_is_plain(target)) {
            PyCodeObject *code = reinterpret_cast<PyCodeObject *>(
                reinterpret_cast<PyFunctionObject *>(target)->func_code);
            if ((code->co_flags & CO_OPTIMIZED) != 0) {
                _PyStackRef args[PAAL_EX_ARGS + 1];
                Py_ssize_t n = 0;
                if (self != nullptr) {
                    args[n++] = PyStackRef_FromPyObjectNew(self);
                }
                for (Py_ssize_t i = 0; i < nargs; i++) {
                    args[n++] = PyStackRef_FromPyObjectNew(items[i]);
                }
                if ((code->co_flags & (CO_VARARGS | CO_VARKEYWORDS)) == 0 && code->co_kwonlyargcount == 0 &&
                        code->co_argcount == n && _PyThreadState_HasStackSpace(tstate, code->co_framesize)) {
                    _PyInterpreterFrame *callee = paal_frame_push(
                        tstate, PyStackRef_FromPyObjectNew(target), code, code->co_framesize, code->co_nlocalsplus,
                        static_cast<int>(n), caller);
                    for (Py_ssize_t i = 0; i < n; i++) {
                        callee->localsplus[i] = args[i];
                    }
                    return paal_rt_eval_pushed_frame(tstate, callee);
                }
                _PyInterpreterFrame *callee = _PyEvalFramePushAndInit(
                    tstate, PyStackRef_FromPyObjectNew(target), nullptr, args, static_cast<size_t>(n), nullptr,
                    caller);
                if (callee == nullptr) {
                    return nullptr;  // (every reference taken above was consumed)
                }
                return paal_rt_eval_pushed_frame(tstate, callee);
            }
        }
    }

    PyObject *tuple = nullptr;
    if (!PyTuple_CheckExact(callargs)) {
        if (_Py_Check_ArgsIterable(tstate, func, callargs) < 0) {  // ceval's "argument after * must be iterable" rewrite
            return nullptr;
        }
        tuple = PySequence_Tuple(callargs);
        if (tuple == nullptr) {
            return nullptr;
        }
        callargs = tuple;  // a local owned tuple; the original non-tuple callargs stays on the stack, closed as usual
    }

    PyObject *res = PyObject_Call(func, callargs, kwargs);
    Py_XDECREF(tuple);
    return res;
}


PyObject *
paal_helpers_call_ex(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window)
{
    return paal_call_function_ex(tstate, caller, window);
}


// The slow half of _Py_TryIncrefCompareStackRef, for the attribute inline cache (docs/39): the generated code handles a
// deferred, immortal or owned-by-this-thread value inline; anything else lands here - an atomic shared-count increment
// that must then re-check the slot still holds `op` (another thread may have replaced, and freed, it). Returns the new
// stackref's bits, or 0 if the value moved (the generated code then takes the generic path).
static uintptr_t
paal_try_incref_compare(PyObject **src, PyObject *op)
{
    _PyStackRef out;
    if (!_Py_TryIncrefCompareStackRef(src, op, &out)) {
        return 0;
    }
    return out.bits;
}


// The strong variant (docs/40), for values held where the GC's frame scan cannot see them - an inlined body's scratch
// frame and registers: always an owned reference, so a deferred object is incref'd rather than pushed tagged (a tagged
// reference to it is only kept alive by being on a frame's visible stack). _Py_TryIncrefCompare: the shared-count
// increment plus the re-check that `src` still holds `op`. Returns op (owned), or 0 if the value moved.
static PyObject *
paal_try_incref_compare_strong(PyObject **src, PyObject *op)
{
    return _Py_TryIncrefCompare(src, op) ? op : nullptr;
}


static int
paal_rt_set_helper_addr(PyObject *dict, const char *name, uintptr_t addr)
{
    PyObject *value = PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(addr));
    if (value == nullptr) {
        return -1;
    }

    int result = PyDict_SetItemString(dict, name, value);
    Py_DECREF(value);
    return result;
}


PyObject *
paal_rt_get_helper_addrs(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    if (paal_setattr_probe_init() < 0) {
        return nullptr;
    }

    PyObject *dict = PyDict_New();
    if (dict == nullptr) {
        return nullptr;
    }

    struct HelperEntry {
        const char *name;
        uintptr_t addr;
    };
#define H(name, sym) {name, reinterpret_cast<uintptr_t>(sym)}
    static const HelperEntry entries[] = {
        // Low-level unit-test helpers
        H("return_42", paal_helper_return_42),
        H("incref", paal_helper_incref),
        H("decref", paal_helper_decref),
        H("binary_add", paal_helper_binary_add),
        H("load_fast_newref", paal_helper_load_fast_newref),
        H("load_const_newref", paal_helper_load_const_newref),
        H("code_state_matches_frame", paal_helper_code_state_matches_frame),

        // Refcounts
        H("paal_close_shared_quiet", paal_close_shared_quiet),
        H("paal_try_incref_compare", paal_try_incref_compare),
        H("paal_try_incref_compare_strong", paal_try_incref_compare_strong),

        // HIR direct entries, spliced-callee frames & noted-types primitive
        H("paal_hir_push_callee", paal_hir_push_callee),
        H("paal_hir_leave_callee", paal_hir_leave_callee),
        H("paal_hir_own_pushed", paal_hir_own_pushed),
        H("paal_hir_finish_pushed", paal_hir_finish_pushed),
        H("paal_hir_frameless_push_deopt", paal_hir_frameless_push_deopt),
        H("paal_hir_frameless_finish", paal_hir_frameless_finish),
        H("paal_hir_note_resume", paal_hir_note_resume),
        H("paal_hir_direct_deopt", paal_hir_direct_deopt),
        H("paal_hir_direct_leave", paal_hir_direct_leave),
        H("paal_hir_gen_ended", paal_hir_gen_ended),
        H("paal_hir_send_ended", paal_hir_send_ended),
        H("paal_feedback_note_type", paal_feedback_note_type),

        // Calls (general fallback shims shared with rt.cc)
        H("paal_call_py", paal_rt_call_py),
        H("paal_call_kw_py", paal_rt_call_kw_py),
        H("paal_call_function_ex", paal_call_function_ex),
        H("paal_rt_call_vec", paal_rt_call_vec),
        H("paal_rt_call_ex", paal_rt_call_ex),
        H("paal_rt_call_map_ctor", paal_rt_call_map_ctor),

        // Watched globals refill (touches C++ PaalGlobalWatch bloom/watcher registry)
        H("paal_global_watch_refill_in", paal_global_watch_refill_in),
    };
#undef H

    // NB: raw exported CPython symbols the generated code calls directly (PyObject_Format, PyNumber_Negative,
    // PyObject_GetIter, the _PyEval_BinaryOps dispatch table, ...) are NOT registered here - paal.symbols resolves
    // them via ctypes.pythonapi at compile time. The helper table holds only our own `paal_*` runtime shims.
    for (const HelperEntry &e : entries) {
        if (paal_rt_set_helper_addr(dict, e.name, e.addr) < 0) {
            Py_DECREF(dict);
            return nullptr;
        }
    }

    return dict;
}
