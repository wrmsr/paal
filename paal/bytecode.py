import abc
import dataclasses as dc
import dis
import inspect
import types
import typing as ta

from ._utils.abstract import Abstract
from .codeinfo import CodeInfo


##


@dc.dataclass(frozen=True)
class ConstReturnPlan:
    const_index: int


@dc.dataclass(frozen=True)
class AddPlan:
    lhs_index: int
    rhs_index: int


@dc.dataclass(frozen=True)
class DirectOp:
    offset: int
    opname: str
    arg: int | None
    jump_target: int | None
    entry_depth: int | None  # None marks unreachable ops, which lowering skips


@dc.dataclass(frozen=True)
class DirectPlan:
    ops: tuple[DirectOp, ...]
    max_depth: int
    jump_target_offsets: frozenset[int]


@dc.dataclass(frozen=True)
class PlanFailure:
    reason: str
    detail: str


CompilePlan: ta.TypeAlias = ConstReturnPlan | AddPlan | DirectPlan
PlanResult: ta.TypeAlias = CompilePlan | PlanFailure


##


def instructions(code: types.CodeType) -> list[dis.Instruction]:
    return [
        instr
        for instr in dis.get_instructions(code)
        if instr.opname != 'RESUME'
    ]


def match_const_return(instrs: ta.Sequence[dis.Instruction]) -> ConstReturnPlan | None:
    if len(instrs) != 2:
        return None
    if instrs[0].opname != 'LOAD_CONST':
        return None
    if instrs[1].opname != 'RETURN_VALUE':
        return None
    if not isinstance(instrs[0].arg, int):
        return None

    return ConstReturnPlan(instrs[0].arg)


def _load_fast_index(instr: dis.Instruction) -> int | None:
    if instr.opname not in {'LOAD_FAST', 'LOAD_FAST_BORROW'}:
        return None
    if not isinstance(instr.arg, int):
        return None

    return instr.arg


def match_add(instrs: ta.Sequence[dis.Instruction]) -> AddPlan | None:
    if len(instrs) == 3:
        if instrs[0].opname != 'LOAD_FAST_BORROW_LOAD_FAST_BORROW':
            return None
        if not isinstance(instrs[0].argval, tuple) or instrs[0].argval != ('a', 'b'):
            return None
        if instrs[1].opname != 'BINARY_OP' or instrs[1].argrepr != '+':
            return None
        if instrs[2].opname != 'RETURN_VALUE':
            return None

        return AddPlan(0, 1)

    if len(instrs) != 4:
        return None

    lhs_index = _load_fast_index(instrs[0])
    rhs_index = _load_fast_index(instrs[1])
    if lhs_index != 0 or rhs_index != 1:
        return None
    if instrs[2].opname != 'BINARY_OP' or instrs[2].argrepr != '+':
        return None
    if instrs[3].opname != 'RETURN_VALUE':
        return None

    return AddPlan(lhs_index, rhs_index)


##


# opcode.h NB_OPARG_LAST: the last valid BINARY_OP oparg (NB_SUBSCR). The runtime helper re-checks this.
_NB_OPARG_LAST = 26

# COMPARE_OP opargs encode the rich-comparison op in the top bits; Py_LT..Py_GE are 0..5.
_COMPARE_OP_LAST = 5

_UNSUPPORTED_CODE_FLAGS = (
    inspect.CO_GENERATOR |
    inspect.CO_COROUTINE |
    inspect.CO_ASYNC_GENERATOR
)

_DIRECT_NOOP_OPNAMES: ta.AbstractSet[str] = frozenset([
    'RESUME',
    'NOP',
    'NOT_TAKEN',
])

# opname -> (pops, pushes). Control-flow effects are handled separately.
_DIRECT_STACK_EFFECTS: ta.Mapping[str, tuple[int, int]] = {
    **dict.fromkeys(_DIRECT_NOOP_OPNAMES, (0, 0)),
    'LOAD_CONST': (0, 1),
    'LOAD_SMALL_INT': (0, 1),
    'LOAD_FAST': (0, 1),
    'LOAD_FAST_BORROW': (0, 1),
    'LOAD_FAST_LOAD_FAST': (0, 2),
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW': (0, 2),
    'STORE_FAST': (1, 0),
    'STORE_FAST_STORE_FAST': (2, 0),
    'STORE_FAST_LOAD_FAST': (1, 1),
    'POP_TOP': (1, 0),
    'BINARY_OP': (2, 1),
    'COMPARE_OP': (2, 1),
    'TO_BOOL': (1, 1),
    'POP_JUMP_IF_FALSE': (1, 0),
    'POP_JUMP_IF_TRUE': (1, 0),
    'POP_JUMP_IF_NONE': (1, 0),
    'POP_JUMP_IF_NOT_NONE': (1, 0),
    'JUMP_FORWARD': (0, 0),
    'JUMP_BACKWARD': (0, 0),
    'JUMP_BACKWARD_NO_INTERRUPT': (0, 0),
    'RETURN_VALUE': (1, 0),
}

_DIRECT_CONDITIONAL_JUMP_OPNAMES: ta.AbstractSet[str] = frozenset([
    'POP_JUMP_IF_FALSE',
    'POP_JUMP_IF_TRUE',
    'POP_JUMP_IF_NONE',
    'POP_JUMP_IF_NOT_NONE',
])

_DIRECT_UNCONDITIONAL_JUMP_OPNAMES: ta.AbstractSet[str] = frozenset([
    'JUMP_FORWARD',
    'JUMP_BACKWARD',
    'JUMP_BACKWARD_NO_INTERRUPT',
])

_DIRECT_PACKED_LOCAL_OPNAMES: ta.AbstractSet[str] = frozenset([
    'LOAD_FAST_LOAD_FAST',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
    'STORE_FAST_STORE_FAST',
    'STORE_FAST_LOAD_FAST',
])

_DIRECT_SINGLE_LOCAL_OPNAMES: ta.AbstractSet[str] = frozenset([
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'STORE_FAST',
])


def _check_direct_instruction(instr: dis.Instruction, ci: CodeInfo) -> PlanFailure | None:
    opname = instr.opname
    arg = instr.arg

    if opname in _DIRECT_SINGLE_LOCAL_OPNAMES:
        if not isinstance(arg, int) or not 0 <= arg < ci.nlocalsplus:
            return PlanFailure('invalid_local_index', f'{opname} local index {arg!r} is out of range')

    elif opname in _DIRECT_PACKED_LOCAL_OPNAMES:
        if not isinstance(arg, int) or not (0 <= arg >> 4 < ci.nlocalsplus and 0 <= arg & 15 < ci.nlocalsplus):
            return PlanFailure('invalid_local_index', f'{opname} packed local indexes {arg!r} are out of range')

    elif opname == 'LOAD_CONST':
        if not isinstance(arg, int) or not 0 <= arg < len(ci.consts):
            return PlanFailure('invalid_const_index', f'LOAD_CONST const index {arg!r} is out of range')

    elif opname == 'BINARY_OP':
        if not isinstance(arg, int) or not 0 <= arg <= _NB_OPARG_LAST:
            return PlanFailure('unsupported_binary_op', f'unsupported BINARY_OP oparg {arg!r}')

    elif opname == 'COMPARE_OP':
        if not isinstance(arg, int) or not 0 <= arg >> 5 <= _COMPARE_OP_LAST:
            return PlanFailure('unsupported_compare_op', f'unsupported COMPARE_OP oparg {arg!r}')

    return None


def plan_direct(ci: CodeInfo) -> DirectPlan | PlanFailure:
    if ci.flags & _UNSUPPORTED_CODE_FLAGS:
        return PlanFailure('unsupported_code_flags', f'unsupported code flags: {ci.flags:#x}')
    if ci.exceptiontable:
        return PlanFailure('unsupported_exception_table', 'code has a non-empty exception table')
    if ci.cellvars or ci.freevars:
        return PlanFailure('unsupported_cell_vars', 'code has cell or free variables')

    instrs = list(dis.get_instructions(ci.code))
    if not instrs:
        return PlanFailure('unsupported_empty_bytecode', 'bytecode has no instructions')

    index_by_offset = {instr.offset: i for i, instr in enumerate(instrs)}

    for instr in instrs:
        if instr.opname not in _DIRECT_STACK_EFFECTS:
            return PlanFailure(
                'unsupported_opcode',
                f'unsupported opcode {instr.opname} at offset {instr.offset}',
            )

        if (failure := _check_direct_instruction(instr, ci)) is not None:
            return failure

    # Simulate operand-stack depth over the CFG. Valid CPython bytecode has one consistent depth per instruction.
    entry_depths: dict[int, int] = {}
    worklist: list[tuple[int, int]] = [(0, 0)]
    jump_target_offsets: set[int] = set()

    while worklist:
        index, depth = worklist.pop()

        seen = entry_depths.get(index)
        if seen is not None:
            if seen != depth:
                return PlanFailure(
                    'inconsistent_stack_depth',
                    f'offset {instrs[index].offset} entered at depths {seen} and {depth}',
                )
            continue
        entry_depths[index] = depth

        instr = instrs[index]
        opname = instr.opname

        pops, pushes = _DIRECT_STACK_EFFECTS[opname]
        if depth - pops < 0:
            return PlanFailure('stack_underflow', f'{opname} at offset {instr.offset} underflows the stack')
        out_depth = depth - pops + pushes
        if out_depth > ci.stacksize:
            return PlanFailure(
                'stack_depth_exceeded',
                f'{opname} at offset {instr.offset} exceeds co_stacksize {ci.stacksize}',
            )

        if opname == 'RETURN_VALUE':
            if depth != 1:
                return PlanFailure(
                    'unsupported_return_depth',
                    f'RETURN_VALUE at offset {instr.offset} at stack depth {depth}, expected 1',
                )
            continue

        if opname in _DIRECT_CONDITIONAL_JUMP_OPNAMES or opname in _DIRECT_UNCONDITIONAL_JUMP_OPNAMES:
            target = instr.jump_target
            if target is None or target not in index_by_offset:
                return PlanFailure(
                    'invalid_jump_target',
                    f'{opname} at offset {instr.offset} has unresolvable target {target!r}',
                )
            jump_target_offsets.add(target)
            worklist.append((index_by_offset[target], out_depth))
            if opname in _DIRECT_UNCONDITIONAL_JUMP_OPNAMES:
                continue

        if index + 1 >= len(instrs):
            return PlanFailure('missing_terminator', f'{opname} at offset {instr.offset} falls off the end of code')
        worklist.append((index + 1, out_depth))

    ops = tuple(
        DirectOp(
            offset=instr.offset,
            opname=instr.opname,
            arg=instr.arg,
            jump_target=instr.jump_target,
            entry_depth=entry_depths.get(i),
        )
        for i, instr in enumerate(instrs)
    )

    max_depth = 0
    for i, d in entry_depths.items():
        pops, pushes = _DIRECT_STACK_EFFECTS[instrs[i].opname]
        max_depth = max(max_depth, d, d - pops + pushes)

    return DirectPlan(
        ops=ops,
        max_depth=max_depth,
        jump_target_offsets=frozenset(jump_target_offsets),
    )


##


def match_plan(code: types.CodeType) -> CompilePlan | None:
    result = plan_instructions(instructions(code))
    if isinstance(result, PlanFailure):
        return None

    return result


def plan_instructions(instrs: ta.Sequence[dis.Instruction]) -> PlanResult:
    if not instrs:
        return PlanFailure(
            'unsupported_empty_bytecode',
            'bytecode has no non-RESUME instructions',
        )

    const_return = match_const_return(instrs)
    if const_return is not None:
        return const_return

    add = match_add(instrs)
    if add is not None:
        return add

    if any(instr.opname == 'BINARY_OP' for instr in instrs):
        op = next(instr for instr in instrs if instr.opname == 'BINARY_OP')
        if op.argrepr != '+':
            return PlanFailure(
                'unsupported_binary_op',
                f'unsupported BINARY_OP {op.argrepr!r}',
            )

        return PlanFailure(
            'unsupported_loads',
            'binary add did not use supported local-load shape',
        )

    return PlanFailure(
        'unsupported_bytecode_shape',
        'bytecode did not match any supported strict plan',
    )


##


class BytecodePlanner(Abstract):
    @abc.abstractmethod
    def plan(self, ci: CodeInfo) -> PlanResult:
        raise NotImplementedError


class StrictBytecodePlanner(BytecodePlanner):
    """Tries the strict whole-function pattern plans first, then falls back to the direct-translation baseline."""

    def __init__(self) -> None:
        super().__init__()

    def plan(self, ci: CodeInfo) -> PlanResult:
        strict = plan_instructions(instructions(ci.code))
        if not isinstance(strict, PlanFailure):
            return strict

        direct = plan_direct(ci)
        if not isinstance(direct, PlanFailure):
            return direct

        # The direct planner examines every instruction, so its failure is the more precise diagnostic.
        return direct
