"""
The close discipline (docs/42): a value being closed must not still be visible on its frame. The free-threaded GC's
mark-alive pass dereferences every stackref between a running frame's localsplus and its stackpointer - owned ones too -
so a slot left holding a value already closed (and so possibly freed) while later closes run is a use-after-free the
moment one of those closes runs a __del__ that collects. CPython overwrites each input slot - with the result, or NULL
- before closing it; so must the generated code.

Each case frees a victim by closing it, then lets a later close of the same instruction run a __del__ that inspects the
jitted frame's visible slots for the victim's address. Both tiers.
"""
import sys
import weakref

import pytest

from .. import _rt
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_compiled


##


class _Victim:
    def __add__(self, other):  # noqa: ANN001, ANN204
        return 7


class _Scanner:
    # On its finalization, record every dead victim whose address is still on the closing (jitted) frame's visible
    # stack: sys._getframe(1) from a __del__ is the frame whose close is running it.
    dead: list[int] = []  # noqa: RUF012
    violations: list[tuple[str, int]] = []  # noqa: RUF012

    def __del__(self) -> None:
        frame = sys._getframe(1)
        visible = {bits & ~3 for bits in _rt.get_frame_stack(frame)}
        for addr in _Scanner.dead:
            if addr in visible:
                _Scanner.violations.append((frame.f_code.co_name, addr))


_REFS: list[weakref.ref] = []


def _victim() -> _Victim:
    v = _Victim()
    addr = id(v)

    def died(_r: weakref.ref) -> None:
        _Scanner.dead.append(addr)

    _REFS.append(weakref.ref(v, died))
    return v


def _sink(a, b):  # noqa: ANN001, ANN202
    return 0


def call_closes_its_args(n):  # noqa: ANN001, ANN202
    # CALL closes callable, self_or_null, then each arg: the victim (freed), then the scanner (runs __del__)
    return _sink(_victim(), _Scanner()) + n


def binop_closes_its_inputs(n):  # noqa: ANN001, ANN202
    # a generic BINARY_OP closes left (the victim, freed) then right (the scanner)
    return (_victim() + _Scanner()) + n


def method_call_closes_its_args(n):  # noqa: ANN001, ANN202
    return _Holder().take(_victim(), _Scanner()) + n


class _Holder:
    def take(self, a, b):  # noqa: ANN001, ANN201
        return 0


@pytest.mark.parametrize('specialize', [False, True], ids=['baseline', 'optimized'])
@pytest.mark.parametrize('fn', [call_closes_its_args, binop_closes_its_inputs, method_call_closes_its_args])
def test_no_closed_value_stays_visible(fn, specialize: bool) -> None:  # noqa: ANN001
    if not native_backend():
        pytest.skip('no native backend for this arch')
    with jit_session(threshold=1, specialize=specialize):
        for _ in range(3):
            fn(1)
        assert wait_compiled(fn) == 'READY'
        for _ in range(40):  # past the tier-up, at the optimizing tier
            fn(1)
        _Scanner.dead.clear()
        _Scanner.violations.clear()
        for _ in range(5):
            assert fn(1) in (1, 8)
        assert _Scanner.dead, 'no victim died: the case does not exercise the close'
        assert not _Scanner.violations, _Scanner.violations
