# Upgrading CPython

`paal` targets **exactly one free-threaded CPython patch release** (`--disable-gil`), with zero multi-version shims.
`PAAL_PY_VERSION` and `PAAL_PY_VERSION_HEX` in [`paal/_rt/python.hh`](paal/_rt/python.hh) are the source of truth: `_rt`
refuses to compile against any other headers and refuses to load into any other interpreter, and
[`paal/tests/test_pin.py`](paal/tests/test_pin.py) enforces agreement across the repository.

**Treat every subsystem as suspect on every upgrade — even patch bumps (`3.15.2 -> 3.15.3`).** CPython patch releases
routinely alter internal headers, bitmasks, free-threaded locking, atomic ordering, GC stack visiting, immortalization
rules, and C fast paths without changing `sys.abiflags` or the `cpython-3XXt` `.so` tag. (For example, `3.15.2 ->
3.15.3` expanded `_PY_EVAL_EVENTS_BITS` from 8 to 9 bits, switched `PyFunctionObject.{func_name,func_qualname,...}`
from Stop-The-World to atomic acquire/release + delayed decref, tightened `builtin_sum` from `PyLong_Check`/`PyFloat_Check`
to `*CheckExact`, added `f->f_funcobj` visiting to free-threaded GC stack walks, and stopped immortalizing NaN
floats/complexes in `co_consts`.)

Follow the same checklist for both patch bumps and minor upgrades. See
[`docs/100-cpython-3.15.2-upgrade.md`](docs/100-cpython-3.15.2-upgrade.md) for a worked minor-version upgrade
log (`3.14.10t -> 3.15.2t`).

---

## 0. Fetch Upstream Tag & Triage the CPython Diff

Never build inside `ref/cpython` — keep it clean as a read-only reference checkout.

```bash
git -C ref/cpython fetch --tags origin
git -C ref/cpython diff --stat <old_tag>..<new_tag> -- \
    Include/ Objects/ Python/ Grammar/ Parser/ Tools/cases_generator/ \
    Modules/_abc.c Modules/_functoolsmodule.c Modules/_collectionsmodule.c \
    Modules/arraymodule.c Modules/_weakref.c Modules/_threadmodule.c \
    Modules/_bisectmodule.c Modules/_operator.c Modules/itertoolsmodule.c \
    Modules/gcmodule.c \
    Lib/opcode.py Lib/_opcode_metadata.py Lib/dis.py Lib/dataclasses.py \
    Lib/functools.py Lib/abc.py Lib/typing.py Lib/inspect.py
```

Read **every line** of the diff for:
- [ ] `Include/` (especially `refcount.h`, `cpython/{object,funcobject,listobject,unicodeobject,longintrepr,pyatomic}.h`, `internal/pycore_{ceval,code,critical_section,dict,frame,freelist,freelist_state,function,genobject,instruments,interpframe,interpframe_structs,lazyimportobject,list,lock,long,object,opcode_metadata,opcode_utils,qsbr,setobject,stackref,tstate,tuple,typeobject,unicodeobject}.h`)
- [ ] `Python/` (`bytecodes.c`, `optimizer_bytecodes.c`, `specialize.c`, `ceval.c`, `ceval.h`, `ceval_gil.c`, `ceval_macros.h`, `bltinmodule.c`, `gc.c`, `gc_free_threading.c`, `import.c`, `instrumentation.c`, `pystate.c`, `pylifecycle.c`, `frame.c`, `critical_section.c`, `lock.c`, `structmember.c`)
- [ ] `Objects/` (`object.c`, `obmalloc.c`, `typeobject.c`, `dictobject.c`, `listobject.c`, `tupleobject.c`, `setobject.c`, `longobject.c`, `floatobject.c`, `unicodeobject.c`, `bytesobject.c`, `bytearrayobject.c`, `funcobject.c`, `genobject.c`, `codeobject.c`, `iterobject.c`, `rangeobject.c`, `enumobject.c`, `descrobject.c`, `methodobject.c`, `moduleobject.c`, `lazyimportobject.c`, `sentinelobject.c`, `sliceobject.c`, `mimalloc/`)
- [ ] `Tools/cases_generator/`
- [ ] `Doc/whatsnew/` and `Misc/NEWS.d/` (on minor upgrades, scan all C-API, bytecode, and free-threading sections)

---

## 1. Checkout Submodule & Build Target Interpreter(s)

1. Checkout the exact release tag in `ref/cpython`:
   ```bash
   git -C ref/cpython checkout vX.Y.Z
   git -C ref/cpython rev-parse HEAD   # record this SHA for paal/pyops/__init__.py
   ```

2. Build **PGO+LTO free-threaded CPython** out-of-tree (this is the primary interpreter `.venv` must use; see
   [`DEVELOPING.md`](DEVELOPING.md)):
   ```bash
   P=~/.pyenv/versions/X.Y.Zt-pgo-lto
   mkdir -p /tmp/cpython-build && cd /tmp/cpython-build
   /work/git/ref/cpython/configure \
       --prefix="$P" --enable-shared --libdir="$P/lib" --disable-gil \
       LDFLAGS="-L$P/lib -Wl,-rpath,$P/lib" \
       LIBS="-L$P/lib -Wl,-rpath,$P/lib" \
       CPPFLAGS="-I$P/include" \
       --with-lto --enable-optimizations
   make -j$(nproc) && make install
   [ -e "$P/bin/python" ] || ln -s python3 "$P/bin/python"
   rm -rf /tmp/cpython-build
   ```

3. Also build:
   - [ ] Plain `~/.pyenv/versions/X.Y.Zt` (same configure without `--with-lto --enable-optimizations`, matching `Makefile`).
   - [ ] TSan `~/.pyenv/versions/X.Y.Zt-tsan` + `.venv-tsan` + `/tmp/paal-tsan-run` overlay (see
     [`docs/107-tsan-support.md`](docs/107-tsan-support.md)).
     > **Trap (Container ASLR during TSan `configure` & `make`):** On high-entropy mmap ASLR containers, `libtsan`
     > `conftest`, `Programs/_freeze_module`, and `./python` binaries can exit 66 (`FATAL: ThreadSanitizer: unexpected
     > memory mapping`) even with `-no-pie`, silently corrupting `pyconfig.h` (e.g., `SIZEOF_WCHAR_T 0`,
     > `HAVE_COMPUTED_GOTOS` undefined). Wrap `conftest` (excluding `BIGenDianSyS`/`LiTTleEnDian`/`noonsees` probes),
     > `FREEZE_MODULE_BOOTSTRAP`, and `HOSTRUNNER` in an ASLR-retry exec wrapper, and verify `grep -c "FATAL:
     > ThreadSanitizer" config.log == 0` before running `make`.
   - [ ] ASan+UBSan `~/.pyenv/versions/X.Y.Zt-asan` + `.venv-asan` + `/tmp/paal-asan-run` overlay (built with Clang
     `--disable-gil --with-address-sanitizer --with-undefined-behavior-sanitizer --with-assertions`; see
     [`docs/110-asan-support.md`](docs/110-asan-support.md) and
     [`docs/128-ubsan-support.md`](docs/128-ubsan-support.md)).
   - [ ] On minor upgrades (or when cross-testing arm64): update `x/a64/` cross-compiled CPython.

4. Recreate `.venv` from `X.Y.Zt-pgo-lto`:
   ```bash
   cd /work/git
   rm -rf .venv
   ~/.pyenv/versions/X.Y.Zt-pgo-lto/bin/python -m venv .venv
   .venv/bin/python -m pip install -r requirements-dev.txt
   ```

5. **Always wipe `build/` before rebuilding `_rt`:**
   ```bash
   rm -rf build/ paal/_rt*.so
   make build
   ```
   > **Trap:** On patch bumps (`3.15.2 -> 3.15.3`), the ABI tag `cpython-315t` is unchanged and `setuptools` does not
   > track C/C++ header dependencies. Stale `.o` files under `build/temp.*` will silently link against old headers
   > unless `build/` is deleted first.

---

## 2. Bump All Version Pins

Grep for both dotted (`X\.Y\.Z`) and tuple (`X,\s*Y,\s*Z`) forms of the old version across the repo (excluding `ref/`
and historical `docs/`):

```bash
git grep -n "3\.15\.2\|3,\s*15,\s*2\|0x030[fF]02" -- ":!ref/*" ":!docs/*"
```

Update every pinned location:
- [ ] [`paal/_rt/python.hh`](paal/_rt/python.hh): `PAAL_PY_VERSION` and `PAAL_PY_VERSION_HEX` (source of truth)
- [ ] [`paal/__about__.py`](paal/__about__.py): `__python_version__ = (X, Y, Z)`
- [ ] [`pyproject.toml`](pyproject.toml): `requires-python = '==X.Y.Z'` (and classifiers + `ruff.target-version` on minor bumps)
- [ ] [`paal/pyops/__init__.py`](paal/pyops/__init__.py): exact detached commit SHA of `ref/cpython`
- [ ] [`docker/wheel/Dockerfile`](docker/wheel/Dockerfile): `ARG PYTHON_VERSION=X.Y.Z` (and `ARG PY=cpXY-cpXYt`, plus manylinux/uv tags & digests before publishing wheels)
- [ ] [`Makefile`](Makefile): `PYTHON_VERSION` (on minor bumps) and `DOCKER_WHEEL_PYTHONS`
- [ ] [`CMakeLists.txt`](CMakeLists.txt): `pythonX.Yt` names (on minor bumps)
- [ ] [`DEVELOPING.md`](DEVELOPING.md), [`README.md`](README.md), [`paal/cpy/__init__.py`](paal/cpy/__init__.py), [`paal/_rt/rt.hh`](paal/_rt/rt.hh), [`paal/tools/bench_pyperf.py`](paal/tools/bench_pyperf.py), `x/a64/{README.txt,build_cpython.sh,env.sh,setup.sh}`
- [ ] Verify pin consistency immediately:
  ```bash
  .venv/bin/pytest -v paal/tests/test_pin.py
  ```

---

## 3. `paal/pyops/csrc/`, `paal/pyops/`, Bytecodes & `paal/opinfo/`

- [ ] **Pull `paal/pyops/csrc/` verbatim** from `ref/cpython/Python/`:
  ```bash
  cp ref/cpython/Python/bytecodes.c paal/pyops/csrc/bytecodes.c
  cp ref/cpython/Python/optimizer_bytecodes.c paal/pyops/csrc/optimizer_bytecodes.c
  ```
- [ ] **Audit `paal/pyops/` against `ref/cpython/Tools/cases_generator/`:**
  - Check `git -C ref/cpython diff <old_tag>..<new_tag> -- Tools/cases_generator/`.
  - If upstream changed the DSL lexer/parser/analyzer/stack/generators (e.g., new annotations, syntax, macro forms, or
    metadata fields), port those changes into `paal/pyops/` while retaining PAAL's refactoring.
- [ ] **Audit bytecode definitions, opcodes, caches, stack effects, and encodings:**
  - Diff `Include/opcode_ids.h`, `Include/internal/pycore_opcode_metadata.h`, `Include/internal/pycore_opcode_utils.h`,
    `Python/bytecodes.c`, `Python/optimizer_bytecodes.c`, `Python/generated_cases.c.h`, `Lib/opcode.py`,
    `Lib/_opcode_metadata.py`, and `Lib/dis.py`.
  - Check for:
    - Added, removed, or renumbered base and specialized opcodes.
    - Inline cache word count changes (`INLINE_CACHE_ENTRIES_*`).
    - Stack effect changes (e.g., iterator slot protocols, `END_SEND`, `CLEANUP_THROW`, `CALL*`).
    - Oparg bit-layout changes (`RESUME`, `GET_ITER`, `IMPORT_NAME`, `LOAD_GLOBAL`, `LOAD_ATTR`, `LOAD_SUPER_ATTR`,
      `COMPARE_OP`, `CONVERT_VALUE`, `CALL_INTRINSIC_*`, `LOAD_COMMON_CONSTANT` table entries).
    - Exception table (`co_exceptiontable`) format changes (`paal/bytecode/exceptiontable.py`).
- [ ] **Regenerate `paal/opinfo/` and reconcile recipes:**
  ```bash
  make gen-opinfo
  git diff paal/opinfo/
  ```
  - Reconcile any changed opinfo hand recipes, `paal/bytecode/{decoding,naming,codeattrs}.py`, `paal/hir/lifting/`, and
    `paal/sites/records.py` (dataclass/namedtuple bytecode pattern matchers).

---

## 4. Non-Stable C++ Runtime (`paal/_rt/`) & ABI Layouts

Audit every file in `paal/_rt/*.cc`, `paal/_rt/*.hh`, `paal/_rt/layout.cc`, `paal/cpy/layout.py`, and
`paal/llpy/layouts.py`:

- [ ] **Compile cleanly & check cross-platform syntax:**
  - `make build` (`-std=c++20 -Wall -Wextra -Werror`) — zero warnings, `_rt` helper count invariant (`len(_rt.get_helper_addrs()) <= 30`).
  - Darwin syntax checks (with `-U__linux__` under both `clang++` and `g++`).
- [ ] **Audit private `_Py*` symbols & signatures (SILENT ABI TRAP!):**
  - Check every symbol in `paal/llpy/types.py` (`C_SIGS`), `paal/_rt/layout.cc`, `paal/cpy/`, and `paal/rote/` via
    `dlsym` against the new `libpythonX.Yt.so` **and** compare each function's C prototype in `ref/cpython/Include/`
    against the `C_SIGS` / MIR call signature.
  - Renamed/removed symbols fail loudly at lookup; **changed parameter lists or return types fail silently** (e.g.
    `_PyCriticalSection_BeginSlow` gaining `tstate`, `_PyDict_LoadGlobalStackRef` returning `PyObject *`).
- [ ] **Check every internal struct & protocol `_rt` depends on:**
  - `PyObject` FT header (`ob_tid`, `ob_flags`, `ob_mutex`, `ob_gc_bits`, `ob_ref_local`, `ob_ref_shared`, `ob_type`)
    and biased refcounting / immortality (`_Py_IsImmortal`, `_Py_ExplicitMergeRefcount`, `_Py_MergeZeroLocalRefcount`).
  - `_PyStackRef` tag bits, `Py_TAG_BITS`, `Py_TAG_REFCNT`, `Py_INT_TAG`, `PyStackRef_NULL_BITS`, `PyStackRef_ERROR`.
  - `_PyInterpreterFrame`, `PyThreadState`, `_PyThreadStateImpl`, TLBC (`co_tlbc`, `_PyFrame_InitializeTLBC`),
    `paal_frame_push` (`paal/_rt/rt.hh`), `paal_hir_*` (`paal/_rt/hir_frames.cc`), `last_profiled_frame` (Tachyon),
    and **free-threaded GC stack visiting** (`gc_visit_thread_stacks` — verify every frame field GC visits, including
    `f_executable`, `f_funcobj`, and `localsplus..stackpointer`, is always a valid `_PyStackRef`).
  - `PyFrameState`, `gi_frame_state` atomic CAS/release transitions, `generator_return_kind`, `_Py_MakeCoro`, and
    `<genexpr>` prologue bytecode (`paal/_rt/calls.cc`, `paal/_rt/eval.cc`, `paal/_rt/hir_frames.cc`).
  - Monitoring & eval-breaker: `_Py_LocalMonitors` size (`_PY_MONITORING_UNGROUPED_EVENTS`), `_PY_EVAL_EVENTS_BITS` /
    `_PY_EVAL_EVENTS_MASK`, `paal_rt_clean_ivers` / `paal_rt_monitored_ivers`, `paal_rt_local_monitors_active`.
  - Watchers & plans (`paal/_rt/watches.cc`, `paal/_rt/plans.cc`, `paal/_rt/noted_types.cc`): `DICT_MAX_WATCHERS`,
    `MODULE_WATCHER_ID`, `PyDict_AddWatcher` / `PyType_AddWatcher` / `PyFunction_AddWatcher`, `_abc.c` module state
    counter layout, `_Py_AFTER_ITEMS` slot flag, shared `__dict__`/`__weakref__` descriptors, `PyLazyImport_CheckExact`
    guards, `PyTypeObject` slot/version invalidation (`tp_version_tag`).
  - QSBR & Arena Cage (`paal/_rt/arena.cc`, `paal/_rt/structs.cc`): `struct _qsbr_thread_state`,
    `struct _qsbr_shared`, `_Py_qsbr_quiescent_state`, `PyType_GenericAlloc` / `PyObject_Free` / `tp_dealloc`,
    `_Py_MIMALLOC_HEAP_GC` / `paal/clean.py` scratch-segment isolation.
  - Runtime-probed layouts (`paal/cpy/layout.py`): confirm `array_layout().valid`, `bytearray_layout().valid`, and
    `lru_cache_layout().valid` are all `True` on the new interpreter.

---

## 5. `paal/llpy/lib/*.py` — Exhaustive Function-by-Function C Audit

`paal/llpy/lib/` duplicates CPython's deepest internals (`Objects/*.c`, `Python/*.c`, `Modules/*.c`, `Include/internal/*.h`)
in typed MIR-compiled Python. Every `@mir_fn` and `@mir_inline` function in `paal/llpy/lib/*.py` carries one or more
`# cpy: <relpath>:<symbol>` (or `# cpy: none (...)`) annotations directly above its decorator, enforced by
`test_llpy_lib_cpy_annotations` in [`paal/llpy/tests/test_llpy.py`](paal/llpy/tests/test_llpy.py).

1. **First, intersect `# cpy:` annotations with the CPython diff** to highlight every function whose upstream C file
   changed:
   ```bash
   .venv/bin/python -c "
   import ast, glob, re, subprocess
   changed = set(subprocess.check_output(
       ['git', '-C', 'ref/cpython', 'diff', '--name-only', '<old_tag>..<new_tag>'], text=True
   ).splitlines())
   for path in sorted(glob.glob('paal/llpy/lib/*.py')):
       lines = open(path).read().splitlines()
       tree = ast.parse('\n'.join(lines), path)
       for n in tree.body:
           if not isinstance(n, ast.FunctionDef) or not n.decorator_list:
               continue
           top = min(d.lineno for d in n.decorator_list) - 1
           refs = []
           i = top - 1
           while i >= 0 and lines[i].strip().startswith('# cpy:'):
               refs.extend(re.findall(r'([A-Za-z0-9_./-]+\.[ch]):([A-Za-z0-9_]+)', lines[i]))
               i -= 1
           hits = [f'{f}:{s}' for f, s in refs if f in changed]
           if hits:
               print(f'{path}:{n.lineno} {n.name}  <--  {', '.join(hits)}')
   "
   ```
2. **Then explicitly audit EVERY function across ALL 8 `paal/llpy/lib/` modules** side-by-side against `ref/cpython/`
   (do not rely solely on the file-level intersection — check headers, macros, and `paal/llpy/layouts.py` too!):
   - [ ] [`paal/llpy/layouts.py`](paal/llpy/layouts.py) — verify every struct field offset, width, and `atomic='relaxed'` annotation.
   - [ ] [`paal/llpy/lib/ints.py`](paal/llpy/lib/ints.py) — `PyLongObject` (`lv_tag`, 30-bit `ob_digit`, `_PyLong_InitTag`, small-int table, `long_add`/`sub`/`mul`/bitops/cmp/`bit_length`/`bit_count`/`nb_index`).
   - [ ] [`paal/llpy/lib/typechecks.py`](paal/llpy/lib/typechecks.py) — `PyType_LookupRef`, `tp_version_tag`, `tp_flags`, `_abc.c` invalidation counter, `isinstance`/`issubclass`.
   - [ ] [`paal/llpy/lib/containers.py`](paal/llpy/lib/containers.py) — `PyObject` header init (`0`/`8`/`16`/`24`), `_Py_freelists` (`floats`, `ints`, `tuples`, `lists`), `PyASCIIObject` state bitfields, slice/tuple/list/set/dict/iterator builders, `ll_arena_alloc_fast`, `ll_close_sr_if_nofin`.
   - [ ] [`paal/llpy/lib/calls.py`](paal/llpy/lib/calls.py) — frame push/pop/unlink, `last_profiled_frame`, `_Py_LocalMonitors` 16-byte check, `eval_breaker` & `_PY_EVAL_EVENTS_MASK`, `check_periodics_at_end` (`LOAD_SPECIAL` deferral), `gi_frame_state` atomic CAS & `generator_return_kind`, `yield from` unwinding, `LOAD_SPECIAL`, `FOR_ITER`, `SEND`.
   - [ ] [`paal/llpy/lib/runtime.py`](paal/llpy/lib/runtime.py) — `LOAD_GLOBAL` / `LOAD_FROM_DICT_OR_{GLOBALS,DEREF}` (lazy-import `PyLazyImport_Type` checks + `frozendict` globals!), `IMPORT_NAME` / `IMPORT_FROM` (oparg flags + materialized `current_frame`), `SET_FUNCTION_ATTRIBUTE` (atomic `func_qualname`), `PyCellObject`, `_PyDict_MergeUniq`, exception/traceback ops, dataclass/namedtuple constructors, Tier-1 profiling probes.
   - [ ] [`paal/llpy/lib/builtins.py`](paal/llpy/lib/builtins.py) — `sum` (exact `int`/`float` checks, Neumaier compensation), `all`/`any`, `min`/`max`, `list`/`tuple`/`set`, `list.sort`/`sorted` (`_PyListArray` lock/mutation safety), `str`/`bytes` methods (`join`, `find`, `split`, `strip`, case/ctype), `int.to_bytes`.
   - [ ] [`paal/llpy/lib/seqs.py`](paal/llpy/lib/seqs.py) — `list` (`_PyListArray` negative-offset capacity, `FT_ATOMIC_STORE_PTR_RELEASE`, `is_unique_unlocked`, `ob_mutex`), `tuple`, `str`, `bytes`, `bytearray` (`ob_bytes`/`ob_start`/`ob_alloc`/`ob_exports`), `array.array` (direct buffer ops & `ob_exports`), `bisect`.
   - [ ] [`paal/llpy/lib/mappings.py`](paal/llpy/lib/mappings.py) — `dict` & `frozendict` (combined vs split tables, `PyDictKeysObject`, `dk_version`, `ma_watcher_tag`, `ensure_shared_on_read`/`resize`, QSBR lock-free reads, `is_unique_unlocked`, `PyCriticalSection` with `tstate`, `clear_inline_values` release stores, `dict_setdefault`, `dict.copy` lock discipline), `set`/`frozenset` probing & ops, managed dicts & inline `PyDictValues`.
3. Update any changed `# cpy:` annotations and ensure `test_llpy_lib_cpy_annotations` passes.

---

## 6. Adaptive Interpreter Specialization Sniffing

- [ ] Diff `ref/cpython/Python/specialize.c` and `Include/internal/pycore_code.h` (`_PyBinaryOpSpecializationDescr`,
  `co_tlbc`, `ENABLE_SPECIALIZATION`, `_PyInterpreterState_SetEvalFrameAllowSpecialization`).
- [ ] Audit [`paal/hir/profiling/hints.py`](paal/hir/profiling/hints.py) (`_OPERANDS`, `_LOOPS`, `_forms`) and
  `paal/_rt/layout.cc` (`get_bytecode_copies`):
  - Check for added, removed, or renamed specialized opcodes.
  - Check for **broadened specialization guards** (e.g., `dict` specializations also matching `frozendict` or
    subclasses, or `FOR_ITER_*` operating on containers vs iterators).
  - Verify `paal` keeps `eval_frame_allow_specialization = 0` in hooked mode so `ceval` never bypasses `paal_eval_frame`.

---

## 7. `paal/rote/` Tier

- [ ] Check uop definition fingerprints against the new `paal/pyops/csrc/bytecodes.c`:
  ```bash
  .venv/bin/python -m paal.rote.pins --check
  ```
- [ ] For every stale or changed uop (and any changed helper called by `rote`, such as `_PyCompactLong_*`,
  `paal_check_pending`, `MAX_BACKOFF`, `eval_events_mask`, dict/list/attr/call/tobool/subscr guards):
  - Audit [`paal/rote/uops/`](paal/rote/uops/), [`paal/rote/lowering.py`](paal/rote/lowering.py),
    [`paal/rote/stubs.py`](paal/rote/stubs.py), [`paal/rote/snapshot.py`](paal/rote/snapshot.py), and
    [`paal/rote/site.py`](paal/rote/site.py) line by line against `ref/cpython`.
  - Regenerate [`paal/rote/_pins.py`](paal/rote/_pins.py) (`python -m paal.rote.pins`) only after updating each emitter.
- [ ] Confirm `paal/rote` stays strictly independent of `paal/hir` (`paal/hir/tests/test_independence.py`).

---

## 8. HIR Lifting, Passes, Lowering, Vault & Stdlib Mirrors

- [ ] **HIR lifting & lowering (`paal/hir/`):**
  - Check `lifter.py`, `inlining.py`, `calls.py`, `attributes.py`, `builtins.py` for any bytecode, `LOAD_COMMON_CONSTANT`,
    lazy-import, or builtin-semantic changes.
  - Check `passes/refcounts.py` for immortalization rule changes (e.g. `_PY_NSMALLPOSINTS`, `should_immortalize_constant`,
    `_IMMORTAL_TYPES`, `_NO_FINALIZER_TYPES`). Never hardcode small-int bounds — always read `_OBJ.small_int_*_count`.
  - Check `lowering/{entries,resuming,ends,loops,frameless,mirlowering}.py` for frame push/unlink, `f_funcobj`,
    `last_profiled_frame`, `local_monitors`, `eval_events_mask`, `VirtualSeqIter`, and atomic ordering.
- [ ] **Vault (`paal/hir/vault/`):**
  - Confirm [`paal/hir/vault/epoch.py`](paal/hir/vault/epoch.py) invalidates old-version caches automatically (hashes
    `sys.version`, `_rt.so`, and all structural layout dicts).
  - Audit `refs.py`, `reloc.py`, and `validation.py` for any hardcoded CPython constants, small-int ranges, or
    immortality assumptions.
- [ ] **Stdlib mirrors:** Diff `ref/cpython/Lib/dataclasses.py` against [`paal/utils/dataclasses.py`](paal/utils/dataclasses.py)
  and run `paal/utils/tests/test_dataclasses_cpy.py`.

---

## 9. Full Verification Matrix

Run every check below on the newly built **PGO+LTO** interpreter (and TSan/ASan interpreters) before declaring the
upgrade done:

- [ ] **Static checks:** `make fix && make check` (`flake8`, `ruff`, `mypy` — 0 issues).
- [ ] **Pin & `llpy` annotation checks:**
  ```bash
  .venv/bin/pytest -v paal/tests/test_pin.py paal/llpy/tests/test_llpy.py
  ```
- [ ] **Full non-TSan pytest suite:**
  ```bash
  .venv/bin/pytest -q -n auto --skip-backends paal
  .venv/bin/pytest -q -n auto paal/qbe/tests paal/mir/tests
  ```
- [ ] **Strict refcount audit:**
  ```bash
  .venv/bin/pytest -q -n auto --hir-refs 8 paal/hir/tests paal/llpy/tests paal/utils/tests/test_arena.py
  ```
- [ ] **Hookless & `rote` modes:**
  ```bash
  .venv/bin/pytest -q -n auto --hookless paal/tests --ignore=paal/tests/test_hookless.py
  .venv/bin/pytest -q -n auto --engine rote paal/tests
  ```
- [ ] **Architectural invariants:**
  ```bash
  .venv/bin/pytest -q paal/hir/tests/test_independence.py paal/hir/tests/test_lazy_imports.py
  .venv/bin/python -c "from paal import _rt; n = len(_rt.get_helper_addrs()); assert n <= 30, n; print('helpers:', n)"
  ```
- [ ] **Darwin C++20 syntax checks** (both `clang++` and `g++`):
  ```bash
  PY_INC=$(.venv/bin/python -c "import sysconfig; print(sysconfig.get_path('include'))")
  clang++ -U__linux__ -std=c++20 -Wall -Wextra -Werror -Wno-unused-parameter -Ipaal/_rt -I"$PY_INC" -fsyntax-only paal/_rt/*.cc
  g++     -U__linux__ -std=c++20 -Wall -Wextra -Werror -Wno-unused-parameter -Ipaal/_rt -I"$PY_INC" -fsyntax-only paal/_rt/*.cc
  ```
- [ ] **TSan verification** (using `X.Y.Zt-tsan` + `/tmp/paal-tsan-run`, 0 PAAL TSan warnings):
  ```bash
  cd /tmp/paal-tsan-run
  rm -f /tmp/tsan_report*
  TSAN_OPTIONS="log_path=/tmp/tsan_report" \
    /work/git/.venv-tsan/bin/python -m pytest -n 4 \
    paal/mir/tests/test_tsan.py paal/tests/test_tsan.py paal/utils/tests/test_arena.py
  ls -la /tmp/tsan_report* 2>/dev/null || echo "ZERO TSAN REPORTS"
  ```
- [ ] **ASan+UBSan verification** (using `X.Y.Zt-asan` + `/tmp/paal-asan-run`, 0 ASan/UBSan reports):
  ```bash
  cd /tmp/paal-asan-run
  rm -f /tmp/asan_report*
  ASAN_OPTIONS="detect_leaks=0:log_path=/tmp/asan_report" \
  UBSAN_OPTIONS="print_stacktrace=1:halt_on_error=1:log_path=/tmp/asan_report" \
    /work/git/.venv-asan/bin/python -m pytest -n 4 \
    paal/mir/tests/test_asan.py paal/tests/test_asan.py
  ls -la /tmp/asan_report* 2>/dev/null || echo "ZERO ASAN/UBSAN REPORTS"
  ```
- [ ] **Stdlib soak & cross-arch check:**
  ```bash
  ./python -m paal.tools.soak --jobs 8            # use --full on minor upgrades
  ./python x/selfcompile.py --arch both --jobs 8  # cross-arch amd64 + arm64 sanity
  ```
- [ ] **Confirm main `_rt` is clean non-sanitizer** (`get_build_info()['tsan'] is False and get_build_info()['asan'] is
  False and get_build_info()['ubsan'] is False`) and `ref/cpython` has a clean working tree (`git -C ref/cpython status -s` empty).
