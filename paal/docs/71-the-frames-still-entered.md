# 71 - The frames still entered: a map of what is left, and what counting it fixed

2026-11-15/16. After docs/70 the user ran the counters on both machines and we agreed the next thing: remove work
on the three workloads the optimizing tier leaves at 0.8-1.0x of the interpreter, on master only (no more side
branches; one-off scripts live in `x/`). Two hours. This is what the counting says, what it fixed on the way, and
what I would build next - which needs a decision first, so it is described and not built.

Every table has its command. Instruction counts are single-stepped on amd64 (exact); all against the PGO+LTO
interpreter.

## The short version

1. **The two machines** (the user's runs). The reordered reference counts of docs/70 are worth 3.3% (rote) and
   3.7% (optimizing tier) of the Zen's cycles on the HTTP server - not the 1% my trace model said: it counted the
   mispredicts and missed the decode redirects. They are on master (564f547). On the M4 there is no front-end loss
   at all - generated code runs more instructions a cycle than the interpreter on every workload - and the HTTP
   server is at 0.62x. The other three are no better there than on the Zen: 0.80 / 0.96 / 0.95x. **Their limit is
   work, not the front end.**
2. **Where that work is: frames.** Under the optimizing tier, frames and calls are 21-35% of a workload's
   instructions, and on json_stream and sql_render they are *more* instructions than the interpreter spends on
   them (+61%, +39%). A call the optimizing tier does not splice costs what the interpreter's costs (420
   instructions against 436); one that reaches its function through C - `__call__`, a class's `__init__`, `*args`
   - costs 1,200-1,400, as the interpreter's does. A spliced call costs 80.
3. **Why calls are not spliced: purity.** Of the plain calls still entered, the reason at their site is that
   the body is not *pure* - it reads an attribute nothing planned, calls something, stores, loops - for 83% of
   them on http_ping and 86% on json_stream, and for half on the other two (marshal's other third are sites
   that call several callees; sql_render's other half are closures and `*args`). That rule exists because a
   spliced body's only exit is to run the whole call again. It is the wall; nearly every reason on the list is
   the same reason.
4. **Fixed on the way** (77bfd5f, 71de28f): method calls under an exception handler - every call in a generator, a
   `try` or a `with` - were planned in a form that could never match, and entered on every call without a deopt;
   a caller whose callees compiled one after another used up its re-tier allowance and left the last one's splice
   pending for good; and docs/65's open item, a signal pending at a compiled generator's resume, which the quick
   soak met on every run of this tree. The first two are worth little by themselves (json_stream 0.6% of its
   instructions): the map is what they bought.
   **And the first thing the map pointed at, built** (1757dfe): an instance called - `obj(a)` - is made as the
   method call it is. That call goes from 1,355 instructions to 407; json_stream from 0.805x to 0.760x of the
   interpreter's instructions and sql_render from 0.827x to 0.783x.
5. **Our arm64 code is 1.75x our amd64 code** in instructions for the same IL (static; 1.8x weighted by
   execution), and three changes to pyqbe's arm64 instruction selection - constants as immediate operands,
   addresses folded into loads and stores, compare-and-branch - would bring it level. That is the anomaly in the
   M4's counts, whole.
6. **What I would build** (the last section): a spliced body that runs in a real frame, made in line - no purity
   rule, nothing run twice, every call still with its frame - and, before it, the three ways into a function that
   go through C today sent down the direct path. I size the first at 15-25% of each workload's instructions and
   the second at 5-15% of sql_render's and json_stream's.

## 1. Where the instructions are

`python x/real.py step WORKLOAD ENGINE out/s_WORKLOAD_ENGINE.json UNITS`, then `python x/buckets.py WORKLOAD`.
Instructions a unit of work, interpreter -> optimizing tier:

| | http_ping | marshal | json_stream | sql_render |
|---|---|---|---|---|
| all | 1,800K -> 992K (0.55x) | 722K -> 504K (0.70x) | 20.9M -> 16.9M (0.81x) | 2,289K -> 1,895K (0.83x) |
| the eval loop -> generated code | 630K -> 258K | 268K -> 124K | 8.42M -> 3.81M | 725K -> 293K |
| frames and calls | 242K -> 207K | 113K -> 124K | 2.59M -> 4.19M | 480K -> 667K |
| attribute lookup and store | 365K -> 115K | 142K -> 84K | 2.61M -> 1.73M | 398K -> 287K |
| allocation and freeing | 210K -> 159K | 75K -> 65K | 2.71M -> 2.33M | 261K -> 283K |
| the thread state, looked up from C | 113K -> 55K | 45K -> 32K | 1.24M -> 0.97M | 166K -> 126K |
| everything else in C | 214K -> 185K | 70K -> 71K | 2.78M -> 3.52M | 239K -> 221K |

What the generated code replaces it more than halves, everywhere. What it does not replace - frames - goes up on
two of the four. Per frame entered, frames and calls cost the optimizing tier 380-510 instructions and the
interpreter 240-350: the interpreter makes a call and resumes a generator inside its own loop, and we go through
C for both.

(`__tls_get_addr` is 6% of every column: libpython built `--enable-shared` reaches its thread state through a
call. A build with libpython linked in would not. Not ours to fix, but it is in every number we quote.)

## 2. How the frames still entered are reached

`python x/enter.py WORKLOAD`: native entries of every code object under the settled optimizing tier, shared out by
how the interpreter - under `sys.monitoring` - reached the same functions. A call of the workload is 30 / 60 / 3 /
20 units.

| a call of the workload | http_ping | marshal | json_stream | sql_render |
|---|---|---|---|---|
| frames, interpreted | 28,821 | 20,581 | 32,743 | 27,121 |
| still entered | 16,560 | 14,678 | 32,238 | 26,260 |
| ... by a CALL of a function or bound method | 67% | 67% | 21% | 51% |
| ... a generator resumed (SEND, FOR_ITER), or made | 6% | 2% | 63% | 11% |
| ... a class called | 6% | 12% | - | 6% |
| ... an instance called -> `__call__` | - | 2% | 10% | 8% |
| ... `*args` (CALL_FUNCTION_EX) | 1% | 3% | - | 13% |
| ... a keyword call (CALL_KW) | 9% | 7% | 5% | - |
| ... an attribute read or store (a property, `__getattr__`, a descriptor) | 6% | 3% | - | 6% |

sql_render still enters 97% of the interpreter's frames and json_stream all of them. A third of sql_render's are
omcore's dispatch methods, three frames a call: a `__call__(self, *args, **kwargs)` closure, `Dispatcher.dispatch`,
and the cache's closure - none of which the inliner can take (a `*args` callee, a method-form read of an instance
attribute, a closure).

## 3. Why a plain call's site has no splice

The same command's last table. The optimizing compile now records, per CALL, why a callee it knew was not spliced
there (`inline_refused` in its metadata); the tool reads that for every site of every function still entered.
Shares of the plain calls still entered:

| | http_ping | marshal | json_stream | sql_render |
|---|---|---|---|---|
| the body is not pure: an attribute read nothing planned | 25% | 18% | 40% | 32% |
| ... a call in it, a compare, a truth test, a subscript | 16% | 25% | 12% | 3% |
| ... its first block stores, tests `in`, starts a loop, builds a list or tuple, makes a keyword call | 28% | 4% | 19% | 10% |
| ... a loop, or no return, on its hot path | 14% | 2% | 15% | - |
| a closure, or `*args` | 2% | 2% | 14% | 49% |
| no one callee known at the site (it calls several) | 3% | 35% | - | - |
| dropped after a deopt storm | 7% | 2% | - | 4% |
| spliced there, and entered all the same | 2% | 7% | - | - |
| keyword-only parameters; read off its class | 2% | 5% | - | - |
| waiting for its callee to record | 1% | - | - | - |

The attribute reads are a long tail with no head: method-form reads of Python methods (`self._step_in()`,
`self._end_object()`), of C methods (`.pop`, `.get`, `.append`), of names through a module (`check.not_in`), of an
instance attribute that holds a callable. A body may not do any of them, because none can be run twice.

## 4. What a call costs, by how its frame is reached

`python x/callcost.py`: a loop over a list whose body makes one call of a tiny callee, stepped at two lengths;
instructions for the call alone (the loop's own taken off):

| | interpreter | optimizing tier |
|---|---|---|
| a method that returns its argument: spliced | 347 | 80 |
| a method that stores an attribute first: not spliced | 436 | 420 |
| a module-level function that stores | 492 | 445 |
| a property whose getter stores | 389 | 367 |
| one resume of a generator (its own loop step included) | 290 | 388 |
| the method, called with a keyword | 648 | 670 |
| a class called: `__init__` storing one attribute (the object made and freed too) | 1,289 | 1,177 |
| an instance called: `__call__` | 1,334 | 1,355 |
| the method, called with `*args` | 1,510 | 1,416 |

Three things to read off it. A splice saves 340 instructions a call; everything else we do to a call saves almost
nothing. A generator's resume costs us a hundred *more* than the interpreter. And the three shapes at the bottom
cost three times a plain call under either engine - CPython has no fast path for them when it cannot push the
frame itself, and under a hook it cannot - so sending them down our own direct path (420) would save 700-1,000
instructions each without splicing anything.

## 5. What the counting fixed

**A method call under an exception handler was never spliced** (77bfd5f). json_stream's `_get_indent` was spliced
at all four of its sites and entered 801 times of 801, with no deopt. The planner looks for the CALL that consumes
a method read's (function, self) pair and gave up at the first instruction with an exception handler - an edge it
does not follow. In a generator every instruction has one, and so has everything in a `try` or a `with`. There
the method plan was never made; the function-call plan left for the same CALL had been made from the baseline
tier's feedback, where the read pushed a bound method; and behind the optimizing tier's method cache, which
pushes (function, self), its guard missed every time. Now a handler that unwinds the pair away is no obstacle -
only one that would run with the pair still below it (`f(await x)`, a comprehension in the arguments) refuses -
and a function-call plan that cannot be taken behind a cache is dropped. This had been so since generators were
first compiled (docs/61).

**The re-tier allowance, used up by callees landing** (77bfd5f). The new record showed a site "waiting for its
callee to record" for good, in 3 of 12 runs of the new test under load. A caller whose callee has compiled but
not yet run is recompiled later, up to three times. A recompile because a callee it was waiting for *has compiled*
counted as one of the three, so three callees landing one after another spent them, and the last was never
waited for. Those recompiles are no longer counted. 0 of 16 since.

**A signal pending at a generator's resume** (71de28f; docs/65's open item). ceval's RESUME after a yield looks
at the eval breaker before the generator's next instruction, so a SIGINT that arrived while it was suspended is
a KeyboardInterrupt at the `yield`, which its own `except` can catch. The generated code has no check there, and
the signal arrived after the generator had gone on and returned (CPython's `test_raise_and_yield_from` died of
it). With anything pending, the runtime now hands that resume to the interpreter, which does exactly what ceval
does - including not looking after a `yield from`, which leaves it to the innermost generator. One load and a
test a resume. `test.test_generators` soaked alone had differed every time; three runs, none.

Found and not fixed: `test.test_signal`, which is in neither soak set, differs with and without today's changes
- a signal pending when a C call returns is not looked at until the next back-edge, and
`test_pidfd_send_signal` expects it at once.

After these, instructions a unit: json_stream 16.93M -> 16.83M, the others within 0.2%.

**An instance called** (1757dfe) - the first of section 7's three, done in the block's last half hour because it
needs no C. Where a CALL's callable stayed an instance of one type whose `__call__` - found as the interpreter
finds a special method, on the type through its MRO - is a plain function, the optimizing tier rewrites the
window `(obj, NULL, args)` in place to `(the function, obj, args)`, guarded on the type and its version: what a
method cache's hit leaves. The CALL below takes it as any method's; a miss leaves the window alone. Planning it
showed that the two constructor planners read such a site as its *class* called and planned a construction whose
guard could never hold; they no longer do.

| instructions | before | after |
|---|---|---|
| the call (`x/callcost.py dunder_call`) | 1,355 | 407 |
| json_stream, a unit | 16.83M (0.805x) | 15.88M (0.760x) |
| sql_render, a unit | 1,893K (0.827x) | 1,793K (0.783x) |

Validation. Before the last change: `pytest paal` 3130 passed but one load-sensitive worker test (passes alone),
`make check` clean, and the **full soak under each engine: 109 modules, 0 differing (1 known)**, 12.4 and 13.6
minutes. With it: `pytest paal` 3140 passed, `make check` clean, the quick soak under each engine 0 differing
(1 known) - the generator item gone from it.

## 6. arm64

The M4 counted 15% fewer instructions a request than the Zen for the interpreter and 16% more for the optimizing
tier. A static comparison says why: for the IL the JIT makes for the four workloads today, pyqbe emits 1.75x the
instructions on arm64 that it does on amd64 (532 functions: 752,766 against 1,314,709; the golden `jitcases`
agree, 168,604 against 292,240), and weighted by how often each block runs, 1.8x. `paal/pyqbe/arm64/isel.py` is
still QBE's: every integer constant operand is first moved into a register, and no address is folded into a load
or a store. Of the arm64 instructions executed under the optimizing tier:

| | share | amd64 has |
|---|---|---|
| a constant moved to a register to be an operand (`mov x0,#12; add x0,x1,x0`) | 22% | an immediate |
| an address computed only to be a load's or store's base | 14% | `disp(base)` |
| `movk`: a 64-bit constant is three instructions | 8% | one `movabs` |
| `cmp x,#0; b.ne` where `cbnz` would do, `and; cmp; b` where `tbz` would | 5% | `test; jcc` |

The first, second and fourth are instruction selection - the emitters and pyasm already take the immediate forms
- and with them the executed count comes to 1.07x amd64's: about 17% fewer instructions an HTTP request on arm64.
The third needs a constant pool or PC-relative loads, and is the same change as amd64's direct calls
(docs/70). This was measured by a separate agent, read-only; I checked its totals against the golden files and
its listings against the selector, and have changed nothing. What the M4's width makes of 17% fewer instructions
is not known until it is run there.

## 7. What I would build

**First, the three ways in that go through C** - each a call that costs 1,200-1,400 instructions and could cost
about 450:

- `obj(...)` where the type has a Python `__call__`: at the CALL, guard the type and its version and turn the
  window into the method call it is - (the function, the instance, the arguments) - which the direct path then
  takes. No C. json_stream 1,060 a unit, sql_render 111. **Done** (section 5); what is left of it is letting
  the inliner plan that pair as it plans a method's, so that a pure `__call__` is spliced.
- `f(*args)`: when the callable is a Python function or a bound method of one and the arguments are a tuple, push
  its frame from the tuple (ceval does, with `_PyEvalFramePushAndInit_Ex`). sql_render 164 a unit.
- a class called, with a Python `__init__` and object's `__new__`: allocate, call `__init__` directly, check for
  None (ceval's CALL_ALLOC_AND_ENTER_INIT). http_ping 45 a unit, sql_render 75.

By section 4's figures the three are about 6% of json_stream's instructions and 12-15% of sql_render's; the
first delivered its 5.6% and 5.3%. The other two are an afternoon each, in the runtime and the lowering, with
nothing new in kind.

**Then the body that runs in a real frame.** Today a spliced body runs on a scratch area the interpreter cannot
see, so its only exit is to throw its work away and have the interpreter run the call from the top; hence purity,
and section 3. docs/70's sketch kept the scratch and made a frame at the failing instruction. Having counted what
refuses, I would go one step simpler: for a body that is not pure, **make the callee's frame in line at the
splice** - reserve it on the thread's data stack, fill its header (a dozen stores: the code, the function, its
dicts, where it is), link it - and lower the body exactly as a function's own body is lowered, with that frame as
its frame:

- any instruction may be in it: a store, a loop, a call out - the frame chain is real, so whatever the call runs
  sees what it would have seen;
- a guard that misses is the deopt we already have, of *that* frame: the interpreter finishes the callee and the
  caller goes on natively with the result;
- an error is the callee's own handler table, or its traceback entry and the caller's CALL error path;
- CAVEATS.md's promise - a real frame for every call that does anything observable - holds by construction.

A pure body stays as it is, frameless, at 80 instructions. The others would cost the body plus some forty for the
frame, against 420 for the call today: 350 saved a call, on the half to five sixths of plain calls now refused
for purity. Over section 2's counts that is 15-25% of each workload's instructions, before what a merged body makes possible
(types and unboxed values across the call, a callee's guards hoisted). Properties, `__init__` and `__call__`
bodies come under the same mechanism once they are calls of known functions.

It is the largest change to the lowering since the lowering was written: the frame, the bytecode base, the code
state and the handler table become things a body carries, where today they are the function's. I would build it
behind a switch on `install()`, soaked with it on before it is the default, in this order: the frame made in line
and the callee's *own compiled code* called directly (no merged body yet - this alone replaces the 420 with
about 150 and is the callee-built entry of docs/70); then the body merged; then the purity rule lifted for it.

**And generators.** json_stream is 62% generator resumes at 388 instructions each. The same in-line frame work
gives a resume that does not go through `gen_send_ex2` and the hook; a generator's body merged into the loop that
drives it is the real prize and a design of its own.

**arm64's instruction selection** is independent of all of this, mechanical, and checkable byte for byte against
the golden files on amd64: the three changes of section 6.

The order I would take them: the other two ways in (hours, low risk, sql_render moves again); arm64's selector
(hours, the M4 moves); then the in-line frame, as its own block with the design agreed first.

## What is where

- master: 564f547 (the reordered reference counts), 77bfd5f (the handler fix, `inline_refused`, the re-tier
  allowance, `x/enter.py`, `x/callcost.py`), 71de28f (the generator's pending signal; needs `make build`),
  1757dfe (an instance called), and this file.
- `x/`: the measurement scripts of docs/70 (23d05b2) and the two above. Each runs from the repository root and
  writes under `out/`.
- The branches `explore/after-rote` and `explore/fall-through` are no longer worked on; what the hook-free and
  cache-fed experiments need is still only on the first.
