# paal

`paal` (**p**ython **a**daptive **a**ssembly **l**ayer) is a near-pure-Python JIT compiler for **unmodified CPython
functions**, aimed at ordinary, well-factored, object-oriented "glue" / application code (runtime profiling, speculative
specialization, deep inlining, escape analysis, and deoptimization back to the interpreter) rather than numeric/vector
kernels. It is zero-dependency: the compiler, SSA optimizer, low-level intrinsic compiler, QBE backend, assembler, and
introspection tools are all in-house pure Python, backed by a compact C++20 runtime extension (`paal/_rt`).

## Target Platform & CPython Pin

- **CPython:** Free-threaded **3.15.3t** (`--disable-gil`) only — pinned to a single patch release and bumped
  deliberately. `PAAL_PY_VERSION` in `paal/_rt/python.hh` is the source of truth, verified at build time, module load
  time, and by `paal/tests/test_pin.py`.
- **Architectures & OS:** `amd64` (x86-64) and `arm64` (AArch64) on Linux and macOS (Darwin).

## Quick Start

### Building `paal/_rt`

```bash
make build
# or directly:
.venv/bin/python setup.py build_ext --inplace
```

### Running Python Under `paal` (`python -m paal`)

`paal` provides a `runpy`-style CLI relauncher supporting scripts, `-m module`, and `-c "code"`, forwarding all trailing
arguments untouched to the target:

```bash
# Run a script with the default HIR engine
./python -m paal path/to/script.py --script-arg 1

# Run a module or command string
./python -m paal -m mypkg.server --port 8080
./python -m paal -c "print(sum(range(1000)))"

# Engine and entry-mode options
./python -m paal --hir --hookless path/to/script.py   # hookless vectorcall + sys.monitoring mode (HIR only)
./python -m paal --rote path/to/script.py             # template-style rote engine
./python -m paal --threshold 5 --compile-workers 2 path/to/script.py
```

### Programmatic API

```python
import paal

paal.install()                      # default engine ('hir')
# paal.install(engine='hir', hookless=True)
# paal.install(engine='rote')

# ... run application code ...

paal.shutdown()
```

### Static HTML Inspector (`paal.viz`)

`paal.viz` is strictly opt-in (never imported eagerly by `paal`) and renders self-contained, zero-dependency HTML
reports of compiled HIR/MIR/disassembly and trace events:

```bash
./python -m paal.viz --demo -o report.html
```

## Architecture & Repository Layout

Everything lives under the `paal/` package:

- **`paal/hir/`** — The primary optimizing JIT engine (default). Lifts CPython 3.15 bytecode into a typed SSA graph with
  deopt frame states (`ir/`, `lifting/`), runs optimization passes (inlining, escape analysis / `VirtualRecord` &
  virtual container elimination, guard/refcount/box elimination, PICs, coroutine/generator specialization, `passes/`),
  profiles via tiered instrumentation (`profiling/`, `runtime/`), and lowers to MIR (`lowering/`). -
  **`paal/hir/vault/`** — Opt-in persistent disk code cache (relocatable native artifacts, validation records, and
  profiles; off by default and never imported eagerly).
- **`paal/llpy/`** — Low-level pure-Python AST → MIR intrinsic compiler and immortal native stub library (~269 stubs).
  Compiles type-checked Python functions into shared `CodeMemory` stubs or inline MIR directly, progressively shrinking
  C++ helper code in `paal/_rt/`.
- **`paal/mir/`** — Target-independent MIR builder, nodes, peephole passes, text/worker stage, and backend driver
  (`backend.py`). Feeds structured records directly into `paal/qbe`'s builder and emits machine code straight through
  `paal/asm`'s direct emitters in-process (zero text round-trip on the normal path, while preserving byte-identical
  IL/asm text rendering and parsing for diagnostics, golden tests, and worker processes).
- **`paal/qbe/`** — Pure-Python port of the QBE SSA compiler backend (instruction selection, register allocation, ABI
  lowering for `amd64` and `arm64`).
- **`paal/asm/`** — Pure-Python `amd64`/`arm64` assembly toolbox: direct machine-code emission, disassembly, asm text
  parsing/rendering, and ELF/Mach-O object support.
- **`paal/rote/`** — Independent template-style baseline engine that unrolls CPython's specializing interpreter caches
  directly (zero imports of `paal/hir`).
- **`paal/cpy/`, `paal/bytecode/`, `paal/opinfo/`, `paal/pyops/`, `paal/sites/`** — CPython 3.15.3t ABI layout
  definitions, bytecode decoding, extracted opcode/specialization metadata, and site-planning utilities shared across
  engines.
- **`paal/viz/`** — Opt-in JIT introspection, event tracer, and static HTML report generator (`viz.html` / `viz.css` /
  `viz.mjs`).
- **`paal/_rt/`** — Modular C++20 runtime extension compiled into a single `paal._rt` shared library (`setup.py` /
  `CMakeLists.txt`):
  - `rt.cc` / `rt.hh` — Module lifecycle, session install/uninstall, code-state & compile-queue Python API, diagnostics.
  - `codestate.{hh,cc}` — Per-code `co_extra` state, runtime lock, fast-entry list, compile/tier-up queues,
    single-threaded fast-path head.
  - `eval.{hh,cc}` — PEP 523 eval-frame hook, hookless vectorcall & `sys.monitoring` entry, monitoring checks, deopt
    handoff.
  - `calls.{hh,cc}` — Direct native call dispatch, callable-instance `__call__` probe, fused `ctor(map(...))`, direct
    generator creation/resume.
  - `hir_frames.cc` & `virtpool.{hh,cc}` — Lazy spliced-callee frame materialization, frameless deopt stack, per-thread
    virtual dict/tuple scratch pool.
  - `layout.{hh,cc}` & `plans.{hh,cc}` — `offsetof`/`sizeof` CPython ABI layout tables and compile-time
    attribute/method/slot/store/constructor planners.
  - `watches.{hh,cc}` & `noted_types.{hh,cc}` — Dict/type/function watchers, dependency invalidation blocks, ABC/SGA
    caches, weak-referenced noted-type feedback registry.
  - `helpers.{hh,cc}`, `codememory.{hh,cc}`, `raii.hh`, `python.hh` — Remaining C helper table, 2 MB huge-page-aligned
    executable code arena, C++20 RAII guards, and CPython pin header.

### Reference Submodules (`ref/`)

- `ref/cpython` (`v3.15.3`) — Pinned CPython source reference and input to `paal/pyops` / `make gen-opinfo`.
- `ref/qbe` — Original C QBE source that `paal/qbe` was ported from.
- `ref/pyperformance` — Standard Python benchmark suite for comparative performance measurement.

## Testing & Development

```bash
# Lint and static type checks (flake8, ruff, mypy)
make check

# Run the main JIT test suites (skipping the qbe/asm backend test suites)
./python -m pytest --skip-backends -n 32

# Run the full test suite (including qbe and asm backends)
./python -m pytest -n 32

# Run core tests in hookless vectorcall mode
./python -m pytest --hookless -n 16 paal/tests

# Differential soak against CPython's own stdlib test suite
./python -m paal.tools.soak
```

## Documentation

- **`docs/00-00-START-HERE--READ-THIS-FIRST-INSTEAD-OF-THE-DOCS-BELOW.md`** — Compacted architectural overview and
  history covering dev logs 00–121; read this first, followed by any newer numbered docs (`122+`) not yet summarized in
  it.
- **`DEVELOPING.md`** — Container setup, PGO+LTO interpreter requirement, build/test/soak/benchmarking commands, and
  cross-arch (`arm64` / macOS) workflows.
- **`CAVEATS.md`** — Known observable differences between `paal` and plain CPython.
- **`CODESTYLE.md`** — Repository coding style and conventions.

---

**`paal` is an independent cleanroom CPython JIT and is not affiliated with, endorsed by, or derived from Oracle,
OpenJDK, HotSpot, or GraalVM.**
