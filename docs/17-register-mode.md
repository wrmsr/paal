# 17 — register-decoupling mode: the first step toward CFG virtualization

The baseline tier is, by design, a *dumb 1:1 eager-localsplus executor*: every instruction loads its inputs from fixed
`frame->localsplus` slots, runs its recipe, and stores its outputs back. The operand stack lives entirely in that
memory, which is what makes the tier trivially correct — control-flow joins need no phis, the GC always sees the live
stackrefs, and exception unwinding reads a real stack. That worrystone must always remain: `registers=False` (the
default) is byte-for-byte the old behavior.

**Register mode** (`install(registers=True)`, `BaselineCompiler(registers=True)`) is the first, opt-in step away from
that: within a basic block, a whitelist of simple ops keeps operand-stack values in **MIR temps (registers)** instead
of round-tripping localsplus. It is the seed of full *CFG virtualization*, where the abstract machine state (stack +
locals) is tracked symbolically and materialized to memory only where it must be.


## The model: a virtual stack with lazy materialization

The lowering maintains a `VStack` — one entry per live operand-stack slot, each either:

- **register-resident**: an MIR temp holding the value, *not yet written to localsplus*; or
- **materialized** (`None`): the value is in `localsplus[nlp + position]`, read on demand.

The whitelisted ops operate on this abstract stack:

- `LOAD_FAST` / `LOAD_FAST_BORROW` — push a dup / borrow of the local as a temp. The intermediate operand-stack slot is
  **never written**.
- `STORE_FAST` — pop the top (a temp, or a load if already materialized) straight into the local, closing the old local
  value. The operand slot the value would have occupied is skipped entirely.
- `POP_TOP` — pop and close the top.

Everything else — every arithmetic op, call, container build, comparison, branch, and all the bespoke paths — is
**not** whitelisted: the lowering first `materialize()`s the whole VStack to localsplus, then takes the *unchanged*
eager path. So register mode is strictly additive: it can only ever remove localsplus traffic for straight-line runs of
whitelisted ops, never change what any existing op does.

The concrete win today is the ubiquitous `x = y` (`LOAD_FAST y; STORE_FAST x`) and expression-statement discards
(`LOAD_FAST; POP_TOP`): the intermediate operand slot's store *and* load vanish. For `x = y` the emitted code drops
from 3 localsplus stores to 2 and shrinks measurably.


## The invariant that keeps it correct: materialize at every safepoint

The one hazard is GC / exception safety (PEP 703): a stackref that lives only in a CPU register is **invisible** to the
collector's stack scan and to exception unwinding. So the rule is:

> At every **safepoint** and every **block boundary**, the entire live operand stack must be materialized in localsplus
> and `frame->stackpointer` must reflect the live depth.

Register mode upholds this at three kinds of points:

1. **Before any non-whitelisted (eager) op** — `materialize()`, then the eager op runs exactly as before (and does its
   own `sync_sp` around its may-error leaf). After it, localsplus is authoritative again, so the VStack resets to
   all-materialized at the new depth.
2. **At every block boundary** — `materialize()` before the terminator, so the successor block (which assumes a
   materialized entry stack) and every exception landing pad see a real stack.
3. **Before a `CLOSE`/`XCLOSE`** inside a whitelisted op — this is the subtle one. `STORE_FAST`'s close of the old local
   and `POP_TOP`'s close of the top can drop a refcount to zero and run `__del__`, i.e. **arbitrary Python** — a
   safepoint. So those ops materialize the *rest* of the stack and `sync_sp` before the close. (The value being closed
   is exempt: it is mid-destruction, not a live ref to preserve.)

Because materialization stores to each value's *canonical* slot (`localsplus[nlp + position]`) and the eager path is
untouched, register-mode code is refcount- and depth-identical to eager code — just with fewer redundant stores/loads.


## How it's proven

`paal/tests/test_registers.py`:

- **Differential correctness** — a corpus (assign, arithmetic, loops, branches, `max`/`min` calls, `try/except`,
  discards) run under `install(registers=True)` must return exactly what the interpreter does.
- **Off-by-default** — `codegen(..., registers=False)` emits byte-identical code to the plain default.
- **The decoupling is real** — `x = y` emits strictly fewer localsplus stores in register mode than eager (else the
  mode would be a no-op).
- **Exceptions still work** — a divide-by-zero raised from register-mode code propagates correctly.
- **Compile parity over a corpus** — across ~40 of paal's own front-end/lowering code objects, register mode compiles
  exactly the set eager mode does (it never regresses compilability).

Plus the whole existing suite stays green with the mode wired in (default off).


## The roadmap from here

This slice deliberately keeps the whitelist tiny and materializes aggressively. The path toward real virtualization:

1. **Widen the whitelist** to more no-safepoint stack shuffles — `COPY`, `SWAP`, `PUSH_NULL`, `LOAD_CONST` /
   `LOAD_SMALL_INT` (immortal, so their close is a no-op and they can be discarded for free). These extend the
   straight-line runs that stay in registers.
2. **Register-resident operands for eager ops** — instead of materializing *all* inputs before, say, a `BINARY_OP`, pass
   the register temps directly as the borrow inputs and only materialize what must be GC-visible across the op's
   may-error call. This is where the big redundant-store elimination lives (a loaded value consumed by an arithmetic op
   without a localsplus round-trip).
3. **Cross-block register state** — carry the VStack across a fall-through edge when the successor has a single
   predecessor, then real join handling (block arguments / phis) for merges. This is the actual step into a virtualized
   CFG, where localsplus becomes a spill location rather than the home of the operand stack.
4. **Feedback-guided specialization on top** — once a `BINARY_OP` site's `(lhs, rhs)` feedback (see doc 16) is
   monomorphic `(int, int)`, emit a guarded direct `long` add operating on register temps, with a deopt to the eager
   path — the payoff the whole substrate was built for.

Throughout, `registers=False` stays the guaranteed-correct fallback: virtualization is always an *optional* layer over
the dumb executor, never a replacement for it.
