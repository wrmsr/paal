#include "python.hh"

#include <string.h>

#include <new>
#include <unordered_map>
#include <vector>

#include "eval.hh"
#include "noted_types.hh"
#include "raii.hh"
#include "registry.hh"
#include "rt.hh"

#include "internal/pycore_lock.h"  // PyMutex_LockFlags


namespace rt {


// Types noted as they are recorded (docs/63). A feedback word holds a borrowed type pointer - nothing on the recording
// path may touch a refcount - which may outlive its type, so a readout must not dereference one. It used to resolve an
// address by looking it up among every live type: the subclass graph walked from `object`, inside a stop-the-world
// pause (docs/45) - once per readout, nine readouts an optimizing compile, each as long as the program has classes.
// Instead the recording code says which types it records: on the one path that stores a type pointer into a word - a
// site seeing a type for the first time, taken once or twice per word in a code's life - it calls
// rt_feedback_note_type, and a readout resolves an address against what was noted: a type held weakly, alive or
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
struct NotedType {
    PyObject *strong;  // the type, held until its weak reference is made
    PyObject *weak;    // a weakref.ref to it
    bool immortal;     // never freed: the address is the type
};

struct NotedTypes {
    // never held across anything that can run Python, collect, or stop the world; taken without detaching
    PyMutex mutex = {};
    std::unordered_map<PyObject *, NotedType> types;
    std::vector<PyObject *> unsettled;  // the addresses whose entry holds a strong reference
    std::vector<PyObject *> garbage;    // dead weak references, for a compile thread to let go of
    size_t sweep_at = 0;                // the size at which entries of dead types are next looked for
};

static const size_t NOTED_TYPES_SWEEP_MIN = 1024;
static NotedTypes *noted_types = nullptr;  // allocated once, never freed (noted to the very end)
static PyMutex noted_types_once;


void
noted_types_after_fork_child()
{
    memset(&noted_types_once, 0, sizeof(noted_types_once));
    NotedTypes *n = static_cast<NotedTypes *>(_Py_atomic_load_ptr_relaxed(&noted_types));
    if (n != nullptr) {
        memset(&n->mutex, 0, sizeof(n->mutex));
    }
}


static NotedTypes *
noted_types_get(void)
{
    NotedTypes *n = static_cast<NotedTypes *>(_Py_atomic_load_ptr_acquire(&noted_types));
    if (n != nullptr) {
        return n;
    }
    PyMutex_LockFlags(&noted_types_once, _Py_LOCK_DONT_DETACH);
    n = static_cast<NotedTypes *>(_Py_atomic_load_ptr_acquire(&noted_types));
    if (n == nullptr) {
        n = new (std::nothrow) NotedTypes();
        if (n != nullptr) {
            n->sweep_at = NOTED_TYPES_SWEEP_MIN;
            _Py_atomic_store_ptr_release(&noted_types, n);
        }
    }
    PyMutex_Unlock(&noted_types_once);
    return n;
}


// Called directly by Python `_rt.note_type()` (tests) or via `rt_feedback_note_type` from native Tier-1 probes.
static void
feedback_note_type_raw(PyObject *tagged)
{
    PyObject *type = reinterpret_cast<PyObject *>(reinterpret_cast<uintptr_t>(tagged) & ~static_cast<uintptr_t>(7));
    NotedTypes *n = noted_types_get();
    if (n == nullptr || type == nullptr) {
        return;
    }
    PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
    try {
        auto [it, fresh] = n->types.try_emplace(type, NotedType{nullptr, nullptr, false});
        NotedType &e = it->second;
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


// Called by the generated code as it first stores `tagged` - a type, or a class as itself, possibly with a kind in
// its low bits (docs/43, 52, 53) - into a feedback word. The type is alive: the caller holds the object it is the
// type of. Skips noting once the session has uninstalled (no compile thread remains to settle strong refs).
static void
feedback_note_type(PyObject *tagged)
{
    if (_Py_atomic_load_ptr_acquire(&hot_state) == nullptr) {
        return;
    }
    feedback_note_type_raw(tagged);
}
RT_HELPER("rt_feedback_note_type", feedback_note_type);


// A compile thread's part (see above), at rest: each type noted since the last call gets its weak reference and
// loses the registry's strong one - possibly the last, so outside the mutex - and what the recording threads set
// aside is let go of. Now and then, the entries of types that have died are dropped.
void
noted_types_settle(void)
{
    NotedTypes *n = static_cast<NotedTypes *>(_Py_atomic_load_ptr_acquire(&noted_types));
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
                NotedType &e = it->second;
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
        n->sweep_at = twice > NOTED_TYPES_SWEEP_MIN ? twice : NOTED_TYPES_SWEEP_MIN;
        PyMutex_Unlock(&n->mutex);
        for (PyObject *o : release) {
            Py_DECREF(o);
        }
    }
}


// The live type noted at `addr`, a new reference - or null, no error set: never noted, or gone.
static PyObject *
noted_type(uintptr_t addr)
{
    NotedTypes *n = static_cast<NotedTypes *>(_Py_atomic_load_ptr_acquire(&noted_types));
    if (n == nullptr) {
        return nullptr;
    }
    PyObject *key = reinterpret_cast<PyObject *>(addr);
    PyObject *result = nullptr;
    PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
    auto it = n->types.find(key);
    if (it != n->types.end()) {
        NotedType &e = it->second;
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
static size_t
noted_types_count(void)
{
    NotedTypes *n = static_cast<NotedTypes *>(_Py_atomic_load_ptr_acquire(&noted_types));
    if (n == nullptr) {
        return 0;
    }
    PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
    size_t count = n->types.size();
    PyMutex_Unlock(&n->mutex);
    return count;
}


static PyObject *
py_noted_type(PyObject *module, PyObject *arg)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    void *addr = PyLong_AsVoidPtr(arg);
    if (addr == nullptr && PyErr_Occurred()) {
        return nullptr;
    }
    PyObject *type = noted_type(reinterpret_cast<uintptr_t>(addr));
    if (type == nullptr) {
        Py_RETURN_NONE;
    }
    return type;
}
RT_METHOD(noted_type, py_noted_type, METH_O, nullptr);


static PyObject *
py_note_type(PyObject *module, PyObject *arg)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a type");
        return nullptr;
    }
    feedback_note_type_raw(arg);
    Py_RETURN_NONE;
}
RT_METHOD(note_type, py_note_type, METH_O, nullptr);


static PyObject *
py_settle_noted_types(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    noted_types_settle();
    Py_RETURN_NONE;
}
RT_METHOD(settle_noted_types, py_settle_noted_types, METH_NOARGS, nullptr);


static PyObject *
py_noted_types_count(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    return PyLong_FromSize_t(noted_types_count());
}
RT_METHOD(noted_types_count, py_noted_types_count, METH_NOARGS, nullptr);


}  // namespace rt
