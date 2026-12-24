"""
paal/hir: an engine built around a typed SSA intermediate representation (docs/73, docs/74).

    paal.install(engine='hir')

Bytecode is lifted to a graph of basic blocks whose instructions are SSA values with a physical representation (a
stack reference, a machine int, a double, a flag) and, wherever the interpreter may have to take over, the frame's
state as values (`ir`). Optimizations are passes over that graph (`passes`); the graph is then lowered to paal's MIR
(`lowering`) and goes through the same back end as everything else.

What the graph has no instruction of its own for is a *generic* instruction: the bytecode instruction itself, run
as the interpreter runs it (`lowering.generic`), on a frame brought up to date for it. So an instruction has a place
here from the start, and a typed instruction is an optimization of one - never a precondition for compiling.

The engine is its own from the first compile of a function to the last (docs/83, docs/84): it imports nothing of
the built-in tiers' (paal.baseline), nothing that does, and a session of it loads none of them
(tests/test_independence.py).

Where things are:

- `ir`: the graph - values, instructions, frame states, the verifier and the printer.
- `lifting`: bytecode to graph (`lifter`), with narrow typed lifting capabilities (`graphemit`, `scopes`,
  `policy`, `framemodel`, `coercer`, `effects`, `branchpolicy`) and the rule families that type instructions
  (`attributes`, `calls`, `builtins`, `leaves`) - and what a site can be typed as, given a type (`plans`). A new typed
  form is an instruction in `ir.ops`, a rule in a family here, a rule in the family of the same name in `lowering`,
  and a line of dispatch in the lifter.
- `passes`: graph to graph.
- `lowering`: graph to MIR - a rule a kind of instruction (`rules`), the function around them (`mirlowering`), and
  the words of memory a compile's sites keep (`sitewords`: a site's cache, read in line, filled by the runtime).
- `profiling`: what the engine records of running code and how it reads it back - and what the lifter asks of
  it (`profile`). A kind of profiling is one module there (`profiling/__init__.py` says how to add one).
- `runtime`: the tiers as a table of policies (`tiers`), what one compile is made from (`compiling.Inputs`), and
  the engine that takes a function from tier to tier (`engine`).
- `testing`, `tests`: `testing.check` holds a function to the interpreter on every way out, in every tier.
"""
from ..utils import dataclasses as _dc


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)
