from ...utils import dataclasses as dc


##
# Stackmap location kinds (for generic `O.coldmap` sites).


LOC_REG = 0
LOC_SLOT = 1
LOC_CONST = 2
LOC_UNDEF = 3
LOC_SLOT_ADDR = 4


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class StackMapLoc:
    """Resolved physical location of one observed value at an `O.coldmap` site."""

    kind: int  # LOC_REG | LOC_SLOT | LOC_CONST | LOC_UNDEF | LOC_SLOT_ADDR
    val: int  # phys reg index (LOC_REG), signed fp byte offset (LOC_SLOT / LOC_SLOT_ADDR), or 64-bit bits (LOC_CONST)
    cls: int  # KW | KL | KS | KD
