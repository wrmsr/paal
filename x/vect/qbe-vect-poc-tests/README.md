# QBE loop-vectorizer PoC: tests and benchmarks

Apply `qbe-vect-poc.patch` to QBE at commit e786f06 ("rv64: use pc-relative
addressing for globals", June 2026), run `make`, unpack this directory inside
the QBE tree (or set `QBE=/path/to/qbe`).

New qbe flags: `-n` disables the vectorizer, `-r` lets it reassociate
floating-point reductions, `-dV` prints each loop's verdict and the IL
after the pass.

| script | what it does |
|---|---|
| `run.sh` | amd64: every function in `t2.ssa` built twice (vectorized and `-n`), run on identical memory images over many trip counts and array-overlap patterns, results compared bit for bit |
| `run_a64.sh` | the same on arm64: assembled with `zig cc`, executed in the Unicorn CPU emulator |
| `sptest.sh` | the safepoint schemes of `bench.ssa` with the poll firing every time and a `safepoint()` that destroys all caller-saved registers |
| `bench.sh` | amd64 timings: no safepoint, naive poll every 64 iterations, strip-mined with chunks of 64 and 4096 |

`bench.ssa` holds the same two loop bodies under the four safepoint schemes;
it is the file to read to see what the frontend would emit.
