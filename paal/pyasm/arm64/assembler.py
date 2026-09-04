"""
The arm64 fluent assembler. `emit(...)` encodes one instruction into the buffer; the named methods are thin conveniences
over it. Branch instructions targeting a fragment-local Label are fixed-width, so they are emitted as buffer patches
that resolve the 4-byte word once the label offset is known. The register constants are reachable as attributes
(``asm.X29``) via the Arm64Registers mixin.
"""
import typing as ta

from ..._utils import check
from ..assembling import AssemblerBase
from ..labels import Label
from .encoding import encode_arm64_instruction
from .immediates import match_movn
from .immediates import match_movz
from .instructions import Arm64Instruction
from .operands import Arm64Condition
from .operands import Arm64MemPostIndex
from .operands import Arm64MemPreIndex
from .operands import Arm64Operand
from .operands import Arm64ShiftedImmediate
from .registers import Arm64Register
from .registers import Arm64RegisterKind
from .registers import Arm64Registers


##


# the branch mnemonics whose final operand is the (label) target
_BRANCH_TARGET_LAST: ta.AbstractSet[str] = frozenset([
    'b', 'bl', 'cbz', 'cbnz', 'tbz', 'tbnz', *(f'b.{c.name.lower()}' for c in Arm64Condition),
])


class Arm64Assembler(AssemblerBase, Arm64Registers):
    def emit(self, mnemonic: str, *operands: Arm64Operand) -> None:
        # a branch to a fragment-local label is patched once the label resolves
        if mnemonic in _BRANCH_TARGET_LAST and operands and isinstance(operands[-1], Label):
            self._emit_label_branch(mnemonic, operands)
            return
        enc = encode_arm64_instruction(Arm64Instruction(mnemonic, operands))
        self.put_bytes(enc.data, enc.relocations)

    def _emit_label_branch(self, mnemonic: str, operands: tuple[Arm64Operand, ...]) -> None:
        target = check.isinstance(operands[-1], Label)
        head = operands[:-1]

        def encoder(offset: int, resolve: ta.Callable[[Label], int]) -> bytes:
            delta = resolve(target) - offset
            enc = encode_arm64_instruction(Arm64Instruction(mnemonic, (*head, delta)))
            return enc.data

        self.buffer.put_patch(4, encoder)

    def _alignment_filler(self, size: int) -> bytes:
        check.arg(size % 4 == 0, 'arm64 code alignment must be a multiple of 4')
        return b'\x1f\x20\x03\xd5' * (size // 4)  # nop

    # convenience: materialize an arbitrary value into a register (single instruction where possible)

    def mov_imm(self, rd: Arm64Register, value: int) -> None:
        check.arg(rd.kind in (Arm64RegisterKind.X, Arm64RegisterKind.W))
        width = 64 if rd.kind is Arm64RegisterKind.X else 32
        masked = value & ((1 << width) - 1)

        if match_movz(masked, width=width) is not None or match_movn(masked, width=width) is not None:
            self.emit('mov', rd, masked)
            return

        # movz the low chunk, then movk the remaining nonzero chunks
        self.emit('movz', rd, Arm64ShiftedImmediate(masked & 0xffff, 0))
        for shift in range(16, width, 16):
            chunk = (masked >> shift) & 0xffff
            if chunk:
                self.emit('movk', rd, Arm64ShiftedImmediate(chunk, shift))

    # a curated set of common named methods (everything else goes through emit)

    def ret(self, rn: Arm64Register | None = None) -> None:
        self.emit('ret') if rn is None else self.emit('ret', rn)

    def nop(self) -> None:
        self.emit('nop')

    def add(self, rd: Arm64Register, rn: Arm64Register, op: Arm64Operand) -> None:
        self.emit('add', rd, rn, op)

    def sub(self, rd: Arm64Register, rn: Arm64Register, op: Arm64Operand) -> None:
        self.emit('sub', rd, rn, op)

    def mov(self, rd: Arm64Register, src: Arm64Operand) -> None:
        if isinstance(src, int):
            self.mov_imm(rd, src)
        else:
            self.emit('mov', rd, src)

    def ldr(self, rt: Arm64Register, addr: Arm64Operand) -> None:
        self.emit('ldr', rt, addr)

    def str_(self, rt: Arm64Register, addr: Arm64Operand) -> None:
        self.emit('str', rt, addr)

    def stp(self, rt: Arm64Register, rt2: Arm64Register, addr: Arm64Operand) -> None:
        self.emit('stp', rt, rt2, addr)

    def ldp(self, rt: Arm64Register, rt2: Arm64Register, addr: Arm64Operand) -> None:
        self.emit('ldp', rt, rt2, addr)

    def bl(self, target: Arm64Operand) -> None:
        self.emit('bl', target)

    def blr(self, rn: Arm64Register) -> None:
        self.emit('blr', rn)

    def b(self, target: Arm64Operand) -> None:
        self.emit('b', target)

    def cbz(self, rt: Arm64Register, target: Arm64Operand) -> None:
        self.emit('cbz', rt, target)

    def cbnz(self, rt: Arm64Register, target: Arm64Operand) -> None:
        self.emit('cbnz', rt, target)

    @staticmethod
    def pre(base: Arm64Register, offset: int) -> Arm64MemPreIndex:
        return Arm64MemPreIndex(base, offset)

    @staticmethod
    def post(base: Arm64Register, offset: int) -> Arm64MemPostIndex:
        return Arm64MemPostIndex(base, offset)
