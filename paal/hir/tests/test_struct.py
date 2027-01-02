# ruff: noqa: S101
"""
Tests for constant-format `struct` HIR specialization (`StructPack`, `StructPackInto`, `StructCheckOffset`,
`StructUnpackBytes`, `StructUnpackByteArray`), pure `pack_into` fallback, range-analysis check elision,
free-threaded concurrent `bytearray` safety, and cross-arch (`amd64` + `arm64`) codegen parity.
"""
import ctypes as ct
import math
import struct
import threading

import pytest

from ... import _rt
from ... import get_compiled_metadata
from ...asm.arch.amd64.addressing import decode_rm_fast
from ...asm.arch.amd64.addressing import memory_rm_bytes
from ...asm.arch.amd64.decoding import decode_amd64_instruction
from ...asm.arch.amd64.encoding import encode_amd64
from ...asm.arch.amd64.operands import Amd64Memory
from ...asm.arch.amd64.registers import Amd64Registers
from ...asm.arch.amd64.relocationkinds import Amd64RelocationKind
from ...asm.arch.arm64.decoding import decode_arm64_instruction
from ...asm.arch.arm64.encoding import encode_arm64
from ...asm.arch.arm64.lite.fields import Arm64RelocationKind
from ...asm.arch.arm64.lite.linking import apply_arm64_relocation
from ...asm.arch.arm64.registers import Arm64Registers
from ...asm.linking import Amd64Linker
from ...asm.linking import Arm64Linker
from ...asm.relocations import Relocation
from ...targets import Target
from ...testing import wait_jit_idle
from ...utils import dataclasses as dc
from ..ir.structs import parse_struct_format
from ..runtime.compiling import KIND
from ..runtime.compiling import generate
from ..runtime.compiling import made_from
from ..runtime.compiling import plan_sites
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_ST_U32 = struct.Struct('<I')
_PACK_U32 = _ST_U32.pack
_PACK_U32_INTO = _ST_U32.pack_into
_UNPACK_U32 = _ST_U32.unpack
_UNPACK_U32_FROM = _ST_U32.unpack_from

_ST_BE_MULTI = struct.Struct('>BHIqQd?f')
_PACK_BE_MULTI = _ST_BE_MULTI.pack
_UNPACK_BE_MULTI = _ST_BE_MULTI.unpack

_ST_PAD_NATIVE = struct.Struct('@bixh')
_PACK_PAD_NATIVE = _ST_PAD_NATIVE.pack
_PACK_PAD_NATIVE_INTO = _ST_PAD_NATIVE.pack_into
_UNPACK_PAD_NATIVE = _ST_PAD_NATIVE.unpack

_ST_BYTES_FMT = struct.Struct(b'<2H')
_PACK_STR4_INTO = struct.Struct('<4s').pack_into


def test_parse_struct_format_planner() -> None:
    p1 = parse_struct_format('<I')
    assert p1 is not None and p1.size == 4 and len(p1.fields) == 1
    assert p1.fields[0] == (0, 'u32', False) and p1.pad_offsets == ()

    p2 = parse_struct_format(b'>BH')
    assert p2 is not None and p2.size == 3
    assert p2.fields == ((0, 'u8', False), (1, 'u16', True))

    p3 = parse_struct_format('! 2x 2H x')
    assert p3 is not None and p3.size == 7
    assert p3.fields == ((2, 'u16', True), (4, 'u16', True))
    assert p3.pad_offsets == (0, 1, 6)

    p4 = parse_struct_format('@bi')
    assert p4 is not None and p4.size == struct.calcsize('@bi')
    assert p4.fields[0].offset == 0 and p4.fields[1].offset == 4
    assert p4.pad_offsets == (1, 2, 3)

    # Unsupported / invalid formats return None (fall back to pure CallC / interpreter).
    for bad in ('', '4x', '<4s', '<P', '<c', '<e', '<25B', '<100xB', ' <I', '<0I', 123, b'\xff'):
        assert parse_struct_format(bad) is None, bad


def test_pack_all_call_shapes_and_scalar_formats() -> None:
    def pack_mod(x: int) -> bytes:
        return struct.pack('<I', x)

    def pack_bound(x: int) -> bytes:
        return _PACK_U32(x)

    def pack_struct_attr(x: int) -> bytes:
        return _ST_U32.pack(x)

    def pack_struct_unbound(x: int) -> bytes:
        return struct.Struct.pack(_ST_U32, x)

    def pack_bytes_fmt(a: int, b: int) -> bytes:
        return struct.pack(b'<2H', a, b)

    def pack_le_all(a: int, b: int, c: int, d: int, e: int, f: int, g: bool, h: float) -> bytes:
        return struct.pack('<bBhHiI?d', a, b, c, d, e, f, g, h)

    def pack_be_all(a: int, b: int, c: int, d: int, e: int, f: float, g: bool, h: float) -> bytes:
        return _PACK_BE_MULTI(a, b, c, d, e, f, g, h)

    def pack_f32_le(x: float) -> bytes:
        return struct.pack('<f', x)

    def pack_f32_be(x: float) -> bytes:
        return struct.pack('>f', x)

    def pack_f64_be(x: float) -> bytes:
        return struct.pack('>d', x)

    def pack_i64_le(x: int) -> bytes:
        return struct.pack('<q', x)

    def pack_u64_be(x: int) -> bytes:
        return struct.pack('>Q', x)

    def pack_pad_native(a: int, b: int, c: int) -> bytes:
        return _PACK_PAD_NATIVE(a, b, c)

    def pack_single_byte(x: int) -> bytes:
        return struct.pack('>B', x)

    check(pack_mod, [(0,), (0x12345678,), (0xFFFFFFFF,)], [(-1,), (1 << 32,), ('bad',)])
    check(pack_bound, [(0,), (42,), (0xDEADBEEF,)], [(-1,), (1 << 32,)])
    check(pack_struct_attr, [(7,), (0xCAFEBABE,)], [(-5,)])
    check(pack_struct_unbound, [(9,), (0x11223344,)], [(-1,)])
    check(pack_bytes_fmt, [(0, 65535), (123, 456)], [(-1, 0), (0, 65536)])
    check(
        pack_le_all,
        [(-128, 255, -32768, 65535, -(1 << 31), (1 << 32) - 1, True, -3.25), (127, 0, 32767, 0, 0, 0, False, 0.0)],
        [(128, 0, 0, 0, 0, 0, False, 0.0), (0, -1, 0, 0, 0, 0, True, 1.0)],
    )
    check(
        pack_be_all,
        [
            (7, 0x1234, 0x56789ABC, -(1 << 62), (1 << 63) + 9, 2.5, True, -1.25),
            (0, 0, 0, -(1 << 63), (1 << 64) - 1, -0.0, False, float('inf')),
        ],
        [
            (0, 0, 0, (1 << 63), 0, 0.0, False, 0.0),
            (0, 0, 0, 0, -1, 0.0, False, 0.0),
            (0, 0, 0, 0, 1 << 64, 0.0, False, 0.0),
            (0, 0, 0, 0, 0, 0.0, False, 1e300),
        ],
    )
    check(
        pack_f32_le,
        [(0.0,), (-0.0,), (1.5,), (float('inf'),), (float('-inf'),), (42,)],
        [(1e300,), (-1e300,), ('bad',)],
    )
    check(
        pack_f32_be,
        [(0.0,), (-2.5,), (float('inf'),), (float('-inf'),), (-7,)],
        [(1e300,), (-1e300,)],
    )
    check(pack_f64_be, [(0.0,), (-0.0,), (math.pi,), (float('inf'),), (123456789,)], [('bad',)])
    check(
        pack_i64_le,
        [(0,), (-1,), ((1 << 59) - 1,), (-(1 << 59),), ((1 << 63) - 1,), (-(1 << 63),)],
        [(1 << 63,), (-(1 << 63) - 1,), ('bad',)],
    )
    check(
        pack_u64_be,
        [(0,), (1,), ((1 << 59) - 1,), (1 << 59,), ((1 << 63),), ((1 << 64) - 1,)],
        [(-1,), (1 << 64,), ('bad',)],
    )
    check(pack_pad_native, [(-10, 0x12345678, -300), (127, -1, 32767)], [(128, 0, 0)])
    check(pack_single_byte, [(0,), (127,), (255,)], [(-1,), (256,)])

    # NaN bit preservation for f32/f64 pack/unpack.
    with hir_session(threshold=2):
        for _ in range(10):
            pack_f32_le(1.5)
            pack_f32_be(1.5)
            pack_f64_be(1.5)
        assert wait_jit_idle(timeout=30.0)
        assert math.isnan(struct.unpack('<f', pack_f32_le(float('nan')))[0])
        assert math.isnan(struct.unpack('>f', pack_f32_be(float('nan')))[0])
        assert math.isnan(struct.unpack('>d', pack_f64_be(float('nan')))[0])

        # Verify wide 64-bit u64/i64 pack causes zero deopts once compiled.
        drive(pack_u64_be, [((1 << 64) - 1,)])
        drive(pack_i64_le, [(-(1 << 63),)])
        d_u64_0 = _rt.get_code_state(pack_u64_be.__code__)['deopts']
        d_i64_0 = _rt.get_code_state(pack_i64_le.__code__)['deopts']
        for _ in range(10):
            pack_u64_be((1 << 64) - 1)
            pack_u64_be(0)
            pack_i64_le(-(1 << 63))
            pack_i64_le((1 << 63) - 1)
        assert _rt.get_code_state(pack_u64_be.__code__)['deopts'] == d_u64_0
        assert _rt.get_code_state(pack_i64_le.__code__)['deopts'] == d_i64_0
        assert 'StructPack' in graph_of(pack_u64_be) and 'StructPack' in graph_of(pack_i64_le)


def test_unpack_and_unpack_from_bytes_and_bytearray() -> None:
    def unpack_u32_idx0(b: bytes) -> int:
        return _UNPACK_U32(b)[0]

    def unpack_from_bytes(b: bytes, off: int) -> int:
        return struct.unpack_from('>i', b, off)[0]

    def unpack_multi_seq(b: bytes) -> float:
        a, c, d, e, f, g, h, x = _UNPACK_BE_MULTI(b)
        return float(a + c + d + e + f + int(h)) + g + x

    def unpack_escape_tuple(b: bytes) -> tuple[int, int]:
        return _ST_BYTES_FMT.unpack(b)

    def unpack_drop_unused_field(b: bytes) -> int:
        return struct.unpack('<QQ', b)[1]

    def unpack_ba_exact(ba: bytearray) -> int:
        return _UNPACK_U32(ba)[0]

    def unpack_ba_from(ba: bytearray, off: int) -> int:
        return _UNPACK_U32_FROM(ba, off)[0]

    def unpack_ba_from_be_f32(ba: bytearray, off: int) -> float:
        return struct.unpack_from('>f', ba, off)[0]

    def unpack_ba_multi_fallback(ba: bytearray) -> tuple[int, int]:
        return struct.unpack('<HH', ba)

    def unpack_u64_bytes(b: bytes) -> int:
        return struct.unpack('>Q', b)[0]

    def unpack_i64_bytes(b: bytes) -> int:
        return struct.unpack('<q', b)[0]

    def unpack_pad_native(b: bytes) -> tuple[int, int, int]:
        a, c, d = _UNPACK_PAD_NATIVE(b)
        return (a, c, d)

    def unpack_bool_nonzero(b: bytes) -> bool:
        return struct.unpack('?', b)[0]

    def unpack_truth_and_not_none(b: bytes) -> int:
        if struct.unpack('<I', b) is not None and bool(struct.unpack('<I', b)):
            return 1
        return 0

    check(
        unpack_u32_idx0,
        [(b'\x00\x00\x00\x00',), (b'\x78\x56\x34\x12',), (b'\xff\xff\xff\xff',)],
        [(b'\x01\x02',), (b'\x01\x02\x03\x04\x05',), (bytearray(4),), ('bad',)],
    )
    buf12 = struct.pack('>iii', -1, 0x12345678, -(1 << 31))
    check(
        unpack_from_bytes,
        [(buf12, 0), (buf12, 4), (buf12, 8), (buf12, -4), (buf12, -12)],
        [(buf12, 9), (buf12, -13), (b'\x00\x00', 0), (buf12, 1 << 60)],
    )
    p_multi1 = _PACK_BE_MULTI(3, 400, 100000, -50000, 999999, 1.5, True, -0.5)
    p_multi2 = _PACK_BE_MULTI(255, 65535, 0xFFFFFFFF, -(1 << 58), (1 << 58) - 1, -2.25, False, 3.25)
    p_multi_wide = _PACK_BE_MULTI(1, 2, 3, -(1 << 63), (1 << 64) - 1, 0.0, True, 0.0)
    check(unpack_multi_seq, [(p_multi1,), (p_multi2,)], [(p_multi_wide,), (b'short',)])
    check(unpack_escape_tuple, [(b'\x01\x00\x02\x00',), (b'\xff\xff\x00\x80',)], [(b'\x01',)])
    # Field 0 exceeds 59 bits, but is unused so DCE removes StructUnpackBytes for field 0 (zero deopt!).
    wide_first = struct.pack('<QQ', (1 << 64) - 1, 42)
    check(unpack_drop_unused_field, [(struct.pack('<QQ', 1, 2),), (wide_first,)], [(b'short',)])

    ba8 = bytearray(struct.pack('<II', 0x11223344, 0xAABBCCDD))
    check(
        unpack_ba_exact,
        [(bytearray(b'\x01\x02\x03\x04'),)],
        [(bytearray(3),), (bytearray(5),), (b'\x01\x02\x03\x04',)],
    )
    check(unpack_ba_from, [(ba8, 0), (ba8, 4), (ba8, -4), (ba8, -8)], [(ba8, 5), (ba8, -9), (bytearray(2), 0)])
    ba_f32 = bytearray(struct.pack('>ff', 1.25, -4.5))
    check(unpack_ba_from_be_f32, [(ba_f32, 0), (ba_f32, 4), (ba_f32, -4)], [(ba_f32, 5)])
    check(unpack_ba_multi_fallback, [(bytearray(b'\x01\x00\x02\x00'),)], [(bytearray(2),)])

    check(
        unpack_u64_bytes,
        [(struct.pack('>Q', 0),), (struct.pack('>Q', (1 << 59) - 1),)],
        [(struct.pack('>Q', 1 << 59),), (struct.pack('>Q', (1 << 64) - 1),), (b'123',)],
    )
    check(
        unpack_i64_bytes,
        [(struct.pack('<q', 0),), (struct.pack('<q', -(1 << 59)),), (struct.pack('<q', (1 << 59) - 1),)],
        [(struct.pack('<q', -(1 << 59) - 1),), (struct.pack('<q', 1 << 59),), (struct.pack('<q', -(1 << 63)),)],
    )
    check(unpack_pad_native, [(_PACK_PAD_NATIVE(-5, 99999, -1234),)], [(b'x',)])
    check(unpack_bool_nonzero, [(b'\x00',), (b'\x01',), (b'\x7f',), (b'\xff',)], [(b'',), (b'\x00\x01',)])
    check(unpack_truth_and_not_none, [(b'\x01\x00\x00\x00',)], [(b'\x01',)])

    # Verify zero VirtualTuple/BuildTuple/CallC in scalar unpacks and dead field removal.
    with hir_session(threshold=2):
        drive(unpack_u32_idx0, [(b'\x01\x02\x03\x04',)])
        drive(unpack_multi_seq, [(p_multi1,)])
        drive(unpack_drop_unused_field, [(wide_first,)])
        drive(unpack_ba_from, [(ba8, 0)])
        g_u32 = graph_of(unpack_u32_idx0)
        assert 'StructCheckOffset' in g_u32 and 'StructUnpackBytes' in g_u32, g_u32
        assert 'BuildTuple' not in g_u32 and 'CallC' not in g_u32, g_u32
        g_multi = graph_of(unpack_multi_seq)
        assert 'StructCheckOffset' in g_multi and 'StructUnpackBytes' in g_multi, g_multi
        assert 'BuildTuple' not in g_multi and 'CallC' not in g_multi, g_multi
        g_drop = graph_of(unpack_drop_unused_field)
        assert g_drop.count('StructUnpackBytes') == 1, g_drop
        d_drop_0 = _rt.get_code_state(unpack_drop_unused_field.__code__)['deopts']
        assert unpack_drop_unused_field(wide_first) == 42
        assert _rt.get_code_state(unpack_drop_unused_field.__code__)['deopts'] == d_drop_0
        g_ba = graph_of(unpack_ba_from)
        assert 'StructUnpackByteArray' in g_ba and 'CallC' not in g_ba, g_ba


def test_pack_into_and_pure_callc_fallback() -> None:
    def pack_into_u32(buf: bytearray, off: int, v: int) -> bytes:
        _PACK_U32_INTO(buf, off, v)
        return bytes(buf)

    def pack_into_mod_be_multi(buf: bytearray, off: int, tag: int, val: int, x: float) -> bytes:
        struct.pack_into('>BIf', buf, off, tag, val, x)
        return bytes(buf)

    def pack_into_pad_zeroes(buf: bytearray, off: int, a: int, b: int, c: int) -> bytes:
        _PACK_PAD_NATIVE_INTO(buf, off, a, b, c)
        return bytes(buf)

    def pack_into_str4_pure_fallback(buf: bytearray, off: int, raw: bytes) -> bytes:
        _PACK_STR4_INTO(buf, off, raw)
        return bytes(buf)

    def pack_into_mod_str4_pure_fallback(buf: bytearray, off: int, raw: bytes) -> bytes:
        struct.pack_into('<4s', buf, off, raw)
        return bytes(buf)

    check(
        pack_into_u32,
        [
            lambda: (bytearray(8), 0, 0x12345678),
            lambda: (bytearray(8), 4, 0xDEADBEEF),
            lambda: (bytearray(8), -4, 0xCAFEBABE),
        ],
        [
            lambda: (bytearray(8), 5, 1),
            lambda: (bytearray(8), -9, 1),
            lambda: (bytearray(8), 0, -1),
            lambda: (bytearray(8), 0, 1 << 32),
            lambda: (bytearray(2), 0, 1),
            lambda: (memoryview(bytearray(8)), 0, 1),
        ],
    )
    check(
        pack_into_mod_be_multi,
        [
            lambda: (bytearray(16), 2, 7, 0x11223344, -2.5),
            lambda: (bytearray(16), -9, 255, 0xFFFFFFFF, float('inf')),
        ],
        [
            lambda: (bytearray(16), 8, 1, 2, 1.0),
            lambda: (bytearray(16), 0, 1, 2, 1e300),
            lambda: (bytearray(16), 0, 256, 2, 1.0),
        ],
    )
    # Pre-filled with 0xFF: pack_into must zero both native alignment padding and explicit 'x' pad byte.
    check(
        pack_into_pad_zeroes,
        [lambda: (bytearray(b'\xff' * 16), 2, -1, 0x01020304, -2)],
        [lambda: (bytearray(b'\xff' * 4), 0, 1, 2, 3)],
    )
    # Unsupported format '<4s' must fall back to pure CallC (frameless-eligible!).
    check(
        pack_into_str4_pure_fallback,
        [lambda: (bytearray(8), 2, b'abcd'), lambda: (bytearray(8), -4, b'xy')],
        [lambda: (bytearray(2), 0, b'abcd'), lambda: (bytearray(8), 5, b'abcd')],
    )
    check(
        pack_into_mod_str4_pure_fallback,
        [lambda: (bytearray(8), 0, b'1234')],
        [lambda: (bytearray(3), 0, b'1234')],
    )

    with hir_session(threshold=2):
        drive(pack_into_u32, [lambda: (bytearray(8), 0, 123)])
        drive(pack_into_str4_pure_fallback, [lambda: (bytearray(8), 0, b'abcd')])
        drive(pack_into_mod_str4_pure_fallback, [lambda: (bytearray(8), 0, b'abcd')])
        g_pi = graph_of(pack_into_u32)
        assert 'StructPackInto' in g_pi and 'pack_into' not in g_pi.split('StructPackInto')[1], g_pi
        g_fb1 = graph_of(pack_into_str4_pure_fallback)
        g_fb2 = graph_of(pack_into_mod_str4_pure_fallback)
        assert 'CallC' in g_fb1 and 'pure' in g_fb1, g_fb1
        assert 'CallC' in g_fb2 and 'pure' in g_fb2, g_fb2
        md1 = get_compiled_metadata(pack_into_str4_pure_fallback) or {}
        md2 = get_compiled_metadata(pack_into_mod_str4_pure_fallback) or {}
        assert md1.get('frameless_offset') is not None, md1
        assert md2.get('frameless_offset') is not None, md2

    # Error equivalence: on range error or f32 overflow, bytearray state and exception match CPython exactly.
    ba_jit = bytearray(b'\xaa' * 16)
    ba_ref = bytearray(b'\xaa' * 16)
    with pytest.raises(OverflowError):
        struct.pack_into('>BIf', ba_ref, 0, 9, 0x12345678, 1e300)
    ba_ref2 = bytearray(b'\xaa' * 16)
    with pytest.raises(struct.error):
        struct.pack_into('>BIf', ba_ref2, 0, 9, -1, 1.5)
    with hir_session(threshold=2):
        drive(pack_into_mod_be_multi, [lambda: (bytearray(16), 0, 1, 2, 1.5)])
        with pytest.raises(OverflowError):
            pack_into_mod_be_multi(ba_jit, 0, 9, 0x12345678, 1e300)
        assert ba_jit == ba_ref
        ba_jit2 = bytearray(b'\xaa' * 16)
        with pytest.raises(struct.error):
            pack_into_mod_be_multi(ba_jit2, 0, 9, -1, 1.5)
        assert ba_jit2 == ba_ref2


def test_range_analysis_elides_struct_checks() -> None:
    def pack_masked(a: int, b: int) -> bytes:
        return struct.pack('<BI', a & 0xFF, b & 0xFFFFFFFF)

    def pack_into_nonneg(buf: bytearray, n: int, x: int) -> None:
        i = 0
        while i < n:
            _PACK_U32_INTO(buf, i * 4, x & 0xFFFFFFFF)
            i += 1

    def unpack_nonneg_sum(data: bytes, n: int) -> int:
        total = 0
        i = 0
        while i < n:
            total += _UNPACK_U32_FROM(data, i * 4)[0]
            i += 1
        return total

    check(pack_masked, [(0x1234, 0x123456789), (-5, -1)])
    check(pack_into_nonneg, [lambda: (bytearray(16), 4, 0x123456789)])
    check(unpack_nonneg_sum, [(struct.pack('<4I', 10, 20, 30, 40), 4)])

    with hir_session(threshold=2):
        drive(pack_masked, [(7, 8)])
        drive(pack_into_nonneg, [lambda: (bytearray(16), 4, 9)])
        drive(unpack_nonneg_sum, [(struct.pack('<4I', 1, 2, 3, 4), 4)])
        g_m = graph_of(pack_masked)
        assert 'StructPack 5B [<u8@0,<u32@1] unchecked' in g_m, g_m
        g_pi = graph_of(pack_into_nonneg)
        assert 'StructPackInto 4B [<u32@0] unchecked >=0' in g_pi, g_pi
        g_u = graph_of(unpack_nonneg_sum)
        assert 'StructCheckOffset 4B >=0' in g_u, g_u


def test_free_threaded_concurrent_bytearray_pack_unpack_and_resize() -> None:
    """Stress-test free-threaded `StructPackInto` + `StructUnpackByteArray` under concurrent writers & resizers."""

    def writer(buf: bytearray, iters: int, seed: int) -> int:
        ok = 0
        for i in range(iters):
            val = (seed + i) & 0xFFFFFFFF
            try:
                _PACK_U32_INTO(buf, 0, val)
                ok += 1
            except struct.error:
                pass
        return ok

    def reader(buf: bytearray, iters: int) -> int:
        acc = 0
        for _ in range(iters):
            try:
                acc ^= _UNPACK_U32_FROM(buf, 0)[0]
            except struct.error:
                pass
        return acc

    def resizer(buf: bytearray, iters: int) -> None:
        for i in range(iters):
            try:
                if i & 1:
                    buf.extend(b'\x00' * 16)
                else:
                    del buf[4:]
            except BufferError:
                pass

    with hir_session(threshold=2):
        # Warm up into Tier 2 before launching concurrent threads.
        warm_ba = bytearray(16)
        drive(writer, [(warm_ba, 5, 1)])
        drive(reader, [(warm_ba, 5)])
        assert 'StructPackInto' in graph_of(writer)
        assert 'StructUnpackByteArray' in graph_of(reader)

        shared = bytearray(16)
        errors: list[BaseException] = []
        barrier = threading.Barrier(6)

        def run(fn, *a) -> None:
            try:
                barrier.wait(timeout=10.0)
                fn(*a)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [
            threading.Thread(target=run, args=(writer, shared, 3000, 0x1000)),
            threading.Thread(target=run, args=(writer, shared, 3000, 0x2000)),
            threading.Thread(target=run, args=(reader, shared, 3000)),
            threading.Thread(target=run, args=(reader, shared, 3000)),
            threading.Thread(target=run, args=(resizer, shared, 1500)),
            threading.Thread(target=run, args=(resizer, shared, 1500)),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30.0)
            assert not t.is_alive()
        assert not errors, errors


def test_cross_arch_amd64_and_arm64_struct_codegen() -> None:
    """Every struct HIR op (LE + BE, ints, wide 64-bit, floats, bool, bytes & bytearray) assembles on amd64 & arm64."""

    def k_pack_be(a: int, b: int, c: int, d: int, e: float, f: float, g: bool) -> bytes:
        return struct.pack('>BHqQfd?', a, b, c, d, e, f, g)

    def k_pack_le_wide(x: int) -> bytes:
        return struct.pack('<Q', x)

    def k_pack_into_be(buf: bytearray, off: int, a: int, b: int, c: float) -> None:
        struct.pack_into('>HQf', buf, off, a, b, c)

    def k_unpack_be(raw: bytes, off: int) -> float:
        a, b, c, d, e, f, g = struct.unpack_from('>BHqQfd?', raw, off)
        return float(a + b + c + d + int(g)) + e + f

    def k_unpack_ba(ba: bytearray, off: int) -> float:
        return struct.unpack_from('>d', ba, off)[0]

    raw = struct.pack('>BHqQfd?', 1, 2, -3, 4, 1.5, 2.5, True)
    ba = bytearray(16)
    ba_d = bytearray(struct.pack('>d', 3.14159))

    fns = (k_pack_be, k_pack_le_wide, k_pack_into_be, k_unpack_be, k_unpack_ba)
    with hir_session(threshold=2):
        drive(k_pack_be, [(1, 2, -3, (1 << 63) + 5, 1.5, 2.5, True)])
        drive(k_pack_le_wide, [((1 << 64) - 1,)])
        drive(k_pack_into_be, [(ba, 0, 7, (1 << 63) + 1, 1.25)])
        drive(k_unpack_be, [(raw, 0)])
        drive(k_unpack_ba, [(ba_d, 0)])

        for fn in fns:
            md = get_compiled_metadata(fn)
            assert md is not None and md.get('kind') == KIND, (fn.__name__, md)
            made = made_from(md)
            made = dc.replace(made, site_plans=plan_sites(fn.__code__, made.profile))
            for arch in ('amd64', 'arm64'):
                gen = generate(fn.__code__, made, target=Target(arch, 'linux'))
                assert len(gen.machine) > 0, (fn.__name__, arch)


def test_paal_asm_uses_struct_ops_and_frameless_linkers() -> None:
    """Verify `paal/asm` hot encoders, decoders, and linkers specialize to Struct* HIR ops with frameless linkers."""

    m = Amd64Memory(base=Amd64Registers.RBP, disp=-8)
    m32 = Amd64Memory(base=Amd64Registers.RBP, disp=-0x200)
    lk64 = Amd64Linker()
    lk_arm = Arm64Linker()
    rel64 = Relocation(offset=1, target='foo', kind=Amd64RelocationKind.PC32, addend=-4)
    rel64_abs = Relocation(offset=0, target='foo', kind=Amd64RelocationKind.ABS64, addend=0)
    rel_arm = Relocation(offset=0, target='bar', kind=Arm64RelocationKind.CALL26, addend=0)

    def run_once() -> None:
        b1 = encode_arm64('add', (Arm64Registers.X0, Arm64Registers.X1, Arm64Registers.X2))[0]
        decode_arm64_instruction(b1)
        b2 = encode_amd64('movq', (m, Amd64Registers.RAX))[0]
        decode_amd64_instruction(b2)
        b2b = encode_amd64('movq', (m32, Amd64Registers.RAX))[0]
        decode_amd64_instruction(b2b)
        b3 = encode_amd64('movabsq', (0x123456789ABCDEF0, Amd64Registers.RAX))[0]
        decode_amd64_instruction(b3)
        buf64 = bytearray(b'\xe8\x00\x00\x00\x00\x90\x90\x90')
        lk64.apply(buf64, rel64, symbol_addr=0x1000, field_addr=0x200)
        lk64.apply(buf64, rel64_abs, symbol_addr=0x7F1234567890, field_addr=0x200)
        buf_arm = bytearray(encode_arm64('b', (0,))[0])
        lk_arm.apply(buf_arm, rel_arm, symbol_addr=0x1000, field_addr=0x200)

    with hir_session(threshold=2):
        for target in (
            encode_arm64,
            decode_arm64_instruction,
            memory_rm_bytes,
            decode_rm_fast,
            Amd64Linker.apply,
            apply_arm64_relocation,
            Arm64Linker.apply,
        ):
            drive(run_once, [()], until=target)

        assert 'StructPack' in graph_of(encode_arm64)
        assert 'StructUnpackBytes' in graph_of(decode_arm64_instruction)
        assert 'StructPack' in graph_of(memory_rm_bytes)
        assert 'StructUnpackBytes' in graph_of(decode_rm_fast)
        assert 'StructPackInto' in graph_of(Amd64Linker.apply)
        assert 'StructUnpackByteArray' in graph_of(apply_arm64_relocation)
        assert 'StructPackInto' in graph_of(apply_arm64_relocation)

        md_amd = get_compiled_metadata(Amd64Linker.apply) or {}
        md_arm_rel = get_compiled_metadata(apply_arm64_relocation) or {}
        md_arm = get_compiled_metadata(Arm64Linker.apply) or {}
        assert md_amd.get('frameless_offset') is not None, md_amd
        assert md_arm_rel.get('frameless_offset') is not None, md_arm_rel
        assert md_arm.get('frameless_offset') is not None, md_arm
        assert _rt.get_code_state(Amd64Linker.apply.__code__)['deopts'] == 0
        assert _rt.get_code_state(apply_arm64_relocation.__code__)['deopts'] == 0
        assert _rt.get_code_state(Arm64Linker.apply.__code__)['deopts'] == 0


_S_I32 = struct.Struct('<i')
_PACK_I32_INTO = _S_I32.pack_into
_UNPACK_I32_FROM = _S_I32.unpack_from
_UNPACK_I32 = _S_I32.unpack
_PACK_14I_INTO = struct.Struct('<14i').pack_into


class _HoistBufWrap:
    __slots__ = ('_buf',)

    def __init__(self, buf: bytearray) -> None:
        self._buf = buf


class _HoistBufView:
    __slots__ = ('_t', '_off')

    def __init__(self, t: _HoistBufWrap, off: int) -> None:
        self._t = t
        self._off = off

    @property
    def v0(self) -> int:
        return _UNPACK_I32_FROM(self._t._buf, self._off)[0]

    @property
    def v1(self) -> int:
        return _UNPACK_I32_FROM(self._t._buf, self._off + 4)[0]


def test_hoisted_bytearray_arraybuf_loop_and_edges() -> None:
    """
    Verify loop-hoisted `ArrayBuf(typecode='ba')` + `ArrayLen` + `ArrayUnlock` for `StructPackInto` and
    `StructUnpackByteArray`, including negative offsets, exact `unpack`, empty `bytearray(0)` slow fallback,
    OOB leaves, unsafe-op lock suppression (`ByteArrayItem`/`ByteArrayExtend`), and concurrent MT resizing.
    """

    def pack_and_sum(buf: bytearray, n: int) -> int:
        for i in range(n):
            struct.pack_into('<ii', buf, i * 8, i * 3, -i)
        acc = 0
        for i in range(n):
            a = _UNPACK_I32_FROM(buf, i * 8)[0]
            b = _UNPACK_I32_FROM(buf, i * 8 + 4)[0]
            acc += a + b
        return acc

    def neg_offset_sum(buf: bytearray, offs: list[int]) -> int:
        acc = 0
        for o in offs:
            acc += _UNPACK_I32_FROM(buf, o)[0]
        return acc

    def exact_unpack_sum(buf: bytearray, n: int) -> int:
        acc = 0
        for _ in range(n):
            acc += _UNPACK_I32(buf)[0]
        return acc

    def with_ba_item(buf: bytearray, n: int) -> int:
        acc = 0
        for i in range(n):
            acc += _UNPACK_I32_FROM(buf, i * 4)[0] + buf[i * 4]
        return acc

    def with_ba_slice(buf: bytearray, n: int) -> int:
        acc = 0
        for i in range(n):
            acc += _UNPACK_I32_FROM(buf, i * 4)[0] + len(buf[i:i + 1])
        return acc

    def with_ba_extend(buf: bytearray, n: int) -> int:
        acc = 0
        for i in range(n):
            buf.extend(b'\x00\x00\x00\x00')
            _PACK_I32_INTO(buf, i * 4, i)
            acc += _UNPACK_I32_FROM(buf, i * 4)[0]
        return acc

    with hir_session(threshold=2):
        ba64 = bytearray(64)
        drive(pack_and_sum, [(ba64, 8)])
        g_ps = graph_of(pack_and_sum)
        assert "ArrayBuf 'ba'" in g_ps and 'ArrayLen' in g_ps and 'ArrayUnlock' in g_ps, g_ps
        assert 'StructPackInto' in g_ps and 'StructUnpackByteArray' in g_ps, g_ps
        assert pack_and_sum(bytearray(64), 8) == sum(i * 2 for i in range(8))

        # Empty bytearray(0) (ob_start == NULL -> slow fallback) and OOB leave cleanly without lock leaks.
        with pytest.raises(struct.error):
            pack_and_sum(bytearray(0), 1)
        with pytest.raises(struct.error):
            pack_and_sum(bytearray(8), 2)
        assert pack_and_sum(bytearray(32), 4) == sum(i * 2 for i in range(4))

        ba16 = bytearray(struct.pack('<4i', 10, 20, 30, 40))
        drive(neg_offset_sum, [(ba16, [0, 4, -8, -4])])
        g_neg = graph_of(neg_offset_sum)
        assert "ArrayBuf 'ba'" in g_neg and 'StructUnpackByteArray' in g_neg, g_neg
        assert neg_offset_sum(ba16, [0, -16, 4, -4]) == 10 + 10 + 20 + 40
        with pytest.raises(struct.error):
            neg_offset_sum(ba16, [-20])

        ba4 = bytearray(struct.pack('<i', 11))
        drive(exact_unpack_sum, [(ba4, 6)])
        g_ex = graph_of(exact_unpack_sum)
        assert "ArrayBuf 'ba'" in g_ex and 'StructUnpackByteArray' in g_ex, g_ex
        assert exact_unpack_sum(ba4, 5) == 55
        with pytest.raises(struct.error):
            exact_unpack_sum(bytearray(12), 1)

        # Hoisted `ByteArrayItem` shares the locked `ArrayBuf 'ba'` cleanly with `ArrayUnlock` (no self-deadlock).
        drive(with_ba_item, [(ba16, 4)])
        assert 'ArrayUnlock' in graph_of(with_ba_item), graph_of(with_ba_item)
        assert with_ba_item(ba16, 4) == (10 + 20 + 30 + 40) * 2

        # `ByteArraySlice` inside loop must suppress `ArrayUnlock` (no self-deadlock on aliasing mutex).
        drive(with_ba_slice, [(ba16, 4)])
        assert 'ArrayUnlock' not in graph_of(with_ba_slice), graph_of(with_ba_slice)
        assert with_ba_slice(ba16, 4) == (10 + 20 + 30 + 40) + 4

        # `ByteArrayExtend` inside loop must suppress `ArrayBuf 'ba'` hoisting completely.
        drive(with_ba_extend, [(bytearray(), 4)])
        assert "ArrayBuf 'ba'" not in graph_of(with_ba_extend), graph_of(with_ba_extend)
        assert with_ba_extend(bytearray(), 5) == 10

        # Concurrent MT stress on hoisted locked `ArrayBuf 'ba'` loop + concurrent resizer.
        shared = bytearray(64)
        errs: list[BaseException] = []
        bar = threading.Barrier(4)

        def run_ps() -> None:
            try:
                bar.wait(timeout=10.0)
                for _ in range(400):
                    try:
                        pack_and_sum(shared, 4)
                    except struct.error:
                        pass
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        def run_resize() -> None:
            try:
                bar.wait(timeout=10.0)
                for k in range(400):
                    try:
                        if k & 1:
                            shared.extend(b'\x00' * 32)
                        else:
                            del shared[16:]
                    except BufferError:
                        pass
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        ts = [
            threading.Thread(target=run_ps),
            threading.Thread(target=run_ps),
            threading.Thread(target=run_resize),
            threading.Thread(target=run_resize),
        ]
        for t in ts:
            t.start()
        for t in ts:
            t.join(timeout=30.0)
            assert not t.is_alive()
        assert not errs, errs


def test_bytearray_bytes_new_extend_zero_14field_and_dup_hoist() -> None:
    """
    Verify:
    1. `ByteArrayNew` (`bytearray()`, `bytearray(n)`), `BytesNew` (`bytes(n)`), `ByteArrayExtendZero`
       (`ba.extend(bytes(k))` / `ba += bytes(k)`), plus `bytearray(ba)` copy semantics (no aliasing!) and
       negative-size / exported-buffer cold deopts.
    2. 14-field `struct.pack_into('<14i', ...)` lowers to native `StructPackInto` (`_MAX_STRUCT_FIELDS >= 14`).
    3. `Dup`-stripping `ArrayBuf 'ba'` loop hoisting on wrapper `self._t._buf`.
    """

    def make_and_grow(n: int, extra: int) -> tuple[int, int, int]:
        empty = bytearray()
        ba = bytearray(n)
        bs = bytes(n)
        ba.extend(bytes(extra))
        ba += bytes(extra)
        return len(empty), len(ba), len(bs)

    def copy_bytearray_must_not_alias(src: bytearray) -> tuple[bool, int]:
        cp = bytearray(src)
        cp[0] ^= 1
        return (cp is not src), src[0]

    def pack14_into(buf: bytearray, off: int, x: int) -> int:
        _PACK_14I_INTO(
            buf, off,
            x, x + 1, x + 2, x + 3, x + 4, x + 5, x + 6,
            x + 7, x + 8, x + 9, x + 10, x + 11, x + 12, x + 13,
        )
        return _UNPACK_I32_FROM(buf, off + 52)[0]

    def sum_via_nested_wrapper(w: _HoistBufWrap, n: int) -> int:
        acc = 0
        for i in range(n):
            v = _HoistBufView(w, i * 8)
            acc += v.v0 + v.v1
        return acc

    check(
        make_and_grow,
        [(0, 0), (8, 4), (32, 16)],
        [(-1, 4), (8, -1), (0, -5)],
    )
    check(
        copy_bytearray_must_not_alias,
        [lambda: (bytearray(b'\x05\x06'),)],
        [lambda: (bytearray(b''),)],
    )
    check(
        pack14_into,
        [lambda: (bytearray(64), 0, 10), lambda: (bytearray(128), 56, -3)],
        [lambda: (bytearray(40), 0, 1), lambda: (bytearray(64), 12, 1)],
    )
    wrap_ba = bytearray(struct.pack('<16i', *range(16)))
    check(sum_via_nested_wrapper, [(_HoistBufWrap(wrap_ba), 8)], [(_HoistBufWrap(bytearray(4)), 1)])

    with hir_session(threshold=2):
        drive(make_and_grow, [(8, 4)])
        g_mg = graph_of(make_and_grow)
        assert 'ByteArrayNew' in g_mg and 'BytesNew' in g_mg and 'ByteArrayExtendZero' in g_mg, g_mg

        # Exported memoryview blocks resize -> BufferError parity on ByteArrayExtendZero.
        def grow_one(ba: bytearray, k: int) -> int:
            ba.extend(bytes(k))
            return len(ba)

        drive(grow_one, [lambda: (bytearray(4), 8)])
        assert 'ByteArrayExtendZero' in graph_of(grow_one), graph_of(grow_one)
        exp_ba = bytearray(8)
        mv = memoryview(exp_ba)
        try:
            with pytest.raises(BufferError):
                grow_one(exp_ba, 8)
        finally:
            mv.release()
        assert grow_one(exp_ba, 8) == 16

        drive(pack14_into, [lambda: (bytearray(64), 0, 10)])
        g_14 = graph_of(pack14_into)
        assert 'StructPackInto 56B' in g_14 and 'CallC' not in g_14, g_14

        drive(sum_via_nested_wrapper, [(_HoistBufWrap(wrap_ba), 8)])
        assert sum_via_nested_wrapper(_HoistBufWrap(wrap_ba), 8) == sum(range(16))

        # Concurrent MT stress: ByteArrayExtendZero + StructUnpackByteArray on shared bytearray.
        def read_one(ba: bytearray) -> int:
            return _UNPACK_I32_FROM(ba, 0)[0]

        drive(read_one, [(bytearray(16),)])
        shared = bytearray(16)
        errs: list[BaseException] = []
        bar = threading.Barrier(4)
        grew = [0, 0]

        def run_grow(slot: int) -> None:
            try:
                bar.wait(timeout=10.0)
                for _ in range(200):
                    try:
                        grow_one(shared, 4)
                        grew[slot] += 4
                    except BufferError:
                        pass
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        def run_read() -> None:
            try:
                bar.wait(timeout=10.0)
                for _ in range(500):
                    read_one(shared)
            except BaseException as exc:  # noqa: BLE001
                errs.append(exc)

        ts2 = [
            threading.Thread(target=run_grow, args=(0,)),
            threading.Thread(target=run_grow, args=(1,)),
            threading.Thread(target=run_read),
            threading.Thread(target=run_read),
        ]
        for t in ts2:
            t.start()
        for t in ts2:
            t.join(timeout=30.0)
            assert not t.is_alive()
        assert not errs, errs
        assert len(shared) == 16 + grew[0] + grew[1]

    with hir_session(threshold=2, memory_model='relaxed'):
        drive(sum_via_nested_wrapper, [(_HoistBufWrap(wrap_ba), 8)])
        g_w = graph_of(sum_via_nested_wrapper)
        assert "ArrayBuf 'ba'" in g_w and 'AllocInstance' not in g_w, g_w
        assert sum_via_nested_wrapper(_HoistBufWrap(wrap_ba), 8) == sum(range(16))


def test_struct_unhashable_callable_fallback() -> None:
    """
    Regression: lifting calls to unhashable callables (such as `ctypes.cast`, a `ctypes.PYFUNCTYPE` `CFunctionType`)
    must not raise `TypeError` when `structcalls` checks membership in `_STRUCT_MODULE_FNS` / `_STRUCT_METHOD_DESCRS`.
    """

    p_void = ct.c_void_p

    def cast_addr(addr: int) -> int:
        ptr = ct.cast(addr, p_void)
        return int(ptr.value or 0)

    check(cast_addr, [(0,), (4096,), (0x12345678,)])
