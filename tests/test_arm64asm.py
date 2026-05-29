from paal.arch.arm64asm import Arm64Assembler


##


def test_arm64_asm_return_42_bytes() -> None:
    asm = Arm64Assembler()
    asm.mov_imm(asm.X0, 42)
    asm.ret()

    assert asm.finish() == bytes.fromhex(
        '400580d2'
        'c0035fd6'
    )


def test_arm64_asm_mov_reg() -> None:
    asm = Arm64Assembler()
    asm.mov_reg(asm.X0, asm.X1)

    assert asm.finish() == bytes.fromhex('e00301aa')
