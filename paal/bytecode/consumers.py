"""
Which instruction consumes what another pushed: queries over decoded bytecode.
"""
import typing as ta

from .decoding import DecodedCode
from .decoding import DecodedInstr


##


def consuming_call_across(decoded: DecodedCode, block: ta.Any, k: int) -> DecodedInstr | None:
    """
    `consuming_call`, following the argument computation across blocks (docs/53): `check.state(a and b)` branches
    before its CALL, and both arms meet there with the pair still below them. Every path from the read must reach the
    same CALL with nothing in between reaching down into the pair; a path that leaves the function, raises, or loops
    back refuses. Same-block consumers are found as before.

    An instruction on the way may be under an exception handler - in a generator every one is, and in any `try` or
    `with` - as long as the handler unwinds the pair away: its depth no deeper than the pair's. The pair is two
    ordinary references to the unwinder whichever form it has. Only a handler that would run with the pair still
    below it - `f(await x)`, a comprehension in the arguments - is an edge not followed, and refuses.
    """

    instrs = block.instrs
    base = instrs[k].stack_depth - 1
    start = k + 1
    if not (instrs[k].oparg & 1) and start < len(instrs) and instrs[start].opinfo.name == 'PUSH_NULL':
        start += 1
    by_label = {b.label: b for b in decoded.blocks}
    found: list[DecodedInstr] = []
    seen: set[str] = set()

    def walk(label: str, from_index: int) -> bool:
        blk = by_label[label]
        for instr in blk.instrs[from_index:]:
            if instr.handler is not None and instr.handler.level > base:
                return False  # an exception edge we would not follow: its handler keeps the pair
            if instr.opinfo.name == 'CALL' and instr.stack_depth - 2 - instr.oparg == base:
                found.append(instr)
                return True
            if instr.stack_depth - instr.opinfo.pops(instr.oparg) < base + 2:
                return False
        if blk.instrs and blk.instrs[-1].opinfo.control in ('return', 'raise', 'reraise', 'for_iter'):
            return False
        succs = blk.successors
        if not succs:
            return False
        for s in succs:
            if by_label[s].offset <= blk.offset:
                return False  # a back-edge: the pair would be live across a loop
            if s in seen:
                continue
            seen.add(s)
            if not walk(s, 0):
                return False
        return True

    seen.add(block.label)
    if not walk(block.label, start):
        return None
    if not found or any(f is not found[0] for f in found):
        return None
    return found[0]
