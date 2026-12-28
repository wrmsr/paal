# 137 - Compiler CPU, the Cold Code Left After the Deopt VM, and QBE Analysis Invalidation

> **Base** `3254947ed88403a1eed54196814b2283080cacc3` · 2026-12-28 · Linux amd64, Xeon Platinum 8573C VM
> **Interpreter** CPython 3.15.3t, GIL disabled · **Status** measurements, compile-only experiments and design notes
> **Previous work** [95](95-self-accel-and-pyperformance-perf.md), [114](114-cold-code-reduction-and-deopt-mini-vm.md),
> [124](124-qbe-and-asm.md), [129](129-user-app-perf-profiling-and-roadmap.md),
> [134](134-pyperformance-profiling-and-roadmap.md) and [136](136-self-accel-prepack-settling-and-vault-preload.md)

---

## 1. Where to start

Why does QBE cost so much more than HIR when HIR seems to do the difficult work? Count how many blocks each
one gets to work on. Across 60 stdlib functions, HIR finished optimizing **543** reachable blocks. At the
first QBE CFG build there were **11,805**. QBE then ran a second set of optimizations, selected instructions,
computed liveness, spilled, allocated registers, reconciled edges and reused stack slots on that graph.

The next change depends on what we want to improve.

1. **Shrink both the graph and the generated code.** Follow one `Release` from HIR through CPY expansion.
   There are two ordinary slow calls before the deopt VM gets involved. Removing one call site per release
   in a layout experiment cut final cold instructions by 14.0% and all text by 5.1%. The foreign-owner
   operation still has to be done. See §5.1 before trying to run the result.
2. **Shrink text without changing allocation.** Save the registers the sites sharing a deopt trampoline
   can actually read. We saved 1.9% of all text with the existing offsets (§5.2).
3. **Reduce compiler work while preserving output.** In half the functions, stack promotion did nothing
   except delete unused allocations. Each paid for another full use-list build. Start with this case and
   the two CFG refreshes in §7. Keep the ordered driver. Give it explicit knowledge of what each pass
   consumes, destroys and maintains (§8). Then stop lowering eligible HIR phis to memory (§9).

These are independent experiments. No change described here has been installed in the compiler. The two
size experiments deliberately change machine code. The analysis experiment requires identical bytes
**and** stack maps. §10 gives commands, an in-tree starting probe and checks for continuing the work.

## 2. Count a compilation once

The phase runs used `f3923165` with the changes from
[136 §9](136-self-accel-prepack-settling-and-vault-preload.md).
The compiler sources match `3254947e`. The timings below exclude pack construction, installation, vault preload,
IL decompression and parsing, compiler warmup and execution of the application.

- **Stdlib** uses [bundle.py](../paal/hir/vault/bundle.py)'s first ten corpus modules, `max_functions=60`,
  `max_bytecode=6144`, the optimizing tier, a fresh empty `RecordedProfile(ProfileStore())` per target and
  `strict_heap=True`. Compile one normal entry with `direct_entries=False`. This isolates the normal lowering
  path. A settled application can also have splicing, specialized sites, frameless and unboxed bodies.
- **Five QBE** uses the five saved IL inputs in §3.2 with `fast=False`, even for `base_parse`. The clock starts
  at `records_to_code`. [bench_qbe](../paal/tools/bench/bench_qbe.py) reads the records before the timer.
  The normal [MIR backend](../paal/mir/backend.py) calls `function_to_code` and
  [`build_qbe_fn`](../paal/mir/render.py) directly, skipping the record builder.
- **Plain** runs with no hook. **Preload** runs the compiler itself with direct entries, the eval-frame hook,
  zero compile workers, thresholds of `10**9`, a fresh read-only cache and `preload_self=True`. Use compiler
  thread mode with `enqueue=False` around the batch. There were 446 loads and zero new compile requests.
  The six-worker baseline amd64 pack used the 390 compiler and 54 vault selections from doc 136 §9.11.
  The builder reported 441 artifacts, 249 low-level stubs, one entry stub and 6,421,529 pack bytes. Selection,
  emission, stub and runtime load counts measure different things.

### 2.1 Warm thread CPU

| Phase | Stdlib plain | Stdlib preload | Five QBE plain | Five QBE preload |
| --- | ---: | ---: | ---: | ---: |
| Decode, lift, HIR passes and verification | 11.8% | 23.0% | — | — |
| HIR lowering | 3.9% | 7.8% | — | — |
| CPY legalization | 5.6% | 7.3% | — | — |
| MIR to QBE construction | 2.7% | 2.9% | — | — |
| QBE passes and driver before emission | 67.6% | 48.8% | 91.0% | 79.4% |
| Target emission and `AsmOut.finish` | 6.6% | 6.5% | 4.5% | 7.0% |
| Remainder, including record construction where applicable | 1.8% | 3.8% | 4.4% | 13.6% |

For stdlib, time the whole [`compile_code`](../paal/hir/runtime/compiling.py) call. Inside `generate`, time
`build_graph`, `lowerer.lower`, `legalize` and `assemble`. Inside the backend, time `build_qbe_fn`,
[`Driver._compile_func_body`](../paal/qbe/driver.py), its call to `T.asmemitfn` and the subsequent
[`AsmOut.finish`](../paal/qbe/asmemit.py). Subtract the target emitter from the driver and add it to finish.
`assemble` is inclusive and must stay out of the sum. The remainder includes setup, teardown, packaging and
any work outside those intervals.

A separate probe timed `Driver.build` less its `_func` callback. Record construction alone was **3.7% plain
and 11.5% preloaded** on the five cases, already included in the last row. Keep the original driver type
for this probe. Subclassing it induced an extra deopt of the compiled driver on every function. Timing a
wrapper around `Builder.feed_all` without subtracting its callback would charge the passes to the reader.

The HIR subtotal is substantial. A separate stdlib preload run measured 7.5% in lifting, 1.4% in decoding,
3.5% in constant folding, 2.8% in escape analysis, 2.3% in refcount optimization and 1.9% in verification.
These are fractions of the entire compilation. Count all invocations of a repeated pass. There were 190
verifications across 60 functions. The optimizing driver verifies the lift and rechecks after passes reporting
a change.

### 2.2 What can be compared

- Use `time.thread_time_ns()`. Divide each phase's sum for a complete batch by that batch's total, then
  average the fractions across batches. This weights functions by CPU within the batch. Discard the first
  batch of each process. Two processes per workload and mode left two plain and four preloaded warm batches.
  Round only at the end. The columns can differ slightly from 100%.
- Time calls from private interpreted copies of the coordinators, keeping the original pass bodies. This
  perturbs dispatch. Use the unmodified driver for speedup claims. Count IR, calls and liveness visits in
  separate runs. The first plain stdlib pass also compiled 85 low-level helpers lazily. Exclude those
  functions from the count of application bodies.
- Warm preloaded stdlib batches varied from 2.38 to 3.92 CPU seconds on the shared VM. The QBE pass share by
  process was much steadier at 48.0% and 49.6%. Treat these as approximate phase fractions. A larger share
  for HIR after preload can follow simply from accelerating QBE more.
- [Doc 134 §1.3](134-pyperformance-profiling-and-roadmap.md) measured 87.9% QBE + asm on a self-compile
  doing the frontend once and both targets (43.2% amd64 and 44.7% arm64). A package self-time profile also
  counts much of the target emitter under `paal.qbe`. Neither number answers the single-target question.
- The historical **7.84×** was 6,972.1 → 889.0 ms on five cases with the passes already at optimizing HIR
  and the compiler idle. Doc 136 §9.11 measured paired CPU ratios of **3.574×** on five and **3.399×** on
  stdlib against unhooked CPython on this guest. Those runs used a preloaded subset. Neither comparison
  measures the remaining cost relative to an equivalent C implementation. No such measurement was made.

## 3. The expanding graph

| Boundary, stdlib | Blocks | Ops or instructions | Cold blocks | Cold instructions |
| --- | ---: | ---: | ---: | ---: |
| `graph.reachable()` after HIR passes | 543 | 4,064 | — | — |
| `lowerer.lower()`, CPY operations still present | 6,320 | 33,926 | — | — |
| [`legalize`](../paal/cpy/pipeline.py) | 11,811 | 50,899 | — | — |
| QBE after first `fill_cfg` | 11,805 | 59,659 | 3,495 | 15,997 |
| Before `live.fill_live` | 11,052 | 47,094 | 3,376 | 17,959 |
| Entering `T.asmemitfn` | 11,424 | 51,416 | 4,031 | 21,738 |

Sum `len(b.ops)`, `len(b.insts)` or `len(b.ins)` at the respective boundaries. Count a phi held in an
instruction list with that list. Exclude separate phi lists and terminators. QBE's first row is after ABI0
and reachability pruning. Call arguments, parameters and cold exits change representation. The **14.7×**
instruction and **21.7×** block ratios describe how much IR later passes see. They say little about the
relative cost of one HIR op and one QBE instruction.

Even before CPY expansion there are 6,320 blocks. [Lowering](../paal/hir/lowering/mirlowering.py) has
already made control flow for guards, calls, exception handling, state synchronization and ownership.
[CPY expansion](../paal/cpy/expand.py) adds the tag, immortal, owner and local-count checks, among others.
QBE then sees another set of optimization opportunities, including alias analysis, load forwarding, global
value numbering (GVN), global code motion (GCM), if-conversion and rematerialization.

### 3.1 Where the backend time went

The following rows are **subsets** of §2.1. `rega` is only one component of allocation.

| % of entire warm batch | Stdlib plain | Stdlib preload | Five plain | Five preload |
| --- | ---: | ---: | ---: | ---: |
| Liveness | 7.5 | 5.0 | 19.1 | 12.3 |
| Spill cost | 0.7 | 0.7 | 0.9 | 2.0 |
| Spill insertion | 7.1 | 5.2 | 12.4 | 9.9 |
| Cold spill sinking | 1.7 | 1.6 | 2.2 | 2.4 |
| Register assignment | 14.1 | 7.9 | 13.9 | 10.5 |
| Stack slot reuse | 1.8 | 1.6 | 5.7 | 4.7 |
| **Sum of those six** | **32.9** | **22.0** | **54.3** | **41.6** |
| GVN + GCM | 11.5 | 8.9 | 10.4 | 11.5 |
| Instruction selection | 6.1 | 5.1 | 6.3 | 6.7 |
| Direct `fill_use` + `count_use` | 5.7 | 2.6 | 6.5 | 4.8 |
| Direct `fill_cfg` | 0.88 | 0.80 | 0.96 | 1.34 |
| Direct `fill_dom` | 0.26 | 0.15 | 0.22 | 0.23 |

Direct means called by the driver. A rebuild inside GVN is charged to GVN. The extra `count_use` inside
GCM is charged to GCM. The assembly row in §2.1 splits into 5.66% target emission and 0.85% finish on
preloaded stdlib, 5.84% and 1.16% on the five.

[Spilling](../paal/qbe/spill.py) walks backward, limits pressure to the available registers and inserts
stores and reloads using loop-weighted costs. [Register assignment](../paal/qbe/rega.py) orders blocks
by coldness, descending loop weight and descending ID, seeds ABI hints, walks instructions backward,
records boundary mappings and reconciles them with parallel moves. [Stack slot reuse](../paal/qbe/stack.py)
has its own liveness and conflict problem. The work depends on more than graph size. A call-heavy block
can have little arithmetic and considerable register traffic.
A single global register interference graph would be a poor mental model.

Split the preloaded stdlib runs at 500 input QBE instructions. For each group, divide its CPU by total
batch CPU. The last four columns divide each phase by **that group's** CPU. Average over the warm batches.

| Input ins / function | Bodies | Input ins | CPU share | QBE passes | Allocation group | Liveness | Emit + finish |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Below 500 | 29 | 6,121 | 11.4% | 40.2% | 16.5% | 2.2% | 8.9% |
| At least 500 | 31 | 53,538 | 88.6% | 49.9% | 22.8% | 5.4% | 6.2% |

Optimizing the larger half matters for throughput here. Small-function latency is a different objective.
Fixed setup and per-function emission costs weigh more heavily there. The threshold is descriptive.

### 3.2 What liveness actually did

[`fill_live`](../paal/qbe/live.py) subtracts the `TMP0` physical-register namespace, rounds the virtual
temporary count up to 32-bit words and chooses dense storage if both `nw <= 96` and `nblk * nw <= 65536`.
The latter bounds each flat dense array at 256 KiB. Large inputs use `SparseBitIntSet`. Both compute
use/kill/gen once, propagate sets backward to a fixed point and do a separate peak-pressure walk. With
`loops_only=True` the last walk only needs loop blocks. Live-in and live-out are still computed everywhere.

| Five saved inputs | QBE input ins | Selected blocks | Selected `len(fn.tmp)` | Sweeps | Preloaded CPU share |
| --- | ---: | ---: | ---: | ---: | ---: |
| `opt_shlex_init` | 4,021 | 753 | 4,267 | 2 | 3.4% |
| `opt_HttpHeaders` | 10,855 | 3,091 | 11,759 | 4 | 15.4% |
| `opt_HttpParser` | 5,937 | 1,467 | 6,304 | 3 | 7.0% |
| `opt_shlex_read_token` | 18,295 | 4,507 | 19,576 | 3 | 26.2% |
| `base_parse` | 41,340 | 6,922 | 43,315 | 4 | 48.0% |

The last column divides each case by the five-case batch. All five used sparse liveness. Across 16,740
selected blocks there were 59,480 visits to `fixpoint_blk`. Only 27,382 got past the successor change
stamps. The numbers of blocks reporting a change on `base_parse` were 6,922, 4,453, 452 and 0, including
the forced first update. Count the final sweep that established convergence.

On stdlib, 55 functions used dense sets and five sparse. 45 converged in two sweeps, 14 in three and one
in four. Of 29,014 visits, 12,379 got past the stamps. These numbers exclude the initial instruction scan
and peak-pressure pass. A worklist could avoid some stamp tests, but it would have to pay for its own
queue, duplicates and traversal order. [Doc 124](124-qbe-and-asm.md) already tried a predecessor
worklist. It reproduced the live sets but took 3.73 s against 3.49 s for arm64. There is no evidence
of runaway convergence on these workloads.

**None of the five saved inputs contains a `ColdMap` record**, terminating or resuming. The 60 current
stdlib bodies have 713 reachable sites. Keep the five for allocator history. Add a second captured corpus
with current CPY lowering, both kinds of coldmap, wide integer and FP values, loop-carried phis, pressure
across returning calls and a range of sizes. Record the producing revision, tier, profile, architecture,
caps, entry kind and counts of cold sites. Preserve a separate direct-MIR run. **Never execute the saved
IL fixtures.** Their call addresses belonged to the capturing process.

### 3.3 How much is Python?

The old C-to-Python port pays per operation and per walk. These measurements establish the amount of work
and show different speedups for different passes. They do not apportion the residual cost between integer
operations, memory traffic, object access, entry helpers and the algorithms themselves.

Two useful controls from [134 §6.1](134-pyperformance-profiling-and-roadmap.md) point in the same direction.

- A Python `int` mask and `set[int]` prototype sped up `base_parse` 2.8× under ceval. Across five self-accelerated
  cases the total went **968.9 → 1,430.5 ms**. Stack reuse got 4.77× slower, `rega` 1.81× and spill 1.24×.
  The existing array and sparse-set loops expose unboxed operations to HIR.
- Filtering the cold spill fixed point and inverting the edge scan kept the representation and cut
  `sink_cold_spills` from 79.5 to 52.8 ms on the same self-acceleration benchmark.

Measure proposed representation changes both ways. Reducing visits at fixed representation is particularly
attractive. Carry counts of blocks, instructions, live set sizes, spill slots and edge moves alongside CPU.
Compare similar sizes and loop structures before inferring a complexity law from one large function.

To separate implementation cost from algorithmic work, freeze a corpus at the **input of the pass**.
For liveness, replay the same selected instructions and successors. Check the live sets and pressure at
every block, count changed words and set entries visited, then compare thread CPU per visit under ceval
and self-acceleration. Vary block count, live range overlap and edge fan-in independently. For allocation
add boundary bindings, hint hits, evictions, copies and parallel move cycles. A change to input shape
can change all of these. If comparing with [the C ancestor](../paal/qbe/README.md), pin `e786f06`,
restrict to compatible IL and separately time equivalent stages. The C driver writing assembly text does
different work from Paal allocating coldmap locations, emitting bytes and relaxing branches.

For scale, [Titzer's 2019 TurboFan/Wasm breakdown, slide 10][tf] put allocation at 20–40%, selection at
10–15%, scheduling at 10–20%, generation at 10–20%, graph building at 10% and optimization at 5%.
[Fallin on Cranelift's regalloc2][cl] reports about a 20% overall compiler speed improvement on changing
allocators. [The TPDE paper, p. 434][tpde] reports instruction selection at 40% of LLVM's x86-64
`-O0` backend and 52% on AArch64. The languages, tiers, pass boundaries and denominators differ. A large
backend fraction alone is weak evidence of a Python-specific problem.

### 3.4 Changing the amount of IR at the source

Override only the result of [`inline_refcounts_for`](../paal/hir/runtime/compiling.py) in the diagnostic
copy of `generate`. The default is `'hot'`, with a cutoff above 300 non-cold blocks where the presence of a
loop selects `'loops'` and its absence selects calls. `'loops'` limits inlining to non-cold loop blocks.
`False` always calls out for the affected operations. Keep the optimizing tier and targets fixed.

| Stdlib, preloaded | Default | Loops only | Out of line |
| --- | ---: | ---: | ---: |
| QBE input blocks | 11,805 | 9,581 | 8,722 |
| QBE input instructions | 59,659 | 55,528 | 53,748 |
| Text bytes | 302,599 | 281,481 | 272,845 |
| Allocation group, ms | 498 | 473 | 421 |
| QBE before emission, ms | 1,085 | 1,049 | 986 |
| Whole compilation, ms | 2,279 | 2,268 | 2,156 |

One untimed or discarded batch per policy, then four interleaved batches each in the same process.
Take medians of batch totals separately for each row. Out of line saved 26.1% of the blocks, 9.9% of the
instructions and 5.4% of total CPU. It changes the number and kind of calls and register constraints, too.
No application execution was timed. Keep the current policy until measuring the generated programs,
particularly tight loops, which pay for each extra call repeatedly.

## 4. Where the cold bytes went

[Doc 114](114-cold-code-reduction-and-deopt-mini-vm.md) removed much of the cost of materializing deopt
state in executable code. Across 18 `real` workloads it cut executable bytes by 32.4% and cold bytes by
47.1%. Including the new deopt tables, the net saving was 6.9%. Some edge moves also moved into their
single-predecessor cold targets. Compare total bytes as well as individual categories across such changes.

Here the 60 amd64 bodies contain **302,599 B** of text. **132,605 B (43.8%)** are cold, 169,994 B hot.
The cold share of final QBE instructions in §3 is **42.3%** (21,738 of 51,416).
`.cold` is a layout hint. A frequently executed block can carry that suffix.

### 4.1 Attribution

1. Capture the Python callers of [`FunctionBuilder.block`](../paal/mir/builder.py) and
   [`Expander.open`](../paal/cpy/expand.py) for cold labels. Reset the label map per function.
   Keep the original attribution when expansion reopens an existing label. Record the caller above
   `count_inline` to distinguish increments and decrements.
2. Join the names to the emitted QBE blocks using the [renderer's](../paal/mir/render.py) `.cold` suffix.
   Tag blocks newly created since selection separately. An edge move inlined into its successor counts
   toward that successor. Origin is where the block was opened, even if a later pass put more work in it.
3. In the [amd64 emitter](../paal/qbe/amd64/asmemit.py) collect each block label in final linked order
   followed by each trampoline label. At [`CodeBuffer.finish`](../paal/asm/buffers.py) take differences
   of `Fragment.label_offsets` **after** branch relaxation. Include the prefix before the first label as
   hot and end the last interval at `len(frag.data)`. Alignment before the next label goes to the preceding
   interval. Require nonnegative intervals and reconcile against `metadata['code_bytes']` for the corpus.
   This counts text only. Measure tables, kept constants, allocated code pages and vault size separately.

| Block origin, grouped | Bytes | Of cold |
| --- | ---: | ---: |
| Release, shared quiet + no-finalizer + VM slow blocks | 37,322 | 28.1% |
| Post-call `CheckBreaker`, all three blocks | 22,485 | 17.0% |
| CPY `count_inline` slow blocks, decrement + increment | 17,438 | 13.2% |
| `StandardExceptionPads._emit_pad` | 12,106 | 9.1% |
| Terminating + resuming coldmap trampolines | 12,028 | 9.1% |
| `DeoptEmitter.emit_framed_leave` | 5,698 | 4.3% |
| Other, including new edge blocks | 25,528 | 19.3% |

Classifying the **same bytes** by final contents gives a useful cross-check. Blocks with an ordinary
`O.call` and no coldmap took 83,853 B (63.2%). Resuming coldmap blocks took 10,389 B and exiting ones
5,698 B. New edge blocks took 5,690 B, other blocks 14,947 B and the separate trampolines 12,028 B.
There were 2,188 ordinary calls in 1,834 cold blocks. Of 713 reachable coldmap sites, 372 terminating
and 331 resuming sites were in cold blocks. The other ten sites were in hot-labelled blocks.

## 5. Two experiments on text size and where to go next

**Compile only.** Warm the 60 targets once with stock lowering, then compile the same ordered list with
each change independently and together. No modified application body was executed. Each experiment was
reproduced in a separate diagnostic run. The code for a replacement shared helper is outside these totals.

| amd64 | Text B | Saved B | Cold QBE ins | Cold blocks | GPR stores in trampolines |
| --- | ---: | ---: | ---: | ---: | ---: |
| Stock | 302,599 | — | 21,738 | 4,031 | 1,440 |
| Fuse release slow calls | 287,199 | 15,400 | 18,684 | 3,382 | 1,440 |
| Save observed registers | 296,884 | 5,715 | 21,738 | 4,031 | 329 |
| Both | 281,511 | 21,088 | 18,684 | 3,382 | 333 |

Together **−6.97% of all text**. The four extra stores in the combined case are real. Changing the
release graph changed allocation and the resulting register masks. Do not add the two savings.

### 5.1 A release that fails the inline close

Read [`emit_close_if_nofin`](../paal/hir/lowering/releases.py), [`_sr_close_fast_branch`](../paal/cpy/expand.py),
[`close_shared_quiet`](../paal/_rt/helpers.cc) and [`ll_close_sr_if_nofin`](../paal/llpy/lib/containers.py)
in that order.

- A tagged or immortal ref is done. For a local owner and a non-last local reference, decrement inline.
  Local count below two goes to `undone`. A foreign owner takes a different block calling
  `rt_close_shared_quiet`. Its CAS only consumes the reference if doing so neither deallocates the object
  nor queues it to the owner. Zero means consumed. One means untouched.
- In this lowering, `undone` already leads to the no-finalizer check. There can be an inline compact
  float path. `ll_close_sr_if_nofin(ref, tstate, tid)` handles additional safe cases. Only a possible
  finalizer needs the frame-visible release path. The three families of blocks took 14,292, 12,720
  and 10,310 B respectively, 328 instances of each.
- **Layout probe only.** Redirect the owner-mismatch edge in the branch form to `undone` and omit
  `e.open(shared, cold=True)` through the final `jnz`. Leave the value-producing `_sr_close_fast` alone.
  This omitted the generic shared-close attempt. The current helper attempts it for selected types.
  The probe is incomplete as a runtime implementation.

Ordinary cold calls fell 2,188 → 1,860 and hot instructions changed 29,678 → 29,711. Direct cold slot
stores fell 1,464 → 1,012 and reloads 2,914 → 2,280. For stores count a store with `arg1` a slot or
a copy **to** a slot. Counting only the former gives 1,430 → 983. For reloads count loads and copies
with `arg0` a slot. These are static operands, excluding folded memory references.

**Implementation candidate.** Preserve the quiet attempt for arbitrary foreign-owned objects in the
common slow helper or a dedicated variant. Do it after the tag and immortal checks, before type-specific
dispatch. Return immediately on consumption. On failure retain the untouched reference, preserve the
existing no-finalizer cases, and leave frame publication and the VM exit to the lowering that owns the
state. Audit the other callers of the helper and both forms of `SrCloseFast`. Avoid retrying a consumed
reference or weakening the atomic operation. Exercise merged counts, weakrefs, deferred refs, callbacks,
last-local references, destructor re-entry and different owner threads. Measure the extra work on a
foreign-owned value even if the common local-owner path looks the same.

### 5.2 Save the union of observed registers

[`_Rega._resolve_coldmap`](../paal/qbe/rega.py) resolves observed operands to physical locations.
[`plan_coldmaps`](../paal/qbe/emit.py) groups reachable sites by return behavior, handler, context
and the two indirection modes. It already combines FP presence. For each group OR `site.live_regs`
across its sites. Independently reconstruct each site's mask by ORing `1 << loc.val` over `LOC_REG`
locations and assert equality. In particular, repeated operands in a map are one bit.

The [amd64 trampoline](../paal/qbe/amd64/asmemit.py) saves registers 1 through 15. For this experiment
keep the frame size, alignment, site ID, register offsets and epilogue fixed. Skip just the stores for
clear bits. [`read_loc`](../paal/_rt/deopt_vm.cc) still reads `reg_save[sval]`. All 713 site masks agreed.
The 51 exit and 45 resume trampolines needed 329 of 1,440 stores. No group in this run required FP saves.

Make sparse saving an explicit contract with the handler. A generic handler can expect the full image.
Check the direct and text emitters together. For [arm64](../paal/qbe/arm64/asmemit.py), price paired
stores versus singleton stores, preserve the register indexing and retain the link register where needed.
Exercise mixed GP/FP, spilled and address-valued locations, stack alignment, indirect vault symbols and
both returning and terminating calls. A single runtime save stub shared across functions remains an
alternative from doc 114 §5. It has different relocation, lifetime and per-call costs.

**Observed values and live-through values differ.** The mask tells the handler where its inputs are.
It cannot tell a returning call which caller registers must survive. The latter is a calling-convention
and allocation question. The mask experiment only changed the emitter and saved no QBE graph work.


### 5.3 Give a few returning calls a cheaper convention

Most cold text in §4.1 lives around ordinary calls. A rarely taken returning helper constrains allocation
on the path into it and on the join back into hot code. An exit has no such join. Start by recording for
each helper the number of call sites, values live across the call by register class, slot traffic in the
predecessor, call block and reconciling edges, and bytes in those blocks. Count executions independently.
A short cold block with a large predecessor spill sequence is a particularly interesting case.

Try a shared wrapper per helper with a private convention modeled on [LLVM's `preserve_mostcc`][cc].
The caller places arguments and receives results normally. The wrapper preserves additional registers
while it makes an ordinary platform call. All sites pay for a smaller clobber set at compile time. Only
calls actually taken pay for the extra saves. Price that trade for the actual helper and both targets.

- Carry a small, explicit convention ID from the MIR call through legalization, QBE construction and ABI
  lowering. Default to the platform convention for every unannotated call and generic IL input. Keep this
  independent of block temperature, whether the callee can run Python and how a coldmap is consumed.
- The target must describe arguments, results, fixed scratch registers, flags, vector registers and the
  link register as appropriate. Account for the instructions that materialize the call address, indirect
  calls through the vault and any linker veneers. Preserve stack alignment and unwindability.
- Audit `argregs`, `retregs`, `rsave` and `nrsave` in [live](../paal/qbe/live.py),
  [spill](../paal/qbe/spill.py) and [rega](../paal/qbe/rega.py). Adjust both pressure accounting and
  physical eviction. Test with a callee that deliberately destroys every register the public ABI permits.
  **Never** change only the allocator's mask. The called code has to implement the promise.
- Compare the full cost including wrapper text, relocations, dynamic spill/reload traffic and call latency.
  Use the direct and textual emitters on both architectures. Reject a convention which makes a common
  refcount case significantly more expensive. Consider this only after removing unnecessary calls.

A smaller allocator experiment is to specialize the processing of a single-predecessor, terminating,
cold block with no outgoing value transfer. Use the incoming locations directly where legal. Check
whether existing spill sinking and edge move placement have already done the work. Keep liveness for
coldmap-only inputs, address-taken slots, simultaneous copies and all joins. Dropping cold successors
from the live equation would let hot definitions overwrite values needed for reconstruction.

### 5.4 Factor the remaining post-call checks and exception pads

[`check_breaker`](../paal/hir/lowering/calls.py#L775) emits **243** copies of each of three cold blocks.
The common case is a relaxed load, comparison with `entry_breaker` and continuation. Frameless entries
and a non-callee state with pending values already take the simple leave-on-mismatch path.

| Framed mismatch block | Bytes | Semantics to preserve |
| --- | ---: | --- |
| `moved` | 5,304 | Mask off eval events. A version change leaves immediately. |
| `pending` | 13,835 | Publish state via `call_out_aside`. Run `ll_check_pending`. Zero raises. |
| `checked` | 3,346 | Close each temporary in `made`. Two leaves for the interpreter. One continues. |

Try describing the residual mismatch operation with a site descriptor and a shared returning stub. Keep
the success comparison inline. First separate the version-only exit from the path that needs publication.
Can that second path reuse a resuming coldmap to do the synchronization, call and cleanup? Retain the
three destinations and the precise bytecode position. On the raising edge the exception machinery owns
cleanup. Closing `made` on that edge as well would change ownership.

[`ll_check_pending`](../paal/llpy/lib/calls.py#L2484) advances QSBR, rechecks events, defers an interrupt
at the `LOAD_SPECIAL`/`CALL` boundary so an interrupted `__enter__` reaches the protected range for
`__exit__`, and checks for interpreter handoff. Test all of this with signals and monitoring enabled.
Keep the backedge periodic check separate (27 blocks, 2,134 B). [Doc 114](114-cold-code-reduction-and-deopt-mini-vm.md)
already pursued a cheap no-Python periodic path.

[`StandardExceptionPads.raised`](../paal/hir/lowering/excpads.py) already interns the following key,
where `depth = len(state.stack) - taken` and `restored` has been restricted to `h.lasti`.

```python
(h.target, h.level, depth, instr.offset if h.lasti and not restored else -1, traceback, restored)
```

There are still 167 emitted pads. Try a shared `ll_enter_exception_handler` with immediate or table
operands for the portions that differ. Keep a local jump to `bb{h.target}`. Follow `_emit_pad` in order.

1. Release array locks and optionally record the traceback. Take the raised exception.
2. Close slots above the handler level. This can run Python. Preserve frame visibility and the held exception.
3. If requested, push tagged `lasti` in code units, either from the restored frame IP or the explicit offset.
4. Steal the exception into the next slot, update the frame SP and jump.

Keep virtual iterator, owned virtual record and drop cleanup in the appropriate predecessor trampolines.
Spliced callees and frameless throws have distinct exits. Count the extra argument setup, descriptors and
possible new spills. The entire 12,106 B is an upper bound even if every pad were eligible.

**Choose by taken counts as well as bytes.** [Doc 129](129-user-app-perf-profiling-and-roadmap.md) found
6.24% mean CPU in the VM and its `eval_val` lambda even with zero deopts. Resuming actions can be frequent.
Collect site hits by action, success/raise/leave outcomes, and CPU in shared helpers on settled applications.
For frequently taken sites consider keeping a short specialized sequence inline. For very cold ones prefer
a compact description. Keep instrumentation out of the final timing run.

## 6. Assembly still does work on a memo hit

The direct [amd64 emitter](../paal/qbe/amd64/asmemit.py) walks physical instructions, emits labels,
handles prologues, epilogues, control transfer and cold trampolines, and constructs memo keys. A register
case can use a packed key. For a slot, constant or address, `_ref_key` must describe what the encoder
will read in this function. Hits append bytes. Misses enter `_emitins`, which can recurse for extra copies.
Only reusable encodings can be recorded. The [buffer](../paal/asm/buffers.py) still has to place labels,
relax local branches, encode their displacements and finish patches. There is no textual assembler
round trip in these numbers.

| Calls or events, warm plain amd64 | Stdlib | Five QBE |
| --- | ---: | ---: |
| Memo probes | 50,703 | 70,073 |
| Hits | 35,555 (70.1%) | 62,147 (88.7%) |
| Misses | 15,148 | 7,926 |
| `_ref_key` | 38,444 | 59,852 |
| `_emitins` including recursion | 16,561 | 8,430 |
| `encode_amd64` | 20,210 | 8,221 |
| Local branch encodes | 10,749 | 13,843 |
| Branch relaxation checks | 16,253 | 25,940 |
| Misses matching earlier target's flavor, key and bytes | 10,875 | 1,661 |

Of 20,210 raw encoder calls, 15,598 came from instruction emission, 2,253 from cold trampolines, 1,248
from the function emitter, 772 from epilogues and 339 from finish. Local branch encoding has its own
path. Counting only the raw encoder misses that work. The last table row used a shadow history which
never supplied bytes. For stdlib **71.8% of misses** had already been seen with the same encoding.

If optimizing without extending the lifetime of any memo, separate key formation, byte appends and
layout first. Use [asmbench](../x/asmbench.py) on identical selected functions and its branch cascade
control. The existing buffer recomputes the affected suffix after branch growth and already has a
fixed-width path. For amd64, measure misses by operand shape and repeated slot displacements. Any
shortcut still has to respect the frame base, displacement width and instruction flavor. Keep relocatable
symbols out of raw-byte reuse. The absolute upper bound for eliminating finish in §2.1's stdlib preload
is 0.85% of compilation.

### 6.1 How much did cross-function reuse buy?

[`ins_memo`](../paal/qbe/asmemit.py) lives on a QBE context, with a per-flavor `INS_MEMO_MAX = 1 << 15`
clear threshold. All 60 contexts started empty. Run the preloaded backend twice per input from identical
MIR or IL records with fresh backend state each time. Give one arm only the flavor-indexed memo from the
preceding functions in the same single-threaded batch. Clear between batches and alternate order. Retain
the normal capacity rule. Compare machine bytes and `stackmaps_out` on each pair.

| Input | Pairs equal | Median reduction in emission + finish | Batch range |
| --- | ---: | ---: | ---: |
| Stdlib, 8 batches | 480/480 | 29.34% | 14.44–32.56% |
| Five QBE, 6 batches | 30/30 | 27.52% | 1.22–41.32% |

At 6.51% of preloaded stdlib CPU that projects to **1.91% of total compilation**. This experiment
doubled backend work in the harness. It provides no end-to-end timing for a production implementation.

Cache ownership is a separate work item. An explicitly injected, batch-owned memo gives a useful lifetime
to test. Keep thread ownership, flavor and CPU capabilities explicit. Audit retention of keys, objects
with addresses, symbols and relocation state. Measure retained pages after many short batches and worker
teardown. [Doc 127](127-twenty-hour-stress-testing-session.md) describes a persistent scratch allocation
pinning a 32 MiB mimalloc segment. This motivates the clean-thread check even for bounded dictionaries.
It does not identify this memo as the previous culprit.


## 7. Repeated work in the driver

Read [`Driver._compile_func_body`](../paal/qbe/driver.py#L120) with [cfg.py](../paal/qbe/cfg.py),
[ssa.py](../paal/qbe/ssa.py) and [mem.py](../paal/qbe/mem.py) open. The driver already contains a
substantial amount of manual invalidation. Promotion, SSA construction, forwarding and coalescing
conditionally refresh uses. The coalescer is gated on a remaining entry allocation or debugging. Alias
information is rebuilt for it only if forwarding changed the IR. Later the driver requests just counts
for branch transforms and amd64 selection. Preserve those distinctions.

### 7.1 CFG rebuilds

Wrap both `cfg.fill_cfg` and the binding imported by `gvn`. Immediately before and after each call compare
`fn.nblk`, the linked sequence of block identities and ordered successor identities, RPO identities,
linked blocks' integer IDs, ordered predecessor identities and each phi's owning block, destination,
ordered incoming blocks and arguments. Compare identities within one compilation. Do this away from timers.

| Location of `fill_cfg` | Stdlib unchanged / calls | Five unchanged / calls |
| --- | ---: | ---: |
| Initial, after ABI0 | 0/60 | 0/5 |
| Inside `gvn` | 40/60 | 1/5 |
| Inside `simpl_cfg` | 0/60 | 0/5 |
| After `ifconvert` | 58/60 | 5/5 |
| After ABI1 + `simpl.simpl` | 60/60 | 5/5 |
| After branch splitting or threading | — | 0/4 |
| After instruction selection | 60/60 | 5/5 |
| After `rega` | 13/60 | 0/5 |
| After `simpl_jmp` | 0/60 | 0/5 |
| **Total** | **231/480** | **16/44** |

This measures what **the rebuild itself** changed. A pass can edit edges and repair the metadata itself.
Conversely, unchanged edges do not guarantee identical ordering. In a separate comparison between
successive completed rebuilds, 43 stdlib functions retained the same linked topology across GVN and only
40 retained the same RPO. [`_porec`](../paal/qbe/cfg.py#L148) visits the shallower loop first.
`fill_loop` changes weights in GVN and GCM. Recomputing RPO can therefore change IDs, traversal,
tie-breaking and output even when `ifconvert` returns false.

The two uniform rows after ABI1 + simplification and after selection are 120/480 stdlib calls, a third
of the 360 directly timed calls. Direct CFG time was only **0.80%** of warm preloaded stdlib CPU, and
these walks differ in cost. This is a tractable way to test preservation contracts. It is a small budget
for a framework. The 120 internal calls are in other timings.

### 7.2 Def-use work

| Pass reporting a change | Stdlib changed / invoked | Five changed / invoked |
| --- | ---: | ---: |
| `mem.promote` | 53/60 | 5/5 |
| `ssa.ssa` | 23/60 | 5/5 |
| `load.load_opt` | 23/60 | 5/5 |
| `mem.coalesce` | 0/15 | 0/4 |
| `gcm.gcm` | 60/60 | 5/5 |
| `ifopt.ifconvert` | 2/60 | 0/5 |

For stdlib the driver made **219** full `fill_use` calls. These were 60 initial, 53 after promotion,
23 after SSA, 23 after load forwarding and 60 after CFG simplification. Each includes a count and a
scatter. Another 60 counts occurred inside [GCM](../paal/qbe/gcm.py#L794) after sinking and before
dead code elimination, plus 60 before selection. The GCM count can already be stale after DCE/scheduling.

| Sweep | Calls | Sum of linked instruction list lengths at entry |
| --- | ---: | ---: |
| `_count_use_ins_all` | 339 | 390,305 |
| `_scatter_use_ins_all` | 219 | 265,617 |
| **Total** | **558** | **655,922** |

These are visits to instruction list entries, including nops. They omit temp-array initialization, phis,
terminators and multiple operands within an instruction. Hook `gcm.count_use` as well as `ssa.count_use`
to see all of them. Counting only driver calls understates this work.

### 7.3 A narrow repair and a differential experiment

`promote` takes a single-definition entry allocation with compatible direct loads/stores, nops the
allocation and rewrites uses into copies, casts or extensions. A store becomes a new definition. A load
can become a use of that definition. The usual rebuild is justified. There is a degenerate case.

In **30 of 60** functions every allocation actually removed had zero uses beforehand. For those alone
the next rebuild scanned 16,376 instructions twice, **32,752 / 655,922 = 5.0%** of these visits. It
accounts for only a fraction of §3.1's use time. Check the following conditions for a local repair.

1. Record the operands and destination **before** `nopify`. Require a constant size, no virtual argument
   use, one definition, no phi, zero uses including coldmap uses and no change to other instructions.
   `%unused =l alloc8 %dynamic` is a counterexample to checking just the destination. Removing that
   instruction removes a use of `%dynamic`.
2. Keep the nop in place. Preserve instruction indices and the empty slice of use storage. After promotion
   check `ndef == nuse == 0`, `def_ is i` and no phi. Clear `def_`, set `bid = -1`, `cls = 0` and
   `width = WFULL`. Preserve use facts only if every change qualifies. Otherwise rebuild normally.
3. Report **changed IR** separately from **uses preserved**. A pass can change instructions while keeping
   use information accurate. Report neither an alias guarantee nor a general SSA guarantee from this test.

A private driver copy skipped both uniform CFG rows unconditionally **on these inputs**. For dead-only
promotion it repaired the destination as above and returned false to suppress the caller's refresh. The
diagnostic used the observed allocation shapes. It did not implement all the general guards in §7.3 or §8.
Build independent backends for unmodified and experimental arms from the same MIR or IL. Set `cpu_caps=0`.
Require equal machine bytes and equal `stackmaps_out`, including every location.

| Input | amd64 matches | arm64 matches | Stack map entries per target |
| --- | ---: | ---: | ---: |
| Stdlib | 60/60 | 60/60 | 713 |
| Five QBE | 5/5 | 5/5 | 0 |

**130/130 matched.** arm64 was cross-compiled on amd64 from the same host-produced inputs. This covers
neither native arm64 lowering nor execution. The five have empty maps. No speedup is inferred from
these comparisons. Generic QBE, other targets and ABIs, varargs, debug and fast paths need separate tests.

## 8. How much of a pass manager?

Keep the straight-line program. Add one small, explicitly owned object per `Fn` for the analyses that
have multiple consumers. Use [LLVM's preserved analyses][llvm] as a model for the contract and
[Cranelift's function context][cranelift] for the lifetime. A general pass registry, dynamic scheduling,
a persistent graph of Python objects or incremental dominator maintenance would need a separate case.

### 8.1 What actually becomes stale

| Facts | Dependency or invalidation |
| --- | --- |
| Reachability, linked blocks, predecessor lists | Entry, edges, splits, deletion, predecessor order |
| RPO and block IDs | Reachability, ordered successors **and traversal weights** |
| Phi incoming edges | Predecessor identity, splitting, redirecting and pruning |
| Dominators, frontiers, depths, `dom_spans` | CFG, and IDs for arrays indexed by block number |
| Counts and definitions | Temp namespace, operands, result class/width, `bid`, phi classes, `iid` |
| Flat use lists | Counts plus objects and packed use tags, including block IDs and use order |
| Alias and memory facts | Address provenance, escaping slots, memory operations and relevant CFG edits |
| Loop weights | Current CFG and reverse postorder used for backedges |
| Liveness and peak pressure | Selected operands, phi edges, classes, ABI masks, cold sites and loop scope |
| Allocation and physical maps | Spill edits, fixed registers, live boundaries, edge moves and slot renumbering |

- `fill_cfg` is a transform. It prunes the linked list, fills RPO and predecessors and calls `fix_phis`.
  It can delete uses. A graph edit must repair new incoming values before consumers run. Filtering stale
  phi inputs cannot synthesize a value for a new edge. Begin with a single CFG validity bit. Keep a
  separate reason for invalidation when traversal order alone might change.
- `count_use` resets `use_len` and `use_off`, assigns `iid`, records definitions, classes, widths and
  counts, and returns `has_phi`. It **destroys access to the old lists**. `scatter_use` needs the
  exact same IR and numbering. It writes `use_tag` and `use_obj`. Replacing an instruction with an
  equivalent new object can preserve counts while leaving use lists pointing at a discarded instruction.
- [`ColdSite.vals`](../paal/qbe/types.py#L756) are extra uses behind `O.coldmap`. Count them, jump
  operands and phi uses on predecessor edges. A generic two-operand walk will miss them. Invalidate
  counts when only the side table changes.
- Treat the SSA, selected and allocated representations as separate phases. `spill` repurposes block
  sets. An old live-in set cannot be recovered from a valid-looking field after that transition. Do not
  automatically rerun an SSA analysis on allocated code. Keep late slot liveness and interference local
  to [stack.py](../paal/qbe/stack.py).

### 8.2 A first implementation

Keep direct calls and existing abort boundaries. Use plain integer effects at pass boundaries, a few
slots on the per-function owner, and typed methods. Avoid a callback or dictionary lookup per instruction.
As a starting subset, the following pseudocode deliberately invalidates more than strictly necessary.

```python
CFG, DOM, COUNTS, LISTS = 1, 2, 4, 8

class Analyses:
    __slots__ = ('fn', 'valid', 'has_phi')

    def __init__(self, fn):
        self.fn = fn
        self.valid = 0
        self.has_phi = False

    def invalidate_cfg(self):
        self.valid = 0

    def invalidate_uses(self):
        self.valid &= ~(COUNTS | LISTS)

    def ensure_cfg(self):
        if not self.valid & CFG:
            cfg.fill_cfg(self.fn)
            self.valid = CFG

    def ensure_dom(self):
        self.ensure_cfg()
        if not self.valid & DOM:
            cfg.fill_dom(self.fn)
            self.valid |= DOM

    def ensure_counts(self):
        self.ensure_cfg()
        if not self.valid & COUNTS:
            self.has_phi = ssa.count_use(self.fn)
            self.valid = (self.valid & ~LISTS) | COUNTS
        return self.has_phi

    def ensure_use_lists(self):
        has_phi = self.ensure_counts()
        if not self.valid & LISTS:
            ssa.scatter_use(self.fn, has_phi)
            self.valid |= LISTS
```

This sketch covers only the four facts shown and only where rebuilding is legal. Migrate one consumer
at a time. Move internal refreshes under the same ownership or explicitly report their postconditions.
An unclassified pass invalidates everything in its phase. Record requested, reused, rebuilt, invalidated
and locally repaired counts with the pass and reason in a debug mode. Keep this bookkeeping off by default.


### 8.3 Pass boundaries worth encoding first

1. **Pre-SSA.** Begin with §7.3. Have promotion distinguish unchanged, changed with full use information
   repaired, and changed requiring a rebuild. Expose the set of rewritten destinations only if a
   downstream consumer can use it (§9). Ask SSA for its actual postconditions, including dominators.
   Verify `ssacheck` still runs in the untrusted route.
2. **GVN through GCM.** Keep [GVN](../paal/qbe/gvn.py), `simpl_cfg`, use and dominator repair, and
   [GCM](../paal/qbe/gcm.py) as one ordered region. GVN can choose a pure definition in a sibling that
   does not dominate the use. GCM moves it to a legal dominator. GVN uses the original dominator tree
   while folding edges, then rebuilds the CFG and can rescue definitions from pruned blocks. Preserve
   the delay before `free_dead`. Do not expose arbitrary SSA consumers or insert a verifier in the gap.
   Even `fast=True` keeps this region and compare canonicalization for amd64. It skips alias analysis,
   load forwarding, coalescing and if-conversion.
3. **Before selection.** Have ABI1 and `simpl.simpl` explicitly flag edge or block changes. Cover
   [SysV `_selvaarg`](../paal/qbe/amd64/sysv.py#L637) and
   [arm64 `_arm64_selvaarg`](../paal/qbe/arm64/abi.py#L646), which can introduce control flow. Preserve
   CFG only if both stages warrant it and the traversal inputs are current. Keep counts separate from
   full lists. Splitting compares and threading phi branches can require new CFG and counts. Non-amd64
   currently scatters after these edits. Check `fast` separately, since its previous refresh differs.
4. **After selection.** Report edge changes at the mutation. For example,
   [amd64 `_seljmp`](../paal/qbe/amd64/isel.py#L1309) turns `s1 is s2` into a single successor.
   Selection usually replaces many instructions even when it preserves edges. Drop SSA facts. Keep
   `fill_loop` before pressure calculation and leave spill, allocation and both late CFG rebuilds alone
   in the first version. Parallel move blocks and `simpl_jmp` routinely change the graph.

In a checking build, snapshot claimed facts, force the old rebuild at the original legal boundary and
compare. First compare exact RPO, predecessor and phi order, use tags and referenced objects, definitions,
widths and instruction indices. A rebuild can mutate the input or hide an invalid preservation decision.
Also run two independent compilations from the same input, one with no shortcuts. Compare stage dumps,
bytes, target patches and maps. Exercise an abort at each boundary with GC disabled. Release the analysis
owner and all its references on success, error and cancellation. Keep it out of reusable context state.

## 9. Preserve more information across MIR → QBE

### 9.1 Stop creating slots nobody uses

Intercept [`FunctionBuilder.alloc8`](../paal/mir/builder.py) while lowering. Record the caller by
(function name, MIR temp name), reset per target and join to the QBE temp at `mem.promote`. Assert a
single matching definition. Record `nuse` **before** and whether the instruction became a nop **after**.
Every entry allocation in the 60 normal bodies was accounted for. Line numbers refer to the base revision.

| Allocation site | Entry allocs | Removed by promotion | Already unused |
| --- | ---: | ---: | ---: |
| [mirstate.py, phi homes](../paal/hir/lowering/mirstate.py#L719) | 41 | 41 | 0 |
| [Default home](../paal/hir/lowering/mirstate.py#L768) | 49 | 49 | 48 |
| [Word default home](../paal/hir/lowering/mirstate.py#L771) | 2 | 2 | 0 |
| [Scratch](../paal/hir/lowering/mirstate.py#L791) | 53 | 42 | 42 |
| [Callee home](../paal/hir/lowering/mirstate.py#L824) | 5 | 1 | 1 |
| [Resumed home](../paal/hir/lowering/mirstate.py#L825) | 5 | 5 | 0 |
| [mirlowering.py, trip counter](../paal/hir/lowering/mirlowering.py#L1087) | 15 | 15 | 0 |
| [Send home](../paal/hir/lowering/mirlowering.py#L1094) | 1 | 0 | 0 |
| **Total** | **171** | **155** | **91** |

Of the 53 functions changed by promotion, 30 only lost dead allocations. Another four only lost dead
allocations and phi homes. Removing all such inputs would change the population that benefits from
§7.3. Recount after each change. Do not add projected savings from the two approaches.

The first candidate is the default home, then scratch. Today broad tests such as `MEETS` and maximum
scratch requirements reserve space before the lowering rules choose a path. Keep computing an upper bound,
but reserve a symbolic handle and emit its allocation only on demand. Queue requested allocations for
a deterministic entry prologue, in original declaration order. A plain lazy `b.alloc8` at first use can
put a slot inside a loop or on only one side of a branch. Alternatively prune unused *constant-size*
entry allocs once during MIR construction using known requests. Include references from address arithmetic,
call arguments, cold state, deferred pads and inlined callees. An allocated but never read slot can still
have an observable address or initializing store.

### 9.2 Avoid losing SSA at a join

Follow one HIR phi through these locations.

1. [`alloc_viter_and_phi_homes`](../paal/hir/lowering/mirstate.py#L714) allocates eight bytes per phi.
2. [`emit_jump`](../paal/hir/lowering/mirlowering.py#L607) finds the HIR predecessor index and stores the
   corresponding incoming value. [Block entry](../paal/hir/lowering/mirlowering.py#L816) reloads the home.
3. QBE promotes every one of these 41 homes. The stores turn into repeated definitions, the loads into
   copies or conversions. SSA construction must now recover the joins where needed.

The machinery to carry an explicit [MIR `Phi`](../paal/mir/nodes.py#L339) already exists in both the
[IL renderer](../paal/mir/render.py#L276) and [direct constructor](../paal/mir/render.py#L673).
Try it for simple same-representation joins. Allocate the destination temp before lowering the block,
record incoming (actual terminating MIR label, value) pairs as edges are emitted and finalize the leading
phi list when all backedges are known. Preserve simultaneous assignment, including swaps on loop backedges.
A HIR predecessor can finish in a different MIR block after a guard, call or ownership branch.

- Check predecessor completeness and uniqueness after every edge split. Audit the existing
  [expansion fixup](../paal/cpy/expand.py#L541) and [frame sinking](../paal/cpy/framesink.py#L53).
  Cover a split critical edge, a predecessor feeding two joins, duplicate targets, unreachable inputs
  and a phi used only by a coldmap. Keep the home path for address-taking or joins with no exact mapping.
- Keep the representation and ownership semantics of the old stores and loads. A phi transfers a value,
  with no extra close or increment. Check narrow integers, floating point, stackrefs, pending/dropped
  references, handlers, resume dispatch and materialization paths before widening eligibility.
- Compare phis **after** optimization as well as before. Measure the number of new copies, candidate
  temps for SSA repair, use rebuilds, spill pressure, split edges and emitted parallel moves. Changing
  numbering can change allocation. Treat direct phis as an IR transformation with semantic tests.

### 9.3 How much SSA can the producer promise?

[`mir.backend._context`](../paal/mir/backend.py#L225) already sets `ssa_input=True`. `trusted_ir` separately
controls checking. [`_phiins`](../paal/qbe/ssa.py#L515) already skips many trivial definitions and, under
`ssa_input`, checks dominance for single definitions with non-phi uses. It uses per-temp liveness up to
128 candidates and whole-function `fill_live` above that. Measure candidate counts before adding metadata.

A useful contract would say which temporaries can require SSA repair at this point. A producer proving
single assignment and dominance on the **final** CFG can start with an empty candidate set. ABI lowering
and promotion must add every rewritten temp or revoke the proof. Unknown is distinct from empty. Fall
back to the existing scan for generic inputs, ambiguous predecessors, escaping homes or untracked edits.
Require dominance on the incoming edge for phi arguments and correct ordering within a block. Check
coldmap-only uses too. An SSA promise cannot by itself eliminate CFG construction, dominators needed by
GVN, or SSA repair following slot promotion.

## 10. Reproducing and continuing the work

### 10.1 Start from the repository alone

Use a checkout at the base above with the matching free-threaded CPython, dependencies and extension.
`make build` creates the venv if needed and builds the extension in place. Run from the repository root.
First get a quick backend control with [bench_qbe](../paal/tools/bench/bench_qbe.py).

```bash
PYTHONHASHSEED=0 ./python -m paal.tools.bench.bench_qbe --one-process --arch amd64 --repeat 3 \
    opt_shlex_init opt_HttpHeaders opt_HttpParser opt_shlex_read_token base_parse
```

This selects files by substring, reads records before timing and reports the best of three per input.
Check that exactly five cases appear. It does not enable self-acceleration or reproduce §2.1's timing
method. For a stock stdlib structural baseline, this process-local probe needs no saved inputs or pack.

```bash
PYTHONHASHSEED=0 ./python - <<'PY'
import sys
from collections import Counter

from paal.hir.vault import bundle as b
from paal.qbe import cfg, gvn, mem
from paal.qbe.ops import O, OALLOC, OALLOC1
from paal.qbe.types import ref_val

assert not sys._is_gil_enabled()
sys.setrecursionlimit(100000)
targets = b._collect_corpus_codes(b.DEFAULT_CORPUS_MODULES[:10], max_functions=60, max_bytecode=6144)
assert len(targets) == 60
b.warm_compiler(direct_entries=False)
stats = Counter()
fill, promote = cfg.fill_cfg, mem.promote

def count_cfg(fn):
    if fn.name.startswith('jit_hir_'):
        stats['cfg'] += 1
    return fill(fn)

def count_promote(ctx, fn):
    if not fn.name.startswith('jit_hir_'):
        return promote(ctx, fn)
    slots = [(i, fn.tmp[ref_val(i.to)].nuse) for i in fn.start.ins if OALLOC <= i.op <= OALLOC1]
    changed = promote(ctx, fn)
    removed = [u for i, u in slots if i.op == O.nop]
    stats['functions'] += 1
    stats['allocs'] += len(slots)
    stats['promoted'] += len(removed)
    stats['unused'] += sum(u == 0 for _, u in slots)
    stats['dead_only'] += int(changed and not any(removed))
    return changed

cfg.fill_cfg = gvn.fill_cfg = count_cfg
mem.promote = count_promote
for code, dicts in targets:
    inputs = b.Inputs(tier=b._DEFAULT_OPT_TIER, profile=b.RecordedProfile(b.ProfileStore()), dicts=dicts)
    obj = b.compile_code(code, inputs, direct_entries=False, strict_heap=True)
    stats['text'] += obj.metadata['code_bytes']
    del obj
print(stats)
PY
```

On this checkout the probe printed 60 functions, 480 CFG calls, 171 allocations, 155 promoted, 91 unused,
30 dead-only functions and 302,599 text bytes. The `jit_hir_` filter excludes lazy low-level helpers.
In separate runs `argparse._ActionsContainer._get_positional_kwargs` varied between 3,579 and 3,592 B.
Compare ordered names and isolate the varying function before diagnosing a total-size discrepancy.


### 10.2 Optional probes and raw observations

The companion `paal-137-probes.zip` is separate from the repository. It contains the input manifest,
phase samples, historical pack selection, diagnostic scripts and checks. §10.1 needs none of it. The
scripts use private APIs, inspect source and instrument copies in memory. Use the pinned revision and
a fresh process per probe. The timing harness uses Linux CPU affinity. Pick available CPUs locally.

```bash
# Run from a built Linux amd64 source tree. Set d to the extracted directory.
d=/absolute/path/to/paal-137-probes
export PYTHONHASHSEED=0
out=$(mktemp -d)
./python -B "$d/analysis/probe.py" > "$out/alloc.json"
./python -B "$d/cold/bytesprobe.py" stdlib plain counts 1 > "$out/bytes.json"
python3 "$d/cold/summarize.py" "$out/bytes.json"
./python -B "$d/cold/repro.py" > "$out/shapes.json"
for s in stdlib qbe; do
    ./python -B "$d/cold/proto.py" "$s" plain passes 1 > "$out/check-$s.json"
done
```

Read the counters from stderr for the paired experiment. The JSON contains the baseline outputs and
instrumentation from both arms. Never use the timing fields from a paired correctness run as a speedup.
For §2, work on a disposable copy of `study` since its scripts write beside themselves.

```bash
cp -R "$d/study" "$out/study"
p="$out/study"
taskset -c 0-5 ./python -B "$p/build.py" > "$p/build.log"
export BUNDLED_DIR="$p/build/11"
bash "$p/run.sh" stdlib 1
bash "$p/run.sh" qbe 3
```

Follow `study/README.md` for the remaining counters, RC variants, memo trials and summary. Regenerate
all referenced runs before summarizing a new configuration. The builder uses the saved selection and
checks digests. If sources change, do a fresh discovery and pack build, e.g. with the following command.

```bash
./python -m paal.hir.vault bundle --workers 6 --cpu-caps baseline --out-dir "$out/fresh"
```

Point `BUNDLED_DIR` at the directory containing the new manifest. A different selection, compiler epoch
or preloaded fraction is a new treatment. Record those as well as deopts, compile requests and target
hashes. The phase probe saw `_is_wide_con` and `share_wide_consts` deopts on the five-case preload,
also present in stock controls. When changing the compiler, measure both the old and new versions with
their own compatible bundles. A new optimization can change how well the compiler itself gets compiled.

### 10.3 Suggested implementation order and gates

1. Fuse the two returning release slow paths (§5.1). First add tests for ownership and a counter for
   foreign-owner outcomes. Compare static site/slot counts, compiler CPU and generated workload CPU.
2. Try the union mask (§5.2) independently. Verify actual register reads with a poisoned unsaved area
   in a checking build. Include mixed FP and GP, stack addresses, spills and shared trampolines.
3. Request default and scratch homes lazily (§9.1). Recount §7.3. Implement local use repair only if
   enough cases remain. Introduce the two CFG preservation contracts, checking against forced rebuilds.
4. Try direct phis (§9.2) on a small subset. Keep the old lowering switchable for differential tests.
   Defer wider SSA promises until the remaining repair candidates and dominance scans are measured.
5. Use the new taken counts to select one helper for a private convention, then evaluate compact breaker
   and handler actions. Measure each separately before combining. Charge shared code and metadata once.

For follow-up compiler changes, start with the following checks. These are proposed gates. The experiments
in this note did not run modified application code through this suite.

```bash
./python -m pytest -q paal/hir/tests/test_refcounts.py paal/hir/tests/test_pending.py \
    paal/hir/tests/test_deopt_vm.py --hir-refs 8
./python -m pytest -q paal/cpy/tests paal/mir/tests/test_coldmap.py paal/qbe/tests
./python -m pytest -q paal/hir/tests/test_lifetime.py paal/tests/test_clean.py paal/hir/vault/tests
make check
```

- For releases start with `test_close_unique_if_nofin_soundness_and_frame_visibility`,
  `test_s4_close_unique_if_nofin_extensions_and_aliasing_soundness` and
  `test_m6_gc_untracking_freelists_and_fast_dealloc`. Add a cross-thread owner test which forces each
  CAS outcome and verifies destructor visibility. Run the free-threaded stress and sanitizer builds.
- For maps cover `test_mir_coldmap_routes_byte_identical`, `test_native_coldexit_and_coldcall_execution`,
  `test_native_many_spilled_ints_and_floats_in_loop` and `test_native_exec_coldexit_alloc8_slot_addr`.
  Check cold and warm vault round trips, including indirect helper addresses and loaded stubs.
- For analysis-only work insist on exact output including maps, the QBE golden stages and assembly,
  randomized differential IL and lifetime checks. Add varargs, duplicate successor and traversal-weight
  regressions. Cover fast/full, trusted/checked, native amd64 and arm64, and the generic target tests.
- For layout changes record hot and cold text, map and descriptor bytes, shared stubs, code pages, pack
  size, peak memory, compile thread CPU, wall to first result and CPU to idle. Pair warmed runs in both
  orders. Test stdlib, the five, current captured functions, `real` and pyperformance. Where supported,
  `./python x/hirfoot.py http_ping direct` gives dynamic instructions, touched lines and pages for one
  settled request. Include workloads dominated by short call-heavy code and by tight loops.

The main distinction throughout is **when** a saving occurs. Removing a cold branch in lowering can
save work in every subsequent pass. Removing a register store in the emitter buys text and possibly
runtime. Proving an analysis still valid saves compilation without changing the program. Use a separate
control for each of those claims.

[tf]: https://pliss2019.github.io/ben_titzer_webassembly_slides.pdf#page=10
[cl]: https://cfallin.org/blog/2022/06/09/cranelift-regalloc2/
[tpde]: https://aengelke.net/pubs/2602-cgo1.pdf#page=8
[cc]: https://llvm.org/docs/LangRef.html#calling-conventions
[llvm]: https://llvm.org/docs/NewPassManager.html#implementing-analysis-invalidation
[cranelift]: https://docs.rs/cranelift-codegen/latest/cranelift_codegen/struct.Context.html
