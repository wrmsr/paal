"""
Disassemble a whole object file: detect the format (ELF or Mach-O), read it with the matching reader, and render the
code section as a listing with symbols labelled and relocation sites annotated - the frictionless 'dump this .o' path.
Reads exactly the subset the writers emit (plus what llvm-mc/gas produce for equivalent input).
"""
import typing as ta

from ..arches import Arch
from ..errors import ObjectFormatError
from ..objfmts.elf.consts import ELFMAG
from ..objfmts.elf.reading import ElfReader
from ..objfmts.macho import consts as macho_consts
from ..objfmts.macho.reading import MachoReader
from .listings import format_listing
from .sweeps import disassemble


##


def disassemble_object(blob: bytes, *, forensic: bool = False) -> str:
    if blob[:4] == ELFMAG:
        return _elf(blob, forensic=forensic)
    if int.from_bytes(blob[:4], 'little') == macho_consts.MH_MAGIC_64:
        return _macho(blob, forensic=forensic)
    raise ObjectFormatError('unrecognized object file (not ELF or 64-bit Mach-O)')


def _elf(blob: bytes, *, forensic: bool) -> str:
    obj = ElfReader().read(blob)
    text = obj.section_bytes('.text')
    symbols = {s.value: s.name for s in obj.symbols if s.section == '.text' and s.name and not s.is_section}
    annotations = _reloc_annotations(
        text, obj.machine_arch,
        [(r.offset, f'{r.symbol}{_addend(r.addend)} (type {r.elf_type})') for r in obj.relocations('.text')],
    )
    return _render(obj.machine_arch, text, symbols, annotations, forensic)


def _macho(blob: bytes, *, forensic: bool) -> str:
    obj = MachoReader().read(blob)
    text = obj.section_bytes('__text')
    text_addr = next((s.addr for s in obj.sections if s.sectname == '__text'), 0)
    symbols = {s.value - text_addr: s.name for s in obj.symbols if s.section_index == 1 and s.defined and s.name}
    annotations = _reloc_annotations(
        text, obj.machine_arch,
        [(r.address, f'{r.symbol or "?"} (type {r.macho_type})') for r in obj.relocations('__text')],
    )
    return _render(obj.machine_arch, text, symbols, annotations, forensic)


def _render(
        arch: Arch,
        text: bytes,
        symbols: ta.Mapping[int, str],
        annotations: ta.Mapping[int, str],
        forensic: bool,
) -> str:
    instructions = disassemble(arch, text, forensic=forensic)
    return format_listing(arch, instructions, symbols=symbols, annotations=annotations)


def _reloc_annotations(
        text: bytes,
        arch: Arch,
        relocs: ta.Sequence[tuple[int, str]],
) -> dict[int, str]:
    # map each relocation's field offset back to the address of the instruction that contains it
    starts = _instruction_starts(text, arch)
    out: dict[int, str] = {}
    for off, note in relocs:
        start = max((s for s in starts if s <= off), default=off)
        out[start] = note if start not in out else f'{out[start]}; {note}'
    return out


def _instruction_starts(text: bytes, arch: Arch) -> list[int]:
    try:
        instructions = disassemble(arch, text)
    except Exception:  # noqa: BLE001
        return list(range(0, len(text), 4 if arch is Arch.ARM64 else 1))
    return [di.address for di in instructions]


def _addend(addend: int) -> str:
    if addend == 0:
        return ''
    return f'+{addend}' if addend > 0 else str(addend)
