"""
amd64 instruction encoding: pick the first table form whose roles match the operands, fill the structural fields, and
assemble the bytes (legacy prefixes, rex, opcode, modrm/sib/disp, immediate) - emitting relocations for symbolic
displacements, branch targets, and absolute symbol immediates.

The encoder walks the spec table through `_FORMS`: each form with what does not depend on the operands worked out once
(its fixed bytes, whether it has a ModRM, which operand goes where), the forms of a mnemonic grouped by operand count.
It mostly does not walk at all: the kinds of the operands (`_index`) say which forms could take them. An encoding is a
plain `(data, relocations)` pair until it is asked for as an EncodedAmd64Instruction: instances of classes are what
costs here, and one is encoded for every instruction assembled.
"""
import itertools
import typing as ta

from ...clean import defer_clean_warm
from ...clean import is_scratch_thread
from ...utils import check
from ..errors import EncodingError
from ..labels import Label
from ..relocations import Relocation
from ..relocations import SymbolRef
from ..relocations import SymbolRefModifier
from .addressing import memory_rm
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
from .instructions import Amd64Instruction
from .operands import Amd64Memory
from .operands import Amd64Operand
from .operands import Amd64Register
from .registers import Amd64RegisterClass
from .relocationkinds import Amd64RelocationKind
from .specs import AMD64_SPECS_BY_MNEMONIC


##


class EncodedAmd64Instruction(ta.NamedTuple):
    data: bytes
    relocations: tuple[Relocation, ...]


##


class _Slots(ta.NamedTuple):
    """Which operand each structural field of a form comes from (-1: none): what its roles' `encode`s would say."""

    reg: int         # ModRM.reg, a register's number
    rm: int          # the r/m slot
    opcode_reg: int  # the register in the opcode's low bits
    imm: int         # the immediate
    rel: int         # the branch displacement


class _Form(ta.NamedTuple):
    enc: Amd64Encoding
    matchers: tuple[ta.Callable[[ta.Any], bool], ...]              # each role's `matches`
    encoders: tuple[ta.Callable[[ta.Any, EncodeFields], None], ...]  # each role's `encode`
    slots: _Slots | None   # what the encoders would do, where that is known (`_slots`)
    prefixes: bytes
    rex: int               # the rex byte before the operands have their say: 0x40, with W where the form has it
    opcode: bytes
    has_modrm: bool
    modrm_ext: int         # ModRM.reg where no operand is in it
    imm_size: int
    suffix: bytes
    tail: ImmRole | RelRole | None  # the role whose immediate or branch displacement ends the instruction


def _slots(enc: Amd64Encoding) -> _Slots | None:
    """
    A form's slots, if its roles are all of the kinds whose `encode` is known here to do no more than put its operand
    in one - and none is put in twice, and the immediate's field is no wider than its operand size (so the field holds
    the operand's low bytes as they are). Of any other form, None: its roles' `encode`s are asked.
    """

    slots = {'reg': -1, 'rm': -1, 'opcode_reg': -1, 'imm': -1, 'rel': -1}
    for i, role in enumerate(enc.roles):
        if type(role) is RegRole:
            slot = 'reg'
        elif type(role) is RmRole:
            slot = 'rm'
        elif type(role) is OpRegRole:
            slot = 'opcode_reg'
        elif type(role) is ImmRole:
            if role.opsize and role.opsize < role.size * 8:
                return None
            slot = 'imm'
        elif type(role) is RelRole:
            slot = 'rel'
        elif type(role) in (AccRole, FixedRegRole, FixedImmRole):
            continue
        else:
            return None
        if slots[slot] >= 0:
            return None
        slots[slot] = i
    return _Slots(**slots)


def _form(enc: Amd64Encoding) -> _Form:
    tail: ImmRole | RelRole | None = None
    for role in enc.roles:
        if isinstance(role, (ImmRole, RelRole)):
            tail = role
            break
    return _Form(
        enc,
        tuple(role.matches for role in enc.roles),
        tuple(role.encode for role in enc.roles),
        _slots(enc),
        bytes(enc.prefixes),
        0x40 | (int(enc.rex_w) << 3),
        bytes(enc.opcode),
        enc.has_modrm,
        enc.modrm_ext or 0,
        enc.imm_size,
        bytes(enc.suffix),
        tail,
    )


def _build_forms() -> ta.Mapping[str, tuple[tuple[_Form, ...], ...]]:
    # by mnemonic, then by operand count: the forms to try, in the table's (priority) order
    out: dict[str, tuple[tuple[_Form, ...], ...]] = {}
    for mnemonic, specs in AMD64_SPECS_BY_MNEMONIC.items():
        forms = [_form(enc) for enc in specs]
        out[mnemonic] = tuple(
            tuple(f for f in forms if len(f.matchers) == n)
            for n in range(max(len(f.matchers) for f in forms) + 1)
        )
    return out


_FORMS: ta.Mapping[str, tuple[tuple[_Form, ...], ...]] = _build_forms()


##
# Which forms could take the operands, by the operands' kinds.
#
# An operand's kind is what a role can tell about it without looking at its value: for a register its class and width,
# otherwise its type. For the kinds of an instruction's operands, most forms of the mnemonic are out whatever the
# values are, and of the rest most roles are satisfied whatever they are: an index from the kinds to the forms left,
# each with the roles still to be asked, turns selection into a lookup and at most a check or two. Only the exact
# operand types have a kind; anything else - a subclass, a bool - is not in the index, and the forms are tried one by
# one as the table has them.


_GPR = Amd64RegisterClass.GPR
_XMM = Amd64RegisterClass.XMM

# a register's kind is a number (twice its width, plus one for an xmm); the other kinds are these
_KINDS_BY_TYPE: ta.Mapping[type, str] = {
    int: 'int',
    Amd64Memory: 'memory',
    SymbolRef: 'symbol',
    Label: 'label',
}


def _register_kind(cls: Amd64RegisterClass, width: int) -> int | None:
    if cls is _GPR:
        return width * 2
    if cls is _XMM:
        return width * 2 + 1
    return None


def _role_kinds(role: OperandRole) -> ta.Mapping[int | str | None, bool] | None:
    """
    The operand kinds a role can match, each with whether it matches every operand of the kind (or its `matches` is to
    be asked) - or None for a role that is not known here, of which nothing can be said.
    """

    if type(role) is RegRole or type(role) is OpRegRole:
        return {_register_kind(role.cls, role.width): True}
    if type(role) is RmRole:
        return {
            **({_register_kind(role.cls, role.width): True} if role.reg_ok else {}),
            **({'memory': True} if role.mem_ok else {}),
        }
    if type(role) is ImmRole or type(role) is FixedImmRole:
        return {'int': False}
    if type(role) is RelRole:
        return {'int': False, **({'symbol': True, 'label': True} if role.allow_symbol else {})}
    if type(role) is AccRole:
        return {_register_kind(_GPR, role.width): False}
    if type(role) is FixedRegRole and type(role.register) is Amd64Register:
        return {_register_kind(role.register.cls, role.register.width): False}
    return None


# a form that could take operands of some kinds, and its roles that are yet to say so: (operand index, `matches`)
_Candidate: ta.TypeAlias = tuple[tuple[tuple[int, ta.Callable[[ta.Any], bool]], ...], _Form]

_Index: ta.TypeAlias = ta.Mapping[tuple[int | str | None, ...], tuple[_Candidate, ...]]

# by mnemonic, built when a mnemonic is first encoded: at most the spec table's mnemonics, and the same whoever builds
_INDEXES: dict[str, _Index] = {}


def _build_index(by_count: ta.Sequence[ta.Sequence[_Form]]) -> _Index:
    index: dict[tuple[int | str | None, ...], list[_Candidate]] = {}
    for form in itertools.chain.from_iterable(by_count):
        kinds = [_role_kinds(role) for role in form.enc.roles]
        if any(k is None or None in k for k in kinds):
            # a role (or a register class) not known here: no index, the forms are tried as the table has them
            return {}
        for combo in itertools.product(*[ta.cast('ta.Mapping[int | str | None, bool]', k).items() for k in kinds]):
            candidate = (
                tuple((i, form.matchers[i]) for i, (_, always) in enumerate(combo) if not always),
                form,
            )
            index.setdefault(tuple(kind for kind, _ in combo), []).append(candidate)
    return {kinds: tuple(candidates) for kinds, candidates in index.items()}


def _warm_index(mnemonic: str) -> None:
    if mnemonic in _INDEXES:
        return
    by_count = _FORMS.get(mnemonic)
    if by_count is not None:
        _INDEXES.setdefault(mnemonic, _build_index(by_count))


def _index(mnemonic: str) -> _Index:
    idx = _INDEXES.get(mnemonic)
    if idx is not None:
        return idx
    by_count = _FORMS.get(mnemonic)
    if by_count is None:
        raise EncodingError(f'unknown amd64 mnemonic: {mnemonic!r}')
    built = _build_index(by_count)
    if is_scratch_thread():
        defer_clean_warm(_warm_index, mnemonic)
        return built
    return _INDEXES.setdefault(mnemonic, built)


##


_BYTES: ta.Sequence[bytes] = tuple(bytes([b]) for b in range(256))


def _assemble(  # noqa: C901
        form: _Form,
        operands: ta.Sequence[Amd64Operand],
        lock: bool,
) -> tuple[bytes, tuple[Relocation, ...]]:
    enc = form.enc
    slots = form.slots
    prefixes = form.prefixes
    rex = form.rex
    opcode = form.opcode
    has_modrm = form.has_modrm
    modrm_ext = form.modrm_ext
    imm_size = form.imm_size
    suffix = form.suffix
    tail = form.tail

    reg_num: int | None = None
    rm: ta.Any = None
    opcode_reg: int | None = None
    imm: int | None = None
    imm_symbol: SymbolRef | None = None
    rel: ta.Any = None
    if slots is not None:
        reg_i = slots.reg
        rm_i = slots.rm
        opcode_reg_i = slots.opcode_reg
        imm_i = slots.imm
        rel_i = slots.rel
        if reg_i >= 0:
            reg_num = ta.cast(Amd64Register, operands[reg_i]).number
        if rm_i >= 0:
            rm = operands[rm_i]
        if opcode_reg_i >= 0:
            opcode_reg = ta.cast(Amd64Register, operands[opcode_reg_i]).number
        if imm_i >= 0:
            imm = ta.cast(int, operands[imm_i])
        if rel_i >= 0:
            rel = operands[rel_i]
    else:
        encoders = form.encoders
        fields = EncodeFields()
        for encode, op in zip(encoders, operands):
            encode(op, fields)
        reg_num = fields.reg_num
        rm = fields.rm
        opcode_reg = fields.opcode_reg
        imm = fields.imm
        imm_symbol = fields.imm_symbol
        rel = fields.rel

    # the r/m operand (modrm + sib + disp)
    rm_blob = b''
    rm_reloc: Relocation | None = None
    if has_modrm:
        if reg_num is None:
            reg_num = modrm_ext
        if isinstance(rm, Amd64Register):
            number = rm.number
            rex |= (((reg_num >> 3) & 1) << 2) | ((number >> 3) & 1)
            rm_blob = _BYTES[0xc0 | ((reg_num & 0b111) << 3) | (number & 0b111)]
        elif isinstance(rm, Amd64Memory):
            mrm = memory_rm(rm, imm_size)
            rex_x = mrm[0]
            rex_b = mrm[1]
            mod = mrm[2]
            rm_low3 = mrm[3]
            sib = mrm[4]
            disp = mrm[5]
            rm_reloc = mrm[6]
            rex |= (((reg_num >> 3) & 1) << 2) | (rex_x << 1) | rex_b
            rm_blob = _BYTES[(mod << 6) | ((reg_num & 0b111) << 3) | rm_low3]
            if sib is not None:
                rm_blob += _BYTES[sib]
            rm_blob += disp
        else:
            raise EncodingError(f'{enc.mnemonic}: form requires an r/m operand')
    elif opcode_reg is not None:
        rex |= (opcode_reg >> 3) & 1

    # rex: when it says anything, or when a register that is only reachable with one (spl/bpl/sil/dil) is an operand
    emit_rex = rex != 0x40
    if not emit_rex:
        for op in operands:
            if isinstance(op, Amd64Register) and op.needs_rex:
                emit_rex = True
                break

    # opcode (fold opcode_reg into the final byte)
    if opcode_reg is not None:
        opcode = opcode[:-1] + _BYTES[opcode[-1] | (opcode_reg & 0b111)]

    out = b'\xf0' + prefixes if lock else prefixes
    if emit_rex:
        out += _BYTES[rex]
    out += opcode

    relocations: tuple[Relocation, ...] = ()
    if rm_reloc is not None:
        # the addressing encoder placed the reloc at the modrm byte; shift to the disp field within the instruction
        relocations = (rm_reloc.shifted(len(out)),)

    out += rm_blob
    out += suffix

    # immediate / branch displacement
    if tail is not None:
        size = tail.size
        if isinstance(tail, ImmRole):
            if imm_symbol is not None:
                raise EncodingError('symbolic immediates are not yet supported')
            out += (check.not_none(imm) & ((1 << (size * 8)) - 1)).to_bytes(size, 'little')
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
                out += bytes(size)
            else:
                out += (check.isinstance(rel, int) & ((1 << (size * 8)) - 1)).to_bytes(size, 'little')

    return out, relocations


def encode_amd64(
        mnemonic: str,
        operands: ta.Sequence[Amd64Operand] = (),
        *,
        lock: bool = False,
) -> tuple[bytes, tuple[Relocation, ...]]:
    """An instruction's bytes and relocations, from its mnemonic and operands: what an EncodedAmd64Instruction holds."""

    if (index := _INDEXES.get(mnemonic)) is None:
        index = _index(mnemonic)

    kinds: list[int | str | None] = []
    for op in operands:
        if type(op) is Amd64Register:
            # (`_register_kind`, in line - and only of a width that is an int: a register made with anything else
            # there is one for the roles to turn down themselves)
            width = op.width
            cls = op.cls
            if type(width) is not int:
                kinds.append(None)
            elif cls is _GPR:
                kinds.append(width * 2)
            elif cls is _XMM:
                kinds.append(width * 2 + 1)
            else:
                kinds.append(None)
        else:
            kinds.append(_KINDS_BY_TYPE.get(type(op)))

    if (candidates := index.get(tuple(kinds))) is not None:
        for asked, form in candidates:
            for i, matches in asked:
                if not matches(operands[i]):
                    break
            else:
                return _assemble(form, operands, lock)

    else:
        by_count = _FORMS[mnemonic]
        n = len(operands)
        if n < len(by_count):
            for form in by_count[n]:
                for matches, op in zip(form.matchers, operands):
                    if not matches(op):
                        break
                else:
                    return _assemble(form, operands, lock)

    raise EncodingError(
        f'no encodable form of {mnemonic!r} for operands {operands!r} '
        f'({len(AMD64_SPECS_BY_MNEMONIC[mnemonic])} forms considered)',
    )


def encode_amd64_instruction(inst: Amd64Instruction) -> EncodedAmd64Instruction:
    return EncodedAmd64Instruction(*encode_amd64(inst.mnemonic, inst.operands, lock=inst.lock))
