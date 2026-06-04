"""
The amd64 fluent assembler. `emit(...)` encodes one instruction into the buffer; branches to a fragment-local Label
participate in rel8/rel32 relaxation (the buffer's grow-only fixpoint), matching how real assemblers shrink jumps.
Symbolic and register/memory operands flow straight through the encoder. Register constants are reachable as attributes
(``asm.RAX``) via the Amd64Registers mixin.
"""
import typing as ta

from ..assembling import AssemblerBase
from ..bits import fits_sint
from ..bits import sign_extend
from ..buffers import LabelResolver
from ..buffers import RelaxableItem
from ..labels import Label
from .encoding import encode_amd64_instruction
from .instructions import Amd64Instruction
from .operands import Amd64Operand
from .registers import Amd64Registers
from .specs import CONDITION_CODES


##


# jmp and the conditional jumps (primary spellings and their aliases) may target a fragment-local label and relax
def _build_jcc_maps() -> tuple[dict[str, int], dict[str, tuple[int, int]]]:
    rel8: dict[str, int] = {}
    rel32: dict[str, tuple[int, int]] = {}
    for tttn, primary, aliases in CONDITION_CODES:
        for suffix in (primary, *aliases):
            rel8[f'j{suffix}'] = 0x70 + tttn
            rel32[f'j{suffix}'] = (0x0f, 0x80 + tttn)
    return rel8, rel32


_JCC_REL8, _JCC_REL32 = _build_jcc_maps()


class _BranchRelax(RelaxableItem):
    """A jmp/jcc to a fragment-local label: starts rel8, grows to rel32 if the target is out of reach."""

    def __init__(self, mnemonic: str, target: Label) -> None:
        super().__init__()

        self._mnemonic = mnemonic
        self._target = target
        self._is_jmp = mnemonic == 'jmp'
        self._long = False

    def _short_len(self) -> int:
        return 2

    def _long_len(self) -> int:
        return 5 if self._is_jmp else 6

    def size(self) -> int:
        return self._long_len() if self._long else self._short_len()

    def _delta(self, offset: int, resolve: LabelResolver, length: int) -> int:
        return resolve(self._target) - (offset + length)

    def relax(self, offset: int, resolve: LabelResolver) -> bool:
        if self._long:
            return False
        if not fits_sint(self._delta(offset, resolve, self._short_len()), 8):
            self._long = True
            return True
        return False

    def encode(self, offset: int, resolve: LabelResolver) -> bytes:
        delta = self._delta(offset, resolve, self.size())
        if self._long:
            if self._is_jmp:
                return bytes([0xe9]) + sign_extend(delta, 32).to_bytes(4, 'little', signed=True)
            op = _JCC_REL32[self._mnemonic]
            return bytes(op) + sign_extend(delta, 32).to_bytes(4, 'little', signed=True)
        if self._is_jmp:
            return bytes([0xeb, delta & 0xff])
        return bytes([_JCC_REL8[self._mnemonic], delta & 0xff])


class Amd64Assembler(AssemblerBase, Amd64Registers):
    def emit(self, mnemonic: str, *operands: Amd64Operand, lock: bool = False) -> None:
        if (mnemonic == 'jmp' or mnemonic in _JCC_REL8) and len(operands) == 1 and isinstance(operands[0], Label):
            self.buffer.put_relaxable(_BranchRelax(mnemonic, operands[0]))
            return
        enc = encode_amd64_instruction(Amd64Instruction(mnemonic, operands, lock=lock))
        self.put_bytes(enc.data, enc.relocations)

    def lock(self, mnemonic: str, *operands: Amd64Operand) -> None:
        """Emit a lock-prefixed (atomic) read-modify-write instruction."""

        self.emit(mnemonic, *operands, lock=True)

    def _alignment_filler(self, size: int) -> bytes:
        return _nop_fill(size)

    # a curated set of common named methods (everything else goes through emit)

    def ret(self) -> None:
        self.emit('ret')

    def leave(self) -> None:
        self.emit('leave')

    def nop(self) -> None:
        self.emit('nop')

    def push(self, op: Amd64Operand) -> None:
        self.emit('pushq', op)

    def pop(self, op: Amd64Operand) -> None:
        self.emit('popq', op)

    def call(self, target: Amd64Operand) -> None:
        self.emit('callq', target)

    def jmp(self, target: Amd64Operand) -> None:
        self.emit('jmp', target)


# the canonical multi-byte nop sequences, matching llvm's X86 backend (verified against llvm-mc): lengths 10..15
# prepend operand-size (0x66) and a CS (0x2e) prefix to the 9-byte nop. Pads longer than 15 emit 15-byte nops first.
_NOPS: ta.Sequence[bytes] = (
    b'',
    b'\x90',
    b'\x66\x90',
    b'\x0f\x1f\x00',
    b'\x0f\x1f\x40\x00',
    b'\x0f\x1f\x44\x00\x00',
    b'\x66\x0f\x1f\x44\x00\x00',
    b'\x0f\x1f\x80\x00\x00\x00\x00',
    b'\x0f\x1f\x84\x00\x00\x00\x00\x00',
    b'\x66\x0f\x1f\x84\x00\x00\x00\x00\x00',
    b'\x66\x2e\x0f\x1f\x84\x00\x00\x00\x00\x00',
    b'\x66\x66\x2e\x0f\x1f\x84\x00\x00\x00\x00\x00',
    b'\x66\x66\x66\x2e\x0f\x1f\x84\x00\x00\x00\x00\x00',
    b'\x66\x66\x66\x66\x2e\x0f\x1f\x84\x00\x00\x00\x00\x00',
    b'\x66\x66\x66\x66\x66\x2e\x0f\x1f\x84\x00\x00\x00\x00\x00',
    b'\x66\x66\x66\x66\x66\x66\x2e\x0f\x1f\x84\x00\x00\x00\x00\x00',
)


def _nop_fill(size: int) -> bytes:
    out = bytearray()
    while size > 0:
        n = min(size, 15)
        out += _NOPS[n]
        size -= n
    return bytes(out)
