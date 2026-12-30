#pragma once

#include "py.h"


// === === === //


// Per-site LOAD_GLOBAL cache cell (docs/42, 55).
typedef struct {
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
} GlobalCell;

void
global_watch_refill_in(
    PyObject *globals,
    PyObject *builtins,
    PyObject *name,
    GlobalCell *cell
);


// ABC / _SpecialGenericAlias setup state (read by llpy/lib/typechecks.py).
typedef struct {
    PyTypeObject *abc_meta;          // release-stored once initialized
    uint32_t abc_meta_version;
    uint32_t sga_version;
    PyObject *abc_check;             // _abc._abc_instancecheck
    PyObject *abc_instcheck_fn;      // ABCMeta.__instancecheck__
    PyObject *abc_subcheck_fn;       // ABCMeta.__subclasscheck__
    uint64_t *abc_counter;           // &_abcmodule_state.abc_invalidation_counter
    PyTypeObject *sga_type;          // release-stored once initialized
    Py_ssize_t sga_origin_idx;       // -1 if not inline values
} AbcSgaState;

uintptr_t
abc_sga_state_addr(void);

uintptr_t
paal_func_watcher_mask_addr(void);

void
watches_after_fork_child(void);
