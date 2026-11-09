"""
Loop-carried unboxing for `for` loops (docs/44): the FOR_ITER is the carried loop's header. Its inline list / tuple /
range paths run no Python; its exhausted edge leaves through the carried flush; its generic path - a generator's
__next__, any other iterator - is arbitrary Python, so the carried locals are spilled around it (flushed before, re-read
guarded after: the call may rebind one through the frame's f_locals). The region also admits cached global loads (a
miss refills the cell, flushes and deopts) and cached attribute reads. Every case against the interpreter, the
post-loop locals included.
"""
import sys
import time
import typing as ta

import pytest

from .. import get_code_state
from .. import get_compiled_metadata
from ..testing import jit_session
from ..testing import native_backend


##


_SRC = """
K = 3

class O:
    def __init__(self, q):
        self.q = q

class P:
    def __init__(self, q):
        self.q = q

def plain(xs):
    s = 0
    for x in xs:
        s += x
    return s, x

def scaled(xs):
    s = 0
    for x in xs:
        s += x * K
    return s

def attrs(os):
    t = 0
    for o in os:
        t += o.q
    return t

def ranged(n):
    s = 0
    for i in range(n):
        s = s + i
    return s, i

def skipping(xs):
    s = 0
    for x in xs:
        if x > 20:
            continue
        s = s + x
    else:
        s = s + 1000
    return s

class F:
    def __init__(self, flag, v):
        self.flag = flag
        self.v = v

def counting(fs):
    n = 0
    m = 0
    for f in fs:
        if f.flag:
            n += 1
        if f.v is not None:
            m = m + f.v
    return n, m

def ints(n):
    for k in range(n):
        yield k

def rebinding(n, at, value):
    # a generator rebinding its caller's carried local through f_locals, mid-loop
    for k in range(n):
        if k == at:
            sys._getframe(1).f_locals['s'] = value
        yield k

def rebinding_at_end(n, value):
    # ... in the call that ends the loop: no value comes back, so no re-read - only a second flush could lose it
    yield from range(n)
    sys._getframe(1).f_locals['s'] = value

def raising(n, at):
    for k in range(n):
        if k == at:
            raise ValueError(k)
        yield k
"""


def _make() -> dict:
    ns: dict = {'sys': sys}
    exec(compile(_SRC, '<loops_for>', 'exec'), ns)  # noqa: S102
    return ns


def _carried(fn, *args) -> dict:  # noqa: ANN001, ANN002
    deadline = time.monotonic() + 60.0
    md: dict = {}
    while time.monotonic() < deadline:
        for _ in range(30):
            fn(*args)
        assert get_code_state(fn)['state'] != 'FAILED'
        md = dict(get_compiled_metadata(fn) or {})
        if md.get('kind') == 'optimized' and md.get('loop_carried'):
            return md
        time.sleep(0.01)
    return md


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_list_tuple_and_range_loops_are_carried_and_exact() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        assert _carried(ns['plain'], list(range(50))).get('loop_carried')
        assert _carried(ns['ranged'], 50).get('loop_carried')
        for xs in ([1, 2, 3], (4, 5, 6), list(range(300)), [7], range(10)):
            assert ns['plain'](xs) == ref['plain'](xs), xs
        for n in (1, 2, 300):
            assert ns['ranged'](n) == ref['ranged'](n)
        with pytest.raises(UnboundLocalError):  # never entered: the loop variable is unbound after it
            ns['plain']([])
        with pytest.raises(UnboundLocalError):
            ns['ranged'](0)

        big = [1, 2, 2 ** 62, 5, 6]  # the carried add overflows its compact range: a deopt mid-loop
        assert ns['plain'](big) == ref['plain'](big)
        mixed = [1, 2, 2.5, 4]  # a float item: the add's type guard deopts
        assert ns['plain'](mixed) == ref['plain'](mixed)
        with pytest.raises(TypeError):
            ns['plain']([1, 'x'])


def test_generic_iterators_spill_the_carried_locals() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        assert _carried(ns['plain'], list(range(50))).get('loop_carried')
        for make in (lambda: ns['ints'](40), lambda: iter({i: 0 for i in range(40)}), lambda: map(abs, range(-5, 30))):
            r = ref['plain'](list(make()))
            assert ns['plain'](make()) == r
        it = iter(list(range(25)))  # not uniquely referenced (the local `it` too): the generic path, every iteration
        assert ns['plain'](it) == ref['plain'](list(range(25)))

        # rebound through f_locals mid-loop: the re-read must see it (a second flush would overwrite it)
        for value in (1000, -7, 2 ** 40):
            assert ns['plain'](ns['rebinding'](20, 7, value)) == ref['plain'](ref['rebinding'](20, 7, value))
        # rebound to a float: the re-read's guard misses, the body resumes in ceval
        assert ns['plain'](ns['rebinding'](20, 7, 1.5)) == ref['plain'](ref['rebinding'](20, 7, 1.5))
        # rebound by the call that exhausts the generator
        assert ns['plain'](ns['rebinding_at_end'](20, 555)) == ref['plain'](ref['rebinding_at_end'](20, 555)) == (
            555, 19)

        # an exception out of __next__: the frame's locals at the raise are the interpreter's
        def caught(mod: dict) -> tuple[dict, tuple]:
            try:
                mod['plain'](mod['raising'](20, 9))
            except ValueError as e:
                tb = e.__traceback__
                assert tb is not None
                while tb.tb_next is not None and tb.tb_frame.f_code.co_name != 'plain':
                    tb = tb.tb_next
                return dict(tb.tb_frame.f_locals), e.args
            raise AssertionError
        got, want = caught(ns), caught(ref)
        assert got[1] == want[1]
        assert got[0]['s'] == want[0]['s'] and got[0]['x'] == want[0]['x']


def test_a_global_read_in_a_carried_loop() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        xs = list(range(40))
        assert _carried(ns['scaled'], xs).get('loop_carried')
        assert ns['scaled'](xs) == ref['scaled'](xs)
        for k in (5, -2):  # rebound in place
            ns['K'] = ref['K'] = k
            assert ns['scaled'](xs) == ref['scaled'](xs)
        ns['new_name'] = ref['new_name'] = 1  # a new key: every cell's version moves - refill, deopt, then hit
        for _ in range(3):
            assert ns['scaled'](xs) == ref['scaled'](xs)
        del ns['K']
        with pytest.raises(NameError, match="'K'"):
            ns['scaled'](xs)
        ns['K'] = 3
        assert ns['scaled'](xs) == sum(x * 3 for x in xs)
        import builtins  # noqa: PLC0415
        del ns['K']
        builtins.K = 4  # type: ignore[attr-defined]  # now found in builtins
        try:
            assert ns['scaled'](xs) == sum(x * 4 for x in xs)
        finally:
            del builtins.K  # type: ignore[attr-defined]
        ns['K'] = 3
        assert ns['scaled'](xs) == sum(x * 3 for x in xs)


def test_an_attribute_read_in_a_carried_loop() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        os_ = [ns['O'](i) for i in range(40)]
        assert _carried(ns['attrs'], os_).get('loop_carried')
        assert ns['attrs'](os_) == sum(range(40))
        mixed = [*os_[:5], ns['P'](100), *os_[5:]]  # another class mid-loop: the attribute cache misses
        assert ns['attrs'](mixed) == sum(range(40)) + 100
        unset = ns['O'](1)
        del unset.q
        with pytest.raises(AttributeError):
            ns['attrs']([*os_[:3], unset])
        floaty = [ns['O'](0.5), *os_]
        assert ns['attrs'](floaty) == sum(range(40)) + 0.5
        assert ns['attrs'](os_) == ref['attrs']([ref['O'](i) for i in range(40)])


def test_continue_and_for_else() -> None:
    # `continue` is a second back-edge into the FOR_ITER; the `else` runs on the exhausted edge, after the flush
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        assert _carried(ns['skipping'], list(range(40))).get('loop_carried')
        for xs in ([], [3], list(range(40)), (1, 2, 3, 4), range(100), [1, 2 ** 62, 5], [1, 3.5, 2]):
            assert ns['skipping'](xs) == ref['skipping'](xs), xs
        assert ns['skipping'](ns['ints'](30)) == ref['skipping'](ref['ints'](30))


def test_truth_tests_and_none_checks_in_a_carried_loop() -> None:
    # a specialized TO_BOOL's miss and the None branches (docs/44): a non-bool flag mid-loop deopts with the counters
    # flushed
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        fs = [ns['F'](i % 3 == 0, i if i % 4 else None) for i in range(40)]
        assert _carried(ns['counting'], fs).get('loop_carried')

        def same(rows: list) -> None:
            mine = [ns['F'](*r) for r in rows]
            theirs = [ref['F'](*r) for r in rows]
            assert ns['counting'](mine) == ref['counting'](theirs), rows

        rows = [(i % 3 == 0, i if i % 4 else None) for i in range(40)]
        same(rows)
        same([*rows[:9], (1, 5), *rows[9:]])          # an int flag: TO_BOOL_BOOL misses
        same([*rows[:9], ([], 5), (None, 2), *rows[9:]])  # a list, None
        same([*rows[:5], (True, 2 ** 40), *rows[5:]])  # m leaves the compact range
        with pytest.raises(TypeError):                 # a TypeError mid-loop
            ns['counting']([ns['F'](*r) for r in [*rows[:5], (True, 'x')]])
        same(rows)


_SIGNAL_SRC = """
def counting(n):
    s = 0
    for i in range(n):
        s += 1
    return s
"""


@pytest.mark.parametrize('rebind', [False, True])
def test_a_signal_handler_sees_and_rebinds_carried_locals(rebind: bool) -> None:
    # A signal handler runs at a back-edge's periodic check, handed the running frame: it must read the carried
    # accumulator's current value, and a value it rebinds must stick (docs/45) - the carried locals are spilled around
    # the pending work
    import os  # noqa: PLC0415
    import signal  # noqa: PLC0415
    import threading  # noqa: PLC0415

    if not hasattr(signal, 'SIGUSR1'):
        pytest.skip('no SIGUSR1')
    ns: dict = {}
    exec(compile(_SIGNAL_SRC, '<signal_carry>', 'exec'), ns)  # noqa: S102
    fn = ns['counting']
    seen: list = []

    def handler(signum: int, frame: ta.Any) -> None:
        while frame is not None and frame.f_code.co_name != 'counting':
            frame = frame.f_back
        if frame is None or seen or 'i' not in frame.f_locals:  # (before the loop: nothing to check yet)
            return
        seen.append((frame.f_locals['s'], frame.f_locals['i']))
        if rebind:
            frame.f_locals['s'] = 1_000_000

    previous = signal.signal(signal.SIGUSR1, handler)
    try:
        with jit_session(threshold=1, specialize=True):
            assert _carried(fn, 1000).get('loop_carried')
            n = 200_000_000
            done = threading.Event()

            def send() -> None:
                # every few milliseconds until the handler has seen the loop (a loaded machine delays any one signal)
                while not seen and not done.is_set():
                    time.sleep(0.005)
                    os.kill(os.getpid(), signal.SIGUSR1)

            sender = threading.Thread(target=send)
            sender.start()
            result = fn(n)
            done.set()
            sender.join()
    finally:
        signal.signal(signal.SIGUSR1, previous)
    assert seen, 'the handler never ran during the loop'
    s, i = seen[0]
    assert s == i + 1, seen  # the value as of the back-edge, not the stale box from before the loop
    assert result == (1_000_000 + (n - 1 - i) if rebind else n)
