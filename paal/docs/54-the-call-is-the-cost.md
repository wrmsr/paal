# 54. The call is the cost

*2026-11-11. Follows doc 53. The real program's settled request is 13% slower than the interpreter's, the attribute
reads are gone, and the measurement at the end of doc 53 said why: 953 Python calls a request, 673 of them native
entries, each a direct call 43 ns dearer than the interpreter's inline frame push. This log is the work on that:
inlining more of the 673, making the call that remains cheaper, the builtins that are called most, and the compile
queue that has to deliver all of it before a serving process is warm.*

## What HotSpot does, and what of it applies

Guards were never the cost. A guard is a compare; HotSpot's are the same compares. What HotSpot removes is everything
around the operation: the call (inlined, through virtual calls, with deopt as the fallback), the frame (none, or
reconstructed from metadata when something asks), the allocation (scalar-replaced once inlining exposed it), the
memory traffic (no refcounts; values live in registers across safepoints because stack maps tell the collector
where they are). paal has the deopt discipline those rest on - the inline deopt, the storm that names its site, the
cold paths - and inlines some 280 of the request's calls. The other 673 pay a call that pushes an interpreter frame,
copies the arguments into it, looks up the code state, bumps an atomic, checks two recursion limits, links the frame
chain and calls through a pointer. The order of work is HotSpot's: inline first, then make the remaining call cheap,
then the allocations and the memory traffic that the inlining exposes.

## `check.state`: eighty calls a request, refused at TO_BOOL

`check.state(cond, Exc)` opens with TO_BOOL on the condition. The body purity rules admitted a specialized BINARY_OP
or COMPARE_OP (its guard miss the inline deopt) but listed TO_BOOL nowhere, and the specialized TO_BOOL's miss ran
the generic op - a `__bool__` is Python - with no inline-deopt case for a body. Three small things, then:

- a specialized TO_BOOL (`tobool:bool`, `tobool:none`, ...) counts as pure in a body, and `UNARY_NOT` (its operand a
  bool by construction) always does;
- the specialized TO_BOOL's miss inside a body is the inline deopt;
- a body's *pending* rule - ask for the re-tier because a site is still unobserved - covered BINARY_OP, COMPARE_OP,
  CALL and LOAD_ATTR; it covers every hot site now. `state`'s TO_BOOL site was unobserved at the caller's first
  tier-up (the callee's baseline had landed but not yet run), the plan came out impure, and nothing asked again.

With them `check.state(flag)`, `check.state(a is not None and b > 0)` and `check.state(x > 0, ValueError)` splice
at their callers with zero deopts, and the raise still raises from the right frame.

## The known call

The pure cost of a call that is not inlined, measured with a callee that does nothing but cannot be inlined (a try
block), the loop's own cost subtracted:

| | interpreter | JIT before | JIT after |
|---|---|---|---|
| `leaf(x)` | 25 ns | 72 ns | 60 ns |
| `leaf(x, y)` | 28 ns | 76 ns | 63 ns |
| `c.meth(x)` | 28 ns | 69 ns | 61 ns |

The interpreter's 25 ns is `CALL_PY_EXACT_ARGS`: push the frame, move the arguments, keep interpreting - no C call,
no lookup. (With a PEP 523 hook installed CPython refuses that specialization, so the JIT's own callers never get it;
the number is what the interpreter does on its own.) The JIT's 72 were: materialize the window, call `paal_call_py`,
dispatch on the callable's type, check the code's flags, push the frame, copy the arguments, find the code state
through `co_extra`, check the session, the status, monitoring and the tier-up count, then the recursion guards, the
frame link and the native entry - and all of it back out, with `_PyEval_FrameClearAndPop` at the end.

A *known call* is a CALL whose callee feedback named one function's code that takes exactly the arguments passed
(no varargs, keywords or defaults to bind). The plan pins the code and its runtime state's address (created on the
spot if the callee was never entered), and the generated code guards three things - the callable's type is
`function`, its `func_code` is the pinned code, the self slot is NULL or a self as the plan expects - and calls
`paal_call_known`: push the frame, move the arguments, and run it through the pinned code state
(`paal_rt_eval_pushed_frame_known`: the session, status, monitoring and entry checks the hook would make, counting
toward the callee's tier-up as the hook does, else `_PyEval_EvalFrame`). No dispatch, no lookup. Anything else -
another function, a bound-method object, a class - takes the general path. Twelve nanoseconds a call, which is
less than hoped and says where the rest is: the frame push and clear, the two recursion guards, the frame-chain
link, the C call layers and the window materialization are each a few nanoseconds, and none of them goes away
while every call makes a real interpreter frame.

One lesson from its first version, which segfaulted the binding-shapes test: the guard compared the self slot with
zero, and a NULL stack reference on a free-threaded build is not zero - its bits are the deferred tag. `_dflt(x, 2)`
against `def _dflt(a, b=10, c='c')` expects a self and has none; the guard did not divert, the frame got two
arguments for three parameters, and the callee's `return (a, b, c)` built a tuple from a NULL. The guard compares
with the null bits now, and the shapes test is the regression test.

On the real program, settled: `check.state` spliced took the native entries from 673 to 592 a request and the
request from 518 to 505 µs (with `call_stats` counting every entry); the known call took it to 500. Small steps, in
the direction the arithmetic predicts: 592 calls at a dozen nanoseconds each is seven microseconds.

## The queue serves the hottest first

A serving process is slow until its hot path is compiled, and the queue was a FIFO: a function the program touched
once compiled ahead of one it calls a thousand times a second, because it was touched first. The hook now keeps
counting a queued code's calls, and the take swaps the entry with the largest count to the head - the first-compile
queue by its call count, the tier-up queue by its native calls - a scan of a few hundred entries against a compile of
hundreds of milliseconds. The tier-ups-first streak stays. Thirty functions called once each, queued ahead of one
called a thousand times: the hot one is ready while at most a handful of the thirty are.

(The priority is by a clear margin only: an entry jumps the queue when it has been called sixty-four times more
than the head. The first version jumped on any difference, and at threshold 1 a test's function called once waited
behind the dozen pytest internals called a few times each - two tests timed out waiting on `QUEUED`.)

## What a call costs now, and where the rest is

Two experiments on the known call, measurement-only builds reverted afterwards: with the session, status,
monitoring and tier-up checks removed the call measures 51 ns against 60, so those loads are nine nanoseconds; the
rest - frame push, argument copy, recursion guards, frame link, the indirect entry, the callee's prologue and
epilogue, `_PyEval_FrameClearAndPop`, the caller's window stores and result handling - is the other fifty, and the
interpreter does the equivalent of it in twenty-five. The generated code around the call is lean (the guard, four
stores, the call, three loads after); the cost is in C and in the frame itself. Collapsing the checks is a few
nanoseconds for a semantic risk, and pushing the frame from generated code saves the window's double copy and a call
layer - perhaps ten more. Past that lies the architectural step: a call that makes no interpreter frame until one is
asked for.

## pyqbe, identical output

Profiling pyqbe on the biggest function (9,558 IL lines, 1.94 s): the lexer read the text a character at a time
through `_getc` (a quarter of the cumulative time under the profiler), and the bitset's three hot accessors each ran a
cap check (1.6 million calls). The alpha-token, integer and whitespace scans are one regex match each now, the same
characters accepted, and the three accessors carry no check (a Python int set has no bound to violate). 1.94 → 1.82 s,
the assembly byte-identical on every large IL at hand, the differential suites the gate. Bitset iteration is next on
the profile - it shifts a multi-word int per element - but its re-read-every-step semantics are load-bearing
(`phiins` grows the set it iterates), so a word-array representation is the way, not a snapshot; left for a quieter
hour.

## Several compiles at once

The serving process spends 430 seconds of one core compiling before it is warm. The compile is 96% pyqbe and pyasm,
and pyqbe is a transliteration of qbe with qbe's module-global state: one compile at a time in a process. But the
walls between paal, pyqbe and pyasm are text - IL in, assembly out, bytes out - and a text boundary is a process
boundary for free. `install(compile_workers=N)` starts N compile threads, each with a *worker*: a subprocess of this
interpreter running the same text stage (`paal.mir.worker`), fed the IL over a pipe and answering with the bytes.
Nothing in pyqbe or pyasm changes; the text they exchange is exactly what the in-process stage exchanges, and the
test holds a worker's bytes and assembly identical to the in-process stage's. The stage in use is per thread; the
default stays one thread, in-process, which is what every other test runs. A worker that dies is found dead before
the next request and replaced; one lost mid-request answers that compile in-process and the next on a fresh worker;
a stage error (bad IL) comes back as the error the in-process stage would raise, and the worker lives on. Shutdown
joins the threads and closes the workers.

The compile threads share the queue (the take is under the runtime lock, hottest first) and paal's own planning,
which is free of global state - the metadata and failure tables are under the runtime's lock, feedback buffers are
read-only to a compile, each compile's keepalive is its own.

Measured on the HTTP server with the settle survey, four workers against the default:

| | one thread, in-process | four workers |
|---|---|---|
| queue idle after | 432 s, 652 compiles | 110 s, 688 compiles |
| compiles in the first 40 s | ~60 | 413 |
| JIT settled, per request | 520 µs | 516 µs |

The steady state is the same code and the same speed; the process is warm four times sooner, for the same compile
CPU spread over four cores. The remaining lever on the warm-up is the compile CPU itself: how much of those 650
compiles is spent on functions the program barely calls is the next measurement.

Measured with the workers (the call rate of every compiled code over a settled window against its optimizing
compile's seconds): 92% of the compile time goes to functions called between one and ten times a request, 4% to
ones called more, 4% to ones called less. The compile CPU is spent where the program runs; a budget that skipped
cold code would save nothing here, and the warm-up's answer is the workers.

## A getter from another module

The miss classification said `_poll`'s read of `is_ready` took the generic path ten times a request, and `_poll`'s
metadata said the read *was* planned - a splice whose guard missed on every call. The guard: a body that reads a
global required the getter's globals and builtins to be the running frame's, because the body's cache cells refilled
from the frame's dicts and compared the frame's keys versions. `_poll` lives in the sync driver's module; `is_ready`
lives in the pipeline's. They never matched, and never could.

A plan carries the function's own dicts now (pinned): the cells refill from them (`paal_global_cell_refill_in`), the
hit path reads the keys versions from them, and the guard compares the function's dicts with the plan's rather than
with the frame's. A getter or method from any module splices in any reader; a function-call plan, whose function the
feedback does not name (only its code), keeps the frame comparison. Rebinding the global is seen through the cell;
deleting it is the interpreter's NameError, from the getter's frame.

With it, `is_ready` is entered zero times a request (it was eleven), and the entries fall to 582.

## Methods read off a class

`cls._decode(k)` inside a classmethod, `HttpHeaders.unpack(src)` off the class, `ByteStreamBuffers.iter_segments(x)`:
a method-form read whose receiver is a class, itself. The method cache planned nothing for it - its resolver looks
up the receiver's *type*, and the class's type is `type` - so each read was the generic path: a descriptor lookup, a
bound-method object made and freed, then the call. The cache now plans a class receiver (metaclass exactly `type`,
so no metaclass descriptor can win) by identity and the class's version: a classmethod pushes its function and the
class, a staticmethod or a plain function off the class pushes the function and NULL and closes the class. The CALL
behind it is a known call. Rebinding the attribute moves the class's version and the generic path answers.

## isinstance against an ABC

`isinstance(x, Mapping)` nine times a request: `ABCMeta.__instancecheck__` is a one-line Python method around
`_abc._abc_instancecheck`, so each answer cost a Python frame on top of the C check. The builtin-call plan pins
`abc.ABCMeta`, the version at which its `__instancecheck__` is the standard library's, and `_abc._abc_instancecheck`;
the full path calls the C function directly while the class's type is exactly ABCMeta at that version, else the
general check. The answers are the ABC's own - a registered virtual subclass included - and a metaclass that
overrides `__instancecheck__` is not ABCMeta and keeps its override.

## `check.equal` on two strings

A census of the program's `check.*` calls by operand type: `not_none` on pipelines and contexts (92 a request,
all spliced), `state` on bools (80, spliced), `equal` on two strs (7) and on two contexts (3), `not_in` of a handler
in a dict (7). `equal`'s body is `if a != b: raise`, and a COMPARE_OP specialized only on ints, so it never spliced.
A COMPARE_OP whose feedback saw str on both sides is `scmp:eq` / `scmp:ne` now: two exact-type guards and
`_PyUnicode_Equal`, C only, the bools immortal - pure in a body, its miss the inline deopt. The identity compare of
two objects whose types keep `object`'s comparison, and `not_in`'s CONTAINS_OP on a dict, are the same shape of
work and the next two entries on this list.

## What the pyqbe context refactor needs

pyqbe keeps qbe's globals as module globals - eleven modules, some thirty-five of them, counted by `global`
statements and column-zero assignments: `parse.py` (the input, position, lookahead token, block table, block count,
line number, result class: eleven), `rega.py` (the register-use mask, the temp and memory tables, the slot cache:
seven), `spill.py` (five), `emit.py` (the float-constant stash, the current block: four), `load.py` (three),
`util.py` (the target `T`, `options`, the current function, block and instruction), `main.py` (the output sink and
debug flags), `check.py` (the line number and input path for errors), `gvn.py`, and the two targets' `emit.py`
(the ABI id counters). That is why one process runs one compile at a time through it, and why the compile workers
are subprocesses.

The refactor is mechanical and the user has called it inevitable: a `Qbe` context object carrying those fields,
created per compile, passed as the first argument through every pass's entry point (`parse`, `fillrpo`, `fillpreds`,
`filluse`, `ssa`, `copy`, `fold`, `simpl`, `spill`, `rega`, `emitfn`) and down to the helpers that touch the state
- `_getc`, `_lex`, `newtmp`, `newblk`, `emit` - with `util.T` and `util.options` as fields too. Its tests are the
suites that already exist: the differential corpus byte-identical before and after, and a new one compiling two
functions on two threads at once and checking each against its single-threaded assembly. With it, the compile
threads share the process again, the workers go, and the label counter that made a worker's assembly text differ
from the parent's becomes the context's.

## Constructors spliced

The `ref` getter's hot path, in the program, is its cold tail: `IoPipelineHandlerRef(_context=self)` twelve times a
request, each a class call through the general path - the dispatch, the allocation, a frame for `__init__`, the
native `__init__` entered. A class call is now a *constructor splice* when the class is plain (metaclass `type`,
`object`'s `__new__`, the generic allocator, not abstract, no finalizer - the runtime checks) and its `__init__` is a
plain function whose body only stores into the fresh instance: the call site guards the class by identity and
version, allocates the instance with the class's own `tp_alloc`, binds it owned as the body's `self` and the arguments
as borrows - positional or keyword, keyword-only parameters included, bound by name at planning - splices
`__init__`'s body, and the instance is the result. The body's stores go through the attribute-store cache as
CPython's `STORE_ATTR_INSTANCE_VALUE` would, the value's reference duplicated for the instance to own; they are pure
because a fresh instance's old value is NULL, so no `__del__` can run. A deopt anywhere in the body releases the
half-built instance (no finalizer) and the interpreter constructs the real one; the class changed under the plan
misses its version and the general call constructs.

Two things had to come with it. Keyword calls recorded no callee feedback (the record was emitted for plain CALL
only), so a keyword-called class was invisible to any plan; they record now, and only the splice consumes those
sites. And `IoPipelineHandlerRef.__init__` reads a *property* of its argument (`_context._pipeline`): property
splices existed at the top level only, so a body carries its own now - the getter planned from the body's feedback,
specialized within the same budget, spliced inside the body, its miss the inline deopt.

## The C call

The per-function comparison against the interpreter (the wrapped real program: 491 µs interpreted, 575 µs under
the JIT, both with wrappers) put the losses in the HTTP parsing and header code - `_HeadState.decode` 87 → 112 µs
for one call, `HttpHeaders.__init__`, `_make_head`, `parse_message` each a few µs - code that is loops over small
collections and calls into C: `.append`, `.get`, `.find`, `.decode`, `.lower`, `sorted`, `tuple`. A micro-benchmark
of exactly those shapes measured each such call at +25 to +67 ns against the interpreter. Not the dispatch: the
helper already called a METH_O or METH_FASTCALL function directly; the window was closed slot by slot in C; the
helper's prologue, its chain of callable-kind tests and the interpreter's cache lookups each took their few
nanoseconds. CPython does not pay them: `CALL_METHOD_DESCRIPTOR_O`, `CALL_BUILTIN_FAST` and their siblings read the
callable's type and its method definition's flags and call the C function from the instruction itself.

The optimizing tier does the same now. A CALL whose callee feedback saw a builtin function or a bound builtin method
with NULL below it, or whose window came from a method-form LOAD_ATTR (a method descriptor with its receiver below
it, as the method cache pushes, or the bound method the baseline's generic read made), emits CPython's guards in
place - the callable's type, for a descriptor the receiver's type equal to the descriptor's own, the PyMethodDef
flags exactly METH_O, METH_NOARGS, METH_FASTCALL or METH_FASTCALL | METH_KEYWORDS, the C-stack check before the
one-argument and no-argument shapes - and calls the function pointer loaded from the method definition with the
arguments borrowed from the window, which stays live across the call. Nothing is pinned: a bound method made fresh at
each call still takes the direct path, and any other shape is the general call, inline. The window is closed as a
call's is; NULL is the ordinary error edge.

Measured in a loop with the first settled round discarded (a function re-tiers once more after its first compile,
and the round that catches it is noise: 58 to 124 ns for identical copies), `d.get(k)` is 88 ns interpreted and 60
under the JIT, `s.find(k)` 90 and 62 - each had been 118 and 101. The C call is cheaper than the interpreter's now.

## Where the loss is: the footprint

With the call path largely dealt with, the real request still ran at ~485 µs under the JIT against 444
interpreted, and two experiments said the remaining loss is not in any one plan. Keeping one planner out at a time
(a diagnostic script monkeypatching the compiler, each variant settled and measured): nothing of the call work -
inlining, properties, known calls, constructor splices, direct C calls - moves the settled time by more than the
noise; only the attribute and store caches (+45 and +27 µs without them), the method cache (+9 %) and the int/float
specializations (+10 µs) hold measurable ground. Keeping one module's functions in the interpreter at a time: the
JIT wins clearly on the pipeline core (+79 µs without it) and the stdlib (+42), loses a little on the HTTP parser
(−12 µs), and everything else is within noise. The loss is diffuse.

What is not diffuse is the code. After settling, a request enters 238 compiled codes whose machine code totals
3.1 MB, for 80 KB of bytecode: a 39× expansion (`_HeadState.decode`: 84 KB for 1550 bytes). The interpreter's
whole loop fits in the instruction cache; a request through 3 MB of once-executed code misses it at every turn.
This is the HotSpot lesson in its other form: the compiled code's footprint is a cost, and code run once per request
pays it in full.

Two things follow. The hot path is now laid out contiguously: a guard's miss, a generic fallback, a deopt, an error
pad - every cold block - is rendered after all the hot blocks (the MIR carries the mark; every block ends in its own
terminator, so the order is layout only), so the lines a hit touches hold hit code. And the expansion itself is the
next target: the inline reference-count sequences, the per-site generic fallbacks, the pads.

An aside the per-module experiment produced: with the eval-frame hook installed, an interpreted Python-to-Python
call costs twice what it does without it (fib(22): 2.8 → 5.7 ms) - CPython's `CALL_PY_EXACT_ARGS` and its siblings
deopt under PEP 523 (`_CHECK_PEP_523`), and each call recurses into the C evaluator through the hook. At steady state
this program's request enters nothing through the interpreter any more (every code it runs is compiled), so the tax
is warm-up's; it is also why "JIT everything cheaply" is the baseline tier's job.

## A raise elided

The census counted 25 exceptions raised and caught per request - `try: del self.__caches except AttributeError:
pass` six times, `try: cps = self._completion_state except AttributeError: return False` four, a `KeyError` in
`add_must` three, and so on - and a raise-and-catch costs about a microsecond in either tier (the exception object,
its traceback, the handler's match): some 25 µs of a 444 µs request, control flow written as exceptions.

The absent-attribute case is now elided when the handler has exactly the shape the program uses: `PUSH_EXC_INFO;
LOAD_GLOBAL AttributeError; CHECK_EXC_MATCH; POP_JUMP_IF_FALSE; POP_TOP; POP_EXCEPT ...` - nothing between the match
and the POP_EXCEPT that could see the exception (`pass`, `return False`). An instance-value read already guarded by
the attribute cache, or a delete planned the same way (generic setattr, the name in no class of the MRO, in the
type's inline values), finds the slot NULL: instead of the generic op raising into the landing pad, the code reads
the handler's own `AttributeError` through its global cache cell and compares it with the builtin (a rebinding, or
an empty cell before the handler has ever run, raises for real), then does exactly the pad's work without the
exception - unwinds to the handler's level, pushes the faulting offset if the handler wants it, pushes the handled
exception as it stands (PUSH_EXC_INFO's prev_exc, exc_info itself untouched since nothing is being handled) - and
enters the handler body at its POP_EXCEPT, which restores that same value. The body sees what it would have seen;
`sys.exc_info()` around the call is unchanged; no object is made. The `KeyError` shape (`d[k]` with a body that
constructs an entry) stays: its handler body runs Python that would chain `__context__` to the exception.

## A feedback word that lied by allocator luck

The direct C call's test file failed only under a loaded machine, always on a bound-method shape, always with the
CALL site read back as polymorphic. The baseline's generic method-form LOAD_ATTR binds the method - a fresh
`builtin_function_or_method` at every read - and the callee feedback recorded the *object's* address: the same
address when the allocator handed the freed one straight back (every quiet run), a different one when anything else
allocated in between (every loaded run, and much of the real program, where the site then read as polymorphic and no
direct C call was planned). The word now records the method definition's address (PyCFunctionObject.m_ml: static,
8-aligned, the bit still free), and the known builtins are keyed by theirs. A feedback word must name something
that outlives the call.

## Where the block ends

The real request (`bench_real http_ping`, settled, no instrumentation), interpreter 444 µs:

| state                                              | µs/request | vs interpreter |
|----------------------------------------------------|-----------:|---------------:|
| block start (docs/53 end)                          |      ~500  |         1.13×  |
| + direct C calls, stores over class defaults       |       485  |         1.09×  |
| + hot/cold layout (not yet reaching the machine code) |    489  |      (noise)   |
| + elided AttributeError raises, the feedback fix   |       472  |         1.06×  |
| + the cold layout honoured end to end              |       407  |         0.92×  |
| + one LOAD_GLOBAL form per site                    |       400  |         0.90×  |
| + super().method resolved to the pinned method     |       392  |         0.88×  |

Native entries per request 673 → ~560; generic ops in the optimizing tier 470 → 340 per request (costly kinds);
generic STORE_ATTR 123 → 18; raise-and-catch 25 → 13; settle 402 s on one compile thread, ~110 s with four workers.

The layout's first measurement was a null result for a plumbing reason, found only by reading the emitted asm
against the IL: the runtime-op expansion pass rebuilt every block without its cold mark, and pyqbe - as qbe does -
relinks the blocks in reverse postorder before emission, so the IL's order was never the machine code's. Now a cold
block renders with a `.cold` suffix on its label (every reference too: jumps and phi predecessors - the text wall
carries the hint as plain label spelling), the expansion pass carries the mark, and pyqbe lays `.cold` blocks after
every other block of the function - an extension over qbe, invisible to its reference tests. With the hot path
actually contiguous the request fell from 472 to 407 µs: under the interpreter's 444 for the first time, and the
footprint theory confirmed in the one way that counts.

The static census had put a quarter of the generated code in LOAD_GLOBAL, 190 instructions a site: both of
CPython's forms - the name in the module's dict, or absent there and in the builtins - were emitted at every site,
each with its own dict guards and entry read. CPython's specializer picks one per site, from where it finds the
name; the optimizing tier does the same now. The runtime finds the functions running the code (its referrers; all
must share one pair of dicts, since a code object can back functions of different modules), looks each name up,
and hands the compile a form per site; the code carries that form's hit path alone, and the other form's cell state
- the name moved between the dicts since - is a deopt, so a site that keeps doing it storms into a recompile with the
new form. The baseline has no cells of its own to learn the form from, which is why it is looked up and not read
back. 407 → 400 µs.

The census's remaining fixture, `super().__init__()` at 32 a request (every constructor of a class with a base),
went through a helper that built the super object and then bound the method: two allocations and a lookup. The
optimizing tier resolves it as CPython's `LOAD_SUPER_ATTR_METHOD` would and one step further: from self's one
observed type T, the class is the one of T's MRO that owns the code being compiled, the answer is the first `name`
after it in T's MRO - a method descriptor: a function, a slot wrapper such as `object.__init__`, a C method - and
it holds while `super` is the builtin, the class is that one and T's version stands (a base's dict changing
invalidates it). The pair pushed is (method, self): no super object, no bound method, and the CALL that follows
sees the plain function the known-call and inline plans already know. 400 → 392 µs.

What the block established, beyond the mechanisms: the loss that remained before the layout was diffuse. No single plan buys or costs
more than a few µs; the interpreter-fallback experiment finds the JIT ahead on the pipeline core and the stdlib and
behind only on the HTTP parser; the footprint is 39× the bytecode and the layout alone does not move the time.
Three things look like the next levers. The static census of the generated code puts a quarter of it in LOAD_ATTR
(100 instructions a site) and another quarter in LOAD_GLOBAL (190 a site): the hot paths of both want a hard look
against CPython's dozen-instruction specializations. The parser's big functions compile in 1.5–3.8 s each (pyqbe on
15k-line functions), which the re-tier's cost gate then refuses to recompile, so their held-back plans stay held
back: compile speed is now a code-quality limiter, not just a warm-up one. And the C-stack hook tax (an interpreted
call twice as dear under PEP 523) argues again for compiling everything that runs, early and cheaply.

A test the layout work shook loose: `test_float_locals.py::test_no_boxes_leak` passed in the parallel suite and failed run alone, at the commit before this work too, by a few hundred to a few thousand allocated blocks over six thousand calls. Consecutive windows of five thousand calls of the worst shape grew by 18125, 3327, 175, −258, −1 and 1654 blocks: not a leak's line. tracemalloc attributed every growing allocation to pyqbe's parser and the MIR renderer - the compile thread at work inside the window, re-tiers the window's own calls arm, including compiles begun before the window (the compile counter counts starts). No box leaks; each window now starts from an idle JIT and is discarded if a compile started inside it, as the refcount tests do.

With the cold blocks laid out last, the static census can be read as a hot-path census (a site's lines now stop at
the next site's; the cold tails land on the function's last marker): LOAD_ATTR 54 instructions a site (was 101),
LOAD_GLOBAL 94 (was 192), CALL 82 (was 92), 465k instructions of hot code where 977k were emitted. Those three are
still the places to shrink: CPython's specialized LOAD_ATTR_INSTANCE_VALUE does the same guards in about thirty.
