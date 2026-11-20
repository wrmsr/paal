"""
One late recompile for a costly compile (docs/56): an optimizing compile past the re-tier cost gate neither re-arms
nor waits on its callees - so a call whose callee was not compiled yet stays the general call - but is owed exactly
one more compile once the queue has stood empty, with its callees known by then.
"""
import dis

import pytest

from .. import get_compiled_metadata
from .. import runtime as rt_mod
from ..baseline import engine as builtin_mod
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


_SRC = """
def leaf(x):
    while x is None:  # (a loop on its hot path keeps the callee out of the inliner: a known call, docs/54)
        pass
    return x + 1

def caller(x):
    return leaf(x) + leaf(x)
"""


def _calls(fn):  # noqa: ANN001, ANN202
    return [i.offset for i in dis.get_instructions(fn) if i.opname == 'CALL']


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_a_costly_compile_is_recompiled_once_when_the_queue_is_quiet(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(builtin_mod, '_RETIER_MAX_COMPILE_S', 0.0)  # every optimizing compile counts as costly
    monkeypatch.setattr(rt_mod, '_LATE_QUIET_S', 0.2)
    ns: dict = {}
    exec(compile(_SRC, '<late>', 'exec'), ns)  # noqa: S102
    caller = ns['caller']
    with jit_session(threshold=1, specialize=True):
        # the caller runs hot and tiers up with its callee compiled no further than the caller itself got
        for _ in range(400):
            assert caller(1) == 4
        assert wait_jit_idle()
        for _ in range(400):
            assert caller(1) == 4
        assert wait_jit_idle()
        md = dict(get_compiled_metadata(caller) or {})
        assert md.get('kind') == 'optimized', md.get('kind')
        # whatever the first optimizing compile saw, the late one saw the callee: its calls are known
        assert md.get('known_calls') == tuple(_calls(caller)), md
        assert md.get('retiers', 0) <= 1, md.get('retiers')
        assert not md.get('late_retier')  # (the late compile itself is owed nothing more)
        retiers = md.get('retiers', 0)
        for _ in range(600):
            assert caller(1) == 4
        assert wait_jit_idle()
        again = dict(get_compiled_metadata(caller) or {})
        assert again.get('retiers', 0) == retiers  # (once: it does not recompile again)
        assert again.get('known_calls') == tuple(_calls(caller))


def test_idle_waits_for_what_is_owed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(builtin_mod, '_RETIER_MAX_COMPILE_S', 0.0)
    monkeypatch.setattr(rt_mod, '_LATE_QUIET_S', 0.5)
    ns: dict = {}
    exec(compile(_SRC, '<late-idle>', 'exec'), ns)  # noqa: S102
    caller = ns['caller']
    with jit_session(threshold=1, specialize=True):
        for _ in range(400):
            caller(1)
        assert wait_jit_idle()
        # idle means nothing queued, nothing compiling and nothing owed
        assert not rt_mod._RUNTIME._late  # noqa: SLF001
        assert rt_mod._RUNTIME.is_idle()  # noqa: SLF001
