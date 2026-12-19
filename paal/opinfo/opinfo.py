"""
OpInfo: one declarative table entry per supported opcode. It bundles our hand-authored `recipe` (opcode-semantics IR)
with facts pulled from pyops (stack effect, properties), validated against the DSL at codegen time. The generated
`_op_infos.py` is a flat list of these; sub-views are derived from that single list at import (see __init__).

Every operand-stack element is a 64-bit `_PyStackRef`, so a slot is usually just a name. Some opcodes have
oparg-dependent stack shapes (CALL's `args[oparg]`, the conditional `null`/`self_or_null` of the call-form
LOAD_GLOBAL/LOAD_ATTR); those slots carry a `size` expression and are written as `StackSlot(name, size)` in the table,
while the common single-slot case stays a bare string.
"""
from ..utils import dataclasses as dc
from .intrinsics import Intrinsic


##


# How an opcode ends its basic block, all owned by the lowerer (the recipe only supplies the value/flag):
#   'next'     - falls through (a normal, non-block-ending op)
#   'return'   - returns outputs[0] as the frame result (RETURN_VALUE)
#   'jump'     - unconditionally jumps to its target (JUMP_FORWARD/BACKWARD)
#   'branch'   - jumps to its target when `branch_flag` (a recipe-local 0/1 word) is nonzero, else falls through
#   'for_iter' - FOR_ITER: bespoke-lowered; taken (exhausted) edge is one operand shallower than the fall-through
#   'yield'    - a generator's frame leaves the native code here and is resumed at the next instruction (docs/61):
#                YIELD_VALUE, and RETURN_GENERATOR, which makes the generator. One successor, the fall-through - by way
#                of another call of the function.
#   'send'     - SEND: bespoke-lowered; jumps to its target when the receiver finished, else falls through with what it
#                yielded - the same operand depth on both edges
CONTROL_KINDS: frozenset[str] = frozenset({
    'next',
    'return',
    'jump',
    'branch',
    'for_iter',
    'reraise',
    'raise',
    'yield',
    'send',
})


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class StackSlot:
    """An operand-stack slot with an oparg-dependent count. `size` is an oparg expression; '' means one slot."""

    name: str
    size: str


Slot = str | StackSlot


def slot_name(slot: Slot) -> str:
    return slot.name if isinstance(slot, StackSlot) else slot


def slot_size_expr(slot: Slot) -> str:
    return slot.size if isinstance(slot, StackSlot) else ''


def eval_size(expr: str, oparg: int) -> int:
    """Evaluate a slot's size expression for a concrete oparg. '' is one slot; the few oparg forms we model are here."""

    if expr == '':
        return 1
    e = expr.replace(' ', '')
    if e == '0':  # a zero-size marker slot (UNPACK_SEQUENCE's `top` pointer)
        return 0
    if e == 'oparg':
        return oparg
    if e == 'oparg&1':
        return oparg & 1
    if e == 'oparg*2':
        return oparg * 2
    if e == 'oparg-1':  # the pass-through window of COPY / LIST_APPEND / SET_ADD / MAP_ADD
        return oparg - 1
    if e == 'oparg-2':  # SWAP's pass-through window
        return oparg - 2
    raise ValueError(f'unsupported stack-slot size expression {expr!r}')


@dc.dataclass(frozen=True, kw_only=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class OpInfo:
    # the (canonical) opcode name, e.g. 'BINARY_OP'
    name: str
    # operand-stack inputs, bottom-to-top (each a _PyStackRef; may be oparg-sized)
    inputs: tuple[Slot, ...]
    # operand-stack outputs, bottom-to-top
    outputs: tuple[Slot, ...]
    # whether the opcode takes an oparg (pyops property)
    has_oparg: bool
    # pyops `pure` annotation (no side effects)
    pure: bool
    # the recipe can jump to the error exit (NULL-returning leaf, etc.)
    may_error: bool
    # how the op ends its block (see CONTROL_KINDS) - owned by the lowerer
    control: str
    # for control=='branch', the recipe-local word to test (else '')
    branch_flag: str
    # size expressions of conditional slots the recipe does NOT model: the front-end refuses any instruction whose oparg
    # makes one of these present (e.g. LOAD_ATTR's method-load `self_or_null[oparg&1]`, which v1 doesn't lower).
    refuse_when_present: tuple[str, ...]
    # the pyops uop the recipe was derived from / validated against
    semantic_uop: str
    # the opcode-semantics IR
    recipe: tuple[Intrinsic, ...] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)

    @property
    def terminator(self) -> bool:
        """Whether this op ends its basic block (anything but a plain fall-through)."""

        return self.control != 'next'

    def pops(self, oparg: int) -> int:
        return sum(eval_size(slot_size_expr(s), oparg) for s in self.inputs)

    def pushes(self, oparg: int) -> int:
        return sum(eval_size(slot_size_expr(s), oparg) for s in self.outputs)
