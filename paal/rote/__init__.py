"""
rote: a JIT engine that does, instruction by instruction, what ceval does (docs/66).

The built-in engine profiles a function with instrumented code of its own and recompiles it from what that recorded.
This engine keeps no profile and makes no plans. CPython's interpreter already specializes every instruction it runs -
LOAD_ATTR into LOAD_ATTR_INSTANCE_VALUE, BINARY_OP into BINARY_OP_ADD_INT - and keeps what it learned in the bytecode
itself: the specialized opcode, and beside it the inline cache its guards read. rote compiles a function to that
bytecode unrolled: each instruction's code laid out after the one before it, no dispatch between them, and at an
instruction the interpreter has specialized, the specialized instruction's own guards and fast path - reading the
same live cache the interpreter would read.

The interpreter stays the one that specializes. Where ceval would call its specializer - an instruction's adaptive
counter running out - rote's code hands the frame back to ceval, which does; and the engine compiles the function
again when the bytecode it finds is no longer the bytecode it compiled.

    engine      the runtime's side: what a compile request means, when a function is compiled again
    compiler    a code object -> native code
    snapshot    what the interpreter has made of a code object's bytecode so far, in every thread's copy
    dsl         CPython's instruction definitions as this engine reads them: families, forms, micro-ops, caches
    site        an instruction of an adaptive family, lowered: the forms compiled in, then the head; what an
                emitter may do (Site)
    stubs       the two cold paths every site shares, compiled once: rationing the exits, asking for a look
    uops/       the emitters, one per micro-op, by family
    pins        the definition each emitter was written against (_pins), and the check that it still is
    host        everything the emitters use of the generic lowering, in one place
    lowering    eager-localsplus lowering for every non-family instruction and unspecialized fallback
    plain       the few instructions outside the families that it lowers itself
    layout      the offsets and addresses the emitters read (the runtime's, merged)

    testing     what the tests of the forms share
    bench       the interpreter against the engine, timed          python -m paal.rote.bench
    steps       ... and counted, to the instruction                python -m paal.rote.steps
    scaling     one function called from many threads              python -m paal.rote.scaling
    census      which forms a workload's sites have, and what the code weighs
                                                                   python -m paal.rote.census

Everything it shares with hir - the eval-frame hook and compile queue (_rt), bytecode decoding (paal.bytecode),
the CPython-specific IR and its expansion (paal.cpy), MIR and the backend - lives in shared packages; rote never
imports hir.
"""
from ..utils import dataclasses as _dc


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)
