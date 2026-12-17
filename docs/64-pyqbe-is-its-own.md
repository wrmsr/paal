# 64. pyqbe is its own

*2026-11-13. pyqbe stops being a translation kept in step with qbe's C: its tests no longer build qbe from a clone,
and a first pass makes it a Python program rather than a C one spelled in Python - a compile takes between a quarter
and a third of the time it took. Its output is what it was, byte for byte. And the soak, which had come to take
seventy minutes, takes two for most uses - and found something in its first two.*

## The tests stand on their own

The suite compared pyqbe with a `qbe` binary built from `ref/qbe` at the start of every session: every stage's dump
and every target's assembly, for every file of qbe's test directory - read from the clone too. Neither survives
pyqbe going its own way, so both are in the tree now:

- **`pyqbe/tests/cases`**: qbe's `test/*.ssa` as of upstream `e786f06`, beside pyqbe's own case.
- **`pyqbe/tests/golden`**: what that reference wrote, one last time - the assembly of each case for each of the six
  targets (plain text, 2.9 MB), the dump of every stage (`-d PMNCGKAILSR`, xz), and the op table as `ops.h`'s
  macros expand it. pyqbe matched all of it with `ref/qbe` moved out of the way. From here they are pyqbe's own:
  `python -m paal.pyqbe.tests.golden` rewrites them from what pyqbe does now and lists what changed (`--check`
  only lists). A change to a golden file is a change to what pyqbe emits, and belongs in the commit that makes it.
- **`pyqbe/tests/jitcases`**: forty-one IL functions captured from the JIT itself - every twentieth, by size, of the
  726 compiles one soak child makes, and the largest: 21 IL lines to 51,453 - with golden assembly for amd64 and
  arm64 and the hash of the machine code the pyasm emitters make. qbe's corpus is small functions written to test
  one thing each; nothing in it has twenty thousand temporaries.

pyasm's corpus tests read the same `cases` directory. Nothing under `paal/` reads `ref/qbe` any more.

## Where a compile's time went

`python -m paal.tools.bench_pyqbe` compiles the JIT cases the way the compile thread does (IL records to machine
code) and adds up the seconds; `--profile` is cProfile's view of the same. Before anything changed: 50.8 s for the
forty-one, amd64 - 0.2 ms per IL line for a function of ordinary size, wherever one looked, and two and a half
times that for the largest. Two different problems.

**The sets were as wide as the function.** qbe's `BSet` is a bit array with a bit per temporary, and the
translation kept it - as an array of words, then as one python int, which made unions and intersections single
operations. But what the back end keeps in such a set is small: the temporaries live at a point, or in registers
at a point, or mentioned by one block. Counted over the JIT cases: ten to twenty members in a function of ordinary
size, 276 on average in the largest - of 10,000 temporaries, and of 43,010. And what the passes do with a set, once
or more per instruction, is ask about one member, add one, drop one, walk the few it has - each of which, on a
python int, builds an integer as long as the function is large. In the largest case a quarter of the compile was
one generator, `BSet.iter_from`, shifting a 43,000-bit integer once per member it yielded.

A `BSet` is sparse now: the machine registers - the indices under 64 - as the bits of one word, which is also the
`t[0]` qbe's code reads and writes as a register bitmap; the temporaries in a python set. A single-member operation
costs the same in every function. That alone: 50.8 s to 35.2 s, the largest case 24.7 s to 13.2 s.

**Liveness walked every instruction once per sweep.** qbe's `filllive` iterates to a fixpoint, and each sweep
walks each block's instructions backwards with the block's live-out set. But what a block's walk does to *any* set
is fixed: the temporaries it uses before defining, the ones it defines. `fill_live` now walks each block once for
that summary, runs the fixpoint as set arithmetic over the summaries - looking again only at blocks a successor of
which changed - and walks each block once more with its final live-out set, for the per-class peak counts the
spiller wants, counted as qbe counts them. The sets are the same ones: live-out only grows and live-in grows with
it, so there is one least fixpoint, whatever order it is reached in. (The `L` stage dump prints them; it has not
changed.)

**The spiller repeated itself.** At each block boundary every temporary live out of the block and not in a
register was asked for its stack slot - 1.85 million calls in the largest case, all but a few thousand for a slot
it already had - and again for whatever a boundary evicted. At each instruction every temporary in a register was
told which registers were taken (its phi class's hint gains their bits), though neither the registers nor most of
the temporaries change from one instruction to the next: what was told is remembered now, per set of registers.
A set with nothing of the second register class in it - nearly all of them, in the JIT's code - is no longer split
in two to be limited.

**A `Ref` was made a few million times.** It is a frozen dataclass, which assigns its fields through
`object.__setattr__`: several times the cost of a lookup. Refs are immutable and compared by value, so the
constructors hand out shared instances - a table for the common temporaries, a capped dict per kind for the rest.

**SSA construction and its checks walked more than they needed.** The JIT's IL arrives in SSA form, and qbe's
construction is written for code that does not:

- Phi insertion walked every instruction of the function for each temporary it could not rule out at a glance -
  and a temporary with no definition left is never ruled out. A compile can arrive with many: one of the cases, an
  optimizing compile of a context manager's generator, comes with 948 blocks of which nothing reaches 548; the
  first CFG pass removes them, and their temporaries stay in the table - 1,611 of 2,858, and those walks were two
  thirds of that compile. (Only that case, of the forty-one: 22,972 blocks arrive in all and 22,420 are reached.)
  The walk only ever acts on the blocks that define the temporary, which now come from an index.
- With nothing to rename - the usual case - the renaming walk down the dominator tree is not made.
- `fill_use`, which rebuilds every temporary's use list twelve times a compile, appends a `Use` where it made a
  call per use, and takes a result's width from a table by opcode.
- `ssacheck`, five times a compile, asked for each use whether the definition's block dominates the use's by
  walking up the dominator tree - to the root, for whatever the first block defines. It asks a numbering of the
  tree now (a block dominates exactly the blocks numbered within its span): two comparisons. The checks, their
  order and their errors are the same, and where the numbering cannot stand for the walk the walk is made.

**Emitting was a sixth of a compile, and jitted code repeats itself.** Every instruction went through a template
walk, operand objects, form selection and encoding - forty-five microseconds of it - and the same instruction over
the same registers, slots and constants recurs all through a function and from one function to the next. The pyasm
emitters now keep what an `Ins` assembled to, under a key holding everything its emission reads - the op, the
class, and of each ref the register, the constant's bits, the slot's resolved offset, the address's parts - and an
`Ins` met before costs a lookup. What relocates, or names a symbol, is never kept; nor is anything whose key would
not tell what pyasm tells (a bool from the int it equals). The memo is per process and per flavor (the frame
pointer and `textonly` on amd64, apple or not on arm64), shared by compiling threads without a lock - an entry is
bytes, the same whoever computes it - and emptied at 32,768 entries, some 10 MB. Forcing every instruction of the
726 captured functions and of the corpus down the slow path gave the bytes the memo held, 3.1 million times of 3.1
million. Under it, the encoders walk their spec tables precompiled, amd64's finds its candidate forms by the
operands' kinds, an op's template is a dict lookup, and a `CodeBuffer` keeps consecutive bytes as one run. Emission
went from a fifth of a compile to three or four percent, on both architectures.

(So a compile is now faster for what its process compiled before. `bench_pyqbe` times each case in a process of its
own with nothing remembered - the least a compile can count on - and `--one-process` compiles them in sequence, as
the compile thread does.)

**Every pass copied what it could have kept.** qbe's passes rebuild a block by emitting instructions backwards into
one large buffer and copying the buffer back - free in C, an object made and another copied per instruction per
pass in Python. Instruction selection (both architectures) now selects each instruction in place, by a table per
op, where it made three copies of it; ABI lowering and code motion move the instructions they do not change; load
elimination leaves a block it adds nothing to as it is. Global value numbering finds an equal instruction in a
dict keyed by op, class and arguments (qbe's open-addressing table, probed in Python, before), and the jumps that
decide a value's zero-ness by an index of what they test. The Builder dispatches a record by its class. And the
buffer itself: a `Context` filled its million slots with instruction objects on creation - 2.5 ms of every
compile, most of the time of a small one; an unwritten slot is `None` now, 0.6 ms.


## What a change is checked against

Identical output was the rule for this pass, and three things held every change to it: the golden files (the corpus
for six targets and every stage's dump; the JIT cases for two); the corpus's own embedded programs, linked and
run; and - wider than what is in the tree - the machine code of all 726 functions of the captured soak child, for
amd64 and arm64, hashed by the tree before the pass and after each change. The last is a scratch script over 29 MB
of captured IL; the JIT cases are the forty-one of those that are in the tree.

## What it came to

`python -m paal.tools.bench_pyqbe [--arch arm64]`, the forty-one cases, seconds in all - this machine (48 cores,
nothing else running, sixteen cases at a time), the tree before the pass (cdd1242) and after:

|                                         | before |  after |      |
|-----------------------------------------|-------:|-------:|-----:|
| amd64, a process each                   | 50.3 s | 13.9 s | 3.6x |
| amd64, `--one-process`                  |        | 12.8 s |      |
| arm64, a process each                   | 58.7 s | 15.9 s | 3.7x |
| arm64, `--one-process`                  |        | 15.2 s |      |
| the largest case alone (51,453 lines)   | 24.7 s |  4.6 s | 5.4x |
| one of 11,917 lines                     | 2.25 s | 0.83 s | 2.7x |
| one of 554 lines                        | 0.12 s | 0.04 s | 3.2x |

A line of IL costs 0.07 to 0.09 ms whatever the function's size, where it cost 0.2 ms in a small function and 0.5
in the largest. By step, amd64: the sparse sets 50.8 to 35.2; liveness to 31.9; the spiller, the allocator and
shared refs to 27; SSA construction and its checks, the emitters and pyasm, to 18.9; the middle end and selection
to 13.9.

What rides on it, with every core in use where 22 were: the project's suite went from seven minutes to four, the
wide fuzz from 155 seconds to 75. And a soak child lands half as many compiles again in the same waits
(`test_json`, quick settings: 425 with 151 optimizing before the SSA, emitter and middle-end work, 665 with 196
after).


## The soak, in two minutes

The soak (docs/61) had become the slowest thing in a day's work: seventy minutes for its 109 modules, run several
times over one change. Two reasons, neither the tests'. It ran ten modules at a time, on a note that the machine
had 22 cores; it has 48. And each module spent six of its six and a half minutes waiting: three rounds, each
followed by a wait of up to 120 seconds for the compile queue to empty - which it never did, a compile taking half
a second and a module queueing six to nine hundred - the last of the three with nothing left to run whatever it
let land.

`python -m paal.tools.soak` now:

- uses every core, runs a module's plain and JIT processes side by side - each in a directory of its own:
  `test_argparse` makes a package where it is run - and waits for nothing after the last round;
- **by default runs a quick set**: 24 modules (generators, coroutines, containers, classes and descriptors,
  exceptions, functools, dataclasses, enum, abc - and `operator`, `argparse`, `json`, `descr`, which have found
  things), at threshold 2 - what runs twice, which is what a later round can run compiled, rather than every module
  and class body - with waits of 45 seconds and, where there are spare cores, compile workers (docs/54): two a
  module on 48 cores. A module takes about 100 seconds and lands as many compiles as 240 seconds landed before:
  measured on three modules, 163-200 compiles (36-73 optimizing) with one compile thread in those 45-second waits,
  363-467 (44-163) with two workers, 676-950 (78-266) with four; the old way, 407-631 (43-169). **2.2 minutes in
  all**, no differences;
- **`--full`** is the 109 modules (the list is in the tool now), threshold 1, waits of 120 seconds, `install()`'s
  own single in-process compile thread: **16.4 minutes**, no differences, on the last tree of this;
- says of each module how long it took and how many compiles landed, optimizing ones apart, so that what a setting
  buys is in the output;
- reports `test_descr.test_slots` as known rather than as a difference, so the exit status means something.

The quick set is for every change; the full one for the last tree of a block of work. A change to pyqbe alone has
a cheaper check than either: its golden files.

**And the quick set found something at once.** `test_tuple.test_track_literals` failed in its third round, under
the JIT only: `(object(),)` was tracked by the collector. `BUILD_TUPLE` leaves a tuple untracked when no item's type
is one the collector looks at (gh-139951 - a tuple of numbers and strings is nothing to traverse, and programs make
them constantly); the runtime's helper built every tuple with `PyTuple_New`, which tracks. So under the JIT every
tuple literal of scalars was one more object for every collection to visit - on a build whose collector visits
everything tracked, every time. `paal_build_tuple` makes ceval's decision now (`test_tuple_tracking.py`). The
109-module soak never saw it: at threshold 1 a test method's own compile sat behind several hundred module and
class bodies, and did not land before the last round. At threshold 2 the queue holds what will run again, the
method is compiled after its second run, and the third runs it compiled.

## Not done here

- **The collector, during a compile: 4 to 5%.** A compile makes a block graph full of cycles - 11,000 objects for a
  2,000-line function - and leaves it to the cyclic collector, three to five of whose runs fall inside a
  five-function batch. Unlinking the graph when the driver is done with it, or keeping the collector off the
  compile's own garbage, would get most of that back; it is also garbage a *running* program's collections have to
  wade through, which is the stronger reason.
- **`fill_use`, twelve times a compile, is 7% of it** after being made cheaper - and two of the twelve calls
  changed nothing in any of the forty-one cases, three more in most. The passes between them would have to say
  whether they changed anything. `ssacheck` still runs all five times.
- **Two smaller things were written and left out**: SSA construction working out liveness only for the temporaries
  that need phis (1.2%, for a second implementation of liveness to keep in step with the first), and `fill_use`
  writing each temporary's fields once (0.3%).
- **What the copies still cost**: the spiller and the allocator still emit every instruction into the buffer and
  copy it back (about 1%); a `Use`, a `Tmp` and a `Blk` are dataclasses that cost what dataclasses cost (1 to 2%).
- **Output was not allowed to change, and nothing was found that would be worth letting it.** The deviations the
  pass was permitted were not needed.
- Found on the way, all older than this and none of them reached by the JIT's IL: load elimination's
  load-insertion path never runs (it compares loop depths that nothing has filled in yet - as in qbe); a fuzzer
  over random IL found three inputs that stop on an internal check (a word comparison of two constants in amd64's
  selection, a call argument in arm64's emitter, thread-local symbols on the apple targets).
