"""
Class-body and module-scope name resolution. These scopes use the frame's f_locals as a real mapping (not fast
localsplus): LOAD_NAME / STORE_NAME / DELETE_NAME bind and read names there (falling back to globals/builtins),
LOAD_LOCALS pushes the mapping, and LOAD_FROM_DICT_OR_GLOBALS / LOAD_FROM_DICT_OR_DEREF resolve names in the nested
(annotation / comprehension) scopes of a class body. Each is a shim folding the corresponding ceval body.
"""
import time

import pytest

from .. import _rt
from .. import get_code_state
from .. import install
from .. import shutdown
from ..compiler import CompiledCode
from ..hir.runtime.compiling import Inputs
from ..hir.runtime.compiling import compile_code
from ..hir.runtime.tiers import ENTRY


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _class_body_code(fn):  # noqa: ANN001, ANN202
    # the code object of a class defined inside fn (co_name == the class name)
    return next(k for k in fn.__code__.co_consts if getattr(k, 'co_name', None) == 'C')


def _make_class():  # noqa: ANN202
    class C:
        a = 10
        b = a + 5            # LOAD_NAME a
        pair = (a, b)        # LOAD_NAME a, b
        junk = 99
        del junk             # DELETE_NAME junk

        def m(self):  # noqa: ANN202
            return self.a
    return C


def test_class_body_compiles() -> None:
    body = _class_body_code(_make_class)
    result = compile_code(body, Inputs(tier=ENTRY))
    assert isinstance(result, CompiledCode)


def test_class_body_runs_correctly() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    body = _class_body_code(_make_class)
    install(threshold=1)
    try:
        for _ in range(5):
            _make_class()
        deadline = time.monotonic() + 60.0
        while get_code_state(body)['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
            time.sleep(0.02)
        assert get_code_state(body)['state'] == 'READY'
        cls = _make_class()
        assert cls.a == 10 and cls.b == 15 and cls.pair == (10, 15)
        assert not hasattr(cls, 'junk')  # DELETE_NAME removed it
    finally:
        shutdown()


def test_module_scope_names() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    # a module-level code object (exec with a shared namespace) uses LOAD_NAME/STORE_NAME against that namespace.
    src = 'a = 2\nb = a + 3\nc = [a, b]\nresult = b * 10\n'
    code = compile(src, '<scope-test>', 'exec')

    install(threshold=1)
    try:
        ns: dict = {}
        for _ in range(5):
            exec(code, ns)  # noqa: S102
        deadline = time.monotonic() + 60.0
        while get_code_state(code)['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
            time.sleep(0.02)
        assert get_code_state(code)['state'] == 'READY'
        ns = {}
        exec(code, ns)  # noqa: S102
        assert ns['a'] == 2 and ns['b'] == 5 and ns['c'] == [2, 5] and ns['result'] == 50
    finally:
        shutdown()


def test_name_error_propagates() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    code = compile('x = undefined_name_xyz\n', '<scope-err>', 'exec')
    install(threshold=1)
    try:
        for _ in range(5):
            with pytest.raises(NameError):
                exec(code, {})  # noqa: S102
        deadline = time.monotonic() + 60.0
        while get_code_state(code)['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
            time.sleep(0.02)
        assert get_code_state(code)['state'] == 'READY'
        with pytest.raises(NameError, match='undefined_name_xyz'):
            exec(code, {})  # noqa: S102
    finally:
        shutdown()
