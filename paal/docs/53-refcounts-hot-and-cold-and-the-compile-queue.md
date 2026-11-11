# 53 — refcounts hot and cold, and what the compile queue is made of

A four-hour chunk on the compile-time side of the real program, under a replanted flag: the only native code in paal
is `_rt`, the walls stay, and pyqbe and pyasm may be sped up only where the output stays byte-identical. Doc 52's
assessment said 96% of the JIT thread is the two walls and 63% of the IL they are fed is the inline refcount
expansion; this entry works on what they are fed, then on the queue's policy, then on the real program's reads.

## The refcount expansion, split hot and cold

An inline Py_DECREF was CPython's fast path spelled out: tag test, immortal test, thread-id test, local decrement,
zero test, two cold calls at the leaves - six or seven blocks and four branches per close, and pyqbe's register
allocator walks every one. The expansion (`paal/cpy/expand.py`) now keeps inline only the one case that is nearly
always true in hot single-threaded code - the object owned by this thread with a count that neither drops to zero nor
is immortal, as one fused test (`ob_tid == tid` and `local - 2 <u immortal - 2`) and a store - and sends every other
case to CPython's own `Py_DecRef` / `Py_IncRef`, which dispatch exactly as the arms did. Three blocks and two branches
per refcount op; what runs in the common case is unchanged; the try-increfs (the attribute caches' reads) take the
same shape around their helper. The fused `and` of two compares feeding a branch is the one shape qbe lowers to
`testl mem, reg`, an operand order pyasm had no encoding for: added, with the bytes checked against GNU as.

## Arguments are borrows

An inlined body's arguments were owned dups of the caller's window - an incref each on the way in, a close each on
the way out - for a window that is untouched through the body and outlives it. They are borrows now (the tag bit
set), and a local the body never rebinds is not closed at all; one it may rebind holds an owned value after that and
is closed as before (a borrow still there is a no-op close by its tag). The property read's owner is a borrow the same
way. The known-tag pass then folds the body's own dups of these and their closes statically.

## Cold paths close with one call

Block attribution on the biggest function (`_outbound`, 615 bytecodes, 1,674 blocks after the split): 683 blocks were
closes, and 390 of them the maybe-NULL close of exception landing pads - every may-error call's pad unwinds the live
window slot by slot, three blocks a slot, on a path that almost never runs. A pad, and an inlined body's deopt, now
close their slots with one call into the runtime (`paal_close_slots`: NULL each slot, then close it - the close
discipline unchanged).

Measured the same way each time (the HTTP server, 110 seconds, every compile's IL counted): an optimizing compile
averaged 2,950 IL lines at the start of the chunk, 2,714 after the hot/cold split, 1,715 after the cold closes - 42%
less - and pyqbe's cost per line stayed at 0.25 ms, so the queue got through 223 compiles in the window where it had
got through 154. Of the biggest function's blocks, `SrXClose` fell from 390 to 75.

## The queue's policy

A compile that took the JIT thread more than a second (`_RETIER_MAX_COMPILE_S`) is not re-armed for the bounded
re-tier and does not wait on its unresolved callees: `_outbound` was compiled four times in 150 s for a spliced body
that cannot return 15 s of the thread. The compile's cost is in the metadata (`compile_seconds`).

## The real program's reads

`check.state(a and b)`: the `and` branches before the CALL, so the pair's consumer was in another block and the
fusion refused it. The consumer search follows the argument computation across blocks now - every path must reach the
same CALL with nothing reaching into the pair, no back-edge, no exception edge - and `_inbound`'s second `check.state`
(1.1M generic reads a minute) is fused.

Then the getters that led the miss list, `_pipeline` and `_p`: `return check.not_none(self.__ref())`. Four things an
inlined body could not do, each now a body feature with the body's own feedback behind it:

- **a weakref's call.** `self.__ref()` is a CALL of no arguments whose callable is a weakref. CALL feedback recorded
  such a callable as polymorphic; it records an instance callable's type now (`INSTANCE_BIT`), and a body's CALL whose
  callable stayed exactly `weakref.ref` lowers as a type guard and one call into `_rt` (`paal_weakref_call`:
  `PyWeakref_GetRef`, the referent or None, no Python runs), a miss the inline deopt. Pure.
- **the method form of an instance value.** `self.__ref()` reads `__ref` in the method form; a body's instance-value
  read in that form now pushes CPython's NULL above the value, and the body-admission rule that refused the method
  form outright is gone (anything else in that form leaves the body impure, so it is never spliced).
- **the fused method read inside a body.** `check.not_none` is the plain-form read fused with its PUSH_NULL (doc 52),
  planned for the body from the body's own feedback: the body carries its method cache and fused PUSH_NULLs, a miss
  inside a body is the inline deopt, and the CALL the pair feeds gets a nested *method* plan (`not_none`'s body, its
  raise the cold path) rather than the bound plan the CALL's own feedback would have given.
- **the body's globals.** A getter's body reads `check` through a global cache cell of its own, as a call's body does.

With them `return check.not_none(self.__ref())` splices at the read: zero deopts over the probe's calls, references
balanced, a dead referent answering None, and a raise inside the check carrying the getter's frame in the traceback.

The `ref` getter (18 generic reads a request) is the same ingredients plus two walrus temporaries:

```python
if (ref_ref := self.__ref_ref) is not None and (ref := ref_ref()) is not None:
    return ref
ref = IoPipelineHandlerRef(_context=self)      # cold: a class call with keywords, a STORE_ATTR
...
```

A body was refused any local beyond its arguments. Its locals live in the scratch frame now: NULL at entry, each
stored at most once (a second store would close a value the body made - a `__del__` is Python), released with the
rebound arguments at the end, and by the deopt's one `paal_close_slots` call over the whole frame. The dead referent
takes the cold tail through the deopt once; the rebuilt reference is answered from then on; the counts balance.

And `is_ready` (11 reads a request): `return self._state is IoPipeline.State.READY` - a global, then two reads whose
receiver is a class, itself (the second an Enum class, so its metaclass is guarded too). A body's class-receiver reads
are planned exactly as a caller's are (doc 52), from the body's own feedback, with the inline deopt as the miss.

That leaves, of the real program's 211 generic reads a request, the ones no cache can answer: `ref` (18) runs its cold
tail nearly every time - the reference it hands out is not kept, so the weakref is dead at the next read and the
getter constructs - and `__init__`'s `hty.inbound` (10), whose receiver is a different handler class each time.

## The numbers

The same settle survey as doc 52's (the HTTP server under the JIT until the compile queue has been idle for three
ten-second windows, then per-request windows on the settled code), run on this machine before and after the chunk:

| | doc 52 | now |
|---|---|---|
| queue idle after | 744 s, 743 compiles | 432 s, 652 compiles |
| IL lines per optimizing compile | 2,950 | 1,715 |
| interpreter, per request | 444 µs | 458 µs |
| JIT settled, per request | 525 µs | 520 µs |
| ratio | 1.18× | 1.13× |
| generic LOAD_ATTR reads per request | 211 at 82 sites | 92 at 43 sites |
| deopts per request, whole run | – | 0.05 |

Read it honestly: the queue settles 40% sooner and the generic reads halved, but the settled request barely moved -
the interpreter's number drifted up between the runs more than the JIT's came down. A generic read costs tens of
nanoseconds; a hundred of them were a few microseconds of a sixty-microsecond gap. The attribute forms were worth
finishing (they are what lets bodies splice at all), but they were not where the time was.

A micro-benchmark of the remaining structural suspect, a Python-to-Python call that is not inlined (a callee with a
loop, called from a counted loop; the loop's own cost subtracted):

| | interpreter | JIT |
|---|---|---|
| the loop alone, per iteration | 37 ns | 8 ns |
| a call, on top | 163 ns | 206 ns |
| a method call, on top | 163 ns | 204 ns |

The JIT's direct call (doc 45: the frame pushed by the caller, the callee's entry taken without the hook) is still 43
ns dearer than the interpreter's inline frame push - the C recursion, the code state lookup, the entry's prologue. The
real program makes a few hundred Python calls a request, most of them now inlined; the ones that are not cost it
something like ten microseconds. The rest of the gap has no name yet, and the next step is a sampling profile of
the settled program against the interpreter, function by function.

## A body read in flight

The class-receiver getter test failed one run in four, with the plan refused and no re-tier asked for. The body
planner marks a plan *pending* - ask for the bounded re-tier - when a site it needs is still unobserved, but only
for BINARY_OP, COMPARE_OP and CALL sites; a body's own LOAD_ATTR reads (new in this chunk) were not on the list, so
an unobserved one left the body impure for good. And unobserved it could be: the getter's first native run writes its
sites in order, and between its first read and its class-receiver reads it fills a global cache cell - the tier-up
compile of its caller, reading the getter's feedback buffer meanwhile, saw the first site written and the rest not.
The rule now covers LOAD_ATTR; the compile marks itself pending and the re-tier finds the sites observed.

## A storm names its site

The wrapper's first version did `st[1] += time.perf_counter_ns() - t`: two 61-bit ints subtracted at a site the
feedback had seen as int. The optimizing tier's int fast path guards both operands compact (|value| < 2^30) and unboxes
them; a miss cannot produce an unboxed value, so it deopts to the interpreter - on every call, forever. The deopt-storm
policy (doc 50) recompiled once without cold paths, which does nothing for a hot-path guard, and then, by design,
stopped recompiling: the function kept its native code and deopted a million times a minute.

The extension now records where each deopt happened - the frame's `instr_ptr` at the sentinel is the instruction the
interpreter resumes at - in a small per-code table (eight sites, relaxed counters, exported as `deopt_sites` by
`get_code_state`). A storm's recompile reads it: an instruction that took a quarter of the storm's deopts is
*despecialized* - its int or float fast path, or its inline or property plan, dropped, whatever the feedback says - and
the metadata remembers (`despecialized`). A later storm with no new site to drop, or past `_MAX_STORMS`, leaves the
code as it is, as before. The nanosecond subtraction now deopts 64 times and then runs generic; the test asserts the
deopts stop and the results stay the interpreter's. The real program has no storms (0.05 deopts a request), so this
changes nothing in its numbers; it closes a way for a program to be slow under the JIT without anyone noticing.

## Where the time is: an instrument that sees compiled frames

With the attribute reads gone and the request unmoved, the question became which functions are slower under the JIT.
Two instruments, and a trap between them.

A sampling thread (`sys._current_frames()` at 400 Hz from a second thread - free-threaded CPython stops the world for
it) attributes time to Python frames, and a compiled function's frame is a real interpreter frame, so this works for
the JIT too - with one catch. CPython's frame walkers skip a frame they consider *incomplete*: one whose `instr_ptr`
has not moved past RESUME (`_PyFrame_IsIncomplete`). Native code sets the frame's instruction pointer only where it
must - before a call, a safepoint, a deopt - so a straight-line compiled function (a dataclass `__init__`, a getter)
is invisible to the sampler for its whole run and its time lands on the nearest caller that did set one. The first
profile said `dataclasses._replace` had gone from 5 to 38 microseconds and the inlined getters to zero; the second
part was real (spliced bodies have no frame), the first was the artefact.

The instrument that holds: wrappers installed on the chosen functions *before* the JIT session, each a fixed-arity
function generated from the signature, timing its callee with `time.perf_counter()`. Both tiers pay the wrapper
equally, and the wrapper itself compiles clean. (Its first version timed with `perf_counter_ns()` and deopted on every
call - see the section above.) Measured on the settled program, both tiers, inclusive, microseconds per request (the
wrappers themselves cost the JIT more than the interpreter - about 0.7 µs a wrapped call - so the deltas overstate by
that much per wrapped call inside):

| function | calls/req | interpreter | JIT | delta |
|---|---|---|---|---|
| `IoPipelineHandlerContext._inbound` | 12.3 | 525 | 649 | +124 |
| `IoPipelineHandlerContext.feed_in` | 9.3 | 307 | 376 | +69 |
| `SyncIoPipelineDriver._poll` | 4.0 | 248 | 315 | +67 |
| `IoPipelineHttpObjectDecoder._decode` | 2.0 | 108 | 144 | +36 |
| `IoPipelineHttpObjectDecoder._HeadState.decode` | 1.0 | 87 | 115 | +29 |
| `HttpHeaders.__init__` | 2.0 | 21 | 30 | +9 |
| `IoPipelineHttpRequestObjects._make_head` | 1.0 | 19 | 27 | +9 |
| `HttpParser.parse_message` | 1.0 | 36 | 43 | +7 |
| `SyncIoPipelineDriver._wait_for_io` | 3.0 | 12.5 | 17.3 | +5 |
| `HttpHeaders.unpack` | 2.0 | 8.5 | 11.7 | +3 |
| `IoPipeline._handler_update` | 12.0 | 21.2 | 23.8 | +3 |
| `dataclasses._replace` | 1.0 | 4.5 | 5.4 | +1 |
| `_HttpParseContext.parse_header_fields` | 1.0 | 9.3 | 10.1 | +1 |
| `IoPipeline.__init__` | 1.0 | 62.5 | 63.9 | +1 |
| whole request (with wrappers) | | 492 | 606 | +114 |

So the sampler's villains (`_replace`, `parse_header_fields`, the generators) were artefacts, and the real picture is
diffuse: the HTTP decode path - `_HeadState.decode` and what it builds, `HttpHeaders.__init__` at 10.6 → 15.1 µs a
call, `_make_head`, `parse_message` - and the pipeline plumbing around it (`_inbound`, `feed_in`, `_call_decode`, each
a few microseconds a call of its own) are each 20 to 50% slower; nothing is 10× slower, and the functions that build
and tear down the pipeline (`IoPipeline.__init__`, `destroy`, `_remove`, `_make_pipeline`) are even. In isolation the
same shapes - a dataclass replace, a byte scan, a dict comprehension, an `isinstance` against an ABC - run at the
interpreter's speed or better; in the program they do not. The difference is the program: polymorphic receivers (a
pipeline of different handler classes), bigger functions, and generic paths that are each slightly dearer than the
interpreter's specialized instruction. The next instrument is per site: which generic operations run per request,
counted by the lowering as `attr_misses` is - and `HttpHeaders.__init__`, fifteen lines and 50% slower, is the case
study to start on.

## The call count

One more number reframes the whole picture. Counted with `sys.monitoring` in the interpreter, a request makes **953
Python calls** (frame starts) and 7.7 generator resumes (4.3 of them `HttpHeaders.__init__`'s generator expression,
3.3 `iter_segments`). A 458-microsecond request with 953 calls is a call every 480 nanoseconds: this program is
call-bound, and the micro-benchmark above put the JIT's non-inlined call 43 ns behind the interpreter's. If most of
those calls are not inlined, the call path alone is some forty microseconds of a sixty-microsecond gap - which is
why the slowdown is diffuse and sits on the plumbing (`_inbound`, `feed_in`, `_call_decode`: short bodies that mostly
call) and not on any leaf. Generators, suspected because the PEP 523 hook disables CPython's inline resumption, are
eight resumes a request: nothing.

`HttpHeaders.__init__` in isolation, with the request's eight headers: 18.1 µs interpreted, 20.8 under the JIT
(1.15×) - against 10.6 and 15.1 inside the program. A generator expression of eight items through `tuple()` is 1.33×
(each resume re-enters the evaluator through the hook: some 45 ns an item), the same as a list comprehension 1.22×,
and a copy of the function's body without the real class is 1.07×. In isolation nothing in it is badly off; in the
program the same code is 40% slower. The context - the caller's frame, the cache state, the polymorphism around it -
is the thing to measure next, and the program's own calls are the first suspect.

The entries themselves, counted on the settled program with `install(call_stats=True)` (which keeps `native_calls`
counting past the re-tier fuse): **673 native entries a request**, of the 953 calls - so some 280 are inlined and
673 pay the call. At 43 ns each that is 29 of the 62 microseconds. The functions entered most:

| entries/req | function | why it is a call |
|---|---|---|
| 79.7 | `Checks.state` | not spliced at its callers - the first thing to find out next |
| 18.0 | `IoPipelineHandlerContext.ref` | the cold tail is its hot path |
| 13.0 | `HttpHeaders._decode` | a classmethod (`cls._decode(k)`): no plan for the form |
| 12.3 | `IoPipelineHandlerContext._inbound` | a real call (the handler chain) |
| 12.0 | `IoPipelineHandlerRef.__init__` | the object `ref` constructs each time |
| 12.0 | `IoPipeline._handler_update`, `HeapIoPipelineSchedulingService.handler_update` | real calls |
| 11.0 | `IoPipeline.is_ready` | the getter this chunk made spliceable - not spliced in the program |
| 10 + 7 | `IoPipelineHandlerContext._next_out` | likewise |
| 10.0 | `_IoPipelinePropagation.add_must`, `ParsedHttpHeaders.__contains__`, `Checks.equal`, `_Output.poll` | |
| 9.0 | `ABCMeta.__instancecheck__` | `isinstance` against an ABC |
| 8.0 | `_IoPipelinePropagation.check_and_clear` | |

Two things stand out. `check.state` is called eighty times a request and never spliced, though its shape (a guard and
a raising helper on the cold path) is the one the inliner was built for: whatever refuses it is worth more than
everything else on this list. And the getters this chunk made spliceable (`is_ready`, `_next_out`, `add_must`'s `_p`)
are still entered in the program, though they splice in the tests.

The first suspect for the getters was this chunk's own re-tier cost gate: the functions that read them most are the
big ones, whose compiles take more than a second, and the gate refuses them the re-tier that would splice the getters
once their feedback is in. Tested by letting an expensive compile re-tier once on a sixteen-fold fuse: the re-tiers
happened (the big readers show `retiers 1`), the entries did not move by one - `check.state` 79.7, `is_ready` 11,
`_next_out` 17, `add_must` 10 - the request stayed at 523 µs, and the queue settled 60 s later. Not the gate, then;
reverted. The readers come out of their re-tier still `pending`, so some body they need stays unplannable, and that is
the thread to pull. `check.state` itself is confirmed: a probe calling `check.state(x > 0, ValueError)` is never
spliced while `check.not_none(x)` beside it is, and the difference is the instruction that opens `state`'s body -
TO_BOOL on the condition (a `__bool__` is Python; on a `bool` it is nothing, CPython's TO_BOOL_BOOL), which the body
purity rules admit only when specialized, and the specialization covers ints. A `tobool:bool` form, pure in a body,
is the first task of the next chunk: eighty calls a request.

## What remains

- **The call.** 673 entries a request. First `check.state` (80 a request, not spliced) and the re-tier cost gate
  (the getters not spliced in the big readers); then make the direct call cheaper than the interpreter's: a call
  site whose callee the plan pinned jumps
  to a known entry without the code-state lookup; the per-entry atomic `native_calls` bump and the tier-up check leave
  the hot path (or move to the caller's side, once per compile); the C recursion checks are taken once per native
  stretch, not per call. And inline more of what is called: the 953 are the candidates, by entries per request.
- **`isinstance` and `len`** (188 and 55 calls a request) through the builtin fast path: how far behind CPython's
  `CALL_ISINSTANCE` / `CALL_LEN` the generic builtin call is, measured, and a direct lowering if far.
- `HttpHeaders.__init__` as the case study of a short function 50% slower: `super().__init__()`, two `isinstance`s,
  a classmethod call, a generator expression, `dict.setdefault(...).append(...)` per header, a dict comprehension.
- `ref`'s cold tail (a constructor call with keywords, a `weakref.ref` call, a STORE_ATTR) is the hot path in the
  real program; `__init__`'s polymorphic class receivers need a small polymorphic cache.
- Native generators (RETURN_GENERATOR / YIELD_VALUE): not for this program, but the only way a generator-heavy one
  will not lose its inline resumption to the hook.
- The pyqbe lexer (8% of a compile) and parser (15%) read the IL a character at a time.
