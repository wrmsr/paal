# 31 — JIT-thread resilience: a compile crash no longer kills the runtime

The doc-30 leftover, closed. An unexpected exception out of `_compile_one` — a compiler *bug*, as opposed to an orderly
`CompileFailure` — killed the JIT thread: the queue stranded, every function silently pinned at its current tier, and
the actual traceback demoted to a `PytestUnhandledThreadExceptionWarning` nobody reads. That failure mode cost most of
the darwin-arm64 bring-up session in archaeology; it is exactly the kind of thing the next opto work would trip again.

## The fix

`runtime._run` now wraps `_compile_one` in a catch-all that routes to `_record_internal_failure`, which builds a
`CompileFailure(reason='internal_error', detail=<the full traceback>, ...)` into the `_failures` weak map — so
`paal.get_compile_failure(f)` answers "why is this stuck?" immediately — and then settles the code's fate by the
C-side state:

- **Fresh compile crashed** (state ≠ READY): mark the code `FAILED`. Without this it would sit `QUEUED` forever — the
  eval hook only re-queues from `COUNTING` — and `FAILED` means the interpreter keeps running it, like any other
  compile failure.
- **Tier-up recompile crashed** (state == READY): *keep the attached baseline.* This settles the policy question doc
  30 left open, on the side of the working code: the optimizer having a bug does not make the code uncompilable, and
  `mark_failed` would tear out correct, attached native code (it nulls the entry). `tier_up_at` was already zeroed
  when the tier-up was queued, so there is no re-queue storm — the function simply stays at baseline, diagnosed.

The discriminator is safe because only the JIT thread ever attaches: READY cannot change under the handler.

`JitRuntime` also gained an `opto=` constructor injection (symmetric with the existing `compiler=`), which is how the
tests poison a tier without patching anything.

## Proven (`tests/test_runtime.py`)

Both tests drive the real thread, the real C queue/state machine, and (for tier-up) the real eval-hook flow — the
"bug" is a dependency-constructed compiler subclass that raises:

- **Fresh crash**: the code goes `FAILED` with `internal_error` + the injected traceback retrievable, and a subsequent
  good function still compiles to `READY` — the thread survived.
- **Tier-up crash**: a hot function baseline-compiles, runs natively past the tier-up mark, the re-queue hits the
  poisoned opto tier — and the function stays `READY` on the *same* native entry (no re-attach), metadata still
  `kind='baseline'`, still returning correct results natively, with the diagnostic recorded; a fresh function still
  compiles afterward.

A negative control (the new tests against the pre-fix runtime) fails both ways with the old symptom — the tier-up test
times out at baseline with the traceback as a buried thread warning — so this suite would have caught doc 30's hang.

A wrinkle the tier-up test surfaced: the Python-facing `enqueue_compile_request` refuses non-`COUNTING` code, so a
READY code *cannot* be re-queued from Python — only the eval hook's tier-up path (the internal unconditional enqueue)
can. The test therefore drives the genuine flow: warm past the threshold, run the attached baseline past the tier-up
mark, let the hook re-queue.

211 tests green (209 + 2); `make check` clean.
