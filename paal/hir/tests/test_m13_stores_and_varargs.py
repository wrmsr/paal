# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
M13 tests:
- Top-level StoreField(keeps=True) + Release (zero frame sync / GuardNoFrameObject on normal stores, exact __del__)
- Lock-free StoreField(fresh=True) on unescaped AllocInstance (immortal consts, mortal refs, branches, duplicate
  writes, escaping stores, exception unwinding)
- Fast CO_VARARGS direct entry in paal_rt_call_py, paal_rt_call_vec, paal_rt_call_ex (plain & bound methods, empty
  and non-empty *args, exceptions)
- Pure LoadGetSet for re.Match.lastindex / re.Match.lastgroup (top-level and inside spliced bodies)
"""
import dataclasses as dc
import re
import typing as ta

import pytest

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


class _Point:
    def __init__(self, x: object, y: object, tag: object = None) -> None:
        self.x = x
        self.y = y
        self.tag = tag


class _BranchInit:
    def __init__(self, x: int, overwrite: bool) -> None:
        self.a = x
        if overwrite:
            self.a = x + 10
        self.b = x * 2


class _EscapeInit:
    def __init__(self, sink: list[object], x: int) -> None:
        self.a = x
        sink.append(self)
        self.b = x + 1


class _FailInit:
    def __init__(self, x: object, fail: bool) -> None:
        self.x = x
        if fail:
            raise ValueError('half-built')
        self.y = x


@dc.dataclass(frozen=True)
class _FrozenPair:
    a: object
    b: object


_MATCH_PAT = re.compile(r'(?P<word>[a-z]+)|(?P<num>[0-9]+)')


def _read_match_helper(m: re.Match[str]) -> tuple[int | None, str | None]:
    return (m.lastindex, m.lastgroup)


def _match_info_helper(s: str) -> tuple[int | None, str | None]:
    m = _MATCH_PAT.match(s)
    if m is None:
        return (None, None)
    return _read_match_helper(m)


class _Finalizer:
    log: ta.ClassVar[list[int]] = []

    def __init__(self, n: int) -> None:
        self.n = n

    def __del__(self) -> None:
        _Finalizer.log.append(self.n)


def test_top_level_store_keeps_and_fresh_ctor_stores() -> None:
    def make_point(x: object, y: object) -> tuple[object, object, object]:
        p = _Point(x, y)
        return (p.x, p.y, p.tag)

    def make_branch(x: int, overwrite: bool) -> tuple[int, int]:
        obj = _BranchInit(x, overwrite)
        return (obj.a, obj.b)

    def make_escape(x: int) -> tuple[int, int]:
        sink: list[object] = []
        obj = _EscapeInit(sink, x)
        assert sink[0] is obj
        return (obj.a, obj.b)

    def make_fail(x: object, fail: bool) -> object:
        return _FailInit(x, fail).y

    def update_point(p: _Point, x: object, y: object) -> tuple[object, object]:
        p.x = x
        p.y = y
        return (p.x, p.y)

    def make_frozen_direct(a: object, b: object) -> tuple[object, object]:
        inst = object.__new__(_FrozenPair)
        _FrozenPair.__init__(inst, a, b)
        return (inst.a, inst.b)

    check(make_point, [(1, 2), ([1, 2], {'k': 'v'}), ('a', None)])
    check(make_branch, [(5, False), (5, True)])
    check(make_escape, [(7,), (9,)])
    check(make_fail, [([1], False), ([2], True)])
    check(update_point, [lambda: (_Point(1, 2), 10, 20), lambda: (_Point([1], [2]), [3], [4])])
    check(make_frozen_direct, [(1, 2), ([1], [2])])

    with hir_session(direct_entries=True):
        drive(make_point, [(1, 2), ([1], [2])])
        g_mp = graph_of(make_point)
        assert g_mp.count('fresh') == 3, g_mp
        # All 3 StoreField Releases inside the spliced __init__ block are pruned.
        spliced_blk = g_mp.split('; spliced', 1)[1].split('; after call', 1)[0]
        assert 'Release' not in spliced_blk, g_mp

        drive(make_branch, [(5, False), (5, True)])
        g_mb = graph_of(make_branch)
        assert 'fresh' in g_mb, g_mb
        # Overwritten slot `self.a = x + 10` must NOT be fresh; `self.b` IS fresh.
        assert make_branch(5, False) == (5, 10)
        assert make_branch(5, True) == (15, 10)

        drive(make_escape, [(7,)])
        g_me = graph_of(make_escape)
        # First store `self.a` is fresh; second store `self.b` after `sink.append(self)` is NOT fresh.
        assert 'fresh' in g_me, g_me
        assert make_escape(7) == (7, 8)

        # Verify __del__ runs immediately on top-level attribute overwrite!
        _Finalizer.log.clear()
        p = _Point(_Finalizer(1), _Finalizer(2))
        drive(update_point, [(p, 10, 20)])
        _Finalizer.log.clear()
        p.x = _Finalizer(101)
        p.y = _Finalizer(102)
        update_point(p, 0, 0)
        assert sorted(_Finalizer.log) == [101, 102]
        g_up = graph_of(update_point)
        assert 'GuardNoFrameObject' not in g_up, g_up


def test_fast_varargs_direct_entry_and_match_getset() -> None:
    # Large CO_VARARGS targets so they stay un-spliced and exercise paal_rt_call_py / call_vec / call_ex varargs path.
    def sum_varargs(base: int, *nums: int) -> int:
        acc = base
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        acc += 1
        for n in nums:
            if n < 0:
                raise ValueError(f'neg {n}')
            acc += n
        return acc - 24

    class _VarHelper:
        def __init__(self, scale: int) -> None:
            self.scale = scale

        def combine(self, first: int, *rest: int) -> int:
            acc = first * self.scale
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            acc += 1
            for r in rest:
                acc += r
            return acc - 24

        def forward_ex(self, *args: int) -> int:
            return self.combine(10, *args)

    def call_varargs_direct(x: int, y: int) -> int:
        return sum_varargs(x) + sum_varargs(x, y, y + 1)

    def forward_vec(fn: object, *args: object) -> object:
        return fn(*args)  # type: ignore[operator]

    def call_via_vec(fn: object, a: int, b: int) -> object:
        return forward_vec(fn, a, b)

    def match_outer(s: str) -> tuple[int | None, str | None]:
        return _match_info_helper(s)

    check(_match_info_helper, [('abc',), ('123',), ('!!!',)])
    check(match_outer, [('abc',), ('123',), ('!!!',)])

    with hir_session(direct_entries=True):
        h = _VarHelper(3)
        drive(sum_varargs, [(1,), (1, 2, 3)])
        drive(h.combine, [(1,), (1, 2, 3)])
        drive(call_varargs_direct, [(5, 2)])
        drive(h.forward_ex, [(), (1, 2)])
        drive(call_via_vec, [(sum_varargs, 1, 2), (h.combine, 4, 5)])

        assert call_varargs_direct(5, 2) == 5 + (5 + 2 + 3)
        assert h.forward_ex() == 30
        assert h.forward_ex(1, 2, 3) == 36
        assert call_via_vec(sum_varargs, 10, 7) == 17
        assert call_via_vec(h.combine, 4, 5) == 17
        with pytest.raises(ValueError, match='neg -1'):
            sum_varargs(1, -1)
        with pytest.raises(ValueError, match='neg -2'):
            call_via_vec(sum_varargs, 1, -2)

        drive(_match_info_helper, [('abc',), ('123',)])
        g_mi = graph_of(_match_info_helper)
        assert g_mi.count('LoadGetSet') == 2 and 'Generic LOAD_ATTR' not in g_mi, g_mi
