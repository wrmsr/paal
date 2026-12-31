"""
Specialized amd64 form compilation and general byte assembly.

Builds pre-assembled prefix/REX/opcode heads (`Amd64Form`) and compiles per-arity `(mnemonic, operand-kinds)` entries
into tight specialized encoder closures that avoid generic role/field dispatch on the hot encode path.
"""
import itertools
import struct
import typing as ta

from ....utils import check
from ...errors import EncodingError
from ...labels import Label
from ...relocations import Relocation
from ...relocations import SymbolRef
from ...relocations import SymbolRefModifier
from .addressing import memory_rm
from .addressing import memory_rm_bytes
from .forms import AccRole
from .forms import Amd64Encoding
from .forms import EncodeFields
from .forms import FixedImmRole
from .forms import FixedRegRole
from .forms import ImmRole
from .forms import OperandRole
from .forms import OpRegRole
from .forms import RegRole
from .forms import RelRole
from .forms import RmRole
from .forms import VexRole
from .operands import Amd64Memory
from .registers import Amd64Register
from .registers import Amd64RegisterClass
from .relocationkinds import Amd64RelocationKind
from .specs import AMD64_SPECS_BY_MNEMONIC


Kind: ta.TypeAlias = int | type
Encoded: ta.TypeAlias = tuple[bytes, tuple[Relocation, ...]]
Enc1: ta.TypeAlias = ta.Callable[[ta.Any], Encoded | None]
Enc2: ta.TypeAlias = ta.Callable[[ta.Any, ta.Any], Encoded | None]
Enc3: ta.TypeAlias = ta.Callable[[ta.Any, ta.Any, ta.Any], Encoded | None]
Cand1: ta.TypeAlias = tuple[tuple[tuple[int, ta.Callable[[ta.Any], bool]], ...], 'Amd64Form']
Cand2: ta.TypeAlias = tuple[tuple[tuple[int, ta.Callable[[ta.Any], bool]], ...], 'Amd64Form']
Cand3: ta.TypeAlias = tuple[tuple[tuple[int, ta.Callable[[ta.Any], bool]], ...], 'Amd64Form']
Amd64MnemEntry: ta.TypeAlias = tuple[
    tuple[tuple['Amd64Form', ...], ...],
    Encoded | None,
    dict[Kind, Enc1],
    dict[tuple[Kind, Kind], Enc2],
    dict[tuple[Kind, Kind, Kind], Enc3],
]


##


BYTES: tuple[bytes, ...] = tuple(bytes([b]) for b in range(256))
_PACK_U16 = struct.Struct('<H').pack
_PACK_U32 = struct.Struct('<I').pack
_PACK_U64 = struct.Struct('<Q').pack
_PACK_B_U32 = struct.Struct('<BI').pack
_ZERO_BYTES: ta.Mapping[int, bytes] = frozendict({
    1: b'\x00',
    2: b'\x00\x00',
    4: b'\x00\x00\x00\x00',
    8: b'\x00' * 8,
})

GPR = Amd64RegisterClass.GPR
XMM = Amd64RegisterClass.XMM
YMM = Amd64RegisterClass.YMM
XMM_KIND = 129  # distinct from valid GPR widths (8, 16, 32, 64)
YMM_KIND = 257  # distinct from GPR widths and XMM_KIND


class Amd64Form(ta.NamedTuple):
    enc: Amd64Encoding
    matchers: tuple[ta.Callable[[ta.Any], bool], ...]
    encoders: tuple[ta.Callable[[ta.Any, EncodeFields], None], ...]
    has_slots: bool
    reg_i: int
    rm_i: int
    opcode_reg_i: int
    imm_i: int
    rel_i: int
    prefixes: bytes
    rex: int
    opcode: bytes
    has_modrm: bool
    modrm_ext: int
    imm_size: int
    suffix: bytes
    tail: ImmRole | RelRole | None
    tail_kind: int  # 0=none, 1=ImmRole, 2=RelRole
    tail_size: int
    can_need_rex: bool
    no_rex_head: bytes
    rex_heads: tuple[bytes, ...]
    opreg_heads: tuple[bytes, ...]
    opreg_rex_heads: tuple[bytes, ...]
    fixed_bytes: bytes


def _extract_slots(enc: Amd64Encoding) -> tuple[
    bool,
    int,
    int,
    int,
    int,
    int,
]:
    if enc.vex_map:
        return False, -1, -1, -1, -1, -1

    reg_i = -1
    rm_i = -1
    opcode_reg_i = -1
    imm_i = -1
    rel_i = -1

    for i, role in enumerate(enc.roles):
        if type(role) is RegRole:
            if reg_i >= 0:
                return False, -1, -1, -1, -1, -1
            reg_i = i

        elif type(role) is RmRole:
            if rm_i >= 0:
                return False, -1, -1, -1, -1, -1
            rm_i = i

        elif type(role) is OpRegRole:
            if opcode_reg_i >= 0:
                return False, -1, -1, -1, -1, -1
            opcode_reg_i = i

        elif type(role) is ImmRole:
            if (role.opsize and role.opsize < role.size * 8) or imm_i >= 0:
                return False, -1, -1, -1, -1, -1
            imm_i = i

        elif type(role) is RelRole:
            if rel_i >= 0:
                return False, -1, -1, -1, -1, -1
            rel_i = i

        elif type(role) in (AccRole, FixedRegRole, FixedImmRole):
            continue

        else:
            return False, -1, -1, -1, -1, -1

    return True, reg_i, rm_i, opcode_reg_i, imm_i, rel_i


def build_form(enc: Amd64Encoding) -> Amd64Form:
    tail: ImmRole | RelRole | None = None
    tail_kind = 0
    tail_size = 0
    for role in enc.roles:
        if isinstance(role, ImmRole):
            tail = role
            tail_kind = 1
            tail_size = role.size
            break
        if isinstance(role, RelRole):
            tail = role
            tail_kind = 2
            tail_size = role.size
            break

    has_slots, reg_i, rm_i, opcode_reg_i, imm_i, rel_i = _extract_slots(enc)
    prefixes = bytes(enc.prefixes)
    rex = 0x40 | (int(enc.rex_w) << 3)
    opcode = bytes(enc.opcode)
    suffix = bytes(enc.suffix)
    has_modrm = enc.has_modrm
    can_need_rex = any(
        isinstance(r, (RegRole, RmRole, OpRegRole)) and r.cls is GPR and r.width == 8
        for r in enc.roles
    )

    no_rex_head = prefixes + opcode
    rex_heads = tuple(prefixes + BYTES[0x40 | r] + opcode for r in range(16))

    opreg_heads: tuple[bytes, ...] = ()
    opreg_rex_heads: tuple[bytes, ...] = ()
    if opcode_reg_i >= 0:
        op_pfx = opcode[:-1]
        op_last = opcode[-1]
        heads: list[bytes] = []
        rheads: list[bytes] = []
        for r in range(16):
            rex_r = rex | ((r >> 3) & 1)
            op_b = op_pfx + BYTES[op_last | (r & 0b111)]
            heads.append(prefixes + (BYTES[rex_r] if rex_r != 0x40 else b'') + op_b)
            rheads.append(prefixes + BYTES[rex_r] + op_b)
        opreg_heads = tuple(heads)
        opreg_rex_heads = tuple(rheads)

    fixed_bytes = (rex_heads[rex & 0xf] if rex != 0x40 else no_rex_head) + suffix

    return Amd64Form(
        enc,
        tuple(role.matches for role in enc.roles),
        tuple(role.encode for role in enc.roles),
        has_slots,
        reg_i,
        rm_i,
        opcode_reg_i,
        imm_i,
        rel_i,
        prefixes,
        rex,
        opcode,
        has_modrm,
        enc.modrm_ext or 0,
        enc.imm_size,
        suffix,
        tail,
        tail_kind,
        tail_size,
        can_need_rex,
        no_rex_head,
        rex_heads,
        opreg_heads,
        opreg_rex_heads,
        fixed_bytes,
    )


def _build_forms_for(specs: ta.Sequence[Amd64Encoding]) -> tuple[tuple[Amd64Form, ...], ...]:
    forms = [build_form(enc) for enc in specs]
    return tuple(
        tuple(f for f in forms if len(f.matchers) == n)
        for n in range(max(len(f.matchers) for f in forms) + 1)
    )


##
# General byte assembly (used by the `_forms` fallback and uncommon specialized shapes).


def _pack_imm(v: int, size: int) -> bytes:
    if size == 1:
        return BYTES[v & 0xff]
    if size == 4:
        return _PACK_U32(v & 0xffffffff)
    if size == 8:
        return _PACK_U64(v & 0xffffffffffffffff)
    if size == 2:
        return _PACK_U16(v & 0xffff)
    return (v & ((1 << (size * 8)) - 1)).to_bytes(size, 'little')


def assemble_general(  # noqa: C901
        form: Amd64Form,
        operands: ta.Sequence[ta.Any],
        lock: bool,
        *,
        emit_seg: bool = True,
) -> tuple[bytes, tuple[Relocation, ...]]:
    enc = form.enc
    prefixes = form.prefixes
    rex = form.rex
    opcode = form.opcode
    has_modrm = form.has_modrm
    modrm_ext = form.modrm_ext
    imm_size = form.imm_size
    suffix = form.suffix
    tail = form.tail

    fields = EncodeFields()
    for encode, op in zip(form.encoders, operands):
        encode(op, fields)
    reg_num = fields.reg_num
    rm = fields.rm
    opcode_reg = fields.opcode_reg
    vex_num = fields.vex_num
    imm = fields.imm
    imm_symbol = fields.imm_symbol
    rel = fields.rel

    rm_blob = b''
    rm_reloc: Relocation | None = None
    seg_byte = b''
    vex_pp = enc.vex_pp
    rex_r = 0
    rex_x = 0
    rex_b = 0
    if has_modrm:
        if reg_num is None:
            reg_num = modrm_ext
        if isinstance(rm, Amd64Register):
            number = rm.number
            if enc.vex_alt_op >= 0 and number >= 8 and reg_num < 8:
                reg_num, number = number, reg_num
                opcode = BYTES[enc.vex_alt_op]
                if enc.vex_alt_pp >= 0:
                    vex_pp = enc.vex_alt_pp
            elif (
                enc.vex_commute and
                number >= 8 and
                vex_num is not None and
                vex_num < 8 and
                enc.vex_map == 1 and
                enc.vex_w == 0
            ):
                number, vex_num = vex_num, number
            rex_r = (reg_num >> 3) & 1
            rex_b = (number >> 3) & 1
            rm_blob = BYTES[0xc0 | ((reg_num & 0b111) << 3) | (number & 0b111)]

        elif isinstance(rm, Amd64Memory):
            rex_r = (reg_num >> 3) & 1
            if emit_seg and rm.segment is not None:
                seg_byte = BYTES[rm.segment.value]
            mrm = memory_rm(rm, imm_size)
            rex_x = mrm[0]
            rex_b = mrm[1]
            rm_blob = BYTES[(mrm[2] << 6) | ((reg_num & 0b111) << 3) | mrm[3]]
            if mrm[4] is not None:
                rm_blob += BYTES[mrm[4]]
            rm_blob += mrm[5]
            rm_reloc = mrm[6]

        else:
            raise EncodingError(f'{enc.mnemonic}: form requires an r/m operand')

    elif opcode_reg is not None:
        rex_b = (opcode_reg >> 3) & 1

    if enc.vex_map:
        if lock:
            raise EncodingError(f'{enc.mnemonic}: lock prefix invalid on VEX instruction')
        vv = vex_num if vex_num is not None else 0
        if enc.vex_map == 1 and enc.vex_w == 0 and rex_x == 0 and rex_b == 0:
            vex_bytes = bytes((
                0xc5,
                ((rex_r ^ 1) << 7) | ((vv ^ 0xf) << 3) | (enc.vex_l << 2) | vex_pp,
            ))
        else:
            vex_bytes = bytes((
                0xc4,
                ((rex_r ^ 1) << 7) | ((rex_x ^ 1) << 6) | ((rex_b ^ 1) << 5) | enc.vex_map,
                (enc.vex_w << 7) | ((vv ^ 0xf) << 3) | (enc.vex_l << 2) | vex_pp,
            ))
        out = seg_byte + vex_bytes + opcode

    else:
        rex |= (rex_r << 2) | (rex_x << 1) | rex_b
        emit_rex = rex != 0x40
        if not emit_rex:
            for op in operands:
                if isinstance(op, Amd64Register) and op.needs_rex:
                    emit_rex = True
                    break

        if opcode_reg is not None:
            opcode = opcode[:-1] + BYTES[opcode[-1] | (opcode_reg & 0b111)]

        out = (b'\xf0' if lock else b'') + seg_byte + prefixes
        if emit_rex:
            out += BYTES[rex]
        out += opcode

    relocations: tuple[Relocation, ...] = ()
    if rm_reloc is not None:
        relocations = (rm_reloc.shifted(len(out)),)

    out += rm_blob
    out += suffix

    if tail is not None:
        size = tail.size

        if isinstance(tail, ImmRole):
            if imm_symbol is not None:
                raise EncodingError('symbolic immediates are not yet supported')
            out += _pack_imm(check.not_none(imm), size)

        else:
            if isinstance(rel, Label):
                raise EncodingError('branches to labels must be assembled, not directly encoded')

            if isinstance(rel, SymbolRef):
                if rel.modifier is SymbolRefModifier.PLT:
                    kind = Amd64RelocationKind.PLT32
                elif rel.modifier is SymbolRefModifier.PLAIN:
                    kind = Amd64RelocationKind.PC32
                else:
                    raise EncodingError(f'unsupported branch symbol modifier: {rel.modifier.name}')
                relocations += (Relocation(len(out), kind, rel.name, rel.addend - size),)
                out += _ZERO_BYTES[size]

            else:
                out += _pack_imm(check.isinstance(rel, int), size)

    return out, relocations


##
# Per-arity specialized encoder compilation.


def _register_kind(cls: Amd64RegisterClass, width: int) -> int | None:
    if cls is GPR and width in (8, 16, 32, 64):
        return width
    if cls is XMM and width == 128:
        return XMM_KIND
    if cls is YMM and width == 256:
        return YMM_KIND
    return None


def _role_kinds(role: OperandRole) -> ta.Mapping[Kind | None, bool] | None:
    if type(role) is RegRole or type(role) is OpRegRole or type(role) is VexRole:
        return {_register_kind(role.cls, role.width): True}
    if type(role) is RmRole:
        return {
            **({_register_kind(role.cls, role.width): True} if role.reg_ok else {}),
            **({Amd64Memory: True} if role.mem_ok else {}),
        }
    if type(role) is ImmRole or type(role) is FixedImmRole:
        return {int: False}
    if type(role) is RelRole:
        return {int: False, **({SymbolRef: True, Label: True} if role.allow_symbol else {})}
    if type(role) is AccRole:
        return {_register_kind(GPR, role.width): False}
    if type(role) is FixedRegRole and type(role.register) is Amd64Register:
        return {_register_kind(role.register.cls, role.register.width): False}
    return None


def _make_imm_eq_matcher(lo: int, hi: int) -> ta.Callable[[ta.Any], bool]:
    def match(v: int) -> bool:
        return lo <= v < hi

    return match


def _make_imm_ext_matcher(lo: int, hi: int, uo_lo: int, uo: int) -> ta.Callable[[ta.Any], bool]:
    def match(v: int) -> bool:
        return (lo <= v < hi) or (uo_lo <= v < uo)

    return match


def _match_acc(v: ta.Any) -> bool:
    return v.number == 0


def _make_fixed_reg_matcher(reg: Amd64Register) -> ta.Callable[[ta.Any], bool]:
    def match(v: ta.Any) -> bool:
        return v is reg

    return match


def _make_fixed_imm_matcher(val: int) -> ta.Callable[[ta.Any], bool]:
    def match(v: ta.Any) -> bool:
        return v == val

    return match


def _fast_matcher(role: OperandRole) -> ta.Callable[[ta.Any], bool]:
    if type(role) is ImmRole:
        bits = role.size * 8
        ob = role.opsize or bits
        hb = 1 << (bits - 1)
        ub = 1 << bits
        if ob == bits:
            return _make_imm_eq_matcher(-hb, ub)
        if ob > bits:
            uo = 1 << ob
            return _make_imm_ext_matcher(-hb, hb if role.signed else ub, uo - hb, uo)
        return role.matches

    if type(role) is RelRole:
        h = 1 << (role.size * 8 - 1)
        return _make_imm_eq_matcher(-h, h)

    if type(role) is AccRole:
        return _match_acc

    if type(role) is FixedRegRole:
        return _make_fixed_reg_matcher(role.register)

    if type(role) is FixedImmRole:
        return _make_fixed_imm_matcher(role.value)

    return role.matches


def _compile_form1(form: Amd64Form, k0: Kind) -> Enc1:  # noqa: C901
    if not form.has_slots or form.suffix:
        def enc_fallback(o0):
            return assemble_general(form, (o0,), False, emit_seg=False)

        return enc_fallback

    rex_heads = form.rex_heads
    no_rex_head = form.no_rex_head
    rex_w = form.rex != 0x40
    tail_kind = form.tail_kind

    if form.opcode_reg_i == 0 and tail_kind == 0:
        opreg_heads = form.opreg_heads
        if not form.can_need_rex:
            def enc_opreg(o0):
                return opreg_heads[o0.number], ()

            return enc_opreg
        opreg_rex_heads = form.opreg_rex_heads

        def enc_opreg_rex(o0):
            return (opreg_rex_heads if o0.needs_rex else opreg_heads)[o0.number], ()

        return enc_opreg_rex

    if form.has_modrm and form.reg_i < 0 and tail_kind == 0:
        ext = form.modrm_ext

        if k0 is Amd64Memory:
            if rex_w:
                def enc_m1_w(o0):
                    rex_xb, rm_blob, rm_reloc = memory_rm_bytes(o0, ext, 0)
                    head = rex_heads[8 | rex_xb]
                    if rm_reloc is None:
                        return head + rm_blob, ()
                    return head + rm_blob, (rm_reloc.shifted(len(head)),)

                return enc_m1_w

            def enc_m1(o0):
                rex_xb, rm_blob, rm_reloc = memory_rm_bytes(o0, ext, 0)
                head = rex_heads[rex_xb] if rex_xb else no_rex_head
                if rm_reloc is None:
                    return head + rm_blob, ()
                return head + rm_blob, (rm_reloc.shifted(len(head)),)

            return enc_m1

        base_modrm = 0xc0 | (ext << 3)

        if rex_w:
            def enc_r1_w(o0):
                n = o0.number
                return rex_heads[8 | ((n >> 3) & 1)] + BYTES[base_modrm | (n & 7)], ()

            return enc_r1_w

        if not form.can_need_rex:
            def enc_r1(o0):
                n = o0.number
                return (rex_heads[1] if n & 8 else no_rex_head) + BYTES[base_modrm | (n & 7)], ()

            return enc_r1

        def enc_r1_8(o0):
            n = o0.number
            head = rex_heads[1] if n & 8 else (rex_heads[0] if o0.needs_rex else no_rex_head)
            return head + BYTES[base_modrm | (n & 7)], ()

        return enc_r1_8

    if not form.has_modrm and form.opcode_reg_i < 0 and tail_kind == 2:
        ts = form.tail_size
        head = rex_heads[form.rex & 0xf] if rex_w else no_rex_head
        head_len = len(head)
        if k0 is SymbolRef:
            zero_b = head + _ZERO_BYTES[ts]

            def enc_rel_sym(o0):
                mod = o0.modifier
                if mod is SymbolRefModifier.PLT:
                    kind = Amd64RelocationKind.PLT32
                elif mod is SymbolRefModifier.PLAIN:
                    kind = Amd64RelocationKind.PC32
                else:
                    raise EncodingError(f'unsupported branch symbol modifier: {mod.name}')
                return zero_b, (Relocation(head_len, kind, o0.name, o0.addend - ts),)

            return enc_rel_sym

        if k0 is int:
            if ts == 4:
                def enc_rel_i4(o0):
                    return head + _PACK_U32(o0 & 0xffffffff), ()

                return enc_rel_i4

            if ts == 1:
                def enc_rel_i1(o0):
                    return head + BYTES[o0 & 0xff], ()

                return enc_rel_i1

    def enc_gen(o0):
        return assemble_general(form, (o0,), False, emit_seg=False)

    return enc_gen


def _compile_form2_reg_reg(
        rex_heads: tuple[bytes, ...],
        no_rex_head: bytes,
        rex_w: bool,
        can_need_rex: bool,
        reg_i: int,
) -> Enc2:
    if reg_i == 0:
        if rex_w:
            def enc_rr_01_w(o0, o1):
                rn = o0.number
                mn = o1.number
                return (
                    rex_heads[8 | (((rn >> 3) & 1) << 2) | ((mn >> 3) & 1)] +
                    BYTES[0xc0 | ((rn & 7) << 3) | (mn & 7)]
                ), ()

            return enc_rr_01_w

        if not can_need_rex:
            def enc_rr_01(o0, o1):
                rn = o0.number
                mn = o1.number
                r = (((rn >> 3) & 1) << 2) | ((mn >> 3) & 1)
                return (
                    (rex_heads[r] if r else no_rex_head) +
                    BYTES[0xc0 | ((rn & 7) << 3) | (mn & 7)]
                ), ()

            return enc_rr_01

        def enc_rr_01_8(o0, o1):
            rn = o0.number
            mn = o1.number
            r = (((rn >> 3) & 1) << 2) | ((mn >> 3) & 1)
            head = rex_heads[r] if r else (rex_heads[0] if (o0.needs_rex or o1.needs_rex) else no_rex_head)
            return head + BYTES[0xc0 | ((rn & 7) << 3) | (mn & 7)], ()

        return enc_rr_01_8

    # reg_i == 1, rm_i == 0
    if rex_w:
        def enc_rr_10_w(o0, o1):
            rn = o1.number
            mn = o0.number
            return (
                rex_heads[8 | (((rn >> 3) & 1) << 2) | ((mn >> 3) & 1)] +
                BYTES[0xc0 | ((rn & 7) << 3) | (mn & 7)]
            ), ()

        return enc_rr_10_w

    if not can_need_rex:
        def enc_rr_10(o0, o1):
            rn = o1.number
            mn = o0.number
            r = (((rn >> 3) & 1) << 2) | ((mn >> 3) & 1)
            return (
                (rex_heads[r] if r else no_rex_head) +
                BYTES[0xc0 | ((rn & 7) << 3) | (mn & 7)]
            ), ()

        return enc_rr_10

    def enc_rr_10_8(o0, o1):
        rn = o1.number
        mn = o0.number
        r = (((rn >> 3) & 1) << 2) | ((mn >> 3) & 1)
        head = rex_heads[r] if r else (rex_heads[0] if (o0.needs_rex or o1.needs_rex) else no_rex_head)
        return head + BYTES[0xc0 | ((rn & 7) << 3) | (mn & 7)], ()

    return enc_rr_10_8


def _compile_form2_reg_mem(
        rex_heads: tuple[bytes, ...],
        no_rex_head: bytes,
        rex_w: bool,
        can_need_rex: bool,
        rm_i: int,
) -> Enc2:
    if rm_i == 0:
        if rex_w:
            def enc_mr_w(o0, o1):
                rn = o1.number
                rex_xb, rm_blob, rm_reloc = memory_rm_bytes(o0, rn & 7, 0)
                head = rex_heads[8 | (((rn >> 3) & 1) << 2) | rex_xb]
                if rm_reloc is None:
                    return head + rm_blob, ()
                return head + rm_blob, (rm_reloc.shifted(len(head)),)

            return enc_mr_w

        if not can_need_rex:
            def enc_mr(o0, o1):
                rn = o1.number
                rex_xb, rm_blob, rm_reloc = memory_rm_bytes(o0, rn & 7, 0)
                r = (((rn >> 3) & 1) << 2) | rex_xb
                head = rex_heads[r] if r else no_rex_head
                if rm_reloc is None:
                    return head + rm_blob, ()
                return head + rm_blob, (rm_reloc.shifted(len(head)),)

            return enc_mr

        def enc_mr_8(o0, o1):
            rn = o1.number
            rex_xb, rm_blob, rm_reloc = memory_rm_bytes(o0, rn & 7, 0)
            r = (((rn >> 3) & 1) << 2) | rex_xb
            head = rex_heads[r] if r else (rex_heads[0] if o1.needs_rex else no_rex_head)
            if rm_reloc is None:
                return head + rm_blob, ()
            return head + rm_blob, (rm_reloc.shifted(len(head)),)

        return enc_mr_8

    # rm_i == 1, reg_i == 0
    if rex_w:
        def enc_rm_w(o0, o1):
            rn = o0.number
            rex_xb, rm_blob, rm_reloc = memory_rm_bytes(o1, rn & 7, 0)
            head = rex_heads[8 | (((rn >> 3) & 1) << 2) | rex_xb]
            if rm_reloc is None:
                return head + rm_blob, ()
            return head + rm_blob, (rm_reloc.shifted(len(head)),)

        return enc_rm_w

    if not can_need_rex:
        def enc_rm(o0, o1):
            rn = o0.number
            rex_xb, rm_blob, rm_reloc = memory_rm_bytes(o1, rn & 7, 0)
            r = (((rn >> 3) & 1) << 2) | rex_xb
            head = rex_heads[r] if r else no_rex_head
            if rm_reloc is None:
                return head + rm_blob, ()
            return head + rm_blob, (rm_reloc.shifted(len(head)),)

        return enc_rm

    def enc_rm_8(o0, o1):
        rn = o0.number
        rex_xb, rm_blob, rm_reloc = memory_rm_bytes(o1, rn & 7, 0)
        r = (((rn >> 3) & 1) << 2) | rex_xb
        head = rex_heads[r] if r else (rex_heads[0] if o0.needs_rex else no_rex_head)
        if rm_reloc is None:
            return head + rm_blob, ()
        return head + rm_blob, (rm_reloc.shifted(len(head)),)

    return enc_rm_8


def _compile_form2_imm_rm(
        form: Amd64Form,
        k1: Kind,
        rex_heads: tuple[bytes, ...],
        no_rex_head: bytes,
        rex_w: bool,
        can_need_rex: bool,
) -> Enc2 | None:
    ext = form.modrm_ext
    ts = form.tail_size

    if k1 is not Amd64Memory:
        base_modrm = 0xc0 | (ext << 3)
        if ts == 1:
            if rex_w:
                def enc_ir1_w(o0, o1):
                    n = o1.number
                    return rex_heads[8 | ((n >> 3) & 1)] + bytes((base_modrm | (n & 7), o0 & 0xff)), ()

                return enc_ir1_w

            if not can_need_rex:
                def enc_ir1(o0, o1):
                    n = o1.number
                    return (
                        (rex_heads[1] if n & 8 else no_rex_head) +
                        bytes((base_modrm | (n & 7), o0 & 0xff))
                    ), ()

                return enc_ir1

        elif ts == 4:
            if rex_w:
                def enc_ir4_w(o0, o1):
                    n = o1.number
                    return (
                        rex_heads[8 | ((n >> 3) & 1)] +
                        _PACK_B_U32(base_modrm | (n & 7), o0 & 0xffffffff)
                    ), ()

                return enc_ir4_w

            if not can_need_rex:
                def enc_ir4(o0, o1):
                    n = o1.number
                    return (
                        (rex_heads[1] if n & 8 else no_rex_head) +
                        _PACK_B_U32(base_modrm | (n & 7), o0 & 0xffffffff)
                    ), ()

                return enc_ir4

        return None

    if ts == 1:
        if rex_w:
            def enc_im1_w(o0, o1):
                rex_xb, rm_blob, rm_reloc = memory_rm_bytes(o1, ext, 1)
                head = rex_heads[8 | rex_xb]
                out = head + rm_blob + BYTES[o0 & 0xff]
                if rm_reloc is None:
                    return out, ()
                return out, (rm_reloc.shifted(len(head)),)

            return enc_im1_w

        def enc_im1(o0, o1):
            rex_xb, rm_blob, rm_reloc = memory_rm_bytes(o1, ext, 1)
            head = rex_heads[rex_xb] if rex_xb else no_rex_head
            out = head + rm_blob + BYTES[o0 & 0xff]
            if rm_reloc is None:
                return out, ()
            return out, (rm_reloc.shifted(len(head)),)

        return enc_im1

    if ts == 4:
        if rex_w:
            def enc_im4_w(o0, o1):
                rex_xb, rm_blob, rm_reloc = memory_rm_bytes(o1, ext, 4)
                head = rex_heads[8 | rex_xb]
                out = head + rm_blob + _PACK_U32(o0 & 0xffffffff)
                if rm_reloc is None:
                    return out, ()
                return out, (rm_reloc.shifted(len(head)),)

            return enc_im4_w

        def enc_im4(o0, o1):
            rex_xb, rm_blob, rm_reloc = memory_rm_bytes(o1, ext, 4)
            head = rex_heads[rex_xb] if rex_xb else no_rex_head
            out = head + rm_blob + _PACK_U32(o0 & 0xffffffff)
            if rm_reloc is None:
                return out, ()
            return out, (rm_reloc.shifted(len(head)),)

        return enc_im4

    return None


def _compile_form2(form: Amd64Form, k0: Kind, k1: Kind) -> Enc2:
    if not form.has_slots or form.suffix:
        def enc_fallback(o0, o1):
            return assemble_general(form, (o0, o1), False, emit_seg=False)

        return enc_fallback

    rex_heads = form.rex_heads
    no_rex_head = form.no_rex_head
    rex_w = form.rex != 0x40
    tail_kind = form.tail_kind
    has_modrm = form.has_modrm
    can_need_rex = form.can_need_rex

    if has_modrm:
        reg_i = form.reg_i
        rm_i = form.rm_i
        if tail_kind == 0 and reg_i >= 0:
            rm_is_mem = (k1 is Amd64Memory) if rm_i == 1 else (k0 is Amd64Memory)
            if not rm_is_mem:
                return _compile_form2_reg_reg(rex_heads, no_rex_head, rex_w, can_need_rex, reg_i)
            return _compile_form2_reg_mem(rex_heads, no_rex_head, rex_w, can_need_rex, rm_i)

        if tail_kind == 1 and reg_i < 0 and rm_i == 1 and form.imm_i == 0:
            if (fn := _compile_form2_imm_rm(form, k1, rex_heads, no_rex_head, rex_w, can_need_rex)) is not None:
                return fn

    if form.opcode_reg_i == 1 and tail_kind == 1 and form.imm_i == 0 and not can_need_rex:
        opreg_heads = form.opreg_heads
        ts = form.tail_size

        if ts == 4:
            def enc_opreg_i4(o0, o1):
                return opreg_heads[o1.number] + _PACK_U32(o0 & 0xffffffff), ()

            return enc_opreg_i4

        if ts == 8:
            def enc_opreg_i8(o0, o1):
                return opreg_heads[o1.number] + _PACK_U64(o0 & 0xffffffffffffffff), ()

            return enc_opreg_i8

        if ts == 2:
            def enc_opreg_i2(o0, o1):
                return opreg_heads[o1.number] + _PACK_U16(o0 & 0xffff), ()

            return enc_opreg_i2

    if not has_modrm and form.opcode_reg_i < 0 and tail_kind == 1 and form.imm_i == 0:
        head = rex_heads[form.rex & 0xf] if rex_w else no_rex_head
        ts = form.tail_size

        if ts == 4:
            def enc_acc_i4(o0, o1):
                return head + _PACK_U32(o0 & 0xffffffff), ()

            return enc_acc_i4

        if ts == 1:
            def enc_acc_i1(o0, o1):
                return head + BYTES[o0 & 0xff], ()

            return enc_acc_i1

    def enc_gen(o0, o1):
        return assemble_general(form, (o0, o1), False, emit_seg=False)

    return enc_gen


def _compile_entry1(cands: list[Cand1], k0: Kind) -> Enc1:
    pruned: list[tuple[tuple[tuple[int, ta.Callable[[ta.Any], bool]], ...], Enc1]] = []
    for asked, form in cands:
        pruned.append((asked, _compile_form1(form, k0)))
        if not asked:
            break
    if len(pruned) == 1 and not pruned[0][0]:
        return pruned[0][1]
    items = tuple((asked[0][1] if asked else None, fn) for asked, fn in pruned)

    def dispatch1(o0):
        for pred, fn in items:
            if pred is None or pred(o0):
                return fn(o0)
        return None

    return dispatch1


def _compile_entry2(cands: list[Cand2], k0: Kind, k1: Kind) -> Enc2:
    pruned: list[tuple[tuple[tuple[int, ta.Callable[[ta.Any], bool]], ...], Enc2]] = []
    for asked, form in cands:
        pruned.append((asked, _compile_form2(form, k0, k1)))
        if not asked:
            break
    if len(pruned) == 1 and not pruned[0][0]:
        return pruned[0][1]

    # Common case: every guard inspects operand 0 (e.g. imm8 vs imm32 forms)
    if all(len(a) == 0 or (len(a) == 1 and a[0][0] == 0) for a, _ in pruned):
        items0 = tuple((a[0][1] if a else None, fn) for a, fn in pruned)

        def dispatch2_0(o0, o1):
            for pred, fn in items0:
                if pred is None or pred(o0):
                    return fn(o0, o1)
            return None

        return dispatch2_0

    items = tuple(pruned)

    def dispatch2(o0, o1):
        for asked, fn in items:
            ok = True
            for i, pred in asked:
                if not pred(o0 if i == 0 else o1):
                    ok = False
                    break
            if ok:
                return fn(o0, o1)

        return None

    return dispatch2


def _compile_entry3(cands: list[Cand3]) -> Enc3:
    pruned: list[Cand3] = []
    for cand in cands:
        pruned.append(cand)
        if not cand[0]:
            break
    items = tuple(pruned)

    def dispatch3(o0, o1, o2):
        ops = (o0, o1, o2)
        for asked, form in items:
            for i, pred in asked:
                if not pred(ops[i]):
                    break
            else:
                return assemble_general(form, ops, False, emit_seg=False)

        return None

    return dispatch3


def build_mnemonic_entry(mnemonic: str) -> Amd64MnemEntry | None:
    specs = AMD64_SPECS_BY_MNEMONIC.get(mnemonic)
    if specs is None:
        return None
    by_count = _build_forms_for(specs)

    raw0: list[Amd64Form] = []
    raw1: dict[Kind, list[Cand1]] = {}
    raw2: dict[tuple[Kind, Kind], list[Cand2]] = {}
    raw3: dict[tuple[Kind, Kind, Kind], list[Cand3]] = {}
    ok = True

    for form in itertools.chain.from_iterable(by_count):
        roles = form.enc.roles
        kinds = [_role_kinds(role) for role in roles]
        if any(k is None or None in k for k in kinds):
            ok = False
            break

        fast_matchers = tuple(_fast_matcher(role) for role in roles)
        n = len(roles)
        if n == 0:
            if form.has_slots and not form.has_modrm and form.opcode_reg_i < 0 and form.tail_kind == 0:
                raw0.append(form)
            continue

        for combo in itertools.product(*[ta.cast('ta.Mapping[Kind, bool]', k).items() for k in kinds]):
            asked = tuple((i, fast_matchers[i]) for i, (_, always) in enumerate(combo) if not always)
            if n == 1:
                raw1.setdefault(combo[0][0], []).append((asked, form))
            elif n == 2:
                raw2.setdefault((combo[0][0], combo[1][0]), []).append((asked, form))
            elif n == 3:
                raw3.setdefault((combo[0][0], combo[1][0], combo[2][0]), []).append((asked, form))

    if not ok:
        return (by_count, None, {}, {}, {})

    e0 = (raw0[0].fixed_bytes, ()) if raw0 else None
    e1 = {k0: _compile_entry1(c1, k0) for k0, c1 in raw1.items()}
    e2 = {kk: _compile_entry2(c2, kk[0], kk[1]) for kk, c2 in raw2.items()}
    e3 = {kk: _compile_entry3(c3) for kk, c3 in raw3.items()}
    return (by_count, e0, e1, e2, e3)
