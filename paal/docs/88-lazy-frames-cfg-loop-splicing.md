# 88 - Lazy callee frames for in-body call-outs, CFG and loop splicing, and HIR passes

2026-11-22, following docs/87: continuing the performance pursuit on `paal/hir` with the four real glue programs
(`http_ping`, `marshal`, `json_stream`, `sql_render`), preserving exact Python frame visibility (tracebacks,
`sys._getframe()`, `f_locals`, exception handlers, signals), keeping C++ minimal, and maintaining first-class amd64
and arm64 support.

**Environment & interpreter caveat:** AMD Ryzen Threadripper 3960X (48 vcores; up to 44 used for parallel test/soak
runs). CPython `3.14.10` free-threaded (`--enable-shared --disable-gil`, built with GCC 13.3.0 `-O3`, **neither PGO
nor LTO**). As noted in docs/68, a non-PGO/LTO interpreter flatters JIT/ceval ratios; A/B comparisons below are
always against the clean baseline snapshot at `74442a1` on the same idle machine.

## The short version

1. **`f_locals` is already lazy in CPython 3.14 (PEP 667)** (section 1). On `_PyInterpreterFrame`, `f_locals` and
   `frame_obj` stay `nullptr` for `CO_OPTIMIZED` functions; `frame.f_locals` returns a `PyFrameLocalsProxyObject`
   that reads and writes `frame->localsplus[]` directly without eagerly building a dict. What a lazily materialized
   callee frame actually needs is the `_PyInterpreterFrame` C struct and valid `_PyStackRef` entries in `localsplus[]`
   - which we now populate on the fast path with **zero-refcount borrowed stackrefs** and tear down in 3 instructions.
2. **Milestone 1 (`09d3ec9`): un-inlined call-outs inside spliced bodies + borrowed lazy frames + pure built-in ops**
   (section 2). Spliced bodies (including nested splices up to depth 3) may now execute arbitrary call-outs (`Call`,
   `CallKnown`, `CallC`, `CallBuiltin`, `CallRecord`, `CallGetter`, `Leaf`, `Compare`, `MakeContainer`, `DeleteField`)
   by lazily pushing the callee `_PyInterpreterFrame` chain right before the call-out and popping it in O(1) when
   untouched. Cold never-executed sites stay as `Leave` (`can_call_out`). Profitability gating
   (`MAX_UNCONDITIONAL_CALLOUTS=0`, `MAX_MONO_CALLOUTS=1`, `MAX_CONDITIONAL_CALLOUTS=2`) avoids I-cache bloat while
   capturing monomorphization wins (such as polymorphic wrapper dispatch in `sql_render`). Pure C built-in ops
   (`Length`, `DictItem`, `Contains`, `Truth` for `set`/`frozenset`/`deque`, pure `object.__init__`) keep common
   helpers frame-free.
3. **Milestone 2 (`4155e4d`, `21745d0`): real CFG splicing (no diamond blowup) + spliced `while` and `for` loops**
   (section 3). Replaced the path-duplicating tree walker `_splice` with reverse-postorder CFG splicing (`_splice_cfg`)
   with SSA joins/phis for locals, stack entries, and deferred releases, unboxed numeric loop counters, pure `GetIter`
   for built-in iterables (and generators), in-place `Release` inside loops, and in-body `BackEdge` and `ForIter`
   (sharing `loops.py`'s inline `list`/`tuple`/`range` fast paths with lazy callee-frame materialization only on the
   generic/periodic/finalizer cold paths). Also fixed two real soundness bugs uncovered by testing: exact refcount
   hand-off before `_PyEval_EvalFrameDefault` (`paal_hir_own_pushed` so `__del__` sees exact refcounts after a deopt)
   and marking all locals loop-variant in `observed=True` graphs (`_scan_loops`).
4. **Milestone 3 (`db38096`, `7e7c9f2`): HIR middle-end passes** (section 4). Added `FoldConstants` (constant/identity
   folding, trivial self-referencing loop-phi elimination such as invariant `for_iter` iterators, dead-branch pruning
   preserving synthetic `resumed` keep-alive edges, and pure DCE) and `EliminateGuards` (dominator-tree reuse for
   immutable `GuardIs`/`UnboxInt`/`UnboxFloat` + single-pass forward RPO dataflow intersection over a strict
   non-clobbering allowlist for mutable-world guards).
5. **Measured results** (section 5). Every real benchmark dropped total instructions (`hirfoot`): `http_ping` `-22,773`
   (`-2.3%`, `227 -> 203` functions entered), `marshal` `-3,477` (`-24` cache lines, `60 -> 55` functions),
   `json_stream` `-55,023` (`-12` cache lines, `72 -> 66` functions), `sql_render` `-9,621`. Idle-machine median wall
   time (`hirvary`, 6 procs): `sql_render` **0.973x** (`4.712 -> 4.584 ms`, least `4.425 ms`), `http_ping` **0.994x**
   (`7.975 -> 7.927 ms`, least `7.796 ms`), `marshal` **1.000x** (`4.627 -> 4.625 ms`), `json_stream` `1.006x`
   (`5.810 -> 5.846 ms`). Full `x/hirbench.py real`: `0.55x-0.57x` vs plain `-O3` ceval (`0.54x-0.59x` hookless).
6. **Validation** (section 6). Clean `make check` (flake8, ruff, mypy 622 files), C++ `-U__linux__` syntax clean under
   both `g++` and `clang++`, `test_cross_arch.py` (amd64 + arm64) and QEMU `aarch64` pyqbe corpus (56/56), whole-tree
   pytest (3,688 tests), `paal/hir/tests` under `--hir-refs 8` (453/453) and `--direct-entries` (453/453), `paal/tests`
   under `--engine hir` and `--engine hir --hookless`, and **all four CPython stdlib soaks with 0 differing modules**:
   `--engine hir --full` (110 modules), `--engine hir --hookless --full` (110 modules), `--engine hir --direct-entries`
   (24 modules), and built-in `--full` (110 modules).

## 1. Answering the `f_locals` laziness question

In CPython 3.14 (`Include/internal/pycore_interpframe_structs.h`, PEP 667):

- For any `CO_OPTIMIZED` function frame (`_PyInterpreterFrame`), `frame->f_locals` is `nullptr` and `frame->frame_obj`
  is `nullptr`. Neither a `PyFrameObject` nor a locals dict is allocated on frame push.
- Only when Python code actually inspects a frame (e.g. `sys._getframe()`, traceback creation, debugger) does CPython
  lazily allocate `PyFrameObject` via `_PyFrame_GetFrameObject()`.
- Even after `PyFrameObject` is created, reading `frame.f_locals` returns a `PyFrameLocalsProxyObject` (PEP 667),
  which is **already a lazy mapping proxy** backed directly by `frame->localsplus[]` + `code->co_localsplusnames`.
  No dict is eagerly materialized unless user code explicitly calls `dict(frame.f_locals)` or iterates all keys.
- Therefore, no custom `f_locals` proxy implementation is needed. The actual cost of materializing a spliced callee
  frame around a call-out is filling `_PyInterpreterFrame` + `localsplus[]` and tearing it down afterwards - which
  our borrowed-stackref push (`paal_hir_push_callee`) and O(1) fast pop (`paal_hir_leave_callee`) reduce to pointer
  copies with zero reference-count traffic on the fast path.

## 2. Milestone 1: Lazy callee frames for un-inlined call-outs (`09d3ec9`)

### Runtime mechanism (`paal/_rt/rt.cc`, `paal/_rt/rt.hh`, `paal/_rt/helpers.cc`)

Three small runtime helpers support arbitrarily nested (`depth` 1..3) lazy callee frame materialization around
un-inlined call-outs, slow-path releases, periodic back-edge checks, and generic `ForIter` steps:

- `paal_hir_push_callee(tstate, prev, func, values, shape)`: on the fast path (`!_Py_MakeRecCheck &&
  py_recursion_remaining > 0 && _PyThreadState_HasStackSpace`), pushes `_PyInterpreterFrame` directly onto
  `tstate->datastack_top` using **zero-refcount `PyStackRef_FromPyObjectBorrow`** for `f_funcobj`, `f_executable`,
  every local/freevar, and every stack slot below the top `take` taking-call window; only the top `take` slots of
  taking calls (`Call`/`CallKnown`/`CallGetter`) take owned references via `PyStackRef_FromPyObjectNew`. On datastack
  overflow it falls back to `_PyEvalFramePushAndInit`.
- `paal_hir_leave_callee(tstate, caller, callee, entry_breaker, flags)`: checks `caller->frame_obj` (`flags & 2`),
  each `f->frame_obj` in `callee..caller`, and `eval_breaker != entry_breaker` (`flags & 1`). When clean and on the
  current datastack chunk, pops each frame in O(1) (`paal_rt_leave_recursive_py`, `tstate->current_frame = prev`,
  `tstate->datastack_top = (PyObject **)f`) with **zero DECREFs and zero `_PyEval_FrameClearAndPop`**.
- `paal_hir_own_pushed(caller, callee)` + `paal_hir_finish_pushed(tstate, caller, callee, result, pops, next_offsets,
  flags)`: cold hand-off path (exception, `frame_obj` created, signal, or monitoring). `paal_hir_own_pushed` upgrades
  every non-null borrowed slot in `callee..caller` via `PyStackRef_MakeHeapSafe` so JIT `state.drops` can be closed
  *before* `_PyEval_EvalFrameDefault` runs (preserving exact refcounts for `__del__` during interpreter continuation).
  `paal_hir_finish_pushed` then pops lent inputs, pushes `result` (unless `PAAL_HIR_NO_RESULT`), handles pending work
  while `callee` is still at the call offset, advances `instr_ptr`, and unwinds/runs each frame in `callee..caller`.

### Pure built-in ops & experimental lessons

Adding pure C ops (`Length`, `DictItem`, `Contains` for `str`/`dict`/`frozenset`, `Truth` for `set`/`frozenset`/
`deque`, pure `object.__init__`) removes unnecessary frame pushes in common helpers (`len(x)`, `d[k]`, `k in d`,
`not dq`). `paal_dict_probe_pure` uses `PyMutex_LockFast(&dict->ob_mutex)` (avoiding `Py_BEGIN_CRITICAL_SECTION`'s
TLS lookup) and handles `DK_IS_UNICODE` via `_PyDict_GetItemRef_KnownHash_LockHeld` and `DICT_KEYS_GENERAL` via
pointer-identity probing (bailing out with `-1` on any hash collision so user `__eq__` never runs without a frame).

Two measurement-driven lessons shaped Milestone 1:

1. **Blindly splicing multi-callout bodies regresses I-cache.** An initial build that allowed any unconditional
   call-outs regressed `http_ping` to `1.076x` (`+231 KB` code) because pushing/popping callee frames around bodies
   that always call out added `paal_hir_push_callee`/`leave_callee` work plus caller I-cache lines. Gating on
   `MAX_UNCONDITIONAL_CALLOUTS = 0`, `MAX_CONDITIONAL_CALLOUTS = 2`, and `MAX_MONO_CALLOUTS = 1` (allowing 1
   unconditional call-out *only* when caller-known type/const facts monomorphized a polymorphic attribute or call
   site inside the body, e.g. `PartTransform.__call__` in `sql_render`) kept the win without bloating `http_ping`.
2. **Cold-site filtering (`can_call_out`) is essential.** Never-executed error/cold calls inside profiled spliced
   bodies must stay as `Leave` rather than generating dead call-outs or splicing cold callees.
3. **Top-level `dict[k]` / `k in dict` stays on CPython's lock-free path.** `DictItem` and `Contains(dict)` are gated
   to `lf.inline is not None` so top-level `marshal` keeps CPython's lock-free `_Py_dict_lookup_threadsafe` without
   extra type guards.

## 3. Milestone 2: Real CFG splicing and spliced loops (`4155e4d`, `21745d0`)

Previously, `_body_of` and `_splice` walked a spliced callee as a tree: diamond control flow duplicated every shared
tail exponentially, and any loop (`JUMP_BACKWARD` / `FOR_ITER`) rejected the body outright.

- **RPO CFG splicing (`_splice_cfg`):** `_body_of` collects reachable blocks in reverse postorder and counts each
  block's static instructions once against `_MAX_INLINE_INSTRS = 48`. `_splice_cfg` lifts blocks in RPO with local
  `_BodyJoin` tables producing SSA `Phi`s for stack entries, locals, and deferred releases, plus `maybe_unbound`
  tracking (so reading a local that may be unbound after a 0-iteration loop cleanly emits `Leave` and lets CPython
  load it or raise `UnboundLocalError`).
- **Unboxed numeric loop counters inside spliced bodies:** `_scan_body_loops` predicts numeric loop-carried locals
  (`Rep.INT` / `Rep.FLOAT`), keeping loops like `for x in xs: total += x` completely unboxed in SSA. At every loop
  header, `ctx.done = True`, `ctx.ran_python = True`, and `st.types` is cleared so iteration 1+ deopts never restart
  a callee from bytecode offset 0.
- **In-place `Release`, `BackEdge`, and `ForIter` inside spliced bodies:**
  - Inside loops (`ctx.in_loop = True`), overwritten locals, popped values, and `StoreField(keeps=True)` emit
    `Release` directly instead of growing `ctx.deferred`. Its hot path is the exact same `SrCloseFast` fast path
    (zero frame push); only when refcount hits 0 does the cold path lazily push the callee frame chain around
    `sr_xclose`.
  - In-body `BackEdge` uses the exact same breaker/trip-counter hot path (zero frame push); its cold slow path
    pushes the callee chain, runs `paal_check_periodic(tstate, ck_frame)` (so local monitoring and signal handlers
    see the spliced callee frame), and pops or hands off via `paal_hir_finish_pushed`.
  - Pure `GetIter` handles exact built-in iterables (`list`, `tuple`, `range`, `dict`, `str`, `bytes`, `bytearray`,
    `set`, `frozenset`, `collections.deque`, `types.GeneratorType`) with zero frame push.
  - In-body `ForIter` reads the iterator directly from SSA, shares `loops.py`'s inline `list`/`tuple`/`range` fast
    paths writing the next item into a dedicated stack alloca read by `IterItem` (zero frame push), and pushes the
    callee frame chain only on the `generic` (`__next__` / generator / non-unique) path.
- **Soundness fixes discovered by testing:**
  - `paal_hir_own_pushed` before closing `state.drops` prior to `paal_hir_finish_pushed` (caught by
    `test_del_during_spliced_loop_sees_frame_and_mutates_f_locals`, where extra SSA drops delayed `__del__` on
    subsequent loop iterations after an earlier deopt).
  - Marking all locals loop-variant in `_scan_loops` when `self._observed` is True (`21745d0`, caught by
    `paal/tests/test_float_locals.py::test_float_locals_fuzz[0]` once pure `GetIter` stopped materializing pending
    locals right before `for` loops).

## 4. Milestone 3: HIR middle-end passes (`db38096`, `7e7c9f2`)

Registered in `paal/hir/passes/pipelines.py` ahead of `HoistUnboxes`:

- **`FoldConstants` (`paal/hir/passes/folding.py`):** simplifies trivial phis (eliminating self-referencing invariant
  `for_iter` iterator phis `v = phi init v` on every spliced `for` loop), folds pure constant/identity ops (`IsSame`,
  `IsNone`, `IsTrue`, `BoolOf`, `BoolNot`, `IntCompare`, `UnboxInt`/`UnboxFloat` of boxed/const values, satisfied
  `GuardIs`), prunes statically dead `Branch(ConstBool)` arms while preserving synthetic `resumed` keep-alive edges,
  and removes dead pure ops.
- **`EliminateGuards` (`paal/hir/passes/guards.py`):**
  - Dominator-tree preorder pass removes dominated `GuardIs` repeats and reuses dominated non-nullable `UnboxInt` /
    `UnboxFloat` results even across Python calls and loops.
  - Single-pass forward RPO dataflow intersection removes redundant mutable-world guards (`GuardType`,
    `GuardUnshadowed`, `GuardClassVersion`, `GuardNoDict`, `GuardGlobal`, `GuardFunction`, `GuardCell`,
    `GuardEmptyDict`) using a strict allowlist of non-clobbering pure ops (`_NON_CLOBBERING`), clearing facts across
    any Python-running op, `StoreField`, `Release`, `BackEdge`, `Resumed`, or clobbering terminator.

## 5. Benchmarks

### Idle-machine A/B progression (`x/hirvary.py --jobs 6 --repeat 6`, medians in ms)

| workload | `base` (`74442a1`) | `m1f` (`09d3ec9`) | `m2` (`4155e4d`) | `m3` (`db38096`) | `m3 / base` |
| --- | ---: | ---: | ---: | ---: | ---: |
| `http_ping` | 7.975 (least 7.928) | 7.956 | 7.961 | **7.927** (least 7.796) | **0.994x** |
| `marshal` | 4.627 (least 4.576) | 4.620 | 4.609 | **4.625** (least 4.602) | **1.000x** |
| `json_stream` | 5.810 (least 5.754) | 5.860 | 5.833 | 5.846 (least 5.799) | 1.006x |
| `sql_render` | 4.712 (least 4.655) | 4.648 | 4.648 | **4.584** (least 4.425) | **0.973x** |

### Stepped single-request footprint (`x/hirfoot.py <prog> hir`, `base` vs final `db38096`)

| workload | `base` insns | `final` insns | delta | `base` lines / funcs | `final` lines / funcs |
| --- | ---: | ---: | ---: | --- | --- |
| `http_ping` | 991,592 | **968,819** | **-22,773 (-2.3%)** | 10,715 / 227 | 10,904 / **203** (-24 funcs) |
| `marshal` | 539,623 | **536,146** | **-3,477 (-0.6%)** | 2,922 / 60 | **2,898** / **55** (-5 funcs) |
| `json_stream` | 14,184,556 | **14,129,533** | **-55,023 (-0.4%)** | 5,137 / 72 | **5,125** / **66** (-6 funcs) |
| `sql_render` | 1,567,278 | **1,557,657** | **-9,621 (-0.6%)** | 4,769 / 110 | 4,846 / 110 |

### Full real suite (`PYTHONPATH=. .venv/bin/python x/hirbench.py real`, plain `-O3` 3.14.10t, neither PGO nor LTO)

| workload | ceval (ns) | opto (ns) | hir (ns) | hir direct (ns) | hir no hook (ns) | hir / ceval |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `http_ping` | 13,320,577 | 8,724,477 | 7,606,799 | 7,556,683 | 7,911,486 | 0.57x |
| `marshal` | 7,785,004 | 4,706,586 | 4,364,351 | 4,336,786 | 4,333,329 | 0.56x |
| `json_stream` | 10,285,836 | 6,808,476 | 5,657,957 | 5,651,090 | 6,408,279 | 0.55x |
| `sql_render` | 8,262,296 | 5,614,615 | 4,508,744 | 4,542,835 | 4,489,014 | 0.55x |

## 6. Commits and validation

Commits on `master` (above `74442a1`):

- `09d3ec9` - `hir: lazy callee frame push/pop for un-inlined call-outs and pure built-in ops`
- `4155e4d` - `hir: CFG splicing without diamond blowup and spliced while/for loops`
- `db38096` - `hir: constant/identity folding, dead-branch pruning, and guard elimination passes`
- `7e7c9f2` - `hir/tests: align test_builtins with dead-branch folding and recursion test with worker limit`
- `21745d0` - `hir: mark all locals loop-variant in observed graphs`

Validation at `21745d0` (detached worktree snapshot with freshly built `_rt`):

| check | command | result |
| --- | --- | --- |
| Lint & types | `make check` (`flake8`, `ruff`, `mypy`) | 0 issues (622 source files) |
| C++ portability | `g++` & `clang++` `-std=c++20 -Wall -Wextra -Werror -U__linux__ -fsyntax-only` | 0 warnings, 0 errors |
| Cross-arch lowering | `pytest paal/hir/tests/test_cross_arch.py` | all passed (amd64 + arm64) |
| QEMU arm64 pyqbe corpus | `python /tmp/paal-work/run_arm64_corpus.py` (`qemu-aarch64`) | 56 passed, 25 skipped, 0 failed |
| Whole-tree pytest | `pytest paal -q -n 36` + re-run of 2 load-flaky baseline/rote tests | all passed (3,688 tests) |
| HIR refcount stress | `pytest paal/hir/tests --hir-refs 8 -q -n 44` | 453 passed, 0 failed |
| HIR direct entries | `pytest paal/hir/tests --direct-entries -q -n 44` | 453 passed, 0 failed |
| Shared suite under hir | `pytest paal/tests --engine hir -q -n 44` (+ `test_float_locals.py` after `21745d0`) | 400 passed, 0 failed |
| Shared suite hookless | `pytest paal/tests --engine hir --hookless -q -n 44` | 388 passed (1 pre-existing on `74442a1`: `test_late_retier::test_idle_waits_for_what_is_owed`) |
| Full soak (hir) | `python -m paal.tools.soak --engine hir --full --jobs 44` | **110 modules, 0 differing** (2 known), 13.6 min |
| Full soak (hir hookless) | `python -m paal.tools.soak --engine hir --hookless --full --jobs 44` | **110 modules, 0 differing** (2 known), 13.1 min |
| Quick soak (hir direct) | `python -m paal.tools.soak --engine hir --direct-entries --jobs 44` | **24 modules, 0 differing** (1 known), 2.1 min |
| Full soak (built-in) | `python -m paal.tools.soak --full --jobs 44` | **110 modules, 0 differing** (2 known), 14.2 min |

*Arm64 Python note:* `/tmp/paal-a64/sysroot` and `qemu-aarch64` are present, but `/tmp/paal-a64/py/bin/python3.14t`
was not built in this environment because `ref/cpython` is an empty submodule directory; arm64 codegen was verified
via `test_cross_arch.py` (lowering all HIR forms including lazy frames, spliced loops, and new ops to arm64) and
executing the 56-case pyqbe arm64 corpus under `qemu-aarch64`.

## 7. What was not done (next high-leverage targets)

1. **Out-of-line `resumed` continuation splitting for guard CSE:** Right now, a spliced call's cold `resumed` block
   merges straight back into the caller's `after call` block, which clobbers mutable-world guards (`GuardType`,
   `GuardUnshadowed`, `GuardGlobal`) on subsequent spliced calls on the hot path (seen directly in `b.get_x()` +
   `b.get_y()`). Keeping `resumed` tails either deopting into the interpreter or only merging after pure-guard
   sequences would let `EliminateGuards` remove many more duplicate guards and `LoadLocal` reloads across sequential
   spliced calls.
2. **Splicing `*args`/`**kwargs` and `kwonly` plain wrappers** (with lazy frame materialization now in place, the
   remaining blocker for dispatch wrappers in `http_ping` / `marshal` is argument binding for `*args`/`kwonly`).
3. **Inline-size tuning + selective `_MAX_INLINE_INSTRS` budget (`64` won `-0.9%` on `marshal` and `-1.7%` on
   `sql_render`, while regressing `http_ping` I-cache by `+0.9%` - a call-site hotness/monomorphization-weighted
   budget would capture the `marshal`/`sql_render` gains without growing cold `http_ping` callers).
