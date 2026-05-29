from .arm64 import Consts
from .arm64 import Reg


##


def _reg_index(r: Reg | int) -> int:
    if isinstance(r, Reg):
        return r.index

    if r < 0 or r > 30:
        raise ValueError(f'invalid arm64 register index: {r}')

    return r


def _base_reg_index(r: Reg | int) -> int:
    if isinstance(r, Reg):
        return r.index

    if r < 0 or r > 31:
        raise ValueError(f'invalid arm64 base register index: {r}')

    return r


def _check_u16(v: int) -> None:
    if v < 0 or v > 0xffff:
        raise ValueError(f'expected unsigned 16-bit immediate, got {v}')


def _scaled_signed_imm7(imm: int, *, scale: int) -> int:
    if imm % scale != 0:
        raise ValueError(f'immediate {imm} is not {scale}-byte aligned')

    scaled = imm // scale
    if scaled < -64 or scaled > 63:
        raise ValueError(f'expected signed 7-bit scaled immediate, got {scaled}')

    return scaled & 0x7f


##


class Arm64Assembler(Consts):
    def __init__(self) -> None:
        super().__init__()

        self._buf = bytearray()

    def emit_word(self, word: int) -> None:
        if word < 0 or word > 0xffffffff:
            raise ValueError(f'expected unsigned 32-bit instruction word, got {word}')

        self._buf.extend(word.to_bytes(4, 'little'))

    def movz(self, rd: Reg | int, imm16: int, *, shift: int = 0) -> None:
        rd_i = _reg_index(rd)
        _check_u16(imm16)
        if shift not in {0, 16, 32, 48}:
            raise ValueError(f'invalid movz shift: {shift}')

        hw = shift // 16
        self.emit_word(0xd2800000 | (hw << 21) | (imm16 << 5) | rd_i)

    def movk(self, rd: Reg | int, imm16: int, *, shift: int = 0) -> None:
        rd_i = _reg_index(rd)
        _check_u16(imm16)
        if shift not in {0, 16, 32, 48}:
            raise ValueError(f'invalid movk shift: {shift}')

        hw = shift // 16
        self.emit_word(0xf2800000 | (hw << 21) | (imm16 << 5) | rd_i)

    def mov_imm(self, rd: Reg | int, value: int) -> None:
        if value < 0 or value > 0xffff_ffff_ffff_ffff:
            raise ValueError(f'expected unsigned 64-bit immediate, got {value}')

        self.movz(rd, value & 0xffff)
        for shift in (16, 32, 48):
            imm16 = (value >> shift) & 0xffff
            if imm16:
                self.movk(rd, imm16, shift=shift)

    def mov_reg(self, rd: Reg | int, rn: Reg | int) -> None:
        rd_i = _reg_index(rd)
        rn_i = _reg_index(rn)
        self.emit_word(0xaa0003e0 | (rn_i << 16) | rd_i)

    def stp_pre(self, rt: Reg | int, rt2: Reg | int, rn: Reg | int, imm: int) -> None:
        rt_i = _reg_index(rt)
        rt2_i = _reg_index(rt2)
        rn_i = _base_reg_index(rn)
        imm7 = _scaled_signed_imm7(imm, scale=8)
        self.emit_word(0xa9800000 | (imm7 << 15) | (rt2_i << 10) | (rn_i << 5) | rt_i)

    def ldp_post(self, rt: Reg | int, rt2: Reg | int, rn: Reg | int, imm: int) -> None:
        rt_i = _reg_index(rt)
        rt2_i = _reg_index(rt2)
        rn_i = _base_reg_index(rn)
        imm7 = _scaled_signed_imm7(imm, scale=8)
        self.emit_word(0xa8c00000 | (imm7 << 15) | (rt2_i << 10) | (rn_i << 5) | rt_i)

    def blr(self, rn: Reg | int) -> None:
        rn_i = _reg_index(rn)
        self.emit_word(0xd63f0000 | (rn_i << 5))

    def ret(self, rn: Reg | int = 30) -> None:
        rn_i = _reg_index(rn)
        self.emit_word(0xd65f0000 | (rn_i << 5))

    def finish(self) -> bytes:
        return bytes(self._buf)
