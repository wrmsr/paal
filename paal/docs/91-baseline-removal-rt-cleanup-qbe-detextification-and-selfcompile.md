# 91 - Baseline removal, `_rt` cleanup, `asm`/`qbe` rename, `qbe` de-textification, and offline self-compilation

2026-11-25, following docs/90: a structural cleanup and architectural pass removing the legacy baseline compiler,
shrinking and organizing `paal/_rt/`, decoupling `paal/rote`, dropping the `py` prefix from `pyasm`/`pyqbe`,
de-textifying `paal/qbe` (and collapsing `paal/mir/render.py`), and adding an offline self-compilation harness
(`x/selfcompile.py`) targeting paal's own compiler codebase.

## The short version

1. **Removed `paal/baseline`, made `hir` the default engine, decoupled `rote` (`-18,351` net Python LOC).**
   Deleted `paal/baseline/`, `paal/sites/operators.py`, `paal/hir/tests/builtin_suite_skips.txt`, and 27 baseline-only
   test files. Extracted standalone `paal/rote/lowering.py` so `paal/rote` and `paal/hir` are mutually independent
   (enforced statically and in fresh subprocess sessions by `paal/hir/tests/test_independence.py`). Trimmed
   `feedback`, `registers`, and `specialize` to only what active code uses.
2. **Cleaned up `paal/_rt/` (`11,909 -> 10,900` C++ lines, `-1,009` lines / `-8.5%`).**
   Extracted all 11 `paal_rt_plan_*` functions and version/getattr helpers into `paal/_rt/plans.{cc,hh}` (keeping `_rt`
   flat at four `.cc` files: `codememory.cc`, `plans.cc`, `helpers.cc`, `rt.cc`), DRYed `paal_rt_call_{py,vec,ex}` via
   shared `PaalDirectCallPlan` helpers, compacted `paal_rt_get_helper_addrs` into a grouped table, removed 13 dead
   prototype wrappers and 12 baseline-only helpers/exports, and grouped `paal_rt_methods[]` and `paal/_rt.pyi` by
   subsystem. Preserved hooked and hookless modes, all `rote` APIs, and `attr_misses`.
3. **Renamed `paal/pyasm` -> `paal/asm` and `paal/pyqbe` -> `paal/qbe`.**
   Renamed packages, `paal/tools/bench_pyqbe.py` -> `paal/tools/bench_qbe.py`, `PyasmError` -> `AsmError`, CLI `prog=`
   names, and pytest switches (`--skip-qbe`, `--skip-asm`, `PAAL_TEST_SKIP_QBE`, `PAAL_TEST_SKIP_ASM`), leaving
   historical logs intact.
4. **De-textified `paal/qbe` and collapsed `paal/mir/render.py`.**
   Split `paal/qbe/parse.py` into `dump.py` (`print_con`/`print_ref`/`print_fn`), `build.py` (`Builder` + `typecheck`,
   zero parser imports, `Builder.parse()` removed), and inverted `parse.py` (`Parser` emitting `il.Record`s directly to
   a `Builder` or sink). Switched all 16 passes from deferred `parse.print_fn` imports to top-level `dump.print_fn`,
   made `Driver.parse` import `.parse` lazily (and `textstage.assemble_asm` import `asm.text.parsing` lazily), and
   collapsed `mir/render.py:render_function(fn)` to `il.render(render_records(fn))`. Verified in fresh subprocesses
   that normal JIT compilation never imports `paal.qbe.parse` or `paal.asm.text.parsing`.
5. **Added offline self-compilation harness (`x/selfcompile.py`).**
   Compiles all **5,500** code objects in `paal/{hir,qbe,asm,mir}` offline (zero `install()`, zero hooks, zero
   profiling, zero native execution) through `decode` -> `lift` -> `hir_passes` -> `lower` -> `legalize` -> `records`
   -> `qbe+asm` on both `amd64` and `arm64`: **5,494 compiled (99.9%)**, 6 refused (5 `LOAD_BUILD_CLASS`, 1
   `MATCH_CLASS`), **0 errors**, confirming `qbe+asm` accounts for **90.7%** of self-compile CPU time.

---

## 1. Baseline removal, `rote` independence, and verified Baseline-vs-HIR feature delta

`paal.hir` is now the default (and sole optimizing) engine (`DEFAULT_ENGINE = 'hir'`), alongside `paal.rote` as the
permanent, independent baseline/rote engine. `paal/rote/lowering.py` now carries rote's own MIR frame/stack/call
lowering with zero imports of `paal.hir`; `paal/hir/tests/test_independence.py` enforces mutual independence both by
AST/transitive import graph checks and by running live `hir` and `rote` sessions in fresh subprocesses.

### Verified Baseline features not yet in `hir` (deferred for later review)

Before removing `paal/baseline`, every baseline specialization was audited against `paal/hir`. Several items often
assumed to be baseline-only are **already implemented** in `hir`: float `**` (`paal_float_pow` in
`paal/hir/lowering/mirlowering.py`), `LOAD_SUPER_ATTR`, `AttributeError` elision, `STORE_ATTR` over class defaults,
`str ==`/`!=`, and ABC `isinstance`/`issubclass` caching (`paal_isinstance_remembered` / `paal_issubclass_remembered`).

The **five** verified capabilities that `baseline` had and `hir` does not yet implement are:

1. **`STORE_SUBSCR` on `list[int]` (`store:list_int`)**
   - *Baseline behavior:* Emitted a specialized type/bounds-checked store into a `PyListObject` via
     `paal_store_subscr_list_int` (handling negative indices, refcount swap of the overwritten element, and falling back
     to generic `STORE_SUBSCR` on resize/subclass/out-of-bounds).
   - *Current `hir` status:* `hir` already records `STORE_SUBSCR` operand types (`paal/hir/profiling/kinds/operand_types.py`)
     and decodes `STORE_SUBSCR_LIST_INT` / `STORE_SUBSCR_DICT` interpreter hints (`paal/hir/profiling/hints.py`), but
     `Lifter` emits `Leaf`/`Generic STORE_SUBSCR` instead of a specialized IR op. `paal_store_subscr_list_int` remains
     in `paal/_rt/helpers.cc` (still used by `paal/rote/uops/subscr.py`). Notably, `x/selfcompile.py` shows `STORE_SUBSCR`
     is the #7 most frequent `Leaf` opcode across paal's own codebase (2,328 sites in 677 functions).

2. **Dynamic (non-constant) `ModuleType` attribute reads (`LOAD_ATTR` off a module local/parameter)**
   - *Baseline behavior:* Specialized `LOAD_ATTR` on a `ModuleType` operand whose identity varied (or came from a local
     or parameter rather than a watched global) via a self-filling per-site versioned cache cell
     (`paal_module_attr_refill`, checking `module->__dict__`'s `PyDictKeysObject.dk_version` and loading directly from
     the cached entry offset).
   - *Current `hir` status:* `hir` specializes `LOAD_ATTR` off a **compile-time constant** module (`_off_module`, e.g.,
     an imported module read through a watched global or closure cell), and emits `Leaf LOAD_ATTR` when the module
     operand is dynamic.

3. **Unwatched/versioned `LOAD_GLOBAL` inline cache for multi-namespace code objects**
   - *Baseline behavior:* When a code object executed under multiple `(globals, builtins)` dict pairs (or when CPython
     dict watching was unavailable), baseline still emitted a versioned per-site inline cache cell
     (`paal_load_global_cached` / `paal_global_cell_refill`) keyed on `(globals_dk_version, builtins_dk_version)`.
   - *Current `hir` status:* `hir` uses watched globals (`ReadGlobal` / `GuardGlobal`) when a code object runs with a
     single watched `(globals, builtins)` pair, and falls back to `Leaf LOAD_GLOBAL` (`paal_load_global`) for
     multi-namespace code objects.

4. **Runtime `PAAL_DIAG=generic_ops` dynamic counter (`paal_count_generic_op`)**
   - *Baseline behavior:* Compiled an explicit counter increment helper call into every generic bytecode site when
     `PAAL_DIAG=generic_ops` was enabled, reporting dynamically executed generic opcodes at shutdown.
   - *Current `hir` status:* `hir` inspects unspecialized sites statically from the post-pass IR graph (`Generic` and
     `Leaf` histograms via `x/hirgeneric.py`, `x/hirleaves.py`, and `x/selfcompile.py`), without instrumenting generic
     sites at runtime.

5. **Runtime callee-waiter wakeups (`_waiting`) and delayed quiet-queue re-tiering (`_late` / `_LATE_QUIET_S = 2.0s`)**
   - *Baseline behavior:* Maintained a map (`_waiting`) of callers indexed by callee code address so that when a callee
     finished optimizing, waiting callers were woken for re-inlining; also queued costly functions into a `_late` bucket
     for one delayed recompile after 2.0s of compile-queue quiet time.
   - *Current `hir` status:* `HirEngine` uses bounded deopt-driven re-tiering (`RETIER_AFTER = 64`, `MAX_RETIERS = 3`)
     plus unprofiled-callee `held_back` re-tiering (docs/90), without a separate `_waiting` map or quiet-queue timer.

---

## 2. `paal/_rt/` cleanup and `plans.cc` extraction

`paal/_rt/` was kept intentionally flat (four `.cc` files) while shrinking by **1,009 C++ lines (-8.5%)** (`-1,072` net
lines including `paal/_rt.pyi`):

| File | Before (LOC) | After (LOC) | Delta | Notes |
|---|---:|---:|---:|---|
| `codememory.cc` | 648 | 648 | 0 | Unchanged |
| `helpers.cc` | 5,304 | 4,859 | -445 | Removed 13 dead prototype wrappers, 12 baseline-only helpers; table-driven `get_helper_addrs` |
| `plans.cc` | — | 799 | +799 | Extracted all 11 `paal_rt_plan_*` + `has_generic_getattr` / `type_version` / `code_version` / `dict_keys_version`, DRYed shared helpers |
| `rt.cc` | 5,496 | 4,197 | -1,299 | Moved plans out; DRYed `call_py`/`call_vec`/`call_ex` via `PaalDirectCallPlan`; grouped `paal_rt_methods[]` |
| `codememory.hh` | 20 | 20 | 0 | Unchanged |
| `helpers.hh` | 99 | 69 | -30 | Made internal profile/class helpers `static`; removed dead decls |
| `plans.hh` | — | 29 | +29 | Declarations for `plans.cc` |
| `python.hh` | 25 | 25 | 0 | Unchanged |
| `rt.hh` | 317 | 254 | -63 | Removed dead baseline-only decls/exports |
| **Total C++** | **11,909** | **10,900** | **-1,009** | **-8.5% C++ footprint** |

Key structural improvements:
- **Shared plan helpers in `plans.cc`:** `paal_assign_type_version`, `paal_type_version_matches`,
  `paal_is_inline_managed_heap`, `paal_inline_value_offset`, `paal_inline_valid_offset`, `paal_find_split_key_index`,
  `paal_split_keys_absent_version`, `paal_member_slot_offset`, and unified `paal_plan_attr_store_impl`.
- **Shared direct-call machinery in `rt.cc`:** `PaalDirectCallPlan`, `paal_try_direct_call_plan`,
  `paal_fill_defaults`, and `paal_exec_direct_frame` unify `paal_rt_call_py`, `paal_rt_call_vec`, and
  `paal_rt_call_ex`.
- **Compact helper export table in `helpers.cc`:** Replaced the ~200-line chained `||` in `paal_rt_get_helper_addrs`
  with a category-grouped `HelperEntry entries[]` table and loop, dropping unused exports (`paal_hir_finish_callee`,
  `paal_feedback_note_type`, `paal_plain_class_cache`, `paal_call_kw`, etc.).
- **Kept intact:** Hooked and hookless modes, `rote` runtime APIs (`get_rote_layout`, `get_bytecode_copies`,
  `arm_tier_up`, `paal_store_subscr_list_int`, `paal_sr_xclose`), `attr_misses`, single-dict `paal_global_cell_fill`
  (used by `paal_new_tuple_record`), and low-level `test_import.py`/`test_mir.py` prototype helpers.

---

## 3. `paal/asm` & `paal/qbe` rename

- Moved `paal/pyasm/` -> `paal/asm/`, `paal/pyqbe/` -> `paal/qbe/`, and `paal/tools/bench_pyqbe.py` ->
  `paal/tools/bench_qbe.py`.
- Renamed pytest switches in `conftest.py` (and `DEVELOPING.md`, `Makefile`): `--skip-pyqbe` -> `--skip-qbe`,
  `--skip-pyasm` -> `--skip-asm`, `PAAL_TEST_SKIP_PYQBE` -> `PAAL_TEST_SKIP_QBE`, `PAAL_TEST_SKIP_PYASM` ->
  `PAAL_TEST_SKIP_ASM`.
- Renamed `PyasmError` -> `AsmError` (`paal/asm/errors.py`) and updated CLI `prog=` strings (`asm`, `qbe`), corpus
  test subprocess helpers (`paal/asm/tests/tools/corpus.py`), all imports, READMEs, and `x/` scripts. Historical
  design/milestone logs (`paal/docs/00..90*.md`, `paal/asm/docs/`, `paal/qbe/docs/`, `paal/qbe/patches/`) were left
  untouched.

---

## 4. `paal/qbe` de-textification and `paal/mir/render.py` collapse

`paal/qbe/parse.py` (previously 1,894 lines containing lexer, grammar, `Builder`, typechecker, and `print_fn`) was
split into three single-responsibility modules with one-way dependencies:

```
  paal/mir/render.py ──► il.Record stream ──► paal/qbe/build.py (Builder) ──► Fn/Dat/Typ
                                                    ▲
  IL text ──► paal/qbe/parse.py (Parser) ───────────┘  (lazily imported ONLY by Driver.parse)

  all 16 qbe passes + driver.py ──► paal/qbe/dump.py (print_con / print_ref / print_fn)
```

- **`paal/qbe/dump.py` (180 lines):** Owns `print_con`, `print_ref`, and `print_fn`. Walks `fn.start` via `.link`
  directly (zero import of `cfg`), allowing all 16 passes (`cfg`, `ssa`, `mem`, `load`, `gvn`, `gcm`, `ifopt`, `spill`,
  `rega`, `amd64/{sysv,winabi,isel}`, `arm64/{abi,isel}`, `rv64/{abi,isel}`) and `driver.py` to use clean top-level
  `from . import dump` / `from .. import dump` imports, removing every `# deferred to avoid import cycle headaches`
  hack.
- **`paal/qbe/build.py` (933 lines):** Owns `Builder` (`feed`, `feed_all`, `close`, `typecheck`, `usecheck`). Has zero
  imports of `parse.py` and no `Builder.parse()` method.
- **`paal/qbe/parse.py` (826 lines):** Now depends on `.build` and `.il`. Public `Parser(sink)` accepts a `Builder` or
  any record callable and streams `il.Record`s directly as statements are lexed; `parse(...)` and `parse_records(...)`
  preserve compatibility for the CLI, corpus tests, and text-stage workers.
- **`paal/qbe/driver.py` & `paal/mir/textstage.py`:** `Driver` imports `Builder` from `.build` and `dump` from `.dump`,
  importing `.parse` lazily only inside `Driver.parse(...)`. `textstage.assemble_asm` similarly imports
  `paal.asm.text.parsing.assemble_text` lazily. Normal JIT compilation (`records_to_code` / `mir.backend.assemble` /
  `hir.runtime.compiling.compile_code`) never imports either text parser (verified by fresh-subprocess tests in
  `paal/qbe/tests/test_il.py::test_direct_record_build_never_imports_parser` and
  `paal/tests/test_records.py::test_normal_hir_jit_compile_never_imports_text_parsers`).
- **`paal/mir/render.py` (297 -> 201 lines):** Removed the duplicate text formatter (`render_value`, `_note`,
  `render_inst`, `render_term`, `render_block`). `render_function(fn)` is now a one-liner delegating to
  `il.render(render_records(fn))`. The only test change needed across the entire repository was updating one comment
  formatting assertion in `paal/tests/test_comments.py` (`'  # '` -> `'\t# paal_'`, since `il.render` puts symbol
  annotation comments on their own indented line). `textstage`, `via_text`, `il_text`, and `asm_text` all remain fully
  operational and byte-identical.

---

## 5. Offline self-compilation census (`x/selfcompile.py`)

`x/selfcompile.py` compiles every code object from `paal/{hir,qbe,asm,mir}` (excluding tests and top-level `<module>`
bodies by default) straight through `decode` -> `lift` -> `hir_passes` -> `lower` -> `legalize` -> `records` ->
`qbe+asm` on both `amd64` and `arm64`, with zero `paal.install()`, zero hooks, zero profiling, and zero execution. It
also asserts in every worker that neither `paal.qbe.parse` nor `paal.asm.text.parsing` is imported.

### Run results (`PYTHONPATH=. .venv/bin/python x/selfcompile.py --arch both --jobs 24`)

**5,500 code objects: 5,494 compiled (99.9%), 6 refused, 0 errors** (153.3s wall across 24 workers; 1,106.2 CPU-s).

| Package | Total | Compiled | Refused | Errors | Bytecode KB | `amd64` KB | `arm64` KB | CPU s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `asm` | 1,329 | 1,329 | 0 | 0 | 224.6 | 4,779.2 | 4,166.6 | 176.41 |
| `hir` | 2,096 | 2,096 | 0 | 0 | 635.8 | 12,359.9 | 10,273.8 | 456.51 |
| `mir` | 227 | 227 | 0 | 0 | 28.5 | 593.7 | 525.4 | 21.01 |
| `qbe` | 1,848 | 1,842 | 6 | 0 | 651.4 | 11,971.7 | 9,944.9 | 452.27 |
| **TOTAL** | **5,500** | **5,494** | **6** | **0** | **1,540.3** | **29,704.5** | **24,910.6** | **1,106.20** |

**Refusal census (6 total):**
- `5` `unsupported_op: LOAD_BUILD_CLASS` (nested helper classes defined inside methods, e.g. `paal/qbe/amd64/emit.py:600 _Amd64SysvEmitfn`)
- `1` `unsupported_op: MATCH_CLASS` (`paal/qbe/build.py:873 Builder.feed` subclass-record `match` fallback)

**Per-stage CPU breakdown:**

| Stage | CPU s | Share | ms / fn |
|---|---:|---:|---:|
| `decode` | 3.799 | 0.3% | 0.692 |
| `lift` | 7.651 | 0.7% | 1.393 |
| `hir_passes` | 5.176 | 0.5% | 0.942 |
| `lower` | 12.805 | 1.2% | 2.331 |
| `legalize` | 54.817 | 5.0% | 9.978 |
| `records` | 17.876 | 1.6% | 3.254 |
| `qbe+asm[amd64]` | 490.336 | 44.3% | 89.249 |
| `qbe+asm[arm64]` | 513.736 | 46.4% | 93.509 |

Over **90.7%** of self-compile CPU time is in `qbe+asm`, confirming that `paal/qbe` hot passes (`live.py:fill_live`,
`mem.py:_coalesce`, `stack.py:reuse_slots`, `rega.py:_Rega.rega`/`_doblk`, `spill.py:_Spill.spill`,
`arm64/asmemit.py`, `build.py:Builder.typecheck`) and `paal/asm` encoders are the primary targets for future
self-acceleration.

**Top slowest functions (combined `amd64` + `arm64` CPU s) & largest `amd64` stack frames:**
- Slowest: `asm/arm64/specs.py:_build_specs` (19.74s, 371 KB), `hir/lifting/lifter.py:_splice_function` (18.16s, 369 KB),
  `hir/lowering/entries.py:_direct_entry` (16.60s, 327 KB), `qbe/live.py:fill_live` (11.30s, 232 KB, 2,736 B frame),
  `hir/lifting/lifter.py:_meet_inline` (10.51s, 255 KB).
- Largest stack frames (`amd64`): `qbe/spill.py:_Spill.spill` (3,680 B, 27,828 temps),
  `hir/lifting/lifter.py:_splice_cfg` (3,568 B), `qbe/arm64/emit.py:arm64_emitfn` (3,456 B),
  `qbe/rega.py:_Rega._doblk` (3,168 B), `qbe/alias.py:fill_alias` (2,784 B).

**Static HIR op mix (unprofiled offline compile):** 278,425 typed ops (38,079 `Leaf`) and 67,343 `Generic` ops.
- Top `Generic` opcodes: `LOAD_ATTR` (29,456 / 2,622 fns), `LOAD_GLOBAL` (21,009 / 2,718 fns), `COMPARE_OP` (6,279),
  `SET_FUNCTION_ATTRIBUTE` (3,470), `BUILD_MAP` (2,206), `LOAD_NAME` (1,750), `MAKE_CELL` (821), `BUILD_STRING` (604),
  `UNPACK_SEQUENCE` (493).
- Top `Leaf` opcodes: `BINARY_OP` (7,968 / 1,965 fns), `STORE_NAME` (5,626), `LOAD_FROM_DICT_OR_GLOBALS` (5,111),
  `MAKE_FUNCTION` (3,602), `TO_BOOL` (3,334), `LOAD_COMMON_CONSTANT` (2,704), `STORE_SUBSCR` (2,328 / 677 fns),
  `STORE_ATTR` (1,691), `GET_ITER` (1,659), `CONTAINS_OP` (769).

---

## 6. Whole-tree refcount test settling fix (`89af9f9`)

Running the full whole-tree suite with `hir` as the default engine exposed two pre-existing refcount-equality tests
(`paal/tests/test_call_general.py::test_no_reference_is_kept_or_dropped` and
`paal/tests/test_inline_builtin_calls.py::test_reference_counts`) that flaked under heavy load:
1. Both tests intentionally raise dozens of `TypeError`s per spin without settling past `HirEngine`'s
   `RETIER_AFTER = 64` (up to `MAX_RETIERS = 3`), allowing a background re-tier to fire during the measurement loop and
   change pins/cyclic garbage on deferred-RC types/functions (`ns['va']`, `ns['A']`, `ns['Shape']`).
2. In `test_inline_builtin_calls.py`, the nested `counts()` helper itself was first invoked on `before = counts()`
   (running interpreted in `ceval`) and compiled at `threshold=1` before `assert counts() == before` (running compiled
   with `LOAD_FAST_BORROW`), shifting every deferred-RC object in `watched` by `-1` between the two calls.

Fixed both tests to loop until `_RUNTIME.compiles` settles (warming `counts()` in the settling loop) and run
`gc.collect()` before both snapshots.

---

## 7. Validation

Host interpreter: CPython 3.14.10t (`--enable-shared --disable-gil --enable-optimizations --with-lto`, GCC 13.3.0
PGO+LTO) on AMD Ryzen Threadripper 3960X (48 vcores). Cross-compiled `aarch64` CPython 3.14.10t + `paal._rt` tested
under `qemu-aarch64` in an isolated detached worktree (`/tmp/paal-a64/tree`).

| Check / Suite | Result |
|---|---|
| `make check` (`flake8` + `ruff` + `mypy`) | **0 errors** across 583 source files (`x/selfcompile.py` also checked) |
| `g++` & `clang++` `-std=c++20 -Wall -Wextra -Werror -U__linux__` | **0 warnings/errors** on all 4 `paal/_rt/*.cc` files |
| arm64 `x18` audit | **Clean** (`R18` reserved in `_RGLOB`, never used on Apple targets, 0 touches in `hir`/`mir`/`rote`/`cpy`) |
| `pytest paal -n 32` (whole tree incl. `qbe`, `asm`, `hir`, `rote`, `mir`, `tests`) | **3,507 passed, 0 failed**, 169 skipped, 8 xfailed (11m16s) |
| `pytest paal/hir/tests --hir-refs 8 -n 32` | **500 passed, 0 failed** (7m08s) |
| `pytest paal/tests --hookless -n 32` | **468 passed, 0 failed**, 24 skipped (2m06s) |
| `pytest paal/tests --engine rote -n 32` | **416 passed, 0 failed**, 76 skipped (2m04s) |
| `python -m paal.tools.soak --full --engine hir` (110 stdlib modules, hooked) | **110 modules, 0 differing** (2 known), 13.0 min |
| `python -m paal.tools.soak --full --engine hir --hookless` (110 stdlib modules, hookless) | **110 modules, 0 differing** (1 known), 12.5 min |
| `x/selfcompile.py --arch both --jobs 24` (`paal/{hir,qbe,asm,mir}`) | **5,494 / 5,500 compiled (99.9%), 6 refused, 0 errors** (153.3s wall) |
| QEMU `aarch64` cross-build (`x/a64/build_rt.sh`) | **Pass** (`ok: aarch64 1`, `_rt.cpython-314t-aarch64-linux-gnu.so`) |
| QEMU `aarch64` `test_import.py` + `mir/tests` + `test_independence.py` + `qbe/tests/test_il.py` | **379 passed, 0 failed**, 1 skipped (5m55s) |
| QEMU `aarch64` `hir/tests` + `rote/tests` | **576 passed, 1 skipped** in `-n 16` pass; all 20 timeouts/races verified purely QEMU 60s `wait_jit_idle` wall-clock slowdown (re-running `test_direct_entries`, `test_hints`, `test_attr_arith`, `test_sessions` uncontended / with 240s budget all passed with **0 arm64 correctness bugs**) |
