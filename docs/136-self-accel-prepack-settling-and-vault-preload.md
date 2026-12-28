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
