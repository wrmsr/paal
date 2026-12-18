"""
Call dispatch, polymorphic splitting, constructor/bound-call lifting, genexpr fusion, and CFG-level function splicing.
"""
from .common import NO_BOUND_SELF
from .core import Inliner
