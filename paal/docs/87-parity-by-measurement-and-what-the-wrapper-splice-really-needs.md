# 87 - Parity by measurement, and what the wrapper splice really needs

2026-11-21, nine hours, on your word after docs/86: "Parity first, then splice, agreed about flaky test, correctness
is non-negotiable. Run the next chunk as a **9 hour** chunk, and you have all 48 vcores, don't throttle anything!"
Before it, the same evening: "I see a lot of flakes in `make check`, can you address those?"

Times are `x/hirvary.py` on the idle container, every variant from a snapshot (medians of the processes a side;
compare along a row). Instruction counts are one stepped request (`x/hirdiff.py`, `x/hirvary.py --foot`).

## The short version

1. **`make check` is clean, and is the gate now** (section 1). It runs flake8, which my gate never did: 320 findings,
   314 of them tabs in three pyqbe test files. Two flaky tests found on the way were both the tests' own, and both
   are explained and fixed: one was CPython's shared keys (a class stops giving late attribute names a place after
   about thirty instances), the other the "open flake" of docs/42 (a test that bumps the instrumentation version on
   the very call that queues its compile).
2. **The full soaks docs/86 owed are clean** (section 2), and so is everything after them.
3. **A tool that says what a typed instruction became** (section 3): `x/hirforms.py`. `x/hirweights.py` shows what
   was left as a bytecode instruction; this shows what the rest was made into - and a call through the general
   call, a truth test that asks the object, a subscript left to the interpreter are all "typed". It also says, for
   every call site that stayed a call, why the body was not spliced. Everything below was chosen from it and from
   `x/hirdiff.py`.
4. **Parity, and past it** (sections 4, 5 and 6). Against the built-in engine, instructions a request: http_ping
   1.031x -> 0.922x, marshal 1.017x -> 0.964x, json_stream 0.938x -> 0.865x, sql_render 0.968x ->
   0.845x. In time, against where the block began: **sql_render 0.850x, marshal 0.901x, json_stream 0.916x,
   http_ping 0.941x**; against the built-in engine (`x/hirbench.py real`): 0.82x, 0.90x, 0.84x and 0.86x. Eleven
   typed forms and four things about spliced bodies; none of it is clever, all of it was missing.
5. **A function of many number locals no longer costs half a minute to refuse** (section 7): each number local's
   object was made in line at every way out of the code (150 bytes a local a way out); that is the runtime's now,
   and at most sixteen locals are numbers at once.
6. **The wrapper splice: its first step is built, and the rest is not what docs/81 thought** (section 8). A
   closure's body is spliced. But the measurements say closures were never what kept bodies out (20 calls a request
   across the four programs), and that the dispatch wrapper cannot be spliced away by making `*args` virtual: its
   whole point is a call of something unknown, a body has no frame to make a call from, and the rule for that
   case - a frame made right before a call-out from an inlined body (docs/73) - needs the real tuple and the real
   dict. What the pattern costs and the six things its chain needs are in section 8; one of them is a
   decision of yours.
7. **It works** (section 9). At `0d72d61`: the whole tree 3,679 passed; hir's 444 tests with direct entries and
   under reference counting; the shared suite under hir and with no hook; emulated arm64 239 passed; the full soaks
   of hir with no hook and of the built-in engine nothing differing. **The full hir soak: one test differing, and
   it is CPython's** - `test_queue`'s `test_reentrancy` lost a value, which is what a wrong way out of compiled
   code looks like, so I took it for mine until shown otherwise. It is a cycle's `__del__` run by a collection on
   the compile thread, beside a test written for one thread: the new `x/finalizerthread.py` fails the same way
   with no JIT and a second thread that only allocates, and never in a run where no other thread collected.
   CAVEATS.md already had the caveat; the test is in the soak's known list now. The full hir soak again, at
   `13f0ee8`: 110 modules, nothing differing.

## 1. `make check`, and two tests that failed for their own reasons

`make check` is flake8, ruff and mypy; my gate was ruff and mypy. flake8 had 320 findings neither of the others
reports: 314 `W191`/`E101` - four IL strings in three pyqbe test files indented with tabs (the parser takes spaces
as well) - and six of mine (`E126`, `E202`, `E302`/`E303`, `W391`, `F811`). The gate in DEVELOPING.md is `make check`
now, and `make fix` before it (your three docstrings after my first commit were `make fix`'s).

**`test_stores.py`: two tests of `del x.cache`'s typed form failed about once in ten runs of the suite.** Not in
isolation, not forty times at once under load - only after certain other tests in the same xdist worker. Replaying
the failing worker's order in one process failed eight times of eight; every suffix of that order cut it to four
tests. The cause is CPython's: a class's shared keys take new attribute names only while `dk_usable` is above
one, and every instance made counts it down - so after about thirty instances a class has room for exactly one
more late name. Whichever test stored its late name first got the place; the other's attribute then lived in a
dict of the instance's own, no plan reads that, and the delete was lifted as itself. Correctly. The tests now store
`cache` from a method (`__static_attributes__` gives it a place from the class's making), and the "instance with
a dict" case, which was two different things depending on the order, is two cases. Worth knowing beyond the
tests: **an attribute first stored from outside the class's own methods, on a class with many instances, is one
neither of paal's engines types.** The interpreter has a form for a value in an instance's own dict
(`LOAD_ATTR_WITH_HINT`); paal has none - it is `x/hirweights.py`'s "plain: not an instance value or slot", 16 to
147 reads a request on the four programs.

**`paal/tests/test_exceptions.py::test_deopt_inside_a_handler_reraises_in_the_interpreter`** is docs/42's "open
flake", whose output was lost then. It failed once in a loaded whole-tree run here and said why: `instrumented`.
The test bumps the instrumentation version from `__exit__`, and for the moment between `set_events(PY_START)` and
`set_events(0)` the code is instrumented; the call that queues the compile bumped too, and a compile that looked
in that moment refused the function for good. The queueing call no longer bumps.

(`test_jit_threads_take_no_signals.py`'s virtual-timer test failed once, at the start, while I had four suite runs
going beside a validation: one late expiry in twenty rounds. Eight runs since, alone and together, and three
validations: no recurrence. Its own comment describes the kernel behaviour it would take; I did not chase it.)

## 2. What docs/86 owed

The full validation of docs/86's code, from a snapshot of `fb5c7a8`: the whole tree 3,617 passed; hir's tests 382
with direct entries and 382 under reference counting; the shared suite under hir 397 passed and one failed (the
virtual-timer test above), without the hook 387; emulated arm64 183 passed; **the full soaks - hir, hir with no
hook, the built-in engine, 110 modules each - nothing differing**; the quick soak with direct entries nothing
differing.

## 3. Measuring: what the graph has for each instruction

`x/hirdiff.py` on all four first (ten minutes; json_stream is fifteen million instructions stepped twice). It
names C functions one engine runs and the other does not: `PyNumber_AsSsize_t`, `tuple_subscript`,
`PyObject_IsTrue`, `paal_isinstance_remembered`, `_PySuper_Lookup`, `paal_call_class`, `paal_call_getter`. To get
from a C function to the sites that call it I wrote **`x/hirforms.py`**:

    ./python x/hirforms.py sql_render                # every opcode a request executes, by what the graph has for it
    ./python x/hirforms.py sql_render CALL           # one opcode's sites: where, how often, the form, the source line
    ./python x/hirforms.py sql_render CALL Call      # ... only the sites whose form has an instruction of that name
    ./python x/hirforms.py sql_render --unspliced    # the bodies tried and not spliced, added up: why, and whose

It builds each compiled function's graph again with the lifter watched, and counts a request under
`sys.monitoring`. A site's line says the graph instructions made for it, what the profile saw there, and - where a
body was tried and not spliced - the chain of reasons. What it showed at the start of the block:

- **hir had no typed subscript at all.** Every `x[i]` was the interpreter's helper with the frame put in order
  round it (`Leaf`): json_stream 3,876 a request - 2,546 of them a tuple, a list or a str by an int, the lexer's
  `s[p]` 1,410 - and sql_render 447.
- **A truth test was typed only for a bool**: json_stream 3,009 a request of lists, strs, dicts and None.
- **Both stop a body from being spliced**: a `Leaf` has no form in a body (json_stream: 69 attempts to splice
  stopped at a `TO_BOOL`, by `x/hirwhynot.py`).
- sql_render's biggest "typed" instruction was the general call: 608 a request. 147 of them `type_(args[0])` -
  `type`, reached through a closure.
- http_ping's property getters, all of the shape `return check.not_none(self._ref())`, were tried and refused:
  "no way through it returns <- CALL <- CALL".

## 4. What was typed

Each is an instruction of the graph with its own lifting rule and lowering rule, and tests against the interpreter
on every way out (`check`). The rules on builtin types are a family of their own - `lifting/builtins.py`,
`lowering/builtins.py` - and the rest went into the families they belong to (`attributes`, `calls`), all through
the `Lifting` interface, which gained `taken_for`, `int_of`, `as_object`, `settle`, `take` and `next_in_block`.
`lifter.py` itself gained the dispatch lines, a closure's cell read beside the top-level one, and what a constant
is where ways meet. A new typed form is four places: the instruction (`ir/ops.py`), a lifting rule, a lowering
rule, a dispatch line.

| form | what it is | measured for |
| --- | --- | --- |
| `Truth` | `TO_BOOL` of a list, tuple, str, bytes, dict (its size) or int (its sign); None is a guard and False; a machine number a compare | json_stream 3,009 |
| `Item` | `x[i]` of a tuple, list or str by an int, negative or not: one call of the runtime's (`paal_tuple_item`, `paal_list_item` - listobject.c's lock-free read - `paal_str_item`); a str's item is known to be a str to what compares it next | json_stream 2,546, sql_render 164 |
| `IsInstance cached` | the class asked about is one constant thing - a class whose metaclass is `type`, a tuple of such: the site keeps two words, the type version last answered no and the one last answered yes, compared in line | json_stream 3,654 |
| a tuple of constant classes | `isinstance(x, (str, int))`: the tuple, built of globals at every call, is one constant | json_stream 648 |
| `GuardIs` + `TypeOf` | `type` reached another way than by its name, seen by the callee probe | sql_render 147 |
| `super().name(...)` | the function the lookup finds, a constant with self beside it (`plan_super`) | http_ping 30 |
| `CallRecord dataclass` | a dataclass, or any class whose `__init__` only stores its fields, made in place - the shared planner and the runtime's `paal_new_dataclass`, which hir had left unused; also a class of a metaclass with no `__call__` of its own whose `__init__` stores through `self.__dict__` (omlish's) | http_ping, sql_render 31 |
| `obj.__dict__['name']` | the instance's own value, one load (`_rt.plan_own_value`): the line a property that shadows its field is made of | sql_render 64 getters |
| `GuardNoDict` | a method read off a type whose instances get a dict on first use (`out.write(s)`, a StringIO): CPython's `LOAD_ATTR_METHOD_LAZY_DICT` | json_stream 932 |
| a constant where ways meet | `f(a if c else b)`: the callable lies on the stack across the branch, and was a phi of itself and itself; a call cannot know a phi. Also through a loop (`Lifting.settle`) | marshal 43, http_ping 17 |
| a call of what the graph knows | a callable that is a constant function - an instance called, what `super()` found, what a closure holds - is the known call, or its body, whatever the site was seen to call | sql_render 107 |

Two decisions in these that are the cost model's (docs/81), not taste:

- **`Item` is a call, not code in line.** The lock-free list read is sixteen instructions and a
  try-incref-compare; in line that is two 64-byte lines at every site, and a line a request passes through costs
  what 150 instructions do. One shared helper is lines every site reuses.
- **`IsInstance`'s cache is two words and two compares**, not a hash of anything: a type's version is unique to
  one state of one type (docs/39), so "the version last answered yes" is the whole key. Two words rather than
  one because the commonest site sees one type that is and one that is not.

## 5. Bodies

What `x/hirforms.py <program> CALL` and `... LOAD_ATTR` said kept bodies from being spliced, weighed by executions
a request (at `90ce405`: before the own-value read, the lazy-dict method read and the closure body below):

| | http_ping | marshal | json_stream | sql_render |
| --- | --- | --- | --- | --- |
| too long, a loop, or a handler | 174 | 30 | 749 | 32 |
| a generator, `*args`, keyword-only | 11 | 4 | 880 | 4 |
| no way through it returns: a call it cannot make | 49 | 10 | 930 | 30 |
| ... an attribute read with no form | 17 | 2 | 4 | 101 |
| ... a compare, a containment test, a subscript | 32 | 25 | 2 | 19 |
| a closure | 4 | 0 | 3 | 13 |

What was done about it:

- **A body inside a body may end one way by leaving at its own call.** A nested body cannot say where it has got
  to (only the outermost can: docs/79), so an instruction it had no form for refused it whole - and then the body
  it was in, where that left no way through that returns. But a nested body has done nothing that can be seen, so
  its way out is its call made again by the interpreter from the frame of the body it is in; `_frame_state`
  already made exactly that state for its guards. `check.not_none(x)` is a checker whose failing way is a call of
  what raises: every property of the shape `return check.not_none(self._ref())` is spliced now.
- **A body stores a machine number** (`self.n = self.n + 1`): the number is given its object there.
- **`obj.__dict__['name']`** and the lazy-dict method read (the table above) are forms a body may hold.
- **A closure's body** (section 8).
- **The size limit stays at 48 instructions.** 72 and 120, timed (`x/hirvary.py ...
  "inline72=@T;hir.lifting.lifter:_MAX_INLINE_INSTRS=72"`): http_ping 0.955x and 0.951x against 0.964x - inside
  what four processes disagree by - json_stream 0.926x and 0.935x against 0.922x, the other two unchanged.

The same tally at the end (`./python x/hirforms.py <program> --unspliced`, at `0d72d61`):

| | http_ping | marshal | json_stream | sql_render |
| --- | --- | --- | --- | --- |
| too long, a loop, or a handler | 175 | 30 | 1,810 | 32 |
| a generator, `*args`, keyword-only | 12 | 4 | 882 | 17 |
| no way through it returns: a call | 51 | 10 | 931 | 139 |
| ... an attribute read | 17 | 2 | 4 | 37 |
| ... a compare, a containment test, a binary operation | 35 | 25 | 0 | 19 |
| ... something else (a truth test, a delete, a list or tuple made) | 21 | 0 | 2 | 0 |
| makes cells of its own | 0 | 0 | 1 | 3 |

It did not shrink, and that is not a loss: a site is in the tally only where the graph knows the callee, and
the block made it know more of them. json_stream's "too long" grew by a thousand because
`JsonStreamParser.__call__` (665 a request) and `JsonValueBuilder.__call__` (395) are calls of a known function
now - instances called - and their bodies are loops. sql_render's "a call" grew by a hundred because
`PartTransform.__call__` (70) and `PartRenderer.__call__` (37) are known and are each one call-out
(`return self._transform(part)`); its attribute reads fell from 101 to 37, the getters. "A closure" is gone as a
reason; the thirteen calls it hid are `*args` (section 8). What is left, largest first: bodies that are loops,
which are not for splicing; generators; and **a call inside a body** - json_stream 931 (`_format_scalar` 271 and
`JSONEncoder.encode` 259, both through a call with keywords), sql_render 139, http_ping 51.

## 6. What it bought

`./python x/hirvary.py http_ping,marshal,json_stream,sql_render --jobs 8 --repeat 6 "start=@T0;" "now=@TF;"
"direct=@TF;install:direct_entries=True"`, with `T0` a worktree of `3adf6f7` (the block's start: docs/86's code,
lint and one test fixed) and `TF` of `0d72d61`; ms a call, medians of six processes:

| | start | now | | with direct entries | |
| --- | --- | --- | --- | --- | --- |
| http_ping | 7.259 | 6.831 | **0.941x** | 6.754 | 0.930x |
| marshal | 3.528 | 3.177 | **0.901x** | 3.194 | 0.905x |
| json_stream | 4.570 | 4.189 | **0.916x** | 4.138 | 0.905x |
| sql_render | 4.083 | 3.470 | **0.850x** | 3.496 | 0.856x |

Along the way, the same command with other trees (each run has its own "start"; compare along a row):

| | `5f98cce` Truth, Item, number locals | `eb9c6c0` + isinstance, bodies | `2db9105` + constants, super, dataclasses | `0d72d61` + own values, closures, lazy dicts, known calls, omlish records |
| --- | --- | --- | --- | --- |
| http_ping | 1.012x | 0.991x | 0.964x | 0.941x |
| marshal | 0.990x | 0.976x | 0.914x | 0.901x |
| json_stream | 0.949x | 0.932x | 0.922x | 0.916x |
| sql_render | 0.974x | 0.960x | 0.937x | 0.850x |

(The first two columns are one run of six processes a side, the third one of four, the last one of six. http_ping's
1.012x is what six processes do not settle on that program - the same code measured 0.996x in the run before.)

Against the other engines, `./python x/hirbench.py real` at `0d72d61` (the least of several rounds; ms a call):

| | interpreter | built-in | hir | hir, direct entries | hir, no hook | hir / built-in |
| --- | --- | --- | --- | --- | --- | --- |
| http_ping | 9.188 | 7.604 | 6.505 | 6.376 | 6.633 | 0.86x |
| marshal | 4.793 | 3.260 | 2.939 | 2.944 | 2.987 | 0.90x |
| json_stream | 6.264 | 4.832 | 4.069 | 3.955 | 4.406 | 0.84x |
| sql_render | 5.117 | 4.128 | 3.382 | 3.336 | 3.436 | 0.82x |

(The tool's own note: marshal was still compiling when the built-in, hir and direct-entries columns were
measured.) hir is 0.61x to
0.71x of the interpreter; the built-in engine 0.68x to 0.83x.

Instructions a request against the built-in engine (`./python x/hirdiff.py <program>`; both sides stepped in the
same run):

| | at the start | `d7fa8b4` | `b95fd7c` | `0d72d61` |
| --- | --- | --- | --- | --- |
| http_ping | 1,002,742 / 972,461 = 1.031x | 0.950x | 0.920x | 904,853 / 980,985 = 0.922x |
| marshal | 516,611 / 507,776 = 1.017x | 1.008x | 0.953x | 485,839 / 504,102 = 0.964x |
| json_stream | 14,341,560 / 15,291,098 = 0.938x | 0.874x | 0.866x | 13,181,410 / 15,238,065 = 0.865x |
| sql_render | 1,657,825 / 1,712,131 = 0.968x | 0.931x | 0.894x | 1,448,343 / 1,714,904 = 0.845x |

What a request executes, by what hir made of it (`x/hirweights.py`): 91% to 94% typed, 2.3% to 4.0% left as the
bytecode instruction; nothing refused that was not refused before (one function of marshal's, `unsupported_op`).

**Direct entries** (docs/80; still a switch, still off) looked 1% to 3% ahead on http_ping and json_stream in both
tables, so they had a run of their own at the end, twelve processes a side (`... --repeat 12 "now=@TF;"
"direct=@TF;install:direct_entries=True"`): http_ping 6.724 against 6.855 ms (1.020x - its twelve fall in two
groups, five at the default's time and seven 2% to 4% above), marshal 0.999x, json_stream 0.986x, sql_render
0.994x.
Level, as docs/81 left them, with json_stream a little ahead; nothing here to flip the switch for.

## 7. Number locals

`paal/tests/test_debugging.py` has a loop of seventy locals, each `x_k = i + k`, with `flag[0]` in its condition.
`flag[0]` was the one instruction that put the frame in order each time round; typed, nothing does, all seventy
locals stay machine numbers - and the function took thirty seconds in the back end before failing (it had always
failed there, on pyqbe's 64 parallel moves, in five seconds). Two causes, both older than this block and both on docs/84's
list as one line ("every way out of typed code boxes every local held as a number"):

- **Every way out gave each number local its object in line**: look at the slot, compare the value, make the
  object, store, close the old one - about 150 bytes, for each such local, at each way out. That is
  `paal_local_int` / `paal_local_float` now: one call a local.
- **Nothing bounded how many locals are numbers at once.** `_MAX_NUMBER_LOCALS = 16`; the ones past it are objects
  in their slots, as any other local.

That loop: 421 KB and 8.8 s of compile with the bound alone; 81 KB and 1.4 s with both. It compiles in the
optimizing tier for the first time.

## 8. The wrapper splice

**Built: a closure's body is spliced** (docs/86 section 4, step 1). The function a body is of is known as an
object wherever it is spliced, and a function's cells are its own for good - so `LOAD_DEREF` in a body reads a cell
that is a constant of the caller's code. Where the cell holds a definition (a function, a class, a module: what a
closure mostly closes over to call) it is taken to stay that, behind a guard that compares the cell's word
(`GuardCell`), and is a constant a call can know: `return f(x) + 1` with `f` closed over is `f`'s body. A body
the interpreter finishes (docs/79) is finished in a frame that has the cells in it. A body that makes cells of
its own is still not spliced.

**Not built: `*args` and `**kwargs` as virtual values.** Three measurements say why it would have been
machinery with nothing to show:

1. *Closures were not what kept bodies out*: 20 calls a request across the four programs (the table in section
   5). I wrote docs/86's "that comes first" from reading one function, again.
2. *Almost nothing with `*args` is refused for it.* json_stream's 880 "not plain" callees are generators;
   http_ping's one varargs callee has a loop. With closures spliced there is one: `functools.singledispatch`'s
   wrapper, 13 calls a request in sql_render (`as_name(o)`, `as_ident(o)`) - counted under "a closure" in that
   table, and `*args` is what stops it now. It is the same shape as the wrapper below -
   `return dispatch(args[0].__class__)(*args, **kw)` - a call-out of what a lookup found.
3. *The dispatch wrapper is not a known callee at its call site.* `self._render(part)` reads a bound method out of
   the instance's dict - put there by the descriptor on first use - and calls it: the profile says "a bound
   method of this code", and the code is every dispatching method's.

And one thing that is not a measurement. The wrapper is

    def __call__(self, *args, **kwargs):
        if (impl_att := dispatch(type_(args[0]))) is not None:
            return getattr_(self, impl_att)(*args, **kwargs)

Its whole point is the last call, of something found by name at run time. A spliced body has no frame, and a call
needs one to be made from. docs/73 (`73-hir-assessment-and-design.md`) is the rule for exactly this: never a
physical frame for an inlined call - purity lifted by "reconstructing physical frames *only* on the cold
deopt/exception bailout path, or lazily right before an un-inlined call-out", with "tracebacks, `sys._getframe()`,
PEP 667 `f_locals` ... across any depth of inlined frames behav[ing] identically to the interpreter". A frame made
right before the wrapper's call-out has `args` and `kwargs` as its locals, as objects. So the tuple and the dict
are made after all, and so is the frame: on the way that matters nothing is saved but the call *of* the wrapper.
The only way to save the rest is for the implementation to run with the wrapper's frame absent - which a
traceback through it, and anything that walks the stack, would see. **That is a decision of yours, not
something to slip in**: docs/81 section 9 assumed it without saying so.

**What the pattern costs now** (`x/hirdiff.py sql_render`, 147 dispatches a request): the wrapper's own generated
code 42,960 instructions a request (292 a dispatch), `Dispatcher._StrongCache...dispatch` 28,518, `Dispatcher.dispatch`
16,611 - 88,089 of sql_render's 210,536 instructions of generated code, and three frames a dispatch besides.
(What this block typed inside the wrapper - `not args`, `args[0]`, `type_(...)` - is in those numbers already.)

**What its chain would need**, in the order a dispatch runs:

1. *The read `self._render`.* It was typed - an instance value with the descriptor behind it - and is not any
   more: a renderer is made per request, the value is put in its dict on first use, so the first read of each
   instance finds nothing and leaves; sixty-four of those are a storm, and the site is given up
   (`x/hirgraph.py sql_render PartRenderer.__call__`: `despecialized (4,)`). This is `functools.cached_property`'s
   shape too. It wants the read's absent case to be the interpreter's read on a path of its own, not a way out -
   or the engine's count of ways out against executions (docs/81), which today is only for spliced bodies.
2. *The callee.* The probe records a bound method by its function's code; splicing needs the function, by
   identity (one word more, kept alive as noted types are).
3. *The wrapper's body*: a closure (built), with `*args` (not built; the frame question above).
4. *`dispatch(...)`*: a bound method held in a cell. A cell that holds a bound method of a plain function could be
   a constant as a definition is, and the call then knows function and self.
5. *`self._cache.dispatch(cls)`* inside it: an instance attribute of a constant object that holds a closure -
   known only by guarding the field's value.
6. *That closure's body*: `abc.get_cache_token()` - a C call with no form in a body - and `dct[cls]` under
   `try/except KeyError`, a dict subscript by a class in a nested body.

(1), (2) and (4) are each small and useful on their own; (3) waits for your answer; (5) and (6) are the kind of
thing that should be measured again once (1) to (4) are in.

## 9. What was run

Each from a snapshot of its commit (a detached worktree, the built `_rt` copied in), so the working tree stayed
free to edit; nothing else running while a whole-tree run was.

| | `fb5c7a8` docs/86's code | `d7fa8b4` | `0d72d61` the block's code |
| --- | --- | --- | --- |
| the whole tree (`pytest paal -n 40`) | 3,617 passed | 3,651 passed, 1 failed: docs/42's flake (section 1), fixed after | 3,679 passed, 169 skipped, 8 xfailed |
| hir's tests, `--direct-entries` | 382 | 417 | 444 |
| hir's tests, `--hir-refs 8` | 382 | 417 | 444 |
| the shared suite, `--engine hir` | 397 passed, 1 failed: the virtual timer (section 1) | 398 | 398 passed, 263 skipped |
| ... `--hookless` | 387 | 387 | 387 passed, 274 skipped |
| emulated arm64 (`x/a64/run.sh`, the test files of what changed) | 183 passed | 116 passed, 1 failed: my wall-clock bound (section 10), removed | 239 passed |
| soak, hir | full: 0 differing | quick: 0 | **full: 1 differing** (below) |
| soak, hir with no hook | full: 0 | quick: 0 | full: 0 differing |
| soak, the built-in engine | full: 0 | quick: 0 | full: 0 differing |
| soak, hir with direct entries (quick) | 0 | 0 | 0 differing |

(A full soak is 110 modules of CPython's own tests, three rounds each, against the same rounds in the plain
interpreter. Not counted as differing: the tests CAVEATS.md accounts for - `test_slots`, `test_super_deep`.)

Also at `0d72d61`: a quick validation an hour before the full one, with a timing running beside its whole-tree
run - one failure there, `paal/tests/test_generators.py::test_generators_match_the_interpreter` (a test of the
built-in engine that waits for its optimizing tier; six reruns and the whole tree alone passed) - and a full-way
soak under hir of the 36 modules the new forms meet most, alone: 0 differing.

### The one difference: `test_queue`'s `test_reentrancy`

`test.test_queue.CSimpleQueueTest.test_reentrancy`, in one round of three:

    class Circular(object):
        def __init__(self):
            self.circular = self

        def __del__(self):
            q.put(next(gen))

    while True:
        o = Circular()
        q.put(next(gen))
        del o
        results.append(q.get())
        if results[-1] >= N:
            break

    self.assertEqual(results, list(range(N + 1)))

and `results` was every number but 4186. A value that vanishes is what a wrong way out of compiled code looks
like - `next(gen)` run, then run again by the interpreter - and this block added ways out. So: a bug of mine
until shown otherwise. It is shown otherwise:

- The test's own comment: it "exploits the fact that `__del__` in a reference cycle can be called any time the
  GC may run". On the test's thread, that is between two of its instructions, and the `__del__`'s two steps - take
  the next number, put it - never interleave with the loop's same two.
- Free-threaded CPython runs a collection on the thread whose allocation brought it on, and the finalizers with
  it. With paal installed there is a second thread that allocates - the compile thread - and CAVEATS.md already
  said finalizers can run there. Then one thread takes 4186, the other takes 4187 and puts it first: out of
  order. And a put that comes late enough - after the 10000 the loop stops at - is a value the test never sees.
- **`x/finalizerthread.py`** (new) runs the test's body and notes, through `gc.callbacks`, which threads collected
  during each run. On the idle machine, one process a line, 300 runs each:

| `./python x/finalizerthread.py` | failed | runs in which another thread collected | failed with none |
| --- | --- | --- | --- |
| `plain` | 0 | 0 | 0 |
| `thread` - no JIT, a second thread that only allocates | 25 (14 out of order, 11 a value never seen) | 30 | 0 |
| `thread 300 py` - the same, `queue`'s pure-Python SimpleQueue | 5 | 35 | 0 |
| `hir` | 4 | 4 | 0 |
| `builtin` | 1 | 2 | 0 |

So it is CPython's, with any second thread that allocates; paal brings the thread. How often depends on how busy
the machine is; that it happens only beside another thread's collection does not. The full soaks before this
one never met it because a collection has to fall on the compile thread inside the test's few milliseconds.
What was missing was the test in the soak's `KNOWN` - both classes that have it, for the same reason - and a
sentence in the caveat on what it means for a program of one thread: its `__del__`s run *beside* its code, not
only between its instructions (as they do in any free-threaded program with a second allocating thread).
Commit `13f0ee8`; the full hir soak again from a snapshot of it: 110 modules, 0 differing (the queue test passed
all three rounds, as it mostly does). And at the very end, with the hour that was left: the whole tree at
`ab9e2a3` (the soak's list, the notes and this document are all that changed after `0d72d61`), alone - 3,681
passed, 167 skipped, 8 xfailed; and two more full soaks from the same snapshot, side by side - hir a third time,
and hir with direct entries the full way, which had only ever had the quick one: 0 differing each.

I also went back over the one thing this block added that could have done it - a body inside a body ending a
way by leaving at its own call, which the interpreter then makes again (section 5). What makes that right is
that such a body has done nothing that can be seen: a store in it is refused (`lifting/attributes.py`: "a body
that cannot say where it has got to changes nothing that can be seen: its way out is the call made again"), a
call in any body is another body spliced in or refused (`lifting/calls.py`: "in a body with no frame: nothing may
run Python there"), and what is left reads, computes and returns. The test's loop has no such body in it.

## 10. What I got wrong

- **My gate was not the project's.** `make check` existed; I ran two of its three tools for weeks.
- **I committed a test with a wall-clock bound** (a compile under twenty seconds) - forty-three on emulated arm64.
  The quick validation caught it.
- **Three of my new tests were stateful** (a counter on a class that the test itself mutated a thousand times, two
  functions that accumulate) and failed for it under `--hir-refs` or in `check`. A function held to the
  interpreter by `check` has to give the same answer every time it is called.
- **docs/86's order for the splice was a guess from one function's source.** Section 8.

## 11. Next

By what this block measured:

- **Your decision on the wrapper's frame** (section 8), and then - whichever way - items (1), (2) and (4) there.
- **The lazily filled attribute** (item 1) deserves doing for its own sake: it is `cached_property`.
- **A call inside a spliced body, with its frame made right before the call** (docs/73): json_stream has 931
  calls a request to bodies refused for it, sql_render 139, http_ping 51. It is the largest single thing left in
  the tally of section 5 that is not a loop or a generator - and if the wrapper's frame stays, it is what the
  wrapper's own call-out stands on.
- **`Dispatcher.dispatch`** is `return self._cache.dispatch(cls)` and 113 instructions of generated code a call:
  two guarded reads that each take and give up a reference, the known call's window, the breaker check. Your list
  after docs/81 (references held longer than needed, guards asked twice) is where that is.
- **Leaving a way out's number locals to one call** rather than one a local (section 7): the seventy-local loop is
  still 81 KB.
- From docs/84, untouched: the first tier's policy (promoted after 8 entries), warming up.

Run `x/hirdiff.py` and `x/hirforms.py` first.
