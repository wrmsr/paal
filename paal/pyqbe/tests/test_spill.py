"""Call-boundary preferences retain global priorities, fixed registers and the original mandatory-use ordering."""
import pytest

from ..spill import _Spill
from ..types import KL
from ..types import TMP0
from ..types import BSet
from ..types import Tmp
from ..util import Context


@pytest.mark.parametrize(('costs', 'uses', 'position', 'want'), [
    ((2, 2), {TMP0: 20, TMP0 + 1: 12}, 10, TMP0 + 1),
    ((3, 2), {TMP0: 20, TMP0 + 1: 12}, 10, TMP0),
    ((2, 2), {TMP0: 100, TMP0 + 1: 60}, 10, TMP0),
    ((2, 2), {TMP0: 20, TMP0 + 1: 12}, -1, TMP0),
])
def test_only_equal_costs_and_nearby_uses_break_call_boundary_ties(costs, uses, position, want):
    state = _Spill(Context())
    state._tmp = [Tmp(cls=KL) for _ in range(TMP0 + 2)]
    state._tmp[TMP0].cost, state._tmp[TMP0 + 1].cost = costs
    state._call_position = position
    state._next_use = uses
    live = BSet(TMP0 + 2)
    live.set(TMP0)
    live.set(TMP0 + 1)
    state._limit(live, 1, None)
    assert list(live) == [want]
    assert state._tmp[want].slot == -1


def test_fixed_registers_win_even_when_a_virtual_cost_saturates():
    state = _Spill(Context())
    state._tmp = [Tmp(cls=KL, cost=0xFFFFFFFF) for _ in range(TMP0 + 1)]
    state._call_position = 10
    state._next_use = {TMP0: 11}
    live = BSet(TMP0 + 1)
    live.set(1)
    live.set(TMP0)
    state._limit(live, 1, None)
    assert list(live) == [1]


def test_the_existing_mandatory_use_preference_still_wins():
    state = _Spill(Context())
    state._tmp = [Tmp(cls=KL) for _ in range(TMP0 + 2)]
    state._tmp[TMP0].cost = 100
    state._tmp[TMP0 + 1].cost = 1
    state._call_position = 10
    state._next_use = {TMP0: 11}
    live = BSet(TMP0 + 2)
    live.set(TMP0)
    live.set(TMP0 + 1)
    mandatory = BSet(TMP0 + 2)
    mandatory.set(TMP0 + 1)
    state._limit(live, 1, mandatory)
    assert list(live) == [TMP0 + 1]
