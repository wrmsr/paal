import dataclasses as dc
import typing as ta

from .bytecode import BcFunction
from .bytecode import BcInstr
from .errors import CfgError
from .exceptiontable import ExceptionTableEntry
from .exceptiontable import active_entries_at
from .opcodes import CONDITIONAL_JUMPS
from .opcodes import RETURN_OPS
from .opcodes import UNCONDITIONAL_JUMPS


##


@dc.dataclass(frozen=True)
class BcBlock:
    id: int
    name: str
    start_offset: int
    end_offset: int
    instructions: tuple[BcInstr, ...]
    normal_successors: tuple[int, ...]
    exception_successors: tuple[int, ...]
    exception_entries: tuple[ExceptionTableEntry, ...]

    @property
    def successors(self) -> tuple[int, ...]:
        return tuple(dict.fromkeys((*self.normal_successors, *self.exception_successors)))


@dc.dataclass(frozen=True)
class BcCfg:
    function: BcFunction
    blocks: tuple[BcBlock, ...]
    start_block: int
    block_by_offset: ta.Mapping[int, BcBlock]
    predecessors: ta.Mapping[int, tuple[int, ...]]


##


def _validate_target(offsets: ta.AbstractSet[int], target: int, *, source: int) -> None:
    if target not in offsets:
        msg = f'jump or exception target {target} from offset {source} is not an instruction offset'
        raise CfgError(msg)


def _compute_block_starts(fn: BcFunction) -> set[int]:
    offsets = frozenset(instr.offset for instr in fn.instructions)
    starts: set[int] = set()
    if fn.instructions:
        starts.add(fn.instructions[0].offset)

    for instr in fn.instructions:
        if instr.opname in RETURN_OPS:
            if instr.next_offset < fn.end_offset:
                starts.add(instr.next_offset)
        elif instr.opname in UNCONDITIONAL_JUMPS:
            target = instr.jump_target()
            _validate_target(offsets, target, source=instr.offset)
            starts.add(target)
            if instr.next_offset < fn.end_offset:
                starts.add(instr.next_offset)
        elif instr.opname in CONDITIONAL_JUMPS:
            target = instr.jump_target()
            _validate_target(offsets, target, source=instr.offset)
            starts.add(target)
            if instr.next_offset >= fn.end_offset:
                msg = f'conditional jump at offset {instr.offset} has no fallthrough instruction'
                raise CfgError(msg)
            starts.add(instr.next_offset)

    for entry in fn.exception_entries:
        for boundary in (entry.start, entry.target):
            _validate_target(offsets, boundary, source=entry.start)
            starts.add(boundary)
        if entry.end < fn.end_offset:
            _validate_target(offsets, entry.end, source=entry.start)
            starts.add(entry.end)
        elif entry.end != fn.end_offset:
            msg = f'exception entry ends outside code object: {entry}'
            raise CfgError(msg)

    return starts


def _normal_successors(instr: BcInstr, *, next_block_offset: int | None) -> tuple[int, ...]:
    if instr.opname in RETURN_OPS:
        return ()
    if instr.opname in UNCONDITIONAL_JUMPS:
        return (instr.jump_target(),)
    if instr.opname in CONDITIONAL_JUMPS:
        if next_block_offset is None:
            msg = f'conditional jump at offset {instr.offset} has no fallthrough block'
            raise CfgError(msg)
        return (instr.jump_target(), next_block_offset)
    if next_block_offset is None:
        return ()
    return (next_block_offset,)


def build_cfg(fn: BcFunction) -> BcCfg:
    if not fn.instructions:
        msg = 'cannot build CFG for empty bytecode'
        raise CfgError(msg)

    starts = _compute_block_starts(fn)
    starts_list = sorted(starts)
    instr_by_offset = fn.instrs_by_offset
    blocks: list[BcBlock] = []

    for idx, start in enumerate(starts_list):
        end = starts_list[idx + 1] if idx + 1 < len(starts_list) else fn.end_offset
        block_instrs = tuple(instr for instr in fn.instructions if start <= instr.offset < end)
        if not block_instrs:
            msg = f'empty block at offset {start}'
            raise CfgError(msg)
        if block_instrs[0].offset != start:
            msg = f'block start {start} does not align to an instruction'
            raise CfgError(msg)

        active = active_entries_at(fn.exception_entries, start)
        for instr in block_instrs:
            instr_active = active_entries_at(fn.exception_entries, instr.offset)
            if instr_active != active:
                msg = f'block {start} has mixed exception metadata at offset {instr.offset}'
                raise CfgError(msg)

        next_block_offset = starts_list[idx + 1] if idx + 1 < len(starts_list) else None
        normal_successors = _normal_successors(block_instrs[-1], next_block_offset=next_block_offset)
        exception_successors = tuple(dict.fromkeys(entry.target for entry in active))
        blocks.append(BcBlock(
            id=idx,
            name=f'b{idx}',
            start_offset=start,
            end_offset=end,
            instructions=block_instrs,
            normal_successors=normal_successors,
            exception_successors=exception_successors,
            exception_entries=active,
        ))

    block_by_offset = {block.start_offset: block for block in blocks}
    for block in blocks:
        for succ in block.successors:
            if succ not in block_by_offset:
                msg = f'block {block.name} has successor {succ} that is not a block start'
                raise CfgError(msg)
        for instr in block.instructions:
            if instr.offset not in instr_by_offset:
                msg = f'block {block.name} references unknown instruction offset {instr.offset}'
                raise CfgError(msg)

    preds: dict[int, list[int]] = {block.start_offset: [] for block in blocks}
    for block in blocks:
        for succ in block.successors:
            preds[succ].append(block.start_offset)

    return BcCfg(
        function=fn,
        blocks=tuple(blocks),
        start_block=blocks[0].start_offset,
        block_by_offset=block_by_offset,
        predecessors={offset: tuple(values) for offset, values in preds.items()},
    )
