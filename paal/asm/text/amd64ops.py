"""
Parsing of amd64 AT&T operand text into asm operands. Handles ``%reg``, ``$imm`` (and ``$sym``), the
``disp(base,index,scale)`` memory forms, ``sym(%rip)``, ``%fs:``/``%gs:`` TLS segment overrides, bare symbols (branch
targets), and the ``*`` indirect prefix.
"""
import typing as ta

from ...utils import dataclasses as dc
from ..arch.amd64.operands import RIP
from ..arch.amd64.operands import Amd64Memory
from ..arch.amd64.operands import Amd64Segment
from ..arch.amd64.registers import Amd64Register
from ..arch.amd64.registers import Amd64Registers
from ..errors import AsmParseError
from ..errors import UnsupportedFeatureError
from ..relocations import SymbolRef
from ..relocations import SymbolRefModifier
from .expressions import eval_int_expression


##


def _build_register_map() -> ta.Mapping[str, Amd64Register]:
    return frozendict({r.name: r for r in vars(Amd64Registers).values() if isinstance(r, Amd64Register)})


_REGISTERS: ta.Mapping[str, Amd64Register] = _build_register_map()
_REGISTERS_PCT: ta.Mapping[str, Amd64Register] = frozendict({
    **{f'%{k}': v for k, v in _REGISTERS.items()},
    '%rip': RIP,
})


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Indirect:
    """An AT&T ``*operand`` indirect call/jump target."""

    operand: ta.Any


def unquote_name(name: str) -> str:
    # gas treats "..." as a symbol name whose quotes are syntax (qbe quotes its float-constant labels)
    if len(name) >= 2 and name[0] == '"' and name[-1] == '"':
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

    if suffix:
        if suffix[0] == '@':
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
    if low.startswith('gottpoff'):
        return SymbolRefModifier.GOTTPOFF, suffix[8:]
    if low.startswith('tpoff'):
        return SymbolRefModifier.TPOFF, suffix[5:]
    if low.startswith('tlvp'):
        return SymbolRefModifier.TLVP, suffix[4:]
    raise UnsupportedFeatureError(f'unsupported symbol modifier: @{suffix}')


def _parse_int(tok: str) -> int:
    try:
        return int(tok, 0)
    except ValueError:
        raise AsmParseError(f'invalid integer: {tok!r}') from None


def _parse_disp(tok: str) -> int | SymbolRef:
    if not tok:
        return 0
    if (v := eval_int_expression(tok)) is not None:  # (an int, or an expression of them: qbe's `4+-8(%rbp)`)
        return v
    return _parse_symbol(tok.strip())


def _parse_memory(disp_str: str, inner: str, *, segment: Amd64Segment | None = None) -> Amd64Memory:
    # Fast path for the common `disp(%base)` form (no comma in inner).
    if ',' not in inner:
        s = inner.strip()
        if not s:
            base: Amd64Register | None = None
        elif (reg := _REGISTERS_PCT.get(s)) is not None:
            base = reg
        else:
            base = _reg(s)
        disp = _parse_disp(disp_str)
        if base is RIP:
            return Amd64Memory(RIP, None, 1, disp, segment)
        return Amd64Memory(base, None, 1, disp, segment)

    # inner is the comma-separated base,index,scale (any may be empty)
    parts = inner.split(',')
    base = index = None
    scale = 1
    p0 = parts[0].strip()
    if p0:
        base = _reg(p0)
    if len(parts) >= 2:
        p1 = parts[1].strip()
        if p1:
            index = _reg(p1)
    if len(parts) >= 3:
        p2 = parts[2].strip()
        if p2:
            scale = _parse_int(p2)
    disp = _parse_disp(disp_str)
    if base is RIP:
        return Amd64Memory(RIP, None, 1, disp, segment)
    return Amd64Memory(base, index, scale, disp, segment)


def _parse_segmented(seg_s: str, rest: str) -> Amd64Memory:
    seg = Amd64Segment.FS if seg_s == '%fs' else Amd64Segment.GS
    rest = rest.strip()
    if '(' in rest:
        lp = rest.find('(')
        if rest[-1] != ')':
            raise AsmParseError(f'malformed segmented memory operand: {seg_s}:{rest!r}')
        return _parse_memory(rest[:lp], rest[lp + 1:-1], segment=seg)
    return Amd64Memory(None, None, 1, _parse_disp(rest), seg)


def _reg(tok: str) -> Amd64Register:
    if (reg := _REGISTERS_PCT.get(tok)) is not None:
        return reg
    if not tok.startswith('%'):
        raise AsmParseError(f'expected register, got {tok!r}')
    raise AsmParseError(f'unknown register: {tok}')


def parse_amd64_operand(tok: str) -> ta.Any:
    # Fast path: pre-stripped standard register like `%rax`, `%rdi`, `%xmm0` (most common operand).
    if (reg := _REGISTERS_PCT.get(tok)) is not None:
        return reg

    tok = tok.strip()
    if not tok:
        raise AsmParseError('empty operand')

    c0 = tok[0]
    if c0 == '%':
        if (reg := _REGISTERS_PCT.get(tok)) is not None:
            return reg
        if ':' in tok:
            seg_s, rest = tok.split(':', 1)
            if seg_s in ('%fs', '%gs'):
                return _parse_segmented(seg_s, rest)
        raise AsmParseError(f'unknown register: {tok}')

    if c0 == '$':
        body = tok[1:]
        if (v := eval_int_expression(body)) is not None:  # (an int, or an expression of them: qbe's `$N>>32`)
            return v
        return _parse_symbol(body)

    if c0 == '*':
        return Indirect(parse_amd64_operand(tok[1:]))

    if ':' in tok:
        seg_s, rest = tok.split(':', 1)
        if seg_s in ('%fs', '%gs'):
            return _parse_segmented(seg_s, rest)

    if '(' in tok:
        lp = tok.find('(')
        if tok[-1] != ')':
            raise AsmParseError(f'malformed memory operand: {tok!r}')
        return _parse_memory(tok[:lp], tok[lp + 1:-1])

    # a bare integer with no parens is an absolute-address memory operand
    if '0' <= c0 <= '9' or c0 in '-+':
        try:
            return Amd64Memory(None, None, 1, int(tok, 0))
        except ValueError:
            pass

    # a bare symbol (branch target / data symbol)
    return _parse_symbol(tok)


def parse_amd64_operands(operand_text: str) -> list:
    if not operand_text:
        return []
    if ',' not in operand_text:
        s = operand_text.strip()
        if not s:
            return []
        return [parse_amd64_operand(s)]
    return [parse_amd64_operand(t) for t in _split_operands(operand_text)]


def _split_operands(text: str) -> list[str]:
    lp = text.find('(')
    if lp < 0:
        return [o for p in text.split(',') if (o := p.strip())]
    rp = text.find(')', lp + 1)
    if rp > lp and '(' not in text[lp + 1:] and ',' not in text[lp + 1:rp]:
        return [o for p in text.split(',') if (o := p.strip())]
    out: list[str] = []
    depth = 0
    start = 0
    for i, c in enumerate(text):
        if c == '(':
            depth += 1
        elif c == ')':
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
