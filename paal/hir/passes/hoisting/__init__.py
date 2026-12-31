"""Loop-invariant hoisting, box elision, scalar-field caching, and array-lock/cache passes."""
from .core import (
    HoistInvariants,
    HoistUnboxes,
)

from .factrules import (
    default_entry_fact_matcher,
)

from .hoistrules import (
    default_hoist_op_matcher,
)
