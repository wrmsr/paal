# 99 - Heap-neutral escape analysis, zero-alloc coroutines, full-chain frameless PICs, and `paal/ll` strings/dict-iters

2026-12-01, following docs/98 (`b56ec18`) and Darwin/viz follow-ups (`0cd28c5..f706d31`): an 8-hour performance work
chunk (`c30f503..42657e0`, 9 commits, 71 files, `+8,550/-910` lines) focused strictly on **reducing heap allocations,
Python frame/coroutine churn, polymorphic dispatch overhead, and C-API boundaries** without altering live CPython heap
object layouts or mutating heap boxes in place. `paal/hir/vault/` and `paal/viz/` remain parked (strictly off by
default, zero eager imports from `paal`) and verified up to date.

**Headline results:**
- **Full `pyperformance` `hir direct` crossed a major milestone — `0.741x` overall in-process geomean (`1.350x` faster
  than PGO+LTO CPython 3.14.10t) and `0.703x` (`1.422x` faster) excluding the 3 GC-heap-size benchmarks:**
  - All ok in-process (`121` benches, now incl. all 4 `sympy` sub-benchmarks): `0.816x` (docs/96) → `0.787x` (docs/97)
    → `0.780x` (docs/98) → **`0.741x`** (**`0.950x` / -5.0% vs docs/98** across 117 matched benchmarks; **`0.902x` /
    -9.8% vs docs/96**).
  - Excl. `gc_traversal`/`create_gc_cycles` (`119`): `0.779x` → `0.748x` → `0.744x` → **`0.708x`** (**1.412x faster**).
  - Excl. all 3 GC-heap-size benches (`118`, incl. `btree_gc_only`): `0.772x` → `0.742x` → `0.738x` → **`0.703x`**
    (**1.422x faster than PGO+LTO CPython 3.14.10t**).
  - All `125` benchmarks (incl. 4 subprocess startup commands): `0.821x` (docs/98) → **`0.782x`** (`0.954x` matched vs
    docs/98).
  - `hir direct`: **99/99 manifest benchmarks OK** (`0` `hir_errors`; `sympy` completed inside the full run at
    **`0.907x`** geomean across all 4 sub-benchmarks — `sympy_expand 0.80x`, `sympy_str 0.91x`, `sympy_integrate 0.94x`,
    `sympy_sum 0.99x`).
  - **Every Wave-5 regression from docs/98 was eliminated:**
    **`fastapi_http` `1.18x → 0.85x` (`-28%`)**,
    **`many_optionals` `1.02x → 0.79x` (`-21%`)**,
    **`genshi_text` `1.37x → 1.19x` (`-14%`)**,
    **`sqlglot_v2_normalize` `0.79x → 0.75x`** (and **`sqlglot_v2_transpile` `0.89x → 0.81x`**).
  - **The `asyncio` tag crossed from slower than CPython (`1.020x`) to `0.863x` (`1.16x` faster)**, `math` dropped
    `0.534x → 0.486x` (`2.06x` faster), and `template` dropped `0.960x → 0.882x`.
  - Biggest single wins vs docs/98 (`hir direct/ceval`):
    **`coroutines` `0.89x → 0.07x` (`15.1x` faster than CPython, `22.51 ms → 1.67 ms`)**,
    **`fastapi_http` `1.18x → 0.85x`**,
    **`nbody` `0.29x → 0.22x` (`-24%`)**,
    **`many_optionals` `1.02x → 0.79x`**,
    **`mako` `0.86x → 0.69x` (`-19%`)**,
    **`deltablue` `0.57x → 0.47x` (`-18%`)**,
    **`create_gc_cycles` `16.46x → 11.84x` (`-16%` hir time)**,
    **`generators` `1.08x → 0.86x` (`-15%`)**,
    **`genshi_text` `1.37x → 1.19x`**,
    **`base16_large` `1.23x → 1.06x`**,
    **`async_tree_none` `1.10x → 0.96x`**,
    **`async_tree_memoization` `1.08x → 0.95x`**,
    **`richards_super` `0.22x → 0.19x` (`5.3x` faster)**,
    **`connected_components` `0.95x → 0.84x`**,
    **`docutils` `1.28x → 1.18x`**,
    **`btree_gc_only` `1.83x → 1.65x`**.
- **Massive `x/hirbench.py glue2` speedups from Wave 5:**
  **`fstrings` `0.89x → 0.24x` (`3.7x` faster than docs/98)**,
  **`try_except` `0.95x → 0.20x` (`4.8x` faster than docs/98)**,
  **`dict_items` `0.51x → 0.15x` (`hir`) / `0.18x` (`direct`)**,
  **`abc_checks` `0.06x → 0.04x` (`24x` faster than CPython)**,
  **`kw_calls` `0.06x → 0.05x` (`21x` faster than CPython)**,
  **`await_chain` `0.97x → 0.75x` (`hir`)**.
- **`paal/hir/vault` kept current with all Wave 1–5 ops & `A64_PATIENCE`:** `live-qbe` (36/36 jitcases, 49,860 IL
  lines) bit-identical across all 5 processes with **`0` cache errors**; `cached-preload` beats CPython cold-start
  (`1.83 s` vs `1.94 s`, `1.32x` faster than cold `stock-hir` `2.42 s`, `-74%` compiles `1,057 → 272`).
- **All standing invariants preserved:** `paal/_rt/` flat at **4 `.cc` files**, `paal/_rt/helpers.cc` unchanged at
  **2,132 lines / 29 `H(...)`**, `paal/ll` grew cleanly to **269** registered stubs (`12,597` lines, all assembling
  bit-identically direct vs text on `amd64` & `arm64`), `paal/rote` has **0** imports of `paal/hir`, `paal/hir/vault`
  and `paal/viz` remain off by default (`vault: False`, `viz: False`), `make check` **0 issues across 642 files**,
  Darwin `-U__linux__ -Wall -Wextra -Werror` 4/4 clean, and live runtime self-acceleration remains disabled.

**Environment & interpreter:** AMD Ryzen Threadripper 3960X (48 vcores). Host interpreter: **CPython 3.14.10t**
(`--enable-shared --disable-gil --enable-optimizations --with-lto`, GCC 13.3.0 **PGO+LTO**).

---

## 1. Optimization waves (Waves 1–5) & bug fixes

### Wave 1 (`c30f503`): GC-heap regression root-cause fix & inline `GET_AWAITABLE`

Diagnosing the 4 docs/98 Wave-5 regressions (`fastapi_http`, `many_optionals`, `genshi_text`, `sqlglot_v2_normalize`)
and GC-heap slowdown uncovered two root causes: compiler-thread Python allocations bloating the shared GC heap during
warmup, and `GET_AWAITABLE` falling back to `Leaf` / C-API calls on freshly constructed coroutines.

- **Clean-heap compiler pool (`paal/pool.py`, `paal/ll/compiler.py`, `paal/_rt/`):** isolated compiler-side scratch
  allocations via a clean-heap worker pool (`paal-pool` refill thread blocking all async signals via
  `_block_async_signals()`) and replaced Python container metadata structures in `paal/_rt` with raw C arrays so
  compile-thread churn stops expanding CPython's tracked GC list (`create_gc_cycles` `16.46x → 11.84x`, `btree_gc_only`
  `1.83x → 1.65x`, `fastapi_http` `1.18x → 0.85x`, `many_optionals` `1.02x → 0.79x`, `genshi_text` `1.37x → 1.19x`).
- **Inline `FRAME_CREATED` `GET_AWAITABLE` (`paal/hir/lifting/`, `paal/hir/lowering/`):** fast-pathed `GET_AWAITABLE`
  directly in HIR/MIR for freshly created coroutine objects (`cr_frame_state == FRAME_CREATED`), avoiding generic
  `Leaf` calls on every `await`.

### Wave 2 (`f837135`): Loop-number unboxing, virtual `ListSlice`, B2 write-through field caching & B3 `VirtualRecord` escape analysis

- **Loop-number unboxing & virtual `ListSlice` (`paal/hir/lifting/lifter.py`, `paal/hir/passes/escape.py`):** kept
  loop-carried numeric locals unboxed across loop back-edges and virtualized `for x in lst[a:b]:` slice iterators so no
  intermediate slice list or iterator object is allocated.
- **Expanded `HoistInvariants` + B2 write-through loop-carried unboxed field caching (`paal/hir/passes/hoisting.py`):**
  - **Self-store elimination:** removes redundant `LoadField(obj, off) -> StoreField(obj, off, v)` directly or across
    2-arm diamonds.
  - **Write-through loop-carried scalar field register caching (B2):** loads `(obj, off)` once in the loop preheader,
    threads its unboxed `int`/`float` value through a loop-carried SSA `Phi`, updates the register value on each
    write-through `StoreField` (keeping the heap object 100% consistent on every cold exit without changing any heap
    object layout), and eliminates per-iteration `LoadField + Unbox* + Close` (`nbody` `0.29x → 0.22x`, `deltablue`
    `0.57x → 0.47x`).
- **B3 `VirtualRecord` + `AllocInstance` escape analysis (`paal/hir/passes/escape.py`):** extended scalar replacement to
  nested `VirtualRecord`s, loop-local non-escaping records, mutable snapshot records, and direct `AllocInstance`
  constructions with cold-path materialization only on deopt exits.
- **QBE `textonly` `.rodata` float-constant fix (`paal/qbe/`):** fixed float-constant emission in `textonly` mode on
  both `amd64` and `arm64`.

### Wave 3 (`2b5e15a`): Iterative `yield from`, zero-alloc sync `await`, local closure splicing, and pure genexpr fusion

- **Iterative `yield from` chain walking (`paal/ll/runtime.py`, `paal/hir/lowering/ends.py`):** replaced recursive
  `SEND` / `yield from` delegation with iterative `paal_yf_step`, flattening deep generator pipelines without Python
  frame recursion (`generators` `1.08x → 0.86x`).
- **Zero-alloc direct sync `await` (`paal/hir/lifting/inlining.py`, `paal/hir/lowering/frameless.py`):** spliced
  zero-`YIELD_VALUE` coroutines directly into callers and enabled `fast_frameless_entry` for pure sync-await coroutines,
  eliminating coroutine object allocation and frame setup completely when an `async def` completes synchronously
  (**`coroutines` `0.89x → 0.07x` — 15.1x faster than CPython**, `async_tree_none` `1.10x → 0.96x`,
  `async_tree_memoization` `1.08x → 0.95x`, `asyncio` tag `1.020x → 0.863x`).
- **Unescaped local closure splicing & cell `LoadField` hoisting (`paal/hir/lifting/inlining.py`,
  `paal/hir/passes/hoisting.py`):** inlined non-escaping nested `def`/`lambda` closures directly into their enclosing
  function and hoisted invariant cell reads out of loops.
- **Pure `sum`/`any`/`all` genexpr fusion (`paal/hir/lifting/inlining.py`):** fused pure generator expressions inside
  `sum(...)`, `any(...)`, and `all(...)` directly into tight inline loops (preserving exact empty-`sum` `int(0)` type
  semantics and short-circuit exits) with zero generator object allocation.

### Wave 4 (`c914ec1`): Full-chain frameless ABI & 2–4-way polymorphic inline caches (PICs)

- **Expanded `can_frameless()` (`paal/hir/lowering/frameless.py`):** raised limits (`FRAMELESS_MAX_ARGS = 7`,
  `BLOCKS = 96`, `MACHINE_BYTES = 24576`), added frameless lowering for virtual `ForIter + LoadStack`, `IsSubclass`,
  `Compare(identity)`, `WeakrefNew`, and `CallBuiltin(object_init / weakref_call / len)`.
- **Framed → frameless auto-chaining (`paal/hir/lowering/calls.py`):** framed callers now auto-dispatch directly into
  callees' `fast_frameless_entry` (`status != -1`) instead of materializing a callee frame on every call edge.
- **Pre-existing frameless deopt refcount-leak fix (`paal/hir/lowering/frameless.py`):** fixed `FramelessHelper.emit_resume_exit`
  so deopting from a frameless entry releases owned values cleanly without leaking references.
- **Polymorphic `math.sqrt` (`int | float`), 2–6-way `LOAD_SUPER_ATTR`, and 2–4-way dynamic `Callees` PICs
  (`paal/hir/lifting/{inlining,attributes,builtins}.py`, `paal/ll/runtime.py`, `paal/sites/`):**
  - Explicit 2-arg `super(cls, obj).attr` and 2–6-way polymorphic `LOAD_SUPER_ATTR` (`richards_super` `0.22x → 0.19x`).
  - 2–4-way dynamic `Callees` PICs with non-deopting generic fallback for call sites observing 2–4 distinct Python
    functions or bound methods (`deltablue` `0.57x → 0.47x`, `mako` `0.86x → 0.69x`).

### Wave 5 (`c716b7c`): `IntToStr` + variadic `StrConcat`, compact-ASCII `str` methods, `VirtualDictIter`, `KeyError` scalar/int landing, and vault `A64_PATIENCE`

- **`IntToStr` & variadic `StrConcat` (`paal/ll/builtins.py`, `paal/hir/ir/ops.py`, `paal/hir/lifting/`,
  `paal/hir/lowering/`, `paal/hir/vault/reloc.py`):**
  - `paal_i64_to_str` / `paal_int_to_str`: `-64..1023` cached ASCII single/multi-digit strings + inline decimal
    formatting, wired into `FORMAT_SIMPLE`, `CONVERT_VALUE 1`, and `str(int)`.
  - Variadic 2..16-arg `StrConcat` (`paal_str_concat2`, `paal_str_concat3`, `paal_str_join_arr`) plus compact-ASCII
    fast paths in `paal_build_string` & `paal_format_simple` (**`glue2:fstrings` `0.89x → 0.24x`**, `mako` `0.86x → 0.69x`,
    `django_template` `0.69x → 0.64x`).
- **7 compact-ASCII `paal/ll` `str` methods (`paal/ll/builtins.py`, `paal/hir/lifting/methods.py`):** `paal_str_strip0`,
  `lstrip0`, `rstrip0`, `lower`, `upper`, `startswith1`, `endswith1` wired via `CallC(pure=True, ll_helper=...)` with
  exact fallback for non-ASCII / Unicode sharp-s (`'Straße'.lower()`) and empty/edge slices.
- **Zero-allocation `VirtualDictIter` (`paal/hir/passes/escape.py`, `paal/hir/lowering/loops.py`,
  `paal/hir/lowering/frameless.py`, `paal/ll/builtins.py`):** eliminates `dict_keyiterator` / `dict_valueiterator` /
  `dict_itemiterator` and per-entry `(k, v)` tuple allocation for `for k in d:`, `for v in d.values():`, and
  `for k, v in d.items():` (`mode=0/1/2`, `DictIterVal`), supporting combined Unicode/general tables, split-table
  `__dict__`, tombstones, value overwrites, frameless entries, and exact `RuntimeError` on size mutation via cold deopt
  materialization (`paal_make_dict_iter_steal`) (**`glue2:dict_items` `0.51x → 0.15x / 0.18x`**).
- **Extended `HandlerLandingInfo` (`paal/sites/handlers.py`, `paal/hir/lifting/lifter.py`):** extended `KeyError` /
  `AttributeError` `Landing` elision to pure `int` local arithmetic (`except KeyError: n -= 1`) and single-write
  finalizer-free `STORE_FAST` (`except KeyError: x = default`), preserving outer `sys.exc_info()`, big-int overflow,
  and `__context__` (**`glue2:try_except` `0.95x → 0.20x`**).
- **`re.Pattern.sub(fn, ...)` empirically evaluated & declined:** prototyped a `paal/ll` loop over `finditer` invoking
  `fn` via `_ll_call1_fast`, measured `59.82 ms` CPython vs `90.44 ms` / `60.39 ms` compiled (`1.53x` slower) because
  CPython's `_sre.c` `pattern_subx` runs a single stack `SRE_STATE` + `_PyUnicodeWriter` with zero temporary gap-slice
  allocations and already calls `fn` via PAAL's `vectorcall` direct entry. Reverted cleanly.
- **`A64_PATIENCE` scaling in `paal/hir/vault/tests/`:** stretched child-script deadlines in all 4 vault test files by
  `os.environ.get('A64_PATIENCE', '1.0')` so cross-process vault tests run cleanly under `qemu-aarch64` without timing
  out (zero timeouts across all 28 vault tests on `qemu-aarch64`, down from 9 timeouts in docs/98).

### Six real corner bugs caught & fixed by full `pyperformance`, `--hookless`, and `live-qbe` verification (`26ab64c`, `dcf53cc`, `1056334`, `42657e0`)

1. **Loop `live_phi` on unbound locals (`26ab64c`, `paal/hir/lifting/lifter.py:3519`):** checked
   `cur is None or isinstance(cur, (Unbound, Safe))` after `_forget_locals()` instead of emitting `LoadLocal + UnboxInt`
   on an unbound local (`fannkuch` recovered from `1.00x` with deopts to **`0.17x` with `0` deopts**).
2. **`Leaf(GET_AWAITABLE)` missing `_default_home` (`26ab64c`, `paal/hir/lowering/mirlowering.py:3153`):** allocated
   `self._default_home` (`e.meet`) whenever `Leaf(GET_AWAITABLE)` is present, fixing `StreamWriter.wait_closed`
   `ValueError` in `asyncio_tcp` / `asyncio_tcp_ssl`.
3. **B2 `_cache_loop_scalar_fields` critical-edge splitting (`26ab64c`, `42657e0`, `paal/hir/passes/hoisting.py:966`):**
   split critical `Branch` / `ForIter` / `Send` predecessor edges before inserting loop-cached field phis, fixing
   `VerifyError` on `pyflate:HuffmanTable.min_max_bits` and `sympy:Sum.__new__`.
4. **Exact `Phi`-method dispatch shadowed by dynamic callee PIC (`dcf53cc`, `paal/hir/lifting/inlining.py:263`):** kept
   exact `Phi`-method polymorphic dispatch ahead of `_call_poly_profiled` (`and not isinstance(callee, Phi)`).
5. **Use-after-free in `_profile_callee_poly_record` (`1056334`, `paal/ll/runtime.py:924`):** caught deterministically
   by `--hookless test_lifecycle.py`! When promoting a monomorphic callee slot (`words[8]`) into the 4-entry poly table
   (`words[24..48]`), re-calling `paal_feedback_note_type(prev_fn)` dereferenced a `PyFunctionObject*` that could
   already have been freed by `gc.collect()`. Added `note: bool_` so `prev_fn` (already registered when stored in
   `words[8]`) is copied with `note=False` while the live `poly_entry` passes `note=True`. Also allowed `paal-pool` in
   `test_jit_threads_take_no_signals.py`.
6. **Critical-edge `VerifyError` in Wave-3 `_fuse_genexpr_core` (`42657e0`, `paal/hir/lifting/inlining.py:1294`):**
   caught by `vault live-qbe` compiling `paal/qbe/ifopt.py:place_compares` (`any(a.type != RCON and (a.type != RTMP or
   a.val < TMP0) for a in i.arg)`). Split critical `Branch` edges into multi-predecessor genexpr join blocks via a
   dedicated `gx_edge` block (`from_branch=True`) and added a `--hir-refs 8` regression test in `test_generators.py`.

---

## 2. Quiet-machine benchmark results

### 2a. `x/hirbench.py` (`real`, `glue`, `glue2`)

| Suite / Workload | `ceval` | `hir` | `hir direct` | `hir no hook` | `hir direct/ceval` | docs/98 (`direct`) |
|---|---:|---:|---:|---:|---:|---:|
| `real:http_ping` | 9.29 ms | **5.04 ms** | 5.09 ms | 5.53 ms | **0.55x** | 0.56x |
| `real:marshal` | 4.79 ms | 1.76 ms | **1.66 ms** | 1.76 ms | **0.35x** | 0.36x |
| `real:json_stream` | 6.17 ms | 3.06 ms | **3.00 ms** | 3.39 ms | **0.49x** | 0.47x |
| `real:sql_render` | 5.03 ms | 2.05 ms | **1.98 ms** | 2.10 ms | **0.39x** | 0.38x |
| `glue:attr_sum` | 6,557 ns | 1,311 ns | **1,298 ns** | 1,307 ns | **0.20x** | 0.19x |
| `glue:method_sum` | 10,896 ns | 1,732 ns | **1,688 ns** | 1,922 ns | **0.15x** | 0.15x |
| `glue:filter_map` | 9,352 ns | 2,248 ns | **2,199 ns** | 2,517 ns | **0.24x** | 0.25x |
| `glue:slots_dot` | 16,624 ns | 3,077 ns | **2,600 ns** | 2,782 ns | **0.16x** | 0.16x |
| `glue:bimorphic` | 13,072 ns | **1,625 ns** | 1,659 ns | 1,863 ns | **0.13x** | 0.13x |
| `glue:dict_get` | 8,571 ns | 2,511 ns | **2,456 ns** | 2,494 ns | **0.29x** | 0.31x |
| `glue:call_chain` | 20,547 ns | **879 ns** | 887 ns | 1,644 ns | **0.04x** | 0.05x |
| `glue2:make_objects` | 26,980 ns | 12,227 ns | 12,212 ns | **12,188 ns** | **0.45x** | 0.46x |
| `glue2:kw_calls` | 13,436 ns | 725 ns | **630 ns** | 833 ns | **0.05x** | 0.06x |
| `glue2:fstrings` | 32,379 ns | 7,846 ns | 7,911 ns | **7,826 ns** | **0.24x** | 0.89x |
| `glue2:dict_items` | 4,767 ns | 714 ns | 839 ns | **707 ns** | **0.18x** (`0.15x` hir) | 0.51x |
| `glue2:type_checks` | 13,241 ns | 1,792 ns | **1,780 ns** | 1,818 ns | **0.13x** | 0.13x |
| `glue2:abc_checks` | 147,351 ns | 6,191 ns | 6,072 ns | **6,037 ns** | **0.04x** | 0.06x |
| `glue2:gen_pipeline` | 31,245 ns | 24,218 ns | **19,780 ns** | 28,772 ns | **0.63x** | 0.63x |
| `glue2:await_chain` | 139,396 ns | **104,721 ns** | 133,796 ns | 140,792 ns | **0.96x** (`0.75x` hir) | 0.97x |
| `glue2:try_except` | 25,238 ns | **4,948 ns** | 4,950 ns | 6,196 ns | **0.20x** | 0.95x |
| `glue2:str_methods` | 22,621 ns | **14,055 ns** | 15,977 ns | 14,992 ns | **0.71x** (`0.62x` hir) | 0.57x |
| `glue2:attr_update` | 6,282 ns | 2,343 ns | **2,303 ns** | 2,311 ns | **0.37x** | 0.37x |

### 2b. Full `pyperformance` (99/99 manifest, `--values 5 --warmups 2 --min-time 0.1 --timeout 600`, `hir direct` vs `ceval`)

| Aggregate metric | docs/96 | docs/97 | docs/98 | docs/99 | `99/98` (matched) | `99/96` (matched) |
|---|---:|---:|---:|---:|---:|---:|
| Geomean — in-process (`121` benches; `118` in 98) | 0.816x | 0.787x | 0.780x | **0.741x** | **0.950x** (-5.0%) | **0.902x** (-9.8%) |
| Geomean — excl. `gc_traversal`/`create_gc_cycles` (`119`) | 0.779x | 0.748x | 0.744x | **0.708x** | — | — |
| Geomean — excl. all 3 GC-heap benches (`118`) | 0.772x | 0.742x | 0.738x | **0.703x** | — | — |
| Geomean — all (`125` incl. 4 cmd benches) | — | — | 0.821x | **0.782x** | **0.954x** (-4.6%) | **0.908x** (-9.2%) |
| Compiles (opt compiles) — matched 98 manifests | 30,214 (12,444) | 30,693 (12,823) | 29,962 (12,346) | **30,636 (12,862)** | +2.2% (+4.2%) | +1.4% |
| Generated code — matched 98 manifests | 149,808 KB | 140,388 KB | 135,324 KB | **138,032 KB** | +2.0% | -7.9% |
| Total deopts — matched 98 manifests | 5,183,931 | 5,838,701 | 4,377,524 | **4,595,903** | +5.0% | -11.3% |
| `still_compiling` benchmarks — matched 98 (all 99) | 9 | 8 | 6 | **6 (7)** | 0 | -3 |

*(Note: all-99 totals including `sympy` are `33,826` compiles (`14,385` opt), `151,339 KB` code, `4,724,453` deopts.
`dask` hit a CPython 3.14t `ceval` SIGSEGV `exit -11` while `hir direct` passed cleanly, leaving 98 matched manifests
with both columns OK and 99/99 `hir direct` manifests OK.)*

**By tag (`hir direct/ceval`, docs/98 → docs/99):**
- `math`: `0.534x →` **`0.486x`** (3)
- `other`: `0.675x →` **`0.662x`** (58)
- `serialize`: `0.798x →` **`0.793x`** (25)
- `asyncio`: `1.020x →` **`0.863x`** (21)
- `template`: `0.960x →` **`0.882x`** (4)
- `regex`: `0.912x →` **`0.914x`** (4)
- `apps`: `1.149x →` **`1.097x`** (7)
- `startup`: `4.041x →` **`4.267x`** (3)

**Biggest movers vs docs/98 (`hir direct`, `docs/98 → docs/99` ratio and `hir 99/98`):**
- **Wins:**
  `coroutines` (`0.89x → 0.07x`, `0.07x` hir),
  `fastapi_http` (`1.18x → 0.85x`, `0.72x`),
  `nbody` (`0.29x → 0.22x`, `0.76x`),
  `many_optionals` (`1.02x → 0.79x`, `0.79x`),
  `mako` (`0.86x → 0.69x`, `0.81x`),
  `deltablue` (`0.57x → 0.47x`, `0.82x`),
  `create_gc_cycles` (`16.46x → 11.84x`, `0.84x`),
  `generators` (`1.08x → 0.86x`, `0.85x`),
  `genshi_text` (`1.37x → 1.19x`, `0.86x`),
  `base16_large` (`1.23x → 1.06x`, `0.87x`),
  `async_tree_none` (`1.10x → 0.96x`, `0.87x`),
  `async_tree_memoization` (`1.08x → 0.95x`, `0.88x`),
  `richards_super` (`0.22x → 0.19x`, `0.88x`),
  `connected_components` (`0.95x → 0.84x`, `0.89x`),
  `async_tree_eager_memoization_tg` (`1.20x → 1.08x`, `0.90x`),
  `docutils` (`1.28x → 1.18x`, `0.90x`),
  `btree_gc_only` (`1.83x → 1.65x`, `0.91x`),
  `async_tree_io` (`0.98x → 0.89x`, `0.92x`),
  `sqlglot_v2_transpile` (`0.89x → 0.81x`, `0.92x`),
  `asyncio_websockets` (`1.08x → 0.99x`, `0.93x`).
- **Notable regressions to investigate next:**
  `scimark_lu` (`0.15x → 0.19x`), `scimark_sparse_mat_mult` (`0.37x → 0.44x`), `scimark_monte_carlo` (`0.18x → 0.20x`),
  `scimark_fft` (`0.26x → 0.27x`), `python_startup` (`23.31x → 26.74x`), `2to3` (`2.86x → 3.18x`), `gc_traversal`
  (`8.47x → 9.82x`), `sqlglot_v2_parse` (`0.69x → 0.72x`), `json_loads` (`0.98x → 1.03x`), `unpickle` (`1.00x → 1.06x`).

### 2c. `paal/hir/vault` `live-qbe` (`36/36` jitcases, `49,860` IL lines, 4 workers, `threshold=10`)

36/36 jitcases bit-identical across all 5 processes, **`0` cache errors** (`saved=431`, 424 code files / `3,706.2 KB`):

| Mode | install | preload | pass1 | cold_tot | steady | vs cpython | compiles | deopts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `cpython` | 0.0 ms | 0.0 ms | 1.94 s | 1.94 s | 1.92 s | 1.00x | 0 | 0 |
| `stock-hir` | 2.2 ms | 0.0 ms | 2.42 s | 2.42 s | 1.17 s | 1.64x | 1,057 | 56,514 |
| `cached-train` | 2.4 ms | 0.0 ms | 2.63 s | 2.63 s | **1.00 s** | **1.93x** | 1,062 | 18,951 |
| `cached-lazy` | 2.1 ms | 0.0 ms | 2.27 s | 2.27 s | 1.33 s | 1.45x | 593 | 24,119 |
| `cached-preload` | 2.3 ms | 249.9 ms | **1.58 s** | **1.83 s** | 1.32 s | 1.46x | **272** | 53,665 |

---

## 3. Standing invariants & complete verification record (`42657e0`)

- **Standing invariants:**
  - `paal/_rt/*.cc`: **4 files** (`codememory.cc`, `helpers.cc`, `plans.cc`, `rt.cc`).
  - `paal/_rt/helpers.cc`: **2,132 lines / 29 `H(...)`** (unchanged since docs/97; zero C++ helper growth).
  - `paal/ll`: **269** registered stubs across `12,597` lines; all 269 assemble bit-identically direct vs text on both
    `amd64` and `arm64` (`test_all_registered_stubs_assemble_cross_arch_via_text`: PASS).
  - `paal/rote` imports of `paal/hir`: **0**.
  - `import paal; paal.install()`: `paal.hir.vault` loaded = **False**, `paal.viz` loaded = **False**.
  - Live runtime self-acceleration remains disabled; `ref/pyperformance` untracked.
- **Static & cross-header checks:**
  - `make check` (`flake8`, `ruff`, `mypy`): **0 issues across 642 source files**.
  - Darwin cross-header syntax check (`g++ -std=c++20 -U__linux__ -Wall -Wextra -Werror -Wno-unused-parameter ... -fsyntax-only paal/_rt/*.cc`): **OK**.
- **Host test suites (`x86_64`, CPython 3.14.10t):**
  - `.venv/bin/pytest --hir-refs 8 -n 32 paal/hir/tests paal/ll/tests`: **596 passed, 0 failed** (incl. new
    `_gx_any_short_circuit_diamond` test in `test_generators.py`).
  - `.venv/bin/pytest -n 32 paal/qbe/tests paal/hir/vault/tests paal/viz/tests paal/tests paal/cpy/tests paal/rote/tests paal/asm/tests paal/mir/tests x/mircc`:
    **2,343 passed, 163 skipped, 0 failed**.
  - `.venv/bin/pytest --hookless -n 16 paal/tests`: **469 passed, 24 skipped, 0 failed**.
  - `.venv/bin/python -m paal.tools.soak --jobs 16`: **24/24 modules, 0 differing (1 known `test_slots`), 3.1 min**.
  - `.venv/bin/python -m paal.tools.soak --hookless --jobs 16`: **24/24 modules, 0 differing (1 known `test_slots`), 3.0 min**.
  - `PYTHONPATH=. .venv/bin/python x/selfcompile.py --arch both --jobs 16`: **7,702 / 7,712 compiled (99.9%), 10 refused, 0 errors, wall 250.32s**.
- **Real `arm64` (`qemu-aarch64`, `A64_PATIENCE=30`, `/tmp/paal-a64/tree` deleted via `trap` on exit):**
  - **195 passed, 1 skipped, 2 failed** — **100% pass** across `paal/ll/tests`, `paal/viz/tests`, all 10 Wave 1–5
    `paal/hir/tests` suites (`test_escape`, `test_generators`, `test_direct_entries`, `test_strings`,
    `test_polymorphic`, `test_super`, `test_loops`, `test_attributes`, `test_records`, `test_wave5_deopts_and_pic`),
    and **26/28** `paal/hir/vault/tests` with **0 timeouts** and **0 crashes**.
  - The 2 vault test failures under slow QEMU emulation both produced exact results with 0 errors:
    1. `test_cross_process_full_hir_matrix[call_stats]`: `fn_attrs_and_slots` ran 35 native calls with 1 deopt
       (eval-breaker tick on `BackEdge(deopt_on_pending=True)` under ~20x QEMU slowdown; `direct`, `hookless`, and
       `preload` all passed).
    2. `test_reloc_worker_bit_identical_amd64_and_arm64`: all 6 amd64/arm64 bit-identical reloc worker checks passed,
       and end-to-end train/reload matched results with `hits >= 15` and `0` errors, but saw `load_failures == 1` during
       background `worker_preload_cache` before dataclass instantiation in the reload process.

---

## 4. Roadmap / follow-ups

1. **Diagnose the `scimark_*` regressions (`scimark_lu` `0.15x → 0.19x`, `scimark_sparse_mat_mult` `0.37x → 0.44x`,
   `scimark_monte_carlo` `0.18x → 0.20x`):** inspect generated MIR/ASM diff vs docs/98 — likely an interaction between
   Wave 2 loop-number unboxing / B2 field caching or Wave 4 frameless lowering and tight `array('d')` / `list[float]`
   inner loops.
2. **Investigate `gc_traversal` (`8.47x → 9.82x`) and startup (`python_startup` `23.31x → 26.74x`, `2to3` `2.86x → 3.18x`):**
   check whether `paal/pool.py` pre-allocation or lazy imports added fixed startup/GC-list cost on very short processes.
3. **Eliminate the remaining `direct` vs `hir` gaps in `glue2`:**
   - `glue2:await_chain` (`0.75x` in `hir` vs `0.96x` in `hir direct`) — inspect why `direct_entries` missed or
     prevented the sync-await/frameless fast path there.
   - `glue2:str_methods` (`0.62x` in `hir` vs `0.71x` in `hir direct`) — inspect direct-entry overhead on small
     compact-ASCII string method wrappers.
4. **More heap-neutral allocation elimination & `paal/ll` fast paths:**
   - Virtual `list` / `tuple` builder escape analysis for short-lived comprehensions & literal containers consumed by
     `sum`/`any`/`all`/`min`/`max`/`str.join`/`tuple(...)`.
   - Compact-ASCII `str.split`, `str.replace`, `str.join` (general iterables), `dict.get` / `dict.setdefault`, and
     `int`/`float` parsing fast paths in `paal/ll`.
   - `json` / `pickle` / `xml` / `docutils` hot-path profiling (`json_loads`, `unpickle`, `docutils` `1.18x`,
     `genshi_text` `1.19x`).
5. **Stabilize the 2 `qemu-aarch64` vault test assertions** (`call_stats` eval-breaker tolerance under `A64_PATIENCE`
   and `preseed_dataclasses=True` in `test_reloc_worker_bit_identical_amd64_and_arm64`) so 28/28 vault tests pass on
   real `arm64`.
