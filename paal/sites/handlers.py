"""
Exception handler shape detection: whether an `except <exc_name>:` handler cannot observe the exception object,
allowing a raise to elide directly into its body (paal.hir.ir.ops.Landing).
"""
import itertools
import opcode

from ..bytecode.decoding import DecodedCode
from ..bytecode.decoding import HandlerInfo
from ..utils import dataclasses as dc


##


_COMMON_CONSTANTS: tuple[object, ...] = tuple(opcode._common_constants)  # type: ignore[attr-defined]  # noqa: SLF001

# what a handler may run before its POP_EXCEPT without being able to see the exception it handles: locals and
# constants loaded, the stack shuffled - `pass`, `return x`, `return None`
_UNSEEING = frozenset({
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'LOAD_FAST_LOAD_FAST',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
    'LOAD_CONST',
    'LOAD_SMALL_INT',
    'LOAD_COMMON_CONSTANT',
    'SWAP',
    'COPY',
})

# BINARY_OP opargs for exact-int arithmetic that cannot raise TypeError/ZeroDivisionError: +, *, -, +=, *=, -=
_PURE_INT_BINOPS = frozenset({
    0,
    5,
    10,
    13,
    18,
    23,
})


@dc.dataclass(frozen=True, slots=True)
class HandlerLandingInfo:
    """What an elidable `except <exc>:` handler needs guarded before eliding the raise into its body."""

    globals_read: tuple[str, ...] = ()
    int_locals: tuple[int, ...] = ()     # locals used as LHS of pure int BINARY_OP (must be proven exact `int`)
    scalar_locals: tuple[int, ...] = ()  # locals overwritten once by STORE_FAST (must be UNBOUND or finalizer-free)


def handler_unseen_info(
        decoded: DecodedCode,
        handler: HandlerInfo,
        co_names: tuple[str, ...],
        co_consts: tuple[object, ...] = (),
        exc_name: str = 'AttributeError',
) -> HandlerLandingInfo | None:
    """
    Like `handler_unseen_globals`, also allowing single-write `STORE_FAST` of finalizer-free locals and pure
    `int` local arithmetic (`LOAD_FAST[_BORROW] n; LOAD_SMALL_INT/LOAD_CONST(int); BINARY_OP(+|-|*|+=|-=|*=)`)
    between `POP_TOP` and `POP_EXCEPT`. Returns `None` if the handler could raise or observe the exception.
    """

    by_offset = {i.offset: i for b in decoded.blocks for i in b.instrs}
    nxt = dict(itertools.pairwise(sorted(by_offset)))
    entry = next((b for b in decoded.blocks if b.offset == handler.target), None)
    if entry is None or len(entry.instrs) != 4:
        return None

    push, load, match, branch = entry.instrs
    if (
            push.opinfo.name,
            load.opinfo.name,
            match.opinfo.name,
            branch.opinfo.name,
    ) != (
            'PUSH_EXC_INFO',
            'LOAD_GLOBAL',
            'CHECK_EXC_MATCH',
            'POP_JUMP_IF_FALSE',
    ):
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
    int_locals: list[int] = []
    scalar_locals: list[int] = []
    # Abstract stack of pure-int provenance for BINARY_OP operands: 'int_const', ('int_local', idx), or None.
    astack: list[object] = []

    while off is not None:
        ins = by_offset[off]
        opname = ins.opinfo.name
        if opname in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
            astack.append(('int_local', ins.oparg))
            off = nxt.get(off)

        elif opname in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
            astack.append(('int_local', ins.oparg >> 4))
            astack.append(('int_local', ins.oparg & 15))
            off = nxt.get(off)

        elif opname == 'LOAD_SMALL_INT':
            astack.append('int_const')
            off = nxt.get(off)

        elif opname == 'LOAD_CONST':
            c = co_consts[ins.oparg] if ins.oparg < len(co_consts) else None
            astack.append('int_const' if type(c) is int else None)
            off = nxt.get(off)

        elif opname == 'LOAD_COMMON_CONSTANT':
            c = _COMMON_CONSTANTS[ins.oparg] if ins.oparg < len(_COMMON_CONSTANTS) else None
            astack.append('int_const' if type(c) is int else None)
            off = nxt.get(off)

        elif opname == 'SWAP':
            if ins.oparg >= 1 and len(astack) >= ins.oparg:
                astack[-1], astack[-ins.oparg] = astack[-ins.oparg], astack[-1]
            else:
                astack.clear()

            off = nxt.get(off)

        elif opname == 'COPY':
            if ins.oparg >= 1 and len(astack) >= ins.oparg:
                astack.append(astack[-ins.oparg])
            else:
                astack.append(None)

            off = nxt.get(off)

        elif opname == 'LOAD_GLOBAL' and not (ins.oparg & 1):
            gname = co_names[ins.oparg >> 1]
            if gname not in globals_read:
                globals_read.append(gname)
            astack.append(None)
            off = nxt.get(off)

        elif opname == 'BINARY_OP' and ins.oparg in _PURE_INT_BINOPS and len(astack) >= 2:
            rhs = astack.pop()
            lhs = astack.pop()
            if rhs != 'int_const' or not (isinstance(lhs, tuple) and lhs[0] == 'int_local'):
                break
            lidx = lhs[1]
            if lidx not in int_locals:
                int_locals.append(lidx)
            astack.append('int_const')
            off = nxt.get(off)

        elif opname == 'STORE_FAST' and astack:
            astack.pop()
            if ins.oparg in scalar_locals:
                break  # second write could decref an arbitrary value stored by the first write
            scalar_locals.append(ins.oparg)
            off = nxt.get(off)

        else:
            break

    if off is None or by_offset[off].opinfo.name != 'POP_EXCEPT':
        return None

    return HandlerLandingInfo(
        globals_read=tuple(globals_read),
        int_locals=tuple(int_locals),
        scalar_locals=tuple(scalar_locals),
    )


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

    info = handler_unseen_info(decoded, handler, co_names, (), exc_name)
    if info is None or info.int_locals or info.scalar_locals:
        return None
    return info.globals_read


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
