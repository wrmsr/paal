"""
Compile-time static safety tests for `x.llpy2.sema.OwnershipChecker` (strictly CPython-agnostic core):
  1. Affine ownership (`OwnershipError`): double-consume (`consumes_self=True`), use-after-move, conditional move,
     unconsumed resource leaks (`OwnedToken` / `Vec` / `Arena`), moving outer affine vars inside loops, overwriting
     unconsumed affine vars, plus valid `move()`, `drop()`, factory returns, and early-return inside loops.
  2. Lexical regions (`RegionError`): returning `Ref`/`MutRef`/`Slice` from local stack vars, `Vec`, or `Arena`;
     storing inner-region borrows into outer variables; plus valid caller-derived `Slice.sub()` and coexisting
     allocations inside a monotonic `Arena`.
  3. NLL borrow exclusivity (`BorrowError`): mutating or dropping a `Vec` while a derived `Slice` is still live
     (straight-line and loop-carried), plus valid NLL mutation AFTER the last use of a `Slice`.
"""
import pytest

from ...decls import addr_of
from ...decls import cast
from ...decls import consume
from ...decls import drop
from ...decls import fn
from ...decls import move
from ...driver import Llpy2Compiler
from ...errors import BorrowError
from ...errors import OwnershipError
from ...errors import RegionError
from ...std import Arena
from ...std import Slice
from ...std import Vec
from ...types import MutRef
from ...types import Ptr
from ...types import Ref
from ...types import bool_
from ...types import i64
from ...types import struct
from ...types import u64
from ...types import void


##


@struct
class Pair:
    a: i64
    b: i64


@struct(affine=True)
class LinearTicket:
    """Destructor-less strictly linear affine value (must be explicitly moved or dropped)."""

    ticket_id: u64


@struct(affine=True)
class OwnedToken:
    raw: u64

    def __enter__(self: Ref[OwnedToken]) -> Ref[OwnedToken]:
        return self

    @consume
    def steal(self: Ref[OwnedToken]) -> u64:
        val = self.raw
        self.raw = 0
        return val

    def __exit__(self: Ref[OwnedToken], *exc: object) -> void:
        self.raw = 0


def _check_fn(func, *, structs=()) -> None:
    Llpy2Compiler(check_ownership=True).build_sema(
        module_name='ownership_test',
        structs=structs,
        functions=(func,),
    )


##
# 1. Affine ownership tests (`OwnedToken`, `Vec[T]`, `Arena`).


@fn(export=False)
def _bad_token_double_steal(x: u64) -> u64:
    with OwnedToken(x) as tok:
        first = tok.steal()
        second = tok.steal()
        return second if first == 0 else first


@fn(export=False)
def _bad_token_use_after_steal(x: u64) -> u64:
    with OwnedToken(x) as tok:
        _ = tok.steal()
        return tok.raw


@fn(export=False)
def _bad_token_conditional_steal(x: u64, cond: bool_) -> u64:
    with OwnedToken(x) as tok:
        if cond:
            _ = tok.steal()
        return tok.steal()


@fn(export=False)
def _bad_linear_leak() -> u64:
    t = LinearTicket(99)
    return t.ticket_id


@fn(export=False)
def _bad_implicit_move_without_move_call() -> Vec[u64]:
    v = Vec[u64].new()
    w = v
    return move(w)


@fn(export=False)
def _bad_vec_double_move() -> Vec[u64]:
    v = Vec[u64].new()
    w = move(v)
    drop(w)
    return move(v)


@fn(export=False)
def _bad_vec_move_in_loop() -> i64:
    v = Vec[u64].new()
    acc: i64 = 0
    for _ in range(3):
        w = move(v)
        acc += w.len()
        drop(w)
    return acc


@fn(export=False)
def _bad_linear_overwrite_live() -> u64:
    t = LinearTicket(1)
    t = LinearTicket(2)
    return t.ticket_id


@fn(export=False)
def _ok_vec_auto_drop_and_overwrite() -> i64:
    v = Vec[u64].new()
    v.push(1)
    v = Vec[u64].new()
    v.push(2)
    v.push(3)
    return v.len()


@fn(export=False)
def _ok_vec_factory_and_drop() -> i64:
    v = Vec[u64].with_capacity(4)
    v.push(10)
    w = move(v)
    n = w.len()
    drop(w)
    return n


@fn(export=False)
def _ok_vec_early_return_in_loop(limit: i64) -> Vec[u64]:
    v = Vec[u64].new()
    for i in range(10):
        v.push(u64(i))
        if i == limit:
            return move(v)
    return move(v)


@fn(export=False)
def _ok_vec_passed_to_with() -> i64:
    v = Vec[u64].new()
    v.push(7)
    with move(v) as managed:
        managed.push(8)
        return managed.len()


def test_affine_ownership_errors_and_valid_moves() -> None:
    with pytest.raises(OwnershipError, match='consumed'):
        _check_fn(_bad_token_double_steal, structs=(OwnedToken,))

    with pytest.raises(OwnershipError, match='moved/consumed'):
        _check_fn(_bad_token_use_after_steal, structs=(OwnedToken,))

    with pytest.raises(OwnershipError, match='conditionally moved'):
        _check_fn(_bad_token_conditional_steal, structs=(OwnedToken,))

    with pytest.raises(OwnershipError, match='leaves scope'):
        _check_fn(_bad_linear_leak, structs=(LinearTicket,))

    with pytest.raises(OwnershipError, match='requires explicit `move'):
        _check_fn(_bad_implicit_move_without_move_call)

    with pytest.raises(OwnershipError, match='moved'):
        _check_fn(_bad_vec_double_move)

    with pytest.raises(OwnershipError, match='inside a loop'):
        _check_fn(_bad_vec_move_in_loop)

    with pytest.raises(OwnershipError, match='overwrite unconsumed linear affine'):
        _check_fn(_bad_linear_overwrite_live, structs=(LinearTicket,))

    # Destructible affine types automatically clean up on scope exit and overwrite!
    _check_fn(_ok_vec_auto_drop_and_overwrite)
    _check_fn(_ok_vec_factory_and_drop)
    _check_fn(_ok_vec_early_return_in_loop)
    _check_fn(_ok_vec_passed_to_with)


##
# 2. Lexical region & scope-escape tests (`Ref`, `MutRef`, `Slice`, `Arena`).


@fn(export=False)
def _bad_return_arena_ref() -> MutRef[Pair]:
    with Arena.new(1024) as a:
        p = a.alloc(Pair)
        p.a = 1
        return p


@fn(export=False)
def _bad_return_arena_slice() -> Slice[u64]:
    with Arena.new(1024) as a:
        return a.alloc_slice(u64, 4)


@fn(export=False)
def _bad_return_vec_slice() -> Slice[u64]:
    with Vec[u64].new() as v:
        v.push(1)
        return v.as_slice()


@fn(export=False)
def _bad_store_arena_slice_to_outer() -> u64:
    outer = Slice[u64](cast(Ptr[u64], 0), 0)
    with Arena.new(1024) as a:
        outer = a.alloc_slice(u64, 4)
    return outer.get(0)


@fn(export=False)
def _bad_return_local_ref() -> Ref[i64]:
    local_x: i64 = 42
    r: Ref[i64] = cast(Ref[i64], addr_of(local_x))
    return r


@fn(export=False)
def _ok_return_param_subslice(s: Slice[u64]) -> Slice[u64]:
    return s.sub(1, 3)


@fn(export=False)
def _ok_multiple_arena_borrows() -> i64:
    with Arena.new(2048) as a:
        p1 = a.alloc(Pair)
        p2 = a.alloc(Pair)
        sl = a.alloc_slice(i64, 4)
        p1.a = 10
        p2.b = 20
        sl.set(0, p1.a + p2.b)
        return sl.get(0) + p1.a + p2.b


def test_lexical_region_escape_rejection_and_valid_borrows() -> None:
    with pytest.raises(RegionError, match='cannot return borrowed value'):
        _check_fn(_bad_return_arena_ref, structs=(Pair,))

    with pytest.raises(RegionError, match='cannot return borrowed value'):
        _check_fn(_bad_return_arena_slice)

    with pytest.raises(RegionError, match='cannot return borrowed value'):
        _check_fn(_bad_return_vec_slice)

    with pytest.raises(RegionError, match='cannot escape into'):
        _check_fn(_bad_store_arena_slice_to_outer)

    with pytest.raises(RegionError, match='cannot return borrowed value'):
        _check_fn(_bad_return_local_ref)

    # Valid region & caller-borrow patterns pass cleanly!
    _check_fn(_ok_return_param_subslice)
    _check_fn(_ok_multiple_arena_borrows, structs=(Pair,))


##
# 3. NLL borrow exclusivity / container invalidation tests (`BorrowError`).


@fn(export=False)
def _bad_vec_push_while_sliced() -> u64:
    with Vec[u64].new() as v:
        v.push(10)
        s = v.as_slice()
        v.push(20)
        return s.get(0)


@fn(export=False)
def _bad_vec_push_in_loop_while_sliced() -> u64:
    with Vec[u64].new() as v:
        v.push(10)
        s = v.as_slice()
        acc: u64 = 0
        for i in range(4):
            acc += s.get(0)
            v.push(u64(i))
        return acc


@fn(export=False)
def _bad_drop_vec_while_sliced() -> u64:
    v = Vec[u64].new()
    v.push(5)
    s = v.as_slice()
    drop(v)
    return s.get(0)


@fn(export=False)
def _ok_nll_push_after_slice_last_use() -> u64:
    with Vec[u64].new() as v:
        v.push(10)
        s = v.as_slice()
        first = s.get(0)
        # `s` is never used again -> NLL ends borrow here -> `v.push` is safe!
        v.push(20)
        return first + v.get(1)


def test_nll_borrow_exclusivity_checks() -> None:
    with pytest.raises(BorrowError, match='still borrowed'):
        _check_fn(_bad_vec_push_while_sliced)

    with pytest.raises(BorrowError, match='still borrowed'):
        _check_fn(_bad_vec_push_in_loop_while_sliced)

    with pytest.raises(BorrowError, match='still borrowed'):
        _check_fn(_bad_drop_vec_while_sliced)

    _check_fn(_ok_nll_push_after_slice_last_use)
