from ..arch.amd64.assembler import Amd64Assembler
from ..arch.arm64.assembler import Arm64Assembler
from ..arch.arm64.decoding import decode_arm64_instruction


def test_amd64_branch_relaxation_grows():
    a = Amd64Assembler()
    fwd = a.label()
    a.emit('jmp', fwd)
    a.put_bytes(b'\x90' * 200)
    a.bind(fwd)
    frag = a.finish()
    # rel8 cannot reach 200 bytes ahead, so the jmp grew to rel32 (e9 + 4 bytes)
    assert frag.data[0] == 0xe9
    assert int.from_bytes(frag.data[1:5], 'little') == 200


def test_amd64_branch_stays_short():
    a = Amd64Assembler()
    fwd = a.label()
    a.emit('je', fwd)
    a.put_bytes(b'\x90' * 4)
    a.bind(fwd)
    frag = a.finish()
    assert frag.data[:2] == b'\x74\x04'  # jz rel8 +4


def test_arm64_mov_imm_single_and_chain():
    a = Arm64Assembler()
    a.mov_imm(a.X0, 0x1234)                  # single instruction
    a.mov_imm(a.X1, 0x1234_5678_9abc_def0)   # one movz + three movk
    data = a.finish().data
    # 1 word for X0, 4 words for X1
    assert len(data) == 5 * 4
    # the tail of the chain is three movk (the rest may render as the mov alias)
    tail = [decode_arm64_instruction(data[i:i + 4]).mnemonic for i in (8, 12, 16)]
    assert tail == ['movk', 'movk', 'movk']


def test_arm64_label_branch_patch():
    a = Arm64Assembler()
    top = a.label()
    a.bind(top)
    a.emit('nop')
    a.emit('b', top)                      # branch back -8 bytes
    data = a.finish().data
    b = decode_arm64_instruction(data[4:8])
    assert b.mnemonic == 'b'
    assert b.operands[0] == -4


def test_arm64_consts_reachable_through_instance():
    a = Arm64Assembler()
    assert a.X29.name == 'x29'
    assert a.SP.name == 'sp'
