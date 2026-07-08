import typing as ta

from .. import _rt
from .._utils import check
from ..bytecode import AddPlan
from ..bytecode import CompilePlan
from ..bytecode import ConstReturnPlan
from ..bytecode import DirectPlan
from ..codeinfo import CodeInfo
from ..directlowering import DirectBackend
from ..directlowering import HelperArg
from ..directlowering import emit_direct
from ..lowering import CodeLowerer
from ..lowering import CompiledCode
from ..targets import Target
from .arm64asm import Arm64Assembler


##


def _emit_call(asm: Arm64Assembler, helper: int) -> None:
    asm.mov_imm(asm.X16, helper)
    asm.blr(asm.X16)


##


class Arm64DirectBackend(DirectBackend):
    """
    Register roles: x0 result / first C arg, x19 pinned tstate, x20 pinned frame, x21 scratch for values live across
    helper calls, x9 immediate-comparison temp. Operand-stack slots live at [sp + slot * 8].
    """

    def __init__(self) -> None:
        super().__init__()

        self._asm = Arm64Assembler()
        self._stack_area = 0

    def prologue(self, stack_slots: int) -> None:
        asm = self._asm

        # sub sp is a single unsigned imm12; more than 500 or so operand-stack slots will not appear in practice.
        area = (stack_slots * 8 + 15) & ~15
        check.arg(area <= 0xff0, lambda: f'operand stack area too large: {area}')
        self._stack_area = area

        asm.stp_pre(asm.X29, asm.X30, 31, -16)
        asm.stp_pre(asm.X19, asm.X20, 31, -16)
        asm.stp_pre(asm.X21, asm.X22, 31, -16)
        if area:
            asm.sub_imm(31, 31, area)
        asm.mov_reg(asm.X19, asm.X0)
        asm.mov_reg(asm.X20, asm.X1)

    def epilogue(self) -> None:
        asm = self._asm
        asm.label('epilogue')
        if self._stack_area:
            asm.add_imm(31, 31, self._stack_area)
        asm.ldp_post(asm.X21, asm.X22, 31, 16)
        asm.ldp_post(asm.X19, asm.X20, 31, 16)
        asm.ldp_post(asm.X29, asm.X30, 31, 16)
        asm.ret()

    def bind_label(self, name: str) -> None:
        self._asm.label(name)

    def jump(self, label: str) -> None:
        self._asm.b(label)

    def call_helper(self, addr: int, args: ta.Sequence[HelperArg]) -> None:
        asm = self._asm
        check.arg(len(args) <= 4)

        # No argument source reads an argument register, so any assignment order is safe.
        for i, arg in enumerate(args):
            if arg[0] == 'tstate':
                asm.mov_reg(i, asm.X19)
            elif arg[0] == 'frame':
                asm.mov_reg(i, asm.X20)
            elif arg[0] == 'imm':
                asm.mov_imm(i, arg[1])
            elif arg[0] == 'slot':
                asm.ldr_imm(i, 31, arg[1] * 8)
            else:
                raise RuntimeError(f'unknown helper arg: {arg!r}')

        _emit_call(asm, addr)

    def jump_if_result_null(self, label: str) -> None:
        self._asm.cbz(self._asm.X0, label)

    def jump_if_result_nonzero_int(self, label: str) -> None:
        self._asm.cbnz_w(self._asm.X0, label)

    def jump_if_result_equals_imm(self, imm: int, label: str) -> None:
        asm = self._asm
        asm.mov_imm(asm.X9, imm)
        asm.cmp_reg(asm.X0, asm.X9)
        asm.b_eq(label)

    def load_slot_to_result(self, slot: int) -> None:
        self._asm.ldr_imm(self._asm.X0, 31, slot * 8)

    def store_result_to_slot(self, slot: int) -> None:
        self._asm.str_imm(self._asm.X0, 31, slot * 8)

    def save_result_to_scratch(self) -> None:
        self._asm.mov_reg(self._asm.X21, self._asm.X0)

    def move_scratch_to_result(self) -> None:
        self._asm.mov_reg(self._asm.X0, self._asm.X21)

    def zero_result(self) -> None:
        self._asm.mov_imm(self._asm.X0, 0)

    def finish(self) -> bytes:
        return self._asm.finish()


class Arm64CodeLowerer(CodeLowerer):
    def __init__(self, *, target: Target) -> None:
        super().__init__()

        self._target = target

    def _compile_const_return(self, ci: CodeInfo, plan: ConstReturnPlan) -> CompiledCode:
        helpers = _rt.get_helper_addrs()

        asm = Arm64Assembler()
        asm.stp_pre(asm.X29, asm.X30, 31, -16)
        asm.mov_imm(asm.X2, plan.const_index)
        _emit_call(asm, helpers['load_const_newref'])
        asm.ldp_post(asm.X29, asm.X30, 31, 16)
        asm.ret()
        code = asm.finish()

        mem = _rt.CodeMemory(len(code))
        mem.write(0, code)
        mem.make_executable()

        metadata = {
            'kind': 'const_return',
            'const_index': plan.const_index,
            'const': ci.consts[plan.const_index],
        }
        return CompiledCode(mem, metadata)

    def _compile_add(self, ci: CodeInfo, plan: AddPlan) -> CompiledCode:
        helpers = _rt.get_helper_addrs()

        asm = Arm64Assembler()
        asm.stp_pre(asm.X29, asm.X30, 31, -16)
        asm.stp_pre(asm.X19, asm.X20, 31, -16)
        asm.stp_pre(asm.X21, asm.X22, 31, -16)
        asm.stp_pre(asm.X23, asm.X24, 31, -16)

        asm.mov_reg(asm.X19, asm.X0)
        asm.mov_reg(asm.X20, asm.X1)

        asm.mov_reg(asm.X0, asm.X19)
        asm.mov_reg(asm.X1, asm.X20)
        asm.mov_imm(asm.X2, plan.lhs_index)
        _emit_call(asm, helpers['load_fast_newref'])
        asm.cbz(asm.X0, 'return_null')
        asm.mov_reg(asm.X21, asm.X0)

        asm.mov_reg(asm.X0, asm.X19)
        asm.mov_reg(asm.X1, asm.X20)
        asm.mov_imm(asm.X2, plan.rhs_index)
        _emit_call(asm, helpers['load_fast_newref'])
        asm.cbz(asm.X0, 'load_rhs_failed')
        asm.mov_reg(asm.X22, asm.X0)

        asm.mov_reg(asm.X0, asm.X19)
        asm.mov_reg(asm.X1, asm.X21)
        asm.mov_reg(asm.X2, asm.X22)
        _emit_call(asm, helpers['binary_add'])
        asm.mov_reg(asm.X23, asm.X0)

        asm.mov_reg(asm.X0, asm.X21)
        _emit_call(asm, helpers['decref'])
        asm.mov_reg(asm.X0, asm.X22)
        _emit_call(asm, helpers['decref'])

        asm.mov_reg(asm.X0, asm.X23)
        asm.b('epilogue')

        asm.label('load_rhs_failed')
        asm.mov_reg(asm.X0, asm.X21)
        _emit_call(asm, helpers['decref'])
        asm.mov_imm(asm.X0, 0)
        asm.b('epilogue')

        asm.label('return_null')
        asm.mov_imm(asm.X0, 0)

        asm.label('epilogue')
        asm.ldp_post(asm.X23, asm.X24, 31, 16)
        asm.ldp_post(asm.X21, asm.X22, 31, 16)
        asm.ldp_post(asm.X19, asm.X20, 31, 16)
        asm.ldp_post(asm.X29, asm.X30, 31, 16)
        asm.ret()
        code = asm.finish()

        mem = _rt.CodeMemory(len(code))
        mem.write(0, code)
        mem.make_executable()

        metadata = {
            'kind': 'add',
            'lhs_index': plan.lhs_index,
            'rhs_index': plan.rhs_index,
            'qualname': ci.qualname,
        }
        return CompiledCode(mem, metadata)

    def _compile_direct(self, ci: CodeInfo, plan: DirectPlan) -> CompiledCode:
        code = emit_direct(ci, plan, Arm64DirectBackend(), _rt.get_helper_addrs())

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
        if isinstance(plan, ConstReturnPlan):
            return self._compile_const_return(ci, plan)
        if isinstance(plan, AddPlan):
            return self._compile_add(ci, plan)
        if isinstance(plan, DirectPlan):
            return self._compile_direct(ci, plan)

        raise TypeError(f'unsupported compile plan: {plan!r}')
