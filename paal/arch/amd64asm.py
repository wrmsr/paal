import typing as ta

from .._utils import check
from .amd64 import Consts
from .amd64 import Reg


##


def _reg_index(r: Reg | int) -> int:
    if isinstance(r, Reg):
        return r.index

    check.arg(0 <= r <= 15, lambda: f'invalid amd64 register index: {r}')
    return r


def _check_i32(v: int) -> None:
    check.arg(-0x8000_0000 <= v <= 0x7fff_ffff, lambda: f'expected signed 32-bit immediate, got {v}')


##


class Amd64Assembler(Consts):
    """
    A deliberately tiny amd64 emitter for baseline generated code: 64-bit register moves, rsp-relative spill slots,
    indirect calls, compares, and rel32 branches. Branches always use rel32 forms; there is no relaxation.
    """

    COND_E: ta.Final = 0x4
    COND_NE: ta.Final = 0x5

    def __init__(self) -> None:
        super().__init__()

        self._buf = bytearray()
        self._labels: dict[str, int] = {}
        self._patches: list[tuple[int, str]] = []

    def _emit(self, *bs: int) -> None:
        self._buf.extend(bs)

    def label(self, name: str) -> None:
        check.arg(name not in self._labels, lambda: f'duplicate amd64 label: {name}')
        self._labels[name] = len(self._buf)

    def mov_imm(self, rd: Reg | int, value: int) -> None:
        rd_i = _reg_index(rd)
        check.arg(0 <= value <= 0xffff_ffff_ffff_ffff, lambda: f'expected unsigned 64-bit immediate, got {value}')

        self._emit(0x48 | (rd_i >> 3), 0xb8 | (rd_i & 7))
        self._buf.extend(value.to_bytes(8, 'little'))

    def mov_reg(self, rd: Reg | int, rn: Reg | int) -> None:
        rd_i = _reg_index(rd)
        rn_i = _reg_index(rn)
        self._emit(
            0x48 | ((rn_i >> 3) << 2) | (rd_i >> 3),
            0x89,
            0xc0 | ((rn_i & 7) << 3) | (rd_i & 7),
        )

    def _rsp_modrm(self, opcode: int, reg_i: int, disp: int) -> None:
        check.arg(0 <= disp <= 0x7fff_ffff, lambda: f'expected non-negative 31-bit rsp displacement, got {disp}')

        self._emit(0x48 | ((reg_i >> 3) << 2), opcode)
        if disp <= 0x7f:
            self._emit(0x44 | ((reg_i & 7) << 3), 0x24, disp)
        else:
            self._emit(0x84 | ((reg_i & 7) << 3), 0x24)
            self._buf.extend(disp.to_bytes(4, 'little'))

    def str_rsp(self, rt: Reg | int, disp: int) -> None:
        self._rsp_modrm(0x89, _reg_index(rt), disp)

    def ldr_rsp(self, rt: Reg | int, disp: int) -> None:
        self._rsp_modrm(0x8b, _reg_index(rt), disp)

    def push_reg(self, rn: Reg | int) -> None:
        rn_i = _reg_index(rn)
        if rn_i >= 8:
            self._emit(0x41)
        self._emit(0x50 | (rn_i & 7))

    def pop_reg(self, rn: Reg | int) -> None:
        rn_i = _reg_index(rn)
        if rn_i >= 8:
            self._emit(0x41)
        self._emit(0x58 | (rn_i & 7))

    def call_reg(self, rn: Reg | int) -> None:
        rn_i = _reg_index(rn)
        if rn_i >= 8:
            self._emit(0x41)
        self._emit(0xff, 0xd0 | (rn_i & 7))

    def ret(self) -> None:
        self._emit(0xc3)

    def cmp_reg(self, rn: Reg | int, rm: Reg | int) -> None:
        rn_i = _reg_index(rn)
        rm_i = _reg_index(rm)
        self._emit(
            0x48 | ((rm_i >> 3) << 2) | (rn_i >> 3),
            0x39,
            0xc0 | ((rm_i & 7) << 3) | (rn_i & 7),
        )

    def test_reg(self, rn: Reg | int, rm: Reg | int) -> None:
        rn_i = _reg_index(rn)
        rm_i = _reg_index(rm)
        self._emit(
            0x48 | ((rm_i >> 3) << 2) | (rn_i >> 3),
            0x85,
            0xc0 | ((rm_i & 7) << 3) | (rn_i & 7),
        )

    def test_reg_w(self, rn: Reg | int, rm: Reg | int) -> None:
        rn_i = _reg_index(rn)
        rm_i = _reg_index(rm)
        rex = 0x40 | ((rm_i >> 3) << 2) | (rn_i >> 3)
        if rex != 0x40:
            self._emit(rex)
        self._emit(0x85, 0xc0 | ((rm_i & 7) << 3) | (rn_i & 7))

    def sub_rsp_imm(self, imm: int) -> None:
        _check_i32(imm)
        self._emit(0x48, 0x81, 0xec)
        self._buf.extend((imm & 0xffff_ffff).to_bytes(4, 'little'))

    def add_rsp_imm(self, imm: int) -> None:
        _check_i32(imm)
        self._emit(0x48, 0x81, 0xc4)
        self._buf.extend((imm & 0xffff_ffff).to_bytes(4, 'little'))

    def jmp(self, label: str) -> None:
        offset = len(self._buf)
        self._emit(0xe9, 0, 0, 0, 0)
        self._patches.append((offset, label))

    def j_cond(self, cond: int, label: str) -> None:
        check.arg(0 <= cond <= 0xf, lambda: f'invalid amd64 condition code: {cond}')
        offset = len(self._buf)
        self._emit(0x0f, 0x80 | cond, 0, 0, 0, 0)
        self._patches.append((offset, label))

    def j_eq(self, label: str) -> None:
        self.j_cond(self.COND_E, label)

    def j_ne(self, label: str) -> None:
        self.j_cond(self.COND_NE, label)

    def finish(self) -> bytes:
        for offset, label in self._patches:
            check.arg(label in self._labels, lambda: f'undefined amd64 label: {label}')

            # rel32 is measured from the end of the instruction; the displacement is its last four bytes.
            instr_len = 5 if self._buf[offset] == 0xe9 else 6
            rel = self._labels[label] - (offset + instr_len)
            _check_i32(rel)
            self._buf[offset + instr_len - 4:offset + instr_len] = (rel & 0xffff_ffff).to_bytes(4, 'little')

        return bytes(self._buf)
