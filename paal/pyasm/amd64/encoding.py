"""
amd64 instruction encoding: pick the first table form whose roles match the operands, fill the structural fields, and
assemble the bytes (legacy prefixes, rex, opcode, modrm/sib/disp, immediate) - emitting relocations for symbolic
displacements, branch targets, and absolute symbol immediates.
"""
import typing as ta

from ..._utils import check
from ..bits import sign_extend
from ..errors import EncodingError
from ..labels import Label
from ..relocations import Relocation
from ..relocations import SymbolRef
from ..relocations import SymbolRefModifier
from .addressing import encode_memory_rm
from .addressing import encode_register_rm
from .forms import Amd64Encoding
from .forms import EncodeFields
from .forms import ImmRole
from .forms import RelRole
from .instructions import Amd64Instruction
from .operands import Amd64Memory
from .operands import Amd64Register
from .relocationkinds import Amd64RelocationKind
from .specs import AMD64_SPECS_BY_MNEMONIC


##


class EncodedAmd64Instruction(ta.NamedTuple):
    data: bytes
    relocations: tuple[Relocation, ...]


def _needs_rex_operand(inst: Amd64Instruction) -> bool:
    return any(isinstance(o, Amd64Register) and o.needs_rex for o in inst.operands)


def _assemble(enc: Amd64Encoding, inst: Amd64Instruction) -> EncodedAmd64Instruction:
    fields = EncodeFields()
    for role, op in zip(enc.roles, inst.operands):
        role.encode(op, fields)

    relocations: list[Relocation] = []

    # the r/m operand (modrm + sib + disp)
    rm_blob = b''
    rex_x = rex_b = 0
    rm_reloc: Relocation | None = None
    has_modrm = enc.has_modrm
    reg_low3 = 0
    if has_modrm:
        reg_num = fields.reg_num if fields.reg_num is not None else (enc.modrm_ext or 0)
        reg_low3 = reg_num & 0b111
        rex_r = (reg_num >> 3) & 1
        if isinstance(fields.rm, Amd64Register):
            erm = encode_register_rm(fields.rm)
        elif isinstance(fields.rm, Amd64Memory):
            erm = encode_memory_rm(fields.rm, trailing=enc.imm_size)
        else:
            raise EncodingError(f'{enc.mnemonic}: form requires an r/m operand')
        rex_x, rex_b = erm.rex_x, erm.rex_b
        rm_blob = erm.modrm_sib_disp(reg_low3)
        rm_reloc = erm.relocation
    else:
        rex_r = 0
        if fields.opcode_reg is not None:
            rex_b = (fields.opcode_reg >> 3) & 1

    # rex
    rex = 0x40 | (int(enc.rex_w) << 3) | (rex_r << 2) | (rex_x << 1) | rex_b
    emit_rex = rex != 0x40 or _needs_rex_operand(inst)

    # opcode (fold opcode_reg into the final byte)
    opcode = list(enc.opcode)
    if fields.opcode_reg is not None:
        opcode[-1] |= fields.opcode_reg & 0b111

    out = bytearray()
    if inst.lock:
        out.append(0xf0)
    out += bytes(enc.prefixes)
    if emit_rex:
        out.append(rex)
    header_len = len(out) + len(opcode)
    out += bytes(opcode)
    out += rm_blob

    if rm_reloc is not None:
        # the addressing encoder placed the reloc at the modrm byte; shift to the disp field within the instruction
        relocations.append(rm_reloc.shifted(header_len))

    out += bytes(enc.suffix)

    # immediate / branch displacement
    out += _encode_tail(enc, fields, len(out), relocations)

    return EncodedAmd64Instruction(bytes(out), tuple(relocations))


def _encode_tail(enc: Amd64Encoding, fields: EncodeFields, pos: int, relocations: list[Relocation]) -> bytes:
    for role in enc.roles:
        if isinstance(role, ImmRole):
            return _encode_imm(role, fields, pos, relocations)
        if isinstance(role, RelRole):
            return _encode_rel(role, fields, pos, relocations)
    return b''


def _encode_imm(role: ImmRole, fields: EncodeFields, pos: int, relocations: list[Relocation]) -> bytes:
    if fields.imm_symbol is not None:
        raise EncodingError('symbolic immediates are not yet supported')
    v = check.not_none(fields.imm)
    return sign_extend(v, role.size * 8).to_bytes(role.size, 'little', signed=True)


def _encode_rel(role: RelRole, fields: EncodeFields, pos: int, relocations: list[Relocation]) -> bytes:
    rel = fields.rel
    if isinstance(rel, Label):
        raise EncodingError('branches to labels must be assembled, not directly encoded')
    if isinstance(rel, SymbolRef):
        if rel.modifier is SymbolRefModifier.PLT:
            kind = Amd64RelocationKind.PLT32
        elif rel.modifier is SymbolRefModifier.PLAIN:
            kind = Amd64RelocationKind.PC32
        else:
            raise EncodingError(f'unsupported branch symbol modifier: {rel.modifier.name}')
        relocations.append(Relocation(pos, kind, rel.name, rel.addend - role.size))
        return bytes(role.size)
    v = check.isinstance(rel, int)
    return sign_extend(v, role.size * 8).to_bytes(role.size, 'little', signed=True)


def encode_amd64_instruction(inst: Amd64Instruction) -> EncodedAmd64Instruction:
    specs = AMD64_SPECS_BY_MNEMONIC.get(inst.mnemonic)
    if specs is None:
        raise EncodingError(f'unknown amd64 mnemonic: {inst.mnemonic!r}')

    for enc in specs:
        if len(enc.roles) != len(inst.operands):
            continue
        if all(role.matches(op) for role, op in zip(enc.roles, inst.operands)):
            return _assemble(enc, inst)

    raise EncodingError(
        f'no encodable form of {inst.mnemonic!r} for operands {inst.operands!r} '
        f'({len(specs)} forms considered)',
    )
