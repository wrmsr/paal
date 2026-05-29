from paal.arch import arm64
from paal.arch.arm64asm import Arm64Assembler


##


def test_arm64_asm_return_42_bytes() -> None:
    asm = Arm64Assembler()
    asm.mov_imm(arm64.X0, 42)
    asm.ret()

    assert asm.finish() == bytes.fromhex(
        '400580d2'
        'c0035fd6'
    )


def test_arm64_asm_mov_reg() -> None:
    asm = Arm64Assembler()
    asm.mov_reg(arm64.X0, arm64.X1)

    assert asm.finish() == bytes.fromhex('e00301aa')
