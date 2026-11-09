"""
Frame introspection of jitted frames, differentially (docs/41): what code can see of a running jitted frame - its own
frame object, its caller's from a callee, locals(), f_back chains, line numbers, stack extraction, inspect, and PEP 667
writes through f_locals - must match the interpreter. A jitted frame is a real _PyInterpreterFrame whose localsplus,
stackpointer and instr_ptr the generated code keeps current at every point Python can run.
"""
import inspect
import sys
import traceback

import pytest

from .. import install
from .. import shutdown
from ..testing import native_backend
from ..testing import wait_compiled


##


def _summary(v: object) -> object:
    # scalars as-is; anything else by type (a caller's locals can contain the very list collecting these peeks)
    return v if isinstance(v, (int, float, str, type(None))) else type(v).__name__


def _peek(depth: int = 1) -> tuple:
    f = sys._getframe(depth)
    return (
        f.f_code.co_name,
        f.f_lineno - f.f_code.co_firstlineno,
        sorted((k, _summary(v)) for k, v in f.f_locals.items()),
    )


def _rebind_caller() -> None:
    sys._getframe(1).f_locals['y'] = 'rebound'


def own_frame(x):  # noqa: ANN001, ANN202
    f = sys._getframe()
    return f.f_code.co_name, f.f_lineno - f.f_code.co_firstlineno, f.f_back.f_code.co_name if f.f_back else None


def seen_by_callee(x):  # noqa: ANN001, ANN202
    y = x * 2
    z = [y, x]
    return _peek(), y, z


def with_locals(x):  # noqa: ANN001, ANN202
    a = x + 1
    b = str(a)
    return sorted(locals().items())


def stack_names(x):  # noqa: ANN001, ANN202
    return [(fs.name, fs.lineno) for fs in traceback.extract_stack(limit=1)]


def via_inspect(x):  # noqa: ANN001, ANN202
    frame = inspect.currentframe()
    assert frame is not None
    info = inspect.getframeinfo(frame)
    return info.function, info.lineno - with_locals.__code__.co_firstlineno, x


def written_through_f_locals(x):  # noqa: ANN001, ANN202
    y = x
    _rebind_caller()
    return y


def in_a_loop(n):  # noqa: ANN001, ANN202
    out = []
    i = 0
    while i < n:
        out.append(_peek())
        i = i + 1
    return out


_CASES = [
    (own_frame, (1,)),
    (seen_by_callee, (3,)),
    (with_locals, (3,)),
    (stack_names, (0,)),
    (via_inspect, (5,)),
    (written_through_f_locals, (1,)),
    (in_a_loop, (3,)),
]


@pytest.mark.parametrize('specialize', [False, True], ids=['baseline', 'optimized'])
def test_introspection_matches_the_interpreter(specialize: bool) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')

    expected = {fn.__name__: fn(*args) for fn, args in _CASES}
    install(threshold=1, specialize=specialize)
    try:
        for fn, args in _CASES:
            for _ in range(3):
                fn(*args)
            assert wait_compiled(fn) == 'READY', fn.__name__
            for _ in range(20):
                fn(*args)
        got = {fn.__name__: fn(*args) for fn, args in _CASES}
    finally:
        shutdown()
    mismatches = {k: (expected[k], got[k]) for k in expected if expected[k] != got[k]}
    assert not mismatches, mismatches
