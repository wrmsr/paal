/*
 * Async-signal-safe ITIMER_PROF SIGPROF (pc, caller_pc) sampler for profiling
 * JIT-compiled code alongside native CPython / C-extension symbols.
 *
 * Used by x/pyperfprof.py (which compiles and caches this shared library on
 * demand). Build manually with:
 *
 *   Linux:  cc -O2 -shared -fPIC -o ipsampler.so x/ipsampler.c -lpthread
 *   macOS:  cc -O2 -shared -fPIC -o ipsampler.dylib x/ipsampler.c
 */

#if defined(__linux__) && !defined(_GNU_SOURCE)
#define _GNU_SOURCE
#endif

#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <string.h>
#include <sys/time.h>
#include <ucontext.h>

#define MAX_SAMPLES 2000000

typedef struct {
    uint64_t rip;
    uint64_t caller;
} Sample;

static Sample g_samples[MAX_SAMPLES];
static volatile uint64_t g_count = 0;
static volatile uint64_t g_total = 0;
static volatile int g_active = 0;
static uintptr_t g_stack_lo = 0;
static uintptr_t g_stack_hi = 0;
static struct sigaction g_prev_sa;

static void handler(int sig, siginfo_t *info, void *uctx) {
    (void)info;
    if (!g_active) {
        return;
    }

    /* Filter to the sampled thread via its stack bounds (100% async-signal-safe). */
    uintptr_t cur_sp = (uintptr_t)&sig;
    if (g_stack_lo && (cur_sp < g_stack_lo || cur_sp >= g_stack_hi)) {
        return;
    }

    ucontext_t *uc = (ucontext_t *)uctx;
    uint64_t pc = 0;
    uint64_t fp = 0;

#if defined(__linux__) && defined(__x86_64__)
    pc = (uint64_t)uc->uc_mcontext.gregs[REG_RIP];
    fp = (uint64_t)uc->uc_mcontext.gregs[REG_RBP];
#elif defined(__linux__) && defined(__aarch64__)
    pc = (uint64_t)uc->uc_mcontext.pc;
    fp = (uint64_t)uc->uc_mcontext.regs[29];
#elif defined(__APPLE__) && defined(__aarch64__)
    pc = (uint64_t)uc->uc_mcontext->__ss.__pc;
    fp = (uint64_t)uc->uc_mcontext->__ss.__fp;
#elif defined(__APPLE__) && defined(__x86_64__)
    pc = (uint64_t)uc->uc_mcontext->__ss.__rip;
    fp = (uint64_t)uc->uc_mcontext->__ss.__rbp;
#endif

    uint64_t caller = 0;
    if (g_stack_lo && (fp & 7) == 0 && fp >= g_stack_lo && fp + 16 <= g_stack_hi) {
        caller = *(const uint64_t *)(uintptr_t)(fp + 8);
    }

    uint64_t tot = __atomic_fetch_add(&g_total, 1, __ATOMIC_RELAXED);
    if (tot < MAX_SAMPLES) {
        g_samples[tot].rip = pc;
        g_samples[tot].caller = caller;
        __atomic_store_n(&g_count, tot + 1, __ATOMIC_RELAXED);
    }
}

void sampler_start(int period_us) {
    g_stack_lo = 0;
    g_stack_hi = 0;

#if defined(__APPLE__)
    pthread_t self = pthread_self();
    void *hi = pthread_get_stackaddr_np(self);
    size_t sz = pthread_get_stacksize_np(self);
    if (hi != NULL && sz > 0) {
        g_stack_hi = (uintptr_t)hi;
        g_stack_lo = g_stack_hi - sz;
    }
#elif defined(__linux__)
    pthread_attr_t attr;
    if (pthread_getattr_np(pthread_self(), &attr) == 0) {
        void *addr = NULL;
        size_t sz = 0;
        if (pthread_attr_getstack(&attr, &addr, &sz) == 0 && addr != NULL && sz > 0) {
            g_stack_lo = (uintptr_t)addr;
            g_stack_hi = g_stack_lo + sz;
        }
        pthread_attr_destroy(&attr);
    }
#endif

    g_count = 0;
    g_total = 0;
    __atomic_store_n(&g_active, 1, __ATOMIC_RELEASE);

    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_sigaction = handler;
    sa.sa_flags = SA_SIGINFO | SA_RESTART;
    sigemptyset(&sa.sa_mask);
    sigaction(SIGPROF, &sa, &g_prev_sa);

    struct itimerval it;
    it.it_interval.tv_sec = period_us / 1000000;
    it.it_interval.tv_usec = period_us % 1000000;
    it.it_value = it.it_interval;
    setitimer(ITIMER_PROF, &it, NULL);
}

void sampler_stop(void) {
    struct itimerval it;
    memset(&it, 0, sizeof(it));
    setitimer(ITIMER_PROF, &it, NULL);
    __atomic_store_n(&g_active, 0, __ATOMIC_RELEASE);
    sigaction(SIGPROF, &g_prev_sa, NULL);
}

uint64_t sampler_count(void) {
    return __atomic_load_n(&g_count, __ATOMIC_ACQUIRE);
}

uint64_t sampler_total(void) {
    return __atomic_load_n(&g_total, __ATOMIC_ACQUIRE);
}

const Sample *sampler_data(void) {
    return g_samples;
}
