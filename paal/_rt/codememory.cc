#include "python.hh"

#include <cerrno>
#include <fcntl.h>
#include <sys/mman.h>
#include <unistd.h>

#include <atomic>
#include <cstring>
#include <ctime>
#include <utility>
#include <vector>

#include "codememory.hh"

#include "internal/pycore_lock.h"  // PyMutex_LockFlags (the code arena)


#ifndef MAP_ANONYMOUS
#define MAP_ANONYMOUS MAP_ANON
#endif


//


static long
paal_rt_page_size()
{
    long page_size = sysconf(_SC_PAGESIZE);
    if (page_size <= 0) {
        return 4096;
    }

    return page_size;
}


static int
paal_rt_flush_icache(void *addr, size_t size)
{
    if (size == 0) {
        return 0;
    }

    char *start = static_cast<char *>(addr);
    char *end = start + size;
    __builtin___clear_cache(start, end);
    return 0;
}


//


// The code arena (docs/56). Every compile used to get a mapping of its own - a page-aligned mmap per function, a few
// hundred of them scattered through the address space - so each native call landed on a different 4 KB page: far
// more pages than an instruction TLB's first level holds, and the first instruction of a compiled function was
// where a sampled profile kept finding the program. Code now comes from 2 MB chunks, each aligned to the huge page
// size, so that a whole chunk can be one TLB entry.
//
// Getting the huge page and keeping it: a chunk is mapped read+write, marked for transparent huge pages and touched
// once - with the whole 2 MB one writable mapping, the kernel backs it with a huge page at that fault - then made
// read+execute as a whole, once, which keeps the huge mapping. It is never writable again. (The kernel will not
// collapse read-only anonymous memory into a huge page afterwards, and changing the protection of part of a chunk
// splits the one it has: both tried, docs/56.) Code is installed by writing through /proc/self/mem, the kernel's
// forced write to a private mapping - what a debugger uses to plant a breakpoint - which goes to the huge page in
// place. So the region is executable-and-never-writable for its whole life, and allocations pack to 64 bytes.
//
// Where that does not work the arena falls back to what the per-function mappings did, inside the chunk: an
// allocation is a run of whole pages, read+write while it is written and read+execute after - never both, and no
// page shared by two allocations. No huge page then; still one mapping per 2 MB and not one per function.
//
// "Works" is decided once, on the first chunk, by doing it (paal_code_forced_probe): the file must read back a
// nonce just written to the chunk (so its offsets are this process's addresses - under a user-mode emulator they
// need not be - before anything is written through it), and code installed through it, run, replaced and run
// again must behave as the code now there, each time. That last is what a kernel-side write can break: an emulator
// or a translating debugger keeps translations of code it has run and learns that they are stale from a write
// fault on the page, which a forced write never raises. No /proc, a policy that denies the write (Linux 6.12 has a
// switch for exactly this), an architecture the probe has no code for: all the fallback.
//
// /proc/self/mem is opened for each write and closed after it. A descriptor kept open would name the address space
// of the process that opened it - after a fork, the parent's - and a number that the program may close and reuse
// for a file of its own; `/proc/self` resolved at the write is this process by construction. What was written is
// read back; a write that fails, or does not read back, after the probe had succeeded (a child without /proc)
// moves that one allocation to a mapping of its own and turns the arena off for the allocations after it.
//
// A freed allocation's units go back to its chunk. An allocation larger than a chunk is a mapping of its own.
static const size_t PAAL_CODE_CHUNK = static_cast<size_t>(2) << 20;
static const size_t PAAL_CODE_UNIT = 64;  // an allocation's granularity when code is installed by forced writes

struct PaalCodeChunk {
    char *base;
    std::vector<bool> used;  // per unit
    size_t free_units;
    size_t first_free;       // no unit below this one is free (where a search starts)
};

static PyMutex paal_code_arena_mutex;
static std::vector<PaalCodeChunk> *paal_code_chunks = nullptr;  // never freed: code outlives everything
static int paal_code_forced = -1;        // -1 not probed yet; 1 forced writes work; 0 the page-flipping fallback
static std::atomic<int> paal_code_arena_off{0};  // a forced write failed after the probe: no more arena allocations


// Write into read+execute memory of this process through /proc/self/mem, and read it back. (See "The code arena"
// for why the file is opened here and not kept.)
static bool
paal_code_forced_write(void *addr, const void *data, size_t len)
{
    int fd;
    do {
        fd = open("/proc/self/mem", O_RDWR | O_CLOEXEC);
    } while (fd < 0 && errno == EINTR);
    if (fd < 0) {
        return false;
    }
    const char *src = static_cast<const char *>(data);
    off_t at = static_cast<off_t>(reinterpret_cast<uintptr_t>(addr));
    size_t left = len;
    bool ok = true;
    while (left > 0) {
        ssize_t n = pwrite(fd, src, left, at);
        if (n <= 0) {
            if (n < 0 && errno == EINTR) {
                continue;
            }
            ok = false;
            break;
        }
        src += n;
        at += n;
        left -= static_cast<size_t>(n);
    }
    (void)close(fd);
    return ok && memcmp(addr, data, len) == 0;
}


// Where forced writes can be tried at all: /proc/self/mem is Linux's, and the probe needs a function to install.
// Everywhere else - macOS above all, and ThreadSanitizer / AddressSanitizer builds (where kernel pwrite bypasses
// sanitizer memory tracking) - the arena is the page-flipping fallback, and the probe's code is not compiled (an
// unused static function is an error under this extension's -Werror: it broke the darwin build once).
#if defined(__linux__) && (defined(__x86_64__) || defined(__aarch64__)) && \
    !defined(_Py_THREAD_SANITIZER) && !defined(_Py_ADDRESS_SANITIZER)
#define PAAL_CODE_FORCED_WRITES 1
#else
#define PAAL_CODE_FORCED_WRITES 0
#endif


#if PAAL_CODE_FORCED_WRITES
// Install `mov $value, %eax; ret` at `at` by a forced write and call it: does it return `value`?
static bool
paal_code_probe_call(char *at, uint32_t value)
{
#if defined(__x86_64__)
    unsigned char code[10] = {0xf3, 0x0f, 0x1e, 0xfa, 0xb8, 0, 0, 0, 0, 0xc3};  // endbr64; mov $value, %eax; ret
    memcpy(code + 5, &value, sizeof value);
#else
    uint32_t code[2] = {0x52800000u | ((value & 0xffffu) << 5), 0xd65f03c0u};    // mov w0, #value; ret
#endif
    if (!paal_code_forced_write(at, code, sizeof code)) {
        return false;
    }
    __builtin___clear_cache(at, at + sizeof code);
    return reinterpret_cast<uint32_t (*)()>(reinterpret_cast<uintptr_t>(at))() == value;
}
#endif


// Can code be installed in `base` - a fresh chunk, read+execute, whose first bytes are `nonce` - by forced writes
// (see "The code arena")? Reads before it writes; leaves the chunk's first two units with probe code in them.
static bool
paal_code_forced_probe(char *base, const unsigned char *nonce, size_t nonce_len)
{
#if PAAL_CODE_FORCED_WRITES
    unsigned char seen[64];
    if (nonce_len > sizeof seen) {
        return false;
    }
    int fd;
    do {
        fd = open("/proc/self/mem", O_RDWR | O_CLOEXEC);
    } while (fd < 0 && errno == EINTR);
    if (fd < 0) {
        return false;
    }
    ssize_t got;
    do {
        got = pread(fd, seen, nonce_len, static_cast<off_t>(reinterpret_cast<uintptr_t>(base)));
    } while (got < 0 && errno == EINTR);
    (void)close(fd);
    if (
        got != static_cast<ssize_t>(nonce_len) ||
        memcmp(seen, nonce, nonce_len) != 0 ||
        memcmp(base, nonce, nonce_len) != 0
    ) {
        return false;
    }
    // installed, run, replaced, run: at two places of one page, alternately
    char *other = base + PAAL_CODE_UNIT;
    return (
        paal_code_probe_call(base, 1) &&
        paal_code_probe_call(other, 2) &&
        paal_code_probe_call(base, 3) &&
        paal_code_probe_call(other, 4) &&
        paal_code_probe_call(base, 5)
    );
#else
    (void)base;
    (void)nonce;
    (void)nonce_len;
    return false;
#endif
}


// 2 MB at a 2 MB boundary, as one huge page where the kernel will give one, read+execute. Under the mutex.
static char *
paal_code_chunk_map()
{
    void *raw = mmap(nullptr, 2 * PAAL_CODE_CHUNK, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (raw == MAP_FAILED) {
        return nullptr;
    }
    uintptr_t start = reinterpret_cast<uintptr_t>(raw);
    uintptr_t aligned = (start + PAAL_CODE_CHUNK - 1) & ~(static_cast<uintptr_t>(PAAL_CODE_CHUNK) - 1);
    if (aligned > start) {
        munmap(raw, aligned - start);
    }
    uintptr_t end = start + 2 * PAAL_CODE_CHUNK;
    if (end > aligned + PAAL_CODE_CHUNK) {
        munmap(reinterpret_cast<void *>(aligned + PAAL_CODE_CHUNK), end - (aligned + PAAL_CODE_CHUNK));
    }
    char *base = reinterpret_cast<char *>(aligned);
#ifdef MADV_HUGEPAGE
    (void)madvise(base, PAAL_CODE_CHUNK, MADV_HUGEPAGE);
#endif
    base[0] = 0;  // the first touch, the whole chunk one writable mapping: a huge page if there is one to have
    unsigned char nonce[32];
    if (paal_code_forced < 0) {
        // (the probe's nonce: nothing else in this process, or in whatever else the file might name, holds it)
        struct timespec now = {0, 0};
        (void)clock_gettime(CLOCK_MONOTONIC, &now);
        uint64_t words[4] = {
            reinterpret_cast<uintptr_t>(base) ^ 0x9E3779B97F4A7C15ull,
            static_cast<uint64_t>(now.tv_nsec) * 0xBF58476D1CE4E5B9ull + static_cast<uint64_t>(now.tv_sec),
            static_cast<uint64_t>(getpid()) * 0x94D049BB133111EBull,
            reinterpret_cast<uintptr_t>(&now) ^ 0xD6E8FEB86659FD93ull,
        };
        memcpy(nonce, words, sizeof nonce);
        memcpy(base, nonce, sizeof nonce);
    }
    if (mprotect(base, PAAL_CODE_CHUNK, PROT_READ | PROT_EXEC) != 0) {
        munmap(base, PAAL_CODE_CHUNK);
        return nullptr;
    }
    if (paal_code_forced < 0) {
        paal_code_forced = paal_code_forced_probe(base, nonce, sizeof nonce) ? 1 : 0;
    }
    return base;
}


// `size` bytes from some chunk (first fit; a new chunk if none has room), rounded up to the arena's unit - 64 bytes
// with forced writes, a page without - and marked used; *rounded_out gets the rounded size. nullptr: no memory.
static void *
paal_code_arena_alloc(size_t size, size_t page_size, size_t *rounded_out)
{
    void *out = nullptr;
    if (paal_code_arena_off.load(std::memory_order_relaxed)) {
        return nullptr;
    }
    PyMutex_LockFlags(&paal_code_arena_mutex, _Py_LOCK_DONT_DETACH);
    try {
        if (paal_code_chunks == nullptr) {
            paal_code_chunks = new std::vector<PaalCodeChunk>();
        }
        char *fresh = nullptr;
        if (paal_code_forced < 0) {
            fresh = paal_code_chunk_map();  // (the first chunk: its mapping decides how code is installed)
        }
        if (paal_code_forced >= 0) {
            size_t unit = paal_code_forced ? PAAL_CODE_UNIT : page_size;
            size_t chunk_units = PAAL_CODE_CHUNK / unit;
            size_t n = (size + unit - 1) / unit;
            *rounded_out = n * unit;
            if (fresh != nullptr) {
                paal_code_chunks->push_back(PaalCodeChunk{
                    fresh,
                    std::vector<bool>(chunk_units, false),
                    chunk_units,
                    0,
                });
            }
            for (int pass = 0; pass < 2 && out == nullptr; pass++) {
                for (PaalCodeChunk &chunk : *paal_code_chunks) {
                    if (chunk.free_units < n) {
                        continue;
                    }
                    size_t run = 0;
                    for (size_t k = chunk.first_free; k < chunk_units; k++) {
                        run = chunk.used[k] ? 0 : run + 1;
                        if (run == n) {
                            size_t first = k + 1 - n;
                            for (size_t u = first; u <= k; u++) {
                                chunk.used[u] = true;
                            }
                            chunk.free_units -= n;
                            if (first == chunk.first_free) {
                                chunk.first_free = k + 1;
                            }
                            out = chunk.base + first * unit;
                            break;
                        }
                    }
                    if (out != nullptr) {
                        break;
                    }
                }
                if (out == nullptr && pass == 0) {
                    char *base = paal_code_chunk_map();
                    if (base == nullptr) {
                        break;
                    }
                    paal_code_chunks->push_back(PaalCodeChunk{
                        base,
                        std::vector<bool>(chunk_units, false),
                        chunk_units,
                        0,
                    });
                }
            }
        }
    } catch (...) {
        out = nullptr;
    }
    PyMutex_Unlock(&paal_code_arena_mutex);
    return out;
}


static void
paal_code_arena_free(void *addr, size_t rounded, size_t page_size)
{
    char *p = static_cast<char *>(addr);
    PyMutex_LockFlags(&paal_code_arena_mutex, _Py_LOCK_DONT_DETACH);
    if (paal_code_chunks != nullptr && paal_code_forced >= 0) {
        size_t unit = paal_code_forced ? PAAL_CODE_UNIT : page_size;
        for (PaalCodeChunk &chunk : *paal_code_chunks) {
            if (p >= chunk.base && p < chunk.base + PAAL_CODE_CHUNK) {
                size_t first = static_cast<size_t>(p - chunk.base) / unit;
                size_t n = rounded / unit;
                for (size_t u = first; u < first + n; u++) {
                    chunk.used[u] = false;
                }
                chunk.free_units += n;
                if (first < chunk.first_free) {
                    chunk.first_free = first;
                }
                break;
            }
        }
    }
    PyMutex_Unlock(&paal_code_arena_mutex);
}


// {forced: installs by forced writes (None before the first allocation), chunks, used_bytes, chunk_bytes, off:
// a forced write failed and allocations are mappings of their own again} - tests, diagnostics
PyObject *
paal_code_arena_stats(void)
{
    size_t chunks = 0;
    size_t used = 0;
    int forced = 0;
    PyMutex_LockFlags(&paal_code_arena_mutex, _Py_LOCK_DONT_DETACH);
    forced = paal_code_forced;
    if (paal_code_chunks != nullptr && forced >= 0) {
        size_t unit = forced ? PAAL_CODE_UNIT : static_cast<size_t>(paal_rt_page_size());
        chunks = paal_code_chunks->size();
        for (PaalCodeChunk &chunk : *paal_code_chunks) {
            used += (PAAL_CODE_CHUNK / unit - chunk.free_units) * unit;
        }
    }
    PyMutex_Unlock(&paal_code_arena_mutex);
    return Py_BuildValue(
        "{s:O,s:n,s:n,s:n,s:O}",
        "forced", forced < 0 ? Py_None : (forced ? Py_True : Py_False),
        "chunks", static_cast<Py_ssize_t>(chunks),
        "used_bytes", static_cast<Py_ssize_t>(used),
        "chunk_bytes", static_cast<Py_ssize_t>(PAAL_CODE_CHUNK),
        "off", paal_code_arena_off.load(std::memory_order_relaxed) ? Py_True : Py_False
    );
}


static PyObject *
paal_code_memory_new(PyTypeObject *type, PyObject *args, PyObject *kwargs)
{
    static char *kwlist[] = {
        const_cast<char *>("size"),
        nullptr,
    };
    unsigned long long requested_size = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "K:CodeMemory", kwlist, &requested_size)) {
        return nullptr;
    }
    if (requested_size == 0) {
        PyErr_SetString(PyExc_ValueError, "CodeMemory size must be positive");
        return nullptr;
    }

    size_t page_size = static_cast<size_t>(paal_rt_page_size());
    size_t size = static_cast<size_t>(requested_size);
    size_t map_size = (size + page_size - 1) & ~(page_size - 1);

    void *addr = nullptr;
    int in_arena = 0;
    if (map_size <= PAAL_CODE_CHUNK && PAAL_CODE_CHUNK % page_size == 0) {
        size_t rounded = 0;
        addr = paal_code_arena_alloc(size, page_size, &rounded);
        if (addr != nullptr) {
            in_arena = 1;
            map_size = rounded;
            if (!paal_code_forced && mprotect(addr, map_size, PROT_READ | PROT_WRITE) != 0) {
                // (the fallback: its pages writable, and no longer executable, while it is written)
                paal_code_arena_free(addr, map_size, page_size);
                return PyErr_SetFromErrno(PyExc_OSError);
            }
        }
    }
    if (addr == nullptr) {
        addr = mmap(
            nullptr,
            map_size,
            PROT_READ | PROT_WRITE,
            MAP_PRIVATE | MAP_ANONYMOUS,
            -1,
            0
        );
        if (addr == MAP_FAILED) {
            return PyErr_SetFromErrno(PyExc_OSError);
        }
    }

    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(type->tp_alloc(type, 0));
    if (self == nullptr) {
        if (in_arena) {
            if (!paal_code_forced) {
                (void)mprotect(addr, map_size, PROT_READ | PROT_EXEC);
            }
            paal_code_arena_free(addr, map_size, page_size);
        }
        else {
            munmap(addr, map_size);
        }
        return nullptr;
    }

    self->addr = addr;
    self->size = size;
    self->map_size = map_size;
    self->executable = 0;
    self->in_arena = in_arena;
    return reinterpret_cast<PyObject *>(self);
}


static void
paal_code_memory_dealloc(PyObject *obj)
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    if (self->addr != nullptr) {
        if (self->in_arena) {
            // back to its chunk (in the fallback, read+execute again like every page not being written); the bytes
            // stay until the units are next allocated
            if (!paal_code_forced) {
                (void)mprotect(self->addr, self->map_size, PROT_READ | PROT_EXEC);
            }
            paal_code_arena_free(self->addr, self->map_size, static_cast<size_t>(paal_rt_page_size()));
        }
        else {
            munmap(self->addr, self->map_size);
        }
        self->addr = nullptr;
    }

    Py_TYPE(obj)->tp_free(obj);
}


static PyObject *
paal_code_memory_write(PyObject *obj, PyObject *args)
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    Py_ssize_t offset = 0;
    Py_buffer data;
    if (!PyArg_ParseTuple(args, "ny*:write", &offset, &data)) {
        return nullptr;
    }

    if (self->executable) {
        PyBuffer_Release(&data);
        PyErr_SetString(PyExc_RuntimeError, "cannot write to executable CodeMemory");
        return nullptr;
    }
    if (
        offset < 0 ||
        static_cast<size_t>(offset) > self->size ||
        static_cast<size_t>(data.len) > self->size - static_cast<size_t>(offset)
    ) {
        PyBuffer_Release(&data);
        PyErr_SetString(PyExc_ValueError, "write exceeds CodeMemory bounds");
        return nullptr;
    }

    if (self->in_arena && paal_code_forced) {
        // the arena's memory is never writable (see "The code arena"): the kernel's forced write installs the code
        char *dest = static_cast<char *>(self->addr) + offset;
        if (paal_code_forced_write(dest, data.buf, static_cast<size_t>(data.len))) {
            PyBuffer_Release(&data);
            Py_RETURN_NONE;
        }
        // ... and where it no longer can (it could when the arena was set up), this allocation becomes a mapping
        // of its own, with what was already written to it, and the arena takes no more allocations
        paal_code_arena_off.store(1, std::memory_order_relaxed);
        size_t page_size = static_cast<size_t>(paal_rt_page_size());
        size_t own_size = (self->size + page_size - 1) & ~(page_size - 1);
        void *own = mmap(nullptr, own_size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (own == MAP_FAILED) {
            PyBuffer_Release(&data);
            return PyErr_SetFromErrno(PyExc_OSError);
        }
        memcpy(own, self->addr, self->size);
        paal_code_arena_free(self->addr, self->map_size, page_size);
        self->addr = own;
        self->map_size = own_size;
        self->in_arena = 0;
    }
    memcpy(static_cast<char *>(self->addr) + offset, data.buf, static_cast<size_t>(data.len));
    PyBuffer_Release(&data);
    Py_RETURN_NONE;
}


static PyObject *
paal_code_memory_make_executable(PyObject *obj, PyObject *Py_UNUSED(args))
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    if (!self->executable) {
        // (forced-write arena memory is read+execute already; the flag still ends the allocation's writes)
        if (!(self->in_arena && paal_code_forced) &&
                mprotect(self->addr, self->map_size, PROT_READ | PROT_EXEC) != 0) {
            return PyErr_SetFromErrno(PyExc_OSError);
        }
        if (paal_rt_flush_icache(self->addr, self->size) < 0) {
            return nullptr;
        }
        self->executable = 1;
    }

    Py_RETURN_NONE;
}


static PyObject *
paal_code_memory_get_addr(PyObject *obj, void *Py_UNUSED(closure))
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    return PyLong_FromUnsignedLongLong(
        static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(self->addr))
    );
}


static PyObject *
paal_code_memory_get_size(PyObject *obj, void *Py_UNUSED(closure))
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    return PyLong_FromSize_t(self->size);
}


static PyObject *
paal_code_memory_get_executable(PyObject *obj, void *Py_UNUSED(closure))
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    if (self->executable) {
        Py_RETURN_TRUE;
    }

    Py_RETURN_FALSE;
}


static PyMethodDef paal_code_memory_methods[] = {
    {
        "write",
        paal_code_memory_write,
        METH_VARARGS,
        PyDoc_STR("Write bytes into this code-memory allocation."),
    },
    {
        "make_executable",
        paal_code_memory_make_executable,
        METH_NOARGS,
        PyDoc_STR("Protect this code-memory allocation as executable."),
    },
    {nullptr, nullptr, 0, nullptr},
};


static PyGetSetDef paal_code_memory_getsets[] = {
    {
        const_cast<char *>("addr"),
        paal_code_memory_get_addr,
        nullptr,
        const_cast<char *>("Base address as an integer."),
        nullptr,
    },
    {
        const_cast<char *>("size"),
        paal_code_memory_get_size,
        nullptr,
        const_cast<char *>("Requested allocation size."),
        nullptr,
    },
    {
        const_cast<char *>("executable"),
        paal_code_memory_get_executable,
        nullptr,
        const_cast<char *>("Whether the allocation has been made executable."),
        nullptr,
    },
    {nullptr, nullptr, nullptr, nullptr, nullptr},
};


static PyType_Slot paal_code_memory_slots[] = {
    {
        .slot = Py_tp_new,
        .pfunc = reinterpret_cast<void *>(paal_code_memory_new),
    },
    {
        .slot = Py_tp_dealloc,
        .pfunc = reinterpret_cast<void *>(paal_code_memory_dealloc),
    },
    {
        .slot = Py_tp_methods,
        .pfunc = paal_code_memory_methods,
    },
    {
        .slot = Py_tp_getset,
        .pfunc = paal_code_memory_getsets,
    },
    {
        .slot = 0,
        .pfunc = nullptr,
    },
};


PyType_Spec paal_code_memory_spec = {
    .name = "paal._rt.CodeMemory",
    .basicsize = sizeof(PaalCodeMemory),
    .itemsize = 0,
    .flags = Py_TPFLAGS_DEFAULT,
    .slots = paal_code_memory_slots,
};
