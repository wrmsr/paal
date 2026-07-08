from ..amd64asm import Amd64Assembler


##


def test_amd64_asm_mov_imm_bytes() -> None:
    # reference bytes from the GNU assembler
    asm = Amd64Assembler()
    asm.mov_imm(asm.RAX, 0x1122334455667788)
    asm.mov_imm(asm.R12, 42)

    assert asm.finish() == bytes.fromhex(
        '48b88877665544332211'
        '49bc2a00000000000000',
    )


def test_amd64_asm_mov_reg_bytes() -> None:
    asm = Amd64Assembler()
    asm.mov_reg(asm.RDI, asm.RBX)
    asm.mov_reg(asm.RDI, asm.R12)
    asm.mov_reg(asm.R13, asm.RAX)

    assert asm.finish() == bytes.fromhex(
        '4889df'
        '4c89e7'
        '4989c5',
    )


def test_amd64_asm_rsp_slots_bytes() -> None:
    asm = Amd64Assembler()
    asm.str_rsp(asm.RAX, 8)
    asm.str_rsp(asm.R12, 0x100)
    asm.ldr_rsp(asm.RAX, 8)
    asm.ldr_rsp(asm.RSI, 0x100)

    assert asm.finish() == bytes.fromhex(
        '4889442408'
        '4c89a42400010000'
        '488b442408'
        '488bb42400010000',
    )


def test_amd64_asm_push_pop_call_ret_bytes() -> None:
    asm = Amd64Assembler()
    asm.push_reg(asm.RBX)
    asm.push_reg(asm.R12)
    asm.pop_reg(asm.R12)
    asm.pop_reg(asm.RBX)
    asm.call_reg(asm.RAX)
    asm.call_reg(asm.R12)
    asm.ret()

    assert asm.finish() == bytes.fromhex(
        '53'
        '4154'
        '415c'
        '5b'
        'ffd0'
        '41ffd4'
        'c3',
    )


def test_amd64_asm_cmp_test_bytes() -> None:
    asm = Amd64Assembler()
    asm.cmp_reg(asm.RDI, asm.RSI)
    asm.cmp_reg(asm.R12, asm.RSI)
    asm.test_reg(asm.RAX, asm.RAX)
    asm.test_reg_w(asm.RAX, asm.RAX)

    assert asm.finish() == bytes.fromhex(
        '4839f7'
        '4939f4'
        '4885c0'
        '85c0',
    )


def test_amd64_asm_rsp_arith_bytes() -> None:
    asm = Amd64Assembler()
    asm.sub_rsp_imm(40)
    asm.add_rsp_imm(40)

    assert asm.finish() == bytes.fromhex(
        '4881ec28000000'
        '4881c428000000',
    )


def test_amd64_asm_branch_label_bytes() -> None:
    asm = Amd64Assembler()
    asm.label('top')
    asm.j_eq('top')
    asm.j_ne('top')
    asm.jmp('top')
    asm.ret()

    assert asm.finish() == bytes.fromhex(
        '0f84faffffff'
        '0f85f4ffffff'
        'e9efffffff'
        'c3',
    )


def test_amd64_asm_forward_branch_bytes() -> None:
    asm = Amd64Assembler()
    asm.jmp('done')
    asm.mov_imm(asm.RAX, 1)
    asm.label('done')
    asm.ret()

    assert asm.finish() == bytes.fromhex(
        'e90a000000'
        '48b80100000000000000'
        'c3',
    )
