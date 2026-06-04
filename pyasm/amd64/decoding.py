"""
amd64 instruction decoding: the canonical x86 walk - legacy prefixes, rex, opcode (with 0x0f escape) - then a lookup
into a reverse index built from the same spec table, disambiguated by mandatory prefix, rex.w, operand size and the
ModRM /digit. The chosen form's roles rebuild the operands. Anything not positively identified raises.
"""
import typing as ta

from ..bits import sign_extend
from ..errors import DecodingError
from .addressing import decode_rm
from .forms import Amd64Encoding
from .forms import DecodeFields
from .forms import ImmRole
from .forms import OpRegRole
from .forms import RegRole
from .forms import RelRole
from .forms import RmRole
from .instructions import Amd64Instruction
from .registers import Amd64RegisterClass
from .specs import AMD64_INSTRUCTION_SPECS


##


_LEGACY_PREFIXES: ta.AbstractSet[int] = frozenset([0x66, 0x67, 0xf0, 0xf2, 0xf3, 0x2e, 0x36, 0x3e, 0x26, 0x64, 0x65])


class _Decoded(ta.NamedTuple):
    inst: Amd64Instruction
    length: int


def _opcode_keys(enc: Amd64Encoding) -> list[tuple[int, ...]]:
    if any(isinstance(r, OpRegRole) for r in enc.roles):
        base = enc.opcode[-1] & 0xf8
        return [(*enc.opcode[:-1], base | r) for r in range(8)]
    return [enc.opcode]


def _build_decode_index() -> ta.Mapping[tuple[int, ...], tuple[Amd64Encoding, ...]]:
    out: dict[tuple[int, ...], list[Amd64Encoding]] = {}
    for enc in sorted(AMD64_INSTRUCTION_SPECS, key=lambda e: -e.priority):
        for key in _opcode_keys(enc):
            out.setdefault(key, []).append(enc)
    return {k: tuple(v) for k, v in out.items()}


_DECODE_INDEX: ta.Mapping[tuple[int, ...], tuple[Amd64Encoding, ...]] = _build_decode_index()


def _mandatory_prefix(enc: Amd64Encoding) -> int | None:
    for p in enc.prefixes:
        if p in (0x66, 0xf2, 0xf3) and not (p == 0x66 and enc.opsize16):
            return p
    return None


def decode_amd64_instruction(data: bytes, pos: int = 0) -> _Decoded:  # noqa: C901
    start = pos

    seen_prefixes: set[int] = set()
    while pos < len(data) and data[pos] in _LEGACY_PREFIXES:
        seen_prefixes.add(data[pos])
        pos += 1

    rex = 0
    if pos < len(data) and 0x40 <= data[pos] <= 0x4f:
        rex = data[pos]
        pos += 1
    rex_w = (rex >> 3) & 1
    rex_r = (rex >> 2) & 1
    rex_x = (rex >> 1) & 1
    rex_b = rex & 1

    if pos >= len(data):
        raise DecodingError('truncated opcode')
    op_bytes = [data[pos]]
    pos += 1
    if op_bytes[0] == 0x0f:
        if pos >= len(data):
            raise DecodingError('truncated 0f opcode')
        op_bytes.append(data[pos])
        pos += 1

    candidates = _DECODE_INDEX.get(tuple(op_bytes))
    if not candidates:
        raise DecodingError(f'unknown opcode at offset {start}: {bytes(data[start:pos]).hex()}')

    has66 = 0x66 in seen_prefixes
    hasf2 = 0xf2 in seen_prefixes
    hasf3 = 0xf3 in seen_prefixes

    # peek modrm.reg for /digit disambiguation
    modrm_reg = (data[pos] >> 3) & 0b111 if pos < len(data) else None

    chosen: Amd64Encoding | None = None
    for enc in candidates:
        mand = _mandatory_prefix(enc)
        if mand == 0xf2 and not hasf2:
            continue
        if mand == 0xf3 and not hasf3:
            continue
        if mand == 0x66 and not has66:
            continue
        if mand is None and (hasf2 or hasf3):
            continue
        if bool(enc.rex_w) != bool(rex_w):
            continue
        if enc.opsize16 != has66 and mand != 0x66:
            continue
        if enc.modrm_ext is not None and modrm_reg is not None and enc.modrm_ext != modrm_reg:
            continue
        if enc.forbid_rex_b and rex_b:
            continue
        if enc.suffix and data[pos:pos + len(enc.suffix)] != bytes(enc.suffix):
            continue  # the fixed-suffix discriminates fence-family instructions sharing an opcode
        chosen = enc
        break

    if chosen is None:
        raise DecodingError(f'no form matches opcode {bytes(op_bytes).hex()} (prefixes/rex/digit mismatch)')

    return _decode_with(chosen, data, start, pos, op_bytes, rex_r=rex_r, rex_x=rex_x, rex_b=rex_b,
                        lock=0xf0 in seen_prefixes)


def _decode_with(  # noqa: C901
        enc: Amd64Encoding,
        data: bytes,
        start: int,
        pos: int,
        op_bytes: list[int],
        *,
        rex_r: int,
        rex_x: int,
        rex_b: int,
        lock: bool = False,
) -> _Decoded:
    reg_num: int | None = None
    rm = None
    opcode_reg: int | None = None

    if any(isinstance(r, OpRegRole) for r in enc.roles):
        opcode_reg = (rex_b << 3) | (op_bytes[-1] & 0b111)

    if enc.suffix:
        if data[pos:pos + len(enc.suffix)] != bytes(enc.suffix):
            raise DecodingError(f'{enc.mnemonic}: fixed suffix bytes mismatch')
        pos += len(enc.suffix)

    if enc.has_modrm:
        reg_role = next((r for r in enc.roles if isinstance(r, RegRole)), None)
        rm_role = next((r for r in enc.roles if isinstance(r, RmRole)), None)
        modrm = data[pos] if pos < len(data) else None
        if modrm is None:
            raise DecodingError('truncated modrm')
        reg_num = (rex_r << 3) | ((modrm >> 3) & 0b111)
        rm_cls = rm_role.cls if rm_role is not None else Amd64RegisterClass.GPR
        rm_width = rm_role.width if rm_role is not None else 64
        drm = decode_rm(data, pos, rex_x=rex_x, rex_b=rex_b, gpr_width=rm_width, rm_class=rm_cls)
        rm = drm.rm
        pos += drm.length
        if reg_role is None:
            reg_num = None

    imm: int | None = None
    rel: int | None = None
    for role in enc.roles:
        if isinstance(role, ImmRole):
            if pos + role.size > len(data):
                raise DecodingError('truncated immediate')
            raw = int.from_bytes(data[pos:pos + role.size], 'little')
            imm = sign_extend(raw, role.size * 8) if role.signed else raw
            pos += role.size
        elif isinstance(role, RelRole):
            if pos + role.size > len(data):
                raise DecodingError('truncated displacement')
            rel = sign_extend(int.from_bytes(data[pos:pos + role.size], 'little'), role.size * 8)
            pos += role.size

    fields = DecodeFields(reg_num=reg_num, rm=rm, opcode_reg=opcode_reg, imm=imm, rel=rel)
    operands = tuple(role.decode(fields) for role in enc.roles)
    return _Decoded(Amd64Instruction(enc.mnemonic, operands, lock=lock), pos - start)


def decode_amd64_word(data: bytes) -> Amd64Instruction:
    dec = decode_amd64_instruction(data, 0)
    if dec.length != len(data):
        raise DecodingError(f'trailing bytes after instruction: consumed {dec.length} of {len(data)}')
    return dec.inst
