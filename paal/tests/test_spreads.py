"""
Container spreads: LIST_EXTEND (`[*a]`), SET_UPDATE (`{*a}`), DICT_UPDATE (`{**a}`). Each borrows an oparg-deep target
container plus the top iterable/mapping, updates the target in place, and folds ceval's exact error-message rewrite into
its shim - so a bad spread raises the identical TypeError. And DICT_MERGE, the `**kwargs` merge of a call with both
spreads: its window has two slots the instruction leaves alone - the NULL and the `*args` - and until docs/62 the
second's value was written over the first, so a tuple the stack owned was closed twice by the call.
"""
import sys
import time

import pytest

from .. import _rt
from .. import get_code_state
from .. import install
from .. import shutdown


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _await_ready(fn) -> str:  # noqa: ANN001
    deadline = time.monotonic() + 60.0
    while get_code_state(fn)['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.02)
    return get_code_state(fn)['state']


def test_spreads_compile_and_run() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def spreads(a, b, c):  # noqa: ANN001, ANN202
        lst = [0, *a, *b]       # BUILD_LIST + LIST_EXTEND (twice)
        st = {*a, *b}           # BUILD_SET + SET_UPDATE
        d = {**c, 'z': 9}       # DICT_UPDATE
        return lst, st, d

    install(threshold=1)
    try:
        spreads([1, 2], [3], {'x': 1})
        assert _await_ready(spreads) == 'READY'
        lst, st, d = spreads([1, 2], [3, 4], {'x': 1, 'y': 2})
        assert lst == [0, 1, 2, 3, 4]
        assert st == {1, 2, 3, 4}
        assert d == {'x': 1, 'y': 2, 'z': 9}
    finally:
        shutdown()


def test_list_extend_non_iterable_message() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def build(a, b):  # noqa: ANN001, ANN202
        return [*a, *b]

    install(threshold=1)
    try:
        build([1], [2])
        assert _await_ready(build) == 'READY'
        with pytest.raises(TypeError, match=r'Value after \* must be an iterable, not int'):
            build([1], 5)  # the JIT-compiled path must raise ceval's exact spread message
    finally:
        shutdown()


def test_dict_update_non_mapping_message() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def merge(a):  # noqa: ANN001, ANN202
        return {**a, 'k': 1}

    install(threshold=1)
    try:
        merge({'x': 1})
        assert _await_ready(merge) == 'READY'
        with pytest.raises(TypeError, match=r'is not a mapping'):
            merge(5)
    finally:
        shutdown()


def test_spread_result_matches_interpreter() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def f(xs, ys, m):  # noqa: ANN001, ANN202
        return [*xs, *ys], {*xs, *ys}, {**m}

    expected = f([1, 2], [2, 3], {'a': 1})  # computed before install / under the interpreter

    install(threshold=1)
    try:
        f([1, 2], [2, 3], {'a': 1})
        assert _await_ready(f) == 'READY'
        assert f([1, 2], [2, 3], {'a': 1}) == expected
    finally:
        shutdown()


_BOTH_SRC = """
class Target:
    def take(self, *args, **kwds):
        return args, kwds

def make_args(a, b):
    return (a, b)

class Held:
    __slots__ = ('args', 'kwargs')

    def __init__(self, args, kwargs):
        self.args = args
        self.kwargs = kwargs

    def attr(self, t):                    # the `*` an attribute's value: a reference the stack owns
        return t.take(*self.args, **self.kwargs)

    def called(self, t, a, b):            # ... a call's result, the only reference to it
        return t.take(*make_args(a, b), **self.kwargs)

    def built(self, t, extra):            # ... a tuple built for the call (functools.partial's shape)
        return t.take(*self.args, *extra, **self.kwargs)

    def listed(self, t, xs):              # ... a list, which the call makes a tuple of
        return t.take(*xs, **self.kwargs)

    def local(self, t, *args, **kwargs):  # ... and a wrapper's own locals, borrowed
        return t.take(*args, **kwargs)

class Thing:
    pass
"""


@pytest.mark.parametrize('specialize', [False, True])
def test_a_call_with_both_spreads_keeps_its_references(specialize: bool) -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    ns: dict = {}
    exec(compile(_BOTH_SRC, '<both-spreads>', 'exec'), ns)  # noqa: S102
    thing = ns['Thing']
    o1, o2, o3, o4 = thing(), thing(), thing(), thing()
    args, kwargs, xs = (o1, o2), {'k': o3}, [o1, o4]
    held, target = ns['Held'](args, kwargs), ns['Target']()
    calls = [
        (lambda: held.attr(target), ((o1, o2), {'k': o3})),
        (lambda: held.called(target, o1, o4), ((o1, o4), {'k': o3})),
        (lambda: held.built(target, (o4,)), ((o1, o2, o4), {'k': o3})),
        (lambda: held.listed(target, xs), ((o1, o4), {'k': o3})),
        (lambda: held.local(target, o2, o4, k=o1), ((o2, o4), {'k': o1})),
    ]
    watched = [args, kwargs, xs, o1, o2, o3, o4, held, target]

    def spin(n: int) -> None:
        for _ in range(n):
            for call, want in calls:
                assert call() == want

    install(threshold=1, specialize=specialize)
    try:
        deadline = time.monotonic() + 60.0
        while time.monotonic() < deadline:
            spin(20)
            states = [get_code_state(getattr(ns['Held'], m))['state'] for m in ('attr', 'called', 'built', 'listed')]
            if all(st == 'READY' for st in states):
                break
            time.sleep(0.02)
        assert all(st == 'READY' for st in states), states
        spin(50)
        before = [sys.getrefcount(o) for o in watched]
        spin(300)
        assert [sys.getrefcount(o) for o in watched] == before
        assert held.args is args and held.args == (o1, o2)  # (not a tuple freed under it and made again as another)
    finally:
        shutdown()
