# 67. QBE code quality

*2026-11-13. An assessment of the code paal asks pyqbe to generate, followed by work on rematerialization, spill-slot
reuse, comparison placement and spill priorities. Measurements use CPython 3.14.10t, with the GIL disabled, on Linux
amd64. ARM64 figures below are cross-compilation measurements, not execution measurements.*

## What was measured

The initial investigation changed no repository files. Temporary probes captured the HTTP workload in
`paal/tools/bench_real.py`, waited for its optimizing tiers to settle, and saved the IL and machine code. The capture
contained 280 current compiled functions, 265 optimized, totaling 3,385,504 bytes of native code. That excludes retired
versions, allocator padding and compiler metadata.

The main example is `HttpParser.parse_message`, from omcore's `http/parsing.py:437`: 156 Python bytecode instructions,
8,317 lines of emitted IL and 42,867 bytes of native code. `HttpHeaders.unpack`, `http/headers.py:61`, is larger in
native code: 95,282 bytes. The measurements in this section refer to those captured versions; later frontend or
feedback changes can produce different functions with the same names.

The original parser compile has 1,382 blocks and 4,885 instructions after selection. After register allocation it
has 7,695 instructions, including 93 swaps. The allocator records 1,978 inserted moves and 409 additional edge
blocks, some subsequently eliminated by CFG simplification. Those are QBE instructions and statistics, not counts
of machine instructions actually executed.

Static counts overstate the ordinary path's cost: 44% of the final instructions and 78% of call sites are in blocks
marked cold. Post-allocation instrumentation counted actual block executions without introducing new virtual
registers or changing allocation. Its native counter sequences preserve flags and their scratch register. Timing
measurements use the uninstrumented code, separately.

## Call boundaries and long-lived addresses

QBE separates spilling from physical register assignment. Its spiller uses whole-function, loop-weighted counts of
uses and definitions, with successor preferences at some boundaries. It does not price recomputation or use density
within a lifetime. About 86% of evicted-value occurrences in the parser came from the call-boundary path in `_dopm`.

SysV amd64 has five callee-saved general registers available here: RBX and R12-R15. RBP and RSP are reserved. Four
entry values remain live across hundreds of static call sites, though some are already spilled; the fifth input,
`cs`, is unused after entry in this particular function. Python objects and derived addresses compete with that
persistent state. The measured ordinary parse executes about 36 emitted calls.

One shared `frame + 216` value is live across 243 static call sites, used 69 times, and spilled. Other frame addresses
have similar lifetimes. Recomputing a base plus a small constant is cheap, and keeping the base is often sufficient.
The producer frequently computes these expressions near their uses already: QBE's value numbering and global code
motion turn them into shared, long-lived values. Frontend instruction order alone therefore cannot fix the issue.

## Address rematerialization experiment

A temporary pass ran after global scheduling and ABI lowering, before instruction selection. It rebuilt selected
frame, thread-state and bytecode addresses near their uses, sharing within a block until a call. It preserved ABI
parallel-copy groups and retained original definitions still used by phis, terminators or memory operands.

Running before selection matters. Inserting ordinary integer adds afterward can corrupt implicit machine flags,
even though the explicit SSA operands appear valid. An early prototype exposed this design hazard; the measurements
below use the pre-selection version.

| HttpParser.parse_message | Original | Rematerialization |
|---|---:|---:|
| native code bytes | 42,867 | 40,336 |
| QBE stack-slot bytes | 1,432 | 968 |
| actual direct spill reads per parse | 205 | 59 |
| direct spill writes per parse | 110 | 64 |
| swaps per parse | 20 | 7.7 |
| median parser time | 17.03 us | 17.00 us |

The stack-slot areas include 168 bytes of explicit scratch allocations. They exclude frame alignment and saved
registers. Direct spill reads exclude `addr` operands, which form addresses rather than load memory. Frame-local
loads/stores, refcount accesses and indirect scratch-array accesses are separate traffic.

Sixteen rounds alternated variant order. The median paired parser-time ratio is 0.9993: no meaningful speedup. A
case with 64 additional headers also stayed essentially flat, with zero parser deoptimizations. The three ordinary
HTTP responses and direct parser results matched. These checks validate those executions, not arbitrary-input
correctness of a production transformation.

For the larger headers function, static rematerialization reduced code from 95,282 to 85,899 bytes and stack slots
from 4,248 to 1,928 bytes. That replacement was not executed during the initial investigation.

A separate, small native test isolates the same pressure problem: sixteen derived addresses reused across 64
opaque calls. A common native-loop driver amortizes Python/ctypes overhead. Original QBE took about 84 ns, the
rematerialized version 69 ns, and Clang `-O2` 68 ns. Code sizes were 2,222, 1,031 and 975 bytes respectively; the QBE
spill area fell from 576 bytes to zero. Clang is a diagnostic control, not a proposed dependency or backend.

## Stack slots need not belong to a temporary forever

Spilled temporaries currently receive distinct stack slots, even when their memory lifetimes do not overlap. A
post-allocation liveness analysis found:

| Spill storage only | Reserved | Conservative interval reuse | Peak live |
|---|---:|---:|---:|
| HttpParser | 1,264 bytes | 656 bytes | 204 bytes |
| HttpHeaders.unpack | 3,936 bytes | 1,472 bytes | 376 bytes |

These are analysis estimates, not executed replacement layouts. The interval estimate includes block live-in/out
facts and conservatively spans holes in each slot's lifetime. It needs only sorted intervals and a small active
set. A greedy interference calculation reached the peak-live sizes on these two examples, but requires more
machinery. Neither example takes the address of a spill slot; explicit scratch allocations are excluded.

## Other small opportunities

The frontend already sinks branch-only comparisons next to their branches. QBE's later scheduling can undo this.
Repeating that placement before selection removed 27 boolean materializations in the parser and 71 in the headers
function. Parser code became 42,603 bytes, headers code 94,240 bytes. These are static results; execution of this
prototype was not measured. The pass must preserve SSA uses and avoid machine-flag reasoning after selection.

The existing refcount policy also offers a space tradeoff. Compiling the same parser optimization plan with inline
refcounts everywhere produced 42,867 bytes; loop-only inlining produced 32,695 bytes; helpers throughout produced
28,360 bytes. Paired timings favored loop-only by about 2.4%, but varied too much to claim a reliable win. Earlier
work in doc 56 also found a small throughput cost for a smaller whole-program image. Tune this policy across the
workloads rather than infer a universal threshold from one parser.

Giving `.cold` blocks zero spill cost did not improve parser throughput. Cold layout hints are useful evidence,
but a blanket zero weight is a poor substitute for execution frequency and call-aware decisions.

Cross-compiling the same parser IL for ARM64 used 1,016 stack-slot bytes rather than amd64's 1,432, consistent with
its larger callee-saved register budget. Instruction counts across these ISAs are not directly comparable, and no
ARM64 execution was measured.

## Which allocator fits pure Python

Keep QBE's SSA spilling/assignment architecture initially. SSA makes it possible to separate spilling from coloring;
optimal coloring under simplified uniform-register assumptions does not make spill placement, call constraints or
coalescing optimal. See [Hack, Grund and Goos, 2006](https://compilers.cs.uni-saarland.de/papers/ssara.pdf).

If replacement becomes justified, SSA linear scan with lifetime holes, use positions and splitting is a credible,
reasonably understandable candidate: [Wimmer and Franz, 2010](https://c9x.me/compile/bib/Wimmer10a.pdf). Fixed
registers, call clobbers and edge resolution remain real implementation work.

Modern allocators provide useful ideas to adopt selectively: frequency-weighted move hints, use-density costs,
splitting and bounded eviction. See [regalloc2's Ion design](https://github.com/bytecodealliance/regalloc2/blob/main/doc/ION.md)
and [regalloc3's design](https://github.com/Amanieu/regalloc3/blob/master/DESIGN.md). Their complete allocation
machinery would be a substantial increase in complexity. Self-JIT compilation can reduce Python execution overhead;
it does not eliminate object counts, large interference graphs, or poor locality.

## Implementation order

1. Cheap address rematerialization after global scheduling, with ABI and selection constraints preserved.
2. Conservative spill-slot reuse, independent of register assignment.
3. Late comparison placement and broader evaluation of refcount-inlining policy.
4. Bounded, call-aware spill priorities incorporating recomputation cost and nearby uses.
5. Explore precise helper effects to extend the existing frame-state optimizations and reduce state traffic/calls.

Space is an objective in its own right. A repeatable reduction in code or stack footprint can justify a change with
flat execution time, provided compilation cost, robustness and readability remain acceptable. These changes
intentionally change generated instructions and their golden outputs; observable program behavior remains the
correctness contract. No input-dependent global compiler state is needed.

## Landed: parameter-relative rematerialization

`pyqbe/remat.py` runs between ABI simplification and instruction selection. It identifies parameter bases before
ABI lowering, independent of names, and rematerializes only integer add/sub expressions with numeric offsets in
[-4095, 4095]. ABI argument copies and their following indirect call are treated as a group. Original definitions
remain when a phi, branch or memory operand still uses them. All state belongs to the compile.

The captured parser and headers function reproduce the prototype's 40,336- and 85,899-byte results. Native corpus
execution passes, including a new case with stack-passed call arguments, phis, loops and wrapping arithmetic.
Focused tests cover indirect-call targets, ABI copy groups and retained definitions; the lifetime/concurrency tests
pass. All six targets' corpus outputs and both JIT targets' golden outputs are regenerated intentionally. Cross
execution tests skip on this host because their toolchains are unavailable.

## Landed: conservative spill-slot reuse

`pyqbe/stack.py` runs after register allocation and block layout. Its liveness bitsets index spill locations, not
every virtual register. First/last intervals include block live-in/out, including loop backedges; a heap and a
small bitmap allocate aligned four/eight-byte storage. Explicit allocations, negative argument slots, CFG edges
and physical register assignments stay fixed. Unknown locations, address-taken spills and unexpectedly wide
accesses retain the original layout; partial writes conservatively keep the whole location live.

With rematerialization and reuse together, the fixed parser capture uses 40,315 code bytes and 664 stack-slot bytes;
headers uses 85,788 and 1,408. Across the 41 original JIT cases plus these two captures, amd64 code falls from
1,062,543 to 1,018,248 bytes (-4.2%), and the sum of their stack-slot areas from 46,960 to 11,136 bytes (-76.3%). The
sum is a corpus comparison, not a claim that all frames are active at once. Compilation timing is evaluated
separately; these size measurements were collected with other verification processes running.

The HTTP inputs now belong to the JIT corpus. A new native case exercises mixed word/long spills across two call
batches, stack-passed arguments and a loop. Focused tests cover loop liveness, alignment, fixed allocations and
conservative fallbacks. The existing concurrent-records test now also exercises address rematerialization and
spilling. Native execution, focused tests and lifetime/concurrency checks pass; goldens are updated intentionally.

## Landed: comparison placement after scheduling

`ifopt.place_compares` runs with fresh SSA use lists just before selection. It moves only a block's single-use
integer comparison, using its definition and instruction index rather than searching for every temporary. It
preserves use lists and updates instruction indices. Floating comparisons, physical/memory operands and a move
across a call are excluded.

After all three backend changes, the parser capture is 40,093 bytes with 664 stack-slot bytes; headers is 85,117
bytes with 1,408 stack-slot bytes. The native corpus's 62 cases pass, including the new ABI and spill-lifetime
cases. Focused comparison tests also verify SSA metadata and the conservative exclusions. Refcount-policy
evaluation is separate: its inputs are fresh optimization plans, not these fixed IL captures.

## Landed: cheap constants and bounded call-boundary preferences

Integer constant copies now use the same pre-selection rematerialization mechanism. This avoids keeping a literal
in a register or spill slot across many calls. Constants of floating class and symbol relocations are excluded.
Definition/use counts are dense local arrays; multiply defined values, including any ABI-introduced redefinition,
are excluded. The base/offset case also refuses a redefined base.

The spiller retains its global loop-weighted priorities. Only at a call, equally costly values prefer a use within
the next 32 instructions of the same block. The backward walk records those uses as it visits the existing
operands; there are no graph searches or additional lifetime structures. Mandatory-use preferences are unchanged.
Physical registers explicitly outrank virtuals, including a virtual whose wrapped uint cost equals UINT_MAX.

Trials of nearby-use ties, a cheap-definition cost discount, and both together saved 758, 69 and 827 code bytes
respectively across the fixed amd64 corpus. Actually rematerializing integer constants alongside the nearby-use
tie breaker saved slightly more, and is the landed approach. This is a modest incremental improvement; the address
and stack-layout changes do most of the work.

The stack-layout implementation retains the spiller's 16-byte spill-area alignment. ARM64 places frame padding
before its slots: an odd four-byte total would misalign eight-byte accesses even when their slot indices are even.
A mixed-width regression and the rote engine's cross-architecture workloads cover that constraint.

The first interval-bounds implementation enumerated every live slot at every block boundary and made the paired
corpus compile 29% slower. Two directional scans now visit each location's first/last live boundary once, preserving
the same intervals. In four alternating rounds, with IL parsed into records outside the timing, the final amd64
backend takes 1.035x the original compile time. This includes all four backend changes; automatic GC is enabled.

Free-space selection uses bitmap operations to find the first available word or aligned pair of words, preserving
the first-fit placements. A synthetic case with 4,000 simultaneously live eight-byte spills takes 1.65 seconds with
a Python position scan and 0.048 seconds with the bitmap search (medians of three). Ordinary corpus compile time
is about the same with either search; the bitmap avoids quadratic position scanning as pressure grows.

| Fixed captured IL, amd64 | Original | Final backend |
|---|---:|---:|
| parser code bytes | 42,867 | 40,012 |
| parser stack-slot bytes | 1,432 | 648 |
| headers code bytes | 95,282 | 85,129 |
| headers stack-slot bytes | 4,248 | 1,416 |
| 43-case code bytes | 1,062,543 | 1,010,221 |
| 43-case stack-slot bytes, summed | 46,960 | 11,232 |

That is 4.9% less code and 76.1% less summed stack-slot storage. A fresh-process peak-RSS probe of the largest case
measured 310,084 to 302,972 KiB; parser RSS was essentially flat, 59,388 to 59,600 KiB. These coarse process figures
include imports and input records; they do not isolate individual allocations. The code-quality changes introduce
no GC configuration changes or input-dependent global state.

The native corpus, focused address/slot/priority regressions and lifetime/concurrency checks pass (92 tests). The
full suite initially found the ARM64 alignment issue; all three cross-architecture workload suites pass with the
alignment preserved. Golden changes are intentional and belong to their backend changes.

## Helper effects: explored, kept conservative

Frame-store forwarding and tag knowledge already operate before runtime-op expansion. A useful next contract must
say more than "does not call Python": allocation, a decrement that runs a finalizer, or a lock that detaches the
thread can still make frame state observable under the free-threaded collector.

Two local helper implementations have explicit, auditable non-observer behavior: `paal_float_pow` does numeric/libm
work and returns a NaN sentinel, and `paal_feedback_note_type` uses non-detaching locks, C++ allocation and increfs,
delaying every decref and weakref allocation to a compile thread. The latter's contract already says it is called
mid-instruction, before a frame safepoint. That is much stronger evidence than assuming every C leaf is harmless.

A temporary MIR probe compiled 34 instrumented baseline functions from the benchmark suites, including the parser
and headers function. Marking those two helpers non-observing removed no additional block-local frame stores. A
conservative cross-block must-overwrite analysis, treating even plain loads as barriers and keeping fields keyed by
their frame operand, removed ten stores and reduced 302,262 code bytes to 302,134 (-0.04%). It removed two stores in
the parser and four in headers. These are baseline, not optimized-plan, measurements; the experimental replacements
were compiled, not executed.

No production helper-effect annotations or cross-block frame-store rewrites are added for that result. Larger
opportunities need precise safepoint, frame-read and frame-write effects, including private inline frames and error
paths. Unknown calls remain observers. The small measured saving does not justify broad assumptions about helpers.

## Default refcount policy: space matters too

The policy comparison used a fresh process for each setting, all running the same backend revision: binary trees,
records, scheduler, the two ray tracers, HTTP, marshaling, streaming JSON and SQL rendering. Every workload's result
matched the interpreter; all had settled before timing. Each process retained the same 1,209 current compiled
functions when its code image was counted.

| Inline throughout functions up to | Current native bytes | Relative to inline everywhere |
|---|---:|---:|
| unlimited (`None`) | 9,888,899 | 1.000 |
| 128 bytecode instructions | 9,587,392 | 0.970 |
| 64 bytecode instructions | 9,348,397 | 0.945 |

The larger functions inline refcounts only in their non-cold loop blocks. Small methods called by loops retain the
inline form. These totals exclude retired code versions and arena padding. They compare policies with freshly
generated optimization plans, rather than the fixed IL used in the backend table above; the percentages are not
additive.

In this one nine-workload trial, the five game workloads differed by at most 1.7% between unlimited and 64, and HTTP
took 3.3% longer at 64. Larger JSON/SQL timing differences in the mixed run did not reproduce in a separate pair of
fresh-process runs: both were within 0.5%. These measurements establish the space saving and differential results,
not a dependable overall execution speedup. Doc 56's repeated HTTP trials also found a roughly 1% execution cost.

The default `INLINE_REFCOUNTS_SMALL` is now **64**, following the explicit preference for generated-code space.
`None` still selects inline throughout; an explicit `codegen(inline_refcounts=...)` policy takes precedence. The
baseline tier still uses calls, and rote's explicit `hot` policy is unchanged. Runtime compiler state remains local
to each compilation; this setting is an input-independent policy constant.

The fresh-process distinction is essential: reinstalling the same engine now reuses its previous compiles
(doc 66). An initial same-process policy comparison mostly measured code retained from its first session, and was
discarded. The benchmark tool's isolated-process approach is needed when comparing policies for imported library
functions, not merely fresh outer `work` functions.

## Final verification

`./python -m pytest paal -n 4 -q` finished with **3,098 passes, 141 skips, eight expected failures and one failure**:
`test_code_arena.test_allocations_share_chunks_and_run`. It expected 64 small allocations to occupy at most two
chunks after earlier tests had fragmented the arena; they occupied five. This is the existing order-dependent
assertion documented in doc 65. The arena implementation and its test are unchanged by this work. The six arena
tests pass in isolation on both the starting revision and final tree. This is not an entirely green project suite.

The backend golden comparisons, native execution tests, refcount-policy checks and cross-architecture workloads
passed in that full run. All nine current stack-layout unit tests pass separately, including the last added case
with a four-byte explicit-allocation prefix: preserve the prefix's parity rather than rounding the whole function
to an even slot count. Ruff passes for the changed Python modules and tests.

For later comparisons, reuse the fixed JIT captures in `pyqbe/tests/jitcases`, including the two HTTP functions.
`./python -m paal.tools.bench_pyqbe --one-process --repeat 4 --arch amd64` times records-to-code with parsing outside
the measurement; `--arch arm64` cross-compiles the same inputs. Compare the same case list across revisions. The
pre-change revision is `86c98ca`, which contains the assessment but none of the backend changes. Freshly capturing
the application can change inline plans, helper addresses and tier state, independently of backend quality.
