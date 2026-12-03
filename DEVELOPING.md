# Developing paal in this container (and ones like it)

How the work is actually done here: what the environment is, how to rebuild it, how changes are checked, how
performance is measured, and the traps that have each cost somebody an afternoon. What paal *is* and where it is
going: `paal/docs/00-00-START-HERE--READ-THIS-FIRST-INSTEAD-OF-THE-80-DOCS-BELOW.md` (read that first). What it may
be told apart from the interpreter by: `CAVEATS.md`. How the code is written: `CODESTYLE.md`.

## 1. The environment

- **Linux, amd64, 48 cores** (run `nproc`; an old note said 22 and cost a day of slow soaks). The owner's real
  machines are a Threadripper 3960X (Zen 2) and an M4 Max (macOS, arm64): nothing here can run macOS, and arm64 runs
  only under emulation (section 7).
- **The repository** is `/work/git`. `ref/cpython` is a submodule at the one CPython version paal supports -
  **3.15.2, free-threaded** - and is read by tools (never build inside it). `paal/pyops` holds what was extracted
  from it.
- **Interpreters** live in `~/.pyenv/versions`:

  | prefix | configured | use |
  | --- | --- | --- |
  | `3.15.2t-pgo-lto` | `--enable-shared --disable-gil --with-lto --enable-optimizations` | **the one to use**: `.venv` is made from it |
  | `3.15.2t` | pyenv's default: plain `./configure` (`-O3`, no PGO, no LTO) | A/B only (`.venv-plain`) |
  | `3.15.2t-lto` | LTO without PGO | A/B only (`.venv-lto`) |

- **`./python`** is a five-line script that puts the repository on `PYTHONPATH` and runs `.venv/bin/python`. Use it
  for everything (`./python -m pytest ...`, `./python x/hirdiff.py ...`). It only works where a `.venv` sits beside
  it - in a worktree use `/work/git/.venv/bin/python` with `PYTHONPATH` set (section 4).
- **The C++ runtime** is one extension, `paal/_rt` (`paal/_rt/*.cc`), built in place:
  `./python setup.py build_ext --inplace` (or `make build`). It is not rebuilt by anything else. A stale one shows
  as hundreds of "never reached the optimizing tier" failures or `_rt has no attribute ...`, not as a build error.

### The interpreter you measure against must be PGO+LTO

A ratio against the interpreter means nothing unless the interpreter is built the way anyone ships it. pyenv's
default build is plain `-O3`; its eval loop is **1.55x slower** than a PGO+LTO build's over the bench workloads (LTO
alone is worse than plain). Every "x the interpreter" in docs/24 to docs/66 was taken against the plain build and
is too kind by up to that much (docs/68) - the owner found out by failing to reproduce the numbers outside the
container.

- The bench tools print the build (`interpreter: CPython 3.15.2t, built with PGO and LTO`, or a warning). Check
  that line, or `./python -c "import sysconfig; print(sysconfig.get_config_var('CONFIG_ARGS'))"`.
- A PGO build is recognisable in a profile by the symbol `_PyEval_EvalFrameDefault.localalias.lto_priv.0`.
- Say the build with every ratio you report. When comparing with a number from another machine, compare the
  interpreter's own column first.
- PGO takes about 10% off the eval loop's instruction count and about 35% off its time (layout): instruction-count
  ratios were the honest measure all along.
- The interpreter is an `--enable-shared` build, so `__tls_get_addr` is 5-8% of every request under any engine
  (libpython has thousands of call sites). It is not paal's.

### Rebuilding it all in a new container

```
P=~/.pyenv/versions/3.15.2t-pgo-lto
mkdir -p /tmp/cpython-build && cd /tmp/cpython-build          # never in ref/cpython itself
/work/git/ref/cpython/configure --prefix=$P --enable-shared --libdir=$P/lib --disable-gil \
    LDFLAGS="-L$P/lib -Wl,-rpath,$P/lib" LIBS="-L$P/lib -Wl,-rpath,$P/lib" CPPFLAGS="-I$P/include" \
    --with-lto --enable-optimizations && make -j$(nproc) && make install      # ~11 minutes with the profile run
cd /work/git && $P/bin/python3 -m venv .venv && .venv/bin/python -m pip install -r requirements-dev.txt
./python setup.py build_ext --inplace
```

With pyenv itself: `PYTHON_CONFIGURE_OPTS='--enable-shared --enable-optimizations --with-lto'`. **`make venv` names
pyenv's plain `3.15.2t`**: if `.venv` is ever recreated, make it from the PGO+LTO prefix as above.

A CPython version bump is: the `ref/cpython` submodule, `paal/pyops`'s extracted inputs and regenerated outputs
(`make gen-opinfo`), every pin in code and docs, a dev-log entry. No multi-version shims.

## 2. Everyday commands

| what | command | how long (48 cores) |
| --- | --- | --- |
| the whole tree | `./python -m pytest paal -q -n 44 -p no:cacheprovider` | 3-5 min |
| hir's own tests | `./python -m pytest paal/hir/tests -q -n 40` | 1-2 min |
| the built-in suite under another engine | `./python -m pytest paal/tests --engine hir [--hookless] -q -n 44` | 3 min |
| ... with direct entries (docs/80; a switch, and off: slower in time) | add `--direct-entries` to either of the two above | |
| reference counts held on every checked path | `... paal/hir/tests --hir-refs 8` | |
| without the back ends' suites | `... --skip-backends` (`--skip-qbe`, `--skip-asm`) | |
| lint, types | `make check` (flake8, ruff, mypy - all three: flake8 has its own findings, 320 of them by docs/86 for want of running it) | seconds |
| mechanical fixes | `./python -m ruff check paal --select I001,F401 --fix` (`make fix`) | |
| the runtime, after any change to `paal/_rt/*.cc` | `./python setup.py build_ext --inplace` | |

Do **not** run `paal/hir/tests` with `--engine hir` in one pytest run with the hookless tests: one process cannot
have both installs, and the 57 failures say "paal is installed with no eval-frame hook".

**Gate a commit on the checks' own exit status, not on a pipeline's** (`cmd | tail; git commit` has committed type
errors more than once), after `make fix` (the owner runs it: what it rewrites - a docstring's layout, an import's
order - is otherwise theirs to commit):

```
make fix > /tmp/fix.txt 2>&1; make check > /tmp/check.txt 2>&1 && git add -A paal && git commit -q -m "..."
```

mypy is not optional: a `NameError` inside the lifter is an *engine error*, which leaves the function in hir's first
tier (or, from the first tier, in the interpreter) - nothing fails except a test that asks who compiled it.
`get_engine('hir').refused` and `.errors` say what the engine gave up on and why, and `.by_tier` how many compiles
each tier made; look at them (`./python x/hirrefused.py <program>`) before believing a hir number.

### Git

Commit to **master** as you go, at every verified checkpoint; no branches (the owner had to chase files across two
once: "it destroyed our iteration speed"). The log is rewritten into date-stamped commits now and then, so do not
rely on hashes surviving - after a rewrite, check nothing was dropped. A one-off the owner has to run elsewhere is
`x/NAME.py`, self-contained. An experiment that needs the runtime to behave differently is a temporary `install()`
argument or module variable, removed afterwards - **never an environment variable**: those may only switch
diagnostics output (`PAAL_DIAG`, and the older `PAAL_DUMP` / `PAAL_COMMENTS`), and only the ones the owner asked
for.

## 3. How a change is checked

The owner's standing complaint is that validation eats the day ("80+% of a multi-hour work chunk winds up just
waiting on 'soak' runs"). So: **in the small first, measured before it is committed, soaked in the background, and
fully soaked at milestones and at the end.**

1. **In the small.** For hir, `paal/hir/testing.check(fn, typical, others)` holds a function to the interpreter:
   the compiled outcome against the interpreter's on the typical arguments and on the ones that break its guards;
   then compiled once per instruction that can leave to the interpreter with that one forced to leave; once per
   side path forced; compiled `observed`; and as the first tier makes it, from nothing and from the interpreter's
   hints as they stand. `graph_of(fn)` prints the graph (with the JIT off on the calling thread - otherwise the
   session compiles the compiler). `drive(fn, argsets)` runs until the code made from the profile is attached;
   `record(fn, argsets)` runs it as first-tier code and hands back what was recorded. Write the test with the
   feature; most bugs of a new instruction die here in seconds.
   - Tests that share a code object share its profile, its compiled code and its *deopt counts* across tests in a
     worker: give a test fresh code (`exec(compile(src, ...))`, or `types.FunctionType(fn.__code__.replace(), ...)`).
     Two tests failed only on emulated arm64, under another order, for exactly this - and two more only under the
     whole tree's order or `--hir-refs`, once a spliced body's ways out were counted too (docs/79). An assertion
     about a graph's *shape* belongs on code nothing else has run.
   - `check`'s argument sets may be callables that make the arguments - the whole tuple: `lambda: (Acc(), 3)`. A
     callable *in* the tuple (`(lambda: Acc(), 3)`) is passed as it is, the function under test fails the same way
     compiled and interpreted, and the test passes having tested nothing (seven such cases, docs/79). Look at the
     graph of a new test's function once.
   - Any per-local bitmask or "first N" structure gets a test at 31/32 and 63/64: a bare `jnz` on a 64-bit value
     tests its low 32 bits, and that left locals 32-63 wrong from docs/48 to docs/58 (write `cmp cnel x, 0` first; `jnz_nonnull`
     for pointers). An amd64 pass proves nothing here - `test` fuses on amd64 and not on arm64.
   - **hir imports nothing of the built-in tier's, and a session of it loads none of it** (docs/83, docs/84): not
     `paal.baseline`, nothing that imports it, nothing left out. `paal/hir/tests/test_independence.py` fails on
     any of the three, naming the chain. What both engines need goes in a shared package (`paal/bytecode`,
     `paal/sites`, `paal/opinfo`, `paal/feedback`, `paal/cpy`, `paal/mir`, `paal/codedicts.py`); a fast path the
     built-in tier has is written again as hir's own instruction, never borrowed. hir hands no function to
     another engine: what its first tier refuses is the interpreter's, what a later tier refuses keeps its
     first-tier code.
   - **Where a thing goes in hir** (docs/84; `paal/hir/__init__.py` has the map). One concern, one place:
     - *a new kind of profiling*: one module in `paal/hir/profiling/kinds/` (a `Probe`: which instructions and
       operands, how many words, the recording code, the readout) and its name in `kinds/__init__.py`. Nothing in
       the lifter, the lowering, the store or the engine. `profile.read(TheProbe, offset)` asks for it.
     - *a new tier*: an entry in `paal/hir/runtime/tiers.py` (a `Tier`: made from the profile or not, from the
       interpreter's hints or not, which kinds it records, when and what is next). The engine goes by the table.
     - *what a compile is made from*: `runtime.compiling.Inputs`, one record; `made_from(md)` makes the same
       compile again from a function's metadata (tests, tools - never by hand).
     If a change of one of these kinds needs edits in more places than that, the structure has slipped: fix that
     first.
2. **Measured before committing** (section 5): four runs of `x/hirdiff.py`, four minutes. A typed `isinstance`
   committed unmeasured made one program 14% slower and threw away a validation round.
   **And timed before it is called better** (owner's rule since docs/80): `./python x/hirbench.py real --columns
   'ceval,hir,<the new thing>'` on an idle machine, both column orders if the difference is small, and the code a
   request executes from (`x/hirfoot.py`: lines, pages). Direct entries took 2.5% of http_ping's instructions and
   added 5% to its time; three and a half hours of decisions had been made on the first number.
   **What a request executes from counts for more than what it executes** (docs/81): on the real programs hir
   runs at about one instruction a cycle, and a 64-byte line of generated code a request passes through costs
   some fifty cycles where an instruction costs a third of one. So: work every site does the same way goes into
   code the sites share (the runtime's, or generated once); what stays in line is laid out so the common way falls
   straight through - the backend places a branch's *second* target next and blocks marked cold after everything,
   so write `jnz rare, rare_block, common_block`; and the two to compare before and after are
   `./python x/hirvary.py <programs> --foot --jobs 6 --repeat 6 was=<module>:<NAME>=<old> now=` (time, six
   processes a variant, and lines of generated code a request) and `./python x/hirlines.py <program>` (which
   instructions of the graph those lines are). **Commit the switch** the comparison needs, with the numbers in
   the message, and take it out in the next commit: a table whose command no commit can run is not a result
   (docs/81 section 4 has one).
3. **In the background, from a snapshot.** Anything long imports the tree it runs from, so never run it from
   `/work/git` and keep editing. Make a detached worktree, copy the built extension in, and run from there:

   ```
   S=<scratch>; git worktree add -f --detach $S/snapN HEAD && cp paal/_rt*.so $S/snapN/paal/
   cd $S/snapN && export PYTHONPATH=$S/snapN && PY=/work/git/.venv/bin/python
   $PY -m pytest paal -q -n 40 -p no:cacheprovider > $S/tree.txt 2>&1
   $PY -m pytest paal/tests --engine hir -q -n 40 -p no:cacheprovider > $S/suite_hir.txt 2>&1
   $PY -m paal.tools.soak --engine hir > $S/soak_hir.txt 2>&1
   ```

   About ten minutes for the three; develop the next thing meanwhile. Remove the worktree after
   (`git worktree remove --force`, `git worktree prune`).
4. **The soak** (section 4), quick per change, full per milestone and on the final tree.
5. **Other architectures**: `paal/hir/tests/test_cross_arch.py` compiles everything the bench suites make hot for
   arm64 as well as amd64 (assembly only); execution on arm64 is section 7.

### Tests that fail now and then on any tree

Rerun alone before believing them, and do not judge timing tests on a machine you loaded yourself:

- (Two that were on this list are explained and fixed, docs/80: the virtual-timer test failed because a
  pytest-xdist worker has a second thread that takes signals - a test of *when* a signal's handler runs belongs in
  a process of its own; and the compile-workers test counted every paal process's workers on the machine.)
- `paal/hir/tests/test_stores.py::test_the_instruction_is_the_engines_own[clear]` - a shape assertion, once in six
  runs under the heaviest load; with it, sometimes, its neighbour
  `test_a_cache_cleared_whether_or_not_it_was_filled_makes_no_exception` (the same function's code).
- (`paal/hir/tests/test_generators.py::test_a_number_stays_one_between_yields` was here - four validations of
  six. It read the graph of a function whose code the tests before it force every way out of, so that under a
  whole suite's load the leaves counted against that code came to a storm and the compile it read was
  `observed`. It has code of its own since docs/84. A shape assertion on shared code is this failure waiting.)
- `paal/hir/tests/test_generators.py::test_a_coroutine_under_asyncio_runs_compiled` with `--hookless`: **always**
  (docs/80 section 8) - not a flake, a gap: with no hook a coroutine stepped by `_asyncio` is never counted.
- `test_exceptions.py::test_deopt_inside_a_handler_reraises_in_the_interpreter` - the open flake of docs/42; the
  reason it captures is `instrumented`.
- `test_hot_loop_is_interruptible`, `test_infinite_for_loop_is_interruptible` - 30 s subprocess limits under load;
  and *always* when pytest was started in the background without `timeout` (below).
- Under `--engine hir`, the tests listed in `paal/hir/tests/builtin_suite_skips.txt` are skipped: they assert the
  built-in tier's own metadata. A new failure there is one more of those, or a finding - read its failing statement.

## 4. The soak

`python -m paal.tools.soak` runs CPython's own test modules as a differential test: each module in a process of
its own, three rounds, once plainly and once under the JIT, and reports what differs - a test that fails only under
the JIT, a different count, a dead process. It finds what the project's tests cannot: they cover the shapes somebody
thought of. (Its first broad run found a double free in `f(*args, **kw)` that the whole suite and wide
fuzzing had passed since the day the op was first compiled: docs/62.)

| | command | what | how long |
| --- | --- | --- | --- |
| quick | `./python -m paal.tools.soak [--engine hir [--hookless]]` | 24 modules, threshold 2, 45 s waits | 2 min |
| full | `... --full` | 111 modules, threshold 1, 120 s waits | 11-14 min per engine |
| some | `... test.test_json test.test_re [--full]` | these modules, either way | |

- **Strategy.** Quick soak for any change to lowering, lifting, inlining or the runtime, of the engine touched -
  before the commit if it is the runtime's. Full soak of each engine touched at every milestone that changes what
  generated code does, and on the final tree, started early enough to act on. The two settings find different
  things: threshold 2 compiles what runs twice (test methods); threshold 1 buries those behind run-once module
  bodies.
- **Coverage depends on how far the compiles get.** One module alone on a quiet machine compiles about three times
  what it does inside a 24-module run. Run the modules a change touches alone as well. And a "new" difference may
  be old: check it on a worktree of the previous commit, run the same way, before bisecting your own change.
- **What is known**: `KNOWN` in `paal/tools/soak.py` (reported as known, not counted) and `CAVEATS.md`.
  `test.test_dynamic` is not in the set: it swaps `builtins.len` while it runs, and the compiler - Python, in the
  same interpreter - calls `len`. The owner's ruling on that class of thing: skip the test, do not harden.
- **A child that dies** is top priority. `./python x/soakrerun.py test.test_x -n 40 --batches 8 [--engine builtin]`
  reruns one module many times, each under gdb from the start (gdb cannot *attach* here: ptrace scope).
  Symbolize a crash address before filing it under flakes (`nm -C -n paal/_rt*.so`, nearest symbol: one minute).
  If the crash will not reproduce in regenerated code, record what the compiler *produced* in the failing runs -
  `PAAL_DIAG=dump=il` gives a file per child - and diff a crashed run's against clean runs'. That is what found
  the one crash that reading code and regenerating it could not explain (docs/75).
- `"paal JIT thread did not stop"` from a child is a compile still in flight at shutdown, not load; the tool waits
  it out and says so.
- The log is block-buffered and printed in module order: nothing for many minutes is normal.
- A crash whose C stack top is `_testcapi`'s `hook_ffree`/`hook_fmalloc` is the test swapping allocators under
  another thread; the soak installs the hook once up front (`paal.testing.keep_allocation_hook_in`), and so must any
  test that uses `set_nomemory` with paal installed.

## 5. Measuring

**Quote only numbers a command in the repository reproduces, with the command, the machine and the interpreter's
build.** If a tool disagrees with a scratch measurement, the disagreement is the finding: fix the tool. (For two
days the logs said "faster than the interpreter" from scratch scripts while `bench real` said 1.7x slower; the
tool was timing the wrong tier. The owner: "you said it's faster than the interpreter, but I'm having trouble
reproducing that.") A scratch script worth quoting moves into `paal/tools` or `x/` in the same block.

**Instruction counts** (single-stepped; a settled process's do not move with load - but whether it had settled
does: the tools wait for the compile queue and count rounds with no new compile, and on a machine where a compile
takes seconds a round passes with one still to come. `x/callcost.py` once gave 527 / 520 for what is 552 / 468.
Take them on a machine that is not saturated, or twice):

| | |
| --- | --- |
| `./python x/hirdiff.py <program> [top]` | one request under the built-in tier and under hir: totals, by region, by generated function, by C function. **The four of these (`http_ping marshal json_stream sql_render`) before every commit that changes generated code.** |
| `./python x/hirweights.py <program> [top]` | what one request executes, bytecode by bytecode, and what hir made of each: typed, generic (by the plan under it), not compiled by hir (by function, and why) |
| `./python x/hirstorms.py <program>` | each of hir's storms: the instruction it left at, what leaves there, the plan under it |
| `./python x/hirgraph.py <program> <qualname>` | one real function's graph, with its source |
| `./python x/hirdiff.py <program> [top] hir direct` | the same comparison between any two of `builtin`, `hir`, `direct` (hir with direct entries); `--one <program> <side>` prints one side whole, as JSON |
| `./python x/callcost.py [variant ...]` , `--where <variant>` | what one call costs by how the callee's frame is reached, under the interpreter, the built-in tier, hir, hir with direct entries; and where one iteration's instructions are |
| `./python x/hirfoot.py <program> [builtin\|hir\|direct\|hookless ...]` | one request by region: instructions, and the distinct 64-byte lines and 4 KB pages executed from |
| `./python x/hirlines.py <program> [top]` | the generated code one request executes from, by instruction of the graph: executed instructions, bytes, 64-byte lines, places, bytes a place. Read `lines` first (docs/81). Needs comments in the asm, so it is slow to warm up |
| `./python x/hirguards.py <program>` | a census of the guards in hir's code: how many of each, how many ask again what an earlier one asked, and the checks that follow a call (docs/82) |
| `./python x/hirleaves.py <program> [top]` | the leaves to the interpreter a settled call of the workload still makes, by function and bytecode (none, on the four, at docs/81) |
| `./python x/hirsites.py [program ...]` | what became of the sites whose bodies hir spliced in: counted and kept (`quiet`), given up, still counting |
| `./python x/hirarch.py <program> [top]` | hir's code for arm64 against amd64, function by function, statically: instructions, bytes, how much is constants put together |
| `./python x/hirowners.py <program> [hir\|direct]` | whose the tracked objects' reference counts are after warm-up: this thread's, merged, another thread's |
| `./python x/hirgenericwhy.py <program> <OPCODE>` | for the instructions of one opcode hir leaves as they are: what the profile says of their operands, by site (docs/86). What a typed form would have to cover |
| `./python x/hirforms.py <program> [OPCODE [Form]] [--top N]`, `... <program> --unspliced` | what the graph has for each bytecode instruction a request executes - the *typed* ones too: a call through the general call, a subscript left to the interpreter's helper are both "typed" (docs/87). With an opcode: its sites by executions, each with its source line, what the profile saw, what was called, and - where a body was tried and not spliced - the chain of reasons. **The list of sites to hold beside `x/hirdiff.py`'s C functions.** `--unspliced`: those reasons added up over every site, by kind and by callee - it grows when the graph comes to know more callees, which is not a loss. |
| `./python x/hirrefused.py <program>` | where each function ended up: by tier, compiles a tier, what was refused and why, hints taken and wrong (docs/84). **Run it before believing a hir number** |
| `./python x/hirtier1cost.py <program>` | what a first-tier compile costs and how much code it makes: the built-in first tier, hir's, hir's with nothing recorded |
| `./python x/hirprobesize.py <program>` | what each kind of profiling adds to the first tier's code, in bytes a site. Run it on a new kind |
| `./python x/specunderhook.py plain\|hook\|hookless` | what the interpreter itself specializes while paal is installed and nothing is compiled |
| `./python x/hirgeneric.py <program>`, `x/hirwhynot.py`, `x/hirsteps.py`, `x/hircensus.py` | what stays a bytecode instruction in hir's code, by opcode (static); why bodies were not spliced; instructions per loop trip; what hir takes of the bench suites; what one call / await / `async with` costs |

- json_stream's count for the built-in tier itself moves 3% between runs; the others' by half a per cent.
- **"Did this change the generated code?" is a footprint question, not a timing one** (docs/83):
  `./python x/hirvary.py <programs> --foot --jobs 4 --repeat 1 "before=@W;" after=` (`W` a worktree of the other
  commit). Where the code is the same, a stepped request's generated-code instructions are equal or within 0.2%
  (what each process happened to compile). Timing needed three runs to say the same of a 1% median.
- Measure **one request** (`fn(1)`), not a whole bench call (minutes of single-stepping).
- The footprint tool forks: stop the compile threads (`paal.runtime.shutdown_runtime()` - *not* `paal.shutdown()`,
  which uninstalls) and `gc.collect()` before the measured call, or the fork frees their queues inside it.
- **Where hir is behind the built-in engine, `x/hirdiff.py <program>` says which C functions one runs and the
  other does not** - ten minutes, and it names the missing form (docs/86: json_stream's whole gap was NamedTuples
  made through the general call, after a block spent on a guess). Run it before choosing what to type next; a
  count of bytecodes left as they are does not show what a *typed* call costs when it is the general one.
  **`x/hirforms.py <program> <OPCODE>` then names the sites** (docs/87): hir had no typed subscript at all, and
  nothing that counts instructions left as bytecode could say so - they were `Leaf`s, which count as typed.
- **A test that asserts a typed form of an attribute must give the attribute its place** (docs/87): a class's
  shared keys take a name first stored from outside its methods only among its first thirty-odd instances, and
  one name more after that. Store it from a method (`__static_attributes__`), or the test passes or fails by
  the order the suite ran in.
- **A function held to the interpreter by `check` must answer the same every time it is called**: no counter on a
  class it bumps, nothing it accumulates. And no wall-clock bound in a test: the same compile is thirty times
  slower on the emulated arm64 run.
- **Before believing any hir number, run `hirweights` and `hirstorms`.** hir once looked level with the built-in
  tier because a fifth of the program had been handed to that tier.

**Time** (only on an otherwise idle machine - never while a suite, a soak or a single-stepping run is going):

**Every variant of a timing run from a snapshot, never the tree you are editing.** `x/hirvary.py`'s `LABEL=` with
no `@TREE` runs the working tree, and a run takes half an hour: a process started between two edits fails to
import, its stderr is discarded, and the whole run dies (docs/84). `"after=@$S/wNN;"` with `wNN` a
`git worktree add --detach` of HEAD and the built `_rt` copied in - as for validation (section 3).

| | |
| --- | --- |
| `./python x/hirbench.py real` | the real workloads from `omcore` and `omdev`. Pass workload names to select a subset. Each column runs in its own process. Compare engines within one run: the interpreter's column moves 1-3% between runs. |
| `./python x/hirwarm.py <program> [--repeat 3] ["LABEL=@TREE;settings" ...]` | what warming up costs: cumulative seconds after 1 to 300 calls from a cold process - interpreter, built-in engine, hir (docs/84). Settled time says nothing of this |
| `./python x/hirvary.py <program>[,...] [--foot] [--jobs 6 --repeat 6] LABEL=module:NAME=<literal> ...` | variants of the hir engine - a module attribute or an `install` argument set otherwise - each timed in a process of its own; `--foot` adds one stepped request (instructions, lines of generated code). **`--jobs 6 --repeat 6`: six processes a variant, six at a time, each kept to the cores of one last-level cache, medians printed** - ten minutes for three variants of one program. Two processes of one configuration differ by up to 4.5%; two a variant cannot show a 3% change, six can (docs/81 section 10). A variant `LABEL=@TREE;...` is run from another checkout (a `git worktree` with the built `_rt` copied in): one commit against another in one run (docs/82) |
| `./python x/calltime.py` | calls timed in small loops (one callee, 64 callees, callees found at the call, a method of 8 classes). A microbenchmark: it cannot see what large code costs |
| `./python x/hirperf.py <program> [ceval builtin hir direct] [--calls N]` | hardware counters around the timed calls (`perf stat` on the thread): cycles, instructions, branch / cache / TLB misses, front- and back-end stalls. **For a machine with `perf`** - the container has none (`perf_event_open` is refused); written and tested against a stand-in only |
| `./python -m paal.tools.bench [glue\|glue2\|game\|numeric\|real]` | the suites under the built-in tier |
| `./python x/asyncbench.py` | the asyncio workload (340 warm-up runs: it is 2x slower before it settles). Noise 2-4%. |
| `./python -m paal.tools.bench_real warmup <program> [--ballast-objects N]` | warm-up, and the pauses another thread sees |
| `./python -m paal.tools.bench_qbe` | the compiler's own speed |

Say warm-up in the same breath as steady state. And say what was not measured: everything here is one amd64
container; the owner's Zen 2 has a small front end (taken branches and code bytes cost) and the M4 a huge one
(instruction count is what costs, and our arm64 code is 1.75x our amd64 code).

**Diagnostics**: `PAAL_DIAG='dump=il,asm'`, `PAAL_DIAG=comments` (annotated IL and asm; byte-identical code, held
by a test), `get_compiled_metadata(fn)`, `get_code_state(fn)` (`deopts`, `deopt_sites`), `x/regcheck.py`.

## 6. Shell and harness traps

- `pgrep -f PATTERN` / `pkill -f PATTERN` match the calling shell itself (the pattern is on its command line): a
  kill loop kills the command. Select by `/proc/$pid/cwd` or `exe`, or `ps ... | grep '[p]attern'`.
- ... and a pattern on a *path* misses what was started with a relative one: a kill by the snapshot's directory
  left its `callcost.py` and its pytest running (their command lines have no directory in them), and two runs
  wrote one output file for twenty minutes. Keep the pid of what you start, or select by `/proc/$pid/cwd`.
- A foreground command past about two minutes is moved to the background; launch long jobs in the background on
  purpose and wait for their completion, with their output in a file of their own.
- A process started in the background has SIGINT *ignored*; Python then installs no KeyboardInterrupt handler and
  the tests that interrupt a subprocess fail. Start background pytest through `timeout N ...` (GNU timeout resets
  the disposition).
- Never edit a tree that a running test, bench or soak is importing (section 3's snapshot).
- A run started in the background of a script (`(nohup validate.sh &)`) has SIGINT and SIGQUIT *ignored*, and so
  has everything it starts; a Python child then installs no SIGINT handler. Tests that interrupt themselves must
  set `signal.default_int_handler` (the two "loop is interruptible" tests do, since docs/81). And a whole-tree
  run is one session: qbe's conftest raises the recursion limit to 100,000 for every worker - a test about
  recursion depth pins its own with `paal.testing.recursion_limit`. **A test that fails in the whole tree and
  passes alone is not thereby "load"**: look at what the session and the launcher gave it first.
- Two snapshots must not share an output directory. Give each run absolute output paths of its own.
- gdb cannot attach to a running process here; run the program under gdb from the start.
- An agent's sense of elapsed time in a long session runs fast by 2-3x: `date -u` before deciding there is no time.
- Scratch does not survive a session. Anything worth keeping goes into the repository (`x/`, `paal/tools`).

## 7. arm64

Three levels, cheapest first:

1. **Assembly only**: `paal/hir/tests/test_cross_arch.py` and `paal/tests/test_cross_arch_opto.py` compile for both
   architectures in every test run. They catch a back end that cannot encode something, not wrong code.
2. **Emulated aarch64 Linux** (qemu-user), JIT-generated code included: `x/a64/`.

   ```
   x/a64/setup.sh                                   # once per container, 2-3 min: builds into /tmp/paal-a64 ($A64)
   T=/tmp/paal-a64/tree-$(git rev-parse --short HEAD)
   git worktree add --detach $T HEAD                # or rsync a copy of uncommitted work (not _rt*.so, not build/)
   x/a64/build_rt.sh $T                             # ~20 s: paal/_rt.cpython-315t-aarch64-linux-gnu.so
   x/a64/run.sh $T paal/hir/tests -q -n 8 > out.txt 2>&1        # pytest under qemu
   x/a64/run.sh --unfinished <progress log>         # what is running now, and for how long
   git worktree remove --force $T
   ```

   What it is: an Ubuntu noble arm64 sysroot unpacked from `.deb`s (no aarch64 gcc or libc is installed; qemu-user
   and aarch64 binutils are); CPython 3.15.2t cross-compiled by the host clang with lld; `sys.executable` a shell
   script that re-enters qemu (there is no binfmt_misc, and subprocesses - xdist workers, compile workers - must
   be able to start); pure-Python test dependencies installed by the host pip with `--target`. `_rt` is built by
   the emulated Python's own `setup.py build_ext`, whose compiler processes are ordinary host processes.

   - **It is 8-20x slower.** `plugins/a64_patience.py` slows the *tests'* clocks 30x (their deadlines, `subprocess`
     timeouts, `join`s) and nothing in paal proper. The hir tests take about 40 minutes at `-n 6`; the coroutine
     `check` cases take 8-10 minutes each; a file of 30 tests about 7. Run the families a change touched, and the
     whole of `paal/hir/tests` once per milestone, in the background.
   - Test order differs there (other worker count, other timing): an order-dependent test shows up.
   - **Not modelled**: stack-alignment faults, a stale instruction cache, weak memory ordering, 16K pages, macOS.
     The M4 is still the real test.
3. **The owner's Mac.** Each round trip costs them a build, a run and a pasted log, so do the checks that would
   have caught past breakage first:
   - `_rt` builds with `-Wall -Wextra -Werror`; a static function used only under `#if defined(__linux__)` is an
     error on darwin, the build fails and the *old* `.so` stays. After any change to `paal/_rt/*.cc`, compile each
     file with `-U__linux__ -fsyntax-only` (clang++ and g++, setup.py's flags).
   - Static type objects are only 8-aligned on macOS: never tag bit 3 or above of an object or type address.
   - BSD userland in tests: no `pgrep -c`, no `/proc`; keep such things behind `sys.platform.startswith('linux')`.
   - When a darwin log arrives, first establish which revision and which `_rt` it ran.

## 8. Working with the owner

- **Soundness, in the owner's sense**: no crash and no wrong value on well-behaved programs, ever - "crashing or
  breaking refcounts is never acceptable". **Not** in scope, now or "in the foreseeable future": hardening against
  programs that patch builtins, lie through `__class__`, and the like. When a failure traces to that, say what it
  was, skip the test with a one-line reason, and move on.
- **What time is for**: the performance of the generated code; then the code generator's hygiene and its capacity
  to take more optimizations; then correctness as above. Before spending more than an hour on anything else,
  price it and prefer the cheap exit.
- **When the owner is at the keyboard with results or a question, discuss first**: the reading of the numbers,
  what went wrong, a recommendation, the decisions that are theirs - in that turn, without launching experiments.
  An agreed multi-hour block is yours to run.
- No heap scans, no walks of every class, no stop-the-world on any compile path (the targets are large
  multithreaded processes): running code hands the compiler what it needs at a cold moment. The one approved
  exception is the hookless entry's batched swap. Tools under `paal/tools` are exempt.
- Records (`dataclass`, `NamedTuple`) over bare tuples for anything with three or more fields.
- Every block of work ends with a dev-log document in `paal/docs` (numbered, in order) that says what was found,
  with its commands, what was run on which commit, and what was not done.
