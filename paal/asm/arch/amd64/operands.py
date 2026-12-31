"""
The amd64 operand vocabulary. Memory operands model the full `disp(base, index, scale)` ModRM/SIB addressing plus
rip-relative and segment-override (`%fs:` / `%gs:` for TLS) forms. `disp` may be an int or a SymbolRef (for
`sym(%rip)`, TLS `@tpoff`/`@gottpoff`/`@tlvp`, and absolute symbolic data references).
"""
import typing as ta

from ....utils import dataclasses as dc
from ....utils.enum import Enum
from ...labels import Label
from ...relocations import SymbolRef
from .registers import Amd64Register
from .registers import Amd64RegisterClass


type Amd64Operand = ta.Union[  # Noqa
    Amd64Register,
    int,
    SymbolRef,
    Label,
    Amd64Memory,
]


##


class Amd64Segment(Enum):
    """Segment override prefix bytes for thread-local memory accesses."""

    FS = 0x64
    GS = 0x65


_GPR = Amd64RegisterClass.GPR

# The rip-relative base pseudo-register: not a real operand register, only an Amd64Memory.base marker.
RIP: ta.Final = Amd64Register('rip', _GPR, 64, -1)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Amd64Memory:
    base: Amd64Register | None = None
    index: Amd64Register | None = None
    scale: int = 1
    disp: int | Label | SymbolRef = 0
    segment: Amd64Segment | None = None

    def __post_init__(self) -> None:
        scale = self.scale
        if scale != 1 and scale not in (2, 4, 8):
            raise ValueError(f'invalid scale: {scale}')
        index = self.index
        base = self.base
        if index is not None:
            if index.cls is not _GPR or index.width != 64:
                raise ValueError('index register must be a 64-bit GPR')
            if index is RIP:
                raise ValueError('rip cannot be a SIB index')
            if index.number == 4:
                raise ValueError('rsp cannot be a SIB index')
        if base is RIP:
            if index is not None:
                raise ValueError('rip-relative addressing takes no index')
        else:
            if base is not None and (base.cls is not _GPR or base.width != 64):
                raise ValueError('base register must be a 64-bit GPR')
            disp = self.disp
            if type(disp) is not int and isinstance(disp, Label):
                raise ValueError('label displacement requires rip-relative addressing')

    @property
    def is_rip_relative(self) -> bool:
        return self.base is RIP


def mem(
        *,
        base: Amd64Register | None = None,
        index: Amd64Register | None = None,
        scale: int = 1,
        disp: int | Label | SymbolRef = 0,
        segment: Amd64Segment | None = None,
) -> Amd64Memory:
    return Amd64Memory(base, index, scale, disp, segment)


def rip(disp: int | Label | SymbolRef) -> Amd64Memory:
    return Amd64Memory(RIP, None, 1, disp)
