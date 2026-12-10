#pragma once

#include "python.hh"

#pragma GCC visibility push(hidden)


// === Watched global cells (docs/55) ===


// Per-site LOAD_GLOBAL cache cell (docs/42, 55).
struct PaalGlobalCell {
    // (globals keys version << 32) | builtins keys version, the latter 0 for a name found in globals; 0 = empty
    uint64_t guard;
    // (version of the keys holding the name << 32) | byte offset of its entry's me_value from those keys
    uint64_t entry;
    // refill throttle: (misses left to skip << 8) | backoff exponent
    uint64_t throttle;
    // the watched value (docs/55), 0 = none: object address | kind bits (1 immortal, 3 deferred, 0 borrowed)
    uint64_t ref;
    // the watched word's own refill throttle, encoded as `throttle`
    uint64_t watch_throttle;
};

uintptr_t
paal_global_cells_alloc(size_t nbytes);

void
paal_global_cells_release(uintptr_t addr, size_t nbytes);

bool
paal_global_watch_available(void);

void
paal_global_watch_refill_in(
    PyObject *globals,
    PyObject *builtins,
    PyObject *name,
    PaalGlobalCell *cell
);


// === Watcher-driven compile dependencies (dict keys, types, functions) ===


uintptr_t
paal_deps_alloc(void);

void
paal_deps_release(uintptr_t addr);

int
paal_deps_watch_global(
    uintptr_t addr,
    PyObject *globals,
    PyObject *builtins,
    PyObject *name,
    PyObject *expected
);

int
paal_deps_watch_type(uintptr_t addr, PyObject *cls_obj, uint32_t expected_version);

int
paal_deps_watch_func(
    uintptr_t addr,
    PyObject *func_obj,
    PyObject *expected_code,
    PyObject *expected_defaults,
    PyObject *expected_kwdefaults,
    uint32_t expected_version
);

int
paal_deps_is_valid(uintptr_t addr);


// === ABC / _SpecialGenericAlias setup state (read by paal/llpy/typechecks.py) ===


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

uintptr_t
paal_abc_sga_state_addr(void);

bool
paal_sga_setup(PyTypeObject *sga_type, unsigned int version);

bool
paal_sga_origin_layout(unsigned int *version_out, Py_ssize_t *value_off_out, Py_ssize_t *valid_off_out);

#pragma GCC visibility pop
