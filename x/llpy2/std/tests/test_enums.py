"""
Tests for tagged unions (`@enum`), exhaustive `match`, generic `Option[T]` / `Result[T, E]`,
and affine/borrow ownership propagation through enum variants across Simulator, MIR fast-path, and AOT ELF64.
"""
import ctypes
import subprocess
from pathlib import Path

import pytest

from paal import _rt
from paal.tools.c.probe import HostToolchainProber
from paal.tools.c.targets import host_target

from ...backends import Llpy2Simulator
from ...decls import drop
from ...decls import fn
from ...decls import move
from ...driver import Llpy2Compiler
from ...enums import UnitVariant
from ...enums import Variant
from ...enums import enum
from ...errors import BorrowError
from ...errors import OwnershipError
from ...errors import RegionError
from ...errors import SemaError
from ...types import f64
from ...types import i32
from ...types import i64
from ...types import struct
from ...types import u64
from ..option import Option
from ..result import Result
from ..slice import Slice
from ..vec import Vec


##
# Concrete and generic tagged unions for differential testing.


@struct
class Rect:
    w: i64
    h: i64


@enum
class Shape:
    class POINT(UnitVariant):
        pass

    class CIRCLE(Variant[f64]):
        pass

    class RECT(Variant[Rect]):
        pass


@enum
class Color:
    class RED(UnitVariant):
        pass

    class GREEN(UnitVariant):
        pass

    class BLUE(UnitVariant):
        pass


@fn(export=False)
def _shape_score(s: Shape) -> i64:
    out: i64 = 0
    match s:
        case Shape.POINT():
            out = 1

        case Shape.CIRCLE(r):
            out = i64(r * 10.0)

        case Shape.RECT(rc):
            out = rc.w * rc.h

    return out


@fn(export=False)
def _color_code(c: Color) -> i64:
    out: i64 = 0
    match c:
        case Color.RED():
            out = 10

        case Color.GREEN():
            out = 20

        case Color.BLUE():
            out = 30

    return out


@fn(export=False)
def _safe_div(a: i64, b: i64) -> Result[i64, i32]:
    if b == 0:
        return Result[i64, i32].err(i32(-1))

    return Result[i64, i32].ok(a // b)


@fn(export=False)
def _make_vec_res(n: i64) -> Result[Vec[u64], i32]:
    if n < 0:
        return Result[Vec[u64], i32].err(i32(-2))

    v = Vec[u64].new()
    for i in range(n):
        v.push(u64(i + 1))

    return Result[Vec[u64], i32].ok(move(v))


@fn(export=True, name='main')
def enums_main() -> i32:
    # 1. Concrete enum with unit, float, and struct payloads.
    s0: Shape = Shape.POINT()
    s1: Shape = Shape.CIRCLE(3.5)
    s2: Shape = Shape.RECT(Rect(6, 7))
    if _shape_score(s0) != 1 or _shape_score(s1) != 35 or _shape_score(s2) != 42:
        return 1

    # 2. Unit-only enum matching both `Color.RED` and `Color.GREEN()`.
    if _color_code(Color.RED()) + _color_code(Color.GREEN()) + _color_code(Color.BLUE()) != 60:
        return 2

    # 3. Generic `Option[i64]` methods + exhaustive match.
    o1: Option[i64] = Option[i64].some(99)
    o2: Option[i64] = Option[i64].none()
    if not o1.is_some() or o1.is_none() or not o2.is_none():
        return 3

    if o1.unwrap_or(0) != 99 or o2.unwrap_or(77) != 77:
        return 4

    # 4. Generic `Result[i64, i32]` ok + err paths.
    r_ok = _safe_div(84, 2)
    r_err = _safe_div(84, 0)
    if not r_ok.is_ok() or not r_err.is_err():
        return 5

    if r_ok.unwrap_or(-1) != 42 or r_err.unwrap_or(-1) != -1:
        return 6

    err_code: i32 = 0
    match r_err:
        case Result.OK(_):
            err_code = 0

        case Result.ERR(code):
            err_code = code

    if err_code != -1:
        return 7

    # 5. Affine generic `Result[Vec[u64], i32]` extracted safely via `match move(res):`.
    rv = _make_vec_res(5)
    total: u64 = 0
    match move(rv):
        case Result.OK(vec):
            with move(vec) as mv:
                for i in range(mv.len()):
                    total += mv.get(i)

        case Result.ERR(_):
            return 8

    if total != 15:
        return 9

    rv_bad = _make_vec_res(-3)
    bad_code: i32 = 0
    match move(rv_bad):
        case Result.OK(vec2):
            drop(vec2)
            return 10

        case Result.ERR(c):
            bad_code = c

    if bad_code != -2:
        return 11

    return 0


def test_enums_differential_sim_and_aot(tmp_path: Path) -> None:
    sim = Llpy2Simulator(
        structs=(Rect, Shape, Color),
        functions=(enums_main,),
    )
    assert sim.call(enums_main) == 0

    bundle = HostToolchainProber().probe()
    compiler = Llpy2Compiler()
    _, linked = compiler.build_executable(
        module_name='llpy2_enums_test',
        bundle=bundle,
        structs=(Rect, Shape, Color),
        functions=(enums_main,),
    )

    exe = tmp_path / 'llpy2_enums_test'
    exe.write_bytes(linked.data)
    exe.chmod(0o700)
    proc = subprocess.run([str(exe)], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'AOT enums binary failed ({proc.returncode}): {proc.stderr}'


@fn(export=True)
def mir_enum_div(a: i64, b: i64) -> i64:
    r = _safe_div(a, b)
    out: i64 = 0
    match r:
        case Result.OK(val):
            out = val * 10

        case Result.ERR(code):
            out = i64(code)

    return out


def test_enums_on_mir_fast_path() -> None:
    compiler = Llpy2Compiler()
    arch = host_target().arch.value
    code_bytes = compiler.assemble_mir_fast_bytes(mir_enum_div, arch=arch)

    mem = _rt.CodeMemory(len(code_bytes))
    mem.write(0, code_bytes)
    mem.make_executable()
    c_fn = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64, ctypes.c_int64)(mem.addr)

    assert c_fn(42, 6) == 70
    assert c_fn(42, 0) == -1


##
# Static compile-time exhaustiveness, ownership, and region rejection tests.


@fn(export=False)
def _bad_non_exhaustive(c: Color) -> i64:
    out: i64 = 0
    match c:
        case Color.RED():
            out = 1

        case Color.GREEN():
            out = 2

    return out


@fn(export=False)
def _bad_duplicate_arm(c: Color) -> i64:
    out: i64 = 0
    match c:
        case Color.RED():
            out = 1

        case Color.RED():
            out = 2

        case _:
            out = 3

    return out


@fn(export=False)
def _bad_affine_match_without_move() -> i64:
    res = _make_vec_res(3)
    out: i64 = 0
    match res:
        case Result.OK(v):
            out = v.len()
            drop(v)

        case Result.ERR(c):
            out = i64(c)

    return out


@struct(affine=True)
class LinearReceipt:
    code: i64


@fn(export=False)
def _make_receipt_res(ok: i64) -> Result[LinearReceipt, i32]:
    if ok == 0:
        return Result[LinearReceipt, i32].err(i32(-1))
    r = LinearReceipt(ok)
    return Result[LinearReceipt, i32].ok(move(r))


@fn(export=False)
def _bad_affine_payload_leaked_in_arm() -> i64:
    res = _make_receipt_res(3)
    out: i64 = 0
    match move(res):
        case Result.OK(r):
            out = r.code

        case Result.ERR(c):
            out = i64(c)

    return out


@fn(export=False)
def _bad_escape_slice_through_option() -> Slice[u64]:
    with Vec[u64].new() as v:
        v.push(1)
        opt = Option[Slice[u64]].some(v.as_slice())
        match opt:
            case Option.SOME(sl):
                return sl

            case Option.NONE():
                return v.as_slice()

        return v.as_slice()


@fn(export=False)
def _bad_mutate_vec_while_option_slice_live() -> u64:
    with Vec[u64].new() as v:
        v.push(10)
        opt = Option[Slice[u64]].some(v.as_slice())
        v.push(20)
        out: u64 = 0
        match opt:
            case Option.SOME(sl):
                out = sl.get(0)

            case Option.NONE():
                out = 0

        return out


def test_enum_exhaustiveness_and_ownership_checks() -> None:
    compiler = Llpy2Compiler(check_ownership=True)

    with pytest.raises(SemaError, match=r'non-exhaustive.*Color\.BLUE'):
        compiler.build_sema(module_name='t1', structs=(Color,), functions=(_bad_non_exhaustive,))

    with pytest.raises(SemaError, match='duplicate match arm'):
        compiler.build_sema(module_name='t2', structs=(Color,), functions=(_bad_duplicate_arm,))

    with pytest.raises(OwnershipError, match='match move'):
        compiler.build_sema(module_name='t3', functions=(_bad_affine_match_without_move,))

    with pytest.raises(OwnershipError, match='leaves scope'):
        compiler.build_sema(module_name='t4', structs=(LinearReceipt,), functions=(_bad_affine_payload_leaked_in_arm,))

    with pytest.raises(RegionError, match='cannot return borrowed value'):
        compiler.build_sema(module_name='t5', functions=(_bad_escape_slice_through_option,))

    with pytest.raises(BorrowError, match='still borrowed'):
        compiler.build_sema(module_name='t6', functions=(_bad_mutate_vec_while_option_slice_live,))
