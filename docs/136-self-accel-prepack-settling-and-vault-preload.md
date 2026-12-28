# 136 - Self-Accel, Pre-Settling the Compiler, and Loading the Vault with the Vault

> **Starting commit** `4bedb164` · **Host** Linux amd64, Intel Xeon Platinum 8573C VM, 9 vCPUs
> **Interpreter** CPython `3.15.3t`, GIL disabled · **Target** baseline amd64, strict heap, direct entries
> **Related work** [95](95-self-accel-and-pyperformance-perf.md),
> [134](134-pyperformance-profiling-and-roadmap.md) and
> [135](135-portable-wheel-vault-cpu-caps-and-hotset-bundling.md)

---

## 1. What happened to the 7.84×?

The five-case QBE figure in [134](134-pyperformance-profiling-and-roadmap.md) starts with the passes already at
optimizing HIR and the compiler idle. Take a new Python process, install the JIT with the prepack, compile the first
user function and wait for idle. There are now three questions.

1. Which of those hot passes actually made it into the pack, and which installed in this process?
2. Does the code we installed stay in native code when it encounters the real compiler and loader objects?
3. Once the user's function is ready, what else did we ask the compiler to do?

Those distinctions matter even for a compiler written in the language it compiles. A preloaded compiler can
compile the application faster and still leave several hundred compilations queued, almost all of them for itself.
The cost shows up in process CPU and time to full idle. A user-only queue barrier can miss almost all of it.

## 2. How `nblk` acquired an address

[`_Rega.rega`](../paal/qbe/rega.py) ranked third by self-time and was 6,350 bytes of bytecode. There are three
different limits here.

| Setting | Default | What gets filtered |
| --- | ---: | --- |
| `self_max_bytecode` | 4,096 B | Live self-compilation candidates |
| `BundleConfig.corpus_max_bytecode` | 6,144 B | Functions used as inputs to discovery and training |
| `BundleConfig.max_bytecode` | 12,288 B | Compiler and loader functions eligible for bundling |

The builder already raises the live limit during training. Discovery had found `rega`. The failure came later, in
the relocation audit of a comparison in the register allocator.

```python
if nblk < 0x1000000:
    blk.sort(key=lambda b_: (is_cold[b_.id] << 55) | ((0x7FFFFFFF - b_.loop) << 24) | (0xFFFFFF - b_.id))
```

That threshold is the size of the block-id field. On this build of Python it is also the start of an executable
mapping. The same bits occur in inlined type-flag tests. Counting rejected artifacts in a diagnostic build found
29 with this immediate, representing 14.15 percentage points of eligible compiler self-time on that run.

[`ScalarConst`](../paal/mir/nodes.py) preserves the origin of known integer operands through MIR. The
[rewriter](../paal/hir/vault/mirrewrite.py) checks provenance **before** matching the value against addresses and
version tags. The same rule applies to deopt table constants. A pointer and an integer with identical bits can
occur in the same function. A numeric allowlist would lose that distinction. Unclassified mapped immediates still
fail the audit. See [the collision tests](../paal/hir/vault/tests/test_scalar_reloc.py).

Other recovered entries needed symbolic paths for generated property accessors, the reverse list iterator type,
bounded tables of integer opcode properties, the owner of a spliced cell load and packed resume offsets. The
[reference tests](../paal/hir/vault/tests/test_prepack_refs.py) also exercise rejection after an assumption changes.

### 2.1 Selected, emitted and installed

[`discover_hot_set`](../paal/hir/vault/bundle.py) computes `captured_share` before compiling the selected
functions. The manifest now also reports `bundled_share` and names the missing candidates. For the latter, take the
same profile, sum only weights whose code digest survived emission in at least one mode, and divide by the *same*
eligible self-time. Counting variants would give too much credit to duplicate code.

| On the same 310-function compiler ranking | Git base | Current |
| --- | ---: | ---: |
| Eligible compiler self-time represented in the pack | 64.55% | 87.46% |
| Top 25 emitted | 15 | 25 |
| Selected functions over 4,096 bytes emitted | 16 / 35 | 34 / 35 |
| Compiler digests present | 245 / 310 | 307 / 310 |
| Selected loader digests present | 6 / 32 | 31 / 32 |
| Native text including optional entries | 6,392,776 B | 9,570,560 B |
| Compressed pack | 4,096,458 B | 6,075,147 B |

Discovery selected 88.03% of eligible compiler time. The current build retained 338 distinct artifacts and
248 LL stubs. `_Amd64Emitfn._emitins` still hits a `frozendict` validation limit. `expand_frame_stores` and
`FunctionBuilder.add` refer to functions the symbolizer cannot name, and the loader's `_alloc_runtime_parts`
refers to an unsymbolized type. The 10 MiB text budget was sufficient.

At install, a process can only attach code it can find and validate. Changing the modules imported by the
benchmark changes this count. Inspect `last_preload`, the loader rejection reasons and the attached metadata
separately. A digest in the pack alone tells us nothing about the number of native calls.

## 3. Two settling passes

Wave A compiles the selected functions to profiling HIR and exercises them with the corpus and a feature showcase.
Wave B uses those profiles to build portable optimized artifacts. The builder attaches the smaller functions first
so they can help compile the larger ones. Then it runs two short replays over the showcase and up to twelve
inputs spread over the size-sorted corpus. The five QBE benchmark records are held out.

Three pieces of state turned out to have different lifetimes.

- **Wave A feedback.** Loading a relocatable artifact installs a new profile store. Preserve the original stores
  for recompilation so repairing a single site retains feedback for all the others.
- **The staged generation.** A live tier-up can change the current metadata. In one trial 61 previously attached
  functions had lost `from_disk_cache`. Track the sites incorporated into the staged artifact by digest.
- **The cumulative deopt counters.** Recompile only when there is a new offset. Pass the union of all previously
  repaired offsets and the new ones. A first guard can hide a second one farther down the same path.

Flush between generations. Two equivalent variants can have different serialized subkeys because marshal can
encode an interned string differently. The final L1 emission groups artifacts by code digest, variant and watched
dictionary references, preferring non-held code and the latest equivalent generation. An earlier build had 62
redundant variants. This is local to the builder and leaves the v11 reader and cache format alone.

In the first paired experiment, the second pass cost 21.5 s of offline building, replacing 18 more artifacts at
20 additional offsets. The five QBE cases went from 33,050 to 28,753 additional exits. Six fresh pairs gave a
median first/second thread CPU ratio of 1.037× for QBE and 1.003× for 60 stdlib compiles. The improved first
pass did most of the work. The remaining 28,753 exits were particularly informative.

## 4. A despecialized `CALL` with 28,745 deopts

```python
def dom(b1: Blk, b2: Blk) -> bool:
    return b1 is b2 or sdom(b1, b2)
```

In [`qbe/cfg.py`](../paal/qbe/cfg.py) this is a `CALL` at bytecode offset 38. The installed `dom` claimed
`despecialized=(38,)`. Its artifact contained a 1,056-byte normal body plus a 736-byte frameless body.
`sdom` had a normal entry and **no** frameless body. Both were `READY`.

1. [Lifting](../paal/hir/lifting/calls/rules.py) passes `speculate=False` at a despecialized call. A constant
   function can still be a `CallKnown`. Knowing the target is useful even when we need a boxed fallback.
2. The old [frameless eligibility rule](../paal/hir/lowering/framelessrules.py) consulted the callee's current
   state. `dom` and `sdom` were in the same batch of replacements. All compilations in the batch finish before
   any of the replacements attach. The previous `sdom` still had a frameless entry when `dom` was compiled.
3. On reload the [target check](../paal/hir/lowering/callframeless.py) read a null
   `code_state_fast_frameless_offset` field. A [framed caller](../paal/hir/lowering/calls.py) can take the
   `hir_call_known` fallback. The frameless caller has to reconstruct the frame and resume at the call.

**Control.** Rewrite a copy of the old pack with only the optional frameless part of `dom` removed. Keep the
normal body, every other artifact and all guards. The same 337 functions installed, the 28,745 exits disappeared
and all five output hashes matched. Clearing the same entry after preload gave the same result. In a separate four-pair timing
of those two rewrites the median QBE thread CPU was 22.21 s with both entries and 22.54 s with only the framed
one. The framed version was slower in three pairs. Removing the exit is reproducible. A speedup from this
change alone is not established.

A despecialized root `CallKnown` now keeps the boxed call window and rules out a frameless caller at that site.
It also skips unboxed-result speculation, synchronous coroutine elision and their recompile waitlists. An offset
in a spliced callee belongs to that callee. No QBE names or bytecode offsets are special-cased. The
[regression tests](../paal/hir/tests/test_frameless_despecialization.py) exercise both an unpublished target and a
target that already advertises the optional entry.

## 5. Training the code that loads the code

Profiling writes and reads together selected some expensive functions a wheel install never called.
[`_profile_vault_loads`](../paal/hir/vault/bundle.py) now writes and warms a sample first, then profiles the
read-only hits using thread CPU. At startup the engine bootstraps the vault helpers first, then uses them to
load the rest of the compiler.

Two straightforward changes removed the original 302 exits in [`VaultRouter.cache_key`](../paal/hir/vault/routing.py)
and 96 in [`ensure_cached_ll_stub`](../paal/hir/vault/stubs_cache.py). Cache the key once the fixed or local pycache
store is stable. A scratch-thread fallback can be temporary. For stub resolution, keep the original claim tuple
and release it only if the registry still holds that very object. The getter became cheap enough to fall out of
discovery, so a separate control explicitly bundled it and verified native calls to both helpers.

### 5.1 What the writer never sees

The broader pack exposed two more frequent exits in an independent fresh-process trace.

| Site | Exits | Input that exposed it |
| --- | ---: | --- |
| Generated `FuncCodeRef.__eq__`, `COMPARE_OP` at 114 | 6,608 | Structural equality of separately decoded nested `ObjRef` values |
| [`PackStore.refresh`](../paal/hir/vault/store.py), `LOAD_ATTR` at 18 | 617 | The bundled store is a plain `PackStore`. The staging writer is a `DiskCacheStore` subclass. |
| `PackStore.refresh`, `COMPARE_OP` at 164 | 617 | The local directory does not exist yet. Both signatures can be `None`. |

The generated equality method first compares `self.func == other.func`. The specialized equality helper has to
decline an arbitrary Python rich comparison. Decoding and materializing twelve actual compiler artifacts generated
676 exits there. Recompiling with just that offset despecialized cleared the exits, including follow-up checks with
equal and unequal references. Python still determines equality.

The two store types can have different inline storage layouts. In a reduced build, adding the reader only during
settling moved the first failing attribute from offset 18 to 50 to 108. The first two fixes let the next guard run.
Introducing the second receiver in Wave A let the compiler plan for both layouts in the first place.

[`_replay_vault_loads`](../paal/hir/vault/bundle.py) opens the flushed stage as a read-only bundle behind a
missing local directory. Wave A sees the two store shapes. The two subsequent passes see real hits on up to
twelve hot compiler functions. As in discovery, a copy with a different first line keeps the digest but has its
own code state. Attaching to the copy leaves the original training profiles and entries in place. The probe uses
the ordinary validation path. See [test_loader_hotset](../paal/hir/vault/tests/test_loader_hotset.py).

## 6. Which work belongs on the queue?

Setting a very high self threshold still allowed tier-ups from ordinary deopt storms. The native
[`note_deopt`](../paal/_rt/codestate.cc) path now honors `tls_self_no_enqueue` after recording the offsets. Invalid
dependencies still get immediate handling. The builder relies on this distinction to collect the sites that
need repair without racing a separate live replacement.

With `preload_self=True`, [preload](../paal/hir/vault/engine.py) counts actual installs from the configured
compiler prefixes, excluding the vault bootstrap. A single compiler hit is enough to disable further ordinary
self-enqueue in the compiler and cache paths. Empty preloads, loader-only hits and unrelated user-module hits
leave it enabled. User functions still compile. A sparse prepack on a long-running application is a good reason
to compare the adaptive option.

```python
import paal

paal.install(
    self_accel=True,
    vault=paal.VaultConfig(preload_self=True, adaptive_self=True),
)
```

The equivalent CLI flags are `--hir --self-accel --vault-preload-self --vault-adaptive-self`. Omit the last flag for
the preloaded compiler policy. The [queue tests](../paal/tests/test_compile_priority.py) and
[preload tests](../paal/hir/vault/tests/test_portable_bundle.py) cover the distinction.

---

## 7. Measurements

The comparison below uses the same saved discovery profile for the previous and current builds. The previous
build already includes scalar provenance, read-side discovery, both settling passes and the self-enqueue policy.
The current build adds the known-call fix and two-layer loader training. Each timing starts in a new process
with an empty, read-only local layer. All measurements here used the eval-frame hook.

### 7.1 Preload and compiler

The new build took 365.6 s with seven workers, including instrumentation and the first-round snapshot, excluding
discovery. The first pass replaced 96 artifacts and added 187 offsets, the second 17 artifacts and 19 offsets.
The first pass saw a live frameless entry for both `dom` and `sdom` before recompiling them. Both were settled
without that entry after the batch.

| Direct-entry probe | Previous | Current after one pass | Current after two |
| --- | ---: | ---: | ---: |
| Functions loaded | 337 | 337 | 337 |
| Vault helpers bootstrapped | 31 | 31 | 31 |
| Startup deopts | 8,461 | 5 | 5 |
| Of which `FuncCodeRef.__eq__` | 6,608 | 0 | 0 |
| Of which `PackStore.refresh` | 1,234 | 0 | 0 |
| Additional deopts over the QBE inputs | 28,753 | 3,931 | 8 |
| Of which `dom` | 28,745 | 0 | 0 |

The remaining startup exits are four at `PackStore.has_ll_stub` (448) and one in `CachingHirEngine.try_load_code`
(3942). The eight QBE exits split evenly between `_is_wide_con` and `share_wide_consts`. All five output hashes
matched. The direct compiler timing harness imports a different set of modules, so its absolute exit counts differ.

| Timed region, thread CPU seconds | Previous median | Current median | Median of paired previous/current | Current wins |
| --- | ---: | ---: | ---: | ---: |
| Load 307 compiler artifacts, one thread after bootstrap | 3.126 | 2.816 | 1.110× | 5 / 6 |
| QBE records to machine code, five cases | 6.340 | 6.240 | 1.005× | 3 / 6 |
| Optimizing HIR, 60 stdlib functions | 5.423 | 5.531 | 0.991× | 2 / 6 |

The six loader pairs consistently went from 9,026 exits to 6 including bootstrap. The current pack with the
loader interpreted took 2.829 s median in three controls. A repeat on another vCPU rotated all six orderings
of the three arms. The medians there were 1.524 s (previous), 1.192 s (current) and 1.499 s (interpreted), yet
the current native loader won just three of six against each alternative. Guest CPU rates varied enough to
change even the direction of a timing comparison. Count exits to identify bad paths, then time the whole operation
separately. There is little evidence for a material change in compiler throughput from these last three fixes.

The stdlib harness checks the ordered function names and records the generated sizes. One of the six current
runs emitted 3,592 bytes for `argparse._ActionsContainer._get_positional_kwargs` instead of 3,579. In twelve
fresh processes the function agreed with the interpreter on twelve cases each, including exceptions. All
twelve produced the smaller form, so this leaves the 13-byte variation unexplained.

### 7.2 Application warmup

The real CBOR workload uses a user threshold of 1 to bring the compilation work forward, a self threshold of
1,000 and six batches of 32 checked calls. Time from install through the last user-only queue barrier is
**user idle**. Add the drain of all remaining compiler requests to get **full idle**. Then run 576 more checked
calls with the queues empty. The adaptive row uses the same machine code and pack as the current row.

| Median of three fresh processes | User idle | Full idle | CPU to full idle | Compiles after user idle | Warm 576 calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Git base (`4bedb164`) | 20.49 s | 73.17 s | 74.47 s | 259 | 1.79 s |
| Previous | 13.12 s | 13.15 s | 13.59 s | 0 | 1.88 s |
| Current | 12.84 s | 12.86 s | 13.48 s | 0 | 1.90 s |
| Current, `adaptive_self=True` | 14.89 s | 28.35 s | 28.72 s | 195 | 2.17 s |

Dividing the base by the current medians gives 1.60× to user idle and 5.69× to full idle. Most of the latter
gain was already present in the previous build. Switching just the enqueue policy on the current pack added
195 late completions in every run. The default finished draining in about 22 ms. There were no more compiler
jobs during the 576 warm calls, and no clear warm execution win. In the base runs alone full idle varied
from 65.76 to 121.22 s on this shared VM.

A second CBOR control with a self threshold of one billion ran on different vCPUs. Its three user-idle pairs
were 66.45 / 63.60, 44.56 / 56.29 and 34.67 / 29.99 s (previous / current). The large drift within this group
is one reason to keep the individual measurements. Even the median of the ratios and the ratio of the medians
disagree about the direction. The queue counts and the failing offsets were much more stable.

### 7.3 Repeating the checks

On a built free-threaded tree, regenerate the pack after changing compiler sources or rebuilding the extension.
A development epoch includes source and extension metadata. Use a fresh output directory for each comparison.

```bash
export PYTHONHASHSEED=0
./python -m paal.hir.vault bundle --workers 7
./python -m pytest -q \
    paal/hir/tests/test_frameless_despecialization.py \
    paal/hir/vault/tests/test_{scalar_reloc,prepack_refs,presettle,loader_hotset,loader_claims}.py
```

For the QBE check, use the amd64 records `opt_shlex_init`, `opt_HttpHeaders`, `opt_HttpParser`,
`opt_shlex_read_token` and `base_parse` from [bench_qbe](../paal/tools/bench/bench_qbe.py). Warm the backend
before the timer. Take two snapshots of `_rt.get_code_state(code)['deopt_sites']`, one immediately after
preload and another after compiling the five inputs in self mode with `enqueue=False`. Compare generated bytes
for each input, subtract the startup counts and disassemble the exact code object named by the digest. For a
call, check both `_rt.state_frameless_status(_rt.code_state_addr(code))` values and both artifacts' optional
entries before attributing an exit to the callee.

### 7.4 Checks and limits

The focused vault, compile-priority and self-accel tests passed (55 cases), as did the four loader hot-set
tests. The two-process cold-cache test initially found the matching bundle in the checkout. Its train and
reload subprocesses now both set `use_bundled=False` so that only the temporary cache contributes hits and
skips. Both parameterizations passed on rerun with the original assertions.

The two known-call regressions passed under the hook and again with `--hookless`. The wider direct-entry,
call, generator and deopt-storm groups had 79 passes and one skip where instruction tracing was unavailable.
Ruff, flake8 and mypy passed on the 38 changed Python files. This was a focused Linux amd64 run. The full
suite, sanitizers, arm64 and other microarchitectures still need independent coverage.


---

## 8. Where the compiler thread spends its time

Take the two-pass build from §7 as the new baseline. With eight QBE exits left, how much CPU time actually goes
to the precompiled functions? Hardware instruction counters were unavailable on the guest. A small Linux amd64
sampler armed a thread CPU timer and saved the interrupted instruction pointer to a preallocated buffer. After
the batch, match those addresses against the installed code ranges (including frameless and unboxed parts),
the direct-entry stubs, the llpy registry and the ELF symbol tables. The signal handler never calls Python.
Keep these runs separate from the timing runs.

| Interrupted PC, four batches after preload | Five QBE inputs | 60 stdlib compiles |
| --- | ---: | ---: |
| Samples | 5,479 | 5,084 |
| Attached compiler bodies | 38.5% | 29.5% |
| llpy stubs | 11.6% | 10.9% |
| Direct-entry and generator stubs | 3.7% | 4.5% |
| Paal C++ runtime | 3.6% | 5.6% |
| CPython bytecode handlers (`_TAIL_CALL_*`) | 15.6% | 18.2% |
| Other symbols in the Python executable | 23.5% | 30.1% |
| Other libraries or unclassified | 3.6% | 1.1% |

These are exclusive samples. A native pass calling a CPython allocator contributes a sample to the allocator.
The bytecode handlers are an identifiable subset of interpreter work. Importing the sampler can itself move
type versions. The two sampling processes had 321 and 337 installs. The large functions in the discovery profile
are still interesting, but the time in callees and the number of calls matter. For instance, the direct
`known` entry alone accounted for about 3% in both runs.

### 8.1 Let successors allocate the live-outs

[`_Rega._seed`](../paal/qbe/rega.py) already knows the registers assigned at the beginning of an allocated
successor. Count what remains to do *after* seeding in the five QBE inputs. Of 118,177 virtual live-outs across
16,740 blocks, 116,146 already have registers. In 15,494 blocks there is nothing left to allocate.

The old loop sorted the entire output set by visit, hint and spill cost, seeded the map and then ran two
allocation passes over the sorted list. A mapped temporary returns immediately from `_ralloctry`. We can drop
it from both passes and from the sort. The subtle part is when to write `Tmp.visit`.

1. Add the physical registers and seed the map from successors. Delay the corresponding visit writes.
2. If all the virtual live-outs are accounted for, skip materializing the array. Otherwise compact it in place
   and sort the unresolved temporaries with the old priorities and tie order.
3. Apply the predecessor hints, then write the successor assignments to `visit`. Try the preferred registers
   and compact just the failures into the retry list.

This preserves the two uses of `visit` on opposite sides of predecessor hinting. The number of sorts falls from
16,357 to 116. The two passes need 2,031 attempts and 114 retries in place of 236,354 calls. This count excludes
register allocation for individual instructions. See [the loop test](../paal/qbe/tests/test_codegen_opts.py).

### 8.2 Count sparse words only when the answer matters

Liveness builds `in |= out - kill`. [`SparseBitIntSet._ior_sub_merge`](../paal/utils/collections/ints/bitset.py)
has identified an insertion into the middle of the destination. If appending everything could overflow the
buffer, it first counts the surviving new keys to find out whether to grow and by how much.

All offsets here count 32-bit entries, two per stored word. The prefix of length `ia` survives. The incoming
suffix has length `rem` and the remaining subtraction keys can remove at most `nc - ic` entries. The result
is therefore between `ia + rem - (nc - ic)` and `na + rem`. When the lower bound exceeds capacity and both
bounds round up to the same power of two, allocate and merge immediately. Keep the exact count for every
ambiguous case and the existing alias handling.

On the five QBE inputs this skips 6,888 of 10,393 counting passes, or 955,268 of 1,021,068 word pairs.
Replaying every third merge checked the active words and the buffer capacity for 3,870 calls. See
[the boundary cases](../paal/utils/collections/ints/tests/test_collections.py).

### 8.3 What happens before the first call

Two more costs were visible before the timer for compilation even started.

- **Decoding.** Loading the compiler involved 520,734 calls to [`_from_tree`](../paal/hir/vault/artifact.py)
  and 681,199 generator resumptions in a traced run. Validate the exact tag and arity, reuse a slice of
  primitive fields for leaf records and recurse only for non-primitive fields. The v11 representation stays
  the same. A differential check decoded and re-encoded all 338 artifacts and compared rejection of 3,446
  malformed trees. See [the codec tests](../paal/hir/vault/tests/test_unit.py).
- **Type version collisions.** A different import order changes the tags assigned in the reader. In one
  instrumented QBE preload, 18 artifacts each forced a full collection in `_alloc_runtime_parts`, costing 1.91
  thread CPU seconds of a 7.08 s install. All 18 still missed. A pair of tags 2,048 apart aliases under
  both `0x3ff` and `0x7ff`. No amount of collecting dead subclasses will resolve a collision between live ones.

During [relocation analysis](../paal/hir/vault/analyzerules.py), give each direct-mapped subtype table room
for 16 entries per version, rounded up to a power of two and capped at the existing 4,096 slots (16 KiB).
Widening preserves every bit in the original mask. The same mask reaches the generated index operation and
the serialized spec. Ordinary live compilation keeps its smaller tables. The reader still rechecks every
layout and rejects collisions, invalid versions and empty sets. The extra space is allocated at materialization
and a collision is still possible. See [the mask tests](../paal/hir/vault/tests/test_version_mask.py).

### 8.4 What got faster?

Rebuild with the same 310 compiler and 32 vault candidates, updating the four changed digests by module and
qualified name. Both builds emitted 307 compiler and 31 vault artifacts, covering 87.46% of eligible compiler
self-time in the saved profile. The new build took 313.7 s with seven workers and the same instrumentation as
§7. The two rounds replaced 96 and 18 artifacts, adding 184 and 22 offsets respectively. The file grew from
6,075,147 to 6,108,268 bytes. Materializing all 37 subtype tables would take 388,096 bytes instead of 114,176,
an extra 267.5 KiB.

Run the §7 two-pass pack and this build in alternating order on the same guest CPUs. Each observation starts
in a fresh process. The times are medians in seconds. Compute the speedup within each pair before taking its
median, so dividing the two time columns can give a different answer.

| Timed region | §7 | §8 | Paired speedup | §8 wins |
| --- | ---: | ---: | ---: | ---: |
| QBE install, wall | 3.361 | 2.465 | 1.425× | 6 / 6 |
| QBE five compiles, thread CPU | 6.326 | 6.237 | 1.017× | 3 / 6 |
| QBE install through fifth compile, wall | 9.848 | 8.867 | 1.124× | 6 / 6 |
| Stdlib install, wall | 2.195 | 1.592 | 1.378× | 6 / 6 |
| Stdlib 60 compiles, thread CPU | 5.551 | 5.557 | 1.003× | 3 / 6 |
| Stdlib install through last compile, wall | 7.874 | 7.293 | 1.097× | 5 / 6 |
| Live CBOR install, wall | 2.041 | 1.573 | 1.283× | 4 / 4 |
| Live CBOR through user idle, wall | 8.959 | 8.567 | 1.052× | 4 / 4 |
| Live CBOR through full idle, wall | 8.981 | 8.589 | 1.052× | 4 / 4 |
| Live CBOR through full idle, process CPU | 9.374 | 9.003 | 1.035× | 4 / 4 |

**Installation is the consistent win.** QBE went from 319 to 337 installs, stdlib and CBOR from 323 to 337.
The 18 and 14 mask failures respectively went to zero. The one remaining skip in these runs was the lazy
import of `replace_`. The instrumented QBE probe saw no more full collections in the table loader. Different
imports still matter. The interleaved pass experiment below got 335 hits on the new build. All CBOR runs
reached HIR, checked every result and had no late completions.

**How much did decoding contribute?** Give each decoder the same 338 already unmarshaled trees in blocks of
seven, alternating between two processes. The native decoder took 1.474 / 0.961 thread CPU seconds (1.527×,
6 / 6) and grew from 12,672 to 21,312 bytes of generated code. Repeating with just two vault helpers attached
gave 1.505×. Loading all 307 compiler artifacts on one thread after bootstrap took 3.693 / 3.313 s in self mode
(1.116×, 4 / 6) and 4.045 / 2.888 s with the loader interpreted (1.207×, 6 / 6). The simpler decoder helps either
way. These runs give little reason to prefer a native loader on speed alone.

**What about the passes?** The isolated native sparse merge replay took 90.0 / 61.3 ms (1.470×, 20 / 20).
For a broader check, keep both compiler processes alive on one vCPU and alternate the order for each QBE
input. Wrapping the passes invalidated a caller, so run one untimed input and drain before starting the clocks.
The tracked entries, deopt counts and compile request counts stayed fixed during timing. Across six batches
the paired speedups were 1.121× for register allocation (5 / 6), 0.950× for liveness (2 / 6) and 1.039× for
the whole compiler (5 / 6). The fresh-process timings above leave a change in overall throughput unresolved.

### 8.5 How much is self-acceleration buying us now?

The answer needs a different control. Run **the same §8 sources** under CPython alone, then with the hook
installed and the compiler preloaded. Alternate which arm goes first. In a second experiment keep the hook
and prepack in place, switching between thread-disabled and self mode for each individual input, again
alternating order. This last control removes process startup, preload, changes of guest CPU and most of the
time between measurements of the same input.

| Median paired speedup, four repetitions | Five QBE cases | 60 stdlib functions |
| --- | ---: | ---: |
| Fresh processes, compiler thread CPU | 3.266× | 2.964× |
| Fresh processes, wall including install | 2.333× | 2.277× |
| Same process, compiler thread CPU | 3.426× | 2.592× |

Every batch favored self mode. The same-process QBE medians by input ranged from 2.99× for
`opt_HttpHeaders` to 3.57× for `base_parse`. Even with installation excluded the gap to the 7.84× in
[134](134-pyperformance-profiling-and-roadmap.md) remains. That measurement started with all passes at the
optimizing tier. Here the prepack leaves some work to the interpreter. The new PC samples put 40.5% of QBE
and 28.1% of stdlib in installed bodies, with 14.3% and 18.5% respectively in identifiable bytecode handlers.
Neither the discovery percentage nor the number of exits tells us how much time we spend executing native
compiler code. To separate hardware effects from coverage, repeat both controls on the same machine with
an independently trained compiler and record the installed tiers.

### 8.6 One CPU, no concurrent benchmark jobs

The guest changed speed substantially during this work. After the tests and other measurements finished,
repeat QBE on vCPU 2 in all six orders of three fresh processes. The plain process runs the §8 compiler
under CPython. As before, start after imports and backend warmup, immediately before installing Paal in
the two preloaded arms. End after the fifth output hash.

| Median, seconds | Plain | §7 preloaded | §8 preloaded |
| --- | ---: | ---: | ---: |
| Install, wall | — | 2.027 | 1.504 |
| Compilation, thread CPU | 9.928 | 3.427 | 3.374 |
| Through fifth result, wall | 9.994 | 5.473 | 4.908 |

With less variation between processes, the same distinction holds. The median paired speedup over plain
was **2.992×** on compiler CPU (range 2.89–3.20×) and **2.060×** through the last result. Against §7,
installation improved in all six orders (1.334×), as did time through the last result (1.100×). Compilation
alone split three and three (1.012×). The most reliable change in this round is what happens before the
compiler starts work.

### 8.7 Checks

The five amd64 machine-code hashes agreed in every comparison. The allocator differential also matched
for all five inputs on both amd64 and arm64 targets. All 12 stdlib runs in §8.4 agreed on the order and
generated sizes of the 60 functions. Installing from the checkout's default bundle directory gave 337 hits
including 31 vault helpers. The direct-entry trace still had five startup exits and eight more for QBE.
There were none in `dom`, `sdom`, `FuncCodeRef.__eq__`, `PackStore.refresh` or the four changed bodies.

The backend and integer collection tests, including assembly and machine-code goldens for both targets,
had 281 passes and three skips. The first cross-process vault test spanned a source edit and correctly
reported a changed epoch. It passed in isolation and all 18 vault and version-guard cases passed together
on the finished tree, including rejection after a layout change. Ruff, flake8 and mypy passed on all 47
changed Python files. Only amd64 ran natively. The full suite and sanitizer builds remain untested here.


---

## 9. Which frames are still in ceval?

Start from `f3923165`, which includes §8. A bytecode handler in the PC samples tells us which operation CPython
is performing. To identify its caller, save the current interpreter frame's executable pointer alongside the PC
in the signal handler. After the timer stops, join the saved addresses with live Python functions and nested code
objects. Keep unresolved addresses separate. Only attribute the bytecode handler samples this way. A Python
frame can remain current while a native callee is running.

For a second, independent view wrap the installed eval-frame hook on the compiling thread. Count entries and
resumptions by code object, then forward to the original evaluator. Check that the attached entries stayed
fixed for the batch. Direct native calls can bypass this hook. Use these counts to find repeated transitions,
and the samples to estimate their cost. Run both probes separately from the timings.

### 9.1 Where the records go

[bench_qbe](../paal/tools/bench/bench_qbe.py) reads IL records before the clock starts, then hands them to
[Builder](../paal/qbe/build.py) **inside** the clock. Normal compilation takes MIR straight to a QBE function
in [the backend](../paal/mir/backend.py). The production path can therefore skip a substantial fraction of the
interpreted work in this particular benchmark.

One example is `il.Ins.dst`. It looks like a field read. It is a generated property which reconstructs a
`Def` from inline storage. The builder tested it for `None`, then read the name and the class separately.
Keep the first result for the duration of the instruction. The same applies to calls, phis and cold maps.
Use the exact type check in the feed loop to narrow the record without a runtime `typing.cast`.

### 9.2 Moving work back into compiled passes

- Keep two short-circuit scans in [instruction selection](../paal/qbe/amd64/isel.py) and
  [assembly emission](../paal/qbe/amd64/asmemit.py) inside their compiled loops. Each generator expression
  used to resume in the interpreter for successive instructions or predecessors.
- The iterative DFS in [global code motion](../paal/qbe/gcm.py) used a nested function to push a frame.
  Keep the pending instruction index in the loop instead. This also removes the closure cells from the fast
  path for instructions whose operands have already been scheduled.
- In [stack coloring](../paal/qbe/stack.py) an interference word identifies both the colored neighbors whose
  positions are busy and the uncolored neighbors which still need a reverse edge. Process both while the
  word is in hand. A failed coloring abandons the entire scratch state.
- [Vault warmup](../paal/hir/vault/warmup.py) now resolves the lazy `replace_` import on the clean thread.
  The dependency comes from `Relocation.shifted` inlined into `CodeBuffer.finish`. Resolving it before
  validation keeps the existing check on the module dictionary.

### 9.3 A portable callee inside an uncacheable caller

On the stdlib batch, one of the largest identifiable interpreter costs was
[`_Amd64Emitfn._emitins`](../paal/qbe/amd64/emit.py). Compiling its callee `_emit_table` in isolation
works. Splicing that same callee into `_emitins` captured two globals as guarded constants. One is a
160-entry format map keyed by tuples, the other a 74-element table containing enum values. Serializing
the caller would have to describe both tables and validate their contents in the loading process.

Use the existing `ReadGlobal` path for a large tuple or frozen dictionary in a spliced body. The read
returns an owned value and names the **callee's** dictionaries, which can differ from the root's. Keep
the usual guards on the rest of the splice. Rebind and delete the global in a test with separate caller
and callee namespaces. No new serialization format or relaxed vault validation is involved.

A miniature pack trained with just these two candidates is a useful regression test. Before the change
only the callee is portable. With the watched read, both fit in 63,256 bytes of native text.

### 9.4 How to spend the remaining slots

Counting eval-hook arrivals without a native entry on master gives 2,363,251 for the five QBE inputs and
2,678,624 for the 60 stdlib functions. Over 99% in each case are outside the discovery list. Fixing every
remaining failed load could only address a small part of this. Examples include 87,180 calls to
`is_load` on QBE and 32,599 calls to `Branch.successors` on stdlib.

Keep the self-time prefix, then use the remaining compiler slots in descending order of primitive
calls from the same profile. Stop once the combined list accounts for 95% of eligible calls. Both
parts share the 400-function cap. At emission, retain vault priority followed by the self-time prefix,
then the supplementary entries, under the original 10 MiB text budget. `--target-call-share 0` selects
by time alone. The target describes the discovery profile. Inlining, generator resumes, omitted
functions and differing inputs can all change which calls actually reach the evaluator.

For the experiment, take the full profile of the standard 100-input corpus (99 successful compilations,
2,422 eligible functions). Hold the 310 previous compiler choices and 32 vault choices fixed, rebinding
changed digests. Adding 83 compiler candidates takes the list from 88.0% to 95.0% of 51,049,128 primitive
calls. Applying both cutoffs from scratch would give 316 + 81. Emit a second pack from the same training
run without the additional choices to separate the effect of loading them from the source changes.

### 9.5 Two ways a longer list can go wrong

First, try the trimmed control from §9.4. Even though the retained artifacts are the same, a caller was
trained with a native callee that is now missing. For example, `_Amd64SysvAsmEmitfn._operand` exits
16,218 times after trimming, all at the two calls to `_getarg`. The five QBE cases added
33,001 exits altogether, against eight on master. This control tests removal **after** training. It
cannot tell us how a compiler trained from scratch with fewer candidates would have done. Check the
deopt counters whenever a text budget cuts off the tail of a discovery list.

Second, compiling a new helper can make the whole process look better in the hook counters while the
helper falls straight back into ceval. The expanded pack loaded 422 entries and left only 1,056,366
QBE arrivals without native code. But [`_mask`](../paal/qbe/load.py) itself exited 20,615 times on QBE
and 8,721 times on stdlib, in one batch each. The first replay found the shift at offset 36, the second
the multiply at 50. Building the eight-byte mask via `1 << 63` and then doubling it makes intermediates
that cannot fit the compact integer representation. Avoid the arithmetic in the loop. Load one of the
eight byte masks, covering partial overlaps too. Retain the original calculation for out-of-range widths.

### 9.6 How much of the five-case result is the record reader?

On master the record builder accounted for 423,764 evaluator arrivals without an attached entry.
The generated `Ins.dst` and `Def.__init__` added 351,010. Together those frames accounted for 324
of 941 interpreter samples. On stdlib the corresponding counts were zero. A separate timer around
the §8 builder, subtracting the callback into the pass driver, charged 11.4% and 11.9% of two
accelerated batches to record handling. Reading each destination once reduced the two generated
functions to 125,983 arrivals in the intermediate build.

To see what more coverage would buy, start from the 422-entry intermediate pack **before** the mask
fix. Add ten missing loop, bitset and constant helpers. Then add eight record builder methods and the
two generated functions. Choose the additions using the measured hot spots but train them on two
different inputs, `opt_ShlexTest_oldSplit` and `opt_TestCase_assertSequenceEqual`. All twenty loaded
and none exited during the five cases. Rotate the three processes on one CPU for each input, using
all six orders. Compare the sums of thread times within each repetition.

| Change | Additional text | Median speedup | Wins |
| --- | ---: | ---: | ---: |
| Add the ten backend helpers | 135,728 B | 0.990× | 2 / 6 |
| Add the ten record helpers on top | 111,792 B | 1.109× | 6 / 6 |
| Add both groups to the intermediate pack | 247,520 B | 1.111× | 5 / 6 |

The 442-entry experiment left 471,958 arrivals without an entry and just 182 of 3,974 PC samples
(4.6%) in identifiable handlers. Yet it was only about 11% faster than the 422-entry pack.
The remaining time includes compiled passes, entry stubs, arithmetic and reference-count helpers,
the allocator and other CPython C operations. Removing calls to the interpreter can also change
those costs. The handler fraction alone cannot predict the speedup. Neither supplemental list is
part of default discovery.

### 9.7 Back to the production selection

Run discovery once more on the edited tree with the normal defaults. Of 2,421 eligible functions,
302 covered 88% of self-time. The call count selected another 88. The combined list covered 90.8% of
self-time and 95.0% of calls. It shared 384 of the 393 compiler choices and 30 of the 32 vault choices
from the controlled comparison. The vault list itself moved to 54. Use the fixed discovery inputs for
timing, since an independently profiled list would also change the code being installed.

| Portable baseline amd64 | Master | Revised |
| --- | ---: | ---: |
| Compiler bodies emitted | 307 / 310 | 391 / 393 |
| Vault bodies emitted | 31 / 32 | 31 / 32 |
| Total loaded | 337 / 338 | 422 / 422 |
| Native text, bytes | 9,638,800 | 9,930,792 |
| Compressed pack, bytes | 6,109,816 | 6,412,943 |
| Exits during installation | 5 | 4 |
| Additional exits during five QBE compiles | 8 | 8 |

All 83 supplementary bodies fit. The remaining build failures were `expand_frame_stores`,
`FunctionBuilder.add` and `_alloc_runtime_parts`. The first two captured function objects the
symbolizer could not name, the last a type. The lazy import resolved during warmup accounts for
one additional installation. The four startup exits are in `PackStore.has_ll_stub`. QBE had four
each in `_is_wide_con` and `share_wide_consts`. None remained in `_mask`.

The exit counts are from a dedicated site probe. Some timing processes recorded an additional
exit in `SparseBitIntSet.union_update_changed` or `_LoadOpt._def`. Count the actual workload
and the load path separately. On the stdlib hook probe there were no additional exits during
compilation with either pack.

### 9.8 What is still interpreted?

| Separate probes | QBE master | QBE revised | Stdlib master | Stdlib revised |
| --- | ---: | ---: | ---: | ---: |
| Arrivals without native code | 2,363,251 | 1,056,366 | 2,678,624 | 1,687,056 |
| Interpreter samples / total | 941 / 6,136 | 1,166 / 10,882 | 1,010 / 5,135 | 1,631 / 10,177 |
| Interpreter share | 15.3% | 10.7% | 19.7% | 16.0% |
| Installed body share | 38.7% | 47.8% | 28.7% | 30.4% |

Count arrivals for one batch and sample four. The PC runs used different guest CPUs. Treat the
percentages as estimates. On QBE 485 of the remaining 1,166 interpreter samples are in the record
builder and the two generated functions above. The 98 samples in stack layout include 51 in
`_flow_step_1`. On stdlib the costs are much more spread out. `is_instrumented`,
`expand_frame_stores` and `dis._get_instructions_bytes` accounted for 34, 22 and 19 samples each.
The `dis` module saw 98,668 arrivals without native code. Adding every missing compiler function
would still leave the standard library, generated code and nested functions to consider.

Only 48 QBE and 65 stdlib interpreter samples were unresolved. Another 5 and 29 were in frames
with attached entries. On these inputs there is little evidence that a few unstable preloaded
bodies explain most of the remaining interpreter time.

### 9.9 Measuring the gap again

Use two fresh checkouts at `f3923165`, one with the changes above. Rebuild both packs, with six
build workers on master and four for the revised pack. No timings below include building the pack.
For each tree run the identical inputs under ordinary CPython with no hook and under its own preloaded
compiler. Use four balanced orders for those four arms, then two more pairs of the preloaded arms in
opposite orders. Pin QBE to one vCPU and stdlib to another. Each trial gets a fresh interpreter and
empty read-only cache directory. Both compiler batches queued zero compilations.

| Median paired ratios | Five QBE cases | 60 stdlib functions |
| --- | ---: | ---: |
| Master over its plain CPython, compile CPU | 3.216× | 3.156× |
| Revised over its plain CPython, compile CPU | 3.404× | 3.320× |
| Revised over its plain CPython, wall including install | 2.322× | 2.527× |
| Revised over master, compile CPU | 1.036× (3 / 6) | 1.093× (5 / 6) |
| Revised over master, wall including install | 0.998× (3 / 6) | 1.067× (5 / 6) |

The VM changed speed during the runs. Individual fresh-process QBE ratios against master ranged from
0.80× to 1.16×. To reduce the time between measurements of the same input, keep three processes alive
and alternate them on **one** CPU per workload. Use master preloaded, revised preloaded and revised
unhooked. Run all six orders for each item and sum the thread times for each batch before taking
ratios. The revised compiler beat master in all six repetitions on both workloads. QBE got **1.147×**
(range 1.108–1.239×) and stdlib **1.048×** (1.006–1.117×). Against the revised unhooked process those
were **3.453×** and **2.300×**. The persistent stdlib worker had two load misses, discussed below.

On the live CBOR test, start the clock before installation, check 192 calls with a user queue barrier
every 32, and wait for the last user compilation. Median wall went from 9.868 to 9.355 seconds, a
paired 1.065× with four wins. Installation alone took 1.846 and 2.031 seconds respectively. All eight
processes got the user function to HIR, made 105 requests, and reached full idle. Three more batches
of 192 checked calls after the drain produced no further compilation events.

### 9.10 The small version tables

The table in §9.7 describes the site probe. The persistent stdlib driver loaded 420 of 422. Repeat
just its installation in ten clean processes and all ten miss [`_qbe_val`](../paal/mir/render.py) and
[`SiteProgram.val`](../paal/hir/lowering/deoptvm.py). Both check `Const.value`. Looking at the live
types after installation gives versions 134293, 137621 and 137252. A 64-slot table maps them to
21, 21 and 36. The first two are 3,328 apart. Even 256 slots would still alias them.

Extend §8.3 with a 512-slot minimum at [relocation time](../paal/hir/lifting/subtypes.py). The
observed set fits there. The four 64-slot, four 128-slot and four 256-slot tables would cost
17 KiB more in total on the matched pack. Live compilation keeps its original sizing. The 4,096-slot
ceiling and every reader check stay in place. This reduces the likelihood of a miss, without making
a collision impossible.

### 9.11 Rebuild with the independent list

Take the fresh discovery from §9.7, verify the compiler digests and use normal pack emission with
six workers. This includes the new portable mask minimum. The final build contains 388 / 390 compiler
bodies and 53 / 54 vault bodies, with the same three build failures as §9.7. It uses 9,913,648 bytes
of native text and 6,432,710 bytes on disk. Of 46 subtype tables, 15 use 512 slots and 31 use 4,096.
Both `Const.value` guards now use 512. The two bodies installed in all five repeats of the setup
that had failed ten times.

How can 441 artifacts install 446 times? Join every attached code object to the pack by digest.
One generated `__hash__` matches six code objects across the vault, QBE, opcode info and HIR matching.
Every other digest matches once. Both hook probes accounted for the whole pack with no skips.
The additional vault choices introduced four startup exits in `CachingSymbolTable.__missing__`,
bringing the total to eight. There were eight further exits in the QBE hook probe, zero in stdlib.
Arrivals without a native entry were 1,062,059 and 1,672,394 respectively.

The last four-pass PC sample put 710 / 6,610 (10.74%) in interpreter handlers on QBE, and
1,274 / 7,698 (16.55%) on stdlib. Installed bodies accounted for 45.5% and 30.7%. Of the QBE
handler samples, 293 were in the record builder and the two generated functions, 92 in
`bitset.py`, 55 in `spill.py` and 53 in `stack.py`. The stdlib profile included 54 in
`dis.py`, 41 in amd64 encoding and 31 in generic HIR lowering. Each of those groups deserves
its own timing control before spending more of the pack on it.

Take all six orders of three fresh interpreters, with new temporary read-only caches for the two
preloaded arms. For each batch, divide elapsed time on master or unhooked CPython by elapsed time
on the final patch, then take the median across the six blocks. The plain arm runs the final sources.

| Median paired speedup of the final build | Five QBE cases | 60 stdlib functions |
| --- | ---: | ---: |
| Over master, compile CPU | 1.148× (5 / 6) | 1.059× (6 / 6) |
| Over master, wall including install | 1.134× (6 / 6) | 1.029× (6 / 6) |
| Over unhooked CPython, compile CPU | 3.574× | 3.399× |
| Over unhooked CPython, wall including install | 2.459× | 2.550× |

Median compile CPU in seconds went from 5.502 to 4.727 for QBE and 4.657 to 4.353 for stdlib.
The QBE ratio against plain CPython ranged from 2.731× to 5.900×. The guest sped up partway
through block five, with the plain run still at 17.1 seconds and the preloaded run already down to
2.9. Plain took 9.5 seconds in the next block. Keep both blocks. The 1.148× improvement against
master is close to the 1.147× from alternating individual inputs in §9.9. The 5.900× observation
is a particularly poor estimate of steady-state performance.

The final live CBOR comparison split two wins each. User-ready wall was 9.032 seconds on master
and 9.009 with the new pack, a paired 1.002×. The earlier gain did not repeat. All runs still made
105 requests, reached HIR and stayed at idle after the later checked calls. The measurable benefit
here is compiler throughput. For a process doing relatively little compilation, installing more code
can consume the savings.

The historical **7.84×** is still well out of reach on this VM. Even in the diagnostic that took
interpreter handlers below 5%, the speedup from the additional 20 bodies was 1.111×. For the next
experiment, split the record reader out of the QBE measurement and time the same pass driver on
both machines. With the record cost separated, profile native pass time alongside the local integer,
reference-count and entry helpers. These measurements give no basis for attributing the entire
difference to the CPU or to missed prepack entries.

### 9.12 Checks

- Every timed QBE batch reproduced the same five amd64 machine-code hashes. All 60 stdlib names
  and their order matched. Only `argparse._ActionsContainer._get_positional_kwargs` varied in
  emitted size (3,579 or 3,592 bytes). Size checks alone cannot establish semantic equivalence.
- The portable bundle, vault and compiler test run on the intermediate tree had 441 passes and
  one skip. After the byte-mask change, 197 QBE unit and golden tests passed, including generated
  assembly and machine code for both targets. The focused tests had 40 passes and the separate
  hookless body-global run had nine. These groups overlap.
- An independent set-based coloring check agreed on 69,245 placement decisions across 750 random
  graphs, including 248 failed placements. The four version-mask tests passed after the last change.
  Ruff, flake8 and mypy passed on all 16 changed Python files. The full suite, sanitizers and
  execution on arm64 were outside these runs.
