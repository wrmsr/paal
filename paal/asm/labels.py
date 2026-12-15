"""
Labels are opaque code-position handles. A label itself is pure identity (plus an optional debug name); binding it to
an offset is the owning CodeBuffer's business, and resolved offsets live in the finished Fragment.
"""


##


class Label:
    __slots__ = ('_name',)

    def __init__(self, name: str | None = None) -> None:
        super().__init__()

        self._name = name

    @property
    def name(self) -> str | None:
        return self._name

    def __repr__(self) -> str:
        if self._name is not None:
            return f'{self.__class__.__name__}({self._name!r})'
        return f'{self.__class__.__name__}@{id(self):x}'
