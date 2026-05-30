import typing as ta

from . import _rt
from .arch.arm64asm import Arm64Assembler
from .bytecode import AddPlan
from .bytecode import CompilePlan
from .bytecode import ConstReturnPlan
from .codeinfo import CodeInfo


CompiledCode: ta.TypeAlias = tuple[_rt.CodeMemory, ta.Mapping[str, ta.Any]]


##


def _emit_call(asm: Arm64Assembler, helper: int) -> None:
    asm.mov_imm(asm.X16, helper)
    asm.blr(asm.X16)


def _compile_const_return(ci: CodeInfo, plan: ConstReturnPlan) -> CompiledCode:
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
    return mem, metadata


def _compile_add(ci: CodeInfo, plan: AddPlan) -> CompiledCode:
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
    return mem, metadata


def compile_arm64(ci: CodeInfo, plan: CompilePlan) -> CompiledCode | None:
    info = _rt.get_build_info()
    if info['machine'] != 'arm64':
        return None

    if isinstance(plan, ConstReturnPlan):
        return _compile_const_return(ci, plan)
    if isinstance(plan, AddPlan):
        return _compile_add(ci, plan)

    raise TypeError(f'unsupported compile plan: {plan!r}')
