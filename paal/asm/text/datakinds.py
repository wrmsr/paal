"""Data-directive item sizes and the absolute-relocation kinds used for symbolic data items."""
import typing as ta

from ..arch.amd64.relocationkinds import Amd64RelocationKind
from ..arch.arm64.lite.fields import Arm64RelocationKind
from ..arches import Arch
from ..lite.relocations import RelocationKind


##


DATA_ITEM_SIZES: ta.Mapping[str, int] = frozendict({
    '.byte': 1,
    '.short': 2,
    '.hword': 2,
    '.value': 2,
    '.word': 2,
    '.int': 4,
    '.long': 4,
    '.quad': 8,
})


def data_item_size(arch: Arch, directive: str) -> int:
    """Return byte width of a GAS data directive (`.word` is 4 bytes on ARM64, 2 bytes on AMD64)."""

    if directive == '.word' and arch is Arch.ARM64:
        return 4
    return DATA_ITEM_SIZES[directive]


def abs_kind(arch: Arch, size: int) -> RelocationKind:
    if arch is Arch.AMD64:
        if size == 8:
            return Amd64RelocationKind.ABS64
        if size == 4:
            return Amd64RelocationKind.ABS32
    elif arch is Arch.ARM64:
        if size == 8:
            return Arm64RelocationKind.ABS64
    raise ValueError(f'no absolute relocation for {size}-byte data item on {arch}')
