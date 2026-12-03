#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

int breaker;                 /* the "eval breaker" flag the poll reads */
long polls;
void safepoint(void) { polls++; }

typedef void fma_fn(double*, double*, double*, long, double);
typedef long sum_fn(long*, long*, long);
#define V(n) fma_fn fma_##n, fma_##n##_ref; sum_fn sum_##n, sum_##n##_ref;
V(plain) V(poll64) V(strip64) V(strip4096)

static double now(void) {
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return ts.tv_sec + ts.tv_nsec * 1e-9;
}

enum { N = NELEM, TRIALS = 5 };
static double a[N], b[N], c[N];
static long la[N], lb[N];
static volatile long sink;

static double tfma(fma_fn *f, long reps) {
	double best = 1e9;
	for (int t = 0; t < TRIALS; t++) {
		double t0 = now();
		for (long r = 0; r < reps; r++)
			f(a, b, c, N, 0.5);
		double dt = now() - t0;
		if (dt < best) best = dt;
	}
	return best * 1e9 / ((double)reps * N);
}
static double tsum(sum_fn *f, long reps) {
	double best = 1e9;
	for (int t = 0; t < TRIALS; t++) {
		double t0 = now();
		for (long r = 0; r < reps; r++)
			sink += f(la, lb, N);
		double dt = now() - t0;
		if (dt < best) best = dt;
	}
	return best * 1e9 / ((double)reps * N);
}

int main(void) {
	for (int i = 0; i < N; i++) { a[i] = i * 0.25; b[i] = 1.0 + i * 1e-3; la[i] = i * 2654435761u; lb[i] = ~(long)i; }
	long reps = 400000000L / N / 8;
	if (reps < 3) reps = 3;
	printf("n = %d elements, ns per element (best of 30)\n", N);
	printf("%-28s %8s %8s %8s\n", "loop", "scalar", "vector", "speedup");
/* interleave the two builds and keep the best of 6x5 trials each,
 * the machine is shared and noisy */
#define ROW(kind, name, label) do { \
		double s = 1e9, v = 1e9, x; \
		for (int q = 0; q < 6; q++) { \
			x = t##kind(kind##_##name##_ref, reps); if (x < s) s = x; \
			x = t##kind(kind##_##name, reps); if (x < v) v = x; \
		} \
		printf("%-28s %8.3f %8.3f %7.2fx\n", label, s, v, s / v); } while (0)
	ROW(fma, plain,     "fma  no safepoint");
	ROW(fma, poll64,    "fma  poll every 64 (naive)");
	ROW(fma, strip64,   "fma  strip-mined, 64");
	ROW(fma, strip4096, "fma  strip-mined, 4096");
	ROW(sum, plain,     "sum  no safepoint");
	ROW(sum, poll64,    "sum  poll every 64 (naive)");
	ROW(sum, strip64,   "sum  strip-mined, 64");
	ROW(sum, strip4096, "sum  strip-mined, 4096");
	/* results must agree */
	long r0 = sum_plain_ref(la, lb, N);
	int ok = r0 == sum_plain(la, lb, N) && r0 == sum_poll64(la, lb, N)
		&& r0 == sum_strip64(la, lb, N) && r0 == sum_strip4096(la, lb, N)
		&& r0 == sum_strip64_ref(la, lb, N);
	static double c2[N];
	fma_plain_ref(a, b, c2, N, 0.5);
	fma_strip4096(a, b, c, N, 0.5);
	ok = ok && !memcmp(c, c2, sizeof c);
	fma_strip64(a, b, c, N, 0.5);
	ok = ok && !memcmp(c, c2, sizeof c);
	printf("results agree: %s\n", ok ? "yes" : "NO");
	/* and the poll still fires when asked to */
	breaker = 1; polls = 0;
	fma_strip4096(a, b, c, N, 0.5);
	long p1 = polls; polls = 0;
	fma_poll64(a, b, c, N, 0.5);
	printf("polls taken with breaker set: strip4096=%ld poll64=%ld\n", p1, polls);
	return !ok;
}
