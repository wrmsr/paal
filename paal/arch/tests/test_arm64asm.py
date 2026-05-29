from ..arm64asm import Arm64Assembler


##


def test_arm64_asm_return_42_bytes() -> None:
    asm = Arm64Assembler()
    asm.mov_imm(asm.X0, 42)
    asm.ret()

    assert asm.finish() == bytes.fromhex(
        '400580d2'
        'c0035fd6',
    )


def test_arm64_asm_mov_reg() -> None:
    asm = Arm64Assembler()
    asm.mov_reg(asm.X0, asm.X1)

    assert asm.finish() == bytes.fromhex('e00301aa')


def test_arm64_asm_mov_imm_u64() -> None:
    asm = Arm64Assembler()
    asm.mov_imm(asm.X16, 0x1122334455667788)

    assert asm.finish() == bytes.fromhex(
        '10f18ed2'
        'd0acaaf2'
        '9068c6f2'
        '5024e2f2',
    )


def test_arm64_asm_call_prologue_bytes() -> None:
    asm = Arm64Assembler()
    asm.stp_pre(asm.X29, asm.X30, 31, -16)
    asm.blr(asm.X16)
    asm.ldp_post(asm.X29, asm.X30, 31, 16)

    assert asm.finish() == bytes.fromhex(
        'fd7bbfa9'
        '00023fd6'
        'fd7bc1a8',
    )


def test_arm64_asm_branch_label_bytes() -> None:
    asm = Arm64Assembler()
    asm.b('done')
    asm.mov_imm(asm.X0, 1)
    asm.label('done')
    asm.ret()

    assert asm.finish() == bytes.fromhex(
        '02000014'
        '200080d2'
        'c0035fd6',
    )


def test_arm64_asm_cbz_label_bytes() -> None:
    asm = Arm64Assembler()
    asm.cbz(asm.X0, 'done')
    asm.mov_imm(asm.X0, 1)
    asm.label('done')
    asm.ret()

    assert asm.finish() == bytes.fromhex(
        '400000b4'
        '200080d2'
        'c0035fd6',
    )
