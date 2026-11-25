"""
The asm exception hierarchy.

Fail-closed is a core design rule: anything asm does not positively recognize raises rather than guessing. The errors
here are deliberately semantic - callers can distinguish 'your operands cannot encode' from 'these bytes are not a
supported instruction' from 'this object file is outside the supported subset'.
"""


##


class AsmError(Exception):
    """Base for all asm errors."""


class UnsupportedFeatureError(AsmError):
    """
    Raised when input is positively recognized but deliberately outside asm's supported subset (e.g. TLS
    relocations, unsupported sections or object-file features).
    """


class EncodingError(AsmError):
    """Raised when an instruction cannot be encoded: bad operand combination, out-of-range immediate or branch, ..."""


class DecodingError(AsmError):
    """Raised when bytes do not decode to a supported instruction."""


class LabelError(AsmError):
    """Raised on label misuse: rebinding, resolving a label never bound, ..."""


class RelocationError(AsmError):
    """Raised on relocation construction or resolution failures."""


class SymbolError(AsmError):
    """Raised on symbol misuse: redefinition, malformed definitions, ..."""


class ObjectFormatError(AsmError):
    """Raised when reading or writing an object file fails or strays outside the supported subset."""


class AsmParseError(AsmError):
    """Raised when assembly text cannot be parsed."""
