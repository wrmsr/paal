# 140 - Call-Boundary Allocation Elimination: `VirtualFunc`, Generalized `<genexpr>` Fusion, Explicit-Pos `**kw` `BUILD_TUPLE`, and `ll_issubclass` Tuple-ABC Caching

**Environment:** CPython 3.15.3t free-threading build (`main`, GCC 13.3.0, **plain `-O3` non-PGO/non-LTO** in `/work/git/.venv`), Linux 6.8.0 `x86_64`, AMD Ryzen Threadripper 3960X (24C/48T).
**Commits:** Baseline `973b5ce7` -> `b99a2bff` (Priorities 2 & 4) -> `23c23c23` (Priority 1.1) -> `fa73cc15` (Priorities 1.2 & 1.3) -> `d56d9c18` (`test_tree` count update).
**Scope:** Addresses Priorities **1, 2, and 4** from the call-allocation study (`paal-call-allocation.md`). Priority 3 (implicit protocol edges such as `LazyObject.__getattribute__` and `BaseContext.__getitem__`) was intentionally left untouched as it is being worked on separately.
**Not measured here:** Full `django_template` / `fastapi` application benchmarks and PGO+LTO CPython runs were not measured in this environment (`django`, `fastapi`, and a PGO+LTO 3.15.3t build are not installed here). All numbers below are apples-to-apples micro-benchmarks reproducing the exact patterns in isolated detached worktrees on an idle machine.

---

## 1. Benchmark Summary (`973b5ce7` vs `d56d9c18`)

Measured strictly sequentially in temporary detached git worktrees (`PAAL_TREE=/tmp/paal-bench-{base,new}`, `PYTHONDONTWRITEBYTECODE=1`), median of 5 trials x 200,000 iterations after warming every benchmark loop and callee to Tier 2 (`optimizing`, `engine='hir'`, `direct_entries=True`, `threshold=20`):

| Kernel (Pattern) | Plain 3.15.3t (ns) | Base `973b5ce7` (ns) | New `d56d9c18` (ns) | Speedup vs Plain | Speedup vs Base | Deopts (base / new) |
|---|---:|---:|---:|---:|---:|---:|
| `direct` (`o.v`, reference floor) | 47.98 | 1.46 | 1.47 | 32.64x | 0.99x | 0 / 0 |
| `forward3` (3-layer `def f(o, **kw): return g(o, **kw)`) | 606.46 | 307.61 | **1.45** | **418.25x** | **212.14x** | 0 / 0 |
| `forward3_kw` (2-layer `def f(o, **kw)` with `off=3`) | 853.64 | 632.64 | **1.46** | **584.68x** | **433.32x** | 0 / 0 |
| `fun` (`(lambda a: a.v)(o)`) | 194.67 | 176.26 | **1.46** | **133.34x** | **120.73x** | 0 / 0 |
| `closed` (`(lambda: o.v)()`) | 247.82 | 212.07 | **1.47** | **168.59x** | **144.27x** | 0 / 0 |
| `merged` (`any(isinstance(i, int) for i in (o.v,)) and o.v`) | 423.97 | 216.36 | **22.81** | **18.59x** | **9.49x** | 0 / 0 |
| `is_json_field` (`any(type(item) is Obj for item in meta)`) | 474.89 | 213.25 | **35.60** | **13.34x** | **5.99x** | 0 / 0 |
| `keep_lazy_empty` (`any(isinstance(arg, Promise) for arg in chain(args, kwargs.values()))`, empty `kwargs`) | 1308.32 | 1247.48 | **204.55** | **6.40x** | **6.10x** | 0 / 0 |
| `keep_lazy_kw` (same `keep_lazy` with `y=2`) | 1563.01 | 1487.16 | **387.07** | **4.04x** | **3.84x** | 0 / 0 |
| `next2_hit` (`next((p for p in aliases if p[1] in recv), aliases[0])`, hit) | 597.76 | 597.39 | **120.95** | **4.94x** | **4.94x** | 0 / 0 |
| `next2_default` (same `next2`, default fallback) | 613.65 | 508.47 | **143.45** | **4.28x** | **3.54x** | 0 / 0 |
| `issubclass_tuple_abc` (2x `issubclass(cls, (Sequence, list, tuple, set, frozenset, deque))`) | 880.04 | 936.88 | **27.50** | **32.00x** | **34.07x** | **37 / 0** |

Direct `ll_issubclass_remembered` resolution after one `ll_issubclass(cls, (Sequence, list, tuple, set, frozenset, deque))` call:
- Baseline `973b5ce7`: `unrelated -> (0, -1)`, `seq_sub -> (1, -1)` (never cached; fell back every call and triggered 37 deopts in `run_issubclass_tuple_abc`).
- New `d56d9c18`: `unrelated -> (0, 0)`, `seq_sub -> (1, 1)` (cached in O(1) on both negative and positive ABC hits; 0 deopts).

---

## 2. Implementation Summary

### 2.1 Priority 2: Explicit-Positional `**kw` `BUILD_TUPLE` Virtualization (`b99a2bff`)

- **Problem:** Wrappers of the form `def f(x, **kw): return g(x, **kw)` compile to `BUILD_TUPLE n; LOAD_FAST kw; CALL_FUNCTION_EX`. `ContainerAndOpLifter.build_tuple` only virtualized `BUILD_TUPLE` when followed by `PUSH_NULL; CALL_FUNCTION_EX`, so `LOAD_FAST kw; CALL_FUNCTION_EX` allocated a real `BuildTuple`, blocking forwarding collapse and splicing.
- **Change (`paal/hir/lifting/lifter/containers.py`):** Added `_can_virtualize_call_ex_args(nxt)` to emit `VirtualTuple` for `BUILD_TUPLE n` (`n <= 8`, pure ref operands) when followed by `LOAD_FAST[_BORROW] k; CALL_FUNCTION_EX` where local `k` is:
  - a `VirtualEmptyDict` (spliced empty `**kw`),
  - a fresh `BuildDict` in `inlining_state.fresh_varkw_dicts` (spliced non-empty `**kw`, e.g. `kfwd2(o, off=3)`), or
  - a root `CO_VARKEYWORDS` parameter whose `EmptyDicts` profile bit 2 is clear (so `CALL_FUNCTION_EX` emits `GuardEmptyDict` and splices the callee; on deopt `VirtualTuple` materializes cleanly via `OP_MAT_TUPLE`).
- **Result:** 3-layer `forward3` and 2-layer `forward3_kw` collapse completely to the `1.45–1.46 ns` loop floor (212x / 433x over baseline) with zero `BuildTuple`, zero `BuildDict`, zero `CallEx`, and zero `GuardEmptyDict` inside the loop.

### 2.2 Priority 4: `ll_issubclass` Tuple-ABC & `_SpecialGenericAlias` Caching (`b99a2bff`)

- **Problem:** `ll_issubclass_remembered` already supported exact-tuple unpacking, but the cold-miss fallback `ll_issubclass` did not unpack tuples; it passed the whole tuple straight to `PyObject_IsSubclass`, which never populated the per-ABC cache (`_ll_abc_remember`). As a result, `issubclass(cls, (Sequence, list, tuple, set, frozenset, deque))` returned `-1` forever from `ll_issubclass_remembered`.
- **Change (`paal/llpy/lib/typechecks.py`):** Extracted `@mir_fn _ll_abc_subclass(derived, cls)` and added an exact-`TUPLE_TYPE_ADDR` unpacking loop to `ll_issubclass` mirroring `ll_isinstance`, checking exact `type`, ABCs (calling `_ll_abc_remember` on every miss), `_SpecialGenericAlias` unwrapping, and unknown/custom-metaclass/nested-tuple fallback in strict left-to-right order without bypassing `ABCMeta.__subclasscheck__` when `derived == item`.
- **Result:** `issubclass_tuple_abc` drops from `936.88 ns` (37 deopts) to `27.50 ns` (0 deopts) (**34.1x faster than baseline**), with zero caller cloning and zero new runtime helpers (`len(_rt.get_helper_addrs()) == 30`).

### 2.3 Priority 1.1: Non-Escaping `MAKE_FUNCTION` & Closure Tuple Virtualization (`23c23c23`)

- **Problem:** `paal/hir` already inlined `(lambda a: a.v)(o)` / `(lambda: o.v)()` and already fused simple `<genexpr>`s (`is_json_field`, `merged`), yet `containers.make_function` eagerly emitted `Leaf MAKE_FUNCTION` (+ closure `BuildTuple` + `SetFuncAttr(8)` + `MaterializeLocal` + `GuardNoFrameObject` + `Release`), leaving `176–229 ns` of allocation and teardown overhead per call.
- **Changes:**
  - **IR & Lifting (`ops.py`, `optraits.py`, `verifyrules.py`, `hoisting/core.py`, `framemodel.py`, `containers.py`, plus virtual-stack guards across lifting/escape/profiling):** Added `VirtualFunc(args=[code_const, *cells])` (zero owned refs, materialized only on escape or cold leave) and `MakeFunction(args=[code_const])` (calling `PyFunction_New(code, func_globals)` via `dlsym`, zero new `_rt` helpers). Inside root `CO_OPTIMIZED` functions (non-observed, non-recording), `BUILD_TUPLE n` followed by `LOAD_CONST <code>; MAKE_FUNCTION; SET_FUNCTION_ATTRIBUTE 8` emits `VirtualTuple` -> `VirtualFunc` -> folded `VirtualFunc(code, *cells)` with zero heap allocations on the fast path. Escaping functions and non-closure `SET_FUNCTION_ATTRIBUTE` flags (`defaults`, `kwdefaults`, etc.) materialize cleanly via `MakeFunction` + `BuildTuple` + `SetFuncAttr`.
  - **Lowering & Deopt VM (`paal/_rt/deopt_vm.cc`, `deoptvm.py`, `deoptemit.py`, `virtuals.py`, `materializer.py`, `corerules.py`, `builtins/ints.py`, `resuming.py`):** Added `OP_MAT_FUNC = 36` to `hir_deopt_vm` supporting both framed (`v_fobj == VREF_NONE`, reading `frame->f_globals` / `PyFunction_GET_GLOBALS(frame->f_funcobj)`) and frameless `[FL]` (`v_fobj != VREF_NONE`, reading `PyFunction_GET_GLOBALS(fobj)` before `OP_FL_PUSH_DEOPT` pushes the frame), with optional closure tuple creation via `PyTuple_New` + `PyFunction_SetClosure`. Vault relocates `Const(CodeType)` via `CoConstRef` and `PyFunction_New` via `HelperSlot`.
- **Result:** `fun` drops `176.26 -> 1.46 ns` (**120.7x**), `closed` drops `212.07 -> 1.47 ns` (**144.3x**), and `is_json_field` drops `213.25 -> 35.60 ns` (**6.0x**) with zero `MakeFunction` / `BuildTuple` / `SetFuncAttr` on hot paths.

### 2.4 Priorities 1.2 & 1.3: Multi-Stage `<genexpr>` Fusion (`VirtualTuple`/small `BuildTuple`, Dict Views, `itertools.chain`, `next`) (`fa73cc15`)

- **IR & Lowering (`graphs.py`, `printing.py`, `verifying.py`, `guards.py`, `quiet.py`, `hoisting/common.py`, `framelessplan.py`, `mirstate.py`, `termrules.py`):** Added an optional `viter: Value | None` field to `ForIter` so fused `<genexpr>` loops can step a `VirtualDictIter` directly into `vi.dict_val_home` and read the yielded ref via `DictIterVal` without touching `frame->stackpointer` (working in both framed and frameless `[FL]` modes while keeping `term.state` as a clean leave-only `FrameState` at `first_ins`).
- **Entry Type Seeding & `VirtualEmptyDict` Views (`lifter/core.py`, `lifting/attributes.py`):** Seeded entry `TypeFact(tuple)` for `*args` (`CO_VARARGS`) and `TypeFact(dict)` for `**kwargs` (`CO_VARKEYWORDS`) on non-observed function entry, and preserved `VirtualEmptyDict` on `LOAD_ATTR values|keys|items + NULL|self`.
- **Generalized Multi-Stage `<genexpr>` Fusion (`inlining/genexpr.py`, `inlining/core.py`, `lifter/control.py`):**
  - **Small static tuple unrolling (`VirtualTuple` 0..4, `BuildTuple` 0..4, empty `()`):** Unrolls 1..4 elements directly with no `Length`, `Item`, or loop back-edge, letting PEA eliminate `BuildTuple 1` in `merged(o)` (`216.36 -> 22.81 ns`, **9.5x**).
  - **Dict / `frozendict` / `.keys()` / `.values()` sources:** Emits an O(1) `Length dict != 0` fast skip before entering a zero-allocation `Dup` + `VirtualDictIter` + `ForIter(viter=vdi)` + `DictIterVal` loop (closing `d_own` on both exhaustion and short-circuit exits and keeping `d_own` in `drops` on deopt).
  - **`itertools.chain` + view elision:** Intercepts adjacent `CALL 0 (dict.values|keys)` -> `CALL k (itertools.chain)` -> `CALL 0 (<genexpr>)` prefixes before emitting `CallC` or `Call`, setting `call0_state` at the earliest elided call so Django's `keep_lazy` wrapper (`itertools.chain(args, kwargs.values())`) allocates zero `MakeFunction`, zero `dict_values`, zero `itertools.chain`, and zero `PyGenObject` (`1247.48 -> 204.55 ns` empty kwargs, **6.1x**; `1487.16 -> 387.07 ns` non-empty kwargs, **3.8x**).
  - **1-arg & 2-arg `next(<genexpr>[, default])`:** Added `next` to `_FUSED_REDUCERS` and scanned `1..8` pure default instructions before `CALL 2` in `ControlLifter`. Emits source guards upfront at `call0_state` (preserving `iter(src)`-before-`default` exception order), speculatively lifts pure default ops with every leaving op's `FrameState` pinned to `call0_state` (preserving `default`-before-advancing-generator order and rolling back cleanly on any impure op), steals owned body locals on yield short-circuit to avoid `Dup`/`Close`, and leaves at `call0_state` on 1-arg exhaustion (`StopIteration`). FastAPI's `request_params_to_args` pattern drops `597.39 -> 120.95 ns` (**4.9x**) on hit and `508.47 -> 143.45 ns` (**3.5x**) on default fallback.

---

## 3. Verification

- **`make fgc`:** Passed with exit code 0 across all 1,296 source files (`fixdocstrings`, `ruff`, `dataclasses`/`matching`/`manifests`/`gitgenerated` 46/46 `[unchanged]`, `flake8`, `mypy`).
- **Native & cross-arch checks:**
  - `len(_rt.get_helper_addrs()) == 30` (within the 30-helper cap).
  - Darwin `g++ -U__linux__ -fsyntax-only -std=c++20 -Wall -Wextra -Wno-unused-parameter -Werror` on `paal/_rt/deopt_vm.cc`: 0 warnings/errors.
  - Cross-arch (`arm64` + `amd64`) assembly verified for all registered `llpy` stubs (`test_all_registered_stubs_assemble_cross_arch_via_text`), `test_cross_arch.py`, and the new `ForIter(viter=VirtualDictIter)` / `VirtualFunc` / `next2` workloads.
- **Refcount & Vault verification:**
  - `paal/hir/tests/test_m8_deopts_and_pure.py`, `paal/hir/tests/test_deopt_vm.py::test_deopt_vm_mat_func_and_closure_refcounts`, and all 4 tests in `paal/hir/tests/test_genexpr_and_closures.py` passed under `--hir-refs 8` (including Vault `compile_relocatable` + `materialize_artifact` round-trips).
  - `paal/hir/vault/tests/{test_unit,test_hir_features}.py` + `paal/hir/tests/test_lifetime.py`: 25 passed.
  - `paal/tests/test_clean.py` + `paal/hir/matching/tests/test_tree.py` + `paal/tests/test_self_accel.py::test_rt_self_accel_no_enqueue_and_user_only_idle`: 22 passed.
- **Broad test suites:**
  - `./python -m pytest --skip-backends -n 32 -q`: **3,022 passed**, 6 skipped, 1 xfailed, 3 failures:
    1. `paal/hir/matching/tests/test_tree.py::test_deterministic_fingerprint_and_direct_passthrough`: fixed in `d56d9c18` (`61 -> 62` core lowering rules after adding `MakeFunction`).
    2. `paal/hir/tests/test_body_globals.py::test_the_compile_runs_nothing_of_an_object_it_only_names`: traced to a pre-existing check in baseline `973b5ce7` at `paal/clean.py:286` (`not isinstance(x, type) and hasattr(x, 'adopt_clean')` invoking `__class__`/`__getattr__` on user objects in `pins`); left untouched as out of scope.
    3. `paal/tests/test_self_accel.py::test_rt_self_accel_no_enqueue_and_user_only_idle[False]`: xdist interference only; passed cleanly standalone (`[False]` and `[True]`).
  - `./python -m pytest --hookless -n 16 paal/tests -q`: **677 passed**, 29 skipped, 0 failed.
- **CPython stdlib differential soak (`paal.tools.soak`):**
  - Quick set (`--engine hir --direct-entries`, 24 modules x 3 rounds): **24/24 modules, 0 differing** (2 known).
  - Targeted modules (`test_dictviews`, `test_scope`, `test_abc`, `test_genexps`, `test_generators`, `test_builtin`, `test_itertools`, `test_functools`): **8/8 modules, 0 differing** under both `--engine hir --direct-entries` and `--engine hir --direct-entries --hookless`.
