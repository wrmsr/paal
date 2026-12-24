"""
Exception handler shape detection: whether an `except <exc_name>:` handler cannot observe the exception object,
allowing a raise to elide directly into its body (paal.hir.ir.ops.Landing).
"""
import itertools
import opcode
import typing as ta

from ..bytecode.decoding import DecodedCode
from ..bytecode.decoding import DecodedInstr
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
    int_locals: tuple[int, ...] = ()     # locals used as operands of pure int BINARY_OP (must be proven exact `int`)
    scalar_locals: tuple[int, ...] = ()  # locals overwritten once by STORE_FAST (must be UNBOUND or finalizer-free)
    exc_names: tuple[str, ...] = ()      # all exception global names matched by this handler (1 or tuple of 2..4)
    # Optional `except StopIteration as e:` value-extracting landing: `e` is only read via `e.value` and deleted
    # immediately after `POP_EXCEPT` inside the handler body block.
    stop_exc_local: int = -1
    stop_val_needs_int: bool = False
    stop_delete_offset: int = -1
    pop_except_offset: int = -1


def _match_exc_header(
        entry_instrs: ta.Sequence[DecodedInstr],
        co_names: tuple[str, ...],
        exc_name: str,
) -> tuple[str, ...] | None:
    """
    Match `PUSH_EXC_INFO; LOAD_GLOBAL E; CHECK_EXC_MATCH; POP_JUMP_IF_FALSE` OR multi-exception tuple
    `PUSH_EXC_INFO; LOAD_GLOBAL E1; ...; LOAD_GLOBAL Ek; BUILD_TUPLE k; CHECK_EXC_MATCH; POP_JUMP_IF_FALSE`
    (`2 <= k <= 4`). Returns the matched global names tuple if `exc_name` is among them, else `None`.
    """

    n = len(entry_instrs)
    if n == 4:
        push, load, match, branch = entry_instrs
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
        return (exc_name,)

    if 6 <= n <= 8:
        k = n - 4
        if (
                entry_instrs[0].opinfo.name != 'PUSH_EXC_INFO' or
                entry_instrs[-3].opinfo.name != 'BUILD_TUPLE' or
                entry_instrs[-3].oparg != k or
                entry_instrs[-2].opinfo.name != 'CHECK_EXC_MATCH' or
                entry_instrs[-1].opinfo.name != 'POP_JUMP_IF_FALSE'
        ):
            return None
        names: list[str] = []
        for ins in entry_instrs[1:1 + k]:
            if ins.opinfo.name != 'LOAD_GLOBAL' or (ins.oparg & 1):
                return None
            names.append(co_names[ins.oparg >> 1])
        if exc_name not in names:
            return None
        return tuple(names)

    return None


def _walk_unseeing_body(
        by_offset: ta.Mapping[int, DecodedInstr],
        nxt: ta.Mapping[int, int],
        co_names: tuple[str, ...],
        co_consts: tuple[object, ...],
        start_off: int | None,
        *,
        stop_exc_local: int = -1,
        stop_block_end: int = -1,
) -> tuple[int | None, list[str], list[int], list[int], int, bool]:
    """
    Walk straight-line non-observing, non-raising ops from `start_off` until `POP_EXCEPT` (or an unsupported op).
    When `stop_exc_local >= 0`, permits `LOAD_FAST[_BORROW] stop_exc_local; LOAD_ATTR 'value'` (or paired
    `LOAD_FAST*_LOAD_FAST* (a, stop_exc_local); LOAD_ATTR 'value'`) and tracks whether `e.value` feeds pure-int math.
    """

    globals_read: list[str] = []
    int_locals: list[int] = []
    scalar_locals: list[int] = []
    astack: list[object] = []
    stop_val_reads = 0
    stop_val_needs_int = False
    off = start_off

    def _is_value_attr(attr_off: int | None) -> bool:
        if attr_off is None or (stop_block_end >= 0 and attr_off > stop_block_end):
            return False
        ains: object = by_offset.get(attr_off)
        if ains is None:
            return False
        opname_a = ains.opinfo.name  # type: ignore[attr-defined]
        oparg_a = ains.oparg  # type: ignore[attr-defined]
        return opname_a == 'LOAD_ATTR' and (oparg_a & 1) == 0 and co_names[oparg_a >> 1] == 'value'

    while off is not None:
        if stop_block_end >= 0 and off > stop_block_end:
            break
        ins: object = by_offset[off]
        opname: str = ins.opinfo.name  # type: ignore[attr-defined]
        oparg: int = ins.oparg  # type: ignore[attr-defined]

        if opname in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
            if stop_exc_local >= 0 and oparg == stop_exc_local:
                nx = nxt.get(off)
                if not _is_value_attr(nx):
                    break
                stop_val_reads += 1
                astack.append('stop_val')
                off = nxt.get(nx)  # type: ignore[arg-type]
                continue
            astack.append(('int_local', oparg))
            off = nxt.get(off)

        elif opname in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
            hi = oparg >> 4
            lo = oparg & 15
            if stop_exc_local >= 0 and hi == stop_exc_local:
                break
            if stop_exc_local >= 0 and lo == stop_exc_local:
                nx = nxt.get(off)
                if not _is_value_attr(nx):
                    break
                stop_val_reads += 1
                astack.append(('int_local', hi))
                astack.append('stop_val')
                off = nxt.get(nx)  # type: ignore[arg-type]
                continue
            astack.append(('int_local', hi))
            astack.append(('int_local', lo))
            off = nxt.get(off)

        elif opname == 'LOAD_SMALL_INT':
            astack.append('int_const')
            off = nxt.get(off)

        elif opname == 'LOAD_CONST':
            c = co_consts[oparg] if oparg < len(co_consts) else None
            astack.append('int_const' if type(c) is int else None)
            off = nxt.get(off)

        elif opname == 'LOAD_COMMON_CONSTANT':
            c = _COMMON_CONSTANTS[oparg] if oparg < len(_COMMON_CONSTANTS) else None
            astack.append('int_const' if type(c) is int else None)
            off = nxt.get(off)

        elif opname == 'SWAP':
            if oparg >= 1 and len(astack) >= oparg:
                astack[-1], astack[-oparg] = astack[-oparg], astack[-1]
            else:
                astack.clear()
            off = nxt.get(off)

        elif opname == 'COPY':
            if oparg >= 1 and len(astack) >= oparg:
                astack.append(astack[-oparg])
            else:
                astack.append(None)
            off = nxt.get(off)

        elif opname == 'LOAD_GLOBAL' and not (oparg & 1):
            gname = co_names[oparg >> 1]
            if gname not in globals_read:
                globals_read.append(gname)
            astack.append(None)
            off = nxt.get(off)

        elif opname in ('BUILD_TUPLE', 'BUILD_LIST') and len(astack) >= oparg:
            if oparg:
                del astack[-oparg:]
            astack.append(None)
            off = nxt.get(off)

        elif opname == 'BUILD_MAP' and oparg == 0:
            astack.append(None)
            off = nxt.get(off)

        elif opname == 'IS_OP' and len(astack) >= 2:
            astack.pop()
            astack.pop()
            astack.append(None)
            off = nxt.get(off)

        elif opname == 'BINARY_OP' and oparg in _PURE_INT_BINOPS and len(astack) >= 2:
            rhs = astack.pop()
            lhs = astack.pop()
            ok_side = True
            for side in (lhs, rhs):
                if side == 'int_const':
                    continue
                if side == 'stop_val' and stop_exc_local >= 0:
                    stop_val_needs_int = True
                    continue
                if isinstance(side, tuple) and side[0] == 'int_local':
                    lidx = side[1]
                    if lidx not in int_locals:
                        int_locals.append(lidx)
                    continue
                ok_side = False
                break
            if not ok_side:
                break
            astack.append('int_const')
            off = nxt.get(off)

        elif opname == 'STORE_FAST' and astack:
            if stop_exc_local >= 0 and oparg == stop_exc_local:
                break
            astack.pop()
            if oparg in scalar_locals:
                break  # second write could decref an arbitrary value stored by the first write
            scalar_locals.append(oparg)
            off = nxt.get(off)

        elif opname == 'STORE_FAST_STORE_FAST' and len(astack) >= 2:
            hi_s = oparg >> 4
            lo_s = oparg & 15
            if stop_exc_local >= 0 and (hi_s == stop_exc_local or lo_s == stop_exc_local):
                break
            if hi_s == lo_s or hi_s in scalar_locals or lo_s in scalar_locals:
                break
            astack.pop()
            astack.pop()
            scalar_locals.append(hi_s)
            scalar_locals.append(lo_s)
            off = nxt.get(off)

        else:
            break

    return off, globals_read, int_locals, scalar_locals, stop_val_reads, stop_val_needs_int


def handler_unseen_info(
        decoded: DecodedCode,
        handler: HandlerInfo,
        co_names: tuple[str, ...],
        co_consts: tuple[object, ...] = (),
        exc_name: str = 'AttributeError',
) -> HandlerLandingInfo | None:
    """
    Like `handler_unseen_globals`, also allowing single-write `STORE_FAST` of finalizer-free locals, pure
    `int` local arithmetic (`+`, `-`, `*`, `+=`, `-=`, `*=`), pure container builds (`BUILD_TUPLE`/`BUILD_LIST`/
    `BUILD_MAP 0`), `IS_OP`, and multi-exception tuples `except (E1, E2, ...):` between `POP_TOP` and `POP_EXCEPT`.
    Returns `None` if the handler could raise or observe the exception.
    """

    by_offset = {i.offset: i for b in decoded.blocks for i in b.instrs}
    nxt = dict(itertools.pairwise(sorted(by_offset)))
    entry = next((b for b in decoded.blocks if b.offset == handler.target), None)
    if entry is None:
        return None

    exc_names = _match_exc_header(entry.instrs, co_names, exc_name)
    if exc_names is None:
        return None

    off = nxt.get(entry.instrs[-1].offset)
    while off is not None and by_offset[off].opinfo.name == 'NOT_TAKEN':
        off = nxt.get(off)
    if off is None or by_offset[off].opinfo.name != 'POP_TOP':
        return None
    off = nxt.get(off)

    end_off, globals_read, int_locals, scalar_locals, _, _ = _walk_unseeing_body(
        by_offset,
        nxt,
        co_names,
        co_consts,
        off,
    )
    if end_off is None or by_offset[end_off].opinfo.name != 'POP_EXCEPT':
        return None

    return HandlerLandingInfo(
        globals_read=tuple(globals_read),
        int_locals=tuple(int_locals),
        scalar_locals=tuple(scalar_locals),
        exc_names=exc_names,
        pop_except_offset=end_off,
    )


def _local_only_written_in_offsets(decoded: DecodedCode, local_idx: int, allowed_offsets: set[int]) -> bool:
    """True iff `local_idx` is never written outside `allowed_offsets` anywhere in `decoded`."""

    for b in decoded.blocks:
        for ins in b.instrs:
            if ins.offset in allowed_offsets:
                continue
            nm = ins.opinfo.name
            if nm in ('STORE_FAST', 'LOAD_FAST_AND_CLEAR', 'DELETE_FAST', 'MAKE_CELL', 'STORE_DEREF'):
                if ins.oparg == local_idx:
                    return False
            elif nm == 'STORE_FAST_STORE_FAST':
                if (ins.oparg >> 4) == local_idx or (ins.oparg & 15) == local_idx:
                    return False
            elif nm == 'STORE_FAST_LOAD_FAST':
                if (ins.oparg >> 4) == local_idx:
                    return False
    return True


def handler_stop_value_info(
        decoded: DecodedCode,
        handler: HandlerInfo,
        co_names: tuple[str, ...],
        co_consts: tuple[object, ...] = (),
        *,
        argcount: int = 0,
        nlocals: int = 0,
) -> HandlerLandingInfo | None:
    """
    Detect `except StopIteration as e:` whose body stays inside a single block, reads `e` solely via a single
    `e.value`, runs only non-observing/pure-int ops up to `POP_EXCEPT`, and immediately cleans up `e = None; del e`
    (`LOAD_COMMON_CONSTANT/LOAD_CONST None; STORE_FAST e; DELETE_FAST e`). Requires `e` to be a non-parameter
    pure local never written outside this handler's bind/cleanup (so `e` is guaranteed `UNBOUND` on entry).
    """

    by_offset = {i.offset: i for b in decoded.blocks for i in b.instrs}
    nxt = dict(itertools.pairwise(sorted(by_offset)))
    entry = next((b for b in decoded.blocks if b.offset == handler.target), None)
    if entry is None or len(entry.successors) != 2:
        return None

    exc_names = _match_exc_header(entry.instrs, co_names, 'StopIteration')
    if exc_names is None or len(exc_names) != 1:
        return None

    body_blk = next((b for b in decoded.blocks if b.label == entry.successors[1]), None)
    if body_blk is None or not body_blk.instrs:
        return None
    if body_blk.instrs[-1].opinfo.control not in ('next', 'jump', 'return'):
        return None
    body_end = body_blk.instrs[-1].offset

    off: int | None = body_blk.instrs[0].offset
    while off is not None and off <= body_end and by_offset[off].opinfo.name == 'NOT_TAKEN':
        off = nxt.get(off)
    if off is None or off > body_end or by_offset[off].opinfo.name != 'STORE_FAST':
        return None
    bind_off = off
    e_idx = by_offset[off].oparg
    if e_idx < argcount or (nlocals > 0 and e_idx >= nlocals):
        return None
    off = nxt.get(off)

    end_off, globals_read, int_locals, scalar_locals, stop_val_reads, stop_val_needs_int = _walk_unseeing_body(
        by_offset,
        nxt,
        co_names,
        co_consts,
        off,
        stop_exc_local=e_idx,
        stop_block_end=body_end,
    )
    if (
            stop_val_reads != 1 or
            end_off is None or
            end_off > body_end or
            by_offset[end_off].opinfo.name != 'POP_EXCEPT'
    ):
        return None

    # Require immediate `e = None; del e` cleanup inside `body_blk` right after `POP_EXCEPT`.
    c0 = nxt.get(end_off)
    if c0 is None or c0 > body_end:
        return None
    i0 = by_offset[c0]
    is_none_c0 = (
        (i0.opinfo.name == 'LOAD_COMMON_CONSTANT' and _COMMON_CONSTANTS[i0.oparg] is None) or
        (i0.opinfo.name == 'LOAD_CONST' and i0.oparg < len(co_consts) and co_consts[i0.oparg] is None)
    )
    if not is_none_c0:
        return None
    c1 = nxt.get(c0)
    if c1 is None or c1 > body_end or by_offset[c1].opinfo.name != 'STORE_FAST' or by_offset[c1].oparg != e_idx:
        return None
    c2 = nxt.get(c1)
    if c2 is None or c2 > body_end or by_offset[c2].opinfo.name != 'DELETE_FAST' or by_offset[c2].oparg != e_idx:
        return None

    # Also allow the compiler-generated exception-cleanup handler (`L8: None -> e; del e; RERAISE 1`).
    allowed_writes: set[int] = {bind_off, c1, c2}
    for ins_b in body_blk.instrs:
        if ins_b.handler is not None:
            hb = next((b for b in decoded.blocks if b.offset == ins_b.handler.target), None)
            if hb is not None and len(hb.instrs) == 4 and (
                hb.instrs[1].opinfo.name == 'STORE_FAST' and hb.instrs[1].oparg == e_idx and
                hb.instrs[2].opinfo.name == 'DELETE_FAST' and hb.instrs[2].oparg == e_idx and
                hb.instrs[3].opinfo.name == 'RERAISE'
            ):
                allowed_writes.add(hb.instrs[1].offset)
                allowed_writes.add(hb.instrs[2].offset)

    if not _local_only_written_in_offsets(decoded, e_idx, allowed_writes):
        return None

    return HandlerLandingInfo(
        globals_read=tuple(globals_read),
        int_locals=tuple(int_locals),
        scalar_locals=tuple(scalar_locals),
        exc_names=exc_names,
        stop_exc_local=e_idx,
        stop_val_needs_int=stop_val_needs_int,
        stop_delete_offset=c2,
        pop_except_offset=end_off,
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
