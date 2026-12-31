"""
End-to-end tests for `x.llpy2` compile-time generics, type-argument inference, and `x.llpy2.std` containers
(`Slice[T]`, `Vec[T]`, `HashMap[K, V]`, `Arena`) across Simulator, AOT ELF64, and MIR fast-path.
"""
import ctypes
import subprocess
from pathlib import Path

import pytest

from paal import _rt
from paal.tools.c.probe import HostToolchainProber
from paal.tools.c.targets import host_target

from ..backends import Llpy2Simulator
from ..backends import SimMemoryError
from ..decls import addr_of
from ..decls import cast
from ..decls import extern_fn
from ..decls import fn
from ..driver import Llpy2Compiler
from ..std import Arena
from ..std import HashMap
from ..std import Slice
from ..std import Vec
from ..types import Ptr
from ..types import i32
from ..types import i64
from ..types import struct
from ..types import u64
from ..types import void


##
# Generic helper functions & structs.


@struct
class Point:
    x: i64
    y: i64


@fn(export=False)
def swap_val[T](a: Ptr[T], b: Ptr[T]) -> void:
    tmp: T = a.deref
    a.deref = b.deref
    b.deref = tmp


@fn(export=False)
def clamp_val[T: int](x: T, lo: T, hi: T) -> T:
    if x < lo:
        return lo
    if x > hi:
        return hi
    return x


@fn(export=False)
def sum_u64_slice(s: Slice[u64]) -> u64:
    acc: u64 = 0
    for i in range(s.len()):
        acc += s.get(i)
    return acc


@fn(export=False)
def sum_points_slice(s: Slice[Point]) -> i64:
    acc: i64 = 0
    for i in range(s.len()):
        p = s.get(i)
        acc += p.x * 10 + p.y
    return acc


@fn(export=True, name='main')
def generics_main() -> i32:
    # 1. Generic functions with type-argument inference AND explicit specialization.
    a: i64 = 11
    b: i64 = 29
    swap_val(addr_of(a), addr_of(b))
    if a != 29 or b != 11:
        return 1

    if clamp_val(50, 0, 25) != 25:
        return 2
    if clamp_val[i64](-7, 0, 25) != 0:
        return 3
    if clamp_val(u64(12), u64(5), u64(20)) != 12:
        return 4

    # 2. `Vec[u64]` with growth across reallocs + NLL `Slice[u64]` borrowing & sub-slicing.
    with Vec[u64].new() as vu:
        for i in range(20):
            vu.push(u64(i + 1))
        if vu.len() != 20 or vu.cap() < 20:
            return 5

        sl = vu.as_slice()
        sub = sl.sub(5, 10)  # values 6, 7, 8, 9, 10 -> sum 40
        if sum_u64_slice(sl) != 210:
            return 6
        if sum_u64_slice(sub) != 40:
            return 7

        # `sl` and `sub` are dead here (NLL!) so mutating `vu` is legal!
        top = vu.pop()
        if top != 20 or vu.len() != 19:
            return 8
        vu.push(100)
        if vu.get(19) != 100:
            return 9

    # 3. `Vec[Point]` of user-defined structs.
    with Vec[Point].with_capacity(4) as vp:
        for i in range(10):
            vp.push(Point(i, i * 2))
        if vp.len() != 10:
            return 10
        # sum_{i=0..9} (i*10 + i*2) = 12 * 45 = 540
        if sum_points_slice(vp.as_slice()) != 540:
            return 11

    # 4. `HashMap[i64, i64]` supporting sentinel-edge keys `0` and `-1`, rehash, delete, & tombstone reuse.
    with HashMap[i64, i64].new(8) as hm:
        if not hm.put(0, 1000):
            return 12
        if not hm.put(-1, -999):
            return 13
        if hm.put(0, 1001):  # update returns False
            return 14

        for k in range(1, 50):
            hm.put(k * 7, k * k)

        if hm.len() != 51:
            return 15
        if hm.get_or(0, -1) != 1001 or hm.get_or(-1, 0) != -999:
            return 16
        if hm.get_or(35, -1) != 25:  # k=5 -> 5*7=35, val=25
            return 17
        if hm.contains(123456):
            return 18

        if not hm.delete(-1) or hm.contains(-1) or hm.len() != 50:
            return 19
        if hm.delete(-1):
            return 20

        # Re-insert deleted key reusing tombstone slot.
        if not hm.put(-1, 777) or hm.get_or(-1, 0) != 777 or hm.len() != 51:
            return 21

    # 5. `Arena` lexical region allocator: multiple coexisting typed `alloc` & `alloc_slice` allocations!
    with Arena.new(4096) as arena:
        p1 = arena.alloc(Point)
        p2 = arena.alloc(Point)
        p1.x = 3
        p1.y = 4
        p2.x = 5
        p2.y = 6

        s = arena.alloc_slice(u64, 8)
        for i in range(8):
            s.set(i, u64((i + 1) * 10))

        # Both `p1`, `p2`, and `s` remain live simultaneously in the same monotonic region!
        total: u64 = sum_u64_slice(s) + u64(p1.x + p1.y + p2.x + p2.y)
        if total != 360 + 18:
            return 22
        if arena.used() <= 0 or arena.remaining() >= 4096:
            return 23

    return 0


def test_generics_and_std_containers_differential(tmp_path: Path) -> None:
    # 1. Run in pure-Python Mini-Miri Simulator (with built-in heap + bounds + UAF checking!).
    sim = Llpy2Simulator(
        structs=(Point,),
        functions=(generics_main,),
    )
    assert sim.call(generics_main) == 0

    # 2. Compile & link the exact same generic program to a native ELF64 executable!
    bundle = HostToolchainProber().probe()
    compiler = Llpy2Compiler()
    _, linked = compiler.build_executable(
        module_name='llpy2_generics_test',
        bundle=bundle,
        structs=(Point,),
        functions=(generics_main,),
    )

    exe = tmp_path / 'llpy2_generics_test'
    exe.write_bytes(linked.data)
    exe.chmod(0o700)
    proc = subprocess.run([str(exe)], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'AOT generics executable failed with {proc.returncode}: {proc.stderr}'


##
# Verify generic functions also lower cleanly through the MIR fast-path into `CodeMemory`!


@fn(export=True)
def mir_clamp_and_swap(x: i64, y: i64) -> i64:
    a: i64 = clamp_val(x, 0, 100)
    b: i64 = clamp_val(y, 0, 100)
    swap_val(addr_of(a), addr_of(b))
    return a * 1000 + b


def test_generics_on_mir_fast_path() -> None:
    compiler = Llpy2Compiler()
    arch = host_target().arch.value
    code_bytes = compiler.assemble_mir_fast_bytes(mir_clamp_and_swap, arch=arch)

    mem = _rt.CodeMemory(len(code_bytes))
    mem.write(0, code_bytes)
    mem.make_executable()
    c_fn = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64, ctypes.c_int64)(mem.addr)

    sim = Llpy2Simulator(functions=(mir_clamp_and_swap,))
    for x, y in ((-5, 200), (12, 34), (99, 1)):
        assert c_fn(x, y) == sim.call(mir_clamp_and_swap, x, y)


##
# Verify Mini-Miri heap safety catches raw use-after-free and double-free dynamically!


_c_malloc = extern_fn('malloc', (u64,), Ptr[void])
_c_free = extern_fn('free', (Ptr[void],), void)


@fn(export=False)
def _raw_uaf() -> u64:
    p = cast(Ptr[u64], _c_malloc(8))
    p[0] = 42
    _c_free(cast(Ptr[void], p))
    return p[0]


@fn(export=False)
def _raw_double_free() -> void:
    p = _c_malloc(8)
    _c_free(p)
    _c_free(p)


def test_simulator_heap_uaf_and_double_free_detection() -> None:
    sim = Llpy2Simulator(functions=(_raw_uaf, _raw_double_free))

    with pytest.raises(SimMemoryError, match='use-after-free'):
        sim.call(_raw_uaf)

    with pytest.raises(SimMemoryError, match='double-free'):
        sim.call(_raw_double_free)
