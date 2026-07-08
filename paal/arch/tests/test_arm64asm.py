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


def test_arm64_asm_sp_arith_and_slots_bytes() -> None:
    # reference bytes from aarch64-linux-gnu-as
    asm = Arm64Assembler()
    asm.add_imm(31, 31, 48)
    asm.sub_imm(31, 31, 48)
    asm.str_imm(asm.X21, 31, 16)
    asm.ldr_imm(asm.X21, 31, 16)
    asm.str_imm(asm.X0, 31, 0)
    asm.ldr_imm(asm.X0, 31, 0)
    asm.cmp_reg(asm.X0, asm.X1)

    assert asm.finish() == bytes.fromhex(
        'ffc30091'
        'ffc300d1'
        'f50b00f9'
        'f50b40f9'
        'e00300f9'
        'e00340f9'
        '1f0001eb',
    )


def test_arm64_asm_conditional_branch_bytes() -> None:
    # reference bytes from aarch64-linux-gnu-as
    asm = Arm64Assembler()
    asm.cbnz(asm.X0, 'done')
    asm.cbz_w(asm.X0, 'done')
    asm.cbnz_w(asm.X0, 'done')
    asm.b_eq('done')
    asm.b_ne('done')
    asm.label('done')
    asm.ret()

    assert asm.finish() == bytes.fromhex(
        'a00000b5'
        '80000034'
        '60000035'
        '40000054'
        '21000054'
        'c0035fd6',
    )
