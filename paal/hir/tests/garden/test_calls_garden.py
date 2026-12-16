# ruff: noqa: S101
"""
Optimization Garden — Entries (`[FL]` frameless, `[UB]` unboxed), Splicing, Polymorphic PICs, Pure `CallC`, ABC Cache.
"""
import abc
import struct

from .helpers import assert_garden


##


class _Shape(abc.ABC):
    @abc.abstractmethod
    def area(self) -> int:
        raise NotImplementedError


class _Rect(_Shape):
    __slots__ = ('w', 'h')

    def __init__(self, w: int, h: int) -> None:
        self.w = w
        self.h = h

    @property
    def perimeter(self) -> int:
        return 2 * (self.w + self.h)

    def __len__(self) -> int:
        return self.w + self.h

    def area(self) -> int:
        return self.w * self.h


class _Square(_Shape):
    __slots__ = ('s',)

    def __init__(self, s: int) -> None:
        self.s = s

    def area(self) -> int:
        return self.s * self.s


class _CustomRegistered:
    __slots__ = ('v',)

    def __init__(self, v: int) -> None:
        self.v = v


_Shape.register(_CustomRegistered)


def _add_scaled(a: int, b: int) -> int:
    return a * 3 + b * 5


def test_garden_frameless_and_unboxed_entry_tiers() -> None:
    def caller(n: int) -> int:
        t = 0
        for i in range(n):
            t += _add_scaled(i, i + 1)
        return t

    assert_garden(
        _add_scaled,
        [(1, 2), (10, -3)],
        [(0, 0)],
        require_frameless=True,
        require_unboxed=True,
        forbid_ops=('BoxInt',),
    )
    assert_garden(
        caller,
        [(10,), (20,)],
        [(0,)],
        require_frameless=True,
        require_unboxed=True,
    )


def test_garden_ctor_property_and_dunder_len_splicing() -> None:
    def inspect_rect(w: int, h: int) -> int:
        r = _Rect(w, h)
        return r.perimeter + len(r)

    assert_garden(
        inspect_rect,
        [(3, 4), (10, 20)],
        [(0, 1)],
        forbid_ops=('AllocInstance', 'CallKnown', 'CallBound'),
        require_frameless=True,
    )


def test_garden_polymorphic_pic_dispatch() -> None:
    def total_area(shapes: list[_Shape]) -> int:
        t = 0
        for s in shapes:
            t += s.area()
        return t

    items: list[_Shape] = [_Rect(2, 3), _Square(4), _Rect(5, 6), _Square(7)]
    assert_garden(
        total_area,
        [(items,)],
        [([],), ([_Square(9)],)],
        forbid_ops=('Call',),
    )


def test_garden_pure_callc_and_frameless_list_clear() -> None:
    _st4 = struct.Struct('<4s')

    def check_prefix_and_clear(xs: list[int], s: str, buf: bytearray) -> bool:
        xs.clear()
        _st4.pack_into(buf, 0, b'abcd')
        return s.startswith('paal')

    assert_garden(
        check_prefix_and_clear,
        [lambda: ([1, 2, 3], 'paal_jit', bytearray(8)), lambda: ([], 'other', bytearray(8))],
        [lambda: ([9], 'paal', bytearray(4))],
        require_ops=('CallC',),
        require_frameless=True,
    )


def test_garden_isinstance_concrete_and_abc_cache() -> None:
    def count_shapes(items: list[object]) -> int:
        c = 0
        for x in items:
            if isinstance(x, _Rect):
                c += 1
            elif isinstance(x, _Shape):
                c += 2
        return c

    xs: list[object] = [_Rect(1, 2), _Square(3), _CustomRegistered(4), 99, 'hi']
    assert_garden(
        count_shapes,
        [(xs,)],
        [([],), ([_Rect(2, 2)],)],
        require_ops=('IsInstance abc-cached',),
    )


class _Acc:
    __slots__ = ('total',)

    def __init__(self) -> None:
        self.total = 0

    def add_loop(self, n: int) -> int:
        # Contains a loop so callers emit a direct frameless `CallKnown` instead of splicing.
        t = self.total
        for k in range(n):
            t += k
        self.total = t
        return t


def test_garden_frameless_has_self_from_container_and_phi() -> None:
    """
    `CallRules._has_self` uses `may_be_null` so method calls on receivers loaded from `list[i]` (`Item`),
    `dict[k]` (`DictItem`), or `Phi` keep unboxed integer locals live across frameless `CallKnown`
    (zero `MaterializeLocal` spills across the calls!).
    """

    def sum_via_list_and_phi(accs: list[_Acc], n: int) -> int:
        s = 0
        t = 1
        a0 = accs[0]
        a1 = accs[1]
        for i in range(n):
            dst = accs[i & 1]
            r1 = dst.add_loop(3)
            s += r1
            t += i
            other = a0 if (i & 1) == 0 else a1
            r2 = other.add_loop(2)
            s += r2
        return s + t

    assert_garden(
        sum_via_list_and_phi,
        [lambda: ([_Acc(), _Acc()], 6), lambda: ([_Acc(), _Acc()], 4)],
        [lambda: ([_Acc(), _Acc()], 0)],
        require_ops=('CallKnown',),
        forbid_ops=('MaterializeLocal',),
        require_frameless=True,
    )


class _GuardedPt:
    __slots__ = ('x', 'y')

    def __init__(self, x: int, y: int) -> None:
        if x < 0:
            raise ValueError('negative x')
        self.x = x
        self.y = y


def _depth_leaf(p: _GuardedPt) -> int:
    return p.x * 3 + p.y * 5


def _depth_4(p: _GuardedPt) -> int:
    return _depth_leaf(p) + 1


def _depth_3(p: _GuardedPt) -> int:
    return _depth_4(p) + 2


def _depth_2(p: _GuardedPt) -> int:
    return _depth_3(p) + 3


def _depth_1(p: _GuardedPt) -> int:
    return _depth_2(p) + 4


def _ext_work(n: int) -> int:
    # Two loops so `_ext_work` stays an out-of-line `CallKnown` callout inside `_non_escaping_callout_helper`.
    t = 0
    for i in range(n):
        for j in range(2):
            t += i + j
    return t


def _non_escaping_callout_helper(p: _GuardedPt) -> int:
    # Calls an uninlined external function without escaping `p`: PEA-aware splicing keeps `p` virtual!
    # Also includes a tiny local check so `pea_non_escaping_wrapper` (not `fl_wrapper`) is exercised.
    w = _ext_work(4)
    return w + p.x * 2 + p.y * 3


def test_garden_pea_aware_virtual_arg_inlining_and_pure_ctor_resumed_drop() -> None:
    """
    PEA-aware splicing keeps fresh allocations virtual across:
      1. Depth-5 virtual-arg helper chains (`_MAX_INLINE_DEPTH_VIRTUAL`),
      2. Single non-escaping callout helpers (`pea_non_escaping_wrapper`), and
      3. Pure guarded ctors whose error-only branches are dropped without a `Resumed` block.
    """

    def depth5_and_guarded_ctor(a: int, b: int) -> int:
        p = _GuardedPt(a, b)
        return _depth_1(p)

    assert_garden(
        depth5_and_guarded_ctor,
        [(10, 20), (3, 7)],
        [(0, 0), (-1, 5)],
        forbid_ops=('AllocInstance', 'CallKnown', 'Resumed', 'CheckBreaker'),
        require_frameless=True,
    )

    def non_escaping_callout(a: int, b: int) -> int:
        p = _GuardedPt(a, b)
        return _non_escaping_callout_helper(p)

    assert_garden(
        non_escaping_callout,
        [(10, 20), (3, 7)],
        [(0, 0), (-2, 4)],
        require_ops=('CallKnown',),
        forbid_ops=('AllocInstance',),
    )
