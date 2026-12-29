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
import ctypes as ct
import typing as ta


try:
    import _ctypes
    _DLSYM: ta.Any = getattr(_ctypes, 'dlsym', None)
except ImportError:  # pragma: no cover
    _DLSYM = None


##


_SYMBOL_CACHE: dict[str, int] = {}


def cpython_symbol_addr(name: str) -> int:
    """
    Absolute address of an exported CPython C-API symbol (function or data), via the current process image.

    Raises AttributeError if the symbol is not exported - which is the fail-closed outcome we want: a leaf the generated
    code cannot reach directly must instead go through a declared `paal_*` shim.
    """

    cached = _SYMBOL_CACHE.get(name)
    if cached is not None:
        return cached
    if _DLSYM is not None:
        try:
            addr = int(_DLSYM(ct.pythonapi._handle, name))  # noqa: SLF001
        except OSError:
            raise AttributeError(name) from None
    else:
        sym = getattr(ct.pythonapi, name)  # dlsym on the running interpreter; AttributeError if absent
        raw = ct.cast(sym, ct.c_void_p).value
        if raw is None:  # pragma: no cover - a resolved symbol always has an address
            raise ValueError(f'symbol {name!r} resolved to a null address')
        addr = raw
    if not addr:  # pragma: no cover - a resolved symbol always has an address
        raise ValueError(f'symbol {name!r} resolved to a null address')
    _SYMBOL_CACHE[name] = addr
    return addr


_RESOLVE_STUB: ta.Callable[[str, ta.Mapping[str, int]], int | None] | None = None
_RESOLVE_PRESERVE: ta.Callable[[str, ta.Mapping[str, int]], int | None] | None = None


def _get_resolve_stub() -> ta.Callable[[str, ta.Mapping[str, int]], int | None]:
    global _RESOLVE_STUB
    fn = _RESOLVE_STUB
    if fn is None:
        from .llpy.stubs import resolve_stub  # noqa: PLC0415

        _RESOLVE_STUB = resolve_stub
        fn = resolve_stub
    return fn


def _get_resolve_preserve() -> ta.Callable[[str, ta.Mapping[str, int]], int | None]:
    global _RESOLVE_PRESERVE
    fn = _RESOLVE_PRESERVE
    if fn is None:
        from .llpy.preserve import resolve_preserve_wrapper  # noqa: PLC0415

        _RESOLVE_PRESERVE = resolve_preserve_wrapper
        fn = resolve_preserve_wrapper
    return fn


class SymbolTable(dict[str, int]):
    """
    A helper-address map that falls back to `ctypes.pythonapi` for any symbol not in the `_rt` table.

    Constructed from `_rt.get_helper_addrs()`; a lookup for a plain CPython export (not a `paal_*` shim) resolves on
    demand and is memoized back into the dict, so each symbol is dlsym'd at most once per compile session.
    """

    def __missing__(self, name: str) -> int:
        addr = _get_resolve_preserve()(name, self)
        if addr is None:
            addr = _get_resolve_stub()(name, self)
        if addr is None:
            addr = cpython_symbol_addr(name)
        self[name] = addr
        return addr
