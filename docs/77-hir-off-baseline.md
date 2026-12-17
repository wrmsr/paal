# 77 - hir stands on baseline: what that is, and the way off

2026-11-18, after your reading of docs/75 and docs/76. Three corrections: hir must not depend on baseline; inlining
must not need real frames; and no hardening against programs that misbehave. This is what the tree looks like
against the first two, what moved today, what the third took out again (section 6), and the order I propose for
the rest. Section 10 of docs/76 ("Next, as I see it") is superseded by section 5 here.

## The short version

1. **hir is 5,062 lines on top of baseline's 11,081, and the part of a program that matters still runs baseline's
   lowering.** On http_ping, 3,855 of the 13,909 bytecode instructions hir compiles go through `_Lowering` -
   `LOAD_ATTR` 1,009, `CALL` 918, `STORE_ATTR` 226 (`./python x/hirgeneric.py http_ping`).
2. **The purity wall is that dependency.** An instruction hir has not typed is lowered by baseline, on a real frame
   laid out the interpreter's way. A body spliced into its caller has no frame, so it may hold only typed
   instructions - and "it needs cheap real frames" (my report) was the wrong conclusion from that. docs/73 section
   4.3 and section 7 are the design, and they are not built: frame states with parents, frames made only on the way
   out.
3. **Last block went the wrong way.** Three of the four steps that closed the gap to the built-in tier were more of
   its plans handed to hir. Same code, so same numbers.
4. **Today: what both engines use is out of baseline** (`paal/bytecode`, `paal/sites`), with no change to what
   either compiles, and a test pins what hir still imports from baseline: two seams, ten names.
5. **Without baseline's spliced bodies hir is up to 20% behind the built-in tier** (http_ping 1.03x -> 1.23x,
   section 4). That is how much of hir's standing on real programs is baseline's inliner, and it sets the order:
   the first seam comes out when hir's own inliner replaces it, not before.
6. **The isolation of docs/75 is removed**, as you said (section 6).

## 1. The dependency, as it stood this morning

| what hir took from baseline | how | where it is now |
| --- | --- | --- |
| decoded bytecode (`DecodedInstr`, `DecodedCode`, `decode`), the exception table | import, in `hir/ir` itself | `paal/bytecode` |
| symbol naming, bytecode notes | import | `paal/bytecode/naming.py` |
| cache records, global cells | import | `paal/sites/caches.py` |
| `_resolve_method` | import of a private name | `paal/sites/attributes.py` |
| every site plan | `codegen(plans_out=[...])` and a `PlansTaken` exception | **still there** (seam 1) |
| the lowering of every instruction not typed | `class _Host(_Lowering)` | **still there** (seam 2) |

`paal/hir/ir`, `passes`, `lifting` and `profiles` now import nothing of baseline, which is docs/73's own rule
(section 10.2). `paal/hir/tests/test_independence.py` lists the ten names the other two modules still import; a new
one fails it, and taking one out means deleting its line.

## 2. Why the wall and the dependency are one thing

A `Generic` op is "put the frame in order, run baseline's code for this instruction on it, read the results back".
That is sound only where there *is* a frame the interpreter could take over: the function's own. So:

- a spliced body can contain no `Generic` op - hence the purity rules, the same ones baseline has
  (`plan_is_pure`), rebuilt in hir's lifter;
- typed and untyped instructions do not compose - every `Generic` flushes what the typed ones kept in registers
  (the 3-13% "frame in order" cost docs/76 measured);
- no pass can see through one: a cached attribute read under a `Generic` is a guard and a load that guard
  elimination never meets.

What docs/73 specified instead, and what removes all three: every instruction is graph ops over SSA values - a
guard and a load where there is a plan, a call to the interpreter's own helper where there is not - each with a
frame state, and a frame state inside an inlined body has its caller's as parent. Frames are made from those on the
way out. Real frames then exist in three places only: on the cold leaving path; around a call-out that is not
inlined, made from inside an inlined body (CPython walks `tstate->current_frame` directly - tracebacks,
`sys._getframe`, the collector - so the frame must be there while foreign code runs); and for calls that stay
calls. The last is docs/72's subject, and is what the asyncio numbers of docs/76 are about: a coroutine's frame is
real by nature. It is a separate matter from inlining and I should not have run them together.

## 3. What moved today

- **`paal/bytecode`**: `decoding.py` (was `baseline/frontend.py`; rote imported it too), `exceptiontable.py`,
  `naming.py` (`sym_name`, `bytecode_notes`), `consumers.py` (`consuming_call_across`).
- **`paal/sites`**: `caches.py` (the records a guarded fast path is compiled from, and the global cells), and the
  planners that need nothing of baseline's lowering or splicing - `operators.py`, `attributes.py`, `calls.py`,
  `records.py`, `handlers.py`: 18 functions, about 880 lines, made public (`plan_*`).
- **`baseline/codegen.py`** is 1,278 lines (was 2,245): the orchestration, in the order it always ran, and what is
  baseline's own - inline plans, purity, loop carries, float locals, the lowering. Baseline runs as it did.

Functions were moved, not changed.

## 4. Seam 1: what hir is without baseline's spliced bodies

The neutral plans (caches, known calls, builtin and C calls, record constructors, globals) hir could plan itself
from `paal/sites` today. What it cannot are the three kinds that are baseline's own design - a call's body, a
property getter's, an `__init__`'s, each spliced with a scratch frame and admitted by purity (`inline_plans`,
`property_plans`, `ctor_splices`) - which only baseline's lowering can lower. So the question for seam 1 is what
those three are worth. One line of `_host_plans` changed to drop them, on a copy of the tree; one request of each
program single-stepped (`./python x/hirdiff.py <program>`), hir's instructions over the built-in tier's:

| | as it is | without baseline's spliced bodies |
| --- | --- | --- |
| http_ping | 1.030x | 1.233x |
| marshal | 1.002x | 1.082x |
| json_stream | 0.987x | 1.024x |
| sql_render | 1.007x | 1.012x |

(json_stream's own count for the built-in tier moved 3% between the two runs - 15.9M and 15.4M; the others' did not
move by 0.5%.) On http_ping the 195,000 instructions go where docs/71 said calls go: `paal_rt_eval_pushed_frame_known`
+40,000, `paal_call_known_defaults` +26,000, `paal_eval_frame` +26,000, and the interpreter's own entry under them.

Two readings. hir's own splice (the lifter's, typed instructions only) covers little of what baseline's does: the
bodies that matter read attributes through caches and call things, which in hir are `Generic`. And the dependency
is deeper than its import list: a fifth of hir's standing on the program closest to your workloads is baseline's
inliner. Taking seam 1 out now would be honest and 20% slower; it comes out when step 3 below gives hir an inliner
that does not need it - and that test is this table's second column coming down to the first.

## 5. The order I propose

(Step 1, for attributes, globals, cells and two builtins - and what turned up on the way - is docs/78.)

1. **Planned sites as graph ops.** A cached attribute read or store, a method read, a known call: guards and loads
   in the graph, lowered by hir. This is where guard elimination across the reads of one object, and reference
   counts that cancel, become possible at all - the `sum_totals` list of docs/73 section 3.1.
2. **Seam 2 out: hir's own generic leaf.** `paal/opinfo` already describes 99 opcodes as recipes over values
   (borrow, close, call this helper, may it raise) - docs/73's M1 named it for this. One translator from recipe to
   graph ops, not 99 lowerings. The measure is `x/hirgeneric.py`'s generic count going to 0; then `_Host` is deleted.
3. **Inlining as designed, and seam 1 out** (docs/73 section 7, M3): parents on frame states, the frames rebuilt
   in `_rt` on the way out, inlining as a pass with no purity rule. The splice comes out of the lifter, baseline's
   spliced bodies are no longer asked for, hir plans from `paal/sites` itself, and the test's list is empty. The
   measure is section 4's table.
4. **The passes** of docs/73 M4: box/unbox cancellation, guard and load elimination, reference counts.

1 and 2 come before 3 because an inlined body can hold only what hir lowers itself; they can interleave by opcode
family. Each family is verified in the small with `paal/hir/testing.check` and the instruction counts of
`x/hirsteps.py` / `x/hirdiff.py`, with a quick soak per family and a full one at the end of each step.

## 6. The isolation, removed

Your decision, in your words: "outright remove the import hook and the entire isolation mechanism, and skip the
test that resulted in it ... We are openly and unapologetically a python jit in (almost all) python, of course we
are sharing space with the running code."

- **Gone:** `paal/isolation.py` (the import hook, the private builtins), the check in `install()`,
  `paal/utils/stdlib.py` (the private `dis`; the five users import the standard library's again),
  `paal/tools/surface.py`, `paal/tests/test_isolation.py`.
- **Put back as they were**, where the only reason for the change was isolation: `diag.read` (reads `os.environ`),
  `symbols.py` (`ctypes.pythonapi`), `feedback.py` (its function-level import), `sym_name` (`os.path`), the compile
  loop's `time.sleep` / `time.monotonic`, and `mir.backend.preload` is gone.
- **The soak** no longer runs `test.test_dynamic`; `CAVEATS.md` says why in one paragraph.
- **Kept:** `Enum` with the C hash, now `paal/utils/enum.py`; `replace` and `field_names`, now in
  `paal/utils/dataclasses.py`; the peephole pass's cached field names and plain-dict counting (compile time); the
  `classmethod` / `staticmethod` subclass fix and its tests (a real bug on ordinary code).
- **Left as written, not policed:** the exact-type checks the planners and the lifter got that afternoon
  (`type(x) is T`). The `classmethod` fix is one of them; the rest are harmless, and new code need not follow them.

## 7. What was run

Each on a detached copy of the commit named, so the working tree stayed editable.

- **The move to `paal/bytecode`** (0df1f39): `pytest paal -n 40`: 3409 passed, 1 failed - the virtual-timer test
  that fails now and then under load in every mode (docs/74).
- **The move to `paal/sites`** (c29d7c4): whole tree 3409 passed, 1 failed - `test_compile_workers` counting worker
  processes while eight other measurements were starting and stopping theirs on the same machine; it passed in the
  next whole-tree run. Quick soaks (`python -m paal.tools.soak`, and `--engine hir`): 24 modules each, 0 differing.
- **The removal** (58c1a68): whole tree 3396 passed, 169 skipped, 8 xfailed, none failed. Quick soaks, built-in
  and hir: 24 modules each, 0 differing. `pytest paal/tests --engine hir`: 428 passed, 1 failed - the virtual-timer
  test again.
- Section 4's table: `x/hirdiff.py <program> 6` on c29d7c4, and on a copy with the one line changed.

Not run: a full soak (nothing here changes what either engine compiles, bar the removal's restored lines, which
the quick soaks and the tree cover), the hookless suite, arm64 emulation, macOS.
