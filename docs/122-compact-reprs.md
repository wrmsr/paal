# 122 - Compact Dataclass Reprs (`repr_fn='or_none'` / `'short'`)

> **Status:** Implemented across `paal.utils.dataclasses` and applied to all core IRs (HIR, QBE, MIR), compiler
> passes, runtime/vault/asm/matching structs, and custom collections. Rebased onto `origin/master`, all 13 AOT
> `_dataclasses.py` modules regenerated, `make fgc` (`flake8`, `ruff`, `mypy`) green.

---

## 1. Motivation

Default dataclass `__repr__` used `@recursive_repr()`, which breaks ancestor cycles but does not memoize DAGs or
bidirectional graphs. On HIR IR (shared SSA values in `Op.args` + `FrameState`, bidirectional `Block.{preds, ops, term}`
+ `Graph.blocks`) and QBE IR (`Blk.{s1, s2, pred, link, idom, dom}` + `Fn`), `repr()` blew up exponentially (multi-MB
for a 6-line function), dumped full module `globals`/`builtins` dicts and raw `bytes` blobs, and invoked arbitrary user
`__repr__` methods on `Const.obj` / `Guard*.obj`.

---

## 2. Mechanism

Extended `paal.utils.dataclasses` (`FieldSpec`, `FieldOptions`, `field_options`, `ClassSpec`, `ClassOptions`,
`class_options`) so `repr_fn` / `default_repr_fn` accept `ReprFn | Literal['or_none', 'short'] | None`:

- **`'or_none'`** (inlined in `build_repr_method`): omits the field when `None`, otherwise formats with `{v!r}`.
- **`'short'`** (explicitly calls external helper `short_repr` via `SHORT_REPR_GLOBAL` in
  `paal/utils/dataclasses/generation/globals.py`, never inlined): omits `None`; formats `Mapping`/`Set`/`Sequence` as
  `f'{v.__class__.__name__}<len={len(v)}>'`; formats everything else as `f'{v.__class__.__name__}(...)'`.
- **Mypy note:** Mypy's dataclass plugin does not recognize `dc.field() | dc.field_options(...)` as having no default on
  required fields; `FieldOptionsModifier.metadata` lets required fields use
  `dc.field(metadata=dc.field_options(repr_fn=...).metadata)`.

---

## 3. Completed

- **Core IRs & compiler state (`paal.utils.dataclasses`):** Annotated graph edges, containers, `bytes` blobs, dicts, and
  arbitrary `Any`/`object` fields across 61 modules (HIR IR + `Record`, QBE IR + pass structs, MIR `Block`/`Function`,
  bytecode/opinfo/pyops, `llpy`, `cpy`, `asm` + ELF/Mach-O, `hir` runtime/lifting/passes/lowering/matching/vault,
  `viz`, `tools/footprint`, `utils/reflect/known`).
- **Migrated stdlib `dataclasses` -> `paal.utils.dataclasses`:** All 5 HIR pass files (`hir/passes/escape/pea/{effects,
  model}.py`, `escape/fusions/tuplesplices.py`, `escape/iters/common.py`, `hoisting/acache.py`).
- **Migrated high-impact `NamedTuple`s -> frozen slotted `paal.utils.dataclasses`:** `CodeDicts`, `rote.Generated`,
  `TextStageResult`, `_MaterializedPart`, `ResumePoint`, `Landing`, `DepsPlan`, `EntryFacts`, `Step`, `Exit`,
  `_BranchCond`, `CallPlans` (with `adopt_clean()`), `SitePlans`, `_FieldStore`, and engine compile/reloc payloads
  (`_CompilePrep`, `_ScratchCompileData`, `_CleanCompileData`, `_ScratchRelocData`, `_CleanRelocData`).
- **Non-dc follow-ups:** Compact `__repr__` on `RecordCtor` (kept `NamedTuple` for `clone_clean`), `repr=False` on
  `bytes` blobs in stdlib-only `tools/stampdist.py`, and bounded `Cls<len=N>` `__repr__` on `utils/collections/ints/*`
  (`len > 16`) and `utils/collections/identity.py`.

---

## 4. Remaining

1. **Leaf lifting-plan `NamedTuple`s holding arbitrary user objects (`Any`/`object`):**
   - `paal/hir/lifting/plans.py`: `FieldPlan.default`, `MethodPlan.member`, `ClassMemberPlan.member`,
     `ClassAttrPlan.value`, `ClassValuePlan.value`, `LazyDictMethodPlan.member`, `PropertySetterPlan.setter`,
     `SpecialMethodPlan.member`, `DunderMethodPlan.func`, `PropertyPlan.{getter, prop_obj}`, `SuperPlan.found`,
     `SuperAttrPlan.{found, getter}`.
   - `paal/hir/lifting/subtypes.py` (`SubtypeLoadPlan.method_func`) and
     `paal/hir/lifting/calls/methodrules.py` (`BuiltinCallSite.{obj, instr}`).
   *(Low blast radius unless printed directly during lifting; migrate to frozen `paal.utils.dataclasses` or add short
   `__repr__` if they ever show up in traces.)*

2. **Minor / internal `NamedTuple`s:**
   - `paal/asm/{amd64,arm64}/encoding.py`: `EncodedAmd64Instruction`, `EncodedArm64Instruction`, `_Form` (`bytes` /
     callable tuples).
   - `paal/hir/lowering/entries.py`: `Stubs`, `_ResumeChecks`.
   - `paal/hir/profiling/recording.py`: `Recording.only`.
   - `paal/qbe/gvn.py` (`_UseIndex`), `paal/qbe/{amd64,arm64}/asmemit.py` (`_Spec`).
   - `paal/hir/testing.py` & `paal/rote/testing.py` (`Outcome.value`).
   - `paal/tools/soak.py` (`Compared.lines`).
   - `paal/utils/`: `injectinspect.py` (`InjectionInspection`), `dataclasses/processing/slots.py` (`_PreAddSlots`),
     `logs/infos.py` (`Msg`, `Extra`), `logs/std/records.py` (`RecordAttr`).

3. **Intentionally left on stdlib `dataclasses`:**
   - `paal/utils/dataclasses/` (bootstrap): `ClassSpec` still duplicates `FieldSpec` in `fields` and `fields_by_name`;
     add `repr=False` on `fields_by_name` / `field_indexes_by_name` (and `DumperOutput`/`EmitResult` `import_errors`) if
     dataclass internals ever need compact reprs.
   - `paal/gc/probe.py` (walled-off diagnostic probe): `GcSnapshot`, `ConcurrentMarkResult`, `CollectResult` dump their
     stats dicts verbatim.
   - `paal/tools/stampdist.py` (stdlib-only): `bytes` blobs are already `repr=False`; `central_fields`/`attr_stamps`
     remain full.

4. **Optional future refinement (semantic IR reprs):**
   - `repr_fn='short'` guarantees $O(1)$ reprs (`Block(...)`, `Op(...)`, `list<len=N>`). If richer inline debugging
     identity is later desired (e.g. `v3`, `b2`, `describe(obj)` matching `paal/hir/ir/printing.py`), custom `repr_fn`
     helpers or lightweight `__repr__` overrides on `Value`/`Block` can layer directly on top without changing the
     `paal.utils.dataclasses` machinery.
