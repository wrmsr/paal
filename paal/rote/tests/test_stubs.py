"""
The two shared stubs (paal.rote.stubs), called as the sites call them - with a counter, cells and a code state that
are this test's own memory: when a site whose counter has run out exits, and when a look is asked for.
"""
import ctypes

from ... import _rt
from ...testing import native_backend
from .. import stubs


_LAYOUT = _rt.get_rote_layout()
_ENTRIES = _LAYOUT['code_state_native_calls_offset'] // 8
_ARMED_AT = _LAYOUT['code_state_tier_up_at_offset'] // 8


class _Site:
    """A site's memory, and the code state of its function - made up."""

    def __init__(self) -> None:
        self.counter = ctypes.c_uint16(stubs.UNTRIED)
        self.exits = ctypes.c_ubyte(stubs.EXIT_BUDGET)
        self.patience = ctypes.c_ubyte(stubs.PATIENCE)
        self.asks = ctypes.c_ubyte(stubs.ASKS)
        self.code_state = (ctypes.c_uint64 * 32)()
        self.code_state[_ENTRIES] = 1000
        made = stubs.native()
        self._ran_out = ctypes.CFUNCTYPE(ctypes.c_int, *[ctypes.c_void_p] * 4)(made.ran_out)
        self._ask = ctypes.CFUNCTYPE(None, *[ctypes.c_void_p] * 2)(made.ask)

    def ran_out(self, counter: int) -> bool:
        self.counter.value = counter
        return bool(self._ran_out(
            ctypes.addressof(self.counter),
            ctypes.addressof(self.exits),
            ctypes.addressof(self.patience),
            ctypes.addressof(self.code_state),
        ))

    def ask(self) -> None:
        self._ask(ctypes.addressof(self.asks), ctypes.addressof(self.code_state))

    @property
    def look_at(self) -> int:
        """The entry count the recompile counter is armed for; 0 when it is not."""

        return self.code_state[_ARMED_AT]

    def looked(self) -> None:
        self.code_state[_ARMED_AT] = 0  # (the runtime's part: the counter fires once)


def test_a_counter_that_has_run_out() -> None:
    if not native_backend():
        return
    s = _Site()
    # untried in this copy of the bytecode: an exit, of no cost to the site - and a look asked for
    assert s.ran_out(stubs.UNTRIED)
    assert s.exits.value == stubs.EXIT_BUDGET
    assert s.look_at == 1000 + stubs.LOOK_AFTER
    # ... which another exit before it does not put off
    s.code_state[_ENTRIES] = 1010
    cooled_down = 0  # (a specialized instruction's counter, run down by its misses)
    assert s.ran_out(cooled_down)
    assert s.exits.value == stubs.EXIT_BUDGET - 1
    assert s.look_at == 1000 + stubs.LOOK_AFTER
    s.looked()
    # the site's own exits, to the last
    for left in range(stubs.EXIT_BUDGET - 1, 0, -1):
        assert s.ran_out(2)
        assert s.exits.value == left - 1
    assert s.look_at == 1010 + stubs.LOOK_AFTER
    s.looked()
    # none left: no exit, no look; the counter restarted at its longest backoff, patience counted down
    for n in range(stubs.PATIENCE):
        assert not s.ran_out(stubs.MAX_BACKOFF)
        assert s.counter.value == stubs.LONGEST_BACKOFF
        assert s.patience.value == stubs.PATIENCE - 1 - n
        assert s.exits.value == 0
    assert s.look_at == 0
    # patience gone: one exit more, for the next time the counter runs out
    assert not s.ran_out(stubs.MAX_BACKOFF)
    assert (s.exits.value, s.patience.value) == (1, stubs.PATIENCE)
    assert s.ran_out(stubs.MAX_BACKOFF)
    assert s.exits.value == 0
    assert s.look_at == 1010 + stubs.LOOK_AFTER
    # and a copy of the bytecode that has not tried is never refused
    assert s.ran_out(stubs.UNTRIED)
    assert s.exits.value == 0


def test_asking_for_a_look() -> None:
    if not native_backend():
        return
    s = _Site()
    s.ask()
    assert s.look_at == 1000 + stubs.LOOK_AFTER
    assert s.asks.value == stubs.ASKS - 1
    s.ask()  # one is on its way: not asked again
    assert s.asks.value == stubs.ASKS - 1
    for left in range(stubs.ASKS - 1, 0, -1):
        s.looked()
        s.ask()
        assert s.asks.value == left - 1
        assert s.look_at
    s.looked()
    s.ask()  # the compile's asks are spent: its sites ask no more
    assert s.look_at == 0


def test_the_stubs_assemble_for_both_architectures() -> None:
    for arch in ('amd64', 'arm64'):
        code = stubs.machine_code(arch)
        assert set(code) == {'ran_out', 'ask'}
        assert all(0 < len(c) < 400 for c in code.values()), {k: len(c) for k, c in code.items()}
