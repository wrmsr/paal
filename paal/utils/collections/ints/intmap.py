# ruff: noqa: SLF001 SIM110
"""
Pure-Python, `array.array`-backed open-addressed integer maps:

- `IntIntMap`: signed 64-bit `int -> int` map (`array('q')` keys, `array('q')` values, `array('B')` states).
- `IntMap[V]`: signed 64-bit `int -> V` map (`array('q')` keys, `list[V | None]` values, `array('B')` states).

Zero `__paal__` annotations and zero fallback to builtin `dict`.
"""
import array
import typing as ta


##


V = ta.TypeVar('V')
D = ta.TypeVar('D')

_MIN_CAP = 8
_HASH_MULT = 0x45D9F3B
_HASH_MASK30 = 0x3FFFFFFF


class IntIntMap:
    """Open-addressed `int -> int` map backed by `array('q')` keys/values and `array('B')` slot states."""

    __slots__ = (
        '_keys',
        '_vals',
        '_states',
        '_len',
        '_used',
    )

    def __init__(self, items: ta.Iterable[tuple[int, int]] | None = None, *, capacity: int = _MIN_CAP) -> None:
        cap = _MIN_CAP
        while cap < capacity:
            cap <<= 1
        self._keys: array.array[int] = array.array('q', [0]) * cap
        self._vals: array.array[int] = array.array('q', [0]) * cap
        self._states: array.array[int] = array.array('B', [0]) * cap
        self._len: int = 0
        self._used: int = 0
        if items is not None:
            for k, v in items:
                self.put(k, v)

    def _rehash(self, new_cap: int) -> None:
        old_keys = self._keys
        old_vals = self._vals
        old_states = self._states
        old_n = len(old_states)
        new_keys: array.array[int] = array.array('q', [0]) * new_cap
        new_vals: array.array[int] = array.array('q', [0]) * new_cap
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
                new_vals[idx] = old_vals[i]
                new_states[idx] = 1
                count += 1
        self._keys = new_keys
        self._vals = new_vals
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

    def copy(self) -> IntIntMap:
        out = IntIntMap.__new__(IntIntMap)
        out._keys = array.array('q', self._keys)
        out._vals = array.array('q', self._vals)
        out._states = array.array('B', self._states)
        out._len = self._len
        out._used = self._used
        return out

    def put(self, key: int, val: int) -> None:
        states = self._states
        n = len(states)
        if n == 0:
            self._rehash(_MIN_CAP)
            states = self._states
            n = len(states)
        elif (self._used + 1) * 3 >= n * 2:
            new_cap = n * 2 if (self._len + 1) * 2 >= n else n
            self._rehash(new_cap)
            states = self._states
            n = len(states)

        keys = self._keys
        vals = self._vals
        mask = n - 1
        idx = (((key ^ (key >> 16) ^ (key >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        first_tomb = -1
        while True:
            st = states[idx]
            if st == 0:
                dst = first_tomb if first_tomb >= 0 else idx
                keys[dst] = key
                vals[dst] = val
                states[dst] = 1
                self._len += 1
                if first_tomb < 0:
                    self._used += 1
                return
            if st == 1:
                if keys[idx] == key:
                    vals[idx] = val
                    return
            elif first_tomb < 0:
                first_tomb = idx
            idx = (idx + 1) & mask

    def __setitem__(self, key: int, val: int) -> None:
        self.put(key, val)

    def get_int(self, key: int, default: int = -1) -> int:
        states = self._states
        n = len(states)
        if n == 0:
            return default
        keys = self._keys
        mask = n - 1
        idx = (((key ^ (key >> 16) ^ (key >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        while True:
            st = states[idx]
            if st == 0:
                return default
            if st == 1 and keys[idx] == key:
                return self._vals[idx]
            idx = (idx + 1) & mask

    @ta.overload
    def get(self, key: int) -> int | None: ...

    @ta.overload
    def get(self, key: int, default: D) -> int | D: ...

    def get(self, key: int, default: ta.Any = None) -> ta.Any:
        states = self._states
        n = len(states)
        if n == 0:
            return default
        keys = self._keys
        mask = n - 1
        idx = (((key ^ (key >> 16) ^ (key >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        while True:
            st = states[idx]
            if st == 0:
                return default
            if st == 1 and keys[idx] == key:
                return self._vals[idx]
            idx = (idx + 1) & mask

    def __getitem__(self, key: int) -> int:
        states = self._states
        n = len(states)
        if n == 0:
            raise KeyError(key)
        keys = self._keys
        mask = n - 1
        idx = (((key ^ (key >> 16) ^ (key >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        while True:
            st = states[idx]
            if st == 0:
                raise KeyError(key)
            if st == 1 and keys[idx] == key:
                return self._vals[idx]
            idx = (idx + 1) & mask

    def setdefault(self, key: int, default: int = 0) -> int:
        states = self._states
        n = len(states)
        if n == 0:
            self._rehash(_MIN_CAP)
            states = self._states
            n = len(states)
        elif (self._used + 1) * 3 >= n * 2:
            new_cap = n * 2 if (self._len + 1) * 2 >= n else n
            self._rehash(new_cap)
            states = self._states
            n = len(states)

        keys = self._keys
        vals = self._vals
        mask = n - 1
        idx = (((key ^ (key >> 16) ^ (key >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        first_tomb = -1
        while True:
            st = states[idx]
            if st == 0:
                dst = first_tomb if first_tomb >= 0 else idx
                keys[dst] = key
                vals[dst] = default
                states[dst] = 1
                self._len += 1
                if first_tomb < 0:
                    self._used += 1
                return default
            if st == 1:
                if keys[idx] == key:
                    return vals[idx]
            elif first_tomb < 0:
                first_tomb = idx
            idx = (idx + 1) & mask

    def has(self, key: int) -> bool:
        states = self._states
        n = len(states)
        if n == 0:
            return False
        keys = self._keys
        mask = n - 1
        idx = (((key ^ (key >> 16) ^ (key >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        while True:
            st = states[idx]
            if st == 0:
                return False
            if st == 1 and keys[idx] == key:
                return True
            idx = (idx + 1) & mask

    def __contains__(self, key: object) -> bool:
        if type(key) is not int:
            return False
        return self.has(key)

    def __delitem__(self, key: int) -> None:
        states = self._states
        n = len(states)
        if n == 0:
            raise KeyError(key)
        keys = self._keys
        mask = n - 1
        idx = (((key ^ (key >> 16) ^ (key >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        while True:
            st = states[idx]
            if st == 0:
                raise KeyError(key)
            if st == 1 and keys[idx] == key:
                states[idx] = 2
                self._len -= 1
                return
            idx = (idx + 1) & mask

    def pop_int(self, key: int, default: int = -1) -> int:
        states = self._states
        n = len(states)
        if n == 0:
            return default
        keys = self._keys
        mask = n - 1
        idx = (((key ^ (key >> 16) ^ (key >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        while True:
            st = states[idx]
            if st == 0:
                return default
            if st == 1 and keys[idx] == key:
                v = self._vals[idx]
                states[idx] = 2
                self._len -= 1
                return v
            idx = (idx + 1) & mask

    def __len__(self) -> int:
        return self._len

    def __bool__(self) -> bool:
        return self._len != 0

    def keys(self) -> ta.Iterator[int]:
        states = self._states
        keys = self._keys
        n = len(states)
        for i in range(n):
            if states[i] == 1:
                yield keys[i]

    def values(self) -> ta.Iterator[int]:
        states = self._states
        vals = self._vals
        n = len(states)
        for i in range(n):
            if states[i] == 1:
                yield vals[i]

    def items(self) -> ta.Iterator[tuple[int, int]]:
        states = self._states
        keys = self._keys
        vals = self._vals
        n = len(states)
        for i in range(n):
            if states[i] == 1:
                yield (keys[i], vals[i])

    def __iter__(self) -> ta.Iterator[int]:
        return self.keys()

    def __repr__(self) -> str:
        if (n := len(self)) > 16:
            return f'IntIntMap<len={n}>'
        return f'IntIntMap({list(self.items())!r})'


class IntMap(ta.Generic[V]):
    """Open-addressed `int -> V` map backed by `array('q')` keys, `list[V | None]` values, and `array('B')` states."""

    __slots__ = (
        '_keys',
        '_vals',
        '_states',
        '_len',
        '_used',
    )

    def __init__(self, items: ta.Iterable[tuple[int, V]] | None = None, *, capacity: int = _MIN_CAP) -> None:
        cap = _MIN_CAP
        while cap < capacity:
            cap <<= 1
        self._keys: array.array[int] = array.array('q', [0]) * cap
        self._vals: list[V | None] = [None] * cap
        self._states: array.array[int] = array.array('B', [0]) * cap
        self._len: int = 0
        self._used: int = 0
        if items is not None:
            for k, v in items:
                self.put(k, v)

    def _rehash(self, new_cap: int) -> None:
        old_keys = self._keys
        old_vals = self._vals
        old_states = self._states
        old_n = len(old_states)
        new_keys: array.array[int] = array.array('q', [0]) * new_cap
        new_vals: list[V | None] = [None] * new_cap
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
                new_vals[idx] = old_vals[i]
                new_states[idx] = 1
                count += 1
        self._keys = new_keys
        self._vals = new_vals
        self._states = new_states
        self._len = count
        self._used = count

    def clear(self) -> None:
        states = self._states
        vals = self._vals
        n = len(states)
        for i in range(n):
            if states[i] != 0:
                states[i] = 0
                vals[i] = None
        self._len = 0
        self._used = 0

    def copy(self) -> IntMap[V]:
        out: IntMap[V] = IntMap.__new__(IntMap)
        out._keys = array.array('q', self._keys)
        out._vals = list(self._vals)
        out._states = array.array('B', self._states)
        out._len = self._len
        out._used = self._used
        return out

    def put(self, key: int, val: V) -> None:
        states = self._states
        n = len(states)
        if n == 0:
            self._rehash(_MIN_CAP)
            states = self._states
            n = len(states)
        elif (self._used + 1) * 3 >= n * 2:
            new_cap = n * 2 if (self._len + 1) * 2 >= n else n
            self._rehash(new_cap)
            states = self._states
            n = len(states)

        keys = self._keys
        vals = self._vals
        mask = n - 1
        idx = (((key ^ (key >> 16) ^ (key >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        first_tomb = -1
        while True:
            st = states[idx]
            if st == 0:
                dst = first_tomb if first_tomb >= 0 else idx
                keys[dst] = key
                vals[dst] = val
                states[dst] = 1
                self._len += 1
                if first_tomb < 0:
                    self._used += 1
                return
            if st == 1:
                if keys[idx] == key:
                    vals[idx] = val
                    return
            elif first_tomb < 0:
                first_tomb = idx
            idx = (idx + 1) & mask

    def __setitem__(self, key: int, val: V) -> None:
        self.put(key, val)

    @ta.overload
    def get(self, key: int) -> V | None: ...

    @ta.overload
    def get(self, key: int, default: D) -> V | D: ...

    def get(self, key: int, default: ta.Any = None) -> ta.Any:
        states = self._states
        n = len(states)
        if n == 0:
            return default
        keys = self._keys
        mask = n - 1
        idx = (((key ^ (key >> 16) ^ (key >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        while True:
            st = states[idx]
            if st == 0:
                return default
            if st == 1 and keys[idx] == key:
                return self._vals[idx]
            idx = (idx + 1) & mask

    def __getitem__(self, key: int) -> V:
        states = self._states
        n = len(states)
        if n == 0:
            raise KeyError(key)
        keys = self._keys
        mask = n - 1
        idx = (((key ^ (key >> 16) ^ (key >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        while True:
            st = states[idx]
            if st == 0:
                raise KeyError(key)
            if st == 1 and keys[idx] == key:
                return ta.cast(V, self._vals[idx])
            idx = (idx + 1) & mask

    def has(self, key: int) -> bool:
        states = self._states
        n = len(states)
        if n == 0:
            return False
        keys = self._keys
        mask = n - 1
        idx = (((key ^ (key >> 16) ^ (key >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        while True:
            st = states[idx]
            if st == 0:
                return False
            if st == 1 and keys[idx] == key:
                return True
            idx = (idx + 1) & mask

    def __contains__(self, key: object) -> bool:
        if type(key) is not int:
            return False
        return self.has(key)

    def __delitem__(self, key: int) -> None:
        states = self._states
        n = len(states)
        if n == 0:
            raise KeyError(key)
        keys = self._keys
        mask = n - 1
        idx = (((key ^ (key >> 16) ^ (key >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        while True:
            st = states[idx]
            if st == 0:
                raise KeyError(key)
            if st == 1 and keys[idx] == key:
                states[idx] = 2
                self._vals[idx] = None
                self._len -= 1
                return
            idx = (idx + 1) & mask

    def pop(self, key: int, default: ta.Any = ...) -> ta.Any:
        states = self._states
        n = len(states)
        if n == 0:
            if default is ...:
                raise KeyError(key)
            return default
        keys = self._keys
        mask = n - 1
        idx = (((key ^ (key >> 16) ^ (key >> 32)) & _HASH_MASK30) * _HASH_MULT) & mask
        while True:
            st = states[idx]
            if st == 0:
                if default is ...:
                    raise KeyError(key)
                return default
            if st == 1 and keys[idx] == key:
                v = self._vals[idx]
                states[idx] = 2
                self._vals[idx] = None
                self._len -= 1
                return v
            idx = (idx + 1) & mask

    def __len__(self) -> int:
        return self._len

    def __bool__(self) -> bool:
        return self._len != 0

    def keys(self) -> ta.Iterator[int]:
        states = self._states
        keys = self._keys
        n = len(states)
        for i in range(n):
            if states[i] == 1:
                yield keys[i]

    def values(self) -> ta.Iterator[V]:
        states = self._states
        vals = self._vals
        n = len(states)
        for i in range(n):
            if states[i] == 1:
                yield ta.cast(V, vals[i])

    def items(self) -> ta.Iterator[tuple[int, V]]:
        states = self._states
        keys = self._keys
        vals = self._vals
        n = len(states)
        for i in range(n):
            if states[i] == 1:
                yield (keys[i], ta.cast(V, vals[i]))

    def __iter__(self) -> ta.Iterator[int]:
        return self.keys()

    def __repr__(self) -> str:
        if (n := len(self)) > 16:
            return f'IntMap<len={n}>'
        return f'IntMap({list(self.items())!r})'
