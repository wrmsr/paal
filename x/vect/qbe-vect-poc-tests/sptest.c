/* safepoint variants: vectorized vs reference, with the poll firing
 * every time and a safepoint() that trashes all caller-saved state */
#include <stdio.h>
#include <string.h>
extern int breaker; extern long polls;
typedef void fma_fn(double*, double*, double*, long, double);
typedef long sum_fn(long*, long*, long);
#define V(n) fma_fn fma_##n, fma_##n##_ref; sum_fn sum_##n, sum_##n##_ref;
V(plain) V(poll64) V(strip64) V(strip4096)
enum { N = 9000 };
static double a[N], b[N], c1[N], c2[N];
static long la[N], lb[N];
int main(void) {
	int fails = 0, runs = 0;
	for (int i = 0; i < N; i++) { a[i] = i * 0.25; b[i] = 1.0 + i * 1e-3; la[i] = i * 2654435761u; lb[i] = ~(long)i * 77; }
	fma_fn *ff[] = { fma_plain, fma_poll64, fma_strip64, fma_strip4096 };
	sum_fn *sf[] = { sum_plain, sum_poll64, sum_strip64, sum_strip4096 };
	long tot = 0;
	for (long n = 1; n <= N; n += (n < 300 ? 1 : 397)) {
		memset(c2, 0, sizeof c2);
		fma_plain_ref(a, b, c2, n, 0.5);
		long want = sum_plain_ref(la, lb, n);
		for (int k = 0; k < 4; k++) {
			memset(c1, 0, sizeof c1);
			polls = 0;
			ff[k](a, b, c1, n, 0.5);
			tot += polls;
			runs++; if (memcmp(c1, c2, sizeof c1)) { fails++; printf("MISMATCH fma variant %d n=%ld\n", k, n); }
			runs++; if (sf[k](la, lb, n) != want) { fails++; printf("MISMATCH sum variant %d n=%ld\n", k, n); }
		}
	}
	printf("%d runs, %d mismatches, %ld safepoints taken\n", runs, fails, tot);
	return fails != 0;
}
