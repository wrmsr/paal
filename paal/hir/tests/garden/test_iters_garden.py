# ruff: noqa: S101
"""
Optimization Garden - Virtual Iterators (`range`, sequences, slices, `enumerate`, `reversed`, `dict`, `set`, tuples).
"""
import array

from .helpers import assert_garden


##


def test_garden_virtual_range_iter_2arg_and_3arg() -> None:
    def sum_range(lo: int, hi: int, step: int) -> int:
        total = 0
        for i in range(lo, hi, step):
            total += i
        return total

    assert_garden(
        sum_range,
        [(0, 20, 1), (20, 0, -2), (5, 5, 1)],
        [(0, 0, 1), (10, -5, -3)],
        require_ops=('VirtualRangeIter',),
        forbid_ops=('GetIter',),
        require_frameless=True,
    )


def test_garden_virtual_seq_iters_list_tuple_str_bytes_array() -> None:
    def sum_list(xs: list[int]) -> int:
        t = 0
        for x in xs:
            t += x
        return t

    def sum_tuple(xs: tuple[int, ...]) -> int:
        t = 0
        for x in xs:
            t += x
        return t

    def sum_str_ord(s: str) -> int:
        t = 0
        for ch in s:
            t += ord(ch)
        return t

    def sum_bytes(b: bytes) -> int:
        t = 0
        for x in b:
            t += x
        return t

    def sum_array(a: array.array) -> int:
        t = 0
        for x in a:
            t += x
        return t

    assert_garden(
        sum_list, [([1, 2, 3, 4],), ([],)], [([10],)],
        require_ops=('VirtualSeqIter',), forbid_ops=('GetIter',),
    )
    assert_garden(
        sum_tuple, [((1, 2, 3, 4),), ((),)], [((9,),)],
        require_ops=('VirtualSeqIter',), forbid_ops=('GetIter',),
    )
    assert_garden(
        sum_str_ord, [('hello',), ('',)], [('abc',), ('caf\u00e9',), ('\U0001f600a',)],
        require_ops=('VirtualSeqIter str', 'Ord str'), forbid_ops=('GetIter',),
    )
    assert_garden(
        sum_bytes, [(b'\x01\x02\x03\x04',), (b'',)], [(b'\xff',)],
        require_ops=('VirtualSeqIter',), forbid_ops=('GetIter',),
    )
    assert_garden(
        sum_array,
        [(array.array('q', [1, 2, 3, 4]),), (array.array('q'),)],
        [(array.array('q', [-5, 10]),)],
        require_ops=('VirtualSeqIter',),
        forbid_ops=('GetIter',),
    )


def test_garden_virtual_sliced_seq_iter() -> None:
    def sum_list_slice(xs: list[int], a: int, b: int) -> int:
        t = 0
        for x in xs[a:b]:
            t += x
        return t

    def sum_bytes_slice(bs: bytes, a: int, b: int) -> int:
        t = 0
        for x in bs[a:b]:
            t += x
        return t

    assert_garden(
        sum_list_slice,
        [([1, 2, 3, 4, 5, 6], 1, 5), ([10, 20, 30], 0, 2)],
        [([1, 2, 3], -2, 10), ([], 0, 0)],
        require_ops=('VirtualSeqIter',),
        forbid_ops=('ListSlice', 'GetIter'),
    )
    assert_garden(
        sum_bytes_slice,
        [(b'abcdef', 1, 5), (b'xyz', 0, 2)],
        [(b'abc', -2, 10), (b'', 0, 0)],
        require_ops=('VirtualSeqIter',),
        forbid_ops=('BytesSlice', 'GetIter'),
    )


def test_garden_virtual_enum_and_reversed_iters() -> None:
    def sum_enum(xs: list[int]) -> int:
        t = 0
        for idx, x in enumerate(xs):
            t += (idx + 1) * x
        return t

    def sum_rev(xs: list[int]) -> int:
        t = 0
        for x in reversed(xs):
            t = t * 10 + x
        return t

    assert_garden(
        sum_enum,
        [([2, 3, 5],), ([],)],
        [([7],)],
        require_ops=('VirtualEnumIter',),
        forbid_ops=('GetIter',),
    )
    assert_garden(
        sum_rev,
        [([1, 2, 3, 4],), ([],)],
        [([9],)],
        require_ops=('VirtualSeqIter',),
        forbid_ops=('GetIter',),
    )


def test_garden_virtual_dict_and_set_iters() -> None:
    def sum_dict_items(d: dict[int, int]) -> int:
        t = 0
        for k, v in d.items():
            t += k * 3 + v
        return t

    def sum_dict_keys(d: dict[int, int]) -> int:
        t = 0
        for k in d:
            t += k
        return t

    def sum_set(s: set[int]) -> int:
        t = 0
        for x in s:
            t += x
        return t

    assert_garden(
        sum_dict_items,
        [({1: 10, 2: 20, 3: 30},), ({},)],
        [({5: 50},)],
        require_ops=('VirtualDictIter',),
        forbid_ops=('GetIter',),
    )
    assert_garden(
        sum_dict_keys,
        [({1: 10, 2: 20, 3: 30},), ({},)],
        [({5: 50},)],
        require_ops=('VirtualDictIter',),
        forbid_ops=('GetIter',),
    )
    assert_garden(
        sum_set,
        [({1, 2, 3, 4},), (set(),)],
        [({9},)],
        require_ops=('VirtualSetIter',),
        forbid_ops=('GetIter',),
    )


def test_garden_virtual_tuple_iter() -> None:
    def sum_three(a: int, b: int, c: int) -> int:
        t = 0
        for x in (a, b, c):
            t += x * 2
        return t

    assert_garden(
        sum_three,
        [(1, 2, 3), (10, -5, 4)],
        [(0, 0, 0)],
        require_ops=('VirtualTupleIter',),
        forbid_ops=('BuildTuple', 'GetIter'),
    )
