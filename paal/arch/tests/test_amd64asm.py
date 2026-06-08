"""
Smoke test that the pyasm amd64 assembler (which paal's lowering now drives) encodes the instruction forms the lowerer
emits to the exact machine code paal expects. Operands are in AT&T order (source first, destination last).
"""
from pyasm.amd64.assembler import Amd64Assembler


##


def test_amd64_asm_mov_reg() -> None:
    asm = Amd64Assembler()
    asm.emit('movq', asm.RDI, asm.RBX)  # rbx = rdi

    assert asm.finish().data == bytes.fromhex('4889fb')


def test_amd64_asm_movabs_indirect_call() -> None:
    asm = Amd64Assembler()
    asm.emit('movabsq', 0x1122334455667788, asm.RAX)
    asm.call(asm.RAX)

    assert asm.finish().data == bytes.fromhex(
        '48b88877665544332211'
        'ffd0',
    )


def test_amd64_asm_callee_saved_frame() -> None:
    asm = Amd64Assembler()
    asm.push(asm.RBX)
    asm.push(asm.R12)
    asm.push(asm.R15)
    asm.pop(asm.R15)
    asm.pop(asm.R12)
    asm.pop(asm.RBX)
    asm.ret()

    assert asm.finish().data == bytes.fromhex('5341544157415f415c5bc3')


def test_amd64_asm_test_and_branch() -> None:
    asm = Amd64Assembler()
    done = asm.label('done')
    asm.emit('testq', asm.RAX, asm.RAX)
    asm.emit('jz', done)
    asm.emit('xorl', asm.EAX, asm.EAX)
    asm.bind(done)
    asm.ret()

    assert asm.finish().data == bytes.fromhex(
        '4885c0'  # test %rax,%rax
        '7402'    # jz done (rel8 over the xor)
        '31c0'    # xor %eax,%eax
        'c3',     # ret
    )
