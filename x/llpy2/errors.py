"""Exception hierarchy for the `x.llpy2` typed low-level Python compiler."""


##


class Llpy2Error(Exception):
    """Base error for all `x.llpy2` compilation stages."""


class TypeAnnotationError(Llpy2Error):
    """Invalid or unsupported `x.llpy2` type annotation."""


class LowerError(Llpy2Error):
    """Error lowering typed Python AST into `paal.tools.c.ir`."""


class CImportError(Llpy2Error):
    """Error introspecting C headers via `paal.tools.c`."""


class GlueError(Llpy2Error):
    """Error synthesizing CPython C-extension glue IR."""
