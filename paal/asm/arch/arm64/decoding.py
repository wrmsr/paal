"""
arm64 instruction decoding: walk the same spec table backward. Specs are tried in decode order (alias priority, then
fixed-bit specificity), so preferred-disassembly aliases win exactly as in reference disassemblers. A 256-entry table
indexed by the instruction word's top byte narrows each lookup to the few specs sharing that opcode byte, and each
field decoder is pre-compiled (with 32-entry register tables) at import time. Anything matching no spec raises - asm
only decodes what it can positively identify.
"""
import struct
import typing as ta

from ...errors import DecodingError
from .fields import AddSubImmField
from .fields import Arm64OperandField
from .fields import BranchField
from .fields import ImmField
from .fields import MemPairField
from .fields import MemSImm9Field
from .fields import MemUImm12Field
from .fields import RegField
from .fields import VecElemField
from .fields import VecModImmField
from .fields import VecRegListField
from .fields import VecRShiftField
from .instructions import Arm64Instruction
from .operands import Arm64MemOffset
from .operands import Arm64Operand
from .operands import Arm64ShiftedImmediate
from .operands import Arm64VecElem
from .operands import Arm64VecRegList
from .registers import Arm64Register
from .registers import Arm64RegisterKind
from .registers import find_register
from .specs import ARM64_DECODE_ORDER
from .specs import Arm64InstructionSpec


##


_UNPACK_U32 = struct.Struct('<I').unpack_from
_GP_BASE_KINDS: ta.AbstractSet[Arm64RegisterKind] = frozenset([
    Arm64RegisterKind.X,
    Arm64RegisterKind.W,
])
_XSP_REGS: tuple[Arm64Register, ...] = (
    *(find_register(Arm64RegisterKind.X, i) for i in range(31)),
    find_register(Arm64RegisterKind.SP, 31),
)

_FieldDecoder: ta.TypeAlias = ta.Callable[[int], Arm64Operand]
_InstMaker: ta.TypeAlias = ta.Callable[[int], Arm64Instruction]
_DecodeEntry: ta.TypeAlias = tuple[int, int, ta.Callable[[int], bool] | None, _InstMaker]


def _compile_field_decoder(f: Arm64OperandField) -> _FieldDecoder:  # noqa: C901
    if type(f) is RegField:
        shift = f.shift

        if f.base in _GP_BASE_KINDS:
            if f.alt31 is not None:
                regs: tuple[Arm64Register, ...] = (
                    *(find_register(f.base, i) for i in range(31)),
                    find_register(f.alt31, 31),
                )
                if shift == 0:
                    def dec_reg0(word: int) -> Arm64Register:
                        return regs[word & 31]

                    return dec_reg0

                def dec_reg(word: int) -> Arm64Register:
                    return regs[(word >> shift) & 31]

                return dec_reg

            regs_opt: tuple[Arm64Register | None, ...] = (
                *(find_register(f.base, i) for i in range(31)),
                None,
            )

            def dec_reg_no31(word: int) -> Arm64Register:
                r = regs_opt[(word >> shift) & 31]
                if r is None:
                    raise DecodingError(f'register number 31 not allocated at bit {shift}')
                return r

            return dec_reg_no31

        fp_regs: tuple[Arm64Register, ...] = tuple(find_register(f.base, i) for i in range(32))
        if shift == 0:
            def dec_fp0(word: int) -> Arm64Register:
                return fp_regs[word & 31]

            return dec_fp0

        def dec_fp(word: int) -> Arm64Register:
            return fp_regs[(word >> shift) & 31]

        return dec_fp

    if type(f) is VecElemField:
        reg_shift = f.reg_shift
        lane_shift = f.lane_shift
        lane_bits = f.lane_bits
        lane_mask = (1 << lane_bits) - 1
        elems: tuple[Arm64VecElem, ...] = tuple(
            Arm64VecElem(r, f.elem, lane)
            for lane in range(1 << lane_bits)
            for r in range(32)
        )

        def dec_vecelem(word: int) -> Arm64VecElem:
            reg = (word >> reg_shift) & 31
            lane = (word >> lane_shift) & lane_mask
            return elems[(lane << 5) | reg]

        return dec_vecelem

    if type(f) is VecRegListField:
        shift = f.shift
        lists: tuple[Arm64VecRegList, ...] = tuple(Arm64VecRegList(r, f.count, f.kind) for r in range(32))

        def dec_veclist(word: int) -> Arm64VecRegList:
            return lists[(word >> shift) & 31]

        return dec_veclist

    if type(f) is MemUImm12Field:
        scale = f.scale
        if scale == 1:
            def dec_uimm12_1(word: int) -> Arm64MemOffset:
                return Arm64MemOffset(_XSP_REGS[(word >> 5) & 31], (word >> 10) & 0xfff)

            return dec_uimm12_1

        def dec_uimm12(word: int) -> Arm64MemOffset:
            return Arm64MemOffset(_XSP_REGS[(word >> 5) & 31], ((word >> 10) & 0xfff) * scale)

        return dec_uimm12

    if type(f) is MemPairField:
        scale = f.scale
        mode = f.mode

        def dec_pair(word: int) -> ta.Any:
            off = ((((word >> 15) & 0x7f) ^ 64) - 64) * scale
            return mode(_XSP_REGS[(word >> 5) & 31], off)

        return dec_pair

    if type(f) is MemSImm9Field:
        mode = f.mode

        def dec_simm9(word: int) -> ta.Any:
            off = (((word >> 12) & 0x1ff) ^ 256) - 256
            return mode(_XSP_REGS[(word >> 5) & 31], off)

        return dec_simm9

    if type(f) is BranchField:
        shift = f.shift
        mask = (1 << f.bits) - 1
        sign = 1 << (f.bits - 1)
        if shift == 0:
            def dec_br0(word: int) -> int:
                return (((word & mask) ^ sign) - sign) * 4

            return dec_br0

        def dec_br(word: int) -> int:
            return ((((word >> shift) & mask) ^ sign) - sign) * 4

        return dec_br

    if type(f) is AddSubImmField:
        def dec_addsub(word: int) -> int | Arm64ShiftedImmediate:
            imm = (word >> 10) & 0xfff
            if word & 0x400000:
                return Arm64ShiftedImmediate(imm, 12)
            return imm

        return dec_addsub

    if type(f) is ImmField:
        shift = f.shift
        mask = (1 << f.bits) - 1

        def dec_imm(word: int) -> int:
            return (word >> shift) & mask

        return dec_imm

    if type(f) is VecRShiftField:
        width = f.width
        mask = width - 1

        def dec_vec_rshift(word: int) -> int:
            return width - ((word >> 16) & mask)

        return dec_vec_rshift

    if type(f) is VecModImmField:
        shifts = f.shifts
        if shifts == 1:
            def dec_vec_modimm1(word: int) -> int:
                return (((word >> 16) & 0x7) << 5) | ((word >> 5) & 0x1f)

            return dec_vec_modimm1

        sh_mask = shifts - 1

        def dec_vec_modimm(word: int) -> int | Arm64ShiftedImmediate:
            imm8 = (((word >> 16) & 0x7) << 5) | ((word >> 5) & 0x1f)
            sh = (word >> 13) & sh_mask
            if sh == 0:
                return imm8
            return Arm64ShiftedImmediate(imm8, sh * 8)

        return dec_vec_modimm

    return f.decode


def _compile_spec_maker(spec: Arm64InstructionSpec) -> _InstMaker:
    mn = spec.mnemonic
    decs = tuple(_compile_field_decoder(f) for f in spec.operands)
    n = len(decs)

    if n == 0:
        inst0 = Arm64Instruction(mn, ())

        def make0(word: int) -> Arm64Instruction:
            return inst0

        return make0

    if n == 1:
        d0 = decs[0]

        def make1(word: int) -> Arm64Instruction:
            return Arm64Instruction(mn, (d0(word),))

        return make1

    if n == 2:
        d0, d1 = decs

        def make2(word: int) -> Arm64Instruction:
            return Arm64Instruction(mn, (d0(word), d1(word)))

        return make2

    if n == 3:
        d0, d1, d2 = decs

        def make3(word: int) -> Arm64Instruction:
            return Arm64Instruction(mn, (d0(word), d1(word), d2(word)))

        return make3

    if n == 4:
        d0, d1, d2, d3 = decs

        def make4(word: int) -> Arm64Instruction:
            return Arm64Instruction(mn, (d0(word), d1(word), d2(word), d3(word)))

        return make4

    def make_n(word: int) -> Arm64Instruction:
        return Arm64Instruction(mn, tuple(d(word) for d in decs))

    return make_n


def _build_decode_buckets() -> tuple[tuple[_DecodeEntry, ...], ...]:
    buckets: list[list[_DecodeEntry]] = [[] for _ in range(256)]
    for spec in ARM64_DECODE_ORDER:
        entry: _DecodeEntry = (spec.mask, spec.bits, spec.decode_when, _compile_spec_maker(spec))
        hi_mask = (spec.mask >> 24) & 0xff
        hi_bits = (spec.bits >> 24) & 0xff
        for b in range(256):
            if (b & hi_mask) == hi_bits:
                buckets[b].append(entry)
    return tuple(tuple(b) for b in buckets)


_DECODE_BUCKETS: tuple[tuple[_DecodeEntry, ...], ...] = _build_decode_buckets()


##


def decode_arm64_word(word: int) -> Arm64Instruction:
    if not (0 <= word <= 0xffffffff):
        raise ValueError(f'arm64 instruction word out of range: {word:#x}')

    for mask, bits, decode_when, make_inst in _DECODE_BUCKETS[word >> 24]:
        if (word & mask) == bits and (decode_when is None or decode_when(word)):
            return make_inst(word)

    raise DecodingError(f'unsupported arm64 instruction word: {word:#010x}')


def decode_arm64_instruction(data: bytes) -> Arm64Instruction:
    if len(data) != 4:
        raise DecodingError(f'arm64 instructions are exactly 4 bytes, got {len(data)}')
    return decode_arm64_word(_UNPACK_U32(data, 0)[0])
