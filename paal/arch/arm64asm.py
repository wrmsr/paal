import typing as ta

from .._utils import check
from .arm64 import Consts
from .arm64 import Reg


##


def _reg_index(r: Reg | int) -> int:
    if isinstance(r, Reg):
        return r.index

    check.arg(0 <= r <= 30, lambda: f'invalid arm64 register index: {r}')
    return r


def _base_reg_index(r: Reg | int) -> int:
    if isinstance(r, Reg):
        return r.index

    check.arg(0 <= r <= 31, lambda: f'invalid arm64 base register index: {r}')
    return r


def _check_u16(v: int) -> None:
    check.arg(0 <= v <= 0xffff, lambda: f'expected unsigned 16-bit immediate, got {v}')


def _scaled_signed_imm7(imm: int, *, scale: int) -> int:
    check.arg(imm % scale == 0, lambda: f'immediate {imm} is not {scale}-byte aligned')

    scaled = imm // scale
    check.arg(-64 <= scaled <= 63, lambda: f'expected signed 7-bit scaled immediate, got {scaled}')

    return scaled & 0x7f


def _signed_branch_imm(offset: int, *, bits: int) -> int:
    check.arg(offset % 4 == 0, lambda: f'branch offset {offset} is not 4-byte aligned')

    imm = offset // 4
    lo = -(1 << (bits - 1))
    hi = (1 << (bits - 1)) - 1
    check.arg(lo <= imm <= hi, lambda: f'expected signed {bits}-bit branch immediate, got {imm}')

    return imm & ((1 << bits) - 1)


##


class Arm64Assembler(Consts):
    def __init__(self) -> None:
        super().__init__()

        self._buf = bytearray()
        self._labels: dict[str, int] = {}
        self._patches: list[tuple[int, str, str, int]] = []

    def emit_word(self, word: int) -> None:
        check.arg(0 <= word <= 0xffffffff, lambda: f'expected unsigned 32-bit instruction word, got {word}')
        self._buf.extend(word.to_bytes(4, 'little'))

    def _patch_word(self, offset: int, word: int) -> None:
        check.arg(0 <= word <= 0xffffffff, lambda: f'expected unsigned 32-bit instruction word, got {word}')
        self._buf[offset:offset + 4] = word.to_bytes(4, 'little')

    def label(self, name: str) -> None:
        check.arg(name not in self._labels, lambda: f'duplicate arm64 label: {name}')
        self._labels[name] = len(self._buf)

    def movz(self, rd: Reg | int, imm16: int, *, shift: int = 0) -> None:
        rd_i = _reg_index(rd)
        _check_u16(imm16)
        check.arg(shift in {0, 16, 32, 48}, lambda: f'invalid movz shift: {shift}')

        hw = shift // 16
        self.emit_word(0xd2800000 | (hw << 21) | (imm16 << 5) | rd_i)

    def movk(self, rd: Reg | int, imm16: int, *, shift: int = 0) -> None:
        rd_i = _reg_index(rd)
        _check_u16(imm16)
        check.arg(shift in {0, 16, 32, 48}, lambda: f'invalid movk shift: {shift}')

        hw = shift // 16
        self.emit_word(0xf2800000 | (hw << 21) | (imm16 << 5) | rd_i)

    def mov_imm(self, rd: Reg | int, value: int) -> None:
        check.arg(0 <= value <= 0xffff_ffff_ffff_ffff, lambda: f'expected unsigned 64-bit immediate, got {value}')

        self.movz(rd, value & 0xffff)
        for shift in (16, 32, 48):
            imm16 = (value >> shift) & 0xffff
            if imm16:
                self.movk(rd, imm16, shift=shift)

    def mov_reg(self, rd: Reg | int, rn: Reg | int) -> None:
        rd_i = _reg_index(rd)
        rn_i = _reg_index(rn)
        self.emit_word(0xaa0003e0 | (rn_i << 16) | rd_i)

    def add_imm(self, rd: Reg | int, rn: Reg | int, imm12: int) -> None:
        rd_i = _base_reg_index(rd)
        rn_i = _base_reg_index(rn)
        check.arg(0 <= imm12 <= 0xfff, lambda: f'expected unsigned 12-bit immediate, got {imm12}')
        self.emit_word(0x91000000 | (imm12 << 10) | (rn_i << 5) | rd_i)

    def sub_imm(self, rd: Reg | int, rn: Reg | int, imm12: int) -> None:
        rd_i = _base_reg_index(rd)
        rn_i = _base_reg_index(rn)
        check.arg(0 <= imm12 <= 0xfff, lambda: f'expected unsigned 12-bit immediate, got {imm12}')
        self.emit_word(0xd1000000 | (imm12 << 10) | (rn_i << 5) | rd_i)

    def _scaled_unsigned_imm12(self, imm: int, *, scale: int) -> int:
        check.arg(imm % scale == 0, lambda: f'immediate {imm} is not {scale}-byte aligned')

        scaled = imm // scale
        check.arg(0 <= scaled <= 0xfff, lambda: f'expected unsigned 12-bit scaled immediate, got {scaled}')

        return scaled

    def str_imm(self, rt: Reg | int, rn: Reg | int, imm: int) -> None:
        rt_i = _reg_index(rt)
        rn_i = _base_reg_index(rn)
        imm12 = self._scaled_unsigned_imm12(imm, scale=8)
        self.emit_word(0xf9000000 | (imm12 << 10) | (rn_i << 5) | rt_i)

    def ldr_imm(self, rt: Reg | int, rn: Reg | int, imm: int) -> None:
        rt_i = _reg_index(rt)
        rn_i = _base_reg_index(rn)
        imm12 = self._scaled_unsigned_imm12(imm, scale=8)
        self.emit_word(0xf9400000 | (imm12 << 10) | (rn_i << 5) | rt_i)

    def cmp_reg(self, rn: Reg | int, rm: Reg | int) -> None:
        rn_i = _reg_index(rn)
        rm_i = _reg_index(rm)
        self.emit_word(0xeb00001f | (rm_i << 16) | (rn_i << 5))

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

    def b(self, label: str) -> None:
        offset = len(self._buf)
        self.emit_word(0)
        self._patches.append((offset, 'b', label, 0))

    def cbz(self, rt: Reg | int, label: str) -> None:
        self._compare_branch(0xb4000000, rt, label)

    def cbnz(self, rt: Reg | int, label: str) -> None:
        self._compare_branch(0xb5000000, rt, label)

    def cbz_w(self, rt: Reg | int, label: str) -> None:
        self._compare_branch(0x34000000, rt, label)

    def cbnz_w(self, rt: Reg | int, label: str) -> None:
        self._compare_branch(0x35000000, rt, label)

    def _compare_branch(self, base: int, rt: Reg | int, label: str) -> None:
        rt_i = _reg_index(rt)
        offset = len(self._buf)
        self.emit_word(0)
        self._patches.append((offset, 'imm19_low5', label, base | rt_i))

    COND_EQ: ta.Final = 0
    COND_NE: ta.Final = 1

    def b_cond(self, cond: int, label: str) -> None:
        check.arg(0 <= cond <= 0xf, lambda: f'invalid arm64 condition code: {cond}')
        offset = len(self._buf)
        self.emit_word(0)
        self._patches.append((offset, 'imm19_low5', label, 0x54000000 | cond))

    def b_eq(self, label: str) -> None:
        self.b_cond(self.COND_EQ, label)

    def b_ne(self, label: str) -> None:
        self.b_cond(self.COND_NE, label)

    def ret(self, rn: Reg | int = 30) -> None:
        rn_i = _reg_index(rn)
        self.emit_word(0xd65f0000 | (rn_i << 5))

    def finish(self) -> bytes:
        for offset, kind, label, base in self._patches:
            check.arg(label in self._labels, lambda: f'undefined arm64 label: {label}')
            target = self._labels[label]
            branch_offset = target - offset

            if kind == 'b':
                imm26 = _signed_branch_imm(branch_offset, bits=26)
                self._patch_word(offset, 0x14000000 | imm26)
            elif kind == 'imm19_low5':
                imm19 = _signed_branch_imm(branch_offset, bits=19)
                self._patch_word(offset, base | (imm19 << 5))
            else:
                raise RuntimeError(f'unknown arm64 patch kind: {kind}')

        return bytes(self._buf)
