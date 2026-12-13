"""
The amd64 operand vocabulary. Memory operands model the full `disp(base, index, scale)` ModRM/SIB addressing plus
rip-relative forms; segment overrides are intentionally absent (TLS is out of scope). `disp` may be an int or a
SymbolRef (for `sym(%rip)` and absolute symbolic data references).
"""
import typing as ta

from ...utils import check
from ...utils import dataclasses as dc
from ..labels import Label
from ..relocations import SymbolRef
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


# The rip-relative base pseudo-register: not a real operand register, only an Amd64Memory.base marker.
RIP: ta.Final = Amd64Register('rip', Amd64RegisterClass.GPR, 64, -1)


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True, unboxed='auto')
class Amd64Memory:
    base: Amd64Register | None = None
    index: Amd64Register | None = None
    scale: int = 1
    disp: int | Label | SymbolRef = 0

    def __post_init__(self) -> None:
        check.arg(self.scale in (1, 2, 4, 8), lambda: f'invalid scale: {self.scale}')
        if self.index is not None:
            check.arg(self.index.cls is Amd64RegisterClass.GPR and self.index.width == 64)
            check.arg(self.index is not RIP)
            check.arg(self.index.number != 4, 'rsp cannot be a SIB index')
        if self.base is not None and self.base is not RIP:
            check.arg(self.base.cls is Amd64RegisterClass.GPR and self.base.width == 64)
        if self.base is RIP:
            check.arg(self.index is None, 'rip-relative addressing takes no index')
        else:
            check.arg(not isinstance(self.disp, Label), 'label displacement requires rip-relative addressing')

    @property
    def is_rip_relative(self) -> bool:
        return self.base is RIP


def mem(
        *,
        base: Amd64Register | None = None,
        index: Amd64Register | None = None,
        scale: int = 1,
        disp: int | Label | SymbolRef = 0,
) -> Amd64Memory:
    return Amd64Memory(base, index, scale, disp)


def rip(disp: int | Label | SymbolRef) -> Amd64Memory:
    return Amd64Memory(RIP, None, 1, disp)
