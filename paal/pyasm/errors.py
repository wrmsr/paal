"""
The pyasm exception hierarchy.

Fail-closed is a core design rule: anything pyasm does not positively recognize raises rather than guessing. The errors
here are deliberately semantic - callers can distinguish 'your operands cannot encode' from 'these bytes are not a
supported instruction' from 'this object file is outside the supported subset'.
"""


##


class PyasmError(Exception):
    """Base for all pyasm errors."""


class UnsupportedFeatureError(PyasmError):
    """
    Raised when input is positively recognized but deliberately outside pyasm's supported subset (e.g. TLS
    relocations, unsupported sections or object-file features).
    """


class EncodingError(PyasmError):
    """Raised when an instruction cannot be encoded: bad operand combination, out-of-range immediate or branch, ..."""


class DecodingError(PyasmError):
    """Raised when bytes do not decode to a supported instruction."""


class LabelError(PyasmError):
    """Raised on label misuse: rebinding, resolving a label never bound, ..."""


class RelocationError(PyasmError):
    """Raised on relocation construction or resolution failures."""


class SymbolError(PyasmError):
    """Raised on symbol misuse: redefinition, malformed definitions, ..."""


class ObjectFormatError(PyasmError):
    """Raised when reading or writing an object file fails or strays outside the supported subset."""


class AsmParseError(PyasmError):
    """Raised when assembly text cannot be parsed."""
