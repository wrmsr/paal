# 58. Int locals

*2026-11-12. Float locals have lived as machine doubles since doc 48; ints were raw only inside one expression, or
across the back-edge of the one loop shape doc 26 carries. This log gives an int local the float local's treatment -
the same homes, pending bits, write-backs and re-reads - and the two things ints needed that floats did not: a
subscript that takes a raw index, and an answer to which object a name is bound to. Most of the work was making it
cost nothing where it does not help. And it found a crash that float locals have had since doc 48: a deferred local
numbered 32 or more was not written back (below, "Locals past the 32nd").*

## What there was

Three ways a number can be raw, and where each kind stood:

|                                                        | floats | ints (before)                              |
|--------------------------------------------------------|--------|--------------------------------------------|
| within an expression (one specialized op to the next)  | yes    | yes: `+ - *` on compact ints, \|v\| < 2**30 |
| across a loop's back-edge (the carried loop, docs/26, 44) | yes | yes, for locals written only by `+ - *`    |
| as a local for the whole function (docs/48)            | yes    | **no**                                     |

The carried loop is one shape: a single loop nest in the function, no exception handler over it, every op in it on
a whitelist. Outside it - two loops in a row, a loop around something not on the list, straight-line code - an int
local was boxed at its `STORE_FAST` (`PyLong_FromSsize_t`: a call, and an allocation past 256) and every later read
checked the box's type and size and unboxed it again.

## The same machinery, a second kind

`floatlocals.py`'s plan gains `ints`: the candidates whose home holds a compact machine int. Everything else is the
float local's, parameterized by kind:

- **The home** is the same eight bytes. A kept `STORE_FAST` writes the raw value and sets the local's pending bit; a
  read of a held local loads it (`_fl_load`).
- **Write-back** boxes with `PyLong_FromSsize_t` where the float's uses `PyFloat_FromDouble`; the one-call spill of
  every pending local (`paal_spill_locals`, once `paal_spill_floats`) takes the mask of the int ones.
- **Re-read** after Python ran guards "exactly int, compact" where the float's guards "exactly float": anything
  else - a local rebound through `f_locals` to a float, a str, a big int - hands the frame to the interpreter at
  the next instruction, as before.
- **A local is one kind for the whole function**: a float if any store to it is fed as one (as it always was:
  `t = 0` then `t += x` is a float local whose first store is ordinary), else an int.
- **What an op takes raw is exact about kind and operand.** The lookahead that decides whether a read pushes the
  home's value or the frame's box (`_fl_stays_double`) now answers per operand: an int op or compare, the int side
  of a mixed one (`floatmix:…:L`), a subscript's index. And the two unbox helpers refuse a raw value of the other
  kind outright - the compile aborts, the baseline keeps running - where they used to take whatever was there.

What feeds an int local: a specialized int op's result (`int:add`, `int:sub`, `int:mul` - the ops that already
forward a raw result, bounded to the compact range, deopting past it), `LOAD_SMALL_INT`, and a constant within the
small-int cache.

## Which object

Not a copy, and not a larger constant - and that is the one place ints part from floats on purpose.

After `j = i` the interpreter's `j is i` is true: an assignment binds the same object. Two homes boxed separately
are two objects. And `x = 100000` binds the constant's own object, the same one every time the code runs; a home
boxed later is a new one. Arithmetic is different: `a + b` is a new object under the interpreter too, or one of the
cached small ints - which is exactly what boxing a small value gives back. So an int local fed only by int ops and
small ints is bound, as far as a program can tell, to what the interpreter would have bound it to; one fed by a
copy or a large constant is not.

Float locals do keep copies and constants raw (mandelbrot's `zr = tr` is why: boxing `tr` there every iteration is
the cost doc 48 removed), and so under paal `d = x * k; e = d; d is e` has been false since doc 48, where the
interpreter says true. That was not written down; it is in CAVEATS.md now, and it is a difference in a program's
result - for a program that compares floats with `is`. Whether floats should give up copies to close it is a
decision with a price (below), not made here.

## Reading back only what is read

The first version re-read every held local after every op that runs Python, as the float locals did. On two loops
of int accumulators that was a 4.7x speedup; on fannkuch it was a 20% slowdown. Fannkuch's inner loop holds five
int locals across two slice operations per iteration and uses one of them: ten guarded re-reads an iteration to
save one box.

A re-read is worth its guard only if something reads the local raw before the next op that would write it back.
So the homes analysis is now two analyses:

- **need** (backward, may): at each point, the locals read raw on some path before the next Python-running op or
  their next store.
- **held / known** (forward, must): `held` as before - the home holds the value; `known` ⊇ `held` - the local was
  held and nothing but a kept store has written it since. After a Python-running op, `held` becomes
  `known ∩ need`: a local nobody is about to read stays in the frame, and stays *known*, so that a later op can
  read it back when it is finally wanted (the guard can only fail for a local rebound through `f_locals`).

(The first attempt at this - "re-read what the rest of the block reads" - dropped a loop's accumulators at the
`GET_ITER` before the loop, the header then held nothing, and every iteration wrote them back at its block's end.
Slower than not deferring at all; and it exposed that the analysis had been treating every specialized arithmetic
op as one that invalidates homes, harmless only because "re-read everything" made it a no-op.)

## A subscript takes a raw index

`xs[i]` was lowered from the frame: both operands materialized, the index's box checked and unboxed. With `i` a raw
int on the vstack - a held local, a carried counter, `i + 1` - that meant boxing it for the subscript to unbox.
`_reg_subscr` and `_reg_store_subscr` pop the raw index, materialize what is under it, and run the specialized
list/tuple subscript (and the list store) on the value: the bounds check is unsigned, so a negative index is a miss
like any other, and a miss boxes the index into its slot before the generic op - which then wraps it, as Python
does. (`paal_store_subscr_list_int` compared its index signed; it was only ever handed a checked non-negative one.
Unsigned now.) This one helps carried loops too: their counter was being boxed for every subscript.

The int compare got the same: it ran on the vstack only inside a carried region; now also wherever an operand is
already raw.

## Where it reaches

The serving benchmark of docs 49-56 does not move, and could not: counted in the lowering, the optimizing compiles
of a settled server have no local that qualifies - not as an int, not as a float. Its ints live in attributes and
in C.

So, two static counts over the 42 thousand functions of the library it is built on (bytecode only; a guess at
"int" from how a local is fed and read):

- 304 functions have a local stored from a small int, `x ± small`, or `len()`: 481 locals, 405 of them in functions
  with a loop. Their reads go to `+` (29%), a compare (25%), a call argument (11%), **a subscript's index (10%)**,
  `-` (7%), a slice bound (5%), a copy (2.5%). Multiplication is 0.8%, `%` and the bit ops 0.2% each.
- By use instead of by feed - a local read by `x ± small` or compared against a small int, with at least two such
  reads - it is again about 450 locals. Their stores: an int op (454), a call's result (168), a small int (133), a
  copy (60), an attribute (39), a loop variable (30).
- 76 of the 481 are in a function with an exception handler, which the plan refuses whole (as it does for floats).

One function in a hundred, then - the scanners, buffers and index walkers. What the counts say about order of
work: the int ops that exist (`+ - *`, compares) are the ones this code uses; the subscript index mattered and is
done for lists and tuples; and the stores this does not feed - a call's result, `len()`, an attribute, a loop
variable - are a third of all stores to such locals.

## What a store is worth

Deferring is a bet: a home written and a bit set now, against a box not made. Where the box is made anyway the bet
only costs. Fannkuch is that program - five int locals, nearly every one of them stored and then handed to an op
that runs Python - and the first version that held its micro gains ran it 7% slower. What it took to get it back,
in the order the stepper (docs/56) pointed at them, each one a rule about when a store or a re-read is not worth it:

- **A store certain to be boxed unread is an ordinary store.** `_fl_boxed`, a backward must-analysis: at each
  point, the locals that every path writes back - an op that runs Python - before it stores them again or returns.
  A fed store of a local in that set, read raw by nothing first, would be a home written, a bit set, tested and
  cleared, and the same box one op later. It is boxed where it is made, and the local stays *known*: what is in the
  frame is a box of its kind, so a later op can still read it back.
- **What is read raw is not followed around a back-edge.** A loop's exit reading a local is not worth a re-read in
  every iteration.
- **A read counts only where its block holds the local.** `flips = 0` before `while k:` was kept for the compare
  after the loop - but the loop's header did not hold `flips` (the body boxes it), so the store was a home written
  and a `PyLong_FromSsize_t` call at the loop's entry, where an ordinary store of the constant is one instruction.
  What is read raw decides what is held, and what is held decides which reads count; the two analyses now run
  around, each round with fewer of both, until one changes nothing (four rounds at most: any round's pair is
  consistent, so the bound costs precision only).
- **A plan under which nothing is ever held is dropped**, with its homes, its pending word and the test of that
  word before every op. binary_trees' `make_tree` (`d -= 1`, then two calls) ran 6-11% slower with a plan that
  held nothing.

## The write-back between an operand and its op

The other cost was at the ops that run Python, in every function with a plan - whether or not the op had anything
to do with a deferred local.

- **The one-call write-back was 26 thousand of fannkuch(5)'s 1.33 million instructions**, much of it looking the
  thread state up twice to save and restore an exception that is almost never there. `paal_spill_locals` takes
  the thread state.
- **Held locals are written back inline**: tested by their own bit, boxed in place - all of it behind one test of
  the whole word, so that with nothing pending a flush point costs what it did. The call that writes back
  "whatever is pending" remains for what is pending and not held - a dead local, a path that leaves.
- **A local just read back has nothing pending** (`_fl_clean`): read back after the block's last such op and not
  stored since, it is not tested at the next one.
- **After a block's first write-back only its own stores can be pending** (`_fl_flushed`): the block's later ops
  that run Python write those back and test nothing at all. Five unpacks in a row at the top of nbody's loop had
  a test of the word and a cold call each.
- **The op's operands were forgotten at each write-back.** The lowering stores the operand stack to the frame,
  writes locals back, and runs the generic op, which reloads its operands; `forward_frame_slots` (docs/53) makes
  each reload the stored value again, and with it what is known about it - borrowed, immortal, owned - so half the
  closes after the op fold away. A write-back that is only sometimes needed is a diamond, and a call handed
  localsplus, between the stores and the reloads: every fact ended there, and a `STORE_SLICE` reloaded four
  operands and closed all four the long way (ten instructions an execution). The pass now carries facts into the
  joins the lowering names (`fn.meta['forward_joins']`), where every predecessor agrees, and knows a call the
  lowering declares a writer of locals only (`fn.meta['writes_locals_only']`). Not into every join: tried, it ran
  fannkuch's generated code 4% *longer* without any int local - each forwarded value is one more kept in a
  register across whatever the arms call.

Fannkuch(5), one call stepped, instructions in generated code with int locals: 469 thousand with the first of
the store rules, 461 with the rest, 452 with operands kept known, 450 with reads counted where held - and 428
with no int local deferred at all. The whole call: 1,330,651 instructions before this log, 1,326,024 after;
1,309,369 with the raw-index subscripts and no deferred int local. So on this program the subscripts gain 1.6%
and the three locals still deferred (`r`, `perm_count`, `flips`) give most of it back: what is left is bookkeeping
at ops that need it - a re-read after each slice store, the write-back of `r` at the `range()` call - and no rule
here says "not worth it" for a local read raw once between two such ops.

## Locals past the 32nd

The pending word has a bit per local, sixty-four of them. `jnz` tests a *word*: given a 64-bit value it compares the
low half with zero (`mir.builder.jnz_nonnull` exists for exactly this, and says so). The write-back of "whatever is
pending" began with `jnz` on the pending word itself.

So with only locals numbered 32 or more pending, nothing was written back: not before an op that runs Python, not
before a deopt, not at an error's frame exit. On the tree before this log - float locals as doc 48 left them - a
function with 34 other locals:

| shape                                                    | interpreter  | paal                                  |
|----------------------------------------------------------|--------------|---------------------------------------|
| `acc = acc + k` in a loop with a call in a branch        | `2.0`        | `0.0`                                 |
| a callee reading the local through `f_locals`            | `3.75`       | `KeyError: local variable 'd' is not defined` |
| `d = a * b`, a call, `return d + 1.0`                    | `4.75`       | segmentation fault                    |

The last is the interpreter crashing: it was handed the frame with the local's slot never bound, and its
`LOAD_FAST_BORROW` does not check. Any function of more than 32 locals with a deferred float local among the later
ones, in the optimizing tier, since doc 48.

Both tests of the word - the whole of it, and the one bit of a held local - are 64-bit compares now
(`cnel`, then `jnz` on the word-sized result). The single-bit test was new in this log and happened to be right on
amd64, where the `and` and the branch fuse into a 64-bit `test`; nothing promises that on arm64.
`test_locals_past_the_32nd` runs six shapes, for each kind, with the local at 31/32 (the boundary), 32/33, 37, 62/63
and 63/64 (the last bit, and one past it, which is not deferred). And every `jnz` in the final code of the game
suite's, both locals test files' and the loop tests' compiles was listed by what defines its condition: the 64-bit
ones left are a stackref's tag bit (`and x, 1`) and the back-edge's `or` of three comparisons.

## Timings

Min of three alternating runs a side; µs a call (fannkuch: ms), optimizing tier, before this log and after.

| case                                                                 | before | after  |        |
|----------------------------------------------------------------------|-------:|-------:|-------:|
| two `for` loops in a row over int accumulators                       |   42.4 |    8.4 | 5.1x   |
| a list walked by index: two `while` loops, counters, compares, `xs[i]` |   31.3 |   15.4 | 2.0x   |
| an int state machine in a `for` loop, then a counting loop           |   23.9 |   12.7 | 1.9x   |
| straight-line int arithmetic in a small function, called in a `while` |   53.6 |   29.6 | 1.8x   |
| one `for` loop with a call in it (carried before, and still)         |   4.85 |   4.97 | same   |
| fannkuch                                                             |   8.01 |   7.81 | noise  |

The game suite, `python -m paal.tools.bench game`, min of three runs before and two after (µs a call), and the
instructions of one small call counted by the stepper - which is the number to read: between two launches of the
same code these programs' timings differ by 3% (fannkuch against itself, three harness runs: -2.5%, +1.3%, +4.6%).

| workload      | before | after | ratio | instructions            |
|---------------|-------:|------:|------:|-------------------------|
| nbody         |   1602 |  1690 |  1.05 | generated code +4.0%    |
| fannkuch      |   7932 |  7886 |  0.99 | -0.3%                   |
| spectral_norm |   3755 |  3596 |  0.96 | -6.8%                   |
| binary_trees  |   1658 |  1670 |  1.01 | generated code the same |
| fasta         |   1333 |  1349 |  1.01 |                         |
| mandelbrot    |    280 |   201 |  0.72 | generated code -25%     |
| ray_dc        |    928 |   878 |  0.95 |                         |
| ray_nt        |    876 |   831 |  0.95 |                         |
| records       |    750 |   737 |  0.98 |                         |
| scheduler     |    831 |   866 |  1.04 | generated code +0.1%    |

(scheduler over three alternating runs of a second harness: 830 against 835 - the 1.04 is a launch.)

nbody is the one that lost, and it has no int local: 3-5% in both harnesses, `advance`'s generated code 340,670
instructions to 354,178. The plan is the same on both trees - the same seven kept stores, nothing held at any
block's entry - and the extra instructions are spread evenly over every kind of op; at the sites compared line by
line they are register-to-register moves and exchanges. It came in two steps (+2.1% with the first commit, +1.9%
with the write-back call's extra argument and inline tests), and it moves as easily the other way: laying the
call's arm out cold, which changes nothing that executes, made the whole count 1.6% worse again. So: the
allocation of one large loop body around slightly different cold arms. Not explained further than that, and not
fixed - it is a cost of this log, and the first thing to look at next.

## Tests

`test_int_locals.py` mirrors `test_float_locals.py`: results against the interpreter up to and across the compact
bound; which object a name is bound to (copies, large and small constants); a local rebound through `f_locals` by
a generic `__next__`, a callee, a signal handler; raw-index subscripts and their misses; what a callee, `locals()`,
a traceback, a kept frame and a back-edge signal handler see; deopts mid-loop and with locals still deferred; no
leaked boxes; a fuzzer of generated functions (loops, branches, calls that poke the frame).
`test_passes.py` has the forwarding's new rules, each with the case it must refuse.

Mutations, each caught: copies kept raw; large constants fed raw; a boxed feed that leaves its pending bit set;
everything re-read as known; the whole pending word tested by its low half (eight of the ten high-local tests - the
other two have a low local pending too). Not caught on amd64: the single-bit test by its low half (above).

## What it does not do yet

The census's order, none of it started:

1. **Stores it cannot feed** - a third of all stores to int-looking locals: a call's result (168 of them),
   `len()` (about 100), an attribute (39), a parameter. Each needs a guarded unbox at the store - "exactly int and
   compact, else deopt" - which is cheap where the value is then used raw several times, and a storm where it is
   not always an int: feedback at the store, as the binary ops have.
2. **A `for` loop's variable over `range`** (30): today the iterator boxes it and the body unboxes it.
3. **Functions with an exception handler** (76 of 481 locals): refused whole. A handler reads the frame, so each
   protected region's entry and every op in it that can raise is a write-back point; the float locals have the
   same refusal.
4. **`str` and `bytes` subscripts** by a raw index, and slices' bounds (5% of reads).
5. **Bools**: a bool is one of two immortal objects - nothing is allocated and there is nothing to unbox. What is
   left there is an int compare fused with the branch it feeds (today the compare makes the `True`/`False`
   pointer and the branch tests it), and `TO_BOOL` of a raw int.
6. **The identity of a deferred float** (above): giving up raw copies costs mandelbrot its `zr = tr`; keeping them
   leaves `d is e` false where the interpreter says true. The user's call.
