"""Exception hierarchy for the `x.llpy2` typed low-level Python compiler."""


##


class Llpy2Error(Exception):
    """Base error for all `x.llpy2` compilation stages."""


class TypeAnnotationError(Llpy2Error):
    """Invalid or unsupported `x.llpy2` type annotation."""


class SemaError(Llpy2Error):
    """Type-checking, name-resolution, or generic instantiation error."""


class OwnershipError(SemaError):
    """Affine ownership violation (use-after-move, double-consume, or unconsumed leak)."""


class BorrowError(SemaError):
    """Borrow exclusivity violation (mutating or moving a value while borrowed)."""


class RegionError(SemaError):
    """Lexical region/lifetime violation (borrowed reference or slice escaping its scope)."""


class LowerError(Llpy2Error):
    """Error lowering typed IR into backend representations (`paal.tools.c.ir` or `paal.mir`)."""


class CImportError(Llpy2Error):
    """Error introspecting C headers via `paal.tools.c`."""


class GlueError(Llpy2Error):
    """Error synthesizing CPython C-extension glue IR."""
