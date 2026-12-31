"""Per-compilation interned symbol string table (QBE's `itbl`)."""
from .check import check


##


class StringTable:
    """Dense symbol-name interning table mapping strings <-> integer IDs."""

    __slots__ = (
        '_ids',
        '_strs',
    )

    def __init__(self) -> None:
        super().__init__()

        self._ids: dict[str, int] = {}
        self._strs: list[str] = []

    def intern(self, s: str) -> int:
        i = self._ids.get(s)
        if i is None:
            i = len(self._strs)
            self._ids[s] = i
            self._strs.append(s)
        return i

    def str_(self, id_: int) -> str:
        check(id_ < len(self._strs))
        return self._strs[id_]
