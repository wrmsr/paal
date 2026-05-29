from .arm64 import Consts
from .arm64 import Reg


##


def _reg_index(r: Reg | int) -> int:
    if isinstance(r, Reg):
        return r.index

    if r < 0 or r > 30:
        raise ValueError(f'invalid arm64 register index: {r}')

    return r


def _check_u16(v: int) -> None:
    if v < 0 or v > 0xffff:
        raise ValueError(f'expected unsigned 16-bit immediate, got {v}')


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

    def mov_imm(self, rd: Reg | int, value: int) -> None:
        if value < 0 or value > 0xffff:
            raise ValueError(f'mov_imm currently supports only unsigned 16-bit values, got {value}')

        self.movz(rd, value)

    def mov_reg(self, rd: Reg | int, rn: Reg | int) -> None:
        rd_i = _reg_index(rd)
        rn_i = _reg_index(rn)
        self.emit_word(0xaa0003e0 | (rn_i << 16) | rd_i)

    def ret(self, rn: Reg | int = 30) -> None:
        rn_i = _reg_index(rn)
        self.emit_word(0xd65f0000 | (rn_i << 5))

    def finish(self) -> bytes:
        return bytes(self._buf)
