"""
The amd64 fluent assembler. `emit(...)` encodes one instruction into the buffer; branches to a fragment-local Label
participate in rel8/rel32 relaxation (the buffer's grow-only fixpoint), matching how real assemblers shrink jumps.
Symbolic and register/memory operands flow straight through the encoder. Register constants are reachable as attributes
(``asm.RAX``) via the Amd64Registers mixin.
"""
import struct
import typing as ta

from ...assembling import AssemblerBase
from ...buffers import LabelResolver
from ...buffers import RelaxableItem
from ...labels import Label
from .encoding import encode_amd64
from .operands import RIP
from .operands import Amd64Memory
from .operands import Amd64Operand
from .registers import Amd64Registers
from .specs import CONDITION_CODES


##


_PACK_B_I32 = struct.Struct('<Bi').pack
_PACK_BB_I32 = struct.Struct('<BBi').pack


# jmp and the conditional jumps (primary spellings and their aliases) may target a fragment-local label and relax
def _build_jcc_maps() -> tuple[ta.Mapping[str, int], ta.Mapping[str, int]]:
    rel8: dict[str, int] = {}
    rel32_b1: dict[str, int] = {}
    for tttn, primary, aliases in CONDITION_CODES:
        for suffix in (primary, *aliases):
            rel8[f'j{suffix}'] = 0x70 + tttn
            rel32_b1[f'j{suffix}'] = 0x80 + tttn
    return frozendict(rel8), frozendict(rel32_b1)


_JCC_REL8, _JCC_REL32_B1 = _build_jcc_maps()


@ta.final
class BranchRelax(RelaxableItem):
    """A jmp/jcc to a fragment-local label: starts rel8, grows to rel32 if the target is out of reach."""

    __slots__ = (
        '_target',
        '_is_jmp',
        '_short_op',
        '_long_op',
        '_long',
        '_size',
    )

    def __init__(self, mnemonic: str, target: Label) -> None:
        self._target = target
        is_jmp = mnemonic == 'jmp'
        self._is_jmp = is_jmp
        if is_jmp:
            self._short_op = 0xeb
            self._long_op = 0xe9
        else:
            self._short_op = _JCC_REL8[mnemonic]
            self._long_op = _JCC_REL32_B1[mnemonic]
        self._long = False
        self._size = 2  # the rel8 form's; the rel32 form's is 5 (jmp: e9 cd) or 6 (jcc: 0f 8x cd)

    def size(self) -> int:
        return self._size

    def is_fixed(self) -> bool:
        return self._long

    def relax(self, offset: int, resolve: LabelResolver) -> bool:
        if self._long:
            return False
        if -0x80 <= resolve(self._target) - (offset + 2) <= 0x7f:
            return False
        self._long = True
        self._size = 5 if self._is_jmp else 6
        return True

    def encode(self, offset: int, resolve: LabelResolver) -> bytes:
        delta = resolve(self._target) - (offset + self._size)
        if self._long:
            if self._is_jmp:
                return _PACK_B_I32(0xe9, delta)
            return _PACK_BB_I32(0x0f, self._long_op, delta)
        return bytes((self._short_op, delta & 0xff))


class Amd64Assembler(AssemblerBase, Amd64Registers):
    def emit(self, mnemonic: str, *operands: Amd64Operand, lock: bool = False) -> None:
        if len(operands) == 1 and isinstance(operands[0], Label) and (mnemonic == 'jmp' or mnemonic in _JCC_REL8):
            self.buffer.put_relaxable(BranchRelax(mnemonic, operands[0]))
            return
        for idx, op in enumerate(operands):
            if type(op) is Amd64Memory and op.base is RIP and isinstance(op.disp, Label):
                self._emit_rip_label(mnemonic, operands, idx, op.disp, lock=lock)
                return
        self.put_bytes(*encode_amd64(mnemonic, operands, lock=lock))

    def _emit_rip_label(
            self,
            mnemonic: str,
            operands: tuple[Amd64Operand, ...],
            idx: int,
            target: Label,
            *,
            lock: bool = False,
    ) -> None:
        zero_ops = (*operands[:idx], Amd64Memory(RIP, None, 1, 0), *operands[idx + 1:])
        size = len(encode_amd64(mnemonic, zero_ops, lock=lock)[0])

        def encoder(offset: int, resolve: LabelResolver) -> bytes:
            delta = resolve(target) - (offset + size)
            patched = (*operands[:idx], Amd64Memory(RIP, None, 1, delta), *operands[idx + 1:])
            return encode_amd64(mnemonic, patched, lock=lock)[0]

        self.buffer.put_patch(size, encoder)

    def lock(self, mnemonic: str, *operands: Amd64Operand) -> None:
        """Emit a lock-prefixed (atomic) read-modify-write instruction."""

        self.emit(mnemonic, *operands, lock=True)

    @staticmethod
    def _alignment_filler(size: int) -> bytes:
        return nop_fill(size)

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


def nop_fill(size: int) -> bytes:
    out = bytearray()
    while size > 0:
        n = min(size, 15)
        out += _NOPS[n]
        size -= n
    return bytes(out)
