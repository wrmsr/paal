# 65. pyqbe runtime and memory

*2026-11-13. Further runtime work after docs/64, starting at `bd1ecf2`, measured only on CPython 3.14.10t with the
GIL disabled. Assembly, stage dumps and machine code remain unchanged. No production GC settings are changed.*

The measurement host is Linux amd64. The amd64 and arm64 columns below refer to compiler output targets, both
compiled by that host's free-threaded interpreter.

## Give each allocation an owner

A finished compile used to leave its graph for the cyclic collector: successors, predecessors, dominators and phi
arguments connect blocks in both directions. Pruned blocks can have cycles too, including unreachable self-loops;
walking the final CFG cannot find them all. Coalescing's scratch slots and aliases also have representative pointers
that can point back to themselves.

`Fn.blks` now records every allocated block. The Driver owns its functions, and unlinks their graphs in `finally`,
including on parse and pass failures. Alias and coalescing representatives are unlinked too. The lower-level parser's
callbacks can still retain their functions: the Driver, rather than the generic parser, owns the cleanup policy.
Dead block bodies can be released at safe boundaries between passes. They cannot be released inside `fill_rpo`:
GVN still rescues live instructions from blocks it just made unreachable.

The last cycles came from pyasm: an assembler owns its buffer, whose padding records held the assembler's bound
alignment callback. That callback never used `self`. Making the three implementations static removes the cycle
without reaching into the buffer from pyqbe.

With automatic collection disabled **in the measurement only**, five compiles of
`base_NonCallableMock_mock_add_spec__mock_L534` left 109,485 objects for `gc.collect()` before this work and zero
after it. The final probe also finds no additional retained pyqbe objects. This does not mean collections cost
nothing: the free-threaded collector can still scan live objects. It means these compiles do not leave cyclic
garbage for the running program's next collection.

In the ten warm whole-suite comparisons below, median time inside GC callbacks falls from 3.7% to 1.3% of compile
time for amd64 and from 4.4% to 1.1% for arm64. Live-heap scanning still contributes to those final figures.

A separate probe warmed every corpus/target combination, then compiled the supported cases three more times with
automatic GC disabled in the probe: 1,383 text compiles across all six targets, zero objects collected afterward
for every target. Windows skips its one unsupported corpus case. Automatic collection remains enabled in production.

## Allocate the instruction buffer when it is used

Every Context previously allocated a million-element list, even for a function with a dozen instructions. Its
backward instruction buffer now grows geometrically from 64 slots. `curi` counts backward from zero, so a saved
negative index remains valid when growth prepends slots. The existing million-instruction limit and overflow
errors remain. A failed emission does not advance the cursor.

This keeps the passes' existing layout and the ordinary list operations in their hot loops. An experimental buffer
wrapper added method dispatch at every access and was slower; the plain list stays.

The spiller and register allocator also take ownership of consumed instructions instead of making a copy on entry
and another on exit. Other callers of `emiti` retain its copying behavior. Ownership transfer resets the instruction's
positional marker just as constructing the old copy did.

## Keep compilation state local

Instruction encoding memos now belong to the Context. Template memos belong to an emitter. Register objects and
common Refs come from fixed immutable tables; larger Refs are ordinary immutable objects, released with the function.
There is no input-dependent process-wide Ref dictionary or instruction memo to grow, clear or share between threads.
The existing cached target descriptors and opcode tables contain only immutable configuration.

`Sym` is immutable too. Constants and aliases share the zero symbol and copies share their symbol payload; changing
a symbol replaces it. This removes an otherwise separate symbol allocation from every temporary's default alias.

The bound on Context instruction memos still applies when a caller deliberately reuses a Context for multiple
functions. Independent compiles do not mutate one another's caches. The concurrency regression test runs 48
compiles on four threads, mixing amd64 and arm64 while sharing the same input records, and checks the records and
output bytes afterward.

## Rebuild metadata only when it changed

Promotion, SSA construction, coalescing and if-conversion report whether they changed instructions. Their caller
can preserve an unchanged use list. All five SSA checks remain. If-conversion still refreshes the CFG even when
it does nothing: GCM's updated loop weights can change reverse postorder without changing an edge. A change in
block numbering requires fresh use and dominance metadata too.

## Avoid deep dominance walks in GVN

GVN's zero propagation repeatedly walked dominator chains for uses and earlier branch facts. Repeated diamonds
made this much worse than the JIT corpus suggested. It now uses the existing dominator-span numbering, with the
original walk as fallback when that numbering is unavailable.

Stable branch facts remember the intersection of the branch's and successor's dominance spans. A query outside
both successor intersections cannot establish a zero value and can skip the fact. Candidate facts retain their
original nearest-first order and still perform the original reachability check.

Large use lists get an index by dominance position. A subtree query uses binary search, then restores the original
use-list order before making replacements. New uses are scanned until the indexed prefix doubles, avoiding a sort
on every append; eliminating a temporary discards its index. All indices are local to this pass and discarded before
CFG rebuilding renumbers blocks. Short use lists keep the simple walk.

A synthetic function with 2,048 repeated diamonds took 378.24 seconds in the starting tree and 1.45–2.54 seconds
with the new GVN, without a profiler. Both emitted 34,788 bytes with SHA-256
`8cbff414304914f646e71e62daefc4f4ba71df6abd79dc141eb0a951c6fa000d`.
This demonstrates the removed worst case; it is not a speedup claim for ordinary JIT functions.

## Memory measurements

Imports, warming and reading IL records are outside `tracemalloc`. Automatic GC remains enabled. The same
preloaded records are compiled five times for the representative case and once for the largest case. Decimal MB:

| allocation measurement | starting tree | final tree |
|---|---:|---:|
| representative case, peak | 19.11 MB | 6.16 MB |
| representative case, retained before explicit collection | 6.19 MB | 0.35 MB |
| representative case, retained after collection | 0.41 MB | 0.054 MB |
| largest case, peak | 258.99 MB | 246.68 MB |
| largest case, retained before explicit collection | 48.05 MB | 0.85 MB |
| largest case, retained after collection | 7.80 MB | 0.35 MB |

The largest case is `base_parse__parser_L512`, 51,453 IL lines. Its live IR dominates the peak, so the peak reduction
is much smaller than for the representative case. Retention after a compile improves substantially in both cases.

## Compile-time measurements

The 41 captured JIT cases are preloaded as records, imports are warmed, and only records-to-machine-code compilation
is timed. Old and new versions run in independent processes pinned to the same core. Output hashes must match.
Figures below are the median **paired new/old ratios**, converted to percentage reductions; they are not ratios
of independently selected best times or medians.

| comparison, ten rounds | amd64 time reduction | arm64 time reduction |
|---|---:|---:|
| whole suites alternated, original instruction memos cleared per case | 13.3% | 16.5% |
| whole suites alternated, original instruction memos kept warm | 2.7% | 4.5% |
| versions alternated per function, original memos kept warm | 9.7% | 7.4% |

The function-by-function comparison shuffles the same inputs each round and alternates which version goes first.
Both versions retain normal automatic GC behavior. Earlier warm-suite measurements gave 9.4% and 4.9%; timing
varied substantially while the validation workload was running. These results support a modest ordinary-corpus
improvement, roughly 3–10% with the old process cache warm, rather than a precise universal speedup. Cold-cache
gains are larger. The new version always starts independent compiles with local instruction memos.

Small functions benefit more than the summed corpus time suggests. In the interleaved run,
`base_module__init_L1` (21 IL lines) has paired median time reductions of 38.8% on amd64 and 35.2% on arm64;
`base_auto_init__enum_L168` (99 lines) improves by 20.6% and 20.7%.

The timing work and differential/stress harnesses, raw JSON and logs for this session are in `/tmp/pyqbe-opt`.
The public benchmark commands below reproduce the corpus and compilation path; comparing a checkout of `bd1ecf2`
with this tree preserves the starting point. Synthetic stress timings above are reported separately from the
ordinary corpus.

Experiments left out include larger immutable Ref tables, a per-temporary Ref cache, a register-map lookup cache,
an instruction-buffer wrapper, and additional code-motion/branch-fact caches. Larger tables add permanently live
objects for the free-threaded collector to scan. The last caches helped a synthetic graph but did not show a
reliable ordinary-corpus gain worth the additional machinery. One experimental soak had an intermittent JSON
encoder recursion crash; focused baseline and candidate reruns did not reproduce it. That finding remains
unresolved, and those experimental caches are absent from the final implementation.

## Validation and existing runtime failures

`make check` passes across the repository: flake8, ruff and mypy (435 source files). The final pyqbe and pyasm run
has 2,002 passing tests, 135 skips for unavailable features/toolchains, and seven expected failures. This includes
the six-target assembly corpus, every stage dump, the 41 JIT cases for both architectures, machine-code hashes,
native execution and the new lifetime, concurrency, buffer-boundary and indexed-use tests. No golden file changed.

Differential runs compare the starting and changed trees in persistent independent processes. They exercise all
six targets, text and record input, debug dumps, comments, text-only output, renamed identifiers, modified constants
and arithmetic operations. Both successful output and error type/message must match. Generated long instruction
chains, linear CFGs, diamond ladders and loops separately exercise the GVN changes. The indexed-use regression
also compares every subtree query with the original dominance walk, including appended and replaced use lists.

The final committed-code mutation run checks 8,098 inputs: 48,839 matching successful target results and 2,063
matching errors. A separate generated stress run checks 776 graphs. Random CFGs with cross-edges, irreducible loops
and repeated variable definitions provide another check of SSA construction and dominance indexing.

The 24-module quick stdlib soak passes with no unexpected differences, including with two compile workers. A full
109-module soak of the final runtime (`9a749f5`) also passes: zero unexpected differences, the one known
`test_slots` difference, 27.2 minutes with 24 jobs and in-process compilation. An earlier full soak before the GVN
indexing found three differences. Ordinary reruns of those modules passed on both
trees, but forcing the affected functions to compile in advance reproduces all three on **both** `bd1ecf2` and
the final tree:

- `test_str.StrTest.test_replace_oom` and `test_bytes.ByteArrayTest.test_resize_error` deliberately fail allocations.
  Compiling their unwrapped test functions first produces the same segmentation fault in `paal_push_exc_info`
  (`_rt` offset `0xcc2b` in this build). This is a native runtime exception-path problem predating these changes.
- `test_generators.SignalAndYieldFromTest.test_raise_and_yield_from` injects SIGINT immediately before sending to
  a generator. Compiling `generator1`, `generator2` and the test first reproduces the escaped `KeyboardInterrupt`
  on both trees. A faster compiler changes whether those functions are ready when a timed soak round reaches them.

For those reproductions, install with `threshold=1000000, specialize=True`, explicitly
`enqueue_compile_request(fn)`, wait for `READY`, and call the test. `inspect.unwrap` reaches the allocation-failure
tests behind `support.nomemtest`. These are subprocess experiments: the allocation-failure cases intentionally
crash the existing runtime. No native runtime source or soak exclusion list was changed in this work.

The final non-backend project run has 917 passes, two skips, one expected failure and an existing order-dependent
failure in
`test_code_arena.test_allocations_share_chunks_and_run`: it assumes 64 allocations occupy at most two chunks after
earlier tests fragmented the arena. The assertion fails in the starting tree too and passes in isolation on both.
The known `test_descr.test_slots` soak difference counts compiler allocations with `gc.get_objects`; it is separate
from the three unexpected failures above. These results should not be described as an entirely green project suite.

Useful repeatable checks:

```sh
./python -m pytest -q -n 8 paal/pyqbe paal/pyasm
make check
./python -m paal.tools.soak --jobs 8 --compile-workers 2
./python -m paal.tools.soak --full --jobs 24 --compile-workers 0
./python -m paal.tools.bench_pyqbe --one-process --repeat 3
./python -m paal.tools.bench_pyqbe --one-process --repeat 3 --arch arm64
```

SSA checks, reachability checks, instruction limits and invalid register/class errors remain in place.
