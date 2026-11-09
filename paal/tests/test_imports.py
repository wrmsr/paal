"""
IMPORT_NAME / IMPORT_FROM: the `import x` and `from x import y` machinery, both simple leaf calls into ceval's own
_PyEval_ImportName / _PyEval_ImportFrom (the module name comes from co_names[oparg]). IMPORT_NAME consumes its level +
fromlist; IMPORT_FROM peeks the module and pushes the pulled attribute.
"""
import time

import pytest

from .. import _rt
from .. import get_code_state
from .. import install
from .. import shutdown


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _await_ready(fn) -> str:  # noqa: ANN001
    deadline = time.monotonic() + 60.0
    while get_code_state(fn)['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.02)
    return get_code_state(fn)['state']


def test_import_name_and_from() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def do_import():  # noqa: ANN202
        import os                    # IMPORT_NAME  # noqa: I001
        import os.path as op         # IMPORT_NAME (dotted)
        from os import sep           # IMPORT_NAME + IMPORT_FROM
        return os.name, sep, op.basename('x/y')

    install(threshold=1)
    try:
        do_import()
        assert _await_ready(do_import) == 'READY'
        import os
        assert do_import() == (os.name, os.sep, 'y')
    finally:
        shutdown()


def test_import_from_missing_name_raises() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def bad():  # noqa: ANN202
        from os import definitely_not_a_real_os_attr  # type: ignore[attr-defined]  # noqa: F401
        return 1

    install(threshold=1)
    try:
        try:
            bad()
        except ImportError:
            pass
        assert _await_ready(bad) == 'READY'
        with pytest.raises(ImportError, match=r"cannot import name 'definitely_not_a_real_os_attr' from 'os'"):
            bad()
    finally:
        shutdown()


def test_import_result_matches_interpreter() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def f():  # noqa: ANN202
        from collections import OrderedDict, defaultdict  # noqa: I001
        return OrderedDict.__name__, defaultdict.__name__

    expected = f()  # under the interpreter, pre-install

    install(threshold=1)
    try:
        f()
        assert _await_ready(f) == 'READY'
        assert f() == expected
    finally:
        shutdown()
