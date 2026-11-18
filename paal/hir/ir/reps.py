
from ...utils.enum import Enum


##


class Rep(Enum):
    """How a value is held where the code runs."""

    REF = 'ref'      # a stack reference: a _PyStackRef's bits
    INT = 'int'      # a machine integer, always in the compact range (its magnitude under 2**30)
    FLOAT = 'float'  # a double
    BOOL = 'bool'    # 0 or 1
