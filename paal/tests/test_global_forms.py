"""
One form per settled LOAD_GLOBAL (docs/54): the optimizing tier carries the hit path of the form the baseline's
cell found the name in - module or builtin, CPython's LOAD_GLOBAL_MODULE / _BUILTIN split - and the other form's cell
state is a deopt: the interpreter resumes the instruction, so a name moved between the dicts still reads right.

Since docs/55 a site of code compiled for its globals reads by the cell's watched word, which serves a moved name
with no deopt at all (it holds the value, whichever dict it is in), and the versioned words behind it are read in the
slow path's helper. The forms are what the generated code carries where there is no watch - an interpreter with no
dict watcher id to spare, a carried loop region - so these tests compile as if the runtime had none.
"""
import dis

import pytest

from .. import get_code_state
from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


_SRC = """
LIMIT = 10

def both(xs):
    return len(xs) + LIMIT
"""


def _globals(fn) -> dict[int, str]:  # noqa: ANN001
    names = {i.offset: i.argval for i in dis.get_instructions(fn) if i.opname == 'LOAD_GLOBAL'}
    return names


@pytest.fixture(autouse=True)
def _no_watch(monkeypatch: pytest.MonkeyPatch) -> None:
    from .. import _rt  # noqa: PLC0415

    monkeypatch.setattr(_rt, 'global_watch_available', lambda: False)


def test_one_form_per_settled_global() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    ns: dict = {}
    exec(compile(_SRC, '<forms>', 'exec'), ns)  # noqa: S102
    both = ns['both']
    offsets = _globals(both)
    with jit_session(threshold=1, specialize=True):
        md = dict(drive_to_optimized(both, [1, 2, 3]))
        for _ in range(8):  # (the baseline's cells fill on its first run; an early compile re-tiers)
            if md.get('global_forms'):
                break
            for _ in range(60):
                both([1, 2, 3])
            wait_jit_idle()
            md = dict(get_compiled_metadata(both) or {})
        expect = {off: ('module' if name == 'LIMIT' else 'builtin') for off, name in offsets.items()}
        assert md.get('global_forms') == expect, (md.get('global_forms'), expect)
        assert not md.get('global_watch')
        base = get_code_state(both)['deopts']
        for _ in range(200):
            assert both([1, 2, 3]) == 13
        assert get_code_state(both)['deopts'] == base
        # the builtin's name appears in the module: the builtin-form site must read the module's value now - a deopt,
        # the instruction resumed in ceval - and go back to reading the builtin once it is gone again
        ns['len'] = lambda xs: 100
        # the first read after the change misses the cell's version (globals' keys changed) and refills it on the
        # slow path; from then on the cell says 'module' where the code carries 'builtin': the deopt
        for _ in range(5):
            assert both([1, 2, 3]) == 110
        assert get_code_state(both)['deopts'] >= base + 1
        del ns['len']
        assert both([1, 2, 3]) == 13
        # the module global rebound (same form): the value follows, no deopt needed for that
        ns['LIMIT'] = 20
        assert both([1, 2, 3]) == 23


def test_a_moved_name_storms_into_the_other_form() -> None:
    # a site that keeps deopting - the name now lives in the other dict for good - is recompiled with that form
    if not native_backend():
        pytest.skip('no native backend for this arch')
    ns: dict = {}
    exec(compile(_SRC, '<forms-storm>', 'exec'), ns)  # noqa: S102
    both = ns['both']
    off_len = next(off for off, name in _globals(both).items() if name == 'len')
    with jit_session(threshold=1, specialize=True):
        md = dict(drive_to_optimized(both, [1, 2, 3]))
        for _ in range(8):
            if md.get('global_forms'):
                break
            for _ in range(60):
                both([1, 2, 3])
            wait_jit_idle()
            md = dict(get_compiled_metadata(both) or {})
        assert md.get('global_forms', {}).get(off_len) == 'builtin'
        ns['len'] = lambda xs: 100
        for _ in range(400):  # every call deopts at the site: past the storm threshold, a recompile
            assert both([1, 2, 3]) == 110
        wait_jit_idle()
        for _ in range(100):
            assert both([1, 2, 3]) == 110
        md = dict(get_compiled_metadata(both) or {})
        assert md.get('kind') == 'optimized', md.get('kind')
        assert md.get('global_forms', {}).get(off_len) == 'module', md.get('global_forms')
        del ns['len']
        for _ in range(20):
            assert both([1, 2, 3]) == 13
