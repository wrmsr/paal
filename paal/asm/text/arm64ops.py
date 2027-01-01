"""
Parsing of arm64 operand text into asm operands. Handles bare registers, ``#imm`` (and ``#imm, lsl #n``), the
``[base]`` / ``[base, #off]`` / ``[base, #off]!`` / ``[base], #off`` addressing modes, the ``:lo12:`` / ``:got:`` /
``:got_lo12:`` relocation operators, condition codes, and bare symbols (branch targets / adrp page references). TLS
relocation operators are recognized and rejected.
"""
import typing as ta

from ..arch.arm64.operands import Arm64Barrier
from ..arch.arm64.operands import Arm64BtiKind
from ..arch.arm64.operands import Arm64Condition
from ..arch.arm64.operands import Arm64MemOffset
from ..arch.arm64.operands import Arm64MemPostIndex
from ..arch.arm64.operands import Arm64MemPreIndex
from ..arch.arm64.operands import Arm64MemReg
from ..arch.arm64.operands import Arm64RegShift
from ..arch.arm64.operands import Arm64ShiftedImmediate
from ..arch.arm64.operands import Arm64ShiftKind
from ..arch.arm64.operands import Arm64SysReg
from ..arch.arm64.operands import Arm64VecElem
from ..arch.arm64.operands import Arm64VecElemKind
from ..arch.arm64.operands import Arm64VecRegList
from ..arch.arm64.registers import Arm64Register
from ..arch.arm64.registers import Arm64RegisterKind
from ..arch.arm64.registers import Arm64Registers
from ..errors import AsmParseError
from ..errors import UnsupportedFeatureError
from ..relocations import SymbolRef
from ..relocations import SymbolRefModifier


##


def _build_register_map() -> ta.Mapping[str, Arm64Register]:
    return frozendict({r.name: r for r in vars(Arm64Registers).values() if isinstance(r, Arm64Register)})


_REGISTERS: ta.Mapping[str, Arm64Register] = _build_register_map()


def _build_vec_elem_map() -> ta.Mapping[str, Arm64VecElem]:
    return frozendict({
        f'v{idx}.{kind.name.lower()}[{lane}]': Arm64VecElem(idx, kind, lane)
        for kind, lanes in (
            (Arm64VecElemKind.B, 16),
            (Arm64VecElemKind.H, 8),
            (Arm64VecElemKind.S, 4),
            (Arm64VecElemKind.D, 2),
        )
        for idx in range(32)
        for lane in range(lanes)
    })


_VEC_ELEMS: ta.Mapping[str, Arm64VecElem] = _build_vec_elem_map()

_VEC_LIST_KINDS: ta.AbstractSet[Arm64RegisterKind] = frozenset([
    Arm64RegisterKind.V8B,
    Arm64RegisterKind.V16B,
    Arm64RegisterKind.V4H,
    Arm64RegisterKind.V8H,
    Arm64RegisterKind.V2S,
    Arm64RegisterKind.V4S,
    Arm64RegisterKind.V2D,
])

_CONDITIONS: ta.Mapping[str, Arm64Condition] = frozendict({c.name.lower(): c for c in Arm64Condition})

_BARRIERS: ta.Mapping[str, Arm64Barrier] = frozendict({b.name.lower(): b for b in Arm64Barrier})

_SHIFTS: ta.Mapping[str, Arm64ShiftKind] = frozendict({s.name.lower(): s for s in Arm64ShiftKind})

_SYSREGS: ta.Mapping[str, Arm64SysReg] = frozendict({s.name.lower(): s for s in Arm64SysReg})

_BTI_KINDS: ta.Mapping[str, Arm64BtiKind] = frozendict({
    'c': Arm64BtiKind.C,
    'j': Arm64BtiKind.J,
    'jc': Arm64BtiKind.JC,
})

# the ELF arm64 :modifier: relocation operators
_RELOC_OPERATORS: ta.Mapping[str, SymbolRefModifier] = frozendict({
    'lo12': SymbolRefModifier.PAGEOFF,
    'got': SymbolRefModifier.GOT_PAGE,
    'got_lo12': SymbolRefModifier.GOT_PAGEOFF,
    'tprel_hi12': SymbolRefModifier.TPREL_HI12,
    'tprel_lo12_nc': SymbolRefModifier.TPREL_LO12_NC,
    'gottprel': SymbolRefModifier.GOTTPREL_PAGE,
    'gottprel_lo12': SymbolRefModifier.GOTTPREL_LO12,
})

_TLS_OPERATORS = (
    'tprel',
    'tlsdesc',
    'dtprel',
)


def _parse_reloc_operator(tok: str) -> SymbolRef:
    # tok is `:op:sym` (optionally `+addend`)
    rest = tok[1:]
    op, _, after = rest.partition(':')
    if op in _TLS_OPERATORS:
        raise UnsupportedFeatureError(f'TLS relocation operator not supported: :{op}:')
    if (mod := _RELOC_OPERATORS.get(op)) is None:
        raise UnsupportedFeatureError(f'unsupported relocation operator: :{op}:')
    if after.startswith('"'):
        # a quoted name (qbe quotes its float-constant labels): the quotes are syntax, an addend may follow them
        end = after.find('"', 1)
        if end < 0:
            raise AsmParseError(f'unterminated quoted symbol: {tok!r}')
        rest = after[end + 1:]
        return SymbolRef(after[1:end], int(rest, 0) if rest else 0, mod)
    name, addend = _split_addend(after)
    return SymbolRef(name, addend, mod)


def _split_addend(tok: str) -> tuple[str, int]:
    idx = tok.find('+', 1)
    if idx > 0:
        return tok[:idx], int(tok[idx:], 0)
    idx = tok.find('-', 1)
    if idx > 0:
        return tok[:idx], int(tok[idx:], 0)
    return tok, 0


# the darwin arm64 @-suffix relocation operators (the ELF :modifier: forms are handled by _parse_reloc_operator)
_AT_OPERATORS: ta.Mapping[str, SymbolRefModifier] = frozendict({
    'page': SymbolRefModifier.PAGE,
    'pageoff': SymbolRefModifier.PAGEOFF,
    'gotpage': SymbolRefModifier.GOT_PAGE,
    'gotpageoff': SymbolRefModifier.GOT_PAGEOFF,
    'tlvppage': SymbolRefModifier.TLVP_PAGE,
    'tlvppageoff': SymbolRefModifier.TLVP_PAGEOFF,
})

_AT_TLS_OPERATORS = (
    'gotpage_off',
)


def _parse_symbol(tok: str) -> SymbolRef:
    modifier = SymbolRefModifier.PLAIN

    # a quoted name (qbe quotes its float-constant labels) consumes up to the matching quote; suffixes follow
    if tok[0] == '"':
        end = tok.find('"', 1)
        if end < 0:
            raise AsmParseError(f'unterminated quoted symbol: {tok!r}')
        name = tok[1:end]
        suffix = tok[end + 1:]
    else:
        at = tok.find('@')
        if at >= 0:
            name, suffix = tok[:at], tok[at:]
        else:
            name, addend = _split_addend(tok)
            return SymbolRef(name, addend, modifier)

    addend = 0
    if suffix.startswith('@'):
        op_end = next((i for i, c in enumerate(suffix[1:], 1) if c in '+-'), len(suffix))
        op = suffix[1:op_end].lower()
        if op in _AT_TLS_OPERATORS:
            raise UnsupportedFeatureError(f'TLS relocation operator not supported: @{op}')
        if (mod := _AT_OPERATORS.get(op)) is None:
            raise UnsupportedFeatureError(f'unsupported relocation operator: @{op}')
        modifier = mod
        suffix = suffix[op_end:]
    if suffix:
        addend = int(suffix, 0)
    return SymbolRef(name, addend, modifier)


def _parse_immediate(body: str) -> int | SymbolRef | Arm64ShiftedImmediate:
    body = body.strip()
    if body and body[0] == ':':
        return _parse_reloc_operator(body)
    return int(body, 0)


def _parse_memory(inner: str, *, pre_index: bool) -> Arm64MemOffset | Arm64MemPreIndex | Arm64MemReg:
    base_s, sep, off_s = inner.partition(',')
    base = _register(base_s.strip())
    if not sep:
        offset: int | SymbolRef = 0
    else:
        off_tok = off_s.strip()
        if not pre_index:
            idx_s, sep2, shift_s = off_tok.partition(',')
            if (index := _REGISTERS.get(idx_s.strip())) is not None:
                shift = 0
                if sep2:
                    sh_tok = shift_s.strip()
                    op, _, amt = sh_tok.partition('#')
                    if op.strip().lower() != 'lsl' or not amt:
                        raise AsmParseError(f'unsupported arm64 memory index shift: {sh_tok!r}')
                    shift = int(amt.strip(), 0)
                return Arm64MemReg(base, index, shift)
        if off_tok.startswith('#'):
            off_tok = off_tok[1:].strip()
        if off_tok and off_tok[0] == ':':
            offset = _parse_reloc_operator(off_tok)
        elif '@' in off_tok:
            offset = _parse_symbol(off_tok)
        else:
            offset = int(off_tok, 0)
    if pre_index:
        return Arm64MemPreIndex(base, ta.cast(int, offset))
    return Arm64MemOffset(base, offset)


def _register(tok: str) -> Arm64Register:
    if (reg := _REGISTERS.get(tok)) is not None:
        return reg
    raise AsmParseError(f'unknown arm64 register: {tok!r}')


def parse_arm64_operands(operand_text: str) -> list:
    if not operand_text:
        return []
    if ',' not in operand_text:
        s = operand_text.strip()
        if not s:
            return []
        if (reg := _REGISTERS.get(s)) is not None:
            return [reg]
        return [_parse_single(s)]
    if '[' not in operand_text and '#' not in operand_text and '{' not in operand_text:
        return [
            reg if (reg := _REGISTERS.get(s)) is not None else _parse_single(s)
            for p in operand_text.split(',')
            if (s := p.strip())
        ]
    return _assemble_operands(_split_operands(operand_text))


def _assemble_operands(tokens: list[str]) -> list:
    out: list = []
    append = out.append
    n = len(tokens)
    i = 0
    while i < n:
        tok = tokens[i]
        if (reg := _REGISTERS.get(tok)) is not None:
            append(reg)
            i += 1
            continue
        if (velem := _VEC_ELEMS.get(tok)) is not None:
            append(velem)
            i += 1
            continue
        c0 = tok[0]
        # a post-index memory operand spans a top-level comma: `[base] , #off`
        if c0 == '[' and tok[-1] == ']' and i + 1 < n and _looks_like_immediate(tokens[i + 1]):
            base = _register(tok[1:-1].strip())
            off_s = tokens[i + 1].lstrip('#').strip()
            append(Arm64MemPostIndex(base, int(off_s, 0)))
            i += 2
            continue
        # a shifted immediate `#imm, lsl #n` or `#:tprel_hi12:sym, lsl #12` spans a comma
        if c0 == '#' and i + 1 < n:
            nxt = tokens[i + 1]
            if len(nxt) >= 3 and nxt[:3].lower() == 'lsl':
                body = tok[1:].strip()
                shift = int(nxt.split('#', 1)[1].strip(), 0)
                if body.startswith(':'):
                    ref = _parse_reloc_operator(body)
                    if ref.modifier is not SymbolRefModifier.TPREL_HI12 or shift != 12:
                        raise AsmParseError(f'unexpected shifted relocation operand: {tok}, {nxt}')
                    append(ref)
                else:
                    append(Arm64ShiftedImmediate(int(body, 0), shift))
                i += 2
                continue
        append(_parse_single(tok))
        i += 1
    return out


def _parse_vec_reg_list(inner: str) -> Arm64VecRegList:
    inner = inner.strip()
    if not inner:
        raise AsmParseError('empty arm64 vector register list')
    if '-' in inner and ',' not in inner:
        a_s, _, b_s = inner.partition('-')
        ra = _register(a_s.strip())
        rb = _register(b_s.strip())
        if ra.kind not in _VEC_LIST_KINDS or rb.kind is not ra.kind:
            raise AsmParseError(f'invalid arm64 vector register list range: {{{inner}}}')
        count = ((rb.index - ra.index) & 31) + 1
        if not (1 <= count <= 4):
            raise AsmParseError(f'arm64 vector register list length out of range: {{{inner}}}')
        return Arm64VecRegList(ra.index, count, ra.kind)

    regs = [_register(p.strip()) for p in inner.split(',')]
    if not (1 <= len(regs) <= 4):
        raise AsmParseError(f'arm64 vector register list length out of range: {{{inner}}}')
    first = regs[0]
    if first.kind not in _VEC_LIST_KINDS:
        raise AsmParseError(f'invalid arm64 vector register list element: {first.name!r}')
    for i, r in enumerate(regs[1:], 1):
        if r.kind is not first.kind or r.index != ((first.index + i) & 31):
            raise AsmParseError(f'non-consecutive arm64 vector register list: {{{inner}}}')
    return Arm64VecRegList(first.index, len(regs), first.kind)


def _parse_single(tok: str) -> ta.Any:
    if (reg := _REGISTERS.get(tok)) is not None:
        return reg
    if (velem := _VEC_ELEMS.get(tok)) is not None:
        return velem
    tok = tok.strip()
    if (reg := _REGISTERS.get(tok)) is not None:
        return reg
    if (velem := _VEC_ELEMS.get(tok)) is not None:
        return velem
    c0 = tok[0]
    if c0 == '{':
        if tok[-1] != '}':
            raise AsmParseError(f'malformed vector register list: {tok!r}')
        return _parse_vec_reg_list(tok[1:-1])
    if c0 == '[':
        if tok.endswith(']!'):
            return _parse_memory(tok[1:-2], pre_index=True)
        if tok[-1] == ']':
            return _parse_memory(tok[1:-1], pre_index=False)
        raise AsmParseError(f'malformed memory operand: {tok!r}')
    if c0 == 'v' and '.' in tok and '[' in tok:
        raise AsmParseError(f'invalid arm64 vector element: {tok!r}')
    if c0 == '#':
        return _parse_immediate(tok[1:])
    if c0 == ':':
        return _parse_reloc_operator(tok)
    if '#' in tok:
        name, _, amount = tok.partition('#')
        if (shift := _SHIFTS.get(name.strip().lower())) is not None:
            return Arm64RegShift(shift, int(amount.strip(), 0))
    # a bare alphabetic token could be a condition code (cset/csel) or a symbol (branch target); conditions and
    # barriers collide with plausible symbol names, so they are resolved by the backend from the mnemonic context
    return _parse_symbol(tok)


def as_condition(name: str) -> Arm64Condition | None:
    return _CONDITIONS.get(name)


def as_barrier(name: str) -> Arm64Barrier | None:
    return _BARRIERS.get(name)


def as_sysreg(name: str) -> Arm64SysReg | None:
    return _SYSREGS.get(name.lower())


def as_bti_kind(name: str) -> Arm64BtiKind | None:
    return _BTI_KINDS.get(name.lower())


def _looks_like_immediate(tok: str) -> bool:
    t = tok.lstrip('#').strip()
    if not t or (t[0] not in '0123456789+-'):
        return False
    try:
        int(t, 0)
    except ValueError:
        return False
    return True


def _split_operands(text: str) -> list[str]:
    lb = text.find('[')
    lc = text.find('{')
    if lb < 0 and lc < 0:
        return [o for p in text.split(',') if (o := p.strip())]
    if lc < 0 and lb >= 0:
        rb = text.find(']', lb + 1)
        if (
                rb > lb and
                '[' not in text[lb + 1:] and
                (lb == 0 or text[:lb].rstrip().endswith(','))
        ):
            mem_end = rb + 2 if rb + 1 < len(text) and text[rb + 1] == '!' else rb + 1
            out = [o for p in text[:lb].split(',') if (o := p.strip())]
            out.append(text[lb:mem_end].strip())
            if mem_end < len(text):
                for p in text[mem_end:].split(','):
                    if (o := p.strip()):
                        out.append(o)
            return out
    out = []
    depth = 0
    start = 0
    for i, c in enumerate(text):
        if c in '[{':
            depth += 1
        elif c in ']}':
            depth -= 1
        elif c == ',' and depth == 0:
            s = text[start:i].strip()
            if s:
                out.append(s)
            start = i + 1
    s = text[start:].strip()
    if s:
        out.append(s)
    return out
