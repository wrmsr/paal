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

The engine is its own from the bytecode to the MIR (docs/83): it imports nothing of the built-in tier's
(paal.baseline), and nothing that does (tests/test_independence.py).
"""
