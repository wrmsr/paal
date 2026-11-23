# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Spliced bodies whose ways meet again (docs/76): `v = a if c else b; return v * 2`, a chain of `if`s that each
adjust a value before a common tail, `x or y`. The body is lifted one way at a time, so the tail both ways reach
is there once for each; the ways come together where every spliced body's ways do, after the call.
"""
import types

import pytest

from ...testing import wait_jit_idle
from .. import testing
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


class Span:
    def __init__(self, lo, hi, name=None):
        self.lo = lo
        self.hi = hi
        self.name = name

    def pick(self, low):
        v = self.lo if low else self.hi
        return v

    def clamp(self, x):
        if x < self.lo:
            x = self.lo
        elif x > self.hi:
            x = self.hi
        return x * 2

    def label(self):
        return self.name or 'anon'

    def both(self, x):
        return (x + 1 if x > 0 else x - 1) + (self.lo if x else self.hi)

    def width(self, pad):
        w = self.hi - self.lo
        if pad:
            w += 2
        if w < 0:
            w = 0
        return w

    def loop(self, n):
        t = 0
        while n > 0:
            t += self.lo
            n -= 1
        return t


def use_pick(s, low):
    return s.pick(low) + 1


def use_clamp(s, x):
    return s.clamp(x) - 1


def use_label(s):
    return s.label()


def use_both(s, x):
    return s.both(x)


def use_width(s, pad):
    return s.width(pad) * 3


def use_loop(s, n):
    return s.loop(n)


def use_two(s, x, low):
    return s.clamp(x) + s.pick(low) + s.width(low)


_S = Span(10, 20, 'ten-twenty' * 2)
_ANON = Span(-5, 5)
_BACK = Span(30, 3)

_CASES = [
    (use_pick, [(_S, True), (_S, False)], [(_ANON, 0), (_ANON, 'x'), (Span('a', 'b'), True)]),
    (use_clamp, [(_S, 5), (_S, 15), (_S, 50)], [(_ANON, 0), (_S, 15.5), (_S, 1 << 40), (Span(1.5, 2.5), 2)]),
    (use_label, [(_S,), (_ANON,)], [(Span(0, 0, ''),), (Span(0, 0, 7),)]),
    (use_both, [(_S, 3), (_S, -3), (_S, 0)], [(_ANON, 1 << 35), (_S, 2.5)]),
    (use_width, [(_S, True), (_S, False), (_BACK, False)], [(_BACK, True), (Span(1.0, 4.5), True)]),
    (use_loop, [(_S, 3)], [(_S, 0), (_ANON, 5)]),
    (use_two, [(_S, 15, True), (_S, 50, False)], [(_BACK, 1, True), (_ANON, 0, False)]),
]


@pytest.mark.parametrize(('fn', 'typical', 'others'), _CASES, ids=[c[0].__name__ for c in _CASES])
def test_matches_the_interpreter(fn, typical, others, monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 10)
    check(fn, typical, others)


def test_a_body_whose_ways_meet_again_is_spliced() -> None:
    with hir_session():
        for fn, typical in (
                (use_pick, [(_S, True), (_S, False)]),
                (use_width, [(_S, True), (_S, False), (_BACK, False)]),
        ):
            md = drive(fn, typical)
            assert md['kind'] == 'hir', md
            graph = graph_of(fn)
            # the call is its body: the callee's fields read here, and no call made
            assert 'spliced' in graph and 'CALL' not in graph, graph
            assert md['callee_profiles'], md


def test_a_body_with_a_loop_is_spliced_and_a_parameter_stored_to_is_the_interpreters_from_there() -> None:
    with hir_session():
        md = drive(use_loop, [(_S, 3)])
        assert md['kind'] == 'hir', md
        g_loop = graph_of(use_loop)
        assert 'GuardFunction' in g_loop and 'BackEdge' in g_loop and ' in loop@' in g_loop, g_loop
        # `clamp` assigns to its parameter on two of its three ways - a body's arguments are the caller's values,
        # not locals of its own. The way that does not is spliced; the others go on in the interpreter, in
        # `clamp`, from the store (docs/79).
        # (on code of its own: the cases above have run `use_clamp` down those other ways, each time counted against
        # its call site - a storm in the making, which makes the call a call)
        fresh = types.FunctionType(use_clamp.__code__.replace(), use_clamp.__globals__, use_clamp.__name__)
        for x in (5, 15, 50) * 8:
            _S.clamp(x)  # (the body's own profile, before its caller is compiled)
        assert wait_jit_idle()
        md = drive(fresh, [(_S, 5), (_S, 15), (_S, 50)])
        assert md['kind'] == 'hir', md
        graph = graph_of(fresh)
        assert 'CallKnown' not in graph and ' in clamp@' in graph and 'Resumed' in graph, graph
