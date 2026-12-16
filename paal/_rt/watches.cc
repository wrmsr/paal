#include "python.hh"

#include <new>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "raii.hh"
#include "rt.hh"
#include "watches.hh"

#include "internal/pycore_critical_section.h"  // Py_BEGIN_CRITICAL_SECTION2 (global watch fill)
#include "internal/pycore_dict.h"              // DK_UNICODE_ENTRIES (global watch fill)
#include "internal/pycore_interp_structs.h"    // PyInterpreterState::type_watchers, active_func_watchers
#include "internal/pycore_lazyimportobject.h"  // PyLazyImport_CheckExact
#include "internal/pycore_lock.h"              // PyMutex_LockFlags
#include "internal/pycore_pystate.h"           // _PyEval_StopTheWorld, _PyEval_StartTheWorld
#include "internal/pycore_typeobject.h"        // _PyType_LookupRef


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
    PyMutex mutex = {};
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
    return (
        ((_Py_atomic_load_uint64_acquire(&w->bloom[b1 >> 6]) & (UINT64_C(1) << (b1 & 63))) != 0) &&
        ((_Py_atomic_load_uint64_acquire(&w->bloom[b2 >> 6]) & (UINT64_C(1) << (b2 & 63))) != 0)
    );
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
static const uint64_t PAAL_GLOBAL_REF_IMMORTAL = 1;  // (== Py_TAG_REFCNT: the word is the stackref)
static const uint64_t PAAL_GLOBAL_REF_DEFERRED = 3;
static_assert(PAAL_GLOBAL_REF_IMMORTAL == Py_TAG_REFCNT, "an immortal's cell word is its stackref");
static int paal_global_watcher_id = -1;
static int paal_global_watch_init = 0;
static PaalGlobalWatch *paal_global_watch = nullptr;  // allocated once, never freed (watchers fire to the very end)


static void
paal_watched_name_clear(PaalWatchedName &wn)
{
    for (uint64_t *ref : wn.refs) {
        _Py_atomic_store_uint64(ref, 0);  // (sequentially consistent: the compare half of a reader's increment sees it)
    }
}


static int
paal_global_watcher(
    PyDict_WatchEvent event,
    PyObject *dict,
    PyObject *key,
    PyObject *Py_UNUSED(new_value)
) {
    PaalGlobalWatch *w = static_cast<PaalGlobalWatch *>(_Py_atomic_load_ptr_acquire(&paal_global_watch));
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
paal_global_watch_register(
    PaalGlobalWatch *w,
    PyObject *dict,
    PyObject *name,
    Py_hash_t hash,
    uint64_t *ref
) {
    try {
        auto [it, fresh] = w->dicts.try_emplace(dict);
        if (fresh && PyDict_Watch(_Py_atomic_load_int_relaxed(&paal_global_watcher_id), dict) < 0) {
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
paal_global_watch_fill(
    PyDictObject *globals,
    PyDictObject *builtins,
    PyObject *name,
    PaalGlobalCell *cell
) {
    PaalGlobalWatch *w = static_cast<PaalGlobalWatch *>(_Py_atomic_load_ptr_acquire(&paal_global_watch));
    if (
        w == nullptr ||
        _Py_atomic_load_int_acquire(&paal_global_watcher_id) < 0 ||
        !PyUnicode_CHECK_INTERNED(name) ||
        !_Py_IsImmortal(name)
    ) {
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
    if (value != nullptr && !PyLazyImport_CheckExact(value)) {
        uint64_t bits = reinterpret_cast<uintptr_t>(value);
        if (_Py_IsImmortal(value)) {
            bits |= PAAL_GLOBAL_REF_IMMORTAL;
        }
        else if (_PyObject_HasDeferredRefcount(value)) {
            bits |= PAAL_GLOBAL_REF_DEFERRED;
        }
        else {
            // Enable lock-free `_Py_TryIncrefCompare` from non-owner threads reading this watched global cell.
            _PyObject_SetMaybeWeakref(value);
        }
        PyMutex_LockFlags(&w->mutex, _Py_LOCK_DONT_DETACH);
        // (the builtin form is watched in both: the name appearing in globals shadows it)
        bool ok = (
            paal_global_watch_register(w, reinterpret_cast<PyObject *>(globals), name, hash, &cell->ref) &&
            (
                !from_builtins ||
                paal_global_watch_register(w, reinterpret_cast<PyObject *>(builtins), name, hash, &cell->ref)
            )
         );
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
void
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
    PaalGlobalWatch *w = static_cast<PaalGlobalWatch *>(_Py_atomic_load_ptr_acquire(&paal_global_watch));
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
    if (_Py_atomic_load_int_acquire(&paal_global_watch_init) != 0) {
        return _Py_atomic_load_int_relaxed(&paal_global_watcher_id) >= 0;
    }
    static PyMutex once;
    PyMutex_LockFlags(&once, _Py_LOCK_DONT_DETACH);
    if (_Py_atomic_load_int_relaxed(&paal_global_watch_init) == 0) {
        PaalGlobalWatch *w = new (std::nothrow) PaalGlobalWatch();
        if (w != nullptr) {
            _Py_atomic_store_ptr_release(&paal_global_watch, w);
            int id = PyDict_AddWatcher(paal_global_watcher);
            if (id < 0) {
                PyErr_Clear();
            }
            _Py_atomic_store_int_release(&paal_global_watcher_id, id);
            _Py_atomic_store_int_release(&paal_global_watch_init, 1);
        }
    }
    PyMutex_Unlock(&once);
    return _Py_atomic_load_int_acquire(&paal_global_watch_init) != 0 &&
        _Py_atomic_load_int_relaxed(&paal_global_watcher_id) >= 0;
}


// === Watcher-driven compile dependencies (dict keys, types, functions) ===


// Each compiled artifact that elides invariant guards owns one PaalDepBlock whose first word (`valid`, initialized to
// 1) is registered with CPython's dict, type, and function watchers. Any mutation of a watched dict key, type (or base
// type), or function atomically zeroes `valid` to 0. Compiled code checks `*(uint64_t *)addr != 0` at entry and after
// clobbering call-outs instead of executing per-site GuardGlobal / GuardFunction / GuardClassVersion / tp_version_tag
// checks.

struct PaalTypeWatch {
    PyMutex mutex = {};
    std::unordered_map<PyTypeObject *, std::unordered_set<uint64_t *>> types;
};

struct PaalFuncWatch {
    PyMutex mutex = {};
    std::unordered_map<PyFunctionObject *, std::unordered_set<uint64_t *>> funcs;
    uintptr_t count = 0;  // relaxed fast-path gate for MODIFY_* events when empty
};

static int paal_type_watcher_id = -1;
static int paal_type_watch_init = 0;
static PaalTypeWatch *paal_type_watch = nullptr;
static int paal_func_watcher_id = -1;
static int paal_func_watch_init = 0;
static PaalFuncWatch *paal_func_watch = nullptr;


static int
paal_type_watcher(PyTypeObject *type)
{
    PaalTypeWatch *tw = static_cast<PaalTypeWatch *>(_Py_atomic_load_ptr_acquire(&paal_type_watch));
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
    if (_Py_atomic_load_int_acquire(&paal_type_watch_init) != 0) {
        return _Py_atomic_load_int_relaxed(&paal_type_watcher_id) >= 0;
    }
    PyInterpreterState *interp = PyInterpreterState_Get();
    PaalTypeWatch *tw = new (std::nothrow) PaalTypeWatch();
    if (tw == nullptr) {
        return false;
    }
    bool need_delete = false;
    // PyType_AddWatcher writes interp->type_watchers[] non-atomically without a lock (Objects/typeobject.c); stop
    // the world for this one-time registration so concurrent PyType_Modified calls never race with it.
    _PyEval_StopTheWorld(interp);
    if (_Py_atomic_load_int_relaxed(&paal_type_watch_init) == 0) {
        _Py_atomic_store_ptr_release(&paal_type_watch, tw);
        int id = -1;
        for (int i = 1; i < TYPE_MAX_WATCHERS; i++) {
            if (interp->type_watchers[i] == nullptr) {
                id = PyType_AddWatcher(paal_type_watcher);
                break;
            }
        }
        _Py_atomic_store_int_release(&paal_type_watcher_id, id);
        _Py_atomic_store_int_release(&paal_type_watch_init, 1);
    }
    else {
        need_delete = true;
    }
    _PyEval_StartTheWorld(interp);
    if (need_delete) {
        delete tw;
    }
    return _Py_atomic_load_int_acquire(&paal_type_watcher_id) >= 0;
}


static int
paal_func_watcher(PyFunction_WatchEvent event, PyFunctionObject *func, PyObject *Py_UNUSED(new_value))
{
    // CREATE (0) and DESTROY (1): watched functions are pinned by DepSet until unregistered, so only MODIFY_* matter.
    if (__builtin_expect(event < PyFunction_EVENT_MODIFY_CODE, 1)) {
        return 0;
    }
    PaalFuncWatch *fw = static_cast<PaalFuncWatch *>(_Py_atomic_load_ptr_acquire(&paal_func_watch));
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
    if (_Py_atomic_load_int_acquire(&paal_func_watch_init) != 0) {
        return _Py_atomic_load_int_relaxed(&paal_func_watcher_id) >= 0;
    }
    PyInterpreterState *interp = PyInterpreterState_Get();
    PaalFuncWatch *fw = new (std::nothrow) PaalFuncWatch();
    if (fw == nullptr) {
        return false;
    }
    fw->count = 0;
    bool need_delete = false;
    // PyFunction_AddWatcher writes interp->func_watchers[] and active_func_watchers non-atomically without a lock
    // (Objects/funcobject.c); stop the world for this one-time registration so concurrent PyFunction_New/func_dealloc
    // calls on other threads never race with it.
    _PyEval_StopTheWorld(interp);
    if (_Py_atomic_load_int_relaxed(&paal_func_watch_init) == 0) {
        _Py_atomic_store_ptr_release(&paal_func_watch, fw);
        int id = -1;
        if (interp->active_func_watchers != 0xFF) {
            id = PyFunction_AddWatcher(paal_func_watcher);
        }
        _Py_atomic_store_int_release(&paal_func_watcher_id, id);
        _Py_atomic_store_int_release(&paal_func_watch_init, 1);
    }
    else {
        need_delete = true;
    }
    _PyEval_StartTheWorld(interp);
    if (need_delete) {
        delete fw;
    }
    return _Py_atomic_load_int_acquire(&paal_func_watcher_id) >= 0;
}


struct PaalDepDictKey {
    PyObject *dict;
    Py_hash_t hash;
    PyObject *name;
};

struct PaalDepBlock {
    uint64_t valid = 1;  // first field: address of block == address of valid word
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
    PaalGlobalWatch *gw = static_cast<PaalGlobalWatch *>(_Py_atomic_load_ptr_acquire(&paal_global_watch));
    if (!b->dict_keys.empty() && gw != nullptr) {
        PaalGlobalWatch *w = gw;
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
    PaalTypeWatch *tw_cur = static_cast<PaalTypeWatch *>(_Py_atomic_load_ptr_acquire(&paal_type_watch));
    if (!b->types.empty() && tw_cur != nullptr) {
        PaalTypeWatch *tw = tw_cur;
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
    PaalFuncWatch *fw_cur = static_cast<PaalFuncWatch *>(_Py_atomic_load_ptr_acquire(&paal_func_watch));
    if (!b->funcs.empty() && fw_cur != nullptr) {
        PaalFuncWatch *fw = fw_cur;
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
paal_deps_watch_global(
    uintptr_t addr,
    PyObject *globals,
    PyObject *builtins,
    PyObject *name,
    PyObject *expected
) {
    PaalDepBlock *b = reinterpret_cast<PaalDepBlock *>(addr);
    if (
        b == nullptr ||
        expected == nullptr ||
        !paal_global_watch_available() ||
        !PyDict_CheckExact(globals) ||
        !PyDict_CheckExact(builtins) ||
        !PyUnicode_CheckExact(name) ||
        !PyUnicode_CHECK_INTERNED(name) ||
        !_Py_IsImmortal(name)
    ) {
        return 0;
    }
    PaalGlobalWatch *w = static_cast<PaalGlobalWatch *>(_Py_atomic_load_ptr_acquire(&paal_global_watch));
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
    if (value != nullptr && value == expected && !PyLazyImport_CheckExact(value)) {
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
    if (PyType_Watch(_Py_atomic_load_int_relaxed(&paal_type_watcher_id), cls_obj) < 0) {
        PyErr_Clear();
        return 0;
    }
    PaalTypeWatch *tw = static_cast<PaalTypeWatch *>(_Py_atomic_load_ptr_acquire(&paal_type_watch));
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
    PaalFuncWatch *fw = static_cast<PaalFuncWatch *>(_Py_atomic_load_ptr_acquire(&paal_func_watch));
    bool ok = false;
    PyMutex_LockFlags(&fw->mutex, _Py_LOCK_DONT_DETACH);
    try {
        auto &refs = fw->funcs[fn];
        bool inserted = refs.insert(&b->valid).second;
        _Py_atomic_store_uintptr_relaxed(&fw->count, fw->funcs.size());
        if (
            fn->func_code == expected_code &&
            fn->func_defaults == want_defs &&
            fn->func_kwdefaults == want_kwdefs &&
            paal_function_is_plain(func_obj) &&
            (expected_version == 0 || _Py_atomic_load_uint32_relaxed(&fn->func_version) == expected_version)
        ) {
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



// ABC / _SpecialGenericAlias one-time setup state (docs/60, 93, 97). All runtime lookup, caching, and isinstance /
// issubclass / load_class fast paths live in pure-Python MIR stubs (`paal/llpy/typechecks.py`), which read this state
// struct directly.
static PaalAbcSgaState paal_abc_sga_state = {
    nullptr,
    0,
    0,
    nullptr,
    nullptr,
    nullptr,
    nullptr,
    nullptr,
    -1,
};
static PyMutex paal_abc_setup_mutex;

// _abc.c's module state (CPython 3.15): the counter is its second field. paal_abc_setup checks both fields against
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
    uint64_t token
) {
    PyMutex_Lock(&paal_abc_setup_mutex);
    if (paal_abc_sga_state.abc_meta == nullptr) {
        PaalAbcModuleState *state = PyModule_Check(abc_module) ?
            static_cast<PaalAbcModuleState *>(PyModule_GetState(abc_module)) : nullptr;
        if (
            state != nullptr &&
            state->abc_data_type == data_type &&
            _Py_atomic_load_uint64(&state->abc_invalidation_counter) == token
        ) {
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
    bool remembering = (
        paal_abc_sga_state.abc_counter != nullptr &&
        paal_abc_sga_state.abc_meta == meta &&
        paal_abc_sga_state.abc_meta_version == version &&
        paal_abc_sga_state.abc_check == check
    );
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
            if (
                (sga_type->tp_flags & (Py_TPFLAGS_INLINE_VALUES | Py_TPFLAGS_HEAPTYPE)) ==
                    (Py_TPFLAGS_INLINE_VALUES | Py_TPFLAGS_HEAPTYPE)
            ) {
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
    *value_off_out = (
        sga->tp_basicsize +
        static_cast<Py_ssize_t>(offsetof(PyDictValues, values)) +
        paal_abc_sga_state.sga_origin_idx * static_cast<Py_ssize_t>(sizeof(PyObject *))
    );
    *valid_off_out = sga->tp_basicsize + static_cast<Py_ssize_t>(offsetof(PyDictValues, valid));
    return true;
}
