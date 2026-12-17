# 48 — unboxed float locals, float division and power, and the first real program

This stretch:

- found and fixed a subscript guard bug that sent every small index but 0 down the slow path;
- added float `/`, `**` and comparisons to the specializations;
- kept float locals as machine doubles (deferred float locals);
- fixed two pyqbe problems on the way;
- wired in the first real program, `x/http_server_ping_sync.py`;
- started CAVEATS.md, a living list of where paal can be told apart from the interpreter.

## The subscript index guard

The specialized subscript (doc 45) checks its index is a non-negative compact int with `lv_tag <= 8`. CPython's
`_PyLong_IsNonNegativeCompact` masks the immortality bit first: a small int (-5..256) carries it, so every small index
but 0 failed the guard and took the generic path, or deopted in a carried loop. `xs[1]`, `v[2]` - nbody's whole inner
loop - never hit the fast path. Masked now; `test_small_indexes_take_the_fast_path` checks a carried loop reading
`xs[1]` and `xs[2]` never deopts, and fails against the old guard.

## UNPACK_SEQUENCE on lists

CPython's UNPACK_SEQUENCE_LIST: an exact list of exactly the expected length, read under its lock taken without
blocking (`paal_unpack_list`); contended or another length goes the generic way. `test_unpack.py` checks shapes
against the interpreter, that the items are new references, a carried loop, and a list resized by another thread.
Negative controls - stealing the items, skipping the length check - fail three tests each.

## Float division, power and comparisons

- `/` on two floats, or a float and a compact int: the machine division. A zero divisor (either sign; tested by its
  bits, since a 0.0 constant would need a data section) misses, and the interpreter raises.
- `**`: float_pow's plain case - both finite, the base positive and not 1, the exponent nonzero - through libm's `pow`,
  its range error adjusted exactly as float_pow adjusts it (`paal_float_pow`). Every other case, and an overflow, comes
  back NaN (which the plain case cannot produce) and misses.
- Comparisons: CPython's COMPARE_OP_FLOAT. QBE's ordered compares give `<`, `<=`, `>`, `>=`, `==` (false against a NaN),
  its unordered-or-unequal `!=` (true against one). A compact int against a float is exactly a double.

All three run on the register-mode vstack, so an unboxed operand stays unboxed. `test_float_ops.py` checks them against
the interpreter on signed zeros, infinities, NaN, subnormals, overflow, ints and bools.

Two pyqbe problems surfaced:

- amd64 instruction selection rejected a float `div`: the port lost QBE's `if (KBASE(k) == 1) goto Emit`. A bug, fixed.
- amd64's float subtraction into its subtrahend's register negates first, reading a sign mask from a data-section
  constant, which jitted code cannot carry. A new opt-in option, `textonly`, routes it through the reserved xmm15 as
  division already does. paal always sets it; the differential tests do not, so pyqbe stays byte-exact with QBE.

## Deferred float locals

`dx = x1 - x2` used to box a new float into the frame every time, and each later read of `dx` checked its type and
loaded the double back out. Now, in the optimizing tier, a float local is kept as a double in a per-invocation home.
Its bit in a pending word is set while the frame slot holds a stale box.

Two facts are kept apart:

- **The home holds the value** (a compile-time fact per program point). Reads take the double. The homes analysis
  computes it per block entry, as what holds on every path in, iterated to a fixpoint.
- **The frame slot is stale** (the runtime pending bit).

A STORE_FAST keeps its local as a double when the value on top is a double: right after a specialized float op, a
float constant (read from the constant object, since a 0.0 immediate would need a data section), or a read of a local
whose home holds its value (`zr = tr`). Any other store is ordinary, and the frame holds the value again.

The frame is brought up to date wherever it could be observed:

- **before any operation that can run Python** - a call, a generic operation - so a callee reading its caller's frame
  sees current values;
- **on every deopt and on an exception leaving the frame**, so the interpreter, tracebacks and debuggers see them;
- **at the back-edge's pending work** and before FOR_ITER's generic `__next__`;
- **at a block's end, for a local read later at a successor that does not hold it** - that successor reads the frame;
- **on return, only if the frame has a frame object** (`sys._getframe()`, a traceback): otherwise nothing can see it.

Python that ran may have rebound a local through `f_locals`. So after an operation that runs it and goes on - a call,
GET_ITER, the back-edge's pending work, FOR_ITER's generic `__next__` (both its outcomes) - each local the code after
relies on is read back from the frame into its home, guarded; a local no longer a float hands the frame to the
interpreter at the next instruction. That keeps the homes valid across a loop's header, its back-edge and a call.

A read of a held local pushes its double only if the value reaches an op that takes a double - a float op or compare,
a store keeping a local as one - before anything materializes the operand stack. Otherwise the local is written back
(if pending) and the frame's box pushed: in spectral_norm's `s += eval_a(i, j) * u[j]` the global load and the inlined
call before the `+=` would box `s` onto the stack anyway, a second allocation per iteration besides the write-back the
call needs (0.80× before this lookahead, 0.63× with it). Either choice is correct; the lookahead is only about speed.

A local dead at a block's end stays as it is, its bit set: an iteration's temporary like nbody's `dx` is never boxed at
all. A read never sees its stale slot, because a dead local is not read before it is stored again.

The ops a held local passes through without being written back are those whose every path runs no Python that could
look at the frame, or that write back themselves on such a path: stack shuffles, branches, jumps, specialized float and
int arithmetic and comparisons, TO_BOOL, the specialized list and tuple subscripts, UNPACK_SEQUENCE. Their misses deopt
when a home is relied on; otherwise they write back what is pending and take the generic path.

Write-backs on a side path - a deopt, the frame exit - call `paal_spill_floats` once if any bit is set, which boxes
every pending local and keeps a pending exception. The first version gave each local its own conditional block at
every deopt and miss path, hundreds of cold blocks in nbody's `advance`, and was slower than not deferring at all
(nbody 0.55× against 0.51× with it off). One word and one call per site fixed it.

Fail-closed: only plain `LOAD_FAST` reads and `STORE_FAST` writes may touch a candidate, and only in functions with no
exception handlers that are not generators. Locals 0-63, one bit each. A STORE_FAST the analysis counted on finding a
double that finds anything else aborts the compile (the baseline keeps running).

`test_float_locals.py` checks each way of looking and each way back:

- a callee reading its caller's frame, `locals()` after the loop, a traceback after an error raised in the jitted code;
- deopts mid-loop and right after a loop (the interpreter's `locals()` must see what was still pending);
- a frame object kept past the return, a signal handler at a back-edge;
- rebinding through `f_locals` by a callee, by a custom iterator's `__next__` (mid-loop and in its StopIteration call)
  and by a signal handler at the back-edge;
- results against the interpreter, mandelbrot-shaped loops of constants and copies included, and no leaked boxes.

A small fuzzer generates loops over float locals - assignments, copies, constants, branches, division - with calls
that record their caller's float locals and sometimes rebind one, and checks them against the interpreter on inputs
that stay floats, deopt or raise (12 seeds by default; 40 swept clean). Half its locals start from a parameter: from a
constant the frame slot is still empty, and a missed write-back is caught by the re-read after the call, which finds
it empty and hands the frame to the interpreter - correct, so invisible to the comparison. With parameters, dropping
the write-back before a call fails 3 of 40 seeds, dropping the re-read after it 2.

The glue fuzzer, swept at 80 seeds with its chaos and threads variants, stays clean (166 passed).

Negative controls, each failing at least one test: no write-back before an operation that can run Python (3 fail), on
a float operation's deopt, on return with a frame object, for a local at a block's end, through the carried-loop
flush; no re-read after a call, after the pending work, after a generic `__next__`, on its exhausted path; and a wrong
value for a float constant.

## Results

`python -m paal.tools.bench game`, opto/ceval (below 1.00× is faster than the interpreter):

| game          | doc 45 | now   | from                                                                 |
|---------------|--------|-------|----------------------------------------------------------------------|
| nbody         | 1.03×  | 0.38× | the index guard (0.55×), `/` and `**` (0.51×), float locals          |
| fannkuch      | 1.02×  | 0.89× | the index guard                                                      |
| spectral_norm | 0.85×  | 0.61× | the index guard (0.75×), `/` (0.63×), float locals                   |
| binary_trees  | 1.06×  | 1.00× |                                                                      |
| fasta         | 1.08×  | 1.03× | (noise: see below)                                                   |
| mandelbrot    | 0.42×  | 0.07× | float compares and float locals across the loop                      |
| ray_dc        | 0.40×  | 0.43× |                                                                      |
| ray_nt        | 0.31×  | 0.33× |                                                                      |
| records       | 0.91×  | 0.85× |                                                                      |
| scheduler     | 1.13×  | 1.12× |                                                                      |

fasta measured 0.99-1.24× across runs of the same code this stretch, and 1.13× at the stretch's starting commit when
rebuilt and measured today: its noise is wider than any change here.

mandelbrot's inner loop no longer allocates at all: `zr`, `zi` and `tr` stay doubles across iterations, the escape
test is an IEEE compare, and `i` is a compact int. It now runs like the numeric microbenchmarks (float_loop 0.05×).

The glue, glue2 and numeric suites held their doc 44-45 numbers within run-to-run noise, with one to watch:
make_objects measured 0.75× and 0.80× this stretch against doc 45's 0.72×. It has no float locals and touches none of
the new specializations, so I could not attribute it.

## The first real program

`x/http_server_ping_sync.py` is a synchronous HTTP server on omcore's pipeline I/O stack. omcore is a dev dependency
for these targets only; paal itself has none. `python -m paal.tools.bench real` drives the server's own
per-connection path - driver, HTTP decoder, ping handler, encoder - over in-process socket pairs: each request
written to one end, the other end's driver run to completion. No listening socket, no second thread.
`test_bench_real.py` runs it under the JIT for 40 seconds at threshold 20, every response equal to the interpreter's,
and checks the ping handler compiled. Both skip without omcore.

A first look, after two minutes of requests at threshold 20:

- 204 functions compiled, every one at baseline; none had reached the optimizing tier, and the compile queue was still
  not empty;
- two refused, both generators (`ByteStreamBuffers.iter_segments`, a generator expression in `HttpHeaders.__init__`);
- no deopts;
- 818 µs per request against the interpreter's 482 µs: the baseline tier is slower than the interpreter, and that is
  where everything still runs.

The JIT thread is the bottleneck. The compiler is pure Python and takes about half a second per function, every
function crossing the threshold queues a baseline compile, and a tier-up request waits behind all of them. On the
benchmarks, a few dozen functions, this never showed. Options, none tried yet:

- serve tier-up requests before first compiles - the code already proven hot. The queue is FIFO on purpose: a caller's
  tier-up waits for its callees' first compiles, whose recorded feedback inlining specializes from. The bounded re-tier
  (doc 33) recompiles a caller whose callee had not recorded yet, which may make relaxing that safe (done in doc 49);
- a higher threshold for the first compile, so only code that stays hot is compiled at all;
- profiling the compiler itself.

## A wrong operand in spectral_norm, once - found and fixed

The last full-tree run of the stretch failed once in `test_whole_programs_compile_for_every_arch[spectral_norm]`:
running `work` under the JIT, `at_times_u`'s `s += eval_a(j, i) * u[j]` raised `TypeError: can't multiply sequence by
non-int of type 'float'` from the interpreter. A deopt had handed it an operand stack holding the list `u` where
`u[j]` belonged.

The cause was in the specialized subscript's miss path. With a float local held across the op (`s`, re-read after the
call), the miss writes the pending locals back and deopts - the block ends in a `ret`. The code after it then emitted
the usual `jmp after` for the generic path, and the MIR builder silently replaced the block's terminator with it. On
any guard miss, control went on past the subscript with `u` and `j` still on the stack, and `*` saw the list. The miss
itself is rare in spectral_norm (a racing read, most likely a `_Py_TryIncrefCompare` failure under load), which is why
it showed once.

Reproduced deterministically with a short list (IndexError expected, the TypeError got), then fixed in two layers:
the miss path reports whether its path goes on, and the builder refuses a second terminator or an instruction after
one. A compile that does that now fails, and the code that was running keeps running, instead of being wrong. The
hardening found no other such site in the tree.

## Next

For real code, the compile queue above comes first: until the HTTP server's hot path reaches the optimizing tier,
nothing else here shows on it.

From your answers to doc 46:

- **Weak references don't need refusing.** A virtual record can only be weakly referenced by passing it to
  `weakref.ref()`, a real call, which is already a materialization point. A class that supports weak references
  materializes with an empty weakref slot, like any new instance.
- **`__del__`**: refused for now; nothing in the design closes the door.
- **Non-frozen dataclasses** count when they never escape: a field store to a virtual is a field update. Bone-stock
  dataclasses only (no `__setattr__` override), recognized structurally.
- **`__post_init__`** that uses `self` only to read fields can be inlined, raising or not.
- **`dataclasses.replace`** as an intrinsic for classes with the generated `__init__`.

For float locals:

- **Inlined calls.** A pure inlined call still writes back what is pending and re-reads after, as if it could run
  Python; the ray tracers' vector methods are such calls.
- **Loop carry and float locals overlap.** Carry keeps a loop's locals bound before it unboxed with its own flush
  points; the homes analysis now covers the same ground and more (any op the locals pass through, not only the region
  whitelist). Folding carry's float locals into it would leave one mechanism.
- **Ints.** The same machinery would keep compact-int locals unboxed.

`make check` clean. Full tree (`make test-par`): 2476 passed, 130 skipped, 8 xfailed.
