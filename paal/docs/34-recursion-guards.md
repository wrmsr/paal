# 34 — recursion guards in the eval-frame hook (and a test-infra cleanup)

First session on a new sandbox (linux-amd64, CPython **3.14.10t**). Two things: the tree's test/lint gates were red for
an infra reason, and a read of the eval-frame hook turned up a crash bug - runaway recursion through jitted code
segfaulted instead of raising `RecursionError`.


## Test-infra: the half-finished pyqbe move

The full-tree run came back **389 failed** - every pyasm corpus test (amd64 / arm64 / Mach-O, plus the 4 disasm corpus
tests), all with `No module named 'pyqbe'`. pyasm's corpus helper (`pyasm/tests/tools/corpus.py`) still shelled out to
`python -m pyqbe.main`, the pre-move module path; the commit that moved pyqbe under `paal/` and gave it a `__main__`
fixed the same call in pyqbe's own tests but missed this one. The helper now resolves the sibling package's name
relatively (`importlib.util.resolve_name('....pyqbe', __package__)`) - no root-package name in source, and still no
import across the iron curtain (the helper's docstring is explicit that pyasm never imports pyqbe). The same commit's
new `pyqbe/__main__.py` had a trailing blank line (flake8 W391), which failed `make check` at flake8 before ruff/mypy
ever ran. Both gates are green again; the doc-30 note about the corpus *directory* (`ref/qbe/test`) was already fixed.


## The bug: jitted recursion never hit the recursion limit

```python
def f(n):
    return f(n + 1)
```

Interpreted, this raises `RecursionError` at the limit. Once jitted, it **segfaulted**. `_PyEval_EvalFrameDefault`
applies two guards on entry, and `paal_eval_frame` - which enters native code *instead of* calling it - applied
neither:

- the **machine-stack check**, `_Py_EnterRecursiveCallTstate` (3.14's stack-pointer-vs-soft-limit test, raising
  "Stack overflow" near the end of the C stack);
- the **Python-depth count**, `_Py_EnterRecursivePy` at ceval's `start_frame`: `py_recursion_remaining--`, raising
  "maximum recursion depth exceeded" once it is exhausted, with `_Py_LeaveRecursiveCallPy` undoing it on return and
  unwind.

So a jitted frame recursing into jitted frames (hook -> native -> `paal_call` -> vectorcall -> hook -> ...) counted
nothing and consumed the C stack until it ran out. Ordinary recursion was fine (`fib`, `g(500)`); only the runaway case
crashed - and the runaway case is exactly the one a user hits by mistake.

## The fix

`paal_eval_frame` now does what ceval's entry does, in ceval's order, before linking the frame:

1. `_Py_EnterRecursiveCallTstate(tstate, "")` - an inline from `pycore_ceval.h` whose slow path,
   `_Py_CheckRecursiveCall`, is exported. On failure: `_PyEval_FrameClearAndPop` and return NULL, exactly ceval's
   failure path. (Its matching "leave" is a no-op in 3.14 - the check is stack-pointer based, not a counter.)
2. The Python-depth count. `_Py_EnterRecursivePy` lives in `ceval_macros.h` and its slow path
   `_Py_CheckRecursiveCallPy` is **not exported**, so `_rt` mirrors it (`paal_rt_enter_recursive_py`): same counter,
   same message, same `recursion_headroom` slack and fatal-error floor. It decrements whether or not it fails, so the
   failure path undoes it before tearing the frame down. Like ceval's too-deep exit, neither failure records a
   traceback entry - the frame never started running.

The count is released (`py_recursion_remaining++`) **immediately after the native entry returns**, ahead of every exit
path - mirroring ceval, whose `RETURN_VALUE` and `exit_unwind` both leave before `_PyEval_FrameClearAndPop` (which can run
finalizers). On a **deopt** that placement is load-bearing: the sentinel hand-off delegates to
`_PyEval_EvalFrameDefault`, which takes its *own* count for the frame at `start_frame`, so the hook must release its
count first or every deopting frame counts twice.

Inlined callees (doc 29) take no count of their own, so an inlined frame does not count toward the limit the way it
would in the interpreter. They are leaves (no `CALL`), so at most one uncounted level per inline site - not a hazard,
just a known (tiny) divergence.

## Proven

- `tests/test_recursion.py::test_runaway_jitted_recursion_raises` - **out-of-process**, so a regression fails the test
  rather than killing the suite. Phase 1 (limit 1000): a compiled `dive(-1)` raises the interpreter's "maximum
  recursion depth exceeded" three times running, a legal `dive(500)` still succeeds after, and the runaways provably ran
  native (`native_calls`). Phase 2 (limit 10**7, far past what the machine stack holds): only the machine-stack guard
  can stop it, and it raises "Stack overflow ..." - then a legal recursion still succeeds.
- `test_jitted_recursion_reaches_interpreter_depth` - a try/except depth probe, jitted, reaches **exactly** the depth
  the interpreter does from the same call site, three runs in a row (the count balances across returns and
  `RecursionError` unwinds).
- `tests/test_deopt.py::test_deopt_keeps_recursion_depth_balanced` - the same probe, hand-attached with a deopt at its
  `n + 1` so every level enters native, bails to ceval, and recurses from there: still exactly the interpreter's depth.

Negative controls, all run: against the pre-fix runtime the runaway test fails with `rc=-11 (crashed)` (and the suite
survives); with only the machine-stack guard removed, phase 2 crashes the same way; against a variant of the fix that
forgets the deopt-path release, the deopt test fails `482 == 966` - the reachable depth halved, as predicted.

### A wrinkle: which guard binds depends on the limit

The two depth-parity tests passed alone and failed in the full-tree run. pyqbe's `conftest.py` raises the recursion
limit to 100000 for the whole session (its passes recurse over the cfg). Under that limit the interpreter's probe
reached 99966 levels - interpreted Python-to-Python calls use no machine stack - while the jitted probe stopped at
16284, and the deopting probe at 8684: each jitted level costs machine stack (hook + native frame + vectorcall), so the
machine-stack guard fires long before the Python count runs out. Correct behavior, and incidentally the guard proving
itself in the wild - but it means depth parity only holds where the Python limit is the binding one. The parity tests
now pin the limit with `testing.recursion_limit(1000)`; the machine-stack guard has its own explicit phase above.

(The same asymmetry applies to real programs: a deeply recursive function that fits under a raised limit when
interpreted can hit "Stack overflow" once jitted. That matches what CPython itself does whenever recursion passes
through C - and it is a RecursionError, not a crash.)

`make check` clean.

## Noted, not done

The hook takes a **global lock** (`paal_rt_lock`) on every frame entry, for every thread - code-state lookup, counter,
tier-up check. For a free-threaded-first JIT that serializes every Python call in the process; doc 00 §6 asked for only
an atomic state check on the fast path. No benchmark measures multi-threaded throughput yet, so its cost is unknown -
the natural first step is a threaded workload in `tools/bench.py`.
