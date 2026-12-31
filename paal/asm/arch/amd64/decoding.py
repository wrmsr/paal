"""
amd64 instruction decoding: the canonical x86 walk - legacy prefixes, rex, opcode (with 0x0f escape) - then a lookup
into pre-compiled 256-entry reverse tables built from the same spec table, disambiguated by a packed prefix/rex.w
bitmask and ModRM /digit. Specialized per-form decoders rebuild the operands directly without allocating intermediate
DecodeFields objects. Anything not positively identified raises.
"""
import struct
import typing as ta

from ...errors import DecodingError
from .addressing import decode_rm_fast
from .forms import AccRole
from .forms import Amd64Encoding
from .forms import FixedImmRole
from .forms import FixedRegRole
from .forms import ImmRole
from .forms import OpRegRole
from .forms import RegRole
from .forms import RelRole
from .forms import RmRole
from .instructions import Amd64Instruction
from .operands import Amd64Memory
from .operands import Amd64Operand
from .operands import Amd64Segment
from .registers import Amd64Register
from .registers import Amd64RegisterClass
from .registers import find_register
from .registers import find_register_table
from .specs import AMD64_INSTRUCTION_SPECS


##


class _Decoded(ta.NamedTuple):
    inst: Amd64Instruction
    length: int


_UNPACK_I16 = struct.Struct('<h').unpack_from
_UNPACK_U16 = struct.Struct('<H').unpack_from
_UNPACK_I32 = struct.Struct('<i').unpack_from
_UNPACK_U32 = struct.Struct('<I').unpack_from
_UNPACK_I64 = struct.Struct('<q').unpack_from
_UNPACK_U64 = struct.Struct('<Q').unpack_from

# Legacy prefix bitmask table indexed by byte value:
# bit 0 = 0x66, bit 1 = 0xf2, bit 2 = 0xf3, bit 3 = 0xf0 (lock), bit 4 = other legacy prefix,
# bit 5 = 0x64 (%fs), bit 6 = 0x65 (%gs).
_PREFIX_BITS: tuple[int, ...] = tuple(
    1 if b == 0x66 else
    2 if b == 0xf2 else
    4 if b == 0xf3 else
    8 if b == 0xf0 else
    32 if b == 0x64 else
    64 if b == 0x65 else
    16 if b in (0x67, 0x2e, 0x36, 0x3e, 0x26) else
    0
    for b in range(256)
)

_DecodeFn: ta.TypeAlias = ta.Callable[
    [
        bytes,
        int,
        int,
        int,
        int,
        int,
        int,
        int,
        bool,
    ],
    _Decoded,
]

# (state_mask, state_want, modrm_ext, forbid_rex_b, require_mod_reg, suffix, suffix_len, decode_fn)
_DecodeCandidate: ta.TypeAlias = tuple[
    int,
    int,
    int,
    bool,
    bool,
    bytes,
    int,
    _DecodeFn,
]

_TailUnpacker: ta.TypeAlias = ta.Callable[[bytes, int, int], tuple[int, int]]


def _make_tail_unpacker(size: int, signed: bool, err_msg: str) -> _TailUnpacker:
    if size == 1:
        if signed:
            def unpack_i8(data: bytes, pos: int, n: int) -> tuple[int, int]:
                if pos >= n:
                    raise DecodingError(err_msg)
                b = data[pos]
                return (b - 256 if b >= 128 else b), pos + 1

            return unpack_i8

        def unpack_u8(data: bytes, pos: int, n: int) -> tuple[int, int]:
            if pos >= n:
                raise DecodingError(err_msg)
            return data[pos], pos + 1

        return unpack_u8

    if size == 4:
        unpack4 = _UNPACK_I32 if signed else _UNPACK_U32

        def unpack_4(data: bytes, pos: int, n: int) -> tuple[int, int]:
            if pos + 4 > n:
                raise DecodingError(err_msg)
            return unpack4(data, pos)[0], pos + 4

        return unpack_4

    if size == 8:
        unpack8 = _UNPACK_I64 if signed else _UNPACK_U64

        def unpack_8(data: bytes, pos: int, n: int) -> tuple[int, int]:
            if pos + 8 > n:
                raise DecodingError(err_msg)
            return unpack8(data, pos)[0], pos + 8

        return unpack_8

    if size == 2:
        unpack2 = _UNPACK_I16 if signed else _UNPACK_U16

        def unpack_2(data: bytes, pos: int, n: int) -> tuple[int, int]:
            if pos + 2 > n:
                raise DecodingError(err_msg)
            return unpack2(data, pos)[0], pos + 2

        return unpack_2

    def unpack_gen(data: bytes, pos: int, n: int) -> tuple[int, int]:
        if pos + size > n:
            raise DecodingError(err_msg)
        raw = int.from_bytes(data[pos:pos + size], 'little', signed=signed)
        return raw, pos + size

    return unpack_gen


def _compile_zero_op_decoder(mn: str, suffix: bytes, suffix_len: int) -> _DecodeFn:
    inst_plain = Amd64Instruction(mn, (), lock=False)
    inst_lock = Amd64Instruction(mn, (), lock=True)
    if not suffix_len:
        def dec_0(
                data: bytes,
                start: int,
                pos: int,
                n: int,
                last_op: int,
                rex_r: int,
                rex_x: int,
                rex_b: int,
                lock: bool,
        ) -> _Decoded:
            return _Decoded(inst_lock if lock else inst_plain, pos - start)

        return dec_0

    def dec_0_sfx(
            data: bytes,
            start: int,
            pos: int,
            n: int,
            last_op: int,
            rex_r: int,
            rex_x: int,
            rex_b: int,
            lock: bool,
    ) -> _Decoded:
        if data[pos:pos + suffix_len] != suffix:
            raise DecodingError(f'{mn}: fixed suffix bytes mismatch')
        return _Decoded(inst_lock if lock else inst_plain, pos + suffix_len - start)

    return dec_0_sfx


def _compile_modrm_decoder(
        mn: str,
        roles: tuple[ta.Any, ...],
        reg_regs: tuple[Amd64Register, ...] | None,
        rm_role: RmRole | None,
        rm_regs: tuple[Amd64Register, ...],
        imm_unpack: _TailUnpacker | None,
) -> _DecodeFn | None:
    # 2-operand ModRM (reg, rm) or (rm, reg), no tail
    if reg_regs is not None and imm_unpack is None and len(roles) == 2 and rm_role is not None:
        rregs = reg_regs
        if type(roles[0]) is RegRole:
            def dec_reg_rm(
                    data: bytes,
                    start: int,
                    pos: int,
                    n: int,
                    last_op: int,
                    rex_r: int,
                    rex_x: int,
                    rex_b: int,
                    lock: bool,
            ) -> _Decoded:
                if pos >= n:
                    raise DecodingError('truncated modrm')
                reg_val = rregs[(rex_r << 3) | ((data[pos] >> 3) & 7)]
                rm_val, pos = decode_rm_fast(data, pos, n, rex_x, rex_b, rm_regs)
                return _Decoded(Amd64Instruction(mn, (reg_val, rm_val), lock=lock), pos - start)

            return dec_reg_rm

        def dec_rm_reg(
                data: bytes,
                start: int,
                pos: int,
                n: int,
                last_op: int,
                rex_r: int,
                rex_x: int,
                rex_b: int,
                lock: bool,
        ) -> _Decoded:
            if pos >= n:
                raise DecodingError('truncated modrm')
            reg_val = rregs[(rex_r << 3) | ((data[pos] >> 3) & 7)]
            rm_val, pos = decode_rm_fast(data, pos, n, rex_x, rex_b, rm_regs)
            return _Decoded(Amd64Instruction(mn, (rm_val, reg_val), lock=lock), pos - start)

        return dec_rm_reg

    # 1-operand ModRM (rm only)
    if reg_regs is None and imm_unpack is None and len(roles) == 1 and rm_role is not None:
        def dec_rm1(
                data: bytes,
                start: int,
                pos: int,
                n: int,
                last_op: int,
                rex_r: int,
                rex_x: int,
                rex_b: int,
                lock: bool,
        ) -> _Decoded:
            rm_val, pos = decode_rm_fast(data, pos, n, rex_x, rex_b, rm_regs)
            return _Decoded(Amd64Instruction(mn, (rm_val,), lock=lock), pos - start)

        return dec_rm1

    # 2-operand ModRM (imm, rm)
    if (
        reg_regs is None and
        imm_unpack is not None and
        len(roles) == 2 and
        type(roles[0]) is ImmRole and
        type(roles[1]) is RmRole
    ):
        u_imm = imm_unpack

        def dec_imm_rm(
                data: bytes,
                start: int,
                pos: int,
                n: int,
                last_op: int,
                rex_r: int,
                rex_x: int,
                rex_b: int,
                lock: bool,
        ) -> _Decoded:
            rm_val, pos = decode_rm_fast(data, pos, n, rex_x, rex_b, rm_regs)
            imm_val, pos = u_imm(data, pos, n)
            return _Decoded(Amd64Instruction(mn, (imm_val, rm_val), lock=lock), pos - start)

        return dec_imm_rm

    return None


def _compile_no_modrm_decoder(
        mn: str,
        roles: tuple[ta.Any, ...],
        opreg_regs: tuple[Amd64Register, ...] | None,
        imm_unpack: _TailUnpacker | None,
        rel_unpack: _TailUnpacker | None,
) -> _DecodeFn | None:
    # 1-operand opcode-reg (push/pop/bswap)
    if opreg_regs is not None and imm_unpack is None and rel_unpack is None and len(roles) == 1:
        oregs = opreg_regs

        def dec_opreg1(
                data: bytes,
                start: int,
                pos: int,
                n: int,
                last_op: int,
                rex_r: int,
                rex_x: int,
                rex_b: int,
                lock: bool,
        ) -> _Decoded:
            return _Decoded(
                Amd64Instruction(mn, (oregs[(rex_b << 3) | (last_op & 7)],), lock=lock),
                pos - start,
            )

        return dec_opreg1

    # 2-operand (imm, opreg) (movl/movabsq/movb/movw $imm, %r)
    if (
        opreg_regs is not None and
        imm_unpack is not None and
        rel_unpack is None and
        len(roles) == 2 and
        type(roles[0]) is ImmRole and
        type(roles[1]) is OpRegRole
    ):
        oregs = opreg_regs
        u_imm = imm_unpack

        def dec_imm_opreg(
                data: bytes,
                start: int,
                pos: int,
                n: int,
                last_op: int,
                rex_r: int,
                rex_x: int,
                rex_b: int,
                lock: bool,
        ) -> _Decoded:
            imm_val, pos = u_imm(data, pos, n)
            return _Decoded(
                Amd64Instruction(mn, (imm_val, oregs[(rex_b << 3) | (last_op & 7)]), lock=lock),
                pos - start,
            )

        return dec_imm_opreg

    # 1-operand relative branch/call (call/jmp/jcc)
    if opreg_regs is None and imm_unpack is None and rel_unpack is not None and len(roles) == 1:
        u_rel = rel_unpack

        def dec_rel1(
                data: bytes,
                start: int,
                pos: int,
                n: int,
                last_op: int,
                rex_r: int,
                rex_x: int,
                rex_b: int,
                lock: bool,
        ) -> _Decoded:
            rel_val, pos = u_rel(data, pos, n)
            return _Decoded(Amd64Instruction(mn, (rel_val,), lock=lock), pos - start)

        return dec_rel1

    return None


def _compile_general_decoder(
        mn: str,
        roles: tuple[ta.Any, ...],
        has_modrm: bool,
        suffix: bytes,
        suffix_len: int,
        reg_regs: tuple[Amd64Register, ...] | None,
        rm_regs: tuple[Amd64Register, ...],
        opreg_regs: tuple[Amd64Register, ...] | None,
        imm_unpack: _TailUnpacker | None,
        rel_unpack: _TailUnpacker | None,
) -> _DecodeFn:
    # Slot codes: 0=reg, 1=rm, 2=opreg, 3=imm, 4=rel, 5=constant.
    plan_list: list[tuple[int, ta.Any]] = []
    for r in roles:
        if type(r) is RegRole:
            plan_list.append((0, None))
        elif type(r) is RmRole:
            plan_list.append((1, None))
        elif type(r) is OpRegRole:
            plan_list.append((2, None))
        elif type(r) is ImmRole:
            plan_list.append((3, None))
        elif type(r) is RelRole:
            plan_list.append((4, None))
        elif type(r) is AccRole:
            plan_list.append((5, find_register(Amd64RegisterClass.GPR, r.width, 0)))
        elif type(r) is FixedRegRole:
            plan_list.append((5, r.register))
        elif type(r) is FixedImmRole:
            plan_list.append((5, r.value))
        else:
            raise TypeError(r)
    plan = tuple(plan_list)

    def dec_gen(
            data: bytes,
            start: int,
            pos: int,
            n: int,
            last_op: int,
            rex_r: int,
            rex_x: int,
            rex_b: int,
            lock: bool,
    ) -> _Decoded:
        reg_val: ta.Any = None
        rm_val: ta.Any = None
        opreg_val: ta.Any = None
        imm_val: ta.Any = None
        rel_val: ta.Any = None

        if opreg_regs is not None:
            opreg_val = opreg_regs[(rex_b << 3) | (last_op & 7)]

        if suffix_len:
            if data[pos:pos + suffix_len] != suffix:
                raise DecodingError(f'{mn}: fixed suffix bytes mismatch')
            pos += suffix_len

        if has_modrm:
            if pos >= n:
                raise DecodingError('truncated modrm')
            if reg_regs is not None:
                reg_val = reg_regs[(rex_r << 3) | ((data[pos] >> 3) & 7)]
            rm_val, pos = decode_rm_fast(data, pos, n, rex_x, rex_b, rm_regs)

        if imm_unpack is not None:
            imm_val, pos = imm_unpack(data, pos, n)
        if rel_unpack is not None:
            rel_val, pos = rel_unpack(data, pos, n)

        vals = (reg_val, rm_val, opreg_val, imm_val, rel_val)
        ops: tuple[Amd64Operand, ...] = tuple(c if code == 5 else vals[code] for code, c in plan)
        return _Decoded(Amd64Instruction(mn, ops, lock=lock), pos - start)

    return dec_gen


def _compile_decoder(enc: Amd64Encoding) -> _DecodeFn:
    mn = enc.mnemonic
    roles = enc.roles
    suffix = bytes(enc.suffix)
    suffix_len = len(suffix)
    has_modrm = enc.has_modrm

    reg_role: RegRole | None = None
    rm_role: RmRole | None = None
    opreg_role: OpRegRole | None = None
    imm_role: ImmRole | None = None
    rel_role: RelRole | None = None
    for r in roles:
        if type(r) is RegRole:
            reg_role = r
        elif type(r) is RmRole:
            rm_role = r
        elif type(r) is OpRegRole:
            opreg_role = r
        elif type(r) is ImmRole:
            imm_role = r
        elif type(r) is RelRole:
            rel_role = r

    reg_regs: tuple[Amd64Register, ...] | None = (
        find_register_table(reg_role.cls, reg_role.width) if reg_role is not None else None
    )
    rm_regs: tuple[Amd64Register, ...] = (
        find_register_table(rm_role.cls, rm_role.width)
        if rm_role is not None else
        find_register_table(Amd64RegisterClass.GPR, 64)
    )
    opreg_regs: tuple[Amd64Register, ...] | None = (
        find_register_table(opreg_role.cls, opreg_role.width) if opreg_role is not None else None
    )
    imm_unpack = _make_tail_unpacker(imm_role.size, imm_role.signed, 'truncated immediate') \
        if imm_role is not None else None
    rel_unpack = _make_tail_unpacker(rel_role.size, True, 'truncated displacement') \
        if rel_role is not None else None

    if (
        not roles and
        not has_modrm and
        opreg_role is None and
        imm_role is None and
        rel_role is None
    ):
        return _compile_zero_op_decoder(mn, suffix, suffix_len)

    if not suffix_len:
        if has_modrm and rel_unpack is None:
            if (fn := _compile_modrm_decoder(mn, roles, reg_regs, rm_role, rm_regs, imm_unpack)) is not None:
                return fn

        elif not has_modrm:
            if (fn := _compile_no_modrm_decoder(mn, roles, opreg_regs, imm_unpack, rel_unpack)) is not None:
                return fn

    return _compile_general_decoder(
        mn,
        roles,
        has_modrm,
        suffix,
        suffix_len,
        reg_regs,
        rm_regs,
        opreg_regs,
        imm_unpack,
        rel_unpack,
    )


def _mandatory_prefix(enc: Amd64Encoding) -> int | None:
    for p in enc.prefixes:
        if p in (0x66, 0xf2, 0xf3) and not (p == 0x66 and enc.opsize16):
            return p
    return None


def _build_decode_tables() -> tuple[
    tuple[tuple[_DecodeCandidate, ...], ...],
    tuple[tuple[_DecodeCandidate, ...], ...],
]:
    t1: list[list[_DecodeCandidate]] = [[] for _ in range(256)]
    t0f: list[list[_DecodeCandidate]] = [[] for _ in range(256)]

    for enc in sorted(AMD64_INSTRUCTION_SPECS, key=lambda e: -e.priority):
        mand = _mandatory_prefix(enc)
        rw = int(enc.rex_w) << 3
        o16 = int(enc.opsize16)
        if mand == 0xf2:
            state_mask = 0b1011
            state_want = rw | 0b0010 | o16
        elif mand == 0xf3:
            state_mask = 0b1101
            state_want = rw | 0b0100 | o16
        elif mand == 0x66:
            state_mask = 0b1111
            state_want = rw | 0b0001
        else:
            state_mask = 0b1111
            state_want = rw | o16

        modrm_ext = -1 if enc.modrm_ext is None else enc.modrm_ext
        sfx = bytes(enc.suffix)
        cand: _DecodeCandidate = (
            state_mask,
            state_want,
            modrm_ext,
            enc.forbid_rex_b,
            enc.require_mod_reg,
            sfx,
            len(sfx),
            _compile_decoder(enc),
        )

        has_opreg = any(type(r) is OpRegRole for r in enc.roles)
        if len(enc.opcode) == 1:
            b0 = enc.opcode[0]
            if has_opreg:
                base = b0 & 0xf8
                for r in range(8):
                    t1[base | r].append(cand)
            else:
                t1[b0].append(cand)
        else:
            b1 = enc.opcode[1]
            if has_opreg:
                base = b1 & 0xf8
                for r in range(8):
                    t0f[base | r].append(cand)
            else:
                t0f[b1].append(cand)

    return (
        tuple(tuple(v) for v in t1),
        tuple(tuple(v) for v in t0f),
    )


_DECODE_1BYTE, _DECODE_0F = _build_decode_tables()


##


def decode_amd64_instruction(data: bytes, pos: int = 0) -> _Decoded:  # noqa: C901
    start = pos
    n = len(data)

    pfx = 0
    if pos < n:
        if (bit := _PREFIX_BITS[data[pos]]):
            pfx = bit
            pos += 1
            while pos < n and (bit := _PREFIX_BITS[data[pos]]):
                pfx |= bit
                pos += 1

    rex_w = 0
    rex_r = 0
    rex_x = 0
    rex_b = 0
    if pos < n:
        b = data[pos]
        if 0x40 <= b <= 0x4f:
            rex_w = (b >> 3) & 1
            rex_r = (b >> 2) & 1
            rex_x = (b >> 1) & 1
            rex_b = b & 1
            pos += 1

    if pos >= n:
        raise DecodingError('truncated opcode')
    b0 = data[pos]
    pos += 1
    if b0 == 0x0f:
        if pos >= n:
            raise DecodingError('truncated 0f opcode')
        b1 = data[pos]
        pos += 1
        candidates = _DECODE_0F[b1]
        last_op = b1
    else:
        candidates = _DECODE_1BYTE[b0]
        last_op = b0

    if not candidates:
        raise DecodingError(f'unknown opcode at offset {start}: {bytes(data[start:pos]).hex()}')

    state = (pfx & 7) | (rex_w << 3)
    modrm_byte = data[pos] if pos < n else -1
    modrm_reg = (modrm_byte >> 3) & 0b111 if modrm_byte >= 0 else -1
    modrm_is_reg = (modrm_byte & 0xc0) == 0xc0 if modrm_byte >= 0 else False

    for state_mask, state_want, modrm_ext, forbid_rex_b, require_mod_reg, suffix, suffix_len, dec_fn in candidates:
        if (state & state_mask) != state_want:
            continue
        if modrm_ext >= 0 and modrm_reg >= 0 and modrm_ext != modrm_reg:
            continue
        if forbid_rex_b and rex_b:
            continue
        if require_mod_reg and not modrm_is_reg:
            continue
        if suffix_len and data[pos:pos + suffix_len] != suffix:
            continue
        dec = dec_fn(data, start, pos, n, last_op, rex_r, rex_x, rex_b, bool(pfx & 8))
        if pfx & (32 | 64):
            seg = Amd64Segment.FS if (pfx & 32) else Amd64Segment.GS
            inst = dec.inst
            ops = tuple(
                Amd64Memory(o.base, o.index, o.scale, o.disp, seg) if isinstance(o, Amd64Memory) else o
                for o in inst.operands
            )
            return _Decoded(Amd64Instruction(inst.mnemonic, ops, lock=inst.lock), dec.length)
        return dec

    op_hex = f'0f{last_op:02x}' if b0 == 0x0f else f'{b0:02x}'
    raise DecodingError(f'no form matches opcode {op_hex} (prefixes/rex/digit mismatch)')


def decode_amd64_word(data: bytes) -> Amd64Instruction:
    dec = decode_amd64_instruction(data, 0)
    if dec.length != len(data):
        raise DecodingError(f'trailing bytes after instruction: consumed {dec.length} of {len(data)}')
    return dec.inst
