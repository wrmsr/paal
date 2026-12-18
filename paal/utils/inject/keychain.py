import collections
import itertools
import typing as ta
import weakref

from .. import dataclasses as dc
from .keys import Key


if ta.TYPE_CHECKING:
    from .injector import Injector


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
@dc.class_options(terse_repr=True)
class KeyChainEntry:
    key: Key

    _: dc.KW_ONLY

    injector_ref: weakref.ref[Injector] | None = None

    @property
    def injector(self) -> Injector | None:
        if (ir := self.injector_ref) is None:
            return None
        return ir()


@ta.final
class KeyChain(ta.Sequence[KeyChainEntry]):
    def __init__(self) -> None:
        super().__init__()

        self._entries: collections.deque[KeyChainEntry] = collections.deque()

    def __hash__(self) -> int:
        raise TypeError(self)

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}([{", ".join(map(repr, self))}])'

    def add(
            self,
            *keys: Key,
            injector: Injector | None = None,
            where: ta.Literal['head', 'tail'] = 'tail',
    ) -> KeyChain:
        entries = [
            KeyChainEntry(
                key,
                injector_ref=weakref.ref(injector) if injector is not None else None,
            )
            for key in keys
        ]

        if where == 'head':
            self._entries.extendleft(reversed(entries))
        elif where == 'tail':
            self._entries.extend(entries)
        else:
            raise ValueError(where)

        return self

    @classmethod
    def prepend(
            cls,
            chain: KeyChain | None,
            *keys: Key,
            injector: Injector | None = None,
    ) -> KeyChain:
        if chain is None:
            chain = cls()
        return chain.add(*keys, injector=injector, where='head')

    def render(
            self,
            *,
            indent: str | None = '  ',
            suffix: str | None = ' ->',
            head: ta.Sequence[KeyChainEntry] | None = None,
            tail: ta.Sequence[KeyChainEntry] | None = None,
    ) -> str:
        head = head or ()
        tail = tail or ()

        cl = len(self._entries) + len(head) + len(tail)
        return '\n'.join([
            ''.join([
                indent or '',
                repr(e.key),
                suffix if suffix and i < cl - 1 else '',
            ])
            for i, e in enumerate(itertools.chain(head, self._entries, tail))
        ])

    def __bool__(self) -> bool:
        return len(self._entries) > 0

    def __len__(self) -> int:
        return len(self._entries)

    def __iter__(self) -> ta.Iterator[KeyChainEntry]:
        return iter(self._entries)

    @ta.overload
    def __getitem__(self, index: int, /) -> KeyChainEntry: ...

    @ta.overload
    def __getitem__(self, index: slice, /) -> ta.Sequence[KeyChainEntry]: ...

    def __getitem__(self, index: int | slice, /) -> KeyChainEntry | ta.Sequence[KeyChainEntry]:
        if isinstance(index, int):
            return self._entries[index]
        if isinstance(index, slice):
            return tuple(itertools.islice(self, *index.indices(len(self._entries))))
        raise TypeError(index)

    @property
    def keys(self) -> tuple[Key, ...]:
        return tuple(e.key for e in self._entries)

    def injectors(self) -> ta.AbstractSet[Injector]:
        dct: dict[Injector, None] = {}
        for e in self._entries:
            if (i := e.injector) is not None and i not in dct:
                dct[i] = None
        return dct.keys()
