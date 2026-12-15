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
