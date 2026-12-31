"""
Call dispatch, polymorphic splitting, constructor/bound-call lifting, genexpr fusion, and CFG-level function splicing.
"""
from ..capabilities.inliningstate import (
    DEFAULT_INLINING_CONFIG,
    InliningConfig,
)

from .common import (
    NO_BOUND_SELF,
    LiftInstrFn,
    is_plain_code,
)

from .core import (
    Inliner,
    Splicer,
)
