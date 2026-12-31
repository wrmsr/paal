"""
amd64 canonical AT&T text formatting - real assembler input (gas's default, llvm-mc's `-x86-asm-syntax=att`), which
doubles as the disassembly syntax and the encoding differential transport. Width-suffixed mnemonics keep the output
reassemblable without operand-size inference.
"""
from ....utils import check
from ...dialects import AsmDialect
from ...errors import UnsupportedFeatureError
from ...labels import Label
from ...relocations import SymbolRef
from ...relocations import SymbolRefModifier
from .instructions import Amd64Instruction
from .operands import Amd64Memory
from .operands import Amd64Operand
from .registers import Amd64Register


##


def _format_symbol_ref(ref: SymbolRef, *, dialect: AsmDialect) -> str:
    add = '' if ref.addend == 0 else (f'+{ref.addend}' if ref.addend > 0 else str(ref.addend))
    if ref.modifier is SymbolRefModifier.PLAIN:
        return f'{ref.name}{add}'
    if ref.modifier is SymbolRefModifier.PLT:
        return f'{ref.name}@plt{add}'
    if ref.modifier is SymbolRefModifier.GOTPCREL:
        return f'{ref.name}@gotpcrel{add}'
    if ref.modifier is SymbolRefModifier.TPOFF:
        return f'{ref.name}@tpoff{add}'
    if ref.modifier is SymbolRefModifier.GOTTPOFF:
        return f'{ref.name}@gottpoff{add}'
    if ref.modifier is SymbolRefModifier.TLVP:
        return f'{ref.name}@tlvp{add}'
    raise UnsupportedFeatureError(f'symbol modifier not printable on amd64: {ref.modifier.name}')


def _format_memory(m: Amd64Memory, *, dialect: AsmDialect) -> str:
    seg_pfx = f'%{m.segment.name.lower()}:' if m.segment is not None else ''
    if m.is_rip_relative:
        if isinstance(m.disp, SymbolRef):
            return f'{seg_pfx}{_format_symbol_ref(m.disp, dialect=dialect)}(%rip)'
        if isinstance(m.disp, Label):
            return f'{seg_pfx}{m.disp.name if m.disp.name is not None else repr(m.disp)}(%rip)'
        return f'{seg_pfx}{m.disp}(%rip)'

    if isinstance(m.disp, SymbolRef):
        disp_str = _format_symbol_ref(m.disp, dialect=dialect)
    elif m.disp != 0 or (m.base is None and m.index is None):
        disp_str = str(m.disp)
    else:
        disp_str = ''

    if m.base is None and m.index is None:
        return f'{seg_pfx}{disp_str}'  # absolute

    inner = ''
    if m.base is not None:
        inner += f'%{m.base.name}'
    if m.index is not None:
        inner += f',%{m.index.name},{m.scale}'
    return f'{seg_pfx}{disp_str}({inner})'


def format_amd64_operand(v: Amd64Operand, *, dialect: AsmDialect = AsmDialect.ELF) -> str:
    if isinstance(v, Amd64Register):
        return f'%{v.name}'
    if isinstance(v, bool):
        raise TypeError(v)
    if isinstance(v, int):
        return f'${v}'
    if isinstance(v, Amd64Memory):
        return _format_memory(v, dialect=dialect)
    if isinstance(v, SymbolRef):
        return _format_symbol_ref(v, dialect=dialect)
    if isinstance(v, Label):
        return v.name if v.name is not None else repr(v)
    raise TypeError(f'unprintable amd64 operand: {v!r}')


# operands that take a leading '*' in AT&T indirect-jump/call syntax are rendered by the caller; see below.


def format_amd64_instruction(inst: Amd64Instruction, *, dialect: AsmDialect = AsmDialect.ELF) -> str:
    check.isinstance(inst, Amd64Instruction)

    star = _is_indirect_branch(inst)
    parts = []
    for i, v in enumerate(inst.operands):
        s = format_amd64_operand(v, dialect=dialect)
        if star and i == 0 and not isinstance(v, (Label, SymbolRef)):
            s = '*' + s
        parts.append(s)

    prefix = 'lock ' if inst.lock else ''
    if not parts:
        return prefix + inst.mnemonic
    return f'{prefix}{inst.mnemonic} {", ".join(parts)}'


def _is_indirect_branch(inst: Amd64Instruction) -> bool:
    if inst.mnemonic not in (
            'callq',
            'jmpq',
            'jmp',
            'callw',
            'jmpw',
    ):
        return False
    return len(inst.operands) == 1 and isinstance(inst.operands[0], (Amd64Register, Amd64Memory))
