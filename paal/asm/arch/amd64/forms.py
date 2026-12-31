"""
The amd64 structural-encoding vocabulary shared by the table, encoder, and decoder.

An Amd64Encoding recipe describes an instruction form's byte layout (legacy prefixes, rex.w, opcode bytes, an optional
ModRM /digit extension) plus a sequence of operand roles in AT&T source order. Each role both matches a candidate
operand (driving encode-time form selection) and bridges between a Python operand and the structural fields (modrm.reg,
the r/m slot, the opcode register, an immediate, a branch displacement). Encoder and decoder are two walks over the same
roles.
"""
import abc
import typing as ta

from ....utils import check
from ....utils import dataclasses as dc
from ....utils.abstract import Abstract
from ...bits import fits_sint
from ...bits import fits_uint
from ...labels import Label
from ...relocations import SymbolRef
from .operands import Amd64Memory
from .registers import Amd64Register
from .registers import Amd64RegisterClass
from .registers import find_register


##


class EncodeFields:
    """Mutable accumulator the roles fill during encoding."""

    __slots__ = (
        'imm',
        'imm_symbol',
        'opcode_reg',
        'reg_num',
        'rel',
        'rm',
        'vex_num',
    )

    def __init__(self) -> None:
        super().__init__()

        self.reg_num: int | None = None
        self.rm: Amd64Register | Amd64Memory | None = None
        self.opcode_reg: int | None = None
        self.vex_num: int | None = None
        self.imm: int | None = None
        self.imm_symbol: SymbolRef | None = None
        self.rel: int | Label | SymbolRef | None = None


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class DecodeFields:
    reg_num: int | None = None
    rm: ta.Any = None
    opcode_reg: int | None = None
    vex_num: int | None = None
    imm: int | None = None
    rel: int | None = None


##


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_options(no_gc=True)
class OperandRole(Abstract):

    @abc.abstractmethod
    def matches(self, v: ta.Any) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def encode(self, v: ta.Any, fields: EncodeFields) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def decode(self, fields: DecodeFields) -> ta.Any:
        raise NotImplementedError


def _is_int(v: ta.Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class RegRole(OperandRole):
    """The ModRM.reg register operand."""

    cls: Amd64RegisterClass
    width: int

    def matches(self, v: ta.Any) -> bool:
        return isinstance(v, Amd64Register) and v.cls is self.cls and v.width == self.width

    def encode(self, v: ta.Any, fields: EncodeFields) -> None:
        fields.reg_num = check.isinstance(v, Amd64Register).number

    def decode(self, fields: DecodeFields) -> ta.Any:
        return find_register(self.cls, self.width, check.not_none(fields.reg_num))


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class RmRole(OperandRole):
    """The r/m slot: a register or a memory operand."""

    cls: Amd64RegisterClass
    width: int
    reg_ok: bool = True
    mem_ok: bool = True

    def matches(self, v: ta.Any) -> bool:
        if isinstance(v, Amd64Register):
            return self.reg_ok and v.cls is self.cls and v.width == self.width
        if isinstance(v, Amd64Memory):
            return self.mem_ok
        return False

    def encode(self, v: ta.Any, fields: EncodeFields) -> None:
        fields.rm = v

    def decode(self, fields: DecodeFields) -> ta.Any:
        return fields.rm


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class OpRegRole(OperandRole):
    """A register encoded in the low 3 bits of the final opcode byte (push/pop, movabs)."""

    cls: Amd64RegisterClass
    width: int

    def matches(self, v: ta.Any) -> bool:
        return isinstance(v, Amd64Register) and v.cls is self.cls and v.width == self.width

    def encode(self, v: ta.Any, fields: EncodeFields) -> None:
        fields.opcode_reg = check.isinstance(v, Amd64Register).number

    def decode(self, fields: DecodeFields) -> ta.Any:
        return find_register(self.cls, self.width, check.not_none(fields.opcode_reg))


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class VexRole(OperandRole):
    """A register encoded in the inverted 4-bit VEX.vvvv field (non-destructive source or shift destination)."""

    cls: Amd64RegisterClass
    width: int

    def matches(self, v: ta.Any) -> bool:
        return isinstance(v, Amd64Register) and v.cls is self.cls and v.width == self.width

    def encode(self, v: ta.Any, fields: EncodeFields) -> None:
        fields.vex_num = check.isinstance(v, Amd64Register).number

    def decode(self, fields: DecodeFields) -> ta.Any:
        return find_register(self.cls, self.width, check.not_none(fields.vex_num))


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class ImmRole(OperandRole):
    """
    An immediate stored in a `size`-byte field. `opsize` is the instruction's operand size in bits: the source value
    is taken modulo 2**opsize (so unsigned and signed spellings of the same bit pattern are both accepted), and the
    field matches when that wrapped value fits the field (sign-extended for signed fields). This mirrors how gas/llvm
    accept e.g. `movq $0xffffffffffffffff` as the sign-extended imm32 form.
    """

    size: int
    signed: bool = True
    opsize: int = 0  # 0 -> defaults to size*8

    @property
    def _opsize(self) -> int:
        return self.opsize or (self.size * 8)

    def _wrapped(self, v: int) -> int | None:
        ob = self.opsize or (self.size * 8)
        h = 1 << (ob - 1)
        if not (-h <= v < (1 << ob)):
            return None
        masked = v & ((1 << ob) - 1)
        return (masked ^ h) - h  # signed interpretation at operand size

    def matches(self, v: ta.Any) -> bool:
        if type(v) is not int and not _is_int(v):
            return False
        sv = self._wrapped(v)
        if sv is None:
            return False
        bits = self.size * 8
        h = 1 << (bits - 1)
        if -h <= sv < h:
            return True
        return not self.signed and fits_uint(sv & ((1 << self._opsize) - 1), bits)

    def encode(self, v: ta.Any, fields: EncodeFields) -> None:
        fields.imm = check.not_none(self._wrapped(check.isinstance(v, int)))

    def decode(self, fields: DecodeFields) -> ta.Any:
        return check.not_none(fields.imm)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class RelRole(OperandRole):
    """
    A pc-relative branch displacement of `size` bytes - an int delta, a Label, or a symbol reference. `allow_symbol`
    is False for the rel8 short forms (a symbolic target needs a 32-bit relocation, so it must take the rel32 form).
    """

    size: int
    allow_symbol: bool = True

    def matches(self, v: ta.Any) -> bool:
        if isinstance(v, (Label, SymbolRef)):
            return self.allow_symbol
        return _is_int(v) and fits_sint(v, self.size * 8)

    def encode(self, v: ta.Any, fields: EncodeFields) -> None:
        fields.rel = v

    def decode(self, fields: DecodeFields) -> ta.Any:
        return check.not_none(fields.rel)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class AccRole(OperandRole):
    """The accumulator (al/ax/eax/rax) as an implicit operand of the short eAX-immediate ALU/test forms."""

    width: int

    def matches(self, v: ta.Any) -> bool:
        return isinstance(v, Amd64Register) and v.cls is Amd64RegisterClass.GPR and v.width == self.width \
            and v.number == 0

    def encode(self, v: ta.Any, fields: EncodeFields) -> None:
        pass

    def decode(self, fields: DecodeFields) -> ta.Any:
        return find_register(Amd64RegisterClass.GPR, self.width, 0)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class FixedRegRole(OperandRole):
    """An operand that must be a specific register and contributes nothing to the encoding (e.g. %cl for shifts)."""

    register: Amd64Register

    def matches(self, v: ta.Any) -> bool:
        return v is self.register

    def encode(self, v: ta.Any, fields: EncodeFields) -> None:
        pass

    def decode(self, fields: DecodeFields) -> ta.Any:
        return self.register


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class FixedImmRole(OperandRole):
    """An operand that must be a specific immediate and contributes nothing (the literal $1 of the shift-by-1 forms)."""

    value: int

    def matches(self, v: ta.Any) -> bool:
        return _is_int(v) and v == self.value

    def encode(self, v: ta.Any, fields: EncodeFields) -> None:
        pass

    def decode(self, fields: DecodeFields) -> ta.Any:
        return self.value


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Amd64Encoding:
    mnemonic: str
    prefixes: tuple[int, ...]      # legacy prefix bytes emitted before rex (mandatory sse prefix and/or 0x66)
    rex_w: bool
    opcode: tuple[int, ...]        # opcode bytes including any 0x0f escape; last byte takes +rd
    roles: tuple[OperandRole, ...]
    modrm_ext: int | None = None   # the /digit when ModRM.reg is a fixed extension
    priority: int = 0
    opsize16: bool = False         # whether 0x66 is present as an operand-size prefix (vs mandatory sse)
    suffix: tuple[int, ...] = ()   # fixed trailing bytes (endbr64's 0xfa, mfence's 0xf0, ...)
    forbid_rex_b: bool = False     # decode guard: nop (0x90) only matches without rex.b (else it is xchg rAX, r8+)
    require_mod_reg: bool = False  # decode guard: ModRM mod==3 only (e.g. movhlps/movlhps vs movlps/movhps)
    require_mod_mem: bool = False  # decode guard: ModRM mod!=3 only (e.g. vmovsd/vmovss 2-op mem load vs 3-op reg)
    vex_map: int = 0               # 0=legacy, 1=VEX 0F, 2=VEX 0F38, 3=VEX 0F3A
    vex_pp: int = 0                # VEX implied prefix: 0=none, 1=0x66, 2=0xF3, 3=0xF2
    vex_l: int = 0                 # VEX.L: 0=128-bit, 1=256-bit
    vex_w: int = 0                 # VEX.W: 0 or 1
    vex_wig: bool = False          # VEX.W ignored on decode (encoded as 0)
    vex_alt_op: int = -1           # alternate store opcode for reg-reg src>=8, dst<8 (enables 2-byte C5 VEX)
    vex_alt_pp: int = -1           # alternate vex_pp when switching to vex_alt_op (-1 keeps vex_pp)
    vex_commute: bool = False      # commutative map=1 reg-reg: swap rm>=8 and vvvv<8 for 2-byte C5 VEX (llvm-mc)

    @property
    def has_modrm(self) -> bool:
        return self.modrm_ext is not None or any(isinstance(r, (RegRole, RmRole)) for r in self.roles)

    @property
    def imm_size(self) -> int:
        for r in self.roles:
            if isinstance(r, ImmRole):
                return r.size
            if isinstance(r, RelRole):
                return r.size
        return 0
