#include "python.hh"

#include <cerrno>
#include <fcntl.h>
#include <sys/mman.h>
#include <unistd.h>

#if defined(__APPLE__)
#include <libkern/OSCacheControl.h>
#include <pthread.h>
#endif

#if defined(__linux__)
#include <sys/syscall.h>
#endif

#include <algorithm>
#include <atomic>
#include <bit>
#include <cstring>
#include <ctime>
#include <map>
#include <set>
#include <unordered_map>
#include <utility>
#include <vector>

#include "codememory.hh"
#include "reclaim.hh"
#include "registry.hh"

#include "internal/pycore_lock.h"  // PyMutex_LockFlags (the code arena)


#ifndef MAP_ANONYMOUS
#define MAP_ANONYMOUS MAP_ANON
#endif


namespace rt {


static long
os_page_size()
{
    long sz = sysconf(_SC_PAGESIZE);
    if (sz <= 0) {
        return 4096;
    }

    return sz;
}


static int
flush_icache(void *addr, size_t size)
{
    if (size == 0) {
        return 0;
    }

#if defined(__APPLE__)
    sys_icache_invalidate(addr, size);
#else
    char *start = static_cast<char *>(addr);
    char *end = start + size;
    __builtin___clear_cache(start, end);
#endif
    return 0;
}


// === Cross-core instruction-cache serialization (Linux membarrier SYNC_CORE) ===


#if defined(__linux__) && defined(__NR_membarrier)
// Linux UAPI enum membarrier_cmd values (stable ABI since Linux 4.16; enum members are not #defined macros).
static constexpr int RT_MEMBARRIER_PRIVATE_EXPEDITED_SYNC_CORE = (1 << 5);
static constexpr int RT_MEMBARRIER_REGISTER_PRIVATE_EXPEDITED_SYNC_CORE = (1 << 6);
static std::atomic<int> membarrier_sync_core_state{0};  // 0 = unprobed, 1 = supported, -1 = unavailable
#endif
static std::atomic<uint64_t> sync_core_barriers{0};


void
code_arena_sync_core()
{
#if defined(__linux__) && defined(__NR_membarrier)
    int st = membarrier_sync_core_state.load(std::memory_order_acquire);
    if (st == 0) {
        long rc = syscall(__NR_membarrier, RT_MEMBARRIER_REGISTER_PRIVATE_EXPEDITED_SYNC_CORE, 0, 0);
        st = (rc == 0) ? 1 : -1;
        membarrier_sync_core_state.store(st, std::memory_order_release);
    }
    if (st == 1) {
        if (syscall(__NR_membarrier, RT_MEMBARRIER_PRIVATE_EXPEDITED_SYNC_CORE, 0, 0) == 0) {
            sync_core_barriers.fetch_add(1, std::memory_order_relaxed);
        }
    }
#endif
}


// === Lifetime-segregated code arena with coalescing free-list, forced writes, and macOS MAP_JIT ===
//
// Each CodePool (stubs, transient, optimized) owns its own 2 MB chunks so short-lived Tier-1 code does not pin
// long-lived Tier-2 or immortal stub chunks against returning memory to the OS.
//
// Code installation modes:
//   1. Linux x86_64/arm64 (non-ASan/TSan): chunks stay permanently PROT_READ|PROT_EXEC on 2 MB transparent huge pages;
//      code is written via /proc/self/mem forced writes at 64-byte granularity (docs/56).
//   2. macOS with MAP_JIT (non-ASan/TSan, e.g. Apple Silicon M4): chunks are mapped MAP_JIT with per-thread hardware
//      W^X (`pthread_jit_write_protect_np`) at 64-byte granularity, avoiding 16 KB/function waste and mprotect TLB
//      shootdowns.
//   3. Fallback (sanitizers, restricted /proc, unentitled macOS): page-granular runs inside 2 MB chunks with
//      mprotect(RW) during write and mprotect(RX) on make_executable().
//
// Freed slots coalesce in O(log F) via per-chunk offset maps + per-pool power-of-two segregated free bins. Excess
// completely empty chunks (beyond 1 warm reserve chunk per mutable pool) are unmapped back to the OS immediately.

static constexpr size_t CODE_CHUNK = static_cast<size_t>(2) << 20;
static constexpr size_t CODE_UNIT = 64;
static constexpr size_t CODE_BINS = 16;
static constexpr size_t WARM_RESERVE_EMPTY_CHUNKS = 1;


const char *
code_pool_name(int pool)
{
    switch (pool) {
        case CODE_POOL_STUBS:
            return "stubs";
        case CODE_POOL_TRANSIENT:
            return "transient";
        case CODE_POOL_OPTIMIZED:
        default:
            return "optimized";
    }
}


static int
parse_code_pool(PyObject *obj)
{
    if (obj == nullptr || obj == Py_None) {
        return CODE_POOL_OPTIMIZED;
    }
    if (PyUnicode_Check(obj)) {
        if (PyUnicode_CompareWithASCIIString(obj, "optimized") == 0) {
            return CODE_POOL_OPTIMIZED;
        }
        if (PyUnicode_CompareWithASCIIString(obj, "transient") == 0) {
            return CODE_POOL_TRANSIENT;
        }
        if (PyUnicode_CompareWithASCIIString(obj, "stubs") == 0) {
            return CODE_POOL_STUBS;
        }
        PyErr_SetString(PyExc_ValueError, "pool must be 'stubs', 'transient', or 'optimized'");
        return -1;
    }
    if (PyLong_Check(obj)) {
        long v = PyLong_AsLong(obj);
        if (v == -1 && PyErr_Occurred()) {
            return -1;
        }
        if (v >= 0 && v < CODE_POOL_COUNT) {
            return static_cast<int>(v);
        }
        PyErr_SetString(PyExc_ValueError, "pool integer out of range (0..2)");
        return -1;
    }
    PyErr_SetString(PyExc_TypeError, "pool must be a str ('stubs', 'transient', 'optimized') or int");
    return -1;
}


static inline size_t
run_size_class(size_t units)
{
    if (units <= 1) {
        return 0;
    }
    size_t cls = static_cast<size_t>(std::bit_width(units) - 1);
    return cls < CODE_BINS ? cls : CODE_BINS - 1;
}


struct BinKey {
    uint32_t chunk_id;
    size_t offset;

    bool
    operator<(const BinKey &o) const noexcept
    {
        if (chunk_id != o.chunk_id) {
            return chunk_id < o.chunk_id;
        }
        return offset < o.offset;
    }
};


struct CodeChunk {
    uint32_t id;
    int pool;
    bool is_map_jit;
    char *base;
    size_t unit;
    size_t chunk_units;
    size_t free_units;
    size_t high_water_units;
    std::map<size_t, size_t> free_by_offset;  // offset_units -> len_units
};


struct CodePoolState {
    std::map<uintptr_t, CodeChunk *> chunks_by_base;
    std::unordered_map<uint32_t, CodeChunk *> chunks_by_id;
    std::set<BinKey> bins[CODE_BINS];
    size_t empty_chunks = 0;
    size_t unmapped_chunks = 0;
    size_t used_bytes = 0;
    uint64_t alloc_count = 0;
    uint64_t free_count = 0;
    uint64_t reuse_count = 0;
};


struct CodeArenaState {
    CodePoolState pools[CODE_POOL_COUNT];
    uint32_t next_chunk_id = 1;
    size_t standalone_bytes = 0;
    size_t standalone_count = 0;
};


static PyMutex code_arena_mutex;
static CodeArenaState *code_arena = nullptr;   // never freed: code outlives everything
static int code_forced = -1;                   // -1 unprobed; 1 /proc/self/mem forced writes work; 0 no
static int code_map_jit = -1;                  // -1 unprobed; 1 macOS MAP_JIT works; 0 no
static std::atomic<int> code_arena_off{0};     // forced write failed after probe: fall back to standalone mappings

#if defined(_Py_ADDRESS_SANITIZER)
static std::atomic<bool> poison_freed_code{true};
#else
static std::atomic<bool> poison_freed_code{false};
#endif
static std::atomic<uint64_t> poisoned_frees{0};


void
code_arena_set_poison(bool enabled)
{
    poison_freed_code.store(enabled, std::memory_order_release);
}


bool
code_arena_get_poison()
{
    return poison_freed_code.load(std::memory_order_acquire);
}


void
code_arena_after_fork_child()
{
    // Reset mutex state cleanly in forked child (only calling thread survives fork).
    memset(&code_arena_mutex, 0, sizeof(code_arena_mutex));
}


// === Platform-specific write & probe helpers ===


#if defined(__linux__) && (defined(__x86_64__) || defined(__aarch64__)) && \
    !defined(_Py_THREAD_SANITIZER) && !defined(_Py_ADDRESS_SANITIZER)
#define RT_CODE_FORCED_WRITES 1
#else
#define RT_CODE_FORCED_WRITES 0
#endif

#if defined(__APPLE__) && defined(MAP_JIT) && (defined(__aarch64__) || defined(__x86_64__)) && \
    !defined(_Py_THREAD_SANITIZER) && !defined(_Py_ADDRESS_SANITIZER)
#define RT_CODE_MAP_JIT 1
#else
#define RT_CODE_MAP_JIT 0
#endif


static inline void
jit_write_protect(int protect_exec)
{
#if RT_CODE_MAP_JIT
    if (pthread_jit_write_protect_supported_np()) {
        pthread_jit_write_protect_np(protect_exec);
    }
#else
    (void)protect_exec;
#endif
}


static void
fill_trap_bytes(char *dst, size_t len)
{
#if defined(__aarch64__)
    uint32_t brk = 0xD4200000u;  // brk #0
    size_t i = 0;
    for (; i + 4 <= len; i += 4) {
        memcpy(dst + i, &brk, 4);
    }
    if (i < len) {
        memset(dst + i, 0, len - i);
    }
#else
    memset(dst, 0xCC, len);  // int3 on x86_64 (and recognizable trap pattern elsewhere)
#endif
}


static bool
code_forced_write(void *addr, const void *data, size_t len)
{
    if (len == 0) {
        return true;
    }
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


static void
poison_code_range(void *addr, size_t len, bool is_map_jit, bool is_forced)
{
    if (addr == nullptr || len == 0) {
        return;
    }
    if (is_map_jit) {
        jit_write_protect(0);
        fill_trap_bytes(static_cast<char *>(addr), len);
        jit_write_protect(1);
        flush_icache(addr, len);
        poisoned_frees.fetch_add(1, std::memory_order_relaxed);
        return;
    }
    if (is_forced) {
        char buf[4096];
        fill_trap_bytes(buf, sizeof(buf));
        char *dst = static_cast<char *>(addr);
        size_t left = len;
        while (left > 0) {
            size_t step = left < sizeof(buf) ? left : sizeof(buf);
            if (!code_forced_write(dst, buf, step)) {
                break;
            }
            dst += step;
            left -= step;
        }
        flush_icache(addr, len);
        poisoned_frees.fetch_add(1, std::memory_order_relaxed);
        return;
    }
    if (mprotect(addr, len, PROT_READ | PROT_WRITE) == 0) {
        fill_trap_bytes(static_cast<char *>(addr), len);
        (void)mprotect(addr, len, PROT_READ | PROT_EXEC);
        flush_icache(addr, len);
        poisoned_frees.fetch_add(1, std::memory_order_relaxed);
    }
}


#if RT_CODE_FORCED_WRITES
static bool _Py_NO_SANITIZE_FUNCTION
code_probe_call(char *at, uint32_t value)
{
#if defined(__x86_64__)
    unsigned char code[10] = {0xf3, 0x0f, 0x1e, 0xfa, 0xb8, 0, 0, 0, 0, 0xc3};  // endbr64; mov $value, %eax; ret
    memcpy(code + 5, &value, sizeof value);
#else
    uint32_t code[2] = {0x52800000u | ((value & 0xffffu) << 5), 0xd65f03c0u};    // mov w0, #value; ret
#endif
    if (!code_forced_write(at, code, sizeof code)) {
        return false;
    }
    flush_icache(at, sizeof code);
    return reinterpret_cast<uint32_t (*)()>(reinterpret_cast<uintptr_t>(at))() == value;
}
#endif


static bool
code_forced_probe(char *base, const unsigned char *nonce, size_t nonce_len)
{
#if RT_CODE_FORCED_WRITES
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
    char *other = base + CODE_UNIT;
    return (
        code_probe_call(base, 1) &&
        code_probe_call(other, 2) &&
        code_probe_call(base, 3) &&
        code_probe_call(other, 4) &&
        code_probe_call(base, 5)
    );
#else
    (void)base;
    (void)nonce;
    (void)nonce_len;
    return false;
#endif
}


#if RT_CODE_MAP_JIT
static bool _Py_NO_SANITIZE_FUNCTION
code_map_jit_probe_chunk(char *base)
{
    uint32_t val1 = 17;
    uint32_t val2 = 42;
#if defined(__aarch64__)
    uint32_t code1[2] = {0x52800000u | ((val1 & 0xffffu) << 5), 0xd65f03c0u};
    uint32_t code2[2] = {0x52800000u | ((val2 & 0xffffu) << 5), 0xd65f03c0u};
#else
    unsigned char code1[6] = {0xb8, 0, 0, 0, 0, 0xc3};
    unsigned char code2[6] = {0xb8, 0, 0, 0, 0, 0xc3};
    memcpy(code1 + 1, &val1, sizeof val1);
    memcpy(code2 + 1, &val2, sizeof val2);
#endif
    jit_write_protect(0);
    memcpy(base, code1, sizeof code1);
    jit_write_protect(1);
    flush_icache(base, sizeof code1);
    if (reinterpret_cast<uint32_t (*)()>(reinterpret_cast<uintptr_t>(base))() != val1) {
        return false;
    }
    jit_write_protect(0);
    memcpy(base + CODE_UNIT, code2, sizeof code2);
    jit_write_protect(1);
    flush_icache(base + CODE_UNIT, sizeof code2);
    if (reinterpret_cast<uint32_t (*)()>(reinterpret_cast<uintptr_t>(base + CODE_UNIT))() != val2) {
        return false;
    }
    jit_write_protect(0);
    memset(base, 0, 2 * CODE_UNIT);
    jit_write_protect(1);
    flush_icache(base, 2 * CODE_UNIT);
    return true;
}
#endif


// Map a 2 MB chunk. On macOS with MAP_JIT available, uses MAP_JIT (64-byte packing, per-thread W^X).
// Otherwise maps 2 MB aligned to a 2 MB boundary, hints MADV_HUGEPAGE, and protects RX (probing /proc/self/mem
// forced writes on Linux). Called under code_arena_mutex.
static char *
code_chunk_map(bool *is_map_jit_out)
{
    *is_map_jit_out = false;

#if RT_CODE_MAP_JIT
    if (code_map_jit != 0) {
        void *raw = mmap(
            nullptr,
            CODE_CHUNK,
            PROT_READ | PROT_WRITE | PROT_EXEC,
            MAP_PRIVATE | MAP_ANONYMOUS | MAP_JIT,
            -1,
            0
        );
        if (raw != MAP_FAILED) {
            char *base = static_cast<char *>(raw);
            if (code_map_jit < 0) {
                if (code_map_jit_probe_chunk(base)) {
                    code_map_jit = 1;
                    code_forced = 0;
                    *is_map_jit_out = true;
                    return base;
                }
                munmap(base, CODE_CHUNK);
                code_map_jit = 0;
            }
            else {
                *is_map_jit_out = true;
                return base;
            }
        }
        else if (code_map_jit < 0) {
            code_map_jit = 0;
        }
    }
#else
    if (code_map_jit < 0) {
        code_map_jit = 0;
    }
#endif

    void *raw = mmap(nullptr, 2 * CODE_CHUNK, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (raw == MAP_FAILED) {
        return nullptr;
    }
    uintptr_t start = reinterpret_cast<uintptr_t>(raw);
    uintptr_t aligned = (start + CODE_CHUNK - 1) & ~(static_cast<uintptr_t>(CODE_CHUNK) - 1);
    if (aligned > start) {
        munmap(raw, aligned - start);
    }
    uintptr_t end = start + 2 * CODE_CHUNK;
    if (end > aligned + CODE_CHUNK) {
        munmap(reinterpret_cast<void *>(aligned + CODE_CHUNK), end - (aligned + CODE_CHUNK));
    }
    char *base = reinterpret_cast<char *>(aligned);
#ifdef MADV_HUGEPAGE
    (void)madvise(base, CODE_CHUNK, MADV_HUGEPAGE);
#endif
    base[0] = 0;
    unsigned char nonce[32];
    if (code_forced < 0) {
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
    if (mprotect(base, CODE_CHUNK, PROT_READ | PROT_EXEC) != 0) {
        munmap(base, CODE_CHUNK);
        return nullptr;
    }
    if (code_forced < 0) {
        code_forced = code_forced_probe(base, nonce, sizeof nonce) ? 1 : 0;
    }
    return base;
}


// === Segregated coalescing free-list operations (under code_arena_mutex) ===


static inline size_t
active_arena_unit(size_t page_size)
{
    return (code_forced == 1 || code_map_jit == 1) ? CODE_UNIT : page_size;
}


static CodeChunk *
pool_add_chunk_locked(CodePoolState &ps, int pool, size_t page_size)
{
    bool is_jit = false;
    char *base = code_chunk_map(&is_jit);
    if (base == nullptr) {
        return nullptr;
    }
    size_t unit = active_arena_unit(page_size);
    size_t chunk_units = CODE_CHUNK / unit;

    CodeChunk *chunk = new CodeChunk();
    chunk->id = code_arena->next_chunk_id++;
    chunk->pool = pool;
    chunk->is_map_jit = is_jit;
    chunk->base = base;
    chunk->unit = unit;
    chunk->chunk_units = chunk_units;
    chunk->free_units = chunk_units;
    chunk->high_water_units = 0;
    chunk->free_by_offset.emplace(0, chunk_units);

    ps.chunks_by_base.emplace(reinterpret_cast<uintptr_t>(base), chunk);
    ps.chunks_by_id.emplace(chunk->id, chunk);
    ps.bins[run_size_class(chunk_units)].insert(BinKey{chunk->id, 0});
    ps.empty_chunks++;
    return chunk;
}


static void
pool_unmap_chunk_locked(CodePoolState &ps, CodeChunk *chunk)
{
    // Caller guarantees chunk->free_units == chunk->chunk_units (a single run (0, chunk_units)).
    ps.bins[run_size_class(chunk->chunk_units)].erase(BinKey{chunk->id, 0});
    ps.chunks_by_base.erase(reinterpret_cast<uintptr_t>(chunk->base));
    ps.chunks_by_id.erase(chunk->id);
    ps.empty_chunks--;
    ps.unmapped_chunks++;
    munmap(chunk->base, CODE_CHUNK);
    delete chunk;
}


static void *
code_arena_alloc(
    size_t size,
    size_t page_size,
    int pool,
    size_t *rounded_out,
    int *reused_out,
    int *is_map_jit_out,
    uintptr_t *chunk_base_out
)
{
    void *out = nullptr;
    *reused_out = 0;
    *is_map_jit_out = 0;
    *chunk_base_out = 0;

    if (code_arena_off.load(std::memory_order_relaxed)) {
        return nullptr;
    }
    if (pool < 0 || pool >= CODE_POOL_COUNT) {
        pool = CODE_POOL_OPTIMIZED;
    }

    PyMutex_LockFlags(&code_arena_mutex, _Py_LOCK_DONT_DETACH);
    try {
        if (code_arena == nullptr) {
            code_arena = new CodeArenaState();
        }
        CodePoolState &ps = code_arena->pools[pool];

        // Probe platform install mode on the very first chunk in this process.
        if (code_forced < 0 && code_map_jit < 0) {
            if (pool_add_chunk_locked(ps, pool, page_size) == nullptr) {
                PyMutex_Unlock(&code_arena_mutex);
                return nullptr;
            }
        }

        size_t unit = active_arena_unit(page_size);
        size_t n = (size + unit - 1) / unit;
        if (n == 0) {
            n = 1;
        }
        *rounded_out = n * unit;

        if (n <= CODE_CHUNK / unit) {
            size_t cls0 = run_size_class(n);
            for (int pass = 0; pass < 2 && out == nullptr; pass++) {
                CodeChunk *chosen = nullptr;
                size_t chosen_off = 0;
                size_t chosen_len = 0;
                size_t chosen_bin = 0;

                // 1. Scan exact size-class bin for a tight fit (bounded scan to stay O(1) amortized).
                auto &exact_bin = ps.bins[cls0];
                int scanned = 0;
                for (auto it = exact_bin.begin(); it != exact_bin.end() && scanned < 64; ++it, ++scanned) {
                    auto cit = ps.chunks_by_id.find(it->chunk_id);
                    if (cit == ps.chunks_by_id.end()) {
                        continue;
                    }
                    CodeChunk *c = cit->second;
                    auto fit = c->free_by_offset.find(it->offset);
                    if (fit != c->free_by_offset.end() && fit->second >= n) {
                        chosen = c;
                        chosen_off = it->offset;
                        chosen_len = fit->second;
                        chosen_bin = cls0;
                        exact_bin.erase(it);
                        break;
                    }
                }

                // 2. Otherwise grab the first run in the smallest larger non-empty bin (guaranteed >= n in O(1)).
                if (chosen == nullptr) {
                    for (size_t b = cls0 + 1; b < CODE_BINS; b++) {
                        if (!ps.bins[b].empty()) {
                            auto it = ps.bins[b].begin();
                            BinKey key = *it;
                            ps.bins[b].erase(it);
                            chosen = ps.chunks_by_id[key.chunk_id];
                            chosen_off = key.offset;
                            chosen_len = chosen->free_by_offset[chosen_off];
                            chosen_bin = b;
                            break;
                        }
                    }
                }

                if (chosen != nullptr) {
                    (void)chosen_bin;
                    bool was_empty = (chosen->free_units == chosen->chunk_units);
                    chosen->free_by_offset.erase(chosen_off);
                    if (chosen_len > n) {
                        size_t rem_off = chosen_off + n;
                        size_t rem_len = chosen_len - n;
                        chosen->free_by_offset.emplace(rem_off, rem_len);
                        ps.bins[run_size_class(rem_len)].insert(BinKey{chosen->id, rem_off});
                    }
                    if (was_empty) {
                        ps.empty_chunks--;
                    }
                    chosen->free_units -= n;
                    int reused = (chosen_off < chosen->high_water_units) ? 1 : 0;
                    if (chosen_off + n > chosen->high_water_units) {
                        chosen->high_water_units = chosen_off + n;
                    }
                    ps.used_bytes += n * unit;
                    ps.alloc_count++;
                    if (reused) {
                        ps.reuse_count++;
                    }
                    *reused_out = reused;
                    *is_map_jit_out = chosen->is_map_jit ? 1 : 0;
                    *chunk_base_out = reinterpret_cast<uintptr_t>(chosen->base);
                    out = chosen->base + chosen_off * unit;
                }
                else if (pass == 0) {
                    if (pool_add_chunk_locked(ps, pool, page_size) == nullptr) {
                        break;
                    }
                }
            }
        }
    }
    catch (...) {
        out = nullptr;
    }
    PyMutex_Unlock(&code_arena_mutex);
    return out;
}


static void
code_arena_free(void *addr, size_t rounded, int pool)
{
    uintptr_t p = reinterpret_cast<uintptr_t>(addr);
    PyMutex_LockFlags(&code_arena_mutex, _Py_LOCK_DONT_DETACH);
    if (code_arena != nullptr && pool >= 0 && pool < CODE_POOL_COUNT) {
        CodePoolState &ps = code_arena->pools[pool];
        auto cit = ps.chunks_by_base.upper_bound(p);
        if (cit != ps.chunks_by_base.begin()) {
            --cit;
            CodeChunk *chunk = cit->second;
            uintptr_t base_u = reinterpret_cast<uintptr_t>(chunk->base);
            if (p >= base_u && p < base_u + CODE_CHUNK) {
                size_t first = static_cast<size_t>(p - base_u) / chunk->unit;
                size_t n = rounded / chunk->unit;
                size_t merged_off = first;
                size_t merged_len = n;

                // Coalesce with right neighbor.
                auto right = chunk->free_by_offset.upper_bound(first);
                if (right != chunk->free_by_offset.end() && right->first == merged_off + merged_len) {
                    ps.bins[run_size_class(right->second)].erase(BinKey{chunk->id, right->first});
                    merged_len += right->second;
                    right = chunk->free_by_offset.erase(right);
                }

                // Coalesce with left neighbor.
                if (right != chunk->free_by_offset.begin()) {
                    auto left = std::prev(right);
                    if (left->first + left->second == merged_off) {
                        ps.bins[run_size_class(left->second)].erase(BinKey{chunk->id, left->first});
                        merged_off = left->first;
                        merged_len += left->second;
                        chunk->free_by_offset.erase(left);
                    }
                }

                chunk->free_by_offset.emplace(merged_off, merged_len);
                ps.bins[run_size_class(merged_len)].insert(BinKey{chunk->id, merged_off});
                chunk->free_units += n;
                ps.used_bytes -= rounded;
                ps.free_count++;

                if (chunk->free_units == chunk->chunk_units) {
                    ps.empty_chunks++;
                    if (pool != CODE_POOL_STUBS && ps.empty_chunks > WARM_RESERVE_EMPTY_CHUNKS) {
                        pool_unmap_chunk_locked(ps, chunk);
                    }
                }
            }
        }
    }
    PyMutex_Unlock(&code_arena_mutex);
}


size_t
code_arena_reclaim_empty_chunks(bool release_reserve)
{
    size_t unmapped = 0;
    PyMutex_LockFlags(&code_arena_mutex, _Py_LOCK_DONT_DETACH);
    if (code_arena != nullptr) {
        size_t keep = release_reserve ? 0 : WARM_RESERVE_EMPTY_CHUNKS;
        for (int pool = 0; pool < CODE_POOL_COUNT; pool++) {
            if (pool == CODE_POOL_STUBS) {
                continue;
            }
            CodePoolState &ps = code_arena->pools[pool];
            if (ps.empty_chunks <= keep) {
                continue;
            }
            std::vector<CodeChunk *> to_unmap;
            for (const auto &kv : ps.chunks_by_base) {
                CodeChunk *c = kv.second;
                if (c->free_units == c->chunk_units && ps.empty_chunks - to_unmap.size() > keep) {
                    to_unmap.push_back(c);
                }
            }
            for (CodeChunk *c : to_unmap) {
                pool_unmap_chunk_locked(ps, c);
                unmapped++;
            }
        }
    }
    PyMutex_Unlock(&code_arena_mutex);
    return unmapped;
}


// === Diagnostics / stats ===


static PyObject *
py_code_arena_stats(PyObject *Py_UNUSED(module), PyObject *Py_UNUSED(args))
{
    size_t total_chunks = 0;
    size_t total_used = 0;
    size_t standalone_bytes = 0;
    size_t standalone_count = 0;
    size_t unit_bytes = static_cast<size_t>(os_page_size());
    int forced = -1;
    int map_jit = -1;

    struct PoolSnap {
        size_t chunks = 0;
        size_t empty_chunks = 0;
        size_t unmapped_chunks = 0;
        size_t used_bytes = 0;
        size_t free_bytes = 0;
        uint64_t allocs = 0;
        uint64_t frees = 0;
        uint64_t reuses = 0;
    };
    PoolSnap snaps[CODE_POOL_COUNT];

    PyMutex_LockFlags(&code_arena_mutex, _Py_LOCK_DONT_DETACH);
    forced = code_forced;
    map_jit = code_map_jit;
    if (forced == 1 || map_jit == 1) {
        unit_bytes = CODE_UNIT;
    }
    if (code_arena != nullptr) {
        standalone_bytes = code_arena->standalone_bytes;
        standalone_count = code_arena->standalone_count;
        for (int i = 0; i < CODE_POOL_COUNT; i++) {
            const CodePoolState &ps = code_arena->pools[i];
            snaps[i].chunks = ps.chunks_by_base.size();
            snaps[i].empty_chunks = ps.empty_chunks;
            snaps[i].unmapped_chunks = ps.unmapped_chunks;
            snaps[i].used_bytes = ps.used_bytes;
            size_t cap_bytes = snaps[i].chunks * CODE_CHUNK;
            snaps[i].free_bytes = cap_bytes >= ps.used_bytes ? (cap_bytes - ps.used_bytes) : 0;
            snaps[i].allocs = ps.alloc_count;
            snaps[i].frees = ps.free_count;
            snaps[i].reuses = ps.reuse_count;
            total_chunks += snaps[i].chunks;
            total_used += ps.used_bytes;
        }
    }
    PyMutex_Unlock(&code_arena_mutex);

    PyObject *pools_dict = PyDict_New();
    if (pools_dict == nullptr) {
        return nullptr;
    }
    for (int i = 0; i < CODE_POOL_COUNT; i++) {
        PyObject *pd = Py_BuildValue(
            "{s:n,s:n,s:n,s:n,s:n,s:K,s:K,s:K}",
            "chunks", static_cast<Py_ssize_t>(snaps[i].chunks),
            "empty_chunks", static_cast<Py_ssize_t>(snaps[i].empty_chunks),
            "unmapped_chunks", static_cast<Py_ssize_t>(snaps[i].unmapped_chunks),
            "used_bytes", static_cast<Py_ssize_t>(snaps[i].used_bytes),
            "free_bytes", static_cast<Py_ssize_t>(snaps[i].free_bytes),
            "allocs", static_cast<unsigned long long>(snaps[i].allocs),
            "frees", static_cast<unsigned long long>(snaps[i].frees),
            "reuses", static_cast<unsigned long long>(snaps[i].reuses)
        );
        if (pd == nullptr || PyDict_SetItemString(pools_dict, code_pool_name(i), pd) < 0) {
            Py_XDECREF(pd);
            Py_DECREF(pools_dict);
            return nullptr;
        }
        Py_DECREF(pd);
    }

    PyObject *reclaim_dict = reclaim_build_stats_dict(
        sync_core_barriers.load(std::memory_order_relaxed),
        poisoned_frees.load(std::memory_order_relaxed),
        poison_freed_code.load(std::memory_order_relaxed)
    );
    if (reclaim_dict == nullptr) {
        Py_DECREF(pools_dict);
        return nullptr;
    }

    PyObject *budget_dict = budget_build_stats_dict();
    if (budget_dict == nullptr) {
        Py_DECREF(reclaim_dict);
        Py_DECREF(pools_dict);
        return nullptr;
    }

    PyObject *res = Py_BuildValue(
        "{s:O,s:O,s:n,s:n,s:n,s:n,s:n,s:n,s:n,s:O,s:N,s:N,s:N}",
        "forced", forced < 0 ? Py_None : (forced ? Py_True : Py_False),
        "map_jit", map_jit < 0 ? Py_None : (map_jit ? Py_True : Py_False),
        "chunks", static_cast<Py_ssize_t>(total_chunks),
        "used_bytes", static_cast<Py_ssize_t>(total_used),
        "chunk_bytes", static_cast<Py_ssize_t>(CODE_CHUNK),
        "unit_bytes", static_cast<Py_ssize_t>(unit_bytes),
        "standalone_bytes", static_cast<Py_ssize_t>(standalone_bytes),
        "standalone_count", static_cast<Py_ssize_t>(standalone_count),
        "total_bytes", static_cast<Py_ssize_t>(total_used + standalone_bytes),
        "off", code_arena_off.load(std::memory_order_relaxed) ? Py_True : Py_False,
        "pools", pools_dict,
        "reclamation", reclaim_dict,
        "budget", budget_dict
    );
    return res;
}
RT_METHOD(
    code_arena_stats,
    py_code_arena_stats,
    METH_NOARGS,
    PyDoc_STR("Code arena, pool, reclamation, and budget statistics.")
);


static PyObject *
py_set_poison_freed_code(PyObject *Py_UNUSED(module), PyObject *arg)
{
    int val = PyObject_IsTrue(arg);
    if (val < 0) {
        return nullptr;
    }
    bool prev = code_arena_get_poison();
    code_arena_set_poison(val != 0);
    return PyBool_FromLong(prev ? 1 : 0);
}
RT_METHOD(
    set_poison_freed_code,
    py_set_poison_freed_code,
    METH_O,
    PyDoc_STR("Enable or disable trapping poison bytes (int3/brk #0) on freed CodeMemory slots; returns prior value.")
);


// === CodeMemory Python type ===


static PyObject *
code_memory_new(PyTypeObject *type, PyObject *args, PyObject *kwargs)
{
    static char *kwlist[] = {
        const_cast<char *>("size"),
        const_cast<char *>("pool"),
        nullptr,
    };
    unsigned long long requested_size = 0;
    PyObject *pool_obj = Py_None;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "K|O:CodeMemory", kwlist, &requested_size, &pool_obj)) {
        return nullptr;
    }
    if (requested_size == 0) {
        PyErr_SetString(PyExc_ValueError, "CodeMemory size must be positive");
        return nullptr;
    }
    int pool = parse_code_pool(pool_obj);
    if (pool < 0) {
        return nullptr;
    }

    size_t page_size = static_cast<size_t>(os_page_size());
    size_t size = static_cast<size_t>(requested_size);
    size_t map_size = (size + page_size - 1) & ~(page_size - 1);

    void *addr = nullptr;
    int in_arena = 0;
    int reused = 0;
    int is_map_jit = 0;
    uintptr_t chunk_base = 0;
    if (map_size <= CODE_CHUNK && CODE_CHUNK % page_size == 0) {
        size_t rounded = 0;
        addr = code_arena_alloc(size, page_size, pool, &rounded, &reused, &is_map_jit, &chunk_base);
        if (addr != nullptr) {
            in_arena = 1;
            map_size = rounded;
            if (!code_forced && !is_map_jit && mprotect(addr, map_size, PROT_READ | PROT_WRITE) != 0) {
                code_arena_free(addr, map_size, pool);
                return PyErr_SetFromErrno(PyExc_OSError);
            }
        }
    }
    if (addr == nullptr) {
#if RT_CODE_MAP_JIT
        if (code_map_jit == 1) {
            addr = mmap(
                nullptr,
                map_size,
                PROT_READ | PROT_WRITE | PROT_EXEC,
                MAP_PRIVATE | MAP_ANONYMOUS | MAP_JIT,
                -1,
                0
            );
            if (addr != MAP_FAILED) {
                is_map_jit = 1;
            }
            else {
                addr = nullptr;
            }
        }
#endif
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
        PyMutex_LockFlags(&code_arena_mutex, _Py_LOCK_DONT_DETACH);
        if (code_arena == nullptr) {
            code_arena = new CodeArenaState();
        }
        code_arena->standalone_bytes += map_size;
        code_arena->standalone_count++;
        PyMutex_Unlock(&code_arena_mutex);
    }

    CodeMemory *self = reinterpret_cast<CodeMemory *>(type->tp_alloc(type, 0));
    if (self == nullptr) {
        if (in_arena) {
            if (!code_forced && !is_map_jit) {
                (void)mprotect(addr, map_size, PROT_READ | PROT_EXEC);
            }
            code_arena_free(addr, map_size, pool);
        }
        else {
            PyMutex_LockFlags(&code_arena_mutex, _Py_LOCK_DONT_DETACH);
            if (code_arena != nullptr) {
                code_arena->standalone_bytes -= map_size;
                code_arena->standalone_count--;
            }
            PyMutex_Unlock(&code_arena_mutex);
            munmap(addr, map_size);
        }
        return nullptr;
    }

    self->addr = addr;
    self->size = size;
    self->map_size = map_size;
    self->executable = 0;
    self->in_arena = in_arena;
    self->pool = pool;
    self->reused = reused;
    self->is_map_jit = is_map_jit;
    self->chunk_base = chunk_base;
    return reinterpret_cast<PyObject *>(self);
}


static void
code_memory_dealloc(PyObject *obj)
{
    CodeMemory *self = reinterpret_cast<CodeMemory *>(obj);
    if (self->addr != nullptr) {
        if (self->in_arena) {
            if (self->executable && poison_freed_code.load(std::memory_order_relaxed)) {
                poison_code_range(self->addr, self->map_size, self->is_map_jit != 0, code_forced == 1);
            }
            else if (!code_forced && !self->is_map_jit) {
                (void)mprotect(self->addr, self->map_size, PROT_READ | PROT_EXEC);
            }
            code_arena_free(self->addr, self->map_size, self->pool);
        }
        else {
            PyMutex_LockFlags(&code_arena_mutex, _Py_LOCK_DONT_DETACH);
            if (code_arena != nullptr) {
                code_arena->standalone_bytes -= self->map_size;
                code_arena->standalone_count--;
            }
            PyMutex_Unlock(&code_arena_mutex);
            munmap(self->addr, self->map_size);
        }
        self->addr = nullptr;
    }

    Py_TYPE(obj)->tp_free(obj);
}


static PyObject *
code_memory_write(PyObject *obj, PyObject *args)
{
    CodeMemory *self = reinterpret_cast<CodeMemory *>(obj);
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
        data.len < 0 ||
        static_cast<size_t>(offset) > self->size ||
        static_cast<size_t>(data.len) > self->size - static_cast<size_t>(offset)
    ) {
        PyBuffer_Release(&data);
        PyErr_SetString(PyExc_ValueError, "write exceeds CodeMemory bounds");
        return nullptr;
    }
    if (data.len == 0) {
        PyBuffer_Release(&data);
        Py_RETURN_NONE;
    }

    if (self->is_map_jit) {
        jit_write_protect(0);
        memcpy(static_cast<char *>(self->addr) + offset, data.buf, static_cast<size_t>(data.len));
        jit_write_protect(1);
        PyBuffer_Release(&data);
        Py_RETURN_NONE;
    }

    if (self->in_arena && code_forced == 1) {
        char *dest = static_cast<char *>(self->addr) + offset;
        if (code_forced_write(dest, data.buf, static_cast<size_t>(data.len))) {
            PyBuffer_Release(&data);
            Py_RETURN_NONE;
        }
        code_arena_off.store(1, std::memory_order_relaxed);
        size_t page_size = static_cast<size_t>(os_page_size());
        size_t own_size = (self->size + page_size - 1) & ~(page_size - 1);
        void *own = mmap(nullptr, own_size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (own == MAP_FAILED) {
            PyBuffer_Release(&data);
            return PyErr_SetFromErrno(PyExc_OSError);
        }
        memcpy(own, self->addr, self->size);
        code_arena_free(self->addr, self->map_size, self->pool);
        self->addr = own;
        self->map_size = own_size;
        self->in_arena = 0;
        self->reused = 0;
        self->chunk_base = 0;
        PyMutex_LockFlags(&code_arena_mutex, _Py_LOCK_DONT_DETACH);
        if (code_arena == nullptr) {
            code_arena = new CodeArenaState();
        }
        code_arena->standalone_bytes += own_size;
        code_arena->standalone_count++;
        PyMutex_Unlock(&code_arena_mutex);
    }
    memcpy(static_cast<char *>(self->addr) + offset, data.buf, static_cast<size_t>(data.len));
    PyBuffer_Release(&data);
    Py_RETURN_NONE;
}


static PyObject *
code_memory_make_executable(PyObject *obj, PyObject *Py_UNUSED(args))
{
    CodeMemory *self = reinterpret_cast<CodeMemory *>(obj);
    if (!self->executable) {
        if (!(self->in_arena && code_forced == 1) && !self->is_map_jit &&
                mprotect(self->addr, self->map_size, PROT_READ | PROT_EXEC) != 0) {
            return PyErr_SetFromErrno(PyExc_OSError);
        }
        if (flush_icache(self->addr, self->size) < 0) {
            return nullptr;
        }
        if (self->reused) {
            code_arena_sync_core();
        }
        self->executable = 1;
    }

    Py_RETURN_NONE;
}


static PyObject *
code_memory_get_addr(PyObject *obj, void *Py_UNUSED(closure))
{
    CodeMemory *self = reinterpret_cast<CodeMemory *>(obj);
    return PyLong_FromUnsignedLongLong(
        static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(self->addr))
    );
}


static PyObject *
code_memory_get_size(PyObject *obj, void *Py_UNUSED(closure))
{
    CodeMemory *self = reinterpret_cast<CodeMemory *>(obj);
    return PyLong_FromSize_t(self->size);
}


static PyObject *
code_memory_get_map_size(PyObject *obj, void *Py_UNUSED(closure))
{
    CodeMemory *self = reinterpret_cast<CodeMemory *>(obj);
    return PyLong_FromSize_t(self->map_size);
}


static PyObject *
code_memory_get_executable(PyObject *obj, void *Py_UNUSED(closure))
{
    CodeMemory *self = reinterpret_cast<CodeMemory *>(obj);
    if (self->executable) {
        Py_RETURN_TRUE;
    }

    Py_RETURN_FALSE;
}


static PyObject *
code_memory_get_pool(PyObject *obj, void *Py_UNUSED(closure))
{
    CodeMemory *self = reinterpret_cast<CodeMemory *>(obj);
    return PyUnicode_FromString(code_pool_name(self->pool));
}


static PyObject *
code_memory_get_chunk_base(PyObject *obj, void *Py_UNUSED(closure))
{
    CodeMemory *self = reinterpret_cast<CodeMemory *>(obj);
    return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(self->chunk_base));
}


static PyMethodDef code_memory_methods[] = {
    {
        "write",
        code_memory_write,
        METH_VARARGS,
        PyDoc_STR("Write bytes into this code-memory allocation."),
    },
    {
        "make_executable",
        code_memory_make_executable,
        METH_NOARGS,
        PyDoc_STR("Protect this code-memory allocation as executable."),
    },
    {nullptr, nullptr, 0, nullptr},
};


static PyGetSetDef code_memory_getsets[] = {
    {
        const_cast<char *>("addr"),
        code_memory_get_addr,
        nullptr,
        const_cast<char *>("Base address as an integer."),
        nullptr,
    },
    {
        const_cast<char *>("size"),
        code_memory_get_size,
        nullptr,
        const_cast<char *>("Requested allocation size."),
        nullptr,
    },
    {
        const_cast<char *>("map_size"),
        code_memory_get_map_size,
        nullptr,
        const_cast<char *>("Rounded allocation size in the code arena or OS mapping."),
        nullptr,
    },
    {
        const_cast<char *>("executable"),
        code_memory_get_executable,
        nullptr,
        const_cast<char *>("Whether the allocation has been made executable."),
        nullptr,
    },
    {
        const_cast<char *>("pool"),
        code_memory_get_pool,
        nullptr,
        const_cast<char *>("Code pool name ('stubs', 'transient', or 'optimized')."),
        nullptr,
    },
    {
        const_cast<char *>("chunk_base"),
        code_memory_get_chunk_base,
        nullptr,
        const_cast<char *>("Base address of the owning arena chunk, or 0 for standalone mappings."),
        nullptr,
    },
    {nullptr, nullptr, nullptr, nullptr, nullptr},
};


static PyType_Slot code_memory_slots[] = {
    {
        .slot = Py_tp_new,
        .pfunc = reinterpret_cast<void *>(code_memory_new),
    },
    {
        .slot = Py_tp_dealloc,
        .pfunc = reinterpret_cast<void *>(code_memory_dealloc),
    },
    {
        .slot = Py_tp_methods,
        .pfunc = code_memory_methods,
    },
    {
        .slot = Py_tp_getset,
        .pfunc = code_memory_getsets,
    },
    {
        .slot = 0,
        .pfunc = nullptr,
    },
};


PyType_Spec code_memory_spec = {
    .name = "paal._rt.CodeMemory",
    .basicsize = sizeof(CodeMemory),
    .itemsize = 0,
    .flags = Py_TPFLAGS_DEFAULT,
    .slots = code_memory_slots,
};


}  // namespace rt
