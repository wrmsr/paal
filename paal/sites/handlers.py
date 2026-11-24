"""
Absent-attribute raises that go straight into an `except AttributeError`-shaped handler, planned to skip the
raise.

Planned from what the first tier recorded (paal.feedback), for any engine: each plan says what a guarded fast path
at one instruction may assume, and nothing about how an engine lowers it.
"""
import itertools
import typing as ta

from .. import _rt
from ..bytecode.decoding import DecodedCode
from ..bytecode.decoding import HandlerInfo
from ..feedback import Readout
from .caches import AttrCacheEntry
from .caches import ExcElision


##


def _elidable_handler(decoded: DecodedCode, handler: HandlerInfo, co_names: tuple[str, ...]) -> tuple[int, int] | None:
    # The handler shape a raise can be elided into (docs/54): PUSH_EXC_INFO; LOAD_GLOBAL AttributeError;
    # CHECK_EXC_MATCH; POP_JUMP_IF_FALSE (to the reraise); [NOT_TAKEN]; POP_TOP; POP_EXCEPT ... - nothing between the
    # match and the POP_EXCEPT that could see the exception. Returns (the LOAD_GLOBAL offset, the POP_EXCEPT offset).
    by_offset = {i.offset: i for b in decoded.blocks for i in b.instrs}
    offsets = sorted(by_offset)
    nxt = dict(itertools.pairwise(offsets))
    entry = next((b for b in decoded.blocks if b.offset == handler.target), None)
    if entry is None or len(entry.instrs) != 4:
        return None
    push, load, match, branch = entry.instrs
    if (push.opinfo.name, load.opinfo.name, match.opinfo.name, branch.opinfo.name) != (
            'PUSH_EXC_INFO', 'LOAD_GLOBAL', 'CHECK_EXC_MATCH', 'POP_JUMP_IF_FALSE'):
        return None
    if (load.oparg & 1) or co_names[load.oparg >> 1] != 'AttributeError':
        return None
    off = nxt.get(branch.offset)
    while off is not None and by_offset[off].opinfo.name == 'NOT_TAKEN':
        off = nxt.get(off)
    if off is None or by_offset[off].opinfo.name != 'POP_TOP':
        return None
    off = nxt.get(off)
    if off is None or by_offset[off].opinfo.name != 'POP_EXCEPT':
        return None
    if by_offset[off].stack_depth != handler.level + int(handler.lasti) + 1:
        return None
    return load.offset, off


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

    by_offset = {i.offset: i for b in decoded.blocks for i in b.instrs}
    nxt = dict(itertools.pairwise(sorted(by_offset)))
    entry = next((b for b in decoded.blocks if b.offset == handler.target), None)
    if entry is None or len(entry.instrs) != 4:
        return False
    push, load, match, branch = entry.instrs
    if (push.opinfo.name, load.opinfo.name, match.opinfo.name, branch.opinfo.name) != (
            'PUSH_EXC_INFO', 'LOAD_GLOBAL', 'CHECK_EXC_MATCH', 'POP_JUMP_IF_FALSE'):
        return False
    if (load.oparg & 1) or co_names[load.oparg >> 1] != exc_name:
        return False
    off = nxt.get(branch.offset)
    while off is not None and by_offset[off].opinfo.name == 'NOT_TAKEN':
        off = nxt.get(off)
    if off is None or by_offset[off].opinfo.name != 'POP_TOP':
        return False
    off = nxt.get(off)
    while off is not None and by_offset[off].opinfo.name in _UNSEEING:
        off = nxt.get(off)
    return off is not None and by_offset[off].opinfo.name == 'POP_EXCEPT'


def plan_exc_elisions(
        decoded: DecodedCode,
        fb: Readout,
        co_names: tuple[str, ...],
        attr_cache: ta.Mapping[int, AttrCacheEntry],
) -> dict[int, ExcElision]:
    # Each LOAD_ATTR with an instance-value cache (no class default) and each DELETE_ATTR whose owner stayed one type
    # with the name in its inline values, protected by a handler of the elidable shape (docs/54): the absent case -
    # the slot NULL - enters the handler body directly instead of raising AttributeError into it.
    readout = fb.readout()
    plans: dict[int, ExcElision] = {}
    shapes: dict[int, tuple[int, int] | None] = {}
    for instr in decoded.instrs:
        name = instr.opinfo.name
        h = instr.handler
        if h is None or name not in ('LOAD_ATTR', 'DELETE_ATTR'):
            continue  # (either form of the read: an absent callable under `except AttributeError`, docs/55)
        if h.target not in shapes:
            shapes[h.target] = _elidable_handler(decoded, h, co_names)
        shape = shapes[h.target]
        if shape is None:
            continue
        if name == 'LOAD_ATTR':
            entry = attr_cache.get(instr.offset)
            if entry is None or entry.fallback or entry.is_slot or entry.tuple_index >= 0:
                continue
            version, value_offset, valid_offset = entry.version, entry.value_offset, entry.valid_offset
        else:
            site = readout.get(instr.offset)
            if site is None or not site.is_monomorphic or site.operands[0].type is None:
                continue
            owner_type = site.operands[0].type
            attr = co_names[instr.oparg]
            read = _rt.plan_instance_attr(owner_type, attr)
            store = _rt.plan_store_attr(owner_type, attr)
            if read is None or len(read) != 3 or store is None or store[0] != 'values' or \
                    (store[1], store[2]) != (read[0], read[1]):
                continue  # (generic setattr, the name in no class of the MRO, in the inline values: both agree)
            version, value_offset, valid_offset = read
        plans[instr.offset] = ExcElision(
            'load' if name == 'LOAD_ATTR' else 'delete', version, value_offset, valid_offset, shape[0],
            id(AttributeError), shape[1], h.level, h.lasti)
    return plans
