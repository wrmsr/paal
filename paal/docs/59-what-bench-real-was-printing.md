# 59. What `bench real` was printing

*2026-11-12. Docs 53 to 58 quote the real program's request time "settled" and call it faster than the interpreter.
The user ran the command the repository offers for that - `python -m paal.tools.bench real` - on two machines and got
1.5x and 1.75x **slower**, both JIT columns alike, and on a third a failure. The command was wrong twice over, the
quoted numbers came from a scratch script nobody else had, and one true thing in the user's table had never been said
plainly. This log is the correction.*

## What was run, and what it said

```
m4 macbook pro      http_ping     4055288     6304893     6212214     1.55x     1.53x
linux, bare metal   http_ping     8971482    15719615    15722073     1.75x     1.75x
linux, container    RuntimeError: work never reached state=READY kind=baseline: ... 'state': 'QUEUED'
```

Reproduced in the container with the 60-second wait lifted: 1.63x and 1.63x, the "opto" column measured five seconds
after the baseline one - with 311 functions compiled as baseline and 2 as optimized.

## The optimizing column was the baseline's code

`bench` runs its three columns in one process: the interpreter, a baseline session, an optimizing session. Its
docstring says each column has fresh code objects, and for every other suite that is so - a workload is source,
`exec`'d again per column. A real program imports a library. The library's code objects live as long as the process,
and what one install session compiled the next reuses as it is: `paal_rt_get_or_create_code_state` keeps a READY
result across sessions, by design (no recompile churn across the test suite's thousands of sessions). So the
optimizing session found omcore's three hundred functions already compiled - baseline, no feedback, no tier-up
armed - compiled the workload's own two fresh functions, and timed the baseline column's code a second time.

`bench real` has printed the baseline tier in both columns since it was written (docs/48). The 1.72x noted on
2026-11-10 as "the harness gives up early" was this, misread; the scratch script written that day to get a settled
number ran one optimizing session in a fresh process, which is why it measured something else.

## The wait was for the last function to compile

The failure: the harness waits 60 seconds for `work` to be compiled. The queue takes the hottest first
(docs/49-50), and `work` - one call per thirty requests - is the coldest function in the program, behind all three
hundred others and, in the optimizing session, their tier-ups three to one. In the container that is 70 seconds for
the baseline column and 300 for the optimizing one; on a faster machine it squeaks through.

## What the quoted numbers were

One optimizing session, a fresh process, run until the JIT thread is idle, then timed - by a scratch script
(`threshold=20`, four compile workers, 150 s of warm-up). That state is real, and the command reaches it too, now:

```
workload           ceval ns    baseline ns      opto ns   base/ceval   opto/ceval
http_ping          13432338       21838898      9255644        1.63x        0.69x

http_ping: baseline measured 71 s after install
http_ping: opto measured 430 s after install
```

448 µs a request in the interpreter, 728 in the baseline tier, 309 optimized - in this container, on amd64. Nothing
here says what the M4 or the bare machine settle to: the user's rerun does.

## What the table had right

The baseline column. On this program the baseline tier is 1.6 times *slower* than the interpreter - and
`install()`'s own default is that tier alone (`specialize=False`): a program that installs paal with no arguments
gets the 1.63x, for good.

**Corrected the same day (docs/61):** this section first said a process runs at that 1.6x until the optimizing
compiles land. It does not - that was a guess from the two columns, not a measurement. In an optimizing session
the hot path tiers up first, and the curve (`python -m paal.tools.bench_real warmup`) starts at 1.18x - the cost of
the eval-frame hook on code not yet compiled - is under the interpreter's time per request after about a minute,
even with it in work done at about two, and at 0.69x after seven. Slower than the interpreter for the first
minute, by up to a fifth: that is the warm-up, in this container, on one compile thread.

## The command now

- For `real`, each column runs in a process of its own (`--column`, one line of JSON back); the other suites run as
  they did.
- The wait for `work` is as long as it takes (half an hour's bound), with a line of progress every quarter minute.
- The table is followed by how long each JIT column ran before it was measured, and says so if the JIT was still
  compiling when it was - a number taken then is not the steady state and is not printed as if it were.
- `test_bench_real.py`: the reuse rule itself, on a small function, and that a real program's columns are each asked
  of another process.

## Not done

- Whether a session should reuse what a *differently configured* one compiled is a runtime question (a program
  that installs twice with different settings gets the first's code); the harness no longer depends on the answer.
- Time to the steady state is now printed but not improved: compile workers (opt-in, ~110 s here) and the eval-frame
  hook's cost on uncompiled code are the places to look.
- `install()` defaulting to the baseline tier alone is the user's call.
- arm64 and macOS have never been timed by anything but the faulty command.
