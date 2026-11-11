"""
Internal error/assertion helpers, replacing qbe's ``die_``/``err`` and the pervasive ``assert``.

``check`` stands in for C ``assert`` (forbidden as a bare statement here); ``die`` for internal "unreachable"/bug
conditions; ``err`` for fatal user-facing errors (e.g. malformed IL), which carry the current parse location.
"""
import typing as ta


T = ta.TypeVar('T')


##


class QbeError(Exception):
    pass


class QbeCheckError(QbeError):
    pass


class QbeDieError(QbeError):
    pass


class QbeParseError(QbeError):
    pass


##
# Current parse location, set by the parser so that ``err`` can report ``qbe:path:line:``.


inpath: str = '-'
lnum: int = 0


def set_inpath(p: str) -> None:
    global inpath

    inpath = p


def set_lnum(n: int) -> None:
    global lnum

    lnum = n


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


def err(msg: str) -> ta.NoReturn:
    raise QbeParseError(f'qbe:{inpath}:{lnum}: {msg}')
