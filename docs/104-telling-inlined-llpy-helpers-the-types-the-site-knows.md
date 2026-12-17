# 104 - Telling an inlined llpy helper the types its site knows

2026-12-03, on `70d570a` (docs/101). A question from the owner, its answer, and the missing piece built and measured.
Two commits: `edbb983` (the channel, the sites that use it, and the switch that measures it - every table below that
compares "not told" with "told" runs there) and the one this document is in (the switch out).

Interpreter: CPython 3.15.2t built with PGO and LTO (`~/.pyenv/versions/3.15.2t-pgo-lto`, built in this block;
`.venv` is made from it and the plain build's is kept as `.venv-plain`). amd64, a Zen 2. Every timing and footprint
was run on four logical CPUs (`taskset -c 3-5,27`), compile threads included, on a machine with other users.

## 1. The question and the answer

`paal/llpy` writes CPython's internals as Python that compiles to MIR - called (a stub, compiled once at boot) or
inlined at a site. One of its points was that an inlined helper could be compiled for what its site knows: always
handed a `tuple`, it would lose its type check and its other arms. Does it?

`./python x/llpyfacts.py` prints the evidence (tables 0 to 2; amd64 instructions; `generic_item` is a helper written
in the script for the purpose - a `tuple` arm, a `list` arm, a call for the rest):

1. **For what the site passes as a constant: yes, and it is in use.** The compiler tracks constants while it lowers
   the AST (`Val.cval`) and never lowers the arm a decided test does not take. `tuple_item_inline` with a runtime
   index is 14 instructions, with `Const(0)` 7; `dict_probe0_gen_inline` with `is_int` a runtime value is 241, with
   `Const(0)` - as hir's lowering passes it - 201; `generic_item_tp`, handed the type as an argument, is 36 with a
   loaded type and 7 with `Const(tuple)`. The same mechanism makes the stubs: 81 of the 285 registered are one of 27
   functions compiled for a `spec`. And types are specialized by hand, above llpy: there is a `tuple_item_inline`
   and a `list_item_fast_inline`, and hir picks.
2. **For what the helper reads from memory - an object's `ob_type` - no.** It was a load like any other. hir guards
   `GuardType frozendict`, then inlines a probe that loads `ob_type` again, compares it with `frozendict` again, and
   carries the whole exact-`dict` arm (the ownership tests, the fallback) that can never run.
3. **The backend does not make up for it.** Its load forwarding and value numbering remove the helper's test only
   when guard and helper read through the same temporary, nothing that may write memory lies between, and both
   spell the test `==`: a guard and `generic_item` (36 instructions by itself) are then 15 together. With the test
   spelled `!=` on either side they are 40; with a call between, 46; a store between, 41. And in the shape hir
   really emits - every instruction untags the object pointer again for itself (`_obj` -> `sr_as_obj_borrow`) -
   41: it never fires. (`load.load_opt` also runs before `gvn.gvn`, `paal/qbe/driver.py`.)

So: possible, not happening, and what was missing was what the owner guessed - a way for the site to say "this
object is exactly an X" to the compiler that lowers the helper.

How much there is to say (table 0): of 120 `@mir_inline` functions, 24 are named in `paal/hir` (inlined by its
lowering), and 8 of those read an `ob_type` in the code they inline: the four dict probes (through
`is_dict_lockfree`; the generic two the key's as well), `ord_fast_inline`, and three `store_attr_*` helpers, which
read the type of an instance of a class statement's class. The first five are told now; the last three are heap
types (section 6).

## 2. What was built

### llpy: `emit_inline(..., exact={'dict_obj': frozendict})`

`paal/llpy/compiler.py`. `exact` names runtime parameters and the type their object is exactly of. The compiler
keeps `MIR value -> the type's address` (`_Compiler._exact`) - by the value and not the name, so the fact follows
the object through a cast (`PyDict(dict_obj)`), another name, and into a helper inlined in turn
(`is_dict_lockfree`). Any `X.ob_type` whose `X` is such a value evaluates to a constant, `Val(Const(tp), _PTR, tp)`,
and from there nothing is new: the comparison folds, `_lower_branch` lowers only the arm taken, `in (A, B)` and
`!=` fold the same way. No new IR, no pass, nothing in the backend; some forty lines.

Only for types of which it can be said for good (`exact_type_addr`): the interpreter's static, immutable types.
Refused with a `TypeError`: a heap type (a class statement's, a namedtuple's: `__class__` may be assigned, and the
type may die), a type without `Py_TPFLAGS_IMMUTABLETYPE`, a module type (the one static type whose objects may
change class), a name that is not a runtime parameter of the helper, a parameter that is not a pointer, and one
value said to be of two types.

### hir: who says it, and on what ground

`paal/hir/lowering/builtins.py`, `_exact(...)`, at the five helpers:

| instruction | helper | told | the ground |
|---|---|---|---|
| `DictItem`, `DictGet` | `dict_probe0_str_inline`, `dict_probe0_gen_inline` | `dict_obj`: `frozendict` where `op.frozen`, else `dict` | the instruction's contract: the lifter makes it only for an object it guarded to be, or made as, exactly that |
| `Contains` (kinds `dict`, `frozendict`) | `dict_probe0_contains_str_inline`, `dict_probe0_contains_gen_inline` | `dict_obj`: `op.kind` | the same |
| `Ord` | `ord_fast_inline` | `obj`: `op.kind` - `str`, `bytes`, or nothing | `Ord.kind`, new: written by `EliminateGuards` |

`Ord` had no such contract (it takes anything and leaves on a miss), so the guard pass writes one where it can: in
`_eliminate_immutable`'s dominator walk, beside the `key_type` it already writes on dict instructions, an `Ord`
whose argument is a `str` or `bytes` by its making (`Value.type`) or by a guard that dominates it (`seen_imm_cls`)
gets `kind`. The graph prints it: `Ord str v4`.

### Why it is sound

A dict instruction's type is its contract, established where it is made. `Ord.kind` stands on its guard exactly as
a guard taken out for repeating an earlier one stands on that one - the same walk, the same table - and on the same
condition: the instruction stays after the guard. No pass moves an `Ord` (`HoistInvariants` names the instructions
it moves, and `Ord` is not among them; guards themselves only move earlier). A pass that would move one has `kind`
to drop.

### Tests

- `paal/llpy/tests/test_llpy.py::test_emit_inline_compiles_for_the_types_the_site_says`: a helper with a `tuple`
  arm and a `list` arm that reads the type through a nested helper and through a struct alias: told, its type tests
  go from 2 to 0 and its loads from 6 to 2 (`tuple`) or 3 (`list`), and it runs natively to the same answers; every
  refusal above; `dict_probe0_str_inline` told `dict` and told `frozendict` answers as untold over 128 keys.
- `paal/hir/tests/test_site_types.py`: what the lowering tells each probe, for a `dict` and a `frozendict` with str
  and with int keys, and `Ord` with and without a known type - each then run against the interpreter on the types
  it was compiled for and on the ones it was not (the other dict type, a dict subclass that overrides the methods,
  missing keys, things that are not keys; `bytes` for `str`, empty and two-character strings, an int).

## 3. What it does

### To the code

`./python x/llpyfacts.py` (tables 3 and 4; amd64 instructions - arm64's are beside them in the output):

| | not told | told |
|---|---|---|
| `d[k]`, the whole compiled function, exact `dict` | 321 | 316 |
| `d[k]`, the whole compiled function, `frozendict` | 320 | 209 |
| `dict_probe0_str_inline`: `dict` / `frozendict` | 199 / 198 | 194 / 85 |
| `dict_probe0_gen_inline`: `dict` / `frozendict` | 246 / 245 | 241 / 123 |
| `dict_probe0_contains_str_inline`: `dict` / `frozendict` | 131 / 130 | 126 / 67 |
| `dict_probe0_contains_gen_inline`: `dict` / `frozendict` | 178 / 177 | 173 / 105 |
| `ord_fast_inline`: `str` / `bytes` | 55 / 55 | 40 / 15 |

A `frozendict`'s probe loses more than half of itself - everything a `dict` another thread may be writing needs.
An exact `dict`'s loses the one question "or is it a frozendict".

### To the instructions and the time of a lookup

Small loops over the instructions concerned, each key found at its first probe (`x/sitetypes.py`, at `edbb983`):

    taskset -c 3-5,27 ./python x/sitetypes.py steps                      # one call single-stepped: exact
    taskset -c 3-5,27 ./python x/sitetypes.py time --repeat 3 --pads 8   # and --pads 4, an earlier run

Instructions: generated code's, a trip of the loop (the list's iteration, the guards, the lookup, the add). Time:
told over not told - the geometric mean, over 8 (and 4) layouts of the loop, of the ratio of the medians of three
processes a setting; in brackets the least and the greatest of the 8 layouts' ratios.

| loop | instructions, not told -> told | | time, 8 layouts | 4 layouts |
|---|---|---|---|---|
| `frozendict`, `d[k]`, str keys | 155.31 -> 146.58 | -5.6% | 0.896 (0.876 .. 0.910) | 0.904 |
| `frozendict`, `k in d`, str keys | 143.16 -> 128.28 | -10.4% | 0.850 (0.792 .. 0.900) | 0.854 |
| `frozendict`, `d[k]`, int keys | 157.30 -> 146.58 | -6.8% | 0.900 (0.890 .. 0.911) | 0.894 |
| `frozendict`, `k in d`, int keys | 142.16 -> 130.54 | -8.2% | 0.875 (0.792 .. 0.938) | 0.862 |
| `dict`, `d[k]`, str keys | 172.31 -> 168.31 | -2.3% | 0.910 (0.881 .. 0.931) | 0.907 |
| `dict`, `k in d`, str keys | 160.16 -> 156.16 | -2.5% | 0.872 (0.816 .. 0.920) | 0.868 |
| `dict`, `d[k]`, int keys | 174.30 -> 170.30 | -2.3% | 0.963 (0.928 .. 1.000) | 0.966 |
| `dict`, `k in d`, int keys | 159.16 -> 155.16 | -2.5% | 0.945 (0.914 .. 0.996) | 0.969 |
| `ord(c)`, `c` an item of a str | 73.07 -> 69.07 | -5.5% | 0.981 (0.828 .. 1.054) | 0.934 |

The exact `dict` loses four instructions a lookup (the test's three and a jump) and, with str keys, 9 to 13% of its
time - in every one of the twelve layouts, and far more than four instructions in 170 account for. Why is not
known: this container gives no hardware counters (`perf_event_open`: not permitted). `ord`'s 2% is inside what
its layouts differ by.

### To the real programs

`taskset -c 3-5,27 ./python x/sitetypes.py sites` - of the helpers hir's lowering inlines, how many are told
something (any commit from `edbb983`):

| program | helpers inlined | told | which |
|---|---|---|---|
| http_ping | 172 | 30 | every one a probe of an exact `dict` |
| marshal | 188 | 25 | the same |
| json_stream | 100 | 1 | the same |
| sql_render | 108 | 12 | the same |

No `frozendict` and no `ord` of a known type in any of the four: what the real suite gets is the four
instructions, at 1 to 30 sites.

`taskset -c 3-5,27 ./python x/hirvary.py http_ping,marshal,json_stream,sql_render --foot
was=hir.lowering.builtins:SITE_TYPES=False now=` at `edbb983`, one process a variant:

| program | ms a call, not told -> told | | instructions a request | generated code's |
|---|---|---|---|---|
| http_ping | 5.389 -> 5.276 | 0.979x | 729439 -> 724979 | 295095 -> 295001 |
| marshal | 1.750 -> 1.750 | 1.000x | 286604 -> 286104 | 114686 -> 114206 |
| json_stream | 2.856 -> 2.926 | 1.024x | 10122381 -> 10163953 | 4664946 -> 4663152 |
| sql_render | 1.841 -> 1.829 | 0.993x | 780219 -> 791600 | 343928 -> 346469 |

Nothing here is a difference: one process a variant says nothing under 2.7% of time (docs/81), and sql_render's
request steps at either 780 or 792 thousand instructions from one process to the next whatever the setting (told,
both: 780145 and 791824 in two runs of the stepping `x/hirfootup.py sql_render` does first). Six processes a variant
(`--jobs 6 --repeat 6`, the form DEVELOPING.md gives) was not run: it needs more than the four CPUs this block was
kept to.

## 4. Reading

- **The idea holds, and it was cheap.** What the helper needed was not a pass or a smarter backend but one more
  kind of constant: a read of memory whose answer the site already has. The compiler's folding did the rest.
- **It pays by what the type decides.** Where a type selects a large arm - a `frozendict` needs none of a `dict`'s
  ownership and locking, a `bytes` none of a str's kinds - the helper halves and the loop gains 10 to 15%. Where it
  only spares a test - an exact `dict` - it is four instructions.
- **The real suite has only the second kind today**, and so shows nothing. There was less to tell than the idea
  suggests because hir already specializes above llpy: its instructions carry their types (`DictItem.frozen`,
  `Item`'s kinds) and pick a helper written for one type, so only 8 of the 24 inlined helpers look at a type at
  all.
- **So its use is mostly ahead of it**: a helper can now be written once with its arms and told at the site,
  instead of once a type by hand; and the same table can hold any "this load yields this constant" fact, not only
  `ob_type`.

## 5. Found on the way

1. **The first timing of this said the opposite for exact dicts** (told 5 to 8% slower), and was wrong three ways
   at once. The processes ran wherever the four CPUs' scheduler put them; the governor here is `schedutil`, and a
   CPU that has been idle runs at 2.2 GHz of its 3.8 for a while, so the same loop read 2.7 ms or 1.4 ms by the
   process; and each setting had one layout of its loop, when the two settings never have the same one.
   `x/sitetypes.py time` keeps the timed thread to one CPU, runs the loop 0.3 s before timing it, and times each
   loop at several offsets. One layout still reads as it likes (`ord`: 0.83 and 1.05 among eight).
2. **A request single-stepped after `shutdown_runtime()` is not the request a single-threaded program runs.**
   `x/hirvary.py --foot`, `x/hirdiff.py`, `x/hirlines.py`, `x/hirowners.py` and `x/hirperf.py` stop the compile
   threads before they measure (DEVELOPING.md says to). Shutting down also clears `paal_st_head`
   (`paal/_rt/rt.cc`), and with it every "this process has one thread" test in generated code - the dict, set and
   list fast paths of `paal/llpy`, hir's loops - which then take their longer ways. `taskset -c 3-5,27 ./python
   x/hirfootup.py` steps one request both ways:

   | program | shut down: instructions (generated code's) | session up | |
   |---|---|---|---|
   | http_ping | 724966 (295168) | 688553 (263108) | +5.3% (+12.2%) |
   | marshal | 291364 (117080) | 271965 (106464) | +7.1% (+10.0%) |
   | sql_render | 780145 (343775) | 778868 (333035) | +0.2% (+3.2%) |

   So what those five tools step or count is the request of a program with other threads. Two variants compared
   with them are compared like for like; a change to the one-thread paths they do not see at all, and their
   absolute numbers are up to 7% high (generated code's, up to 12%) for a program with one thread.
   `footprint.measure` forks before `prepare()` runs, so the session can stay up while it steps: `x/sitetypes.py
   steps` and `x/hirfootup.py` leave it up. The five tools were left as they are: what they measure is the owner's
   to change.
3. **A worktree has `ref/cpython` empty** (a submodule), and `paal/tests/test_pin.py`'s two tests that read it skip
   there: a snapshot's whole-tree run shows two skips more than the checkout's (169 for 167). Linking the
   checkout's `ref/cpython` into the snapshot runs them.

## 6. Not done

- **Heap types**: a namedtuple, a class statement's class - the three `store_attr_*` helpers read one. They need
  what the type guards have for such classes (a version, a watch), not an address that is good for ever. Left out
  on the owner's word.
- **The key's type by the same channel.** `dict_probe0_gen_inline` and its `contains` twin take `is_int`, a
  constant flag the lowering computes from the key's type; told the key's type instead (`exact`), the helper
  could ask `PyObj(key).ob_type` itself and the flag would go. Prepared (a script that makes the edit, the
  generated code of 24 configurations to compare against), not applied: by construction it changes no code.
- **One helper for several types.** Nothing was merged: `tuple_item_inline` and `list_item_fast_inline`, the str
  and the generic probes stay separate functions.
- **Other facts.** Only `ob_type`. A length, a field known not to be null, "this dict is this thread's own" would
  go through the same table.
- **Types on other instructions.** Only `Ord` got a `kind` from the guard pass: no other inlined helper reads a
  builtin's type today (the census).
- **Stubs** (called, not inlined) are untouched; `spec` already makes them by kind.
- **The backend** - `load_opt` before `gvn`, the pointer untagged again for every instruction - is as it was: with
  the site telling, nothing here depends on it.
- **arm64**: the helpers told are compiled and assembled for arm64 (table 4; the cross-architecture tests) and
  were run on amd64 only.
- **Why the exact-dict str loops gain a tenth** (section 3): needs counters.
- **The real programs, six processes a variant**, and anything on more than four CPUs.

## 7. What was run

At `edbb983` (with the switch on, the code generated is the same as at this commit):

    make fix; make check                                                     # clean
    ./python -m pytest -n 32 paal                                            # 3966 passed, 169 skipped, 8 xfailed
    ./python -m pytest paal/tests --engine hir -q -n 32                      # 497 passed, 2 skipped
    ./python -m pytest paal/hir/tests/test_site_types.py paal/hir/tests/test_frozendict_and_sentinel.py \
        paal/hir/tests/test_builtin_calls.py --hir-refs 8                    # 22 passed

At this commit, from a snapshot with `ref/cpython` linked in:

    make fix; make check                                                     # clean
    ./python -m pytest -n 32 paal                                # 3967 passed, 1 failed, 167 skipped, 8 xfailed
    ./python -m pytest paal/tests --engine hir -q -n 32                      # 499 passed
    ./python -m pytest paal/hir/tests/test_site_types.py paal/hir/tests/test_frozendict_and_sentinel.py \
        paal/hir/tests/test_builtin_calls.py --hir-refs 8                    # 22 passed
    ./python -m paal.tools.soak --engine hir                                 # 24 modules, 0 differing (2 known)

The one failure: `test_compiled_cold_it_exits_once_and_is_compiled_again_with_the_forms` in
`paal/rote/tests/test_lifecycle.py`, at `assert _looks() == looks` (29 for 28) - rote's count of looks at a function
that should have been left alone, in a run that took 767 s for the usual 633 (the machine was busy). rote uses
nothing this block changed; the test passed eight times of eight by itself and the file twice more. Not looked into
further. No long soak was run.

The measurements:

    ./python x/llpyfacts.py                                    # sections 1 and 3: tables 0 to 4 (any commit from
                                                               #   edbb983; table 3's "not told" rows need edbb983)
    taskset -c 3-5,27 ./python x/sitetypes.py steps            # at edbb983
    taskset -c 3-5,27 ./python x/sitetypes.py time --repeat 3 --pads 8       # at edbb983; 15 minutes
    taskset -c 3-5,27 ./python x/sitetypes.py sites            # any commit from edbb983
    taskset -c 3-5,27 ./python x/hirvary.py http_ping,marshal,json_stream,sql_render --foot \
        was=hir.lowering.builtins:SITE_TYPES=False now=        # at edbb983
    taskset -c 3-5,27 ./python x/hirfootup.py                  # section 5
