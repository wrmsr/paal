#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

#define DECL(n) \
	void fma##n(double*, double*, double*, long, double); \
	long xorsum##n(long*, long*, long); \
	void axpy##n(double*, double*, long, long, double); \
	void imix##n(long*, long*, long*, long, long, long); \
	double dot##n(double*, double*, long); \
	void bump##n(long*, long*, long); \
	void press##n(double*, double*, long, double, double, double, double, double, double, double, double); \
	void imul##n(long*, long*, long); \
	long press2##n(long*, long);
DECL()
DECL(_ref)

enum { N = 80, PAD = 16, SZ = N + 2*PAD };
static uint64_t rs = 88172645463325252ull;
static uint64_t rnd(void) { rs ^= rs << 13; rs ^= rs >> 7; rs ^= rs << 17; return rs; }
static int fails, runs;

/* two identical memory images; run the vectorized function on one
 * and the reference on the other, with identical (possibly
 * overlapping) pointers into each, then compare everything */
static union { double d[3*SZ]; long l[3*SZ]; } m1, m2, m0;

static void fill(int isd) {
	for (int i = 0; i < 3*SZ; i++) {
		if (isd) m0.d[i] = (double)(int64_t)(rnd() % 2001 - 1000) / 8.0 + 1.5;
		else m0.l[i] = rnd();
	}
	m1 = m0; m2 = m0;
}
static void check(const char *what, long n, long oa, long ob, long oc) {
	runs++;
	if (memcmp(&m1, &m2, sizeof m1)) {
		fails++;
		if (fails < 20)
			printf("MISMATCH %s n=%ld offsets a=%ld b=%ld c=%ld\n", what, n, oa, ob, oc);
	}
}

int main(void) {
	/* offsets (in elements) of the three "arrays" inside the image:
	 * disjoint, identical, and overlapping at various distances */
	static const long offs[][3] = {
		{0, SZ, 2*SZ},      /* disjoint */
		{0, 0, 2*SZ},       /* a == b */
		{0, SZ, 0},         /* c == a (in place) */
		{0, SZ, 1},         /* c one element after a: loop-carried dependence */
		{1, SZ, 0},         /* c one element before a */
		{0, 2, 1}, {2, 0, 1}, {0, 3, 5}, {5, 3, 0}, {0, 1, 2}, {2, 1, 0},
		{0, 0, 0},
	};
	for (unsigned o = 0; o < sizeof offs / sizeof offs[0]; o++)
	for (long n = 1; n <= N - 8; n++) {
		long oa = PAD + offs[o][0], ob = PAD + offs[o][1], oc = PAD + offs[o][2];
		double k = 0.75;

		fill(1);
		fma(m1.d+oa, m1.d+ob, m1.d+oc, n, k);
		fma_ref(m2.d+oa, m2.d+ob, m2.d+oc, n, k);
		check("fma", n, oa, ob, oc);

		fill(0);
		long r1 = xorsum(m1.l+oa, m1.l+ob, n), r2 = xorsum_ref(m2.l+oa, m2.l+ob, n);
		runs++;
		if (r1 != r2) { fails++; printf("MISMATCH xorsum n=%ld %ld != %ld\n", n, r1, r2); }

		fill(1);
		for (long lo = 0; lo < 3 && lo < n; lo++) {
			axpy(m1.d+oa, m1.d+oc, lo, n, k);
			axpy_ref(m2.d+oa, m2.d+oc, lo, n, k);
			check("axpy", n, oa, lo, oc);
		}

		fill(0);
		imix(m1.l+oa, m1.l+ob, m1.l+oc, n, 12345, 0x0f0f0f0f0f0f0f0fL);
		imix_ref(m2.l+oa, m2.l+ob, m2.l+oc, n, 12345, 0x0f0f0f0f0f0f0f0fL);
		check("imix", n, oa, ob, oc);

		fill(0);
		bump(m1.l+oa, m1.l+oc, n);
		bump_ref(m2.l+oa, m2.l+oc, n);
		check("bump", n, oa, 0, oc);

		fill(1);
		press(m1.d+oa, m1.d+oc, n, 1.25, -2.5, 3.0, 0.5, 1.5, -0.75, 2.0, 9.0);
		press_ref(m2.d+oa, m2.d+oc, n, 1.25, -2.5, 3.0, 0.5, 1.5, -0.75, 2.0, 9.0);
		check("press", n, oa, 0, oc);

		fill(0);
		imul(m1.l+oa, m1.l+oc, n);
		imul_ref(m2.l+oa, m2.l+oc, n);
		check("imul", n, oa, 0, oc);

		fill(0);
		if (n <= 24) {
			long p1 = press2(m1.l+oa, n), p2 = press2_ref(m2.l+oa, n);
			runs++;
			if (p1 != p2) { fails++; printf("MISMATCH press2 n=%ld\n", n); }
		}

		fill(1);
		double d1 = dot(m1.d+oa, m1.d+ob, n), d2 = dot_ref(m2.d+oa, m2.d+ob, n);
		runs++;
#ifdef FAST
		double e = d1 - d2; if (e < 0) e = -e;
		double mag = d2 < 0 ? -d2 : d2;
		if (e > 1e-9 * (mag + 1)) { fails++; printf("MISMATCH dot n=%ld %.17g != %.17g\n", n, d1, d2); }
#else
		if (memcmp(&d1, &d2, 8)) { fails++; printf("MISMATCH dot n=%ld %.17g != %.17g\n", n, d1, d2); }
#endif
	}
	printf("%d runs, %d mismatches\n", runs, fails);
	return fails != 0;
}
