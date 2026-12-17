# 56. Where the code lives

*2026-11-11, night. Follows doc 55, which ended with a list of next levers, each worth a percent or less. This log
tried the first of them, measured nothing, and went looking for sharper instruments. They found that where the
generated code is put matters more than anything left on that list (a code arena on huge pages, 3.5%); that a
request runs a megabyte of generated machine code, about once; and - by an experiment that set out to prove the
opposite - that the megabyte is not what the request waits for, though it is a quarter of what the compiler
spends.*

## Two changes below the noise

**A leaner frame push.** The profile of doc 55 had `_PyCode_GetTLBCFast` at 1% of the request: every frame push
loads the code object's thread-local bytecode table to find the bytecode for this thread - one allocation per code
object, read for one pointer. Index 0 of that table is always the code's own bytecode (`entries[0] =
co_code_adaptive`, the main thread's index), so a frame at index 0 needs no load of the table. The frame push is
now a transcription of `_PyFrame_PushUnchecked` / `_PyFrame_Initialize` that takes that shortcut, with the frame's
sizes read from the pinned code state where a known call has one; the extension's own cross-file calls are hidden
symbols (direct calls, not PLT calls). Under the A/B of doc 55 - two runs a side, at once - 342 µs became 343.

**One late recompile.** A function whose optimizing compile costs more than a second neither re-arms nor waits
on its callees (docs/53: three re-tiers of a 600-instruction function were fifteen seconds of the compile thread).
Those are the program's largest and most central functions, compiled early while most of what they call was not
compiled yet, so their calls stayed general calls for good - doc 55's census counted fifty a request. Each is now
owed exactly one more compile when the queue has stood empty for two seconds, with everything it calls known by
then (`is_idle` waits for what is owed). The census says it works: general CALLs 225 → 185 a request, generic
LOAD_ATTRs 92 → 79, twenty large functions recompiled, twelve seconds more to settle with four workers. The
request's time: 336 µs with it and 336 µs without.

Forty calls made 20 ns cheaper is under a microsecond in 335, and the A/B resolves about five. Everything left on
doc 55's list is that size. Two more candidates were measured before being built and dropped: compiling
generators (a request resumes one thirteen times: at most 1%, for the largest feature on the list), and treating
blocks the profile never saw run as cold in the inliner (nine calls a request would become inlinable).

## A sharper instrument

The sampler of doc 55 names the C function a sample is in, and "generated code" for the rest - 27% of the request,
unexamined. Each compiled function's machine code is now mapped back to bytecode: the process runs under
`PAAL_DIAG=dump_asm,comments`, whose asm text carries a `# <offset> <OPNAME>` marker before each bytecode
instruction's code; at the end of sampling gdb disassembles every compiled function for its instruction offsets;
the i-th instruction of the dump is the i-th of the disassembly, so a sampled pc is an instruction, an asm line and
a bytecode op. (The two counts disagree only by a function's trailing padding.) C samples carry their source line.

The generated code's 27%, by where the samples fall:

| bytecode op                     | share of the request | where in it                                         |
|---------------------------------|---------------------:|-----------------------------------------------------|
| LOAD_ATTR                       |                6.8%  | after the load of the value's header (its refcount) |
| CALL                            |                5.9%  | the guards' loads, the instruction after the call   |
| function entry (before any op)  |                2.7%  | 1.8% on the first instruction alone, `push %rbp`    |
| LOAD_GLOBAL                     |                2.4%  | after the load of the cell                          |
| cold tails                      |                1.0%  |                                                     |
| everything else                 |                8.2%  | no op above 0.9%                                    |

Half of it is on `mov`. The samples do not sit on the arithmetic of guards; they sit on the instruction after a
load, or after a jump to somewhere new: the generated code is waiting for memory. And the single hottest
instruction in the whole program's compiled code is the first one of every function.

## A mapping per function

`push %rbp` does nothing slow. A sample lands there when the *call* that reached it was slow to arrive: the
target's page not in the instruction TLB, its line not in the instruction cache. `CodeMemory` was an `mmap` per
compile, rounded up to pages: after settling, some seven hundred mappings scattered through the address space, a
request entering 240 functions on at least as many 4 KB pages. The machine's first-level instruction TLB has 64
entries.

Code now comes from an arena of 2 MB chunks, each aligned to the huge page size. Getting a chunk onto one huge
page, and keeping it there, took three tries:

- *Collapse it afterwards.* Map the chunk read+execute, flip an allocation's pages to read+write while it is
  written and back (write-xor-execute as before), then ask for the huge page with `MADV_COLLAPSE`. The kernel
  refuses: it does not collapse anonymous memory in which no page is writable (khugepaged's `SCAN_PAGE_RO`), which
  read+execute code never is.
- *Fault it in huge, then flip.* Map the chunk read+write, mark it for transparent huge pages, touch it - the
  kernel backs the whole 2 MB with a huge page at that first fault - and make it read+execute as a whole, which
  keeps the huge mapping. But the next allocation's flip to read+write covers part of the chunk, and changing the
  protection of part of a huge page splits it, for good (see above).
- *Never flip.* The chunk is faulted in huge and made read+execute once, and is never writable again. Code is
  installed by writing through `/proc/self/mem` - the kernel's forced write to a private mapping, what a debugger
  plants a breakpoint with - which goes to the huge page in place: two hundred such writes later it is still one
  2 MB page. The region is executable and never writable for its whole life, which is a stricter property than
  the flip had, and allocations no longer need whole pages: they pack to 64 bytes.

Where that does not work the arena falls back to page-granular allocations flipped read+write and back inside
the chunk - what the per-function mappings did, minus the mappings. Whether it works is decided once, on the first
chunk, by doing it. The file must first read back a nonce written to the chunk while it was still writable: under
a user-mode emulator the file's offsets are the emulator's addresses, not necessarily the program's, and nothing is
written through it until it has shown it names this memory. Then a five-byte function is installed through it and
called, replaced and called again, at two places of one page alternately, and must return the new value every
time. A kernel-side write is invisible to anything that keeps translations of code it has run and waits for a
write fault to learn they are stale - an emulator, a translating debugger - and there the second call returns the
first function's value: the fallback, whose `mprotect` such a translator does see. No `/proc`, a policy that denies
the write (Linux 6.12 has a switch for exactly this), an architecture the probe has no code for: the fallback too.

The probe's first version wrote one byte and read it back, and that is not a test of anything that matters. Under
`qemu-x86_64` (8.2) the nonce matches, the byte is written and reads back - and a function replaced through the
file goes on returning what the old one did, every time. With the probe as it is now the same emulator gets the
fallback, and under it code is written, run, freed, its pages rewritten and run again two hundred times
correctly, and the JIT compiles and runs.

Two ways this could have gone wrong, both closed by not keeping the file open. A descriptor to `/proc/self/mem`
names the address space of the process that opened it: after a fork that is the parent's, and the child's first
compile would be written into its parent. And a descriptor is a small integer the program is free to close - a
daemonizing `closerange` - and get back from its next `open`, at which point the code would be written into
somebody's file, at an offset of a hundred terabytes. So the file is opened for each write and closed after it:
`/proc/self` resolved at that moment is this process by construction, and three system calls are nothing beside a
compile. What was written is read back. A write that fails after the probe had succeeded (a child that has lost
`/proc`, a process out of descriptors) moves that allocation to a mapping of its own, with whatever it already
held, and turns the arena off for the allocations after it: the old behaviour, reached without failing a compile.
Tests: a forked child writes to its own memory and not its parent's; a process whose descriptor limit drops to
zero mid-allocation carries on, old code and new both running.

After settling the server: four chunks, 8 MB, all of it `AnonHugePages`. The request, same A/B: 340 → 329 µs.
Three and a half percent, from a change that touches no generated instruction. In the profile retaken afterwards
function entry is 1.4% of the request where it was 2.7%, the first instruction 0.8% where it was 1.8%.

## What a request touches

Why that much, and is there more of it? Two instruments, the second because the first lied.

The kernel keeps an accessed bit per page: clear them all (`/proc/self/clear_refs`), run one request, read
`Referenced` back per mapping. That said 568 pages of generated code, 381 of libpython - and 74 of libpython for
the interpreter, which cannot be right for a program that is nothing but libpython. The bit is set by a page walk,
clearing it does not flush the TLB, and a page whose translation is still cached is never walked again: the
hottest pages are the ones not counted. The numbers are lower bounds. (For the heap that is all there is: at least
a thousand pages a request, under the interpreter and under paal alike.)

So the request was single-stepped: a forty-line ptrace program runs the settled process freely until the main
thread raises a signal, then steps it one instruction at a time until it raises the signal again, writing every
program counter - seconds for one request. Every instruction, exactly:

|                              | interpreter | paal, a mapping per function | paal, the arena |
|------------------------------|------------:|-----------------------------:|----------------:|
| instructions                 |   2,041,229 |                    1,175,777 |       1,166,264 |
| ... in libpython             |   1,907,560 |                      498,548 |         495,716 |
| ... in generated code        |             |                      375,121 |         375,959 |
| ... in paal's helpers        |             |                      222,762 |         215,599 |
| 4 KB pages of code executed  |         322 |                          914 |  334 + 4 × 2 MB |
| ... of generated code        |             |                          582 |      (4 × 2 MB) |
| 64-byte lines of code        |       3,954 |                       19,367 |          19,389 |
| ... of generated code        |             |             15,767  (985 KB) |          15,814 |

The second-level instruction TLB of this machine has 512 entries. A request under the JIT ran code on 914 pages;
it now runs on 334 and four huge ones. That is the three and a half percent.

The data side has nothing like it. The whole Python heap collapsed onto huge pages mid-run with `MADV_COLLAPSE`
(108 MB of 133) and the request timed before and after in one process: the interpreter 455.0 µs and 455.0, paal
329 and 322 - inside the noise. Two thousand data-TLB entries cover the heap pages a request touches.

## A megabyte of code a request

The table's last rows are the surprise of this log. paal runs the request in 57% of the interpreter's instructions
and 72% of its time. The interpreter's whole request executes from 3,954 cache lines - 247 KB, one large function
it never leaves. paal's executes from 19,389, of which generated
code is 15,814: **a megabyte of machine code a request**, and executed about once - 376 thousand instructions over
163 thousand distinct ones, each run 2.3 times on average. The second-level cache is 512 KB, for code and data
together.

A cache simulation over the stepped program counters (the request repeated; a 32 KB first level, and a second
level given entirely to code, which flatters): the interpreter misses the second level 73 times a request for
code. paal misses it 21,000 times - 15,600 of them the line after the line before, which a prefetcher can help,
and 5,400 not. Instructions per cycle: 1.12 for the interpreter's request, 0.89 for paal's.

paal's C helpers, by contrast, are 18.5% of the instructions from 320 lines. Twenty kilobytes, always in the
first-level cache.

Which code it is, from the same stepped request joined to the `dump_asm,comments` text (each executed machine
instruction's bytecode op; a *site* is one bytecode instruction of one function):

| op                 | sites executed | instructions a site | bytes a site | executed bytes | share |
|--------------------|---------------:|--------------------:|-------------:|---------------:|------:|
| CALL               |            574 |                  59 |          282 |         158 KB | 22.2% |
| LOAD_ATTR          |            936 |                  38 |          172 |         157 KB | 22.0% |
| LOAD_GLOBAL        |            437 |                  21 |           89 |          38 KB |  5.3% |
| COMPARE_OP         |            110 |                  55 |          258 |          28 KB |  3.9% |
| STORE_ATTR         |            175 |                  34 |          161 |          28 KB |  3.9% |
| function entry     |            218 |                  26 |          104 |          22 KB |  3.1% |
| RETURN_VALUE       |            330 |                  18 |           65 |          21 KB |  2.9% |
| everything else    |                |                     |              |         261 KB | 36.7% |
| **all**            |                |                     |              |     **713 KB** |       |

713 KB executed, on 969 KB of cache lines: the executed instructions are not contiguous. Between them, inside the
expansion of one bytecode instruction, lie 338 KB of instructions the request never ran, in 6,400 holes - the
other arms of two-way and three-way choices that the lowering lays out one after another: a watched global's two
other kinds (72 bytes a site, 48 KB), FOR_ITER's fast paths for the two kinds of iterator this loop does not have
(330 bytes a site), the refcount fast path's other side, a known call's other argument shape. (Whole untaken
Python branches are another 690 KB, but in 279 pieces: one jump each.)

## Is that what the request waits for? No

It reads like the answer. A serving request is glue - long straight stretches of attribute loads, calls and
guards, each executed once or twice - streamed from the third-level cache every time, at an instruction rate a
fifth below the interpreter's; if paal's instructions ran at the interpreter's rate the request would take 260 µs,
not 329. The profile's samples sat on the instruction after a load and after a jump to somewhere new. The
conclusion writes itself: the fast paths have grown past what glue can afford, make the code smaller.

So, before building on it, the cheapest experiment that could show it: one line, the optimizing tier's refcount
fast paths turned off. Every close, dup and incref becomes a call into C, as in the baseline tier, instead of
three blocks and eighty bytes inline. Stepped, the same request:

|                                   | inline refcounts | refcounts as calls |
|-----------------------------------|-----------------:|-------------------:|
| instructions, all                 |        1,182,440 |          1,181,675 |
| ... in generated code             |          366,362 |            313,594 |
| ... in paal's helpers             |          215,735 |            262,377 |
| generated code executed           |           716 KB |             640 KB |
| ... on cache lines                |  15,501 (968 KB) |    12,173 (760 KB) |
| machine code of what it entered   |          2958 KB |            2046 KB |
| the request (two runs each, at once) | 325.3, 325.5 µs |    327.6, 330.9 µs |

The same instructions to within a thousand - what the call adds, the helper's tighter code gives back - from a
fifth fewer cache lines of generated code. And the request does not get faster; over more runs (below) it is a
percent slower. A megabyte streamed a request is not where the time goes: 200 KB less of it bought nothing. (The
first try at a layout fix said the same and was not believed: a pass marking cold every block reachable only
through a cold block moved ten thousand more blocks to the cold tail, and the request ran from 15,599 lines where
it had run from 15,514, in the same time. Removed.) "Make the generated code smaller" is not, by itself, a way to
make this request faster.

Nor is the instruction rate the gap it looked like. The 870 thousand instructions paal removed from the request
took 470 thousand cycles with them: they ran at nearly two a cycle - dispatch, operand-stack traffic, the
interpreter's cheapest work. What is left, in both, is the work that waits for memory: object headers, type
words, dict entries, allocation, the socket. The same instructions run at 0.9 a cycle under either; the
interpreter only dilutes them. There is no hidden fifth of the request in how fast paal's instructions run - what
is left to take is instructions.

What the megabyte does cost is the compiler. The same experiment, the whole server compiled:

|                              | inline refcounts | as calls | in loops and small functions |
|------------------------------|-----------------:|---------:|-----------------------------:|
| optimizing compiles, seconds |            155.4 |    111.4 |                        136.4 |
| machine code                 |          3077 KB |  2130 KB |                      2662 KB |
| settled after                |             96 s |     83 s |                         92 s |

28% of the compile time and 31% of the code. What the inline forms buy for it, where code runs many times per
entry - the composition suite, optimized code as calls against the same run's inline numbers: binary_trees +17%,
scheduler +10%, the ray tracers +7% and +9%, records +5%, the float kernels unchanged.

So the tier can choose (`legalize(inline_refcounts='loops')`, `codegen.INLINE_REFCOUNTS_SMALL`): a function of at
most that many bytecode instructions - a leaf, a method some loop calls - inlined throughout; a larger one given
the inline form only in the blocks of its own loops that are not cold (the lowering marks them, `Block.loop`: from
a backward jump's target to the jump), and calls everywhere else. At 64 instructions that is the third column:
12% of the compile time and 13% of the code back, the suite within its noise of inline everywhere except
binary_trees (+6%, not understood).

And the request: five runs a side over two sittings, 326.2 µs inline everywhere and 329.4 under the policy. One
percent, the same direction in every pairing - the size of the A/B's noise, found only because there were ten
runs. A percent of every request for as long as the server lives, against four seconds of its warm-up, is not a
trade this log makes by itself: **the default stays inline everywhere** (`INLINE_REFCOUNTS_SMALL = None`), the
policy is that one constant, tested both ways, and the choice is the user's. What the experiment settles either
way is the direction: there is no request time to be had from smaller code, and a good deal of compile time -
for whoever wants to buy it at one percent, or can find the hot code well enough to pay less.

## Where the instructions are

So, the instructions - the stepped request again, each program counter given its C function (`nm`), exactly:

| work                                      |  interpreter |         paal |
|-------------------------------------------|-------------:|-------------:|
| the interpreter loop and its frames       |      855,885 |       29,407 |
| generated code                            |              |      375,959 |
| paal's call helpers (push, enter, tear down) |           |      177,892 |
| dicts, strings, containers, compares      |      290,142 |      155,980 |
| attribute lookup, types, isinstance       |      260,904 |       75,875 |
| deallocation and reference counts         |      123,801 |       75,335 |
| allocation                                |       95,238 |       67,944 |
| locks and thread state                    |      130,061 |       64,893 |
| everything else                           |      285,198 |      142,979 |
| **all**                                   |    2,041,229 |    1,166,264 |

(The kinds are by function name and rough at the edges; the totals are exact.)

paal's own largest line is the call: 178 thousand instructions in `paal_rt_eval_pushed_frame_known` (62K - the
entry and, inlined into it, the frame's teardown), `paal_call_known` (28K), `paal_call_py` (20K),
`paal_rt_eval_pushed_frame`, `paal_call_class`, `paal_call_function_direct`, the eval-frame hook, argument
binding. 557 native entries a request: over three hundred instructions of glue each, beside the call site's own
59. That, not the megabyte, is what doc 55's "calls and frames" was pointing at, now with a number to move.

Two smaller things the same list shows. `PyCell_Get`, 150 times a request: every closure variable read went
through a helper into a C function that enters a critical section and looks the thread state up, where CPython's
own LOAD_DEREF is a try-incref of the value against the cell's word. The helper now tries that first
(`_Py_TryXGetRef`) and takes the locked read only for an empty cell or a value replaced under it: stepped again,
`PyCell_Get` is gone from the request and the read is 14 instructions where it was some fifty - six thousand
instructions a request, half a percent of them, and the kind of change this table makes countable (a test has
threads rebinding the variable under readers). And `__tls_get_addr`: 4,806 calls and 58 thousand
instructions a request, 5% of everything paal runs (9,195 calls for the interpreter). Every one is libpython
asking for its own thread state - this python is a shared library, and a thread-local in a shared library is a
function call. None are paal's (its helpers are handed the thread state), and paal cannot remove them; a python
built without `--enable-shared` has none.

## The instrument

`python -m paal.tools.footprint [workload]` steps one request of a workload under the interpreter and under paal
and prints the table of "What a request touches", the generated code by function with the bytes of each that
ran, and the instructions outside generated code by C function (each mapped file's symbol table, read in Python:
"Where the instructions are" without `nm`). It is the
ptrace program rewritten over ctypes - pure Python, a few microseconds an instruction - and
`paal.tools.footprint.measure(prepare)` steps anything: `prepare` warms the work up in the forked child and
returns the callable to step. Instruction counts repeat to within a percent between runs (compiles land in a
different order); lines and bytes to within half a percent.

## A constant needs no count

Found while reading the stepped code, and free. `return None`, every function's last instruction, was this:

```
movq $None+1, %rax ; movq %rax, 104(%rbx)            # the tagged constant, pushed
movq $None+12, %rax ; movl (%rax), %eax              # None's local refcount
movq $None, %rdx ; movq (%rdx), %rdx ; cmpq %rdx, %rcx   # None's owner: this thread?
... ; cmpl $0xffffffff, %eax ; ...                   # immortal?  (yes)
movq $None, %rax
```

A return hands the caller an owned reference, so the tagged constant is turned into one - PyStackRef_AsPyObjectSteal,
`Py_NewRef` for a tagged ref - and the expansion asked None, at run time, whether it is immortal. This build
interns and immortalizes every code constant except a nested code object: strings, numbers, tuples, None. The
lowering now says so when it pushes one (`sys._is_immortal` at compile time; immortality never ends), the builder
records the address in `fn.meta['immortal']`, and the expansion drops any refcount op whose operand is - through
copies, a frame slot, a dup, a steal - such a constant. Only objects named this way; never an address taken on
faith. `return 'handled'` is four instructions where it was twenty; `self.x = None` and `d.get(k, 'missing')`
likewise. 655 sites of `return None` alone in the server's optimized code.

## The compile threads at rest

The same profile had 0.6% of the process's CPU in the compile threads of a program with nothing left to compile:
four threads polling the queue a hundred times a second each. A thread that has found nothing for a second now
polls every 50 ms instead of every 10; a request for a compile waits at most that much longer for a thread to
notice it.

## Where this leaves it

The request, block start against the end, two runs a side at once: 340.9 and 340.5 µs, then 323.3 and 323.4 -
5.1%; over all of the night's runs of the final code, 325 to 326. Of that the arena is 3.5%; immortal constants
and the rest about 1.5, at the edge of what the A/B resolves but there in both runs. Compiling the server costs
what it did (optimizing compile seconds 156.7 → 155.4, machine code 3126 → 3077 KB), and it settles eight seconds
later (88 → 96 s) for the late recompiles. The composition suite is where it was or better: binary_trees 0.59 of
the interpreter, records 0.58, scheduler 0.81, the ray tracers 0.28 and 0.22.

What the instruments say about what is next, in the order of their evidence:

- *Calls and frames:* 178 thousand instructions a request in paal's call helpers - 15% of everything it
  executes, over three hundred per native entry - and most of a call site's 59 in generated code. The frame's
  teardown, the argument copy, the entry's checks; and behind them the question doc 55 left: which of the 557
  entries need a frame at all.
- *Small exact things*, each a fraction of a percent of the instructions and now countable, as the closure read
  was: the generic attribute paths still taken (79 a request, `_PyType_Lookup` 21K instructions), weak reference
  reads through the C API (226 a request), LOAD_DEREF inline in generated code (150 helper calls a request still).
- *The compiler's cost*, if it is wanted: a quarter of the optimizing compile time is refcount fast paths, and
  the same question can be asked of the other inline expansions (the three kinds of a watched global, FOR_ITER's
  three iterator arms, the attribute read's 38 instructions) - each answered the way this one was: stepped for
  instructions, timed for the request over enough runs, summed for the compile.

Two decisions that are the user's: the refcount policy above (12% of the compile time for 1% of the request), and
still the ABC `isinstance` result cache of doc 55 (0.9% of the request; exact except after
`ABCMeta._abc_caches_clear()`); not built.
