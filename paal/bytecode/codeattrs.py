"""
Zero-side-effect accessors for `PyCodeObject` variable tuples (`co_varnames`, `co_cellvars`, `co_freevars`,
`co_nlocalsplus`).

In CPython 3.11+, accessing `code.co_varnames`, `code.co_cellvars`, or `code.co_freevars` lazily allocates a
`_PyCoCached` struct and untracked `tuple[str, ...]` objects on the calling thread's `_Py_MIMALLOC_HEAP_GC` heap and
retains them inside the `PyCodeObject` forever. When an ephemeral compiler scratch thread (`paal-scratch`) reads those
attributes on user code objects, the retained untracked tuples permanently pin peak scratch mimalloc GC pages.

Reading `PyCodeObject.co_localsplusnames` and `co_localspluskinds` directly (layout self-verified at import time) yields
identical temporary tuples that die with the scratch compile and never populate `code._co_cached`.
"""
import ctypes
import dis
import types
import typing as ta

from .. import _rt


##


_CO_FAST_LOCAL = 0x20
_CO_FAST_CELL = 0x40
_CO_FAST_FREE = 0x80

_LL = _rt.get_ll_layout()
_LPN_OFF: int = _LL['code_localsplusnames_offset']
_LPK_OFF: int = _LPN_OFF + ctypes.sizeof(ctypes.c_void_p)
_NLP_OFF: int = _LL['code_nlocalsplus_offset']


def _probe_verify() -> bool:
    def _outer(a: int, b: int = 1, *, c: int = 2) -> object:
        x = a + b

        def _inner(y: int) -> int:
            return x + c + y

        return _inner

    try:
        inner_fn = _outer(1)
        for co in (_outer.__code__, inner_fn.__code__):  # type: ignore[attr-defined]
            lpn_ptr = ctypes.c_uint64.from_address(id(co) + _LPN_OFF).value
            lpk_ptr = ctypes.c_uint64.from_address(id(co) + _LPK_OFF).value
            nlp = ctypes.c_int32.from_address(id(co) + _NLP_OFF).value
            if not lpn_ptr or not lpk_ptr:
                return False
            lpn = ctypes.cast(lpn_ptr, ctypes.py_object).value
            lpk = ctypes.cast(lpk_ptr, ctypes.py_object).value
            if type(lpn) is not tuple or type(lpk) is not bytes or len(lpn) != nlp or len(lpk) != nlp:
                return False
            varnames = tuple(n for n, k in zip(lpn, lpk) if k & _CO_FAST_LOCAL)
            cellvars = tuple(n for n, k in zip(lpn, lpk) if k & _CO_FAST_CELL)
            freevars = tuple(n for n, k in zip(lpn, lpk) if k & _CO_FAST_FREE)
            if (varnames, cellvars, freevars) != (co.co_varnames, co.co_cellvars, co.co_freevars):
                return False
    except Exception:  # noqa: BLE001
        return False

    return True


_DIRECT_OK: bool = _probe_verify()


def _raw_localsplus(code: types.CodeType) -> tuple[tuple[str, ...], bytes]:
    base = id(code)
    lpn = ctypes.cast(ctypes.c_uint64.from_address(base + _LPN_OFF).value, ctypes.py_object).value
    lpk = ctypes.cast(ctypes.c_uint64.from_address(base + _LPK_OFF).value, ctypes.py_object).value
    return lpn, lpk


def code_nlocalsplus(code: types.CodeType) -> int:
    if _DIRECT_OK:
        return ctypes.c_int32.from_address(id(code) + _NLP_OFF).value
    return int(_rt.get_code_info(code)['nlocalsplus'])


def code_varnames(code: types.CodeType) -> tuple[str, ...]:
    if _DIRECT_OK:
        lpn, lpk = _raw_localsplus(code)
        return tuple(n for n, k in zip(lpn, lpk) if k & _CO_FAST_LOCAL)
    return code.co_varnames


def code_cellvars(code: types.CodeType) -> tuple[str, ...]:
    if _DIRECT_OK:
        lpn, lpk = _raw_localsplus(code)
        return tuple(n for n, k in zip(lpn, lpk) if k & _CO_FAST_CELL)
    return code.co_cellvars


def code_freevars(code: types.CodeType) -> tuple[str, ...]:
    if _DIRECT_OK:
        lpn, lpk = _raw_localsplus(code)
        return tuple(n for n, k in zip(lpn, lpk) if k & _CO_FAST_FREE)
    return code.co_freevars


def has_cellvars(code: types.CodeType) -> bool:
    if _DIRECT_OK:
        _, lpk = _raw_localsplus(code)
        return any(k & _CO_FAST_CELL for k in lpk)
    return bool(code.co_cellvars)


def has_freevars(code: types.CodeType) -> bool:
    if _DIRECT_OK:
        _, lpk = _raw_localsplus(code)
        return any(k & _CO_FAST_FREE for k in lpk)
    return bool(code.co_freevars)


def code_bytes(code: types.CodeType) -> bytes:
    """Deoptimized canonical bytecode without racing against concurrent specialization in `_PyCode_GetCode`."""

    return _rt.get_code_bytes(code)


def code_instructions(code: types.CodeType, *, positions: bool = False) -> ta.Iterator[dis.Instruction]:
    """`dis.get_instructions(code)` backed by atomic `code_bytes(code)` (zero `_PyCode_GetCode` race)."""

    raw = code_bytes(code)
    arg_resolver = dis.ArgResolver(  # type: ignore[attr-defined]
        co_consts=code.co_consts,
        names=code.co_names,
        varname_from_oparg=code._varname_from_oparg,  # type: ignore[attr-defined]  # noqa: SLF001
        labels_map=dis._make_labels_map(raw),  # type: ignore[attr-defined]  # noqa: SLF001
    )
    return dis._get_instructions_bytes(  # type: ignore[attr-defined]  # noqa: SLF001
        raw,
        co_positions=code.co_positions() if positions else None,
        original_code=raw,
        arg_resolver=arg_resolver,
    )


def warm_code_attrs(code: types.CodeType) -> None:
    """
    Populate `code._co_cached` on the current (clean) thread so `_rt.get_code_info(code)` never allocates on scratch.
    """

    _ = (code.co_varnames, code.co_cellvars, code.co_freevars)
