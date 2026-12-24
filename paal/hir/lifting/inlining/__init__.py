"""
Call dispatch, polymorphic splitting, constructor/bound-call lifting, genexpr fusion, and CFG-level function splicing.
"""
from ..capabilities.inliningstate import DEFAULT_INLINING_CONFIG
from ..capabilities.inliningstate import InliningConfig
from .common import NO_BOUND_SELF
from .common import LiftInstrFn
from .common import is_plain_code
from .core import Inliner
from .core import Splicer
