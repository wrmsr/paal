"""
The layout of this build, as rote's micro-op emitters need it: every offset and constant read from the _rt extension,
where it is computed against the real headers (get_object_layout, get_long_layout, get_float_layout and - what only
this engine reads - get_rote_layout). Nothing is hard-coded.
"""
import typing as ta

from .. import _rt


##


class _Layout:
    def __init__(self, *tables: ta.Mapping[str, int]) -> None:
        super().__init__()

        merged: dict[str, int] = {}
        for t in tables:
            for k, v in t.items():
                if merged.setdefault(k, v) != v:
                    raise ValueError(f'two layouts for {k}: {merged[k]} and {v}')

        self._d = merged

    def __getattr__(self, name: str) -> int:
        try:
            return self._d[name]
        except KeyError:
            raise AttributeError(f'no layout entry {name!r}') from None


L = _Layout(
    _rt.get_object_layout(),
    _rt.get_rote_layout(),
    _rt.get_long_layout(),
    _rt.get_float_layout(),
)

# the singletons a specialized instruction compares against, by address (immortal: an address is the object)
TRUE: int = id(True)
FALSE: int = id(False)
NONE: int = id(None)
