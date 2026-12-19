"""
Listing formatting: render a disassembly as `address: bytes  instruction  ; annotations`, with symbol labels printed
as headers and relocation/symbol annotations as trailing comments. The symbolizer is a pluggable address->name map -
exactly the hook a JIT's debug output wants - so branch and call targets become readable names instead of hex.
"""
import typing as ta

from ..arches import Arch
from .sweeps import DecodedInstruction
from .sweeps import disassemble


Symbolizer: ta.TypeAlias = ta.Callable[[int], str | None]

# comment syntax per arch (matching the arch's assembler dialect, so listings stay reassemblable modulo comments)
_COMMENT: ta.Mapping[Arch, str] = frozendict({
    Arch.AMD64: '#',
    Arch.ARM64: '//',
})


def format_listing(
        arch: Arch,
        instructions: ta.Sequence[DecodedInstruction],
        *,
        symbols: ta.Mapping[int, str] | None = None,
        annotations: ta.Mapping[int, str] | None = None,
        show_bytes: bool = True,
) -> str:
    symbols = symbols or {}
    annotations = annotations or {}
    comment = _COMMENT[arch]

    lines: list[str] = []
    for di in instructions:
        if di.address in symbols:
            if lines:
                lines.append('')
            lines.append(f'{symbols[di.address]}:')
        byte_col = (di.data.hex(' ') + '  ').ljust(24) if show_bytes else ''
        text = di.text
        notes = []
        if di.branch_target is not None:
            name = symbols.get(di.branch_target)
            target = name if name is not None else f'0x{di.branch_target:x}'
            mnemonic = text.split(maxsplit=1)[0]
            text = f'{mnemonic} {target}'
            if name is None:
                notes.append(f'-> 0x{di.branch_target:x}')
        if (note := annotations.get(di.address)) is not None:
            notes.append(note)
        line = f'  {di.address:8x}:  {byte_col}{text}'
        if notes:
            line = f'{line.rstrip():<56} {comment} {"; ".join(notes)}'
        lines.append(line.rstrip())
    return '\n'.join(lines) + '\n'


def disassemble_listing(
        arch: Arch,
        data: bytes,
        *,
        base_address: int = 0,
        symbols: ta.Mapping[int, str] | None = None,
        annotations: ta.Mapping[int, str] | None = None,
        forensic: bool = False,
) -> str:
    instructions = disassemble(arch, data, base_address=base_address, forensic=forensic)
    return format_listing(arch, instructions, symbols=symbols, annotations=annotations)
