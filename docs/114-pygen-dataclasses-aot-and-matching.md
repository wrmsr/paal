# 114 - `paal.utils.pygen`, AOT Dataclasses, Modular Inline/SoA, and AOT HIR Matchers

> **Status:** Implemented, verified, and wired into `make gen` (`gen-dataclasses` + `gen-matchers`). Zero build step is
> required at runtime: both dataclasses and HIR matchers transparently fall back to JIT `exec()` when prebuilt files are
> absent or stale.

## 1. Overview & Motivation

Following [docs/112](112-virtual-containers-pea-inlining-and-nextgen-dataclasses.md) (inline value fields and SoA
containers) and [docs/113](113-typed-pattern-matching-and-rule-compilation.md) (decision-tree HIR pattern matchers),
`paal` had two independent Python source-generation subsystems with overlapping needs:

1. **`paal/utils/dataclasses/`** had grown past its initial lightweight stdlib extract: `soa/soa.py` alone was 1,314
   lines of hand-indented string building with eager source generation, `_rebind_closure_cells` patching, and duplicated
   `ClassStructOptions`/`ClassExtraOptions` option wrappers. Upcoming dense/packed container extensions required a clean
   two-stage AOT substrate.
2. **`paal/hir/matching/`** had standalone string-emission code (`_FnEmitter`, `_Bindings`, `_sanitize_ident`) and only
   computed its cache fingerprint *after* running `compile_ruleset()` and `generate_source()`, defeating lazy AOT skip.

This refactor introduces a shared, line-oriented (non-AST) codegen substrate (`paal/utils/pygen/`), rebuilds
`paal/utils/dataclasses/` on top of it with full AOT codegen and `PyCodeObject` cloning, decomposes `inline/` and
`soa/`, and migrates `paal/hir/matching/` onto `pygen` with pre-compile SHA-256 keys and sibling `_matchers_*.py` AOT
modules.

---

## 2. Shared Substrate: `paal/utils/pygen/`

Zero imports of `paal._rt` or `paal.clean`; stdlib-only and purely line-oriented so generated checked-in Python stays
readable and diff-friendly:

- **`writer.py`:** `PyWriter` with context-managed auto-indentation (`indent()`, `block()`, `def_()`, `class_()`,
  `parens()`), automatic empty-block `pass`, `embed()`, and 120-column `textwrap_repr` / `string_literal_lines`.
- **`names.py`:** `sanitize_ident` and collision-free `NameScope` (`fresh`, `reserve`).
- **`bindings.py`:** Two binding models side by side:
  - Static top-level import bindings (`BindingTable`, `ImportBinding`, `render_binding_imports`, `import_info`,
    `inline_literal`) for standalone AOT modules (`hir/matching`).
  - Parameterized installer bindings (`GlobalRef`, `Val`, `Item`, `Call`, `resolve_path`, `render_path`) so one
    deduplicated dataclass AOT installer can bind arbitrary opaque runtime values per class.
- **`keys.py`:** Two intentional caching strategies plus schema stamping:
  - Strategy 1 (`repr_key` + `literal_key`): fast literal-tuple `repr` keys for dataclasses (avoids cryptographic
    hashing overhead across thousands of small specs on hot import paths).
  - Strategy 2 (`sha256_key`): deterministic SHA-256 digest for large structural specs (`hir/matching`).
  - `schema_stamp(cls)` and `implementation_key(*parts)` for structural format/version invalidation.
- **`runtime.py`:** `exec_module(..., ephemeral=...)` (supporting both watched `sys.modules` registration for HIR
  `DepSet`/`[FL]` specialization and ephemeral scratch-thread execution) and recursive `clone_code` / `clone_attr_code`
  (cloning `PyCodeObject`s via `code.replace()` so distinct classes sharing a deduplicated AOT installer receive
  independent `co_extra` profiling/specialization slots).
- **`aot.py`:** Centralized `GENERATED_MARKER = '# @paal-generated'`, `AOT_HEADER_LINES`, safe-overwrite checks
  (`is_generated_source`, `is_generated_py_file`), and courteous `write_generated_file` / `remove_generated_file`
  (preserving exact `mtime` when unchanged and refusing to touch non-generated files).

---

## 3. Dataclasses Architecture & AOT (`paal/utils/dataclasses/`)

### 3.1 Centralized Naming & `_rt` ABI Unification

- `names.py` defines a single `IDENT_PREFIX = '__paal_dataclass__'` from which all non-stdlib attributes, slot names,
  and generated installer locals derive (with trailing `__` so identifiers inside nested `class` bodies like SoA views
  are never subject to Python class-private name mangling).
- Every CPython 3.15 stdlib name (`__dataclass_fields__`, `__dataclass_params__`, `__generated_by_dataclasses__`,
  `__dataclass_self__`, `__post_init__`, `__match_args__`, etc.) remains bit-for-bit identical.
- `paal/_rt/structs.cc` was updated to `__paal_dataclass__cached_hash__` and `__paal_dataclass__compute_hash__`.
- All remaining `omlish` comment markers across `Makefile`, `opinfo/_gen.py`, `opinfo/_op_infos.py`, and
  `hir/matching/` were replaced with `# @paal-generated` / `# @paal-no-fixdocstrings`.

### 3.2 Unified Options, Deconstructed Context, and Two-Stage AOT

- **`specs.py`:** Collapsed `structs.py` + `extras.py` (and removed the raw `__paal_struct__` class/metadata dict) into
  stackable `ClassOptions` / `FieldOptions` (`class_options(...)`, `field_options(...)`) and normalized immutable
  `ClassSpec` / `FieldSpec`. Retained direct proxy functions (`class_struct_options`, `field_struct_options`,
  `class_extra_options`, `field_extra_options`) so existing callers require zero edits.
- **`configs.py`:** Cascading thread-safe package-prefix trie (`PackageConfigCache`) configured via
  `dc.init_package(globals(), codegen=False, codegen_mode='checked', codegen_inproc=False)`.
- **`processing/`:** Deconstructed `ProcessingContext` (`ctx[ItemType]` backed by sealable
  `@register_processing_context_item_factory` and `@register_slot_contributor` registries; base context holds only
  universal dataclass state). Processing runs in deterministic `ProcessorPhase` order:
  `BOOTSTRAP -> PRE_GENERATION -> GENERATION -> POST_GENERATION -> PRE_SLOTS -> SLOTS -> POST_SLOTS`.
- **`generation/`:** Declarative `Generator` / `Generation` / `Op` (`SetAttrOp`, `AddMethodOp`, `AddPropertyOp`,
  `AddClassOp`) compiled by `OpCompiler` into a single AOT entry containing `_process_dataclass` (`pre_slots`) and
  optional `_process_dataclass_post` (`post_slots`).
  - `GeneratorProcessor` checks `<pkg>._dataclasses` using `processing_key(ctx)` **before** any `Generator.generate()`
    runs. On hit, `set_cls_attr_aot` clones `PyCodeObject`s recursively per class (`clone_attr_code`).
  - `_post_add_slots` updates all `__class__` closure cells (both user `super()` cells and generated
    `__setattr__`/`__delattr__` cells) and clears stale `ClassSpec` forward-ref owners on the discarded pre-slots class
    so CPython's `gh-135228` GC test passes unmodified.

### 3.3 New Dataclass Features & Modular `inline/` + `soa/`

- **All 5 `omcore` repr options wired (`processing/repr.py`):** `repr_id` (`@{id(self):x}`), `terse_repr`,
  `repr_priority`, `repr_fn`, and `default_repr_fn` (returning `None` omits the field; zero-list f-string fast path
  preserved whenever no custom `repr_fn`/`default_repr_fn` applies; shared with SoA views via `build_repr_method`).
- **Opt-in `gen_replace: bool = False` (`processing/replace.py`):** Default off (attaches shared generic `misc.replace`
  at `POST_GENERATION`). When opted in, generates a direct keyword-only `__replace__` method with `MISSING` sentinels
  and `misc.replace` fast-dispatches to `cls.__dict__['__replace__']` when marked generated.
- **Modular `inline/`:** Split into `planning.py`, `rendering.py`, and `generator.py` (`InlinePlans` context item,
  slot contributor, `InlinePlanProcessor`, `InlineGenerator`).
- **Modular `soa/` (`POST_SLOTS`):** Decomposed the 1,314-line `soa/soa.py` into `base.py`, `planning.py`, `view.py`,
  `storage.py`, and `generator.py`. Running `SoaGenerator` in `POST_SLOTS` binds `OWNER_CLS_IDENT` directly to the
  final rebuilt dataclass and reassigns `view_cls = finalize_soa_view(...)` in-place before defining `storage_cls`,
  completely eliminating `_rebind_closure_cells` while preserving all HIR splicing and zero-alloc `ArrayBuf` shapes.

### 3.4 Dataclass Codegen, CLI & Opt-In Packages

- **`codegen/` + `cli/`:** AST discovery (`discovery.py`), dual-mode dumper (`dumping.py`: isolated subprocess by
  default via `python -m paal.utils.dataclasses.codegen.dumping`, plus shared-context in-process batching when
  `codegen_inproc=True` routing cross-package transitive imports by `ctx.pkg_cfg.pkg` with automatic subprocess fallback
  for already-loaded packages), deterministic deduplicated `_dataclasses.py` emitter (`emitting.py`), orchestrator
  (`runner.py`), and CLI (`python -m paal.utils.dataclasses.cli gen [paths]`).
- **Opted-in packages in this patch** (`codegen=True, codegen_inproc=True`, demonstrating cascading + child overrides):
  - `paal/asm/_dataclasses.py` (37 classes, 37 installers; covers `asm` + `objfmts` + `text` + `disasm`)
  - `paal/asm/amd64/_dataclasses.py` (16 classes, 15 installers)
  - `paal/asm/arm64/_dataclasses.py` (26 classes, 18 installers)
  - `paal/rote/_dataclasses.py` (1 class, 1 installer)
  - All 80/80 classes verified to hit AOT with zero JIT fallbacks and distinct cloned `PyCodeObject`s.

---

## 4. HIR Matching AOT Migration (`paal/hir/matching/`)

- **`keys.py`:** Pre-compile SHA-256 `ruleset_key(ruleset)` + `matcher_implementation_key()` using `pygen.sha256_key`
  and canonical per-rule sequential `Var` IDs (preserving `a is b` identity constraints deterministically across runs;
  raising `UncacheableKeyError` on non-importable locals/closures).
- **`codegen.py`:** Rebuilt on `pygen.PyWriter`, `BindingTable`, `render_binding_imports`, `sanitize_ident`, and
  `AOT_HEADER_LINES`. Emits `MATCHER_NAME`, `IMPLEMENTATION_KEY`, `FINGERPRINT`, multi-line `RULE_NAMES`, functions,
  `DISPATCH`, and `FALLBACK`.
- **`runtime.py`:**
  - `compile_matcher()` computes `ruleset_key(ruleset)` and checks `PrebuiltLoader` **before** calling
    `compile_ruleset()` or `generate_source()`.
  - `CompiledMatcher.source` is lazy on prebuilt hits (zero decision-tree or source work on normal boot).
  - `_materialize_module` delegates to `pygen.runtime.exec_module(..., ephemeral=is_scratch_thread() or ...)`.
  - Added `ModulePrebuiltLoader`, `sibling_aot_module_name`, and `define_matcher(rules_fn, *, module=...)`.
- **`aotgen.py` + `cli/`:** `python -m paal.hir.matching.cli gen [paths]` discovers `define_matcher(...)` via AST,
  writes sibling `_matchers_<mod>.py` courteously, and deletes orphaned generated `_matchers_*.py` files.
- **Generated production matcher modules (4/4 verified prebuilt hits with 0 compile/codegen calls):**
  - `paal/hir/passes/_matchers_foldrules.py` (`fold_constants`: 67 rules, 39 roots)
  - `paal/hir/passes/_matchers_rangerules.py` (`analyze_int_ranges`: 25 rules, 28 roots)
  - `paal/hir/lowering/_matchers_corerules.py` (`lower_core`: 54 rules, 59 roots)
  - `paal/hir/passes/escape/pea/_matchers_steprules.py` (`pea_stepping`: 46 rules, 52 roots)

---

## 5. `Makefile` Integration & Verification

`Makefile` now wires:

```makefile
gen: gen-dataclasses gen-matchers
```

### Verification Results

- **Idempotency (`make gen && make gen`):** All 8 generated files (`4 _dataclasses.py` + `4 _matchers_*.py`) report
  `[unchanged]` on repeat runs (in both inproc and `--subproc` modes) and preserve `mtime`.
- **Lint & Types:** `fix-docstrings -j 8`, `fix-ruff`, `flake8 -j 8 paal`, `ruff check paal`, and `mypy paal` all exit 0
  across all **868** source files.
- **C++ Build & Portability:** Rebuilt `_rt` cleanly; `paal/_rt/structs.cc` verified with `-U__linux__ -std=c++20 -Wall
  -Wextra -Werror` under both `g++` and `clang++`.
- **Standing Invariants:** `paal/_rt/helpers.cc` `H(...)` count == **29**; zero non-doc `omlish` refs;
  `paal/utils/dataclasses/tests/test_dataclasses_cpy.py` untouched and passes **280/280 (+ 214 subtests)**;
  `test_independence.py` **6/6 passed**; `test_lazy_imports.py` passed; zero `_rt`/`clean` imports in `pygen` and
  `dataclasses` outside the two lazy `_rt.make_struct_type` calls.
- **Test Suites:**
  - `paal/utils/pygen/tests/`: **7 passed**
  - `paal/utils/dataclasses/tests/` + `soa/tests/`: **313 passed, 214 subtests passed** (including `test_caching.py` and
    `test_codegen.py`)
  - `paal/hir/tests/test_soa.py` + `soa/tests/`: **26 passed**
  - `paal/hir/matching/tests/`: **27 passed** (including `test_aot.py` and HIR `[FL]`/`DepSet` JIT self-acceleration)
  - `paal/asm`: **528 passed, 6 skipped, 7 xfailed** (running 100% on AOT `_dataclasses.py`)
  - `pytest -q -n 8 --skip-backends paal`: **2,325 passed, 2 skipped, 1 xfailed, 214 subtests** +
    `test_collections_jit_compile_to_native_unboxed_hir` verified **1 passed** in isolation
  - `pytest -q -n 8 --hookless paal/tests/test_clean.py paal/hir/tests/garden/ paal/hir/matching/tests/`: **93 passed**
  - `pytest -q -n 8 --hir-refs 8 paal/hir/tests/garden/ paal/hir/matching/tests/ paal/hir/tests/test_escape.py
    paal/utils/dataclasses/tests/ paal/utils/dataclasses/soa/tests/ paal/utils/pygen/tests/`: **429 passed, 214
    subtests**
  - `pytest -q -n 8 paal/hir/vault/tests/ paal/rote/tests/ paal/qbe/tests/test_il.py paal/qbe/tests/test_units.py`:
    **509 passed, 1 skipped**
- **Differential Stdlib Soak (`python -m paal.tools.soak --direct-entries --jobs 8`):** **24 modules, 0 differing**
  (2 known), 5.4 min.
