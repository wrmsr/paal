"""Hygienic, deterministic identifier allocation for generated Python code."""
import keyword
import re
import typing as ta


##


_IDENT_RE = re.compile(r'[^0-9A-Za-z_]')


def sanitize_ident(raw: str) -> str:
    s = _IDENT_RE.sub('_', raw)
    if not s or s[0].isdigit():
        s = '_' + s
    return s


##


class NameScope:
    """
    Deterministic, collision-free identifier scope inspired by hygienic macros.

    User-visible names (such as field names) are passed in `reserved` so generated parameter, temporary, and tagged
    identifiers never collide with user names or Python keywords while remaining human-readable and 100% deterministic
    across runs for pregen cache stability.
    """

    def __init__(
            self,
            prefix: str,
            *,
            reserved: ta.Iterable[str] = (),
    ) -> None:
        super().__init__()

        self._prefix = prefix
        self._reserved: set[str] = set(reserved)
        self._used: set[str] = set(self._reserved)
        self._counters: dict[str, int] = {}

    @property
    def prefix(self) -> str:
        return self._prefix

    def _is_taken(self, name: str) -> bool:
        return name in self._used or keyword.iskeyword(name)

    def _claim(self, base: str) -> str:
        name = base
        idx = 1
        while self._is_taken(name):
            name = f'{base}_{idx}'
            idx += 1
        self._used.add(name)
        return name

    def reserve(self, *names: str) -> None:
        for n in names:
            self._reserved.add(n)
            self._used.add(n)

    def param(self, preferred: str, *, tag: str | None = None) -> str:
        """Use `preferred` when unreserved; otherwise allocate a prefixed hygienic identifier."""

        if not self._is_taken(preferred):
            self._used.add(preferred)
            return preferred
        return self._claim(f'{self._prefix}{sanitize_ident(tag or preferred)}')

    def local(self, hint: str) -> str:
        """Allocate a deterministic prefixed local name."""

        return self._claim(f'{self._prefix}{sanitize_ident(hint)}')

    def temp(self, hint: str = 'v') -> str:
        """Allocate a sequential deterministic temporary name (`{prefix}{hint}{n}`)."""

        key = sanitize_ident(hint)
        idx = self._counters.get(key, 0)
        while True:
            cand = f'{self._prefix}{key}{idx}'
            idx += 1
            if not self._is_taken(cand):
                self._counters[key] = idx
                self._used.add(cand)
                return cand

    def tagged(self, *parts: str) -> str:
        """Build a deterministic prefixed identifier from structured path parts."""

        joined = '__'.join(sanitize_ident(p) for p in parts)
        return self._claim(f'{self._prefix}{joined}')

    def child(self, *, reserved: ta.Iterable[str] = ()) -> NameScope:
        """Create an inner scope inheriting outer reserved and used identifiers."""

        sub = NameScope(self._prefix, reserved=self._used)
        sub.reserve(*reserved)
        return sub
