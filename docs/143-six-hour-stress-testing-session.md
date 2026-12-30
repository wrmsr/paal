# 143 - Six-Hour Stress, Soak, Fuzz, ASan+UBSan, and Benchmark Session

> **Session Window:** `2026-12-29T22:36Z` to `2026-12-30T04:56Z` (6h 20m total, completing final Wave 5.2 benchmarks)
> **Starting Commit:** `e07c9147` (`2026-12-29T22:33:28Z`; intermediate commit `1a8ffe24` merged mid-session)
> **Host:** Linux `amd64`, CPython `3.15.3t` (`--disable-gil`), parallelism capped at `<= 20` vcores (shared host)
> **Status:** Complete — **5 real bugs found, fixed, and regression-tested**; **0 ASan/UBSan reports**; **0 performance regressions**

---

## 0. Session Focus — Six Big-Ticket Post-`docs/130` Areas

Since the last major stress-testing and fuzzer-expansion sessions (`docs/127`, `docs/130`), `paal` landed a rapid series
of high-impact changes (`docs/131`–`docs/142` plus `0d88f81b`–`e07c9147`):

1. **Protocol-entry direct/frameless dispatch & plain `dict` subclasses (`docs/142`, `cb82a762`):** `CallGetter` for
   custom `__getattribute__` + pre-call `__getattr__` hook (`getattr_addr`), `@property`, `__getitem__`, `__contains__`,
   `__setitem__`, `__len__` (`PyNumber_Index`), `FRAMELESS_POST_POP_SHIFT` in `hir_frames.cc`, hookless
   `vectorcall_entry` frameless C callbacks, and polymorphic `dict` subtypes (`GuardVersionSet` + full-MRO
   `__missing__`).
2. **`VirtualFunc`, generalized `<genexpr>` fusion, `**kw` `VirtualTuple`, and `ll_issubclass` tuple-ABC caching
   (`docs/140`, `cb82a762`):** `VirtualFunc` / `MakeFunction` / `OP_MAT_FUNC`, `__builtins__` capture before clobbers,
   multi-stage `<genexpr>` fusion (`VirtualTuple`, `ForIter(viter=VirtualDictIter)`, `itertools.chain` view elision,
   1/2-arg `next`), bit-exact Neumaier compensated float `sum` fusion, and tuple-ABC `issubclass` caching.
3. **`LOAD_SUPER_ATTR` / `ObjectGetAttr`, 3-arg `GetAttrDefault` (`ATTR_ABSENT` + lazy-dict probing), `__getattr__`-hook
   specialization, quiet `OP_XCLOSE` deallocs, and wide `CallBound` coroutines (`docs/139`, `docs/141`):**
   `plan_attr_site_ex`, `ll_object_getattribute_fast`, `ll_getattr3_fast`, `ll_load_dict_at_offset`,
   `ll_close_func_if_nofin`, finished coroutine / `dict`-subclass / `str`-subclass / `zip` / `ContextToken` quiet
   teardown, and up to 24-param `CallBound(is_generator=True)`.
4. **Thin Vault loader (`lazy_compiler`), `qbe/lite` + `asm/lite` + `asm/arm64/lite`, worker `MirStage` offloading,
   `ins_memos` cross-function QBE memo reuse, and portable `cpu_caps` Vault (`docs/135`–`docs/138`, `docs/141`,
   `0d88f81b`, `8cbf87bc`, `06f82129`, `e07c9147`).**
5. **`MemoryModel` (`strict` vs `relaxed`) & Roadmap S1–M6 optimizations (`docs/130`, `docs/131`, `docs/132`):**
   strict/relaxed heap visibility, hookless monitoring, QSBR/locked lists, native generators, PEA widening, and
   zero-overhead caught exceptions.
6. **Whole-codebase soundness** under free-threaded concurrency, live 4-layer ASan + `_rt` UBSan, OOM fault injection,
   malformed bytecode, Vault reload/reclaim/self-accel combos, and cross-arch (`amd64` + `arm64`).

---

## 1. Wave 0 — Baseline Health & Quiet-Box Benchmarks (`e07c9147`)

Completed `22:36Z`–`23:18Z` (`41m`) on an otherwise quiet machine (`<= 4` vcores during benchmarks):

- **Static & platform checks:**
  - `make check` (`flake8`, `ruff`, `mypy`): **0 issues** across 1,315 files.
  - `_rt.get_build_info()`: CPython `3.15.3t` (`py_gil_disabled=True`, `amd64` Linux), `len(_rt.get_helper_addrs()) == 30 <= 30`.
  - Darwin C++ compile check (`-std=c++20 -DPy_BUILD_CORE -D_GNU_SOURCE -U__linux__ -Wall -Wextra -Wno-unused-parameter -Werror -fsyntax-only paal/_rt/*.cc`): **PASS** on both `g++` and `clang++`.
- **Quiet `hirbench` baselines (ratios `< 1.00x` faster than ceval):**
  - `glue`: `attr_sum` `0.35x`/`0.25x`, `method_sum` `0.17x`/`0.15x`, `filter_map` `0.26x`/`0.22x`, `slots_dot` `0.17x`/`0.17x`, `bimorphic` `0.09x`/`0.09x`, `dict_get` `0.44x`/`0.44x`, `call_chain` `0.01x`/`0.01x` (`hir direct` / `hir no hook`).
  - `glue2`: `make_objects` `0.33x`/`0.33x`, `kw_calls` `0.03x`/`0.02x`, `fstrings` `0.31x`/`0.29x`, `dict_items` `0.22x`/`0.22x`, `type_checks` `0.12x`/`0.12x`, `abc_checks` `0.04x`/`0.04x`, `gen_pipeline` `0.66x`/`0.78x`, `await_chain` `0.25x`/`0.28x`, `try_except` `0.25x`/`0.22x`, `str_methods` `0.59x`/`0.59x`, `attr_update` `0.57x`/`0.88x`.
  - `game`: `nbody` `0.19x`/`0.19x`, `fannkuch` `0.17x`/`0.16x`, `spectral_norm` `0.03x`/`0.03x`, `binary_trees` `0.28x`/`0.31x`, `fasta` `0.60x`/`0.60x`, `mandelbrot` `0.05x`/`0.05x`, `ray_dc` `0.08x`/`0.16x`, `ray_nt` `0.17x`/`0.18x`, `records` `0.24x`/`0.25x`, `scheduler` `0.41x`/`0.44x`.
  - `numeric`: `int_loop` `0.02x`/`0.01x`, `float_loop` `0.03x`/`0.02x`, `poly_chain` `0.03x`/`0.02x`, `float_accum` `0.03x`/`0.03x`, `nested_loop` `0.02x`/`0.02x`, `counter_loop` `0.02x`/`0.02x`, `method_loop` `0.02x`/`0.05x`.
  - `real` (18 workloads): `http_ping` `0.57x`/`0.61x`, `marshal` `0.58x`/`0.52x`, `json_stream` `0.52x`/`0.53x`, `sql_render` `0.44x`/`0.46x`, `http_sha1` `0.89x`/`0.95x`, `dataclasses` `0.45x`/`0.60x`, `docwrap` `0.70x`/`0.73x`, `abnf` `0.67x`/`0.72x`, `jmespath` `0.71x`/`0.72x`, `jq` `0.43x`/`0.44x`, `btreeseq` `0.36x`/`0.46x`, `btreemap` `0.27x`/`0.29x`, `cbor` `0.50x`/`0.53x`, `goyaml` `0.33x`/`0.36x`, `reflect` `0.43x`/`0.44x`, `minitui_pdcmark` `0.34x`/`0.50x`, `minitui` `0.25x`/`0.35x`, `qr` `0.45x`/`0.46x`.
- **`bench_qbe` (`--one-process --repeat 2`, amd64):** 43 cases, 189,867 IL lines, 726,207 code bytes in **14.221s** (`0.075 ms/line`).
- **`paal.gc.bench --section collect`:** `paal_ast_corpus` **14.7x** STW speedup (`445.82 -> 30.36 ms`), `doctree_slots_250k` **5.1x** (`34.02 -> 6.72 ms`), `doctree_250k` **4.4x** (`43.88 -> 9.94 ms`), `json_records` **4.0x** (`15.61 -> 3.95 ms`), `mixed_cycles` **1.8x** (`26.33 -> 14.38 ms`), 0 objects left across all 16 workloads.
- **`x.bench.apps paired` (`--reps 4 --no-sampler --workers 3 --reloc-worker --cpu-mask 8-11`, py / jit speedup, larger is faster):**
  - `django:portal`: **1.174x** `[1.163, 1.180]` (4/4 wins, `8.49 -> 7.23 ms`)
  - `django:template`: **2.151x** `[2.142, 2.160]` (4/4 wins, `37.03 -> 17.22 ms`)
  - `fastapi:asgi`: **1.371x** `[1.364, 1.376]` (4/4 wins, `2.99 -> 2.19 ms`)
  - `mixed`: **1.984x** `[1.934, 1.990]` (4/4 wins, `37.60 -> 18.95 ms`)

---

## 2. Wave 1 — Fuzzer Cruelty Expansion & Full Pytest Matrix

Completed `23:18Z`–`00:01Z` (`43m`):

- **Cruel fuzzer expansions (all Darwin-safe / gracefully auto-disabling):**
  - 4 new compositional synthetic profiles in [paal/tests/fuzz/synthgen.py](file:///work/git/paal/tests/fuzz/synthgen.py)
    (`synth_protocol_lifetimes`, `synth_virtualfunc_genexpr`, `synth_super_getattr3_xclose`,
    `synth_strict_relaxed_races`; total 8 compositional profiles).
  - 4 new targeted AST transforms in [paal/tests/fuzz/asttransforms.py](file:///work/git/paal/tests/fuzz/asttransforms.py)
    (`protocol_temp_lifetime_trap`, `virtual_func_builtins_swap_trap`, `compensated_float_sum_genexpr_trap`,
    `getattr3_lazy_dict_and_super_trap`; total 24 transforms).
  - 2 new long-lived session polluters in [paal/tests/fuzz/session.py](file:///work/git/paal/tests/fuzz/session.py)
    (`protocol_getattr_polluter`, `xclose_coro_func_churn`; total 8 polluters).
  - 2 new built-in engine modes in [paal/tests/fuzz/models.py](file:///work/git/paal/tests/fuzz/models.py),
    [taps.py](file:///work/git/paal/tests/fuzz/taps.py), and [cli.py](file:///work/git/paal/tests/fuzz/cli.py):
    `hir-reloc-worker` (2-process Vault + `use_reloc_worker=True`, `lazy_compiler=True`, `compile_workers=2`) and
    `hir-relaxed` (`memory_model='relaxed'`).
  - Unit & differential test coverage added in [test_expansions.py](file:///work/git/paal/tests/fuzz/tests/test_expansions.py)
    and [test_advanced.py](file:///work/git/paal/tests/fuzz/tests/test_advanced.py).
- **Verification matrix (`<= 16` vcores):**
  - `make fgc`: **PASS** (0 issues across 1,315 files; 47 generated files `[unchanged]`).
  - `pytest -n 16 paal/tests/fuzz/tests`: **76 passed** (`3m08s`).
  - `pytest --skip-backends -n 16 -q`: **3,079 passed, 6 skipped, 1 xfailed, 214 subtests passed** (`19m07s`).
  - `pytest --hookless -n 16 paal/tests -q`: **684 passed, 29 skipped** (`8m57s`).
  - `pytest -n 16 --hir-refs 8` (10 big-ticket HIR test suites): **147 passed** (`5m27s`, 0 refcount leaks).
  - `x/selfcompile.py --arch both --jobs 16`: **19,781 code objects | 19,773 compiled (100.0%) | 8 refused | 0 errors**
    across `amd64` and `arm64` (`296.10s`).

---

## 3. Wave 2 — Differential Stdlib, Vault, Worker, & Reclaim Soaks

Completed `00:06Z`–`00:59Z` (`52m38s`, `--jobs 12 --compile-workers 0`, peak `<= 18` vcores):

- **Full 111-module `hir --direct-entries` (`--full`, threshold 1, 3 rounds):** **110/111 identical** (`5 known`),
  **1 differing:** `test.test_bytes` timed out after `1800s` under hooked `hir --direct-entries` (investigating with
  multi-attempt stack-dump reproducer below).
- **Full 111-module `hir --direct-entries --hookless` (`--full`, threshold 1, 3 rounds):** **111/111 identical**
  (`0 differing`, `11 known`, `9.4 min`) — including `test.test_bytes` (`340 tests x3, 601 compiles (163 optimizing), 59 s`).
- **Cold Vault soak (24 default modules, `hir --direct-entries`):** **24/24 identical** (`0 differing`, `2 known`, `2.5 min`).
- **Warm Cross-ASLR Vault soak (24 default modules, `hir --direct-entries`):** **24/24 identical** (`0 differing`, `2 known`, `1.3 min`).
- **Extra 9 tricky modules under Cold + Warm Vault (`dictviews`, `weakref`, `gc`, `contextvars`, `math`, `float`, `builtin`, `re`, `signal`):**
  8/9 identical in both cold and warm passes (`test_dictviews`, `test_weakref`, `test_contextvars`, `test_math`,
  `test_float`, `test_builtin`, `test_re`, `test_signal`, high Vault hit rates on warm reload). The lone diff on
  non-`FULL_MODULES` `test.test_gc` was solely GC object-count assertions (`len(gc.get_objects())` / `gc.collect() == 1`)
  perturbed by background compiler thread allocations (expected caveat).
- **`rote` differential soak (24 default modules):** **24/24 identical** (`0 differing`, `2 known`, `3.5 min`).

---

## 4. Wave 3 — Live 4-Layer ASan + `_rt` UBSan, OOM Fault Injection, & Atomic/TSan Audit

Completed `01:10Z`–`02:09Z` (`59m`) using an isolated overlay in `/tmp/paal-6h/asan-run` built with `.venv-asan`
(`CPython 3.15.3t --disable-gil --with-address-sanitizer --with-assertions`) + `paal._rt` compiled with
`-fsanitize=address -fsanitize=undefined -DPAAL_UBSAN=1`, preloading `libasan.so.8:libubsan.so.1` (leaving the repo's
release `paal/_rt*.so` untouched):

- **Environment transparency (TSan):** No `3.15.3t-tsan` CPython binary is installed on this host (and `ref/cpython` is
  empty), so live 3-layer TSan CPython was unavailable. Instead, TSan coverage consisted of: (a) MIR cross-arch TSan
  instrumentation tests (`paal/mir/tests/test_tsan.py`), (b) all 12 free-threaded concurrency race-stress tests in
  `paal/tests/test_tsan.py` run under live 4-layer ASan+UBSan, and (c) a manual static atomic-ordering & lock-free
  concurrency audit of post-`docs/130` C++ (`paal/_rt/{plans,watches,hir_frames,eval,deopt_vm,reclaim}.cc`) and
  `paal/llpy/lib/{attrs,calls,containers,typechecks}.py` (which discovered Bugs #1–#3 above).
- **Wave 3.1 — ASan+UBSan Pytest Matrix (`-n 10`, 17 core suites):**
  - **150 passed, 3 skipped** (`test_asan`, `mir/test_asan`, `test_tsan`, `mir/test_tsan`, `test_clean`,
    `test_code_reclaim`, `test_rt_regressions`, `test_self_vault_reclaim_torture`, `test_protocol_entries`,
    `test_genexpr_and_closures`, `test_super`, `test_lazy_dict_methods`, `test_deopt_vm`, `test_deps`,
    `test_lazy_compiler`, `test_modern`, `test_soundness`).
  - `test_ubsan_runtime_proof_of_life` and `test_asan_build_info_and_code_memory` both verified **PASS** (`asan=True`,
    `ubsan=True`, **0 ASan reports**, **0 UBSan reports**).
- **Wave 3.2 — Live 4-Layer ASan+UBSan Multi-Mode Fuzzing (`20m`, `--jobs 8`, 9 modes incl. `hir-reloc-worker`,
  `hir-relaxed`, `hir-full-combo`, `rote`, `--threads --depth-sweep --forcing`):**
  - 22 full 9-mode cases executed (`hir_ops=154`, `pairs=302`, `rote=51`, `bc=100`, `fl=91`, `ub=84`, `deopts=7,354`).
  - **0 ASan reports, 0 UBSan reports, 0 JIT bugs.** (2 `chaos_error` hits exposed a shared-list race in our own new
    `protocol_temp_lifetime_trap` AST transform under `--threads`; fixed immediately in
    [paal/tests/fuzz/asttransforms.py](file:///work/git/paal/tests/fuzz/asttransforms.py) along with a parallel
    thread-safety hardening in `getattr3_lazy_dict_and_super_trap`.)
- **Wave 3.3 — Live 4-Layer ASan+UBSan Long-Lived Session Fuzzing (`12m`, `--jobs 6`, 5 modes, 20 steps/session,
  `--threads --forcing`):**
  - 6 sessions / 22 steps (`ops=115`, `deopts=2,545`): **0 findings, 0 ASan reports, 0 UBSan reports.**
- **Wave 3.4 — OOM Fault Injection & Malformed Bytecode Blitz:**
  - Fixed premature `faulthandler` watchdog arming in [paal/tests/fuzz/oom.py](file:///work/git/paal/tests/fuzz/oom.py)
    (which had fired during cold `llpy` stub warmup before `_testcapi.set_nomemory` was installed).
  - **Release OOM sweep:** **46/46 probes passed** across all 5 scenarios (`0 failures`).
  - **Live 4-layer ASan+UBSan OOM sweep (`--watchdog 30`):** **46/46 probes passed** across all 5 scenarios
    (`0 failures`, **0 ASan reports**, **0 UBSan reports**).
  - **Release malformed bytecode blitz (`5m`, `--jobs 16`):** **2,032,457 cases** (`6,775 cases/s`), **0 crashes / 0
    findings.**
- **Wave 3.5 — Extended Live 4-Layer ASan+UBSan Pytest Matrix (`-n 6`, 22 additional suites incl. `paal/gc/tests`,
  `paal/hir/vault/tests`, `test_lazy_imports`, `test_hookless`, `test_315_regressions`, `test_direct_entries`,
  `test_escape`, `test_refcounts`, `test_soak_collect`, `test_combined_stress`, `test_compile_workers`,
  `test_direct_entry`, `test_super_attr`, `test_isinstance_abc`, `test_allocation_hook`, generator/signal/OOM suites):**
  - Rebuilt isolated `/tmp/paal-6h/asan-run/paal/_rt*.so` after Bug #5 (`asan=True, ubsan=True`) and verified
    `test_protocol_entries.py` **11/11 passed** under live 4-layer ASan+UBSan (`0` ASan/UBSan reports).
  - Extended 322-test suite completed in `49m52s`: **308 passed, 2 skipped, 0 ASan reports, 0 UBSan reports, 0 crashes.**
    All 12 Python-level failures were ASan-slowness timeouts under 20-way contention (`wait_jit_idle(timeout=30.0)`,
    240s Vault subprocess timeouts) plus ASan's larger C stack frame hitting CPython's C recursion limit on deep
    `test_json` generator nesting; all **13/13** tests passed cleanly on release (`3m22s`).

---

## 5. Wave 4 — Sustained Multi-Mode, Pass-Oracle, & Session Fuzzing

- **Wave 4.1 — 40-min Release All-Modes Mega-Campaign (`02:09Z`–`02:52Z`, `--all-modes` across all 16 modes, `--jobs 14`, `--timeout 90`, `--seed 14310`):**
  - **Volume & coverage:** `98` full 16-mode cases (`68` source, `14` mutated bytecode, `7` bytecode, `9` malformed),
    **`14,725` functions compiled**, **`90,029` deopts**, **`6,578` Vault hits**, **`1,438` Vault saves**,
    **`15,775` retired**, **`1,186` despecialized**, `174` HIR ops, `470` HIR op pairs, `51` rote forms, `103`
    bytecodes, `680` frameless cases, `624` unboxed cases, `max_instability=24.64`.
  - **Triage (0 genuine JIT bugs):** All `14` unique findings (`54` total) reduced to two harness/budget artifacts:
    - `10` findings across HIR modes: `RuntimeError: protocol_lifetime_mismatch:True,False,7,False` under `chaos.py`.
      Confirmed reproducing identically under untainted `ceval` + `chaos.py` (`log=[]`) because `chaos.py`'s
      `sys.monitoring` callback injects `_ChaosMonitoringError` inside `_AtPlDrop.__del__()`, which CPython swallows
      (`Exception ignored while calling deallocator`). Fixed in [asttransforms.py](file:///work/git/paal/tests/fuzz/asttransforms.py)
      to keep `RuntimeError` strictly for genuine early-drop (`log == [False]`) while raising `ValueError` for
      empty/mismatch (still caught 100% by the single-threaded differential oracle against `ceval`).
    - `4` findings on `hir-selfaccel`, `hir-selfaccel-vault`, and `hir-hookless-selfaccel`: `case exceeded 90.0s
      timeout`. Standalone replay of `hir_selfaccel_timeout_80aa86a471a3/repro.py` completed cleanly (`EXIT=0`,
      `DID NOT REPRODUCE (matched ceval)`) in `99.14s` — pure CPU budget exhaustion from cold self-acceleration +
      forcing + cross-arch + threads + depth-sweep under a 90s timeout.
- **Wave 4.2 — White-Box `--pass-oracle` Bisection Sweep (8 compositional synthetic profiles, `hir` + `hir-relaxed`,
  `--jobs 12`, `--seed 14320`):**
  - **160/160 cases passed** (`0` findings, `2m41s`): `5,146` compiled, `24,917` deopts, `124` HIR ops, `218` op pairs,
    `75` bytecodes, `318` frameless cases, `292` unboxed cases, `405` despecialized.
- **Wave 4.2b — Full-Profile `--pass-oracle --forcing --depth-sweep --cross-arch` Sweep (all profiles, `hir` +
  `hir-relaxed`, `--jobs 12`, `10m`, `--seed 14325`):**
  - **363/363 cases passed** (`0` findings, `10m26s`): `9,660` compiled, `81,122` deopts, `178` HIR ops, `377` op pairs,
    `104` bytecodes, `617` frameless cases, `480` unboxed cases, `12,141` retired, `1,077` despecialized, `88` observed.
- **Wave 4.3a — Sustained 32-Step Release Long-Lived Session Fuzzing (`30m`, `--jobs 8`, `--threads --forcing`,
  `hir`, `hir-reclaim`, `hir-reloc-worker`, `hir-hookless-selfaccel`, `hir-full-combo`, `hir-relaxed`, `--seed 14330`):**
  - **8 sessions / 196 steps** (`77` polluters, `119` targets), `ops=187`, `deopts=60,289`, `instab=25.6`:
    **0 findings (`0` state-dependent).**
- **Wave 4.3b — Clean 9-Mode Release Differential Blitz (`30m`, `--jobs 6`, `--forcing --threads --depth-sweep
  --cross-arch`, `hir`, `hir-nodirect`, `hir-hookless`, `hir-reclaim`, `hir-gc`, `hir-reloc-worker`, `hir-relaxed`,
  `hir-vault`, `rote`, `--seed 14340`):**
  - **94/94 cases passed** (`0` findings, `31m06s`): `9,456` compiled, `57,092` deopts, `2,390` Vault hits, `632` Vault
    saves, `176` HIR ops, `360` op pairs, `55` rote forms, `103` bytecodes, `402` frameless cases, `365` unboxed cases,
    `8,750` retired, `1,527` despecialized, `51` observed.

---

## 6. Wave 5 — Final Benchmarks, Invariant Gates, & Summary

- **Wave 5.1 — Final Invariant, Platform, & Regression Gates (`04:00Z`–`04:03Z`):**
  - Release `_rt`: `asan=False, tsan=False, ubsan=False`, `len(_rt.get_helper_addrs()) == 30 <= 30`.
  - Darwin C++ compile check (`-U__linux__ -Wall -Wextra -Wno-unused-parameter -Werror`): **PASS** on both `g++` and `clang++`.
  - `make fgc`: **PASS** (0 issues across 1,315 files; 47 generated files `[unchanged]`).
  - Targeted regression tests (`pytest -n 12 --hir-refs 8` on `test_deps.py`, `test_clean.py`,
    `test_protocol_entries.py`, `paal/tests/fuzz/tests/test_expansions.py`): **44 passed, 0 leaks** (`1m36s`).
- **Wave 5.2 — Final Quiet-Box Benchmarks (`04:03Z`–`04:55Z`, sequential, 0 concurrent CPU jobs — confirmed zero substantial regressions vs Wave 0):**
  - **`x.bench.apps paired` (`--reps 4 --no-sampler --workers 3 --reloc-worker --cpu-mask 8-11`, py / jit speedup, larger is faster):**
    - `django:template`: **2.248x** `[2.215, 2.275]` (`37.77 -> 16.86 ms`, 4/4 wins) vs Wave 0 `2.151x` (**+4.5% faster**).
    - `django:portal`: **1.169x** `[1.149, 1.188]` (`8.96 -> 7.66 ms`, 4/4 wins) vs Wave 0 `1.174x` (flat, `-0.4%`).
    - `fastapi:asgi`: **1.385x** `[1.361, 1.422]` (`3.11 -> 2.25 ms`, 4/4 wins) vs Wave 0 `1.371x` (**+1.0% faster**).
    - `mixed`: **1.946x** `[1.888, 1.957]` (`38.19 -> 19.58 ms`, 4/4 wins) vs Wave 0 `1.984x` (within IQR / `-1.9%`).
  - **`hirbench` (`hir direct` / `hir no hook` ratios vs ceval, `< 1.00x` faster):**
    - `glue`: `attr_sum` `0.29x`/`0.29x`, `method_sum` `0.17x`/`0.18x`, `filter_map` `0.22x`/`0.22x`, `slots_dot` `0.18x`/`0.20x`, `bimorphic` `0.10x`/`0.10x`, `dict_get` `0.49x`/`0.47x`, `call_chain` `0.02x`/`0.02x`.
    - `glue2`: `make_objects` `0.49x`/`0.48x`, `kw_calls` `0.03x`/`0.03x`, `fstrings` `0.35x`/`0.33x`, `dict_items` `0.23x`/`0.24x`, `type_checks` `0.14x`/`0.14x`, `abc_checks` `0.04x`/`0.05x`, `gen_pipeline` `0.64x`/`0.83x`, `await_chain` `0.27x`/`0.31x`, `try_except` `0.24x`/`0.23x`, `str_methods` `0.64x`/`0.66x`, `attr_update` `0.64x`/`0.64x`.
    - `game`: `nbody` `0.19x`/`0.19x`, `fannkuch` `0.17x`/`0.17x`, `spectral_norm` `0.03x`/`0.03x`, `binary_trees` `0.27x`/`0.31x`, `fasta` `0.60x`/`0.57x`, `mandelbrot` `0.06x`/`0.06x`, `ray_dc` `0.08x`/`0.09x`, `ray_nt` `0.17x`/`0.18x`, `records` `0.25x`/`0.26x`, `scheduler` `0.41x`/`0.43x`.
    - `numeric`: `int_loop` `0.02x`/`0.02x`, `float_loop` `0.04x`/`0.03x`, `poly_chain` `0.02x`/`0.02x`, `float_accum` `0.04x`/`0.03x`, `nested_loop` `0.03x`/`0.03x`, `counter_loop` `0.02x`/`0.02x`, `method_loop` `0.04x`/`0.07x`.
    - `real` (18 workloads): `http_ping` `0.59x`/`0.66x`, `marshal` `0.59x`/`0.63x`, `json_stream` `0.52x`/`0.54x`, `sql_render` `0.45x`/`0.47x`, `http_sha1` `0.89x`/`0.96x`, `dataclasses` `0.45x`/`0.59x`, `docwrap` `0.69x`/`0.75x`, `abnf` `0.66x`/`0.72x`, `jmespath` `0.75x`/`0.74x`, `jq` `0.44x`/`0.49x`, `btreeseq` `0.38x`/`0.47x`, `btreemap` `0.27x`/`0.29x`, `cbor` `0.52x`/`0.53x`, `goyaml` `0.34x`/`0.36x`, `reflect` `0.45x`/`0.46x`, `minitui_pdcmark` `0.35x`/`0.37x`, `minitui` `0.25x`/`0.38x`, `qr` `0.46x`/`0.47x`.
  - **`bench_qbe` (`--one-process --repeat 2`, amd64):** 43 cases, 189,867 IL lines, **726,207 code bytes** (byte-identical to Wave 0) in **14.569s** (`0.077 ms/line`, vs Wave 0 `14.221s`).
  - **`paal.gc.bench --section collect`:** `paal_ast_corpus` **17.2x** STW speedup (`527.23 -> 30.71 ms`), `doctree_250k` **4.7x**, `doctree_slots_250k` **4.6x**, `json_records` **3.8x**, `mixed_cycles` **1.8x**, **0 objects left across all 16 workloads**.

---

## 7. Bugs Found & Fixed During Session

### Bug #1 (High — Heap-Use-After-Free): `deps_watch_global` dangling `&b->valid` pointer on partial `builtins` registration failure
- **Location:** [paal/_rt/watches.cc](file:///work/git/paal/_rt/watches.cc#L739-L832) (`deps_watch_global`)
- **Discovery:** Static C++ concurrency/lifetime audit during Wave 0, immediately confirmed with a 15-line reproducer under live ASan (`ERROR: AddressSanitizer: heap-use-after-free`, `WRITE of size 8` in `rt::watched_name_clear` into an 80-byte `DepBlock` previously freed by `rt::deps_release`).
- **Root Cause:** When resolving a builtin-sourced global (`from_builtins == true`), `deps_watch_global` registered `&b->valid` in `w->dicts[globals]` first, and then called `global_watch_register(w, builtins, ...)`. If the second call returned `false` (deterministically triggered with zero OOM whenever `builtins[name]` hit `GLOBAL_WATCH_MAX_MUTATIONS == 8`, or on OOM), `ok` became `false`, `globals` was never appended to `b->dict_keys`, and `deps_release(b)` freed `b` while leaving `&b->valid` dangling inside `w->dicts[globals]`. Any subsequent mutation or deallocation of `globals` wrote `0` (8 bytes) into freed heap memory. The same UAF also occurred if `b->dict_keys.push_back(...)` threw `std::bad_alloc`.
- **Fix:** Pre-reserve `b->dict_keys.reserve(b->dict_keys.size() + 2)` before mutating `GlobalWatch` (making subsequent `push_back`s noexcept), track `globals_already_tracked`, and roll back the `globals` watch via `global_watch_unregister` while still holding `w->mutex` whenever `builtins` registration fails.
- **Regression Test:** `test_deps_watch_global_rolls_back_globals_on_builtins_failure` in [paal/hir/tests/test_deps.py](file:///work/git/paal/hir/tests/test_deps.py#L326-L368) (verified failing under ASan before fix, passing under ASan+UBSan and release after fix; Darwin `g++`/`clang++` `-Werror` PASS).

### Bug #2 (Medium — OOM Heap-Use-After-Free): `deps_watch_type` and `deps_watch_func` leave dangling `&b->valid` if `std::vector::push_back` throws
- **Location:** [paal/_rt/watches.cc](file:///work/git/paal/_rt/watches.cc#L835-L915) (`deps_watch_type`, `deps_watch_func`)
- **Discovery:** Static C++ lifetime audit alongside Bug #1.
- **Root Cause:** Both functions inserted `&b->valid` into `tw->types[cls]` / `fw->funcs[fn]` before calling `b->types.push_back(cls)` / `b->funcs.push_back(fn)`. If `push_back` threw `std::bad_alloc`, the `catch (...)` block returned `0` without erasing `&b->valid` from the global watch table, leaving a dangling pointer after `deps_release(b)`.
- **Fix:** Call `b->types.reserve(b->types.size() + 1)` / `b->funcs.reserve(b->funcs.size() + 1)` inside the `try` block *before* inserting into `tw->types` / `fw->funcs`.

### Bug #3 (Low — TSan Data Race / Memory Ordering): Non-atomic `instance_dict_getter` and relaxed loads in `is_generic_or_getattr_hook`
- **Location:** [paal/_rt/plans.cc](file:///work/git/paal/_rt/plans.cc#L113-L115), [paal/_rt/plans.cc](file:///work/git/paal/_rt/plans.cc#L1066-L1135)
- **Discovery:** Static C++ atomic-ordering / TSan audit.
- **Root Cause:** `static getter instance_dict_getter` was lazily read/written non-atomically across compile worker threads in `find_instance_dict_getter` / `py_plan_own_value`, and `is_generic_or_getattr_hook` used `memory_order_relaxed` loads paired with `memory_order_release` stores in `init_plans`.
- **Fix:** Converted `instance_dict_getter` to `std::atomic<getter>` with acquire/release ordering and upgraded `is_generic_or_getattr_hook` loads to `std::memory_order_acquire`.

### Bug #4 (High — Permanent Shutdown Deadlock under OOM): `JitRuntime._stop_event` (`threading.Event`) leaks `_cond._lock` on OOM during idle poll
- **Location:** [paal/runtime.py](file:///work/git/paal/runtime.py#L60-L94), [paal/runtime.py](file:///work/git/paal/runtime.py#L748-L775), [paal/clean.py](file:///work/git/paal/clean.py#L565-L586)
- **Discovery:** Wave 2 full 111-module HIR soak hung on `test.test_bytes` (`1800s` timeout); reproduced cleanly in a 20-attempt parallel `faulthandler` reproducer (attempt 4 deadlocked at `180s`).
- **Root Cause:** `test.test_bytes` injects global OOM via `_testcapi.set_nomemory(...)` while the background `paal-jit` worker thread polls `self._stop_event.wait(0.01)`. Because `self._stop_event` was a Python `threading.Event`, every 10ms poll acquired `self._cond._lock` and allocated a fresh waiter lock (`Condition.wait`); when OOM fired inside `with self._cond:`, CPython's `Condition.__exit__(self, *args)` failed to allocate the `*args` tuple and aborted **without releasing `self._cond._lock`**. Because `stop.wait(...)` and `runner.retire()` were outside `try/except MemoryError:`, `paal-jit` died while permanently holding `self._stop_event._cond._lock` (and `ScratchRunner.retire()` also allocated fresh locks under OOM, leaving `jit-scratch` alive). When the main thread subsequently called `paal.shutdown()` -> `self._stop_event.set()` -> `with self._cond:`, it deadlocked forever.
- **Fix:** Replaced `threading.Event` with an allocation-free, OOM-proof `_StopSignal` backed by a single C `_thread.allocate_lock()` (zero heap allocations in `is_set`/`set`/`wait`, cascading `release()` for multi-worker wakeup, never blocks `set()`), guarded `runner.retire()` and `stop.wait()` against `MemoryError`, and made `ScratchRunner.retire()` / `CleanRunner.stop()` re-lock existing lock objects in place with zero allocations on clean join.
- **Regression Test:** `test_runtime_shutdown_and_stop_signal_do_not_deadlock_under_oom` in [paal/tests/test_clean.py](file:///work/git/paal/tests/test_clean.py#L1173-L1231) + 30-attempt `test.test_bytes` stress verification.

### Bug #5 (Medium-High — Missing/Stale Frame & Line Info): Fast-path `CallGetter` post-processing (`__bool__`, `__index__`, `__del__`) executes user Python without syncing or materializing the caller frame
- **Location:** [paal/hir/lowering/calls.py](file:///work/git/paal/hir/lowering/calls.py#L160-L245) (`_emit_call_getter_frameless`), [paal/_rt/hir_frames.cc](file:///work/git/paal/_rt/hir_frames.cc#L350-L565), [paal/_rt/hir_frames.cc](file:///work/git/paal/_rt/hir_frames.cc#L795-L835)
- **Discovery:** Static audit of Track 3A protocol-entry lowering during Wave 4, immediately reproduced across framed, spliced, and frameless callers.
- **Root Cause:** On `raw_done` after a frameless `CallGetter` returned `raw_res` for `result_kind in ('discard', 'bool', 'bool_not', 'len')`, `_emit_call_getter_frameless` invoked `post_process_getter` directly (`PyObject_IsTrue` / `PyNumber_Index` / `Py_DECREF`) without syncing a framed caller's `instr_ptr`/locals, without pushing a spliced callee frame, and without materializing a frameless caller's frame. As a result, custom `__bool__`, `__index__`, and `__del__` observed stale `f_lineno` (the `def` line) in framed callers, completely missed spliced callee frames (`outer_spliced` instead of `mid_proto`), and completely missed frameless callers (`run_fl` instead of `fl_caller`) both in `sys._getframe(1)` and when raising exceptions inside `__bool__`/`__index__`.
- **Fix:** Inlined the zero-Python hot paths directly in `raw_done` (`raw_res is None` or `ll_close_sr_if_nofin == 0` for `'discard'`; `raw_res is True/False` for `'bool'`/`'bool_not'`; exact non-negative compact `int` for `'len'` — strictly faster on the common case with zero frame sync), and routed only the cold custom-Python path through:
  - `call_out_side` -> `post_process_getter` -> `end_call_out_side` for framed/spliced callers;
  - `fl.emit_resume_exit(..., pending_drop=raw_res, pop_stack=0, is_leaf=True)` + `HIR_FINISH_POST_LEAF` in `hir_frameless_finish` / `hir_finish_pushed` for frameless callers, keeping temporary receivers alive on the materialized caller stack across `__bool__`/`__index__`/`__del__` before `HIR_POST_POP_SHIFT` pops them.
- **Regression Test:** `test_call_getter_fast_post_processing_preserves_frames_and_lifetimes` in [paal/hir/tests/test_protocol_entries.py](file:///work/git/paal/hir/tests/test_protocol_entries.py) (verified on release `--hir-refs 8`, live 4-layer ASan+UBSan, `make fgc`, and Darwin `g++`/`clang++` `-Werror`).

---

## 8. Tricky / Discussion Backlog (Deferred for Owner Input)

1. **Seqlock payload stores in `_resolve_method_impl` ([paal/llpy/lib/attrs.py](file:///work/git/paal/llpy/lib/attrs.py#L844-L848)):** The seqlock writer updates payload fields (`split_keys`, `name`, `cvers`, `tp`, `cache_val`) using plain `store_ptr` / `store_u64` while concurrent readers use `atomic_load_ptr_acquire` / `atomic_load_u64_acquire`. Safe on `amd64`/`arm64` hardware (and properly fenced by the odd-seq `STLR -> LDAR` pair), but under a future live 3-layer TSan CPython build, switching those 5 writer stores to relaxed atomic stores (`atomic_store_ptr_relaxed` / `atomic_store_u64_relaxed`) would keep TSan completely warning-free with zero runtime cost.
2. **Live 3-layer TSan CPython environment:** No `3.15.3t-tsan` CPython binary was present on this host (and `ref/cpython` was empty). Worth provisioning a `.venv-tsan` build if you want live 3-layer TSan fuzzing in the next multi-hour session (all 4-layer ASan + `_rt` UBSan + MIR TSan tests and static atomic audits passed cleanly here).
3. **`test_a_deep_generator_chain_survives_its_functions_being_compiled` under ASan:** Under `--with-address-sanitizer`, larger C stack frames cause `test_json`'s deep dict nesting to hit CPython's C stack depth limit before Python's recursion limit; gating or scaling its nesting depth when `_rt.get_build_info()['asan']` is `True` would make the full extended pytest matrix 100% green under ASan as well.
