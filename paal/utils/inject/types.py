import typing as ta

from .. import dataclasses as dc


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class Tag:
    """Marker for use inside `typing.Annotated[T, Tag(tag)]`."""

    tag: ta.Any
