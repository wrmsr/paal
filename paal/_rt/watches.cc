#include "python.hh"

#include <string.h>

#include <new>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "raii.hh"
#include "registry.hh"
#include "rt.hh"
#include "watches.hh"

#include "internal/pycore_critical_section.h"  // Py_BEGIN_CRITICAL_SECTION2 (global watch fill)
#include "internal/pycore_dict.h"              // DK_UNICODE_ENTRIES (global watch fill)
#include "internal/pycore_interp_structs.h"    // PyInterpreterState::type_watchers, active_func_watchers
#include "internal/pycore_lazyimportobject.h"  // PyLazyImport_CheckExact
#include "internal/pycore_lock.h"              // PyMutex_LockFlags
#include "internal/pycore_pystate.h"           // _PyEval_StopTheWorld, _PyEval_StartTheWorld
#include "internal/pycore_typeobject.h"        // _PyType_LookupRef


namespace rt {


// The entry index of `name` in a combined unicode-keyed table, or -1. Under the owning dict's critical section, so the
// entries cannot move; deleted entries have a NULL key. Comparing two exact str cannot run Python code.
static Py_ssize_t
unicode_keys_index(PyDictKeysObject *keys, PyObject *name)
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
// A name whose value keeps changing: for one-shot invalidation watches (`DepBlock::valid` and builtin-shadowed cells),
// past PAAL_GLOBAL_WATCH_MAX_MUTATIONS events the name leaves the watch. For `ReadGlobal` cells backed by a live entry
// in `globals` (`live_refs`), `PyDict_EVENT_MODIFIED` directly updates the cell word with the encoded `new_value`
// under the dict's critical section (before `old_value` is decref'd), so hot mutable globals stay lock-free and
// frameless across unbounded mutations without zeroing, refilling, or triggering deopt storms.
struct WatchedName {
    PyObject *name;                           // an interned, immortal str: compared by identity, no reference held
    std::unordered_set<uint64_t *> refs;      // one-shot invalidation words (DepBlock::valid, builtin/shadow cells)
    std::unordered_set<uint64_t *> live_refs; // GlobalCell::ref words live-updated on MODIFIED (globals dict only)
    uint32_t mutations;                       // watcher events seen for one-shot `refs`
};

struct WatchedDict {
    std::unordered_map<Py_hash_t, std::vector<WatchedName>> names;
};

static const size_t WATCH_BLOOM_WORDS = 64;  // 4096 bits (512 bytes, fits in L1)

struct GlobalWatch {
    // Lockless 4096-bit bloom filter of (dict, key_hash) pairs that currently have at least one active ref cell.
    // Rebuilt atomically word-by-word under `mutex` so live bits never observe transient 0s.
    uint64_t bloom[WATCH_BLOOM_WORDS] = {};
    // never held across anything that can run Python, collect, or stop the world; taken without detaching, so a
    // holder of a dict's critical section keeps it while waiting
    PyMutex mutex = {};
    std::unordered_map<PyObject *, WatchedDict> dicts;
};

static inline void
watch_bloom_bits(PyObject *dict, Py_hash_t hash, size_t &b1, size_t &b2)
{
    uint64_t h = (reinterpret_cast<uintptr_t>(dict) * UINT64_C(0x9E3779B97F4A7C15)) ^
        (static_cast<uint64_t>(hash) * UINT64_C(0xBF58476D1CE4E5B9));
    h ^= h >> 30;
    h *= UINT64_C(0x94D049BB133111EB);
    b1 = static_cast<size_t>(h & 4095);
    b2 = static_cast<size_t>((h >> 12) & 4095);
}

static inline void
watch_bloom_set(GlobalWatch *w, PyObject *dict, Py_hash_t hash)
{
    size_t b1, b2;
    watch_bloom_bits(dict, hash, b1, b2);
    uint64_t w1 = _Py_atomic_load_uint64_relaxed(&w->bloom[b1 >> 6]) | (UINT64_C(1) << (b1 & 63));
    _Py_atomic_store_uint64_release(&w->bloom[b1 >> 6], w1);
    uint64_t w2 = _Py_atomic_load_uint64_relaxed(&w->bloom[b2 >> 6]) | (UINT64_C(1) << (b2 & 63));
    _Py_atomic_store_uint64_release(&w->bloom[b2 >> 6], w2);
}

static inline bool
watch_bloom_may_contain(const GlobalWatch *w, PyObject *dict, Py_hash_t hash)
{
    size_t b1, b2;
    watch_bloom_bits(dict, hash, b1, b2);
    return (
        ((_Py_atomic_load_uint64_acquire(&w->bloom[b1 >> 6]) & (UINT64_C(1) << (b1 & 63))) != 0) &&
        ((_Py_atomic_load_uint64_acquire(&w->bloom[b2 >> 6]) & (UINT64_C(1) << (b2 & 63))) != 0)
    );
}

static void
watch_bloom_rebuild(GlobalWatch *w)
{
    // Caller holds w->mutex. Build new mask on stack and publish word-by-word so any bit that stays 1 is never
    // transiently cleared for concurrent lockless readers.
    uint64_t tmp[WATCH_BLOOM_WORDS] = {};
    for (const auto &d : w->dicts) {
        for (const auto &kv : d.second.names) {
            for (const WatchedName &wn : kv.second) {
                if (!wn.refs.empty() || !wn.live_refs.empty()) {
                    size_t b1, b2;
                    watch_bloom_bits(d.first, kv.first, b1, b2);
                    tmp[b1 >> 6] |= UINT64_C(1) << (b1 & 63);
                    tmp[b2 >> 6] |= UINT64_C(1) << (b2 & 63);
                    break;
                }
            }
        }
    }
    for (size_t i = 0; i < WATCH_BLOOM_WORDS; i++) {
        _Py_atomic_store_uint64_release(&w->bloom[i], tmp[i]);
    }
}

static const uint32_t GLOBAL_WATCH_MAX_MUTATIONS = 8;
static const uint64_t GLOBAL_REF_IMMORTAL = 1;  // (== Py_TAG_REFCNT: the word is the stackref)
static const uint64_t GLOBAL_REF_DEFERRED = 3;
static_assert(GLOBAL_REF_IMMORTAL == Py_TAG_REFCNT, "an immortal's cell word is its stackref");
static int global_watcher_id = -1;
static int global_watch_init = 0;
static GlobalWatch *global_watch = nullptr;  // allocated once, never freed (watchers fire to the very end)


static uint64_t
encode_global_ref(PyObject *value)
{
    if (value == nullptr || PyLazyImport_CheckExact(value)) {
        return 0;
    }
    uint64_t bits = reinterpret_cast<uintptr_t>(value);
    if (_Py_IsImmortal(value)) {
        bits |= GLOBAL_REF_IMMORTAL;
    }
    else if (_PyObject_HasDeferredRefcount(value)) {
        bits |= GLOBAL_REF_DEFERRED;
    }
    else {
        // Enable lock-free `_Py_TryIncrefCompare` from non-owner threads reading this watched global cell.
        _PyObject_SetMaybeWeakref(value);
    }
    return bits;
}


static void
watched_name_clear(WatchedName &wn)
{
    for (uint64_t *ref : wn.refs) {
        _Py_atomic_store_uint64(ref, 0);  // (sequentially consistent: the compare half of a reader's increment sees it)
    }
}


static bool
watched_name_clear_live(WatchedName &wn)
{
    if (wn.live_refs.empty()) {
        return false;
    }
    for (uint64_t *ref : wn.live_refs) {
        _Py_atomic_store_uint64(ref, 0);
    }
    wn.live_refs.clear();
    return true;
}


static int
global_watcher(
    PyDict_WatchEvent event,
    PyObject *dict,
    PyObject *key,
    PyObject *new_value
) {
    GlobalWatch *w = static_cast<GlobalWatch *>(_Py_atomic_load_ptr_acquire(&global_watch));
    if (w == nullptr) {
        return 0;
    }
    bool keyed = (event == PyDict_EVENT_ADDED || event == PyDict_EVENT_MODIFIED || event == PyDict_EVENT_DELETED) &&
        key != nullptr && PyUnicode_CheckExact(key);
    Py_hash_t hash = keyed ? PyObject_Hash(key) : 0;  // (an exact str's: cached or computed, never Python)
    if (keyed && !watch_bloom_may_contain(w, dict, hash)) {
        return 0;
    }
    PyMutex_LockFlags(&w->mutex, _Py_LOCK_DONT_DETACH);
    auto it = w->dicts.find(dict);
    bool rebuild = false;
    if (it != w->dicts.end()) {
        if (keyed) {
            auto names = it->second.names.find(hash);
            if (names != it->second.names.end()) {
                for (WatchedName &wn : names->second) {
                    if (wn.name == key || PyUnicode_Equal(wn.name, key) == 1) {
                        if (!wn.refs.empty()) {
                            watched_name_clear(wn);
                            if (wn.mutations < GLOBAL_WATCH_MAX_MUTATIONS) {
                                wn.mutations++;
                            }
                            if (wn.mutations >= GLOBAL_WATCH_MAX_MUTATIONS) {
                                wn.refs.clear();
                                rebuild = true;
                            }
                        }
                        if (!wn.live_refs.empty()) {
                            if (event == PyDict_EVENT_MODIFIED && new_value != nullptr) {
                                uint64_t bits = encode_global_ref(new_value);
                                for (uint64_t *ref : wn.live_refs) {
                                    _Py_atomic_store_uint64(ref, bits);
                                }
                            }
                            else {
                                // DELETED, ADDED (before a possible resize), or null new_value: zero and drop live
                                // cells so the next read refills cleanly (re-classifying globals vs builtins).
                                if (watched_name_clear_live(wn)) {
                                    rebuild = true;
                                }
                            }
                        }
                    }
                }
            }
        } else {
            // cleared, cloned over, deallocated - or a key that is not an exact str, which may equal any name
            for (auto &names : it->second.names) {
                for (WatchedName &wn : names.second) {
                    watched_name_clear(wn);
                    if (watched_name_clear_live(wn)) {
                        rebuild = true;
                    }
                }
            }
            if (event == PyDict_EVENT_DEALLOCATED) {
                w->dicts.erase(it);
                rebuild = true;
            }
        }
    }
    if (rebuild) {
        watch_bloom_rebuild(w);
    }
    PyMutex_Unlock(&w->mutex);
    return 0;
}


// Under the registry's mutex and `dict`'s critical section: put the cell's word among those the watcher updates
// (`live=true`, globals-only `GlobalCell::ref`) or zeroes (`live=false`, `DepBlock::valid` / builtin-shadowed cells)
// for `name` in `dict` (watching the dict from now on if it was not). Maintains `wn.refs ∩ wn.live_refs == ∅`.
static bool
global_watch_register(
    GlobalWatch *w,
    PyObject *dict,
    PyObject *name,
    Py_hash_t hash,
    uint64_t *ref,
    bool live = false
) {
    try {
        auto [it, fresh] = w->dicts.try_emplace(dict);
        if (fresh && PyDict_Watch(_Py_atomic_load_int_relaxed(&global_watcher_id), dict) < 0) {
            PyErr_Clear();
            w->dicts.erase(it);
            return false;
        }
        std::vector<WatchedName> &names = it->second.names[hash];
        for (WatchedName &wn : names) {
            if (wn.name == name) {
                if (live) {
                    wn.refs.erase(ref);
                    wn.live_refs.insert(ref);
                }
                else {
                    wn.live_refs.erase(ref);
                    if (wn.mutations >= GLOBAL_WATCH_MAX_MUTATIONS) {
                        return false;
                    }
                    wn.refs.insert(ref);
                }
                watch_bloom_set(w, dict, hash);
                return true;
            }
        }
        WatchedName wn{name, {}, {}, 0};
        if (live) {
            wn.live_refs.insert(ref);
        }
        else {
            wn.refs.insert(ref);
        }
        names.push_back(std::move(wn));
        watch_bloom_set(w, dict, hash);
        return true;
    } catch (...) {
        return false;
    }
}


// Fill the cell's watched word from the live dicts (see above), as paal_global_cell_fill plans the versioned words:
// under both critical sections, str-keyed combined tables only, the name in globals or - absent there - in builtins.
// Runs no Python.
static void
global_watch_fill(
    PyDictObject *globals,
    PyDictObject *builtins,
    PyObject *name,
    GlobalCell *cell
) {
    GlobalWatch *w = static_cast<GlobalWatch *>(_Py_atomic_load_ptr_acquire(&global_watch));
    if (
        w == nullptr ||
        _Py_atomic_load_int_acquire(&global_watcher_id) < 0 ||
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
        Py_ssize_t ix = unicode_keys_index(gk, name);
        if (ix >= 0) {
            value = DK_UNICODE_ENTRIES(gk)[ix].me_value;
        } else if (globals != builtins && builtins->ma_keys->dk_kind == DICT_KEYS_UNICODE) {
            PyDictKeysObject *bk = builtins->ma_keys;
            Py_ssize_t bix = unicode_keys_index(bk, name);
            if (bix >= 0) {
                value = DK_UNICODE_ENTRIES(bk)[bix].me_value;
                from_builtins = true;
            }
        }
    }
    uint64_t bits = encode_global_ref(value);
    if (bits != 0) {
        PyMutex_LockFlags(&w->mutex, _Py_LOCK_DONT_DETACH);
        // A globals-resident name gets a live-updated cell (MODIFIED writes the new encoded ref directly); a builtin
        // name is watched one-shot in both dicts (an addition in globals shadows it).
        bool ok = !from_builtins
            ? global_watch_register(w, reinterpret_cast<PyObject *>(globals), name, hash, &cell->ref, true)
            : (
                global_watch_register(w, reinterpret_cast<PyObject *>(globals), name, hash, &cell->ref, false) &&
                global_watch_register(w, reinterpret_cast<PyObject *>(builtins), name, hash, &cell->ref, false)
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
global_watch_refill_in(PyObject *globals, PyObject *builtins, PyObject *name, GlobalCell *cell)
{
    uint64_t t = _Py_atomic_load_uint64_relaxed(&cell->watch_throttle);
    if ((t >> 8) != 0) {
        _Py_atomic_store_uint64_relaxed(&cell->watch_throttle, t - 256);
        return;
    }
    if (PyDict_CheckExact(globals) && PyDict_CheckExact(builtins) && PyUnicode_CheckExact(name)) {
        global_watch_fill(reinterpret_cast<PyDictObject *>(globals),
                               reinterpret_cast<PyDictObject *>(builtins), name, cell);
    }
    uint64_t exp = t & 0xff;
    if (exp < 12) {
        exp++;
    }
    _Py_atomic_store_uint64_relaxed(&cell->watch_throttle, ((((uint64_t)1 << exp) - 1) << 8) | exp);
}
RT_HELPER("rt_global_watch_refill_in", global_watch_refill_in);


// A block of cells for the generated code of one compile (docs/55): zeroed, owned by the compiled metadata, and
// released through global_cells_release - which first takes its words out of the watch registry, so the watcher
// never writes to freed memory. (A block never released is merely leaked.)
static uintptr_t
global_cells_alloc(size_t nbytes)
{
    return reinterpret_cast<uintptr_t>(PyMem_RawCalloc(1, nbytes == 0 ? 1 : nbytes));
}


static void
global_cells_release(uintptr_t addr, size_t nbytes)
{
    uint64_t *lo = reinterpret_cast<uint64_t *>(addr);
    uint64_t *hi = reinterpret_cast<uint64_t *>(addr + nbytes);
    GlobalWatch *w = static_cast<GlobalWatch *>(_Py_atomic_load_ptr_acquire(&global_watch));
    if (w != nullptr) {
        PyMutex_LockFlags(&w->mutex, _Py_LOCK_DONT_DETACH);
        for (auto &dict : w->dicts) {
            for (auto &names : dict.second.names) {
                for (WatchedName &wn : names.second) {
                    for (auto ref = wn.refs.begin(); ref != wn.refs.end();) {
                        ref = (*ref >= lo && *ref < hi) ? wn.refs.erase(ref) : std::next(ref);
                    }
                    for (auto ref = wn.live_refs.begin(); ref != wn.live_refs.end();) {
                        ref = (*ref >= lo && *ref < hi) ? wn.live_refs.erase(ref) : std::next(ref);
                    }
                }
            }
        }
        watch_bloom_rebuild(w);
        PyMutex_Unlock(&w->mutex);
    }
    PyMem_RawFree(reinterpret_cast<void *>(addr));
}


static PyMutex global_watch_once;


// Whether globals can be watched at all: the interpreter had a dict watcher id to spare (asked for once).
static bool
global_watch_available(void)
{
    if (_Py_atomic_load_int_acquire(&global_watch_init) != 0) {
        return _Py_atomic_load_int_relaxed(&global_watcher_id) >= 0;
    }
    PyMutex_LockFlags(&global_watch_once, _Py_LOCK_DONT_DETACH);
    if (_Py_atomic_load_int_relaxed(&global_watch_init) == 0) {
        GlobalWatch *w = new (std::nothrow) GlobalWatch();
        if (w != nullptr) {
            _Py_atomic_store_ptr_release(&global_watch, w);
            int id = PyDict_AddWatcher(global_watcher);
            if (id < 0) {
                PyErr_Clear();
            }
            _Py_atomic_store_int_release(&global_watcher_id, id);
            _Py_atomic_store_int_release(&global_watch_init, 1);
        }
    }
    PyMutex_Unlock(&global_watch_once);
    return _Py_atomic_load_int_acquire(&global_watch_init) != 0 &&
        _Py_atomic_load_int_relaxed(&global_watcher_id) >= 0;
}


// === Watcher-driven compile dependencies (dict keys, types, functions) ===


// Each compiled artifact that elides invariant guards owns one PaalDepBlock whose first word (`valid`, initialized to
// 1) is registered with CPython's dict, type, and function watchers. Any mutation of a watched dict key, type (or base
// type), or function atomically zeroes `valid` to 0. Compiled code checks `*(uint64_t *)addr != 0` at entry and after
// clobbering call-outs instead of executing per-site GuardGlobal / GuardFunction / GuardClassVersion / tp_version_tag
// checks.

struct TypeWatch {
    PyMutex mutex = {};
    std::unordered_map<PyTypeObject *, std::unordered_set<uint64_t *>> types;
};

struct FuncWatch {
    PyMutex mutex = {};
    std::unordered_map<PyFunctionObject *, std::unordered_set<uint64_t *>> funcs;
    uintptr_t count = 0;  // relaxed fast-path gate for MODIFY_* events when empty
};

static int type_watcher_id = -1;
static int type_watch_init = 0;
static TypeWatch *type_watch = nullptr;
static int func_watcher_id = -1;
static int func_watch_init = 0;
static FuncWatch *func_watch = nullptr;
static uint8_t paal_func_watcher_mask = 0;


static int
type_watcher(PyTypeObject *type)
{
    TypeWatch *tw = static_cast<TypeWatch *>(_Py_atomic_load_ptr_acquire(&type_watch));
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
type_watch_available(void)
{
    if (_Py_atomic_load_int_acquire(&type_watch_init) != 0) {
        return _Py_atomic_load_int_relaxed(&type_watcher_id) >= 0;
    }
    PyInterpreterState *interp = PyInterpreterState_Get();
    TypeWatch *tw = new (std::nothrow) TypeWatch();
    if (tw == nullptr) {
        return false;
    }
    bool need_delete = false;
    // PyType_AddWatcher writes interp->type_watchers[] non-atomically without a lock (Objects/typeobject.c); stop
    // the world for this one-time registration so concurrent PyType_Modified calls never race with it.
    _PyEval_StopTheWorld(interp);
    if (_Py_atomic_load_int_relaxed(&type_watch_init) == 0) {
        _Py_atomic_store_ptr_release(&type_watch, tw);
        int id = -1;
        for (int i = 1; i < TYPE_MAX_WATCHERS; i++) {
            if (interp->type_watchers[i] == nullptr) {
                id = PyType_AddWatcher(type_watcher);
                break;
            }
        }
        _Py_atomic_store_int_release(&type_watcher_id, id);
        _Py_atomic_store_int_release(&type_watch_init, 1);
    }
    else {
        need_delete = true;
    }
    _PyEval_StartTheWorld(interp);
    if (need_delete) {
        delete tw;
    }
    return _Py_atomic_load_int_acquire(&type_watcher_id) >= 0;
}


static int
func_watcher(PyFunction_WatchEvent event, PyFunctionObject *func, PyObject *Py_UNUSED(new_value))
{
    // CREATE (0) and DESTROY (1): watched functions are pinned by DepSet until unregistered, so only MODIFY_* matter.
    if (__builtin_expect(event < PyFunction_EVENT_MODIFY_CODE, 1)) {
        return 0;
    }
    FuncWatch *fw = static_cast<FuncWatch *>(_Py_atomic_load_ptr_acquire(&func_watch));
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
func_watch_available(void)
{
    if (_Py_atomic_load_int_acquire(&func_watch_init) != 0) {
        return _Py_atomic_load_int_relaxed(&func_watcher_id) >= 0;
    }
    PyInterpreterState *interp = PyInterpreterState_Get();
    FuncWatch *fw = new (std::nothrow) FuncWatch();
    if (fw == nullptr) {
        return false;
    }
    fw->count = 0;
    bool need_delete = false;
    // PyFunction_AddWatcher writes interp->func_watchers[] and active_func_watchers non-atomically without a lock
    // (Objects/funcobject.c); stop the world for this one-time registration so concurrent PyFunction_New/func_dealloc
    // calls on other threads never race with it.
    _PyEval_StopTheWorld(interp);
    if (_Py_atomic_load_int_relaxed(&func_watch_init) == 0) {
        _Py_atomic_store_ptr_release(&func_watch, fw);
        int id = -1;
        if (interp->active_func_watchers != 0xFF) {
            id = PyFunction_AddWatcher(func_watcher);
        }
        if (id >= 0 && id < 8) {
            _Py_atomic_store_uint8_release(&paal_func_watcher_mask, static_cast<uint8_t>(1U << id));
        }
        _Py_atomic_store_int_release(&func_watcher_id, id);
        _Py_atomic_store_int_release(&func_watch_init, 1);
    }
    else {
        need_delete = true;
    }
    _PyEval_StartTheWorld(interp);
    if (need_delete) {
        delete fw;
    }
    return _Py_atomic_load_int_acquire(&func_watcher_id) >= 0;
}


uintptr_t
paal_func_watcher_mask_addr()
{
    return reinterpret_cast<uintptr_t>(&paal_func_watcher_mask);
}


struct DepDictKey {
    PyObject *dict;
    Py_hash_t hash;
    PyObject *name;
};

struct DepBlock {
    uint64_t valid = 1;  // first field: address of block == address of valid word
    std::vector<DepDictKey> dict_keys;
    std::vector<PyTypeObject *> types;
    std::vector<PyFunctionObject *> funcs;
};


static uintptr_t
deps_alloc(void)
{
    DepBlock *b = new (std::nothrow) DepBlock();
    if (b == nullptr) {
        return 0;
    }
    b->valid = 1;
    return reinterpret_cast<uintptr_t>(b);
}


static void
deps_release(uintptr_t addr)
{
    DepBlock *b = reinterpret_cast<DepBlock *>(addr);
    if (b == nullptr) {
        return;
    }
    uint64_t *ref = &b->valid;
    GlobalWatch *gw = static_cast<GlobalWatch *>(_Py_atomic_load_ptr_acquire(&global_watch));
    if (!b->dict_keys.empty() && gw != nullptr) {
        GlobalWatch *w = gw;
        PyMutex_LockFlags(&w->mutex, _Py_LOCK_DONT_DETACH);
        for (const DepDictKey &dk : b->dict_keys) {
            auto dit = w->dicts.find(dk.dict);
            if (dit == w->dicts.end()) {
                continue;
            }
            auto nit = dit->second.names.find(dk.hash);
            if (nit == dit->second.names.end()) {
                continue;
            }
            for (WatchedName &wn : nit->second) {
                if (wn.name == dk.name) {
                    wn.refs.erase(ref);
                }
            }
        }
        watch_bloom_rebuild(w);
        PyMutex_Unlock(&w->mutex);
    }
    TypeWatch *tw_cur = static_cast<TypeWatch *>(_Py_atomic_load_ptr_acquire(&type_watch));
    if (!b->types.empty() && tw_cur != nullptr) {
        TypeWatch *tw = tw_cur;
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
    FuncWatch *fw_cur = static_cast<FuncWatch *>(_Py_atomic_load_ptr_acquire(&func_watch));
    if (!b->funcs.empty() && fw_cur != nullptr) {
        FuncWatch *fw = fw_cur;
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


static void
global_watch_unregister(
    GlobalWatch *w,
    PyObject *dict,
    PyObject *name,
    Py_hash_t hash,
    uint64_t *ref
) {
    auto dit = w->dicts.find(dict);
    if (dit == w->dicts.end()) {
        return;
    }
    auto nit = dit->second.names.find(hash);
    if (nit == dit->second.names.end()) {
        return;
    }
    for (WatchedName &wn : nit->second) {
        if (wn.name == name) {
            wn.refs.erase(ref);
            wn.live_refs.erase(ref);
        }
    }
}


static int
deps_watch_global(
    uintptr_t addr,
    PyObject *globals,
    PyObject *builtins,
    PyObject *name,
    PyObject *expected
) {
    DepBlock *b = reinterpret_cast<DepBlock *>(addr);
    if (
        b == nullptr ||
        expected == nullptr ||
        !global_watch_available() ||
        !PyDict_CheckExact(globals) ||
        !PyDict_CheckExact(builtins) ||
        !PyUnicode_CheckExact(name) ||
        !PyUnicode_CHECK_INTERNED(name) ||
        !_Py_IsImmortal(name)
    ) {
        return 0;
    }
    // Pre-reserve b->dict_keys before touching GlobalWatch so recording tracked keys cannot throw after registration.
    try {
        b->dict_keys.reserve(b->dict_keys.size() + 2);
    } catch (...) {
        return 0;
    }
    GlobalWatch *w = static_cast<GlobalWatch *>(_Py_atomic_load_ptr_acquire(&global_watch));
    Py_hash_t hash = PyObject_Hash(name);
    bool globals_already_tracked = false;
    for (const DepDictKey &dk : b->dict_keys) {
        if (dk.dict == globals && dk.hash == hash && dk.name == name) {
            globals_already_tracked = true;
            break;
        }
    }
    bool ok = false;
    bool from_builtins = false;
    Py_BEGIN_CRITICAL_SECTION2(globals, builtins);
    PyObject *value = nullptr;
    PyDictObject *gd = reinterpret_cast<PyDictObject *>(globals);
    PyDictObject *bd = reinterpret_cast<PyDictObject *>(builtins);
    if (gd->ma_keys->dk_kind == DICT_KEYS_UNICODE) {
        Py_ssize_t ix = unicode_keys_index(gd->ma_keys, name);
        if (ix >= 0) {
            value = DK_UNICODE_ENTRIES(gd->ma_keys)[ix].me_value;
        }
        else if (globals != builtins && bd->ma_keys->dk_kind == DICT_KEYS_UNICODE) {
            Py_ssize_t bix = unicode_keys_index(bd->ma_keys, name);
            if (bix >= 0) {
                value = DK_UNICODE_ENTRIES(bd->ma_keys)[bix].me_value;
                from_builtins = true;
            }
        }
    }
    if (value != nullptr && value == expected && !PyLazyImport_CheckExact(value)) {
        PyMutex_LockFlags(&w->mutex, _Py_LOCK_DONT_DETACH);
        bool reg_globals = global_watch_register(w, globals, name, hash, &b->valid);
        if (reg_globals) {
            if (!from_builtins || global_watch_register(w, builtins, name, hash, &b->valid)) {
                ok = true;
            }
            else if (!globals_already_tracked) {
                // Roll back the globals watch so deps_release cannot leave a dangling &b->valid in w->dicts[globals].
                global_watch_unregister(w, globals, name, hash, &b->valid);
            }
        }
        PyMutex_Unlock(&w->mutex);
    }
    Py_END_CRITICAL_SECTION2();
    PyErr_Clear();
    if (ok) {
        b->dict_keys.push_back(DepDictKey{globals, hash, name});
        if (from_builtins) {
            b->dict_keys.push_back(DepDictKey{builtins, hash, name});
        }
    }
    return ok ? 1 : 0;
}


static int
deps_watch_type(uintptr_t addr, PyObject *cls_obj, uint32_t expected_version)
{
    DepBlock *b = reinterpret_cast<DepBlock *>(addr);
    if (b == nullptr || expected_version == 0 || !PyType_Check(cls_obj) || !type_watch_available()) {
        return 0;
    }
    PyTypeObject *cls = reinterpret_cast<PyTypeObject *>(cls_obj);
    // Watch BEFORE locking tw->mutex to match CPython's lock order (PyType_Modified -> types.mutex -> tw->mutex).
    if (PyType_Watch(_Py_atomic_load_int_relaxed(&type_watcher_id), cls_obj) < 0) {
        PyErr_Clear();
        return 0;
    }
    TypeWatch *tw = static_cast<TypeWatch *>(_Py_atomic_load_ptr_acquire(&type_watch));
    bool ok = false;
    PyMutex_LockFlags(&tw->mutex, _Py_LOCK_DONT_DETACH);
    try {
        b->types.reserve(b->types.size() + 1);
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


static int
deps_watch_func(
    uintptr_t addr,
    PyObject *func_obj,
    PyObject *expected_code,
    PyObject *expected_defaults,
    PyObject *expected_kwdefaults,
    uint32_t expected_version)
{
    DepBlock *b = reinterpret_cast<DepBlock *>(addr);
    if (b == nullptr || !PyFunction_Check(func_obj) || !func_watch_available()) {
        return 0;
    }
    PyFunctionObject *fn = reinterpret_cast<PyFunctionObject *>(func_obj);
    PyObject *want_defs = expected_defaults == Py_None ? nullptr : expected_defaults;
    PyObject *want_kwdefs = expected_kwdefaults == Py_None ? nullptr : expected_kwdefaults;
    FuncWatch *fw = static_cast<FuncWatch *>(_Py_atomic_load_ptr_acquire(&func_watch));
    bool ok = false;
    PyMutex_LockFlags(&fw->mutex, _Py_LOCK_DONT_DETACH);
    try {
        b->funcs.reserve(b->funcs.size() + 1);
        auto &refs = fw->funcs[fn];
        bool inserted = refs.insert(&b->valid).second;
        _Py_atomic_store_uintptr_relaxed(&fw->count, fw->funcs.size());
        if (
            fn->func_code == expected_code &&
            fn->func_defaults == want_defs &&
            fn->func_kwdefaults == want_kwdefs &&
            function_is_plain(func_obj) &&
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


static int
deps_is_valid(uintptr_t addr)
{
    DepBlock *b = reinterpret_cast<DepBlock *>(addr);
    return b != nullptr && _Py_atomic_load_uint64_relaxed(&b->valid) != 0 ? 1 : 0;
}



// ABC / _SpecialGenericAlias one-time setup state (docs/60, 93, 97). All runtime lookup, caching, and isinstance /
// issubclass / load_class fast paths live in pure-Python MIR stubs (`paal/llpy/typechecks.py`), which read this state
// struct directly.
static AbcSgaState abc_sga_state = {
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
static PyMutex abc_setup_mutex;


void
watches_after_fork_child()
{
    memset(&global_watch_once, 0, sizeof(global_watch_once));
    memset(&abc_setup_mutex, 0, sizeof(abc_setup_mutex));
    GlobalWatch *w = static_cast<GlobalWatch *>(_Py_atomic_load_ptr_relaxed(&global_watch));
    if (w != nullptr) {
        memset(&w->mutex, 0, sizeof(w->mutex));
    }
    TypeWatch *tw = static_cast<TypeWatch *>(_Py_atomic_load_ptr_relaxed(&type_watch));
    if (tw != nullptr) {
        memset(&tw->mutex, 0, sizeof(tw->mutex));
    }
    FuncWatch *fw = static_cast<FuncWatch *>(_Py_atomic_load_ptr_relaxed(&func_watch));
    if (fw != nullptr) {
        memset(&fw->mutex, 0, sizeof(fw->mutex));
    }
}

// _abc.c's module state (CPython 3.15): the counter is its second field. paal_abc_setup checks both fields against
// what the module itself reports before the address is used.
struct AbcModuleState {
    PyTypeObject *abc_data_type;
    uint64_t abc_invalidation_counter;
};

// (see helpers.hh)
static bool
abc_setup(
    PyTypeObject *meta,
    unsigned int version,
    PyObject *check,
    PyObject *abc_module,
    PyTypeObject *data_type,
    uint64_t token
) {
    PyMutex_Lock(&abc_setup_mutex);
    if (abc_sga_state.abc_meta == nullptr) {
        AbcModuleState *state = PyModule_Check(abc_module) ?
            static_cast<AbcModuleState *>(PyModule_GetState(abc_module)) : nullptr;
        if (
            state != nullptr &&
            state->abc_data_type == data_type &&
            _Py_atomic_load_uint64(&state->abc_invalidation_counter) == token
        ) {
            Py_INCREF(abc_module);  // (the state is the module's: kept for good)
            abc_sga_state.abc_counter = &state->abc_invalidation_counter;
        }
        abc_sga_state.abc_meta_version = version;
        abc_sga_state.abc_check = Py_NewRef(check);
        PyObject *ni = PyUnicode_InternFromString("__instancecheck__");
        PyObject *ns = PyUnicode_InternFromString("__subclasscheck__");
        if (ni != nullptr && ns != nullptr) {
            abc_sga_state.abc_instcheck_fn = _PyType_LookupRef(meta, ni);
            abc_sga_state.abc_subcheck_fn = _PyType_LookupRef(meta, ns);
        }
        else {
            PyErr_Clear();
        }
        Py_XDECREF(ni);
        Py_XDECREF(ns);
        Py_INCREF(meta);
        _Py_atomic_store_ptr_release(&abc_sga_state.abc_meta, meta);
    }
    bool remembering = (
        abc_sga_state.abc_counter != nullptr &&
        abc_sga_state.abc_meta == meta &&
        abc_sga_state.abc_meta_version == version &&
        abc_sga_state.abc_check == check
    );
    PyMutex_Unlock(&abc_setup_mutex);
    return remembering;
}


static uintptr_t
abc_counter_addr(void)
{
    return reinterpret_cast<uintptr_t>(abc_sga_state.abc_counter);
}


uintptr_t
abc_sga_state_addr(void)
{
    return reinterpret_cast<uintptr_t>(&abc_sga_state);
}


static bool
sga_setup(PyTypeObject *sga_type, unsigned int version)
{
    if (sga_type == nullptr || version == 0) {
        return false;
    }
    PyMutex_Lock(&abc_setup_mutex);
    if (abc_sga_state.sga_type == nullptr) {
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
            abc_sga_state.sga_version = version;
            abc_sga_state.sga_origin_idx = idx;
            Py_INCREF(sga_type);
            _Py_atomic_store_ptr_release(&abc_sga_state.sga_type, sga_type);
        }
        else {
            PyErr_Clear();
        }
    }
    bool ok = abc_sga_state.sga_type == sga_type && abc_sga_state.sga_version == version;
    PyMutex_Unlock(&abc_setup_mutex);
    return ok;
}


static bool
sga_origin_layout(unsigned int *version_out, Py_ssize_t *value_off_out, Py_ssize_t *valid_off_out)
{
    PyTypeObject *sga = static_cast<PyTypeObject *>(_Py_atomic_load_ptr_acquire(&abc_sga_state.sga_type));
    if (sga == nullptr || abc_sga_state.sga_origin_idx < 0 || abc_sga_state.sga_version == 0) {
        return false;
    }
    if (_Py_atomic_load_uint_relaxed(&sga->tp_version_tag) != abc_sga_state.sga_version) {
        return false;
    }
    *version_out = abc_sga_state.sga_version;
    *value_off_out = (
        sga->tp_basicsize +
        static_cast<Py_ssize_t>(offsetof(PyDictValues, values)) +
        abc_sga_state.sga_origin_idx * static_cast<Py_ssize_t>(sizeof(PyObject *))
    );
    *valid_off_out = sga->tp_basicsize + static_cast<Py_ssize_t>(offsetof(PyDictValues, valid));
    return true;
}


// === Python bindings ===


static PyObject *
py_global_cells_alloc(PyObject *Py_UNUSED(module), PyObject *arg)
{
    size_t nbytes = PyLong_AsSize_t(arg);
    if (nbytes == static_cast<size_t>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    uintptr_t addr = global_cells_alloc(nbytes);
    if (addr == 0) {
        return PyErr_NoMemory();
    }
    return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(addr));
}
RT_METHOD(
    global_cells_alloc,
    py_global_cells_alloc,
    METH_O,
    PyDoc_STR("A zeroed block of global cache cells, by size in bytes: its address (docs/55).")
);


static PyObject *
py_global_cells_release(PyObject *Py_UNUSED(module), PyObject *args)
{
    unsigned long long addr = 0;
    Py_ssize_t nbytes = 0;
    if (!PyArg_ParseTuple(args, "Kn:global_cells_release", &addr, &nbytes)) {
        return nullptr;
    }
    global_cells_release(static_cast<uintptr_t>(addr), static_cast<size_t>(nbytes));
    Py_RETURN_NONE;
}
RT_METHOD(
    global_cells_release,
    py_global_cells_release,
    METH_VARARGS,
    PyDoc_STR("Take a cell block out of the watch registry and free it (docs/55).")
);


static PyObject *
py_global_watch_available(PyObject *Py_UNUSED(module), PyObject *Py_UNUSED(args))
{
    return PyBool_FromLong(global_watch_available());
}
RT_METHOD(
    global_watch_available,
    py_global_watch_available,
    METH_NOARGS,
    PyDoc_STR("Can this interpreter watch globals dicts (a dict watcher id to spare, docs/55)?")
);


static PyObject *
py_deps_alloc(PyObject *Py_UNUSED(module), PyObject *Py_UNUSED(args))
{
    uintptr_t addr = deps_alloc();
    if (addr == 0) {
        return PyErr_NoMemory();
    }
    return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(addr));
}
RT_METHOD(
    deps_alloc,
    py_deps_alloc,
    METH_NOARGS,
    PyDoc_STR("Allocate a per-compile watcher dependency block; returns the address of its validity word.")
);


static PyObject *
py_deps_release(PyObject *Py_UNUSED(module), PyObject *arg)
{
    unsigned long long addr = PyLong_AsUnsignedLongLong(arg);
    if (addr == static_cast<unsigned long long>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    deps_release(static_cast<uintptr_t>(addr));
    Py_RETURN_NONE;
}
RT_METHOD(
    deps_release,
    py_deps_release,
    METH_O,
    PyDoc_STR("Unregister and free a per-compile watcher dependency block.")
);


static PyObject *
py_deps_watch_global(PyObject *Py_UNUSED(module), PyObject *args)
{
    unsigned long long addr = 0;
    PyObject *globals = nullptr;
    PyObject *builtins = nullptr;
    PyObject *name = nullptr;
    PyObject *expected = nullptr;
    if (!PyArg_ParseTuple(
        args,
        "KOOOO:deps_watch_global",
        &addr,
        &globals,
        &builtins,
        &name,
        &expected
    )) {
        return nullptr;
    }
    return PyBool_FromLong(deps_watch_global(
        static_cast<uintptr_t>(addr),
        globals,
        builtins,
        name,
        expected
    ));
}
RT_METHOD(
    deps_watch_global,
    py_deps_watch_global,
    METH_VARARGS,
    PyDoc_STR("Watch (globals, builtins, name) == expected against a dependency block.")
);


static PyObject *
py_deps_watch_type(PyObject *Py_UNUSED(module), PyObject *args)
{
    unsigned long long addr = 0;
    PyObject *cls = nullptr;
    unsigned int version = 0;
    if (!PyArg_ParseTuple(args, "KOI:deps_watch_type", &addr, &cls, &version)) {
        return nullptr;
    }
    return PyBool_FromLong(deps_watch_type(static_cast<uintptr_t>(addr), cls, static_cast<uint32_t>(version)));
}
RT_METHOD(
    deps_watch_type,
    py_deps_watch_type,
    METH_VARARGS,
    PyDoc_STR("Watch type version against a dependency block.")
);


static PyObject *
py_deps_watch_func(PyObject *Py_UNUSED(module), PyObject *args)
{
    unsigned long long addr = 0;
    PyObject *func = nullptr;
    PyObject *code = nullptr;
    PyObject *defaults = nullptr;
    PyObject *kwdefaults = nullptr;
    unsigned int version = 0;
    if (!PyArg_ParseTuple(
        args,
        "KOOOOI:deps_watch_func",
        &addr,
        &func,
        &code,
        &defaults,
        &kwdefaults,
        &version
    )) {
        return nullptr;
    }
    return PyBool_FromLong(deps_watch_func(
        static_cast<uintptr_t>(addr),
        func,
        code,
        defaults,
        kwdefaults,
        static_cast<uint32_t>(version)
    ));
}
RT_METHOD(
    deps_watch_func,
    py_deps_watch_func,
    METH_VARARGS,
    PyDoc_STR("Watch function code/defaults/kwdefaults/version against a dependency block.")
);


static PyObject *
py_deps_is_valid(PyObject *Py_UNUSED(module), PyObject *arg)
{
    unsigned long long addr = PyLong_AsUnsignedLongLong(arg);
    if (addr == static_cast<unsigned long long>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    return PyBool_FromLong(deps_is_valid(static_cast<uintptr_t>(addr)));
}
RT_METHOD(
    deps_is_valid,
    py_deps_is_valid,
    METH_O,
    PyDoc_STR("Whether a dependency block's validity word is still non-zero.")
);


static PyObject *
py_abc_setup(PyObject *Py_UNUSED(module), PyObject *args)
{
    PyObject *meta = nullptr;
    unsigned int version = 0;
    PyObject *check = nullptr;
    PyObject *abc_module = nullptr;
    PyObject *data_type = nullptr;
    unsigned long long token = 0;
    if (!PyArg_ParseTuple(
        args,
        "O!IOOO!K:abc_setup",
        &PyType_Type,
        &meta,
        &version,
        &check,
        &abc_module,
        &PyType_Type,
        &data_type,
        &token
    )) {
        return nullptr;
    }
    return PyBool_FromLong(abc_setup(
        reinterpret_cast<PyTypeObject *>(meta), version, check, abc_module,
        reinterpret_cast<PyTypeObject *>(data_type), token)
    );
}
RT_METHOD(
    abc_setup,
    py_abc_setup,
    METH_VARARGS,
    PyDoc_STR("Pin abc.ABCMeta, _abc._abc_instancecheck and the _abc module for isinstance against ABCs (docs/60).")
);


static PyObject *
py_abc_counter_addr(PyObject *Py_UNUSED(module), PyObject *Py_UNUSED(args))
{
    return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(abc_counter_addr()));
}
RT_METHOD(
    abc_counter_addr,
    py_abc_counter_addr,
    METH_NOARGS,
    PyDoc_STR("Address of _abcmodule_state.abc_invalidation_counter (0 if ABC setup has not succeeded).")
);


static PyObject *
py_sga_setup(PyObject *Py_UNUSED(module), PyObject *args)
{
    PyObject *sga_type = nullptr;
    unsigned int version = 0;
    if (!PyArg_ParseTuple(args, "O!I:sga_setup", &PyType_Type, &sga_type, &version)) {
        return nullptr;
    }
    return PyBool_FromLong(sga_setup(reinterpret_cast<PyTypeObject *>(sga_type), version));
}
RT_METHOD(
    sga_setup,
    py_sga_setup,
    METH_VARARGS,
    PyDoc_STR("Pin typing._SpecialGenericAlias at its unmodified version for fast isinstance/issubclass.")
);


static PyObject *
py_sga_origin_layout(PyObject *Py_UNUSED(module), PyObject *Py_UNUSED(args))
{
    unsigned int ver = 0;
    Py_ssize_t val_off = 0;
    Py_ssize_t valid_off = 0;
    if (!sga_origin_layout(&ver, &val_off, &valid_off)) {
        Py_RETURN_NONE;
    }
    return Py_BuildValue("(Inn)", ver, val_off, valid_off);
}
RT_METHOD(
    sga_origin_layout,
    py_sga_origin_layout,
    METH_NOARGS,
    PyDoc_STR("Return (version, value_offset, valid_offset) for _SpecialGenericAlias.__origin__, or None.")
);


}  // namespace rt
