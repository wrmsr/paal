import abc
import typing as ta

from .. import dataclasses as dc
from ..abstract import Abstract
lazy from .impl import elements as _elements


type Elemental = Element | Elements | ElementGenerator

type ElementsRewriter = ta.Callable[[Elements], Elements]


##


class Element(Abstract):
    """Base class for all injector configuration elements."""


class ElementGenerator(Abstract):
    @abc.abstractmethod
    def __iter__(self) -> ta.Iterator[Element]:
        raise NotImplementedError


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class Elements:
    es: tuple[Element, ...] = ()
    cs: tuple[Elements, ...] = ()

    def __iter__(self) -> ta.Iterator[Element]:
        if self.es:
            yield from self.es
        if self.cs:
            for c in self.cs:
                yield from c

    @property
    def debug(self) -> list[Element]:
        return list(self)


def as_elements(*args: Elemental) -> Elements:
    es: list[Element] = []
    cs: list[Elements] = []

    def rec(a: ta.Any) -> None:
        if isinstance(a, Element):
            es.append(a)
        elif isinstance(a, Elements):
            cs.append(a)
        elif isinstance(a, ElementGenerator):
            for n in a:
                rec(n)
        else:
            raise TypeError(a)

    for a in args:
        rec(a)

    if not es and len(cs) == 1:
        return cs[0]

    return Elements(tuple(es), tuple(cs))


def iter_elements(*args: Elemental) -> ta.Iterator[Element]:
    for a in args:
        if isinstance(a, Element):
            yield a
        elif isinstance(a, (Elements, ElementGenerator)):
            yield from a
        else:
            raise TypeError(a)


##


class CollectedElements(Abstract):
    pass


def collect_elements(es: Elements | CollectedElements) -> CollectedElements:
    return _elements.collect_elements(es)
