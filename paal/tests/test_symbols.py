"""
Tests for compile-time symbol resolution (paal.symbols): the generated code reaches plain exported CPython symbols by
address, resolved via ctypes.pythonapi, without any `paal_*` shim in the native runtime.
"""
import ctypes

import pytest

from .. import _rt
from ..symbols import SymbolTable
from ..symbols import cpython_symbol_addr


##


def _ctypes_addr(name: str) -> int:
    addr = ctypes.cast(getattr(ctypes.pythonapi, name), ctypes.c_void_p).value
    assert addr is not None
    return addr


def test_resolves_exported_cpython_symbols() -> None:
    for name in ('PyObject_Format', 'PyObject_GetIter', 'PyNumber_Negative', 'PyNumber_Invert'):
        assert cpython_symbol_addr(name) == _ctypes_addr(name)
    # a data symbol (the binary-op dispatch table) resolves to its base address too
    assert cpython_symbol_addr('_PyEval_BinaryOps') == _ctypes_addr('_PyEval_BinaryOps')


def test_missing_symbol_fails_closed() -> None:
    with pytest.raises(AttributeError):
        cpython_symbol_addr('PyObject_ThisSymbolDoesNotExist_zzz')


def test_symbol_table_prefers_helper_table_then_ctypes() -> None:
    st = SymbolTable(_rt.get_helper_addrs())

    # a real _rt shim comes straight from the helper table
    assert st['paal_call_py'] == _rt.get_helper_addrs()['paal_call_py']

    # a plain CPython export is resolved on demand via ctypes and memoized back into the table
    assert 'PyObject_Format' not in _rt.get_helper_addrs()
    assert st['PyObject_Format'] == _ctypes_addr('PyObject_Format')
    assert 'PyObject_Format' in st  # cached after first lookup


def test_the_migrated_shims_are_gone_from_the_runtime() -> None:
    # the trivial passthrough shims were deleted from helpers.cc; generated code now calls the CPython symbol directly
    helpers = _rt.get_helper_addrs()
    for gone in ('paal_format', 'paal_negative', 'paal_invert', 'paal_get_iter', '_PyEval_BinaryOps'):
        assert gone not in helpers, gone
