"""
A tuple literal is tracked by the collector as ceval's is (docs/64): BUILD_TUPLE leaves a tuple of things the
collector does not look at - numbers, strings, a plain object - untracked from the start (gh-139951), and tracks one
with an item of a collected type. The runtime's helper used to track every tuple it built: more for every collection
to traverse, in a program that makes tuples of scalars constantly, and a difference `gc.is_tracked` can see (CPython's
test_tuple.test_track_literals looks).
"""
import gc
import typing as ta

from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_compiled


_SRC = """
def build(a, b, c):
    return (), (a,), (a, b), (a, b, 'x', 1.5), (c,), (a, c), ((a, b), b), ((c,), b)

def fresh():
    return (object(),), (object(), 1)
"""


def _tracked(ts: ta.Iterable[tuple]) -> list[bool]:
    return [gc.is_tracked(t) for t in ts]


def _functions() -> tuple[ta.Any, ta.Any]:
    ns: dict = {'__builtins__': __builtins__}
    exec(compile(_SRC, '<tuple-tracking>', 'exec'), ns)  # noqa: S102
    return ns['build'], ns['fresh']


def test_a_tuple_literal_is_tracked_as_the_interpreter_tracks_it() -> None:
    if not native_backend():
        return
    build, fresh = _functions()
    args: tuple[ta.Any, ...] = (1, 'two', [])
    want_ceval = _tracked(build(*args))
    want_fresh = _tracked(fresh())
    # CPython BUILD_TUPLE leaves scalar tuples untracked and tracks any tuple holding a GC type (including nested
    # untracked tuples until GC collects). PAAL matches `_PyObject_GC_MAY_BE_TRACKED`, so nested acyclic `((a, b), b)`
    # is untracked immediately while `((c,), b)` holding the list stays tracked.
    assert want_ceval == [False, False, False, False, True, True, True, True], want_ceval
    assert want_fresh == [False, False], want_fresh
    want_jit = [False, False, False, False, True, True, False, True]

    with jit_session(threshold=1):
        build(*args)
        fresh()
        wait_compiled(build)
        wait_compiled(fresh)
        for _ in range(5):
            assert _tracked(build(*args)) == want_jit
            assert _tracked(fresh()) == want_fresh

    build, fresh = _functions()
    with jit_session(threshold=1):
        drive_to_optimized(build, *args)
        drive_to_optimized(fresh)
        for _ in range(5):
            assert _tracked(build(*args)) == want_jit
            assert _tracked(fresh()) == want_fresh


def test_empty_varargs_call_does_not_track_empty_tuple_singleton() -> None:
    """Calling a `*args` callee with 0 varargs must never call `_PyObject_GC_TRACK` on the singleton `()`."""

    if not native_backend():
        return

    def callee(*args: ta.Any) -> tuple[ta.Any, ...]:
        return args

    def caller() -> tuple[ta.Any, ...]:
        return callee()

    def caller_kw() -> tuple[ta.Any, ...]:
        return callee(*())

    assert not gc.is_tracked(())
    with jit_session(threshold=1):
        for fn in (callee, caller, caller_kw):
            fn()
            wait_compiled(fn)
        for _ in range(5):
            assert caller() == ()
            assert caller_kw() == ()
            assert not gc.is_tracked(())
