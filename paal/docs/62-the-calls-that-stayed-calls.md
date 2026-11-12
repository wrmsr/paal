# 62. The calls that stayed calls

*2026-11-12. Doc 61 put a number on a call - 365 instructions where the interpreter spends 130 - and said the next
step was not a trim of it: more calls inlined, and which bodies are refused, and why, had never been counted. This
counts them, and removes the reasons that turned out to be the inliner's own: a guard that never held across modules,
a body refused for an arm it never takes, for a handler it never enters, for a `type(x)` in it.*

## The count

`python -m paal.tools.bench_real calls [workload]` runs a real program to its steady state and counts, per call of
the workload, the native entries of every function - each one a call that was not inlined - with the reason
`why_not_inlinable` gives for its body, or that there is none: then it is the call sites that refuse. With the
inliner as doc 61 left it (read on the way: no commit holds this tool and that inliner together):

- `marshal`: 18,781 native entries a call of the workload. 47% into bodies the inliner would take, 23% into
  bodies with an exception handler, 16% into a body with a loop.
- `sql_render`: 25,995. 46% into bodies the inliner would take, 17% closures, 13% `*args`/`**kwargs`, 9%
  generators, 4% exception handlers.

Half of what is still called has a body the inliner accepts. And at the top of `marshal`'s list, entered 2,580 times
a call of the workload - 43 times an object - was `Checks.isinstance`: the library's `check.isinstance(v, cls)`,
which is in every other function of it.

## Why `check.isinstance(v, cls)` was never spliced

```python
def isinstance(self, v, spec, msg=None):
    if not isinstance(v, spec if (st := type(spec)) is type or (st is tuple and all(type(x) is type for x in spec))
                      else self._unpack_isinstance_spec(spec)):
        self._raise(TypeError, 'Must be instance', msg, ...)
    return v
```

Four reasons, each enough alone. Taking one away showed the next.

**A loop.** `all(type(x) is type for x in spec)` is compiled into the body as a loop, and a body with a loop was
refused. But the loop is behind `type(spec) is type or`: for a class it is never reached. A loop refuses a body now
only when the hot path can get to it - when one of its blocks is reachable from the entry through hot blocks alone.
A loop behind a cold block is that block's bet, like any other (docs/50). And whatever only a cold block leads to is
cold too, so that nothing asks whether ops no feedback has seen are pure.

**Two calls.** `type(spec)` and `isinstance(v, ...)` are CALLs, and a body's CALL was pure only as a nested splice
or a weakref's call. Both are planned now from the body's own feedback, as a caller's are (docs/50, 55), and guarded
the same way: the callable exactly the builtin, no self. `type(x)` is a field read. `isinstance` is the harder one:
a body must run no Python - its deopt runs the call again from its start - and `isinstance` can run any amount of it.
So in a body it answers only where none is needed (`paal_isinstance_remembered`): the instance's exact type; a plain
class it derives from, by the mro; a plain class it does not, when its type is one the negative table knows has
object's own `__class__`; an ABC's answer, when it is remembered (docs/60); a tuple of such, in order. Anything else
is "not known", and that is the inline deopt. The interpreter then runs the call the body stood for, the function
itself runs compiled on a frame of its own, and *its* `isinstance` - a real one - leaves the answer where the next
call's body finds it. A spec that can never be known - a metaclass with its own `__instancecheck__` - deopts every
time, which is a storm, which drops the splice at that site (below).

**An arm it never takes.** The `else` arm calls `self._unpack_isinstance_spec(spec)`, whose body compares its
argument with `typing.Any` by `==`: nothing the inliner can call pure, so a method call no plan covers, so an impure
body, so no splice - for an arm a class never takes. A plan is now stamped pure in two steps: if it is not, the hot
blocks that hold what cannot be run purely (other than the entry) are made cold, with whatever only they led to,
and the plan is asked again. The bet is the one every cold block is: that this call site does not go there.

**Another module.** With all three fixed the plan was made, the body lowered - and never run. `check.isinstance` is
not a method call at its call sites: `check` there is a *module*, which re-exports the bound methods of one `Checks`
object as its globals. So the CALL is of a bound method, its feedback names the function's code, and the plan is a
function-call plan (docs/43, 50) - whose body, reading `isinstance`, `type` and `tuple` as globals, read them in the
*running frame's* dicts, behind a guard that the callee's dicts are the frame's. In its own module that holds. From
any other it never does: every call took the guard's miss - an ordinary call, uncounted, no deopt. A method plan has
resolved its body's globals in the method's own dicts since doc 54, because the method cache hands it the function.
A CALL site's feedback has only the code object. So: `function_dicts(code)` finds a live function over that code -
the collector's referrers, once per code object, remembered weakly - and the plan pins its globals and builtins; the
body's cells resolve there; the guard compares them with the dicts of the function actually called. A function over
the same code in other dicts misses the guard and is called.

This one was not about `check.isinstance`. No function-call plan whose body reads a global had ever run outside
the module that defines the function.

## A handler it never enters

A body with an exception table was refused outright: "an edge we would not splice". There is no such edge. A
handler's blocks are reached through the exception table, never by a branch - so they are among what the hot path
cannot reach, and cold. And nothing in a spliced body raises *to* a handler: every may-error edge in a body is the
inline deopt, and the interpreter runs the call from its start in a frame of its own, handler and all. So

```python
@property
def set(self):
    try:
        return self._set
    except AttributeError:
        pass
    ...
```

is, for an instance that has its `_set`, three instructions - and was entered 1,800 times a call of `marshal`. An
instance that has none misses the read's guard, and the call that runs builds it.

Tests that kept a callee out of the inliner with a `try` (`test_known_calls`, `test_late_retier`) use a loop now.

## A storm drops a site, not every cold path

All of the above bets more: more blocks cold, in more bodies. A wrong bet is a deopt on every call, and the runtime's
answer to a storm of those (docs/50) was to recompile the function with cold paths refused - all of them, in every
body spliced into it. With `check.isinstance` in a function next to three other splices, one call site passing an ABC
would have cost the function all four. The extension already counts deopts by the instruction the interpreter
resumed at (docs/53), which for a splice is its CALL. So a storm now drops the plans of the sites that stormed and
keeps the rest; only a storm that names no new site - or the last recompile a function gets - gives up every cold
path, as before.

Which did not work the first time it mattered. In `http_ping`, `_IoPipelinePropagation.add_must` - a body with a
`try`, spliceable since the section above - returns early when checking is off and otherwise goes on to `id(msg)`:
an impure arm, made cold, and the arm every call takes. Its splice in `IoPipelineHandlerContext._inbound` stormed and
was dropped: right. Then `_inbound` stormed *again*, naming no new site, and lost its cold paths - with them its two
`check.state` splices, 740 calls a call of the workload that had not been calls before. The second storm was the
first one's echo. What a storm is measured against - the function's deopt counts "at compile" - was
read when the recompile *began*; the code being replaced ran on through the compile, deopting at its stormed site
on every call; and all of that was the new code's the moment it landed. The counts are read now after the new code
is attached. (`python -m paal.tools.bench_real calls` could not have shown this: it says which functions are
entered, not from where. `python -m paal.tools.bench_real sites <workload> <callee>` does: the interpreter's calls
of the callee by caller and line, from a profile hook, against what each caller's compiled code has spliced on
that line. For `http_ping` and `Checks.state` the scratch script it began as read, at a453ad9, 2,390 calls a call
of the workload and 800 entries under the JIT, 740 of them from `_inbound`'s two lines, "storms=2". The tool reads
60 now, `_inbound`'s lines spliced, "1 storms, dropped (556,)". And for `marshal` and `Checks.isinstance`, 2,580
calls and 480 entries: the three sites that pass an ABC, each "1 storms" and its one plan dropped, beside the two
that pass `str`, spliced.)

## A bet needs something behind it

`add_must`'s splice should not have been made at all. Its cold arm is the one its own feedback has seen run on every
call. But so has `check.isinstance`'s - from the few sites that pass an ABC - and a callee's feedback is one record
for all its callers: it cannot say which arm *this* caller takes. Only the site can find that out, at sixty-four
deopts and a recompile - and a function gets three such recompiles, one wrong site at a time, since a deopt at the
first leaves the rest unrun; the fourth storm gives up its cold paths for good.

What the feedback can say is whether the bet has anything behind it. An impure arm is made cold when the body's
own runs never reached it; or when they did, and also reached a block the splice would keep, past the entry. Then
there are two ways through the body and this caller may be on the pure one: `check.isinstance`, whose pure arm
holds the `isinstance` call the feedback has seen. `if off: return`, then the work, has nothing on its pure side -
a block that returns, no site in it - and all the evidence there is says the work runs. No bet: the body stays a
call, as it was before this document.

(The rule governs the bets this document added. The older one - a block of ops the inliner does not admit is an
error path, docs/50 - is as it was, and is the one `add_must`'s splice in `_inbound` is still made on: one storm,
one site dropped, as `sites` shows above. Weighing that bet the same way is the obvious next step and changes
what every benchmark has spliced since doc 50; not at the end of a day.)

## LOAD_DEREF

Not a call, but found by the same count: one query of `sql_render` made 1,066 calls of `paal_load_deref` - a
closure's variables, read on every call of it. The cell's value is read inline now as `_PyCell_GetStackRef` reads it
under free threading: loaded, then made a reference by `_Py_TryIncrefCompareStackRef` (nothing to count for an
immortal or deferred object, an increment for one this thread owns). An empty cell, or a value another thread owns
or has just replaced, is the helper as before, with its lock and its `UnboundLocalError`.

## What CPython's own tests found

The bets above are new, so before anything was measured `tools.soak` (docs/61) ran a hundred and nine modules of
CPython's test suite, three rounds each, plainly and under the JIT. Nothing it found came from this document's
changes. What it found was older, and one of them is the worst bug this project has had.

**`f(*args, **kwargs)` closed its `*args` twice.** `DICT_MERGE`, the `**kwargs` merge of such a call, works on a
window the DSL writes `(callable, unused, unused, dict, ... update)`: the two `unused` are the NULL beside the
callable and the `*args` tuple, which the instruction leaves alone. The generic lowering binds an op's stack slots
by name. Two slots named `unused` were one name: both were loaded, the second's value kept, and after the merge that
value - the tuple - was stored back into *both* slots, over the NULL too. `CALL_FUNCTION_EX` then closed "the NULL"
and the tuple. For `def wrapper(*args, **kwargs): return f(*args, **kwargs)` both closes are of a borrowed local -
nothing happens, which is why every wrapper in every benchmark and every fuzz program ran correctly. For a tuple
the stack owns - `f(*self.args, **self.kw)`, `f(*make(), **kw)`, `f(*a, *b, **kw)` - it is one reference too few on
every call, in both tiers: a tuple freed while an object still points to it, or freed twice. `test_operator` saw a
`methodcaller`'s arguments become another tuple's (`operator.methodcaller('foo', 1, 2)` printing as
`methodcaller('foo', 'name', 'self')`); `test_argparse` died of a segmentation fault. It has been there since
CALL_FUNCTION_EX was first compiled; `test_spreads.py` said of DICT_MERGE "covered by construction".

The fix is where the mistake was: a slot named `unused` is stepped over by the generic lowering - neither loaded nor
stored - and two single slots of any other name refuse the compile. `test_opinfo` holds every op to that;
`test_spreads` calls through five shapes of `*`/`**` in both tiers and counts references.

**An unbound cell of the function's own raised `NameError`.** `paal_load_deref` raised the free variable's error
for every empty cell; ceval asks `_PyEval_FormatExcUnbound`, which raises `UnboundLocalError` for a cell that is the
function's own local. `test_scope.testUnboundLocal`.

**And one that is not a bug.** `test_descr.test_slots` takes `len(gc.get_objects())` on either side of ten calls
and requires the two equal. Under the JIT the compile thread is at work between them. CAVEATS.md.

Run again on the tree at the end of the day, everything above in it: a hundred and nine modules, 14,600 tests
three times each, sixty-two thousand compiles. A hundred and six the same as plain; three not, none of them the
JIT's code:

- `test_descr.test_slots`, the object count above.
- `test_int`'s `test_denial_of_service_prevented_str_to_int` compares two timings, with sixteen modules running at
  once and a compile thread beside it.
- `test_bytes` died once of a segmentation fault - in `_testcapi`'s allocation-failure hook, which
  `support.inject_memory_error_cm` swaps in and out around a call with no thought for a second thread. Under the
  JIT the compile thread is one, allocating. The same crash at the same address with no JIT at all: a thread
  building lists while the main thread calls `_testcapi.set_nomemory(0)` and `remove_mem_hooks()` in a loop. What
  *was* the JIT's: with every allocation failing, a `MemoryError` while recording a failed compile ended the
  compile thread, and nothing compiled again in that process. It outlives that now. (Six reruns of the module did
  not crash; one of them failed `test_free_after_iterating`, which wants an object freed the moment its iterator
  ends - not examined; the likely holder is a class pinned by a compiled function's caches, CAVEATS.md "Replaced
  compiles are kept".)

The lesson is doc 59's again, from the other side: a fuzzer generates the programs its author thought of, and
`f(*args, **kwargs)` with the wrapper's own `args` is the one everybody thinks of. An hour of somebody else's tests
found what the project's own had not since the op was first compiled. (And the first hour of them was lost: the
tool printed its results only at the end, and was killed by its own timeout before that. It reports each module as
it finishes now.)

## Numbers

All on this container (22 cores), each with the command that makes it.

**Calls left.** `python -m paal.tools.bench_real calls <workload>`, native entries a call of the workload:

| workload    | before | after  |                                            |
|-------------|-------:|-------:|--------------------------------------------|
| marshal     | 18,781 | 14,978 | `Checks.isinstance` 2,580 -> 480, `ObjectSpecials.set` 1,800 -> none |
| sql_render  | 25,995 | 25,834 | the dispatch chain is closures and `*args` |
| http_ping   |      - | 17,012 |                                            |
| json_stream |      - | 32,660 | 61% of them generators' resumptions        |

(The "before" column was read on the way, with this tool on the inliner as doc 61 left it; no commit holds that
state.)

**Instructions a request.** `python -m paal.tools.footprint <workload> --requests 1 --warm-s 300`:

| workload    | interpreter | paal, d4d28ce | paal, now  |        |
|-------------|------------:|--------------:|-----------:|-------:|
| http_ping   |   2,066,265 |     1,158,584 |  1,141,895 | -1.4%  |
| marshal     |     829,334 |       656,198 |    626,410 | -4.5%  |
| sql_render  |   2,651,790 |     2,264,170 |  2,214,593 | -2.2%  |
| json_stream |  24,140,385 |             - | 19,627,412 |        |

`http_ping` was *up* half a percent at the first commit of this (a453ad9) - the storm's echo, `_inbound`'s lost
splices - and came down with the two fixes. Two cautions about the tool, both met here. One request is one
sample: a run of `sql_render` on the loaded machine read 5,058,562, of which 2.6 million were one batch of the
free-threaded build's delayed frees (`_PyMem_ProcessDelayed`, `mi_free_ex`) landing in the request stepped; the
generated code's and the runtime's own counts were the same to a thousand. And `json_stream` has no "before": the
runs made of it then touched no more cache lines than the interpreter's - compiled code was not what they stepped -
so their 24.2 million is the interpreter's number, not a tree's.

**Time.** `python -m paal.tools.bench real`, nothing else running, each column a process of its own (40c5040):

| workload    | ceval ns   | baseline ns | opto ns   | opto/ceval | measured after |
|-------------|-----------:|------------:|----------:|-----------:|---------------:|
| http_ping   | 13,602,553 |  21,813,188 | 9,091,095 |      0.67x |          489 s |
| marshal     |  7,763,325 |  13,148,841 | 4,998,328 |      0.64x |          257 s |
| json_stream |  9,995,165 |  17,800,804 | 7,794,999 |      0.78x |          118 s |
| sql_render  |  8,137,293 |  11,273,905 | 6,414,978 |      0.79x |          105 s |

The same four as `python -m paal.tools.bench_real warmup` settled them at d4d28ce, earlier the same day: 0.69x,
0.69x, 0.78x, 0.82x.

**What it cost elsewhere.** `python -m paal.tools.bench glue`, `glue2`, `game` here and on the tree before the day
began (b810a95), one after the other on the idle machine: `nbody` 0.36x and 0.36x, `ray_dc` 0.26x both,
`binary_trees` 0.67x -> 0.63x, `call_chain` 0.33x -> 0.32x, `method_sum` 0.48x -> 0.50x, `type_checks` 0.35x -> 0.36x;
nothing in the three suites moved by more than seven percent either way but one. `attr_update` (`c.n = c.n + 1`
in a loop) read 0.62x before and 0.92x after in the full `glue2` run, 0.63x alone (`bench glue2 attr_update`), with
the same 2,008 bytes of generated code executed, in the same number of instructions, on both trees. Something in
the longer suite before it - three more workloads now - leaves the process slower at that loop. Not found.

(Timings want the machine to itself. The first pass at these ran four benchmarks at once and showed `call_chain`
and `dict_get` eight percent slower - on generated code that stepping showed unchanged.)

## What is still a call

- **A call site that sees many callees.** `u.unmarshal(ctx, v)` and `m.marshal(ctx, o)` over the marshalers of
  every field type: some 3,500 entries a call of `marshal` for the primitive one alone, a body of a few
  instructions. Nothing here helps; a two-way plan (docs/43) is the limit.
- **Closures, `*args`/`**kwargs`, keyword-only parameters.** A third of `sql_render` is one dispatch-by-type chain:
  a `*args, **kwargs` closure that calls a bound method that calls a closure with a `try` around a dict read. Each
  is refused for a reason that is real: cells to bind, an argument tuple to build.
- **Bodies that store.** A splice's deopt runs the call again, so a body may not have done anything (docs/43). A
  method that sets a field and returns is a call.
- **`check.isinstance(v, SomeABC)`** - the library's own unpacking arm, above. The ABC's answer is remembered
  (docs/60), so the two calls are cheap ones; they are still two.
- **`issubclass`, `len`, `in` in a body.** `issubclass` is not a planned builtin at all; `len` is, but not in a
  body; `x in d` is no op the inliner admits. `Checks.issubclass`, `Checks.not_empty`, `Checks.not_in`.

And a call is still 365 instructions. Counting them was the cheap half.

## Tests

`test_inline_builtin_calls.py`: a class spec answered in the body, not one entry of the function over 500 calls,
a subclass by the mro, the `TypeError` for neither; an ABC once its answer is remembered, through a `register`
that forgets it; every kind of spec - class, ABC, tuple, `None` - against the interpreter over a random script of
four hundred calls; `type(x)` in a body, and `type` rebound in the body's globals; reference counts over two
thousand spliced calls and fifty deopts; the loop rule. `test_inline_cross_module.py`: a plain function and a
re-exported bound method spliced from another module, the global rebound and deleted in its own, and a function over
the same code in other dicts called at the same site. `test_inline_cold.py`: a body with a handler - the cached
attribute, forty instances not yet cached, and a `try` that raises on most calls, whose storm drops the splice; the
storm test now expects the site dropped and the cold paths kept; two bets in one function called without a pause
through the recompile - one storm, the right splice kept; and the early return before impure work, never spliced and
never deopting, beside a body both of whose arms have run. `test_spreads.py`: a call with both spreads through five
shapes of `*` - an attribute's tuple, a call's result, a tuple built for the call, a list, a wrapper's own
arguments - in both tiers, references counted. `test_opinfo.py`: no op has two single stack slots of one name but
`unused`, and no recipe names an `unused` one. `test_load_deref.py`: the function's own empty cell.
