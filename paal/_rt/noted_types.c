#include "py.h"

#include <stdlib.h>
#include <string.h>

#include "eval.h"
#include "htab.h"
#include "noted_types.h"
#include "raii.h"
#include "registry.h"
#include "rt.h"
#include "vec.h"

#include "internal/pycore_lock.h"  // PyMutex_LockFlags


// === === === //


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
// later by a compile thread (noted_types_settle), which then drops the strong one: the registry keeps a noted
// type alive for as long as that takes (the thread's poll), never longer. Immortal types - the static ones - are
// only marked.
//
// An address is a type's for as long as the type lives: an entry whose type died is another type's the next time
// that address is noted. (A word still holding a dead type's address is not noted again by a new type that landed on
// it - the recording code sees the same pointer - and reads back unresolved: a site not specialized, as with any
// type that is gone.)
typedef struct {
    PyObject *strong;  // the type, held until its weak reference is made
    PyObject *weak;    // a weakref.ref to it
    bool immortal;     // never freed: the address is the type
} NotedType;

HMAP_DEFINE(NotedTypeMap, PyObject *, NotedType, noted_type_map, htab_hash_ptr, HTAB_EQ_DIRECT)

typedef struct {
    // never held across anything that can run Python, collect, or stop the world; taken without detaching
    PyMutex mutex;
    NotedTypeMap types;
    PyObjVec unsettled;  // the addresses whose entry holds a strong reference
    PyObjVec garbage;    // dead weak references, for a compile thread to let go of
    size_t sweep_at;     // the size at which entries of dead types are next looked for
} NotedTypes;

#define NOTED_TYPES_SWEEP_MIN ((size_t)1024)
static NotedTypes *noted_types = NULL;  // allocated once, never freed (noted to the very end)
static PyMutex noted_types_once;


void
noted_types_after_fork_child(void)
{
    memset(&noted_types_once, 0, sizeof(noted_types_once));

    NotedTypes *n = (NotedTypes *)_Py_atomic_load_ptr_relaxed(&noted_types);
    if (n != NULL) {
        memset(&n->mutex, 0, sizeof(n->mutex));
    }
}


static NotedTypes *
noted_types_get(void)
{
    NotedTypes *n = (NotedTypes *)_Py_atomic_load_ptr_acquire(&noted_types);
    if (n != NULL) {
        return n;
    }

    PyMutex_LockFlags(&noted_types_once, _Py_LOCK_DONT_DETACH);
    n = (NotedTypes *)_Py_atomic_load_ptr_acquire(&noted_types);
    if (n == NULL) {
        n = (NotedTypes *)calloc(1, sizeof(NotedTypes));
        if (n != NULL) {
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
    PyObject *type = (PyObject *)((uintptr_t)tagged & ~(uintptr_t)7);
    NotedTypes *n = noted_types_get();
    if (n == NULL || type == NULL) {
        return;
    }

    PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);

    bool fresh = false;
    NotedType *e = noted_type_map_get_or_insert(&n->types, type, &fresh);
    if (e != NULL) {
        bool note = fresh;
        if (!fresh && !e->immortal && e->strong == NULL) {
            // noted before, and settled: still this type's entry if its weak reference lives (a live object at this
            // address is this one), else a dead type's whose address this one has taken. Asked without taking a
            // reference: one let go of here, by a thread that does not own the type, may have to be queued for the
            // thread that does - behind a lock that is waited for detached, and this mutex is held.
            if (e->weak != NULL && PyWeakref_IsDead(e->weak) == 0) {
                note = false;
            } else {
                if (e->weak != NULL) {
                    if (pyobj_vec_push(&n->garbage, e->weak)) {
                        e->weak = NULL;
                        note = true;
                    } else {
                        note = false;
                    }
                } else {
                    note = true;
                }
            }
        }

        if (note) {
            if (_Py_IsImmortal(type)) {
                e->immortal = true;
            } else if (pyobj_vec_push(&n->unsettled, type)) {
                e->strong = Py_NewRef(type);
            }
        }
    }

    PyMutex_Unlock(&n->mutex);
}


// Called by the generated code as it first stores `tagged` - a type, or a class as itself, possibly with a kind in
// its low bits (docs/43, 52, 53) - into a feedback word. The type is alive: the caller holds the object it is the
// type of. Skips noting once the session has uninstalled (no compile thread remains to settle strong refs).
static void
feedback_note_type(PyObject *tagged)
{
    if (_Py_atomic_load_ptr_acquire(&hot_state) == NULL) {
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
    NotedTypes *n = (NotedTypes *)_Py_atomic_load_ptr_acquire(&noted_types);
    if (n == NULL) {
        return;
    }

    AUTO_VEC(PyObjVec, pyobj_vec) todo = {0};
    AUTO_VEC(PyObjVec, pyobj_vec) garbage = {0};

    PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
    todo = n->unsettled;
    n->unsettled = (PyObjVec){0};
    garbage = n->garbage;
    n->garbage = (PyObjVec){0};
    bool sweep = n->types.len >= n->sweep_at;
    PyMutex_Unlock(&n->mutex);

    for (size_t i = 0; i < todo.len; i++) {
        PyObject *type = todo.data[i];
        // (alive: its entry's strong reference is let go of only below - each address is in one thread's `todo`)
        PyObject *weak = PyWeakref_NewRef(type, NULL);
        if (weak == NULL) {
            PyErr_Clear();  // (the entry is left empty: unresolved, and noted again when a word next first sees it)
        }

        PyObject *strong = NULL;
        PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
        NotedType *e = noted_type_map_find(&n->types, type);
        if (e != NULL && e->strong != NULL) {
            strong = e->strong;
            e->strong = NULL;
            e->weak = weak;
            weak = NULL;
        }
        PyMutex_Unlock(&n->mutex);

        Py_XDECREF(weak);
        Py_XDECREF(strong);
    }

    for (size_t i = 0; i < garbage.len; i++) {
        Py_DECREF(garbage.data[i]);
    }

    if (sweep) {
        // (no reference is taken to look, and the dead weak references are let go of after the mutex)
        AUTO_VEC(PyObjVec, pyobj_vec) release = {0};

        PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
        if (pyobj_vec_reserve(&release, n->types.len)) {
            for (size_t i = 0; i < n->types.cap; i++) {
                if (n->types.states[i] != HTAB_OCCUPIED) {
                    continue;
                }

                NotedType *e = &n->types.vals[i];
                bool dead = !e->immortal && e->strong == NULL;
                if (dead && e->weak != NULL) {
                    if (PyWeakref_IsDead(e->weak) == 0) {
                        dead = false;
                    } else {
                        (void)pyobj_vec_push(&release, e->weak);  // (reserved above: cannot fail)
                    }
                }

                if (dead) {
                    noted_type_map_erase_at(&n->types, i);
                }
            }
        }

        size_t twice = n->types.len * 2;
        n->sweep_at = twice > NOTED_TYPES_SWEEP_MIN ? twice : NOTED_TYPES_SWEEP_MIN;
        PyMutex_Unlock(&n->mutex);

        for (size_t i = 0; i < release.len; i++) {
            Py_DECREF(release.data[i]);
        }
    }
}


// The live type noted at `addr`, a new reference - or null, no error set: never noted, or gone.
static PyObject *
noted_type(uintptr_t addr)
{
    NotedTypes *n = (NotedTypes *)_Py_atomic_load_ptr_acquire(&noted_types);
    if (n == NULL) {
        return NULL;
    }

    PyObject *key = (PyObject *)addr;
    PyObject *result = NULL;

    PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
    NotedType *e = noted_type_map_find(&n->types, key);
    if (e != NULL) {
        if (e->immortal) {
            result = Py_NewRef(key);
        } else if (e->strong != NULL) {
            result = Py_NewRef(e->strong);
        } else if (e->weak != NULL && PyWeakref_GetRef(e->weak, &result) < 0) {
            PyErr_Clear();
            result = NULL;
        }
    }
    PyMutex_Unlock(&n->mutex);

    return result;
}


// How many types are noted (entries, dead or alive): observability, and the tests'.
static size_t
noted_types_count(void)
{
    NotedTypes *n = (NotedTypes *)_Py_atomic_load_ptr_acquire(&noted_types);
    if (n == NULL) {
        return 0;
    }

    PyMutex_LockFlags(&n->mutex, _Py_LOCK_DONT_DETACH);
    size_t count = n->types.len;
    PyMutex_Unlock(&n->mutex);

    return count;
}


static PyObject *
py_noted_type(PyObject *module, PyObject *arg)
{
    if (get_state(module) == NULL) {
        return NULL;
    }

    void *addr = PyLong_AsVoidPtr(arg);
    if (addr == NULL && PyErr_Occurred()) {
        return NULL;
    }

    PyObject *type = noted_type((uintptr_t)addr);
    if (type == NULL) {
        Py_RETURN_NONE;
    }

    return type;
}

RT_METHOD(noted_type, py_noted_type, METH_O, NULL);


static PyObject *
py_note_type(PyObject *module, PyObject *arg)
{
    if (get_state(module) == NULL) {
        return NULL;
    }

    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a type");
        return NULL;
    }

    feedback_note_type_raw(arg);
    Py_RETURN_NONE;
}

RT_METHOD(note_type, py_note_type, METH_O, NULL);


static PyObject *
py_settle_noted_types(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (get_state(module) == NULL) {
        return NULL;
    }

    noted_types_settle();
    Py_RETURN_NONE;
}

RT_METHOD(settle_noted_types, py_settle_noted_types, METH_NOARGS, NULL);


static PyObject *
py_noted_types_count(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (get_state(module) == NULL) {
        return NULL;
    }
    return PyLong_FromSize_t(noted_types_count());
}

RT_METHOD(noted_types_count, py_noted_types_count, METH_NOARGS, NULL);
