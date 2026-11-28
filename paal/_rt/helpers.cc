#include <atomic>
#include <cerrno>
#include <iterator>
#include <new>
#include <unordered_map>
#include <unordered_set>
#include <vector>
#include <unistd.h>

#include "helpers.hh"
#include "plans.hh"
#include "python.hh"
#include "rt.hh"

#include "internal/pycore_call.h"              // _PY_FASTCALL_SMALL_STACK
#include "internal/pycore_ceval.h"             // _PY_EVAL_EVENTS_MASK, _Py_HandlePending, _PyObjectArray_*
#include "internal/pycore_critical_section.h"  // Py_BEGIN_CRITICAL_SECTION2 (global cache fill)
#include "internal/pycore_dict.h"              // DK_UNICODE_ENTRIES (global cache & resolve_method)
#include "internal/pycore_list.h"              // _PyList_AppendTakeRef (paal_call_c)
#include "internal/pycore_lock.h"              // PyMutex_LockFast / PyMutex_LockFlags
#include "internal/pycore_pyerrors.h"          // _PyErr_Format (paal_load_special)
#include "internal/pycore_qsbr.h"              // _Py_qsbr_quiescent_state
#include "internal/pycore_stackref.h"          // _PyStackRef and its ops
#include "internal/pycore_tstate.h"            // _PyThreadStateImpl (for the qsbr handle)
#include "internal/pycore_tuple.h"             // _PyTuple_RESET_HASH_CACHE (NamedTuple constructor)
#include "internal/pycore_typeobject.h"        // _PyType_Lookup / _PyType_LookupRef
#include "internal/pycore_unicodeobject.h"     // _PyUnicode_InternImmortal / _PyUnicode_Equal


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


static _PyStackRef
paal_sr_dup(_PyStackRef ref)
{
    return PyStackRef_DUP(ref);
}


static _PyStackRef
paal_sr_new(PyObject *obj)
{
    return PyStackRef_FromPyObjectNew(obj);
}


static void
paal_sr_close(_PyStackRef ref)
{
    PyStackRef_CLOSE(ref);
}


// Non-blocking lock of an object's PyMutex (`PyMutex_LockFast`): returns 1 if acquired, 0 if contended.
// Paired with CPython's exported `PyMutex_Unlock(&obj->ob_mutex)` in pure-Python MIR intrinsics (paal/ll).
static int
paal_mutex_trylock(PyObject *obj)
{
    return PyMutex_LockFast(&obj->ob_mutex) ? 1 : 0;
}


// Generic acquire/release pointer atomics for non-TSO targets (arm64) in pure-Python MIR intrinsics (paal/ll);
// amd64 lowers these directly to plain load/store without calling into C++.
static void *
paal_atomic_load_ptr_acquire(void **slot)
{
    return _Py_atomic_load_ptr_acquire(slot);
}


static void
paal_atomic_store_ptr_release(void **slot, void *val)
{
    _Py_atomic_store_ptr_release(slot, val);
}


static PyObject *
paal_sr_as_object_steal(_PyStackRef ref)
{
    return PyStackRef_AsPyObjectSteal(ref);
}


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


static uint64_t
paal_unicode_entry_offset(PyDictKeysObject *keys, Py_ssize_t ix)
{
    return static_cast<uint64_t>(
        reinterpret_cast<char *>(&DK_UNICODE_ENTRIES(keys)[ix].me_value) - reinterpret_cast<char *>(keys));
}


// Plan a single-dict cell (used by paal_new_tuple_record for a NamedTuple __new__'s private namespace mapping
// `_tuple_new` -> `tuple.__new__`). Runs no Python: combined unicode tables only.
static void
paal_global_cell_fill(PyDictObject *dict, PyObject *name, PaalGlobalCell *cell)
{
    PyInterpreterState *interp = PyInterpreterState_Get();
    uint64_t guard = 0;
    uint64_t entry = 0;
    Py_BEGIN_CRITICAL_SECTION(reinterpret_cast<PyObject *>(dict));
    PyDictKeysObject *gk = dict->ma_keys;
    if (gk->dk_kind == DICT_KEYS_UNICODE) {
        Py_ssize_t ix = paal_unicode_keys_index(gk, name);
        if (ix >= 0) {
            uint64_t gv = paal_rt_dict_keys_version(interp, dict);
            if (gv != 0) {
                guard = gv << 32;
                entry = (gv << 32) | paal_unicode_entry_offset(gk, ix);
            }
        }
    }
    Py_END_CRITICAL_SECTION();
    PyErr_Clear();
    if (guard != 0) {
        _Py_atomic_store_uint64_relaxed(&cell->entry, entry);
        _Py_atomic_store_uint64_relaxed(&cell->guard, guard);
    }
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

struct PaalGlobalWatch {
    // never held across anything that can run Python, collect, or stop the world; taken without detaching, so a
    // holder of a dict's critical section keeps it while waiting
    PyMutex mutex;
    std::unordered_map<PyObject *, PaalWatchedDict> dicts;
};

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
    PyMutex_LockFlags(&w->mutex, _Py_LOCK_DONT_DETACH);
    auto it = w->dicts.find(dict);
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
            }
        }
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
                return true;
            }
        }
        names.push_back(PaalWatchedName{name, {ref}, 0});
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


// LOAD_ATTR (classic form, oparg&1 == 0): owner.name via PyObject_GetAttr. Returns an owned attribute or NULL.
static PyObject *
paal_getattr(PyThreadState *tstate, _PyInterpreterFrame *frame, PyObject *owner, uint32_t oparg)
{
    (void)tstate;

    PyCodeObject *code = _PyFrame_GetCode(frame);
    PyObject *name = PyTuple_GET_ITEM(code->co_names, oparg >> 1);
    PyObject *res = PyObject_GetAttr(owner, name);
    if (_Py_atomic_load_int_relaxed(&paal_rt_diag_attr_misses)) {
        // (frame->instr_ptr is this LOAD_ATTR, set before the call; the bytecode may be a thread-local copy)
        Py_ssize_t units = frame->instr_ptr - _PyFrame_GetBytecode(frame);
        paal_rt_count_attr_miss(code, units * static_cast<Py_ssize_t>(sizeof(_Py_CODEUNIT)));
    }
    return res;
}


static PyObject *paal_load_class(PyObject *owner);
static PyObject *paal_name_class = nullptr;  // '__class__'

// Cached Generic LOAD_ATTR (plain form): 8-way single-word lock-free per-site cache (`words[0..7]`) plus a refill
// budget (`words[8]`) so thrashing megamorphic sites never re-plan repeatedly. Handles inline values and __slots__.
static PyObject *
paal_getattr_site(PyThreadState *tstate, _PyInterpreterFrame *frame, PyObject *owner, uint32_t oparg, uint64_t *words)
{
    (void)tstate;
    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (_Py_atomic_load_int_relaxed(&paal_rt_diag_attr_misses)) {
        Py_ssize_t units = frame->instr_ptr - _PyFrame_GetBytecode(frame);
        paal_rt_count_attr_miss(code, units * static_cast<Py_ssize_t>(sizeof(_Py_CODEUNIT)));
    }
    PyObject *name = PyTuple_GET_ITEM(code->co_names, oparg >> 1);
    if (name == _Py_atomic_load_ptr_relaxed(&paal_name_class)) {
        PyObject *cls = paal_load_class(owner);
        if (cls != nullptr) {
            return cls;
        }
    }
    PyTypeObject *tp = Py_TYPE(owner);
    uint32_t ver = FT_ATOMIC_LOAD_UINT_RELAXED(tp->tp_version_tag);
    bool same_ver = false;
    if (ver != 0) {
        size_t idx = (ver ^ (ver >> 5)) & 7;
        uint64_t w0 = _Py_atomic_load_uint64_relaxed(&words[idx]);
        if (static_cast<uint32_t>(w0 >> 32) == ver) {
            same_ver = true;
            unsigned kind = static_cast<unsigned>(w0 & 0xf);
            Py_ssize_t val_off = static_cast<Py_ssize_t>((w0 >> 16) & 0xffff);
            if (kind == PAAL_ATTR_INLINE) {
                Py_ssize_t valid_off = static_cast<Py_ssize_t>((w0 >> 4) & 0xfff);
                if (FT_ATOMIC_LOAD_UINT8(*reinterpret_cast<uint8_t *>(reinterpret_cast<char *>(owner) + valid_off))) {
                    PyObject *v = _Py_TryXGetRef(
                        reinterpret_cast<PyObject **>(reinterpret_cast<char *>(owner) + val_off));
                    if (v != nullptr) {
                        return v;
                    }
                }
            }
            else if (kind == PAAL_ATTR_SLOT) {
                PyObject *v = _Py_TryXGetRef(
                    reinterpret_cast<PyObject **>(reinterpret_cast<char *>(owner) + val_off));
                if (v != nullptr) {
                    return v;
                }
            }
        }
    }
    PyObject *res = PyObject_GetAttr(owner, name);
    if (res != nullptr && !same_ver && Py_TYPE(owner) == tp) {
        uint64_t fills = _Py_atomic_load_uint64_relaxed(&words[8]);
        if (fills < 32) {
            _Py_atomic_store_uint64_relaxed(&words[8], fills + 1);
            uint64_t nw0 = paal_plan_attr_site(tp, name);
            if (nw0 != 0) {
                uint32_t nver = static_cast<uint32_t>(nw0 >> 32);
                size_t nidx = (nver ^ (nver >> 5)) & 7;
                _Py_atomic_store_uint64_relaxed(&words[nidx], nw0);
            }
        }
    }
    return res;
}


// FOR_ITER's core: advance the iterator. Returns the next value (owned) on success. On NULL, the generated code
// distinguishes clean exhaustion from a real error by testing whether an exception is set - so here we swallow
// StopIteration (clearing it, leaving no exception = exhausted) but leave any other exception in place (= error).
// A missing tp_iternext is the not-an-iterator TypeError.
static PyObject *
paal_for_iter(PyThreadState *tstate, _PyStackRef iter)
{
    PyObject *iter_o = PyStackRef_AsPyObjectBorrow(iter);
    if (Py_TYPE(iter_o) == &PyGen_Type) {
        // a generator whose code is compiled is resumed directly (docs/72): ceval's FOR_ITER_GEN. What it returned
        // at its end is dropped, as the loop drops the StopIteration that would carry it - and none is made.
        PyObject *value;
        int how = paal_rt_gen_resume(tstate, reinterpret_cast<PyGenObject *>(iter_o), nullptr, &value);
        if (how == 0) {
            return value;
        }
        if (how != PAAL_GEN_NOT_TAKEN) {
            if (how == 1) {
                Py_DECREF(value);
            }
            return nullptr;  // exhausted with no exception set, or the generator's own error
        }
    }
    iternextfunc func = Py_TYPE(iter_o)->tp_iternext;
    if (func == nullptr) {
        PyErr_Format(PyExc_TypeError, "'%.100s' object is not an iterator", Py_TYPE(iter_o)->tp_name);
        return nullptr;
    }

    PyObject *next_o = func(iter_o);
    if (next_o == nullptr && PyErr_Occurred() && PyErr_ExceptionMatches(PyExc_StopIteration)) {
        PyErr_Clear();
    }
    return next_o;
}


// SEND (bytecodes.c _SEND) as ceval runs it under an eval-frame hook - its inlined generator frame is not taken
// then: the value goes to the receiver's tp_iternext when it is None and the receiver an iterator, else to its
// `send` method (for a generator or coroutine object, to the function both of those are: below). 0: the receiver
// yielded `*out`. 1: it finished - a StopIteration, or an iterator's plain NULL - and `*out` is its return value.
// -1: it raised anything else. `*out` is a new reference in the first two.
static PyObject *paal_name_send = nullptr;  // 'send'

static int
paal_send(PyThreadState *tstate, PyObject *receiver, PyObject *v, PyObject **out)
{
    // A generator or a coroutine itself - what ceval's SEND_GEN is for, and cannot do under a hook: its am_send is
    // gen_send_ex2 behind either `send` or `__next__`, answering with a status instead of a StopIteration made,
    // raised, caught and taken apart again for every `await` that completes (a fifth of a chain of awaits). And
    // one whose code is compiled is resumed without gen_send_ex2 and the hook (docs/72).
    if (PyGen_CheckExact(receiver) || PyCoro_CheckExact(receiver)) {
        int direct = paal_rt_gen_resume(tstate, reinterpret_cast<PyGenObject *>(receiver), v, out);
        if (direct != PAAL_GEN_NOT_TAKEN) {
            return direct;
        }
        PySendResult how = Py_TYPE(receiver)->tp_as_async->am_send(receiver, v, out);
        return how == PYGEN_NEXT ? 0 : how == PYGEN_RETURN ? 1 : -1;
    }
    PyObject *res;
    if (v == Py_None && PyIter_Check(receiver)) {
        res = Py_TYPE(receiver)->tp_iternext(receiver);
    }
    else {
        PyObject *name = static_cast<PyObject *>(_Py_atomic_load_ptr(&paal_name_send));
        if (name == nullptr) {
            name = PyUnicode_InternFromString("send");
            if (name == nullptr) {
                return -1;
            }
            PyObject *expected = nullptr;
            if (!_Py_atomic_compare_exchange_ptr(&paal_name_send, &expected, name)) {
                Py_DECREF(name);
                name = expected;
            }
        }
        res = PyObject_CallMethodOneArg(receiver, name, v);
    }
    if (res != nullptr) {
        *out = res;
        return 0;
    }
    return _PyGen_FetchStopIterationValue(out) == 0 ? 1 : -1;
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


// isinstance's negative answer, inline (docs/50). PyObject_IsInstance says no to a plain class only after looking up
// inst.__class__ - an attribute lookup that a type may override. For a type whose __class__ is object's own (and
// whose attribute lookup is the generic one) the answer is the mro walk's, which the generated code has already done.
// Such types are remembered here by (type, version): a direct-mapped table the generated code reads inline - a hit
// needs both words to match, and a type's version is unique to one state of it, so a torn or stale pair can only
// miss. Filled by paal_isinstance, the full check, after it has said no.
struct PaalPlainClassEntry {
    PyTypeObject *tp;
    uint32_t version;
    uint32_t pad;
};

// The table's index (docs/55): type objects of one size class sit a fixed stride apart - 1024 bytes for an ordinary
// heap class - so any few low bits of the address name only a handful of slots (shifted by 4 and masked to 8 bits,
// 68 classes of one program shared 4 slots and evicted one another on every answer). A multiplicative hash spreads
// whatever the stride is; the generated code computes the same (the lowering's _PLAIN_CLASS_HASH / _SHIFT).
static const int PAAL_PLAIN_CLASS_BITS = 10;
static PaalPlainClassEntry paal_plain_class_cache[1 << PAAL_PLAIN_CLASS_BITS];

static inline size_t
paal_plain_class_index(PyTypeObject *tp)
{
    return static_cast<size_t>(
        (reinterpret_cast<uintptr_t>(tp) * UINT64_C(0x9E3779B97F4A7C15)) >> (64 - PAAL_PLAIN_CLASS_BITS));
}

static bool
paal_plain_class_cached(PyTypeObject *tp)
{
    PaalPlainClassEntry *e = &paal_plain_class_cache[paal_plain_class_index(tp)];
    return _Py_atomic_load_ptr_relaxed(&e->tp) == tp &&
        _Py_atomic_load_uint32_relaxed(&e->version) == _Py_atomic_load_uint_relaxed(&tp->tp_version_tag);
}

static PyObject *paal_object_class_descr = nullptr;  // object.__dict__['__class__']

static int paal_isinstance(PyObject *inst, PyObject *cls);  // (defined below)
static unsigned int paal_plain_class_version(PyTypeObject *tp);  // (defined below)

// Unparameterized `typing._SpecialGenericAlias` (e.g. `typing.Mapping`, `typing.Sequence`): its `__instancecheck__`
// calls `issubclass(type(obj), self.__origin__)` directly. Unwrapping to `__origin__` in pure C routes through
// `PyType_IsSubtype` / `paal_abc_lookup` instead of executing Python `typing.py`.
static PyTypeObject *paal_sga_type = nullptr;
static unsigned int paal_sga_version = 0;
static PyObject *paal_name_origin = nullptr;
static Py_ssize_t paal_sga_origin_idx = -1;

static inline PyObject *
paal_sga_unwrap(PyObject *item)
{
    PyTypeObject *sga = static_cast<PyTypeObject *>(_Py_atomic_load_ptr_acquire(&paal_sga_type));
    if (sga == nullptr || Py_TYPE(item) != sga ||
            _Py_atomic_load_uint_relaxed(&sga->tp_version_tag) != paal_sga_version) {
        return nullptr;
    }
    if (paal_sga_origin_idx >= 0) {
        PyDictValues *values = _PyObject_InlineValues(item);
        if (_Py_atomic_load_uint8_relaxed(&values->valid)) {
            PyObject **slot = &values->values[paal_sga_origin_idx];
            PyObject *origin = static_cast<PyObject *>(_Py_atomic_load_ptr_consume(slot));
            if (origin != nullptr && _Py_TryIncrefCompare(slot, origin)) {
                if (PyType_Check(origin)) {
                    return origin;
                }
                Py_DECREF(origin);
            }
            return nullptr;
        }
    }
    PyObject *dict = nullptr;
    if (sga->tp_flags & Py_TPFLAGS_MANAGED_DICT) {
        dict = reinterpret_cast<PyObject *>(_PyObject_GetManagedDict(item));
    }
    else if (sga->tp_dictoffset > 0) {
        dict = *reinterpret_cast<PyObject **>(reinterpret_cast<char *>(item) + sga->tp_dictoffset);
    }
    if (dict == nullptr || !PyDict_CheckExact(dict)) {
        return nullptr;
    }
    PyObject *origin = nullptr;
    if (PyDict_GetItemRef(dict, paal_name_origin, &origin) <= 0 || origin == nullptr) {
        if (PyErr_Occurred()) {
            PyErr_Clear();
        }
        return nullptr;
    }
    if (!PyType_Check(origin)) {
        Py_DECREF(origin);
        return nullptr;
    }
    return origin;
}


// isinstance against an ABC, remembered (docs/60). `_abc._abc_instancecheck(cls, inst)` - what
// ABCMeta.__instancecheck__ returns - answers from the class's two caches: a set of weak references to the types it
// has said yes to, and one for no, the second valid while the module's `abc_invalidation_counter` (which every
// `register` bumps) is what it was when that set was last emptied. Getting there costs two attribute lookups, a weak
// reference and a set probe, with the reference counts and critical sections of each. Here the same answer is kept
// by what it depends on: the instance's type and the class, each at its version (a version is one state of one
// type, never reused: the pair is the key, and names no object that could be gone), under the counter's value.
//
//   - The type's `__class__` must be object's own, its lookup the generic one (paal_plain_class_version): then the
//     `subclass` the C function works on is the type, and its answer is the caches' or `cls.__subclasscheck__(type)`.
//   - A yes is in the class's positive cache from then on, and stays whatever the counter does; a no is in the
//     negative one while the counter stands. Both are dropped here when the counter moves (a `register` anywhere)
//     and when either version does (new bases, a new `__subclasshook__`, a rebound `_abc_impl`): the next check is
//     the C function's own again.
//   - What nothing records: `cls._abc_caches_clear()` and `cls._abc_registry_clear()`, abc's debugging helpers,
//     empty those sets and bump no counter. After one, CPython computes the answer afresh; this still has the one
//     from before - different only if what the answer hangs on changed with neither a version nor the counter
//     moving (a registry emptied by the second helper, a `__subclasshook__` reading state of its own). CAVEATS.md.
//
// Two direct-mapped tables of keys, one per answer, so an entry is one word and cannot tear. The counter's value
// their entries were computed under is `paal_abc_generation`: a writer (under the mutex) stores only at the value it
// read before asking, emptying both tables first if they were another's - emptied *before* the new value is
// published with a release store, which the reader's acquire load of it orders: having seen the generation equal to
// the counter, a reader sees no entry of an older one. (So this stays in C: generated code has no acquire load on
// arm64.)
static PyTypeObject *paal_abc_meta = nullptr;      // abc.ABCMeta - set once, last, by paal_abc_setup; never released
static unsigned int paal_abc_meta_version = 0;     // ... at the version its two check methods are the library's
static PyObject *paal_abc_check = nullptr;         // _abc._abc_instancecheck
static PyObject *paal_abc_instcheck_fn = nullptr;  // ABCMeta.__instancecheck__
static PyObject *paal_abc_subcheck_fn = nullptr;   // ABCMeta.__subclasscheck__
static PyObject *paal_name_instancecheck = nullptr;
static PyObject *paal_name_subclasscheck = nullptr;
static uint64_t *paal_abc_counter = nullptr;       // &_abcmodule_state.abc_invalidation_counter, or null: no memory

// Direct-mapped cache of ABCMeta subclasses (e.g. DataMeta) whose __instancecheck__ and __subclasscheck__
// resolve directly to ABCMeta's own methods at their recorded tp_version_tag.
static const int PAAL_ABC_SUBMETA_BITS = 8;
static PaalPlainClassEntry paal_abc_submeta_cache[1 << PAAL_ABC_SUBMETA_BITS];

static inline size_t
paal_abc_submeta_index(PyTypeObject *mt)
{
    return static_cast<size_t>(
        (reinterpret_cast<uintptr_t>(mt) * UINT64_C(0x9E3779B97F4A7C15)) >> (64 - PAAL_ABC_SUBMETA_BITS));
}

static inline bool
paal_abc_submeta_cached(PyTypeObject *mt)
{
    uint32_t ver = _Py_atomic_load_uint_relaxed(&mt->tp_version_tag);
    if (ver == 0) {
        return false;
    }
    PaalPlainClassEntry *e = &paal_abc_submeta_cache[paal_abc_submeta_index(mt)];
    return _Py_atomic_load_ptr_relaxed(&e->tp) == mt &&
        _Py_atomic_load_uint32_relaxed(&e->version) == ver;
}

static bool
paal_abc_submeta_probe(PyTypeObject *mt, PyTypeObject *meta)
{
    if (mt == meta) {
        return true;
    }
    if (paal_abc_submeta_cached(mt)) {
        return true;
    }
    if (!PyType_IsSubtype(mt, meta) || paal_abc_instcheck_fn == nullptr || paal_abc_subcheck_fn == nullptr) {
        return false;
    }
    PyUnstable_Type_AssignVersionTag(mt);
    uint32_t ver = _Py_atomic_load_uint_relaxed(&mt->tp_version_tag);
    if (ver == 0) {
        return false;
    }
    PyObject *ic = _PyType_LookupRef(mt, paal_name_instancecheck);
    PyObject *sc = _PyType_LookupRef(mt, paal_name_subclasscheck);
    bool ok = ic == paal_abc_instcheck_fn && sc == paal_abc_subcheck_fn;
    Py_XDECREF(ic);
    Py_XDECREF(sc);
    if (!ok || _Py_atomic_load_uint_relaxed(&mt->tp_version_tag) != ver) {
        return false;
    }
    PaalPlainClassEntry *e = &paal_abc_submeta_cache[paal_abc_submeta_index(mt)];
    _Py_atomic_store_ptr_relaxed(&e->tp, mt);
    _Py_atomic_store_uint32_relaxed(&e->version, ver);
    return true;
}

static const int PAAL_ABC_BITS = 10;
static uint64_t paal_abc_yes[1 << PAAL_ABC_BITS];
static uint64_t paal_abc_no[1 << PAAL_ABC_BITS];
static const uint64_t PAAL_ABC_NO_GENERATION = ~UINT64_C(0);
static uint64_t paal_abc_generation = PAAL_ABC_NO_GENERATION;
static PyMutex paal_abc_mutex;

// _abc.c's module state (CPython 3.14): the counter is its second field. paal_abc_setup checks both fields against
// what the module itself reports before the address is used.
struct PaalAbcModuleState {
    PyTypeObject *abc_data_type;
    uint64_t abc_invalidation_counter;
};

static inline uint64_t
paal_abc_key(PyTypeObject *tp, PyObject *cls)
{
    uint64_t tv = _Py_atomic_load_uint_relaxed(&tp->tp_version_tag);
    uint64_t cv = _Py_atomic_load_uint_relaxed(&reinterpret_cast<PyTypeObject *>(cls)->tp_version_tag);
    return tv == 0 || cv == 0 ? 0 : (tv << 32) | cv;  // (0: no key - no stored key has a zero half)
}

static inline size_t
paal_abc_index(uint64_t key)
{
    return static_cast<size_t>((key * UINT64_C(0x9E3779B97F4A7C15)) >> (64 - PAAL_ABC_BITS));
}

// The remembered answer for an instance of `tp` against `cls`: 1, 0, or -1 for none.
static inline int
paal_abc_lookup(PyTypeObject *tp, PyObject *cls, uint64_t *counter)
{
    uint64_t generation = _Py_atomic_load_uint64_acquire(&paal_abc_generation);
    if (generation != _Py_atomic_load_uint64(counter)) {
        return -1;
    }
    uint64_t key = paal_abc_key(tp, cls);
    if (key == 0) {
        return -1;
    }
    size_t i = paal_abc_index(key);
    if (_Py_atomic_load_uint64_relaxed(&paal_abc_yes[i]) == key) {
        return 1;
    }
    if (_Py_atomic_load_uint64_relaxed(&paal_abc_no[i]) == key) {
        return 0;
    }
    return -1;
}

// Remember `r`, the C function's answer for `key`, asked while the counter read `asked_at`.
static void
paal_abc_remember(uint64_t key, uint64_t *counter, uint64_t asked_at, int r)
{
    PyMutex_Lock(&paal_abc_mutex);
    if (_Py_atomic_load_uint64(counter) == asked_at) {
        if (_Py_atomic_load_uint64_relaxed(&paal_abc_generation) != asked_at) {
            _Py_atomic_store_uint64_release(&paal_abc_generation, PAAL_ABC_NO_GENERATION);
            for (size_t i = 0; i < (size_t{1} << PAAL_ABC_BITS); i++) {
                _Py_atomic_store_uint64_relaxed(&paal_abc_yes[i], 0);
                _Py_atomic_store_uint64_relaxed(&paal_abc_no[i], 0);
            }
            _Py_atomic_store_uint64_release(&paal_abc_generation, asked_at);
        }
        size_t i = paal_abc_index(key);
        uint64_t *other = r ? paal_abc_no : paal_abc_yes;
        if (_Py_atomic_load_uint64_relaxed(&other[i]) == key) {
            _Py_atomic_store_uint64_relaxed(&other[i], 0);
        }
        _Py_atomic_store_uint64_relaxed(&(r ? paal_abc_yes : paal_abc_no)[i], key);
    }
    PyMutex_Unlock(&paal_abc_mutex);
}

// Is `cls` an ABC whose checks are the standard library's - its type the pinned ABCMeta, or a cached
// ABCMeta subclass that does not override __instancecheck__ or __subclasscheck__, unchanged?
static inline bool
paal_abc_is(PyObject *cls)
{
    PyTypeObject *meta = static_cast<PyTypeObject *>(_Py_atomic_load_ptr_acquire(&paal_abc_meta));
    if (meta == nullptr || _Py_atomic_load_uint_relaxed(&meta->tp_version_tag) != paal_abc_meta_version) {
        return false;
    }
    PyTypeObject *mt = Py_TYPE(cls);
    return mt == meta || paal_abc_submeta_cached(mt);
}

// Slow-path variant used by paal_isinstance (which may probe and cache an ABCMeta subclass once).
static inline bool
paal_abc_is_or_probe(PyObject *cls)
{
    PyTypeObject *meta = static_cast<PyTypeObject *>(_Py_atomic_load_ptr_acquire(&paal_abc_meta));
    if (meta == nullptr || _Py_atomic_load_uint_relaxed(&meta->tp_version_tag) != paal_abc_meta_version) {
        return false;
    }
    return paal_abc_submeta_probe(Py_TYPE(cls), meta);
}

// isinstance(inst, cls) for such a class: the remembered answer, or the C function's - then remembered.
static int
paal_abc_instance(PyObject *inst, PyObject *cls)
{
    PyTypeObject *tp = Py_TYPE(inst);
    uint64_t *counter = paal_abc_counter;
    uint64_t asked_at = 0;
    uint64_t key = 0;
    if (counter != nullptr) {
        int known = paal_abc_lookup(tp, cls, counter);
        if (known >= 0) {
            return known;
        }
        asked_at = _Py_atomic_load_uint64(counter);
        // (a type no lookup has cached yet has no version: given one now, so that the first answer has a key)
        PyUnstable_Type_AssignVersionTag(tp);
        PyUnstable_Type_AssignVersionTag(reinterpret_cast<PyTypeObject *>(cls));
        key = paal_abc_key(tp, cls);
    }
    PyObject *res = PyObject_CallFunctionObjArgs(paal_abc_check, cls, inst, nullptr);
    if (res == nullptr) {
        return -1;
    }
    bool answered = res == Py_True || res == Py_False;
    int r = PyObject_IsTrue(res);
    Py_DECREF(res);
    // (the check can run a __subclasshook__: remembered only if the instance is still of that type, and both types
    // are as they were when asked - and for a type whose __class__ is its type, at this very version)
    if (answered && key != 0 && Py_TYPE(inst) == tp && paal_abc_key(tp, cls) == key &&
            paal_plain_class_version(tp) == static_cast<unsigned int>(key >> 32)) {
        paal_abc_remember(key, counter, asked_at, r);
    }
    return r;
}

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
    PyMutex_Lock(&paal_abc_mutex);
    if (paal_abc_meta == nullptr) {
        PaalAbcModuleState *state = PyModule_Check(abc_module) ?
            static_cast<PaalAbcModuleState *>(PyModule_GetState(abc_module)) : nullptr;
        if (state != nullptr && state->abc_data_type == data_type &&
                _Py_atomic_load_uint64(&state->abc_invalidation_counter) == token) {
            Py_INCREF(abc_module);  // (the state is the module's: kept for good)
            paal_abc_counter = &state->abc_invalidation_counter;
        }
        paal_abc_meta_version = version;
        paal_abc_check = Py_NewRef(check);
        PyObject *ni = PyUnicode_InternFromString("__instancecheck__");
        PyObject *ns = PyUnicode_InternFromString("__subclasscheck__");
        if (ni != nullptr && ns != nullptr) {
            paal_name_instancecheck = ni;
            paal_name_subclasscheck = ns;
            paal_abc_instcheck_fn = _PyType_LookupRef(meta, ni);
            paal_abc_subcheck_fn = _PyType_LookupRef(meta, ns);
        } else {
            Py_XDECREF(ni);
            Py_XDECREF(ns);
            PyErr_Clear();
        }
        Py_INCREF(meta);
        _Py_atomic_store_ptr_release(&paal_abc_meta, meta);
    }
    bool remembering = paal_abc_counter != nullptr && paal_abc_meta == meta && paal_abc_meta_version == version &&
        paal_abc_check == check;
    PyMutex_Unlock(&paal_abc_mutex);
    return remembering;
}


uintptr_t
paal_abc_counter_addr(void)
{
    return reinterpret_cast<uintptr_t>(paal_abc_counter);
}


bool
paal_sga_setup(PyTypeObject *sga_type, unsigned int version)
{
    if (sga_type == nullptr || version == 0) {
        return false;
    }
    PyMutex_Lock(&paal_abc_mutex);
    if (paal_sga_type == nullptr) {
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
            paal_name_origin = oname;
            paal_sga_version = version;
            paal_sga_origin_idx = idx;
            Py_INCREF(sga_type);
            _Py_atomic_store_ptr_release(&paal_sga_type, sga_type);
        }
        else {
            PyErr_Clear();
        }
    }
    bool ok = paal_sga_type == sga_type && paal_sga_version == version;
    PyMutex_Unlock(&paal_abc_mutex);
    return ok;
}

bool
paal_sga_origin_layout(unsigned int *version_out, Py_ssize_t *value_off_out, Py_ssize_t *valid_off_out)
{
    PyTypeObject *sga = static_cast<PyTypeObject *>(_Py_atomic_load_ptr_acquire(&paal_sga_type));
    if (sga == nullptr || paal_sga_origin_idx < 0 || paal_sga_version == 0) {
        return false;
    }
    if (_Py_atomic_load_uint_relaxed(&sga->tp_version_tag) != paal_sga_version) {
        return false;
    }
    *version_out = paal_sga_version;
    *value_off_out = sga->tp_basicsize + static_cast<Py_ssize_t>(offsetof(PyDictValues, values))
        + paal_sga_origin_idx * static_cast<Py_ssize_t>(sizeof(PyObject *));
    *valid_off_out = sga->tp_basicsize + static_cast<Py_ssize_t>(offsetof(PyDictValues, valid));
    return true;
}

// The version at which `tp`'s __class__ is object's own - its attribute lookup the generic one, or the type exactly
// `type` (docs/55: a class's __class__ is looked up on the metatype first, where object's descriptor is a data
// descriptor and wins), and the name resolving on it to that very descriptor - or 0.
static unsigned int
paal_plain_class_version(PyTypeObject *tp)
{
    if (tp->tp_getattro != PyObject_GenericGetAttr && tp != &PyType_Type) {
        return 0;
    }
    if (paal_object_class_descr == nullptr) {
        PyObject *name = PyUnicode_InternFromString("__class__");
        PyObject *dict = name != nullptr ? PyObject_GetAttrString(reinterpret_cast<PyObject *>(&PyBaseObject_Type), "__dict__") : nullptr;
        PyObject *descr = dict != nullptr ? PyObject_GetItem(dict, name) : nullptr;
        Py_XDECREF(dict);
        if (descr == nullptr) {
            Py_XDECREF(name);
            PyErr_Clear();
            return 0;
        }
        PyObject *expected = nullptr;
        if (!_Py_atomic_compare_exchange_ptr(&paal_name_class, &expected, name)) {
            Py_DECREF(name);
        }
        expected = nullptr;
        if (!_Py_atomic_compare_exchange_ptr(&paal_object_class_descr, &expected, descr)) {
            Py_DECREF(descr);
        }
    }
    unsigned int version = _Py_atomic_load_uint_relaxed(&tp->tp_version_tag);
    if (version == 0) {
        return 0;
    }
    PyObject *found = _PyType_LookupRef(tp, static_cast<PyObject *>(_Py_atomic_load_ptr(&paal_name_class)));
    bool plain = found == static_cast<PyObject *>(_Py_atomic_load_ptr(&paal_object_class_descr));
    Py_XDECREF(found);
    // (the lookup may have assigned the type a version - or the type changed under it: only a version that stood
    // on both sides of it names the state that was looked at)
    return plain && _Py_atomic_load_uint_relaxed(&tp->tp_version_tag) == version ? version : 0;
}

// Remember `tp` in isinstance's negative-answer table (see above) if its __class__ is object's own.
static void
paal_plain_class_remember(PyTypeObject *tp)
{
    unsigned int version = paal_plain_class_version(tp);
    if (version != 0) {
        PaalPlainClassEntry *e = &paal_plain_class_cache[paal_plain_class_index(tp)];
        _Py_atomic_store_ptr_relaxed(&e->tp, tp);
        _Py_atomic_store_uint32_relaxed(&e->version, version);
    }
}


// The full isinstance check, with the table filled after a "no" - and (docs/55) a tuple of classes answered as
// object_recursive_isinstance answers it, item by item in order, without what it pays per item on a miss: an item
// that is the instance's type, or a plain class it derives from, is a yes; a plain class it does not derive from is
// a no at once when the instance's type is one the table remembers (the __class__ fallback - an attribute lookup
// per item - cannot say otherwise); an ABC is its remembered answer or its C check (docs/60). From the first item
// that is anything else (a nested tuple, a union, another metaclass), or a plain class against a type the table
// does not know, the rest go to PyObject_IsInstance one by one, in order - which is what it does with the tuple.
static int
paal_isinstance(PyObject *inst, PyObject *cls)
{
    PyTypeObject *tp = Py_TYPE(inst);
    if (PyTuple_CheckExact(cls)) {
        bool plain = paal_plain_class_cached(tp);
        Py_ssize_t n = PyTuple_GET_SIZE(cls);
        Py_ssize_t i = 0;
        for (; i < n; i++) {
            PyObject *item = PyTuple_GET_ITEM(cls, i);
            if (reinterpret_cast<PyObject *>(tp) == item) {
                return 1;
            }
            if (PyType_CheckExact(item)) {
                if (PyType_IsSubtype(tp, reinterpret_cast<PyTypeObject *>(item))) {
                    return 1;
                }
                if (!plain) {
                    break;
                }
            }
            else if (paal_abc_is_or_probe(item)) {
                int r = paal_abc_instance(inst, item);
                if (r != 0) {
                    return r;
                }
            }
            else if (PyObject *origin = paal_sga_unwrap(item)) {
                int r = -2;
                if (PyType_CheckExact(origin)) {
                    r = PyType_IsSubtype(tp, reinterpret_cast<PyTypeObject *>(origin)) ? 1 : 0;
                }
                else if (paal_abc_is_or_probe(origin) && (plain || paal_plain_class_version(tp) != 0)) {
                    r = paal_abc_instance(inst, origin);
                }
                Py_DECREF(origin);
                if (r == -2) {
                    break;
                }
                if (r != 0) {
                    return r;
                }
            }
            else {
                break;
            }
        }
        for (; i < n; i++) {
            int r = PyObject_IsInstance(inst, PyTuple_GET_ITEM(cls, i));
            if (r != 0) {
                return r;
            }
        }
        paal_plain_class_remember(tp);
        return 0;
    }
    if (paal_abc_is_or_probe(cls)) {
        return paal_abc_instance(inst, cls);
    }
    if (PyObject *origin = paal_sga_unwrap(cls)) {
        if (PyType_CheckExact(origin)) {
            int r = PyType_IsSubtype(tp, reinterpret_cast<PyTypeObject *>(origin)) ? 1 : 0;
            Py_DECREF(origin);
            return r;
        }
        if (paal_abc_is_or_probe(origin) &&
                (paal_plain_class_cached(tp) || paal_plain_class_version(tp) != 0)) {
            int r = paal_abc_instance(inst, origin);
            Py_DECREF(origin);
            return r;
        }
        Py_DECREF(origin);
    }
    int r = PyObject_IsInstance(inst, cls);
    if (r == 0 && PyType_CheckExact(cls)) {
        paal_plain_class_remember(tp);
    }
    return r;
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
static inline bool
paal_plain_class_check_and_remember(PyTypeObject *tp)
{
    if (paal_plain_class_cached(tp)) {
        return true;
    }
    if (_Py_atomic_load_ptr(&paal_object_class_descr) == nullptr) {
        return false;
    }
    if (_Py_atomic_load_uint_relaxed(&tp->tp_version_tag) == 0) {
        PyUnstable_Type_AssignVersionTag(tp);
    }
    unsigned int version = paal_plain_class_version(tp);
    if (version == 0) {
        return false;
    }
    PaalPlainClassEntry *e = &paal_plain_class_cache[paal_plain_class_index(tp)];
    _Py_atomic_store_ptr_relaxed(&e->tp, tp);
    _Py_atomic_store_uint32_relaxed(&e->version, version);
    return true;
}

// Pure C megamorphic `owner.__class__`: returns Py_NewRef(Py_TYPE(owner)) if tp has plain object.__class__
// (no custom __getattribute__ or __class__ descriptor), else nullptr (leave to interpreter).
static PyObject *
paal_load_class(PyObject *owner)
{
    PyTypeObject *tp = Py_TYPE(owner);
    if (paal_plain_class_check_and_remember(tp)) {
        return Py_NewRef(reinterpret_cast<PyObject *>(tp));
    }
    return nullptr;
}

// isinstance where it can be answered without running any Python (docs/62) - for an inlined body, which must not
// run any: the instance's exact type; a plain class it derives from (the mro scan), or does not when its type has
// plain object.__class__; an ABC's remembered answer (docs/60); an exact tuple of such items, answered in order
// up to the first that is not known. -1: not known - the body deopts, and the call it stood for is run for real.
static int
paal_isinstance_remembered(PyObject *inst, PyObject *cls)
{
    PyTypeObject *tp = Py_TYPE(inst);
    Py_ssize_t n = 1;
    PyObject *const *items = &cls;
    if (PyTuple_CheckExact(cls)) {
        n = PyTuple_GET_SIZE(cls);
        items = &PyTuple_GET_ITEM(cls, 0);
    }
    bool plain_checked = false;
    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *item = items[i];
        if (reinterpret_cast<PyObject *>(tp) == item) {
            return 1;
        }
        if (PyType_CheckExact(item)) {
            if (PyType_IsSubtype(tp, reinterpret_cast<PyTypeObject *>(item))) {
                return 1;
            }
            if (!plain_checked) {
                if (!paal_plain_class_check_and_remember(tp)) {
                    return -1;
                }
                plain_checked = true;
            }
        }
        else if (paal_abc_is(item) && paal_abc_counter != nullptr) {
            int known = paal_abc_lookup(tp, item, paal_abc_counter);
            if (known != 0) {
                return known;
            }
        }
        else if (PyObject *origin = paal_sga_unwrap(item)) {
            int known = -1;
            if (PyType_CheckExact(origin)) {
                known = PyType_IsSubtype(tp, reinterpret_cast<PyTypeObject *>(origin)) ? 1 : 0;
            }
            else if (paal_abc_is(origin) && paal_abc_counter != nullptr) {
                known = paal_abc_lookup(tp, origin, paal_abc_counter);
            }
            Py_DECREF(origin);
            if (known != 0) {
                return known;
            }
        }
        else {
            return -1;
        }
    }
    return 0;
}

// issubclass where it can be answered without running any Python: `derived` is a PyTypeObject, `cls` is a plain
// `type` (exact PyType_IsSubtype), an ABC with a remembered answer, or an exact tuple of such items.
static int
paal_issubclass_remembered(PyObject *derived, PyObject *cls)
{
    if (!PyType_Check(derived)) {
        return -1;
    }
    PyTypeObject *sub = reinterpret_cast<PyTypeObject *>(derived);
    Py_ssize_t n = 1;
    PyObject *const *items = &cls;
    if (PyTuple_CheckExact(cls)) {
        n = PyTuple_GET_SIZE(cls);
        items = &PyTuple_GET_ITEM(cls, 0);
    }
    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *item = items[i];
        if (PyType_CheckExact(item)) {
            if (derived == item || PyType_IsSubtype(sub, reinterpret_cast<PyTypeObject *>(item))) {
                return 1;
            }
        }
        else if (paal_abc_is(item) && paal_abc_counter != nullptr) {
            int known = paal_abc_lookup(sub, item, paal_abc_counter);
            if (known != 0) {
                return known;
            }
        }
        else if (PyObject *origin = paal_sga_unwrap(item)) {
            int known = -1;
            if (PyType_CheckExact(origin)) {
                known = (derived == origin || PyType_IsSubtype(sub, reinterpret_cast<PyTypeObject *>(origin))) ? 1 : 0;
            }
            else if (paal_abc_is(origin) && paal_abc_counter != nullptr) {
                known = paal_abc_lookup(sub, origin, paal_abc_counter);
            }
            Py_DECREF(origin);
            if (known != 0) {
                return known;
            }
        }
        else {
            return -1;
        }
    }
    return 0;
}

static int
paal_issubclass(PyObject *derived, PyObject *cls)
{
    PyObject *unwrapped = PyType_Check(derived) ? paal_sga_unwrap(cls) : nullptr;
    PyObject *target = unwrapped != nullptr ? unwrapped : cls;
    if (PyType_Check(derived)) {
        PyTypeObject *sub = reinterpret_cast<PyTypeObject *>(derived);
        if (unwrapped != nullptr && PyType_CheckExact(unwrapped)) {
            int r = (derived == unwrapped || PyType_IsSubtype(sub, reinterpret_cast<PyTypeObject *>(unwrapped))) ? 1 : 0;
            Py_DECREF(unwrapped);
            return r;
        }
        if (paal_abc_counter != nullptr && paal_abc_is_or_probe(target)) {
            int known = paal_abc_lookup(sub, target, paal_abc_counter);
            if (known >= 0) {
                Py_XDECREF(unwrapped);
                return known;
            }
            uint64_t asked_at = _Py_atomic_load_uint64(paal_abc_counter);
            uint64_t key = paal_abc_key(sub, target);
            if (key == 0) {
                PyUnstable_Type_AssignVersionTag(sub);
                PyUnstable_Type_AssignVersionTag(reinterpret_cast<PyTypeObject *>(target));
                key = paal_abc_key(sub, target);
            }
            int r = PyObject_IsSubclass(derived, target);
            if (r >= 0 && key != 0 && paal_abc_key(sub, target) == key &&
                    paal_plain_class_version(sub) == static_cast<unsigned int>(key >> 32)) {
                paal_abc_remember(key, paal_abc_counter, asked_at, r);
            }
            Py_XDECREF(unwrapped);
            return r;
        }
    }
    Py_XDECREF(unwrapped);
    return PyObject_IsSubclass(derived, cls);
}


// 4-word (2-NO + 2-YES LRU) isinstance site cache: `words` layout is [no0, no1, yes0, yes1].
static int
paal_isinstance_site4(PyObject *inst, PyObject *cls, uint64_t *words)
{
    PyTypeObject *tp = Py_TYPE(inst);
    uint32_t version = FT_ATOMIC_LOAD_UINT_RELAXED(tp->tp_version_tag);
    int known = paal_isinstance_remembered(inst, cls);
    if (known < 0 || version == 0) {
        return known;
    }
    Py_ssize_t n = 1;
    PyObject *const *items = &cls;
    if (PyTuple_CheckExact(cls)) {
        n = PyTuple_GET_SIZE(cls);
        items = &PyTuple_GET_ITEM(cls, 0);
    }
    for (Py_ssize_t i = 0; i < n; i++) {
        if (!PyType_CheckExact(items[i])) {
            return known;
        }
    }
    if (FT_ATOMIC_LOAD_UINT_RELAXED(tp->tp_version_tag) == version) {
        int base = known ? 2 : 0;
        uint64_t prev = _Py_atomic_load_uint64_relaxed(&words[base]);
        if (prev != version) {
            _Py_atomic_store_uint64_relaxed(&words[base + 1], prev);
            _Py_atomic_store_uint64_relaxed(&words[base], version);
        }
    }
    return known;
}

// ABC / typing._SpecialGenericAlias inline site cache (3 packed 64-bit words: [yes0, no0, no1]), where each word
// atomically packs `(abc_counter << 32) | tp_version_tag`. Single-word atomic compare prevents torn reads across
// concurrent ABC.register() invalidations on free-threaded builds.
static int
paal_isinstance_abc_site(PyObject *inst, PyObject *cls, uint64_t *words)
{
    uint64_t *counter = paal_abc_counter;
    uint64_t tok0 = counter != nullptr ? _Py_atomic_load_uint64(counter) : 0;
    PyTypeObject *tp = Py_TYPE(inst);
    uint32_t version = FT_ATOMIC_LOAD_UINT_RELAXED(tp->tp_version_tag);
    int known = paal_isinstance_remembered(inst, cls);
    if (known < 0 || version == 0 || counter == nullptr || tok0 == 0 || tok0 >= (UINT64_C(1) << 31)) {
        return known;
    }
    if (FT_ATOMIC_LOAD_UINT_RELAXED(tp->tp_version_tag) == version && _Py_atomic_load_uint64(counter) == tok0) {
        uint64_t packed = (tok0 << 32) | static_cast<uint64_t>(version);
        if (known) {
            _Py_atomic_store_uint64_relaxed(&words[0], packed);
        }
        else {
            uint64_t prev = _Py_atomic_load_uint64_relaxed(&words[1]);
            if (prev != packed) {
                _Py_atomic_store_uint64_relaxed(&words[2], prev);
                _Py_atomic_store_uint64_relaxed(&words[1], packed);
            }
        }
    }
    return known;
}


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
static PyObject *paal_tuple_new_builtin = nullptr;  // tuple.__new__ (tuple's dict holds it for good)
static PyObject *paal_str_tuple_new = nullptr;      // "_tuple_new", interned (immortal)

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
    PyObject *tuple_new = _PyType_Lookup(&PyTuple_Type, &_Py_ID(__new__));  // borrowed; tuple's dict keeps it
    PyObject *name = PyUnicode_InternFromString("_tuple_new");
    if (name == nullptr) {
        return -1;
    }
    _PyUnicode_InternImmortal(PyInterpreterState_Get(), &name);
    paal_str_tuple_new = name;
    paal_tuple_new_builtin = tuple_new;
    PyObject *cname = PyUnicode_InternFromString("__class__");
    if (cname == nullptr) {
        return -1;
    }
    _PyUnicode_InternImmortal(PyInterpreterState_Get(), &cname);
    PyObject *cdescr = _PyType_LookupRef(&PyBaseObject_Type, cname);
    if (cdescr != nullptr) {
        PyObject *expected = nullptr;
        if (!_Py_atomic_compare_exchange_ptr(&paal_name_class, &expected, cname)) {
            Py_DECREF(cname);
        }
        expected = nullptr;
        if (!_Py_atomic_compare_exchange_ptr(&paal_object_class_descr, &expected, cdescr)) {
            Py_DECREF(cdescr);
        }
    }
    else {
        Py_DECREF(cname);
        PyErr_Clear();
    }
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
static PyObject *paal_call_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg);

// Cold fallback for CALL_BOUND (compile-time bound borrowed stackrefs in `bound_buf = [func, arg0..arg{nparams-1}]`,
// `caller->stackpointer` already below the original call window). Does NOT consume `bound_buf`.
static PyObject *
paal_call_bound(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *bound_buf,
    int nparams,
    PaalCodeState *code_state)
{
    PyCodeObject *code = code_state->code;
    PyObject *func_obj = PyStackRef_AsPyObjectBorrow(bound_buf[0]);
    if (__builtin_expect((code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0, 0) &&
            paal_function_is_plain(func_obj)) {
        PyObject *items[PAAL_MAX_BOUND];
        for (int i = 0; i < nparams; i++) {
            items[i] = PyStackRef_AsPyObjectBorrow(bound_buf[i + 1]);
        }
        PyObject *gen = paal_rt_make_gen_direct_borrowed(
            tstate, func_obj, nullptr, items, nparams, nullptr, 0, code_state);
        if (gen != nullptr) {
            return gen;
        }
    }
    if (_PyThreadState_HasStackSpace(tstate, code_state->framesize)) {
        _PyStackRef func_sr = PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(bound_buf[0]));
        _PyInterpreterFrame *callee = paal_frame_push(
            tstate, func_sr, code, code_state->framesize, code_state->nlocalsplus, nparams, caller);
        for (int i = 0; i < nparams; i++) {
            callee->localsplus[i] = PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(bound_buf[i + 1]));
        }
        return paal_rt_eval_pushed_frame_known(tstate, callee, code_state);
    }
    // Data-stack chunk boundary fallback: invoke via PyObject_Vectorcall with strong temporary refs.
    PyObject *func = Py_NewRef(PyStackRef_AsPyObjectBorrow(bound_buf[0]));
    PyObject *args_o_buf[PAAL_MAX_BOUND + 1];
    for (int i = 0; i < nparams; i++) {
        args_o_buf[i + 1] = Py_NewRef(PyStackRef_AsPyObjectBorrow(bound_buf[i + 1]));
    }
    int argcount = code->co_argcount;
    int kwonly = code->co_kwonlyargcount;
    PyObject *kwnames = nullptr;
    bool ok = true;
    if (kwonly > 0) {
        kwnames = PyTuple_New(kwonly);
        if (kwnames == nullptr) {
            ok = false;
        }
        else {
            for (int i = 0; i < kwonly; i++) {
                PyTuple_SET_ITEM(kwnames, i, Py_NewRef(PyTuple_GET_ITEM(code->co_localsplusnames, argcount + i)));
            }
        }
    }
    PyObject *res = nullptr;
    if (ok) {
        res = PyObject_Vectorcall(
            func, args_o_buf + 1, static_cast<size_t>(argcount) | PY_VECTORCALL_ARGUMENTS_OFFSET, kwnames);
    }
    Py_XDECREF(kwnames);
    for (int i = nparams - 1; i >= 0; i--) {
        Py_DECREF(args_o_buf[i + 1]);
    }
    Py_DECREF(func);
    return res;
}


static inline Py_ssize_t
paal_dictkeys_get_index_atomic(const PyDictKeysObject *keys, size_t i)
{
    int log2size = keys->dk_log2_size;
    if (log2size < 8) {
        return _Py_atomic_load_int8_relaxed(&reinterpret_cast<const int8_t *>(keys->dk_indices)[i]);
    }
    if (log2size < 16) {
        return _Py_atomic_load_int16_relaxed(&reinterpret_cast<const int16_t *>(keys->dk_indices)[i]);
    }
    if (log2size < 32) {
        return _Py_atomic_load_int32_relaxed(&reinterpret_cast<const int32_t *>(keys->dk_indices)[i]);
    }
    return _Py_atomic_load_int64_relaxed(&reinterpret_cast<const int64_t *>(keys->dk_indices)[i]);
}


// Lock-free hash probe of split unicode keys (`ht_cached_keys`, fixed table size): returns index >= 0 on hit,
// -1 on definite miss, -2 on concurrent key mutation (caller falls back to dk_mutex).
static inline Py_ssize_t
paal_unicode_keys_index_threadsafe(PyDictKeysObject *dk, PyObject *name)
{
    Py_hash_t hash = PyObject_Hash(name);
    size_t mask = (static_cast<size_t>(1) << dk->dk_log2_size) - 1;
    size_t perturb = static_cast<size_t>(hash);
    size_t i = perturb & mask;
    PyDictUnicodeEntry *entries = DK_UNICODE_ENTRIES(dk);
    for (;;) {
        Py_ssize_t ix = paal_dictkeys_get_index_atomic(dk, i);
        if (ix >= 0) {
            PyObject *ek = static_cast<PyObject *>(_Py_atomic_load_ptr_consume(&entries[ix].me_key));
            if (ek == name) {
                return ix;
            }
            if (ek != nullptr) {
                if (_Py_IsImmortal(ek)) {
                    if (FT_ATOMIC_LOAD_SSIZE_RELAXED(reinterpret_cast<PyASCIIObject *>(ek)->hash) == hash &&
                            _PyUnicode_Equal(ek, name)) {
                        return ix;
                    }
                }
                else {
                    if (!_Py_TryIncrefCompare(&entries[ix].me_key, ek)) {
                        return -2;
                    }
                    bool eq = FT_ATOMIC_LOAD_SSIZE_RELAXED(reinterpret_cast<PyASCIIObject *>(ek)->hash) == hash &&
                        _PyUnicode_Equal(ek, name);
                    Py_DECREF(ek);
                    if (eq) {
                        return ix;
                    }
                }
            }
        }
        else if (ix == DKIX_EMPTY) {
            return -1;
        }
        perturb >>= 5;
        i = mask & (i * 5 + perturb + 1);
    }
}


// Lock-free seqlock cache of confirmed absent split-dict keys AND resolved deferred-RC PyFunctionObject methods
// (for paal_resolve_method). Only caches immortal str keys (`_Py_IsImmortal(name)`) and deferred-RC functions
// (`_PyObject_HasDeferredRefcount(fn)`, never freed while attached), keyed by unique `dk_version` + `tp_version_tag`.
struct PaalAbsentKeyEntry {
    uint32_t seq;
    uint32_t keys_version;
    uint32_t tp_version;
    PyDictKeysObject *keys;
    PyObject *name;
    PyTypeObject *tp;
    PyObject *fn;
};
static const int PAAL_ABSENT_KEY_BITS = 10;
static PaalAbsentKeyEntry paal_absent_key_cache[1 << PAAL_ABSENT_KEY_BITS];

static inline size_t
paal_absent_key_slot(PyDictKeysObject *keys, PyObject *name)
{
    return static_cast<size_t>(
        ((reinterpret_cast<uintptr_t>(keys) ^ reinterpret_cast<uintptr_t>(name)) *
            UINT64_C(0x9E3779B97F4A7C15)) >> (64 - PAAL_ABSENT_KEY_BITS));
}


// Pure C dynamic method lookup for fused `getattr(obj, name)(*args)`: returns a new ref to the plain PyFunctionObject
// method on `Py_TYPE(obj)` when `name` is an exact str, `tp` uses generic getattr, and `obj` does not shadow `name` in
// its instance dict / inline values. Returns nullptr on any miss/shadowing/descriptor/non-function (runs zero Python).
static PyObject *
paal_resolve_method(PyObject *obj, PyObject *name)
{
    if (!PyUnicode_CheckExact(name)) {
        return nullptr;
    }
    PyTypeObject *tp = Py_TYPE(obj);
    if (tp->tp_getattro != PyObject_GenericGetAttr) {
        return nullptr;
    }
    PaalAbsentKeyEntry *ae = nullptr;
    PyDictKeysObject *split_keys = nullptr;
    uint32_t keys_ver = 0;
    uint32_t tp_ver = _Py_atomic_load_uint_relaxed(&tp->tp_version_tag);
    bool can_cache = false;
    if (tp->tp_flags & Py_TPFLAGS_MANAGED_DICT) {
        if ((tp->tp_flags & (Py_TPFLAGS_INLINE_VALUES | Py_TPFLAGS_HEAPTYPE)) ==
                (Py_TPFLAGS_INLINE_VALUES | Py_TPFLAGS_HEAPTYPE)) {
            PyDictValues *values = _PyObject_InlineValues(obj);
            if (!_Py_atomic_load_uint8_relaxed(&values->valid)) {
                return nullptr;
            }
            PyDictKeysObject *keys = reinterpret_cast<PyHeapTypeObject *>(tp)->ht_cached_keys;
            if (keys == nullptr || keys->dk_kind != DICT_KEYS_SPLIT) {
                return nullptr;
            }
            split_keys = keys;
            keys_ver = _Py_atomic_load_uint32_relaxed(&keys->dk_version);
            bool absent = false;
            if (keys_ver != 0 && _Py_IsImmortal(name)) {
                ae = &paal_absent_key_cache[paal_absent_key_slot(keys, name)];
                uint32_t s1 = _Py_atomic_load_uint32_acquire(&ae->seq);
                if ((s1 & 1) == 0 && s1 != 0) {
                    PyDictKeysObject *ck = static_cast<PyDictKeysObject *>(_Py_atomic_load_ptr_relaxed(&ae->keys));
                    PyObject *cn = static_cast<PyObject *>(_Py_atomic_load_ptr_relaxed(&ae->name));
                    uint32_t cv = _Py_atomic_load_uint32_relaxed(&ae->keys_version);
                    PyTypeObject *ctp = static_cast<PyTypeObject *>(_Py_atomic_load_ptr_relaxed(&ae->tp));
                    uint32_t ctv = _Py_atomic_load_uint32_relaxed(&ae->tp_version);
                    PyObject *cfn = static_cast<PyObject *>(_Py_atomic_load_ptr_relaxed(&ae->fn));
                    std::atomic_thread_fence(std::memory_order_acquire);
                    uint32_t s2 = _Py_atomic_load_uint32_relaxed(&ae->seq);
                    if (s1 == s2 && ck == keys && cn == name && cv == keys_ver) {
                        if (!_Py_atomic_load_uint8(&values->valid) ||
                                _Py_atomic_load_uint32_relaxed(&keys->dk_version) != keys_ver) {
                            return nullptr;
                        }
                        if (cfn != nullptr && tp_ver != 0 && ctp == tp && ctv == tp_ver &&
                                _Py_atomic_load_uint_relaxed(&tp->tp_version_tag) == tp_ver) {
                            return Py_NewRef(cfn);
                        }
                        absent = true;
                        can_cache = true;
                    }
                }
            }
            if (!absent) {
                Py_ssize_t ix = paal_unicode_keys_index_threadsafe(keys, name);
                if (ix == -2) {
                    if (!PyMutex_LockFast(&keys->dk_mutex)) {
                        return nullptr;
                    }
                    ix = paal_unicode_keys_index(keys, name);
                    PyMutex_Unlock(&keys->dk_mutex);
                }
                if (!_Py_atomic_load_uint8(&values->valid)) {
                    return nullptr;
                }
                if (ix >= 0) {
                    if (_Py_atomic_load_ptr_relaxed(&values->values[ix]) != nullptr) {
                        return nullptr;
                    }
                }
                else if (ae != nullptr && _Py_atomic_load_uint32_relaxed(&keys->dk_version) == keys_ver) {
                    can_cache = true;
                }
            }
        }
        else {
            PyDictObject *d = static_cast<PyDictObject *>(
                _Py_atomic_load_ptr_relaxed(&_PyObject_ManagedDictPointer(obj)->dict));
            if (d != nullptr) {
                return nullptr;
            }
        }
    }
    else if (tp->tp_dictoffset != 0) {
        return nullptr;
    }
    PyObject *member = _PyType_LookupRef(tp, name);
    if (member == nullptr) {
        if (PyErr_Occurred()) {
            PyErr_Clear();
        }
        return nullptr;
    }
    if (Py_TYPE(member) != &PyFunction_Type) {
        Py_DECREF(member);
        return nullptr;
    }
    if (can_cache && ae != nullptr && split_keys != nullptr) {
        uint32_t tv_now = _Py_atomic_load_uint_relaxed(&tp->tp_version_tag);
        if (tv_now != 0 && tv_now == tp_ver &&
                _Py_atomic_load_uint32_relaxed(&split_keys->dk_version) == keys_ver &&
                _PyObject_HasDeferredRefcount(member)) {
            uint32_t s = _Py_atomic_load_uint32_relaxed(&ae->seq);
            if ((s & 1) == 0 && _Py_atomic_compare_exchange_uint32(&ae->seq, &s, s + 1)) {
                _Py_atomic_store_ptr_relaxed(&ae->keys, split_keys);
                _Py_atomic_store_ptr_relaxed(&ae->name, name);
                _Py_atomic_store_uint32_relaxed(&ae->keys_version, keys_ver);
                _Py_atomic_store_ptr_relaxed(&ae->tp, tp);
                _Py_atomic_store_uint32_relaxed(&ae->tp_version, tv_now);
                _Py_atomic_store_ptr_relaxed(&ae->fn, member);
                uint32_t next_s = (s + 2 == 0) ? 2u : (s + 2);
                _Py_atomic_store_uint32_release(&ae->seq, next_s);
            }
        }
    }
    return member;
}


static PyObject *
paal_make_gen1(PyThreadState *tstate, PyObject *func, PyObject *self, PaalCodeState *code_state)
{
    return paal_rt_make_gen_direct_borrowed(tstate, func, self, nullptr, 0, nullptr, 0, code_state);
}


// A known call (docs/54): the generated code guarded that window[0] is a function whose code is code_state->code and
// that window[1] is NULL or a self as the plan expected, so oparg plus that self is exactly the code's argcount (no
// defaults, keywords or varargs to bind). Push the frame with the arguments moved in and run it through the pinned
// code state - no dispatch, no code-state lookup. Out of machine stack, the general path raises as it always has.
static PyObject *
paal_call_known(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    int oparg,
    PaalCodeState *code_state)
{
    PyObject *func_obj = PyStackRef_AsPyObjectBorrow(window[0]);
    if (!paal_function_is_plain(func_obj)) {
        return paal_call_py(tstate, caller, window, oparg);
    }
    int has_self = !PyStackRef_IsNull(window[1]);
    int total_args = oparg + has_self;
    _PyStackRef *args = window + 2 - has_self;
    PyCodeObject *code = code_state->code;
    if (__builtin_expect((code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0, 0)) {
        PyObject *gen = paal_rt_make_gen_direct_window(
            tstate, caller, window, args, total_args, nullptr, 0, code_state);
        if (gen != nullptr) {
            return gen;
        }
    }
    if (!_PyThreadState_HasStackSpace(tstate, code_state->framesize)) {
        return paal_call_py(tstate, caller, window, oparg);
    }
    _PyInterpreterFrame *callee = paal_frame_push(
        tstate, window[0], code, code_state->framesize, code_state->nlocalsplus, total_args, caller);
    for (int i = 0; i < total_args; i++) {
        callee->localsplus[i] = args[i];
    }
    caller->stackpointer = window;  // the window belongs to the callee now (CPython's stack_pointer -= 2 + oparg)
    return paal_rt_eval_pushed_frame_known(tstate, callee, code_state);
}


// A known call that leaves trailing parameters to their defaults, or whose self slot is not what the exact plan
// expected (docs/55). The generated code guarded only that window[0] is a function running code_state->code - a code
// the plan admitted: no *args, **kwargs or keyword-only parameters. Whether a self is there is read here, and the
// parameters the arguments do not reach are filled from the function's __defaults__, as ceval's initialize_locals
// fills them (each a new reference; the tuple read as ceval reads it). Too many arguments, a parameter with no
// default, no room on the data stack: the general call, which raises what the interpreter raises.
static PyObject *
paal_call_known_defaults(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    int oparg,
    PaalCodeState *code_state)
{
    PyCodeObject *code = code_state->code;
    PyFunctionObject *func = reinterpret_cast<PyFunctionObject *>(PyStackRef_AsPyObjectBorrow(window[0]));
    int has_self = !PyStackRef_IsNull(window[1]);
    int total_args = oparg + has_self;
    int argcount = code->co_argcount;
    int missing = argcount - total_args;
    PyObject *defaults = func->func_defaults;
    Py_ssize_t ndefaults = (defaults != nullptr && PyTuple_CheckExact(defaults)) ? PyTuple_GET_SIZE(defaults) : 0;
    if (missing < 0 || missing > ndefaults || code->co_kwonlyargcount != 0 ||
            !paal_function_is_plain(reinterpret_cast<PyObject *>(func))) {
        return paal_call_py(tstate, caller, window, oparg);
    }
    _PyStackRef *args = window + 2 - has_self;
    if (__builtin_expect((code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0, 0)) {
        PyObject *gen = paal_rt_make_gen_direct_window(
            tstate, caller, window, args, total_args, defaults, missing, code_state);
        if (gen != nullptr) {
            return gen;
        }
    }
    if (!_PyThreadState_HasStackSpace(tstate, code->co_framesize)) {
        return paal_call_py(tstate, caller, window, oparg);
    }
    _PyInterpreterFrame *callee = paal_frame_push(
        tstate, window[0], code, code_state->framesize, code_state->nlocalsplus, argcount, caller);
    for (int i = 0; i < total_args; i++) {
        callee->localsplus[i] = args[i];
    }
    for (int j = 0; j < missing; j++) {
        callee->localsplus[total_args + j] =
            PyStackRef_FromPyObjectNew(PyTuple_GET_ITEM(defaults, ndefaults - missing + j));
    }
    caller->stackpointer = window;  // the window belongs to the callee now
    return paal_rt_eval_pushed_frame_known(tstate, callee, code_state);
}


// A property's getter called at the read (docs/55): CPython's LOAD_ATTR_PROPERTY. The generated code guarded the
// receiver type's version, which pins the property and so `fget`, a plain function the plan pinned; `slot` holds the
// receiver. While the getter still runs the planned code (one parameter, nothing to bind), its frame is pushed with
// the receiver MOVED in as self and run through the pinned code state. A replaced __code__, or no room on the data
// stack, is the ordinary call, the receiver closed after it. Either way the slot is consumed - the caller's
// stackpointer left at it - and the result is an owned reference, or NULL.
static PyObject *
paal_call_getter(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *slot,
    PyFunctionObject *fget,
    PaalCodeState *code_state)
{
    PyCodeObject *code = code_state->code;
    if (fget->func_code != reinterpret_cast<PyObject *>(code) ||
            !paal_function_is_plain(reinterpret_cast<PyObject *>(fget)) ||
            !_PyThreadState_HasStackSpace(tstate, code->co_framesize)) {
        _PyStackRef owner = *slot;
        PyObject *res = PyObject_CallOneArg(reinterpret_cast<PyObject *>(fget), PyStackRef_AsPyObjectBorrow(owner));
        *slot = PyStackRef_NULL;  // (the close discipline, docs/42: NULLed before its value is closed)
        caller->stackpointer = slot;
        PyStackRef_CLOSE(owner);
        return res;
    }
    _PyInterpreterFrame *callee = paal_frame_push(
        tstate, PyStackRef_FromPyObjectNew(reinterpret_cast<PyObject *>(fget)), code, code_state->framesize,
        code_state->nlocalsplus, 1, caller);
    callee->localsplus[0] = *slot;
    caller->stackpointer = slot;  // the receiver belongs to the getter's frame now
    return paal_rt_eval_pushed_frame_known(tstate, callee, code_state);
}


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


// Direct taking-window vectorcall for an immutable C type whose tp_vectorcall is fixed for the process's life
// (e.g. int, float, dict, list, map, enumerate, functools.partial): skips CALL_FOUND -> paal_rt_call_py ->
// paal_call_py -> paal_call_class -> paal_call_c -> paal_call dispatch layers.
static PyObject *
paal_call_vectorcall(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    int oparg,
    vectorcallfunc vc)
{
    PyObject *callable = PyStackRef_AsPyObjectBorrow(window[0]);
    PyObject *res = nullptr;
    PAAL_STACKREFS_TO_PYOBJECTS(window + 2, oparg, args_o);
    if (args_o != nullptr) {
        res = vc(callable, args_o, static_cast<size_t>(oparg) | PY_VECTORCALL_ARGUMENTS_OFFSET, nullptr);
        res = _Py_CheckFunctionResult(tstate, callable, res, nullptr);
        PAAL_STACKREFS_TO_PYOBJECTS_CLEANUP(args_o);
    }
    for (int i = 2 + oparg - 1; i >= 0; i--) {
        _PyStackRef tmp = window[i];
        window[i] = PyStackRef_NULL;
        PyStackRef_XCLOSE(tmp);
    }
    caller->stackpointer = window;
    return res;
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


// LOAD_SPECIAL (`with`'s __enter__ / __exit__ lookup): _INSERT_NULL + _LOAD_SPECIAL, transcribed. The generated code has
// already moved self up a slot and put a NULL below it (method_and_self = [NULL, self]); this resolves the special method
// on the type in place - [method, self] for a method descriptor, [bound, NULL] otherwise - exactly as ceval. Returns 1,
// or -1 with an exception set (the interpreter's TypeError when the method is missing). docs/41.
static int
paal_load_special(PyThreadState *tstate, _PyStackRef *method_and_self, int oparg)
{
    PyObject *name = _Py_SpecialMethods[oparg].name;
    int err = _PyObject_LookupSpecialMethod(name, method_and_self);
    if (err <= 0) {
        if (err == 0) {
            PyObject *owner = PyStackRef_AsPyObjectBorrow(method_and_self[1]);
            const char *errfmt = _PyEval_SpecialMethodCanSuggest(owner, oparg)
                ? _Py_SpecialMethods[oparg].error_suggestion
                : _Py_SpecialMethods[oparg].error;
            _PyErr_Format(tstate, PyExc_TypeError, errfmt, owner);
        }
        return -1;
    }
    return 1;
}


// The eval-breaker check the interpreter runs on every backedge (the _CHECK_PERIODIC half of JUMP_BACKWARD): report a
// QSBR quiescent state so free-threaded memory reclamation can make progress in tight loops, then service pending work
// (signals/KeyboardInterrupt, GIL requests, async exceptions, pending calls) if the breaker is armed. The generated code
// calls it only when work is pending, the instrumentation version moved, or a countdown expires (docs/40, 41). Returns 0
// when _Py_HandlePending set an exception (the error path), 2 when monitoring now wants this frame's events - a debugger
// or tool attached while the loop ran (the generated code then deopts to the interpreter), else 1.
static intptr_t
paal_check_periodic(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    _Py_qsbr_quiescent_state(reinterpret_cast<_PyThreadStateImpl *>(tstate)->qsbr);
    if (_Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & _PY_EVAL_EVENTS_MASK) {
        if (_Py_HandlePending(tstate) != 0) {
            return 0;
        }
    }
    return paal_rt_frame_wants_interpreter(tstate, frame) ? 2 : 1;
}


// The same after a call (docs/72), where ceval's CALL ends with its _CHECK_PERIODIC: for the frame that is running,
// which is the thread's current one - not passed, so that the generated code's passes know this call writes nothing
// in it (a call handed the frame may have moved its stackpointer, and what was known of its slots ends there).
static intptr_t
paal_check_pending(PyThreadState *tstate)
{
    return paal_check_periodic(tstate, tstate->current_frame);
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


// A NamedTuple constructed directly (docs/45): what calling the class does - type_call, the generated
// `__new__ = lambda _cls, a, b: _tuple_new(_cls, (a, b))`, tuple.__new__'s tuple_subtype_new, object_init accepting
// the arguments - without the Python frame or the intermediate tuple. The generated code has guarded the class itself
// and its version (so its __new__ is still `new_fn`); here: the function still runs `new_code`, monitoring does not
// want that code's events, and its private namespace still maps _tuple_new to tuple.__new__ (read through `cell`, as
// a global load reads - keys version, entry, value pointer; no lookup, no Python). Any of those failing, or the cell
// not yet filled, is PAAL_NOT_HANDLED: the ordinary call. Then tuple_subtype_new's own steps. The arguments are
// borrowed.
static PyObject *
paal_new_tuple_record(
    PyThreadState *tstate,
    PyTypeObject *tp,
    _PyStackRef *args,
    Py_ssize_t n,
    PyFunctionObject *new_fn,
    PyObject *new_code,
    PaalGlobalCell *cell)
{
    if (new_fn->func_code != new_code || !PyDict_CheckExact(new_fn->func_globals) ||
            !paal_function_is_plain(reinterpret_cast<PyObject *>(new_fn)) ||
            paal_rt_code_monitored(tstate->interp, reinterpret_cast<PyCodeObject *>(new_code))) {
        return PAAL_NOT_HANDLED;
    }
    PyDictObject *ns = reinterpret_cast<PyDictObject *>(new_fn->func_globals);
    PyDictKeysObject *keys = static_cast<PyDictKeysObject *>(_Py_atomic_load_ptr_acquire(&ns->ma_keys));
    uint32_t version = _Py_atomic_load_uint32_relaxed(&keys->dk_version);
    uint64_t guard = _Py_atomic_load_uint64_relaxed(&cell->guard);
    uint64_t entry = _Py_atomic_load_uint64_relaxed(&cell->entry);
    if (guard == 0 || (guard >> 32) != version || (entry >> 32) != version || (guard & 0xffffffff) != 0 ||
            !_PyObject_GC_IS_SHARED(ns)) {
        paal_global_cell_fill(ns, paal_str_tuple_new, cell);  // (no Python: str-keyed tables only)
        keys = static_cast<PyDictKeysObject *>(_Py_atomic_load_ptr_acquire(&ns->ma_keys));
        version = _Py_atomic_load_uint32_relaxed(&keys->dk_version);
        guard = _Py_atomic_load_uint64_relaxed(&cell->guard);
        entry = _Py_atomic_load_uint64_relaxed(&cell->entry);
        if (guard == 0 || (guard >> 32) != version || (entry >> 32) != version || (guard & 0xffffffff) != 0 ||
                !_PyObject_GC_IS_SHARED(ns)) {
            return PAAL_NOT_HANDLED;
        }
    }
    PyObject *value = static_cast<PyObject *>(_Py_atomic_load_ptr_relaxed(
        reinterpret_cast<PyObject **>(reinterpret_cast<char *>(keys) + (entry & 0xffffffff))));
    if (value != paal_tuple_new_builtin) {  // (a pointer compare: nothing is dereferenced)
        return PAAL_NOT_HANDLED;
    }
    PyObject *obj = tp->tp_alloc(tp, n);
    if (obj == nullptr) {
        return nullptr;
    }
    for (Py_ssize_t i = 0; i < n; i++) {
        PyTuple_SET_ITEM(obj, i, PyStackRef_AsPyObjectNew(args[i]));
    }
    _PyTuple_RESET_HASH_CACHE(obj);
    if (!_PyObject_GC_IS_TRACKED(obj)) {  // (PyType_GenericAlloc tracks already)
        _PyObject_GC_TRACK(obj);
    }
    return obj;
}


// A dataclass constructed directly (docs/45): object_new's allocation, then what its generated __init__ does - each
// field stored as PyObject_GenericSetAttr would store it in a fresh instance, planned per field as two words:
// `stores[2i]` the byte offset << 2, bit 0 set for a __slots__ member (clear: an inline value, then entered in the
// values' insertion order, as _PyObject_StoreInstanceAttribute does), bit 1 set for a constant; `stores[2i + 1]` the
// argument's index, or the constant itself (pinned by the code that holds it). The object is fresh - visible to no
// other thread - so no lock. The generated code has guarded the class and its version (so its __init__ is still `init_fn`); here: the
// function still runs `init_code`, monitoring does not want that code's events, and - the frozen form, which stores
// through `object.__setattr__` read from a closure cell - the cell still holds object. Any of those failing is
// PAAL_NOT_HANDLED: the ordinary call. The arguments are borrowed.
static PyObject *
paal_new_dataclass(
    PyThreadState *tstate,
    PyTypeObject *tp,
    _PyStackRef *args,
    Py_ssize_t n,
    const int64_t *stores,
    PyFunctionObject *init_fn,
    PyObject *init_code,
    PyObject *cell)
{
    uintptr_t cell_bits = reinterpret_cast<uintptr_t>(cell);
    PyObject *cell_obj = reinterpret_cast<PyObject *>(cell_bits & ~uintptr_t{1});
    PyObject *want_cell = (cell_bits & 1)
        ? static_cast<PyObject *>(_Py_atomic_load_ptr_relaxed(&paal_object_setattr))
        : reinterpret_cast<PyObject *>(&PyBaseObject_Type);
    if (init_fn->func_code != init_code || !paal_function_is_plain(reinterpret_cast<PyObject *>(init_fn)) ||
            paal_rt_code_monitored(tstate->interp, reinterpret_cast<PyCodeObject *>(init_code)) ||
            (cell_obj != nullptr &&  // (a pointer compare: the content is not dereferenced)
             (want_cell == nullptr ||
              _Py_atomic_load_ptr_relaxed(&reinterpret_cast<PyCellObject *>(cell_obj)->ob_ref) != want_cell))) {
        return PAAL_NOT_HANDLED;
    }
    PyObject *obj = tp->tp_alloc(tp, 0);
    if (obj == nullptr) {
        return nullptr;
    }
    PyDictValues *values = (tp->tp_flags & Py_TPFLAGS_INLINE_VALUES) ? _PyObject_InlineValues(obj) : nullptr;
    for (Py_ssize_t i = 0; i < n; i++) {
        int64_t e = stores[2 * i];
        int64_t source = stores[2 * i + 1];
        PyObject **slot = reinterpret_cast<PyObject **>(reinterpret_cast<char *>(obj) + (e >> 2));
        PyObject *value = (e & 2) ? Py_NewRef(reinterpret_cast<PyObject *>(source)) : PyStackRef_AsPyObjectNew(args[source]);
        FT_ATOMIC_STORE_PTR_RELEASE(*slot, value);
        if (!(e & 1)) {
            _PyDictValues_AddToInsertionOrder(values, slot - values->values);
        }
    }
    return obj;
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

        // Stackrefs, refcounts & atomics
        H("paal_sr_dup", paal_sr_dup),
        H("paal_sr_new", paal_sr_new),
        H("paal_sr_close", paal_sr_close),
        H("paal_mutex_trylock", paal_mutex_trylock),
        H("paal_atomic_load_ptr_acquire", paal_atomic_load_ptr_acquire),
        H("paal_atomic_store_ptr_release", paal_atomic_store_ptr_release),
        H("paal_sr_as_object_steal", paal_sr_as_object_steal),
        H("paal_close_shared_quiet", paal_close_shared_quiet),
        H("paal_try_incref_compare", paal_try_incref_compare),
        H("paal_try_incref_compare_strong", paal_try_incref_compare_strong),

        // HIR direct entries, spliced-callee frames & noted-types primitive
        H("paal_hir_push_callee", paal_hir_push_callee),
        H("paal_hir_leave_callee", paal_hir_leave_callee),
        H("paal_hir_own_pushed", paal_hir_own_pushed),
        H("paal_hir_finish_pushed", paal_hir_finish_pushed),
        H("paal_hir_note_resume", paal_hir_note_resume),
        H("paal_hir_direct_deopt", paal_hir_direct_deopt),
        H("paal_hir_direct_leave", paal_hir_direct_leave),
        H("paal_hir_gen_ended", paal_hir_gen_ended),
        H("paal_hir_send_ended", paal_hir_send_ended),
        H("paal_feedback_note_type", paal_feedback_note_type),

        // Calls & record constructors
        H("paal_call", paal_call),
        H("paal_call_vectorcall", paal_call_vectorcall),
        H("paal_call_py", paal_rt_call_py),
        H("paal_call_kw_py", paal_rt_call_kw_py),
        H("paal_call_function_ex", paal_call_function_ex),
        H("paal_rt_call_vec", paal_rt_call_vec),
        H("paal_rt_call_ex", paal_rt_call_ex),
        H("paal_rt_call_map_ctor", paal_rt_call_map_ctor),
        H("paal_call_known", paal_call_known),
        H("paal_call_known_defaults", paal_call_known_defaults),
        H("paal_call_bound", paal_call_bound),
        H("paal_call_getter", paal_call_getter),
        H("paal_make_gen1", paal_make_gen1),
        H("paal_resolve_method", paal_resolve_method),
        H("paal_new_tuple_record", paal_new_tuple_record),
        H("paal_new_dataclass", paal_new_dataclass),

        // Attributes, watched globals & special lookup
        H("paal_getattr", paal_getattr),
        H("paal_getattr_site", paal_getattr_site),
        H("paal_load_class", paal_load_class),
        H("paal_load_special", paal_load_special),
        H("paal_global_watch_refill_in", paal_global_watch_refill_in),

        // Type checks (ABC/SGA/plain-class caches)
        H("paal_isinstance", paal_isinstance),
        H("paal_isinstance_remembered", paal_isinstance_remembered),
        H("paal_isinstance_site4", paal_isinstance_site4),
        H("paal_isinstance_abc_site", paal_isinstance_abc_site),
        H("paal_issubclass", paal_issubclass),
        H("paal_issubclass_remembered", paal_issubclass_remembered),

        // Generator/coroutine resume & periodic checks
        H("paal_for_iter", paal_for_iter),
        H("paal_send", paal_send),
        H("paal_check_periodic", paal_check_periodic),
        H("paal_check_pending", paal_check_pending),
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
