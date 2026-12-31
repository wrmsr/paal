# paal

**paal** (**P**ython **A**daptive **A**ssembly **L**ayer) is an experimental JIT for **free-threaded CPython**.
It targets long-running applications where the same small Python methods get called thousands of times. You can
keep your classes and functions as they are. No decorators or type annotations required.

Take `amount += item.total()`. After watching that loop run, paal can inline the method, load the fields it
needs and keep the running total in a register. If the next item changes what `total` means, paal can hand
execution back to CPython partway through the loop. [Try it with a shopping cart](website/data/cart.py).

The compiler, SSA optimizer, QBE backend, assembler and inspector are written in Python, backed by one C11
extension (`paal/_rt`). This makes the compiler itself a Python workload that paal can speed up.

**[Quick start](#quick-start)** · [Example gist](https://gist.github.com/wrmsr/2436c88dfbf0f6de611e642912864d48) ·
[Development guide](DEVELOPING.md) · [Caveats](CAVEATS.md)

The [static site](website/) includes an interactive compiler tour, an inspector recording and reproducible
Django and FastAPI benchmarks. Open `website/index.html` directly or run
`python3 -m http.server --bind 127.0.0.1 --directory website` and visit <http://127.0.0.1:8000/>.

## Target Platform & CPython Pin

- **CPython:** Free-threaded **3.15.3t** (`--disable-gil`) *only* — pinned to a single patch release and bumped
  deliberately. `RT_PY_VERSION` in `paal/_rt/py.h` is the source of truth, verified at build time, module load
  time, and by `paal/tests/test_pin.py`.
- **Architectures & OS:** `amd64` (x86-64) and `arm64` (AArch64) on Linux and macOS (Darwin).

## Project Status

Pre-pre-pre-alpha. Do not use this in prod yet lol.

The code has really only thus far been developed and tested on my M4 Max and my vintage Zen2 3960X.

The main areas I'm working on at the moment:
- Stability and correctness above all
- Extensibility and maintainability of the HIR codebase
- Hardening self-acceleration, the wheel-bundled Vault prepack, and the persistent JIT cache

I'm currently less worried about raw performance of user workloads than I am about having a solid scalable foundation on
which to then stack ever crazier performance work.

## Current Performance

Performance-wise, the last pyperformance run on my Zen2 performed 1.45x as fast as PGO+LTO ceval.

However, that geomean excludes startup-time-dependent and GC-heavy workloads. The upcoming 0.0.2 wheel targets a
frozen, read-only bundled Vault prepack (`self_accel='prepack'`) with lazy relocatable QBE+ASM worker subprocesses
(`use_reloc_worker=True`, `lazy_compiler=True`) by default to speed up compiler startup and keep backend codegen out of
the host process's GC heap. Unstamped dev checkouts still default to in-process compilation (`self_accel='off'`,
`vault=None`) to stay on "hard mode" and keep forcing compiler performance and GC politeness.

Similarly, the aggressive free-threaded-ness deserves note here: we're ft-only not only because of the necessary
background work the JIT does even with compiler subprocesses, but because I believe it's the future of CPython. The
workloads this project is aimed at (large, long-running, multithreaded, 'servery' stuff) are all only finally
realistically enabled by free-threading. And finally, per above, "because it's hard". Single-active-thread performance
shortcuts are not taken: if any remain they will be rolled back.

On my 'real' benchmark suite, with representative workloads from my other large codebase:
```
M4:
workload                  ceval ns   hir no hook ns   hir no hook/ceval
http_ping                  4133805          1590471               0.38x
marshal                    1785975          1055190               0.59x
json_stream                2319478          1253643               0.54x
sql_render                 1861431           837537               0.45x
http_sha1                262456667        199931708               0.76x
dataclasses                2900238          1464537               0.50x
docwrap                    2597945          1816042               0.70x
abnf                        668871           517023               0.77x
jmespath                   9618042          6646736               0.69x
jq                         5615583          3637631               0.65x
btreeseq                   4327364          2366238               0.55x
btreemap                   3171719          1110302               0.35x
cbor                       2397819          1019162               0.43x
goyaml                    12807611          3899678               0.30x
reflect                     536087           208602               0.39x
minitui_pdcmark           35193333         10122573               0.29x
minitui                    8740750          3389833               0.39x
qr                         5560776          2420444               0.44x

Zen2:
workload                  ceval ns   hir no hook ns   hir no hook/ceval
http_ping                  9408751          6192286               0.66x
marshal                    5844204          3592588               0.61x
json_stream                7465683          4432177               0.59x
sql_render                 6463319          2768983               0.43x
http_sha1                126090375        113866511               0.90x
dataclasses                9272917          4775805               0.52x
docwrap                    7746427          5932544               0.77x
abnf                       2319632          1795245               0.77x
jmespath                  32915744         24314509               0.74x
jq                        14836486          6659744               0.45x
btreeseq                  13255093          7520559               0.57x
btreemap                   9920322          3238880               0.33x
cbor                       6207988          3237384               0.52x
goyaml                    36826212         11917800               0.32x
reflect                    1676352           714354               0.43x
minitui_pdcmark           96972484         36377778               0.38x
minitui                   28371353         10745264               0.38x
qr                        13957736          6231900               0.45x
```

## Authorship

If it's not obvious, this project developed with **extensive** use of AI 🤖.

## Quick Start

### Installation

For 0.0.2 development, build from `master` with GCC or Clang and the headers for free-threaded CPython 3.15.3t.

```bash
git clone --depth 1 --branch master https://github.com/wrmsr/paal.git
cd paal
python3.15t -m venv .venv
source .venv/bin/activate
PAAL_BUILD_JOBS=6 python -m pip install -e .
./python website/data/cart.py
```

Open `cart.html` in your browser. Run `./python website/data/cart.py shadow` for a different guard failure.
To try the upcoming compiler prepack locally, run `./python -m paal.hir.vault bundle --workers 6 --cpu-caps baseline`
once, then pass `--self-accel prepack` to the launcher. Published packages are on [PyPI](https://pypi.org/project/paal/).

### Running Python Under `paal` (`python -m paal`)

`paal` provides a `runpy`-style CLI relauncher supporting scripts, `-m module`, and `-c "code"`, forwarding all trailing
arguments untouched to the target:

```bash
# Run a script with the default HIR engine
python -m paal path/to/script.py --script-arg 1

# Run a module or command string
python -m paal -m mypkg.server --port 8080
python -m paal -c "print(sum(range(1000)))"

# Engine, entry-mode, and Vault / self-acceleration options
python -m paal --hir --hookless path/to/script.py   # hookless vectorcall + sys.monitoring mode (HIR only)
python -m paal --rote path/to/script.py             # template-style rote engine
python -m paal --threshold 5 --compile-workers 2 path/to/script.py
python -m paal --self-accel prepack --vault-dir /tmp/paal-vault path/to/script.py
```

### Programmatic API

```python
import paal

paal.install()                      # HIR by default. Stamped 0.0.2 wheels select the read-only prepack.
# paal.install(engine='hir', hookless=True)
# paal.install(engine='hir', self_accel='off', vault=False)
# paal.install(engine='rote')

# ... run application code ...

paal.shutdown()
```

### Autoloading

While not recommended outside of quick demos or tests, the [`paal-autoload`](https://pypi.org/project/paal-autoload/)
pypi package can be installed to enable automatic activation of the JIT within the installation environment.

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
  profiles via tiered instrumentation (`profiling/`, `runtime/`), and lowers to MIR (`lowering/`).
- **`paal/hir/vault/`** — Persistent disk code cache and frozen wheel-bundled prepack (relocatable native artifacts,
  validation records, profiles, and isolated relocatable QBE+ASM subprocess workers; enabled read-only by default in
  installed releases and never imported eagerly when disabled).
- **`paal/workers/`** — Unified runtime worker infrastructure: joinable runtime threads (`CleanRunner`,
  `ScratchRunner`, `ThreadRpcWorker`), hardened subprocess RPC clients & workers (`SubprocWorkerClient`,
  `run_subproc_worker`, zero-poll `pidfd_open`/`kqueue` parent-death watchdog, `SIGINT`/session isolation), reusable
  checkout pools (`WorkerPool`), and `os.register_at_fork` quiescing (`PaalForkHook`).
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
- **`paal/_rt/`** — Modular C11 (`-std=gnu11`) runtime extension compiled into a single `paal._rt` shared library
  (`setup.py` / `CMakeLists.txt`), with `_registry.c` generated by `paal/tools/rt/gen.py`:
  - `rt.{h,c}` — Module lifecycle, session install/uninstall, code-state & compile-queue Python API, diagnostics.
  - `codestate.{h,c}` — Per-code `co_extra` state, runtime lock, fast-entry list, and compile/tier-up queues.
  - `eval.{h,c}` — PEP 523 eval-frame hook, hookless vectorcall & `sys.monitoring` entry, monitoring checks, deopt
    handoff.
  - `calls.{h,c}` — Direct native call dispatch, callable-instance `__call__` probe, fused `ctor(map(...))`, direct
    generator creation/resume.
  - `hir_frames.c` & `virtpool.{h,c}` — Lazy spliced-callee frame materialization, frameless deopt stack, per-thread
    virtual dict/tuple scratch pool.
  - `layout.c` & `plans.{h,c}` — `offsetof`/`sizeof` CPython ABI layout tables and compile-time
    attribute/method/slot/store/constructor planners.
  - `watches.{h,c}` & `noted_types.{h,c}` — Dict/type/function watchers, dependency invalidation blocks, ABC/SGA
    caches, weak-referenced noted-type feedback registry.
  - `helpers.{h,c}`, `codememory.{h,c}`, `reclaim.{h,c}`, `raii.h`, `vec.h`, `htab.h`, `registry.h`, `py.h` —
    Remaining C helper table, 2 MB huge-page-aligned executable code arena, zero-STW code reclamation, GNU
    `__attribute__((cleanup))` RAII guards, typed containers, compile-time checked method/helper registration, and
    CPython pin header.

### Reference Submodules (`ref/`)

- `ref/cpython` (`v3.15.3`) — Pinned CPython source reference and input to `paal/pyops` / `make gen-opinfo`.
- `ref/qbe` — Original C QBE source that `paal/qbe` was ported from.
- `ref/pyperformance` — Standard Python benchmark suite for comparative performance measurement.

## Testing & Development

```bash
# Setup the development virutal environment
make venv

# Build the _rt c-extension
make build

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
  history covering dev logs 00–146; read this first, followed by any newer numbered docs (`147+`) not yet summarized in
  it.
- **`DEVELOPING.md`** — Container setup, PGO+LTO interpreter requirement, build/test/soak/benchmarking commands, and
  cross-arch (`arm64` / macOS) workflows.
- **`CAVEATS.md`** — Known observable differences between `paal` and plain CPython.
- **`CODESTYLE.md`** — Repository coding style and conventions.

---

**`paal` is an independent cleanroom CPython JIT and is not affiliated with, endorsed by, or derived from Oracle,
OpenJDK, HotSpot, or GraalVM.**
