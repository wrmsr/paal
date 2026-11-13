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
    return (), (a,), (a, b), (a, b, 'x', 1.5), (c,), (a, c), ((a, b), b)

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
    want = _tracked(build(*args))
    want_fresh = _tracked(fresh())
    # (what ceval does, said outright: nothing of the first four is tracked, everything holding the list is - and a
    # tuple holding a tuple is tracked however the inner one is, until a collection looks)
    assert want == [False, False, False, False, True, True, True], want
    assert want_fresh == [False, False], want_fresh

    with jit_session(threshold=1):
        build(*args)
        fresh()
        wait_compiled(build)
        wait_compiled(fresh)
        for _ in range(5):
            assert _tracked(build(*args)) == want
            assert _tracked(fresh()) == want_fresh

    build, fresh = _functions()
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(build, *args)
        drive_to_optimized(fresh)
        for _ in range(5):
            assert _tracked(build(*args)) == want
            assert _tracked(fresh()) == want_fresh
