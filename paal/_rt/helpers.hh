#pragma once

#include "python.hh"

#pragma GCC visibility push(hidden)  // (the extension's own: direct calls between its translation units, docs/56)


// === Helper address table ===

PyObject *
paal_rt_get_helper_addrs(PyObject *module, PyObject *Py_UNUSED(args));


// === Attribute / ABC / global-cell runtime support ===

// object.__setattr__'s hackcheck passes plainly for instances of `tp` (docs/45); false before the helper table is
// first fetched (its probe unread).
bool
paal_object_setattr_plain(PyTypeObject *tp);

// isinstance against an ABC, remembered (docs/60). Setup, once: abc.ABCMeta at the version its checks are the
// standard library's, _abc._abc_instancecheck, and the _abc module with what it reports of itself - the type of an
// `_abc_impl` and its cache token - against which the address of its invalidation counter is checked.
bool
paal_abc_setup(
    PyTypeObject *meta,
    unsigned int version,
    PyObject *check,
    PyObject *abc_module,
    PyTypeObject *data_type,
    uint64_t token
);

uintptr_t
paal_abc_counter_addr(void);

// Shared ABC / _SpecialGenericAlias setup state read directly by pure-Python MIR stubs (`paal/ll/typechecks.py`).
struct PaalAbcSgaState {
    PyTypeObject *abc_meta;          // release-stored once initialized
    uint32_t abc_meta_version;
    uint32_t sga_version;
    PyObject *abc_check;             // _abc._abc_instancecheck
    PyObject *abc_instcheck_fn;      // ABCMeta.__instancecheck__
    PyObject *abc_subcheck_fn;       // ABCMeta.__subclasscheck__
    uint64_t *abc_counter;           // &_abcmodule_state.abc_invalidation_counter
    PyTypeObject *sga_type;          // release-stored once initialized
    Py_ssize_t sga_origin_idx;       // -1 if not inline values
};

uintptr_t
paal_abc_sga_state_addr(void);

bool
paal_sga_setup(PyTypeObject *sga_type, unsigned int version);

bool
paal_sga_origin_layout(unsigned int *version_out, Py_ssize_t *value_off_out, Py_ssize_t *valid_off_out);

// Watched global cells (docs/55): a zeroed block of cell words owned by one compile's metadata, released (out of the
// watch registry, then freed) by its owner; and whether this interpreter can watch globals at all.
uintptr_t
paal_global_cells_alloc(size_t nbytes);

void
paal_global_cells_release(uintptr_t addr, size_t nbytes);

bool
paal_global_watch_available(void);

// Watcher-driven compile dependencies (dict keys, types, functions) sharing one per-compile validity word (`valid`,
// initialized to 1 and atomically zeroed to 0 by any watcher on invalidation).
uintptr_t
paal_deps_alloc(void);

void
paal_deps_release(uintptr_t addr);

int
paal_deps_watch_global(uintptr_t addr, PyObject *globals, PyObject *builtins, PyObject *name, PyObject *expected);

int
paal_deps_watch_type(uintptr_t addr, PyObject *cls_obj, uint32_t expected_version);

int
paal_deps_watch_func(
    uintptr_t addr,
    PyObject *func_obj,
    PyObject *expected_code,
    PyObject *expected_defaults,
    PyObject *expected_kwdefaults,
    uint32_t expected_version);

int
paal_deps_is_valid(uintptr_t addr);


// === Noted-types registry (docs/63) ===

void
paal_feedback_note_type(PyObject *tagged);

void
paal_noted_types_settle(void);

PyObject *
paal_noted_type(uintptr_t addr);

size_t
paal_noted_types_count(void);


// === General call fallbacks & argument binding (shared with rt.cc's direct-entry call paths) ===

static constexpr int PAAL_MAX_BOUND = 32;

bool
paal_bind_args(
    PyFunctionObject *func,
    PyCodeObject *code,
    _PyStackRef *args,
    int npos,
    PyObject *kwnames,
    _PyStackRef *bound,
    bool *from_default_out);

PyObject *
paal_helpers_call_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg);

PyObject *
paal_helpers_call_kw_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg);

PyObject *
paal_helpers_call_ex(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window);

#pragma GCC visibility pop
