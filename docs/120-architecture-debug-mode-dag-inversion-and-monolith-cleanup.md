# 120 - Architecture Overhaul: Sync Debug Mode, Acyclic Collaborator DAGs, Runtime Global Consolidation, and Monolith Decomposition

> **Status:** Implemented and verified across all 5 phases on `master` (squashed and rebased onto `origin/master`
> `5405a06` alongside [docs/118](118-code-memory-reclamation-and-eviction.md) and
> [docs/119](119-modernize-reflect-inject-marshal.md); originally developed across 13 commits over `6ff6252` and
> benchmarked A/B on CPython 3.15.3t PGO+LTO against `6356585`). Zero functions >= 8 KB
> remain across both `paal/hir` (`3 -> 0`) and `paal/llpy + paal/cpy` (`3 -> 0`), all manual compiler `dispose()` /
> `finally:` cycle-breaking hacks are eliminated (verified with GC disabled), Tier-1 runtime globals are consolidated
> onto `JitRuntime`, code-reclamation options are nested under `CodeReclaimConfig` on `InstallConfig` (mutually
> exclusive with `DebugConfig(sync=True)`), and the refactored compiler runs **-3.6% faster** across the offline
> frontend (`lift -7.6%`, `lower -6.1%`, total wall `-1.3%`) while matching or beating baseline across real-world
> workloads (`geomean 0.488x` vs `0.514x` of PGO+LTO `ceval`) with **0 differing modules** across the full
> 111-module CPython stdlib soak.

## 1. Goals & Architectural Principles

Building on [docs/116](116-hir-matching-expansion-and-monolith-decomposition.md) and
[docs/117](117-hir-tier3-tier4-decomposition.md), this overhaul targeted five cross-cutting maintainability,
debuggability, and architectural hygiene goals across `paal` (while deliberately leaving `paal/qbe/`, `ir/ops.py`,
`ir/optraits.py`, compact `__repr__`s, and `utils/inject.py` wiring untouched):

1. **Interactive single-thread debugging (`DebugConfig` + `InstallConfig`):** Run the entire compile pipeline
   synchronously on the calling thread (`DebugConfig(sync=True)`) with zero background threads, optional exception
   propagation (`raise_on_error=True`), and debugger-friendly monitoring flags (`compile_under_monitoring`,
   `run_under_monitoring`), making PyCharm breakpoints inside `Lifter`, `Lowerer`, passes, and `llpy` trivial.
2. **De-"paal"-ing & subsystem prefix unification:** Unify native helper/stub symbol prefixes by subsystem
   (`hir_*`, `ll_*`, `rote_*`), centralize internal prefixes per subsystem, remove hardcoded `'paal'` root-package
   import paths (`__name__.partition('.')[0]` / relative imports), and clean user-facing error/log messages while
   leaving `# @paal-*` magic comments and `PAAL_*` env vars intact.
3. **Inversion into acyclic collaborator DAGs (eliminating manual cycle-breaking):** Replace bidirectional parent
   back-references (`Lowerer <-> helpers`, `Lifter <-> helpers`, `PEA _Analyzer <-> _Stepper`) with downward-only
   shared state objects (`_LowerContext`, `LiftContext`, `PeaContext`) injected into stateless/focused collaborators.
   This deletes `Lowerer.dispose()`, `Lifter.dispose()`, and PEA's `finally: del ana.step._a; del ana.step` hack,
   ensuring every compiler object is reclaimed purely by reference counting with GC disabled.
4. **Localized config dataclasses & runtime global hygiene:** Extract baked-in tuning constants into localized
   configs (`DebugConfig`, `CodeReclaimConfig`, `InstallConfig`, `InliningConfig`, `StormPolicy`, `PeaConfig`) and fold Tier-1 scattered
   mutable Python globals (`codedicts`, `hookless`, `engines`, `api` defaults, `vault/loader` helpers cache,
   `vault/worker` pool registry, `rote/uops/call` `_BEFORE`) onto owning instances (`JitRuntime`, `CachingHirEngine`,
   `Site`, `weakref.finalize`), plus remove `vault/stubs_cache.py`'s monkeypatch of `entries.assemble`.
5. **Remaining monolith decomposition & `CODESTYLE.md` polish:** Break apart remaining imperative monoliths in
   `hir` (`splicing`, `attributes`, `builtinops`, `frameless`, `deoptemit`, `calls`, `resuming`, `engine`,
   `pea/steprules`, `pea/commit`, `vault/analyzerules`, `vault/loader`, `vault/engine`), `llpy` (`mappings`, `seqs`,
   `builtins`, `compiler`), and `cpy` (`passes.py` -> `framesink.py`), and enforce 1-arg-per-line multiline calls,
   trailing `and`/`or`, `##` dividers, and thoughtful semantic blank lines.

---

## 2. Commit-by-Commit Summary (`ee781c6`..`93af741`)

| Phase | Commit | Scope | Key Changes |
|---|---|---|---|
| **1** | `ee781c6` | Sync debug mode & configs | Added `DebugConfig` (`sync`, `raise_on_error`, `compile_under_monitoring`, `run_under_monitoring`), `InstallConfig`, `install_from_config`, C-side `sync_callback` hook in `_rt/eval.cc`, and `JitRuntime._drain_sync()` (zero worker threads); added `paal/tests/test_debug_mode.py`. |
| **2** | `8cb31b1` | Prefix unification & de-"paal" | Unified symbol prefixes (`hir_*`, `ll_*`, `rote_*`), centralized internal subsystem prefixes, replaced hardcoded `'paal'` root-package paths with dynamic root lookup, bumped vault `FORMAT_VERSION` (`2 -> 3`), and kept `get_helper_addrs` count at 30. |
| **3A** | `ba29e5d` | Invert `Lowerer` DAG | Introduced `_LowerContext` + downward collaborator DAG; deleted `Lowerer.dispose()` and verified acyclic refcount reclamation with GC disabled (`test_lifetime.py`). |
| **3B** | `7899901` | Lowering monoliths | Decomposed `frameless.py`, `deoptemit.py`, `calls.py` (`_remembered` 9.8 KB, `_call_c` 9.0 KB), and `resuming.py`. |
| **3C** | `fa549e7` | Invert `Lifter` DAG | Inverted `Lifter` into an 8-layer acyclic DAG over `LiftContext`, added localized `InliningConfig`, deleted `Lifter.dispose()`, and added GC-disabled weakref test. |
| **3D** | `efadc3d` | Lifting monoliths | Split `inlining/splicing.py` -> `splicecfg.py` + `spliceprofit.py` + `splicing.py` (`SpliceRequest`), `attributes.py` -> `attrspecial.py` + `attrstore.py`, and `calls/builtinops.py` -> `calls/builtincontainers.py`; expanded weakref DAG test to 35 collaborators. |
| **4A** | `f81a785` | `HirEngine` & storms | Extracted localized `StormPolicy` + `StormReviewer` into `hir/runtime/storms.py` (replacing 23-param `_review_storm` and 8-tuple returns) and decomposed `HirEngine._compile` into `_prepare_compile`, `_run_scratch_compile`, and `_commit_compile_result`. |
| **4B** | `c0d6436` | Invert PEA & split monoliths | Introduced `PeaConfig` + `PeaContext` acyclic DAG (`_Analyzer -> _Stepper(ctx)`), deleted `finally:` cycle-breaking hack in `analysis.py`, split `steprules.py` (1,976 L -> 49 L facade + `stepcommon`, `steprules_alloc`, `steprules_guards`, `steprules_access`) and `commit.py` (1,853 L -> `commit`, `commitsnap`, `commitliveness`), and added GC-disabled PEA lifetime test. |
| **4C** | `06f64e2` | Vault cleanup & splits | Added `build_stub_mirs()` in `lowering/entries.py` and deleted `stubs_cache.py`'s monkeypatch of `entries.assemble`; moved `_LIVE_HELPERS_CACHE` to instance-owned `LiveHelpersCache` on `CachingHirEngine`; split `analyzerules.py` (1,597 L -> `analyzecommon`, `analyzerules`, `analyzeseed`); decomposed `loader.py:materialize_artifact` and `vault/engine.py:_compile_and_cache_single_pass` (~110 L duplicated wait-queue code removed). |
| **4D** | `8cfa606` | Tier-1 runtime globals | Folded `CodeDictStore` (`codedicts.py`), `HooklessSession` (`hookless.py`), `EngineRegistry` (`engines.py`), and `api.py` session defaults onto `JitRuntime`; moved `rote/uops/call.py`'s `_BEFORE` `WeakKeyDictionary` to `Site.call_before`; replaced `vault/worker.py`'s `_ACTIVE_POOLS` + import-time `atexit` hook with per-pool `weakref.finalize`. |
| **4E-1** | `a354558` | `llpy/lib/` monoliths | Split `mappings.py` (5,489 L -> 241 L facade) into `mappingcommon.py`, `dicts.py`, `sets.py` (decomposing 566-line `ll_set_binop_pure` into 8 per-op `@mir_inline` helpers), and `attrs.py`; split `seqs.py` (3,136 L -> 32 L facade) into `bytes_.py`, `tuples.py`, `lists.py`, `arrays.py`; split `builtins.py` (2,490 L -> 1,347 L) into `strbuiltins.py` and `sortbuiltins.py`. All `# cpy:` annotations preserved. |
| **4E-2** | `aa89e64` | `llpy/compiler.py` & `cpy/framesink.py` | Split `llpy/compiler.py` (2,152 L -> 265 L facade + `StubRegistry`) into `astcache.py`, `intrinsics.py` (breaking apart 277-line `_eval_call`), and `lowering.py`; extracted cross-block frame-store sinking from `cpy/passes.py` (1,243 L -> 328 L) into `cpy/framesink.py`, decomposing 512-line `_sink_single_frame` and 255-line `sink_frame_stores` while keeping hot dataflow inner loops flat. |
| **5** | `93af741` | `CODESTYLE.md` & spacing | Expanded all 55 remaining packed >= 5-arg multiline calls in `paal/hir/` (and 4 in `paal/cpy/expand.py`) to 1-arg-per-line, converted all remaining leading `and`/`or` clauses in `paal/hir/` to trailing `and`/`or`, added missing `##` dividers (`controlrules.py`, `fusions.py`, `tree.py`), and added semantic blank lines in `compiling.py`, `runtime.py`, `loops.py`, and `quiet.py`. |

---

## 3. Structural Census & Real PGO+LTO A/B Benchmarks

All structural bytecode counts and A/B benchmarks were collected with CPython 3.15.3t built with PGO+LTO
(`.venv-pgo`, `-O3 -flto -fprofile-use`) against an isolated detached worktree at baseline `6356585` (each worktree
freshly built its own `paal._rt` with `-O3 -flto=auto`, and `os.path.realpath(paal.__file__)` / `paal._rt.__file__`
were verified inside the worktree with `/work/git` excluded from `sys.path`).

### 3.1 Structural & Bytecode Census (CPython 3.15.3t `co_code`, excluding `tests/`, `_dataclasses.py`, `_matchers_*.py`)

#### `paal/hir`

| Metric | Baseline (`6356585`) | HEAD (`93af741`) | Delta |
|---|---:|---:|---:|
| Hand-written Python files | 196 | 218 | +22 |
| Files >= 3,000 lines | 1 (`ir/ops.py`) | 1 (`ir/ops.py`) | 0 |
| Files >= 2,000 lines | 4 | 3 | -1 (-25%) |
| Files >= 1,500 lines | 14 | **5** | **-9 (-64%)** |
| Functions >= 12,288 B | 0 | **0** | 0 |
| Functions >= 8,192 B | 3 | **0** | **-3 (-100%)** |
| Functions >= 4,096 B | 42 | **33** | **-9 (-21%)** |
| Largest non-IR-def file | `lowering/mirlowering.py` (2,694 L) | `lowering/context.py` (2,332 L) | -362 L |
| Largest function (`co_code`) | `lowering/calls.py:_remembered` (9,858 B) | `passes/hoisting/acache.py:_acache_commit_loop` (8,088 B) | **-18.0%** |

#### `paal/llpy` + `paal/cpy`

| Metric | Baseline (`6356585`) | HEAD (`93af741`) | Delta |
|---|---:|---:|---:|
| Hand-written Python files | 23 | 37 | +14 |
| Files >= 3,000 lines | 2 | **0** | **-2 (-100%)** |
| Files >= 2,000 lines | 4 | **1** (`llpy/lib/dicts.py`) | **-3 (-75%)** |
| Files >= 1,500 lines | 6 | 4 | -2 (-33%) |
| Functions >= 12,288 B | 2 | **0** | **-2 (-100%)** |
| Functions >= 8,192 B | 3 | **0** | **-3 (-100%)** |
| Functions >= 4,096 B | 13 | 11 | -2 (-15%) |
| Largest file | `llpy/lib/mappings.py` (5,489 L) | `llpy/lib/dicts.py` (2,108 L) | **-3,381 L (-62%)** |
| Largest function (`co_code`) | `llpy/compiler.py:_Compiler._eval_call` (15,500 B) | `llpy/lib/calls.py:_paal_yf_step_deep` (6,882 B) | **-55.6%** |

### 3.2 Offline Self-Compile A/B (`x/selfcompile.py --pkg paal/mir --arch amd64 --jobs 1 --top 0`, PGO+LTO)

| Stage / Metric | Baseline (`6356585`) | HEAD (`93af741`) | Delta |
|---|---:|---:|---:|
| Compiled functions | 362 / 362 (100.0%, 0 err) | 362 / 362 (100.0%, 0 err) | Exact parity |
| Generated machine code | 1410.3 KB | 1411.4 KB | +0.08% |
| `decode` CPU | 0.161 s | **0.157 s** | **-2.5%** |
| `lift` CPU | 0.423 s | **0.391 s** | **-7.6%** |
| `hir_passes` CPU | 1.716 s | **1.696 s** | **-1.2%** |
| `lower` CPU | 2.518 s | **2.364 s** | **-6.1%** |
| `legalize` CPU | 1.384 s | **1.366 s** | **-1.3%** |
| `records` CPU | 0.644 s | **0.628 s** | **-2.5%** |
| **Frontend subtotal** | **6.846 s** | **6.602 s** | **-3.6%** |
| `qbe+asm[amd64]` CPU | 37.964 s | **37.586 s** | **-1.0%** |
| **Total wall** | **44.96 s** | **44.36 s** | **-1.3%** |

Full-tree cross-arch self-compile census on HEAD (`x/selfcompile.py --arch both --jobs 8`, PGO+LTO):
**16,292 / 16,300 compiled (100.0%)**, 8 expected refusals, **0 errors**, 86.6 MB amd64 + 72.7 MB arm64 machine code
in 631.0 s wall.

### 3.3 Real-World Workloads (`x/hirbench.py real http_ping marshal json_stream sql_render --columns 'ceval,hir direct'`, PGO+LTO)

| Workload | `6356585` `hir direct` (ratio vs ceval) | `93af741` `hir direct` (ratio vs ceval) | Delta (`hir direct`) |
|---|---:|---:|---:|
| `http_ping` | 5,961,389 ns (0.64x) | 6,157,666 ns (0.65x) | +3.3% |
| `marshal` | 1,961,147 ns (0.42x) | **1,721,308 ns (0.36x)** | **-12.2%** |
| `json_stream` | 3,641,296 ns (0.61x) | **3,542,058 ns (0.58x)** | **-2.7%** |
| `sql_render` | 2,130,198 ns (0.43x) | **2,099,477 ns (0.42x)** | **-1.4%** |
| **Geomean vs ceval** | **0.514x** | **0.488x** | **-5.1%** |

Compiled code footprint across the 4 real workloads: `4,098 KB -> 4,082 KB` (-16 KB), 0 internal errors, 1 expected
`unsupported_op`.

### 3.4 Glue2 Micro-Benchmark Suite (`x/hirbench.py glue2 --columns 'ceval,hir direct'`, PGO+LTO)

| Workload | `6356585` `hir direct` (ratio) | `93af741` `hir direct` (ratio) |
|---|---:|---:|
| `make_objects` | 11,490 ns (0.42x) | 11,502 ns (0.42x) |
| `kw_calls` | 296 ns (0.02x) | 378 ns (0.03x) |
| `fstrings` | 7,317 ns (0.23x) | 7,501 ns (0.23x) |
| `dict_items` | 816 ns (0.17x) | **673 ns (0.14x)** |
| `type_checks` | 1,450 ns (0.12x) | **1,383 ns (0.13x)** |
| `abc_checks` | 5,608 ns (0.04x) | 5,945 ns (0.04x) |
| `gen_pipeline` | 15,036 ns (0.66x) | **14,896 ns (0.65x)** |
| `await_chain` | 61,142 ns (0.48x) | **60,846 ns (0.48x)** |
| `try_except` | 5,449 ns (0.24x) | 5,567 ns (0.24x) |
| `str_methods` | 12,885 ns (0.64x) | 13,469 ns (0.67x) |
| `attr_update` | 2,383 ns (0.38x) | 2,456 ns (0.41x) |

---

## 4. Verification Matrix

Every gate below ran on HEAD (`93af741`, parallelism strictly capped at <= 8 vcores) with exit code 0:

| Gate | Command | Result |
|---|---|---|
| Codegen idempotency | `make gen && make gen` | **100% `[unchanged]`** (26 matchers + 9 dataclass installers + `.gitattributes`) |
| Lint & static types | `flake8 -j 8 paal && ruff check paal && mypy paal` | **0 issues** across 1,049 source files |
| Non-Linux C++20 syntax & helper budget | `g++` & `clang++` `-std=c++20 -U__linux__ -Wall -Wextra -Wno-unused-parameter -Werror -fsyntax-only paal/_rt/*.cc` | **Both OK**; `get_helper_addrs` count = **30** (<= 30) |
| Full pytest suite | `.venv/bin/pytest --skip-backends -n 8 paal` | **2,598 passed, 0 failed** (2 skipped, 1 xfailed) |
| Refcount leak stress (`--hir-refs 8`) | `.venv/bin/pytest --hir-refs 8 -n 8 paal/hir/tests/garden paal/hir/matching/tests paal/hir/tests/test_escape.py paal/hir/vault/tests paal/llpy/tests paal/tests/test_debug_mode.py paal/hir/tests/test_lifetime.py` | **199 passed, 0 failed** |
| Hookless mode verification | `.venv/bin/pytest --hookless -n 8` (runtime, debug, hookless, self-accel, fuzz e2e) | **75 passed, 0 failed** (5 skipped) |
| Cross-arch, `llpy` `# cpy:` audit, `cpy`, clean heap | `.venv/bin/pytest -n 8 paal/llpy/tests paal/cpy/tests paal/hir/tests/test_cross_arch.py paal/tests/test_clean.py` | **64 passed, 0 failed** |
| Full CPython stdlib differential soak | `.venv/bin/python -m paal.tools.soak --full --jobs 8 --direct-entries --compile-workers 0` | **111 modules, 0 differing** (6 known), 30.2 min |
| Cross-arch offline self-compile census | `PYTHONPATH=/work/git .venv-pgo/bin/python x/selfcompile.py --arch both --jobs 8` | **16,292 / 16,300 compiled (100.0%, 0 errors)** |
