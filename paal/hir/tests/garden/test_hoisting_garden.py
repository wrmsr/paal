# ruff: noqa: S101
"""Optimization Garden — Loop-Invariant Hoisting, `ArrayBuf` Lock Elision, `ArrayCache`, and Native Int Collections."""
import array
import typing as ta

from ....utils import dataclasses as dc
from ....utils.collections.ints.bitset import BitIntSet
from ....utils.collections.ints.bitset import SparseBitIntSet
from ....utils.collections.ints.intlist import IntList
from ....utils.collections.ints.intmap import IntIntMap
from .helpers import assert_garden


##


@dc.dataclass(slots=True)
class _BufHolder:
    data: array.array
    scale: int


def test_garden_arraybuf_lock_elision_in_tight_loop() -> None:
    def saxpy_int(dst: array.array, src: array.array, k: int) -> int:
        n = len(dst)
        i = 0
        total = 0
        while i < n:
            v = src[i] * k
            dst[i] = v
            total += v
            i += 1
        return total

    assert_garden(
        saxpy_int,
        [lambda: (array.array('q', [0] * 16), array.array('q', range(16)), 3)],
        [lambda: (array.array('q'), array.array('q'), 2)],
        require_ops=('ArrayBuf', 'ArrayIntItem', 'StoreArrayInt', 'ArrayUnlock'),
        forbid_ops=('BoxInt',),
    )


def test_garden_array_cache_load_suspend_across_clobber_call() -> None:
    def _cb1(x: int) -> int:
        return x + 1

    def _cb2(x: int) -> int:
        return x + 2

    def loop_with_clobber(
            a: array.array,
            d: array.array,
            n: int,
            cb: ta.Callable[[int], int],
            trig: int,
    ) -> int:
        total = 0
        for i in range(n):
            v = a[i]
            if i == trig:
                v = cb(v)
            a[i] = v + 1
            d[i] = d[i] + 0.5
            total += a[i]
        return total + int(d[0] * 2)

    assert_garden(
        loop_with_clobber,
        [
            lambda: (array.array('q', range(16)), array.array('d', [1.0] * 16), 16, _cb1, 15),
            lambda: (array.array('q', range(16)), array.array('d', [1.0] * 16), 16, _cb2, 15),
        ],
        [lambda: (array.array('q', [1]), array.array('d', [2.0]), 0, _cb1, 0)],
        require_ops=('ArrayCacheLoad', 'ArrayCacheSuspend', 'ArrayIntItem', 'ArrayDoubleItem'),
    )


def test_garden_while_loop_invariant_field_and_length_hoisting() -> None:
    def scaled_sum(h: _BufHolder) -> int:
        i = 0
        total = 0
        while i < len(h.data):
            total += h.data[i] * h.scale
            i += 1
        return total

    h = _BufHolder(data=array.array('q', range(20)), scale=5)
    assert_garden(
        scaled_sum,
        [(h,)],
        [(_BufHolder(data=array.array('q'), scale=1),)],
        require_ops=('ArrayBuf', 'ArrayIntItem'),
        max_ops={'LoadField': 2},
    )


def test_garden_pure_py_collections_native_unboxed_hir() -> None:
    def bench_collections(n: int) -> int:
        il = IntList()
        bs = BitIntSet()
        sbs = SparseBitIntSet()
        mp = IntIntMap()
        for i in range(n):
            il.append(i * 3)
            bs.add(i)
            sbs.add(i * 17)
            mp[i] = i * 5
        total = 0
        for i in range(n):
            if i in bs and (i * 17) in sbs:
                total += il[i] + mp[i]
        return total

    assert_garden(
        bench_collections,
        [(16,), (32,)],
        [(0,), (1,)],
        require_ops=('ArrayCacheLoad', 'ArrayIntItem'),
        leaves=False,
    )
