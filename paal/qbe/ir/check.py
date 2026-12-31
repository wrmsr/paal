"""
Internal error/assertion helpers, replacing qbe's ``die_``/``err`` and the pervasive ``assert``.

``check`` stands in for C ``assert`` (forbidden as a bare statement here); ``die`` for internal "unreachable"/bug
conditions; ``err`` for fatal user-facing errors (e.g. malformed IL), optionally carrying a frontend `SourceLoc`.
"""
import typing as ta

from ..lite.check import QbeCheckError
from ..lite.check import QbeDieError
from ..lite.check import QbeParseError


if ta.TYPE_CHECKING:
    from .options import SourceLoc


T = ta.TypeVar('T')


##


def check(cond: object, msg: str = '') -> None:
    if not cond:
        raise QbeCheckError(msg or 'check failed')


def nn(x: T | None) -> T:
    """Assert-not-None: the analog of C's blind pointer dereference, with a real check."""

    if x is None:
        raise QbeCheckError('unexpected None')
    return x


def die(*parts: object) -> ta.NoReturn:
    raise QbeDieError(' '.join(str(p) for p in parts))


def err(msg: str, loc: SourceLoc | None = None) -> ta.NoReturn:
    if loc is not None:
        raise QbeParseError(f'qbe:{loc.path}:{loc.line}: {msg}')
    raise QbeParseError(f'qbe:-:0: {msg}')
