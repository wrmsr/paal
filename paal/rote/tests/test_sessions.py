"""
One process, one engine after another: what a session compiled the next reuses as it is - when it is the same
engine's. Another engine's session counts each function again and compiles it itself (paal.api.install, `fresh`):
code is an engine's own, and so is a failure to compile.

Found by a test of the built-in engine that asserts the tier of a function the standard library shares -
contextlib's wrapper, one code object for every context manager in the process - failing when a test of this engine
had run before it in the same process: the wrapper was still this engine's code.
"""
import typing as ta

import pytest

from ... import get_code_state
from ... import get_compiled_metadata
from ...api import get_default_engine
from ...testing import drive_to_optimized
from ...testing import jit_session
from ...testing import native_backend
from ...testing import wait_compiled
from ..testing import compiled


def _f() -> ta.Any:
    ns: dict = {'__builtins__': __builtins__}
    exec(compile('def f(a, b):\n    return a + b\n', '<rote-sessions>', 'exec'), ns)  # noqa: S102
    return ns['f']


def _kind(fn: ta.Any) -> ta.Any:
    return (get_compiled_metadata(fn) or {}).get('kind')


def test_a_session_does_not_inherit_another_engines_code() -> None:
    if not native_backend():
        return
    if get_default_engine() is not None:
        pytest.skip('needs a session of the built-in engine: install() names no way to ask for it past --engine')
    f = _f()
    for _ in range(20):
        assert f(3, 4) == 7

    with jit_session(threshold=1, engine='rote'):
        assert compiled(f, (3, 4))['kind'] == 'rote'

    # the built-in engine's session: not this engine's code any more - its own, both tiers
    with jit_session(threshold=1, specialize=True):
        assert drive_to_optimized(f, 3, 4)['kind'] == 'optimized'
        assert f(3, 4) == 7
        assert f('a', 'b') == 'ab'

    # ... a second one of the same engine: what the first compiled, as it is
    with jit_session(threshold=1, specialize=True):
        assert get_code_state(f)['state'] == 'READY'
        assert _kind(f) == 'optimized'
        assert f(3, 4) == 7

    # and back
    with jit_session(threshold=1, engine='rote'):
        assert compiled(f, (3, 4))['kind'] == 'rote'
        assert f(3, 4) == 7
        assert f('a', 'b') == 'ab'
    with jit_session(threshold=1, engine='rote'):
        assert get_code_state(f)['state'] == 'READY'
        assert _kind(f) == 'rote'


def test_a_failure_to_compile_is_an_engines_own() -> None:
    if not native_backend():
        return
    if get_default_engine() is not None:
        pytest.skip('needs a session of the built-in engine')
    f = _f()
    from ... import _rt  # noqa: PLC0415

    with jit_session(threshold=1, engine='rote'):
        compiled(f, (3, 4))
        _rt.mark_failed(f.__code__, 'as if this engine could not')
        assert get_code_state(f)['state'] == 'FAILED'
    with jit_session(threshold=1):
        for _ in range(5):
            assert f(3, 4) == 7
        assert wait_compiled(f) == 'READY'
        assert _kind(f) in ('baseline', 'optimized')
