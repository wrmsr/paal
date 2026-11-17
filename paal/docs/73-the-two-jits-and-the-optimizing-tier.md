# 73 - The two JITs and what it would take to reach HotSpot-like performance

2026-11-17, revision `073ff2e`. This is an assessment of the machine code that runs after specialization has
settled. The compiler stays in Python. The question is what a stable Python program ought to cost once the
compiler has had all the time it needs. The new measurements below use the plain free-threaded CPython 3.14.10
build on Linux amd64. They require no interpreter timing baseline.

**Keep both engines. Put the peak-performance work into the built-in optimizing tier.** It can already turn
two Python operations into two machine operations on the same register and return one Python object. It loses
that ability at a mundane control-flow join, at a call to a helper shared with a different caller, and even
partly at a method call it successfully inlines. All three are places where a compiler can know more than the
current lowering lets it express. Rote earns its place by recovering what CPython already knows about running
code and giving us a faithful implementation of the specialized operations. Those are different jobs, and
the measurements suggest where to spend the next unit of effort on each.

## 1. What each engine knows

The built-in engine has **two** tiers. Its eager baseline puts the operand stack in `localsplus`, optionally
records feedback and gives the project simple executable semantics to fall back on. Its optimizing compiler
uses the same bytecode decoder and lowering with a different policy. It plans from recorded types and targets,
keeps some operands in registers, unboxes arithmetic, carries selected loop values and splices selected
callees. The numbers marked *optimizing* below are for that second tier. Giving the eager compiler a separate
job was a sound design choice. [Baseline policy](../baseline/tier.py) · [Optimizing policy](../baseline/opto.py)

Rote unrolls ceval. Its snapshot records which specialized opcode forms were seen at each offset, including
forms from different threads' bytecode copies. At run time the generated site reads the **live** opcode and
cache, checks the applicable form and executes it. A stale snapshot can cost a fast path. The snapshot itself
doesn't grant permission to assume an old cache entry is still true. Rote can use a generic path or give the
interpreter a chance to specialize again. The unspecialized lowering and native backend are largely shared with
the built-in engine. This makes rote valuable both as an independent check on a specialization and as a source
of feedback the peak compiler might otherwise have to collect again. [Compiler](../rote/compiler.py) ·
[Snapshot](../rote/snapshot.py) · [Site dispatch](../rote/site.py#L396) · [Doc 66](66-rote.md)

Rote's natural unit of success is one specialized Python instruction. Its exact-float multiply is a native
multiply, and its result is immediately a Python object ready for the next instruction. Its exact-int forms
already know which long helper to call. Adding a missing form improves programs that execute it. A long run of
such successes still pays for intermediate objects, repeated checks and the memory traffic between sites.
The built-in optimizer has the right ambition here. The opportunity is to extend the distance over which it
can keep a fact. [Rote arithmetic emitters](../rote/uops/arith.py#L23) ·
[Built-in float forwarding](../baseline/lowering.py#L1298)

## 2. A control-flow edge costs a box

```python
def chain(x, y, z):
    return (x + y) * z

def edge(x, y, z, flag):
    return (((x + y if flag else x - y) * z + z) * z + z)

def duplicated(x, y, z, flag):
    if flag:
        return (((x + y) * z + z) * z + z)
    return (((x - y) * z + z) * z + z)
```

Each engine ran in a fresh process. The inputs were exact floats `(2.5, 1.25, 3.5)`. Both arms saw training
traffic, and the stepped call took the true arm. The longer tail makes CPython emit an actual join in `edge`.
A shorter example can be tail-duplicated by the bytecode compiler itself. The appendix gives a runner.

| Function | Rote instructions | Rote boxes | Rote bytes | Optimizing instructions | Optimizing boxes | Optimizing bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `chain` | 111 | 2 | 1,440 | 55 | 1 | 349 |
| `edge` | 275 | 5 | 4,401 | 127 | 2 | 1,194 |
| `duplicated` | 275 | 5 | 7,160 | 89 | 1 | 1,510 |

**Instructions** count dynamic instructions inside the named function's generated code, including entry and
return. **Boxes** count direct calls from that code to `PyFloat_FromDouble`. The helpers' own instructions
are outside the instruction column. **Bytes** are the size of the entire function, including guards, cold
paths and both arms. None of the three columns measures cycles.

In rote's `chain`, `addsd` is followed by a call to `PyFloat_FromDouble`. The next site checks the operands,
loads the payload of the float just constructed, does `mulsd` and calls `PyFloat_FromDouble` again. There
is also a call to `Py_DecRef` on the captured path. In optimizing code, the result of `addsd %xmm1, %xmm0`
is still in `%xmm0` when `mulsd %xmm1, %xmm0` executes. The intervening code guards and loads `z`. The only
box is the result returned to Python. This is an example of peak-quality arithmetic already present in paal.

The more revealing comparison is **optimizing against itself**. Both predecessors of the join in `edge`
produce an exact float. The lowering initializes each block's incoming operand stack as already materialized
in `localsplus`. Each predecessor therefore has to deliver an object, and the shared tail has to recover its
double. On this path, moving the tail into both arms saves 38 caller instructions, one boxing call and one
decref call. It also *adds* 316 bytes to the function. The desirable output is one shared multiply/add tail
that accepts a double from either predecessor. That would let ordinary source factoring coexist with the
one-box path. The existing float-local and loop-carried analyses already preserve selected facts across
blocks. The gap exposed here is the ordinary **operand stack** at a join.
[Block entry](../baseline/lowering.py#L880) · [Materialization](../baseline/lowering.py#L1030) ·
[Float locals and loops](48-float-locals-and-real-code.md)

## 3. A polymorphic helper has a monomorphic use

```python
def twice(x):
    return x + x

def num(a, b):
    return twice(a * b)

def textcaller(a):
    return twice(a)

def direct(a, b):
    p = a * b
    return p + p
```

Train `num(2.5, 1.25)`, `textcaller('a')` and `direct(2.5, 1.25)` together. The standalone `twice` then
uses `PyNumber_Add`, a sensible choice for its mixed traffic. The optimized `num` specializes the multiply
but records `inline_refused = {26: 'not pure: BINARY_OP'}`. It boxes the product and enters `paal_call_known`.
The generic add runs inside `twice`. The handwritten `direct` gets both float operations, 66 instructions
in its own generated code and one result box. Both produce 6.25. The work left in `num` is paid on every
successful *numeric* invocation even though the other caller is the one passing strings.

`_specialize_inline_plan` consults feedback keyed by the callee's code object and bytecode offsets. This
provides useful evidence when arguments are unknown. Here the caller already has stronger evidence. On the
guarded float multiply path, its result **is** an exact float. Bind the formal argument of a local copy of
`twice` to that value before deciding whether its body can be inlined. The addition is then a double add.
Keep the callable guard, and keep ordinary dispatch if the global is rebound or the multiply took a generic
path. Limit cloning by observed call-site traffic and code size. This case needs one small body inside one hot
caller and no new version of the general `twice` entry. SELF's type-feedback work showed how guarding a
receiver makes dispatch cheap and exposes the callee to optimization in a particular caller.
[Inline planning](../baseline/codegen.py#L483) · [Hölzle and Ungar, *Optimizing Dynamically-Dispatched Calls with Run-Time Type Feedback*](https://bibliography.selflanguage.org/_static/type-feedback.pdf)

## 4. Even a successful inline still pays for a call window

The two methods below differ by one observable store. The receiver and argument were the same ordinary
instance of a slotted class. This makes identity and the ownership of the returned reference observable.

```python
class Box:
    __slots__ = ('val',)

    def same(self, x):
        return x

    def store(self, x):
        self.val = x
        return x

def same_caller(o, v):
    return o.same(v)

def store_caller(o, v):
    return o.store(v)
```

- **`same_caller(o, o)`** reports `inlined=(26,)`. The taken path executes 85 caller instructions and makes
  zero calls into C. The assembly writes the callable, receiver and argument into three frame slots (offsets
  96, 104 and 112 in this build). It then reads and clears slots, tests reference tags and produces the owned
  return value. Inlining has removed the callee frame. The lowering still obeys much of the original caller-side
  protocol. A guarded identity method should be able to forward the existing argument and acquire a strong
  result reference only where ownership actually requires one.
- **`store_caller(o, o)`** reports `a method: its first block has STORE_ATTR` and calls `paal_call_known`.
  The callee's compiled body calls `paal_store_attr_slot` on this example. The present purity rule has a
  good reason. Replaying the whole call on a later guard failure could run the store twice. Releasing the old value
  can run arbitrary Python. The missing operation is the ability to *resume inside a callee after an effect*.

This matters in the larger programs. Doc 71 attributed 21–35% of optimized workload instructions to frames
and calls. In doc 72's loop with the empty-loop cost subtracted, the spliced method cost 79 instructions and
the non-spliced method 410. Its separate detailed trace attributed 221 instructions to the runtime around
one known call. Those measurements include different regions from the 85 above. Doc 72's callee-built direct
entry projects about 75 instructions in place of those 221. That is a design estimate. A cheaper real call
helps recursive, large and otherwise unsuitable callees. Resumable inlining offers a second payoff for tiny
effectful callees because their arguments, results and guards can participate in optimization on both sides.
I would pursue both, and give resumable inlining at least equal priority when judging peak performance.
[Doc 71, workload attribution](71-the-frames-still-entered.md) · [Doc 72, call traces and direct-entry design](72-what-a-call-is-made-of.md)

## 5. An inlined method can keep executing its old body

This is a correctness finding on `073ff2e`. Run this example with the repository's `./python`. It waits for
the optimizing tier and checks that the caller actually spliced the method before testing the mutation.

```python
from paal.testing import drive_to_optimized, jit_session, wait_jit_idle

class View:
    __slots__ = ()

    def label(self):
        return 'first'

def second(self):
    return 'second'

def render(v):
    return v.label()

v = View()
with jit_session(threshold=5, specialize=True):
    drive_to_optimized(View.label, v)
    metadata = drive_to_optimized(render, v)
    assert wait_jit_idle() and metadata.get('inlined')
    assert render(v) == 'first'
    original = View.label.__code__
    try:
        View.label.__code__ = second.__code__
        print(v.label(), render(v))
    finally:
        View.label.__code__ = original
```

The observed output is `second first`. Python requires `second second`. The class dictionary still contains
the same function object. Its body has changed. In `_emit_inline_guard` the plain-function arm reads and
compares the code pointer. The cached-method arm compares the callable with the planned function address,
so a receiver-type/version hit and a callable-identity hit both survive this mutation. A pin keeps the old
body alive even after it has ceased to be the body that Python would call. Doc 72 records a separate failure involving a
function whose vectorcall entry was replaced through the C API. Either change can invalidate an assumption
used to bypass Python's ordinary call. [Inline guard](../baseline/lowering.py#L4523) ·
[Doc 72, open correctness findings](72-what-a-call-is-made-of.md#8-found-and-open)

**Fix and test call-target validity before widening the inliner.** For each consumer, identify its assumptions
about receiver/descriptor lookup, function identity, current code, and whether paal may bypass the function's
call entry. Guard the facts at use or give them a shared invalidation mechanism. Audit direct
calls, inlines, getters and constructor shortcuts against that list. The two observed failures are good
regressions with distinct triggers. On the free-threaded build, a version check also needs a lifetime rule for
the target it authorizes. Account for native callers already running when a change occurs. Clearing a future
entry pointer covers only future entrants. A concurrent call may legitimately have selected the old body,
but a later call by the same active caller must be able to select the new one.

## 6. What to build above QBE

1. **Represent Python values across blocks, starting with the float join.** Give the hot blocks arguments
   for live stack entries and locals. Record the proven type, representation, ownership and identity facts
   needed by their uses. When both predecessors deliver a double, pass a double. If only one does, convert
   on an edge or compile a guarded alternative when the profile warrants it. Lower that first slice through
   today's MIR and pyqbe. The `x/pyssa` prototype already has block parameters for locals and stack entries.
   It is a starting example for the graph. Production recovery, unboxed representations and ownership need
   further work. Maglev shows how an SSA graph, known facts, representation selection at joins and interpreter
   frame state fit together even in a relatively small optimizing tier. A useful second test is doc 72's
   list loop. It spent 75 instructions fetching each next item, of which the doc attributes 35 to repeated
   proofs about the iterator. Move a proven invariant such as the exact type of a live iterator to the
   preheader. Keep checks for mutable list storage, or refresh those facts where effects and concurrent
   mutation require it. [Block-argument prototype](../../x/pyssa/hir.py#L81) ·
   [V8's Maglev design](https://v8.dev/blog/maglev) · [Paal's list iteration trace](72-what-a-call-is-made-of.md#3-one-call-instruction-by-instruction)

2. **Describe interpreter state at each exit that needs it.** For a guard failure, record the bytecode offset,
   logical locals and operand stack, where their values live and how to materialize them. Keep the distinction
   between retrying an unexecuted operation, propagating an exception from it, and resuming *after* a completed
   effect. Give an inlined call its own logical frame and caller continuation. Start with a linked real frame
   wherever a callee can re-enter Python, as doc 72 proposes. A callback, traceback, collector or signal handler
   can need that frame. A write through `frame.f_locals` can require reloading or discarding a proven fact on
   return. CPython's collector still needs roots it can see, including while paal allocates during recovery.
   HotSpot's deoptimizer reconstructs multiple logical activations from a compiled frame. That is the
   mechanism worth borrowing. CPython determines
   when the frames must become visible here. [Paal's current deopt](22-deopt-to-ceval.md) ·
   [Float-local visibility](48-float-locals-and-real-code.md) · [OpenJDK deoptimizer](https://github.com/openjdk/jdk21u/blob/master/src/hotspot/share/runtime/deoptimization.cpp)

3. **Optimize ownership with the values still in view.** Keep a borrowed value tied to the reference that makes
   it live. Transfer an owned reference when its old use dies. Insert the remaining acquisitions and releases
   after simplification, then lower them to the actual stackref operations. This gives `same_caller` a route to
   dropping its call window. Coalescing two adjacent reference operations is sound only if the object stays
   alive and a last release still has its required effects. A borrowed value from a mutable container or
   attribute may also need protection against a concurrent replacement. CinderX's HIR refcount insertion
   documents borrowed references and the operations that invalidate their support. Paal has to supply those
   rules for its own free-threaded runtime. [CinderX refcount insertion](https://facebookincubator.github.io/cinderx/jit/internals/refcount-insertion)

4. **Use the same state to remove a whole temporary object.** Take doc 46's small-record example,
   `v.scale(k).dot(n)`. Once the callees and eligible constructor are exposed, keep the temporary vector as
   its fields and pass the doubles directly into the dot product. The hot-path target is zero allocations of
   the intermediate vector and zero boxes for its temporary float fields. On a side exit that exposes two
   aliases, materialize one object and give both aliases that object. An input object whose identity is still
   observable must retain that identity as well. Start with the eligible class shapes already discussed in
   docs 46 and 48. HotSpot C2 records how to reconstruct scalar-replaced objects, and PyPy's tracing work gives
   a dynamic-language precedent for postponing materialization until a guard exit or an escape. Either lesson
   transfers to a method-based optimizer. [Small-record design](46-escape-analysis-design.md) ·
   [Eligibility decisions](48-float-locals-and-real-code.md#next) · [C2 allocation elimination](https://github.com/openjdk/jdk/blob/master/src/hotspot/share/opto/macro.cpp) ·
   [Bolz, *Meta-tracing just-in-time compilation for RPython*](https://cfbolz.de/stuff/cfbolz-meta-tracing.pdf)

QBE already has the information to keep the accumulator in a floating-point register in `chain`. By the time
it sees an opaque boxing call, frame stores and a generic call in `num`, it lacks the Python facts required
to erase them. Continue to fix demonstrated instruction-selection and layout losses. Doc 72's arm64 selector
work is a good example. Building another arithmetic emitter, another special-case loop whitelist or another
backend peephole for each of the examples above would leave the same cliff at the next Python boundary.
[QBE code-quality investigation](67-qbe-code-quality.md) · [Arm64 selector results](72-what-a-call-is-made-of.md)

For rote, I would use the specialized opcode and cache readers as inputs to the optimizer and use selective
recording for information they lack, such as which target a particular caller actually saw. Doc 70's
cache-fed optimizer and hook-free entry experiments give that proposal a starting point. Whether to compile
lightly used functions with rote at all is a separate empirical question. On the HTTP workload, doc 70's
counters already showed the cost of distributing a large body of machine code over sites that run only twice
per request. Code size, taken branches and front-end stalls belong beside dynamic instructions when deciding
that policy. The cache-fed and hook-free configurations were experiments on the exploration branch.
[Doc 70, real workloads and experiments](70-where-from-here.md)

## 7. How to tell if this is working

| Milestone | Evidence to look for |
| --- | --- |
| Sound call-target guards | The method-body reproducer prints `second second` after a confirmed splice. A replaced vectorcall entry is also honored on eligible fast paths. |
| Values across joins | Both arms of `edge` feed one shared arithmetic tail. The taken path calls `PyFloat_FromDouble` once, at return. Force an exit on each arm and check interpreter state. |
| Caller-specific inlining | With mixed traffic still reaching `twice`, the numeric path in `num` has no `paal_call_known` or generic add and boxes once. The string caller still returns `'aa'`. |
| Ownership-aware calls | `same_caller` returns the identical object, with a live owned result, without the three frame-slot writes and cleanup on the guarded path. |
| Resumable effectful inlining | Publish an observable effect in a callee, then deliberately miss a later guard. The effect occurs once, the interpreter finishes the callee, and the caller continues at the correct instruction. Check the traceback on a raising variant. |
| Scalar replacement | Count intermediate record allocations and field boxes on the successful path. Force an exit with two live aliases and verify their identity after recovery. |

Then re-run the real workloads with settled tiers. Count helper entries, frame traffic, generated bytes and
instructions per unit of work, and use hardware cycles and front-end counters on both machines where available.
The microprobes establish that work disappeared and explain why. The workloads establish how often that
opportunity occurs and what it bought. My assessment is that HotSpot-like elimination of abstractions is a
credible goal for stable Python code. The evidence gives no general Java throughput prediction for arbitrary
Python callbacks or C extensions. A Python-written optimizer can produce the desired code. The next test is
whether it can still produce it after a programmer factors an expression into a branch, a helper and a record.

## Appendix. Repeating the arithmetic counts

Copy the three definitions from section 2 into a file, append the following runner, and run it from the repo
root with `./python /tmp/arith.py rote` and `./python /tmp/arith.py builtin` (using the path where you saved
it). The runner uses the Linux single-step tracer and the same symbol lookup as `x/calltrace.py`. Each output
row gives the function name, its own executed instructions, calls from it to the boxing helper, and its total
generated bytes. [Footprint tracer](../tools/footprint.py#L230) · [Symbol lookup](../../x/calltrace.py#L40)

```python
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import paal
from paal import testing
from paal.tools import footprint

sys.path.insert(0, str(Path.cwd() / 'x'))
from calltrace import Symbols

engine = sys.argv[1]
kind = {'rote': 'rote', 'builtin': 'optimized'}[engine]
targets = (chain, edge, duplicated)

def batch(n):
    for i in range(n):
        flag = bool(i & 1)
        assert chain(2.5, 1.25, 3.5) == 13.125
        for fn in (edge, duplicated):
            assert fn(2.5, 1.25, 3.5, flag) == (61.6875 if flag else 31.0625)

def prepare():
    batch(500)
    paal.install(threshold=32, engine='rote' if engine == 'rote' else None,
                 specialize=engine == 'builtin')
    for _ in range(150):
        batch(300)
        assert testing.wait_jit_idle()
        if all((paal.get_compiled_metadata(fn) or {}).get('kind') == kind for fn in targets):
            if testing.settle_jit(lambda: batch(300), targets):
                break
    else:
        raise RuntimeError('target tier did not settle')

    def run():
        chain(2.5, 1.25, 3.5)
        edge(2.5, 1.25, 3.5, True)
        duplicated(2.5, 1.25, 3.5, True)
    return run

def report(pcs, maps, file_starts, functions, code):
    symbols = Symbols(dict(maps=maps, file_starts=file_starts, functions=sorted(functions), code=code))
    calls = Counter()
    for pc, following in zip(pcs, pcs[1:]):
        if symbols.where(following)[0] == 'PyFloat_FromDouble':
            calls[symbols.where(pc)[0]] += 1
    return calls, original_report(pcs, maps, file_starts, functions, code)

original_report = footprint._report
with patch.object(footprint, '_report', report):
    calls, result = footprint.measure(prepare)
for fn in result.functions:
    if fn.qualname in {target.__name__ for target in targets}:
        print(fn.qualname, fn.instructions, calls[f'generated: {fn.qualname} ({kind})'], fn.size)
```
