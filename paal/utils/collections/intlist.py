"""
Pure-Python, `array.array`-backed growable integer list (`IntList`).
Zero `__paal__` annotations and zero fallback to builtin `list`.
"""
# ruff: noqa: SLF001, SIM110  (same-class slot access & explicit unboxed loops instead of generator expressions)
import array
import typing as ta


##


class IntList:
    """Typed growable signed 64-bit integer list backed by `array('q')`."""

    __slots__ = ('_data',)
    __hash__ = None  # type: ignore[assignment]

    def __init__(self, iterable: ta.Iterable[int] | None = None) -> None:
        if iterable is None:
            self._data: array.array[int] = array.array('q')
        elif isinstance(iterable, IntList):
            self._data = array.array('q', iterable._data)
        else:
            self._data = array.array('q', iterable)

    def append(self, x: int) -> None:
        self._data.append(x)

    def pop(self) -> int:
        return self._data.pop()

    def extend(self, iterable: ta.Iterable[int]) -> None:
        if isinstance(iterable, IntList):
            src = iterable._data
            dst = self._data
            for x in src:
                dst.append(x)
        else:
            dst = self._data
            for x in iterable:
                dst.append(x)

    def clear(self) -> None:
        del self._data[:]

    def copy(self) -> IntList:
        out = IntList.__new__(IntList)
        out._data = array.array('q', self._data)
        return out

    def reverse(self) -> None:
        data = self._data
        lo = 0
        hi = len(data) - 1
        while lo < hi:
            tmp = data[lo]
            data[lo] = data[hi]
            data[hi] = tmp
            lo += 1
            hi -= 1

    def __getitem__(self, idx: int) -> int:
        return self._data[idx]

    def __setitem__(self, idx: int, val: int) -> None:
        self._data[idx] = val

    def __len__(self) -> int:
        return len(self._data)

    def __bool__(self) -> bool:
        return len(self._data) != 0

    def __contains__(self, x: object) -> bool:
        if type(x) is not int:
            return False
        data = self._data
        for v in data:
            if v == x:
                return True
        return False

    def __eq__(self, other: object) -> bool:
        if isinstance(other, IntList):
            a = self._data
            b = other._data
            n = len(a)
            if n != len(b):
                return False
            for i in range(n):
                if a[i] != b[i]:
                    return False
            return True
        return NotImplemented

    def __iter__(self) -> ta.Iterator[int]:
        return iter(self._data)

    def sum(self) -> int:
        tot = 0
        data = self._data
        for v in data:
            tot += v
        return tot

    def to_list(self) -> list[int]:
        return list(self._data)

    def __repr__(self) -> str:
        return f'IntList({list(self._data)!r})'
