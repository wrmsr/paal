import abc
import bisect
import collections.abc
import concurrent.futures as cf
import dataclasses as dc
import functools
import gc
import math
import re
import sys
import textwrap
import typing as ta

import pytest

from ... import api
from ...testing import wait_jit_idle
from ...utils import dataclasses as pdc
from .. import testing
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


class _DtorObj:
    log: ta.ClassVar[list[int]] = []

    def __init__(self, tag: int) -> None:
        super().__init__()
        self.tag = tag

    def __del__(self) -> None:
        _DtorObj.log.append(self.tag)


class _CallableExact:
    def __init__(self, base: int) -> None:
        super().__init__()
        self.base = base

    def __call__(self, x: int, y: int = 10) -> int:
        return self.base + x * 3 + y


class _CallableKwOnly:
    def __init__(self, scale: int) -> None:
        super().__init__()
        self.scale = scale

    def __call__(self, x: int, *, bias: int = 5) -> int:
        return x * self.scale + bias


class _CallableVarArgs:
    def __init__(self, prefix: int) -> None:
        super().__init__()
        self.prefix = prefix

    def __call__(self, first: int, *rest: int) -> int:
        total = self.prefix + first
        for v in rest:
            total += v
        return total


class _CallableGen:
    def __init__(self, start: int) -> None:
        super().__init__()
        self.start = start

    def __call__(self, n: int):
        for i in range(n):
            yield self.start + i


class _CallableRaises:
    def __call__(self, x: int) -> int:
        if x < 0:
            raise ValueError(f'neg:{x}')
        return x + 1


class _CallableCachedAttr:
    def __init__(self, v: int) -> None:
        super().__init__()
        self.v = v

    @functools.cached_property
    def computed(self) -> int:
        return self.v * 7


def test_virtual_seq_iter_tuple_and_list(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 4)

    def sum_tuple(xs: tuple[int, ...]) -> int:
        total = 0
        for x in xs:
            total += x
        return total

    def sum_list(xs: list[int]) -> int:
        total = 0
        for x in xs:
            total += x
        return total

    def nested_virtual_and_gen(xs: list[int], ys: tuple[int, ...]) -> int:
        def gen(n: int):
            yield n
            yield n + 1

        total = 0
        for x in xs:
            for y in ys:
                total += x * y
            for g in gen(x):
                total += g
        return total

    def early_break_and_return(xs: list[int], stop: int) -> int:
        total = 0
        for x in xs:
            if x == stop:
                break
            if x < 0:
                return -total
            total += x
        return total

    def mutate_list_during_iter(xs: list[int]) -> int:
        total = 0
        for x in xs:
            total += x
            if x == 2:
                xs.append(99)
            elif x == 10:
                xs.clear()
        return total

    def try_outside_and_inside(xs: list[int], boom: int) -> int:
        total = 0
        try:
            for x in xs:
                if x == boom:
                    raise ValueError('boom')
                total += x
        except ValueError:
            total += 1000
        for x in xs:
            try:
                if x == boom:
                    raise KeyError('inner')
                total += x
            except KeyError:
                total += 100
        return total

    def deopt_mid_loop(xs: tuple[object, ...]) -> int:
        total = 0
        for x in xs:
            # First elements are ints, later a float triggers UnboxInt deopt mid-loop with VirtualSeqIter live!
            total = total + x  # type: ignore[operator]
        return total

    def cold_attr_and_frame_deopt(xs: tuple[_CallableCachedAttr, ...]) -> int:
        total = 0
        for item in xs:
            total += item.computed
        return total

    def const_tuple_iter(n: int) -> int:
        total = 0
        for x in (1, 2, 3, 4):
            total += x + n
        return total

    check(sum_tuple, [((1, 2, 3),), ((),), ((42,),)], [((10, 20),)])
    check(sum_list, [([1, 2, 3],), ([],), ([7],)], [([10, 20, 30],)])
    check(nested_virtual_and_gen, [([1, 2], (3, 4)), ([], (1,))], [([5], ())])
    check(early_break_and_return, [([1, 2, 3, 4], 3), ([1, -1, 5], 9)], [([2, 4], 99)])
    check(
        mutate_list_during_iter,
        [lambda: ([1, 2, 3],), lambda: ([1, 10, 5],)],
        [lambda: ([],)],
    )
    check(try_outside_and_inside, [([1, 2, 3], 9), ([1, 2, 3], 2)], [([], 0)])
    check(deopt_mid_loop, [((1, 2, 3, 4),)], [((1, 2, 3.5, 4),)])
    check(
        cold_attr_and_frame_deopt,
        [lambda: ((_CallableCachedAttr(2), _CallableCachedAttr(5)),)],
        [lambda: ((_CallableCachedAttr(3),),)],
    )
    check(const_tuple_iter, [(0,), (5,)], [(-2,)])

    with hir_session():
        drive(sum_tuple, [((1, 2, 3),)])
        gt = graph_of(sum_tuple)
        assert 'VirtualSeqIter tuple' in gt, gt
        assert 'GetIter tuple' not in gt, gt

        drive(sum_list, [([1, 2, 3],)])
        gl = graph_of(sum_list)
        assert 'VirtualSeqIter list' in gl, gl
        assert 'GetIter list' not in gl, gl

        drive(const_tuple_iter, [(1,)])
        gc = graph_of(const_tuple_iter)
        assert 'VirtualSeqIter tuple' in gc, gc
        assert 'GetIter' not in gc, gc
        # Loop exit block (`b3` / `bb52`) has ZERO Release/Close for the immortal constant tuple iterator!
        exit_blk = gc.split('return &')[0].rsplit('\n', 3)[-2]
        assert 'Release' not in exit_blk and 'Close' not in exit_blk, gc

        # Deopt mid-loop via sys._getframe inside a __del__ finalizer triggered by Release inside a virtual loop!
        class _PeekFrameOnDel:
            def __init__(self, tag: int) -> None:
                super().__init__()
                self.tag = tag

            def __del__(self) -> None:
                _ = sys._getframe(1)

        def iter_with_dtor_deopt(xs: list[int]) -> int:
            total = 0
            for x in xs:
                obj = _PeekFrameOnDel(x)
                total += obj.tag
            return total

        drive(iter_with_dtor_deopt, [([1, 2, 3, 4],)])
        assert iter_with_dtor_deopt([10, 20, 30, 40]) == 100


def test_virtual_seq_iter_multithreaded_list() -> None:
    def sum_shared(xs: list[int]) -> int:
        total = 0
        for x in xs:
            total += x
        return total

    shared = list(range(1, 201))
    expected = sum(shared)
    with hir_session():
        drive(sum_shared, [([1, 2, 3],)])
        g = graph_of(sum_shared)
        assert 'VirtualSeqIter list' in g, g
        # Worker threads iterate a list owned by the main thread (forces ll_list_viter_next cold locked path).
        with cf.ThreadPoolExecutor(max_workers=4) as pool:
            futs = [pool.submit(sum_shared, shared) for _ in range(32)]
            results = [f.result() for f in futs]
        assert results == [expected] * 32


def _top_make_pair(a: int, b: int) -> tuple[int, int]:
    return (a + 1, b + 2)


def test_escape_analysis_build_tuple(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 4)

    def make_pair(a: int, b: int) -> tuple[int, int]:
        return (a + 1, b + 2)

    def unpack_inlined(a: int, b: int) -> int:
        x, y = make_pair(a, b)
        return x * 10 + y

    def unpack_top_inlined(a: int, b: int) -> int:
        x, y = _top_make_pair(a, b)
        return x * 10 + y

    def tuple_inspect_non_escaping(a: int, b: int) -> int:
        x = (a + 1, b + 2, a + b)[0]
        y = (a + 1, b + 2, a + b)[-1]
        n = len((a + 1, b + 2))
        ok = 1 if (a + 1, b + 2) else 0  # noqa: F634
        not_none = 0 if (a + 1, b + 2) is None else 1
        return x + y + n + ok + not_none

    def tuple_with_dtor_partial_extract(tag: int) -> int:
        # Both items are freshly allocated owned objects; only item 0 is extracted -> item 1 must still finalize!
        return (_DtorObj(tag), _DtorObj(tag + 100))[0].tag

    def escaping_tuples(a: int, b: int, c: int, d: int):
        return ((), (a,), (a, b), (a, b, c), (a, b, c, d))

    check(unpack_inlined, [(3, 4), (0, -1)], [(10, 20), (1.5, 2)])
    check(unpack_top_inlined, [(3, 4), (0, -1)], [(10, 20), (1.5, 2)])
    check(tuple_inspect_non_escaping, [(3, 4), (0, 0)], [(-5, 7)])
    check(escaping_tuples, [(1, 2, 3, 4), ('a', 'b', 'c', 'd')])

    _DtorObj.log.clear()
    with hir_session():
        drive(unpack_inlined, [(3, 4)])
        gu = graph_of(unpack_inlined)
        assert 'BuildTuple' not in gu, gu
        assert unpack_inlined(7, 8) == 90

        drive(unpack_top_inlined, [(3, 4)])
        gt = graph_of(unpack_top_inlined)
        assert 'BuildTuple' not in gt and 'VirtualTuple' not in gt, gt
        assert unpack_top_inlined(7, 8) == 90

        drive(tuple_inspect_non_escaping, [(3, 4)])
        gi = graph_of(tuple_inspect_non_escaping)
        assert 'BuildTuple' not in gi, gi
        assert tuple_inspect_non_escaping(5, 6) == 21

        _DtorObj.log.clear()
        drive(tuple_with_dtor_partial_extract, [(1,)])
        gd = graph_of(tuple_with_dtor_partial_extract)
        assert 'BuildTuple' not in gd, gd
        _DtorObj.log.clear()
        assert tuple_with_dtor_partial_extract(7) == 7
        assert sorted(_DtorObj.log) == [7, 107]


def test_callable_instance_direct_dispatch(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 4)

    def call_exact(fn: object, a: int) -> int:
        return fn(a) + fn(a, 2)  # type: ignore[operator]

    def call_kw(fn: object, a: int, b: int) -> int:
        return fn(a) + fn(a, bias=b)  # type: ignore[operator]

    def call_ex_and_vec(fn: object, a: int, b: int, rest: tuple[int, ...]) -> int:
        def fwd(f: object, *args: int) -> int:
            return f(*args)  # type: ignore[operator]

        return fwd(fn, a, b) + fn(*rest)  # type: ignore[operator]

    def call_gen_inst(fn: object, n: int) -> int:
        total = 0
        for x in fn(n):  # type: ignore[operator]
            total += x
        return total

    def call_raises_inst(fn: object, x: int) -> int:
        try:
            return fn(x)  # type: ignore[operator]
        except ValueError as e:
            return len(str(e))

    ce = _CallableExact(100)
    ck = _CallableKwOnly(4)
    cv = _CallableVarArgs(10)
    cg = _CallableGen(5)
    cr = _CallableRaises()

    check(call_exact, [(ce, 3), (ce, 0)], [(ce, -2)])
    check(call_kw, [(ck, 3, 7), (ck, 5, 0)], [(ck, -1, 2)])
    check(call_ex_and_vec, [(cv, 1, 2, (3, 4, 5)), (cv, 5, 6, (7,))], [(ce, 2, 3, (4,))])
    check(call_gen_inst, [(cg, 4), (cg, 0)], [(cg, 3)])
    check(call_raises_inst, [(cr, 5), (cr, -3)], [(cr, 0), (cr, -10)])

    # Dynamic mutation of Cls.__call__ must immediately take effect (never stale).
    class _MutCallable:
        def __call__(self, x: int) -> int:
            return x + 1

    def run_mut(fn: object, x: int) -> int:
        return fn(x)  # type: ignore[operator]

    with hir_session(direct_entries=True):
        inst = _MutCallable()
        drive(run_mut, [(inst, 5)])
        assert run_mut(inst, 5) == 6
        _MutCallable.__call__ = lambda self, x: x * 10  # type: ignore[method-assign]
        assert run_mut(inst, 5) == 50
        _MutCallable.__call__ = abs  # type: ignore[assignment,method-assign]
        assert run_mut(inst, -7) == 7

    # StoreDictItem alongside MEETS ops (StrEqual / BoxInt) after switching StoreDictItem to SCRATCH.
    def store_dict_with_meets(d: dict[str, int], k: str, v: int) -> int:
        d[k] = v + 1
        if k == 'hello':
            return d[k] + 10
        return d[k]

    check(
        store_dict_with_meets,
        [lambda: ({}, 'hello', 5), lambda: ({'a': 1}, 'a', 9)],
        [lambda: ({}, 'world', 3)],
    )


def test_virtual_enum_iter(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 4)

    def join_poly(seq: ta.Sequence[str]) -> list[str]:
        out: list[str] = []
        for i, c in enumerate(seq):
            if i:
                out.append(',')
            out.append(c)
        return out

    def sum_enum_list(xs: list[int]) -> int:
        total = 0
        for i, x in enumerate(xs):
            total += i * 10 + x
        return total

    def sum_enum_tuple(xs: tuple[int, ...]) -> int:
        total = 0
        for i, x in enumerate(xs):
            total += i * 10 + x
        return total

    def nested_enum(xs: list[int], ys: tuple[int, ...]) -> int:
        total = 0
        for i, x in enumerate(xs):
            for j, y in enumerate(ys):
                total += (i + 1) * x + (j + 1) * y
        return total

    def enum_break_and_return(xs: list[int], stop: int) -> int:
        total = 0
        for i, x in enumerate(xs):
            if x == stop:
                break
            if x < 0:
                return -(total + i)
            total += i + x
        return total

    def enum_mutate_list(xs: list[int]) -> list[tuple[int, int]]:
        out: list[tuple[int, int]] = []
        for i, x in enumerate(xs):
            out.append((i, x))
            if i == 1:
                xs.append(99)
            elif x == 10:
                xs.clear()
        return out

    def enum_deopt_mid_loop(xs: tuple[object, ...]) -> float:
        total: float = 0
        for i, x in enumerate(xs):
            total = total + i + x  # type: ignore[operator]
        return total

    def enum_owned_arg(xs: tuple[int, ...]) -> int:
        total = 0
        for i, x in enumerate(list(xs)):
            total += i + x
        return total

    def enum_fallback_gen(xs: ta.Iterable[int]) -> int:
        total = 0
        for i, x in enumerate(xs):
            total += i + x
        return total

    class _Box:
        v: int = 0

    def enum_store_attr(xs: list[int]) -> int:
        box = _Box()
        total = 0
        for i, box.v in enumerate(xs):
            total += i * box.v
        return total + box.v

    def _spliced_step(i: int, x: int) -> int:
        if x < 0:
            raise ValueError('neg')
        return i * 3 + x

    def enum_with_spliced_callee(xs: list[int]) -> int:
        total = 0
        for i, x in enumerate(xs):
            total += _spliced_step(i, x)
        return total

    def seq_with_spliced_callee(xs: tuple[int, ...]) -> int:
        total = 0
        for x in xs:
            total += _spliced_step(1, x)
        return total

    check(join_poly, [(['a', 'b', 'c'],), (('x', 'y'),), ([],), ((),)], [(['z'],), (('p', 'q', 'r'),)])
    check(sum_enum_list, [([3, 4, 5],), ([],)], [([7, 8],)])
    check(sum_enum_tuple, [((3, 4, 5),), ((),)], [((7, 8),)])
    check(nested_enum, [([1, 2], (3, 4)), ([], (1,))], [([5], ())])
    check(enum_break_and_return, [([1, 2, 3, 4], 3), ([1, -2, 5], 9)], [([2, 4], 99)])
    check(enum_mutate_list, [lambda: ([1, 2, 3],), lambda: ([1, 10, 5],)], [lambda: ([],)])
    check(enum_deopt_mid_loop, [((1, 2, 3, 4),)], [((1, 2, 3.5, 4),)])
    check(enum_owned_arg, [((2, 4, 6),), ((),)], [((9,),)])
    check(enum_fallback_gen, [([1, 2, 3],)], [(range(4),), lambda: ((x * 2 for x in range(4)),)])
    check(enum_store_attr, [([2, 3, 5],), ([],)], [([7, 11],)])
    check(enum_with_spliced_callee, [([2, 3, 5],), ([],)], [([2, -1, 5],), ([2, 3.5],)])
    check(seq_with_spliced_callee, [((2, 3, 5),), ((),)], [((2, -1, 5),), ((2, 3.5),)])

    with hir_session():
        drive(join_poly, [(['a', 'b'],), (('c', 'd'),)])
        gp = graph_of(join_poly)
        assert 'VirtualEnumIter list|tuple' in gp, gp
        assert 'GuardListOrTuple' in gp, gp
        assert 'EnumIdx' in gp, gp
        assert 'Call 1' not in gp, gp
        assert 'Truth int' not in gp, gp
        assert 'IntCompare ne' in gp, gp
        assert join_poly(['a', 'b', 'c']) == ['a', ',', 'b', ',', 'c']
        assert join_poly(('x', 'y')) == ['x', ',', 'y']
        assert join_poly('abc') == ['a', ',', 'b', ',', 'c']  # non-list/tuple str falls back cleanly!

        drive(sum_enum_list, [([1, 2, 3],)])
        gl = graph_of(sum_enum_list)
        assert 'VirtualEnumIter' in gl and 'EnumIdx' in gl, gl
        assert 'Call 1' not in gl, gl

        drive(enum_with_spliced_callee, [([1, 2, 3],)])
        gs = graph_of(enum_with_spliced_callee)
        assert 'VirtualEnumIter' in gs and 'Call 1' not in gs, gs

        drive(seq_with_spliced_callee, [((1, 2, 3),)])
        gq = graph_of(seq_with_spliced_callee)
        assert 'VirtualSeqIter tuple' in gq and 'GetIter' not in gq, gq


def test_special_generic_alias_isinstance_and_issubclass(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 4)

    class _CustomMapping(collections.abc.Mapping):
        def __init__(self, d: dict[str, int]) -> None:
            super().__init__()
            self._d = d

        def __getitem__(self, k: str) -> int:
            return self._d[k]

        def __iter__(self):
            return iter(self._d)

        def __len__(self) -> int:
            return len(self._d)

    class _FakeClass:
        @property  # type: ignore[misc]
        def __class__(self) -> type:
            return dict

    def classify(x: object) -> int:
        if isinstance(x, ta.Mapping):
            return 1
        if isinstance(x, ta.Sequence):
            return 2
        if isinstance(x, ta.Set):  # noqa: UP006
            return 3
        return 0

    def classify_tuple(x: object) -> bool:
        return isinstance(x, (ta.Mapping, ta.Sequence))

    def classify_list_alias(x: object) -> bool:
        return isinstance(x, ta.List)  # noqa: UP006

    def check_sub(cls: object) -> tuple[bool, bool, bool]:
        return (
            issubclass(cls, ta.Mapping),  # type: ignore[arg-type]
            issubclass(cls, ta.Sequence),  # type: ignore[arg-type]
            issubclass(cls, ta.List),  # type: ignore[arg-type]  # noqa: UP006
        )

    def inlined_helper(x: object) -> bool:
        return isinstance(x, ta.Mapping)

    def call_inlined(x: object) -> int:
        return 10 if inlined_helper(x) else 20

    cm = _CustomMapping({'a': 1})
    fc = _FakeClass()
    samples = [({'a': 1},), ([1, 2],), ((1,),), ('hi',), ({1},), (42,), (cm,), (fc,)]
    check(classify, samples, [(frozenset([1]),), (None,)])
    check(classify_tuple, samples, [(42,), (None,)])
    check(classify_list_alias, [([1],), ((1,),), ({},), (fc,)])
    check(check_sub, [(dict,), (list,), (tuple,), (str,), (int,), (_CustomMapping,)])
    check(call_inlined, [({'a': 1},), ([1],), (cm,), (fc,)])

    # Parameterized typing.List[int] must still raise TypeError on isinstance/issubclass.
    def bad_isinstance(x: object) -> bool:
        return isinstance(x, ta.List[int])  # type: ignore[misc]  # noqa: UP006

    with hir_session():
        drive(classify, [({'a': 1},), ([1, 2],), (42,)])
        from ... import _rt
        sga = getattr(ta, '_SpecialGenericAlias')
        assert _rt.sga_setup(sga, _rt.type_version(sga)) is True
        assert classify({'k': 1}) == 1
        assert classify([1, 2]) == 2
        assert classify(fc) == 0  # _SpecialGenericAlias checks type(obj), NOT obj.__class__!

        class _VirtualSeq:
            pass

        assert classify(_VirtualSeq()) == 0
        collections.abc.Sequence.register(_VirtualSeq)
        assert classify(_VirtualSeq()) == 2

        with pytest.raises(TypeError):
            bad_isinstance([1, 2])


def test_abc_token_and_empty_list_extend(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 4)

    def read_token() -> object:
        return abc.get_cache_token()

    def build_with_empty_extend(xs: list[int], cond: bool) -> list[int]:
        out = [*xs, *([] if cond else [99])]
        return out

    def direct_empty_extend(xs: list[int]) -> list[int]:
        out = list(xs)
        out.extend([])
        return out

    check(read_token, [(), ()])
    check(build_with_empty_extend, [([1, 2], True), ([1, 2], False)], [([], True)])
    check(direct_empty_extend, [([1, 2],), ([],)])

    with hir_session():
        drive(read_token, [()])
        gt = graph_of(read_token)
        assert 'AbcToken' in gt, gt
        assert 'Call' not in gt, gt
        t0 = read_token()
        assert t0 == abc.get_cache_token()

        class _MyAbc(abc.ABC):
            @abc.abstractmethod
            def f(self) -> None:
                raise NotImplementedError

        class _MyReg:
            pass

        _MyAbc.register(_MyReg)
        t1 = read_token()
        assert isinstance(t0, int) and isinstance(t1, int) and t1 == abc.get_cache_token() and t1 > t0

        drive(build_with_empty_extend, [([1, 2], True)])
        ge = graph_of(build_with_empty_extend)
        assert 'Generic LIST_EXTEND' not in ge, ge
        assert build_with_empty_extend([3, 4], True) == [3, 4]
        assert build_with_empty_extend([3, 4], False) == [3, 4, 99]


def test_call_map_ctor_and_isinstance_caches(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 4)

    class _Mapper:
        def __init__(self, scale: int) -> None:
            super().__init__()
            self.scale = scale

        def apply(self, bias: int, x: int) -> int:
            if x < 0:
                raise ValueError(f'neg:{x}')
            return x * self.scale + bias

        def __call__(self, x: int) -> int:
            return x * self.scale + 1

    def plain_double(x: int) -> int:
        return x * 2

    def map_list_partial(m: _Mapper, bias: int, xs: ta.Sequence[int], ctor: ta.Callable) -> ta.Any:
        return ctor(map(functools.partial(m.apply, bias), xs))

    def map_plain(xs: ta.Sequence[int]) -> list[int]:
        return list(map(plain_double, xs))

    def map_callable_inst(m: _Mapper, xs: ta.Sequence[int]) -> tuple[int, ...]:
        return tuple(map(m, xs))

    def map_mutating_list(xs: list[int]) -> list[int]:
        def step(x: int) -> int:
            if x == 2:
                xs.append(99)
            elif x == 10:
                xs.clear()
            return x + 1

        return list(map(step, xs))

    m = _Mapper(3)
    check(
        map_list_partial,
        [(m, 5, [1, 2, 3], list), (m, 5, (4, 5), tuple), (m, 5, [], list), (m, 5, (), tuple)],
        [(m, 5, [1, -2, 3], list), (m, 5, [1, 2, 3], set), (m, 5, range(3), list)],
    )
    check(map_plain, [([1, 2, 3],), ((4, 5),), ([],)], [(range(4),)])
    check(map_callable_inst, [(m, [1, 2, 3]), (m, (4, 5)), (m, [])], [(m, range(3))])
    check(map_mutating_list, [lambda: ([1, 2, 3],), lambda: ([1, 10, 5],)], [lambda: ([],)])

    # Multi-type exact tuple & ABC/SGA inline site caches (and dynamic invalidation!).
    scalars = (str, int, float, bool, type(None))

    def scalar_or_container(x: object) -> int:
        if isinstance(x, scalars):
            return 1
        if isinstance(x, ta.Mapping):
            return 2
        if isinstance(x, ta.Sequence):
            return 3
        return 0

    class _SubInt(int):
        pass

    check(
        scalar_or_container,
        [('a',), (1,), (1.5,), (True,), (None,), ({'k': 1},), ([1],), ((1,),), ({1},)],
        [(_SubInt(7),), (object(),)],
    )

    with hir_session(direct_entries=True):
        drive(plain_double, [(1,), (2,)])
        drive(map_plain, [([1, 2, 3],)])
        gm = graph_of(map_plain)
        assert 'CallMapCtor' in gm, gm
        assert map_plain([10, 20, 30]) == [20, 40, 60]
        assert map_plain((7, 8)) == [14, 16]

        drive(m.apply, [(1, 2), (2, 3)])
        drive(map_list_partial, [(m, 5, [1, 2], list), (m, 5, (3, 4), tuple)])
        gp = graph_of(map_list_partial)
        assert 'CallMapCtor' in gp, gp
        assert map_list_partial(m, 5, [1, 2, 3], list) == [8, 11, 14]
        assert map_list_partial(m, 5, (4, 5), tuple) == (17, 20)
        assert map_list_partial(m, 5, [1, 2], set) == {8, 11}
        assert map_list_partial(m, 5, range(3), list) == [5, 8, 11]

        # Mid-loop mutation of callee __code__ must immediately fall back and run the new code.
        def mut_target(x: int) -> int:
            return x + 1

        def alt_target(x: int) -> int:
            return x * 100

        def map_mut_code(xs: list[int]) -> list[int]:
            def wrapper(x: int) -> int:
                if x == 2:
                    mut_target.__code__ = alt_target.__code__
                return mut_target(x)

            return list(map(wrapper, xs))

        drive(mut_target, [(1,), (2,)])
        drive(map_mut_code, [([1, 3],)])
        assert map_mut_code([1, 2, 3, 4]) == [2, 200, 300, 400]

        drive(scalar_or_container, [('a',), (1,), ({'k': 1},), ([1],), ({1},)])
        gs = graph_of(scalar_or_container)
        assert 'IsInstance abc-cached' in gs, gs
        assert scalar_or_container('hi') == 1
        assert scalar_or_container(42) == 1
        assert scalar_or_container(_SubInt(3)) == 1
        assert scalar_or_container({'a': 1}) == 2
        assert scalar_or_container([1, 2]) == 3

        class _LateSeq:
            pass

        assert scalar_or_container(_LateSeq()) == 0
        collections.abc.Sequence.register(_LateSeq)
        assert scalar_or_container(_LateSeq()) == 3


def test_call_map_ctor_gc_get_objects_no_null_or_resize_crash() -> None:
    """`call_map_ctor` must not expose NULL-slot containers or unlocked lists to `gc.get_objects()`."""

    stashed: list[list[ta.Any]] = []
    seen_null: list[str] = []

    def cb(x: int) -> int:
        if x == 0:
            objs = gc.get_objects()
            stashed.append(objs)
            for o in objs:
                if (type(o) is list or type(o) is tuple) and len(o) == 99:
                    if '<NULL>' in repr(o):
                        seen_null.append(repr(o)[:64])
                    else:
                        # Reading element 0 used to SIGSEGV immediately when a half-built output container escaped.
                        assert o[0] is not None
        if x == -1:
            raise ValueError('boom')
        return x + 1

    def map_list(xs: ta.Sequence[int]) -> list[int]:
        return list(map(cb, xs))

    def map_tuple(xs: ta.Sequence[int]) -> tuple[int, ...]:
        return tuple(map(cb, xs))

    with hir_session(direct_entries=True):
        drive(cb, [(1,), (2,)])
        drive(map_list, [([1, 2, 3],), ((1, 2, 3),)])
        drive(map_tuple, [([1, 2, 3],), ((1, 2, 3),)])
        assert 'CallMapCtor' in graph_of(map_list)
        assert 'CallMapCtor' in graph_of(map_tuple)

        # Tuple input > 32 (heap-buffer path): must never expose NULL-element list/tuple to `gc.get_objects()`.
        assert map_list(tuple(range(99))) == [i + 1 for i in range(99)]
        assert map_tuple(tuple(range(99))) == tuple(i + 1 for i in range(99))
        # List input > 32 (dynamic growth path): must never hit CPython 3.15t's unlocked `ensure_shared_on_resize`.
        assert map_list(list(range(99))) == [i + 1 for i in range(99)]
        assert map_tuple(list(range(99))) == tuple(i + 1 for i in range(99))
        # Small inputs <= 32 (stack-buffer path) + empty inputs.
        assert map_list((0, 1, 2)) == [1, 2, 3]
        assert map_tuple([0, 1, 2]) == (1, 2, 3)
        assert map_list(()) == []
        assert map_tuple([]) == ()
        assert not seen_null

        # Mid-loop exception cleanup on both stack-buffer (<= 32) and heap-spill (> 32) paths.
        with pytest.raises(ValueError, match='boom'):
            map_list([1, 2, -1, 4])
        with pytest.raises(ValueError, match='boom'):
            map_tuple((*range(1, 50), -1, 51))
        with pytest.raises(ValueError, match='boom'):
            map_list([*range(1, 50), -1, 51])
        stashed.clear()


def test_pea_materialize_from_spliced_try_except_callee() -> None:
    """
    Regression (docs/145 BUG-9): PEA materializing a dict-backed or slotted object allocated inside a spliced callee's
    `try`/`except` block must attach the materialization site's own `DecodedInstr`, not the callee's (whose exception
    handler offset does not exist in the caller's bytecode table).
    """

    class _DictBox:
        def __init__(self, tag: int, log: list[int]) -> None:
            super().__init__()
            self.tag = tag
            self.log = log

        def __contains__(self, item: str) -> bool:
            self.log.append(self.tag)
            return item == 'k'

        def __len__(self) -> int:
            return self.tag + 1

        def __setitem__(self, k: str, v: int) -> None:
            self.log.append(self.tag + v)

    class _SlotBox:
        __slots__ = ('tag',)

        def __init__(self, tag: int) -> None:
            super().__init__()
            self.tag = tag

        def __contains__(self, item: str) -> bool:
            return item == 'k' and self.tag > 0

    def _make_dict(tag: int, log: list[int]) -> _DictBox:
        try:
            return _DictBox(tag, log)
        except ArithmeticError:
            return _DictBox(-1, log)

    def _make_slot(tag: int) -> _SlotBox:
        try:
            return _SlotBox(tag)
        except ArithmeticError:
            return _SlotBox(-1)

    def use_dict_protocols(tag: int) -> tuple[bool, bool, int, tuple[int, ...]]:
        log: list[int] = []
        a = 'k' in _make_dict(tag, log)
        b = 'z' not in _make_dict(tag, log)
        c = len(_make_dict(tag, log))
        _make_dict(tag, log)['x'] = 5
        return (a, b, c, tuple(log))

    def use_slot_protocols(tag: int) -> tuple[bool, bool]:
        return ('k' in _make_slot(tag), 'k' not in _make_slot(tag))

    with hir_session(direct_entries=True):
        drive(_make_dict, [(1, []), (2, [])])
        drive(_make_slot, [(1,), (2,)])
        drive(use_dict_protocols, [(1,), (2,), (3,)])
        drive(use_slot_protocols, [(1,), (2,), (3,)])
        assert wait_jit_idle(timeout=30.0)
        assert api.get_compile_failure(use_dict_protocols) is None
        assert api.get_compile_failure(use_slot_protocols) is None
        assert use_dict_protocols(4) == (True, True, 5, (4, 4, 9))
        assert use_slot_protocols(4) == (True, False)
        assert use_slot_protocols(0) == (False, True)


class _TestListSubclass(list):
    pass


def test_varargs_pool_list_subclass_and_tuple_rebuild() -> None:
    import re

    def make_my_list(x: int) -> _TestListSubclass:
        lst = _TestListSubclass()
        lst.append(x)
        return lst

    def unpack_and_rebuild(fn: ta.Callable[[int, int], tuple[int, int]], x: int) -> tuple[int, int]:
        a, b = fn(x, 3)
        return a, b

    def kwonly_varkw(s: int, *, a: int = 10, b: int = 20, **kw: int) -> int:
        if kw:
            return -1
        return s + a + b

    def kwonly_varargs_varkw(s: int, *args: int, a: int = 5, **kw: int) -> tuple[int, int]:
        return s + a + sum(args), len(kw)

    def varargs_escape(x: int, *args: int, **kw: int) -> tuple[tuple[int, ...], dict[str, int]]:
        return args, kw

    def call_var_targets(
            f1: ta.Callable[..., int],
            f2: ta.Callable[..., tuple[int, int]],
            f3: ta.Callable[..., tuple[tuple[int, ...], dict[str, int]]],
            x: int,
    ) -> tuple[int, tuple[int, int], tuple[tuple[int, ...], dict[str, int]]]:
        return f1(x), f2(x, x + 1), f3(x, x + 2)

    pat_match = re.compile(r'[a-z]+').match

    def call_c_vec(m: ta.Callable[[str, int], ta.Any], s: str, pos: int) -> int:
        hit = m(s, pos)
        return hit.end() if hit is not None else -1

    check(make_my_list, [(1,), (2,)], [(3,)])
    check(unpack_and_rebuild, [(divmod, 14), (divmod, 29)], [(divmod, 47)])
    check(
        call_var_targets,
        [(kwonly_varkw, kwonly_varargs_varkw, varargs_escape, 3)],
        [(kwonly_varkw, kwonly_varargs_varkw, varargs_escape, 7)],
    )
    check(call_c_vec, [(pat_match, 'abc123', 0), (pat_match, '123abc', 3)], [(pat_match, 'xyz', 0)])

    with hir_session(direct_entries=True):
        drive(make_my_list, [(1,), (2,)])
        gl = graph_of(make_my_list)
        assert 'AllocInstance _TestListSubclass' in gl, gl
        res_l = make_my_list(42)
        assert type(res_l) is _TestListSubclass and res_l == [42]

        drive(unpack_and_rebuild, [(divmod, 10), (divmod, 20)])
        gu = graph_of(unpack_and_rebuild)
        assert 'BuildTuple' not in gu, gu
        assert unpack_and_rebuild(divmod, 17) == (5, 2)

        drive(kwonly_varkw, [(1,), (2,)])
        drive(kwonly_varargs_varkw, [(1, 2), (3, 4)])
        drive(varargs_escape, [(1, 2), (3, 4)])
        drive(call_var_targets, [(kwonly_varkw, kwonly_varargs_varkw, varargs_escape, 5)])
        r1, r2, (ea, ek) = call_var_targets(kwonly_varkw, kwonly_varargs_varkw, varargs_escape, 5)
        assert r1 == 35 and r2 == (16, 0) and ea == (7,) and ek == {}
        # Mutating an escaped kwdict must not corrupt subsequent pooled empty dicts!
        ek['poison'] = 99
        r1b, r2b, (eab, ekb) = call_var_targets(kwonly_varkw, kwonly_varargs_varkw, varargs_escape, 6)
        assert r1b == 36 and r2b == (18, 0) and eab == (8,) and ekb == {} and ek == {'poison': 99}

        # Mutating _TestListSubclass.__init__ must invalidate AllocInstance immediately.
        def custom_init(self: _TestListSubclass) -> None:
            list.__init__(self, [999])

        _TestListSubclass.__init__ = custom_init  # type: ignore[assignment]
        try:
            res_l2 = make_my_list(7)
            assert type(res_l2) is _TestListSubclass and res_l2 == [999, 7]
        finally:
            del _TestListSubclass.__init__


def test_virtual_range_and_reversed_iters(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 4)

    def range_1_2_3(a: int, b: int, step: int) -> tuple[int, int, int, int]:
        s1 = 0
        for i in range(b):
            s1 += i
        s2 = 0
        for i in range(a, b):
            s2 += i * 2
        s3 = 0
        for i in range(b - 1, -1, -1):
            s3 = s3 * 3 + i
        sdyn = 0
        for i in range(a, b, step):
            sdyn += i
        return (s1, s2, s3, sdyn)

    def nested_range_and_unused(n: int, m: int) -> int:
        total = 0
        for i in range(n):
            for j in range(m - 1, -1, -2):
                total += i + j
        cnt = 0
        for _ in range(n):
            cnt += 1
        return total + cnt

    def range_deopt_and_break(xs: list[object]) -> int:
        total = 0
        for i in range(len(xs) - 1, -1, -1):
            v = xs[i]
            if v == -99:
                break
            total = total + v  # type: ignore[operator]
        return total

    def reversed_list_and_tuple(xs: ta.Sequence[int]) -> list[int]:
        out: list[int] = []
        for x in reversed(xs):
            out.append(x * 2)
        return out

    def reversed_shrink_list(xs: list[int]) -> list[int]:
        out: list[int] = []
        for x in reversed(xs):
            out.append(x)
            if x == 40:
                xs.pop()
                xs.pop()
        return out

    def reversed_deopt_mid_loop(xs: list[object]) -> int:
        total = 0
        for x in reversed(xs):
            total = total + x  # type: ignore[operator]
        return total

    check(
        range_1_2_3,
        [(1, 6, 2), (0, 5, 1), (3, 1, 1), (5, 0, -2)],
        [(0, 4, -1), (0, 4, 0), (1, 10, 3)],
    )
    check(nested_range_and_unused, [(4, 5), (0, 3), (3, 0)], [(5, 6), (2, 1)])
    check(
        range_deopt_and_break,
        [([1, 2, 3, 4],), ([10, -99, 3, 4],), ([],)],
        [([1, 2.5, 3, 4],)],
    )
    check(
        reversed_list_and_tuple,
        [([1, 2, 3],), ((10, 20, 30),), ([],), ((),)],
        [([7],), ((9,),)],
    )
    check(
        reversed_shrink_list,
        [lambda: ([10, 20, 30, 40],), lambda: ([1, 2, 3],)],
        [lambda: ([],)],
    )
    check(
        reversed_deopt_mid_loop,
        [([1, 2, 3, 4],)],
        [([1, 2.5, 3, 4],)],
    )

    with hir_session():
        drive(range_1_2_3, [(1, 6, 2), (0, 5, 1)])
        gr = graph_of(range_1_2_3)
        assert gr.count('VirtualRangeIter') == 4 and 'RangeIdx' in gr, gr
        assert 'GetIter range' not in gr, gr

        drive(nested_range_and_unused, [(4, 5), (3, 4)])
        gn = graph_of(nested_range_and_unused)
        assert gn.count('VirtualRangeIter') == 3 and 'GetIter range' not in gn, gn

        drive(reversed_list_and_tuple, [([1, 2, 3],), ((4, 5),)])
        grv = graph_of(reversed_list_and_tuple)
        assert 'VirtualSeqIter rev' in grv and 'Call ' not in grv, grv

        class _PeekFrameOnDelRange:
            def __init__(self, tag: int) -> None:
                super().__init__()
                self.tag = tag

            def __del__(self) -> None:
                _ = sys._getframe(1)

        def range_dtor_deopt(n: int) -> int:
            total = 0
            for i in range(n - 1, -1, -2):
                obj = _PeekFrameOnDelRange(i)
                total += obj.tag
            return total

        drive(range_dtor_deopt, [(6,), (5,)])
        assert range_dtor_deopt(7) == 6 + 4 + 2 + 0

        def rev_dtor_deopt(xs: list[int]) -> int:
            total = 0
            for x in reversed(xs):
                obj = _PeekFrameOnDelRange(x)
                total += obj.tag
            return total

        drive(rev_dtor_deopt, [([1, 2, 3],), ([4, 5],)])
        assert rev_dtor_deopt([10, 20, 30]) == 60


def test_virtual_tuple_iter_forward_reversed_nested_deopt_and_unwind() -> None:
    """
    Escape-analyzed `VirtualTupleIter` (`for r in (a0, a1):`, `for x in (a, b, c, d):`, `reversed((a, b))`, nested
    pairs): eliminates `BuildTuple` + `PyTupleIterObject` allocation while staying exact across mid-loop deopts,
    early return/break, caught/uncaught exceptions, and `except AttributeError:` landings.
    """

    class Pair:
        def __init__(self, x: int, y: int) -> None:
            self.x = x
            self.y = y

    class Holder:
        def __init__(self, a: Pair, b: Pair) -> None:
            self.a = a
            self.b = b

    def sum_pairs(h: Holder) -> int:
        total = 0
        for p in (h.a, h.b):
            for v in (p.x, p.y):
                total += v
        return total

    def rev_and_arity(a: int, b: int, c: int, d: int) -> int:
        acc = 0
        for x in (a,):
            acc += x
        for x in reversed((b, c)):
            acc = acc * 10 + x
        for x in (a, b, c, d):
            acc += x
        return acc

    def deopt_and_return(a: object, b: object, c: object, stop_on: object) -> int:
        total = 0
        for x in (a, b, c):
            if x == stop_on:
                return total + 100
            total = total + x  # type: ignore[operator]
        return total

    def raise_in_tuple_iter(a: list[int], b: list[int], boom: bool) -> int:
        total = 0
        for xs in (a, b):
            if boom and xs is b:
                raise RuntimeError('tuple-iter-boom')
            total += len(xs)
        return total

    def caught_and_landing_in_tuple_iter(a: object, b: object) -> int:
        total = 0
        try:
            for obj in (a, b):
                try:
                    total += obj.x  # type: ignore[attr-defined]
                except AttributeError:
                    total += 7
                if total > 50:
                    raise ValueError('too-big')
        except ValueError:
            return -total
        return total

    h1 = Holder(Pair(1, 2), Pair(3, 4))
    h2 = Holder(Pair(10, 20), Pair(30, 40))

    check(sum_pairs, [(h1,), (h2,)], [(Holder(Pair(-5, 6), Pair(7, -8)),)])
    check(rev_and_arity, [(1, 2, 3, 4), (5, 6, 7, 8)], [(0, 9, 1, 2)])
    check(
        deopt_and_return,
        [(1, 2, 3, 99), (4, 5, 6, 5)],
        [(1, 2.5, 3, 99), (1, 2, 3.5, 99)],
    )
    check(
        raise_in_tuple_iter,
        [([1, 2], [3, 4, 5], False)],
        [([1], [2, 3], True)],
    )
    check(
        caught_and_landing_in_tuple_iter,
        [(Pair(1, 2), Pair(3, 4))],
        [(Pair(1, 2), object()), (Pair(30, 1), Pair(30, 1))],
    )

    with hir_session():
        drive(sum_pairs, [(h1,), (h2,)])
        gs = graph_of(sum_pairs)
        assert gs.count('VirtualTupleIter 2') == 2, gs
        assert 'BuildTuple' not in gs and 'GetIter' not in gs, gs
        assert sum_pairs(h2) == 100

        drive(rev_and_arity, [(1, 2, 3, 4), (5, 6, 7, 8)])
        gr = graph_of(rev_and_arity)
        assert 'VirtualTupleIter 1' in gr and 'VirtualTupleIter rev 2' in gr and 'VirtualTupleIter 4' in gr, gr
        assert 'BuildTuple' not in gr, gr
        assert rev_and_arity(1, 2, 3, 4) == (((1 * 10 + 3) * 10 + 2) + 10)

        # Mid-loop deopt via `__del__` frame inspection materializes a real tuple iterator cleanly.
        class _PeekDel:
            def __init__(self, tag: int) -> None:
                self.tag = tag

            def __del__(self) -> None:
                _ = sys._getframe(1)

        def dtor_deopt(a: int, b: int, c: int) -> int:
            total = 0
            for x in (a, b, c):
                obj = _PeekDel(x)
                total += obj.tag
            return total

        drive(dtor_deopt, [(1, 2, 3), (4, 5, 6)])
        assert dtor_deopt(10, 20, 30) == 60


def test_virtual_record_and_dunder_binop_splicing() -> None:
    """
    Dunder BINARY_OP splicing (`__add__`/`__sub__`/`__mul__`/`__truediv__`) and `VirtualRecord` escape analysis:
    - Splices user-class arithmetic, scalar-replaces non-escaping `CallRecord(kind='dataclass', pure=True)` across
      `resumed` joins, `StoreLocal`/`SwapLocal`, `Dup` aliases, and stolen owned fields.
    - Preserves exact `NotImplemented` -> `__radd__` fallback, subclass `__radd__` precedence, and cold-deopt
      object identity & refcount balance.
    """

    class Vec:
        def __init__(self, x: float, y: float, z: float) -> None:
            self.x = x
            self.y = y
            self.z = z

        def must_vec(self) -> ta.Self:
            return self

        def __sub__(self, other: ta.Any) -> ta.Any:
            other.must_vec()
            return Vec(self.x - other.x, self.y - other.y, self.z - other.z)

        def __add__(self, other: ta.Any) -> ta.Any:
            other.must_vec()
            return Vec(self.x + other.x, self.y + other.y, self.z + other.z)

        def dot(self, other: ta.Any) -> float:
            other.must_vec()
            return self.x * other.x + self.y * other.y + self.z * other.z

        def scale(self, f: float) -> ta.Any:
            return Vec(f * self.x, f * self.y, f * self.z)

    def dist_and_dot(a: Vec, b: Vec, c: Vec) -> float:
        d = a - b
        v = d.dot(c)
        return math.sqrt(d.dot(d)) + v

    def chain_scale_sub(a: Vec, n: Vec) -> Vec:
        d = n.scale(a.dot(n))
        return a - d.scale(2.0)

    def deopt_identity(a: Vec, b: Vec, flag: int) -> bool:
        d = a - b
        # Guard fails on non-int `flag`, materializing `d` in local + stack simultaneously.
        k = flag + 1
        d2 = d.must_vec()
        return (d is d2) and (d.x + k > -1e9)

    # NotImplemented + subclass __radd__ precedence checks.
    class LeftNI:
        __hash__ = None  # type: ignore[assignment]

        def __init__(self, v: int) -> None:
            self.v = v

        def __eq__(self, other: object) -> bool:
            return isinstance(other, LeftNI) and self.v == other.v

        def __add__(self, other: object) -> object:
            if isinstance(other, LeftNI):
                return LeftNI(self.v + other.v)
            return NotImplemented

    class RightFallback:
        def __init__(self, v: int) -> None:
            self.v = v

        def __radd__(self, other: ta.Any) -> int:
            return other.v * 100 + self.v

    class BaseAdd:
        def __init__(self, v: int) -> None:
            self.v = v

        def __add__(self, other: ta.Any) -> int:
            return self.v + other.v

    class SubOverride(BaseAdd):
        def __radd__(self, other: BaseAdd) -> int:
            return other.v * 1000 + self.v

    def add_pair(x: object, y: object) -> object:
        return x + y  # type: ignore[operator]

    v1, v2, v3 = Vec(1.5, 2.5, 3.5), Vec(0.5, 1.0, 2.0), Vec(2.0, -1.0, 0.5)
    check(
        dist_and_dot,
        [(v1, v2, v3), (v2, v3, v1)],
        [(Vec(1, 2, 3), Vec(0.5, 1, 2.5), Vec(1, 2, 3))],
    )
    check(
        lambda a, n: (r := chain_scale_sub(a, n), (r.x, r.y, r.z))[1],
        [(v1, v2), (v2, v3)],
    )
    check(
        deopt_identity,
        [(v1, v2, 1), (v2, v3, 2)],
        [(v1, v2, 1.5)],
    )
    check(
        add_pair,
        [(LeftNI(2), LeftNI(3)), (LeftNI(4), LeftNI(5))],
        [(LeftNI(2), RightFallback(7))],
    )
    check(
        add_pair,
        [(BaseAdd(2), BaseAdd(3)), (BaseAdd(4), BaseAdd(5))],
        [(BaseAdd(2), SubOverride(7))],
    )

    with hir_session():
        drive(dist_and_dot, [(v1, v2, v3), (v2, v3, v1)])
        gd = graph_of(dist_and_dot)
        assert 'VirtualRecord' in gd and 'CallRecord' not in gd, gd
        assert 'FloatSqrt' in gd, gd
        assert abs(
            dist_and_dot(v1, v2, v3) - (math.sqrt(1.0 + 2.25 + 2.25) + (1.0 * 2.0 + 1.5 * -1.0 + 1.5 * 0.5)),
        ) < 1e-12

        drive(chain_scale_sub, [(v1, v2), (v2, v3)])
        gc_g = graph_of(chain_scale_sub)
        assert gc_g.count('VirtualRecord') == 2 and gc_g.count('CallRecord') == 1, gc_g


def test_wave4_sqrt_frozenset_str_list_contains_slices_and_bitops() -> None:
    """
    Wave 4 fast paths: `FloatSqrt` & `** p` strength reduction, `Const(frozenset)` 128-bit ASCII bitmask,
    compact 1/2/4-byte `str[i]`, `ContainsListInt` / `list` containment, `array.array` B/b/H/h/I stores,
    `ListSliceStep` / `StoreListSlice` / fused `ListReversePrefix`, mixed signed/unsigned 64-bit `&`,
    and lock-free QSBR mutable `LOAD_GLOBAL`.
    """

    import array

    def pow_and_sqrt(x: float) -> tuple[float, float, float, float, float, float, float]:
        return (
            math.sqrt(x),
            x ** 0.5,
            x ** -0.5,
            x ** -1.5,
            x ** 2.0,
            x ** -1.0,
            x ** 3.0,
        )

    check(
        pow_and_sqrt,
        [(4.0,), (9.0,), (2.25,)],
        [(0.0,), (-1.0,), (float('inf'),), (float('nan'),)],
    )

    ascii_fs = frozenset('abcXYZ09_!~')

    def check_frozenset(s: str) -> tuple[bool, bool]:
        return (s in ascii_fs, s not in ascii_fs)

    check(
        check_frozenset,
        [('a',), ('~',), ('q',)],
        [('',), ('ab',), ('é',), ('\U0001f680',), (42,)],
    )

    def str_index(s: str, i: int) -> str:
        return s[i]

    s1 = 'hello\xe9world'      # compact 1-byte Latin-1
    s2 = 'hello\u03b1world'    # compact 2-byte UCS2
    s4 = 'hello\U0001f680end'  # compact 4-byte UCS4
    check(
        str_index,
        [('abcdef', 2), (s1, 0), (s2, 1), (s4, 2)],
        [(s1, 5), (s2, 5), (s4, 5), (s4, -1), (s4, 99)],
    )

    class EqSeven:
        __hash__ = None  # type: ignore[assignment]

        def __eq__(self, other: object) -> bool:
            return other == 7

    def list_contains_int(lst: list, n: int) -> tuple[bool, bool]:
        return (n in lst, n not in lst)

    check(
        list_contains_int,
        [([0, 1, 2, 5, 7], 5), ([0, 1, 2, 5, 7], 3)],
        [([True, False], 1), ([1.0, 2.0], 1), ([EqSeven()], 7), ([1 << 80, 3], 3), (['a', None, 9], 9)],
    )

    def array_stores(val: int) -> tuple[int, int, int, int, int]:
        arr_ub = array.array('B', [0, 0])
        arr_sb = array.array('b', [0, 0])
        arr_uh = array.array('H', [0, 0])
        arr_sh = array.array('h', [0, 0])
        arr_ui = array.array('I', [0, 0])
        arr_ub[1] = val
        arr_sb[1] = val - 100
        arr_uh[1] = val * 10
        arr_sh[1] = -val * 10
        arr_ui[1] = val * 1000
        return (arr_ub[1], arr_sb[1], arr_uh[1], arr_sh[1], arr_ui[1])

    check(array_stores, [(10,), (120,)], [(300,), (-1,)])

    def flip_prefix(a: list[int], k: int) -> list[int]:
        out = a[:]
        out[:k + 1] = out[k::-1]
        return out

    def slice_step_and_store(a: list[int], s: int, e: int, step: int) -> list[int]:
        return a[s:e:step]

    def store_slice_general(a: list[int], b: list[int], k: int) -> list[int]:
        out = a[:]
        out[:k] = b
        return out

    check(
        flip_prefix,
        [([0, 1, 2, 3, 4], 3), ([5, 4, 3, 2, 1], 4), ([1, 2, 3], 0)],
        [([1, 2, 3], -1), ([1, 2, 3], 5)],
    )
    check(
        slice_step_and_store,
        [([0, 1, 2, 3, 4, 5], 5, 1, -2), ([0, 1, 2, 3, 4, 5], 0, 6, 2)],
        [([0, 1, 2, 3], 0, 4, 0)],
    )
    check(
        store_slice_general,
        [([1, 2, 3, 4], [9, 8], 2), ([1, 2, 3, 4], [7, 6, 5], 3)],
        [([1, 2, 3, 4], [9], 2), ([object(), object()], [1, 2], 2)],
    )

    with hir_session():
        drive(flip_prefix, [([0, 1, 2, 3, 4], 3), ([5, 4, 3, 2, 1], 4)])
        gf = graph_of(flip_prefix)
        assert 'ListReversePrefix' in gf, gf
        assert flip_prefix([10, 20, 30, 40], 2) == [30, 20, 10, 40]

        drive(list_contains_int, [([0, 1, 2, 5], 2), ([0, 1, 2, 5], 9)])
        gc_l = graph_of(list_contains_int)
        assert 'ContainsListInt' in gc_l, gc_l

    # Mixed signed/unsigned 64-bit bitwise AND (e.g. negative disp & MASK64).
    mask64 = (1 << 64) - 1

    def mask_signed(x: int) -> int:
        return x & mask64

    check(mask_signed, [(-8,), (-1,), (0x123456789ABCDEF0,)], [(-(1 << 70),), (1 << 70,)])

    # Mutable global counter (lock-free QSBR ll_load_global).
    ns: dict[str, ta.Any] = {'COUNTER': 0}
    exec(
        'def bump_global(n):\n'
        '    s = 0\n'
        '    for _ in range(n):\n'
        '        global COUNTER\n'
        '        COUNTER = COUNTER + 1\n'
        '        s += COUNTER\n'
        '    return s\n',
        ns,
    )
    bump_global = ns['bump_global']
    with hir_session():
        for _ in range(5):
            ns['COUNTER'] = 0
            assert bump_global(20) == 210
        ns['COUNTER'] = 100
        assert bump_global(5) == 101 + 102 + 103 + 104 + 105


def test_borrowed_ref_virtual_record_and_fresh_unshadowed_elision() -> None:
    """
    `C(x).m(y)` virtualizes `C(x)` even when `x` is a borrowed REF parameter crossing into the spliced body,
    and fresh `CallRecord`/`AllocInstance` unconditionally elide `GuardUnshadowed` even when the instance escapes.
    """

    class Box:
        def __init__(self, x: ta.Any) -> None:
            self.x = x

        def add(self, y: int) -> int:
            return self.x + y

    ns: dict[str, ta.Any] = {'Box': Box}
    exec(
        'def use_temp(x, y):\n'
        '    return Box(x).add(y)\n'
        'def use_escape(x, y):\n'
        '    b = Box(x)\n'
        '    return b, b.add(y)\n',
        ns,
    )
    use_temp = ns['use_temp']
    use_escape = ns['use_escape']

    check(use_temp, [(10, 5), (3, 7)], [(10.5, 2), ('a', 'b')])
    with hir_session():
        drive(use_temp, [(10, 5), (3, 7)])
        g_temp = graph_of(use_temp)
        assert 'VirtualRecord' in g_temp and 'CallRecord' not in g_temp, g_temp
        assert 'GuardUnshadowed' not in g_temp, g_temp
        assert use_temp(10, 5) == 15

        drive(use_escape, [(10, 5), (3, 7)])
        g_esc = graph_of(use_escape)
        assert 'GuardUnshadowed' not in g_esc, g_esc
        b, res = use_escape(10, 5)
        assert isinstance(b, Box) and b.x == 10 and res == 15


def test_virtual_alloc_and_fresh_slot_object_setattr_elide_guard_unshadowed() -> None:
    """
    - `object.__setattr__` records `StoreField.attr` so `guards.py` keeps `fresh_unshadowed` and elides
      `GuardUnshadowed` on escaping instances.
    - `__slots__` stores (`op.slot=True`) do not invalidate `fresh_unshadowed` on hybrid slotted+dict subclasses.
    - PEA folds `GuardUnshadowed` on unescaped virtual `AllocInstance` even across a clobbering call that clears
      `guards.py`'s `fresh_unshadowed`, allowing full allocation elimination when the method is spliced.
    """

    class DictBox:
        K: int = 100
        x: int
        y: int

        def __init__(self, x: int) -> None:
            object.__setattr__(self, 'x', x)

        def bump(self, v: int) -> int:
            return self.x + v

    class PlainBox:
        def __init__(self, x: int) -> None:
            self.x = x

        def bump(self, v: int) -> int:
            return self.x + v

    class SlotBase:
        __slots__ = ('a',)

    class HybridSub(SlotBase):
        def __init__(self, a: int, b: int) -> None:
            self.a = a
            self.b = b

        def total(self) -> int:
            return self.a + self.b

    ns: dict[str, ta.Any] = {'DictBox': DictBox, 'PlainBox': PlainBox, 'HybridSub': HybridSub}
    exec(
        'def use_virtual_across_append(xs, x):\n'
        '    x1 = x + 1\n'
        '    n = len(xs)\n'
        '    b = DictBox(x1)\n'
        '    xs.append(n)\n'
        '    return b.x + b.K\n'
        'def use_escaping_setattr(x, y):\n'
        '    b = PlainBox(x)\n'
        '    object.__setattr__(b, "x", x + 1)\n'
        '    return b, b.bump(y)\n'
        'def use_hybrid_escaping(a, b):\n'
        '    h = HybridSub(a, b)\n'
        '    h.a = a + 1\n'
        '    return h, h.total()\n',
        ns,
    )
    use_virtual_across_append = ns['use_virtual_across_append']
    use_escaping_setattr = ns['use_escaping_setattr']
    use_hybrid_escaping = ns['use_hybrid_escaping']

    check(use_virtual_across_append, [lambda: ([], 10), lambda: ([1], 3)], [lambda: ([], 10.5)])

    with hir_session():
        drive(DictBox.__init__, [(DictBox(1), 2)])
        drive(DictBox.bump, [(DictBox(1), 2)])
        drive(PlainBox.bump, [(PlainBox(1), 2)])
        drive(HybridSub.total, [(HybridSub(1, 2),)])

        drive(use_virtual_across_append, [([], 10), ([1], 3)])
        g_virt = graph_of(use_virtual_across_append)
        assert 'GuardUnshadowed' not in g_virt, g_virt
        assert 'AllocInstance' not in g_virt, g_virt
        xs_check: list[int] = [9]
        assert use_virtual_across_append(xs_check, 10) == 111 and xs_check == [9, 1]

        drive(use_escaping_setattr, [(10, 5), (3, 7)])
        g_esc = graph_of(use_escaping_setattr)
        assert 'GuardUnshadowed' not in g_esc, g_esc
        obj, val = use_escaping_setattr(10, 5)
        assert isinstance(obj, PlainBox) and obj.x == 11 and val == 16

        drive(use_hybrid_escaping, [(4, 6), (1, 9)])
        g_hyb = graph_of(use_hybrid_escaping)
        assert 'GuardUnshadowed' not in g_hyb, g_hyb
        hobj, hval = use_hybrid_escaping(4, 6)
        assert isinstance(hobj, HybridSub) and hobj.a == 5 and hobj.b == 6 and hval == 11


def test_wave2_virtual_list_slice_and_loop_field_caching(monkeypatch) -> None:
    """
    Wave 2:
    - Zero-copy `VirtualSeqIter slice list` over `for x in xs[a:b]:` (including cold deopt materializing the exact
      pre-mutation slice, negative/empty/clamped bounds, and zero refcount leaks).
    - Non-clobbering loop guard/field/global/tuple-item hoisting + self-store elimination + write-through
      loop-carried scalar field register caching (`Point.maximize` pattern).
    """

    monkeypatch.setattr(testing, 'REFS_CALLS', 4)

    class Pt:
        def __init__(self, x: float, y: float) -> None:
            self.x = x
            self.y = y

        def maximize(self, other: Pt) -> Pt:
            self.x = self.x if self.x > other.x else other.x
            self.y = self.y if self.y > other.y else other.y
            return self

    class _WeirdPt:
        def __init__(self, xs: list[object]) -> None:
            self._xs = xs

        @property
        def x(self) -> float:
            # Mutate the underlying list during a cold deopt inside the sliced loop!
            self._xs.clear()
            return 999.0

        @property
        def y(self) -> float:
            return 888.0

    def slice_sum(xs: list[int], lo: int, hi: int) -> int:
        s = 0
        for x in xs[lo:hi]:
            s += x
        return s

    def slice_from_one(xs: list[int]) -> int:
        s = 0
        for x in xs[1:]:
            s += x
        return s

    def max_points(pts: list[ta.Any]) -> ta.Any:
        cur = pts[0]
        for p in pts[1:]:
            cur = cur.maximize(p)
        return cur

    ns: dict[str, ta.Any] = {'K_SCALE': 2.5, 'Pt': Pt}
    exec(
        'def hoist_fields_and_global(pt, tup, xs):\n'
        '    s = 0.0\n'
        '    for x in xs:\n'
        '        s += x * pt.x + tup[0] + K_SCALE\n'
        '    return s\n',
        ns,
    )
    hoist_fields_and_global = ns['hoist_fields_and_global']

    check(
        slice_sum,
        [([1, 2, 3, 4, 5], 1, 4), ([10, 20, 30], -2, 10)],
        [([1, 2, 3], 5, 1), ([1, 2, 3], -100, -50), ([1, 2, 3, 4], 0, -1)],
    )
    check(slice_from_one, [([1, 2, 3, 4],), ([5],)], [([],), ([1, 2, 3.5],)])
    check(
        hoist_fields_and_global,
        [(Pt(3.0, 4.0), (1.5, 2.5), [1.0, 2.0, 3.0]), (Pt(2.0, 1.0), (0.5, 0.0), [4.0, 5.0])],
        [(Pt(1.0, 2.0), (3.0, 4.0), [1.0, 'oops' if False else 2.0])],
    )

    with hir_session(direct_entries=True):
        drive(slice_from_one, [([1, 2, 3, 4],), ([5, 6, 7],)])
        gs = graph_of(slice_from_one)
        assert 'VirtualSeqIter slice list' in gs and 'ListSlice' not in gs, gs
        assert slice_from_one([10, 20, 30, 40]) == 90

        drive(hoist_fields_and_global, [(Pt(3.0, 4.0), (1.5, 2.5), [1.0, 2.0, 3.0])])
        gh = graph_of(hoist_fields_and_global)
        assert 'BackEdge' in gh, gh
        assert hoist_fields_and_global(Pt(2.0, 0.0), (1.0, 0.0), [1.0, 2.0, 3.0]) == (
            (1.0 * 2.0 + 1.0 + 2.5) + (2.0 * 2.0 + 1.0 + 2.5) + (3.0 * 2.0 + 1.0 + 2.5)
        )
        # Rebinding global must immediately invalidate / deopt cleanly.
        ns['K_SCALE'] = 10.0
        assert hoist_fields_and_global(Pt(2.0, 0.0), (1.0, 0.0), [1.0, 2.0]) == (
            (1.0 * 2.0 + 1.0 + 10.0) + (2.0 * 2.0 + 1.0 + 10.0)
        )

        # Warm `max_points` and verify VirtualSeqIter slice + loop-carried field cache + deopt soundness!
        drive(max_points, [lambda: ([Pt(float(i % 7), float((i * 3) % 5)) for i in range(40)],)])
        pts_chk = [Pt(float(i % 7), float((i * 3) % 5)) for i in range(40)]
        r_chk = max_points(pts_chk)
        assert r_chk.x == 6.0 and r_chk.y == 4.0
        gm = graph_of(max_points)
        assert 'VirtualSeqIter slice list' in gm and 'ListSlice' not in gm, gm
        # Deopt mid-loop with `_WeirdPt` that clears the original list `xs`: must still visit remaining
        # elements from the pre-mutation slice!
        xs_mut: list[object] = [Pt(1.0, 2.0), Pt(5.0, 1.0), None, Pt(1000.0, 2000.0)]
        xs_mut[2] = _WeirdPt(xs_mut)
        r_mut = max_points(xs_mut)
        assert xs_mut == []
        assert r_mut.x == 1000.0 and r_mut.y == 2000.0


def test_wave2_nested_loop_local_and_mutable_virtual_records(monkeypatch) -> None:
    """
    Wave 2 B3:
    - Nested `VirtualRecord`s (`Seg(Pt(x1, y1), Pt(x2, y2))`) with recursive cold materialization.
    - Loop-local `VirtualRecord`s (`for i in range(n): p = Pt(i, i + 1); ...`).
    - Mutable `StoreField` SSA-snapshot `VirtualRecord`s (`p = Pt(x, y); p.x = ...; ...`) including cold deopt
      both before and after mutation.
    """

    monkeypatch.setattr(testing, 'REFS_CALLS', 4)

    class Pt:
        def __init__(self, x: float, y: float) -> None:
            self.x = x
            self.y = y

        def shift(self, dx: float) -> None:
            self.x = self.x + dx

    class Seg:
        def __init__(self, a: Pt, b: Pt) -> None:
            self.a = a
            self.b = b

    ns: dict[str, ta.Any] = {'Pt': Pt, 'Seg': Seg}
    exec(
        'def nested_len(x1, y1, x2, y2, k):\n'
        '    s = Seg(Pt(x1, y1), Pt(x2, y2))\n'
        '    return (s.b.x - s.a.x) * k + (s.b.y - s.a.y)\n'
        'def loop_local_rec(n):\n'
        '    total = 0.0\n'
        '    for i in range(n):\n'
        '        p = Pt(float(i), float(i + 1))\n'
        '        total += p.x + p.y\n'
        '    return total\n'
        'def mutable_rec(x, y, dx, k):\n'
        '    p = Pt(x, y)\n'
        '    p.x = p.x + dx\n'
        '    return p.x * k + p.y\n',
        ns,
    )
    nested_len = ns['nested_len']
    loop_local_rec = ns['loop_local_rec']
    mutable_rec = ns['mutable_rec']

    check(
        nested_len,
        [(1.0, 2.0, 4.0, 6.0, 2.0), (0.5, 1.5, 2.5, 5.5, 3.0)],
        [(1.0, 2.0, 4.0, 6.0, 2), (1, 2, 4, 6, 3.0)],
    )
    check(loop_local_rec, [(10,), (25,)], [(0,), (1,), (5000,)])
    check(
        mutable_rec,
        [(1.0, 2.0, 3.0, 2.0), (2.5, 4.0, 1.5, 3.0)],
        [(1.0, 2.0, 3.0, 2), (1, 2, 3, 4)],
    )

    with hir_session(direct_entries=True):
        drive(nested_len, [(1.0, 2.0, 4.0, 6.0, 2.0), (0.5, 1.5, 2.5, 5.5, 3.0)])
        gn = graph_of(nested_len)
        assert 'VirtualRecord' in gn and 'CallRecord' not in gn, gn
        assert nested_len(1.0, 2.0, 4.0, 6.0, 2.0) == 10.0
        # Trigger cold deopt on `k` (int instead of float) while nested VirtualRecords are live!
        assert nested_len(1.0, 2.0, 4.0, 6.0, 3) == 13.0

        drive(loop_local_rec, [(10,), (20,)])
        gl = graph_of(loop_local_rec)
        assert 'CallRecord' not in gl and 'AllocInstance' not in gl and 'GuardFunction' in gl, gl
        assert loop_local_rec(5) == sum(float(i) + float(i + 1) for i in range(5))

        drive(mutable_rec, [(1.0, 2.0, 3.0, 2.0), (2.0, 3.0, 4.0, 5.0)])
        gm = graph_of(mutable_rec)
        assert 'VirtualRecord' in gm and 'CallRecord' not in gm, gm
        assert 'StoreField' not in gm, gm
        assert mutable_rec(1.0, 2.0, 3.0, 2.0) == 10.0
        # Trigger cold deopt AFTER `p.x = p.x + dx` (`k` is int instead of float) - must materialize updated `p.x`!
        assert mutable_rec(1.0, 2.0, 3.0, 3) == 14.0


def test_wave5_virtual_dict_iter_keys_values_items_split_and_mutations(monkeypatch) -> None:
    """
    Wave 5: `VirtualDictIter` (+ `DictIterVal`) for `for k in d`, `d.keys()`, `d.values()`, `d.items()`:
    - General (int-key) and unicode (str-key) combined tables, deleted tombstones, empty dicts, and split `__dict__`.
    - Value overwrite during iteration, size mutation raising `RuntimeError`, owned temporary dicts, and frameless
      mid-loop cold deopts with zero refcount leaks.
    """

    from ... import api

    monkeypatch.setattr(testing, 'REFS_CALLS', 4)

    class Box:
        def __init__(self, a: int, b: int, c: int) -> None:
            self.a = a
            self.b = b
            self.c = c

    def sum_items(d):
        t = 0
        for k, v in d.items():
            t += k * v
        return t

    def sum_keys(d):
        t = 0
        for k in d:
            t += k
        return t

    def sum_keys_view(d):
        t = 0
        for k in d.keys():  # noqa: SIM118
            t += k
        return t

    def sum_vals(d):
        t = 0
        for v in d.values():
            t += v
        return t

    def sum_str_items(d):
        t = 0
        for k, v in d.items():
            t += len(k) + v
        return t

    def mutate_size(d):
        t = 0
        for k, v in d.items():
            t += v
            if k == 2:
                d[999] = 1
        return t

    def overwrite_vals(d):
        t = 0
        for k, v in d.items():
            t += v
            d[k] = v + 1
        return t

    d_int = {i: i * 2 for i in range(10)}
    d_tomb = {i: i * 3 for i in range(12)}
    del d_tomb[0], d_tomb[5], d_tomb[11]
    d_str = {'alpha': 1, 'beta': 2, 'gamma': 3}
    box = Box(10, 20, 30)  # split-table __dict__

    with hir_session(direct_entries=True):
        for fn, sample in (
                (sum_items, d_int),
                (sum_keys, d_int),
                (sum_keys_view, d_int),
                (sum_vals, d_int),
                (sum_str_items, d_str),
        ):
            drive(fn, [(sample,)] * 4)
            g = graph_of(fn)
            assert 'VirtualDictIter' in g, g
            if fn in (sum_items, sum_str_items):
                assert 'DictIterVal' in g, g
            assert (api.get_compiled_metadata(fn.__code__) or {}).get('frameless_offset') is not None

        # Combined unicode, tombstones, split-table __dict__, empty dict, and mid-loop frameless deopt (float value).
        assert sum_items(d_tomb) == sum(k * v for k, v in d_tomb.items())
        assert sum_items({}) == 0
        assert sum_items({1: 2, 2: 3.5, 3: 4}) == 2 + 7.0 + 12
        assert sum_str_items(box.__dict__) == 1 + 10 + 1 + 20 + 1 + 30
        assert sum_vals(box.__dict__) == 60
        assert sum_str_items({'x': 1, 'yy': 2.5, 'zzz': 3}) == 1 + 1 + 2 + 2.5 + 3 + 3

        # Value overwrite during iteration works without error.
        drive(overwrite_vals, [({1: 10, 2: 20},), ({3: 30, 4: 40},)])
        d_ow = {1: 1, 2: 2, 3: 3}
        assert overwrite_vals(d_ow) == 6
        assert d_ow == {1: 2, 2: 3, 3: 4}

        # Size mutation during iteration materializes the real dict_itemiterator and raises RuntimeError.
        drive(mutate_size, [({0: 1, 1: 2},), ({3: 4, 5: 6},)])
        assert 'VirtualDictIter' in graph_of(mutate_size)
        d_mut = {1: 10, 2: 20, 3: 30}
        with pytest.raises(RuntimeError, match='dictionary changed size during iteration'):
            mutate_size(d_mut)

    check(sum_items, [(d_int,), (d_tomb,)], [({},), ({1: 2.5, 2: 3},)])
    check(sum_keys, [(d_int,), (d_tomb,)], [({},), ({1: 10, 2: 20},)])
    check(sum_keys_view, [(d_int,), (d_tomb,)], [({},)])
    check(sum_vals, [(d_int,), (d_tomb,)], [({},), (box.__dict__,)])
    check(sum_str_items, [(d_str,), (box.__dict__,)], [({},), ({'a': 1, 'b': 2.5},)])


def test_virtual_seq_iter_subclass_deopt() -> None:
    """
    CPython 3.15's `_tp_iteritem` is only populated on exact builtin sequence types, not subclasses. Mid-loop deopt
    from a frame-backed `VirtualSeqIter` over a `list`/`tuple` subclass (e.g. Django's `NodeList`) must materialize a
    real iterator via `ll_make_seq_iter_steal` instead of writing `(seq, TagInt(idx))` onto the interpreter stack.
    """

    class NodeList(list):
        pass

    class MyTuple(tuple):
        __slots__ = ()

    def sum_nodes(nodes: list[ta.Any]) -> ta.Any:
        total: ta.Any = 0
        for x in nodes:
            total = total + x
        return total

    def sum_tup(items: tuple[ta.Any, ...]) -> ta.Any:
        total: ta.Any = 0
        for x in items:
            total = total + x
        return total

    for hookless in (True, False):
        with hir_session(hookless=hookless, direct_entries=True):
            drive(sum_nodes, [(NodeList([1, 2, 3, 4]),)] * 4)
            assert 'VirtualSeqIter list' in graph_of(sum_nodes)
            # Trigger mid-loop int-add guard deopt at index 2 on a list subclass.
            assert sum_nodes(NodeList([1, 2, 3.5, 4])) == 10.5

            drive(sum_tup, [(MyTuple((1, 2, 3, 4)),)] * 4)
            assert 'VirtualSeqIter tuple' in graph_of(sum_tup)
            # Trigger mid-loop int-add guard deopt at index 2 on a tuple subclass.
            assert sum_tup(MyTuple((1, 2, 3.5, 4))) == 10.5


def test_virtual_const_global_range_iter() -> None:
    ns: dict[str, ta.Any] = {}
    exec(
        textwrap.dedent("""
            CONST_RANGE = range(0, 6)

            def sum_const_range(acc: int) -> int:
                for i in CONST_RANGE:
                    acc += i
                return acc
        """),
        ns,
    )
    fn = ns['sum_const_range']
    with hir_session(direct_entries=True):
        drive(fn, [(10,)] * 4)
        assert 'VirtualRangeIter' in graph_of(fn)
        assert fn(10) == 25
        # GuardGlobal must deopt cleanly when the global range is rebound.
        ns['CONST_RANGE'] = range(1, 5)
        assert fn(10) == 20
        ns['CONST_RANGE'] = [100, 200]
        assert fn(10) == 310


def test_virtual_tuple_slice_iter() -> None:
    def sum_prefix(tup: tuple[ta.Any, ...]) -> ta.Any:
        total: ta.Any = 0
        for x in tup[:-1]:
            total = total + x
        return total

    def sum_window(tup: tuple[ta.Any, ...]) -> ta.Any:
        total: ta.Any = 0
        for x in tup[1:4]:
            total = total + x
        return total

    with hir_session(direct_entries=True):
        drive(sum_prefix, [((1, 2, 3, 4),), ((10, 20, 30),)])
        gp = graph_of(sum_prefix)
        assert 'VirtualSeqIter slice tuple' in gp and 'BINARY_SLICE' not in gp, gp
        assert sum_prefix((1, 2, 3, 4)) == 6
        assert sum_prefix((99,)) == 0
        assert sum_prefix(()) == 0
        # Mid-loop deopt materializes a real tuple slice iterator via ll_make_tuple_slice_iter_steal.
        assert sum_prefix((1, 2, 3.5, 4, 999)) == 10.5
        # Non-exact tuple argument deopts cleanly on the synthesized GuardType(tuple, seq).
        assert sum_prefix([1, 2, 3, 4]) == 6  # type: ignore[arg-type]

        drive(sum_window, [((1, 2, 3, 4, 5),), ((10, 20, 30, 40),)])
        gw = graph_of(sum_window)
        assert 'VirtualSeqIter slice tuple' in gw and 'BINARY_SLICE' not in gw, gw
        assert sum_window((1, 2, 3, 4, 5)) == 9
        assert sum_window((1, 2)) == 2
        assert sum_window(()) == 0
        assert sum_window((1, 2, 3.5, 4, 5)) == 9.5


def test_poly_class_pic_type_name_super_prop_and_tuple_compare() -> None:
    """
    Wave 5A:
    - Polymorphic class-identity `LOAD_ATTR` PIC (`cls._PAT.fullmatch(s)` across 4 subclasses -> frameless)
    - Megamorphic `type(x).__name__` / `__qualname__` (`LoadTypeName` -> frameless, custom metaclass deopts)
    - Non-method `LOAD_SUPER_ATTR` (`super().cost` property splicing & `super().BASE` const -> frameless)
    - `TupleCompare` + `EscapeAnalysis` pair & single-side `BuildTuple` elision (`@dataclass(order=True)`,
      int/str/float/bytes, NaN identity vs distinct NaN, unequal lengths, big int / TypeError fallback -> frameless)
    """

    ns: dict[str, ta.Any] = {}
    exec(  # noqa: S102
        textwrap.dedent("""
            import dataclasses
            import re

            class _CaseBase:
                _PAT: re.Pattern[str]
                _SEP: str

                @classmethod
                def match(cls, s: str) -> bool:
                    return bool(cls._PAT.fullmatch(s))

                @classmethod
                def has_sep(cls, s: str) -> bool:
                    return s.find(cls._SEP) >= 0

            class _Snake(_CaseBase):
                _PAT = re.compile(r'[a-z0-9]+(?:_[a-z0-9]+)*')
                _SEP = '_'

            class _Kebab(_CaseBase):
                _PAT = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
                _SEP = '-'

            class _Upper(_CaseBase):
                _PAT = re.compile(r'[A-Z0-9]+(?:_[A-Z0-9]+)*')
                _SEP = '_'

            class _Dot(_CaseBase):
                _PAT = re.compile(r'[a-z0-9]+(?:\\.[a-z0-9]+)*')
                _SEP = '.'

            class _Slash(_CaseBase):
                _PAT = re.compile(r'[a-z0-9]+(?:/[a-z0-9]+)*')
                _SEP = '/'

            class _MetaName(type):
                @property
                def __name__(cls) -> str:
                    return 'CUSTOM_META_NAME'

            class _MetaObj(metaclass=_MetaName):
                pass

            def get_type_name(obj) -> str:
                return type(obj).__name__

            def get_type_qual(obj) -> str:
                return type(obj).__qualname__

            class _BaseLine:
                __slots__ = ('qty', 'price')
                TAX = 5

                def __init__(self, qty: int, price: int) -> None:
                    self.qty = qty
                    self.price = price

                @property
                def cost(self) -> int:
                    return self.qty * self.price

            class _DiscLine(_BaseLine):
                __slots__ = ('disc',)

                def __init__(self, qty: int, price: int, disc: int) -> None:
                    super().__init__(qty, price)
                    self.disc = disc

                @property
                def cost(self) -> int:
                    return super().cost - self.disc * self.price + super().TAX

            @dataclasses.dataclass(order=True, slots=True)
            class _Key2:
                a: int
                b: str

            @dataclasses.dataclass(order=True, slots=True)
            class _Key3:
                x: int
                y: int
                z: float

            def cmp_pair_le(k1: _Key2, k2: _Key2) -> bool:
                return k1 <= k2

            def cmp_single_side(a: int, b: str, t: tuple) -> bool:
                return (a, b) < t

            def cmp_general_tuple(t1: tuple, t2: tuple) -> bool:
                return t1 < t2
        """),
        ns,
    )

    case_base = ns['_CaseBase']
    snake, kebab, upper, dot, slash = ns['_Snake'], ns['_Kebab'], ns['_Upper'], ns['_Dot'], ns['_Slash']
    meta_obj = ns['_MetaObj']()
    get_type_name = ns['get_type_name']
    get_type_qual = ns['get_type_qual']
    disc_line = ns['_DiscLine']
    key2 = ns['_Key2']
    key3 = ns['_Key3']
    cmp_pair_le = ns['cmp_pair_le']
    cmp_single_side = ns['cmp_single_side']
    cmp_general_tuple = ns['cmp_general_tuple']

    # Create 8 distinct plain classes so `type(obj).__name__` is megamorphic (>6).
    many_objs = [type(f'N{i}', (), {})() for i in range(8)]

    with hir_session(direct_entries=True):
        # 1. Polymorphic class-identity PIC -> zero Generic LOAD_ATTR (+ frameless on pure-C class-attr PIC)
        drive(
            case_base.match.__func__,
            [(snake, 'a_b'), (kebab, 'a-b'), (upper, 'A_B'), (dot, 'a.b')],
            until=case_base.match.__func__,
        )
        drive(
            case_base.has_sep.__func__,
            [(snake, 'a_b'), (kebab, 'a-b'), (upper, 'A_B'), (dot, 'a.b')],
            until=case_base.has_sep.__func__,
        )
        assert wait_jit_idle()
        gm = graph_of(case_base.match.__func__)
        assert 'Generic LOAD_ATTR' not in gm, gm
        gs = graph_of(case_base.has_sep.__func__)
        assert 'Generic LOAD_ATTR' not in gs, gs
        md_sep = api.get_compiled_metadata(case_base.has_sep.__func__.__code__) or {}
        assert md_sep.get('frameless_offset') is not None
        assert snake.has_sep('foo_bar') is True and kebab.has_sep('foo_bar') is False
        assert slash.has_sep('a/b') is True
        assert snake.match('foo_bar') is True and snake.match('foo-bar') is False
        assert kebab.match('foo-bar') is True and upper.match('FOO_1') is True and dot.match('a.b') is True
        # 5th unseen subclass deopts cleanly!
        assert slash.match('a/b') is True and slash.match('a_b') is False
        # Mutating class attribute invalidates GuardClassVersion cleanly!
        old_pat = dot._PAT  # noqa: SLF001
        try:
            dot._PAT = re.compile(r'ONLY_THIS')  # noqa: SLF001
            assert dot.match('ONLY_THIS') is True and dot.match('a.b') is False
        finally:
            dot._PAT = old_pat  # noqa: SLF001

        # 2. Megamorphic type(obj).__name__ & __qualname__ -> LoadTypeName + frameless
        drive(get_type_name, [(o,) for o in many_objs], until=get_type_name)
        drive(get_type_qual, [(o,) for o in many_objs], until=get_type_qual)
        assert wait_jit_idle()
        gn = graph_of(get_type_name)
        assert 'LoadTypeName' in gn and 'Generic LOAD_ATTR' not in gn, gn
        assert (api.get_compiled_metadata(get_type_name.__code__) or {}).get('frameless_offset') is not None
        assert (api.get_compiled_metadata(get_type_qual.__code__) or {}).get('frameless_offset') is not None
        assert get_type_name(many_objs[3]) == 'N3'
        assert get_type_name(42) == 'int'
        assert get_type_qual(many_objs[5]) == 'N5'
        # Custom metaclass overriding __name__ must deopt cleanly!
        assert get_type_name(meta_obj) == 'CUSTOM_META_NAME'

        # 3. Non-method LOAD_SUPER_ATTR (`super().cost` property splicing & `super().TAX` const -> frameless)
        cost_fn = disc_line.cost.fget
        drive(cost_fn, [(disc_line(5, 10, 1),), (disc_line(3, 20, 2),)], until=cost_fn)
        assert wait_jit_idle()
        gc_g = graph_of(cost_fn)
        assert 'LOAD_SUPER_ATTR' not in gc_g, gc_g
        assert (api.get_compiled_metadata(cost_fn.__code__) or {}).get('frameless_offset') is not None
        assert disc_line(4, 10, 1).cost == 35

        # 4. TupleCompare + EscapeAnalysis pair & single-side BuildTuple elision -> frameless
        lt2_fn = key2.__lt__
        lt3_fn = key3.__lt__
        drive(lt2_fn, [(key2(1, 'a'), key2(1, 'b')), (key2(2, 'a'), key2(1, 'z'))], until=lt2_fn)
        drive(lt3_fn, [(key3(1, 2, 1.5), key3(1, 2, 2.5)), (key3(1, 3, 0.0), key3(1, 2, 9.0))], until=lt3_fn)
        drive(cmp_pair_le, [(key2(1, 'a'), key2(1, 'a')), (key2(1, 'b'), key2(1, 'a'))], until=cmp_pair_le)
        drive(cmp_single_side, [(1, 'a', (1, 'b')), (2, 'a', (1, 'z'))], until=cmp_single_side)
        drive(cmp_general_tuple, [((1, b'a'), (1, b'b')), ((1, b'a'), (1, b'a', 0))], until=cmp_general_tuple)
        assert wait_jit_idle()

        g2 = graph_of(lt2_fn)
        assert 'TupleCompare lt 2:2' in g2 and 'BuildTuple' not in g2 and 'Generic COMPARE_OP' not in g2, g2
        assert (api.get_compiled_metadata(lt2_fn.__code__) or {}).get('frameless_offset') is not None
        g3 = graph_of(lt3_fn)
        assert 'TupleCompare lt 3:3' in g3 and 'BuildTuple' not in g3 and 'Generic COMPARE_OP' not in g3, g3
        assert (api.get_compiled_metadata(lt3_fn.__code__) or {}).get('frameless_offset') is not None
        gs = graph_of(cmp_single_side)
        assert 'TupleCompare lt 2:0' in gs and 'BuildTuple' not in gs, gs

        assert key2(1, 'a') < key2(1, 'b')
        assert not (key2(1, 'b') < key2(1, 'a'))
        assert not (key2(1, 'a') < key2(1, 'a'))
        assert key2(1, 'café') < key2(1, 'cafê')
        assert cmp_pair_le(key2(1, 'a'), key2(1, 'a')) is True
        assert cmp_pair_le(key2(1, 'b'), key2(1, 'a')) is False
        assert cmp_single_side(1, 'a', (1,)) is False
        assert cmp_single_side(1, 'a', (1, 'a', 0)) is True
        assert cmp_general_tuple((1, b'aa'), (1, b'ab')) is True
        assert cmp_general_tuple((1, b'a'), (1, b'a')) is False
        # NaN semantics: identical NaN object is equal (continues to next elem), distinct NaN objects are unordered!
        nan_shared = float('nan')
        assert (key3(1, 2, nan_shared) < key3(1, 2, nan_shared)) is False
        assert cmp_general_tuple((nan_shared, 1), (nan_shared, 2)) is True
        assert cmp_general_tuple((float('nan'), 1), (float('nan'), 2)) is False
        # Big int & TypeError fallback deopt cleanly!
        assert key2(1 << 80, 'a') < key2((1 << 80) + 1, 'a')
        with pytest.raises(TypeError):
            cmp_general_tuple((1, 'a'), (1, 2))


@functools.cache
def _wave5b_cached_str_len(s: str) -> int:
    return len(s) * 10 + (ord(s[0]) if s else 0)


@functools.cache
def _wave5b_cached_any(x: object) -> str:
    return f'{type(x).__name__}:{x!r}'


@functools.lru_cache(maxsize=32)
def _wave5b_bounded_cache(x: int) -> int:
    return x + 1


@functools.lru_cache(maxsize=None, typed=True)
def _wave5b_typed_cache(x: object) -> str:
    return type(x).__name__


def test_dict_lookup_tuple2_and_call_lru_cache() -> None:
    """
    Wave 5B:
    - `DictLookupTuple2`: zero-allocation callsite-specialized 2-tuple dict/frozendict lookup (`get`, `[]`, `in`,
      `not in`) in both single-block and cross-block/spliced-loop forms (`find_function`), plus edge-case deopts and
      4-thread concurrent dict mutation.
    - `CallLruCache`: fast inline cache-hit path for unbounded untyped `@functools.cache` (`maxsize=None`,
      `typed=False`) with exact `hits` accounting, `cache_clear()` invalidation, `bool`/`int` non-aliasing, cold
      `StrRepeat` framelessness, and 4-thread concurrent stress.
    """

    import threading  # noqa: PLC0415

    _wave5b_cached_str_len.cache_clear()
    _wave5b_cached_any.cache_clear()
    _wave5b_bounded_cache.cache_clear()
    _wave5b_typed_cache.cache_clear()

    # Pre-warm caches so hits > 0 at lift time.
    for s in ('a', 'bc', 'xyz'):
        _wave5b_cached_str_len(s)
        _wave5b_cached_str_len(s)
    for v in ('k', 1, True):
        _wave5b_cached_any(v)
        _wave5b_cached_any(v)
    _wave5b_bounded_cache(1)
    _wave5b_bounded_cache(1)
    _wave5b_typed_cache(1)
    _wave5b_typed_cache(1)

    class _Env:
        __slots__ = ('functions', 'parent')

        def __init__(self, functions: dict[tuple[object, object], object], parent: _Env | None) -> None:
            self.functions = functions
            self.parent = parent

        def find_function(self, name: str, arity: int) -> object:
            key = (name, arity)
            env: _Env | None = self
            while env is not None:
                fn = env.functions.get(key)
                if fn is not None:
                    return fn
                env = env.parent
            return None

    def invoke_env(env: _Env, name: str, args: tuple[object, ...]) -> object:
        return env.find_function(name, len(args))

    def t2_get(d: dict[object, object], a: object, b: object, default: object) -> object:
        return d.get((a, b), default)

    def t2_item(d: dict[object, object], a: object, b: object) -> object:
        return d[(a, b)]

    def t2_in(d: dict[object, object], a: object, b: object) -> bool:
        return (a, b) in d

    def t2_not_in(d: dict[object, object], a: object, b: object) -> bool:
        return (a, b) not in d

    def t2_frozen_get(fd: frozendict[object, object], a: str, b: int) -> object:
        return fd.get((a, b), -1)

    def display_char_like(ch: str, tab_width: int) -> tuple[str, int]:
        if ch == '\t':
            return (' ' * tab_width, tab_width)
        return (ch, _wave5b_cached_str_len(ch))

    def call_any_cache(x: object) -> str:
        return _wave5b_cached_any(x)

    def call_non_eligible(x: int) -> tuple[int, str]:
        return (_wave5b_bounded_cache(x), _wave5b_typed_cache(x))

    class _EqStr:
        def __init__(self, s: str) -> None:
            self.s = s

        def __hash__(self) -> int:
            return hash(self.s)

        def __eq__(self, other: object) -> bool:
            return other == self.s

    d_base: dict[object, object] = {
        ('add', 2): 100,
        ('sub', 1): 200,
        (1, 'a'): 'one-a',
        (b'raw', None): 'bytes-none',
        (1.0, 'f'): 'float-f',
    }
    fd_base: frozendict[object, object] = frozendict({('add', 2): 10, ('mul', 3): 30})
    e_root = _Env({('add', 2): 'root-add', ('len', 1): 'root-len'}, None)
    e_mid = _Env({}, e_root)
    e_leaf = _Env({('local', 0): 'leaf-local'}, e_mid)

    with hir_session(direct_entries=True):
        drive(t2_get, [(d_base, 'add', 2, -1), (d_base, 'miss', 9, -1)], until=t2_get)
        drive(t2_item, [(d_base, 'add', 2), (d_base, 'sub', 1)], until=t2_item)
        drive(t2_in, [(d_base, 'add', 2), (d_base, 'miss', 0)], until=t2_in)
        drive(t2_not_in, [(d_base, 'add', 2), (d_base, 'miss', 0)], until=t2_not_in)
        drive(t2_frozen_get, [(fd_base, 'add', 2), (fd_base, 'miss', 0)], until=t2_frozen_get)
        drive(invoke_env, [(e_leaf, 'add', (1, 2)), (e_leaf, 'local', ())], until=invoke_env)
        drive(display_char_like, [('a', 4), ('bc', 4)], until=display_char_like)
        drive(call_any_cache, [('k',), (1,)], until=call_any_cache)
        drive(call_non_eligible, [(1,), (2,)], until=call_non_eligible)
        assert wait_jit_idle()

        for fn in (t2_get, t2_item, t2_in, t2_not_in, t2_frozen_get):
            g = graph_of(fn)
            assert 'DictLookupTuple2' in g and 'BuildTuple' not in g, (fn.__name__, g)

        g_inv = graph_of(invoke_env)
        assert 'DictLookupTuple2' in g_inv and 'BuildTuple' not in g_inv, g_inv

        g_disp = graph_of(display_char_like)
        assert 'CallLruCache' in g_disp and 'StrRepeat' in g_disp, g_disp
        assert (api.get_compiled_metadata(display_char_like.__code__) or {}).get('frameless_offset') is not None

        g_any = graph_of(call_any_cache)
        assert 'CallLruCache' in g_any, g_any

        g_ne = graph_of(call_non_eligible)
        assert 'CallLruCache' not in g_ne, g_ne

        # Functional + edge-case verification for DictLookupTuple2
        assert t2_get(d_base, 'add', 2, -1) == 100
        assert t2_get(d_base, 'nope', 2, -1) == -1
        assert t2_get(d_base, True, 'a', -1) == 'one-a'
        assert t2_get(d_base, 1, 'f', -1) == 'float-f'  # int == float -> deopts cleanly!
        assert t2_get(d_base, b'raw', None, -1) == 'bytes-none'
        assert t2_get(d_base, 1 << 80, 'big', -1) == -1
        assert t2_item(d_base, 'sub', 1) == 200
        with pytest.raises(KeyError):
            t2_item(d_base, 'missing', 99)
        with pytest.raises(TypeError):
            t2_get(d_base, [], 1, -1)
        assert t2_in(d_base, 'add', 2) is True
        assert t2_in(d_base, 'miss', 2) is False
        assert t2_not_in(d_base, 'add', 2) is False
        assert t2_not_in(d_base, 'miss', 2) is True
        assert t2_frozen_get(fd_base, 'mul', 3) == 30
        assert t2_frozen_get(fd_base, 'nope', 3) == -1
        assert invoke_env(e_leaf, 'add', (1, 2)) == 'root-add'
        assert invoke_env(e_leaf, 'local', ()) == 'leaf-local'
        assert invoke_env(e_leaf, 'none', (1,)) is None
        d_custom: dict[object, object] = {(_EqStr('hit'), 1): 'custom-ok'}
        assert t2_get(d_custom, 'hit', 1, None) == 'custom-ok'

        # Functional + hits accounting + cache_clear + bool/int non-aliasing for CallLruCache
        hits_before = _wave5b_cached_str_len.cache_info().hits
        assert display_char_like('a', 4) == ('a', 10 + ord('a'))
        assert display_char_like('bc', 4) == ('bc', 20 + ord('b'))
        assert _wave5b_cached_str_len.cache_info().hits == hits_before + 2
        assert display_char_like('\t', 3) == ('   ', 3)
        # Cache miss deopts cleanly and populates cache for subsequent fast hits!
        assert display_char_like('fresh', 4) == ('fresh', 50 + ord('f'))
        hits_after_miss = _wave5b_cached_str_len.cache_info().hits
        assert display_char_like('fresh', 4) == ('fresh', 50 + ord('f'))
        assert _wave5b_cached_str_len.cache_info().hits == hits_after_miss + 1
        # cache_clear invalidates and resets hits cleanly!
        _wave5b_cached_str_len.cache_clear()
        assert _wave5b_cached_str_len.cache_info().hits == 0
        assert display_char_like('a', 4) == ('a', 10 + ord('a'))
        assert _wave5b_cached_str_len.cache_info().misses == 1
        assert display_char_like('a', 4) == ('a', 10 + ord('a'))
        assert _wave5b_cached_str_len.cache_info().hits == 1
        # bool vs int non-aliasing (CPython fasttypes = {int, str}; bool/float key as 1-tuples so (1.0,) == (True,))
        assert call_any_cache(1) == 'int:1'
        assert call_any_cache(True) == 'bool:True'
        assert call_any_cache(1.0) == 'bool:True'
        assert call_any_cache(2.5) == 'float:2.5'
        assert call_any_cache((1,)) == 'tuple:(1,)'
        assert call_non_eligible(2) == (3, 'int')

        # 4-thread free-threaded concurrency stress on DictLookupTuple2 & CallLruCache
        errors: list[BaseException] = []
        shared_d: dict[object, object] = {(f'k{i}', i): i * 3 for i in range(64)}
        barrier = threading.Barrier(4)

        def worker(tid_i: int) -> None:
            try:
                barrier.wait()
                for step in range(400):
                    k = f'k{step & 63}'
                    v = t2_get(shared_d, k, step & 63, -1)
                    if v != -1:
                        assert v == (step & 63) * 3
                    if tid_i == 0 and (step & 7) == 0:
                        shared_d[(f'dyn{step}', step)] = step
                        if step >= 16:
                            shared_d.pop((f'dyn{step - 16}', step - 16), None)
                    c_res = display_char_like('a' if (step & 1) == 0 else 'bc', 2)
                    assert c_res == (('a', 10 + ord('a')) if (step & 1) == 0 else ('bc', 20 + ord('b')))
                    if tid_i == 1 and (step & 31) == 0:
                        _wave5b_cached_str_len.cache_clear()
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not errors, errors


class _Wave6aCloneable:
    __slots__ = ('a', 'b')

    def __init__(self, a: int, b: str) -> None:
        self.a = a
        self.b = b

    def clone(self) -> _Wave6aCloneable:
        c = _Wave6aCloneable.__new__(_Wave6aCloneable)
        c.a = self.a
        c.b = self.b
        return c


def _wave6a_va_sum(*parts: int) -> int:
    acc = 0
    for p in parts:
        acc += p
    return acc


def test_bisect_int_object_new_load_fast_and_clear_and_callex_varargs() -> None:
    """
    Wave 6A:
    - `BisectInt`: pure free-threaded `bisect.bisect_right` / `bisect.bisect_left` on `tuple[int, ...]` and
      `list[int]` (frameless, unboxed `Rep.INT`, deopts cleanly on float/big-int/custom seq, 4-thread safe).
    - `Cls.__new__(Cls)` -> `AllocInstance(Cls)` (frameless `.clone()`, invalidated if `__new__` is overridden).
    - PEP 709 `LOAD_FAST_AND_CLEAR`: lifted at top-level (zero `Generic LOAD_FAST_AND_CLEAR`), preserves outer
      same-named locals across normal completion and exceptions.
    - `CallEx` `CO_VARARGS` splicing: runtime tuple/list `*args` forwarding into `CO_VARARGS`-only functions.
    """

    import threading  # noqa: PLC0415

    def find_bucket(starts: ta.Any, p: int) -> int:
        return bisect.bisect_right(starts, p) - 1

    def find_left(starts: ta.Any, p: int) -> int:
        return bisect.bisect_left(starts, p)

    def comp_unbound(xs: list[int]) -> list[int]:
        return [x * 2 for x in xs if x > 0]

    def comp_preserves_outer(xs: list[int], fail_at: int) -> tuple[list[int], int]:
        x = 999
        try:
            res = [100 // (x - fail_at) for x in xs]
        except ZeroDivisionError:
            res = [-1]
        return (res, x)

    def va_forward_tuple(*parts: int) -> int:
        return _wave6a_va_sum(*parts) + len(parts)

    def va_forward_list(xs: list[int]) -> int:
        n = len(xs)
        return _wave6a_va_sum(*xs) + n

    starts_t = (0, 10, 20, 20, 30)
    starts_l = [0, 10, 20, 20, 30]
    c0 = _Wave6aCloneable(7, 'ok')

    with hir_session(direct_entries=True):
        drive(find_bucket, [(starts_t, 15), (starts_l, 20)], until=find_bucket)
        drive(find_left, [(starts_t, 20), (starts_l, 5)], until=find_left)
        drive(_Wave6aCloneable.clone, [(c0,)], until=_Wave6aCloneable.clone)
        drive(comp_unbound, [([1, -2, 3],), ([0, 4],)], until=comp_unbound)
        drive(comp_preserves_outer, [([1, 2, 3], 99), ([4, 5], 99)], until=comp_preserves_outer)
        drive(va_forward_tuple, [(1, 2, 3), (10, 20)], until=va_forward_tuple)
        drive(va_forward_list, [([1, 2, 3],), ([4, 5],)], until=va_forward_list)
        assert wait_jit_idle()

        gb = graph_of(find_bucket)
        assert 'BisectInt right' in gb and 'CallC' not in gb, gb
        assert (api.get_compiled_metadata(find_bucket.__code__) or {}).get('frameless_offset') is not None
        gl = graph_of(find_left)
        assert 'BisectInt left' in gl and 'CallC' not in gl, gl

        gc_cl = graph_of(_Wave6aCloneable.clone)
        assert 'AllocInstance _Wave6aCloneable' in gc_cl and 'Generic LOAD_ATTR' not in gc_cl, gc_cl
        assert (api.get_compiled_metadata(_Wave6aCloneable.clone.__code__) or {}).get('frameless_offset') is not None

        gcu = graph_of(comp_unbound)
        assert 'LOAD_FAST_AND_CLEAR' not in gcu, gcu
        gcp = graph_of(comp_preserves_outer)
        assert 'LOAD_FAST_AND_CLEAR' not in gcp, gcp

        gvt = graph_of(va_forward_tuple)
        assert 'CallEx' not in gvt, gvt
        gvl = graph_of(va_forward_list)
        assert 'ListToTuple' in gvl, gvl

        # BisectInt edge cases
        assert find_bucket(starts_t, -1) == -1
        assert find_bucket(starts_t, 0) == 0
        assert find_bucket(starts_t, 20) == 3
        assert find_bucket(starts_t, 99) == 4
        assert find_bucket((), 5) == -1
        assert find_bucket([], 5) == -1
        assert find_left(starts_t, 20) == 2
        assert find_left(starts_l, 20) == 2
        assert find_left(starts_l, 0) == 0
        assert find_left(starts_l, 31) == 5
        # Non-compact int / float / custom sequence fallbacks deopt cleanly!
        assert find_bucket([0, 10.5, 20], 11) == 1
        assert find_bucket([0, 1 << 80], 1) == 0
        assert find_bucket(range(0, 50, 10), 25) == 2

        # _Wave6aCloneable.clone + dynamic __new__ override
        cloned = c0.clone()
        assert cloned is not c0 and cloned.a == 7 and cloned.b == 'ok'

        # LOAD_FAST_AND_CLEAR preserves outer variable across normal and exception paths
        assert comp_unbound([1, -5, 2, 0, 3]) == [2, 4, 6]
        assert comp_preserves_outer([1, 2, 3], 99) == ([100 // -98, 100 // -97, 100 // -96], 999)
        assert comp_preserves_outer([1, 2, 3], 2) == ([-1], 999)

        # CallEx CO_VARARGS splicing + non-tuple/list fallback
        assert va_forward_tuple(1, 2, 3, 4) == 14
        assert va_forward_tuple() == 0
        assert va_forward_list([5, 6, 7]) == 21
        assert va_forward_list([]) == 0
        assert va_forward_list((5, 6)) == 13  # type: ignore[arg-type]

        # 4-thread concurrency on BisectInt over a mutating list
        errors: list[BaseException] = []
        shared_l = list(range(0, 1000, 10))
        barrier = threading.Barrier(4)

        def bworker(ti: int) -> None:
            try:
                barrier.wait()
                for step in range(400):
                    p = (step * 7) % 1000
                    ix = find_bucket(shared_l, p)
                    assert -1 <= ix <= len(shared_l)
                    if ti == 0 and (step & 15) == 0:
                        # Grow only (never shrink): triggers repeated `ob_item` reallocations and list-mutex
                        # contention without racing CPython 3.15t's own unlocked `_bisect.bisect_right` fallback
                        # into `IndexError` when `len(shared_l)` shrinks mid-search.
                        shared_l.append(1000 + step)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        bthreads = [threading.Thread(target=bworker, args=(i,)) for i in range(4)]
        for t in bthreads:
            t.start()
        for t in bthreads:
            t.join()
        assert not errors, errors

        # Dynamic __new__ override on _Wave6aCloneable invalidates GuardClassVersion cleanly
        orig_new = _Wave6aCloneable.__new__
        calls_new: list[int] = []

        def custom_new(cls: type[_Wave6aCloneable]) -> _Wave6aCloneable:
            calls_new.append(1)
            return orig_new(cls)

        setattr(_Wave6aCloneable, '__new__', custom_new)
        try:
            cloned2 = c0.clone()
            assert cloned2.a == 7 and cloned2.b == 'ok' and calls_new == [1]
        finally:
            delattr(_Wave6aCloneable, '__new__')


@dc.dataclass(slots=True)
class _W6bPos:
    row: int
    col: int


@dc.dataclass(slots=True)
class _W6bSpan:
    start: _W6bPos
    end: _W6bPos


class _W6bSubPos(_W6bPos):
    __hash__ = None  # type: ignore[assignment]

    def __eq__(self, other: object) -> bool:
        return True


class _W6bAlwaysEq:
    __hash__ = None  # type: ignore[assignment]

    def __eq__(self, other: object) -> bool:
        return True


class _W6bNonBoolEq:
    __hash__ = None  # type: ignore[assignment]

    def __eq__(self, other: object) -> ta.Any:
        return 'custom'


class _W6bPlain:
    pass


class _W6bSubList(list):
    pass


class _W6bSubDict(dict):
    pass


class _W6bScanner:
    __slots__ = ('line', 'pos', 'tab_origin')

    def __init__(self, line: str) -> None:
        self.line = line
        self.pos = 0
        self.tab_origin = 0

    def scan_spaces(self, limit: int) -> int:
        line = self.line
        n = len(line)
        rem = limit
        while rem > 0 and self.pos < n:
            c = line[self.pos]
            if c == ' ':
                self.pos += 1
                rem -= 1
            elif c == '\t':
                adv = 4 - (self.pos - self.tab_origin) % 4
                self.pos += 1
                self.tab_origin = self.pos
                rem -= min(adv, rem)
            else:
                self.pos += 1
        return rem


def test_wave6b_compare_dunder_polyeq_try_finally_and_loop_cold_branch() -> None:
    def is_false_like(val: object) -> bool:
        return val == '' or val == [] or val == {} or val is None or val is False

    def poly_eq_fn(a: object, b: object) -> object:
        return a == b

    def poly_ne_fn(a: object, b: object) -> object:
        return a != b

    def eq_none_mono(a: object, b: object) -> bool:
        return a == b

    def if_pos_eq(a: object, b: object) -> int:
        if a == b:
            return 1
        return 0

    def try_finally_lookup(d: dict[str, int], k: str, log: list[int]) -> int:
        try:
            return d[k]
        finally:
            log.append(1)

    with hir_session(direct_entries=True):
        # 1. PolyEq: zero-alloc `x == []` / `x == {}` + `x == ''` -> frameless, exact on all edge cases!
        drive(is_false_like, [('abc',), (1,), ([1],), ({'a': 1},), ('',), ([],), ({},), (None,), (False,)])
        g_if = graph_of(is_false_like)
        assert 'PolyEq str eq' in g_if, g_if
        assert 'PolyEq empty_list eq' in g_if, g_if
        assert 'PolyEq empty_dict eq' in g_if, g_if
        assert 'BuildList' not in g_if and 'BuildEmptyDict' not in g_if, g_if
        assert (api.get_compiled_metadata(is_false_like.__code__) or {}).get('frameless_offset') is not None

        nan = float('nan')
        plain1, plain2 = _W6bPlain(), _W6bPlain()
        assert is_false_like('') is True
        assert is_false_like([]) is True
        assert is_false_like({}) is True
        assert is_false_like(frozendict()) is True
        assert is_false_like(frozendict({'a': 1})) is False
        assert is_false_like(None) is True
        assert is_false_like(False) is True
        assert is_false_like(0) is False
        assert is_false_like(nan) is False
        assert is_false_like(plain1) is False
        assert is_false_like(_W6bSubList([])) is True
        assert is_false_like(_W6bSubDict({})) is True
        assert is_false_like(_W6bAlwaysEq()) is True
        assert is_false_like(_W6bNonBoolEq()) == 'custom'

        # 2. General PolyEq obj (== and !=) edge cases: NaN, bool/int, int/float, complex, bytes/bytearray, bigints
        drive(poly_eq_fn, [(1, 'a'), ('a', 'a'), (None, 1), (plain1, plain2)])
        drive(poly_ne_fn, [(1, 'a'), ('a', 'a'), (None, 1), (plain1, plain2)])
        assert 'PolyEq obj eq' in graph_of(poly_eq_fn)
        assert 'PolyEq obj ne' in graph_of(poly_ne_fn)
        big = 1 << 100
        for a, b, exp in (
            (nan, nan, False),
            (nan, '', False),
            (nan, None, False),
            (1, True, True),
            (0, False, True),
            (2, True, False),
            (1, 1.0, True),
            (1, 1 + 0j, True),
            (b'xy', b'xy', True),
            (b'xy', bytearray(b'xy'), True),
            (set(), frozenset(), True),
            ([1], [1], True),
            ([1], [2], False),
            ([1], [], False),
            ([], [], True),
            ({'a': 1}, {'a': 1}, True),
            ({}, frozendict(), True),
            (plain1, plain1, True),
            (plain1, plain2, False),
            (plain1, _W6bAlwaysEq(), True),
            (_W6bAlwaysEq(), plain1, True),
            (big, big + 0, True),
            (big, big + 1, False),
        ):
            assert poly_eq_fn(a, b) is exp, (a, b)
            assert poly_ne_fn(a, b) is (not exp), (a, b)
        assert poly_eq_fn(_W6bNonBoolEq(), '') == 'custom'

        # 3. Monomorphic NoneType == NoneType -> GuardIs None + ConstBool, deopts cleanly on non-None
        drive(eq_none_mono, [(None, None)])
        assert 'GuardIs None' in graph_of(eq_none_mono)
        assert eq_none_mono(None, None) is True
        assert eq_none_mono(None, 1) is False
        assert eq_none_mono(1, 1) is True

        # 4. COMPARE_OP dunder splicing (both oparg & 16 == 0 and != 0) + NotImplemented / subclass reflected fallback
        p1, p2, p3 = _W6bPos(1, 2), _W6bPos(1, 2), _W6bPos(1, 3)
        s1, s2, s3 = _W6bSpan(p1, p2), _W6bSpan(p2, p1), _W6bSpan(p1, p3)
        drive(_W6bPos.__eq__, [(p1, p2), (p1, p3)])
        drive(_W6bSpan.__eq__, [(s1, s2), (s1, s3)])
        drive(if_pos_eq, [(p1, p2), (p1, p3)])
        g_span = graph_of(_W6bSpan.__eq__)
        assert 'Generic COMPARE_OP' not in g_span, g_span
        g_ifpos = graph_of(if_pos_eq)
        assert 'Generic COMPARE_OP' not in g_ifpos, g_ifpos
        assert (s1 == s2) is True and (s1 == s3) is False
        assert (s1 == 'other') is False
        assert if_pos_eq(p1, p2) == 1 and if_pos_eq(p1, p3) == 0
        assert if_pos_eq(p1, _W6bSubPos(9, 9)) == 1
        assert if_pos_eq(p1, 'not_a_pos') == 0

        # 5. DictItem inside try/finally: DictItem emitted, finally runs on BOTH hit and KeyError miss
        d_tf = {'a': 10, 'b': 20}
        log: list[int] = []
        drive(try_finally_lookup, [(d_tf, 'a', log), (d_tf, 'b', log)])
        g_tf = graph_of(try_finally_lookup)
        assert 'DictItem' in g_tf and 'Leaf BINARY_OP' not in g_tf, g_tf
        log.clear()
        assert try_finally_lookup(d_tf, 'a', log) == 10 and log == [1]
        with pytest.raises(KeyError):
            try_finally_lookup(d_tf, 'missing', log)
        assert log == [1, 1]

        # 6. Cold branch pruning inside enclosing loop: tab branch pruned -> frameless, leaves cleanly on real tab
        drive(_W6bScanner.scan_spaces, [lambda: (_W6bScanner('   abcdefghij'), 4)])
        g_sc = graph_of(_W6bScanner.scan_spaces)
        assert 'Generic LOAD_ATTR' not in g_sc, g_sc
        assert (api.get_compiled_metadata(_W6bScanner.scan_spaces.__code__) or {}).get('frameless_offset') is not None
        sc_sp = _W6bScanner('   abcdefghij')
        assert sc_sp.scan_spaces(4) == 1 and sc_sp.pos == 13
        sc_tab = _W6bScanner(' \tx')
        assert sc_tab.scan_spaces(4) == 0 and sc_tab.pos == 2


def test_wave3_set_acceleration_and_virtual_set_iter(monkeypatch) -> None:
    """
    Wave 3 set acceleration:
    - `VirtualSetIter` on `set` and `frozenset` (empty, tombstones, frameless + frame-backed mid-loop deopt
      materialization, size mutation raising `RuntimeError`, same-size remove+add mutation, 4-thread shared stress).
    - `ContainsSetInt` (small ints, `-1`, s59 boundaries, `True`/`False`, `float(1.0)` / custom `__eq__` deopt).
    - Unboxed `Rep.INT` `SetAdd` (already-present zero-box hit + insert + resize) and `SetDiscard`.
    - Fused `SetIorSub` (`dst |= a - b`, all aliasing cases + non-pure deopt leaving `dst` untouched) and `SetAndLen`
      (`len(a & b)`).
    """

    import threading

    from ... import api

    monkeypatch.setattr(testing, 'REFS_CALLS', 4)

    class _EqOne:
        def __hash__(self) -> int:
            return 1

        def __eq__(self, other: object) -> bool:
            return other == 1

    def iter_set_sum(s):
        tot = 0
        for x in s:
            tot += x
        return tot

    def iter_fset_sum(fs):
        tot = 0
        for x in fs:
            tot += x
        return tot

    def iter_set_mutate_size(s):
        tot = 0
        for x in s:
            tot += x
            if x == 2:
                s.add(999)
        return tot

    def iter_set_same_size(s):
        tot = 0
        for x in s:
            tot += x
            if x == 2:
                s.remove(2)
                s.add(200)
        return tot

    def contains_set_int(s, n):
        hits = 0
        for i in range(-2, n):
            if i in s:
                hits += 1
            if (i + 100) not in s:
                hits += 1
        return hits

    def contains_fset_int(fs, k):
        kk = k + 0
        return (kk in fs), (kk not in fs)

    def add_discard_unboxed(s, n):
        for i in range(n):
            s.add(i)
            s.add(i)  # already-present fast path
        for i in range(0, n, 2):
            s.discard(i)
            s.discard(i + 1000)  # miss path
        return len(s)

    def fuse_ior_sub_and_len(dst, a, b, f_set):
        dst |= a - b
        return len(dst & f_set)

    def ior_subset(dst, src):
        dst |= src
        return len(dst)

    s_int = set(range(12))
    s_tomb = set(range(24))
    for k in range(0, 24, 2):
        s_tomb.remove(k)
    fs_int = frozenset({-1, 0, 1, 7, 15, (1 << 58) - 1, -(1 << 58)})

    with hir_session(direct_entries=True):
        drive(iter_set_sum, [(s_int,), (s_tomb,)] * 2)
        assert 'VirtualSetIter' in graph_of(iter_set_sum)
        assert (api.get_compiled_metadata(iter_set_sum.__code__) or {}).get('frameless_offset') is not None
        assert iter_set_sum(set()) == 0
        assert iter_set_sum(s_tomb) == sum(s_tomb)
        # Mid-loop deopt (float forces int-add bail + VirtualSetIter materialization)
        assert iter_set_sum({1, 2, 3.5, 4}) == 10.5

        drive(iter_fset_sum, [(fs_int,)] * 4)
        assert 'VirtualSetIter frozen' in graph_of(iter_fset_sum)
        assert (api.get_compiled_metadata(iter_fset_sum.__code__) or {}).get('frameless_offset') is not None
        assert iter_fset_sum(frozenset()) == 0
        assert iter_fset_sum(frozenset({1, 2.5, 3})) == 6.5

        drive(iter_set_mutate_size, [({0, 1},), ({3, 4},)])
        assert 'VirtualSetIter' in graph_of(iter_set_mutate_size)
        with pytest.raises(RuntimeError, match='Set changed size during iteration'):
            iter_set_mutate_size({1, 2, 3, 4})

        drive(iter_set_same_size, [({0, 1},), ({3, 4},)])
        assert 'VirtualSetIter' in graph_of(iter_set_same_size)
        s_ss_jit = {1, 2, 3, 4}
        res_jit = iter_set_same_size(s_ss_jit)
        # Compare against pure Python semantics (setiter_iternext allows same-size remove+add without raising)
        s_ss_py = {1, 2, 3, 4}
        res_py = 0
        for x in s_ss_py:
            res_py += x
            if x == 2:
                s_ss_py.remove(2)
                s_ss_py.add(200)
        assert res_jit == res_py and s_ss_jit == s_ss_py

        # 4-thread shared set stress for ll_set_iter_step
        shared = set(range(64))
        want_sum = sum(shared)
        errs: list[BaseException] = []

        def _worker() -> None:
            try:
                for _ in range(40):
                    assert iter_set_sum(shared) == want_sum
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        ts = [threading.Thread(target=_worker) for _ in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        assert not errs, errs

        # ContainsSetInt (set + frozenset + boundaries + bool/float/custom __eq__)
        drive(contains_set_int, [(s_int, 20)] * 4)
        assert 'ContainsSetInt' in graph_of(contains_set_int)
        assert contains_set_int({-2, -1, 0, 1, 100, 101}, 10) == sum(
            (1 if i in {-2, -1, 0, 1, 100, 101} else 0) + (1 if (i + 100) not in {-2, -1, 0, 1, 100, 101} else 0)
            for i in range(-2, 10)
        )
        # float(1.0) and custom __eq__ inside the set must still match int 1 via deopt fallback
        assert contains_set_int({1.0, _EqOne()}, 5) == sum(
            (1 if i in {1.0, _EqOne()} else 0) + (1 if (i + 100) not in {1.0, _EqOne()} else 0)
            for i in range(-2, 5)
        )

        drive(contains_fset_int, [(fs_int, -1), (fs_int, 7), (fs_int, 99), (fs_int, (1 << 58) - 1)])
        assert 'ContainsSetInt' in graph_of(contains_fset_int)
        for probe in (-1, 0, 1, 7, 99, (1 << 58) - 1, -(1 << 58), -(1 << 59), (1 << 59) - 1, True, False):
            assert contains_fset_int(fs_int, probe) == (probe in fs_int, probe not in fs_int)
        assert contains_fset_int(frozenset({1.0}), 1) == (True, False)
        assert contains_fset_int(frozenset({_EqOne()}), 1) == (True, False)

        # Unboxed Rep.INT SetAdd + SetDiscard
        drive(add_discard_unboxed, [lambda: (set(), 40)] * 4)
        g_ad = graph_of(add_discard_unboxed)
        assert 'SetAdd' in g_ad and 'SetDiscard' in g_ad, g_ad
        s_ad: set[ta.Any] = {1.0, 2.0}
        assert add_discard_unboxed(s_ad, 30) == len({1.0} | set(range(1, 30, 2)))

        # Fused SetIorSub + SetAndLen (all aliasing cases + non-pure deopt leaving dst untouched)
        drive(fuse_ior_sub_and_len, [lambda: ({1, 2}, {2, 3, 4, 5}, {4}, {1, 3, 5, 9})] * 4)
        g_fuse = graph_of(fuse_ior_sub_and_len)
        assert 'SetIorSub' in g_fuse and 'SetAndLen' in g_fuse, g_fuse
        d1 = {1, 2}
        assert fuse_ior_sub_and_len(d1, {2, 3, 4, 5}, {4}, {1, 3, 5, 9}) == 3 and d1 == {1, 2, 3, 5}
        # Aliasing: a is b, dst is a, dst is b, resize growth
        d_same = {1, 2, 3}
        assert fuse_ior_sub_and_len(d_same, d_same, d_same, {1, 2}) == 2 and d_same == {1, 2, 3}
        d_da = {1, 2, 3}
        assert fuse_ior_sub_and_len(d_da, d_da, {2}, {1, 3}) == 2 and d_da == {1, 2, 3}
        d_db = {1, 2}
        assert fuse_ior_sub_and_len(d_db, {2, 3, 4}, d_db, {3, 4}) == 2 and d_db == {1, 2, 3, 4}
        d_grow: set[ta.Any] = set()
        assert fuse_ior_sub_and_len(d_grow, set(range(100)), set(range(0, 100, 3)), set(range(50))) == len(
            (set(range(100)) - set(range(0, 100, 3))) & set(range(50)),
        )
        # Non-pure element in a -> deopt cleanly, producing exact Python result
        d_np: set[ta.Any] = {10}
        eq1 = _EqOne()
        assert fuse_ior_sub_and_len(d_np, {eq1, 20, 30}, {1}, {1, 20}) == 1 and d_np == {10, 20, 30}

        # ior when all elements already present (no-spurious-resize fast path)
        drive(ior_subset, [lambda: ({1, 2, 3}, {1, 2})] * 4)
        d_sub = set(range(20))
        assert ior_subset(d_sub, set(range(20))) == 20 and d_sub == set(range(20))

    check(iter_set_sum, [(s_int,), (s_tomb,)], [(set(),), ({1, 2, 3.5},)])
    check(iter_fset_sum, [(fs_int,)], [(frozenset(),), (frozenset({1, 2.5}),)])
    check(contains_set_int, [(s_int, 12)], [({-1, 0, 1}, 6), ({1.0}, 4)])
    check(add_discard_unboxed, [lambda: (set(), 25)], [lambda: ({1.0}, 10)])
    check(
        fuse_ior_sub_and_len,
        [lambda: ({1, 2}, {2, 3, 4, 5}, {4}, {1, 3, 5})],
        [lambda: (set(), set(range(40)), set(range(0, 40, 2)), set(range(20)))],
    )


def test_wave4_unboxed_dict_int_borrowed_tuple_and_virtual_unboxed_struct(monkeypatch) -> None:
    """
    Wave 4 verification:
    - 4A: Unboxed `Rep.INT` `DictItem` (with/without KeyError landing), `DictGet`, `ContainsDictInt`,
      `StoreDictItem` (overwrite hit zero-box, insert, resize, unicode->general, `float`/custom `__eq__` deopt,
      `frozendict`, and 4-thread shared dict stress).
    - 4B: Free-threaded inline `StoreListInt` & `ListAppend` with `refcount >= 2` across 4 threads.
    - 4C: Borrowed `Item(tuple)`, `TupleItem`, and `LoadTupleItem` (zero INCREF/DECREF on hot path + cold deopt
      materialization in framed & frameless modes).
    - 4D: Intra-block `VirtualStruct` scalar replacement for `no_gc` + `unboxed` structs (`AllocInstance` +
      `StoreMember` + `LoadMember` eliminated completely).
    """

    import threading

    from ... import api
    from ...utils import dataclasses as dc

    monkeypatch.setattr(testing, 'REFS_CALLS', 4)

    class _EqOne:
        def __hash__(self) -> int:
            return 1

        def __eq__(self, other: object) -> bool:
            return other == 1

    class PairNT(ta.NamedTuple):
        x: ta.Any
        y: ta.Any

    @dc.class_options(no_gc=True, unboxed=True)
    @dc.dataclass(slots=True)
    class Vec2U:
        x: int
        y: float
        flag: bool = True

    def dict_int_ops(d, fd, n):
        acc = 0
        for i in range(-2, n):
            if i in d:
                acc += d[i]
            if (i + 1) not in fd:
                acc += 1
            else:
                acc += fd[i + 1]
            acc += d.get(i, 5) + fd.get(i, 3)
            d[i] = i * 2
            d[i] = i * 3  # overwrite hit zero-box path
        return acc

    def dict_int_landing(d, n):
        acc = 0
        for i in range(n):
            try:
                acc += d[i]
            except KeyError:
                acc += 7
        return acc

    def borrowed_tuple_reads(t, nt):
        a, b = t
        return a + b + t[0] + t[1] + nt.x + nt.y

    def virtual_unboxed_struct(a, b):
        v = Vec2U(a + 1, b + 0.5, a > 0)
        return (v.x * 2) + int(v.y) + (1 if v.flag else 0)

    def shared_list_ops(xs, n):
        for i in range(n):
            xs[i] = xs[i] + 1
        xs.append(n)
        return len(xs)

    fd_sample = frozendict({-1: 10, 0: 20, 1: 30, 5: 50, (1 << 58) - 1: 99})

    with hir_session(direct_entries=True):
        # 4A: dict_int_ops & dict_int_landing
        drive(dict_int_ops, [lambda: ({-1: 4, 0: 5, 2: 6}, fd_sample, 12)] * 4)
        g_di = graph_of(dict_int_ops)
        assert 'ContainsDictInt' in g_di, g_di
        assert 'DictItem' in g_di and 'DictGet' in g_di and 'StoreDictItem' in g_di, g_di
        assert (api.get_compiled_metadata(dict_int_ops.__code__) or {}).get('frameless_offset') is not None

        # Unicode-only dict promotion, empty dict, float(1.0) & custom __eq__ deopt fallbacks
        init_dicts: tuple[dict[ta.Any, int], ...] = ({}, {'a': 1, 'b': 2}, {1.0: 100}, {_EqOne(): 200})
        for init_d in init_dicts:
            d_jit: dict[ta.Any, int] = dict(init_d)
            d_py: dict[ta.Any, int] = dict(init_d)
            r_jit = dict_int_ops(d_jit, fd_sample, 8)
            acc_py = 0
            for i in range(-2, 8):
                if i in d_py:
                    acc_py += d_py[i]
                if (i + 1) not in fd_sample:
                    acc_py += 1
                else:
                    acc_py += fd_sample[i + 1]
                acc_py += d_py.get(i, 5) + fd_sample.get(i, 3)
                d_py[i] = i * 2
                d_py[i] = i * 3
            assert r_jit == acc_py and d_jit == d_py

        drive(dict_int_landing, [({0: 10, 2: 30}, 6)] * 4)
        assert 'DictItem or land in' in graph_of(dict_int_landing)
        assert dict_int_landing({0: 10, 2: 30}, 6) == 10 + 7 + 30 + 7 + 7 + 7
        assert dict_int_landing({}, 4) == 28
        assert dict_int_landing({'str_only': 1}, 4) == 28
        assert dict_int_landing({1.0: 100}, 3) == 7 + 100 + 7

        # 4-thread concurrent stress on shared dict + shared list
        shared_d = {i: i for i in range(64)}
        shared_fd = frozendict({i: i * 2 for i in range(64)})
        errs: list[BaseException] = []

        def _mt_worker() -> None:
            try:
                for _ in range(30):
                    assert dict_int_landing(shared_d, 64) == sum(range(64))
                    assert dict_int_landing(shared_fd, 64) == sum(i * 2 for i in range(64))
                    local_l = [0, 1, 2, 3]
                    alias_l = local_l  # force refcount >= 2
                    assert shared_list_ops(alias_l, 4) == 5
                    assert local_l == [1, 2, 3, 4, 4]
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        drive(shared_list_ops, [lambda: ([1, 2, 3, 4], 4)] * 4)
        ts = [threading.Thread(target=_mt_worker) for _ in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        assert not errs, errs

        # 4C: Borrowed tuple items + cold mid-block deopt materialization
        drive(borrowed_tuple_reads, [((10, 20), PairNT(3, 4))] * 4)
        g_bt = graph_of(borrowed_tuple_reads)
        assert 'TupleItem [0] borrowed' in g_bt, g_bt
        assert 'Item tuple borrowed' in g_bt, g_bt
        assert 'LoadTupleItem [0] borrowed' in g_bt, g_bt
        assert borrowed_tuple_reads((10, 20), PairNT(3, 4)) == 67
        # Cold mid-block deopt (float in tuple / namedtuple -> materializes owned refs via sr_dup cleanly!)
        assert borrowed_tuple_reads((10, 20.5), PairNT(3, 4)) == 68.0
        assert borrowed_tuple_reads((10, 20), PairNT(3.5, 4)) == 67.5

        # 4D: Virtual unboxed struct scalar replacement
        drive(virtual_unboxed_struct, [(5, 2.0), (-3, 4.0)] * 2)
        g_vs = graph_of(virtual_unboxed_struct)
        assert 'AllocInstance' not in g_vs and 'LoadMember' not in g_vs and 'StoreMember' not in g_vs, g_vs
        assert virtual_unboxed_struct(5, 2.0) == 12 + 2 + 1
        assert virtual_unboxed_struct(-3, 4.0) == -4 + 4 + 0

    check(
        dict_int_ops,
        [lambda: ({-1: 4, 0: 5}, fd_sample, 10)],
        [lambda: ({}, fd_sample, 6), lambda: ({1.0: 9}, fd_sample, 4)],
    )
    check(dict_int_landing, [({0: 10, 2: 30}, 5)], [({}, 4), ({1.0: 5}, 3)])
    check(borrowed_tuple_reads, [((10, 20), PairNT(3, 4))], [((10, 20.5), PairNT(3, 4)), ((1, 2), PairNT(3.5, 4))])
    check(virtual_unboxed_struct, [(5, 2.0), (-3, 4.0)], [(0, 1.0), (100, 3.5)])


@pdc.dataclass(frozen=True, slots=True)
@pdc.class_options(no_gc=True, unboxed='auto')
class _TestInlineSym:
    type: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')
    id: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')


_TEST_INLINE_SYM_ZERO = _TestInlineSym(0, 0)


@pdc.dataclass(slots=True)
@pdc.class_options(no_gc=True, unboxed='auto')
class _TestInlineCon:
    kind: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')
    sym: _TestInlineSym = pdc.field(default=_TEST_INLINE_SYM_ZERO) | pdc.field_options(inline=True)
    bits: int = pdc.field(default=0) | pdc.field_options(unboxed='i64')


@pdc.dataclass(frozen=True, slots=True)
@pdc.class_options(no_gc=True, unboxed='auto')
class _TestInlineRecMid:
    sym: _TestInlineSym = pdc.field(default=_TEST_INLINE_SYM_ZERO) | pdc.field_options(inline=True)
    tag: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')


@pdc.dataclass(slots=True)
@pdc.class_options(no_gc=True, unboxed='auto')
class _TestInlineRecOuter:
    mid: _TestInlineRecMid = pdc.field(default_factory=_TestInlineRecMid) | pdc.field_options(inline=True)


@pdc.dataclass(frozen=True, slots=True)
class _TestInlineTaggedSym:
    name: str
    id: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')


@pdc.dataclass(slots=True)
class _TestInlineNamedCon:
    ts: _TestInlineTaggedSym = pdc.field() | pdc.field_options(inline=True)


def _test_inline_make_pair(a: int, b: int) -> _TestInlineSym:
    return _TestInlineSym(a & 7, b & 0xFFFF)


def test_inline_value_fields_and_multiblock_alloc_instance_escape() -> None:
    """
    Verify pure-Python `field_options(inline=True)` + multi-block / spliced-join / cold-`FrameState`
    `AllocInstance` scalar replacement (`VirtualRecord(ctor=None)`):
    - `read_sym`, `copy_sym`, `set_new_sym`, `set_new_sym_masked`, `cmp_syms`, recursive `read_rec`, boxed-slot
      `read_named`/`copy_named`, and non-inline helper `use_helper_sym` eliminate `AllocInstance` completely (0).
    - `make_con` keeps ONLY `AllocInstance _TestInlineCon` (0 `AllocInstance _TestInlineSym`).
    - Cold exits (wrong receiver type, `i32` overflow with zero partial mutation, `TypeError`, raising setter
      with `owned_mask != 0`) materialize the exact `_TestInlineSym`/`_TestInlineTaggedSym` instance lazily and pass
      `--hir-refs`.
    """

    class _Sink:
        def __init__(self) -> None:
            self.sym: ta.Any = None
            self.ts: ta.Any = None

    class _RaisingSink:
        @property
        def ts(self) -> ta.Any:
            return None

        @ts.setter
        def ts(self, v: ta.Any) -> None:
            raise RuntimeError(f'reject:{v.name}:{v.id}')

    class _SymHolder:
        def __init__(self, sym: _TestInlineSym) -> None:
            self.sym = sym

    def read_sym(c: _TestInlineCon) -> int:
        s = c.sym
        return s.type + s.id

    def copy_sym(dst: ta.Any, src: _TestInlineCon) -> None:
        dst.sym = src.sym

    def set_new_sym(dst: _TestInlineCon, t: int, i: int) -> None:
        dst.sym = _TestInlineSym(t, i)

    def set_new_sym_masked(dst: _TestInlineCon, t: int, i: int) -> None:
        dst.sym = _TestInlineSym(t & 3, i & 0xFFFF)

    def cmp_syms(a: ta.Any, b: ta.Any) -> bool:
        return a.sym == b.sym

    def make_con(kind: int, t: int, i: int) -> _TestInlineCon:
        return _TestInlineCon(kind, _TestInlineSym(t & 3, i & 0xFFFF), 0)

    def read_rec(r: _TestInlineRecOuter) -> int:
        return r.mid.sym.type + r.mid.sym.id + r.mid.tag

    def read_named(nc: _TestInlineNamedCon) -> int:
        return nc.ts.id + len(nc.ts.name)

    def copy_named(dst: ta.Any, src: _TestInlineNamedCon) -> None:
        dst.ts = src.ts

    def use_helper_sym(a: int, b: int) -> int:
        s = _test_inline_make_pair(a, b)
        return s.type + s.id

    c0 = _TestInlineCon(1, _TestInlineSym(2, 3), 4)
    c1 = _TestInlineCon(5, _TestInlineSym(6, 7), 8)
    c2 = _TestInlineCon(9, _TestInlineSym(2, 3), 10)
    c_diff = _TestInlineCon(5, _TestInlineSym(6, 7), 8)
    r0 = _TestInlineRecOuter(_TestInlineRecMid(_TestInlineSym(1, 2), 3))
    nc0 = _TestInlineNamedCon(_TestInlineTaggedSym('alpha', 10))
    nc1 = _TestInlineNamedCon(_TestInlineTaggedSym('beta', 20))

    with hir_session(direct_entries=True):
        for fn, args, want_ai in (
            (read_sym, (c0,), 0),
            (copy_sym, (c1, c0), 0),
            (set_new_sym, (c1, 2, 3), 0),
            (set_new_sym_masked, (c1, 2, 3), 0),
            (cmp_syms, (c0, c2), 0),
            (make_con, (1, 2, 3), 1),
            (read_rec, (r0,), 0),
            (read_named, (nc0,), 0),
            (copy_named, (nc1, nc0), 0),
            (use_helper_sym, (1, 2), 0),
        ):
            drive(fn, [args])
            g = graph_of(fn)
            assert g.count('AllocInstance') == want_ai, (fn.__name__, want_ai, g)
            if want_ai == 1:
                assert 'AllocInstance _TestInlineCon' in g and 'AllocInstance _TestInlineSym' not in g, g
            assert (api.get_compiled_metadata(fn.__code__) or {}).get('frameless_offset') is not None, fn.__name__

        # Hot & cold deopt materialization verification!
        assert read_sym(c0) == 5
        assert cmp_syms(c0, c2) is True
        assert cmp_syms(c0, c_diff) is False
        assert cmp_syms(c0, c0) is True
        assert cmp_syms(c0, _SymHolder(_TestInlineSym(2, 3))) is True
        assert cmp_syms(c0, _SymHolder(_TestInlineSym(2, 99))) is False

        sink = _Sink()
        copy_sym(sink, c0)
        assert type(sink.sym) is _TestInlineSym and sink.sym == _TestInlineSym(2, 3)

        # Overflow on 1st or 2nd i32 arg (>64-bit -> OverflowError) must raise with ZERO partial mutation of dst!
        c_guard = _TestInlineCon(1, _TestInlineSym(11, 22), 0)
        with pytest.raises(OverflowError):
            set_new_sym(c_guard, 1 << 70, 99)
        assert c_guard.sym == _TestInlineSym(11, 22)
        with pytest.raises(OverflowError):
            set_new_sym(c_guard, 77, 1 << 70)
        assert c_guard.sym == _TestInlineSym(11, 22)
        with pytest.raises(TypeError):
            set_new_sym(c_guard, 77, 'bad')  # type: ignore[arg-type]
        assert c_guard.sym == _TestInlineSym(11, 22)
        set_new_sym(c_guard, 77, 88)
        assert c_guard.sym == _TestInlineSym(77, 88)

        # Constructor cold deopt (kind overflow) while VirtualRecord _TestInlineSym is live on stack.
        with pytest.raises(OverflowError):
            make_con(1 << 70, 2, 3)
        c_made = make_con(4, 3, 99)
        assert c_made.kind == 4 and c_made.sym == _TestInlineSym(3, 99)

        # Boxed-slot VirtualRecord (owned_mask != 0) cold materialization + raising setter!
        copy_named(sink, nc0)
        assert type(sink.ts) is _TestInlineTaggedSym and sink.ts == _TestInlineTaggedSym('alpha', 10)
        with pytest.raises(RuntimeError, match='reject:alpha:10'):
            copy_named(_RaisingSink(), nc0)
        assert read_named(nc0) == 15
        assert read_rec(r0) == 6
        assert use_helper_sym(5, 100) == 105

    # Refcount & interpreter-parity verification across hot + cold materialization exits (`--hir-refs`).
    check(read_sym, [(c0,)], [(c1,), (_SymHolder(_TestInlineSym(4, 5)),)])
    check(copy_sym, [lambda: (_TestInlineCon(), c0)], [lambda: (_Sink(), c0)])
    check(
        set_new_sym,
        [lambda: (_TestInlineCon(), 3, 4)],
        [
            lambda: (_TestInlineCon(), 1 << 70, 4),
            lambda: (_TestInlineCon(), 3, 1 << 70),
            lambda: (_TestInlineCon(), 3, 'x'),
        ],
    )
    check(
        cmp_syms,
        [(c0, c2), (c0, c_diff)],
        [(c0, _SymHolder(_TestInlineSym(2, 3))), (c0, _SymHolder(_TestInlineSym(9, 9)))],
    )
    check(read_rec, [(r0,)], [(_TestInlineRecOuter(_TestInlineRecMid(_TestInlineSym(9, 8), 7)),)])
    check(read_named, [(nc0,)], [(_TestInlineNamedCon(_TestInlineTaggedSym('hello' + '!', 3)),)])
    check(
        copy_named,
        [lambda: (_TestInlineNamedCon(_TestInlineTaggedSym('z', 0)), nc0)],
        [lambda: (_Sink(), nc0), lambda: (_RaisingSink(), nc0)],
    )
    check(use_helper_sym, [(1, 2), (7, 10)], [(100, 70000)])


@pdc.dataclass(frozen=True, slots=True)
@pdc.class_options(no_gc=True, unboxed='auto')
class _TestNullSym:
    type: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')
    id: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')


@pdc.dataclass(frozen=True, slots=True)
@pdc.class_options(no_gc=True)
class _TestNullDef:
    name: str
    cls: int


@pdc.dataclass(frozen=True, slots=True)
@pdc.class_options(no_gc=True)
class _TestNullIns:
    op: int
    args: tuple[int, ...] = ()
    dst: _TestNullDef | None = pdc.field(default=None) | pdc.field_options(inline=True)


@pdc.dataclass(slots=True)
@pdc.class_options(no_gc=True, unboxed='auto')
class _TestNullCon:
    sym: _TestNullSym | None = pdc.field(default=None) | pdc.field_options(inline=True)


def test_nullable_inline_value_fields_and_jump_threading() -> None:
    """
    Verify nullable `field_options(inline=True)` (`T | None`), HIR jump-threading,
    and frozen-dataclass `CallRecord` (`ctor.cell_addr != 0`) scalar replacement:
    - Producers (`make_null_ins_some`, `make_null_ins_none`) keep ONLY `AllocInstance _TestNullIns` (0 `_TestNullDef`).
    - Consumers (`read_null_ins_local`, `read_null_ins_attr`, `read_null_ins_with_dict`, `read_null_ins_direct`,
      `read_null_con_local`) and mutators (`set_null_con_some`, `set_null_con_none`, `copy_null_con`) eliminate all
      temporary `_TestNullDef` / `_TestNullSym` allocations (`0` `AllocInstance` and `0` `CallRecord`).
    - Cold exits (wrong receiver, `None` on direct `.dst.name`, raising sink, `i32` overflow) materialize faithfully and
      pass `--hir-refs`.
    """

    class _NullSink:
        def __init__(self) -> None:
            self.sym: ta.Any = 'unset'

    class _RaisingNullSink:
        @property
        def sym(self) -> ta.Any:
            return None

        @sym.setter
        def sym(self, v: ta.Any) -> None:
            raise RuntimeError(f'reject:{v}')

    class _FakeIns:
        def __init__(self, op: int, dst: _TestNullDef | None) -> None:
            self.op = op
            self.dst = dst

    def make_null_ins_some(op: int, args: tuple[int, ...], name: str, cls: int) -> _TestNullIns:
        return _TestNullIns(op, args, _TestNullDef(name, cls))

    def make_null_ins_none(op: int, args: tuple[int, ...]) -> _TestNullIns:
        return _TestNullIns(op, args, None)

    def read_null_ins_local(rec: ta.Any) -> int:
        dst = rec.dst
        if dst is None:
            return rec.op
        return len(dst.name) + dst.cls

    def read_null_ins_attr(rec: ta.Any) -> int:
        if rec.dst is not None:
            return len(rec.dst.name) + rec.dst.cls
        return rec.op

    def read_null_ins_with_dict(rec: _TestNullIns, tbl: dict[str, int]) -> int:
        dst = rec.dst
        if dst is None:
            return -1
        r = tbl.get(dst.name, 0)
        return r + dst.cls

    def read_null_ins_direct(rec: _TestNullIns) -> int:
        return len(rec.dst.name) + rec.dst.cls  # type: ignore[union-attr]

    def set_null_con_some(c: _TestNullCon, t: int, i: int) -> None:
        c.sym = _TestNullSym(t, i)

    def set_null_con_none(c: _TestNullCon) -> None:
        c.sym = None

    def copy_null_con(dst: ta.Any, src: _TestNullCon) -> None:
        dst.sym = src.sym

    def read_null_con_local(c: _TestNullCon) -> int:
        s = c.sym
        if s is None:
            return -1
        return s.type + s.id

    t0 = (1, 2)
    ins_some = _TestNullIns(7, t0, _TestNullDef('x1', 3))
    ins_none = _TestNullIns(7, t0, None)
    tbl = {'x1': 10}
    c_some = _TestNullCon(_TestNullSym(2, 5))
    c_none = _TestNullCon(None)
    c_mut = _TestNullCon(None)

    with hir_session(direct_entries=True):
        cases: list[tuple[ta.Any, list[tuple[ta.Any, ...]], int]] = [
            (make_null_ins_some, [(7, t0, 'x1', 3)], 1),
            (make_null_ins_none, [(7, t0)], 1),
            (read_null_ins_local, [(ins_some,), (ins_none,)], 0),
            (read_null_ins_attr, [(ins_some,), (ins_none,)], 0),
            (read_null_ins_with_dict, [(ins_some, tbl), (ins_none, tbl)], 0),
            (read_null_ins_direct, [(ins_some,)], 0),
            (set_null_con_none, [(c_mut,)], 0),
            (set_null_con_some, [(c_mut, 1, 2)], 0),
            (copy_null_con, [(c_mut, c_some), (c_mut, c_none)], 0),
            (read_null_con_local, [(c_some,), (c_none,)], 0),
        ]
        for fn, arglist, want_allocs in cases:
            drive(fn, arglist)
            g = graph_of(fn)
            allocs = [ln.strip() for ln in g.splitlines() if 'AllocInstance' in ln or 'CallRecord' in ln]
            assert len(allocs) == want_allocs, (fn.__name__, want_allocs, allocs, g)
            if want_allocs == 1:
                assert '_TestNullIns' in allocs[0] and '_TestNullDef' not in allocs[0], (allocs, g)
            assert (api.get_compiled_metadata(fn.__code__) or {}).get('frameless_offset') is not None, fn.__name__

        # Hot & cold correctness checks!
        assert make_null_ins_some(9, t0, 'abc', 4) == _TestNullIns(9, t0, _TestNullDef('abc', 4))
        assert make_null_ins_none(9, t0) == _TestNullIns(9, t0, None)
        assert read_null_ins_local(ins_some) == 5
        assert read_null_ins_local(ins_none) == 7
        assert read_null_ins_local(_FakeIns(99, None)) == 99
        assert read_null_ins_local(_FakeIns(99, _TestNullDef('hello', 1))) == 6
        assert read_null_ins_attr(ins_some) == 5
        assert read_null_ins_attr(ins_none) == 7
        assert read_null_ins_with_dict(ins_some, tbl) == 13
        assert read_null_ins_with_dict(ins_none, tbl) == -1
        assert read_null_ins_direct(ins_some) == 5
        with pytest.raises(AttributeError):
            read_null_ins_direct(ins_none)

        sink = _NullSink()
        copy_null_con(sink, c_some)
        assert type(sink.sym) is _TestNullSym and sink.sym == _TestNullSym(2, 5)
        sink_none = _NullSink()
        copy_null_con(sink_none, c_none)
        assert sink_none.sym is None
        with pytest.raises(RuntimeError, match=r'reject:_TestNullSym\(type=2, id=5\)'):
            copy_null_con(_RaisingNullSink(), c_some)
        with pytest.raises(RuntimeError, match='reject:None'):
            copy_null_con(_RaisingNullSink(), c_none)

        c_ovf = _TestNullCon(_TestNullSym(11, 22))
        with pytest.raises(OverflowError):
            set_null_con_some(c_ovf, 1 << 70, 3)
        assert c_ovf.sym == _TestNullSym(11, 22)
        assert read_null_con_local(c_some) == 7
        assert read_null_con_local(c_none) == -1

    # Refcount & interpreter-parity verification across hot + cold exits (`--hir-refs`).
    check(make_null_ins_some, [(7, t0, 'x1', 3)], [(9, (3,), 'abc' + 'd', 4)])
    check(make_null_ins_none, [(7, t0)], [(9, (3,))])
    check(
        read_null_ins_local,
        [(ins_some,), (ins_none,)],
        [(_FakeIns(99, None),), (_FakeIns(99, _TestNullDef('hi' + '!', 2)),)],
    )
    check(
        read_null_ins_attr,
        [(ins_some,), (ins_none,)],
        [(_FakeIns(99, None),), (_FakeIns(99, _TestNullDef('hi' + '!', 2)),)],
    )
    check(
        read_null_ins_with_dict,
        [(ins_some, tbl), (ins_none, tbl)],
        [(_TestNullIns(1, t0, _TestNullDef('miss', 4)), tbl)],
    )
    check(read_null_ins_direct, [(ins_some,)], [(ins_none,)])
    check(
        set_null_con_some,
        [lambda: (_TestNullCon(None), 3, 4)],
        [lambda: (_TestNullCon(_TestNullSym(1, 2)), 1 << 70, 4)],
    )
    check(set_null_con_none, [lambda: (_TestNullCon(_TestNullSym(1, 2)),)], [lambda: (_TestNullCon(None),)])
    check(
        copy_null_con,
        [lambda: (_TestNullCon(None), c_some), lambda: (_TestNullCon(_TestNullSym(9, 9)), c_none)],
        [
            lambda: (_NullSink(), c_some),
            lambda: (_NullSink(), c_none),
            lambda: (_RaisingNullSink(), c_some),
            lambda: (_RaisingNullSink(), c_none),
        ],
    )
    check(read_null_con_local, [(c_some,), (c_none,)], [(_TestNullCon(_TestNullSym(9, 8)),)])


def _missing_field(name: str) -> ta.Callable[[], ta.Any]:
    def _raise() -> ta.Any:
        raise TypeError(f'missing {name}')

    return _raise


@dc.dataclass
class _SeqNodeWithFactories:
    start: int = dc.field(default_factory=_missing_field('start'))
    end: int | None = None
    is_flow: bool = dc.field(default_factory=_missing_field('is_flow'))
    values: list[ta.Any] = dc.field(default_factory=_missing_field('values'))
    comments: list[ta.Any] = dc.field(default_factory=list)
    entries: list[ta.Any] = dc.field(default_factory=list)
    extra: dict[str, ta.Any] = dc.field(default_factory=_missing_field('extra'))


def test_pea_materialization_multi_owned_alias_no_uaf() -> None:
    """
    Regression test for PEA materialization refcount multiplicity (`ObjState.live_refs`):
    when a virtual `BuildList` / `BuildEmptyDict` is passed to a spliced stdlib dataclass `__init__` with
    `default_factory` sentinel branches (so PEA sees a deferred materialization block after cold branches,
    an elided `Dup` stolen by `StoreField(fresh, owned=True)`, AND a surviving caller `Release`), materialization
    MUST NOT under-count refcounts or cause list/dict freelist aliasing across sequentially created nodes.
    """

    def make_seq(start: int, is_flow: bool) -> _SeqNodeWithFactories:
        return _SeqNodeWithFactories(start=start, is_flow=is_flow, values=[], extra={})

    def make_seq_wrapper(start: int, is_flow: bool) -> _SeqNodeWithFactories:
        node = make_seq(start, is_flow)
        if node.end is not None:
            return node
        return node

    def make_pair_distinct(n: int) -> tuple[bool, bool, int]:
        nodes: list[_SeqNodeWithFactories] = []
        for i in range(n):
            nd = make_seq_wrapper(i, bool(i & 1))
            nd.values.append(i)
            nd.extra['k'] = i
            nodes.append(nd)
        same_list = any(nodes[i].values is nodes[j].values for i in range(n) for j in range(i + 1, n))
        same_dict = any(nodes[i].extra is nodes[j].extra for i in range(n) for j in range(i + 1, n))
        total = sum(nd.values[0] + nd.extra['k'] for nd in nodes)
        return same_list, same_dict, total

    check(make_seq_wrapper, [(1, True), (2, False)], [(0, False), (99, True)])
    check(make_pair_distinct, [(6,), (8,)], [(2,), (10,)])
    with hir_session(threshold=2, direct_entries=True):
        drive(make_seq_wrapper, [(1, True), (2, False)])
        drive(make_pair_distinct, [(8,)])
        same_l, same_d, tot = make_pair_distinct(12)
        assert not same_l, 'list freelist aliasing detected!'
        assert not same_d, 'dict freelist aliasing detected!'
        assert tot == sum(2 * i for i in range(12))


class _AliasTag:
    __slots__ = ('origin',)

    def __init__(self, origin: object) -> None:
        self.origin = origin


_TAG_A = object()
_TAG_B = object()
_TAG_C = object()
_TAG_D = object()


def test_pea_edge_mat_locals_loop_phi_and_half_virtual_live_flag() -> None:
    """
    Regression tests for three PEA CFG/merge soundness invariants uncovered by 5-round stdlib soak:
    1. Conditional `ListAppend` before merge (`materialize_on_preds` MUST emit per-pred `StoreLocal`).
    2. Multi-entry loop header materialization + Round-2 merged synthetic `vid` abort (`add_synth_phi` carries
       entry-merged `SyntheticPhi` across loop back-edges; `block_merge_couplings` aborts bidirectionally).
    3. `half_virtual` + conditional local `live_flag` across a diamond and downstream flush (`IsInstance` must NOT
       overwrite a real local slot with the virtual-path tuple when `live_flag == False`).
    """

    def cond_append_and_sort(flag: bool) -> list[str]:
        items = ['B', 'A', 'C']
        if flag:
            items.append('NoValue')
        items.sort()
        return items

    def multi_entry_loop_digits(x: int, base: int) -> str:
        digits: list[int] = []
        sign = 0
        if x < 0:
            sign, x = 1, -x
        while x:
            x, r = divmod(x, base)
            digits.append(int(r))
        digits.reverse()
        digits = digits or [0]
        return ('-' if sign else '') + ''.join('0123456789abcdef'[i] for i in digits)

    def _spliced_identity(obj: object) -> object:
        if obj is None:
            return type(None)
        if isinstance(obj, str):
            return obj
        return obj

    def half_virtual_tuple_diamond(arg: object, allow: bool = False, is_arg: bool = True) -> str:
        invalid: tuple[object, ...] = (_TAG_A, _TAG_B)
        if not allow:
            invalid += (_TAG_C,)
            if is_arg:
                invalid += (_TAG_D,)
        arg = _spliced_identity(arg)
        if isinstance(arg, _AliasTag) and arg.origin in invalid:
            return 'bad'
        return 'ok'

    check(cond_append_and_sort, [(False,), (True,)], [(True,), (False,)])
    check(
        multi_entry_loop_digits,
        [(12345, 10), (-12345, 16), (0, 2)],
        [(1, 2), (-1, 8), ((1 << 80) + 7, 16), (-((1 << 80) + 7), 10)],
    )
    check(
        half_virtual_tuple_diamond,
        [(int, False, True), (str, False, False), (_TAG_C, True, True)],
        [
            (_AliasTag(_TAG_C), False, True),
            (_AliasTag(_TAG_D), False, True),
            (_AliasTag(_TAG_D), False, False),
            (_AliasTag(_TAG_A), True, True),
        ],
    )

    with hir_session(threshold=2, direct_entries=True):
        drive(cond_append_and_sort, [(False,), (True,)])
        assert cond_append_and_sort(False) == ['A', 'B', 'C']
        assert cond_append_and_sort(True) == ['A', 'B', 'C', 'NoValue']

        drive(multi_entry_loop_digits, [(12345, 10), (-12345, 16), (0, 2)])
        assert multi_entry_loop_digits(-12345, 16) == '-3039'
        assert multi_entry_loop_digits(0, 2) == '0'
        assert multi_entry_loop_digits((1 << 70) + 5, 16) == f'{(1 << 70) + 5:x}'

        drive(half_virtual_tuple_diamond, [(int, False, True), (str, False, False), (_TAG_C, True, True)])
        assert half_virtual_tuple_diamond(_AliasTag(_TAG_C), False, True) == 'bad'
        assert half_virtual_tuple_diamond(_AliasTag(_TAG_D), False, True) == 'bad'
        assert half_virtual_tuple_diamond(_AliasTag(_TAG_D), False, False) == 'ok'
        assert half_virtual_tuple_diamond(_AliasTag(_TAG_C), True, True) == 'ok'
        assert half_virtual_tuple_diamond(_AliasTag(_TAG_A), True, True) == 'bad'


@dc.dataclass(slots=True)
class _SplicedLeaveInner:
    x: int = 0


@dc.dataclass(slots=True)
class _SplicedLeaveOuter:
    inner: _SplicedLeaveInner
    tag: int = 1


@dc.dataclass(slots=True)
class _SplicedLeaveSameSize:
    a: int = 123


def test_pea_owned_capture_live_across_resuming_spliced_leave() -> None:
    """
    Regression test for `_close_owned_captures` backward liveness across resuming spliced exits:
    when a synthetic owned REF phi (e.g. a virtualized dataclass materialized on two branches and joined)
    is live across a spliced call that exits via a cold `Leave` back into `outermost.resumed`, the capture
    MUST stay live into the cold block (riding in `state.drops` for `resuming._split_drops` to keep alive
    on normal return and close only on `raised` / `fo_leave`), never prematurely `Close`d on entry to the
    cold spliced block (which would double-close / UAF on resume).
    """

    def inner_cold(x: int) -> int:
        if x == 0:
            return len(str(x)) - 2
        if x == -2:
            _ = sys._getframe(2)  # noqa: SLF001
            return 7
        if x == -3:
            return 999
        if x < 0:
            raise ValueError('boom')
        return x

    def mid_helper(x: int) -> int:
        return inner_cold(x)

    def repro_single(flag: int, ri: int, sink: list[_SplicedLeaveInner]) -> _SplicedLeaveOuter | None:
        co = _SplicedLeaveInner()
        if flag == 0:
            sink.append(co)
        elif flag == 1:
            sink.append(co)
        else:
            return None
        if inner_cold(ri) == 999:
            return None
        return _SplicedLeaveOuter(co, 1)

    def repro_nested(flag: int, ri: int, sink: list[_SplicedLeaveInner]) -> _SplicedLeaveOuter | None:
        co = _SplicedLeaveInner()
        if flag == 0:
            sink.append(co)
        elif flag == 1:
            sink.append(co)
        else:
            return None
        if mid_helper(ri) == 999:
            return None
        return _SplicedLeaveOuter(co, 1)

    check(repro_single, [(0, 1, []), (1, 1, []), (2, 1, [])], [(0, 0, []), (1, -3, []), (0, 5, [])])
    check(repro_nested, [(0, 1, []), (1, 1, []), (2, 1, [])], [(0, 0, []), (1, -3, []), (0, 5, [])])

    with hir_session(threshold=2, direct_entries=True):
        s: list[_SplicedLeaveInner] = []
        drive(repro_single, [(0, 1, s), (1, 1, s), (2, 1, s)])
        drive(repro_nested, [(0, 1, s), (1, 1, s), (2, 1, s)])

        for fn in (repro_single, repro_nested):
            # 1. Cold resuming spliced Leave -> normal resume -> Outer(co, 1) (previously double-closed -> UAF!)
            s.clear()
            out = fn(0, 0, s)
            assert out is not None
            assert type(out.inner) is _SplicedLeaveInner
            assert sys.getrefcount(out.inner) == 3
            s.clear()
            junk = [_SplicedLeaveSameSize(i) for i in range(64)]
            assert len(junk) == 64
            assert type(out.inner) is _SplicedLeaveInner
            assert sys.getrefcount(out.inner) == 2

            # 2. Cold resuming spliced Leave -> returns 999 -> outer early-return None (zero leak)
            s.clear()
            assert fn(0, -3, s) is None
            assert len(s) == 1
            assert sys.getrefcount(s[0]) == 2

            # 3. Cold resuming spliced Leave + caller frame materialization (`fo_leave`)
            s.clear()
            out_fo = fn(0, -2, s)
            assert out_fo is not None
            assert type(out_fo.inner) is _SplicedLeaveInner
            assert sys.getrefcount(out_fo.inner) == 3
            s.clear()
            junk2 = [_SplicedLeaveSameSize(i) for i in range(64)]
            assert len(junk2) == 64
            assert type(out_fo.inner) is _SplicedLeaveInner
            assert sys.getrefcount(out_fo.inner) == 2

            # 4. Cold resuming spliced Leave -> exception in callee (zero leak via `caller_drops`)
            s.clear()
            with pytest.raises(ValueError, match='boom'):
                fn(0, -1, s)
            assert len(s) == 1
            assert sys.getrefcount(s[0]) == 2

            # 5. Hot path (no cold leave)
            s.clear()
            out_hot = fn(1, 5, s)
            assert out_hot is not None
            assert sys.getrefcount(out_hot.inner) == 3
            s.clear()
            assert sys.getrefcount(out_hot.inner) == 2


class _DefaultBox:
    __slots__ = ('tag', 'val')

    def __init__(self, tag: str, val: int) -> None:
        self.tag = tag
        self.val = val


def test_pea_critical_edge_mat_does_not_leak_to_sibling_branch() -> None:
    """
    Regression (html5lib HTMLTokenizer.consumeEntity): an edge materialization on a critical edge `b4 -> pea_edge ->
    loop_hdr` must isolate its mutated state from `out_states[b4]` so sibling successor `b4 -> b5` does not inherit a
    `mat_val` defined in the non-dominating `pea_edge` block.
    """

    class _Stream:
        def __init__(self, chars: list[str]) -> None:
            self._chars = chars
            self._i = 0

        def char(self) -> str:
            if self._i >= len(self._chars):
                return ''
            c = self._chars[self._i]
            self._i += 1
            return c

    def consume_like(stream: _Stream, flag: bool) -> str:
        c = stream.char()
        if not c:
            return ''
        buf = [c]
        if buf[-1] == '#':
            is_hex = False
            buf.append(stream.char())
            if buf[-1] in ('x', 'X'):
                is_hex = True
            return ('hex:' if is_hex else 'dec:') + ''.join(buf)
        else:
            while buf[-1] != '' and len(buf) < 4:
                nxt = stream.char()
                if nxt == ';':
                    break
                buf.append(nxt)
                if flag and len(buf) == 3:
                    return 'early:' + ''.join(buf)
            return 'named:' + ''.join(buf)

    check(
        consume_like,
        [
            lambda: (_Stream(['#', 'x', 'a']), False),
            lambda: (_Stream(['#', '1', '2']), False),
            lambda: (_Stream(['a', 'm', 'p', ';']), False),
            lambda: (_Stream(['l', 't', ';']), True),
        ],
        [
            lambda: (_Stream([]), False),
            lambda: (_Stream(['a', 'b', 'c', 'd']), True),
        ],
    )


def test_pea_tuple2_lookup_and_compare_escape_virtual_operands() -> None:
    """
    Regression (sphinx Config.__getattr__ / get_translation.<locals>.gettext): PEA's `tuple2_dict`, `tuple2_eq`, and
    `tuple2_cmp` folds must escape surviving operands (e.g. a virtual default object `d.get((k0, k1), DefaultBox())`,
    virtual dict, or comparison rhs) and resolve them to materialized placeholders rather than referencing deleted ops.
    """

    cache: dict[tuple[str, str], _DefaultBox] = {
        ('en', 'core'): _DefaultBox('hit', 42),
    }

    def get_with_virtual_default(a: str, b: str, n: int) -> tuple[str, int]:
        obj = cache.get((a, b), _DefaultBox('miss', n + 1))
        return obj.tag, obj.val

    def lookup_on_virtual_dict(k0: str, k1: str, hit: bool) -> tuple[bool, int]:
        d: dict[tuple[str, str], int] = {('x', 'y'): 7}
        if hit:
            return (k0, k1) in d, d[(k0, k1)]
        return (k0, k1) in d, d.get((k0, k1), 99)

    def compare_with_virtual_other(a: int, b: int, c: int) -> tuple[bool, bool]:
        other = (a, b, c)
        eq = (a, b) == other
        lt = (a, b) < other
        return eq, lt

    check(
        get_with_virtual_default,
        [('en', 'core', 1), ('fr', 'core', 5), ('en', 'core', 9), ('de', 'ext', 11)],
        [('jp', 'misc', 0)],
    )
    check(
        lookup_on_virtual_dict,
        [('x', 'y', True), ('x', 'z', False), ('x', 'y', False)],
        [('a', 'b', False)],
    )
    check(
        compare_with_virtual_other,
        [(1, 2, 3), (2, 1, 0), (1, 2, 0)],
        [(0, 0, 0)],
    )


def test_pea_aborted_resumed_cut_cascades_non_dominating_mat() -> None:
    """
    Regression (fuzz Campaign A `mut:ast(wrap_return_list)`): when a speculative `ResumedCut` for a spliced callee's
    return tuple is aborted in `finalize.py`, its hot block no longer dominates `b_join`, so any outer virtual
    container holding a hot-arm SSA value must cascade-abort rather than emitting a non-dominating `BuildTuple`.
    """

    def make_pair(a: int, b: int) -> tuple[int, int, tuple[bool, bool]]:
        t = (a < b, a == b)
        return (a + 1, b + 2, t)

    def caller_wrap(n: int) -> tuple[int, tuple[int, int, tuple[bool, bool]], int]:
        r = make_pair(n, n + 1)
        return [(n, r, n * 2), 0][0]  # type: ignore[return-value]

    check(
        caller_wrap,
        [(0,), (1,), (2,), (5,)],
        [(-3,), (100,)],
    )


def test_pea_virtual_arg_exposed_across_non_cut_resumed_not_clobbered() -> None:
    """
    Regression (fuzz Campaign A `hir_mismatch_8c6eb4f032b1`): a pre-existing virtual mutable object passed into a
    spliced callee whose cold/guard exit resumes at a non-cut `Resumed` block must abort virtualization if used
    after `Resumed`; otherwise the resumed Python callee can mutate the materialized object (e.g. via a cold branch
    or guard-miss fallback) and native code after `Resumed` would silently clobber it with the stale virtual state.
    """

    class _Cell:
        def __init__(self, x: int) -> None:
            self.x = x

    class _AltCell:
        def __init__(self, x: int) -> None:
            self.x = x

    def maybe_append(obj: ta.Any, bag: list[int]) -> int:
        v = obj.x
        if v == 99:
            bag.append(v)
        return v

    def direct_arg(obj: ta.Any) -> tuple[int, list[int]]:
        bag: list[int] = []
        r = maybe_append(obj, bag)
        return r, bag

    def nested_arg(obj: ta.Any) -> tuple[int, list[int]]:
        bag: list[int] = []
        wrap = [bag]
        r = maybe_append(obj, wrap[0])
        return r, bag

    def loop_carried_arg(objs: list[ta.Any]) -> list[int]:
        bag: list[int] = []
        for obj in objs:
            maybe_append(obj, bag)
        return bag

    check(
        direct_arg,
        [(_Cell(1),), (_Cell(2),), (_Cell(3),)],
        [(_Cell(99),), (_AltCell(99),), (_AltCell(5),)],
    )
    check(
        nested_arg,
        [(_Cell(1),), (_Cell(2),), (_Cell(3),)],
        [(_Cell(99),), (_AltCell(99),), (_AltCell(5),)],
    )
    check(
        loop_carried_arg,
        [([_Cell(1), _Cell(2)],), ([_Cell(3), _Cell(4)],)],
        [([_Cell(1), _AltCell(99), _Cell(2)],), ([_Cell(99)],)],
    )


def test_pea_distinct_virtual_allocs_do_not_alias_across_deopt() -> None:
    """
    Regression (sympy `StrPrinter._print_Mul`): PEA's dominator-tree snapshot cache (`_dom_vr_cache` in
    `commitsnap.py`) must key by `vid` so distinct virtual allocations with identical initial contents (e.g.
    `a = []; b = []; c = []`, two empty dicts, or two identically initialized mutable instances) do not share a
    single `VirtualList`/`VirtualDict`/`VirtualRecord` op and materialize as aliases of one object on deopt.
    """

    class _Good:
        def __init__(self, x: int) -> None:
            self.x = x

    class _Alt:
        def __init__(self, x: int) -> None:
            self.x = x

    class _Mut:
        __slots__ = ('v',)

        def __init__(self, v: int) -> None:
            self.v = v

    def three_lists(obj: ta.Any) -> tuple[bool, list[int], list[int], list[int]]:
        a: list[int] = []
        b: list[int] = []
        c: list[int] = []
        # Deopt trigger before lists escape/materialize: `_Good.x` is specialized, `_Alt` deopts here.
        v = obj.x
        a.append(v)
        b.append(v + 1)
        return (a is not b and a is not c and b is not c), a, b, c

    def two_dicts(obj: ta.Any) -> tuple[bool, dict[str, int], dict[str, int]]:
        d1: dict[str, int] = {}
        d2: dict[str, int] = {}
        v = obj.x
        d1['a'] = v
        return (d1 is not d2), d1, d2

    def two_records(obj: ta.Any) -> tuple[bool, int, int]:
        p = _Mut(1)
        q = _Mut(1)
        v = obj.x
        p.v = v
        return (p is not q), p.v, q.v

    check(three_lists, [(_Good(1),), (_Good(2),), (_Good(3),)], [(_Alt(9),)])
    check(two_dicts, [(_Good(1),), (_Good(2),), (_Good(3),)], [(_Alt(9),)])
    check(two_records, [(_Good(10),), (_Good(20),), (_Good(30),)], [(_Alt(99),)])


def test_virtual_range_iter_inline_comprehensions() -> None:
    """
    Inline list/dict comprehensions over `range(...)` emit `SwapLocal([Null])` + empty container creation between
    `CallC(range)` and `GetIter(range)`; `_match_range_call_span` preserves those setup ops so the comprehension
    virtualizes to `VirtualRangeIter` (+ `BytesSliceToInt` fusion), while preserving outer shadowed locals on
    mid-comprehension deopts and `step=0` `ValueError`.
    """

    def words_listcomp(buf: bytes) -> list[int]:
        return [int.from_bytes(buf[i:i + 4], 'big') for i in range(0, len(buf), 4)]

    def squares_dictcomp(n: int) -> dict[int, int]:
        return {i: i * i for i in range(0, n, 2)}

    def shadowed_listcomp(xs: list[ta.Any], step: int) -> tuple[list[ta.Any], int]:
        i = 999
        out = [xs[i] + 1 for i in range(0, len(xs), step)]
        return out, i

    sample = bytes(range(32))
    with hir_session(direct_entries=True):
        drive(words_listcomp, [(sample,), (sample[:16],)])
        g_lc = graph_of(words_listcomp)
        assert 'VirtualRangeIter' in g_lc and 'BytesSliceToInt' in g_lc, g_lc
        assert 'GetIter' not in g_lc and 'BytesSlice ' not in g_lc, g_lc
        assert words_listcomp(sample) == [int.from_bytes(sample[i:i + 4], 'big') for i in range(0, 32, 4)]

        drive(squares_dictcomp, [(10,), (12,)])
        g_dc = graph_of(squares_dictcomp)
        assert 'VirtualRangeIter' in g_dc and 'GetIter' not in g_dc, g_dc
        assert squares_dictcomp(8) == {0: 0, 2: 4, 4: 16, 6: 36}

        drive(shadowed_listcomp, [([1, 2, 3, 4, 5, 6], 2), ([10, 20, 30, 40], 2)])
        g_sh = graph_of(shadowed_listcomp)
        assert 'VirtualRangeIter' in g_sh and 'GetIter' not in g_sh, g_sh
        # Mid-comprehension deopt (float element) must finish comprehension AND restore outer `i == 999`.
        assert shadowed_listcomp([1, 2, 3.5, 4, 5, 6], 2) == ([2, 4.5, 6], 999)
        # `step == 0` must deopt cleanly at `CALL range` and raise ValueError.
        with pytest.raises(ValueError, match='arg 3 must not be zero'):
            shadowed_listcomp([1, 2, 3], 0)

    check(words_listcomp, [(sample,), (sample[:8],)], [(b'',), (b'\x01\x02',)])
    check(squares_dictcomp, [(10,), (8,)], [(0,), (-3,)])
    check(
        shadowed_listcomp,
        [([1, 2, 3, 4, 5, 6], 2), ([10, 20, 30, 40], 2)],
        [([1, 2, 3.5, 4, 5, 6], 2), ([], 1), ([1, 2, 3], 0)],
    )


_PHILESS_MISSING: ta.Any = object()


class _PhilessJmpVal:
    __slots__ = ('a', 'b', 'c')

    def __init__(self, a: int, b: int, c: int) -> None:
        self.a = a
        self.b = b
        self.c = c

    def replace(
            self,
            *,
            a: ta.Any = _PHILESS_MISSING,
            b: ta.Any = _PHILESS_MISSING,
            c: ta.Any = _PHILESS_MISSING,
    ) -> _PhilessJmpVal:
        return _PhilessJmpVal(
            self.a if a is _PHILESS_MISSING else a,
            self.b if b is _PHILESS_MISSING else b,
            self.c if c is _PHILESS_MISSING else c,
        )


class _PhilessInlinedParent:
    __slots__ = ('_ja', '_jb', '_jc')

    def __init__(self, j: _PhilessJmpVal) -> None:
        self._ja = j.a
        self._jb = j.b
        self._jc = j.c

    @property
    def jmp(self) -> _PhilessJmpVal:
        return _PhilessJmpVal(self._ja, self._jb, self._jc)

    @jmp.setter
    def jmp(self, val: _PhilessJmpVal) -> None:
        if type(val) is not _PhilessJmpVal:
            raise TypeError('expected _PhilessJmpVal')
        self._ja = val.a
        self._jb = val.b
        self._jc = val.c


def test_pea_philess_cold_resumed_cut_inlined_setter() -> None:
    """
    Regression: when a spliced `@property.setter` (with a cold `if type(val) is not ...: raise TypeError`)
    mutates a virtual inline-expanded parent inside a loop, the join after the setter's cold `Resumed` has
    NO phis (all fields mutated in-place). PEA's `try_resumed_join_cut` must still cut the cold `Resumed`
    predecessor so the parent stays virtual (`AllocInstance=0`, `Resumed=0`, `BoxInt=0`, frameless), while
    preserving exact `TypeError` semantics on the cold exit.
    """

    def update_loop(n: int) -> int:
        p = _PhilessInlinedParent(_PhilessJmpVal(1, 2, 3))
        acc = 0
        for i in range(n):
            p.jmp = p.jmp.replace(a=i, b=i + 1)
            j = p.jmp
            acc += j.a + j.b + j.c
        return acc

    def update_dynamic(n: int, val: ta.Any) -> int:
        p = _PhilessInlinedParent(_PhilessJmpVal(1, 2, 3))
        acc = 0
        for i in range(n):
            p.jmp = val
            p.jmp = p.jmp.replace(a=i)
            j = p.jmp
            acc += j.a + j.b + j.c
        return acc

    with hir_session(threshold=2, direct_entries=True):
        md = drive(update_loop, [(10,), (20,)])
        g = graph_of(update_loop)
        assert md.get('frameless_offset') is not None, (md, g)
        assert 'AllocInstance' not in g, g
        assert 'VirtualRecord _PhilessInlinedParent' in g, g
        assert update_loop(10) == sum(i + (i + 1) + 3 for i in range(10))

        md2 = drive(update_dynamic, [(10, _PhilessJmpVal(4, 5, 6)), (20, _PhilessJmpVal(7, 8, 9))])
        assert md2.get('frameless_offset') is not None, md2
        with pytest.raises(TypeError, match='expected _PhilessJmpVal'):
            update_dynamic(5, 'wrong')

    check(update_loop, [(6,), (10,)], [(0,)])
    check(update_dynamic, [(6, _PhilessJmpVal(1, 2, 3))], [(0, _PhilessJmpVal(1, 2, 3)), (5, 'wrong')])


def test_pea_nested_virtual_tuple_aborted_inner_no_uaf() -> None:
    """
    Regression (bonus PEA VirtualTuple UAF): when a nested virtual `AllocInstance` (`HeapBox`) is captured with
    `stolen=False` into a virtual `BuildTuple` and the inner `HeapBox` later aborts during finalize while the
    outer `BuildTuple` stayed active, PEA must couple the outer container to the inner `vid` (re-running with
    `HeapBox` skipped so a real `Dup` capture keeps `HeapBox` alive across the spliced `Release`) instead of
    emitting `Release(v62)` followed by `Dup(v62)` / `LoadField(v62)` on freed memory.
    """

    class HeapBox:
        def __init__(self, v: int) -> None:
            if v < -999999:
                v = 0
            self.v = v

    def make_t(n: int) -> tuple[tuple[int, HeapBox], ...]:
        b = HeapBox(n * 3 + 1)
        return ((1, b),)

    def walrus_ret_val(n: int) -> int:
        t: ta.Any = make_t(n)
        return (t[0][1], (t := None))[0].v

    def walrus_ret_box(n: int) -> HeapBox:
        t: ta.Any = make_t(n)
        return (t[0][1], (t := None))[0]

    with hir_session(threshold=2):
        drive(make_t, [(1,), (2,)])
        drive(walrus_ret_val, [(1,), (2,)])
        drive(walrus_ret_box, [(1,), (2,)])
        for i in range(100, 120):
            assert walrus_ret_val(i) == i * 3 + 1
            b = walrus_ret_box(i)
            _churn = [HeapBox(-k) for k in range(4)]
            assert isinstance(b, HeapBox) and b.v == i * 3 + 1 and len(_churn) == 4

    check(walrus_ret_val, [(1,), (2,)], [(100,), (105,)])
    check(lambda n: walrus_ret_box(n).v, [(1,), (2,)], [(100,), (105,)])


class _S2BaseSlot:
    __slots__ = ('tag',)
    tag: int


class _S2InlineNode(_S2BaseSlot):
    def __init__(self, a: ta.Any, b: ta.Any, c: ta.Any) -> None:
        self.a = a + 1
        self.b = b
        self.c = c
        self.tag = a + b

    def score(self, mult: int) -> int:
        return self.a * mult + self.b - self.c


class _S2OrderBox:
    def __init__(self, x: int, y: int, z: int) -> None:
        self.x = x
        self.y = y
        self.z = z


class _S2CustomEq:
    __hash__ = None  # type: ignore[assignment]

    def __init__(self, val: int, *, boom: bool = False) -> None:
        self.val = val
        self.boom = boom
        self.calls = 0

    def __eq__(self, other: object) -> bool:
        self.calls += 1
        if self.boom:
            raise RuntimeError('eq boom')
        if isinstance(other, _S2CustomEq):
            return self.val == other.val
        return NotImplemented


def test_s2_build_tuple_contains_and_inline_values_virtual_record() -> None:
    """
    S2 PEA widening:
    1. `BuildTuple@Contains` (`x in (a, b, ...)` / `not in`, len <= 4): eliminates `BuildTuple`, stays frameless,
       preserves Python identity-first semantics (`NaN in (nan,) == True`, custom `__eq__` short-circuit & cold
       deopt fallback), unboxed int/float elements, and `t in t`.
    2. Inline-values `VirtualRecord` (`AllocDesc` with `Py_TPFLAGS_INLINE_VALUES`): eliminates non-slotted
       `AllocInstance` across cold snapshots/spliced methods, preserves exact `list(obj.__dict__.keys())` insertion
       order after cold deopt (including re-assignment and mixed slot + inline subclasses), refuses to merge
       branches with differing attribute insertion order, and works in the non-deopt-VM lowering fallback too.
    """

    def in_str_tuple(needle: ta.Any, a: str, b: str, c: str) -> tuple[bool, bool]:
        return (needle in (a, b, c), needle not in (a, b))

    def in_any_tuple(needle: ta.Any, a: ta.Any, b: ta.Any) -> bool:
        return needle in (a, b)

    def in_unboxed_tuple(needle: ta.Any, n: int) -> bool:
        i = n + 1
        j = n + 2
        return needle in (i, j, None)

    def in_single_str(needle: ta.Any, a: str) -> bool:
        return needle in (a,)  # noqa: FURB171

    def in_self_tuple(a: int, b: int) -> bool:
        t = (a, b)
        return t in t  # noqa: PLR0124

    def use_inline_node(x: int, y: int, z: int, mult: int, bail: bool) -> ta.Any:
        n = _S2InlineNode(x, y, z)
        if bail:
            # Cold path returning the materialized instance (exercises deferred mat with slot + inline_obj)
            return n
        return n.score(mult) + n.tag

    def deopt_insertion_order(a: int, b: int, c: int, trigger: ta.Any) -> tuple[list[str], tuple[int, int, ta.Any]]:
        # Class split keys are `('x', 'y', 'z')`, but this path assigns `z`, `x`, `y`, then reassigns `z`.
        # Reassignment must keep `'z'` first: `['z', 'x', 'y']`!
        o = _S2OrderBox.__new__(_S2OrderBox)
        o.z = c
        o.x = a
        o.y = b
        o.z = c * 10
        # Guard on `trigger`: hot path passes `int`, cold path passes `str` -> deopts with `VirtualRecord(o)`!
        total = o.x + o.y + o.z + (trigger + 1)
        return (list(o.__dict__.keys()), (o.x, o.y, total))

    def deopt_branch_order(flag: bool, trigger: ta.Any) -> list[str]:
        o = _S2OrderBox.__new__(_S2OrderBox)
        if flag:
            o.x = 1
            o.y = 2
        else:
            o.y = 2
            o.x = 1
        _ = trigger + 1
        return list(o.__dict__.keys())

    # Seed `_S2OrderBox` inline keys in canonical `('x', 'y', 'z')` order before JIT compilation.
    _seed_box = _S2OrderBox(1, 2, 3)
    assert list(_seed_box.__dict__.keys()) == ['x', 'y', 'z']

    with hir_session(threshold=2, direct_entries=True):
        drive(in_str_tuple, [('b', 'a', 'b', 'c'), ('z', 'a', 'b', 'c')], until=in_str_tuple)
        drive(in_any_tuple, [('x', 'a', 'x'), (1, 'a', 2)], until=in_any_tuple)
        drive(in_unboxed_tuple, [(5, 4), (None, 4), ('no', 4)], until=in_unboxed_tuple)
        drive(in_single_str, [('a', 'a'), ('b', 'a')], until=in_single_str)
        drive(in_self_tuple, [(1, 2), (3, 4)], until=in_self_tuple)
        drive(use_inline_node, [(2, 3, 1, 5, False), (4, 5, 2, 3, False)], until=use_inline_node)
        drive(deopt_insertion_order, [(1, 2, 3, 10), (4, 5, 6, 20)], until=deopt_insertion_order)
        drive(deopt_branch_order, [(True, 1), (False, 2)], until=deopt_branch_order)
        assert wait_jit_idle()

        # Verify S2a eliminations + frameless preservation (`return (..., ...)` leaves 1 returned BuildTuple)
        g_str = graph_of(in_str_tuple)
        assert g_str.count('BuildTuple') == 1 and 'Contains' not in g_str, g_str
        assert (api.get_compiled_metadata(in_str_tuple.__code__) or {}).get('frameless_offset') is not None

        g_any = graph_of(in_any_tuple)
        assert 'BuildTuple' not in g_any and 'Contains' not in g_any, g_any

        g_unb = graph_of(in_unboxed_tuple)
        assert 'BuildTuple' not in g_unb and 'Contains' not in g_unb, g_unb

        g_one = graph_of(in_single_str)
        assert 'BuildTuple' not in g_one and 'Contains' not in g_one, g_one

        # Verify S2b inline-values VirtualRecord elimination
        g_inl = graph_of(use_inline_node)
        assert 'VirtualRecord _S2InlineNode' in g_inl, g_inl
        assert (api.get_compiled_metadata(use_inline_node.__code__) or {}).get('frameless_offset') is not None

        g_ord = graph_of(deopt_insertion_order)
        assert 'VirtualRecord _S2OrderBox' in g_ord, g_ord

        # 1. S2a semantic edge cases
        assert in_str_tuple('a', 'a', 'b', 'c') == (True, False)
        assert in_str_tuple('c', 'a', 'b', 'c') == (True, True)
        assert in_str_tuple('z', 'a', 'b', 'c') == (False, True)
        assert in_single_str('hi', 'hi') is True
        assert in_single_str(123, 'hi') is False
        assert in_unboxed_tuple(5, 4) is True
        assert in_unboxed_tuple(6, 4) is True
        assert in_unboxed_tuple(None, 4) is True
        assert in_unboxed_tuple(99, 4) is False
        assert in_self_tuple(1, 2) is False

        # Identity-first NaN & custom `__eq__`
        nan = float('nan')
        assert in_any_tuple(nan, nan, 1) is True
        assert in_any_tuple(nan, 1, nan) is True
        assert in_any_tuple(nan, float('nan'), 1) is False

        boom_obj = _S2CustomEq(7, boom=True)
        # Identity-first match must NOT call `__eq__`!
        assert in_any_tuple(boom_obj, boom_obj, 'other') is True
        assert boom_obj.calls == 0
        # Non-identical custom `__eq__` must deopt cleanly and invoke Python `__eq__`!
        eq_a, eq_b = _S2CustomEq(42), _S2CustomEq(42)
        assert in_any_tuple(eq_a, 'nope', eq_b) is True
        assert eq_a.calls + eq_b.calls >= 1
        with pytest.raises(RuntimeError, match='eq boom'):
            in_any_tuple(_S2CustomEq(7), boom_obj, 'x')

        # 2. S2b inline-values + slot VirtualRecord materialization & exact insertion order
        assert use_inline_node(2, 3, 1, 5, False) == ((2 + 1) * 5 + 3 - 1) + (2 + 3)
        mat_node = use_inline_node(7, 8, 9, 2, True)
        assert isinstance(mat_node, _S2InlineNode)
        assert (mat_node.tag, mat_node.a, mat_node.b, mat_node.c) == (15, 8, 8, 9)
        assert list(mat_node.__dict__.keys()) == ['a', 'b', 'c']

        # Force cold deopt at `trigger + 1` (by passing a float) and inspect materialized `o.__dict__` key order!
        keys_ord, vals_ord = deopt_insertion_order(1, 2, 3, 10.5)
        assert keys_ord == ['z', 'x', 'y']
        assert vals_ord == (1, 2, 1 + 2 + 30 + 11.5)

        # Cross-branch differing insertion order must NOT merge incorrectly!
        assert deopt_branch_order(True, 1.5) == ['x', 'y']
        assert deopt_branch_order(False, 1.5) == ['y', 'x']

    check(in_str_tuple, [('a', 'a', 'b', 'c')], [('z', 'a', 'b', 'c')])
    check(deopt_insertion_order, [(1, 2, 3, 10)], [(4, 5, 6, 1.5)])
    check(deopt_branch_order, [(True, 1), (False, 2)], [(True, 1.5), (False, 1.5)])

    # Verify non-deopt-VM lowering fallback (`_materialize_vr_alloc_stores` in `virtuals.py`) compiles cleanly!
    from ... import _rt  # noqa: PLC0415
    from ...symbols import SymbolTable  # noqa: PLC0415
    from ..ir.ops import VirtualRecord  # noqa: PLC0415
    from ..lowering.inputs import LowerOptions  # noqa: PLC0415
    from ..lowering.inputs import LowerTarget  # noqa: PLC0415
    from ..lowering.mirlowering import Lowerer  # noqa: PLC0415
    from ..runtime.compiling import Inputs  # noqa: PLC0415
    from ..runtime.compiling import build_graph  # noqa: PLC0415
    from ..runtime.compiling import plan_sites  # noqa: PLC0415
    from ..runtime.tiers import OPTIMIZING  # noqa: PLC0415
    from ..testing import record  # noqa: PLC0415

    with hir_session(threshold=2):
        prof = record(deopt_insertion_order, [(1, 2, 3, 10), (4, 5, 6, 20)])
        no_vm_helpers = SymbolTable({k: v for k, v in _rt.get_helper_addrs().items() if k != 'hir_deopt_vm'})
        g_d = deopt_insertion_order.__globals__
        b_d = deopt_insertion_order.__builtins__  # type: ignore[attr-defined,unused-ignore]
        sp_fb = plan_sites(deopt_insertion_order.__code__, prof, global_dicts=(id(g_d), id(b_d)))
        g_fb = build_graph(
            deopt_insertion_order.__code__,
            Inputs(
                tier=OPTIMIZING,
                profile=prof,
                dicts=(g_d, b_d),
                site_plans=sp_fb,
            ),
        )
        vrs_fb = [op for blk in g_fb.blocks for op in blk.ops if isinstance(op, VirtualRecord)]
        assert vrs_fb and all(k == 'inline_obj' for _, k, _ in vrs_fb[0].alloc_stores), vrs_fb
        assert [a for _, _, a in vrs_fb[0].alloc_stores] == ['z', 'x', 'y'], vrs_fb[0].alloc_stores
        lo_fb = Lowerer(
            LowerTarget(
                graph=g_fb,
                code=deopt_insertion_order.__code__,
                helpers=no_vm_helpers,
                name='s2_no_vm_fb',
            ),
            LowerOptions(site_plans=sp_fb),
        )
        assert not lo_fb._assets.use_deopt_vm  # noqa: SLF001
        mir_fb = lo_fb.lower()
        assert mir_fb is not None
        mir_fb.dispose()
        g_fb.dispose()


_S2_G_BASE = 100
_S2_G_A = 1
_S2_G_B = 2
_S2_G_C = 3
_S2_G_D = 4


def test_s2_pea_loop_rebound_inline_record_and_generic_exact_box() -> None:
    """
    Regressions found during full benchmark & cross-arch verification of S2:
    1. Loop-rebound inline-values `AllocDesc` (`_detect_new_rebound_local` must iterate `first_fields`, not the
       structured `fields_layout_key` tuple `(inline_order, other_keys)`).
    2. `cleanup_dead_unwrapped_boxes` / `cleanup_scalar_box_loads` must preserve `Box*` ops referenced in exact
       `FrameState`s (`Generic` / `observed=True` `Release`), `e.local is not None` entries, `Leave` states, and
       `callee.ctor_inst` (e.g., `op in (G_BASE + G_A, G_BASE + G_B)` with unwatched `Generic LOAD_GLOBAL`).
    """

    import dataclasses as std_dc  # noqa: PLC0415

    from ...targets import Target  # noqa: PLC0415
    from ..runtime.compiling import generate  # noqa: PLC0415
    from ..runtime.compiling import made_from  # noqa: PLC0415
    from ..runtime.compiling import plan_sites  # noqa: PLC0415
    from ..runtime.tiers import OPTIMIZING  # noqa: PLC0415

    @std_dc.dataclass(frozen=True)
    class Money:
        cents: int
        currency: str

        def __post_init__(self) -> None:
            if self.cents < 0:
                raise ValueError('negative')

        def plus(self, other: Money) -> Money:
            if other.currency != self.currency:
                raise ValueError('currency')
            return Money(self.cents + other.cents, self.currency)

    def sum_money(items: tuple[Money, ...]) -> Money:
        acc = Money(0, 'EUR')
        for m in items:
            acc = acc.plus(m)
        return acc

    def check_unwatched_tuple_contains(a0: int, op: int) -> bool:
        if op in (_S2_G_BASE + _S2_G_A, _S2_G_BASE + _S2_G_B):
            return True
        if op in (_S2_G_BASE + _S2_G_C, _S2_G_BASE + _S2_G_D):
            return False
        return a0 == 1

    sample = (Money(100, 'EUR'), Money(250, 'EUR'), Money(50, 'EUR'))

    with hir_session(threshold=2, direct_entries=True):
        drive(sum_money, [(sample,), ((Money(10, 'EUR'),),)], until=sum_money)
        drive(
            check_unwatched_tuple_contains,
            [(i & 1, _S2_G_BASE + (i % 6)) for i in range(12)],
            until=check_unwatched_tuple_contains,
        )
        assert wait_jit_idle()

        md_sum = api.get_compiled_metadata(sum_money.__code__)
        assert md_sum is not None and md_sum.get('tier') == 'optimizing', md_sum
        assert sum_money(sample) == Money(400, 'EUR')
        assert sum_money(()) == Money(0, 'EUR')
        with pytest.raises(ValueError, match='currency'):
            sum_money((Money(10, 'EUR'), Money(5, 'USD')))

        md_chk = api.get_compiled_metadata(check_unwatched_tuple_contains.__code__)
        assert md_chk is not None and md_chk.get('tier') == 'optimizing', md_chk
        made = made_from(md_chk)
        # Replacing `site_plans` without `global_dicts` leaves `LOAD_GLOBAL` as `Generic` while `BINARY_OP +` stays
        # `IntBinary` + `BoxInt` feeding `BuildTuple@Contains`, matching `x/hirarch.py`.
        made_unwatched = std_dc.replace(
            made,
            tier=OPTIMIZING,
            site_plans=plan_sites(check_unwatched_tuple_contains.__code__, made.profile),
        )
        for arch in ('amd64', 'arm64'):
            gen = generate(check_unwatched_tuple_contains.__code__, made_unwatched, target=Target(arch, 'linux'))
            assert len(gen.machine) > 0, arch

        for i in range(6):
            got = check_unwatched_tuple_contains(i & 1, _S2_G_BASE + i)
            want = True if i in (1, 2) else False if i in (3, 4) else (i & 1) == 1
            assert got is want

    check(sum_money, [(sample,)], [((Money(7, 'EUR'), Money(8, 'EUR')),), ((),)])
    check(
        check_unwatched_tuple_contains,
        [(0, _S2_G_BASE + 1), (1, _S2_G_BASE + 5)],
        [(0, _S2_G_BASE + 3), (1, _S2_G_BASE + 0)],
    )


def test_pea_deferred_call_record_unchecked_under_monitoring_contention() -> None:
    """
    Deferred PEA materialization of a dict-backed `CallRecord` (`_emit_mat_record`) must emit `unchecked=True`
    (`ll_alloc_dataclass_unchecked`, OOM-only) rather than a guarded `CallRecord` wired to `safe_mat_state()`'s empty
    OOM-only `FrameState`. Otherwise `ll_code_local_monitors_active`'s non-blocking `mutex_trylock` contention on
    `__init__.__code__` (once `_co_monitoring` is allocated) deopts through an empty operand stack and segfaults
    `_PyEval_EvalFrameDefault`.
    """

    import sys  # noqa: PLC0415
    import threading  # noqa: PLC0415

    from ...targets import Target  # noqa: PLC0415
    from ..runtime.compiling import generate  # noqa: PLC0415
    from ..runtime.compiling import made_from  # noqa: PLC0415

    src = (
        'import dataclasses\n'
        '@dataclasses.dataclass\n'
        'class Vec:\n'
        '    x: float\n'
        '    y: float\n'
        'def checked_add(a, b):\n'
        '    assert isinstance(a, Vec)\n'
        '    if b < 0:\n'
        '        raise ValueError(b)\n'
        '    return Vec(a.x + b, a.y + b)\n'
        'def call_checked(a, b, depth):\n'
        '    if depth == 0:\n'
        '        return checked_add(a, b)\n'
        '    return call_checked(a, b, depth - 1)\n'
    )
    ns: dict[str, ta.Any] = {}
    exec(compile(src, '<pea-call-record-unchecked>', 'exec'), ns)  # noqa: S102
    vec_cls = ns['Vec']
    checked_add = ns['checked_add']
    call_checked = ns['call_checked']

    with hir_session(threshold=2, direct_entries=True):
        drive(checked_add, [(vec_cls(1.0, 2.0), 3.0)], until=checked_add)
        drive(call_checked, [(vec_cls(1.0, 2.0), 3.0, 6)], until=call_checked)
        assert wait_jit_idle()

        g_cc = graph_of(call_checked)
        assert 'CallRecord dataclass' in g_cc and 'unchecked' in g_cc, g_cc

        # Cross-arch (`amd64` + `arm64`, linux + darwin) lowering check.
        md = api.get_compiled_metadata(call_checked.__code__)
        assert md is not None and md.get('frameless_offset') is not None, md
        made = made_from(md, dicts=(call_checked.__globals__, call_checked.__builtins__))
        for arch, plat in (('amd64', 'linux'), ('arm64', 'darwin')):
            gen = generate(call_checked.__code__, made, target=Target(arch, plat), direct_entries=True)
            assert len(gen.machine) > 0, (arch, plat)

        # Allocate `_co_monitoring` on `Vec.__init__.__code__` and `call_checked.__code__` via sys.monitoring,
        # then hammer 8 concurrent threads to exercise `ll_code_local_monitors_active` `mutex_trylock` contention.
        mon = sys.monitoring
        tool = mon.PROFILER_ID
        mon.use_tool_id(tool, 'paal-pea-cr-contention')
        try:
            mon.register_callback(tool, mon.events.PY_START, lambda code, off: None)
            mon.set_events(tool, mon.events.PY_START)
            assert call_checked(vec_cls(1.0, 2.0), 1.0, 6) == vec_cls(2.0, 3.0)
        finally:
            mon.set_events(tool, 0)
            mon.register_callback(tool, mon.events.PY_START, None)
            mon.free_tool_id(tool)

        errors: list[BaseException] = []
        barrier = threading.Barrier(8)

        def worker(k: int) -> None:
            try:
                barrier.wait(timeout=10.0)
                for i in range(500):
                    out = call_checked(vec_cls(float(k), float(i)), 1.0, 6)
                    if out != vec_cls(float(k) + 1.0, float(i) + 1.0):
                        errors.append(AssertionError((k, i, out)))
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(k,)) for k in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not errors, errors[:5]


class _M3SlotCtor:
    __slots__ = ('a', 'b')

    def __init__(self, log: list[int], a: int, b: ta.Any) -> None:
        self.a = a
        log.append(a)
        self.b = b + 1

    def adjust(self, k: int) -> int:
        if k > 0:
            self.a += k
            return self.a
        if k < 0:
            self.b -= k
            return self.b
        return self.a + self.b


class _M3InlineCtor:
    def __init__(self, log: list[int], a: int, b: ta.Any) -> None:
        self.a = a
        log.append(a)
        if a < 0:
            raise ValueError(a)
        self.b = b + 1

    def adjust(self, k: int) -> int:
        if k > 0:
            self.a += k
            return self.a
        return self.a + self.b


class _M3TrackDel:
    log: ta.ClassVar[list[str]] = []

    def __init__(self, tag: str) -> None:
        self.tag = tag

    def __del__(self) -> None:
        self.log.append(f'del:{self.tag}')


class _M3Holder:
    def __init__(self, item: object, n: int) -> None:
        self.item = item
        self.n = n


def test_m3_pea_ctor_resumed_cuts_and_partial_escape_dtor_caps() -> None:
    """
    M3 PEA widening:
    1. Virtual `cf.ctor_inst` across non-rewind-clean spliced `__init__` (`!init_rewind_clean` via side effect/guard
       mid-init), both slotted and inline-values (`__dict__`), preserving `self is ctor_inst` identity, exact
       `__dict__` order, exception unwind, and zero leaks on cold/Forcing deopt.
    2. Multi-return value-returning spliced methods (`len(b_join.preds) >= 3`, `len(b_join.phis) == 1`) cut cold
       `Resumed` blocks to `Leave` cleanly without re-flushing stale pre-call virtual locals.
    3. Partial-escape `dtor_caps`: objects capturing potentially-finalizable fields can still be partially
       scalar-replaced when every normal path either releases at `rel_blks` or materializes into a heap object
       holding every live capture (`rc >= 2 -> rc >= 1`), preserving exact `__del__` ordering on both paths.
    """

    def run_slot_ctor(a: int, b: ta.Any, k: int) -> tuple[int, list[int]]:
        log: list[int] = []
        obj = _M3SlotCtor(log, a, b)
        res = obj.adjust(k)
        return res + obj.a + obj.b, log

    def run_inline_ctor(a: int, b: ta.Any, k: int, escape: bool) -> tuple[ta.Any, list[int]]:
        log: list[int] = []
        obj = _M3InlineCtor(log, a, b)
        res = obj.adjust(k)
        if escape:
            return (obj.a, obj.b, list(obj.__dict__.keys()), res), log
        return res + obj.a + obj.b, log

    def partial_escape_holder(flag: bool, tag: str, n: int) -> tuple[ta.Any, list[str]]:
        _M3TrackDel.log.clear()
        h = _M3Holder(_M3TrackDel(tag), n)
        val = h.n + 10
        if flag:
            _M3TrackDel.log.append('escape')
            return h, list(_M3TrackDel.log)
        del h
        _M3TrackDel.log.append('after')
        return val, list(_M3TrackDel.log)

    def partial_escape_tuple(flag: bool, tag: str, n: int) -> tuple[ta.Any, list[str]]:
        _M3TrackDel.log.clear()
        t = (_M3TrackDel(tag), n + 5)
        if flag:
            _M3TrackDel.log.append('escape')
            return t, list(_M3TrackDel.log)
        v = t[1]
        del t
        _M3TrackDel.log.append('after')
        return v, list(_M3TrackDel.log)

    with hir_session(threshold=2, direct_entries=True):
        drive(run_slot_ctor, [(3, 10, 2), (4, 20, -1), (5, 30, 0)], until=run_slot_ctor)
        drive(run_inline_ctor, [(3, 10, 2, False), (4, 20, -1, False)], until=run_inline_ctor)
        drive(partial_escape_holder, [(False, 'a', 7), (True, 'b', 8)], until=partial_escape_holder)
        drive(partial_escape_tuple, [(False, 'c', 7), (True, 'd', 8)], until=partial_escape_tuple)
        assert wait_jit_idle()

        g_slot = graph_of(run_slot_ctor)
        assert 'AllocInstance' not in g_slot and 'VirtualRecord' in g_slot, g_slot

        g_inl = graph_of(run_inline_ctor)
        assert 'AllocInstance' not in g_inl and 'VirtualRecord' in g_inl, g_inl

        # Hot paths + forced mid-`__init__` deopt (float `b`) + exception inside `__init__` (`a < 0`).
        assert run_slot_ctor(3, 10, 2) == (5 + 5 + 11, [3])
        assert run_slot_ctor(3, 10.5, 2) == (5 + 5 + 11.5, [3])
        assert run_slot_ctor(4, 20, -3) == (24 + 4 + 24, [4])

        assert run_inline_ctor(3, 10, 2, False) == (5 + 5 + 11, [3])
        assert run_inline_ctor(3, 10.5, 2, True) == ((5, 11.5, ['a', 'b'], 5), [3])
        with pytest.raises(ValueError, match='-7'):
            run_inline_ctor(-7, 10, 2, False)

        # Partial-escape `__del__` exact ordering on both escaping and non-escaping branches.
        val_h, log_h = partial_escape_holder(False, 'hot', 7)
        assert val_h == 17 and log_h == ['del:hot', 'after'], (val_h, log_h)

        obj_h, log_esc_h = partial_escape_holder(True, 'esc', 9)
        assert isinstance(obj_h, _M3Holder) and obj_h.n == 9 and log_esc_h == ['escape']
        assert _M3TrackDel.log == ['escape']
        del obj_h
        assert _M3TrackDel.log == ['escape', 'del:esc']

        val_t, log_t = partial_escape_tuple(False, 'thot', 4)
        assert val_t == 9 and log_t == ['del:thot', 'after'], (val_t, log_t)

        tup_e, log_esc_t = partial_escape_tuple(True, 'tesc', 6)
        assert isinstance(tup_e, tuple) and tup_e[1] == 11 and log_esc_t == ['escape']
        assert _M3TrackDel.log == ['escape']
        del tup_e
        assert _M3TrackDel.log == ['escape', 'del:tesc']

    check(run_slot_ctor, [(3, 10, 2), (4, 20, -1), (5, 30, 0)], [(3, 10.5, 2)])
    check(run_inline_ctor, [(3, 10, 2, False), (4, 20, -1, True)], [(3, 10.5, 2, True), (-1, 10, 0, False)])
    check(
        lambda flag, n: partial_escape_holder(flag, 'chk', n)[1],
        [(False, 7), (True, 8)],
    )
    check(
        lambda flag, n: partial_escape_tuple(flag, 'chk', n)[1],
        [(False, 7), (True, 8)],
    )


def test_pea_merged_virtual_phi_preserves_aliasing_and_identity() -> None:
    """
    Regression: PEA `_try_merge_compatible_virtual_phi`, `_merge_locals`, and `_try_merge_nullable_phi` must not
    create fresh merged virtuals (or overwrite a branch-surviving virtual) when any source virtual can still be
    reached independently via another local/SSA alias after the merge.
    """

    class _Box:
        def __init__(self, x: int) -> None:
            self.x = x

    def dict_phi_mutation(flag: int) -> int:
        a = {'k': 1}
        b = {'k': 2}
        d = a if flag else b
        d['k'] = -999
        return a['k']

    def obj_phi_mutation(flag: int) -> int:
        a = _Box(1)
        b = _Box(2)
        o = a if flag else b
        o.x = -999
        return a.x

    def list_phi_identity(flag: int) -> bool:
        a = [1, 2]
        b = [3, 4]
        xs = a if flag else b
        return xs is a

    def tuple_phi_identity(flag: int) -> bool:
        a = (1, 2)
        b = (3, 4)
        t = a if flag else b
        return t is a

    def nullable_dict_phi_mutation(flag: int) -> int:
        a = {'k': 1}
        d = a if flag else None
        if d is not None:
            d['k'] = -999
        return a['k']

    def nullable_clobbers_common_box(flag: int) -> int:
        a = _Box(1)
        if flag:
            p: _Box | None = a
        else:
            p = None
            a.x = 42
        return a.x + (p.x if p is not None else 0)

    def two_phis_sharing_arm(flag: int) -> tuple[int, int]:
        if flag:
            x = _Box(1)
            y = x
        else:
            x = _Box(2)
            y = _Box(3)
        x.x = 99
        return (x.x, y.x)

    check(dict_phi_mutation, [(1,), (0,)], [(1,), (0,)])
    check(obj_phi_mutation, [(1,), (0,)], [(1,), (0,)])
    check(list_phi_identity, [(1,), (0,)], [(1,), (0,)])
    check(tuple_phi_identity, [(1,), (0,)], [(1,), (0,)])
    check(nullable_dict_phi_mutation, [(1,), (0,)], [(1,), (0,)])
    check(nullable_clobbers_common_box, [(1,), (0,)], [(1,), (0,)])
    check(two_phis_sharing_arm, [(1,), (0,)], [(1,), (0,)])


def test_pea_edge_materialization_reconciles_merged_and_clobbers_half_virtual() -> None:
    """
    Regression (BUG-42):
    - When `_merge_ir_phi` or `_merge_locals` edge-materializes a virtual object already present in
      `merged.objects`, `merge_predecessors` must reconcile `merged.objects` and all Phis/locals on the updated
      predecessor states (and flush all locals bound to that `vid`, not only a single `lidx`).
    - Clobbering calls and direct heap-mutating non-clobbering ops (`StoreField`, `StoreMember`, list/dict writes)
      must reject/invalidate mutable `half_virtual` and `escaped` objects' cached fields.
    """

    class _SlottedBox:
        __slots__ = ('a', 'b')

        def __init__(self, a: int, b: int) -> None:
            self.a = a
            self.b = b

    @pdc.dataclass(slots=True)
    @pdc.class_options(no_gc=True, unboxed=True)
    class _UnboxedBox:
        x: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')

    esc_sink: list[_SlottedBox] = []

    def mutate_sink() -> None:
        if esc_sink:
            esc_sink[-1].a = 777

    def noop_call(v: int) -> int:
        return v + 1

    def aliased_phi_and_local_reconcile(flag: bool, n: int) -> int:
        b1 = _SlottedBox(n, 1)
        b2 = _SlottedBox(n + 2, 3)
        if flag:
            p = b1
            q = b1
        else:
            p = b2
            q = b1
        p.a = p.a + 10
        q.b = q.b + 5
        return b1.a + b1.b + b2.a + b2.b + p.a + q.b

    def half_virtual_clobbered_by_call(flag: bool, n: int) -> int:
        esc_sink.clear()
        b = _SlottedBox(n, 1)
        if flag:
            esc_sink.append(b)
        mutate_sink()
        return b.a + b.b

    def half_virtual_clobbered_by_store_field(flag: bool, other: _SlottedBox, n: int) -> int:
        b = _SlottedBox(n, 1)
        if flag:
            p = b
        else:
            p = other
        p.a = 999
        return b.a + b.b

    def half_virtual_clobbered_by_list_append(flag: bool, other: list[int]) -> int:
        xs = [1, 2, 3]
        if flag:
            p = xs
        else:
            p = other
        p.append(99)
        return len(xs) + xs[-1]

    def half_virtual_clobbered_by_dict_store(flag: bool, other: dict[str, int]) -> int:
        d = {'a': 1, 'b': 2}
        if flag:
            p = d
        else:
            p = other
        p['a'] = 999
        return d['a'] + d['b']

    def half_virtual_clobbered_by_store_member(flag: bool, other: _UnboxedBox) -> int:
        u = _UnboxedBox(x=1)
        if flag:
            p = u
        else:
            p = other
        p.x = 999
        return u.x

    def aliased_locals_across_call(n: int) -> int:
        a = _SlottedBox(n, 2)
        b = a
        k = noop_call(n)
        b.a = b.a + k
        return a.a + b.b

    def _aliased_gen(n: int) -> ta.Generator[int, int, int]:
        a = _SlottedBox(n, 2)
        b = a
        x = yield a.a
        b.a = b.a + x
        return a.a + b.b

    def aliased_locals_across_yield(n: int) -> int:
        g = _aliased_gen(n)
        first = next(g)
        try:
            g.send(10)
        except StopIteration as si:
            return first + int(si.value)
        return -1

    check(aliased_phi_and_local_reconcile, [(True, 5), (False, 7)], [(True, 0), (False, 0)])
    check(half_virtual_clobbered_by_call, [(True, 5), (False, 7)], [(True, 0)])
    check(
        half_virtual_clobbered_by_store_field,
        [lambda: (True, _SlottedBox(0, 0), 5), lambda: (False, _SlottedBox(0, 0), 7)],
    )
    check(half_virtual_clobbered_by_list_append, [lambda: (True, [10]), lambda: (False, [10])])
    check(half_virtual_clobbered_by_dict_store, [lambda: (True, {'a': 0}), lambda: (False, {'a': 0})])
    check(half_virtual_clobbered_by_store_member, [lambda: (True, _UnboxedBox(x=0)), lambda: (False, _UnboxedBox(x=0))])
    check(aliased_locals_across_call, [(5,), (10,)], [(0,)])
    check(aliased_locals_across_yield, [(5,), (10,)], [(0,)])


def test_pea_pop_does_not_mutate_virtual_fields_when_slot_fold_bails() -> None:
    """
    When `_step_dict_pop` or `_step_call_c` (`list.pop`) tries to fold popping a nested virtual element whose
    `_emit_slot_read_fold` returns `False` (e.g. inner `ObjState` escaped with `mat_val=None`), the rule returns
    `None` so `_step_unhandled` materializes the outer container and runs the real pop. It must NOT mutate
    `ost.fields` before `_emit_slot_read_fold` succeeds, or the materialized container would already be missing
    the popped element!
    """

    from ...bytecode.decoding import decode  # noqa: PLC0415
    from ..ir.graphs import Block  # noqa: PLC0415
    from ..ir.graphs import Graph  # noqa: PLC0415
    from ..ir.graphs import Return  # noqa: PLC0415
    from ..ir.ops import BuildEmptyDict  # noqa: PLC0415
    from ..ir.ops import BuildList  # noqa: PLC0415
    from ..ir.ops import CallC  # noqa: PLC0415
    from ..ir.ops import Const  # noqa: PLC0415
    from ..ir.ops import DictPop  # noqa: PLC0415
    from ..passes.escape.pea.analysis import _Analyzer  # noqa: PLC0415
    from ..passes.escape.pea.model import DictDesc  # noqa: PLC0415
    from ..passes.escape.pea.model import FieldSlot  # noqa: PLC0415
    from ..passes.escape.pea.model import ListDesc  # noqa: PLC0415
    from ..passes.escape.pea.model import ObjState  # noqa: PLC0415
    from ..passes.escape.pea.model import VirtualState  # noqa: PLC0415
    from ..passes.escape.pea.stepcommon import PeaStepCtx  # noqa: PLC0415
    from ..passes.escape.pea.steprules_access import _step_call_c  # noqa: PLC0415
    from ..passes.escape.pea.steprules_access import _step_dict_pop  # noqa: PLC0415

    def _dummy() -> None:
        return None

    dec = decode(_dummy.__code__)
    b = Block(number=0)
    g = Graph(decoded=dec, nlocalsplus=0, entry=b)
    try:
        g.blocks.append(b)
        c_a = ta.cast(ta.Any, g.add(Const(obj='a', type=str)))
        c_b = ta.cast(ta.Any, g.add(Const(obj='b', type=str)))
        c_99 = ta.cast(ta.Any, g.add(Const(obj=99, type=int)))
        c_def = ta.cast(ta.Any, g.add(Const(obj='MISSING', type=str)))
        c_inner = ta.cast(ta.Any, g.add(BuildList(args=[], owned=(), type=list)))
        c_outer_d = ta.cast(ta.Any, g.add(BuildEmptyDict(type=dict)))
        c_outer_l = ta.cast(ta.Any, g.add(BuildList(args=[c_99, c_inner], owned=(False, False), type=list)))
        dp = ta.cast(DictPop, g.add(DictPop(args=[c_outer_d, c_b, c_def], has_default=True, type=object)))
        c_pop_fn = ta.cast(ta.Any, g.add(Const(obj=list.pop, type=type(list.pop))))
        lp = ta.cast(
            CallC,
            g.add(CallC(args=[c_pop_fn, c_outer_l], instr=dec.instrs[0], method=True, pure=False, type=object)),
        )
        b.ops.extend([c_a, c_b, c_99, c_def, c_inner, c_outer_d, c_outer_l, dp, c_pop_fn, lp])
        b.term = Return(value=dp, owned=True)

        ana = _Analyzer(g)
        st = VirtualState()
        st.objects[0] = ObjState(
            vid=0,
            desc=ListDesc(cls=list, alloc_op=c_inner, alloc_block=b, init_size=0),
            kind='escaped',
            fields=None,
            mat_val=None,
            clobbered=True,
        )
        st.objects[1] = ObjState(
            vid=1,
            desc=DictDesc(cls=dict, alloc_op=c_outer_d, alloc_block=b, init_size=0),
            kind='virtual',
            fields={
                ('d', ('str', 'a')): FieldSlot(val=c_99, owned=False, meta=c_a),
                ('d', ('str', 'b')): FieldSlot(val=c_inner, vid=0, owned=False, meta=c_b),
            },
            live_refs={c_outer_d},
        )
        st.aliases[c_outer_d] = 1
        st.objects[2] = ObjState(
            vid=2,
            desc=ListDesc(cls=list, alloc_op=c_outer_l, alloc_block=b, init_size=2),
            kind='virtual',
            fields={
                ('l', 0): FieldSlot(val=c_99, owned=False),
                ('l', 1): FieldSlot(val=c_inner, vid=0, owned=False),
            },
            live_refs={c_outer_l},
        )
        st.aliases[c_outer_l] = 2

        ctx = PeaStepCtx(ana.step, ana.cfg, ana.vtable, ana.tracker, ana.effects, b, st)
        assert _step_dict_pop(ctx, dp) is None
        assert st.objects[1].fields is not None
        assert ('d', ('str', 'b')) in st.objects[1].fields

        assert _step_call_c(ctx, lp) is None
        assert st.objects[2].fields is not None
        assert ('l', 1) in st.objects[2].fields
    finally:
        g.dispose()
