"""
Parsing of arm64 operand text into pyasm operands. Handles bare registers, ``#imm`` (and ``#imm, lsl #n``), the
``[base]`` / ``[base, #off]`` / ``[base, #off]!`` / ``[base], #off`` addressing modes, the ``:lo12:`` / ``:got:`` /
``:got_lo12:`` relocation operators, condition codes, and bare symbols (branch targets / adrp page references). TLS
relocation operators are recognized and rejected.
"""
import typing as ta

from ..arm64.operands import Arm64Barrier
from ..arm64.operands import Arm64Condition
from ..arm64.operands import Arm64MemOffset
from ..arm64.operands import Arm64MemPostIndex
from ..arm64.operands import Arm64MemPreIndex
from ..arm64.operands import Arm64Register
from ..arm64.operands import Arm64ShiftedImmediate
from ..arm64.registers import Arm64Registers
from ..errors import AsmParseError
from ..errors import UnsupportedFeatureError
from ..relocations import SymbolRef
from ..relocations import SymbolRefModifier


##


def _build_register_map() -> ta.Mapping[str, Arm64Register]:
    return {r.name: r for r in vars(Arm64Registers).values() if isinstance(r, Arm64Register)}


_REGISTERS: ta.Mapping[str, Arm64Register] = _build_register_map()

_CONDITIONS: ta.Mapping[str, Arm64Condition] = {c.name.lower(): c for c in Arm64Condition}

_BARRIERS: ta.Mapping[str, Arm64Barrier] = {b.name.lower(): b for b in Arm64Barrier}

# the ELF arm64 :modifier: relocation operators
_RELOC_OPERATORS: ta.Mapping[str, SymbolRefModifier] = {
    'lo12': SymbolRefModifier.PAGEOFF,
    'got': SymbolRefModifier.GOT_PAGE,
    'got_lo12': SymbolRefModifier.GOT_PAGEOFF,
}

_TLS_OPERATORS = ('tprel', 'tlsdesc', 'gottprel', 'dtprel')


def _parse_reloc_operator(tok: str) -> SymbolRef:
    # tok is `:op:sym` (optionally `+addend`)
    rest = tok[1:]
    op, _, after = rest.partition(':')
    if op in _TLS_OPERATORS:
        raise UnsupportedFeatureError(f'TLS relocation operator not supported: :{op}:')
    if op not in _RELOC_OPERATORS:
        raise UnsupportedFeatureError(f'unsupported relocation operator: :{op}:')
    if after.startswith('"'):
        # a quoted name (qbe quotes its float-constant labels): the quotes are syntax, an addend may follow them
        end = after.find('"', 1)
        if end < 0:
            raise AsmParseError(f'unterminated quoted symbol: {tok!r}')
        rest = after[end + 1:]
        return SymbolRef(after[1:end], int(rest, 0) if rest else 0, _RELOC_OPERATORS[op])
    name, addend = _split_addend(after)
    return SymbolRef(name, addend, _RELOC_OPERATORS[op])


def _split_addend(tok: str) -> tuple[str, int]:
    for sep in ('+', '-'):
        idx = tok.find(sep, 1)
        if idx > 0:
            return tok[:idx], int(tok[idx:], 0)
    return tok, 0


# the darwin arm64 @-suffix relocation operators (the ELF :modifier: forms are handled by _parse_reloc_operator)
_AT_OPERATORS: ta.Mapping[str, SymbolRefModifier] = {
    'page': SymbolRefModifier.PAGE,
    'pageoff': SymbolRefModifier.PAGEOFF,
    'gotpage': SymbolRefModifier.GOT_PAGE,
    'gotpageoff': SymbolRefModifier.GOT_PAGEOFF,
}

_AT_TLS_OPERATORS = ('tlvppage', 'tlvppageoff', 'gotpage_off')


def _parse_symbol(tok: str) -> SymbolRef:
    modifier = SymbolRefModifier.PLAIN

    # a quoted name (qbe quotes its float-constant labels) consumes up to the matching quote; suffixes follow
    if tok.startswith('"'):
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
        if op not in _AT_OPERATORS:
            raise UnsupportedFeatureError(f'unsupported relocation operator: @{op}')
        modifier = _AT_OPERATORS[op]
        suffix = suffix[op_end:]
    if suffix:
        addend = int(suffix, 0)
    return SymbolRef(name, addend, modifier)


def _parse_immediate(body: str) -> int | SymbolRef | Arm64ShiftedImmediate:
    body = body.strip()
    if body.startswith(':'):
        return _parse_reloc_operator(body)
    return int(body, 0)


def _parse_memory(inner: str, *, pre_index: bool) -> Arm64MemOffset | Arm64MemPreIndex:
    parts = [p.strip() for p in inner.split(',')]
    base = _register(parts[0])
    if len(parts) == 1:
        offset: int | SymbolRef = 0
    else:
        off_tok = parts[1].lstrip('#').strip()
        if off_tok.startswith(':'):
            offset = _parse_reloc_operator(off_tok)
        else:
            offset = int(off_tok, 0)
    if pre_index:
        return Arm64MemPreIndex(base, ta.cast(int, offset))
    return Arm64MemOffset(base, offset)


def _register(tok: str) -> Arm64Register:
    try:
        return _REGISTERS[tok]
    except KeyError:
        raise AsmParseError(f'unknown arm64 register: {tok!r}') from None


def parse_arm64_operands(operand_text: str) -> list:
    if not operand_text.strip():
        return []
    tokens = _split_operands(operand_text)
    return _assemble_operands(tokens)


def _assemble_operands(tokens: list[str]) -> list:
    out: list = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        # a post-index memory operand spans a top-level comma: `[base] , #off`
        if tok.startswith('[') and tok.endswith(']') and not tok.endswith(']!') and i + 1 < len(tokens) \
                and _looks_like_immediate(tokens[i + 1]):
            base = _register(tok[1:-1].strip())
            off = int(tokens[i + 1].lstrip('#').strip(), 0)
            out.append(Arm64MemPostIndex(base, off))
            i += 2
            continue
        # a shifted immediate `#imm, lsl #n` also spans a comma
        if tok.startswith('#') and i + 1 < len(tokens) and tokens[i + 1].lower().startswith('lsl'):
            value = int(tok[1:].strip(), 0)
            shift = int(tokens[i + 1].lower().split('#', 1)[1].strip(), 0)
            out.append(Arm64ShiftedImmediate(value, shift))
            i += 2
            continue
        out.append(_parse_single(tok))
        i += 1
    return out


def _parse_single(tok: str) -> ta.Any:
    tok = tok.strip()
    if tok.startswith('['):
        if tok.endswith(']!'):
            return _parse_memory(tok[1:-2], pre_index=True)
        if tok.endswith(']'):
            return _parse_memory(tok[1:-1], pre_index=False)
        raise AsmParseError(f'malformed memory operand: {tok!r}')
    if tok.startswith('#'):
        return _parse_immediate(tok[1:])
    if tok.startswith(':'):
        return _parse_reloc_operator(tok)
    if tok in _REGISTERS:
        return _REGISTERS[tok]
    # a bare alphabetic token could be a condition code (cset/csel) or a symbol (branch target); conditions and
    # barriers collide with plausible symbol names, so they are resolved by the backend from the mnemonic context
    return _parse_symbol(tok)


def as_condition(name: str) -> Arm64Condition | None:
    return _CONDITIONS.get(name)


def as_barrier(name: str) -> Arm64Barrier | None:
    return _BARRIERS.get(name)


def _looks_like_immediate(tok: str) -> bool:
    t = tok.lstrip('#').strip()
    try:
        int(t, 0)
    except ValueError:
        return False
    return True


def _split_operands(text: str) -> list[str]:
    out: list[str] = []
    depth = 0
    start = 0
    for i, c in enumerate(text):
        if c == '[':
            depth += 1
        elif c == ']':
            depth -= 1
        elif c == ',' and depth == 0:
            out.append(text[start:i])
            start = i + 1
    out.append(text[start:])
    return [o.strip() for o in out if o.strip()]
