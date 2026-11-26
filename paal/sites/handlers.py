"""
Exception handler shape detection: whether an `except <exc_name>:` handler cannot observe the exception object,
allowing a raise to elide directly into its body (paal.hir.ir.ops.Landing).
"""
import itertools

from ..bytecode.decoding import DecodedCode
from ..bytecode.decoding import HandlerInfo


##


# what a handler may run before its POP_EXCEPT without being able to see the exception it handles: locals and
# constants loaded, the stack shuffled - `pass`, `return x`, `return None`
_UNSEEING = frozenset({
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'LOAD_FAST_LOAD_FAST',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
    'LOAD_CONST',
    'LOAD_SMALL_INT',
    'SWAP',
    'COPY',
})


def handler_unseen_globals(
        decoded: DecodedCode,
        handler: HandlerInfo,
        co_names: tuple[str, ...],
        exc_name: str = 'AttributeError',
) -> tuple[str, ...] | None:
    """
    Like `handler_cannot_see`, returning the tuple of non-null `LOAD_GLOBAL` names read between `POP_TOP` and
    `POP_EXCEPT` (empty if none), or `None` if the handler does not match the unseen shape. The caller must guard
    that every returned global name is bound in its watched `globals`/`builtins` dicts before taking the landing so
    `LOAD_GLOBAL` cannot raise `NameError` (which would capture the elided exception in `__context__`).
    """

    by_offset = {i.offset: i for b in decoded.blocks for i in b.instrs}
    nxt = dict(itertools.pairwise(sorted(by_offset)))
    entry = next((b for b in decoded.blocks if b.offset == handler.target), None)
    if entry is None or len(entry.instrs) != 4:
        return None
    push, load, match, branch = entry.instrs
    if (push.opinfo.name, load.opinfo.name, match.opinfo.name, branch.opinfo.name) != (
            'PUSH_EXC_INFO', 'LOAD_GLOBAL', 'CHECK_EXC_MATCH', 'POP_JUMP_IF_FALSE'):
        return None
    if (load.oparg & 1) or co_names[load.oparg >> 1] != exc_name:
        return None
    off = nxt.get(branch.offset)
    while off is not None and by_offset[off].opinfo.name == 'NOT_TAKEN':
        off = nxt.get(off)
    if off is None or by_offset[off].opinfo.name != 'POP_TOP':
        return None
    off = nxt.get(off)
    globals_read: list[str] = []
    while off is not None:
        ins = by_offset[off]
        opname = ins.opinfo.name
        if opname in _UNSEEING:
            off = nxt.get(off)
        elif opname == 'LOAD_GLOBAL' and not (ins.oparg & 1):
            gname = co_names[ins.oparg >> 1]
            if gname not in globals_read:
                globals_read.append(gname)
            off = nxt.get(off)
        else:
            break
    if off is None or by_offset[off].opinfo.name != 'POP_EXCEPT':
        return None
    return tuple(globals_read)


def handler_cannot_see(
        decoded: DecodedCode,
        handler: HandlerInfo,
        co_names: tuple[str, ...],
        exc_name: str = 'AttributeError',
) -> bool:
    """
    The handler is `except <exc_name>:` with no name bound - PUSH_EXC_INFO; LOAD_GLOBAL <exc_name>;
    CHECK_EXC_MATCH; POP_JUMP_IF_FALSE (to the re-raise); POP_TOP - and nothing it runs from there to its POP_EXCEPT
    could see the exception: an exception raised into it and one never made are the same to the program. (The
    caller holds the name to the builtin.) What an engine does with that is its own: enter past the match with the
    stack the match would have left.
    """

    return handler_unseen_globals(decoded, handler, co_names, exc_name) == ()
