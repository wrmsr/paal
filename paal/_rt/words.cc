#include "words.hh"

#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>


// === RawWords: non-GC C-calloc fixed-address uint64 buffer with zero-copy clean-thread adoption ===


struct PaalRawWords {
    PyObject_HEAD
    uint64_t *buf;
    Py_ssize_t nwords;
};


static PyObject *
paal_raw_words_new(PyTypeObject *type, PyObject *args, PyObject *kwds)
{
    static char *kwlist[] = {const_cast<char *>("nwords"), nullptr};
    Py_ssize_t nwords = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwds, "n:RawWords", kwlist, &nwords)) {
        return nullptr;
    }
    if (nwords < 0) {
        PyErr_SetString(PyExc_ValueError, "nwords must be >= 0");
        return nullptr;
    }
    uint64_t *buf = nullptr;
    if (nwords > 0) {
        buf = static_cast<uint64_t *>(std::calloc(static_cast<size_t>(nwords), sizeof(uint64_t)));
        if (buf == nullptr) {
            return PyErr_NoMemory();
        }
    }
    auto *self = reinterpret_cast<PaalRawWords *>(type->tp_alloc(type, 0));
    if (self == nullptr) {
        std::free(buf);
        return nullptr;
    }
    self->buf = buf;
    self->nwords = nwords;
    return reinterpret_cast<PyObject *>(self);
}


static void
paal_raw_words_dealloc(PyObject *obj)
{
    auto *self = reinterpret_cast<PaalRawWords *>(obj);
    std::free(self->buf);
    self->buf = nullptr;
    self->nwords = 0;
    PyTypeObject *tp = Py_TYPE(obj);
    tp->tp_free(obj);
    Py_DECREF(tp);
}


static PyObject *
paal_raw_words_get_addr(PyObject *obj, void *closure)
{
    auto *self = reinterpret_cast<PaalRawWords *>(obj);
    return PyLong_FromUnsignedLongLong(reinterpret_cast<uintptr_t>(self->buf));
}


static PyObject *
paal_raw_words_get_nwords(PyObject *obj, void *closure)
{
    auto *self = reinterpret_cast<PaalRawWords *>(obj);
    return PyLong_FromSsize_t(self->nwords);
}


static PyObject *
paal_raw_words_write_u64(PyObject *obj, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 2) {
        PyErr_SetString(PyExc_TypeError, "write_u64() takes exactly 2 arguments (index, value)");
        return nullptr;
    }
    auto *self = reinterpret_cast<PaalRawWords *>(obj);
    Py_ssize_t idx = PyLong_AsSsize_t(args[0]);
    if (idx == -1 && PyErr_Occurred()) {
        return nullptr;
    }
    if (idx < 0 || idx >= self->nwords || self->buf == nullptr) {
        PyErr_SetString(PyExc_IndexError, "RawWords index out of range");
        return nullptr;
    }
    unsigned long long val = PyLong_AsUnsignedLongLongMask(args[1]);
    if (val == static_cast<unsigned long long>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    __atomic_store_n(&self->buf[idx], static_cast<uint64_t>(val), __ATOMIC_RELAXED);
    Py_RETURN_NONE;
}


static PyObject *
paal_raw_words_read_u64(PyObject *obj, PyObject *arg)
{
    auto *self = reinterpret_cast<PaalRawWords *>(obj);
    Py_ssize_t idx = PyLong_AsSsize_t(arg);
    if (idx == -1 && PyErr_Occurred()) {
        return nullptr;
    }
    if (idx < 0 || idx >= self->nwords || self->buf == nullptr) {
        PyErr_SetString(PyExc_IndexError, "RawWords index out of range");
        return nullptr;
    }
    return PyLong_FromUnsignedLongLong(__atomic_load_n(&self->buf[idx], __ATOMIC_RELAXED));
}


PyObject *
paal_rt_atomic_read_u64(PyObject *Py_UNUSED(module), PyObject *arg)
{
    unsigned long long addr = PyLong_AsUnsignedLongLong(arg);
    if (addr == static_cast<unsigned long long>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    const auto *p = reinterpret_cast<const uint64_t *>(static_cast<uintptr_t>(addr));
    return PyLong_FromUnsignedLongLong(__atomic_load_n(p, __ATOMIC_RELAXED));
}


PyObject *
paal_rt_atomic_write_u64(PyObject *Py_UNUSED(module), PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 2) {
        PyErr_SetString(PyExc_TypeError, "atomic_write_u64() takes exactly 2 arguments (addr, value)");
        return nullptr;
    }
    unsigned long long addr = PyLong_AsUnsignedLongLong(args[0]);
    if (addr == static_cast<unsigned long long>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    unsigned long long val = PyLong_AsUnsignedLongLongMask(args[1]);
    if (val == static_cast<unsigned long long>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    auto *p = reinterpret_cast<uint64_t *>(static_cast<uintptr_t>(addr));
    __atomic_store_n(p, static_cast<uint64_t>(val), __ATOMIC_RELAXED);
    Py_RETURN_NONE;
}


static PyObject *
paal_raw_words_write_bytes(PyObject *obj, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 2) {
        PyErr_SetString(PyExc_TypeError, "write_bytes() takes exactly 2 arguments (offset, data)");
        return nullptr;
    }
    auto *self = reinterpret_cast<PaalRawWords *>(obj);
    Py_ssize_t offset = PyLong_AsSsize_t(args[0]);
    if (offset == -1 && PyErr_Occurred()) {
        return nullptr;
    }
    Py_buffer view;
    if (PyObject_GetBuffer(args[1], &view, PyBUF_SIMPLE) < 0) {
        return nullptr;
    }
    Py_ssize_t total_bytes = self->nwords * static_cast<Py_ssize_t>(sizeof(uint64_t));
    if (
        offset < 0 ||
        view.len < 0 ||
        offset > total_bytes ||
        view.len > total_bytes - offset ||
        (view.len > 0 && self->buf == nullptr)
    ) {
        PyBuffer_Release(&view);
        PyErr_SetString(PyExc_IndexError, "RawWords byte range out of bounds");
        return nullptr;
    }
    if (view.len > 0) {
        std::memcpy(reinterpret_cast<uint8_t *>(self->buf) + offset, view.buf, static_cast<size_t>(view.len));
    }
    PyBuffer_Release(&view);
    Py_RETURN_NONE;
}


static PyObject *
paal_raw_words_read_bytes(PyObject *obj, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 2) {
        PyErr_SetString(PyExc_TypeError, "read_bytes() takes exactly 2 arguments (offset, length)");
        return nullptr;
    }
    auto *self = reinterpret_cast<PaalRawWords *>(obj);
    Py_ssize_t offset = PyLong_AsSsize_t(args[0]);
    if (offset == -1 && PyErr_Occurred()) {
        return nullptr;
    }
    Py_ssize_t length = PyLong_AsSsize_t(args[1]);
    if (length == -1 && PyErr_Occurred()) {
        return nullptr;
    }
    Py_ssize_t total_bytes = self->nwords * static_cast<Py_ssize_t>(sizeof(uint64_t));
    if (
        offset < 0 ||
        length < 0 ||
        offset > total_bytes ||
        length > total_bytes - offset ||
        (length > 0 && self->buf == nullptr)
    ) {
        PyErr_SetString(PyExc_IndexError, "RawWords byte range out of bounds");
        return nullptr;
    }
    if (length == 0) {
        return PyBytes_FromStringAndSize("", 0);
    }
    return PyBytes_FromStringAndSize(reinterpret_cast<const char *>(self->buf) + offset, length);
}


static PyObject *
paal_raw_words_adopt_clean(PyObject *obj, PyObject *Py_UNUSED(ignored))
{
    auto *self = reinterpret_cast<PaalRawWords *>(obj);
    PyTypeObject *tp = Py_TYPE(obj);
    auto *out = reinterpret_cast<PaalRawWords *>(tp->tp_alloc(tp, 0));
    if (out == nullptr) {
        return nullptr;
    }
    out->buf = self->buf;
    out->nwords = self->nwords;
    self->buf = nullptr;
    self->nwords = 0;
    return reinterpret_cast<PyObject *>(out);
}


static PyMethodDef paal_raw_words_methods[] = {
    {
        "write_u64",
        reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(paal_raw_words_write_u64)),
        METH_FASTCALL,
        PyDoc_STR("Write a 64-bit word at index."),
    },
    {
        "read_u64",
        paal_raw_words_read_u64,
        METH_O,
        PyDoc_STR("Read a 64-bit word at index."),
    },
    {
        "write_bytes",
        reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(paal_raw_words_write_bytes)),
        METH_FASTCALL,
        PyDoc_STR("Copy bytes into the backing buffer at byte offset."),
    },
    {
        "read_bytes",
        reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(paal_raw_words_read_bytes)),
        METH_FASTCALL,
        PyDoc_STR("Read length bytes from the backing buffer starting at byte offset."),
    },
    {
        "adopt_clean",
        paal_raw_words_adopt_clean,
        METH_NOARGS,
        PyDoc_STR("Transfer ownership of the backing C buffer to a fresh RawWords on the current thread."),
    },
    {nullptr, nullptr, 0, nullptr},
};


static PyGetSetDef paal_raw_words_getsets[] = {
    {
        const_cast<char *>("addr"),
        paal_raw_words_get_addr,
        nullptr,
        const_cast<char *>("Base address as an integer."),
        nullptr,
    },
    {
        const_cast<char *>("nwords"),
        paal_raw_words_get_nwords,
        nullptr,
        const_cast<char *>("Number of 64-bit words."),
        nullptr,
    },
    {nullptr, nullptr, nullptr, nullptr, nullptr},
};


static PyType_Slot paal_raw_words_slots[] = {
    {Py_tp_new, reinterpret_cast<void *>(paal_raw_words_new)},
    {Py_tp_dealloc, reinterpret_cast<void *>(paal_raw_words_dealloc)},
    {Py_tp_methods, paal_raw_words_methods},
    {Py_tp_getset, paal_raw_words_getsets},
    {0, nullptr},
};


PyType_Spec paal_raw_words_spec = {
    .name = "paal._rt.RawWords",
    .basicsize = sizeof(PaalRawWords),
    .itemsize = 0,
    .flags = Py_TPFLAGS_DEFAULT,
    .slots = paal_raw_words_slots,
};


// === ProfileStore: non-GC thread-safe C++ probe-word store (zero mimalloc scratch pins, zero GC objects) ===


namespace {

static constexpr size_t kProfileChunkWords = 64;
static constexpr uint64_t kHashMult = 11400714819323198485ULL;

static PyMutex g_probe_id_mutex;
static std::vector<std::string> *g_extra_probes = nullptr;

static int
probe_name_to_id(const char *name, Py_ssize_t len, bool create)
{
    if (len == 9 && std::memcmp(name, "receivers", 9) == 0) {
        return 0;
    }
    if (len == 13 && std::memcmp(name, "operand_types", 13) == 0) {
        return 1;
    }
    if (len == 7 && std::memcmp(name, "callees", 7) == 0) {
        return 2;
    }
    if (len == 10 && std::memcmp(name, "executions", 10) == 0) {
        return 3;
    }
    if (len == 8 && std::memcmp(name, "branches", 8) == 0) {
        return 4;
    }

    PyMutex_Lock(&g_probe_id_mutex);
    if (g_extra_probes != nullptr) {
        for (size_t i = 0; i < g_extra_probes->size(); i++) {
            const std::string &s = (*g_extra_probes)[i];
            if (
                static_cast<Py_ssize_t>(s.size()) == len &&
                std::memcmp(s.data(), name, static_cast<size_t>(len)) == 0
            ) {
                PyMutex_Unlock(&g_probe_id_mutex);
                return static_cast<int>(5 + i);
            }
        }
    }
    if (!create) {
        PyMutex_Unlock(&g_probe_id_mutex);
        return -1;
    }
    if (g_extra_probes == nullptr) {
        g_extra_probes = new std::vector<std::string>();
    }
    if (g_extra_probes->size() >= 250) {
        PyMutex_Unlock(&g_probe_id_mutex);
        return -2;
    }
    int pid = static_cast<int>(5 + g_extra_probes->size());
    g_extra_probes->emplace_back(name, static_cast<size_t>(len));
    PyMutex_Unlock(&g_probe_id_mutex);
    return pid;
}

struct ProfileEntry {
    uint64_t key;    // (offset << 8) | probe_id; valid iff ptr != nullptr
    uint64_t *ptr;
    uint32_t count;
};

}  // namespace


struct PaalProfileStore {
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
};


static inline ProfileEntry *
profile_find_locked(PaalProfileStore *self, uint64_t key)
{
    if (self->table_cap == 0) {
        return nullptr;
    }
    uint32_t mask = self->table_cap - 1;
    uint32_t idx = static_cast<uint32_t>((key * kHashMult) >> 32) & mask;
    for (;;) {
        ProfileEntry *e = &self->table[idx];
        if (e->ptr == nullptr) {
            return nullptr;
        }
        if (e->key == key) {
            return e;
        }
        idx = (idx + 1) & mask;
    }
}


static bool
profile_grow_table_locked(PaalProfileStore *self, uint32_t new_cap)
{
    auto *ntab = static_cast<ProfileEntry *>(std::calloc(new_cap, sizeof(ProfileEntry)));
    if (ntab == nullptr) {
        return false;
    }
    uint32_t mask = new_cap - 1;
    for (uint32_t i = 0; i < self->table_cap; i++) {
        ProfileEntry &old = self->table[i];
        if (old.ptr == nullptr) {
            continue;
        }
        uint32_t idx = static_cast<uint32_t>((old.key * kHashMult) >> 32) & mask;
        while (ntab[idx].ptr != nullptr) {
            idx = (idx + 1) & mask;
        }
        ntab[idx] = old;
    }
    std::free(self->table);
    self->table = ntab;
    self->table_cap = new_cap;
    return true;
}


static uint64_t *
profile_words_locked(
    PaalProfileStore *self,
    int pid,
    uint64_t offset,
    uint32_t count,
    uint32_t *mismatch_out,
    bool *oom_out
) {
    *mismatch_out = 0;
    *oom_out = false;
    uint64_t key = (offset << 8) | static_cast<uint64_t>(pid);
    ProfileEntry *have = profile_find_locked(self, key);
    if (have != nullptr) {
        if (have->count != count) {
            *mismatch_out = have->count;
            return nullptr;
        }
        return have->ptr;
    }

    if ((self->entry_count + 1) * 10 >= self->table_cap * 7) {
        uint32_t ncap = self->table_cap == 0 ? 8 : self->table_cap * 2;
        if (!profile_grow_table_locked(self, ncap)) {
            *oom_out = true;
            return nullptr;
        }
    }

    if (count > self->free_words) {
        size_t sz = count > kProfileChunkWords ? static_cast<size_t>(count) : kProfileChunkWords;
        if (self->chunk_len == self->chunk_cap) {
            uint32_t ncap = self->chunk_cap == 0 ? 2 : self->chunk_cap * 2;
            auto *nchunks = static_cast<uint64_t **>(std::realloc(self->chunks, ncap * sizeof(uint64_t *)));
            if (nchunks == nullptr) {
                *oom_out = true;
                return nullptr;
            }
            self->chunks = nchunks;
            self->chunk_cap = ncap;
        }
        auto *block = static_cast<uint64_t *>(std::calloc(sz, sizeof(uint64_t)));
        if (block == nullptr) {
            *oom_out = true;
            return nullptr;
        }
        self->chunks[self->chunk_len++] = block;
        self->next_ptr = block;
        self->free_words = static_cast<uint32_t>(sz);
    }

    uint64_t *addr = self->next_ptr;
    self->next_ptr += count;
    self->free_words -= count;

    uint32_t mask = self->table_cap - 1;
    uint32_t idx = static_cast<uint32_t>((key * kHashMult) >> 32) & mask;
    while (self->table[idx].ptr != nullptr) {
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
paal_profile_store_new(PyTypeObject *type, PyObject *args, PyObject *kwds)
{
    if (PyTuple_GET_SIZE(args) != 0 || (kwds != nullptr && PyDict_GET_SIZE(kwds) != 0)) {
        PyErr_SetString(PyExc_TypeError, "ProfileStore() takes no arguments");
        return nullptr;
    }
    auto *self = reinterpret_cast<PaalProfileStore *>(type->tp_alloc(type, 0));
    if (self == nullptr) {
        return nullptr;
    }
    self->lock = PyMutex{0};
    self->table = nullptr;
    self->table_cap = 0;
    self->entry_count = 0;
    self->chunks = nullptr;
    self->chunk_len = 0;
    self->chunk_cap = 0;
    self->next_ptr = nullptr;
    self->free_words = 0;
    self->total_words = 0;
    self->pins = nullptr;
    self->pins_len = 0;
    self->pins_cap = 0;
    return reinterpret_cast<PyObject *>(self);
}


static void
paal_profile_store_dealloc(PyObject *obj)
{
    auto *self = reinterpret_cast<PaalProfileStore *>(obj);
    std::free(self->table);
    self->table = nullptr;
    for (uint32_t i = 0; i < self->chunk_len; i++) {
        std::free(self->chunks[i]);
    }
    std::free(self->chunks);
    self->chunks = nullptr;
    for (Py_ssize_t i = 0; i < self->pins_len; i++) {
        Py_XDECREF(self->pins[i]);
    }
    std::free(self->pins);
    self->pins = nullptr;
    self->pins_len = 0;
    self->pins_cap = 0;
    PyTypeObject *tp = Py_TYPE(obj);
    tp->tp_free(obj);
    Py_DECREF(tp);
}


static PyObject *
paal_profile_store_has_entries(PyObject *obj, void *closure)
{
    auto *self = reinterpret_cast<PaalProfileStore *>(obj);
    PyMutex_Lock(&self->lock);
    bool has = self->entry_count > 0;
    PyMutex_Unlock(&self->lock);
    return PyBool_FromLong(has ? 1 : 0);
}


static Py_ssize_t
paal_profile_store_len(PyObject *obj)
{
    auto *self = reinterpret_cast<PaalProfileStore *>(obj);
    PyMutex_Lock(&self->lock);
    uint64_t total = self->total_words;
    PyMutex_Unlock(&self->lock);
    return static_cast<Py_ssize_t>(total);
}


static PyObject *
paal_profile_store_words(PyObject *obj, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 3) {
        PyErr_SetString(PyExc_TypeError, "words() takes exactly 3 arguments (probe, offset, count)");
        return nullptr;
    }
    if (!PyUnicode_Check(args[0])) {
        PyErr_SetString(PyExc_TypeError, "probe must be str");
        return nullptr;
    }
    Py_ssize_t plen = 0;
    const char *pname = PyUnicode_AsUTF8AndSize(args[0], &plen);
    if (pname == nullptr) {
        return nullptr;
    }
    long long offset = PyLong_AsLongLong(args[1]);
    if (offset == -1 && PyErr_Occurred()) {
        return nullptr;
    }
    long count = PyLong_AsLong(args[2]);
    if (count == -1 && PyErr_Occurred()) {
        return nullptr;
    }
    if (offset < 0 || count <= 0 || count > 0xFFFF) {
        PyErr_SetString(PyExc_ValueError, "invalid offset or count");
        return nullptr;
    }
    int pid = probe_name_to_id(pname, plen, true);
    if (pid < 0) {
        PyErr_SetString(PyExc_RuntimeError, "too many distinct probe names");
        return nullptr;
    }

    auto *self = reinterpret_cast<PaalProfileStore *>(obj);
    uint32_t mismatch = 0;
    bool oom = false;
    PyMutex_Lock(&self->lock);
    uint64_t *ptr = profile_words_locked(
        self,
        pid,
        static_cast<uint64_t>(offset),
        static_cast<uint32_t>(count),
        &mismatch,
        &oom
    );
    PyMutex_Unlock(&self->lock);

    if (ptr == nullptr) {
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
        return nullptr;
    }
    return PyLong_FromUnsignedLongLong(reinterpret_cast<uintptr_t>(ptr));
}


static PyObject *
paal_profile_store_read(PyObject *obj, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 2) {
        PyErr_SetString(PyExc_TypeError, "read() takes exactly 2 arguments (probe, offset)");
        return nullptr;
    }
    if (!PyUnicode_Check(args[0])) {
        PyErr_SetString(PyExc_TypeError, "probe must be str");
        return nullptr;
    }
    Py_ssize_t plen = 0;
    const char *pname = PyUnicode_AsUTF8AndSize(args[0], &plen);
    if (pname == nullptr) {
        return nullptr;
    }
    long long offset = PyLong_AsLongLong(args[1]);
    if (offset == -1 && PyErr_Occurred()) {
        return nullptr;
    }
    if (offset < 0) {
        Py_RETURN_NONE;
    }
    int pid = probe_name_to_id(pname, plen, false);
    if (pid < 0) {
        Py_RETURN_NONE;
    }

    auto *self = reinterpret_cast<PaalProfileStore *>(obj);
    uint64_t *ptr = nullptr;
    uint32_t n = 0;
    PyMutex_Lock(&self->lock);
    ProfileEntry *have = profile_find_locked(self, (static_cast<uint64_t>(offset) << 8) | static_cast<uint64_t>(pid));
    if (have != nullptr) {
        ptr = have->ptr;
        n = have->count;
    }
    PyMutex_Unlock(&self->lock);

    if (ptr == nullptr) {
        Py_RETURN_NONE;
    }
    PyObject *tup = PyTuple_New(static_cast<Py_ssize_t>(n));
    if (tup == nullptr) {
        return nullptr;
    }
    for (uint32_t i = 0; i < n; i++) {
        uint64_t w = __atomic_load_n(&ptr[i], __ATOMIC_RELAXED);
        PyObject *item = PyLong_FromUnsignedLongLong(w);
        if (item == nullptr) {
            Py_DECREF(tup);
            return nullptr;
        }
        PyTuple_SET_ITEM(tup, static_cast<Py_ssize_t>(i), item);
    }
    return tup;
}


static PyObject *
paal_profile_store_read_bytes(PyObject *obj, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 2) {
        PyErr_SetString(PyExc_TypeError, "read_bytes() takes exactly 2 arguments (probe, offset)");
        return nullptr;
    }
    if (!PyUnicode_Check(args[0])) {
        PyErr_SetString(PyExc_TypeError, "probe must be str");
        return nullptr;
    }
    Py_ssize_t plen = 0;
    const char *pname = PyUnicode_AsUTF8AndSize(args[0], &plen);
    if (pname == nullptr) {
        return nullptr;
    }
    long long offset = PyLong_AsLongLong(args[1]);
    if (offset == -1 && PyErr_Occurred()) {
        return nullptr;
    }
    if (offset < 0) {
        Py_RETURN_NONE;
    }
    int pid = probe_name_to_id(pname, plen, false);
    if (pid < 0) {
        Py_RETURN_NONE;
    }

    auto *self = reinterpret_cast<PaalProfileStore *>(obj);
    uint64_t *ptr = nullptr;
    uint32_t n = 0;
    PyMutex_Lock(&self->lock);
    ProfileEntry *have = profile_find_locked(self, (static_cast<uint64_t>(offset) << 8) | static_cast<uint64_t>(pid));
    if (have != nullptr) {
        ptr = have->ptr;
        n = have->count;
    }
    PyMutex_Unlock(&self->lock);

    if (ptr == nullptr) {
        Py_RETURN_NONE;
    }
    PyObject *b = PyBytes_FromStringAndSize(nullptr, static_cast<Py_ssize_t>(n) * 8);
    if (b == nullptr) {
        return nullptr;
    }
    auto *dst = reinterpret_cast<uint64_t *>(PyBytes_AS_STRING(b));
    for (uint32_t i = 0; i < n; i++) {
        dst[i] = __atomic_load_n(&ptr[i], __ATOMIC_RELAXED);
    }
    return b;
}


static PyObject *
paal_profile_store_address_and_count(PyObject *obj, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 2) {
        PyErr_SetString(PyExc_TypeError, "address_and_count() takes exactly 2 arguments (probe, offset)");
        return nullptr;
    }
    if (!PyUnicode_Check(args[0])) {
        PyErr_SetString(PyExc_TypeError, "probe must be str");
        return nullptr;
    }
    Py_ssize_t plen = 0;
    const char *pname = PyUnicode_AsUTF8AndSize(args[0], &plen);
    if (pname == nullptr) {
        return nullptr;
    }
    long long offset = PyLong_AsLongLong(args[1]);
    if (offset == -1 && PyErr_Occurred()) {
        return nullptr;
    }
    if (offset < 0) {
        return Py_BuildValue("(KK)", 0ULL, 0ULL);
    }
    int pid = probe_name_to_id(pname, plen, false);
    if (pid < 0) {
        return Py_BuildValue("(KK)", 0ULL, 0ULL);
    }

    auto *self = reinterpret_cast<PaalProfileStore *>(obj);
    uint64_t addr = 0;
    uint32_t n = 0;
    PyMutex_Lock(&self->lock);
    ProfileEntry *have = profile_find_locked(self, (static_cast<uint64_t>(offset) << 8) | static_cast<uint64_t>(pid));
    if (have != nullptr) {
        addr = reinterpret_cast<uintptr_t>(have->ptr);
        n = have->count;
    }
    PyMutex_Unlock(&self->lock);
    return Py_BuildValue("(KK)", static_cast<unsigned long long>(addr), static_cast<unsigned long long>(n));
}


static PyObject *
paal_profile_store_offsets(PyObject *obj, PyObject *arg)
{
    if (!PyUnicode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "probe must be str");
        return nullptr;
    }
    Py_ssize_t plen = 0;
    const char *pname = PyUnicode_AsUTF8AndSize(arg, &plen);
    if (pname == nullptr) {
        return nullptr;
    }
    int pid = probe_name_to_id(pname, plen, false);
    if (pid < 0) {
        return PyList_New(0);
    }

    auto *self = reinterpret_cast<PaalProfileStore *>(obj);
    std::vector<uint64_t> offs;
    PyMutex_Lock(&self->lock);
    for (uint32_t i = 0; i < self->table_cap; i++) {
        const ProfileEntry &e = self->table[i];
        if (e.ptr != nullptr && static_cast<int>(e.key & 0xFF) == pid) {
            offs.push_back(e.key >> 8);
        }
    }
    PyMutex_Unlock(&self->lock);

    std::sort(offs.begin(), offs.end());
    PyObject *out = PyList_New(static_cast<Py_ssize_t>(offs.size()));
    if (out == nullptr) {
        return nullptr;
    }
    for (size_t i = 0; i < offs.size(); i++) {
        PyObject *item = PyLong_FromUnsignedLongLong(offs[i]);
        if (item == nullptr) {
            Py_DECREF(out);
            return nullptr;
        }
        PyList_SET_ITEM(out, static_cast<Py_ssize_t>(i), item);
    }
    return out;
}


static PyObject *
paal_profile_store_merge_miss(PyObject *obj, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 3) {
        PyErr_SetString(PyExc_TypeError, "merge_miss() takes exactly 3 arguments (miss_store, probe, offset)");
        return nullptr;
    }
    if (Py_TYPE(args[0]) != Py_TYPE(obj)) {
        PyErr_SetString(PyExc_TypeError, "miss_store must be ProfileStore");
        return nullptr;
    }
    if (!PyUnicode_Check(args[1])) {
        PyErr_SetString(PyExc_TypeError, "probe must be str");
        return nullptr;
    }
    Py_ssize_t plen = 0;
    const char *pname = PyUnicode_AsUTF8AndSize(args[1], &plen);
    if (pname == nullptr) {
        return nullptr;
    }
    long long offset = PyLong_AsLongLong(args[2]);
    if (offset == -1 && PyErr_Occurred()) {
        return nullptr;
    }
    if (offset < 0) {
        Py_RETURN_FALSE;
    }
    int pid = probe_name_to_id(pname, plen, false);
    if (pid != 0 && pid != 1 && pid != 2) {  // 'receivers' (0), 'operand_types' (1), 'callees' (2)
        Py_RETURN_FALSE;
    }

    auto *miss = reinterpret_cast<PaalProfileStore *>(args[0]);
    uint64_t *mptr = nullptr;
    uint32_t mn = 0;
    uint64_t key = (static_cast<uint64_t>(offset) << 8) | static_cast<uint64_t>(pid);
    PyMutex_Lock(&miss->lock);
    ProfileEntry *mhave = profile_find_locked(miss, key);
    if (mhave != nullptr) {
        mptr = mhave->ptr;
        mn = mhave->count;
    }
    PyMutex_Unlock(&miss->lock);

    if (mptr == nullptr || mn == 0 || mn > 16) {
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

    auto *self = reinterpret_cast<PaalProfileStore *>(obj);
    uint32_t mismatch = 0;
    bool oom = false;
    PyMutex_Lock(&self->lock);
    uint64_t *dst = profile_words_locked(self, pid, static_cast<uint64_t>(offset), mn, &mismatch, &oom);
    PyMutex_Unlock(&self->lock);
    if (dst == nullptr) {
        if (oom) {
            return PyErr_NoMemory();
        }
        PyErr_Format(PyExc_ValueError, "%s at %lld has %u words, not %u", pname, offset, mismatch, mn);
        return nullptr;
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
        const uint64_t int_addr = reinterpret_cast<uintptr_t>(&PyLong_Type);
        const uint64_t float_addr = reinterpret_cast<uintptr_t>(&PyFloat_Type);
        const uint64_t tuple_addr = reinterpret_cast<uintptr_t>(&PyTuple_Type);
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
        auto add_poly = [](uint64_t dst_arr[16], uint64_t entry) {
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
        };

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
                        add_poly(cur, prev_fn | prev_kind);
                    } else {
                        cur[6] = 1;
                    }
                    cur[0] = 1;
                }
                if (missed[0] == 1) {
                    for (uint32_t i = 3; i < 7; i++) {
                        if (missed[i] != 0) {
                            add_poly(cur, missed[i]);
                        }
                    }
                } else {
                    uint64_t mkind = missed[0] & 6ULL;
                    uint64_t mfn = missed[1];
                    if (mfn > 1 && (mkind == 0 || mkind == 2)) {
                        add_poly(cur, mfn | mkind);
                    } else {
                        cur[6] = 1;
                    }
                }
            }
        }
        if (missed[2] != 0 && cur[2] != 1 && missed[2] != cur[2]) {
            const uint64_t tuple_addr = reinterpret_cast<uintptr_t>(&PyTuple_Type);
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
paal_profile_store_pin(PyObject *obj, PyObject *arg)
{
    auto *self = reinterpret_cast<PaalProfileStore *>(obj);
    PyMutex_Lock(&self->lock);
    if (self->pins_len == self->pins_cap) {
        Py_ssize_t ncap = self->pins_cap ? self->pins_cap * 2 : 8;
        auto **np = static_cast<PyObject **>(
            std::realloc(self->pins, static_cast<size_t>(ncap) * sizeof(PyObject *)));
        if (np == nullptr) {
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


static PyMethodDef paal_profile_store_methods[] = {
    {
        "words",
        reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(paal_profile_store_words)),
        METH_FASTCALL,
        PyDoc_STR("Allocate or return probe words address for (probe, offset, count)."),
    },
    {
        "read",
        reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(paal_profile_store_read)),
        METH_FASTCALL,
        PyDoc_STR("Read probe words as a tuple of ints, or None."),
    },
    {
        "read_bytes",
        reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(paal_profile_store_read_bytes)),
        METH_FASTCALL,
        PyDoc_STR("Read raw little-endian probe word bytes, or None."),
    },
    {
        "address_and_count",
         reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(paal_profile_store_address_and_count)),
        METH_FASTCALL,
        PyDoc_STR("Return (addr, count) for (probe, offset), or (0, 0)."),
    },
    {
        "offsets",
        paal_profile_store_offsets,
        METH_O,
        PyDoc_STR("Return sorted offsets recorded for probe."),
    },
    {
        "merge_miss",
        reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(paal_profile_store_merge_miss)),
        METH_FASTCALL,
        PyDoc_STR("Merge cold-path guard-miss observations from miss_store."),
    },
    {
        "pin",
        paal_profile_store_pin,
        METH_O,
        PyDoc_STR("Pin an object alive for this store's lifetime."),
    },
    {nullptr, nullptr, 0, nullptr},
};


static PyGetSetDef paal_profile_store_getsets[] = {
    {
        const_cast<char *>("has_entries"),
        paal_profile_store_has_entries,
        nullptr,
        const_cast<char *>("Whether any probe entries have been allocated."),
        nullptr,
    },
    {nullptr, nullptr, nullptr, nullptr, nullptr},
};


static PyType_Slot paal_profile_store_slots[] = {
    {Py_tp_new, reinterpret_cast<void *>(paal_profile_store_new)},
    {Py_tp_dealloc, reinterpret_cast<void *>(paal_profile_store_dealloc)},
    {Py_tp_methods, paal_profile_store_methods},
    {Py_tp_getset, paal_profile_store_getsets},
    {Py_sq_length, reinterpret_cast<void *>(paal_profile_store_len)},
    {0, nullptr},
};


PyType_Spec paal_profile_store_spec = {
    .name = "paal._rt.ProfileStore",
    .basicsize = sizeof(PaalProfileStore),
    .itemsize = 0,
    .flags = Py_TPFLAGS_DEFAULT,
    .slots = paal_profile_store_slots,
};
