"""
Code-object lifecycle: a JIT-compiled function must not be pinned alive by paal's bookkeeping. Per-code state lives in
the code object's co_extra slot (freed by the runtime's freefunc when the code is collected), and the Python-side
metadata/failure maps are weak-keyed. So compiling a function and dropping it must let its code object - and its native
code - be reclaimed.
"""
import gc
import time
import types

import pytest

from .. import _rt
from .. import get_code_state
from .. import install
from .. import shutdown


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _compile_distinct(i: int) -> None:
    # unique source -> a distinct code object each call (not one shared code like a nested def would be)
    ns: dict = {}
    exec(f'def f_{i}(a, b): return a + b + {i}', ns)  # noqa: S102
    f = ns[f'f_{i}']
    f(1, 2)
    deadline = time.monotonic() + 10.0
    while get_code_state(f)['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.02)
    del f, ns
    gc.collect()


def _live_codes() -> int:
    return sum(1 for o in gc.get_objects() if isinstance(o, types.CodeType))


def test_compiled_code_objects_are_not_leaked() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    install(threshold=1)
    try:
        for i in range(15):          # warm the pipeline + reach steady state
            _compile_distinct(i)
        gc.collect()
        base = _live_codes()

        for i in range(15, 135):     # 120 more distinct compiled functions, each dropped
            _compile_distinct(i)
        gc.collect()

        # the code objects were reclaimed (co_extra freefunc + weak maps) - not accumulated (a leak would be ~+120)
        assert _live_codes() - base < 40, f'leaked ~{_live_codes() - base} code objects'
    finally:
        shutdown()


def test_ready_state_survives_reinstall() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def f(a, b):  # noqa: ANN001, ANN202
        return a * b + 1

    install(threshold=1)
    try:
        f(2, 3)
        deadline = time.monotonic() + 10.0
        while get_code_state(f)['state'] != 'READY' and time.monotonic() < deadline:
            time.sleep(0.02)
        assert get_code_state(f)['state'] == 'READY'
    finally:
        shutdown()

    # a re-install is a fresh session; an already-compiled (session-independent) result is reused as-is, not recompiled
    install(threshold=1)
    try:
        assert get_code_state(f)['state'] == 'READY'
        assert f(4, 5) == 21
    finally:
        shutdown()
