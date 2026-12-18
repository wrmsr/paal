import re
import typing as ta

from ... import check
from ... import dataclasses as dc
from ...abstract import Abstract
from .configs import UniqueConfig


type NamedCasing = ta.Literal[
    'snake',
    'upper_snake',
    'camel',
    'lower_camel',
    'kebab',
    'upper_kebab',
]


##


_WORD_SPLIT_RE: ta.Final = re.compile(
    r'[A-Z]+(?=[A-Z][a-z]|\d|\b)|[A-Z]?[a-z]+|\d+|[A-Z]+',
)


def split_casing_words(name: str) -> list[str]:
    parts: list[str] = []
    for chunk in re.split(r'[_\-]+', name):
        if not chunk:
            continue
        parts.extend(m.lower() for m in _WORD_SPLIT_RE.findall(chunk))
    return parts


def join_casing_words(words: ta.Sequence[str], casing: NamedCasing) -> str:
    if not words:
        return ''
    if casing == 'snake':
        return '_'.join(w.lower() for w in words)
    if casing == 'upper_snake':
        return '_'.join(w.upper() for w in words)
    if casing == 'kebab':
        return '-'.join(w.lower() for w in words)
    if casing == 'upper_kebab':
        return '-'.join(w.upper() for w in words)
    if casing == 'camel':
        return ''.join(w.capitalize() for w in words)
    if casing == 'lower_camel':
        return words[0].lower() + ''.join(w.capitalize() for w in words[1:])
    raise ValueError(f'Unknown casing: {casing!r}')


_VALID_CASINGS: ta.Final[frozenset[str]] = frozenset({
    'snake',
    'upper_snake',
    'camel',
    'lower_camel',
    'kebab',
    'upper_kebab',
})


##


class Naming(UniqueConfig, Abstract):
    pass


@ta.final
@dc.dataclass(frozen=True, slots=True)
class CasingNaming(Naming):
    casing: NamedCasing

    def __post_init__(self) -> None:
        check.in_(self.casing, _VALID_CASINGS)


@ta.overload
def as_naming(naming: Naming | NamedCasing) -> Naming: ...


@ta.overload
def as_naming(naming: Naming | NamedCasing | None) -> Naming | None: ...


def as_naming(naming: Naming | NamedCasing | None) -> Naming | None:
    if naming is None:
        return None
    if isinstance(naming, Naming):
        return naming
    return CasingNaming(naming)


def translate_name(n: str, e: Naming) -> str:
    check.non_empty_str(n)
    check.not_equal(set(n), {'_'})

    n1 = n.lstrip('_')
    pfx = '_' * (len(n) - len(n1))
    n2 = n1.rstrip('_')
    sfx = '_' * (len(n1) - len(n2))
    ps = split_casing_words(n2)

    if isinstance(e, CasingNaming):
        r = join_casing_words(ps, e.casing)
    else:
        raise TypeError(e)

    return pfx + r + sfx
