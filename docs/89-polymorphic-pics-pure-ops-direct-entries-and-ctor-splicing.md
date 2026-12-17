# 89 - Polymorphic PICs, pure built-in ops, default direct entries/SEND stub, constructor splicing, and folded inlining

2026-11-23, following docs/88: a second autonomous performance pursuit on `paal/hir` targeting sparse, boring glue code
across all four real programs (`http_ping`, `marshal`, `json_stream`, `sql_render`), preserving exact Python frame
visibility (tracebacks, `sys._getframe()`, `f_locals`, exception handlers, signals), keeping C++ minimal, and verifying
unconditional first-class support for both amd64 and arm64 (Linux QEMU + Darwin).

**Environment & interpreter:** AMD Ryzen Threadripper 3960X (48 vcores; up to 44 used for parallel test/soak runs).
Host interpreter built fresh for this work chunk: **CPython 3.14.10t** (`--enable-shared --disable-gil
--enable-optimizations --with-lto`, pinned commit `b703b2c5e704341d61e367b9b940b77ed11dded0`, GCC 13.3.0 **PGO+LTO**)
at `/om/.pyenv/versions/3.14.10t-pgo-lto`. Cross-compiled **aarch64 CPython 3.14.10t** (`--enable-shared --disable-gil`)
and `aarch64` `paal._rt` built at `/tmp/paal-a64` and run under `qemu-aarch64`. All `hirvary` and `hirbench` timings
below were run on an otherwise idle machine against the clean baseline snapshot `d22f44f`.

## The short version

1. **M1 (`2df7896`): polymorphic inline caches, typed `__class__`, immutable `GuardType`, `CallC` fix.** Added
   non-leaving `IsTypeVersion` and bimodal `LOAD_ATTR`/`CALL` PICs, typed `obj.__class__` (when resolving to
   `object.__class__`), preserved `GuardType` facts for immutable static C types (`IMMUTABLE_TYPES`) across Python
   calls and loop headers, and fixed `CallC` on constant method descriptors.
2. **M2 (`143eb3d`): pure containers, typed unpacking, inline `CopyFreeVars`, spliced comprehensions, lazy
   `GuardNoFrameObject`.** Added pure stealing `BuildTuple`/`BuildList`/`ListAppend` (`paal_make_tuple_steal`,
   `paal_make_list_steal`, `paal_list_append_steal`), typed `UNPACK_SEQUENCE` (`GuardTupleLen`+`TupleItem`,
   `UnpackList`+`UnpackItem`), inline `CopyFreeVars`, `LOAD_FAST_AND_CLEAR` inside spliced bodies (unlocking inlined
   list comprehensions), and deferred `GuardNoFrameObject` emission until a cached local is actually read/used.
3. **M3 (`ac08ba8`): pure non-callback C/record calls, `METH_METHOD`, wrapper splicing, fast varargs.** Lowered pure
   `list.append` to `ListAppend`, added `CallC(pure=True)` (for proven callback-free C methods such as `list.pop`,
   `StringIO.write`/`getvalue`, `str`/`bytes` helpers, `re.Pattern.match`/`Match.end`, `_json.encode_basestring*`,
   `abc.get_cache_token`) and `CallRecord(pure=True)` with cold-path `emit_pure_callee_raised` for exact tracebacks,
   direct `METH_METHOD` (`PyCMethodObject`) C calls, `(*args, **kwargs)`/`kwonly`/`CALL_KW` splicing with
   `VirtualTuple`/`VirtualEmptyDict` elision, and fast C++ varargs & plain `CALL_FUNCTION_EX` frame pushing.
4. **M4 (`d328aaa`): constant bound methods + 4-way polymorphic PICs.** Added `types.MethodType` (plain Python bound
   methods) to `IMMUTABLE_TYPES` and `is_definition`, unwrapping them directly into `(func, self)` at `CALL`/`CALL_KW`/
   `CALL_FUNCTION_EX` and `CallKnown`. Extended `Receivers` to 4 words (`paal_profile_seen_four`) and generalized
   `split_polymorphic` to N-way (2..4) `LOAD_ATTR` and `CALL`/`CALL_KW` PICs with a shared-method `TypeFact` guard.
5. **M5 (`871197a`): direct `SEND` stub (`paal_hir_send_stub`).** Added a shared native stub for `SEND` (`yield from`
   generator resumptions, paired with `paal_hir_send_ended`) alongside `_for_iter_stub` and the direct call entries,
   eliminating C `paal_send` / `paal_rt_gen_resume` overhead across generator pipelines like `json_stream`.
6. **M6 (`50b9117`, `d7c7792`): default direct entries, heap-class constructor splicing, top-level dict ops.** Enabled
   `direct_entries=True` (and the generator stubs) by default for `hir`, added general heap-class constructor splicing
   (`AllocInstance` + spliced `__init__` across `CALL`/`CALL_KW`/`CALL_FUNCTION_EX`/`ABCMeta` with
   `CalleeFrame.ctor_inst` and 0-arg `object.__init__`), and enabled top-level `Contains(dict)` and `DictItem` (gated
   on `instr.handler is None` so `try: d[k] except KeyError:` stays deopt-free).
7. **Arm64-Darwin test fix (`94a3c52`).** Real Apple Silicon `arm64-darwin` runs passed all 3,196 non-pyqbe tests
   (including all `paal/hir/tests` and `paal/tests`); the 65 failures were `amd64_sysv` ELF host-`cc` calls hardcoded in
   `paal/pyqbe/tests/`. Exposed `pyqbe.main.default_target()` / `harness.native_target()`, updated `test_exec.py` to
   compile/run for the host native target (`arm64_apple` on macOS arm64), gated native `cc` execution in
   `test_asmemit.py` and `fuzz.py`, and resolved paths in `conftest.py` so `--skip-backends` honors symlinks.
8. **M7 (`bccc16f`): `omcore` frozen dataclass ctors, direct `object.__setattr__`, pure `DictGet`/`bool`/`CallRecord`,
   folded inline budget.** Added `types.WrapperDescriptorType` to `IMMUTABLE_TYPES`/`is_definition`, recognized
   `omcore.dataclasses` frozen `__init__` (`LOAD_DEREF <object.__setattr__ cell>`) in `sites/records.py` +
   `paal_new_dataclass` (bit-0 tagged cell check) and lowered `object.__setattr__(owner, 'const_str', val)` directly to
   `StoreField` via `_rt.plan_field_store(..., True)`. Promoted `CallRecord(pure=True)` to top level (with `TypeFact`
   propagation and zero-warmup-deopt `paal_new_tuple_record`), added pure `DictGet` (`paal_dict_get_default_exact`) and
   typed `bool(x)`, folded `type(Const)` / `type(known_type)` to constants, and excluded `_only_raises` blocks from the
   inline bytecode cap while raising `_MAX_INLINE_INSTRS` to 76 behind the post-folding `_MAX_INLINE_LIFTED_OPS = 85`
   guard (allowing helpers like `Checks.isinstance`/`not_isinstance` to fold from 68 instructions to ~4 ops and splice).

## 1. Idle PGO+LTO benchmark results (`d22f44f` -> `bccc16f`)

### A/B wall-clock comparison (`x/hirvary.py`, `--jobs 6 --repeat 6`, idle machine, PGO+LTO CPython 3.14.10t)

| workload | `base` (`d22f44f`) median (least) | `m6b` (`94a3c52`) median (least) | `final` (`bccc16f`) median (least) | `final / base` |
|---|---:|---:|---:|---:|
| `http_ping` | 6.834 ms (6.680) | 6.622 ms (6.478) | **6.612 ms** (6.481) | **0.967x (-3.3%)** |
| `marshal` | 3.193 ms (3.162) | 3.050 ms (2.998) | **2.968 ms** (2.901) | **0.930x (-7.0%)** |
| `json_stream` | 4.194 ms (4.174) | 4.061 ms (3.991) | **4.069 ms** (4.020) | **0.970x (-3.0%)** |
| `sql_render` | 3.443 ms (3.408) | 3.210 ms (3.187) | **3.111 ms** (3.072) | **0.904x (-9.6%)** |

Raw samples (`final`, ms/call):
- `http_ping`: `6.481 6.584 6.596 6.627 6.791 6.931`
- `marshal`: `2.901 2.927 2.960 2.975 3.010 3.031`
- `json_stream`: `4.020 4.021 4.051 4.087 4.103 4.124`
- `sql_render`: `3.072 3.097 3.108 3.114 3.163 3.175`

### Full comparison vs PGO+LTO CPython 3.14.10t ceval (`x/hirbench.py real`, idle machine, `bccc16f`)

| workload | ceval ns | opto ns | hir direct ns | hir no hook ns | opto/ceval | **hir direct/ceval** | hir no hook/ceval | **hir direct / opto** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `http_ping` | 9,471,856 | 7,620,305 | **6,472,682** | 6,752,870 | 0.80x | **0.68x (1.46x)** | 0.71x | **0.85x (-15.1%)** |
| `marshal` | 4,896,754 | 3,288,820 | **2,723,098** | 2,846,261 | 0.67x | **0.56x (1.80x)** | 0.58x | **0.83x (-17.2%)** |
| `json_stream` | 6,315,081 | 4,894,873 | **3,897,806** | 4,306,237 | 0.78x | **0.62x (1.62x)** | 0.68x | **0.80x (-20.4%)** |
| `sql_render` | 5,159,309 | 4,122,829 | **3,090,464** | 3,257,914 | 0.80x | **0.60x (1.67x)** | 0.63x | **0.75x (-25.0%)** |

Machine code footprint across the four real benchmarks settled at **6,655 KB** for `hir direct` vs **7,397 KB** for
built-in `opto` (**-10.0%** less code while running **15-25%** faster).

### Single-request instruction & I-cache footprint (`x/hirfoot.py`, `base` hir vs `final` direct)

| workload | `base` hir instrs (lines, funcs) | `final` direct instrs (lines, funcs) | total delta | `paal _rt` instrs delta | vs built-in `opto` |
|---|---:|---:|---:|---:|---:|
| `http_ping` | 888,650 (10,765, 203) | **848,590** (10,805, **184**) | **-40,060 (-4.5%)** | **-88,954 (-39.1%)** | -13.2% (vs 977,940) |
| `marshal` | 501,540 (2,868, 55) | **454,957** (**2,747**, **50**) | **-46,583 (-9.3%)** | **-46,275 (-42.4%)** | -10.6% (vs 509,085) |
| `json_stream` | 13,166,003 (4,871, 66) | **12,443,598** (4,934, **57**) | **-722,405 (-5.5%)** | **-1,774,718 (-49.2%)** | -18.6% (vs 15,281,403) |
| `sql_render` | 1,435,032 (4,705, 110) | **1,288,678** (**4,605**, **94**) | **-146,354 (-10.2%)** | **-165,804 (-34.9%)** | -25.1% (vs 1,721,514) |

Key footprint shifts visible in `final`:
- **`marshal`:** `paal_call_known_defaults` and `paal_rt_eval_pushed_frame_known` vanished from the top 16 outside
  generated code once M7 folded `Checks.isinstance` from 68 instructions down to ~4 ops and spliced it into callers;
  total cache lines fell by 121 (-4.2%).
- **`sql_render`:** 16 fewer functions entered (110 -> 94), 100 fewer cache lines (4,705 -> 4,605), `paal_call_py`
  down 42% (34,639 -> 20,143), `paal_copy_free_vars` eliminated from top 16 (42,208 -> gone), and `omcore` frozen
  dataclasses construct directly via `CallRecord(pure=True)` or `AllocInstance` + `StoreField`.
- **`json_stream`:** both `paal_rt_gen_resume` (874,485 instrs) and `paal_send` (142,292 instrs) vanished from top 16
  via `_for_iter_stub` + `_send_stub`, cutting `paal _rt` instructions nearly in half (-49.2%), and M7 spliced
  `JsonValueBuilder._emit_value` out of the entered-function table (66 -> 57).
- **`http_ping`:** 19 fewer functions entered (203 -> 184) and `paal _rt` dropped 39.1% (227,416 -> 138,462).

## 2. Highlights & soundness lessons

1. **Top-level `DictItem` inside `try: d[k] except KeyError:` (`d7c7792`).** Lifting top-level `d[k]` to `DictItem`
   inside `try/except` caused 3,900+ deopts in `marshal` on expected `KeyError` misses; gating top-level `DictItem` on
   `instr.handler is None` kept the fast path on non-exceptional lookups with zero deopt storms.
2. **Virtual value materialization before `StoreField` (`d7c7792`).** Spliced `__init__` methods taking `*args` or
   `**kwargs` (e.g. `self.args = args`) hold `VirtualTuple`/`VirtualEmptyDict` on the stack; `_store_in_body` and
   `_object_setattr` must materialize them via `lf.as_object` before passing a real `_PyStackRef` to C.
3. **Why `Checks.isinstance` and `omcore.dataclasses` were the hidden bottleneck in M7.** Disassembling rejected
   splices exposed two orthogonal gaps: (a) `omcore.dataclasses` generates frozen `__init__` calling a closure cell
   holding `object.__setattr__` directly rather than `__dataclass_builtins_object__.__setattr__`, missing both
   `RecordCtor` and `StoreField`; (b) `Checks.isinstance`/`not_isinstance` have 68 bytecode instructions, almost all in
   the slow `tuple`/`all(...)` and `self._raise(...)` paths, so counting raw bytecode instructions against 48 rejected
   them before `type(Const(cls)) -> Const(type)` could fold the entire body to ~4 ops. Fixing both in M7 delivered
   +3.1% extra wall-clock speedup on `sql_render` and +2.7% on `marshal` with zero I-cache bloat.
4. **Exact cell validation in `paal_new_dataclass`.** Tagging bit 0 of the 8-byte-aligned `PyCellObject *` in
   `RecordCtor.cell_addr` distinguishes stdlib frozen cells (must hold `&PyBaseObject_Type`) from `omcore` frozen cells
   (must hold `paal_object_setattr`) with zero extra ABI arguments on amd64 or arm64.

## 3. Validation (final commit `bccc16f`)

All checks were run against the final commit `bccc16f` on isolated detached worktree snapshots:

| suite / check | platform / interpreter | result |
|---|---|---|
| `paal/hir/tests` (real QEMU `aarch64`, `/tmp/paal-a64`) | aarch64 Linux CPython 3.14.10t | **473 passed, 1 skipped** (0 failed) |
| `pytest paal` (full repo: HIR, baseline, pyqbe, pyasm, mir) | x86_64 Linux PGO+LTO 3.14.10t | **3,709 passed, 169 skipped, 8 xfailed** |
| `pytest paal/hir/tests --hir-refs 8` | x86_64 Linux PGO+LTO 3.14.10t | **474 passed** |
| `pytest paal/tests --engine hir` | x86_64 Linux PGO+LTO 3.14.10t | **400 passed, 261 skipped** |
| `pytest paal/tests --engine hir --hookless` | x86_64 Linux PGO+LTO 3.14.10t | **389 passed, 272 skipped** |
| `soak --engine hir --full` (110 CPython stdlib modules) | x86_64 Linux PGO+LTO 3.14.10t | **110 modules, 0 differing** (3 known) |
| `soak --engine hir --hookless --full` (110 modules) | x86_64 Linux PGO+LTO 3.14.10t | **110 modules, 0 differing** (1 known) |
| `soak --full` (110 modules, built-in engine) | x86_64 Linux PGO+LTO 3.14.10t | **110 modules, 0 differing** (3 known) |
| `paal/hir/tests/test_independence.py` & `test_cross_arch.py` | amd64 + arm64 assembly | **all passed** |
| `make check` (`flake8`, `ruff`, `mypy`) | 627 source files | **0 issues** |
| C++ `-U__linux__` syntax check (`helpers.cc`, `rt.cc`) | `g++` & `clang++` (`-std=c++20`) | **0 errors** |
| `arm64_apple` golden asm (`llvm-mc -triple=arm64-apple-macosx14.0.0`) | 80 pyqbe tests + 64 C drivers | **0 errors** |
