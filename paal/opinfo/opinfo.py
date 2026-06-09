"""
OpInfo: one declarative table entry per supported opcode. It bundles our hand-authored `recipe` (opcode-semantics IR)
with facts pulled from pyops (stack effect, properties), validated against the DSL at codegen time. The generated
`_op_infos.py` is a flat list of these; sub-views are derived from that single list at import (see __init__).

Stack slots are named only - in v1 every operand-stack element is a 64-bit `_PyStackRef`, so a name is enough.
"""
import dataclasses as dc

from .intrinsics import Intrinsic


##


@dc.dataclass(frozen=True, kw_only=True)
class OpInfo:
    name: str                       # the (canonical) opcode name, e.g. 'BINARY_OP'
    inputs: tuple[str, ...]         # operand-stack inputs, bottom-to-top (each a _PyStackRef)
    outputs: tuple[str, ...]        # operand-stack outputs, bottom-to-top
    has_oparg: bool                 # whether the opcode takes an oparg (pyops property)
    pure: bool                      # pyops `pure` annotation (no side effects)
    may_error: bool                 # the recipe can jump to the error exit (NULL-returning leaf, etc.)
    terminator: bool                # owned by the lowerer as a control terminator (e.g. RETURN_VALUE)
    semantic_uop: str               # the pyops uop the recipe was derived from / validated against
    recipe: tuple[Intrinsic, ...]   # the opcode-semantics IR
