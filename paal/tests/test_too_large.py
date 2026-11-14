"""
A code object too large to compile in reasonable time is refused, not compiled (docs/69).

CPython's test_fstring evaluates an f-string of 65,280 expressions - 650 KB of bytecode, run once. Its compile
took the compile thread twenty minutes, every other function waiting behind it, and shutdown() raised for a thread
it could not stop: the soak's child died of that.
"""
import time

import pytest

from .. import get_code_state
from .. import get_compile_failure
from ..api import get_default_engine
from ..baseline.frontend import MAX_CODE_BYTES
from ..baseline.frontend import UnsupportedError
from ..baseline.frontend import decode
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_compiled


def _many_expressions(n: int):  # noqa: ANN202
    return compile("f'" + ('{x} ' * n) + "'", '<many>', 'eval')


def test_decode_refuses_what_is_over_the_limit() -> None:
    small, large = _many_expressions(100), _many_expressions(8000)
    assert len(small.co_code) < MAX_CODE_BYTES < len(large.co_code)
    assert decode(small) is not None
    with pytest.raises(UnsupportedError) as ei:
        decode(large)
    assert ei.value.reason == 'too_large'


def test_a_huge_expression_is_left_to_the_interpreter_at_once() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    code = _many_expressions(8000)
    want = eval(code, {'x': 'X'})  # noqa: S307
    kw = {'engine': get_default_engine()} if get_default_engine() else {}
    with jit_session(threshold=1, **kw):
        t0 = time.monotonic()
        assert eval(code, {'x': 'X'}) == want  # noqa: S307
        assert wait_compiled(code) == 'FAILED'
        assert time.monotonic() - t0 < 30  # (refused where it is decoded, not after a compile)
        failure = get_compile_failure(code)
        assert failure is not None and failure.reason == 'too_large'
        assert eval(code, {'x': 'X'}) == want  # noqa: S307
        assert get_code_state(code)['state'] == 'FAILED'
