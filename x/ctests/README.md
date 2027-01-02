# `x.ctests` — External C11 Compiler Conformance Test Suite Runners

Runners, validators, and documented per-suite filters for the four permissively-licensed C test suites submoduled
under `ref/ctests/`:

| Suite | Submodule | License | Validation | Default Scope |
| --- | --- | --- | --- | --- |
| `wacc` | `ref/ctests/wacc` | MIT | Exit code, exact `stdout`, empty `stderr`, mixed-compiler ABI swaps, ch20 callee-saved wrapper | Chapters 1–20 positive tests (925 runs on x86-64; 54 asm cases skipped on arm64) |
| `chambers` | `ref/ctests/chambers` | Permissive (no attribution required) | Exit code `0` | Positive `execute/`, `bugs/`, `cpp/` (73 runs) |
| `lacc` | `ref/ctests/mir` (`c-tests/lacc`) | MIT | Exit code vs `.c.expectrc` (default `0`) | 215 runs (10 filtered on `amd64-linux`: 7 16B `long double`, 1 trigraph, 2 invalid C11/UB) |
| `cendol` | `ref/ctests/cendol` | MIT | `standard/` (`run_success` / `compile_success`) + `pp/` (token-normalized `.expected` / `fail`) | 128 C11 runs (6 filtered: 4 VLA, 1 `_Complex`, 1 invalid C11 `_Generic`; all 37 `pp/` pass) |

## Usage

Initialize submodules if needed:

```bash
git submodule update --init ref/ctests/wacc ref/ctests/chambers ref/ctests/mir ref/ctests/cendol
```

Run all four suites in parallel (default `-O1`, in-process `CompilerDriver` per worker):

```bash
./python -m x.ctests
./python -m x.ctests --opt-level 0
```

Run one or more specific suites (either via the unified CLI or each suite's standalone runner):

```bash
./python -m x.ctests wacc lacc
./python -m x.ctests.suites.wacc
./python -m x.ctests.suites.chambers
./python -m x.ctests.suites.lacc
./python -m x.ctests.suites.cendol
```

Common options:

```bash
# Substring filter & verbose output
./python -m x.ctests wacc -k distinct_local_and_extern -v

# Match original chapters 1-18 subset for wacc
./python -m x.ctests wacc --wacc-chapters 1-18

# Include cases skipped for documented paal.tools.c gaps (VLAs, _Complex, 16B long double, trigraphs)
./python -m x.ctests --include-known-gaps

# Baseline against host cc (-std=c11)
./python -m x.ctests --cc-only

# List discovered cases and skip reasons without running
./python -m x.ctests --list

# Reuse an existing PlatformBundle JSON/zip and write a JSON summary
./python -m x.ctests --bundle host.json --json results.json
```
