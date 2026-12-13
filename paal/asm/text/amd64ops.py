"""
Parsing of amd64 AT&T operand text into asm operands. Handles ``%reg``, ``$imm`` (and ``$sym``), the
``disp(base,index,scale)`` memory forms, ``sym(%rip)``, bare symbols (branch targets), and the ``*`` indirect prefix.
Segment-override (TLS) operands are recognized and rejected.
"""
import typing as ta

from ...utils import dataclasses as dc
from ..amd64.operands import RIP
from ..amd64.operands import Amd64Memory
from ..amd64.operands import Amd64Register
from ..amd64.registers import Amd64Registers
from ..errors import AsmParseError
from ..errors import UnsupportedFeatureError
from ..relocations import SymbolRef
from ..relocations import SymbolRefModifier
from .expressions import eval_int_expression


##


def _build_register_map() -> ta.Mapping[str, Amd64Register]:
    return {r.name: r for r in vars(Amd64Registers).values() if isinstance(r, Amd64Register)}


_REGISTERS: ta.Mapping[str, Amd64Register] = _build_register_map()


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class Indirect:
    """An AT&T ``*operand`` indirect call/jump target."""

    operand: ta.Any


def unquote_name(name: str) -> str:
    # gas treats "..." as a symbol name whose quotes are syntax (qbe quotes its float-constant labels)
    if len(name) >= 2 and name.startswith('"') and name.endswith('"'):
        return name[1:-1]
    return name


def _parse_symbol(tok: str) -> SymbolRef:
    modifier = SymbolRefModifier.PLAIN
    addend = 0

    # a quoted name consumes everything up to the matching quote; suffixes follow it
    if tok.startswith('"'):
        end = tok.find('"', 1)
        if end < 0:
            raise AsmParseError(f'unterminated quoted symbol: {tok!r}')
        name = tok[1:end]
        suffix = tok[end + 1:]
    else:
        name = tok
        suffix = ''
        for sep in ('@', '+', '-'):
            idx = name.find(sep, 1)
            if idx > 0:
                name, suffix = name[:idx], name[idx:]
                break

    if suffix.startswith('@'):
        modifier, suffix = _modifier(suffix[1:])
    if suffix:
        addend = int(suffix, 0)

    return SymbolRef(name, addend, modifier)


def _modifier(suffix: str) -> tuple[SymbolRefModifier, str]:
    low = suffix.lower()
    if low.startswith('plt'):
        return SymbolRefModifier.PLT, suffix[3:]
    if low.startswith('gotpcrel'):
        return SymbolRefModifier.GOTPCREL, suffix[8:]
    raise UnsupportedFeatureError(f'unsupported symbol modifier: @{suffix}')


def _parse_int(tok: str) -> int:
    try:
        return int(tok, 0)
    except ValueError:
        raise AsmParseError(f'invalid integer: {tok!r}') from None


def _parse_disp(tok: str) -> int | SymbolRef:
    tok = tok.strip()
    if not tok:
        return 0
    if (v := eval_int_expression(tok)) is not None:  # (an int, or an expression of them: qbe's `4+-8(%rbp)`)
        return v
    return _parse_symbol(tok)


def _parse_memory(disp_str: str, inner: str) -> Amd64Memory:
    # inner is the comma-separated base,index,scale (any may be empty)
    parts = [p.strip() for p in inner.split(',')]
    base = index = None
    scale = 1
    if parts and parts[0]:
        base = _reg(parts[0])
    if len(parts) >= 2 and parts[1]:
        index = _reg(parts[1])
    if len(parts) >= 3 and parts[2]:
        scale = _parse_int(parts[2])
    disp = _parse_disp(disp_str)
    if base is RIP:
        return Amd64Memory(RIP, None, 1, disp)
    return Amd64Memory(base, index, scale, disp)


def _reg(tok: str) -> Amd64Register:
    if not tok.startswith('%'):
        raise AsmParseError(f'expected register, got {tok!r}')
    name = tok[1:]
    if name == 'rip':
        return RIP
    try:
        return _REGISTERS[name]
    except KeyError:
        raise AsmParseError(f'unknown register: %{name}') from None


def parse_amd64_operand(tok: str) -> ta.Any:
    tok = tok.strip()
    if not tok:
        raise AsmParseError('empty operand')

    if tok.startswith('*'):
        return Indirect(parse_amd64_operand(tok[1:]))

    if ':' in tok and tok.split(':', 1)[0] in ('%fs', '%gs'):
        raise UnsupportedFeatureError('segment-override (TLS) operands are not supported')

    if tok.startswith('$'):
        body = tok[1:]
        if (v := eval_int_expression(body)) is not None:  # (an int, or an expression of them: qbe's `$N>>32`)
            return v
        return _parse_symbol(body)

    if tok.startswith('%'):
        return _reg(tok)

    if '(' in tok:
        disp_str, rest = tok.split('(', 1)
        if not rest.endswith(')'):
            raise AsmParseError(f'malformed memory operand: {tok!r}')
        return _parse_memory(disp_str, rest[:-1])

    # a bare integer with no parens is an absolute-address memory operand
    try:
        return Amd64Memory(None, None, 1, int(tok, 0))
    except ValueError:
        pass

    # a bare symbol (branch target / data symbol)
    return _parse_symbol(tok)


def parse_amd64_operands(operand_text: str) -> list:
    if not operand_text.strip():
        return []
    return [parse_amd64_operand(t) for t in _split_operands(operand_text)]


def _split_operands(text: str) -> list[str]:
    out: list[str] = []
    depth = 0
    start = 0
    for i, c in enumerate(text):
        if c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
        elif c == ',' and depth == 0:
            out.append(text[start:i])
            start = i + 1
    out.append(text[start:])
    return [o.strip() for o in out if o.strip()]
