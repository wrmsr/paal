"""
One compile of a code lands per code it was made from (docs/70).

With several compile threads, two requests for one code object are served at once, and they used to land in whatever
order they finished: a compile begun before another's code was attached - knowing nothing of what that code did when
it ran - landed after it and replaced it. For a storm's recompile that was a function left deopting on every call
with its storms spent (the despecialized site put back by the staler compile). A compile now lands only if the
metadata it began from is still what is attached; one that finds otherwise is dropped, and what asked for it is asked
again unless that was a storm.
"""
import threading
import time

import pytest

from .. import _rt
from .. import get_code_state
from .. import get_compiled_metadata
from ..api import get_default_engine
from ..engines import get_engine
from ..runtime import _RUNTIME
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


_SRC = """
def total(xs):
    n = 0
    for x in xs:
        n += x
    return n
"""


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')
    if get_default_engine() is not None:
        pytest.skip("the built-in engine's tiers")


def _until(cond, timeout: float = 30.0) -> bool:  # noqa: ANN001
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.005)
    return False


def test_a_compile_that_finishes_after_a_later_one_landed_is_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    ns: dict = {}
    exec(compile(_SRC, '<stale>', 'exec'), ns)  # noqa: S102
    total = ns['total']
    code = total.__code__
    xs = list(range(10))
    with jit_session(threshold=1, specialize=True, compile_workers=2):
        drive_to_optimized(total, xs)
        wait_jit_idle()
        began = get_compiled_metadata(total)
        assert began is not None

        results: list = []
        first_compiled = threading.Event()
        release = threading.Event()
        opto = get_engine('builtin')._opto  # type: ignore[attr-defined]  # noqa: SLF001
        real = opto.compile

        def compile_(c, **kwargs):  # noqa: ANN001, ANN003, ANN202
            out = real(c, **kwargs)
            if c is code:
                results.append(out)
                if len(results) == 1:  # the first compile is done, and held back from landing
                    first_compiled.set()
                    release.wait(30.0)
            return out

        monkeypatch.setattr(opto, 'compile', compile_)
        try:
            stale = _RUNTIME._stale  # noqa: SLF001
            assert _rt.request_tier_up(code)
            assert first_compiled.wait(30.0)
            # a second request, served by the other thread while the first is held: it lands
            assert _rt.request_tier_up(code)
            assert _until(lambda: len(results) >= 2 and get_compiled_metadata(total) is results[1].metadata)
            second = get_compiled_metadata(total)
            entry = get_code_state(code)['entry']
            assert second is not None and second is not began
            assert second['retiers'] == began.get('retiers', 0) + 1

            release.set()
            # the first, made from what the second replaced, does not land ...
            assert _until(lambda: _RUNTIME._stale == stale + 1)  # noqa: SLF001
            assert get_compiled_metadata(total) is not results[0].metadata
            # ... and - no storm's - is asked for again: a third compile, made from the second, which does
            assert _until(lambda: len(results) >= 3 and get_compiled_metadata(total) is results[2].metadata)
            wait_jit_idle()
            third = get_compiled_metadata(total)
            assert third is not None
            assert third['retiers'] == second['retiers'] + 1  # (one landing each: the dropped compile counted none)
            assert _RUNTIME._stale == stale + 1  # noqa: SLF001
            assert get_code_state(code)['entry'] != entry
        finally:
            release.set()
            monkeypatch.setattr(opto, 'compile', real)
        for _ in range(50):
            assert total(xs) == 45
