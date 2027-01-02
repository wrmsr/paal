"""
Static exact-type validation (`exact_type_addr` & `resolve_exact_map`) for `x.llpy2.cpy.jit`.

Matches `paal.llpy.astcache.exact_type_addr`: only static, immutable, non-module interpreter types have an immortal
`ob_type` address safe to fold into compiled MIR.
"""
import types
import typing as ta

from paal.utils import check


##


# Standard CPython `Py_TPFLAGS_HEAPTYPE` (1 << 9) and `Py_TPFLAGS_IMMUTABLETYPE` (1 << 8).
_TPFLAGS_IMMUTABLETYPE: ta.Final[int] = 1 << 8
_TPFLAGS_HEAPTYPE: ta.Final[int] = 1 << 9


def exact_type_addr(cls: type) -> int:
    """
    Return the immortal `ob_type` address of `cls` if an object of exact type `cls` can never change class
    (static, immutable, non-module interpreter types such as `list`, `dict`, `frozendict`, `tuple`, `int`, `str`).
    """

    check.isinstance(cls, type)
    flags = cls.__flags__
    if (flags & _TPFLAGS_HEAPTYPE) or not (flags & _TPFLAGS_IMMUTABLETYPE) or issubclass(cls, types.ModuleType):
        raise TypeError(f'not a type an object is exactly of for good: {cls!r}')
    return id(cls)


def resolve_exact_map(exact: ta.Mapping[str, type | int] | None) -> dict[str, int] | None:
    """Validate and resolve a callsite `exact=` mapping (`param -> Python type | int addr`) into `param -> int`."""

    if not exact:
        return None

    out: dict[str, int] = {}
    for pname, spec in exact.items():
        if isinstance(spec, type):
            out[pname] = exact_type_addr(spec)
        elif isinstance(spec, int) and not isinstance(spec, bool):
            out[pname] = spec
        else:
            raise TypeError(f'exact[{pname!r}] must be a static type or int address, got {spec!r}')
    return out
