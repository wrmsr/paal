# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
A call that passes `*args, **kwargs` on (docs/86): where `kwargs` holds nothing no dict is made of it - a guard
that it is empty, and the call made with no keywords at all. Held to the interpreter on every way out: keywords
given after all, what is called raising, a callable that looks at what it is given.
"""
import typing as ta

import pytest

from ... import get_code_state
from ... import get_compiled_metadata
from ...testing import wait_jit_idle
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


def named(*args, **named):
    return args, sorted(named.items())


def raising(*args, **named):
    raise ValueError(args, sorted(named))


class Seen:
    def __call__(self, *args, **kwargs):
        return type(kwargs).__name__, len(kwargs), args


def passed_on(f, *args, **kwargs):
    return f(*args, **kwargs)


class Wrapped:
    def __init__(self, f):
        self.f = f

    def __call__(self, *args, **kwargs):
        if not args:
            raise TypeError('at least one')
        return self.f(*args, **kwargs)


def through(w, a, b):
    return w(a, b), w(a)


_CASES: list[tuple[ta.Callable[..., ta.Any], list[ta.Any], list[ta.Any]]] = [
    (passed_on, [(named, 1, 2), (named,), (max, 3, 9)], [
        (lambda: (named, (1,), {'k': 2})), (raising, 1), (Seen(), 5), (len, 'ab'), (len,), (5, 1)]),
    (through, [(Wrapped(named), 1, 2), (Wrapped(max), (1, 2), (3,))], [
        (Wrapped(raising), 1, 2), (Wrapped(Seen()), 1, 2), (Wrapped(5), 1, 2)]),
]


@pytest.mark.parametrize(('fn', 'typical', 'others'), _CASES, ids=[c[0].__name__ for c in _CASES])
def test_keywords_passed_on_are_the_interpreters_on_every_way_out(fn, typical, others) -> None:
    md = check(fn, typical, others)
    assert md['kind'] == 'hir', md


def with_keywords(f, a, **kwargs):
    return f(a, **kwargs)


def spread(f, args, kwargs):
    return passed_on(f, *args, **kwargs)


def test_keywords_given_after_all_are_passed() -> None:
    check(spread, [(named, (1, 2), {}), (named, (), {})], [
        (named, (1,), {'k': 2}), (named, (), {'a': 1, 'b': 2}), (raising, (1,), {'k': 2}), (Seen(), (), {'x': 1})],
        subject=passed_on)


def _fresh(fn):
    import types  # noqa: PLC0415

    return types.FunctionType(fn.__code__.replace(), fn.__globals__, fn.__name__)


def test_no_dict_is_made_of_keywords_there_are_none_of() -> None:
    fresh = _fresh(passed_on)
    with hir_session():
        drive(fresh, [(named, 1, 2), (named,)])
        graph = graph_of(fresh)
    assert 'GuardEmptyDict' in graph, graph
    assert 'BUILD_MAP' not in graph and 'DICT_MERGE' not in graph, graph
    assert 'CallEx' in graph, graph


def test_keywords_that_are_always_given_stop_being_wagered_on() -> None:
    fresh = _fresh(passed_on)
    with hir_session():
        drive(fresh, [(named, 1, 2)])
        assert 'GuardEmptyDict' in graph_of(fresh)
        for _ in range(40):
            for _ in range(40):
                assert fresh(named, 1, k=2) == ((1,), [('k', 2)])
            assert wait_jit_idle()
            if 'GuardEmptyDict' not in graph_of(fresh):
                break
        graph = graph_of(fresh)
    # (the site named by the storm is lifted as itself: the dict is made, as the interpreter makes it)
    assert 'GuardEmptyDict' not in graph and 'BUILD_MAP' in graph, graph


def test_keywords_seen_in_tier1_skip_guard_empty_dict_from_the_start() -> None:
    fresh = _fresh(passed_on)
    with hir_session():
        # Warm exclusively with non-empty **kwargs so Tier 1's EmptyDicts probe records non-empty.
        for _ in range(40):
            assert fresh(named, 1, k=2) == ((1,), [('k', 2)])
            if (get_compiled_metadata(fresh) or {}).get('kind') == 'hir':
                break
            assert wait_jit_idle()
        assert (get_compiled_metadata(fresh) or {}).get('kind') == 'hir'
        graph = graph_of(fresh)
        assert 'GuardEmptyDict' not in graph and 'DICT_MERGE' in graph, graph
        before = get_code_state(fresh)['deopts']
        for _ in range(100):
            assert fresh(named, 1, k=2) == ((1,), [('k', 2)])
        assert get_code_state(fresh)['deopts'] == before
