"""Typed exception and source-location hierarchy for `paal.tools.c`."""
from ...utils import dataclasses as dc


##


@dc.dataclass(frozen=True, slots=True)
class SourceLocation:
    filename: str = '<unknown>'
    line: int = 0
    column: int = 0

    def format(self) -> str:
        if self.line <= 0:
            return self.filename
        if self.column <= 0:
            return f'{self.filename}:{self.line}'
        return f'{self.filename}:{self.line}:{self.column}'


class CCompilerError(Exception):
    def __init__(self, message: str, *, location: SourceLocation | None = None) -> None:
        super().__init__(message)

        self._message = message
        self._location = location

    @property
    def message(self) -> str:
        return self._message

    @property
    def location(self) -> SourceLocation | None:
        return self._location

    def __str__(self) -> str:
        if self._location is not None:
            return f'{self._location.format()}: {self._message}'
        return self._message


class ConfigError(CCompilerError):
    pass


class PreprocessError(CCompilerError):
    pass


class ParseError(CCompilerError):
    pass


class TypeCheckError(CCompilerError):
    pass


class LowerError(CCompilerError):
    pass


class IrVerifyError(CCompilerError):
    pass


class CodeGenError(CCompilerError):
    pass


class LinkError(CCompilerError):
    pass
