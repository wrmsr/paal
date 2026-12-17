# 30 — darwin-arm64 bring-up: two pyasm arm64 immediate bugs

Nearly all recent dev ran in a linux-amd64 sandbox; this session ran the suite on the third primary target,
darwin-arm64 (macOS 15, CPython 3.14.6t), for the first time since the trace optimizer landed. `make test-paal` came
back **27 failed / 182 passed** — every failure an opto-tier test asserting `kind == 'optimized'` and finding
`'baseline'` ("never tiered up"): all of test_trace, the carried-loop half of test_loops, all of test_inline, the int
side of test_specialize, and both tier-up tests in test_opto. Baseline execution, the method inline cache, float and
int-compare specialization, and deopt-to-ceval were all green — only shapes touching specialized int binops or
forwarding chains failed, and only on arm64.

## The symptom was three layers from the cause

Nothing miscompiled and nothing crashed. The chain: the opto recompile *raised*, the exception killed the JIT thread
(`runtime._run` has no try/except around `_compile_one`), and the test then polled its 12s deadline against a baseline
that would never change. The actual error surfaced only as a buried `PytestUnhandledThreadExceptionWarning` — all 19
thread deaths the same:

```
pyasm.errors.AsmParseError: line 983: 'mov\tx2, #-1073741824':
    no encodable form of 'mov' for operands (<x2>, -1073741824) (9 forms considered)
```

`-1073741824` is `-2**30` — the trace optimizer's compact-range bound, present in every specialized int binop. amd64
never sees this (x86 mov takes any imm64), which is why five months of linux-amd64 runs were clean.

## Root cause 1: LogicalImmField rejected negative spellings

qbe's arm64 `loadcon` emits a bare `mov rN, #n` — with **n signed** — whenever `arm64_logimm(n, k)` holds, trusting
the assembler's bitmask-immediate `mov` alias. `-2**30` is `0xFFFF_FFFF_C000_0000`, a contiguous run of 34 ones — a
valid logical immediate, and the system assembler (`cc -arch arm64`) happily encodes `mov x2, #-1073741824` to
`0xb26287e2` (`orr x2, xzr, #…`). pyasm's `MovWideAliasField` (the movz/movn `mov` forms) already implements the
documented convention — "a negative `mov #imm` means its width-masked bit pattern" — but `LogicalImmField` (the
orr-based `mov` alias, and the `and`/`orr`/`eor` immediate forms) passed the raw negative straight to
`encode_logical_immediate`, which sees `v < 0` and refuses. So the one mov form that could encode the value never
matched. Fix: `LogicalImmField` now width-masks negatives under the same range check as `MovWideAliasField`
(`pyasm/arm64/fields.py`), verified byte-for-byte against the system assembler for `mov x2, #-1073741824`,
`and x3, x4, #-16`, and `mov w5, #-1431655766`, with out-of-range negatives still refused.

## Root cause 2 (latent, exposed by the new sweep samples): move_wide_preferred

Adding negative samples to the `LogicalImmField` llvm-mc sweep tripped the decode round-trip on a *pre-existing* bug:
our decoder rendered the word for `orr w30, wzr, #0xfffffff0` as `mov w30, #4294967280` — but `0xFFFFFFF0` is
movn-able (`~0xF`), so llvm reassembles that `mov` spelling as a movn: different bytes. llvm-mc itself disassembles
the word as bare `orr`, gating the alias on the value-level `isAnyMOVWMovAlias` (movz- or movn-encodable ⇒ no `mov`
rendering) — the only rule that keeps print→reassemble byte-exact. pyasm had transcribed the ARM ARM's
field-arithmetic `MoveWidePreferred`, whose movn arm misses some rotations (here S=27/R=28: `28 mod 16 = 12 > 10`).
The bug was reachable all along (e.g. `orr w30, wzr, #0xfffffffe`) — the old sweep's sample cycling just never paired
`wzr` with a movn-able immediate. Per the standing "match llvm on tie-breaks" policy, `move_wide_preferred` is now
implemented as llvm's value-level test over the existing `match_movz`/`match_movn` (`pyasm/arm64/immediates.py`).

Yes — this session touched pyasm, across the iron curtain. Both changes are bugfixes squarely inside pyasm's own
charter ("consume exactly what pyqbe emits"; "canonical = llvm-mc"), unfixable from paal's side, and landed with sweep
coverage per pyasm's own discipline (the negative spellings are now permanent sweep samples). No API or structure
changed.

## Where it landed

`make test-paal`: **209/209 green** on darwin-arm64 (41s — the old run spent 5 minutes in tier-up timeout loops).
pyasm's arm64 suite green with the llvm-mc oracle (via homebrew llvm; not on PATH by default on this machine).
`make check` green across all five packages.

Noted for later, not fixed here:

- **A tier-up compile exception silently kills the JIT thread.** `runtime._run` should catch non-`UnsupportedError`
  exceptions from `_compile_one`, record them (the `_failures` map), and keep the thread alive — the failure mode
  today is a silent hang-at-baseline with the traceback demoted to a pytest warning, which cost most of this session's
  archaeology. Policy question to settle: whether an unexpected opto exception should also mark the code FAILED or
  (like `CompileFailure`) keep the working baseline.
- **pyasm's disasm corpus tests are stale on this checkout**: `pyasm/tests/tools/corpus.py` points `CORPUS_DIR` at
  `ROOT/qbe/test`, but the submodule lives at `ref/qbe/test` — 4 pre-existing failures (`pyasm/disasm`), unrelated to
  today's changes, presumably shared by every current checkout.
