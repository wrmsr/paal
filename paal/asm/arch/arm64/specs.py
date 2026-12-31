"""
The arm64 instruction spec table - the single declarative source both the encoder and decoder walk.

Each spec is: canonical mnemonic, operand fields (which own their bits), a fixed-bit pattern, and an automatically
computed mask covering every bit no field owns. Encode picks the first spec whose mnemonic and operand values match;
decode picks the highest-priority spec whose fixed bits (and optional extra predicate) match the word. Aliases (cmp,
mov, lsl, cset, ...) are ordinary rows that pin extra bits and carry higher decode priority, mirroring ARM's
preferred-disassembly rules.

Every row is validated against llvm-mc by the sweep tests; nothing here is trusted by transcription alone.
"""
import typing as ta

from ....utils import check
from ....utils import dataclasses as dc
from .fields import AddSubImmField
from .fields import AdrField
from .fields import AdrpField
from .fields import Arm64OperandField
from .fields import BarrierField
from .fields import BitHighField
from .fields import BranchField
from .fields import BtiField
from .fields import CondField
from .fields import DupRegField
from .fields import ImmField
from .fields import LogicalImmField
from .fields import MemBaseField
from .fields import MemPairField
from .fields import MemRegField
from .fields import MemSImm9Field
from .fields import MemUImm12Field
from .fields import MovImmField
from .fields import MovWideAliasField
from .fields import RegField
from .fields import RegShiftField
from .fields import ShiftAmountField
from .fields import SysRegField
from .fields import VecElemField
from .fields import VecModImmField
from .fields import VecRegListField
from .fields import VecRShiftField
from .immediates import move_wide_preferred
from .lite.fields import Arm64RelocationKind
from .operands import Arm64Condition
from .operands import Arm64MemOffset
from .operands import Arm64MemPostIndex
from .operands import Arm64MemPreIndex
from .operands import Arm64VecElemKind
from .registers import Arm64RegisterKind


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Arm64InstructionSpec:
    mnemonic: str
    operands: tuple[Arm64OperandField, ...]
    bits: int
    mask: int
    priority: int = 0
    decode_when: ta.Callable[[int], bool] | None = None


def _spec(
        mnemonic: str,
        bits: int,
        *operands: Arm64OperandField,
        priority: int = 0,
        decode_when: ta.Callable[[int], bool] | None = None,
) -> Arm64InstructionSpec:
    field_bits = 0
    for f in operands:
        check.state(field_bits & f.bit_mask == 0, lambda: f'{mnemonic}: overlapping operand fields')  # noqa: B023
        field_bits |= f.bit_mask
    mask = 0xffffffff ^ field_bits
    check.state(bits & ~mask == 0, lambda: f'{mnemonic}: fixed bits overlap operand fields')
    return Arm64InstructionSpec(mnemonic, tuple(operands), bits, mask, priority, decode_when)


##
# field shorthands


def _x(shift: int) -> RegField:
    return RegField(shift, Arm64RegisterKind.X, Arm64RegisterKind.XZR)


def _w(shift: int) -> RegField:
    return RegField(shift, Arm64RegisterKind.W, Arm64RegisterKind.WZR)


def _xo(shift: int) -> RegField:  # x register only, 31 unallocated
    return RegField(shift, Arm64RegisterKind.X)


def _xsp(shift: int) -> RegField:
    return RegField(shift, Arm64RegisterKind.X, Arm64RegisterKind.SP)


def _wsp(shift: int) -> RegField:
    return RegField(shift, Arm64RegisterKind.W, Arm64RegisterKind.WSP)


def _vb(shift: int) -> RegField:
    return RegField(shift, Arm64RegisterKind.B)


def _vh(shift: int) -> RegField:
    return RegField(shift, Arm64RegisterKind.H)


def _vs(shift: int) -> RegField:
    return RegField(shift, Arm64RegisterKind.S)


def _vd(shift: int) -> RegField:
    return RegField(shift, Arm64RegisterKind.D)


def _vq(shift: int) -> RegField:
    return RegField(shift, Arm64RegisterKind.Q)


def _v8b(shift: int) -> RegField:
    return RegField(shift, Arm64RegisterKind.V8B)


def _v16b(shift: int) -> RegField:
    return RegField(shift, Arm64RegisterKind.V16B)


def _v4h(shift: int) -> RegField:
    return RegField(shift, Arm64RegisterKind.V4H)


def _v8h(shift: int) -> RegField:
    return RegField(shift, Arm64RegisterKind.V8H)


def _v2s(shift: int) -> RegField:
    return RegField(shift, Arm64RegisterKind.V2S)


def _v4s(shift: int) -> RegField:
    return RegField(shift, Arm64RegisterKind.V4S)


def _v2d(shift: int) -> RegField:
    return RegField(shift, Arm64RegisterKind.V2D)


def _veb(reg_shift: int) -> VecElemField:
    return VecElemField(reg_shift, 17, 4, Arm64VecElemKind.B)


def _veh(reg_shift: int) -> VecElemField:
    return VecElemField(reg_shift, 18, 3, Arm64VecElemKind.H)


def _ves(reg_shift: int) -> VecElemField:
    return VecElemField(reg_shift, 19, 2, Arm64VecElemKind.S)


def _ved(reg_shift: int) -> VecElemField:
    return VecElemField(reg_shift, 20, 1, Arm64VecElemKind.D)


def _vlist16b(shift: int, count: int) -> VecRegListField:
    return VecRegListField(shift, count, Arm64RegisterKind.V16B)


def _field(word: int, shift: int, bits: int) -> int:
    return (word >> shift) & ((1 << bits) - 1)


##


def _sp31(word: int) -> bool:
    return _field(word, 0, 5) == 31 or _field(word, 5, 5) == 31


def _movz_mov_ok(w: int) -> bool:
    return not (_field(w, 5, 16) == 0 and _field(w, 21, 2) != 0)


def _movn_mov_ok_64(w: int) -> bool:
    return _movz_mov_ok(w)


def _movn_mov_ok_32(w: int) -> bool:
    return _movz_mov_ok(w) and _field(w, 5, 16) != 0xffff


def _add_data_proc(put: ta.Callable[[Arm64InstructionSpec], None]) -> None:
    # add/sub shifted-register (shift fixed at lsl #0; that is all we ever emit)
    put(_spec('add', 0x8b000000, _x(0), _x(5), _x(16)))
    put(_spec('add', 0x0b000000, _w(0), _w(5), _w(16)))
    put(_spec('sub', 0xcb000000, _x(0), _x(5), _x(16)))
    put(_spec('sub', 0x4b000000, _w(0), _w(5), _w(16)))

    # add/sub extended-register, uxtx #0 form - the sp-capable spelling; decodes only when sp is involved
    put(_spec('add', 0x8b206000, _xsp(0), _xsp(5), _x(16), decode_when=_sp31))
    put(_spec('sub', 0xcb206000, _xsp(0), _xsp(5), _x(16), decode_when=_sp31))

    put(_spec('neg', 0xcb0003e0, _x(0), _x(16), priority=10))
    put(_spec('neg', 0x4b0003e0, _w(0), _w(16), priority=10))

    # cmp/cmn are subs/adds with Rd pinned to zr
    put(_spec('cmp', 0xeb00001f, _x(5), _x(16), priority=10))
    put(_spec('cmp', 0x6b00001f, _w(5), _w(16), priority=10))
    put(_spec('cmp', 0xeb00001f, _x(5), _x(16), RegShiftField(64), priority=10))
    put(_spec('cmp', 0x6b00001f, _w(5), _w(16), RegShiftField(32), priority=10))
    put(_spec('cmn', 0xab00001f, _x(5), _x(16), priority=10))
    put(_spec('cmn', 0x2b00001f, _w(5), _w(16), priority=10))

    # data processing - immediate
    put(_spec('add', 0x91000000, _xsp(0), _xsp(5), AddSubImmField()))
    put(_spec('add', 0x11000000, _wsp(0), _wsp(5), AddSubImmField()))
    put(_spec('sub', 0xd1000000, _xsp(0), _xsp(5), AddSubImmField()))
    put(_spec('sub', 0x51000000, _wsp(0), _wsp(5), AddSubImmField()))
    put(_spec('adds', 0xb1000000, _x(0), _xsp(5), AddSubImmField()))
    put(_spec('adds', 0x31000000, _w(0), _wsp(5), AddSubImmField()))
    put(_spec('subs', 0xf1000000, _x(0), _xsp(5), AddSubImmField()))
    put(_spec('subs', 0x71000000, _w(0), _wsp(5), AddSubImmField()))

    put(_spec('cmp', 0xf100001f, _xsp(5), AddSubImmField(), priority=10))
    put(_spec('cmp', 0x7100001f, _wsp(5), AddSubImmField(), priority=10))
    put(_spec('cmn', 0xb100001f, _xsp(5), AddSubImmField(), priority=10))
    put(_spec('cmn', 0x3100001f, _wsp(5), AddSubImmField(), priority=10))

    # logical - register (shift fixed at lsl #0)
    put(_spec('and', 0x8a000000, _x(0), _x(5), _x(16)))
    put(_spec('and', 0x0a000000, _w(0), _w(5), _w(16)))
    put(_spec('orr', 0xaa000000, _x(0), _x(5), _x(16)))
    put(_spec('orr', 0x2a000000, _w(0), _w(5), _w(16)))
    put(_spec('eor', 0xca000000, _x(0), _x(5), _x(16)))
    put(_spec('eor', 0x4a000000, _w(0), _w(5), _w(16)))
    put(_spec('mvn', 0xaa2003e0, _x(0), _x(16), priority=10))
    put(_spec('mvn', 0x2a2003e0, _w(0), _w(16), priority=10))
    put(_spec('tst', 0xea00001f, _x(5), _x(16), priority=10))
    put(_spec('tst', 0x6a00001f, _w(5), _w(16), priority=10))

    # mov register is orr with zr source; the sp-capable spelling (add #0) comes after so plain x-x pairs
    # encode as orr - encode form selection is table order
    put(_spec('mov', 0xaa0003e0, _x(0), _x(16), priority=10))
    put(_spec('mov', 0x2a0003e0, _w(0), _w(16), priority=10))
    put(_spec('mov', 0x91000000, _xsp(0), _xsp(5), priority=11, decode_when=lambda w: (
        _field(w, 10, 14) == 0 and _sp31(w)
    )))

    # logical - immediate
    put(_spec('and', 0x92000000, _xsp(0), _x(5), LogicalImmField(64)))
    put(_spec('and', 0x12000000, _wsp(0), _w(5), LogicalImmField(32)))
    put(_spec('orr', 0xb2000000, _xsp(0), _x(5), LogicalImmField(64)))
    put(_spec('orr', 0x32000000, _wsp(0), _w(5), LogicalImmField(32)))
    put(_spec('eor', 0xd2000000, _xsp(0), _x(5), LogicalImmField(64)))
    put(_spec('eor', 0x52000000, _wsp(0), _w(5), LogicalImmField(32)))
    put(_spec('tst', 0xf200001f, _x(5), LogicalImmField(64), priority=10))
    put(_spec('tst', 0x7200001f, _w(5), LogicalImmField(32), priority=10))


def _add_moves_shifts_and_mul(put: ta.Callable[[Arm64InstructionSpec], None]) -> None:
    # wide moves and the mov-immediate aliases
    put(_spec(
        'mov',
        0xd2800000,
        _x(0),
        MovWideAliasField(64, negated=False),
        priority=10,
        decode_when=_movz_mov_ok,
    ))
    put(_spec(
        'mov',
        0x52800000,
        _w(0),
        MovWideAliasField(32, negated=False),
        priority=10,
        decode_when=_movz_mov_ok,
    ))
    put(_spec(
        'mov',
        0x92800000,
        _x(0),
        MovWideAliasField(64, negated=True),
        priority=10,
        decode_when=_movn_mov_ok_64,
    ))
    put(_spec(
        'mov',
        0x12800000,
        _w(0),
        MovWideAliasField(32, negated=True),
        priority=10,
        decode_when=_movn_mov_ok_32,
    ))
    put(_spec(
        'mov',
        0xb20003e0,
        _xsp(0),
        LogicalImmField(64),
        priority=9,
        decode_when=lambda w: (not move_wide_preferred(_field(w, 10, 13), width=64)),
    ))
    put(_spec(
        'mov',
        0x320003e0,
        _wsp(0),
        LogicalImmField(32),
        priority=9,
        decode_when=lambda w: (not move_wide_preferred(_field(w, 10, 12), width=32)),
    ))

    put(_spec('movz', 0xd2800000, _x(0), MovImmField(64)))
    put(_spec('movz', 0x52800000, _w(0), MovImmField(32)))
    put(_spec('movn', 0x92800000, _x(0), MovImmField(64)))
    put(_spec('movn', 0x12800000, _w(0), MovImmField(32)))
    put(_spec('movk', 0xf2800000, _x(0), MovImmField(64)))
    put(_spec('movk', 0x72800000, _w(0), MovImmField(32)))

    # shifts - register forms (lslv/lsrv/asrv/rorv, printed by their aliases)
    put(_spec('lsl', 0x9ac02000, _x(0), _x(5), _x(16)))
    put(_spec('lsl', 0x1ac02000, _w(0), _w(5), _w(16)))
    put(_spec('lsr', 0x9ac02400, _x(0), _x(5), _x(16)))
    put(_spec('lsr', 0x1ac02400, _w(0), _w(5), _w(16)))
    put(_spec('asr', 0x9ac02800, _x(0), _x(5), _x(16)))
    put(_spec('asr', 0x1ac02800, _w(0), _w(5), _w(16)))
    put(_spec('ror', 0x9ac02c00, _x(0), _x(5), _x(16)))
    put(_spec('ror', 0x1ac02c00, _w(0), _w(5), _w(16)))

    # extract / rotate-right immediate (`ror Rd, Rn, #s` is the preferred alias of `extr Rd, Rn, Rn, #s`)
    put(_spec('extr', 0x93c00000, _x(0), _x(5), _x(16), ImmField(10, 6)))
    put(_spec(
        'extr',
        0x13800000,
        _w(0),
        _w(5),
        _w(16),
        ImmField(10, 6, limit=32),
        decode_when=lambda w: (_field(w, 10, 6) < 32),
    ))
    put(_spec(
        'ror',
        0x93c00000,
        _x(0),
        DupRegField(5, 16, Arm64RegisterKind.X, Arm64RegisterKind.XZR),
        ImmField(10, 6),
        priority=10,
        decode_when=lambda w: (_field(w, 5, 5) == _field(w, 16, 5)),
    ))
    put(_spec(
        'ror',
        0x13800000,
        _w(0),
        DupRegField(5, 16, Arm64RegisterKind.W, Arm64RegisterKind.WZR),
        ImmField(10, 6, limit=32),
        priority=10,
        decode_when=lambda w: (_field(w, 10, 6) < 32 and _field(w, 5, 5) == _field(w, 16, 5)),
    ))

    # shifts - immediate forms (ubfm/sbfm aliases)
    put(_spec(
        'lsl',
        0xd3400000,
        _x(0),
        _x(5),
        ShiftAmountField(64),
        priority=10,
        decode_when=lambda w: (_field(w, 16, 6) == _field(w, 10, 6) + 1),
    ))
    put(_spec(
        'lsl',
        0x53000000,
        _w(0),
        _w(5),
        ShiftAmountField(32),
        priority=10,
        decode_when=lambda w: (
            _field(w, 16, 6) < 32 and
            _field(w, 10, 6) < 32 and
            _field(w, 16, 6) == _field(w, 10, 6) + 1
        ),
    ))
    put(_spec('lsr', 0xd340fc00, _x(0), _x(5), ImmField(16, 6), priority=10))
    put(_spec(
        'lsr',
        0x53007c00,
        _w(0),
        _w(5),
        ImmField(16, 6, limit=32),
        priority=10,
        decode_when=lambda w: (_field(w, 16, 6) < 32),
    ))
    put(_spec(
        'asr',
        0x9340fc00,
        _x(0),
        _x(5),
        ImmField(16, 6),
        priority=10,
    ))
    put(_spec(
        'asr',
        0x13007c00,
        _w(0),
        _w(5),
        ImmField(16, 6, limit=32),
        priority=10,
        decode_when=lambda w: (_field(w, 16, 6) < 32),
    ))

    # extensions (sbfm/ubfm aliases with pinned immr/imms)
    put(_spec('sxtb', 0x93401c00, _x(0), _w(5), priority=10))
    put(_spec('sxtb', 0x13001c00, _w(0), _w(5), priority=10))
    put(_spec('sxth', 0x93403c00, _x(0), _w(5), priority=10))
    put(_spec('sxth', 0x13003c00, _w(0), _w(5), priority=10))
    put(_spec('sxtw', 0x93407c00, _x(0), _w(5), priority=10))
    put(_spec('uxtb', 0x53001c00, _w(0), _w(5), priority=10))
    put(_spec('uxth', 0x53003c00, _w(0), _w(5), priority=10))

    # bit manipulation (1-source data processing)
    put(_spec('rbit', 0xdac00000, _x(0), _x(5)))
    put(_spec('rbit', 0x5ac00000, _w(0), _w(5)))
    put(_spec('rev16', 0xdac00400, _x(0), _x(5)))
    put(_spec('rev16', 0x5ac00400, _w(0), _w(5)))
    put(_spec('rev', 0xdac00c00, _x(0), _x(5)))
    put(_spec('rev', 0x5ac00800, _w(0), _w(5)))
    put(_spec('clz', 0xdac01000, _x(0), _x(5)))
    put(_spec('clz', 0x5ac01000, _w(0), _w(5)))

    # multiply / divide
    put(_spec('madd', 0x9b000000, _x(0), _x(5), _x(16), _x(10)))
    put(_spec('madd', 0x1b000000, _w(0), _w(5), _w(16), _w(10)))
    put(_spec('msub', 0x9b008000, _x(0), _x(5), _x(16), _x(10)))
    put(_spec('msub', 0x1b008000, _w(0), _w(5), _w(16), _w(10)))
    put(_spec('mul', 0x9b007c00, _x(0), _x(5), _x(16), priority=10))
    put(_spec('mul', 0x1b007c00, _w(0), _w(5), _w(16), priority=10))
    put(_spec('sdiv', 0x9ac00c00, _x(0), _x(5), _x(16)))
    put(_spec('sdiv', 0x1ac00c00, _w(0), _w(5), _w(16)))
    put(_spec('udiv', 0x9ac00800, _x(0), _x(5), _x(16)))
    put(_spec('udiv', 0x1ac00800, _w(0), _w(5), _w(16)))


def _add_branches_and_pcrel(put: ta.Callable[[Arm64InstructionSpec], None]) -> None:
    # conditional select
    put(_spec('csel', 0x9a800000, _x(0), _x(5), _x(16), CondField(12)))
    put(_spec('csel', 0x1a800000, _w(0), _w(5), _w(16), CondField(12)))
    put(_spec(
        'cset',
        0x9a9f07e0,
        _x(0),
        CondField(12, invert=True),
        priority=10,
        decode_when=lambda w: (_field(w, 12, 4) < 14),
    ))
    put(_spec(
        'cset',
        0x1a9f07e0,
        _w(0),
        CondField(12, invert=True),
        priority=10,
        decode_when=lambda w: (_field(w, 12, 4) < 14),
    ))

    # branches
    put(_spec('b', 0x14000000, BranchField(26, Arm64RelocationKind.JUMP26)))
    put(_spec('bl', 0x94000000, BranchField(26, Arm64RelocationKind.CALL26)))
    for c in Arm64Condition:
        put(_spec(f'b.{c.name.lower()}', 0x54000000 | c.value, BranchField(19)))
    put(_spec('cbz', 0xb4000000, _x(0), BranchField(19)))
    put(_spec('cbz', 0x34000000, _w(0), BranchField(19)))
    put(_spec('cbnz', 0xb5000000, _x(0), BranchField(19)))
    put(_spec('cbnz', 0x35000000, _w(0), BranchField(19)))
    put(_spec('tbz', 0x36000000, _w(0), ImmField(19, 5), BranchField(14), priority=10))
    put(_spec('tbz', 0x36000000, _x(0), ImmField(19, 5), BranchField(14), decode_when=lambda _: False))
    put(_spec('tbz', 0xb6000000, _x(0), BitHighField(), BranchField(14)))
    put(_spec('tbnz', 0x37000000, _w(0), ImmField(19, 5), BranchField(14), priority=10))
    put(_spec('tbnz', 0x37000000, _x(0), ImmField(19, 5), BranchField(14), decode_when=lambda _: False))
    put(_spec('tbnz', 0xb7000000, _x(0), BitHighField(), BranchField(14)))
    put(_spec('blr', 0xd63f0000, _xo(5)))
    put(_spec('br', 0xd61f0000, _xo(5)))
    put(_spec('ret', 0xd65f03c0, priority=10))
    put(_spec('ret', 0xd65f0000, _xo(5)))

    # pc-relative
    put(_spec('adr', 0x10000000, _x(0), AdrField()))
    put(_spec('adrp', 0x90000000, _x(0), AdrpField()))
    put(_spec('ldr', 0x58000000, _x(0), BranchField(19)))
    put(_spec('ldr', 0x18000000, _w(0), BranchField(19)))
    put(_spec('ldr', 0x5c000000, _vd(0), BranchField(19)))
    put(_spec('ldr', 0x1c000000, _vs(0), BranchField(19)))


def _add_load_store(put: ta.Callable[[Arm64InstructionSpec], None]) -> None:
    # loads and stores - unsigned scaled offset
    put(_spec('strb', 0x39000000, _w(0), MemUImm12Field(1)))
    put(_spec('ldrb', 0x39400000, _w(0), MemUImm12Field(1)))
    put(_spec('ldrsb', 0x39800000, _x(0), MemUImm12Field(1)))
    put(_spec('ldrsb', 0x39c00000, _w(0), MemUImm12Field(1)))
    put(_spec('strh', 0x79000000, _w(0), MemUImm12Field(2)))
    put(_spec('ldrh', 0x79400000, _w(0), MemUImm12Field(2)))
    put(_spec('ldrsh', 0x79800000, _x(0), MemUImm12Field(2)))
    put(_spec('ldrsh', 0x79c00000, _w(0), MemUImm12Field(2)))
    put(_spec('str', 0xb9000000, _w(0), MemUImm12Field(4)))
    put(_spec('ldr', 0xb9400000, _w(0), MemUImm12Field(4)))
    put(_spec('ldrsw', 0xb9800000, _x(0), MemUImm12Field(4)))
    put(_spec('str', 0xf9000000, _x(0), MemUImm12Field(8)))
    put(_spec('ldr', 0xf9400000, _x(0), MemUImm12Field(8)))
    put(_spec('str', 0xbd000000, _vs(0), MemUImm12Field(4)))
    put(_spec('ldr', 0xbd400000, _vs(0), MemUImm12Field(4)))
    put(_spec('str', 0xfd000000, _vd(0), MemUImm12Field(8)))
    put(_spec('ldr', 0xfd400000, _vd(0), MemUImm12Field(8)))
    put(_spec('str', 0x3d800000, _vq(0), MemUImm12Field(16)))
    put(_spec('ldr', 0x3dc00000, _vq(0), MemUImm12Field(16)))

    # loads and stores - unscaled signed 9-bit offset
    put(_spec('sturb', 0x38000000, _w(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('ldurb', 0x38400000, _w(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('ldursb', 0x38800000, _x(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('ldursb', 0x38c00000, _w(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('sturh', 0x78000000, _w(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('ldurh', 0x78400000, _w(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('ldursh', 0x78800000, _x(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('ldursh', 0x78c00000, _w(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('stur', 0xb8000000, _w(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('ldur', 0xb8400000, _w(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('ldursw', 0xb8800000, _x(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('stur', 0xf8000000, _x(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('ldur', 0xf8400000, _x(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('stur', 0xbc000000, _vs(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('ldur', 0xbc400000, _vs(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('stur', 0xfc000000, _vd(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('ldur', 0xfc400000, _vd(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('stur', 0x3c800000, _vq(0), MemSImm9Field(Arm64MemOffset)))
    put(_spec('ldur', 0x3cc00000, _vq(0), MemSImm9Field(Arm64MemOffset)))

    # loads and stores - register offset `[Xn, Xm{, lsl #log2(size)}]` (option=0b011)
    put(_spec('strb', 0x38206800, _w(0), MemRegField(1)))
    put(_spec('ldrb', 0x38606800, _w(0), MemRegField(1)))
    put(_spec('ldrsb', 0x38a06800, _x(0), MemRegField(1)))
    put(_spec('ldrsb', 0x38e06800, _w(0), MemRegField(1)))
    put(_spec('strh', 0x78206800, _w(0), MemRegField(2)))
    put(_spec('ldrh', 0x78606800, _w(0), MemRegField(2)))
    put(_spec('ldrsh', 0x78a06800, _x(0), MemRegField(2)))
    put(_spec('ldrsh', 0x78e06800, _w(0), MemRegField(2)))
    put(_spec('str', 0xb8206800, _w(0), MemRegField(4)))
    put(_spec('ldr', 0xb8606800, _w(0), MemRegField(4)))
    put(_spec('ldrsw', 0xb8a06800, _x(0), MemRegField(4)))
    put(_spec('str', 0xf8206800, _x(0), MemRegField(8)))
    put(_spec('ldr', 0xf8606800, _x(0), MemRegField(8)))
    put(_spec('str', 0xbc206800, _vs(0), MemRegField(4)))
    put(_spec('ldr', 0xbc606800, _vs(0), MemRegField(4)))
    put(_spec('str', 0xfc206800, _vd(0), MemRegField(8)))
    put(_spec('ldr', 0xfc606800, _vd(0), MemRegField(8)))
    put(_spec('str', 0x3ca06800, _vq(0), MemRegField(16)))
    put(_spec('ldr', 0x3ce06800, _vq(0), MemRegField(16)))

    # loads and stores - single register pre/post-index
    put(_spec('str', 0xf8000c00, _x(0), MemSImm9Field(Arm64MemPreIndex)))
    put(_spec('str', 0xf8000400, _x(0), MemSImm9Field(Arm64MemPostIndex)))
    put(_spec('ldr', 0xf8400c00, _x(0), MemSImm9Field(Arm64MemPreIndex)))
    put(_spec('ldr', 0xf8400400, _x(0), MemSImm9Field(Arm64MemPostIndex)))
    put(_spec('str', 0x3c800c00, _vq(0), MemSImm9Field(Arm64MemPreIndex)))
    put(_spec('str', 0x3c800400, _vq(0), MemSImm9Field(Arm64MemPostIndex)))
    put(_spec('ldr', 0x3cc00c00, _vq(0), MemSImm9Field(Arm64MemPreIndex)))
    put(_spec('ldr', 0x3cc00400, _vq(0), MemSImm9Field(Arm64MemPostIndex)))

    # load/store pair
    put(_spec('stp', 0x29000000, _w(0), _w(10), MemPairField(4, Arm64MemOffset)))
    put(_spec('ldp', 0x29400000, _w(0), _w(10), MemPairField(4, Arm64MemOffset)))
    put(_spec('ldpsw', 0x69400000, _x(0), _x(10), MemPairField(4, Arm64MemOffset)))
    put(_spec('stp', 0x2d000000, _vs(0), _vs(10), MemPairField(4, Arm64MemOffset)))
    put(_spec('ldp', 0x2d400000, _vs(0), _vs(10), MemPairField(4, Arm64MemOffset)))
    put(_spec('stp', 0xa9000000, _x(0), _x(10), MemPairField(8, Arm64MemOffset)))
    put(_spec('ldp', 0xa9400000, _x(0), _x(10), MemPairField(8, Arm64MemOffset)))
    put(_spec('stp', 0xa9800000, _x(0), _x(10), MemPairField(8, Arm64MemPreIndex)))
    put(_spec('ldp', 0xa9c00000, _x(0), _x(10), MemPairField(8, Arm64MemPreIndex)))
    put(_spec('stp', 0xa8800000, _x(0), _x(10), MemPairField(8, Arm64MemPostIndex)))
    put(_spec('ldp', 0xa8c00000, _x(0), _x(10), MemPairField(8, Arm64MemPostIndex)))
    put(_spec('stp', 0x6d000000, _vd(0), _vd(10), MemPairField(8, Arm64MemOffset)))
    put(_spec('ldp', 0x6d400000, _vd(0), _vd(10), MemPairField(8, Arm64MemOffset)))
    put(_spec('stp', 0xad000000, _vq(0), _vq(10), MemPairField(16, Arm64MemOffset)))
    put(_spec('ldp', 0xad400000, _vq(0), _vq(10), MemPairField(16, Arm64MemOffset)))
    put(_spec('stp', 0xad800000, _vq(0), _vq(10), MemPairField(16, Arm64MemPreIndex)))
    put(_spec('ldp', 0xadc00000, _vq(0), _vq(10), MemPairField(16, Arm64MemPreIndex)))
    put(_spec('stp', 0xac800000, _vq(0), _vq(10), MemPairField(16, Arm64MemPostIndex)))
    put(_spec('ldp', 0xacc00000, _vq(0), _vq(10), MemPairField(16, Arm64MemPostIndex)))


def _add_atomics(put: ta.Callable[[Arm64InstructionSpec], None]) -> None:
    # acquire/release and exclusives
    put(_spec('ldar', 0xc8dffc00, _x(0), MemBaseField()))
    put(_spec('ldar', 0x88dffc00, _w(0), MemBaseField()))
    put(_spec('ldarh', 0x48dffc00, _w(0), MemBaseField()))
    put(_spec('ldarb', 0x08dffc00, _w(0), MemBaseField()))
    put(_spec('stlr', 0xc89ffc00, _x(0), MemBaseField()))
    put(_spec('stlr', 0x889ffc00, _w(0), MemBaseField()))
    put(_spec('stlrh', 0x489ffc00, _w(0), MemBaseField()))
    put(_spec('stlrb', 0x089ffc00, _w(0), MemBaseField()))
    put(_spec('ldaxr', 0xc85ffc00, _x(0), MemBaseField()))
    put(_spec('ldaxr', 0x885ffc00, _w(0), MemBaseField()))
    put(_spec('ldaxrh', 0x485ffc00, _w(0), MemBaseField()))
    put(_spec('ldaxrb', 0x085ffc00, _w(0), MemBaseField()))
    put(_spec('ldxr', 0xc85f7c00, _x(0), MemBaseField()))
    put(_spec('ldxr', 0x885f7c00, _w(0), MemBaseField()))
    put(_spec('stlxr', 0xc800fc00, _w(16), _x(0), MemBaseField()))
    put(_spec('stlxr', 0x8800fc00, _w(16), _w(0), MemBaseField()))
    put(_spec('stlxrh', 0x4800fc00, _w(16), _w(0), MemBaseField()))
    put(_spec('stlxrb', 0x0800fc00, _w(16), _w(0), MemBaseField()))
    put(_spec('stxr', 0xc8007c00, _w(16), _x(0), MemBaseField()))
    put(_spec('stxr', 0x88007c00, _w(16), _w(0), MemBaseField()))

    # LSE atomics (compare-and-swap, swap, atomic-add) - the acquire-release ordered forms plus the relaxed bases.
    # operand order is (Rs at bit 16, Rt at bit 0, [Xn] base); the 64-bit form sets the size bit.
    for mn, base32 in (
        ('cas', 0x88a07c00), ('casal', 0x88e0fc00),
        ('swp', 0xb8208000), ('swpal', 0xb8e08000),
        ('ldadd', 0xb8200000), ('ldaddal', 0xb8e00000),
    ):
        put(_spec(mn, base32, _w(16), _w(0), MemBaseField()))
        put(_spec(mn, base32 | 0x40000000, _x(16), _x(0), MemBaseField()))

    for mn, base_sub in (
        ('casb', 0x08a07c00), ('casab', 0x08e07c00),
        ('caslb', 0x08a0fc00), ('casalb', 0x08e0fc00),
        ('cash', 0x48a07c00), ('casah', 0x48e07c00),
        ('caslh', 0x48a0fc00), ('casalh', 0x48e0fc00),
        ('swpalb', 0x38e08000), ('swpalh', 0x78e08000),
        ('ldaddalb', 0x38e00000), ('ldaddalh', 0x78e00000),
    ):
        put(_spec(mn, base_sub, _w(16), _w(0), MemBaseField()))


def _add_fp_and_sys(put: ta.Callable[[Arm64InstructionSpec], None]) -> None:
    # floating point
    put(_spec('fmov', 0x1e204000, _vs(0), _vs(5)))
    put(_spec('fmov', 0x1e604000, _vd(0), _vd(5)))
    put(_spec('fmov', 0x1e260000, _w(0), _vs(5)))
    put(_spec('fmov', 0x1e270000, _vs(0), _w(5)))
    put(_spec('fmov', 0x9e660000, _x(0), _vd(5)))
    put(_spec('fmov', 0x9e670000, _vd(0), _x(5)))

    put(_spec('fadd', 0x1e202800, _vs(0), _vs(5), _vs(16)))
    put(_spec('fadd', 0x1e602800, _vd(0), _vd(5), _vd(16)))
    put(_spec('fsub', 0x1e203800, _vs(0), _vs(5), _vs(16)))
    put(_spec('fsub', 0x1e603800, _vd(0), _vd(5), _vd(16)))
    put(_spec('fmul', 0x1e200800, _vs(0), _vs(5), _vs(16)))
    put(_spec('fmul', 0x1e600800, _vd(0), _vd(5), _vd(16)))
    put(_spec('fdiv', 0x1e201800, _vs(0), _vs(5), _vs(16)))
    put(_spec('fdiv', 0x1e601800, _vd(0), _vd(5), _vd(16)))
    put(_spec('fneg', 0x1e214000, _vs(0), _vs(5)))
    put(_spec('fneg', 0x1e614000, _vd(0), _vd(5)))
    put(_spec('fsqrt', 0x1e61c000, _vd(0), _vd(5)))
    for mn, op_s, op_d in (
        ('frintn', 0x1e244000, 0x1e644000),
        ('frintp', 0x1e24c000, 0x1e64c000),
        ('frintm', 0x1e254000, 0x1e654000),
        ('frintz', 0x1e25c000, 0x1e65c000),
        ('frinta', 0x1e264000, 0x1e664000),
    ):
        put(_spec(mn, op_s, _vs(0), _vs(5)))
        put(_spec(mn, op_d, _vd(0), _vd(5)))

    put(_spec('fcvt', 0x1e22c000, _vd(0), _vs(5)))
    put(_spec('fcvt', 0x1e624000, _vs(0), _vd(5)))

    put(_spec('fcvtzs', 0x1e380000, _w(0), _vs(5)))
    put(_spec('fcvtzs', 0x9e380000, _x(0), _vs(5)))
    put(_spec('fcvtzs', 0x1e780000, _w(0), _vd(5)))
    put(_spec('fcvtzs', 0x9e780000, _x(0), _vd(5)))
    put(_spec('fcvtzu', 0x1e390000, _w(0), _vs(5)))
    put(_spec('fcvtzu', 0x9e390000, _x(0), _vs(5)))
    put(_spec('fcvtzu', 0x1e790000, _w(0), _vd(5)))
    put(_spec('fcvtzu', 0x9e790000, _x(0), _vd(5)))

    put(_spec('scvtf', 0x1e220000, _vs(0), _w(5)))
    put(_spec('scvtf', 0x9e220000, _vs(0), _x(5)))
    put(_spec('scvtf', 0x1e620000, _vd(0), _w(5)))
    put(_spec('scvtf', 0x9e620000, _vd(0), _x(5)))
    put(_spec('ucvtf', 0x1e230000, _vs(0), _w(5)))
    put(_spec('ucvtf', 0x9e230000, _vs(0), _x(5)))
    put(_spec('ucvtf', 0x1e630000, _vd(0), _w(5)))
    put(_spec('ucvtf', 0x9e630000, _vd(0), _x(5)))

    put(_spec('fcmp', 0x1e202000, _vs(5), _vs(16)))
    put(_spec('fcmp', 0x1e602000, _vd(5), _vd(16)))
    put(_spec('fcmpe', 0x1e202010, _vs(5), _vs(16)))
    put(_spec('fcmpe', 0x1e602010, _vd(5), _vd(16)))

    # system
    put(_spec('nop', 0xd503201f, priority=20))
    put(_spec('bti', 0xd503241f, BtiField(), priority=10))
    put(_spec('hint', 0xd503201f, ImmField(5, 7)))
    put(_spec('brk', 0xd4200000, ImmField(5, 16)))
    put(_spec('dmb', 0xd50330bf, BarrierField()))
    put(_spec('mrs', 0xd5300000, _x(0), SysRegField()))


def _add_neon(put: ta.Callable[[Arm64InstructionSpec], None]) -> None:
    # 128-bit bitwise, select, & register move (`mov vd.16b, vn.16b` is the preferred alias of `orr`)
    put(_spec('and', 0x4e201c00, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('bic', 0x4e601c00, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('orr', 0x4ea01c00, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec(
        'mov',
        0x4ea01c00,
        _v16b(0),
        DupRegField(5, 16, Arm64RegisterKind.V16B),
        priority=10,
        decode_when=lambda w: (_field(w, 5, 5) == _field(w, 16, 5)),
    ))
    put(_spec('eor', 0x6e201c00, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('bsl', 0x6e601c00, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('not', 0x6e205800, _v16b(0), _v16b(5)))
    put(_spec('mvn', 0x6e205800, _v16b(0), _v16b(5), priority=10))
    put(_spec('ext', 0x6e000000, _v16b(0), _v16b(5), _v16b(16), ImmField(11, 4)))

    # modified-immediate constant splats (`movi v.16b, #0` is the canonical NEON zero)
    put(_spec('movi', 0x4f00e400, _v16b(0), VecModImmField(1)))
    put(_spec('movi', 0x4f008400, _v8h(0), VecModImmField(2)))
    put(_spec('movi', 0x4f000400, _v4s(0), VecModImmField(4)))
    put(_spec('mvni', 0x6f008400, _v8h(0), VecModImmField(2)))
    put(_spec('mvni', 0x6f000400, _v4s(0), VecModImmField(4)))

    # table lookup (`tbl`/`tbx` over 1..4 consecutive 128-bit vector registers)
    for count in range(1, 5):
        len_bits = (count - 1) << 13
        put(_spec('tbl', 0x4e000000 | len_bits, _v16b(0), _vlist16b(5, count), _v16b(16)))
        put(_spec('tbx', 0x4e001000 | len_bits, _v16b(0), _vlist16b(5, count), _v16b(16)))

    # byte/element reversal
    put(_spec('rev16', 0x4e201800, _v16b(0), _v16b(5)))
    put(_spec('rev32', 0x6e200800, _v16b(0), _v16b(5)))
    put(_spec('rev32', 0x6e600800, _v8h(0), _v8h(5)))
    put(_spec('rev64', 0x4e200800, _v16b(0), _v16b(5)))
    put(_spec('rev64', 0x4e600800, _v8h(0), _v8h(5)))
    put(_spec('rev64', 0x4ea00800, _v4s(0), _v4s(5)))

    # 2x64-bit integer arithmetic, comparisons, & pairwise reduction
    put(_spec('add', 0x4ee08400, _v2d(0), _v2d(5), _v2d(16)))
    put(_spec('sub', 0x6ee08400, _v2d(0), _v2d(5), _v2d(16)))
    put(_spec('neg', 0x6ee0b800, _v2d(0), _v2d(5)))
    put(_spec('abs', 0x4ee0b800, _v2d(0), _v2d(5)))
    put(_spec('cmeq', 0x6ee08c00, _v2d(0), _v2d(5), _v2d(16)))
    put(_spec('cmgt', 0x4ee03400, _v2d(0), _v2d(5), _v2d(16)))
    put(_spec('cmge', 0x4ee03c00, _v2d(0), _v2d(5), _v2d(16)))
    put(_spec('cmhi', 0x6ee03400, _v2d(0), _v2d(5), _v2d(16)))
    put(_spec('cmhs', 0x6ee03c00, _v2d(0), _v2d(5), _v2d(16)))
    put(_spec('addp', 0x5ef1b800, _vd(0), _v2d(5)))

    # 2x64-bit floating-point arithmetic, conversions, & pairwise reduction
    put(_spec('fadd', 0x4e60d400, _v2d(0), _v2d(5), _v2d(16)))
    put(_spec('fsub', 0x4ee0d400, _v2d(0), _v2d(5), _v2d(16)))
    put(_spec('fmul', 0x6e60dc00, _v2d(0), _v2d(5), _v2d(16)))
    put(_spec('fdiv', 0x6e60fc00, _v2d(0), _v2d(5), _v2d(16)))
    put(_spec('fneg', 0x6ee0f800, _v2d(0), _v2d(5)))
    put(_spec('fabs', 0x4ee0f800, _v2d(0), _v2d(5)))
    put(_spec('fsqrt', 0x6ee1f800, _v2d(0), _v2d(5)))
    put(_spec('fmin', 0x4ee0f400, _v2d(0), _v2d(5), _v2d(16)))
    put(_spec('fmax', 0x4e60f400, _v2d(0), _v2d(5), _v2d(16)))
    put(_spec('fmla', 0x4e60cc00, _v2d(0), _v2d(5), _v2d(16)))
    put(_spec('fmls', 0x4ee0cc00, _v2d(0), _v2d(5), _v2d(16)))
    put(_spec('faddp', 0x7e70d800, _vd(0), _v2d(5)))
    put(_spec('scvtf', 0x4e61d800, _v2d(0), _v2d(5)))
    put(_spec('ucvtf', 0x6e61d800, _v2d(0), _v2d(5)))
    put(_spec('fcvtzs', 0x4ee1b800, _v2d(0), _v2d(5)))
    put(_spec('fcvtzu', 0x6ee1b800, _v2d(0), _v2d(5)))
    for mn, op_4s, op_2d in (
        ('frintn', 0x4e218800, 0x4e618800),
        ('frintm', 0x4e219800, 0x4e619800),
        ('frintp', 0x4ea18800, 0x4ee18800),
        ('frintz', 0x4ea19800, 0x4ee19800),
        ('frinta', 0x6e218800, 0x6e618800),
    ):
        put(_spec(mn, op_4s, _v4s(0), _v4s(5)))
        put(_spec(mn, op_2d, _v2d(0), _v2d(5)))
    put(_spec('fcvtl', 0x0e617800, _v2d(0), _v2s(5)))
    put(_spec('fcvtl2', 0x4e617800, _v2d(0), _v4s(5)))
    put(_spec('fcvtn', 0x0e616800, _v2s(0), _v2d(5)))
    put(_spec('fcvtn2', 0x4e616800, _v4s(0), _v2d(5)))

    # 4x32-bit integer arithmetic, comparisons, & horizontal reductions
    put(_spec('add', 0x4ea08400, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('sub', 0x6ea08400, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('mul', 0x4ea09c00, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('mla', 0x4ea09400, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('mls', 0x6ea09400, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('neg', 0x6ea0b800, _v4s(0), _v4s(5)))
    put(_spec('abs', 0x4ea0b800, _v4s(0), _v4s(5)))
    put(_spec('smin', 0x4ea06c00, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('smax', 0x4ea06400, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('umin', 0x6ea06c00, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('umax', 0x6ea06400, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('cmeq', 0x6ea08c00, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('cmgt', 0x4ea03400, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('cmge', 0x4ea03c00, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('cmhi', 0x6ea03400, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('cmhs', 0x6ea03c00, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('addp', 0x4ea0bc00, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('addv', 0x4eb1b800, _vs(0), _v4s(5)))
    put(_spec('sminv', 0x4eb1a800, _vs(0), _v4s(5)))
    put(_spec('smaxv', 0x4eb0a800, _vs(0), _v4s(5)))
    put(_spec('uminv', 0x6eb1a800, _vs(0), _v4s(5)))
    put(_spec('umaxv', 0x6eb0a800, _vs(0), _v4s(5)))
    put(_spec('saddlv', 0x4eb03800, _vd(0), _v4s(5)))
    put(_spec('uaddlv', 0x6eb03800, _vd(0), _v4s(5)))

    # 4x32-bit floating-point arithmetic, conversions, & pairwise reductions
    put(_spec('fadd', 0x4e20d400, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('fsub', 0x4ea0d400, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('fmul', 0x6e20dc00, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('fdiv', 0x6e20fc00, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('fneg', 0x6ea0f800, _v4s(0), _v4s(5)))
    put(_spec('fabs', 0x4ea0f800, _v4s(0), _v4s(5)))
    put(_spec('fsqrt', 0x6ea1f800, _v4s(0), _v4s(5)))
    put(_spec('fmin', 0x4ea0f400, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('fmax', 0x4e20f400, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('fmla', 0x4e20cc00, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('fmls', 0x4ea0cc00, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('faddp', 0x6e20d400, _v4s(0), _v4s(5), _v4s(16)))
    put(_spec('faddp', 0x7e30d800, _vs(0), _v2s(5)))
    put(_spec('scvtf', 0x4e21d800, _v4s(0), _v4s(5)))
    put(_spec('ucvtf', 0x6e21d800, _v4s(0), _v4s(5)))
    put(_spec('fcvtzs', 0x4ea1b800, _v4s(0), _v4s(5)))
    put(_spec('fcvtzu', 0x6ea1b800, _v4s(0), _v4s(5)))

    # 16x8-bit integer arithmetic, saturating ops, comparisons, popcount, & horizontal reductions
    put(_spec('add', 0x4e208400, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('sub', 0x6e208400, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('sqadd', 0x4e200c00, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('uqadd', 0x6e200c00, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('sqsub', 0x4e202c00, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('uqsub', 0x6e202c00, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('urhadd', 0x6e201400, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('neg', 0x6e20b800, _v16b(0), _v16b(5)))
    put(_spec('abs', 0x4e20b800, _v16b(0), _v16b(5)))
    put(_spec('smin', 0x4e206c00, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('smax', 0x4e206400, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('umin', 0x6e206c00, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('umax', 0x6e206400, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('cmeq', 0x6e208c00, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('cmgt', 0x4e203400, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('cmge', 0x4e203c00, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('cmhi', 0x6e203400, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('cmhs', 0x6e203c00, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('cnt', 0x4e205800, _v16b(0), _v16b(5)))
    put(_spec('addp', 0x4e20bc00, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('addv', 0x4e31b800, _vb(0), _v16b(5)))
    put(_spec('sminv', 0x4e31a800, _vb(0), _v16b(5)))
    put(_spec('smaxv', 0x4e30a800, _vb(0), _v16b(5)))
    put(_spec('uminv', 0x6e31a800, _vb(0), _v16b(5)))
    put(_spec('umaxv', 0x6e30a800, _vb(0), _v16b(5)))
    put(_spec('saddlv', 0x4e303800, _vh(0), _v16b(5)))
    put(_spec('uaddlv', 0x6e303800, _vh(0), _v16b(5)))
    put(_spec('sabd', 0x4e207400, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('uabd', 0x6e207400, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('saba', 0x4e207c00, _v16b(0), _v16b(5), _v16b(16)))
    put(_spec('uaba', 0x6e207c00, _v16b(0), _v16b(5), _v16b(16)))

    # 8x16-bit integer arithmetic, saturating ops, mul/mla, comparisons, & horizontal reductions
    put(_spec('add', 0x4e608400, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('sub', 0x6e608400, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('sqadd', 0x4e600c00, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('uqadd', 0x6e600c00, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('sqsub', 0x4e602c00, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('uqsub', 0x6e602c00, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('urhadd', 0x6e601400, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('mul', 0x4e609c00, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('mla', 0x4e609400, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('mls', 0x6e609400, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('neg', 0x6e60b800, _v8h(0), _v8h(5)))
    put(_spec('abs', 0x4e60b800, _v8h(0), _v8h(5)))
    put(_spec('smin', 0x4e606c00, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('smax', 0x4e606400, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('umin', 0x6e606c00, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('umax', 0x6e606400, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('cmeq', 0x6e608c00, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('cmgt', 0x4e603400, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('cmge', 0x4e603c00, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('cmhi', 0x6e603400, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('cmhs', 0x6e603c00, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('addp', 0x4e60bc00, _v8h(0), _v8h(5), _v8h(16)))
    put(_spec('addv', 0x4e71b800, _vh(0), _v8h(5)))
    put(_spec('sminv', 0x4e71a800, _vh(0), _v8h(5)))
    put(_spec('smaxv', 0x4e70a800, _vh(0), _v8h(5)))
    put(_spec('uminv', 0x6e71a800, _vh(0), _v8h(5)))
    put(_spec('umaxv', 0x6e70a800, _vh(0), _v8h(5)))
    put(_spec('saddlv', 0x4e703800, _vs(0), _v8h(5)))
    put(_spec('uaddlv', 0x6e703800, _vs(0), _v8h(5)))

    # integer widening & narrowing (8 <-> 16 <-> 32 <-> 64)
    for dst_w, src_lo, src_hi, immh, sz in (
        (_v8h, _v8b, _v16b, 0x00080000, 0x00000000),
        (_v4s, _v4h, _v8h, 0x00100000, 0x00400000),
        (_v2d, _v2s, _v4s, 0x00200000, 0x00800000),
    ):
        put(_spec('sxtl', 0x0f00a400 | immh, dst_w(0), src_lo(5)))
        put(_spec('sxtl2', 0x4f00a400 | immh, dst_w(0), src_hi(5)))
        put(_spec('uxtl', 0x2f00a400 | immh, dst_w(0), src_lo(5)))
        put(_spec('uxtl2', 0x6f00a400 | immh, dst_w(0), src_hi(5)))
        put(_spec('xtn', 0x0e212800 | sz, src_lo(0), dst_w(5)))
        put(_spec('xtn2', 0x4e212800 | sz, src_hi(0), dst_w(5)))
        put(_spec('sqxtn', 0x0e214800 | sz, src_lo(0), dst_w(5)))
        put(_spec('sqxtn2', 0x4e214800 | sz, src_hi(0), dst_w(5)))
        put(_spec('uqxtn', 0x2e214800 | sz, src_lo(0), dst_w(5)))
        put(_spec('uqxtn2', 0x6e214800 | sz, src_hi(0), dst_w(5)))
        put(_spec('sqxtun', 0x2e212800 | sz, src_lo(0), dst_w(5)))
        put(_spec('sqxtun2', 0x6e212800 | sz, src_hi(0), dst_w(5)))
        for mn, base in (
            ('saddl', 0x0e200000), ('uaddl', 0x2e200000),
            ('ssubl', 0x0e202000), ('usubl', 0x2e202000),
            ('smull', 0x0e20c000), ('umull', 0x2e20c000),
            ('smlal', 0x0e208000), ('umlal', 0x2e208000),
        ):
            put(_spec(mn, base | sz, dst_w(0), src_lo(5), src_lo(16)))
            put(_spec(mn + '2', base | 0x40000000 | sz, dst_w(0), src_hi(5), src_hi(16)))

    # vector shifts (immediate & per-lane register, 8/16/32/64-bit)
    for vreg, w, immh, sz in (
        (_v16b, 8, 0x00080000, 0x00000000),
        (_v8h, 16, 0x00100000, 0x00400000),
        (_v4s, 32, 0x00200000, 0x00800000),
        (_v2d, 64, 0x00400000, 0x00c00000),
    ):
        put(_spec('shl', 0x4f005400 | immh, vreg(0), vreg(5), ImmField(16, w.bit_length() - 1)))
        put(_spec('sshr', 0x4f000400 | immh, vreg(0), vreg(5), VecRShiftField(w)))
        put(_spec('ushr', 0x6f000400 | immh, vreg(0), vreg(5), VecRShiftField(w)))
        put(_spec('sshl', 0x4e204400 | sz, vreg(0), vreg(5), vreg(16)))
        put(_spec('ushl', 0x6e204400 | sz, vreg(0), vreg(5), vreg(16)))

    # lane interleaving & permutes (8/16/32/64-bit)
    for vreg, sz in (
        (_v16b, 0x00000000),
        (_v8h, 0x00400000),
        (_v4s, 0x00800000),
        (_v2d, 0x00c00000),
    ):
        put(_spec('zip1', 0x4e003800 | sz, vreg(0), vreg(5), vreg(16)))
        put(_spec('zip2', 0x4e007800 | sz, vreg(0), vreg(5), vreg(16)))
        put(_spec('uzp1', 0x4e001800 | sz, vreg(0), vreg(5), vreg(16)))
        put(_spec('uzp2', 0x4e005800 | sz, vreg(0), vreg(5), vreg(16)))
        put(_spec('trn1', 0x4e002800 | sz, vreg(0), vreg(5), vreg(16)))
        put(_spec('trn2', 0x4e006800 | sz, vreg(0), vreg(5), vreg(16)))

    # 64-bit broadcast & lane extract/insert (`mov` is the preferred alias of `umov`/`ins` for `.d[lane]`)
    put(_spec('dup', 0x4e080c00, _v2d(0), _x(5)))
    put(_spec('dup', 0x4e080400, _v2d(0), _ved(5)))
    put(_spec('umov', 0x4e083c00, _x(0), _ved(5)))
    put(_spec('mov', 0x4e083c00, _x(0), _ved(5), priority=10))
    put(_spec('ins', 0x4e081c00, _ved(0), _x(5)))
    put(_spec('mov', 0x4e081c00, _ved(0), _x(5), priority=10))

    # 32-bit broadcast & lane extract/insert (`mov` is the preferred alias of `umov`/`ins` for `.s[lane]`)
    put(_spec('dup', 0x4e040c00, _v4s(0), _w(5)))
    put(_spec('dup', 0x4e040400, _v4s(0), _ves(5)))
    put(_spec('umov', 0x0e043c00, _w(0), _ves(5)))
    put(_spec('mov', 0x0e043c00, _w(0), _ves(5), priority=10))
    put(_spec('ins', 0x4e041c00, _ves(0), _w(5)))
    put(_spec('mov', 0x4e041c00, _ves(0), _w(5), priority=10))

    # 16-bit broadcast & lane extract/insert (`mov` aliases `ins`, while `umov`/`smov` are canonical for `.h[lane]`)
    put(_spec('dup', 0x4e020c00, _v8h(0), _w(5)))
    put(_spec('dup', 0x4e020400, _v8h(0), _veh(5)))
    put(_spec('umov', 0x0e023c00, _w(0), _veh(5)))
    put(_spec('smov', 0x0e022c00, _w(0), _veh(5)))
    put(_spec('smov', 0x4e022c00, _x(0), _veh(5)))
    put(_spec('ins', 0x4e021c00, _veh(0), _w(5)))
    put(_spec('mov', 0x4e021c00, _veh(0), _w(5), priority=10))

    # 8-bit broadcast & lane extract/insert (`mov` aliases `ins`, while `umov`/`smov` are canonical for `.b[lane]`)
    put(_spec('dup', 0x4e010c00, _v16b(0), _w(5)))
    put(_spec('dup', 0x4e010400, _v16b(0), _veb(5)))
    put(_spec('umov', 0x0e013c00, _w(0), _veb(5)))
    put(_spec('smov', 0x0e012c00, _w(0), _veb(5)))
    put(_spec('smov', 0x4e012c00, _x(0), _veb(5)))
    put(_spec('ins', 0x4e011c00, _veb(0), _w(5)))
    put(_spec('mov', 0x4e011c00, _veb(0), _w(5), priority=10))


def _build_specs() -> tuple[Arm64InstructionSpec, ...]:
    specs: list[Arm64InstructionSpec] = []
    put = specs.append
    _add_data_proc(put)
    _add_moves_shifts_and_mul(put)
    _add_branches_and_pcrel(put)
    _add_load_store(put)
    _add_atomics(put)
    _add_fp_and_sys(put)
    _add_neon(put)
    return tuple(specs)


##


ARM64_INSTRUCTION_SPECS: tuple[Arm64InstructionSpec, ...] = _build_specs()


def _build_specs_by_mnemonic() -> ta.Mapping[str, tuple[Arm64InstructionSpec, ...]]:
    out: dict[str, list[Arm64InstructionSpec]] = {}
    for s in ARM64_INSTRUCTION_SPECS:
        out.setdefault(s.mnemonic, []).append(s)
    return frozendict({k: tuple(v) for k, v in out.items()})


ARM64_SPECS_BY_MNEMONIC: ta.Mapping[str, tuple[Arm64InstructionSpec, ...]] = _build_specs_by_mnemonic()


def _build_decode_order() -> tuple[Arm64InstructionSpec, ...]:
    return tuple(sorted(
        ARM64_INSTRUCTION_SPECS,
        key=lambda s: (-s.priority, -s.mask.bit_count()),
    ))


ARM64_DECODE_ORDER: tuple[Arm64InstructionSpec, ...] = _build_decode_order()
