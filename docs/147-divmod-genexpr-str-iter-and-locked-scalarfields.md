# 147 - Unboxed `divmod`, Pure `<genexpr>` Splicing & `zip` Fusion, `VirtualStrIter`, and `ObjectLock` Scalar-Field Caching

- **Date:** 2026-12-31
- **Interpreter / Hardware:** CPython 3.15.3t (`--disable-gil --with-lto --enable-optimizations`), Linux `amd64` (Zen 2), release C11 `paal._rt` (30/30 helpers; zero new C helpers added).
- **Scope:** Four targeted HIR/lowering/pass improvements motivated by cross-checking PAAL against Orochi's `bench/compiled/plain/` suite and free-threaded `strict`-model object loops.

---

## 1. Summary of Changes

### 1.1 Unboxed `divmod(a, b)` -> `VirtualTuple`
- Registered `builtins.divmod` (2 positional args) in `paal/hir/lifting/calls/builtinrules.py` and `paal/hir/profiling/recording.py` (`_TYPED_CALL_NAMES` / `_TYPED_CALL_OBJS`), with emitter `BuiltinOpEmitters.divmod_of` in `paal/hir/lifting/calls/builtinops.py`.
- For exact `int` operands (excluding despecialized / big-int sites and constant `b <= 0`), lowers `divmod(a, b)` to `IntBinary('floordiv')` + `IntBinary('mod')` wrapped in `VirtualTuple(q, r)`.
- `UNPACK_SEQUENCE 2` and constant indexing consume `q` and `r` directly as unboxed `Rep.INT` values with zero `CallC`, zero `BuildTuple`, zero `MaterializeLocal`, and full `[FL]` frameless eligibility; escaping uses materialize `BuildTuple(BoxInt(q), BoxInt(r))` cleanly, while `b <= 0`, `ZeroDivisionError`, big ints, floats, and custom `__divmod__` fall back to the interpreter.

### 1.2 `<genexpr>` Fusion: Pure Callee Splicing & `zip(...)` Stage
- **Pure callee splicing in `resumed=None` inline contexts:** Decoupled pure splicing from `policy.can_call_out(instr)` in `paal/hir/lifting/inlining/calls.py` (`call` and `call_kw`), handled `outer_inline.resumed is None` in `paal/hir/lifting/inlining/splicing.py` (`_build_splice_params_and_ctx`), and enforced exit purity (`ran_python`, `done`, `callouts`) in both `splice_function` and `GenexprFuser._send_edge` so side-effecting helpers are never spliced into rollback-to-`call0_state` `<genexpr>` bodies or filters.
- **`zip(s0, ..., sk)` stage (`2 <= k <= 4`, non-kw):** Extended `paal/hir/lifting/inlining/genexpr/{planning,fuser,consumers,__init__}.py` and `paal/hir/profiling/recording.py` (`builtins.zip`) to recognize `CALL k (zip); CALL 0 (<genexpr>)` over indexed sources (`list`, `tuple`, `range(...)`, `range` variables, empty sequences). Emits upfront guards and `min(len(s_j))` iteration count, threads non-trivial range states in loop-carried phis, yields `VirtualTuple(elem_0, ..., elem_k)` (with owned sequence elements tracked in `ctx.deferred` and shared across diamonds), and supports all fused reducers (`sum`, `any`, `all`, `min`, `max`, `list`, `tuple`, `set`, 1-arg/2-arg `next`) while preserving `zip(..., strict=True)` and non-iterable `TypeError`.
- **`--hookless` `<genexpr>` profile fix:** In `GenexprFuser.try_emit`, fall back to CPython adaptive `InterpreterHints` when a `<genexpr>`'s `RecordedProfile` has no runtime-observed `OperandTypes` (`Seen(types=0)` on non-constant operands because vectorcall only ran `RETURN_GENERATOR`).

### 1.3 `VirtualStrIter` & `VirtualEnumIter(str)`
- Added `str` to `virtualize_seq_iters` (`paal/hir/passes/escape/iters/seqs.py`), dominating `GuardType(str)` recognition to `virtualize_enum_iters` (`paal/hir/passes/escape/iters/enums.py`), and `type(iter('\u00e9'))` (`str_iterator`) to `_ITER_ELEM_TYPES` / `ITER_ELEM_TYPES`.
- Added `_viter_str_step` in `paal/hir/lowering/loops.py`: compact-ASCII fast path loads the byte at `ASCII_OBJECT_SIZE + idx` and tags the immortal 1-char singleton at `ASCII_STRINGS_ADDR + ch * ASCII_STRINGS_STRIDE` (zero alloc, zero refcount ops, automatically Vault-relocatable via `obj_layout:ascii_strings_addr`); non-ASCII / non-compact cold path calls pure-`llpy` `ll_str_iter_next_char` (`PyUnicode_Substring(seq, idx, idx + 1)`) so non-ASCII strings never deopt and remain `[FL]` frameless.
- Added the `UNICODE_TYPE_ADDR` branch to `ll_make_seq_iter_steal` (`paal/llpy/lib/containers.py`) using `PyUnicode_Substring(seq, idx, sz)` + `PyObject_GetIter`, supporting exact mid-loop deopt and exception materialization across all Unicode kinds (ASCII, latin1, UCS-2, UCS-4) and `enumerate(s)` with zero C `_rt` changes.

### 1.4 `ObjectLock` Scalar-Field Caching & `StoreField(locked=True)`
- Added `locked: bool = False` and `trylock_only: bool = False` to `StoreField` (`paal/hir/ir/ops.py` + `verifyrules.py`), plus `@mir_inline` `store_attr_slot_locked_inline` and `store_attr_values_locked_inline` in `paal/llpy/lib/attrs.py` (wired in `paal/hir/lowering/attributes.py`).
- Locked stores skip `ob_mutex` acquire/release (avoiding self-deadlock while eliminating per-iteration CAS/release overhead) and jump directly to `guards.leave(state)` (which unlocks all active lock slots) on guard miss; non-slot stores on unlocked sibling objects inside an `ObjectLock` loop are marked `trylock_only=True` (`name=NULL`), disabling blocking `dict_store_dispatch` (no AB-BA deadlock) and bailing out cleanly before mutating if a sibling aliases a locked owner at runtime.
- Updated `is_object_lock_safe_body`, added shared `enclosing_object_locks` / `finalize_object_locked_stores` (`paal/hir/passes/hoisting/arraylocks.py`), wired `HoistInvariants._hoist_once` (`core.py`, `hoistrules.py`), and wired `ObjectLock` acquisition/reuse into `cache_loop_scalar_fields` (`scalarfields.py`) under default `memory_model='strict'` (preserving exit-feeding `while` livelock protection and aliasing safety).

---

## 2. Verification

- **`make fgc`:** exit 0 (`fixdocstrings`, `ruff`, `gen` idempotent, `flake8`, `mypy` across 1,484 files, all 7 `precheck`s).
- **`_rt` helper budget:** `len(_rt.get_helper_addrs()) == 30 <= 30`; `test_llpy_lib_cpy_annotations` and `test_all_registered_stubs_assemble_cross_arch_via_text` pass.
- **Targeted + `--hir-refs 8` + `--hookless` + Vault + cross-arch (`amd64`/`arm64`):**
  - `test_unboxed_divmod_virtual_tuple` (`test_builtins.py`)
  - `test_genexpr_pure_callee_splicing_and_zip_stage` (`test_genexpr_and_closures.py`)
  - `test_virtual_str_iter_and_enum` (`test_strings.py`)
  - `test_memory_model_strict_and_relaxed_hir_and_linearizability` & `test_object_lock_scalar_field_caching_and_locked_stores` (`test_passes.py`, including aliased `f(a, a)`, `vars()` bailout, livelock guard, and multithreaded contention)
- **Broader pytest suites:** `test_builtins.py`, `test_strings.py`, `test_escape.py`, `test_refcounts.py`, `test_direct_entries.py`, `test_passes.py`, `test_stores.py`, `test_genexpr_and_closures.py`, `test_pyperf_opts.py -k "m1_object_lock or m7b"`, `garden/test_iters_garden.py`, `test_cross_arch.py`, `test_clean.py`, `test_lifetime.py`, `test_tsan.py`, `vault/tests/test_modern.py` - all passing.
- **CPython stdlib soak (`./python -m paal.tools.soak`):**
  - Standard 24-module quick set: **24/24 modules, 0 differing** (2 known).
  - Additional targeted modules (`test_unicode`, `test_iter`, `test_int`, plus `test_builtin --compile-workers 0`): **0 differing**.

---

## 3. Benchmarks (CPython 3.15.3t PGO+LTO, Linux `amd64`)

### 3.1 Target Programs from Orochi `bench/compiled/plain/` (steady-state median of 5, `threshold=2`)

| Program | CPython 3.15.3t | Orochi AOT | PAAL Before | PAAL After | Speedup vs Before |
| --- | ---: | ---: | ---: | ---: | ---: |
| `39_power_iteration` | 133.48 ms | 9.30 ms | 162.37 ms | **8.19 ms** | **19.8x** |
| `37_sudoku` | 81.95 ms | 60.55 ms | 95.78 ms | **14.04 ms** | **6.8x** |
| `36_huffman` | 125.41 ms | 89.36 ms | 138.30 ms | **70.31 ms** | **2.0x** |
| `18_tokenizer` | 176.02 ms | 146.60 ms | 125.92 ms | **119.87 ms** | 1.05x |
| `27_parser` | 105.23 ms | 59.71 ms | 40.06 ms | **38.89 ms** | 1.03x |

In `37_sudoku`, all 7 functions (`puzzle`, `work`, `Board.{__init__,put,take,tightest,solve}`) now reach `optimizing` + `[FL]` frameless with 0 steady-state deopts.

### 3.2 In-Repo `x/hirbench.py` (`glue`, `glue2`, `game`, `real`, `hir direct/ceval`)

Command: `./python x/hirbench.py <suite>` on idle Linux `amd64` with CPython 3.15.3t PGO+LTO (`< 1.00x` = faster than `ceval`):

- **`glue`:** `attr_sum` 0.30x, `method_sum` 0.18x, `filter_map` 0.23x, `slots_dot` 0.18x, `bimorphic` 0.12x, `dict_get` 0.42x, `call_chain` 0.02x.
- **`glue2`:** `make_objects` 0.44x, `kw_calls` 0.02x, `fstrings` 0.36x, `dict_items` 0.27x, `type_checks` 0.10x, `abc_checks` 0.04x, `gen_pipeline` 0.64x, `await_chain` 0.26x, `try_except` 0.21x, `str_methods` 0.64x, `attr_update` 0.42x.
- **`game`:** `nbody` 0.18x, `fannkuch` 0.16x, `spectral_norm` 0.03x, `binary_trees` 0.27x, `fasta` 0.57x, `mandelbrot` 0.05x, `ray_dc` 0.08x, `ray_nt` 0.17x, `records` 0.23x, `scheduler` 0.40x.
- **`real` (18 workloads, 2,717 compiles, 0 errors):** `minitui` 0.24x, `btreemap` 0.26x, `goyaml` 0.32x, `minitui_pdcmark` 0.35x, `jq` 0.40x, `sql_render` 0.42x, `dataclasses` 0.44x, `reflect` 0.44x, `qr` 0.47x, `btreeseq` 0.48x, `cbor` 0.49x, `json_stream` 0.53x, `marshal` 0.56x, `http_ping` 0.59x, `abnf` 0.64x, `docwrap` 0.68x, `jmespath` 0.71x, `http_sha1` 0.87x.
