class AsmError(Exception):
    """Base for all asm errors."""


class RelocationError(AsmError):
    """Raised on relocation construction or resolution failures."""
