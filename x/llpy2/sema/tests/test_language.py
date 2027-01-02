"""
Comprehensive differential & static-verification tests for the core `x.llpy2` language design:
  1. Pythonic sum types (`T | None`, `A | B`, `type Alias = ...`, pointer-niche `Ptr[T] | None` / `Ref[T] | None`),
     `IntEnum`, control-flow narrowing (`is None`, `isinstance`, `and`/`or`, ternary), and rich `match`
     (guards, OR-patterns, struct field destructuring, `as`-bindings, remaining-variant capture, ref-bindings).
  2. Automatic scope-exit RAII cleanup (`__del__` / `__exit__`), composite struct & sum-type destructors,
     drop flags for conditional move & conditional init, `defer(fn, *args)`, `try ... finally`, and explicit `move()`.
  3. Zero-cost typed `raise` / `try` / `except` / `else` / `finally` (single & multi-error, unit errors,
     re-`raise`, deep propagation, LIFO unwind interleaving with RAII/`defer`/`with`), across Mini-Miri Simulator,
     MIR JIT fast-path, and AOT ELF64 native binaries.
"""
import ctypes
import enum as py_enum
import subprocess
from pathlib import Path

import pytest

from paal import _rt
from paal.tools.c.probe import HostToolchainProber
from paal.tools.c.targets import host_target

from ...backends import Llpy2Simulator
from ...decls import addr_of
from ...decls import defer
from ...decls import fn
from ...decls import global_var
from ...decls import move
from ...decls import sizeof
from ...driver import Llpy2Compiler
from ...errors import BorrowError
from ...errors import RegionError
from ...errors import SemaError
from ...std import Slice
from ...std import Vec
from ...types import Error
from ...types import MutRef
from ...types import Ptr
from ...types import Ref
from ...types import bool_
from ...types import f64
from ...types import i32
from ...types import i64
from ...types import struct
from ...types import u64
from ...types import void


##
# 1. Pythonic Sum Types (`T | None`, `A | B`, `IntEnum`), Narrowing & Rich `match`.


class Color(py_enum.IntEnum):
    RED = 0
    GREEN = 1
    BLUE = 2


@struct
class Point:
    pass


@struct
class Circle:
    r: f64


@struct
class Rect:
    w: i64
    h: i64


type Shape = Point | Circle | Rect


@fn(export=False)
def _make_shape(kind: i64) -> Shape:
    if kind == 0:
        return Point()
    if kind == 1:
        return Circle(4.0)
    return Rect(6, 7)


@fn(export=False)
def _shape_area_isinstance(s: Shape) -> i64:
    if isinstance(s, Point):
        return 1
    if isinstance(s, Circle):
        return i64(s.r * s.r * 3.0)
    # Cascading narrowing proves `s` is `Rect` here!
    return s.w * s.h


@fn(export=False)
def _shape_score_match(s: Shape) -> i64:
    match s:
        case Point():
            return 1
        case Circle(r) if r > 5.0:
            return 999
        case Circle(r=r):
            return i64(r * 10.0)
        case Rect(w, h) if w == h:
            return w * 100
        case Rect(w=w, h=h):
            return w * h


@fn(export=False)
def _shape_is_round_or_point(s: Shape) -> bool_:
    match s:
        case Point() | Circle():
            return True
        case Rect():
            return False


@fn(export=False)
def _opt_div(a: i64, b: i64) -> i64 | None:
    return (a // b) if b != 0 else None


@fn(export=False)
def _opt_match(x: i64 | None) -> i64:
    match x:
        case None:
            return -1
        case v:
            return v * 2


@fn(export=False)
def _niche_ptr_lookup(arr: Ptr[i64], n: i64, target: i64) -> Ptr[i64] | None:
    for i in range(n):
        if arr[i] == target:
            return arr + i
    return None


@fn(export=False)
def _color_score(c: Color) -> i64:
    match c:
        case Color.RED | Color.GREEN:
            return 10
        case Color.BLUE:
            return 20


@fn(export=False)
def _int_match_guarded(x: i64) -> i64:
    match x:
        case 1 | 2 if x == 2:
            return 22
        case 1:
            return 11
        case other:
            return other + 100


@fn(export=True, name='sums_workload')
def sums_workload_clean() -> i32:
    # A. Canonical structural union `Shape = Point | Circle | Rect` + `isinstance` cascading narrowing.
    s0 = _make_shape(0)
    s1 = _make_shape(1)
    s2 = _make_shape(2)
    if _shape_area_isinstance(s0) != 1:
        return 1
    if _shape_area_isinstance(s1) != 48:
        return 2
    if _shape_area_isinstance(s2) != 42:
        return 3

    # B. Rich `match`: positional & keyword struct destructuring, guards with fallthrough, OR-patterns.
    if _shape_score_match(s0) != 1:
        return 4
    if _shape_score_match(Circle(6.0)) != 999:
        return 5
    if _shape_score_match(Circle(3.5)) != 35:
        return 6
    if _shape_score_match(Rect(5, 5)) != 500:
        return 7
    if _shape_score_match(Rect(6, 7)) != 42:
        return 8
    if not _shape_is_round_or_point(s0) or not _shape_is_round_or_point(s1) or _shape_is_round_or_point(s2):
        return 9

    # C. `T | None` narrowing (early return, `and`/`or`, ternary, `match case None: ... case v: ...`).
    d1 = _opt_div(84, 2)
    if d1 is None:
        return 10
    if d1 != 42:
        return 11
    d2 = _opt_div(84, 0)
    if d2 is not None:
        return 12
    if _opt_match(d1) != 84 or _opt_match(d2) != -1:
        return 13
    tern: i64 = d1 + 1 if d1 is not None else -1
    if tern != 43:
        return 14

    # D. Pointer-niche optimization: `Ptr[i64] | None` and `Ref[Rect] | None` are exactly 8 bytes!
    if sizeof(Ptr[i64] | None) != 8 or sizeof(Ref[Rect] | None) != 8:
        return 15
    a: i64 = 10
    b: i64 = 30
    found = _niche_ptr_lookup(addr_of(b), 1, 30)
    if found is None or found.deref != 30:
        return 16
    if _niche_ptr_lookup(addr_of(a), 1, 99) is not None:
        return 17

    # E. `IntEnum` & guarded int match with named default capture.
    if _color_score(Color.RED) != 10 or _color_score(Color.GREEN) != 10 or _color_score(Color.BLUE) != 20:
        return 18
    if _int_match_guarded(1) != 11 or _int_match_guarded(2) != 22 or _int_match_guarded(5) != 105:
        return 19

    # F. Ref-matching affine sum type (`Vec[u64] | None`) without copying or moving!
    v_opt: Vec[u64] | None = Vec[u64].new()
    if v_opt is not None:
        v_opt.push(u64(11))
        v_opt.push(u64(22))
    v_ref: Ref[Vec[u64] | None] = addr_of(v_opt)
    match v_ref:
        case None:
            return 20
        case Vec() as vr:
            if vr.len() != 2 or vr.get(0) + vr.get(1) != 33:
                return 21

    return 0


@fn(export=True, name='main')
def _sums_exe_main() -> i32:
    return sums_workload_clean()


def test_sum_types_narrowing_intenum_and_rich_match_differential(tmp_path: Path) -> None:
    # 1. Pure-Python Mini-Miri simulator.
    sim = Llpy2Simulator(
        structs=(Point, Circle, Rect),
        functions=(sums_workload_clean,),
    )
    assert sim.call(sums_workload_clean) == 0

    # 2. AOT ELF64 native binary.
    bundle = HostToolchainProber().probe()
    compiler = Llpy2Compiler()
    _, linked = compiler.build_executable(
        module_name='llpy2_sums_test',
        bundle=bundle,
        structs=(Point, Circle, Rect),
        functions=(sums_workload_clean, _sums_exe_main),
    )
    exe = tmp_path / 'llpy2_sums_test'
    exe.write_bytes(linked.data)
    exe.chmod(0o700)
    proc = subprocess.run([str(exe)], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'sums binary failed ({proc.returncode}): {proc.stderr}'

    # 3. MIR JIT fast-path on guarded int match with named default capture & structural union match.
    arch = host_target().arch.value
    code_bytes = compiler.assemble_mir_fast_bytes(_int_match_guarded, arch=arch)
    cm = _rt.CodeMemory(len(code_bytes))
    cm.write(0, code_bytes)
    cm.make_executable()
    fn_ptr = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(cm.addr)
    assert fn_ptr(1) == 11
    assert fn_ptr(2) == 22
    assert fn_ptr(7) == 107

    @fn(export=True)
    def _jit_shape_dispatch(kind: i64) -> i64:
        return _shape_score_match(_make_shape(kind))

    shape_bytes = compiler.assemble_mir_fast_bytes(_jit_shape_dispatch, structs=(Point, Circle, Rect), arch=arch)
    cm2 = _rt.CodeMemory(len(shape_bytes))
    cm2.write(0, shape_bytes)
    cm2.make_executable()
    sfn = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(cm2.addr)
    assert sfn(0) == 1
    assert sfn(1) == 40
    assert sfn(2) == 42


##
# 2. Automatic RAII Scope-Exit Cleanup, Composite/Sum Destructors, Drop Flags, `defer`, and Zero-Cost `raise`/`try`.


_g_trace_hash = global_var('_g_trace_hash', i64, 0)
_g_drop_count = global_var('_g_drop_count', i64, 0)


@fn(export=False)
def _trace(code: i64) -> void:
    global _g_trace_hash
    # Encodes exact sequence of events into base-100 digits so exact LIFO ordering is checked!
    _g_trace_hash = _g_trace_hash * 100 + code


@struct(affine=True)
class Tracked:
    """Affine handle using `__del__` to log exact destruction order into `_g_trace_hash`."""

    tag: i64

    def __del__(self: MutRef[Tracked]) -> void:
        global _g_drop_count
        _g_drop_count += 1
        _trace(self.tag)


@struct
class CompositeOwner:
    """Composite struct with NO custom `__del__` - compiler synthesizes reverse-field-order destructor!"""

    first: Tracked
    second: Tracked


@struct
class ParseError(Error):
    pos: i32


@struct
class RangeError(Error):
    val: i64


@struct
class EmptyInputError(Error):
    """0-field unit error struct."""


@fn(export=False)
def _consume_tracked(t: Tracked) -> i64:
    # Takes `t` by value and does NOT move it out -> automatically drops `t` before returning `t.tag`!
    return t.tag


@fn(export=False)
def _test_lifo_raii_and_defer() -> i64:
    global _g_trace_hash, _g_drop_count
    _g_trace_hash = 0
    _g_drop_count = 0
    a = Tracked(1)
    x: i64 = 2
    defer(_trace, x)  # Captures x=2 eagerly!
    x = 99
    b = Tracked(3)
    defer(_trace, 4)
    # Expected LIFO unwind order: 4 -> 3 (b) -> 2 (defer) -> 1 (a) => 04030201!
    return a.tag + b.tag


@fn(export=False)
def _test_composite_and_sum_auto_drop(include_opt: bool_) -> i64:
    global _g_trace_hash, _g_drop_count
    _g_trace_hash = 0
    _g_drop_count = 0
    bundle = CompositeOwner(Tracked(10), Tracked(20))
    opt: Tracked | None = Tracked(30) if include_opt else None
    # Unwind order: opt (30 if present), then bundle.second (20), then bundle.first (10)!
    return bundle.first.tag + (opt.tag if opt is not None else 0)


@fn(export=False)
def _test_drop_flags_cond_move_and_init(move_it: bool_, init_it: bool_) -> i64:
    global _g_trace_hash, _g_drop_count
    _g_trace_hash = 0
    _g_drop_count = 0
    a = Tracked(5)
    b: Tracked
    if init_it:
        b = Tracked(6)
        _ = b.tag
    if move_it:
        _ = _consume_tracked(move(a))
    return 0


@fn(export=False)
def _test_loop_raii_and_break() -> i64:
    global _g_trace_hash, _g_drop_count
    _g_trace_hash = 0
    _g_drop_count = 0
    for i in range(5):
        t = Tracked(i + 1)
        if i == 2:
            break  # Must drop t(3) on break!
        _ = t.tag
    # Expected drops: 1, 2, 3 -> 010203!
    return _g_drop_count


@fn(export=False, raises=(ParseError, RangeError, EmptyInputError))
def _parse_and_validate(code: i64) -> i64:
    if code == 0:
        raise EmptyInputError
    if code < 0:
        raise ParseError(i32(-code))
    if code > 100:
        raise RangeError(code)
    return code * 2


@fn(export=False, raises=(ParseError, RangeError, EmptyInputError))
def _propagating_helper(code: i64) -> i64:
    # Inner `Tracked(50)` + `defer(_trace, 51)` MUST unwind in LIFO order (51 then 50) if `_parse_and_validate` raises!
    inner = Tracked(50)
    defer(_trace, 51)
    v = _parse_and_validate(code)
    return v + inner.tag


@fn(export=False, raises=(ParseError, RangeError))
def _catch_empty_and_reraise_others(code: i64) -> i64:
    try:
        return _propagating_helper(code)
    except EmptyInputError:
        return -1
    except (ParseError, RangeError):
        _trace(77)
        raise  # Re-raise multi-error union `ParseError | RangeError`!


@fn(export=True, name='raii_and_exceptions_workload')
def raii_and_exceptions_workload() -> i32:
    global _g_trace_hash, _g_drop_count
    # 1. Exact LIFO ordering of automatic RAII + `defer` (with eager arg capture).
    if _test_lifo_raii_and_defer() != 4:
        return 1
    if _g_trace_hash != 4030201 or _g_drop_count != 2:
        return 2

    # 2. Composite struct (reverse field order) + affine `T | None` auto-drop!
    if _test_composite_and_sum_auto_drop(True) != 40:
        return 3
    if _g_trace_hash != 302010 or _g_drop_count != 3:
        return 4
    if _test_composite_and_sum_auto_drop(False) != 10:
        return 5
    if _g_trace_hash != 2010 or _g_drop_count != 2:
        return 6

    # 3. Drop flags for conditional `move` and conditional init (ZERO double-drop, ZERO leaks!).
    _ = _test_drop_flags_cond_move_and_init(True, True)
    # move_it=True drops `a(5)` inside `_consume_tracked`, then scope exit drops `b(6)` -> 5, 6!
    if _g_trace_hash != 506 or _g_drop_count != 2:
        return 7
    _ = _test_drop_flags_cond_move_and_init(False, False)
    # Only `a(5)` initialized and not moved -> 5!
    if _g_trace_hash != 5 or _g_drop_count != 1:
        return 8

    # 4. Loop per-iteration RAII drop + `break` unwind.
    if _test_loop_raii_and_break() != 3 or _g_trace_hash != 10203:
        return 9

    # 5. Zero-cost `raise` / `try` / `except` / `else` / `finally` + LIFO unwind across call frames!
    _g_trace_hash = 0
    _g_drop_count = 0
    else_ran: bool_ = False
    finally_ran: bool_ = False
    try:
        res_ok = _catch_empty_and_reraise_others(21)
        if res_ok != 92:  # 21*2 + 50
            return 10
    except (ParseError, RangeError):
        return 11
    else:
        else_ran = True
    finally:
        finally_ran = True
    if not else_ran or not finally_ran:
        return 12
    # Normal exit of `_propagating_helper` unwound defer(51) then inner(50) => 5150!
    if _g_trace_hash != 5150:
        return 13

    # 6. Caught `EmptyInput` inside `_catch_empty_and_reraise_others` still unwound `_propagating_helper`!
    _g_trace_hash = 0
    _g_drop_count = 0
    try:
        if _catch_empty_and_reraise_others(0) != -1:
            return 14
    except (ParseError, RangeError):
        return 15
    if _g_trace_hash != 5150 or _g_drop_count != 1:
        return 16

    # 7. Multi-frame unwind + bare `raise` re-raising `ParseError` + outer `finally` + outer RAII intact!
    _g_trace_hash = 0
    _g_drop_count = 0
    caught_pos: i32 = 0
    outer_fin: bool_ = False
    try:
        outer_t = Tracked(88)  # Inside try -> MUST drop BEFORE `except` runs!
        _ = _catch_empty_and_reraise_others(-7)
        _ = outer_t.tag
        return 17
    except ParseError as pe:
        caught_pos = pe.pos
    except RangeError:
        return 18
    finally:
        outer_fin = True

    if caught_pos != 7 or not outer_fin:
        return 19
    # Exact unwind trace: 51 (inner defer) -> 50 (inner Tracked) -> 77 (re-raise trace) -> 88 (outer_t in try)!
    if _g_trace_hash != 51507788 or _g_drop_count != 2:
        return 20

    # 8. Multi-error catch `except (ParseError, RangeError) as e:` narrowing `e` via `isinstance`!
    caught_val: i64 = 0
    try:
        _ = _catch_empty_and_reraise_others(250)
        return 21
    except (ParseError, RangeError) as e:
        if isinstance(e, RangeError):
            caught_val = e.val
        else:
            return 22
    if caught_val != 250:
        return 23

    # 9. `try ... finally` on early `return` from helper!
    if _test_finally_on_return() != 42 or _g_trace_hash != 99:
        return 24

    return 0


@fn(export=False)
def _test_finally_on_return() -> i64:
    global _g_trace_hash
    _g_trace_hash = 0
    try:
        return 42
    finally:
        _trace(99)


@fn(export=True, name='main')
def _raii_exe_main() -> i32:
    return raii_and_exceptions_workload()


def test_auto_raii_defer_and_zero_cost_exceptions_differential(tmp_path: Path) -> None:
    structs = (Tracked, CompositeOwner, ParseError, RangeError, EmptyInputError)
    globals_ = (_g_trace_hash, _g_drop_count)

    # 1. Pure-Python Mini-Miri simulator.
    sim = Llpy2Simulator(
        structs=structs,
        globals_=globals_,
        functions=(raii_and_exceptions_workload,),
    )
    assert sim.call(raii_and_exceptions_workload) == 0

    # 2. AOT ELF64 native binary.
    bundle = HostToolchainProber().probe()
    compiler = Llpy2Compiler()
    _, linked = compiler.build_executable(
        module_name='llpy2_raii_exc_test',
        bundle=bundle,
        structs=structs,
        globals_=globals_,
        functions=(raii_and_exceptions_workload, _raii_exe_main),
    )
    exe = tmp_path / 'llpy2_raii_exc_test'
    exe.write_bytes(linked.data)
    exe.chmod(0o700)
    proc = subprocess.run([str(exe)], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'raii/exc binary failed ({proc.returncode}): {proc.stderr}'

    # 3. MIR JIT fast-path on zero-cost exception function (no globals).
    @fn(export=False, raises=ParseError)
    def _jit_checked_div(a: i64, b: i64) -> i64:
        if b == 0:
            raise ParseError(i32(-99))
        return a // b

    @fn(export=True)
    def _jit_try_div(a: i64, b: i64) -> i64:
        try:
            return _jit_checked_div(a, b)
        except ParseError as e:
            return i64(e.pos)

    arch = host_target().arch.value
    code_bytes = compiler.assemble_mir_fast_bytes(_jit_try_div, structs=(ParseError,), arch=arch)
    cm = _rt.CodeMemory(len(code_bytes))
    cm.write(0, code_bytes)
    cm.make_executable()
    fn_ptr = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64, ctypes.c_int64)(cm.addr)
    assert fn_ptr(84, 2) == 42
    assert fn_ptr(84, 0) == -99


##
# 3. Compile-time negative checks (exhaustiveness, unhandled errors, guards, borrow/region safety).


@fn(export=False)
def _bad_non_exhaustive_sum(s: Shape) -> i64:
    out: i64 = 0
    match s:
        case Point():
            out = 1
        case Circle(r):
            out = i64(r)
    return out


@fn(export=False)
def _bad_guarded_arm_not_exhaustive(s: Shape) -> i64:
    out: i64 = 0
    match s:
        case Point():
            out = 1
        case Circle(r) if r > 0.0:
            out = i64(r)
        case Rect(w, h):
            out = w * h
    return out


@fn(export=False)
def _bad_non_exhaustive_intenum(c: Color) -> i64:
    out: i64 = 0
    match c:
        case Color.RED:
            out = 1
        case Color.GREEN:
            out = 2
    return out


@fn(export=False)
def _bad_unhandled_raise() -> i64:
    raise ParseError(i32(1))


@fn(export=False)
def _bad_unhandled_callee_error() -> i64:
    return _parse_and_validate(5)


@fn(export=False)
def _bad_escape_nullable_ref() -> Ref[Rect] | None:
    r = Rect(1, 2)
    return addr_of(r)


@fn(export=False)
def _bad_mut_ref_arg_while_borrowed() -> i64:
    v = Vec[u64].new()
    v.push(1)
    s: Slice[u64] = v.as_slice()
    _consume_mut_vec(v)
    return s.len()


@fn(export=False)
def _consume_mut_vec(v: MutRef[Vec[u64]]) -> void:
    v.push(2)


def test_compile_time_checks_for_sums_raises_and_borrows() -> None:
    compiler = Llpy2Compiler(check_ownership=True)

    with pytest.raises(SemaError, match='non-exhaustive match on sum type'):
        compiler.build_sema(module_name='e1', structs=(Point, Circle, Rect), functions=(_bad_non_exhaustive_sum,))

    with pytest.raises(SemaError, match='non-exhaustive match on sum type'):
        compiler.build_sema(
            module_name='e2', structs=(Point, Circle, Rect), functions=(_bad_guarded_arm_not_exhaustive,),
        )

    with pytest.raises(SemaError, match=r'non-exhaustive match on IntEnum.*Color\.BLUE'):
        compiler.build_sema(module_name='e3', functions=(_bad_non_exhaustive_intenum,))

    with pytest.raises(SemaError, match='cannot raise'):
        compiler.build_sema(module_name='e4', structs=(ParseError,), functions=(_bad_unhandled_raise,))

    with pytest.raises(SemaError, match='unhandled error'):
        compiler.build_sema(
            module_name='e5',
            structs=(ParseError, RangeError, EmptyInputError),
            functions=(_parse_and_validate, _bad_unhandled_callee_error),
        )

    with pytest.raises(RegionError, match='cannot return borrowed value'):
        compiler.build_sema(module_name='e6', structs=(Rect,), functions=(_bad_escape_nullable_ref,))

    with pytest.raises(BorrowError, match='still borrowed'):
        compiler.build_sema(module_name='e7', functions=(_consume_mut_vec, _bad_mut_ref_arg_while_borrowed))
