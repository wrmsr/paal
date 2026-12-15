# ruff: noqa: S101
"""
Optimization Garden — `no_gc`/`PyMemberDef`, `Arena`, `struct` Ops, `ForwardLoads`, Container Fusions,
and Multi-Optimization Combinations.
"""
import array
import struct
import typing as ta

from .... import _rt
from ....utils import dataclasses as dc
from ...testing import check
from .helpers import assert_garden


##


@dc.dataclass(slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class _NoGcNode:
    tag: int = dc.field(default=0) | dc.field_struct_options(unboxed='i32')
    val: int = dc.field(default=0) | dc.field_struct_options(unboxed='i64')
    weight: float = dc.field(default=0.0) | dc.field_struct_options(unboxed='f64')


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class _InlinedMeta:
    kind: int = dc.field(default=0) | dc.field_struct_options(unboxed='i64')
    flags: int = dc.field(default=0) | dc.field_struct_options(unboxed='i64')


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class _Packet:
    header: int = dc.field(default=0) | dc.field_struct_options(unboxed='i64')
    meta: _InlinedMeta | None = dc.field(default=None) | dc.field_extra_options(inline=True)


@dc.dataclass(slots=True)
@dc.class_struct_options(no_gc=True, unboxed=True)
@dc.class_extra_options(soa=True)
class _SoaRec:
    x: int = dc.field(default=0) | dc.field_struct_options(unboxed='i64')
    y: int = dc.field(default=0) | dc.field_struct_options(unboxed='i64')


@dc.dataclass(frozen=True, slots=True)
class _Pair:
    a: int
    b: int


class _MutBox:
    __slots__ = ('x', 'y')

    def __init__(self, x: int, y: int) -> None:
        self.x = x
        self.y = y


_ST_U32 = struct.Struct('<I')
_PACK_U32_INTO = _ST_U32.pack_into
_UNPACK_U32_FROM = _ST_U32.unpack_from


##
# Individual optimizations


def test_garden_nogc_unboxed_member_ops_and_arena_alloc() -> None:
    def update_node(node: _NoGcNode, d: int) -> float:
        node.tag = node.tag + 1
        node.val = node.val + d
        node.weight = node.weight + float(d)
        return float(node.tag + node.val) + node.weight

    def alloc_in_arena(n: int) -> int:
        arena = _rt.Arena()
        try:
            nodes: list[_NoGcNode] = []
            for i in range(n):
                nodes.append(arena.alloc(_NoGcNode, i, i * 2, float(i)))
            total = 0
            for nd in nodes:
                total += nd.tag + nd.val
            return total
        finally:
            arena.close()

    assert_garden(
        update_node,
        [lambda: (_NoGcNode(1, 10, 2.5), 3)],
        [lambda: (_NoGcNode(0, -5, 0.0), 7)],
        require_ops=('LoadMember', 'StoreMember'),
        forbid_ops=('BoxInt', 'BoxFloat'),
        require_frameless=True,
    )
    assert_garden(
        alloc_in_arena,
        [(8,), (16,)],
        [(0,), (1,)],
        require_ops=('AllocInstance _NoGcNode arena', 'LoadMember'),
    )


def test_garden_struct_pack_unpack_and_range_elision() -> None:
    def roundtrip_buf(src: bytes, dst: bytearray, n: int) -> int:
        total = 0
        i = 0
        while i < n:
            off = i * 4
            w = _UNPACK_U32_FROM(src, off)[0]
            _PACK_U32_INTO(dst, off, (w + 1) & 0xFFFFFFFF)
            total += _UNPACK_U32_FROM(dst, off)[0]
            i += 1
        return total

    def pack_header(tag: int, length: int) -> bytes:
        return struct.pack('>HI', tag & 0xFFFF, length & 0xFFFFFFFF)

    raw = struct.pack('<4I', 10, 20, 30, 40)
    assert_garden(
        roundtrip_buf,
        [lambda: (raw, bytearray(16), 4)],
        [lambda: (raw, bytearray(16), 0)],
        require_ops=(
            'StructCheckOffset 4B >=0',
            'StructUnpackBytes',
            'StructPackInto 4B [<u32@0] unchecked >=0',
            'StructUnpackByteArray',
        ),
        forbid_ops=('BuildTuple', 'CallC'),
    )
    assert_garden(
        pack_header,
        [(1, 100), (65535, 999999)],
        [(0, 0)],
        require_ops=('StructPack 6B [>u16@0,>u32@2] unchecked',),
        forbid_ops=('CallC',),
        require_frameless=True,
    )


def test_garden_forward_loads_after_store_and_nonescaping() -> None:
    def fwd_stores(b: _MutBox, x: int) -> int:
        b.x = x
        b.y = x + 1
        return b.x * 2 + b.y

    assert_garden(
        fwd_stores,
        [lambda: (_MutBox(0, 0), 7), lambda: (_MutBox(1, 2), -3)],
        [lambda: (_MutBox(5, 5), 0)],
        forbid_ops=('LoadField',),
        require_frameless=True,
    )


def test_garden_container_and_sequence_fusions() -> None:
    def set_ops_fused(a: set[int], b: set[int]) -> tuple[int, bool]:
        n = len(a & b)
        disj = a.isdisjoint(b)
        return (n, disj)

    def tuple_splice_fused(t: tuple[int, ...], x: int) -> tuple[int, ...]:
        return t[:2] + (x,) + t[2:]  # noqa: RUF005

    def tuple_compare_fused(a: int, b: int, c: int, d: int) -> bool:
        return (a, b) < (c, d)

    def tuple2_dict_lookup_fused(d: dict[tuple[int, int], int], a: int, b: int) -> int:
        return d[(a, b)]

    def list_reverse_prefix_fused(xs: list[int], k: int) -> list[int]:
        xs[:k + 1] = xs[k::-1]
        return xs

    assert_garden(
        set_ops_fused,
        [({1, 2, 3}, {2, 3, 4}), ({1}, {2})],
        [(set(), {1})],
        require_ops=('SetAndLen', 'SetIsDisjoint'),
    )
    assert_garden(
        tuple_splice_fused,
        [((1, 2, 3, 4), 99), ((10, 20), 30)],
        [((), 1)],
        require_ops=('TupleSplice',),
    )
    assert_garden(
        tuple_compare_fused,
        [(1, 2, 1, 3), (2, 0, 1, 9), (1, 2, 1, 2)],
        [(0, 0, 0, 1)],
        forbid_ops=('BuildTuple',),
        require_frameless=True,
    )
    d2 = {(1, 2): 10, (3, 4): 20}
    assert_garden(
        tuple2_dict_lookup_fused,
        [(d2, 1, 2), (d2, 3, 4)],
        [(d2, 9, 9)],
        require_ops=('DictLookupTuple2',),
        forbid_ops=('BuildTuple',),
    )
    assert_garden(
        list_reverse_prefix_fused,
        [lambda: ([1, 2, 3, 4, 5], 3), lambda: ([10, 20, 30], 1)],
        [lambda: ([1, 2, 3], 0)],
        require_ops=('ListReversePrefix',),
    )


##
# Multi-optimization combinations (verifying passes compose cleanly end-to-end)


def test_garden_combo_virtual_record_arraybuf_range_and_unboxed_helper() -> None:
    def _mix(a: int, b: int) -> int:
        return (a ^ b) + (a & 0xFF)

    def kernel(arr: array.array, bias: int) -> int:
        total = 0
        for i in range(len(arr)):
            p = _Pair(arr[i], bias + i)
            total += _mix(p.a, p.b)
        return total

    arr = array.array('q', [10, 20, 30, 40, 50])
    assert_garden(
        kernel,
        [(arr, 7), (arr, -3)],
        [(array.array('q'), 0)],
        require_ops=('VirtualRangeIter', 'ArrayBuf', 'ArrayIntItem'),
        forbid_ops=('CallRecord', 'AllocInstance', 'GetIter'),
    )


def test_garden_combo_struct_unpack_virtual_object_and_pack_into() -> None:
    def transform_stream(src: bytes, dst: bytearray, n: int) -> int:
        acc = 0
        i = 0
        while i < n:
            off = i * 4
            raw_v = _UNPACK_U32_FROM(src, off)[0]
            box = _MutBox(raw_v & 0xFFFF, (raw_v >> 16) & 0xFFFF)
            out_v = ((box.x + 1) & 0xFFFF) | (((box.y + 2) & 0xFFFF) << 16)
            _PACK_U32_INTO(dst, off, out_v)
            acc += box.x + box.y
            i += 1
        return acc

    src = struct.pack('<4I', 0x0001_0002, 0x0003_0004, 0x0005_0006, 0x0007_0008)
    assert_garden(
        transform_stream,
        [lambda: (src, bytearray(16), 4)],
        [lambda: (src, bytearray(16), 0)],
        require_ops=('StructCheckOffset 4B >=0', 'StructUnpackBytes', 'StructPackInto 4B [<u32@0] unchecked >=0'),
        forbid_ops=('AllocInstance', 'BuildTuple', 'CallC'),
    )


def test_garden_combo_soa_array_cache_and_dunder_len() -> None:
    def _cold_cb1(v: int) -> int:
        return v * 3

    def _cold_cb2(v: int) -> int:
        return v * 5

    def scan_soa(soa: dc.Soa[_SoaRec], cb: ta.Callable[[int], int], trigger: int) -> int:
        total = 0
        for i in range(len(soa)):
            rec = soa[i]
            v = rec.x + rec.y
            if i == trigger:
                v = cb(v)
            rec.x = v
            total += rec.x + rec.y
        return total

    def _mk_soa() -> dc.Soa[_SoaRec]:
        soa = dc.Soa(_SoaRec)
        for i in range(16):
            soa.append(_SoaRec(x=i, y=i * 2))
        return soa

    assert_garden(
        scan_soa,
        [lambda: (_mk_soa(), _cold_cb1, 15), lambda: (_mk_soa(), _cold_cb2, 15)],
        [lambda: (dc.Soa(_SoaRec), _cold_cb1, 0)],
        require_ops=('ArrayCacheLoad', 'ArrayCacheSuspend', 'ArrayIntItem'),
        forbid_ops=('AllocInstance', 'CallRecord'),
    )


def test_garden_combo_inline_nullable_nogc_and_virtual_list_iter() -> None:
    def score_packets(pkts: list[_Packet]) -> int:
        total = 0
        for p in pkts:
            total += p.header
            m = p.meta
            if m is not None:
                total += m.kind * 4 + m.flags
        return total

    p1 = _Packet(header=10, meta=_InlinedMeta(kind=2, flags=3))
    p2 = _Packet(header=20, meta=None)
    assert_garden(
        score_packets,
        [([p1, p2, p1],), ([p2, p2],)],
        [([],)],
        require_ops=('VirtualSeqIter', 'LoadMember'),
        forbid_ops=('AllocInstance', 'CallRecord', 'GetIter'),
    )
    # Extra check: parity directly for sanity
    check(score_packets, [([p1, p2],)], [([],)])
