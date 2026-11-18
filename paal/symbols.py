"""
Compile-time symbol resolution for generated code.

Two kinds of symbol reach the lowerer as a bare name in an intrinsic: the project's own `paal_*` runtime shims (things
the pure-Python compiler genuinely can't do in-line - frame-internals access, the vectorcall dance, refcount-safe
close), and *plain exported CPython symbols* the generated code is free to call straight (e.g. `PyObject_Format`,
`PyNumber_Negative`, the `_PyEval_BinaryOps` dispatch table). The former live in the `_rt` helper table; the latter we
resolve here via `ctypes.pythonapi`, at compile time, and bake the address in as a constant - no native shim, no C
round-trip. The C[++] runtime is here to *assist* the Python; when we don't need it, we don't rope it in.

The address is looked up once, on the JIT thread, and emitted as an immediate into the machine code. ctypes is never on
the generated code's call path - it is only how the compiler finds the symbol.
"""
import _ctypes
import ctypes
import typing as ta


##


_dlsym: ta.Callable[[int, str], int] = _ctypes.dlsym
_PYTHONAPI_HANDLE: int = ctypes.pythonapi._handle  # noqa: SLF001


def cpython_symbol_addr(name: str) -> int:
    """
    Absolute address of an exported CPython C-API symbol (function or data), via the current process image.

    Raises AttributeError if the symbol is not exported - which is the fail-closed outcome we want: a leaf the generated
    code cannot reach directly must instead go through a declared `paal_*` shim.
    """

    # dlsym on the running interpreter, called directly: `ctypes.pythonapi.<name>` gets there through Python code
    # of ctypes', which a compile thread does not run (paal.isolation)
    try:
        addr = _dlsym(_PYTHONAPI_HANDLE, name)
    except OSError:
        raise AttributeError(f'symbol {name!r} is not exported by the running interpreter') from None
    if not addr:  # pragma: no cover - a resolved symbol always has an address
        raise ValueError(f'symbol {name!r} resolved to a null address')
    return addr


class SymbolTable(dict[str, int]):
    """
    A helper-address map that falls back to `ctypes.pythonapi` for any symbol not in the `_rt` table.

    Constructed from `_rt.get_helper_addrs()`; a lookup for a plain CPython export (not a `paal_*` shim) resolves on
    demand and is memoized back into the dict, so each symbol is dlsym'd at most once per compile session.
    """

    def __missing__(self, name: str) -> int:
        addr = cpython_symbol_addr(name)
        self[name] = addr
        return addr
