import typing as ta

from .. import _rt
from .._utils import check
from ..bytecode import AddPlan
from ..bytecode import CompilePlan
from ..bytecode import ConstReturnPlan
from ..bytecode import DirectPlan
from ..bytecode import PlanFailure
from ..bytecode import plan_direct
from ..codeinfo import CodeInfo
from ..directlowering import DirectBackend
from ..directlowering import HelperArg
from ..directlowering import emit_direct
from ..lowering import CodeLowerer
from ..lowering import CompiledCode
from ..targets import Target
from .amd64asm import Amd64Assembler


##


class Amd64DirectBackend(DirectBackend):
    """
    Register roles: rax result, rbx pinned tstate, r13 pinned frame, r12 scratch for values live across helper calls,
    r10 immediate-comparison temp. Operand-stack slots live at [rsp + slot * 8]. Helper calls go through rax.
    """

    _ARG_REGS: ta.ClassVar[ta.Sequence[int]] = (
        Amd64Assembler.RDI.index,
        Amd64Assembler.RSI.index,
        Amd64Assembler.RDX.index,
        Amd64Assembler.RCX.index,
    )

    def __init__(self) -> None:
        super().__init__()

        self._asm = Amd64Assembler()
        self._stack_area = 0

    def prologue(self, stack_slots: int) -> None:
        asm = self._asm

        # On entry rsp % 16 == 8; four pushes keep that, so an area of 16n + 8 realigns rsp for helper calls.
        area = ((stack_slots * 8 + 15) & ~15) + 8
        self._stack_area = area

        asm.push_reg(asm.RBX)
        asm.push_reg(asm.R12)
        asm.push_reg(asm.R13)
        asm.push_reg(asm.R14)
        asm.sub_rsp_imm(area)
        asm.mov_reg(asm.RBX, asm.RDI)
        asm.mov_reg(asm.R13, asm.RSI)

    def epilogue(self) -> None:
        asm = self._asm
        asm.label('epilogue')
        asm.add_rsp_imm(self._stack_area)
        asm.pop_reg(asm.R14)
        asm.pop_reg(asm.R13)
        asm.pop_reg(asm.R12)
        asm.pop_reg(asm.RBX)
        asm.ret()

    def bind_label(self, name: str) -> None:
        self._asm.label(name)

    def jump(self, label: str) -> None:
        self._asm.jmp(label)

    def call_helper(self, addr: int, args: ta.Sequence[HelperArg]) -> None:
        asm = self._asm
        check.arg(len(args) <= len(self._ARG_REGS))

        # No argument source reads an argument register, so any assignment order is safe.
        for i, arg in enumerate(args):
            reg = self._ARG_REGS[i]
            if arg[0] == 'tstate':
                asm.mov_reg(reg, asm.RBX)
            elif arg[0] == 'frame':
                asm.mov_reg(reg, asm.R13)
            elif arg[0] == 'imm':
                asm.mov_imm(reg, arg[1])
            elif arg[0] == 'slot':
                asm.ldr_rsp(reg, arg[1] * 8)
            else:
                raise RuntimeError(f'unknown helper arg: {arg!r}')

        asm.mov_imm(asm.RAX, addr)
        asm.call_reg(asm.RAX)

    def jump_if_result_null(self, label: str) -> None:
        asm = self._asm
        asm.test_reg(asm.RAX, asm.RAX)
        asm.j_eq(label)

    def jump_if_result_nonzero_int(self, label: str) -> None:
        asm = self._asm
        asm.test_reg_w(asm.RAX, asm.RAX)
        asm.j_ne(label)

    def jump_if_result_equals_imm(self, imm: int, label: str) -> None:
        asm = self._asm
        asm.mov_imm(asm.R10, imm)
        asm.cmp_reg(asm.RAX, asm.R10)
        asm.j_eq(label)

    def load_slot_to_result(self, slot: int) -> None:
        self._asm.ldr_rsp(self._asm.RAX, slot * 8)

    def store_result_to_slot(self, slot: int) -> None:
        self._asm.str_rsp(self._asm.RAX, slot * 8)

    def save_result_to_scratch(self) -> None:
        self._asm.mov_reg(self._asm.R12, self._asm.RAX)

    def move_scratch_to_result(self) -> None:
        self._asm.mov_reg(self._asm.RAX, self._asm.R12)

    def zero_result(self) -> None:
        self._asm.mov_imm(self._asm.RAX, 0)

    def finish(self) -> bytes:
        return self._asm.finish()


##


class Amd64CodeLowerer(CodeLowerer):
    def __init__(self, *, target: Target) -> None:
        super().__init__()

        self._target = target

    def _compile_direct(self, ci: CodeInfo, plan: DirectPlan) -> CompiledCode:
        code = emit_direct(ci, plan, Amd64DirectBackend(), _rt.get_helper_addrs())

        mem = _rt.CodeMemory(len(code))
        mem.write(0, code)
        mem.make_executable()

        metadata = {
            'kind': 'direct',
            'num_ops': len(plan.ops),
            'max_depth': plan.max_depth,
            'qualname': ci.qualname,
        }
        return CompiledCode(mem, metadata)

    def lower(self, ci: CodeInfo, plan: CompilePlan) -> CompiledCode | None:
        if isinstance(plan, (ConstReturnPlan, AddPlan)):
            # amd64 has no specialized emitters for the strict plans; anything they match is directly plannable.
            direct = plan_direct(ci)
            if isinstance(direct, PlanFailure):
                return None
            plan = direct

        if isinstance(plan, DirectPlan):
            return self._compile_direct(ci, plan)

        raise TypeError(f'unsupported compile plan: {plan!r}')
