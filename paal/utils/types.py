import types
import typing as ta


T = ta.TypeVar('T')


##


ExcInfo: ta.TypeAlias = tuple[
    type[BaseException],
    BaseException,
    types.TracebackType,
]

OptExcInfo: ta.TypeAlias = tuple[
    type[BaseException] | None,
    BaseException | None,
    types.TracebackType | None,
]


def opt_exc_info(exc_info: ExcInfo | OptExcInfo | None) -> OptExcInfo:
    if exc_info is None:
        return (None, None, None)
    return exc_info


##


BUILTIN_SCALAR_ITERABLE_TYPES: tuple[type, ...] = (
    bytearray,
    bytes,
    str,
)
