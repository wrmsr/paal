#pragma once

#include "python.hh"

#pragma GCC visibility push(hidden)  // (the extension's own: direct calls between its translation units, docs/56)


PyObject *
paal_rt_get_helper_addrs(PyObject *module, PyObject *Py_UNUSED(args));

// object.__setattr__'s hackcheck passes plainly for instances of `tp` (docs/45); false before the helper table is
// first fetched (its probe unread)
bool
paal_object_setattr_plain(PyTypeObject *tp);

// The generic-op census (docs/54, `PAAL_DIAG=generic_ops`): {(code, offset): times the generic lowering ran there}, a
// copy; `reset` clears the counts.
PyObject *
paal_helpers_generic_ops(int reset);

// isinstance's negative-answer table (docs/50, 55): is this type, at its current version, remembered in it?
bool
paal_plain_class_cached(PyTypeObject *tp);

// isinstance against an ABC, remembered (docs/60). Setup, once: abc.ABCMeta at the version its checks are the
// standard library's, _abc._abc_instancecheck, and the _abc module with what it reports of itself - the type of an
// `_abc_impl` and its cache token - against which the address of its invalidation counter is checked. True: answers
// are remembered for this pin. And what is remembered for an instance of `tp` against `cls`: 1, 0, or -1.
bool
paal_abc_setup(
    PyTypeObject *meta,
    unsigned int version,
    PyObject *check,
    PyObject *abc_module,
    PyTypeObject *data_type,
    uint64_t token
);

int
paal_abc_remembered(PyTypeObject *tp, PyObject *cls);

// Watched global cells (docs/55): a zeroed block of cell words owned by one compile's metadata, released (out of the
// watch registry, then freed) by its owner; and whether this interpreter can watch globals at all.
uintptr_t
paal_global_cells_alloc(size_t nbytes);

void
paal_global_cells_release(uintptr_t addr, size_t nbytes);

bool
paal_global_watch_available(void);

// Types noted as the generated code first records them in a feedback word (docs/63): noting one (the generated code's
// call, and the tests'); the compile thread's settling of what was noted since; the live type noted at an address
// (a new reference, or null with no error set); and how many entries there are.
void
paal_feedback_note_type(PyObject *tagged);

// The words a probe keeps (paal.hir.profiling, docs/84), where they change: generated code tests in line that a
// word already holds what it sees now, and comes here when it does not. One word - nothing seen (0) takes `value`,
// anything else becomes "several" (1) - and four: up to four distinct things seen, or "several" (1) in the fourth
// word once a fifth is seen. `a_type`: the value is a type's address (marks in its low three bits or not), noted as
// it is first kept. No Python is run, no object allocated, and the thread state is not let go of: the frame need not
// be in order.
void
paal_profile_seen(uint64_t *word, uintptr_t value, long a_type);

void
paal_profile_seen_four(uint64_t *words, uintptr_t value);

// What a call called (paal.hir.profiling.kinds.callees, which says what each form is and reads them back): the
// callable put in the form its word keeps - a function's code object; a bound method's function's code object,
// marked 2; a builtin's method definition, marked 4; a class whose metaclass is `type`, itself; anything else's
// type, marked 6 - and the word advanced as paal_profile_seen advances one. Generated code comes here unless the
// callable is a plain function whose code the word already holds.
void
paal_profile_callee(uint64_t *word, PyObject *callable);

// What an attribute was read from (paal.hir.profiling.kinds.receivers): the owner's type - or, an owner that is
// itself a class, the class, marked 2 - kept in four words as paal_profile_seen_four keeps them. Generated code
// comes here unless the owner is an instance of the type the first word already holds.
void
paal_profile_owner(uint64_t *words, PyObject *owner);

void
paal_noted_types_settle(void);

PyObject *
paal_noted_type(uintptr_t addr);

size_t
paal_noted_types_count(void);

// paal_call_py, the general CALL from native code - for paal_rt_call_py (rt.cc), which makes the commonest call
// itself and leaves the rest to this.
PyObject *
paal_helpers_call_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg);

#pragma GCC visibility pop
