"""Source span and position tracking for `paal.tools.c.parsing`."""
from ....utils import dataclasses as dc
from ..errors import SourceLocation


##


@dc.dataclass(frozen=True, slots=True)
class SourceSpan:
    filename: str = '<input>'
    line: int = 0
    column: int = 0
    end_line: int = 0
    end_column: int = 0

    def to_location(self) -> SourceLocation:
        return SourceLocation(self.filename, self.line, self.column)

    def merge(self, other: SourceSpan) -> SourceSpan:
        if other.line == 0:
            return self
        if self.line == 0:
            return other
        return SourceSpan(
            filename=self.filename,
            line=self.line,
            column=self.column,
            end_line=other.end_line or other.line,
            end_column=other.end_column or other.column,
        )


EMPTY_SPAN = SourceSpan()
