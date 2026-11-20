# 86 - Three forms back, and what the wrapper splice needs

2026-11-20, ninety minutes, on your word after docs/84: "Go ahead for the performance block, do *not* delete
baseline (keep it running and happy for the foreseeable future), and go ahead with the `*args/**kwargs` splicing."
(docs/85, the back end's code-quality pass, was read and taken as it stands.)

Times are `x/hirvary.py --jobs 6 --repeat 6` on the idle container, every variant from a snapshot (medians of six
processes a side; compare along a row).

## The short version

1. **Where hir was behind the built-in engine on json_stream is one thing** (section 1): a NamedTuple made
   through the general call. `x/hirdiff.py json_stream` put hir at 17.09M instructions a request against 15.47M,
   with *less* generated code executed - the difference is the class's `tp_call`, its generated `__new__` (a
   Python function, a frame, a tuple of the arguments) and `tuple.__new__` behind it.
2. **Three forms are instructions of the graph now** (section 2): a NamedTuple made in place (`CallRecord`);
   `==` and `!=` of two strs as a flag (`StrEqual`); and `f(*args, **kwargs)` with no keywords given making no
   dict of them (`GuardEmptyDict`).
3. **What it bought** (section 3): **json_stream 0.821x** (5.51 -> 4.53 ms a call; 17.1M -> 14.4M instructions a
   request, now under the built-in engine's 15.5M), **sql_render 0.949x**; marshal and http_ping as they were.
   Of the 21.6% json_stream lost when hir stopped leaning on the built-in tier (docs/82), 18 are back.
4. **The `*args/**kwargs` splice** (section 4): the piece built is the one in the wrapper's own code. Putting
   the wrapper's body in its callers needs one thing docs/81 section 9 did not say: the wrapper is a closure,
   and the lifter splices no body that has free variables. That comes first; the order is in section 4.
5. **It works** (section 5): the whole tree (3,617 passed), hir's tests with direct entries and under reference
   counting (382 each), the shared suite under hir with and without the hook, the new tests on emulated arm64,
   and quick soaks of hir, hir with no hook, hir with direct entries and the built-in engine - nothing failing,
   nothing differing. Quick soaks only: ninety minutes did not have room for the full ones.

## 1. Where the time was

`x/hirweights.py` says what a request executes, bytecode by bytecode, and what hir made of each:

| | bytecodes a request | typed | left as they are |
| --- | --- | --- | --- |
| json_stream | 263,707 | 88.4% | 5.1%: COMPARE_OP 6,370, BUILD_TUPLE 3,278, LOAD_ATTR 1,417 |
| marshal | 7,459 | 91.0% | 4.1%: UNPACK_SEQUENCE 92, LOAD_ATTR 90, BUILD_MAP 26 |
| sql_render | 17,280 | 90.4% | 6.1%: LOAD_ATTR 287, CALL_FUNCTION_EX 166, BUILD_MAP 166, DICT_MERGE 163 |

So nine in ten instructions are typed, and the instructions left as they are were never going to be 22% of
json_stream. What a count of bytecodes does not show is what a *typed* call costs when it is the general one.
`./python x/hirdiff.py json_stream` (one request stepped under each engine, at the start of this block):

| | built-in engine | hir | |
| --- | --- | --- | --- |
| all | 15,470,640 | 17,094,889 | 1.105x |
| generated code | 3,626,061 | 3,069,232 | -556,829 |
| the interpreter's own C | 7,240,970 | 8,650,534 | +1,409,564 |
| paal's runtime | 3,587,731 | 4,160,904 | +573,173 |

and outside generated code, by function, hir's surplus: `paal_call_py` +346K, `_PyObject_MakeTpCall` +296K,
`tuple_dealloc` +247K, `slot_tp_new` +217K, `paal_eval_frame` +175K, `_Py_MergeZeroLocalRefcount` +162K,
`paal_isinstance_remembered` +158K, `tp_new_wrapper` +132K. Six of the eight are one call: a NamedTuple class
called. The built-in engine has made those in place since docs/45; docs/82's list had it as "class calls" and I
had put compares and subscripts first on a guess. The diff took ten minutes to run.

`x/hirgenericwhy.py <program> <OPCODE>` is new: for the instructions of one opcode left as they are, what the
profile says of their operands. json_stream's compares: 25 sites of two strs, 14 where the left has been several
things, 7 `!=` of two strs - the lexer's `c == '"'`.

## 2. Three forms

**A NamedTuple made in place: `ops.CallRecord`.** The call of a NamedTuple class with exactly its fields
allocates the instance and fills it (the runtime's `paal_new_tuple_record`, the one the built-in engine uses),
where the callable is the planned class at the planned version; anything else is the callable's vectorcall. The
plan is the shared planner's (`paal.sites.records`) on hir's own profile; the cell the runtime checks the
class's `__new__` through is kept with the plans. Dataclasses the planner also knows are not taken yet.

**Two strs compared: `ops.StrEqual`.** `==` and `!=` where the profile has both operands strs: the runtime's
comparison on the operands where they are, its answer a flag, the branch after it a branch on the flag. Left as
it was, the instruction put both operands in the frame, tested two types, made a bool object in the frame and
gave the operands up, and the branch then asked which bool. A constant operand needs no guard. Anything the
profile has seen be something else stays the instruction: a str subclass's `__eq__` is asked.

**No dict of no keywords: `ops.GuardEmptyDict`.** The compiler turns `f(*args, **kwargs)` into `BUILD_MAP 0`,
the local, `DICT_MERGE`, `CALL_FUNCTION_EX`: a dict made and `kwargs` copied into it for the call to take apart.
The lifter takes the first three together: a guard that the local is exactly a dict and empty, and the call's
keywords are none at all - which is what an empty dict says to whatever is called. A local that holds something
leaves; a site where it always does is named by the storm and lifted as itself. It is a wager nothing recorded
stands behind, so only a tier that speculates makes it (`speculates`, from the tier's policy to the lifter):
first-tier code leaves for nothing.

Each has a test file that holds it to the interpreter on every way out (`test_records.py`, `test_strings.py`,
`test_spread.py`: 17 tests) and asserts the graph's shape on code of its own.

## 3. What it bought

`./python x/hirvary.py http_ping,marshal,json_stream,sql_render --foot --jobs 6 --repeat 6 "before=@W85;"
"after=@W86;"`, with `W85` a worktree of `a7a0afb` (where this block began: docs/84's state with docs/85's back
end) and `W86` of `cdfc22e`; ms a call, medians of six processes, and one stepped request:

| | before | after | | instructions a request | | generated code |
| --- | --- | --- | --- | --- | --- | --- |
| http_ping | 7.049 | 7.147 | 1.014x | 996,950 -> 996,805 | | 186,647 -> 185,737 |
| marshal | 3.510 | 3.503 | 0.998x | 516,913 -> 514,755 | | 94,616 -> 94,359 |
| json_stream | 5.511 | 4.525 | **0.821x** | 17,081,722 -> 14,355,974 | -16.0% | 3,069,232 -> 2,860,532 |
| sql_render | 4.277 | 4.059 | **0.949x** | 1,736,002 -> 1,660,593 | -4.3% | 223,587 -> 218,036 |

json_stream is the NamedTuples and the lexer's compares; its six processes are within 1% of each other on both
sides. sql_render is the dict that is no longer made at each of its 166 wrapper calls a request, and its records.
http_ping's 1.4% is on a request that executes the same instructions to four digits (996,950 against 996,805):
what six processes do not settle on that program (docs/83 measured 1.011x, 1.008x and 0.992x for identical
code). I did not spend twelve more processes on it in a ninety-minute block; the footprint is the answer to
"did this change its code", and the answer is no.

Against the built-in engine, json_stream executed 17.09M instructions a request to its 15.47M at the start of
the block (`x/hirdiff.py`); it executes 14.36M now.

## 4. The `*args/**kwargs` splice: what is built, and what it needs

docs/81 section 9 is the design: a wrapper spliced into its caller with `args` and `kwargs` kept as descriptions,
so that no tuple, no dict, no wrapper frame and no `CALL_FUNCTION_EX` are left. Its fifth step - the call inside
the wrapper where the wrapper is compiled on its own - is what section 2's third form begins: the dict is gone;
the call itself is still the general one.

Reading the wrapper this is for (`omcore/dispatch/methods.py`) before building steps 1 to 4:

    def __call__(self, *args, **kwargs):
        if not args:
            raise TypeError(f'{func_name} requires at least 1 positional argument')
        if (impl_att := dispatch(type_(args[0]))) is not None:
            return getattr_(self, impl_att)(*args, **kwargs)
        return base_func.__get__(self)(*args, **kwargs)

`func_name`, `dispatch`, `type_`, `getattr_` and `base_func` are **free variables**: the wrapper is a closure,
made once per dispatching method. The lifter splices no body with free variables (`_plain`), and section 9 did
not say so - I wrote it from the shape of the calls, not from the function. So the order is:

1. **A body that is a closure.** The function at the site is known as an object where the attribute read that
   found it was planned (a method on the class: `plan_method` has it), so its cells are known objects; a free
   variable is then a load from a known cell, guarded as an instance value is. That is its own piece of work,
   useful beyond wrappers (every decorator's inner function is one).
2. `*args` as a virtual tuple and `**kwargs` as a virtual dict in a spliced body; the instructions that read one
   without making it (`not args`, `args[0]`, `f(*args, **kwargs)`); making it after all at any other use; the
   way out of the body (section 9's steps 1 to 4, unchanged).
3. `dispatch(type_(args[0]))` is itself a call of a closure - a dict lookup - and `getattr_(self, impl_att)` a
   builtin with a name that is not a constant: the first wants (1) again, the second stays a call.

What a request pays for the pattern is unchanged from docs/81: a sixth of sql_render's instructions. None of
(1) to (3) is started.

## 5. What was run

From a detached snapshot of `92b4c36` (the three changes; nothing of the code after it), 21:02 to 21:26 UTC:

| what | result |
| --- | --- |
| the whole tree, `pytest paal -n 40` (the built-in engine's suite in it) | 3,617 passed, 169 skipped, 8 xfailed |
| hir's tests, `--direct-entries` | 382 passed |
| hir's tests, `--hir-refs 8` | 382 passed |
| the shared suite, `--engine hir` | 398 passed, 263 skipped |
| the same, `--hookless` | 387 passed, 274 skipped |
| emulated arm64: `test_records.py`, `test_strings.py`, `test_spread.py`, calls, basics, generic | 63 passed |
| `paal.tools.soak --engine hir` | 24 modules, 0 differing |
| `paal.tools.soak --engine hir --hookless` | 24 modules, 0 differing |
| `paal.tools.soak --engine hir --direct-entries` | 24 modules, 0 differing |
| `paal.tools.soak` (the built-in engine) | 24 modules, 0 differing |

**Not run: the full soaks** (110 modules). The last ones are docs/84's, on `6b3f1e2`, before these three changes
and before docs/85's back end (whose own document reports them on its commit). They are the first thing to run
in the next block.

## 6. What I got wrong

- **I ordered the performance list by guess.** docs/82 put "compares, truth tests, subscripts by operand type"
  ahead of class calls for json_stream. `x/hirdiff.py` says which C functions one engine runs and the other does
  not, and had been in the tree all along.
- **The splice's design left out the closure.** Above. A design for splicing a particular function starts from
  that function's `co_freevars`.

## 7. Next

By what the measurements of this block say, not by guess:

- **Dataclass constructors.** The shared planner knows them (`RecordCtor` of kind 'dataclass',
  `paal_new_dataclass`); `CallRecord` takes NamedTuples only. The same shape of win wherever a program makes
  records with `__init__`.
- **`BUILD_TUPLE` as an instruction.** json_stream: 112,642 instructions of generated code a request and 3.4% of
  its lines (`x/hirlines.py json_stream`), 25 sites at 160 bytes each, for tuples built from values the graph
  already holds.
- **`paal_isinstance_remembered`**: +158K instructions a request on json_stream against the built-in engine,
  which answers in line.
- **`Release`** is 11% of json_stream's lines of generated code, `GuardType` 5.7%, `GuardGlobal` 4.3%: your list
  after docs/81 (references held longer, guards asked twice) is still the list.
- **A closure's body spliced** (section 4), and then the wrapper splice: a sixth of sql_render.
- From docs/84: every way out of typed code boxes every local held as a number; the first tier's policy
  (promoted after 8 entries, nothing held constant); warming up.

Run `x/hirdiff.py <program>` first.
