"""
Pure-Python, `array.array`-backed open-addressed hash set for signed 64-bit integers (`HashIntSet`).
Zero `__paal__` annotations and zero fallback to builtin `set`/`dict`.
"""
# ruff: noqa: SLF001, SIM110  (same-class slot access & explicit unboxed loops instead of generator expressions)
import array
import typing as ta


##


_MIN_CAP = 8
_HASH_MULT = 0x45D9F3B
_HASH_MASK30 = 0x3FFFFFFF


class HashIntSet:
    """
    Open-addressed linear-probing integer set backed by `array('q')` keys and `array('B')` slot states
    (`0 = empty`, `1 = occupied`, `2 = tombstone`). Supports arbitrary signed 64-bit integers.
    """

    __slots__ = (
        '_keys',
        '_states',
        '_len',
        '_used',
    )
    __hash__ = None  # type: ignore[assignment]

    def __init__(self, iterable: ta.Iterable[int] | None = None, *, capacity: int = _MIN_CAP) -> None:
        cap = _MIN_CAP
        while cap < capacity:
            cap <<= 1
        self._keys: array.array[int] = array.array('q', [0]) * cap
        self._states: array.array[int] = array.array('B', [0]) * cap
        self._len: int = 0
        self._used: int = 0
        if iterable is not None:
            for x in iterable:
                self.add(x)

    def _rehash(self, new_cap: int) -> None:
        old_keys = self._keys
        old_states = self._states
        old_n = len(old_states)
        new_keys: array.array[int] = array.array('q', [0]) * new_cap
        new_states: array.array[int] = array.array('B', [0]) * new_cap
        mask = new_cap - 1
        count = 0
        for i in range(old_n):
            if old_states[i] == 1:
                k = old_keys[i]
                idx = (((k ^ (k >> 16) ^ (k >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
                while new_states[idx] != 0:
                    idx = (idx + 1) & mask
                new_keys[idx] = k
                new_states[idx] = 1
                count += 1
        self._keys = new_keys
        self._states = new_states
        self._len = count
        self._used = count

    def clear(self) -> None:
        states = self._states
        n = len(states)
        for i in range(n):
            states[i] = 0
        self._len = 0
        self._used = 0

    def copy(self) -> HashIntSet:
        out = HashIntSet.__new__(HashIntSet)
        out._keys = array.array('q', self._keys)
        out._states = array.array('B', self._states)
        out._len = self._len
        out._used = self._used
        return out

    def add(self, x: int) -> None:
        states = self._states
        n = len(states)
        if n == 0:
            self._rehash(_MIN_CAP)
            states = self._states
            n = len(states)
        elif (self._used + 1) * 3 >= n * 2:
            # Grow when live load >= 50%, otherwise compact tombstones at the same capacity.
            new_cap = n * 2 if (self._len + 1) * 2 >= n else n
            self._rehash(new_cap)
            states = self._states
            n = len(states)

        keys = self._keys
        mask = n - 1
        idx = (((x ^ (x >> 16) ^ (x >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        first_tomb = -1
        while True:
            st = states[idx]
            if st == 0:
                dst = first_tomb if first_tomb >= 0 else idx
                keys[dst] = x
                states[dst] = 1
                self._len += 1
                if first_tomb < 0:
                    self._used += 1
                return
            if st == 1:
                if keys[idx] == x:
                    return
            elif first_tomb < 0:
                first_tomb = idx
            idx = (idx + 1) & mask

    def has(self, x: int) -> bool:
        states = self._states
        n = len(states)
        if n == 0:
            return False
        keys = self._keys
        mask = n - 1
        idx = (((x ^ (x >> 16) ^ (x >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        while True:
            st = states[idx]
            if st == 0:
                return False
            if st == 1 and keys[idx] == x:
                return True
            idx = (idx + 1) & mask

    def __contains__(self, x: object) -> bool:
        if type(x) is not int:
            return False
        return self.has(x)

    def discard(self, x: int) -> None:
        states = self._states
        n = len(states)
        if n == 0:
            return
        keys = self._keys
        mask = n - 1
        idx = (((x ^ (x >> 16) ^ (x >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        while True:
            st = states[idx]
            if st == 0:
                return
            if st == 1 and keys[idx] == x:
                states[idx] = 2
                self._len -= 1
                return
            idx = (idx + 1) & mask

    def remove(self, x: int) -> None:
        states = self._states
        n = len(states)
        if n == 0:
            raise KeyError(x)
        keys = self._keys
        mask = n - 1
        idx = (((x ^ (x >> 16) ^ (x >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        while True:
            st = states[idx]
            if st == 0:
                raise KeyError(x)
            if st == 1 and keys[idx] == x:
                states[idx] = 2
                self._len -= 1
                return
            idx = (idx + 1) & mask

    def pop(self) -> int:
        if self._len == 0:
            raise KeyError('pop from an empty HashIntSet')
        states = self._states
        keys = self._keys
        n = len(states)
        for i in range(n):
            if states[i] == 1:
                states[i] = 2
                self._len -= 1
                return keys[i]
        raise KeyError('pop from an empty HashIntSet')

    def __len__(self) -> int:
        return self._len

    def __bool__(self) -> bool:
        return self._len != 0

    def union_update(self, other: HashIntSet) -> None:
        o_states = other._states
        o_keys = other._keys
        n = len(o_states)
        for i in range(n):
            if o_states[i] == 1:
                self.add(o_keys[i])

    def diff_update(self, other: HashIntSet) -> None:
        o_states = other._states
        o_keys = other._keys
        n = len(o_states)
        for i in range(n):
            if o_states[i] == 1:
                self.discard(o_keys[i])

    def inter_update(self, other: HashIntSet) -> None:
        states = self._states
        keys = self._keys
        n = len(states)
        for i in range(n):
            if states[i] == 1 and not other.has(keys[i]):
                states[i] = 2
                self._len -= 1

    def isdisjoint(self, other: HashIntSet) -> bool:
        if self._len <= other._len:
            a, b = self, other
        else:
            a, b = other, self
        a_states = a._states
        a_keys = a._keys
        n = len(a_states)
        for i in range(n):
            if a_states[i] == 1 and b.has(a_keys[i]):
                return False
        return True

    def equal(self, other: HashIntSet) -> bool:
        if self._len != other._len:
            return False
        states = self._states
        keys = self._keys
        n = len(states)
        for i in range(n):
            if states[i] == 1 and not other.has(keys[i]):
                return False
        return True

    def __eq__(self, other: object) -> bool:
        if isinstance(other, HashIntSet):
            return self.equal(other)
        return NotImplemented

    def __ior__(self, other: HashIntSet) -> ta.Self:
        self.union_update(other)
        return self

    def __iand__(self, other: HashIntSet) -> ta.Self:
        self.inter_update(other)
        return self

    def __isub__(self, other: HashIntSet) -> ta.Self:
        self.diff_update(other)
        return self

    def to_list(self) -> list[int]:
        out: list[int] = []
        states = self._states
        keys = self._keys
        n = len(states)
        for i in range(n):
            if states[i] == 1:
                out.append(keys[i])
        return out

    def __iter__(self) -> ta.Iterator[int]:
        states = self._states
        keys = self._keys
        n = len(states)
        for i in range(n):
            if states[i] == 1:
                yield keys[i]

    def __repr__(self) -> str:
        return f'HashIntSet({self.to_list()!r})'
