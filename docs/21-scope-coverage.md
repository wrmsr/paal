# 21 — class/module-scope coverage: 66% → 96%

The single biggest flat-coverage gap was **name resolution in class bodies, module scope, and PEP-649 annotation
scopes** — `LOAD_FROM_DICT_OR_GLOBALS` alone was the 848-sole blocker (~22% of the corpus). Closing it (plus its
co-occurring `LOAD_NAME`/`STORE_NAME`/`DELETE_NAME`/`LOAD_LOCALS`/`LOAD_FROM_DICT_OR_DEREF`) took baseline coverage of
our own corpus from **65.6% → 96.0%**.


## Why these were the hole

Function scopes use *fast locals* — `localsplus` slots the baseline addresses directly. Class bodies, module code, and
annotation/comprehension scopes instead use `frame->f_locals` as a **real mapping** (a dict, or an arbitrary mapping),
and resolve names through it → globals → builtins. None of that is expressible as fast-local access, so every such code
object refused. They are all leaf ops calling ceval's own machinery, so each is a shim folding the exact ceval body:

- `LOAD_NAME` — `_PyEval_LoadName` (f_locals → globals → builtins).
- `STORE_NAME` / `DELETE_NAME` — bind / unbind in `f_locals` (dict-exact fast path, else the mapping protocol; a missing
  delete is a `NameError`).
- `LOAD_LOCALS` — push the `f_locals` mapping.
- `LOAD_FROM_DICT_OR_GLOBALS` — the given class/module mapping, then globals+builtins. The dict-exact case reuses
  `_PyEval_LoadGlobalStackRef` (the free-threaded-safe path `paal_load_global` already uses); the slow path handles
  non-dict globals/builtins.
- `LOAD_FROM_DICT_OR_DEREF` — the class dict, then the cell at `localsplus[oparg]` (class-body free vars).

Each pairs with a straightforward `LeafCall`/`LeafCallInt` recipe (steal the result, close the consumed operand). Error
messages (`SystemError` "no locals", `NameError`) match ceval.

`BUILD_SLICE` (`a[i:j:k]`) was also added — it fits the existing variable-arity `BuildContainer` path (like `BUILD_LIST`)
with a `paal_build_slice_obj` shim wrapping `PySlice_New`.


## Where it landed

**87 ops. 96.0%** of our own corpus compiles. `test_scopes.py` covers class-body and module-scope binding/reading,
`del name`, and `NameError` propagation, all executed through the real JIT.

The remaining ~4% is almost entirely **generators / coroutines** — `RETURN_GENERATOR` / `YIELD_VALUE` / `SEND` /
`END_SEND` / `GET_YIELD_FROM_ITER` / `CLEANUP_THROW` (~139 code objects). These need suspendable, *resumable* frames — a
different execution model, and precisely the capability the next step (frame resumability, arbitrary-offset entry) is
about. The only other tail is `with`-cleanup (`LOAD_SPECIAL` / `WITH_EXCEPT_START`, 17, 0-sole) and a handful of
`MATCH_*`. Baseline capability is now broad enough to be a trustworthy deopt target and feedback corpus for the
optimizing tier — the "handle all code objects if told to" bar is within reach once resumability brings generators in.
