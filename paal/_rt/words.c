#include "words.h"

#include "registry.h"
#include "vec.h"

#include "internal/pycore_object.h"  // _Py_DECREF_TYPE

#include <stdint.h>
#include <stdlib.h>
#include <string.h>


// === === === //


// === RawWords: non-GC C-calloc fixed-address uint64 buffer with zero-copy clean-thread adoption ===


typedef struct {
    PyObject_HEAD
    uint64_t *buf;
    Py_ssize_t nwords;
} RawWords;


static PyObject *
raw_words_new(PyTypeObject *type, PyObject *args, PyObject *kwds)
{
    static char *kwlist[] = {(char *)("nwords"), NULL};
    Py_ssize_t nwords = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwds, "n:RawWords", kwlist, &nwords)) {
        return NULL;
    }

    if (nwords < 0) {
        PyErr_SetString(PyExc_ValueError, "nwords must be >= 0");
        return NULL;
    }

    uint64_t *buf = NULL;
    if (nwords > 0) {
        buf = (uint64_t *)(calloc((size_t)nwords, sizeof(uint64_t)));
        if (buf == NULL) {
            return PyErr_NoMemory();
        }
    }

    RawWords *self = (RawWords *)(type->tp_alloc(type, 0));
    if (self == NULL) {
        free(buf);
        return NULL;
    }

    self->buf = buf;
    self->nwords = nwords;
    return (PyObject *)self;
}


static void
raw_words_dealloc(PyObject *obj)
{
    RawWords *self = (RawWords *)obj;
    free(self->buf);
    self->buf = NULL;
    self->nwords = 0;

    PyTypeObject *tp = Py_TYPE(obj);
    tp->tp_free(obj);
    _Py_DECREF_TYPE(tp);
}


static PyObject *
raw_words_get_addr(PyObject *obj, void *closure)
{
    RawWords *self = (RawWords *)obj;
    return PyLong_FromUnsignedLongLong((uintptr_t)(self->buf));
}


static PyObject *
raw_words_get_nwords(PyObject *obj, void *closure)
{
    RawWords *self = (RawWords *)obj;
    return PyLong_FromSsize_t(self->nwords);
}


static PyObject *
raw_words_write_u64(PyObject *obj, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 2) {
        PyErr_SetString(PyExc_TypeError, "write_u64() takes exactly 2 arguments (index, value)");
        return NULL;
    }

    RawWords *self = (RawWords *)obj;
    Py_ssize_t idx = PyLong_AsSsize_t(args[0]);
    if (idx == -1 && PyErr_Occurred()) {
        return NULL;
    }

    if (idx < 0 || idx >= self->nwords || self->buf == NULL) {
        PyErr_SetString(PyExc_IndexError, "RawWords index out of range");
        return NULL;
    }

    unsigned long long val = PyLong_AsUnsignedLongLongMask(args[1]);
    if (val == (unsigned long long)(-1) && PyErr_Occurred()) {
        return NULL;
    }

    __atomic_store_n(&self->buf[idx], (uint64_t)val, __ATOMIC_RELAXED);
    Py_RETURN_NONE;
}


static PyObject *
raw_words_read_u64(PyObject *obj, PyObject *arg)
{
    RawWords *self = (RawWords *)obj;
    Py_ssize_t idx = PyLong_AsSsize_t(arg);
    if (idx == -1 && PyErr_Occurred()) {
        return NULL;
    }

    if (idx < 0 || idx >= self->nwords || self->buf == NULL) {
        PyErr_SetString(PyExc_IndexError, "RawWords index out of range");
        return NULL;
    }

    return PyLong_FromUnsignedLongLong(__atomic_load_n(&self->buf[idx], __ATOMIC_RELAXED));
}


static PyObject *
py_atomic_read_u64(PyObject *Py_UNUSED(module), PyObject *arg)
{
    unsigned long long addr = PyLong_AsUnsignedLongLong(arg);
    if (addr == (unsigned long long)(-1) && PyErr_Occurred()) {
        return NULL;
    }

    const uint64_t *p = (const uint64_t *)((uintptr_t)addr);
    return PyLong_FromUnsignedLongLong(__atomic_load_n(p, __ATOMIC_RELAXED));
}

RT_METHOD(
    atomic_read_u64,
    py_atomic_read_u64,
    METH_O,
    PyDoc_STR("Relaxed-atomic 64-bit load from a raw memory address.")
);


static PyObject *
py_atomic_write_u64(PyObject *Py_UNUSED(module), PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 2) {
        PyErr_SetString(PyExc_TypeError, "atomic_write_u64() takes exactly 2 arguments (addr, value)");
        return NULL;
    }

    unsigned long long addr = PyLong_AsUnsignedLongLong(args[0]);
    if (addr == (unsigned long long)(-1) && PyErr_Occurred()) {
        return NULL;
    }

    unsigned long long val = PyLong_AsUnsignedLongLongMask(args[1]);
    if (val == (unsigned long long)(-1) && PyErr_Occurred()) {
        return NULL;
    }

    uint64_t *p = (uint64_t *)((uintptr_t)addr);
    __atomic_store_n(p, (uint64_t)val, __ATOMIC_RELAXED);
    Py_RETURN_NONE;
}

RT_METHOD(
    atomic_write_u64,
    py_atomic_write_u64,
    METH_FASTCALL,
    PyDoc_STR("Relaxed-atomic 64-bit store to a raw memory address.")
);


static PyObject *
raw_words_write_bytes(PyObject *obj, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 2) {
        PyErr_SetString(PyExc_TypeError, "write_bytes() takes exactly 2 arguments (offset, data)");
        return NULL;
    }

    RawWords *self = (RawWords *)obj;
    Py_ssize_t offset = PyLong_AsSsize_t(args[0]);
    if (offset == -1 && PyErr_Occurred()) {
        return NULL;
    }

    Py_buffer view;
    if (PyObject_GetBuffer(args[1], &view, PyBUF_SIMPLE) < 0) {
        return NULL;
    }

    Py_ssize_t total_bytes = self->nwords * (Py_ssize_t)(sizeof(uint64_t));
    if (
        offset < 0 ||
        view.len < 0 ||
        offset > total_bytes ||
        view.len > total_bytes - offset ||
        (view.len > 0 && self->buf == NULL)
    ) {
        PyBuffer_Release(&view);
        PyErr_SetString(PyExc_IndexError, "RawWords byte range out of bounds");
        return NULL;
    }

    if (view.len > 0) {
        memcpy((uint8_t *)(self->buf) + offset, view.buf, (size_t)(view.len));
    }

    PyBuffer_Release(&view);
    Py_RETURN_NONE;
}


static PyObject *
raw_words_read_bytes(PyObject *obj, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 2) {
        PyErr_SetString(PyExc_TypeError, "read_bytes() takes exactly 2 arguments (offset, length)");
        return NULL;
    }

    RawWords *self = (RawWords *)obj;
    Py_ssize_t offset = PyLong_AsSsize_t(args[0]);
    if (offset == -1 && PyErr_Occurred()) {
        return NULL;
    }

    Py_ssize_t length = PyLong_AsSsize_t(args[1]);
    if (length == -1 && PyErr_Occurred()) {
        return NULL;
    }

    Py_ssize_t total_bytes = self->nwords * (Py_ssize_t)(sizeof(uint64_t));
    if (
        offset < 0 ||
        length < 0 ||
        offset > total_bytes ||
        length > total_bytes - offset ||
        (length > 0 && self->buf == NULL)
    ) {
        PyErr_SetString(PyExc_IndexError, "RawWords byte range out of bounds");
        return NULL;
    }

    if (length == 0) {
        return PyBytes_FromStringAndSize("", 0);
    }

    return PyBytes_FromStringAndSize((const char *)(self->buf) + offset, length);
}


static PyObject *
raw_words_adopt_clean(PyObject *obj, PyObject *Py_UNUSED(ignored))
{
    RawWords *self = (RawWords *)obj;
    PyTypeObject *tp = Py_TYPE(obj);
    RawWords *out = (RawWords *)(tp->tp_alloc(tp, 0));
    if (out == NULL) {
        return NULL;
    }

    out->buf = self->buf;
    out->nwords = self->nwords;
    self->buf = NULL;
    self->nwords = 0;
    return (PyObject *)out;
}


static PyMethodDef raw_words_methods[] = {
    {
        "write_u64",
        py_cfunc(raw_words_write_u64),
        METH_FASTCALL,
        PyDoc_STR("Write a 64-bit word at index."),
    },
    {
        "read_u64",
        raw_words_read_u64,
        METH_O,
        PyDoc_STR("Read a 64-bit word at index."),
    },
    {
        "write_bytes",
        py_cfunc(raw_words_write_bytes),
        METH_FASTCALL,
        PyDoc_STR("Copy bytes into the backing buffer at byte offset."),
    },
    {
        "read_bytes",
        py_cfunc(raw_words_read_bytes),
        METH_FASTCALL,
        PyDoc_STR("Read length bytes from the backing buffer starting at byte offset."),
    },
    {
        "adopt_clean",
        raw_words_adopt_clean,
        METH_NOARGS,
        PyDoc_STR("Transfer ownership of the backing C buffer to a fresh RawWords on the current thread."),
    },
    {NULL, NULL, 0, NULL},
};


static PyGetSetDef raw_words_getsets[] = {
    {
        (char *)("addr"),
        raw_words_get_addr,
        NULL,
        (char *)("Base address as an integer."),
        NULL,
    },
    {
        (char *)("nwords"),
        raw_words_get_nwords,
        NULL,
        (char *)("Number of 64-bit words."),
        NULL,
    },
    {NULL, NULL, NULL, NULL, NULL},
};


static PyType_Slot raw_words_slots[] = {
    {Py_tp_new, (void *)raw_words_new},
    {Py_tp_dealloc, (void *)raw_words_dealloc},
    {Py_tp_methods, raw_words_methods},
    {Py_tp_getset, raw_words_getsets},
    {0, NULL},
};


PyType_Spec raw_words_spec = {
    .name = "paal._rt.RawWords",
    .basicsize = sizeof(RawWords),
    .itemsize = 0,
    .flags = Py_TPFLAGS_DEFAULT,
    .slots = raw_words_slots,
};


// === ProfileStore: non-GC thread-safe C probe-word store (zero mimalloc scratch pins, zero GC objects) ===


#define PROFILE_CHUNK_WORDS ((size_t)64)
#define PROFILE_HASH_MULT UINT64_C(11400714819323198485)

typedef struct {
    char *data;
    size_t len;
} ProbeName;

VEC_DEFINE(ProbeNameVec, ProbeName, probe_name_vec)

static PyMutex g_probe_id_mutex;
static ProbeNameVec g_extra_probes = {0};

static int
probe_name_to_id(const char *name, Py_ssize_t len, bool create)
{
    if (len == 9 && memcmp(name, "receivers", 9) == 0) {
        return 0;
    }

    if (len == 13 && memcmp(name, "operand_types", 13) == 0) {
        return 1;
    }

    if (len == 7 && memcmp(name, "callees", 7) == 0) {
        return 2;
    }

    if (len == 10 && memcmp(name, "executions", 10) == 0) {
        return 3;
    }

    if (len == 8 && memcmp(name, "branches", 8) == 0) {
        return 4;
    }

    PyMutex_Lock(&g_probe_id_mutex);

    for (size_t i = 0; i < g_extra_probes.len; i++) {
        const ProbeName *s = &g_extra_probes.data[i];
        if ((Py_ssize_t)s->len == len && memcmp(s->data, name, (size_t)len) == 0) {
            PyMutex_Unlock(&g_probe_id_mutex);
            return (int)(5 + i);
        }
    }

    if (!create) {
        PyMutex_Unlock(&g_probe_id_mutex);
        return -1;
    }

    if (g_extra_probes.len >= 250) {
        PyMutex_Unlock(&g_probe_id_mutex);
        return -2;
    }

    char *copy = (char *)malloc((size_t)len + 1);
    if (copy == NULL) {
        PyMutex_Unlock(&g_probe_id_mutex);
        return -2;
    }

    memcpy(copy, name, (size_t)len);
    copy[len] = '\0';

    int pid = (int)(5 + g_extra_probes.len);
    if (!probe_name_vec_push(&g_extra_probes, (ProbeName){copy, (size_t)len})) {
        free(copy);
        PyMutex_Unlock(&g_probe_id_mutex);
        return -2;
    }

    PyMutex_Unlock(&g_probe_id_mutex);
    return pid;
}

typedef struct {
    uint64_t key;    // (offset << 8) | probe_id; valid iff ptr != NULL
    uint64_t *ptr;
    uint32_t count;
} ProfileEntry;


void
words_after_fork_child(void)
{
    memset(&g_probe_id_mutex, 0, sizeof(g_probe_id_mutex));
}


typedef struct {
    PyObject_HEAD
    PyMutex lock;
    ProfileEntry *table;
    uint32_t table_cap;      // power of 2, or 0
    uint32_t entry_count;
    uint64_t **chunks;
    uint32_t chunk_len;
    uint32_t chunk_cap;
    uint64_t *next_ptr;
    uint32_t free_words;
    uint64_t total_words;
    PyObject **pins;
    Py_ssize_t pins_len;
    Py_ssize_t pins_cap;
} ProfileStore;


static inline ProfileEntry *
profile_find_locked(ProfileStore *self, uint64_t key)
{
    if (self->table_cap == 0) {
        return NULL;
    }

    uint32_t mask = self->table_cap - 1;
    uint32_t idx = (uint32_t)((key * PROFILE_HASH_MULT) >> 32) & mask;

    for (;;) {
        ProfileEntry *e = &self->table[idx];
        if (e->ptr == NULL) {
            return NULL;
        }

        if (e->key == key) {
            return e;
        }

        idx = (idx + 1) & mask;
    }
}


static bool
profile_grow_table_locked(ProfileStore *self, uint32_t new_cap)
{
    ProfileEntry *ntab = (ProfileEntry *)(calloc(new_cap, sizeof(ProfileEntry)));
    if (ntab == NULL) {
        return false;
    }

    uint32_t mask = new_cap - 1;

    for (uint32_t i = 0; i < self->table_cap; i++) {
        ProfileEntry old = self->table[i];
        if (old.ptr == NULL) {
            continue;
        }

        uint32_t idx = (uint32_t)((old.key * PROFILE_HASH_MULT) >> 32) & mask;
        while (ntab[idx].ptr != NULL) {
            idx = (idx + 1) & mask;
        }

        ntab[idx] = old;
    }

    free(self->table);
    self->table = ntab;
    self->table_cap = new_cap;
    return true;
}


static uint64_t *
profile_words_locked(
    ProfileStore *self,
    int pid,
    uint64_t offset,
    uint32_t count,
    uint32_t *mismatch_out,
    bool *oom_out
) {
    *mismatch_out = 0;
    *oom_out = false;

    uint64_t key = (offset << 8) | (uint64_t)pid;
    ProfileEntry *have = profile_find_locked(self, key);
    if (have != NULL) {
        if (have->count != count) {
            *mismatch_out = have->count;
            return NULL;
        }

        return have->ptr;
    }

    if ((self->entry_count + 1) * 10 >= self->table_cap * 7) {
        uint32_t ncap = self->table_cap == 0 ? 8 : self->table_cap * 2;
        if (!profile_grow_table_locked(self, ncap)) {
            *oom_out = true;
            return NULL;
        }
    }

    if (count > self->free_words) {
        size_t sz = count > PROFILE_CHUNK_WORDS ? (size_t)count : PROFILE_CHUNK_WORDS;

        if (self->chunk_len == self->chunk_cap) {
            uint32_t ncap = self->chunk_cap == 0 ? 2 : self->chunk_cap * 2;
            uint64_t **nchunks = (uint64_t **)(realloc(self->chunks, ncap * sizeof(uint64_t *)));
            if (nchunks == NULL) {
                *oom_out = true;
                return NULL;
            }

            self->chunks = nchunks;
            self->chunk_cap = ncap;
        }

        uint64_t *block = (uint64_t *)(calloc(sz, sizeof(uint64_t)));
        if (block == NULL) {
            *oom_out = true;
            return NULL;
        }

        self->chunks[self->chunk_len++] = block;
        self->next_ptr = block;
        self->free_words = (uint32_t)sz;
    }

    uint64_t *addr = self->next_ptr;
    self->next_ptr += count;
    self->free_words -= count;

    uint32_t mask = self->table_cap - 1;
    uint32_t idx = (uint32_t)((key * PROFILE_HASH_MULT) >> 32) & mask;
    while (self->table[idx].ptr != NULL) {
        idx = (idx + 1) & mask;
    }

    self->table[idx].key = key;
    self->table[idx].ptr = addr;
    self->table[idx].count = count;
    self->entry_count++;
    self->total_words += count;
    return addr;
}


static PyObject *
profile_store_new(PyTypeObject *type, PyObject *args, PyObject *kwds)
{
    if (PyTuple_GET_SIZE(args) != 0 || (kwds != NULL && PyDict_GET_SIZE(kwds) != 0)) {
        PyErr_SetString(PyExc_TypeError, "ProfileStore() takes no arguments");
        return NULL;
    }

    ProfileStore *self = (ProfileStore *)(type->tp_alloc(type, 0));
    if (self == NULL) {
        return NULL;
    }

    memset(&self->lock, 0, sizeof(self->lock));

    self->table = NULL;
    self->table_cap = 0;
    self->entry_count = 0;

    self->chunks = NULL;
    self->chunk_len = 0;
    self->chunk_cap = 0;
    self->next_ptr = NULL;
    self->free_words = 0;
    self->total_words = 0;

    self->pins = NULL;
    self->pins_len = 0;
    self->pins_cap = 0;

    return (PyObject *)self;
}


static void
profile_store_dealloc(PyObject *obj)
{
    ProfileStore *self = (ProfileStore *)obj;

    free(self->table);
    self->table = NULL;

    for (uint32_t i = 0; i < self->chunk_len; i++) {
        free(self->chunks[i]);
    }
    free(self->chunks);
    self->chunks = NULL;

    for (Py_ssize_t i = 0; i < self->pins_len; i++) {
        Py_XDECREF(self->pins[i]);
    }
    free(self->pins);
    self->pins = NULL;
    self->pins_len = 0;
    self->pins_cap = 0;

    PyTypeObject *tp = Py_TYPE(obj);
    tp->tp_free(obj);
    _Py_DECREF_TYPE(tp);
}


static PyObject *
profile_store_has_entries(PyObject *obj, void *closure)
{
    ProfileStore *self = (ProfileStore *)obj;
    PyMutex_Lock(&self->lock);
    bool has = self->entry_count > 0;
    PyMutex_Unlock(&self->lock);
    return PyBool_FromLong(has ? 1 : 0);
}


static Py_ssize_t
profile_store_len(PyObject *obj)
{
    ProfileStore *self = (ProfileStore *)obj;
    PyMutex_Lock(&self->lock);
    uint64_t total = self->total_words;
    PyMutex_Unlock(&self->lock);
    return (Py_ssize_t)total;
}


static PyObject *
profile_store_words(PyObject *obj, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 3) {
        PyErr_SetString(PyExc_TypeError, "words() takes exactly 3 arguments (probe, offset, count)");
        return NULL;
    }

    if (!PyUnicode_Check(args[0])) {
        PyErr_SetString(PyExc_TypeError, "probe must be str");
        return NULL;
    }

    Py_ssize_t plen = 0;
    const char *pname = PyUnicode_AsUTF8AndSize(args[0], &plen);
    if (pname == NULL) {
        return NULL;
    }

    long long offset = PyLong_AsLongLong(args[1]);
    if (offset == -1 && PyErr_Occurred()) {
        return NULL;
    }

    long count = PyLong_AsLong(args[2]);
    if (count == -1 && PyErr_Occurred()) {
        return NULL;
    }

    if (offset < 0 || count <= 0 || count > 0xFFFF) {
        PyErr_SetString(PyExc_ValueError, "invalid offset or count");
        return NULL;
    }

    int pid = probe_name_to_id(pname, plen, true);
    if (pid < 0) {
        PyErr_SetString(PyExc_RuntimeError, "too many distinct probe names");
        return NULL;
    }

    ProfileStore *self = (ProfileStore *)obj;
    uint32_t mismatch = 0;
    bool oom = false;

    PyMutex_Lock(&self->lock);
    uint64_t *ptr = profile_words_locked(
        self,
        pid,
        (uint64_t)offset,
        (uint32_t)count,
        &mismatch,
        &oom
    );
    PyMutex_Unlock(&self->lock);

    if (ptr == NULL) {
        if (oom) {
            return PyErr_NoMemory();
        }

        PyErr_Format(
            PyExc_ValueError,
            "%s at %lld has %u words, not %ld",
            pname,
            offset,
            mismatch,
            count
        );
        return NULL;
    }

    return PyLong_FromUnsignedLongLong((uintptr_t)ptr);
}


static PyObject *
profile_store_read(PyObject *obj, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 2) {
        PyErr_SetString(PyExc_TypeError, "read() takes exactly 2 arguments (probe, offset)");
        return NULL;
    }

    if (!PyUnicode_Check(args[0])) {
        PyErr_SetString(PyExc_TypeError, "probe must be str");
        return NULL;
    }

    Py_ssize_t plen = 0;
    const char *pname = PyUnicode_AsUTF8AndSize(args[0], &plen);
    if (pname == NULL) {
        return NULL;
    }

    long long offset = PyLong_AsLongLong(args[1]);
    if (offset == -1 && PyErr_Occurred()) {
        return NULL;
    }

    if (offset < 0) {
        Py_RETURN_NONE;
    }

    int pid = probe_name_to_id(pname, plen, false);
    if (pid < 0) {
        Py_RETURN_NONE;
    }

    ProfileStore *self = (ProfileStore *)obj;
    uint64_t *ptr = NULL;
    uint32_t n = 0;

    PyMutex_Lock(&self->lock);
    ProfileEntry *have = profile_find_locked(self, ((uint64_t)offset << 8) | (uint64_t)pid);
    if (have != NULL) {
        ptr = have->ptr;
        n = have->count;
    }
    PyMutex_Unlock(&self->lock);

    if (ptr == NULL) {
        Py_RETURN_NONE;
    }

    PyObject *tup = PyTuple_New((Py_ssize_t)n);
    if (tup == NULL) {
        return NULL;
    }

    for (uint32_t i = 0; i < n; i++) {
        uint64_t w = __atomic_load_n(&ptr[i], __ATOMIC_RELAXED);
        PyObject *item = PyLong_FromUnsignedLongLong(w);
        if (item == NULL) {
            Py_DECREF(tup);
            return NULL;
        }

        PyTuple_SET_ITEM(tup, (Py_ssize_t)i, item);
    }

    return tup;
}


static PyObject *
profile_store_read_bytes(PyObject *obj, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 2) {
        PyErr_SetString(PyExc_TypeError, "read_bytes() takes exactly 2 arguments (probe, offset)");
        return NULL;
    }

    if (!PyUnicode_Check(args[0])) {
        PyErr_SetString(PyExc_TypeError, "probe must be str");
        return NULL;
    }

    Py_ssize_t plen = 0;
    const char *pname = PyUnicode_AsUTF8AndSize(args[0], &plen);
    if (pname == NULL) {
        return NULL;
    }

    long long offset = PyLong_AsLongLong(args[1]);
    if (offset == -1 && PyErr_Occurred()) {
        return NULL;
    }

    if (offset < 0) {
        Py_RETURN_NONE;
    }

    int pid = probe_name_to_id(pname, plen, false);
    if (pid < 0) {
        Py_RETURN_NONE;
    }

    ProfileStore *self = (ProfileStore *)obj;
    uint64_t *ptr = NULL;
    uint32_t n = 0;

    PyMutex_Lock(&self->lock);
    ProfileEntry *have = profile_find_locked(self, ((uint64_t)offset << 8) | (uint64_t)pid);
    if (have != NULL) {
        ptr = have->ptr;
        n = have->count;
    }
    PyMutex_Unlock(&self->lock);

    if (ptr == NULL) {
        Py_RETURN_NONE;
    }

    PyObject *b = PyBytes_FromStringAndSize(NULL, (Py_ssize_t)n * 8);
    if (b == NULL) {
        return NULL;
    }

    uint64_t *dst = (uint64_t *)(PyBytes_AS_STRING(b));
    for (uint32_t i = 0; i < n; i++) {
        dst[i] = __atomic_load_n(&ptr[i], __ATOMIC_RELAXED);
    }

    return b;
}


static PyObject *
profile_store_address_and_count(PyObject *obj, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 2) {
        PyErr_SetString(PyExc_TypeError, "address_and_count() takes exactly 2 arguments (probe, offset)");
        return NULL;
    }

    if (!PyUnicode_Check(args[0])) {
        PyErr_SetString(PyExc_TypeError, "probe must be str");
        return NULL;
    }

    Py_ssize_t plen = 0;
    const char *pname = PyUnicode_AsUTF8AndSize(args[0], &plen);
    if (pname == NULL) {
        return NULL;
    }

    long long offset = PyLong_AsLongLong(args[1]);
    if (offset == -1 && PyErr_Occurred()) {
        return NULL;
    }

    if (offset < 0) {
        return Py_BuildValue("(KK)", 0ULL, 0ULL);
    }

    int pid = probe_name_to_id(pname, plen, false);
    if (pid < 0) {
        return Py_BuildValue("(KK)", 0ULL, 0ULL);
    }

    ProfileStore *self = (ProfileStore *)obj;
    uint64_t addr = 0;
    uint32_t n = 0;

    PyMutex_Lock(&self->lock);
    ProfileEntry *have = profile_find_locked(self, ((uint64_t)offset << 8) | (uint64_t)pid);
    if (have != NULL) {
        addr = (uintptr_t)(have->ptr);
        n = have->count;
    }
    PyMutex_Unlock(&self->lock);

    return Py_BuildValue("(KK)", (unsigned long long)addr, (unsigned long long)n);
}


static int
cmp_u64_asc(const void *a, const void *b)
{
    uint64_t ua = *(const uint64_t *)a;
    uint64_t ub = *(const uint64_t *)b;
    return (ua > ub) - (ua < ub);
}

static void
profile_add_poly_callee(uint64_t dst_arr[16], uint64_t entry)
{
    if (entry == 0) {
        return;
    }

    if (entry == 1) {
        dst_arr[6] = 1;
        return;
    }

    for (uint32_t i = 3; i < 7; i++) {
        if (dst_arr[i] == entry) {
            return;
        }

        if (dst_arr[i] == 0) {
            dst_arr[i] = entry;
            return;
        }

        if (dst_arr[i] == 1) {
            return;
        }
    }

    dst_arr[6] = 1;
}

static PyObject *
profile_store_offsets(PyObject *obj, PyObject *arg)
{
    if (!PyUnicode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "probe must be str");
        return NULL;
    }

    Py_ssize_t plen = 0;
    const char *pname = PyUnicode_AsUTF8AndSize(arg, &plen);
    if (pname == NULL) {
        return NULL;
    }

    int pid = probe_name_to_id(pname, plen, false);
    if (pid < 0) {
        return PyList_New(0);
    }

    ProfileStore *self = (ProfileStore *)obj;
    AUTO_VEC(U64Vec, u64_vec) offs = {0};
    bool oom = false;

    PyMutex_Lock(&self->lock);
    for (uint32_t i = 0; i < self->table_cap; i++) {
        const ProfileEntry *e = &self->table[i];
        if (e->ptr != NULL && (int)(e->key & 0xFF) == pid) {
            if (!u64_vec_push(&offs, e->key >> 8)) {
                oom = true;
                break;
            }
        }
    }
    PyMutex_Unlock(&self->lock);

    if (oom) {
        return PyErr_NoMemory();
    }

    if (offs.len > 1) {
        qsort(offs.data, offs.len, sizeof(uint64_t), cmp_u64_asc);
    }

    PyObject *out = PyList_New((Py_ssize_t)offs.len);
    if (out == NULL) {
        return NULL;
    }

    for (size_t i = 0; i < offs.len; i++) {
        PyObject *item = PyLong_FromUnsignedLongLong(offs.data[i]);
        if (item == NULL) {
            Py_DECREF(out);
            return NULL;
        }

        PyList_SET_ITEM(out, (Py_ssize_t)i, item);
    }

    return out;
}


static PyObject *
profile_store_merge_miss(PyObject *obj, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 3) {
        PyErr_SetString(PyExc_TypeError, "merge_miss() takes exactly 3 arguments (miss_store, probe, offset)");
        return NULL;
    }

    if (Py_TYPE(args[0]) != Py_TYPE(obj)) {
        PyErr_SetString(PyExc_TypeError, "miss_store must be ProfileStore");
        return NULL;
    }

    if (!PyUnicode_Check(args[1])) {
        PyErr_SetString(PyExc_TypeError, "probe must be str");
        return NULL;
    }

    Py_ssize_t plen = 0;
    const char *pname = PyUnicode_AsUTF8AndSize(args[1], &plen);
    if (pname == NULL) {
        return NULL;
    }

    long long offset = PyLong_AsLongLong(args[2]);
    if (offset == -1 && PyErr_Occurred()) {
        return NULL;
    }

    if (offset < 0) {
        Py_RETURN_FALSE;
    }

    int pid = probe_name_to_id(pname, plen, false);
    if (pid != 0 && pid != 1 && pid != 2) {  // 'receivers' (0), 'operand_types' (1), 'callees' (2)
        Py_RETURN_FALSE;
    }

    ProfileStore *miss = (ProfileStore *)(args[0]);
    uint64_t *mptr = NULL;
    uint32_t mn = 0;
    uint64_t key = ((uint64_t)offset << 8) | (uint64_t)pid;

    PyMutex_Lock(&miss->lock);
    ProfileEntry *mhave = profile_find_locked(miss, key);
    if (mhave != NULL) {
        mptr = mhave->ptr;
        mn = mhave->count;
    }
    PyMutex_Unlock(&miss->lock);

    if (mptr == NULL || mn == 0 || mn > 16) {
        Py_RETURN_FALSE;
    }

    uint64_t missed[16];
    bool any_nonzero = false;
    for (uint32_t i = 0; i < mn; i++) {
        missed[i] = __atomic_load_n(&mptr[i], __ATOMIC_RELAXED);
        if (missed[i] != 0) {
            any_nonzero = true;
        }
    }

    if (!any_nonzero) {
        Py_RETURN_FALSE;
    }

    ProfileStore *self = (ProfileStore *)obj;
    uint32_t mismatch = 0;
    bool oom = false;

    PyMutex_Lock(&self->lock);
    uint64_t *dst = profile_words_locked(self, pid, (uint64_t)offset, mn, &mismatch, &oom);
    PyMutex_Unlock(&self->lock);

    if (dst == NULL) {
        if (oom) {
            return PyErr_NoMemory();
        }

        PyErr_Format(PyExc_ValueError, "%s at %lld has %u words, not %u", pname, offset, mismatch, mn);
        return NULL;
    }

    uint64_t before[16];
    uint64_t cur[16];
    for (uint32_t i = 0; i < mn; i++) {
        before[i] = __atomic_load_n(&dst[i], __ATOMIC_RELAXED);
        cur[i] = before[i];
    }

    if (pid == 0 && mn == 6) {  // 'receivers'
        for (uint32_t mi = 0; mi < 6; mi++) {
            uint64_t w = missed[mi];
            if (w == 0) {
                continue;
            }

            if (w == 1) {  // SEVERAL
                cur[5] = 1;
                break;
            }

            bool present = false;
            for (uint32_t i = 0; i < 6; i++) {
                if (cur[i] == w) {
                    present = true;
                    break;
                }
            }
            if (present) {
                continue;
            }

            bool placed = false;
            for (uint32_t i = 0; i < 6; i++) {
                if (cur[i] == 0) {
                    cur[i] = w;
                    placed = true;
                    break;
                }

                if (cur[i] == 1) {
                    placed = true;
                    break;
                }
            }
            if (!placed) {
                cur[5] = 1;
            }
        }
    } else if (pid == 1) {  // 'operand_types'
        const uint64_t int_addr = (uintptr_t)(&PyLong_Type);
        const uint64_t float_addr = (uintptr_t)(&PyFloat_Type);
        const uint64_t tuple_addr = (uintptr_t)(&PyTuple_Type);

        for (uint32_t i = 0; i < mn; i++) {
            uint64_t m = missed[i];
            uint64_t c = cur[i];
            if (m == 0 || m == c || c == 1) {
                continue;
            }

            if (c == 0) {
                cur[i] = m;
            } else if (c == 5) {
                cur[i] = (m == int_addr || m == 5) ? 5 : 1;
            } else if (m == 5) {
                cur[i] = (c == int_addr || c == 5) ? 5 : 1;
            } else if (c == 11) {
                cur[i] = (m == tuple_addr || m == 11) ? 11 : 1;
            } else if (m == 11) {
                cur[i] = (c == tuple_addr || c == 11) ? 11 : 1;
            } else if (c == 3) {
                cur[i] = (m == int_addr || m == float_addr || m == 3) ? 3 : 1;
            } else if (m == 3) {
                cur[i] = (c == int_addr || c == float_addr || c == 3) ? 3 : 1;
            } else if ((c == int_addr && m == float_addr) || (c == float_addr && m == int_addr)) {
                cur[i] = 3;
            } else {
                cur[i] = 1;
            }
        }
    } else if (pid == 2 && mn == 7) {  // 'callees': [0]=mono, [1]=func, [2]=arg0_cls, [3..6]=poly
        if (missed[0] != 0) {
            if (cur[0] == 0) {
                cur[0] = missed[0];
                cur[1] = missed[1];
                for (uint32_t i = 3; i < 7; i++) {
                    cur[i] = missed[i];
                }
            } else if (cur[0] == missed[0] && cur[0] != 1) {
                if (missed[1] != 0 && cur[1] != missed[1]) {
                    if (cur[1] == 0) {
                        cur[1] = missed[1];
                    } else if (cur[1] != 1) {
                        cur[1] = 1;
                    }
                }
            } else {
                if (cur[0] != 1) {
                    uint64_t prev_kind = cur[0] & 6ULL;
                    uint64_t prev_fn = cur[1];
                    if (prev_fn > 1 && (prev_kind == 0 || prev_kind == 2)) {
                        profile_add_poly_callee(cur, prev_fn | prev_kind);
                    } else {
                        cur[6] = 1;
                    }

                    cur[0] = 1;
                }

                if (missed[0] == 1) {
                    for (uint32_t i = 3; i < 7; i++) {
                        if (missed[i] != 0) {
                            profile_add_poly_callee(cur, missed[i]);
                        }
                    }
                } else {
                    uint64_t mkind = missed[0] & 6ULL;
                    uint64_t mfn = missed[1];
                    if (mfn > 1 && (mkind == 0 || mkind == 2)) {
                        profile_add_poly_callee(cur, mfn | mkind);
                    } else {
                        cur[6] = 1;
                    }
                }
            }
        }

        if (missed[2] != 0 && cur[2] != 1 && missed[2] != cur[2]) {
            const uint64_t tuple_addr = (uintptr_t)(&PyTuple_Type);
            uint64_t c2 = cur[2];
            uint64_t m2 = missed[2];

            if (c2 == 0) {
                cur[2] = m2;
            } else if (c2 == 11) {
                cur[2] = (m2 == tuple_addr || m2 == 11) ? 11 : 1;
            } else if (m2 == 11) {
                cur[2] = (c2 == tuple_addr || c2 == 11) ? 11 : 1;
            } else {
                cur[2] = 1;
            }
        }
    } else {
        Py_RETURN_FALSE;
    }

    bool changed = false;
    for (uint32_t i = 0; i < mn; i++) {
        if (cur[i] != before[i]) {
            changed = true;
            __atomic_store_n(&dst[i], cur[i], __ATOMIC_RELAXED);
        }
    }

    return PyBool_FromLong(changed ? 1 : 0);
}


static PyObject *
profile_store_pin(PyObject *obj, PyObject *arg)
{
    ProfileStore *self = (ProfileStore *)obj;
    PyMutex_Lock(&self->lock);

    if (self->pins_len == self->pins_cap) {
        Py_ssize_t ncap = self->pins_cap ? self->pins_cap * 2 : 8;
        PyObject **np = (PyObject **)(realloc(self->pins, (size_t)ncap * sizeof(PyObject *)));
        if (np == NULL) {
            PyMutex_Unlock(&self->lock);
            return PyErr_NoMemory();
        }

        self->pins = np;
        self->pins_cap = ncap;
    }

    self->pins[self->pins_len++] = Py_NewRef(arg);
    PyMutex_Unlock(&self->lock);
    Py_RETURN_NONE;
}


static PyMethodDef profile_store_methods[] = {
    {
        "words",
        py_cfunc(profile_store_words),
        METH_FASTCALL,
        PyDoc_STR("Allocate or return probe words address for (probe, offset, count)."),
    },
    {
        "read",
        py_cfunc(profile_store_read),
        METH_FASTCALL,
        PyDoc_STR("Read probe words as a tuple of ints, or None."),
    },
    {
        "read_bytes",
        py_cfunc(profile_store_read_bytes),
        METH_FASTCALL,
        PyDoc_STR("Read raw little-endian probe word bytes, or None."),
    },
    {
        "address_and_count",
        py_cfunc(profile_store_address_and_count),
        METH_FASTCALL,
        PyDoc_STR("Return (addr, count) for (probe, offset), or (0, 0)."),
    },
    {
        "offsets",
        profile_store_offsets,
        METH_O,
        PyDoc_STR("Return sorted offsets recorded for probe."),
    },
    {
        "merge_miss",
        py_cfunc(profile_store_merge_miss),
        METH_FASTCALL,
        PyDoc_STR("Merge cold-path guard-miss observations from miss_store."),
    },
    {
        "pin",
        profile_store_pin,
        METH_O,
        PyDoc_STR("Pin an object alive for this store's lifetime."),
    },
    {NULL, NULL, 0, NULL},
};


static PyGetSetDef profile_store_getsets[] = {
    {
        (char *)("has_entries"),
        profile_store_has_entries,
        NULL,
        (char *)("Whether any probe entries have been allocated."),
        NULL,
    },
    {NULL, NULL, NULL, NULL, NULL},
};


static PyType_Slot profile_store_slots[] = {
    {Py_tp_new, (void *)profile_store_new},
    {Py_tp_dealloc, (void *)profile_store_dealloc},
    {Py_tp_methods, profile_store_methods},
    {Py_tp_getset, profile_store_getsets},
    {Py_sq_length, (void *)profile_store_len},
    {0, NULL},
};


PyType_Spec profile_store_spec = {
    .name = "paal._rt.ProfileStore",
    .basicsize = sizeof(ProfileStore),
    .itemsize = 0,
    .flags = Py_TPFLAGS_DEFAULT,
    .slots = profile_store_slots,
};
