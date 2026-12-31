"""
arm64 canonical text formatting. The output is real assembler input - llvm-mc (and gas, for the ELF dialect) accept it
verbatim - which is exactly what makes it usable as both the human-facing disassembly syntax and the encoding
differential-test transport.
"""
from ....utils import check
from ...dialects import AsmDialect
from ...errors import UnsupportedFeatureError
from ...relocations import SymbolRef
from ...relocations import SymbolRefModifier
from .instructions import Arm64Instruction
from .operands import Arm64Barrier
from .operands import Arm64BtiKind
from .operands import Arm64Condition
from .operands import Arm64MemOffset
from .operands import Arm64MemPostIndex
from .operands import Arm64MemPreIndex
from .operands import Arm64MemReg
from .operands import Arm64Operand
from .operands import Arm64RegShift
from .operands import Arm64ShiftedImmediate
from .operands import Arm64SysReg
from .operands import Arm64VecElem
from .operands import Arm64VecRegList
from .registers import Arm64Register
from .registers import find_register


##


def _format_addend(addend: int) -> str:
    if addend == 0:
        return ''
    return f'+{addend}' if addend > 0 else str(addend)


def _format_symbol_ref(ref: SymbolRef, *, dialect: AsmDialect, in_memory_operand: bool = False) -> str:
    name = ref.name
    add = _format_addend(ref.addend)

    if dialect is AsmDialect.ELF:
        if ref.modifier is SymbolRefModifier.PLAIN:
            return f'{name}{add}'
        if ref.modifier is SymbolRefModifier.PAGE:
            return f'{name}{add}'  # adrp's operand is spelled bare on ELF
        if ref.modifier is SymbolRefModifier.PAGEOFF:
            return f'#:lo12:{name}{add}'
        if ref.modifier is SymbolRefModifier.GOT_PAGE:
            return f':got:{name}{add}'
        if ref.modifier is SymbolRefModifier.GOT_PAGEOFF:
            return f'#:got_lo12:{name}{add}'
        if ref.modifier is SymbolRefModifier.TPREL_HI12:
            return f'#:tprel_hi12:{name}{add}, lsl #12'
        if ref.modifier is SymbolRefModifier.TPREL_LO12_NC:
            return f'#:tprel_lo12_nc:{name}{add}'
        if ref.modifier is SymbolRefModifier.GOTTPREL_PAGE:
            return f':gottprel:{name}{add}'
        if ref.modifier is SymbolRefModifier.GOTTPREL_LO12:
            return f'#:gottprel_lo12:{name}{add}'
    else:
        if ref.modifier is SymbolRefModifier.PLAIN:
            return f'{name}{add}'
        if ref.modifier is SymbolRefModifier.PAGE:
            return f'{name}@page{add}'
        if ref.modifier is SymbolRefModifier.PAGEOFF:
            return f'{name}@pageoff{add}'
        if ref.modifier is SymbolRefModifier.GOT_PAGE:
            return f'{name}@gotpage{add}'
        if ref.modifier is SymbolRefModifier.GOT_PAGEOFF:
            return f'{name}@gotpageoff{add}'
        if ref.modifier is SymbolRefModifier.TLVP_PAGE:
            return f'{name}@tlvppage{add}'
        if ref.modifier is SymbolRefModifier.TLVP_PAGEOFF:
            return f'{name}@tlvppageoff{add}'

    raise UnsupportedFeatureError(f'symbol modifier not printable on arm64/{dialect.name}: {ref.modifier.name}')


def format_arm64_operand(v: Arm64Operand, *, dialect: AsmDialect = AsmDialect.ELF) -> str:
    if isinstance(v, Arm64Register):
        return v.name

    if isinstance(v, Arm64VecElem):
        return f'v{v.index}.{v.elem.name.lower()}[{v.lane}]'

    if isinstance(v, Arm64VecRegList):
        regs = ', '.join(find_register(v.kind, (v.start + i) & 31).name for i in range(v.count))
        return f'{{{regs}}}'

    if isinstance(v, bool):
        raise TypeError(v)
    if isinstance(v, int):
        return f'#{v}'

    if isinstance(v, Arm64ShiftedImmediate):
        return f'#{v.value}, lsl #{v.shift}'

    if isinstance(v, Arm64RegShift):
        return f'{v.kind.name.lower()} #{v.amount}'

    if isinstance(v, SymbolRef):
        return _format_symbol_ref(v, dialect=dialect)

    if isinstance(v, Arm64MemOffset):
        if isinstance(v.offset, SymbolRef):
            return f'[{v.base.name}, {_format_symbol_ref(v.offset, dialect=dialect, in_memory_operand=True)}]'
        if v.offset == 0:
            return f'[{v.base.name}]'
        return f'[{v.base.name}, #{v.offset}]'

    if isinstance(v, Arm64MemPreIndex):
        return f'[{v.base.name}, #{v.offset}]!'

    if isinstance(v, Arm64MemPostIndex):
        return f'[{v.base.name}], #{v.offset}'

    if isinstance(v, Arm64MemReg):
        if v.shift:
            return f'[{v.base.name}, {v.index.name}, lsl #{v.shift}]'
        return f'[{v.base.name}, {v.index.name}]'

    if isinstance(v, Arm64Condition):
        return v.name.lower()

    if isinstance(v, Arm64Barrier):
        return v.name.lower()

    if isinstance(v, Arm64BtiKind):
        return '' if v is Arm64BtiKind.NONE else v.name.lower()

    if isinstance(v, Arm64SysReg):
        return v.name.lower()

    raise TypeError(f'unprintable arm64 operand: {v!r}')


def format_arm64_instruction(inst: Arm64Instruction, *, dialect: AsmDialect = AsmDialect.ELF) -> str:
    check.isinstance(inst, Arm64Instruction)

    parts = [s for v in inst.operands if (s := format_arm64_operand(v, dialect=dialect))]
    if not parts:
        return inst.mnemonic
    return f'{inst.mnemonic} {", ".join(parts)}'
