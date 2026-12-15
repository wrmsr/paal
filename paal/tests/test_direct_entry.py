"""
The direct-call entry (docs/45): a frame a jitted caller pushes for a direct call runs its native code without the
eval-frame hook's indirection - and must keep every guarantee the hook gave: calls count toward the callee's tier-up,
and a callee whose events monitoring wants runs in the interpreter, events delivered.
"""
import sys
import time

import pytest

from .. import get_code_state
from .. import get_compiled_metadata
from ..api import get_default_engine
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_compiled


##


_SRC = """
def callee(x):
    # Kept above the inlining instruction cap so `caller` pushes a real direct-call entry rather than splicing.
    t = x
    t = t + 1
    t = t - 1
    t = t + 1
    t = t - 1
    t = t + 1
    t = t - 1
    t = t + 1
    t = t - 1
    t = t + 1
    t = t - 1
    t = t + 1
    t = t - 1
    t = t + 1
    t = t - 1
    t = t + 1
    t = t - 1
    t = t + 1
    t = t - 1
    t = t + 1
    t = t - 1
    t = t + 1
    t = t - 1
    t = t + 1
    t = t - 1
    if t > 3:
        return t - 1
    return t + 1

def caller(n):
    s = 0
    for i in range(n):
        s += callee(i)
    return s
"""


def _make() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<direct_entry>', 'exec'), ns)  # noqa: S102
    return ns


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_a_callee_called_only_from_jitted_code_tiers_up() -> None:
    ns = _make()
    with jit_session(threshold=1):
        ns['caller'](2)  # the caller is queued first; the callee's first calls come from its native code from then on
        assert wait_compiled(ns['caller']) == 'READY'
        drive_to_optimized(ns['caller'], 50)
        want = get_default_engine() or 'hir'
        deadline = time.monotonic() + 60.0
        while (get_compiled_metadata(ns['callee']) or {}).get('kind') != want and time.monotonic() < deadline:
            ns['caller'](50)
            time.sleep(0.005)
        assert (get_compiled_metadata(ns['callee']) or {}).get('kind') == want, get_code_state(ns['callee'])
        assert ns['caller'](50) == sum(i - 1 if i > 3 else i + 1 for i in range(50))


def test_a_monitored_callee_runs_in_the_interpreter() -> None:
    ns = _make()
    mon = sys.monitoring
    tool = 3
    with jit_session(threshold=1):
        for _ in range(50):
            ns['callee'](1)
        drive_to_optimized(ns['callee'], 1)
        drive_to_optimized(ns['caller'], 10)
        starts: list[str] = []
        mon.use_tool_id(tool, 'paal-direct-entry')
        try:
            mon.register_callback(tool, mon.events.PY_START, lambda code, off: starts.append(code.co_name))
            mon.set_local_events(tool, ns['callee'].__code__, mon.events.PY_START)  # the callee's code only
            assert ns['caller'](7) == sum(i - 1 if i > 3 else i + 1 for i in range(7))
        finally:
            mon.set_local_events(tool, ns['callee'].__code__, 0)
            mon.register_callback(tool, mon.events.PY_START, None)
            mon.free_tool_id(tool)
        assert starts.count('callee') == 7, starts


def _adds(xs):  # noqa: ANN001, ANN202
    s = 0
    for x in xs:
        s = s + x
    return s


def test_the_deopt_counter_counts_runs_handed_to_the_interpreter() -> None:
    # get_code_state()['deopts'] (docs/45): bumped once per native run that hands its frame to the interpreter - here a
    # float in an int-specialized loop - and never on the fast path
    ints = list(range(20))
    with jit_session(threshold=1):
        drive_to_optimized(_adds, ints)
        base = get_code_state(_adds)['deopts']
        for _ in range(10):
            assert _adds(ints) == sum(ints)
        assert get_code_state(_adds)['deopts'] == base
        for _ in range(3):
            assert _adds([1, 2.5, 3]) == 6.5
        assert get_code_state(_adds)['deopts'] == base + 3
