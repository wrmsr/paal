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
import types
import weakref

import pytest

from .. import _rt
from ..testing import drive_to_optimized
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


class _Kept:
    x: object  # (an instance attribute, kept inline: what STORE_ATTR's specialized form stores into)


_KEPT = _Kept()

_STORED: list[tuple[weakref.ref, int]] = []  # the victim last made to be stored: a weak reference, its address
_LOOKS: list[int] = []  # the addresses a _Restorer looked for


class _Restorer:
    # The old value of _KEPT.x. The store that replaces it releases it mid-instruction, and its finalization stores
    # to the attribute again: the value just stored is dropped by the object - freed, if the object's reference was
    # the only one. Then it looks at the storing frame: the value's slot must not show a dead object. (That victim,
    # not any dead one's address as _Scanner has it: a frame that still owns the value shows it rightly, and at an
    # address an earlier victim may well have had.)
    def __del__(self) -> None:
        _KEPT.x = None
        frame = sys._getframe(1)
        visible = {bits & ~3 for bits in _rt.get_frame_stack(frame)}
        ref, addr = _STORED[-1]
        _LOOKS.append(addr)
        if ref() is None and addr in visible:
            _Scanner.violations.append((frame.f_code.co_name, addr))


def _stored_victim() -> _Victim:
    v = _Victim()
    _STORED[:] = [(weakref.ref(v), id(v))]
    return v


def store_releases_an_old_value_that_stores_again(n):  # noqa: ANN001, ANN202
    # STORE_ATTR's specialized forms move the value into the object and then release the old one. ceval has dropped
    # the stack below both inputs by then; a store that leaves the value's slot showing meanwhile must still own it.
    k = _KEPT
    k.x = _Restorer()
    k.x = _stored_victim()
    return n


@pytest.mark.parametrize('specialize', [False, True], ids=['baseline', 'optimized'])
@pytest.mark.parametrize('fn', [
    call_closes_its_args,
    binop_closes_its_inputs,
    method_call_closes_its_args,
    store_releases_an_old_value_that_stores_again,
])
def test_no_closed_value_stays_visible(fn, specialize: bool) -> None:  # noqa: ANN001
    if not native_backend():
        pytest.skip('no native backend for this arch')
    # A code object of this test's own. Compiled code outlives a session: with the case's one function, the tier
    # that ran here would be whichever the first of its two tests left - the optimizing tier never looked at.
    fn = types.FunctionType(fn.__code__.replace(), fn.__globals__, fn.__name__)
    with jit_session(threshold=1, specialize=specialize):
        for _ in range(3):
            fn(1)
        assert wait_compiled(fn) == 'READY'
        if specialize:
            drive_to_optimized(fn, 1)
        _Scanner.dead.clear()
        _Scanner.violations.clear()
        _LOOKS.clear()
        for _ in range(5):
            assert fn(1) in (1, 8)
        assert _Scanner.dead or _LOOKS, 'no victim died, none was looked for: the case does not exercise the close'
        assert not _Scanner.violations, _Scanner.violations
