import abc
import dataclasses as dc
import dis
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
class PlanFailure:
    reason: str
    detail: str


CompilePlan: ta.TypeAlias = ConstReturnPlan | AddPlan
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
    def __init__(self) -> None:
        super().__init__()

    def plan(self, ci: CodeInfo) -> PlanResult:
        return plan_instructions(instructions(ci.code))
