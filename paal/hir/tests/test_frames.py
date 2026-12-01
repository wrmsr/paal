# ruff: noqa: ANN001, ANN201, ANN202, S101
"""
A frame that is looked at (docs/74). Code this engine compiles takes it that nothing wrote the frame's locals while a
call ran, and asks after each call whether that can be so: only through a frame object - and one exists as soon as an
exception has passed through the frame (its traceback's), or anything has walked the stack past it. A function that
keeps losing that wager is compiled again to make none: it reads the frame afresh after whatever can run Python.
Either way it does what the interpreter does, and it stays this engine's.
"""
import sys

import pytest

from ... import get_code_state
from ... import get_compiled_metadata
from ...testing import wait_jit_idle
from ..testing import check
from ..testing import drive
from ..testing import hir_session


##


def lookups(table, keys):
    found = 0
    missed = 0
    for k in keys:
        try:
            found = found + table[k]
        except KeyError as err:
            if err is not None:
                missed = missed + 1
    return found, missed


def _peek():
    return sys._getframe(1).f_lineno  # noqa: SLF001


def watched(xs, k):
    total = 0.0
    for x in xs:
        total = total + x * k
        _peek()  # (the stack walked past this frame: logging does as much)
    return total


def _poke(name, value):
    sys._getframe(1).f_locals[name] = value  # noqa: SLF001


def rebound(xs, k):
    total = 0.0
    for x in xs:
        total = total + x * k
        if total > 20.0:
            _poke('k', 0.0)
            _poke('total', -1.0)
    return total, k


def unwinding(xs):
    total = 0
    for x in xs:
        try:
            try:
                total = total + 100 // x
            finally:
                total = total + 1
        except ZeroDivisionError:
            total = total - 1000
            continue
        except TypeError as e:
            return str(e), total
    return total


_TABLE = {i: i * 3 for i in range(0, 40, 2)}
_FLOATS = [float(i) / 4 for i in range(30)]


@pytest.mark.parametrize(('fn', 'typical', 'others'), [
    (lookups, [(_TABLE, list(range(30)))], [(_TABLE, []), ({}, [1, 2]), (_TABLE, [0, 'x', 2]), (None, [1])]),
    (watched, [(_FLOATS, 1.5)], [([], 1.5), ([1, 2], 3), (_FLOATS, 'k')]),
    (rebound, [(_FLOATS, 1.5)], [([], 1.5), ([100.0, 1.0], 2.0), ([1, 2], 3)]),
    (unwinding, [([1, 2, 5, 0, 4],)], [([],), ([0, 0],), ([1, 'x', 2],), ([2.5],)]),
], ids=lambda v: getattr(v, '__name__', None))
def test_matches_the_interpreter(fn, typical, others) -> None:
    md = check(fn, typical, others)
    assert md['kind'] == 'hir', md


@pytest.mark.parametrize(('fn', 'args'), [
    (lookups, (_TABLE, list(range(30)))),
    (watched, (_FLOATS, 1.5)),
], ids=lambda v: getattr(v, '__name__', None))
def test_a_function_whose_frame_is_always_looked_at_stays_this_engines(fn, args) -> None:
    want = fn(*args)
    with hir_session():
        drive(fn, [args])
        # every call loses the wager once, and leaves: enough of them and the function is compiled to make none
        for _ in range(40):
            for _ in range(40):
                assert fn(*args) == want
            assert wait_jit_idle()
            md = get_compiled_metadata(fn) or {}
            if md.get('observed'):
                break
        assert md.get('kind') == 'hir' and md.get('observed'), (md.get('kind'), md.get('observed'))
        before = get_code_state(fn)['deopts']
        for _ in range(200):
            assert fn(*args) == want
        assert get_code_state(fn)['deopts'] == before  # (nothing leaves any more)
        assert (get_compiled_metadata(fn) or {}).get('kind') == 'hir'


class Meter:
    def __init__(self, n):
        self.n = n

    def reading(self):
        return self.n + 1


def read_all(meters):
    total = 0
    for m in meters:
        total = total + m.reading()
    return total


def test_a_spliced_body_steps_aside_for_monitoring_of_its_own_code() -> None:
    # sys.monitoring.set_local_events on the method's code alone: its events come from a frame, so the call is made
    meters = [Meter(i) for i in range(9)]
    want = read_all(meters)
    mon = sys.monitoring
    tool = 3
    with hir_session():
        for _ in range(60):
            meters[0].reading()
        md = drive(read_all, [(meters,)])
        for _ in range(30):
            if Meter.reading.__code__ in (get_compiled_metadata(read_all) or md).get('callee_profiles', ()):
                break
            for _ in range(80):
                assert read_all(meters) == want
            assert wait_jit_idle()
        assert Meter.reading.__code__ in (get_compiled_metadata(read_all) or {}).get('callee_profiles', ())
        starts: list = []
        mon.use_tool_id(tool, 'paal-hir-test')
        try:
            mon.register_callback(tool, mon.events.PY_START, lambda code, off: starts.append(code.co_name))
            mon.set_local_events(tool, Meter.reading.__code__, mon.events.PY_START)
            assert read_all(meters) == want
        finally:
            mon.set_local_events(tool, Meter.reading.__code__, 0)
            mon.register_callback(tool, mon.events.PY_START, None)
            mon.free_tool_id(tool)
        assert starts.count('reading') == len(meters), starts
        assert read_all(meters) == want
