# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
A session with no eval-frame hook (paal.hookless, docs/74): the interpreter runs as it does with no JIT, a function's
compiled code is reached through the function's own vectorcall, and the functions are given that entry in batches,
each batch inside one stop-the-world on the compile thread.
"""
import operator
import sys
import threading
import time
import typing as ta

import pytest

from ... import _rt
from ... import get_code_state
from ... import get_compiled_metadata
from ... import install
from ... import shutdown
from ...runtime import _RUNTIME
from ...testing import jit_session
from ...testing import wait_jit_idle
from ..testing import check
from ..testing import drive
from ..testing import hir_session
from .test_basics import chain
from .test_basics import count
from .test_objects import _ITEMS
from .test_objects import _prewarm
from .test_objects import sum_totals
from .test_pending import _FLOATS
from .test_pending import temps


##


def _entered(fn, *args, rounds: int = 200):
    """Call `fn` until it has been given the entry (its code compiled, and a batch made)."""

    for _ in range(rounds):
        for _ in range(20):
            # (called from C: a call from compiled code - this helper's, once it is compiled - pushes the frame and
            # runs the code itself, the interpreter never sees the function run, and it is never put down)
            operator.call(fn, *args)
        if _rt.has_vectorcall_entry(fn):
            return
        wait_jit_idle(timeout=5.0)
        time.sleep(0.01)
    raise AssertionError(f'{fn.__name__} was never given the entry: {get_code_state(fn)}')


def scale(a, b=3, *rest, k=1):
    return (a * b + len(rest)) * k


def test_no_hook_is_installed_and_compiled_code_runs() -> None:
    with hir_session(hookless=True, call_stats=True):
        assert _rt.entry_mode() == 'vectorcall'
        assert sys.monitoring.get_tool(sys.monitoring.OPTIMIZER_ID) == 'paal'
        md = drive(chain, [(2.5, 1.25, 3.5)])
        assert md['kind'] == 'hir'
        _entered(chain, 2.5, 1.25, 3.5)
        before = get_code_state(chain)['native_calls']
        assert [chain(2.5, 1.25, 3.5) for _ in range(100)] == [(2.5 + 1.25) * 3.5] * 100
        assert get_code_state(chain)['native_calls'] - before >= 100
        swaps, swapped = _RUNTIME.swaps
        assert 1 <= swaps <= swapped
    assert _rt.entry_mode() is None
    assert sys.monitoring.get_tool(sys.monitoring.OPTIMIZER_ID) is None
    # the function keeps the entry: with nothing installed it is run by the interpreter, as it always was
    assert _rt.has_vectorcall_entry(chain)
    assert chain(1, 2, 3) == 9 and chain('a', 'b', 2) == 'abab'


def test_every_way_of_calling_binds_as_the_interpreter_binds() -> None:
    want = [
        scale(2), scale(2, 4), scale(2, 4, 5, 6), scale(2, k=10), scale(a=2, b=5), scale(2, 4, 5, k=2),
        list(map(scale, [1, 2, 3])), sorted([3, 1, 2], key=scale),
    ]
    with hir_session(hookless=True):
        _entered(scale, 2)
        for _ in range(3):
            got = [
                scale(2), scale(2, 4), scale(2, 4, 5, 6), scale(2, k=10), scale(a=2, b=5), scale(2, 4, 5, k=2),
                list(map(scale, [1, 2, 3])), sorted([3, 1, 2], key=scale),
            ]
            assert got == want
        calls: list[ta.Callable[[], ta.Any]] = [
            lambda: scale(),  # type: ignore[call-arg]
            lambda: scale(1, z=1),  # type: ignore[call-arg]
            lambda: scale(1, 2, a=1),  # type: ignore[misc]
        ]
        for bad in calls:
            with pytest.raises(TypeError):
                bad()


@pytest.mark.parametrize(('fn', 'typical', 'others'), [
    (chain, [(2.5, 1.25, 3.5)], [(1, 2, 3), ('a', 'b', 2), (2 ** 40, 1, 2)]),
    (count, [(10,), (300,)], [(0,), (2.5,)]),
    (temps, [(_FLOATS, 1.5)], [([], 1.5), ([1, 2, 3], 1.5), (_FLOATS, 'k')]),
    (sum_totals, [(_ITEMS,)], [([],), ([_ITEMS[0], 3],)]),
], ids=lambda v: getattr(v, '__name__', None))
def test_matches_the_interpreter(fn, typical, others) -> None:
    with hir_session(hookless=True):
        _prewarm()
    md = check(fn, typical, others, hookless=True)
    assert md['kind'] == 'hir', md


def test_each_closure_is_given_the_entry_as_it_is_seen() -> None:
    def make(k):
        def inner(x):
            return x * k + 1
        return inner

    first, second = make(2), make(3)
    with hir_session(hookless=True):
        _entered(first, 5)
        assert not _rt.has_vectorcall_entry(second)  # (its code is compiled; the function has not been seen run)
        assert operator.call(second, 5) == 16
        _entered(second, 5)
        assert [first(5), second(5), make(4)(5)] == [11, 16, 21]


def test_a_generator_is_made_and_run() -> None:
    def gen(n):
        total = 0
        for i in range(n):
            total += i
            yield total

    def consume(n):
        return sum(gen(n))

    want = consume(50)
    with hir_session(hookless=True):
        for _ in range(60):
            assert consume(50) == want
            wait_jit_idle(timeout=5.0)
        assert not _rt.has_vectorcall_entry(gen)  # (its body is the interpreter's to resume, whatever its entry)


def test_errors_and_tracebacks_are_the_interpreters() -> None:
    def inner(x):
        return 1 / x

    def outer(x):
        return inner(x) + 1

    with hir_session(hookless=True):
        _entered(outer, 2)
        _entered(inner, 2)
        with pytest.raises(ZeroDivisionError) as info:
            outer(0)
        names = [entry.name for entry in info.traceback]
        assert names[-2:] == ['outer', 'inner'], names


def test_deep_recursion_ends_as_it_does_in_the_interpreter() -> None:
    def down(n):
        return 0 if n == 0 else 1 + down(n - 1)

    with hir_session(hookless=True):
        _entered(down, 20)
        assert down(200) == 200
        with pytest.raises(RecursionError):
            down(10 ** 6)
        assert down(50) == 50


def test_a_vectorcall_the_program_sets_is_left_alone() -> None:
    testcapi = pytest.importorskip('_testcapi')

    def mine(x):
        return x + 1

    def theirs(x):
        return x + 1

    with hir_session(hookless=True):
        _entered(mine, 1)
        testcapi.function_setvectorcall(mine)  # (its calls now answer 'overridden')
        assert [mine(1) for _ in range(50)] == ['overridden'] * 50
        for _ in range(50):
            operator.call(theirs, 1)
        wait_jit_idle(timeout=5.0)
        testcapi.function_setvectorcall(theirs)  # (before any batch has given it the entry)
        for _ in range(10):
            assert operator.call(theirs, 1) == 'overridden'
            wait_jit_idle(timeout=5.0)
            time.sleep(0.02)
        assert not _rt.has_vectorcall_entry(theirs)


def test_threads_calling_while_functions_are_given_the_entry() -> None:
    def make(k):
        def work(n):
            total = 0
            i = 0
            while i < n:
                total = total + i * k
                i = i + 1
            return total
        return work

    errors: list = []
    stop = threading.Event()

    def run(k: int) -> None:
        try:
            while not stop.is_set():
                # a new function of the same code every few calls: each one is seen, put down, and given the entry
                work = make(k)
                for _ in range(40):
                    if work(30) != sum(range(30)) * k:
                        errors.append((k, work(30)))
                        return
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    with hir_session(hookless=True):
        threads = [threading.Thread(target=run, args=(k,)) for k in range(1, 9)]
        for t in threads:
            t.start()
        min_end = time.monotonic() + 3.0
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            if time.monotonic() >= min_end and _RUNTIME.swaps[0] >= 1:
                break
            time.sleep(0.05)
        stop.set()
        for t in threads:
            t.join(30)
        swaps, swapped = _RUNTIME.swaps
    assert not errors, errors[:3]
    # (how many batches there were is the machine's speed; that there were some, and each gave some the entry)
    assert swaps >= 1 and swapped >= swaps, (swaps, swapped)


def test_one_session_with_the_hook_and_the_next_without() -> None:
    def f(a, b):
        return a * b + a

    with hir_session():
        assert _rt.entry_mode() == 'hook'
        drive(f, [(3, 4)])
        assert f(3, 4) == 15
    with hir_session(hookless=True):
        assert _rt.entry_mode() == 'vectorcall'
        _entered(f, 3, 4)
        assert f(3, 4) == 15 and (get_compiled_metadata(f) or {}).get('kind') == 'hir'
    with hir_session():
        assert _rt.entry_mode() == 'hook'
        assert [f(3, 4) for _ in range(50)] == [15] * 50


def test_the_switch_is_made_at_install() -> None:
    with pytest.raises(ValueError, match='hookless'):
        install(engine='rote', hookless=True)  # (rote: its sessions have the hook)
    with jit_session(threshold=2, engine='hir'):
        with pytest.raises(RuntimeError, match='shut it down'):
            install(threshold=2, engine='hir', hookless=True)
    shutdown()


def test_hookless_eager_swap_on_attach_and_wait_jit_idle() -> None:
    def triple(x: int) -> int:
        return x * 3 + 1

    with hir_session(hookless=True):
        # Just `threshold` calls (2) in ceval trigger Tier-1 compile and stash `triple`'s weakref on `CodeState`;
        # once Tier-1 attaches and the compile queue drains / `wait_jit_idle()` runs, `triple` gets its vectorcall
        # entry immediately without requiring an extra ceval call or waiting out a 50 ms batch window.
        assert operator.call(triple, 4) == 13
        assert operator.call(triple, 5) == 16
        assert wait_jit_idle()
        assert _rt.pending_swaps() == 0
        assert _rt.has_vectorcall_entry(triple)
        assert triple(10) == 31


def test_hookless_vectorcall_frameless_c_callbacks() -> None:
    """
    Hookless `vectorcall_entry` invokes `fast_frameless_entry` directly for C-to-Python callbacks
    (`sorted(key=...)`, `functools.lru_cache` hashing/equality, `operator.call`) and handles deopt and exceptions
    cleanly without leaks.
    """

    import functools  # noqa: PLC0415

    class _Item:
        __slots__ = ('k', 'v')

        def __init__(self, k: int, v: int) -> None:
            self.k = k
            self.v = v

    class _AltItem:
        def __init__(self, k: int) -> None:
            self.k = k

    def key_fn(x: ta.Any) -> int:
        return x.k

    class _CallId:
        __slots__ = ('fn',)

        def __init__(self, fn: object) -> None:
            self.fn = fn

        def __hash__(self) -> int:
            return id(self.fn)

        def __eq__(self, other: object) -> bool:
            return isinstance(other, _CallId) and self.fn is other.fn

    @functools.lru_cache(maxsize=64)
    def classify(ci: _CallId) -> int:
        return 1 if ci.fn is key_fn else 2

    items = [_Item(5 - i, i) for i in range(6)]
    c1 = _CallId(key_fn)
    c2 = _CallId(classify)

    with hir_session(hookless=True):
        drive(key_fn, [(items[0],), (items[1],)])
        drive(_CallId.__hash__, [(c1,), (c2,)])
        drive(_CallId.__eq__, [(c1, c1), (c1, c2)])
        assert wait_jit_idle()

        for fn in (key_fn, _CallId.__hash__, _CallId.__eq__):
            md = get_compiled_metadata(fn) or {}
            assert md.get('frameless_offset') is not None, (fn.__qualname__, md)
            assert _rt.has_vectorcall_entry(fn), fn.__qualname__

        # Hot frameless C-to-Python callback paths: `sorted(key=...)` and bounded `lru_cache` (__hash__/__eq__).
        assert [x.k for x in sorted(items, key=key_fn)] == [0, 1, 2, 3, 4, 5]
        for _ in range(20):
            assert classify(_CallId(key_fn)) == 1
            assert classify(_CallId(classify)) == 2

        # Deopt inside frameless vectorcall callback (`_AltItem` misses `_Item` guard -> FRAMELESS_DEOPT -> framed).
        mixed: list[ta.Any] = [_Item(3, 0), _AltItem(1), _Item(2, 1)]
        assert [x.k for x in sorted(mixed, key=key_fn)] == [1, 2, 3]

        # Exception inside frameless vectorcall callback (`AttributeError` propagates cleanly).
        with pytest.raises(AttributeError):
            sorted([object()], key=key_fn)
