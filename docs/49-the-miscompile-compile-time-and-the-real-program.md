# 49 — the miscompile, compile time, and the real program's first wins

A two-hour stretch, in the order the priorities fell:

1. doc 48's miscompile - found, reproduced, fixed, and its whole class made impossible;
2. a light pass on compile time - pyqbe 40% faster on a large function;
3. the real program - tier-ups served before first compiles;
4. the radar: CPython internals inlined in MIR.

## The miscompile

spectral_norm had once raised `TypeError: can't multiply sequence by non-int of type 'float'` from the interpreter,
at `s += eval_a(j, i) * u[j]`: a deopt had handed it the list `u` where `u[j]` belonged.

The cause: the specialized subscript's miss path. With a float local held across the op (`s`, re-read after the
call), the miss writes the pending locals back and deopts, so the block ends in a `ret`. The code after it then
emitted the generic path's `jmp after` anyway, and the MIR builder's `_term` silently *replaced* the block's
terminator. On any guard miss - a short list, a tuple, a float index, a racing read - control went on past the
subscript with `u` and `j` still on the stack, and `*` saw the list.

Reproduced deterministically (`test_a_subscript_miss_while_a_local_is_held`: IndexError expected from a short list,
the TypeError got), then fixed in two layers:

- the miss path reports whether its path goes on, and the caller jumps only then;
- the builder refuses a second terminator, and an instruction after one. Such a compile now fails - the code that
  was running keeps running - instead of producing wrong code. The hardening found no other such site in the tree.

Why it showed once in spectral_norm: the miss is rare there (most likely `_Py_TryIncrefCompare` failing under the
full tree's load), and the deopt it took was the one path with the bug.

## Compile time

A profile of one optimizing compile of nbody's `advance` (1669 blocks, 46 KB of code): 6.0 s, pyqbe 75% of it. Three
things, none changing pyqbe's output (its differential suite stays byte-exact against qbe):

- **The bitset.** qbe's `BSet` was a python list of 64-bit words walked in python for every union, intersection,
  count and iteration step - the single hottest thing in the compile. It is one python int now; each of those is a C
  call. The word view `t[0]`, qbe's register bitmap, is kept for the two files that read it.
- **`TMP()` refs** are made once for the common indices (`Ref` is a frozen dataclass).
- **The constant table.** `newcon`/`getcon` scanned `fn.con` from the start on every call - quadratic in the
  constants, and paal's code bakes thousands of addresses. A dict of first indices gives the same answer.

6.0 s → 3.6 s (JIT thread idle; measured with the compiler itself running in the interpreter - at threshold 1 the JIT
thread otherwise compiles pyqbe while pyqbe runs, which both contends for its lock and inflates the profile). The
remaining profile is flat: `req`, `iter_from`, `has`, `add_use`, `sdom`, parsing and encoding, each a few percent.
The next step would be structural, and the text walls stay, so this is where the light pass stops.

## The real program

Doc 48's first look at `x/http_server_ping_sync.py`: after two minutes, 204 functions compiled, all at baseline,
none at the optimizing tier, and requests slower than the interpreter's. The compile queue was FIFO, tier-ups
included, on purpose: a caller's tier-up must not overtake its callees' first compiles, since inlining specializes
from the callee's recorded feedback. On a real program that puts every hot function's optimizing compile behind every
function the program touched twenty times.

The change: two queues, tier-ups served first. A caller tiered up before its callees have compiled inlines nothing of
them, and the bounded re-tier (doc 33) recompiles it once they have recorded feedback - so the ordering costs inlining
quality on the first optimizing compile, not correctness.

**Held back from master.** With it, `test_todays_paths_keep_refcounts_balanced` fails deterministically: the class
`Sq` gains three references per run; with the FIFO queue it passes, and the pyqbe changes are not involved (the test
fails with them reverted). So the ordering exposes a reference leak on a compile-order path that the FIFO never took
in this test. A leak is a soundness bug whichever order finds it; it is the first task of the next stretch, with the
change sitting in the working tree (`paal/_rt/rt.cc`, `rt.hh`) and the recipe above to reproduce it. The survey
below was taken with it in.

The same two-minute survey as doc 48's, with tier-ups first:

|                                   | doc 48 (FIFO) | tier-ups first |
|-----------------------------------|---------------|----------------|
| functions at the optimizing tier  | 0             | 67             |
| at baseline                       | 204           | 124            |
| µs per request, JIT               | 818           | 735            |
| µs per request, interpreter       | 482           | 487            |

Better, and still 1.5× the interpreter. Where a request's time goes, from a cProfile of the interpreter and the tier
each function reached after a minute under the JIT:

- the profile is flat: the hottest function is 3.3% of a request, the top twenty together about a third;
- **188 `isinstance` calls and 55 `len` calls per request** are the two largest single items (4.4% and 1.2%), and
  `check.not_none` runs 108 times;
- of the twenty hottest functions, thirteen reached the optimizing tier, five sat at baseline, two are C.

So the request is thousands of tiny calls, type checks and attribute reads - the glue profile paal is for - and two
things keep it slower than the interpreter: the baseline tier, 2-6× slower than the interpreter on call-heavy code
(the glue suite's base/ceval column), which every function passes through and a third still sit in; and calls to
builtins, which go through the generic call path. The one glue microbenchmark slower than the interpreter is
`type_checks` (1.17×): `isinstance` and `len`.

Both point the same way: specialize calls to builtins as CPython does (`CALL_ISINSTANCE`, `CALL_LEN`, `CALL_TYPE_1`,
`CALL_BUILTIN_O`), guarded on the callable's identity, the common case inline - `type(x) is cls` for isinstance - and
the rest a direct C call; and get hot code out of baseline faster (a tier-up threshold of 8 calls is already low;
what is slow is the compile itself).

`bench real` and `test_bench_real` are in; the survey and tier picture above are scratch scripts worth turning into a
`bench real --picture` next time.

## Radar: CPython internals in MIR

You asked whether to put inlining CPython's internals in MIR - LOAD_ATTR first, strings next - on the radar, and
for less in helpers.cc over time. Where that stands, against the evidence above:

**LOAD_ATTR is largely inline already.** Instance values (CPython's LOAD_ATTR_INSTANCE_VALUE: version tag, inline
values, a try-incref-compare; docs 39, 42), slots, methods (one or two classes; docs 29, 43), and module attributes
(doc 45) all run no C on their hit path; only a miss falls to `paal_getattr`. The forms left are class attributes
(LOAD_ATTR_CLASS), properties (LOAD_ATTR_PROPERTY: inline the getter, which is an ordinary inlinable body), instances
that have materialized a dict (LOAD_ATTR_WITH_HINT), and `__getattr__`. None of these is what the HTTP path's profile
is made of.

**Strings: the op is C either way; the call to it is the cost.** `w.strip().lower().startswith(...)` is three
method-descriptor calls, each through the generic call path: a bound-method or vectorcall dispatch, argument
packing, the C function, unpacking. CPython's CALL_METHOD_DESCRIPTOR_O / _NOARGS / _FAST do the dispatch at
specialization time - guard the descriptor's identity, call `ml_meth` directly with the arguments. That is the same
machinery as the builtin calls above, and the same win: the str op itself stays C (it should - it is already the
fastest version of itself), the call around it becomes a direct call with no helper. So "strings next" is right, in
the form of method-descriptor calls, and it is the same job as isinstance/len.

**Order, by evidence:** CALL_ISINSTANCE / CALL_LEN / CALL_TYPE_1 (the HTTP path's two biggest items), then method
descriptors on builtins (str methods, dict.get - `dict_get` is 0.77×, with `list.append` already done), then
LOAD_ATTR's remaining forms. Each of these takes a helper's job and does it inline, which is also the way helpers.cc
shrinks: not by rewriting the generic helpers in MIR - they are the fallback and can stay C - but by giving each hot
shape a guarded inline path that never calls them. The `sr_*` reference-counting helpers are already runtime ops
expanded inline in the optimizing tier (doc 38); the 90 that remain are op-level fallbacks.

**Threading and atomics** come with each: the inline paths copy CPython's free-threaded versions op for op -
`_Py_TryIncrefCompare` for a value read from a shared object, a list's lock taken without blocking, a type's
version tag read with acquire semantics - as the existing ones do. That stays the rule.

A lead on the leak: with everything compiled and the JIT idle, none of the test's seven calls moves `Sq`'s count; the
three references appear while the test runs them *as* the re-tiers land (`poly_methods` is still `inline_pending`,
`Sq.area` still at baseline while `Rect.area` is optimized - the same asymmetry as the leak). So it is on the
re-attach path: three compiles that reference `Sq` - each keeps the class alive through its metadata's keepalive -
and a replaced compile's metadata that is not released. Checked: a re-attach moves the replaced compile's code memory
and metadata to the code state's `retired_code_mem` / `retired_metadata` lists, freed only with the code object - a
frame may still be running the old code, and there is no safe point to free it at. So this is bounded retention by
design (a few compiles per code object), not a dangling reference; the test asserts a return to baseline, which the
FIFO order satisfied only because its re-attaches landed before the measurement window. Next stretch: either retire at
a safe point (no frame runs the old code: a QSBR-style quiescence, or a generation count on frames entering native
code) or make the test aware of retirement, then land the queue change.

`make check` clean. Full tree (`make test-par`) without the queue change: 2489 passed, 130 skipped, 8 xfailed; with
it, that one refcount test fails.
