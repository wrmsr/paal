# 118 - Native Python 3.15 Modernization of `reflect`, `inject`, and `marshal`

> **Status:** Implemented and verified on `master` (commits `56662dc`..`0c4daa7` over `9526082`). Replaced the
> legacy Python 3.8-era lite single-file modules (`paal/utils/{reflect,inject,marshal}.py`) with three native Python
> 3.15.3t multi-module subpackages (`paal/utils/reflect/`, `paal/utils/inject/`, `paal/utils/marshal/`), preserved
> `paal/utils/reflectlite.py` for low-level cycle-free callers, modernized `paal/utils/injectinspect.py`, adopted PEP
> 810 native `lazy` imports and `paal.utils.dataclasses` AOT codegen across all three subpackages, and migrated
> `paal/autoload.py` and `paal/tests/test_cli.py`. Zero `paal/_rt/` changes.

## 1. Goals & Design Constraints

The original `paal/utils/{reflect,inject,marshal}.py` files were pulled nearly verbatim from `om`'s Python 3.8
"lite" utilities. As `paal` approaches active use of DI, type reflection, and structured marshaling, the goal was to
rebuild each utility as the "10% that does the 90%" of `omcore`'s full packages, tailored strictly for internal
`paal` use on CPython 3.15.3t (free-threaded):

- **Native Python 3.15.3t:** No 3.8 compatibility shims (`typing.Union`, `typing.Optional`, `from __future__ import
  annotations` workarounds, etc.). Native PEP 810 `lazy import` / `lazy from ... import ...` in package `__init__.py`
  re-exports and optional stdlib handlers.
- **AOT dataclass codegen:** All three subpackages call `_dc.init_package(globals(), codegen=True,
  codegen_inproc=True)` with generated `_dataclasses.py` modules tracked in `.gitattributes`.
- **Free-threaded safety:** Every shared cache, registry, mirror, singleton store, and runtime handler cache is
  designed for concurrent 3.15t access without torn reads, unsafe unsynchronized dict mutation, or cross-thread
  deadlocks.
- **Minimal abstraction footprint:** No `typedvalues`, no `Sealed`/`Final` enforcement wrappers (only `Identity` added
  to `paal/utils/objects.py`), no manifests, no external dependencies, and no mypyc lineage.

---

## 2. Commit & Footprint Summary

| Commit | Scope | Hand-Written Size | AOT Codegen (`_dataclasses.py`) | Reference `omcore` Size |
|---|---|---:|---:|---:|
| `56662dc` | `reflectlite.py`, `objects.Identity`, modernized `injectinspect.py`, lightweight caller updates | - | - | - |
| `3e8959e` | `paal/utils/reflect/` (+ follow-up dataclass conversion of `Type` hierarchy) | 16 modules, 4,296 L (+ 461 L tests) | 23 classes, 20 installers (1,754 L) | 30 modules, 10,582 L (-59%) |
| `c991e04` | `paal/utils/inject/` | 26 modules, 2,616 L (+ 610 L tests) | 41 classes, 37 installers (3,656 L) | 45 modules, 5,290 L (-51%) |
| `0c4daa7` | `paal/utils/marshal/`, `paal/autoload.py`, `paal/tests/test_cli.py` | 68 modules, 6,132 L (+ 546 L tests) | 87 classes, 49 installers (5,595 L) | 85 modules, 8,440 L (-27%) |

Total across the three new subpackages: **110 hand-written modules (13,044 lines)** vs `omcore`'s 160 modules
(24,312 lines, **-46%**), backed by **151 AOT dataclass specs / 106 installers** (bringing `.gitattributes` to 39
generated files total across `paal`).

---

## 3. Subpackage Architecture

### 3.1 Foundation (`reflectlite.py`, `objects.Identity`, `injectinspect.py`)

- Moved the original 148-line `paal/utils/reflect.py` to `paal/utils/reflectlite.py` (and `test_reflect.py` to
  `test_reflectlite.py`) and updated lightweight callers (`paal/utils/contextual.py`,
  `paal/utils/dataclasses/inline/planning.py`, `paal/utils/pygen/keys.py`) so `dataclasses` and `pygen` have zero
  circular dependency on `paal/utils/reflect/`.
- Added `Identity[T]` to `paal/utils/objects.py` for identity-hashed/identity-compared map keys.
- Modernized `paal/utils/injectinspect.py` for CPython 3.15t: guarded `_INJECTION_INSPECTION_CACHE` with an `RLock`,
  passed `include_extras=True` to `typing.get_type_hints`, and handled `__new__` vs `__init__` dispatch cleanly for
  `NamedTuple`, custom `__new__`, and dual `__new__`+`__init__` classes.

### 3.2 `paal/utils/reflect/`

Nominal runtime type reflection modeled on `omcore/reflect` without mypyc, TypedDicts, dataclass/namedtuple member
inspection, or constraint-solving/meet/join machinery:

- **Type hierarchy (`types.py`, `symbols.py`):** Frozen slotted `paal` dataclasses (`eq=False, repr=False,
  slots=True`) with AOT codegen for `Type`, `ProperType`, `TypeVarLikeType`, `Instance`, `UnionType`, `TupleType`,
  `CallableType`, `LiteralType`, `TypeVarType`, `ParamSpecType`, `TypeVarTupleType`, `UnpackType`, `TypeType`,
  `AnnotatedType`, `TypeAliasType`, `AnyType`, `UninhabitedType`, `NoneType`, `UnboundType` (plus `TypeVarId` with
  `no_gc=True, unboxed='auto'`), alongside mutable slotted `TypeInfo` and `TypeAlias` symbols for two-phase recursive
  construction. Verified both offline (`x/selfcompile.py --pkg paal/utils/reflect`: 1,024 / 1,025 compiled, 0 errors)
  and live under `jit_session` (all `Type` subclass `__init__`s, `Type.type_key_or_none`, `Instance.mro`, and
  `TypeTranslator` methods promoted to tier-2 optimized `hir` with 0 failures and 100% parity).
- **Visitors (`visitors.py`):** `TypeVisitor`, `DefaultTypeVisitor`, `TypeTranslator`, `TypeQuery`, `BoolTypeQuery`.
- **Mirror (`mirror.py`, `known.py`, `globals.py`):** `MirrorImpl` supporting builtins/collections/stdlib knowns
  (including `frozendict`, `bytearray`), `NewType`, PEP 695 generic and recursive `type` aliases, configurable
  forward-ref resolution and policy, `type_reflect_substitutor` hook, and `freeze()` for read-only snapshots.
- **Generic MRO & substitution (`mro.py`, `substitute.py`, `typeops.py`, `ops.py`):** Full generic MRO resolution and
  type-variable substitution (`get_mro`, `substitute_type`, `generic_replaced_annotations` support), canonical
  cross-mirror `TypeKey` (`keys.py`), `to_runtime_annotation` (`annotations.py`), and human-readable `type_str`
  (`strconv.py`).
- **Free-threaded safety:** `MirrorImpl` uses an `RLock` with depth-tracked pending publication into lock-free
  `_fast_type_cache` and `_fast_info_cache` dicts, publishing only after the outermost reflection finishes populating
  every reachable `TypeInfo`/`TypeAlias` so concurrent lock-free readers never observe partially initialized objects.

### 3.3 `paal/utils/inject/`

`omcore`-style synchronous dependency injection without concurrency abstractions, plan compilers, custom scopes,
`ProvisionListener`, or `ElementsAnalysis`:

- **Core model (`keys.py`, `elements.py`, `bindings.py`, `providers.py`, `binder.py`, `injector.py`):** `Key` built on
  `rfl.Type`, `Elements`, `Binding`, `bind(...)`, `to_ctor` / `to_fn` / `to_const` / `to_key` / `to_provider`,
  `singleton: bool = False`, `Eager`, `Overrides`, `Private` / `Expose` (hierarchical child injectors with scoped
  exposure), and `SetBinder` / `MapBinder` multibindings.
- **Inspection (`impl/inspect.py`):** Uses `paal.utils.injectinspect.injection_inspect` with generic alias constructor
  parameter substitution via `rfl.get_mro`.
- **Helpers (`helpers/`):** `Id`, `Late` / `bind_late` (weakref-backed lazy injector lookup), and multis helpers
  (`bind_set_entry_const`, `bind_map_entry_const`, `ItemsBinderHelper`).
- **Free-threaded safety (`impl/injector.py`):** `ContextVar`-backed request stack keyed by
  `(weakref(injector), thread_id)` for cycle detection; `_SingletonStore` provides lock-free fast hits, once-only
  construction outside the store lock, failed-constructor retry, and cross-thread wait-cycle deadlock detection.
  Weakrefs are used for internal const bindings, private parent pointers, and `Late` handles to avoid GC cycles.

### 3.4 `paal/utils/marshal/`

Extensible, non-global-capable marshaling and unmarshaling with decentralized per-class customization and explicit
opt-in polymorphism:

- **Options & configuration (`api/options.py`, `api/configs.py`, `api/metadata.py`, `api/marshaling.py`):** Plain
  frozen `MarshalOptions` dataclass (`raw_bytes`, etc.); `ConfigRegistry` with immutable snapshots, `LazyInit`,
  `seal()`, `copy()`, and `ReflectOverride`; decentralized class decorators (`@update_object_options`,
  `@update_field_options`, `@set_marshal_via`, `@set_unmarshal_via`, `@set_polymorphic`, `dc_field_options`) alongside
  fully isolated `new_marshaling(...)` / `ConfigRegistry()` instances.
- **Factories & handlers:**
  - `trivial/`: `Any`, `Nop`, `Const`, `Forbidden`.
  - `singular/`: primitives (strict `bool` vs `int` distinction), `bytes`/`bytearray` (base64 default + `raw_bytes`
    option), `Enum` (`NAME`/`VALUE` modes), `datetime`/`date`/`time`, `Decimal`/`Fraction`, `UUID`.
  - `composite/`: PEP 695 aliases (including recursive aliases), `NewType`, `Optional`, `Literal`, `Maybe`, fixed and
    variadic `tuple`, `Mapping`/`frozendict`, `Iterable`/`list`/`set`/`frozenset`/`deque`, literal unions, and
    primitive unions.
  - `objects/`: dataclasses (with generic field type substitution via `rfl.get_mro`, field naming/casing, `alts`,
    `embed`, `omit_if`, `default`, `unwrap_if_single_field`, `specials` for source/unknown capture, `ignore_unknown`,
    `no_marshal`/`no_unmarshal`, and `from __future__ import annotations` support) and `NamedTuple`.
  - `polymorphism/`: explicit opt-in only via `@set_polymorphic` or `PolymorphismSpec` / `DisjointPolymorphismSpec`
    with `WrapperTypeTagging`, `FieldTypeTagging`, suffix stripping, casing/naming, `alts`, and dynamic
    `SubtypeConfig` registration.
- **Lazy imports:** Package `__init__.py` places PEP 810 `lazy from ...` re-exports above `_dc.init_package(...)`,
  and singular stdlib factories (`base64`, `datetime`, `decimal`, `fractions`, `uuid`) guard stdlib imports behind
  module/qualname checks so `paal.autoload` and simple dataclass marshaling do not eagerly import heavy stdlib
  modules.
- **Free-threaded safety (`api/_runtime.py`, `api/configs.py`):** `ConfigRegistry` snapshots track
  `has_identity_keys` so ordinary reads are pure lock-free dict lookups with zero shared-dict mutation; `RuntimeImpl`
  tracks fine-grained per-entry `(key, cls)` config dependencies for selective invalidation and resolves recursive
  handler proxies before publishing into `side.entries` so lock-free readers never observe an unset proxy.
- **Caller migration:** Migrated `paal/autoload.py` (using `lazy from .utils import marshal as msh` and
  `msh.unmarshal(data, Config)`) and `paal/tests/test_cli.py` to the new API.

---

## 4. Verification

All checks and tests were run on CPython 3.15.3t with parallelism capped at 8 workers:

- **Formatters & codegen:**
  - `make fix-docstrings` and `make fix-ruff`: clean.
  - `make gen` (run twice back-to-back): **100% `[unchanged]`** across all 12 `_dataclasses.py` modules, all 26 HIR
    `_matchers_*.py` modules, and `.gitattributes` (39 generated files).
- **Static checks:**
  - `.venv/bin/python -m flake8 -j 8 paal`: 0 errors.
  - `RAYON_NUM_THREADS=8 .venv/bin/python -m ruff check paal`: All checks passed.
  - `.venv/bin/python -m mypy paal`: `Success: no issues found in 1129 source files`.
- **New & updated unit/concurrency test suites (43 tests, 0.71s):**
  - `paal/utils/tests/test_objects.py` (3 tests)
  - `paal/utils/tests/test_reflectlite.py` (6 tests)
  - `paal/utils/tests/test_injectinspect.py` (6 tests)
  - `paal/utils/reflect/tests/test_reflect.py` (9 tests, including 8-thread concurrent reflection)
  - `paal/utils/inject/tests/test_inject.py` (11 tests, including 8-thread singleton once-init, failed-ctor retry,
    cross-thread deadlock detection, and weakref GC checks)
  - `paal/utils/marshal/tests/test_marshal.py` (8 tests, including 8-thread concurrent marshaling and subprocess
    verification that `base64`/`datetime`/`decimal`/`fractions`/`uuid` stay unloaded on plain dataclass marshaling)
- **Full repository sweep (`pytest -n 8 paal/utils paal/tests paal/hir/tests/test_independence.py
  paal/hir/tests/test_lazy_imports.py`):**
  - **1,336 passed, 2 skipped, 1 xfailed, 0 failed** (covering `test_clean.py`, `test_autoload.py`, `test_cli.py`,
    `test_independence.py`, `test_lazy_imports.py`, `dataclasses`, `pygen`, `collections`, `fuzz`, and real-program
    interpreter/JIT parity suites).
