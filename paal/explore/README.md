# paal/explore - the experiments of docs/70

Experiment code on the branch `explore/after-rote`. Not for merging as it is: the scripts are scratch tools made
runnable, not held to `make check`; the runtime additions have had no test run and no soak.

What is here that is not a measurement:

- `paal/_rt/rt.cc`
  - `paal_function_vectorcall`, `_rt.set_function_entry(func, on)`: a compiled function entered through its own
    vectorcall slot (`PyFunction_SetVectorcall`) and not through an eval-frame hook;
  - `_rt.unhook()`: the hook out, the session left as it is (after it, `uninstall()` will refuse: the scripts leave
    by `os._exit`);
  - `_rt.peek_version(obj)`: a type's or a function's version as it stands;
  - counters behind `-DPAAL_EXPLORE_COUNTERS` (off unless built with it) for `why.py`, and for the entry counts
    `nohook.py` prints.
- `cachefed.py`: `CacheFeedback` (the interpreter's inline caches in `FeedbackBuffer.readout()`'s shape),
  `MergedFeedback` (... and a recording where the caches are silent), `Tables` (version -> type, version ->
  function, FOUND BY WALKING THE HEAP - an experiment's stand-in, docs/63), `snapshot`, `compile_function`,
  `withdraw_stormed` (the runtime's storm recompile, by hand).
- `paal/rote/compiler.py`: `RECORD` - a rote compile carries the baseline tier's feedback buffer and records on the
  paths the interpreter's forms do not take; `INLINE_REFCOUNTS`, a module variable for `dens.py`.
- `paal_rt_call_py` (rt.cc): a bound method expanded (ceval's `_MAYBE_EXPAND_METHOD`) and trailing defaults filled
  (`initialize_locals`') on the fast path. Soaked here (the full soak, under each engine: 109 modules, 0 differing)
  and then put on master (b157fc3), where it is the same code without the counters.

## Running

From the repository root, on this branch, after `make build`; `mkdir out` first. Needs the omcore dev dependency
(the `bench real` workloads: http_ping, marshal, json_stream, sql_render). Linux; the stepped ones need ptrace.

    PY=.venv/bin/python

The scoreboard (docs/70 section 1) - one process per cell, two at a time if the times are to mean anything (twelve
at once had the optimizing tier "still compiling" after fifteen minutes):

    $PY paal/explore/real.py time http_ping rote out/t_http_ping_rote.json      # ceval | rote | builtin | baseline
    $PY paal/explore/real.py step http_ping rote out/s_http_ping_rote.json 3    # stepped: 3 units of work
    $PY paal/explore/table.py                                                   # the table, from out/
    $PY paal/explore/top.py out/s_http_ping_rote.json 40                        # one stepped run, by C function
    $PY paal/explore/buckets.py http_ping                                       # ... by what the instructions are for
    $PY paal/explore/real.py perf http_ping rote                                # UNTESTED: `perf stat` on itself

The front-end simulation (section 3):

    $PY paal/explore/pctrace.py http_ping rote out/tr_http_ping_rote 6          # the trace: 6 units, .pcs + .meta
    $PY paal/explore/sim.py out/tr_http_ping_rote                               # counted over the second half

The hook, and a call across each boundary (section 4):

    $PY paal/explore/hooktax.py http_ping
    $PY paal/explore/trans.py

The calls, and what the interpreter has specialized (sections 5 and 6):

    $PY paal/explore/census.py http_ping out/c_http_ping.json && $PY paal/explore/census_report.py http_ping
    $PY paal/explore/cacheprof.py http_ping
    $PY paal/explore/distinct.py http_ping       # how many different bytecode instructions a workload runs
    $PY paal/explore/why.py http_ping            # needs a build with -DPAAL_EXPLORE_COUNTERS

Experiment A - no hook (section 7):

    $PY paal/explore/nohook.py marshal all 0 builtin        # everything compiled, hook out; `rote` for rote
    $PY paal/explore/nohook.py marshal top 20 builtin       # the 20 hottest only (needs out/s_marshal_builtin.json)
    $PY paal/explore/hotcount.py http_ping 20               # hot functions counted by sys.monitoring, no hook

Experiment B - the optimizing tier from the interpreter's caches:

    $PY paal/explore/cf.py marshal 300 real -v              # no hook, no baseline tier; K hottest (300: all)
    $PY paal/explore/ladderstep.py marshal out/s_marshal_cf2.json 3 --no-stage # the same, stepped (then buckets.py)
    $PY paal/explore/plans.py marshal cache out/plans_marshal_cache.json       # and: baseline

Experiment C - rote as the recording stage, then the optimizing tier:

    $PY paal/explore/ladder.py http_ping 300 30             # K hottest, 30 calls of the workload under rote
    $PY paal/explore/ladder.py http_ping 300 30 --ignore-recording             # the control
    $PY paal/explore/ladder.py http_ping 300 30 --merge-callees --merge-all    # the other ways to merge

These drivers stop the session's compile threads (`_RUNTIME.shutdown()`): rote's code asks the session for a
recompile when the bytecode has moved on, and in a session installed as the built-in engine that thread would
compile the function its own way over what the script attached.

Experiment E - rote's refcount policy:

    PYTHONPATH=paal/explore $PY paal/explore/dens.py time http_ping none out/d.json     # hot | none | all

Experiment D is master's own `python -m paal.rote.scaling 1 8 16 32`.
