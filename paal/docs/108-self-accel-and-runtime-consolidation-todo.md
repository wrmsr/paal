# 108 - Consolidation TODO: Self-Acceleration, Runtime Structs, Arenas, Collections, and CPython 3.15.3

> **Status:** Placeholder TODO document. Consolidates the chronological index of major work landed between `106-live-self-acceleration-readiness-and-blockers.md` / `107-tsan-support.md` and `109-pure-python-soa-and-postmortem.md`. Fill in detailed architecture writeups and benchmark trajectories in a dedicated documentation pass.

---

## TODO — Topics to Consolidate

The following work streams landed across `c9405df..b21ad91` (2026-12-05 through 2026-12-14) and are not yet captured in numbered `paal/docs/` entries:

### 1. Runtime Structs (`no_gc`, Unboxed `PyMemberDef` Fields) & Cage Arenas (`ac4ce25`)
- **`no_gc` + unboxed `PyMemberDef` dataclass structs** (`paal/_rt/structs.cc`, `paal/utils/dataclasses/`):
  - `__paal__` dict source of truth (`class_struct_options` / `field_struct_options`) for zero-GC-tracking slotted structs with primitive unboxed `i8`/`u8`/`i16`/`u16`/`i32`/`u32`/`i64`/`u64`/`f64`/`bool` `PyMemberDef` fields.
  - HIR `LoadMember` / `StoreMember` lowering and vault `MemberPlanCheck` validation.
  - Adoption across QBE (`Ins`, `Tmp`, `Blk`, `Phi`, `Mem`, `Con`, `Num`, `Sym`, `_SavedMap`, `_RMap`, `_Rega`, etc.) and HIR IR nodes (`Op`, `Block`, `FrameState`, etc.).
- **Address-cage bump-allocated slab arenas** (`paal/_rt/arena.cc`, `paal/utils/arena.py`):
  - Zero per-object header overhead using a 512 MB reserved virtual address cage with 64 KB chunk-aligned slabs and QSBR / TLS slab quarantine reclamation.
  - Explicit typesafe `arena.alloc(Cls, ...)` API + HIR inline bump-allocator lowering + cross-process vault relocation & invalidation (`test_arena_alloc_cached_cross_process`).
  - `Fn.dispose()` / `Graph.dispose()` explicit teardown and slab reclamation.

### 2. Pure-Python Int Collections (`ac4ce25`, `089c2b9`, `d117730`)
- **`paal/utils/collections/`**:
  - `BitIntSet`, `SparseBitIntSet`, `IntList`, `IntDict` — pure Python over `array.array` with zero `__paal__` annotations, verified by automated tests to compile to unboxed native HIR loops with hoisted `ArrayBuf`s.
  - Adoption across QBE's `BSet` (`live.py`, `spill.py`, `rega.py`, `stack.py`) and CFG/liveness hot paths.

### 3. Deopt Storm Elimination (`deopt_storms_1` & `deopt_storms_2`)
- Active reprofile/count window protection (`codestate.cc`, `engine.py`).
- Elimination of blind speculations (`EmptyDicts` probe on `DICT_MERGE`, observed argument types in `_pure_c_info`).
- Spliced-callee exit attribution (`paal_hir_note_resume`), read-only callee `miss_store` recording, and monotonic `splice_rev` PIC propagation.
- `Callees` `miss_store` closure (`pid == 2` merge + `paal_profile_callee_ex`).
- Tiering thresholds (`FIRST.promote_after = 16`, `_COLD_BRANCH_MIN = 16`), compile-queue `effective_threshold` backpressure, cold-path 5s storm window / exponential backoff, and frameless cold-ABC deopt loop fix (`frameless.py`).

### 4. CPython 3.15.3 Upgrade & `UPGRADING.md` (`7aee025`)
- Full CPython `3.15.2` -> `3.15.3` upgrade across bytecodes, `paal/llpy/lib/` (annotated against CPython C source counterparts), `paal/_rt/`, adaptive interpreter specialization sniffing, `paal/rote/`, `paal/pyops/`, and `paal/pyops/csrc/`.
- Repeatable version-upgrade checklist added at repo root (`UPGRADING.md`).

### 5. Self-Acceleration Layers 1–6 (`089c2b9`, `765ca92`, `567915f`, `d117730`)
- **Inline packed `Ref`** (`089c2b9`): Packing QBE `Ref` into unboxed 32-bit integers behind `make_ref` / `ref_type` / `ref_val` sugar helpers (verified to optimize away completely in HIR) + `Ins.arg0`/`Ins.arg1` split.
- **`@dc.class_extra_options(cache_hash=True)`** support for struct classes.
- **HIR / LLPy general wins across Layers 1–6**:
  - Array lock-elision & inline uncontended `ArrayBuf`/`ArrayLen` (`st_head` ST fast path + `casb` MT lock path).
  - Unboxed scalar calling convention (`[UB]` entries) & frameless register-passing entries (`[FL]`).
  - Frameless `list.clear()` (`ll_list_clear_nofin`), `ll_local_int`, `paal_sr_close`, `LoadField`/`LoadMember` optimizations, and pure `CallC` (`paal_type_call1/2/3`) for `array.array` / `range`.
  - Self-accel QBE+ASM benchmark progression from baseline down to **`2.865 s`** (`amd64` min) / **`3.345 s`** (`arm64` min) and **`2.785 s/rep`** (`profile_deep_l6.py qbe`), **`0.711 s/rep`** (`profile_deep_l6.py hir` settled).

### 6. Dataclass Options Refactor & Pure-Python Field Inlining (`9960c68`, `7aaaf68`, `b21ad91`)
- Consolidation onto the 4 unified decorators (`class_extra_options`, `field_extra_options`, `class_struct_options`, `field_struct_options`) structured cleanly for future AOT/build-time dataclass codegen.
- Pure-Python **`@dc.field_extra_options(inline=True)`** (`paal/utils/dataclasses/inline.py`) for both non-null and `T | None` frozen slotted value fields (using `utils.reflect.is_optional_alias`/`get_optional_alias_arg`), plus matching HIR escape-analysis extension so property reads/writes scalar-replace cleanly to zero allocations.
- Adoption on QBE `Sym` fields (`Con.sym`, `Mem.offset`, `Tmp.alias_sym`, etc.).

---

## Reference Commits

| Milestone | Commit | Date |
|---|---|---|
| `106-live-self-acceleration-readiness-and-blockers.md` | `c9405df` | 2026-12-05 |
| Cage arenas (`paal/_rt/arena.cc`) & `paal/utils/collections/` | `ac4ce25` | 2026-12-09 |
| `107-tsan-support.md` | `a5a549d` | 2026-12-09 |
| CPython 3.15.3 upgrade & `UPGRADING.md` | `7aee025` | 2026-12-10 |
| Inline packed `Ref` + QBE `BSet` migration | `089c2b9` | 2026-12-11 |
| Layers 3–6 self-acceleration | `765ca92`..`d117730` | 2026-12-11..13 |
| Pure-Python `inline=True` (`T` and `T \| None`) | `9960c68`..`b21ad91` | 2026-12-13..14 |
| Pure-Python `dc.Soa` & post-mortem | See `109-pure-python-soa-and-postmortem.md` | 2026-12-15 |
