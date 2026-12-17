# 115 - Multi-Engine JIT Fuzzing System (`paal/tests/fuzz`)

## 1. Motivation & Design Principles

`paal`'s existing verification relies heavily on unit tests, CPython's test suite ("soaking"), and live
self-acceleration of `paal` itself (under normal, ASan, and TSan builds). To push confidence further ahead of public
release - and to exercise dark corners that ordinary Python code rarely produces - we built a durable,
overnight-grade, coverage-guided differential JIT fuzzer at `paal/tests/fuzz/`.

Core design goals:

1. **Multi-engine differential oracle with an untainted control:** Every generated or mutated case runs first in an
   isolated plain-CPython `ceval` worker (asserting `not paal.is_installed()`), then differentially across `hir`
   (default `direct_entries=True`), `rote` (independent specializing control engine), and optional extended modes
   (`hir-hookless`, `hir-nodirect`, `hir-selfaccel`, `hir-vault` 2-process cross-ASLR reload, sampled
   `Forcing(leave/side)` + `observed=True`, `arm64` cross-arch assembly, multi-threaded chaos, and compile-only
   malformed bytecode decoding).
2. **Both high-level Python 3.15 source and bizarre bytecode:** Combines 7 grammar-based Python 3.15 source profiles
   with a pure-stdlib CPython 3.15.3t bytecode assembler (`bytecodeasm.py`), 4 statically stack-sound bizarre bytecode
   profiles (irreducible 2-entry loops with live stacks, `depth > 0` / `lasti` exception tables, wide opcode and
   superinstruction sweeps, live-stack generators), validity-preserving bytecode mutators over compiled Python source
   (including injecting statically irreducible edges into real Python functions), and a compile-only malformed bytecode
   decode lane.
3. **Hands-off of `paal/hir` and `paal` internals:** `paal/hir` evolves rapidly. All internal `paal` touches live in one
   thin, fail-soft adapter (`paal/tests/fuzz/taps.py`). Everything else uses public APIs (`paal.install`,
   `paal.get_code_state`, `paal.get_compiled_metadata`, `paal.get_compile_failure`) and stdlib `dataclasses`. If an
   internal hook (e.g. `HirEngine.on_compile`, `Forcing`, or `CachingHirEngine`) changes shape, the tap degrades cleanly
   instead of breaking the fuzzer.
4. **No `paal`-specific idioms by default, with a clean pluggable carveout:** Built-in source profiles emit 100% pure
   stdlib Python 3.15 (zero references to `no_gc`, `arena`, `inline=True`, `dc.Soa`, or `paal.utils.collections`).
   Adding `paal`-specific or project-specific generators later requires only registering a `SourceProfile` on
   `ProfileRegistry` (zero edits to the harness, oracle, coordinator, or shrinker).
5. **Built for indefinite overnight runs:** Persistent isolated subprocess workers with private duplicated stdout FDs
   (redirecting fd 1 -> fd 2 so stray output never corrupts the JSON protocol), rolling stderr files, automatic
   ASan/TSan `log_path` capture, per-case timeouts, RSS/batch recycling, standalone confirmation, deduplicated findings
   with standalone `repro.py` scripts, and bounded delta-debugging shrinking.

---

## 2. Architecture

```
paal/tests/fuzz/
  __init__.py      - Public exports (ProfileRegistry, SourceProfile, FuzzCoordinator, etc.)
  __main__.py      - `python -m paal.tests.fuzz` entry point
  models.py        - EngineMode presets, FuzzCase, PhaseRun, CoverageSample, Finding, RunConfig
  taps.py          - Single thin fail-soft adapter to paal engines, hooks, Forcing, xarch, Vault, malformed
  oracle.py        - Exact-type/NaN/-0.0/cycle-safe canonicalizer, phased diff executor, refcount checks
  sourcegen.py     - ProfileRegistry + SourceProfile carveout + 7 pure-stdlib Python 3.15 source profiles
  bytecodeasm.py   - Pure-stdlib CPython 3.15.3t bytecode assembler, EXTENDED_ARG, exctable, stack verifier
  bytecodegen.py   - 4 valid bizarre bytecode profiles (bc_cfg, bc_exc, bc_ops, bc_gen) + malformed lane
  mutators.py      - CodeType disassembler, 8 validity-preserving bytecode mutators, source AST mutator
  chaos.py         - Multi-threaded shared-state + sys.monitoring/gc/invalidation stress runner
  corpus.py        - CoverageTracker, Corpus (novelty-weighted seed selection), FindingStore, repro.py
  workers.py       - Persistent isolated subprocess workers, standalone confirmation, 2-process vault
  shrinker.py      - Persistent-worker delta-debugging shrinker for source/bytecode/malformed cases
  coordinator.py   - Multi-slot supervisor loop, SIGINT handling, live status ticker, stats.json
  cli.py           - CLI subcommands: run, replay, shrink, show, stats, list
  tests/
    test_core.py     - Core oracle, profiles, carveout, workers, corpus, coordinator, CLI tests
    test_bytecode.py - Assembler, stack verifier, bizarre bytecode profiles, mutators, malformed tests
    test_e2e.py      - Shrinker, extended modes (forcing/xarch/threads/hookless/selfaccel/vault), e2e
```

### 2.1 Execution Phases (`oracle.py`)

Each case module is loaded into a fresh `types.ModuleType` registered in `sys.modules` for the duration of execution
(so `hir`'s watched-global `DepSet` and `vault`'s `ModuleDictRef` activate realistically), with
`paal._rt.set_thread_disabled(True)` held across all harness/oracle bookkeeping and toggled `False` strictly around
target calls (giving a >3x speedup by preventing the JIT from compiling the fuzzer itself):

1. **Warmup:** Drives `run_typical` until primary targets settle into `hir` (Tier-2) or `rote` (specialized+compiled).
2. **Steady-state typical:** Records canonicalized outputs (exact type, `bool`/`int` distinction, `NaN` & `-0.0` bits,
   `frozendict`, cycle-safe containers, exception type + message) across all typical steps.
3. **Adversarial & post-adversarial:** Drives guard-breaking inputs (big ints, type shifts, `None`, custom `__index__`,
   exceptions, `throw`/`close`) to force deopts/reprofiles, then re-runs typical steps to verify recovery.
4. **Post-compile state invalidations (`mutate_state`):** Mutates watched globals, monkey-patches methods, registers new
   ABC virtual subclasses, and modifies class attributes, then re-checks typical + adversarial outputs.
5. **Refcount & weakref leak check:** Measures `sys.getrefcount` deltas and weakref liveness on fresh module-level
   `_RefSentinel` instances across repeated calls (respecting `CAVEATS.md` rules: no float `is` identity checks, no
   mid-function `__del__` timing assertions, single retry if a compile lands mid-window).
6. **Optional sampled `Forcing(leave/side)` + `observed=True` sweep (HIR):** Recompiles sampled primary targets forcing
   individual side-exits/leaves and `observed=True`, verifying identical outcomes and zero refcount leaks.
7. **Optional cross-arch assembly (`--cross-arch`):** Assembles compiled HIR targets for the non-host backend (`arm64`
   on `amd64` hosts and vice versa) to catch instruction selection and encoding errors without needing arm64 hardware.
8. **Optional multi-threaded chaos (`--threads`):** Runs concurrent worker threads executing targets while a chaos
   thread toggles `sys.monitoring` (tool id 4), triggers `gc.collect(0)`, and mutates module state, verifying zero
   crashes, engine errors, or races (especially valuable under TSan builds).

### 2.2 Built-in Profiles & Pluggable Carveout

Built-in pure-stdlib profiles (`./python -m paal.tests.fuzz list`):

- **Source (7):** `arith`, `calls`, `containers`, `control`, `generators`, `kitchen_sink`, `oop`
- **Bizarre bytecode (4):** `bc_cfg` (irreducible 2-entry loops with live non-zero stacks, `EXTENDED_ARG`, dead blocks,
  >64 locals), `bc_exc` (`depth > 0` and `lasti=True/False` shared exception handlers jumping back into loops),
  `bc_ops` (wide 3.15 opcode/superinstruction/common-const/2-slot-iterator sweep), `bc_gen` (`CO_GENERATOR` suspending
  with live non-empty operand stacks across `YIELD_VALUE`).
- **Hybrid mutated-bytecode:** Takes a compiled high-level source case and applies 1..3 validity-preserving bytecode
  mutations (`nop_pad`, `extended_arg`, `copy_swap`, `pad_locals`, `dead_block`, `borrow_rewrite`, `exc_wrap`,
  `irreducible_edge`), then re-verifies static stack soundness before execution.
- **Malformed decode-only (`bc_malformed`):** Generates deliberately corrupted `CodeType` objects (bad jumps, bad
  exception tables, truncated varints, random opcodes `< MIN_INSTRUMENTED_OPCODE`) and feeds them ONLY to
  `paal.bytecode.decoding.decode()` and `paal.hir.runtime.compiling.build_graph()` (never `ceval`), asserting clean
  fail-closed refusals (`UnsupportedError` / `ExceptionTableError` / `HirUnsupportedError` / `ValueError`).

Adding custom profiles (e.g., future `paal`-specific idioms) requires no changes to the fuzzer core:

```python
from paal.tests.fuzz import DEFAULT_REGISTRY, SourceProfile

DEFAULT_REGISTRY.register(SourceProfile(
    name='paal_idioms',
    weight=1.0,
    generate=my_generator_fn,  # (rng: random.Random) -> str
))
```

---

## 3. Usage & Overnight Recipes

Keep `--jobs` at or below half your available cores (each active slot runs 1 target worker plus its background JIT
thread; `--jobs 4` fits cleanly within an 8-vcore budget):

```bash
# Default overnight differential campaign (ceval vs hir + rote + sampled forcing + bizarre bytecode + mutations)
./python -m paal.tests.fuzz run --out /tmp/paal-fuzz --jobs 4

# Core + arm64 cross-arch + malformed bytecode lane
./python -m paal.tests.fuzz run --out /tmp/paal-fuzz --jobs 4 \
    --modes hir,rote --cross-arch --malformed --bytecode-rate 0.35 --mutation-rate 0.35

# Dedicated 2-process cross-ASLR Vault reload campaign
./python -m paal.tests.fuzz run --out /tmp/paal-fuzz-vault --jobs 4 --modes hir-vault --timeout 60

# Extended modes + free-threaded chaos (great under TSan/ASan builds too)
./python -m paal.tests.fuzz run --out /tmp/paal-fuzz-ext --jobs 4 \
    --modes hir-hookless,hir-nodirect,hir-selfaccel --threads --timeout 90

# Everything at once
./python -m paal.tests.fuzz run --out /tmp/paal-fuzz-all --jobs 4 --all-modes --timeout 90

# Pure malformed bytecode decoder/lifter fuzzing (~950 cases/sec on 4 slots)
./python -m paal.tests.fuzz run --out /tmp/paal-fuzz-mal --jobs 4 --modes malformed --malformed --no-shrink

# Inspect progress, replay a saved finding, or shrink one further
./python -m paal.tests.fuzz stats /tmp/paal-fuzz
./python -m paal.tests.fuzz replay /tmp/paal-fuzz/findings/<fingerprint>
./python -m paal.tests.fuzz shrink /tmp/paal-fuzz/findings/<fingerprint> --timeout 180
./python -m paal.tests.fuzz show --seed 42 --profile oop
./python -m paal.tests.fuzz list
```

Each unique finding directory under `<out>/findings/<fingerprint>/` stores:
- `case.json` - serialized `FuzzCase`
- `meta.json` - fingerprint, seed, profile, mode, failure kind, standalone confirmation flag, occurrence count
- `finding.json` - full canonical phase outcomes, detail diff, stderr, and captured HIR graph dumps
- `source.py` (or `bytecode_spec.json`), `repro.py` (self-contained runnable reproducer), `stderr.txt`, `graph.txt`
- `minimized.py` + `minimized_case.json` (when auto-shrinking succeeds within budget)
- `batch_history.json` (if a finding reproduced in a persistent batch worker but not standalone)

---

## 4. Burn-In Campaign Summary

Platform: Linux `amd64`, CPython `3.15.3t` (`--disable-gil`, non-sanitizer build), capped strictly at `--jobs 4`
(<= 8 vcores).

| Campaign | Modes & Flags | Wall Time | Cases | Rate | Compiled | Deopts | Coverage | Unique Findings |
|---|---|---:|---:|---:|---:|---:|---|---:|
| **A (Core)** | `hir`, `rote`, `malformed`, `--cross-arch`, forcing 30% | 309s | 68 | 0.22/s | 1,430 | 5,377 | 128 HIR ops, 224 pairs, 43 rote forms, 86 bytecodes, 49 frameless, 32 unboxed | **0** |
| **B1 (Vault #1)** | `hir-vault` (2-process cross-ASLR reload, seed 2002) | 321s | 25 | 0.08/s | 345 | 2,403 | 57 HIR ops, 88 pairs, 86 bytecodes, 374 vault hits, 52 saves | **1 wrong-code + 2 load-err** |
| **B2 (Extended + Threads)** | `hir-hookless`, `hir-nodirect`, `hir-selfaccel`, `--threads` | 229s | 22 | 0.10/s | 917 | 5,316 | 138 HIR ops, 279 pairs, 84 bytecodes, 32 frameless, 19 unboxed | **0** |
| **C (Malformed)** | `malformed` (decode + `hir.build_graph`, seed 4004) | 90s | 85,492 | 946.1/s | - | - | 85,492 malformed `CodeType`s, 0 segfaults, 0 HIR lifter crashes | **2 decode `IndexError`s** |
| **D (Bizarre Bytecode)** | `hir`, `rote`, `bc_{cfg,exc,ops,gen}`, 50% mut, 35% forcing, `--cross-arch` | 182s | 155 | 0.85/s | 1,008 | 4,536 | 68 HIR ops, 109 pairs, 14 rote forms, 58 bytecodes, 41 frameless, 28 unboxed | **0** |
| **E (Vault #2)** | `hir-vault` (seed 6006, benign `load_failures` excluded) | 224s | 27 | 0.12/s | 318 | 1,657 | 52 HIR ops, 84 pairs, 83 bytecodes, 364 vault hits, 46 saves | **3 wrong-code mismatches** |

Notable highlights:
- `hir` (default, `hir-hookless`, `hir-nodirect`, `hir-selfaccel`), `rote`, sampled `Forcing(leave/side)` +
  `observed=True`, `arm64` cross-arch backend assembly, multi-threaded chaos, and 155 consecutive
  bizarre/irreducible/mutated bytecode cases achieved **0 failures and 0 `ceval` skips**.
- As anticipated, `paal.hir.vault` immediately surfaced a severe silent wrong-code miscompilation bug (plus a spurious
  cross-reference load failure from the exact same root cause), and 85,492 malformed bytecode cases surfaced two
  fail-closed `IndexError` gaps in `paal.bytecode.decoding.decode()`.

Per instructions, **none of the discovered `paal` bugs were fixed in this session**; all findings are documented below
for follow-up.

---

## 5. Discovered `paal` Bugs (Fixed - See Section 7)

### Bug 1 [CRITICAL - Silent Wrong-Code Miscompilation]: `paal.hir.vault` tautological global validation

- **Engine mode:** `hir-vault` (2-process cross-ASLR save + reload)
- **Standalone confirmed:** Yes (100% deterministic across fresh subprocesses)
- **Fingerprints & seeds discovered:**
  1. `hir_vault_mismatch_8e19396930d8` - profile `generators`, seeds `2002006873` and `6007178123`:
     in Process 2 (`G_MULT = 3`), `chain_coro` (inlining `sync_coro(1)`) silently returned `8` (`1 * 7 + 1`) instead of
     `4` (`1 * 3 + 1`) after Process 1 had mutated `G_MULT = 7` and persisted the recompiled artifact.
  2. `hir_vault_mismatch_3873a48cce2c` - profile `calls`, seed `6006322884`:
     in Process 2 (`OFFSET = 8`), `ub_mid`->`ub_leaf` silently returned `18` instead of `16` and `chain_3`->`chain_0`
     silently returned `7` instead of `5` after Process 1 had mutated `OFFSET = 10`.
  3. `hir_vault_mismatch_076c66ce66e4` - profile `kitchen_sink`, seed `6006066812`:
     in Process 2 (`K_G = 5`), `ks_fn3` silently returned `45` instead of `39` (+6 = `11 - 5`) after Process 1 had
     mutated `K_G = 11`.

- **Root cause (`paal/hir/vault/refs.py:1037-1060`):**
  In `RefSymbolizer.symbolize()`, Step 11 (`own_globals` dict scan via `_find_in_dict` / `_find_in_own_globals_deep`)
  runs **before** Step 12 (`Primitives`: small `int`s, interned `str`s, etc.).
  Because CPython interns/immortalizes small integers (`-5..256`), when Process 1 compiles a function that reads a
  watched global `G_MULT = 7` (folding immediate `7` directly into machine `.text`) and serializes:
  - `DepGlobalSpec(globals_ref=ModuleDictRef(mod), name='G_MULT', expected_ref=...)`
  - `GlobalValueCheck(globals_dict=ModuleDictRef(mod), name='G_MULT', expected=...)`
  `symbolize(7)` finds `id(7) == id(own_globals['G_MULT'])` in Step 11 and emits:
  ```python
  GlobalValueCheck(
      globals_dict=ModuleDictRef(module='...'),
      builtins_dict=SingletonRef(name='builtins.dict'),
      name='G_MULT',
      expected=DictItemRef(owner=ModuleDictRef(module='...'), key='G_MULT'),
  )
  ```
  instead of `expected=PrimitiveRef(kind='int', data=7)`.
  In Process 2 (where `mod.G_MULT == 3`), `validate_all` evaluates `mod['G_MULT'] is mod['G_MULT']` (`3 is 3` ->
  **tautologically `True`**!), `DepSet.watch_global` registers a watch on `3`, and `vault` attaches Process 1's machine
  code with immediate `7` still baked into `.text`, silently computing wrong answers!
  Note: even for non-primitive objects reassigned at runtime, `GlobalValueCheck` and `DepGlobalSpec` should never allow
  `expected` to resolve via `DictItemRef(same_globals_dict, same_name)`.

- **How to reproduce (CLI):**
  ```bash
  ./python -m paal.tests.fuzz run --out /tmp/repro-v1 --modes hir-vault \
      --profiles generators --cases 1 --seed 6007178123
  ```
- **Minimal standalone reproducer sketch:**
  ```python
  # Module `m.py` loaded in both Process 1 and Process 2 with shared vault cache_dir:
  G_MULT = 3
  def f(x):
      return x * G_MULT + 1
  # Process 1: warm f(1) -> 4; mutate G_MULT = 7; warm f(1) -> 8 (vault saves recompiled artifact with baked 7).
  # Process 2: fresh import of m (G_MULT = 3); warm f(1) -> vault reloads Process 1's artifact -> silently returns 8!
  ```

---

### Bug 2 [MEDIUM - Spurious Load Failure]: `paal.hir.vault` serializing small ints as unrelated `co_consts`

- **Engine mode:** `hir-vault`
- **Standalone confirmed:** Yes (profile `oop`, seeds `2002735556` and `2002416292`)
- **Symptom:** On Process-2 reload, `CachingHirEngine.stats.load_failure_reasons` records
  `{'resolve failed for FieldPlanCheck': 2}` (falling back to a cache miss + recompile).
- **Root cause (same Step 11 vs Step 12 ordering bug in `paal/hir/vault/refs.py:1037-1060`):**
  In `oop`, `@dataclass class RecDC` has field `b: object = 1`. When `vault` serializes `FieldPlanCheck(RecDC, attr='b',
  has_default=True, default=1)`, small int `1` is not a direct value in `own_globals`, so Step 11 falls into
  `_find_in_own_globals_deep(1)` and matches `SlotNode.bump.__code__.co_consts[0]` (which happened to be `1` on the
  monkey-patched closure installed by `mutate_state(1)` in Process 1):
  ```python
  FieldPlanCheck(
      cls=DictItemRef(owner=ModuleDictRef(module='...'), key='RecDC'),
      attr='b',
      has_default=True,
      default=TupleItemRef(
          owner=InstanceSlotAttrRef(
              owner=FuncCodeRef(func=TypeAttrRef(owner=..., attr='bump'), expected_digest=b'...'),
              attr='co_consts',
          ),
          index=0,
      ),
  )
  ```
  In Process 2, `SlotNode.bump` has its original un-patched code digest, so `FuncCodeRef` raises `ResolveError` and
  valid artifacts for unrelated functions referencing `RecDC.b` fail to load. Moving Step 12 (`Primitives`) ahead of
  Step 11 (`own_globals` scan) fixes both Bug 1 (for primitives) and Bug 2 simultaneously.

---

### Bug 3 [LOW - Fail-Closed Gaps]: `paal.bytecode.decoding.decode()` leaks raw `IndexError` from `dis`

- **Engine mode:** `malformed` (compile-only decode lane)
- **Standalone confirmed:** Yes (299 occurrences across 85,492 malformed `CodeType` inputs in Campaign C)
- **Fingerprints & exact tracebacks:**
  1. `malformed_malformed_crash_8fdde2d423b2` (153/85,492 cases, e.g. seed `4005861239`):
     - `paal/bytecode/decoding.py:144` (`_decode_raw`) -> `dis.py:797` -> `dis.py:626` -> `dis.py:731`
       (`_get_name_info`): `IndexError: tuple index out of range` when malformed bytecode (e.g. via `EXTENDED_ARG` or
       packed local opargs) indexes past `co_varnames`, `co_names`, or `co_consts`.
  2. `malformed_malformed_crash_16853826fe97` (146/85,492 cases, e.g. seed `4009831911`):
     - `paal/bytecode/decoding.py:144` (`_decode_raw`) -> `dis.py:797` -> `dis.py:652`:
       `argrepr = _special_method_names[arg]` -> `IndexError: list index out of range` when malformed `LOAD_SPECIAL`
       carries an oparg `>= len(opcode._special_method_names)`.
- **Expected behavior:** Wrap `IndexError` from `code_instructions(code)` in `paal/bytecode/decoding.py:_decode_raw()`
  and raise `UnsupportedError` so malformed bytecode always fails closed cleanly.
- **Note on CPython 3.15.3t:** Raw `CodeType` objects containing opcode bytes `>= opcode.MIN_INSTRUMENTED_OPCODE` (236)
  with `_co_monitoring == NULL` segfault CPython itself in `_Py_GetBaseCodeUnit` upon reading `code.co_code`. The
  malformed generator restricts random opcode bytes to `< MIN_INSTRUMENTED_OPCODE` so Lane 3 tests `paal` rather than
  CPython's `CodeType` constructor.

---

## 6. Fuzzer Refinements Made During Burn-In

The burn-in also caught and fixed four fuzzer-harness issues (all strictly inside `paal/tests/fuzz/`):

1. **`set_thread_disabled` leak in `taps.py`:** `run_forcing_sweep` and `run_cross_arch_check` previously reset
   `set_thread_disabled(False)` in `finally:` blocks, leaking JIT enablement back into harness code in persistent
   workers. Fixed to keep `set_thread_disabled(True)` across all tap operations.
2. **Forcing & cross-arch per-case budgeting:** Budgeted `forcing_max_sites` (default 4) across the module rather than
   per target and restricted `run_cross_arch_check` to the non-host arch on up to 3 sampled targets, improving core
   burn-in throughput >3x (`0.07/s -> 0.22/s`) and eliminating false 45s timeouts.
3. **Bytecode mutator loop termination (`mutators.py`):** Removed an ad-hoc `BINARY_OP` oparg flip in
   `mutate_bytecode_case` that could turn a loop counter decrement into an increment (`ceval` hang), bringing the
   250-case `ceval` sanity check and all subsequent burn-in campaigns to 0 `ceval` skips.
4. **Vault error filtering & standalone `repro.py`:** Removed benign fail-closed `stats.load_failures` (expected when
   `mutate_state` monkey-patches methods in Process 1 and `FuncCheck` rejects stale artifacts in Process 2) from
   `EngineTap.collect_errors()`, keeping `HirError` and `VaultError` (`_cache_errors`), and updated
   `render_repro_script` to dispatch `mode.vault` findings via `run_vault_roundtrip`.

---

## 7. Fixes & Post-Fix Verification

All three bugs documented in Section 5 have now been fixed and verified:

1. **Vault canonical ref symbolization & fallback hint priority (`paal/hir/vault/refs.py`):**
   - Added `_is_canonical_primitive()` (small `int`s in `[_SMALL_INT_LO, _SMALL_INT_HI)` and already-immortal interned
     `str`s) and promoted Step 1b ahead of `_hints` and `own_globals` scans. Canonical primitives are never seeded into
     `_hints`, `_fallback_hints`, or callee `hint_code_consts`, fixing both Bug 1 (for small ints / interned strings)
     and Bug 2 (`FieldPlanCheck` default small ints no longer aliasing to unrelated `co_consts`).
   - Split mutable-dict provenance hints (`hint_global_lookup` and `hint_function` global scans) into `_fallback_hints`,
     consulted only at Step 10d after canonical `ModuleRef` / `QualnameRef` / `TypeAttrRef` / `FuncCodeRef` resolution,
     so aliased functions, classes, and enums always validate against their canonical identities.
2. **Non-tautological constant & type validation (`paal/hir/vault/{validation,artifact,reloc}.py`):**
   - Added `ValueEqualCheck(target, expected)` with 100% side-effect-free exact-type/bit-pattern validation covering
     non-small `int`s, `float`s (exact IEEE-754 bits distinguishing `-0.0` vs `+0.0`), `str`, `bytes`, `tuple`,
     `frozenset`, `frozendict`, and `ObjTypeRef(oref)` exact runtime type checks on dynamic global/cell slots.
   - Prevents stale reloads not only for small ints but also for mutated big ints, floats, strings, frozendicts,
     aliased callables, and swapped opaque object types.
3. **Malformed bytecode fail-closed decoding (`paal/bytecode/decoding.py`):**
   - Wrapped `next(iter(code_instructions(code)))` in `_decode_raw()` to catch `(IndexError, KeyError, ValueError)` from
     CPython's `dis` iterator and raise `UnsupportedError('bad_bytecode', ...)`.

### Verification

- **Lint & typecheck:** `flake8 -j 8 paal`, `RAYON_NUM_THREADS=8 ruff check paal`, and `mypy paal` (895 source files)
  all exit 0.
- **Unit & soundness regression tests:** Added `test_refs_canonical_primitives_and_fallback_priority`
  (`paal/hir/vault/tests/test_unit.py`), `test_mutated_globals_reject_stale_vault_artifacts_cross_process`
  (`paal/hir/vault/tests/test_soundness.py`), and `test_malformed_opargs_fail_closed`
  (`paal/bytecode/tests/test_decoding.py`). Full `paal/bytecode/tests/` + `paal/hir/vault/tests/`: **64/64 passed**.
- **Fuzzer re-verification (4 slots):**
  - `malformed` (`seed=4004`, 45s): **46,504 / 46,504 passed** (1,023/s, 0 findings; previously 299 `IndexError`s).
  - `hir-vault` (`seed=6006`, 3m): **36 / 36 passed** (546 vault hits, 86 vault saves, 516 compiles, 2,472 deopts,
    0 findings; previously 3 unique silent wrong-code mismatches).
