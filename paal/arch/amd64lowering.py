from pyasm.amd64.assembler import Amd64Assembler

from .. import _rt
from ..bytecode import AddPlan
from ..bytecode import CompilePlan
from ..bytecode import ConstReturnPlan
from ..codeinfo import CodeInfo
from ..lowering import CodeLowerer
from ..lowering import CompiledCode
from ..targets import Target


##
# The JIT entry is called as PyObject *(*)(PyThreadState *tstate, _PyInterpreterFrame *frame, void *code_state).
# Under the System V amd64 C ABI its arguments arrive in rdi/rsi/rdx and the PyObject * result leaves in rax. Live
# values that must survive a helper call are parked in callee-saved registers: rbx=tstate, r12=frame, r13=lhs,
# r14=rhs, r15=result. emit(...) takes operands in AT&T order (source first, destination last). Pushing the five
# callee-saved registers also keeps rsp 16-byte aligned at every call, as the ABI requires.


def _emit_call(asm: Amd64Assembler, helper: int) -> None:
    asm.emit('movabsq', helper, asm.RAX)
    asm.call(asm.RAX)


class Amd64CodeLowerer(CodeLowerer):
    def __init__(self, *, target: Target) -> None:
        super().__init__()

        self._target = target

    def _compile_const_return(self, ci: CodeInfo, plan: ConstReturnPlan) -> CompiledCode:
        helpers = _rt.get_helper_addrs()

        asm = Amd64Assembler()
        asm.push(asm.RBP)
        asm.emit('movl', plan.const_index, asm.EDX)
        _emit_call(asm, helpers['load_const_newref'])
        asm.pop(asm.RBP)
        asm.ret()
        code = asm.finish().data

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

        asm = Amd64Assembler()
        return_null = asm.label('return_null')
        load_rhs_failed = asm.label('load_rhs_failed')
        epilogue = asm.label('epilogue')

        asm.push(asm.RBX)
        asm.push(asm.R12)
        asm.push(asm.R13)
        asm.push(asm.R14)
        asm.push(asm.R15)

        asm.emit('movq', asm.RDI, asm.RBX)
        asm.emit('movq', asm.RSI, asm.R12)

        asm.emit('movq', asm.RBX, asm.RDI)
        asm.emit('movq', asm.R12, asm.RSI)
        asm.emit('movl', plan.lhs_index, asm.EDX)
        _emit_call(asm, helpers['load_fast_newref'])
        asm.emit('testq', asm.RAX, asm.RAX)
        asm.emit('jz', return_null)
        asm.emit('movq', asm.RAX, asm.R13)

        asm.emit('movq', asm.RBX, asm.RDI)
        asm.emit('movq', asm.R12, asm.RSI)
        asm.emit('movl', plan.rhs_index, asm.EDX)
        _emit_call(asm, helpers['load_fast_newref'])
        asm.emit('testq', asm.RAX, asm.RAX)
        asm.emit('jz', load_rhs_failed)
        asm.emit('movq', asm.RAX, asm.R14)

        asm.emit('movq', asm.RBX, asm.RDI)
        asm.emit('movq', asm.R13, asm.RSI)
        asm.emit('movq', asm.R14, asm.RDX)
        _emit_call(asm, helpers['binary_add'])
        asm.emit('movq', asm.RAX, asm.R15)

        asm.emit('movq', asm.R13, asm.RDI)
        _emit_call(asm, helpers['decref'])
        asm.emit('movq', asm.R14, asm.RDI)
        _emit_call(asm, helpers['decref'])

        asm.emit('movq', asm.R15, asm.RAX)
        asm.emit('jmp', epilogue)

        asm.bind(load_rhs_failed)
        asm.emit('movq', asm.R13, asm.RDI)
        _emit_call(asm, helpers['decref'])
        asm.emit('xorl', asm.EAX, asm.EAX)
        asm.emit('jmp', epilogue)

        asm.bind(return_null)
        asm.emit('xorl', asm.EAX, asm.EAX)

        asm.bind(epilogue)
        asm.pop(asm.R15)
        asm.pop(asm.R14)
        asm.pop(asm.R13)
        asm.pop(asm.R12)
        asm.pop(asm.RBX)
        asm.ret()
        code = asm.finish().data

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

    def lower(self, ci: CodeInfo, plan: CompilePlan) -> CompiledCode | None:
        if isinstance(plan, ConstReturnPlan):
            return self._compile_const_return(ci, plan)
        if isinstance(plan, AddPlan):
            return self._compile_add(ci, plan)

        raise TypeError(f'unsupported compile plan: {plan!r}')
