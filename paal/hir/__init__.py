"""
paal/hir: an engine built around a typed SSA intermediate representation (docs/73, docs/74).

    paal.install(engine='hir')

Bytecode is lifted to a graph of basic blocks whose instructions are SSA values with a physical representation (a
stack reference, a machine int, a double, a flag) and, wherever the interpreter may have to take over, the frame's
state as values (`ir`). Optimizations are passes over that graph (`passes`); the graph is then lowered to paal's MIR
(`lowering`) and goes through the same back end as everything else.

What the graph has no instruction of its own for is a *generic* instruction: the bytecode instruction itself, lowered
as the baseline tier lowers it, on a frame brought up to date for it. So every instruction the baseline compiles has a
place here from the start, and a typed instruction is an optimization of one - never a precondition for compiling.
"""
