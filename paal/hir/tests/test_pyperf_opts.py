# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Regression tests for pyperformance optimization wave (docs/134):
- Exp 1: `__slots__`-only `plan_class_value`, `bind_borrowed_dict_args` fast-skip, frameless `Generic LOAD_ATTR`
  hard/soft deopt split + monomorphic `Generic.frameless_ok` gate.
- Exp 2b: `<genexpr>` fusion via `hints.take` fallback, unknown-type `BoolOf`, and `CONTAINS_OP` on `list`.
- Exp 3b: hot-only MIR block counting in `inline_refcounts_for` and raised compact lowering thresholds.
- Exp 5: `identity_ctor` on borrowed pending locals (preserving `x is float(x)` and zero aliasing on mutation),
  read-only `Item` in pure leaf-abort splicing, and CPython 3.15 constant-slice loop splice recognition.
- Exp 6: frameless `len` fallback, frameless non-ABC `IsSubclass`, and pure-C `list.insert` / `BytesIO.getbuffer` /
  `ContextVar.get` / `math.gcd` / 2-arg `str.encode`.
- Exp 7c: `ForIter` leave-site classification, non-looping `handler_only` `Release(check_frame=False)` (including
  `__del__` `f_locals` mutation soundness and post-handler loop exclusion), and loop-depth weighted spill priority.
"""
import abc
import builtins
import codecs
import contextvars
import functools
import io
import math
import sys
import types
import typing as ta

import pytest

from ... import _rt
from ... import get_code_state
from ... import get_compiled_metadata
from ...targets import Target
from ...testing import wait_jit_idle
from ...utils import dataclasses as dc
from ..lowering.mirlowering import COMPACT_MAX_BLOCKS
from ..lowering.mirlowering import COMPACT_MAX_OPS
from ..profiling.profile import EmptyProfile
from ..runtime.compiling import Inputs
from ..runtime.compiling import generate
from ..runtime.compiling import inline_refcounts_for
from ..runtime.compiling import made_from
from ..runtime.compiling import plan_sites
from ..runtime.tiers import OPTIMIZING
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_F = ta.TypeVar('_F', bound=ta.Callable[..., ta.Any])


def _fresh_code(code: types.CodeType) -> types.CodeType:
    consts = tuple(_fresh_code(c) if isinstance(c, types.CodeType) else c for c in code.co_consts)
    return code.replace(co_consts=consts)


def _fresh(fn: _F) -> _F:
    raw = ta.cast('types.FunctionType', fn)
    clone = types.FunctionType(
        _fresh_code(raw.__code__),
        raw.__globals__,
        raw.__name__,
        raw.__defaults__,
        raw.__closure__,
    )
    clone.__qualname__ = raw.__qualname__
    clone.__kwdefaults__ = raw.__kwdefaults__
    return ta.cast('_F', clone)


def test_exp1_slotted_class_value_and_frameless_attr_gate_and_kw_bind() -> None:
    class Slotted:
        __slots__ = ('x',)
        TAG = 42

        def __init__(self, x: int) -> None:
            self.x = x

        def bump(self, d: int) -> int:
            return self.x + self.TAG + d

    # 1. `_rt.plan_class_value` succeeds for `__slots__`-only types (`keys_version == 0`, `valid_offset == 0`).
    plan = _rt.plan_class_value(Slotted, 'TAG')
    assert plan is not None, plan
    _ver, kv, voff, val = plan
    assert kv == 0 and voff == 0 and val == 42, plan

    def read_slotted_tag(o: Slotted) -> int:
        return o.TAG + o.x

    def call_slotted_bump(o: Slotted, d: int) -> int:
        return o.bump(d)

    s1, s2 = Slotted(10), Slotted(20)
    check(read_slotted_tag, [(s1,), (s2,)])
    check(call_slotted_bump, [(s1, 3), (s2, 5)])

    # 2. Monomorphic unspecializable `@cached_property` on an overflowed-dict class must set `frameless_ok=False`
    #    so it runs natively in framed HIR with 0 deopts instead of soft-deopting forever on a doomed frameless entry.
    class BigOverflow:
        def __init__(self, base: int) -> None:
            for i in range(25):
                setattr(self, f'f{i}', base + i)

        @functools.cached_property
        def computed(self) -> int:
            return self.f0 + self.f24  # type: ignore[attr-defined]

    @_fresh
    def read_overflow_cached(o: BigOverflow) -> int:
        return o.computed

    # 3. `bind_borrowed_dict_args` with interned / non-interned and same / different-length keyword keys.
    def target_kw(alpha, beta=10, *, gamma=100, **extra):
        return (alpha, beta, gamma, sorted(extra.items()))

    def target_strict(alpha, beta=10):
        return alpha + beta

    @_fresh
    def call_ex_kw(fn, pos, kw):
        return fn(*pos, **kw)

    with hir_session(threshold=3, direct_entries=True):
        rs_fresh = _fresh(read_slotted_tag)
        drive(rs_fresh, [(s1,), (s2,)])
        g_rs = graph_of(rs_fresh)
        assert 'Generic LOAD_ATTR' not in g_rs, g_rs
        assert _rt.state_frameless_status(_rt.code_state_addr(rs_fresh.__code__)) == 1
        d0 = get_code_state(rs_fresh)['deopts']
        for _ in range(50):
            assert rs_fresh(s1) == 52
            assert rs_fresh(s2) == 62
        assert get_code_state(rs_fresh)['deopts'] == d0
        # Mutating class attribute invalidates cleanly.
        Slotted.TAG = 99
        assert rs_fresh(s1) == 109
        Slotted.TAG = 42

        # Overflowed `@cached_property`: framed HIR (`frameless_status != 1`), zero deopts on fresh instances.
        b_warm = BigOverflow(1)
        _ = b_warm.computed
        drive(read_overflow_cached, [(b_warm,)])
        assert _rt.state_frameless_status(_rt.code_state_addr(read_overflow_cached.__code__)) != 1
        d_ov = get_code_state(read_overflow_cached)['deopts']
        for i in range(40):
            assert read_overflow_cached(BigOverflow(i)) == 2 * i + 24
        assert get_code_state(read_overflow_cached)['deopts'] == d_ov

        # Megamorphic frameless `Generic LOAD_ATTR` hitting an unplannable `@property` hard-deopts and stays sound.
        mega_classes = [
            type(f'M{i}', (), {'__init__': lambda self, v, _i=i: setattr(self, 'val', v + _i)})
            for i in range(8)
        ]
        mega_objs = [cls(10) for cls in mega_classes]

        class WithProp:
            @property
            def val(self) -> int:
                return 777

        @_fresh
        def mega_read(o: object) -> int:
            return o.val  # type: ignore[attr-defined]

        drive(mega_read, [(o,) for o in mega_objs])
        assert _rt.state_frameless_status(_rt.code_state_addr(mega_read.__code__)) == 1
        assert [mega_read(o) for o in mega_objs] == [10 + i for i in range(8)]
        # Repeatedly hitting unplannable property returns exact 777 and retires frameless entry cleanly.
        p = WithProp()
        for _ in range(40):
            assert mega_read(p) == 777
        assert [mega_read(o) for o in mega_objs] == [10 + i for i in range(8)]

        # `bind_borrowed_dict_args` interned vs non-interned & same/diff lengths.
        drive(target_kw, [(1, 2)], until=target_kw)
        drive(target_strict, [(1, 2)], until=target_strict)
        drive(
            call_ex_kw,
            [
                (target_kw, (1,), {'beta': 2, 'gamma': 3}),
                (target_strict, (1,), {'beta': 2}),
            ],
            until=call_ex_kw,
        )
        assert wait_jit_idle()
        non_intern_beta = ''.join(['b', 'e', 't', 'a'])
        non_intern_same_len = ''.join(['z', 'e', 't', 'a'])
        non_intern_diff_len = ''.join(['l', 'o', 'n', 'g', 'e', 'r'])
        assert call_ex_kw(
            target_kw,
            (5,),
            {
                non_intern_beta: 20,
                'gamma': 30,
                'xxxx': 1,  # interned, same length as beta (4), non-matching
                non_intern_same_len: 2,
                non_intern_diff_len: 3,
            },
        ) == (5, 20, 30, [('longer', 3), ('xxxx', 1), ('zeta', 2)])
        assert call_ex_kw(target_strict, (5,), {non_intern_beta: 7}) == 12
        with pytest.raises(TypeError):
            call_ex_kw(target_strict, (5,), {non_intern_same_len: 7})
        with pytest.raises(TypeError):
            call_ex_kw(target_strict, (5,), {'xxxx': 7})


def test_exp2b_genexpr_hints_boolof_and_contains_list() -> None:
    class FlipBool:
        def __init__(self, flag: bool, *, boom: bool = False) -> None:
            self.flag = flag
            self.boom = boom

        def __bool__(self) -> bool:
            if self.boom:
                raise ValueError('bool boom')
            return self.flag

    def any_in_cells(v: int, cells: list[list[int]]) -> bool:
        return any(v in cell for cell in cells)

    def all_not_in_cells(v: int, cells: list[list[int]]) -> bool:
        return all(v not in cell for cell in cells)

    def sum_in_cells(v: int, cells: list[list[int]]) -> int:
        return sum((1 if v in cell else 0) for cell in cells)

    def any_poly_truth(xs: list[object]) -> bool:
        return any(x for x in xs)

    def all_poly_truth(xs: list[object]) -> bool:
        return all(x for x in xs)

    def sum_via_hints(xs: list[int]) -> int:
        return sum(x * 2 for x in xs)

    check(
        any_in_cells,
        [(2, [[4, 5], [1, 2, 3]]), (9, [[1, 2], [3, 4]])],
        [(1, []), (1, [[]]), (1, [[True]]), (0, [[False]]), (2, [[2.0]])],
    )
    check(
        all_not_in_cells,
        [(9, [[4, 5], [1, 2]]), (2, [[4, 5], [1, 2]])],
        [(1, []), (1, [[]]), (1, [[True]])],
    )
    check(
        sum_in_cells,
        [(2, [[4, 5], [1, 2, 3], [2]]), (9, [[1, 2], [3, 4]])],
        [(1, []), (1, [[True], [1, 2]])],
    )
    check(
        any_poly_truth,
        [([0, '', None, FlipBool(False)],), ([0, 'ok'],), ([0, FlipBool(True)],)],
        [([0, FlipBool(False, boom=True)],), ([],)],
    )
    check(
        all_poly_truth,
        [([1, 'a', FlipBool(True)],), ([1, FlipBool(False), 'a'],)],
        [([1, FlipBool(True, boom=True)],), ([],)],
    )

    # Warm `sum_via_hints` in CPython so the interpreter specializes `FOR_ITER_LIST` inside the `<genexpr>`
    # code object, then compile directly without profiling `<genexpr>` (`policy.profiles(gen_code) is None`) ->
    # `_detect_genexpr_source` falls back to `take_hints(gen_code)` and fuses `<genexpr>` on first compile!
    for _ in range(60):
        assert sum_via_hints([1, 2, 3, 4]) == 20

    with hir_session(threshold=3, direct_entries=True):
        f_any_in = _fresh(any_in_cells)
        drive(f_any_in, [(2, [[4, 5], [1, 2, 3]]), (9, [[1, 2], [3, 4]])])
        g_in = graph_of(f_any_in)
        assert 'genexpr hdr' in g_in and 'ContainsListInt' in g_in and 'CallKnown' not in g_in, g_in
        d0 = get_code_state(f_any_in)['deopts']
        for _ in range(50):
            assert f_any_in(3, [[9, 8], [1, 3]]) is True
            assert f_any_in(3, [[9, 8], [7, 6]]) is False
        assert get_code_state(f_any_in)['deopts'] == d0

        f_sum_in = _fresh(sum_in_cells)
        drive(f_sum_in, [(2, [[4, 5], [1, 2, 3], [2]]), (9, [[1, 2], [3, 4]])])
        g_sum = graph_of(f_sum_in)
        assert 'genexpr hdr' in g_sum and 'ContainsListInt' in g_sum and 'CallKnown' not in g_sum, g_sum
        assert f_sum_in(2, [[4, 5], [1, 2, 3], [2]]) == 2

        f_poly = _fresh(any_poly_truth)
        drive(f_poly, [([0, '', None, FlipBool(False)],), ([0, 'ok'],), ([0, FlipBool(True)],)])
        g_poly = graph_of(f_poly)
        assert 'genexpr hdr' in g_poly and 'BoolOf' in g_poly and 'CallKnown' not in g_poly, g_poly
        assert f_poly([0, '', FlipBool(True)]) is True
        assert f_poly([0, '', FlipBool(False)]) is False
        with pytest.raises(ValueError, match='bool boom'):
            f_poly([0, FlipBool(False, boom=True)])

        g_hints = generate(
            sum_via_hints.__code__,
            Inputs(
                tier=OPTIMIZING,
                profile=EmptyProfile(),
                profiles=lambda _c: None,
                dicts=(sum_via_hints.__globals__, builtins.__dict__),
                site_plans=plan_sites(
                    sum_via_hints.__code__,
                    EmptyProfile(),
                    global_dicts=(id(sum_via_hints.__globals__), id(builtins.__dict__)),
                ),
            ),
        ).text
        assert 'genexpr hdr' in g_hints and 'CallKnown' not in g_hints, g_hints


def test_exp3b_hot_only_large_blocks_and_compact_thresholds() -> None:
    assert COMPACT_MAX_BLOCKS == 160
    assert COMPACT_MAX_OPS == 400

    # 200 hot + 200 cold = 400 total > 300, but hot == 200 <= 300 -> must stay `'hot'`.
    mixed_ir = types.SimpleNamespace(
        blocks=[
            *[types.SimpleNamespace(cold=False, loop=False) for _ in range(200)],
            *[types.SimpleNamespace(cold=True, loop=False) for _ in range(200)],
        ],
    )
    assert inline_refcounts_for(mixed_ir, True) == 'hot'

    # 301 hot blocks without loops -> False; with a loop -> `'loops'`.
    hot_no_loop = types.SimpleNamespace(blocks=[types.SimpleNamespace(cold=False, loop=False) for _ in range(301)])
    assert inline_refcounts_for(hot_no_loop, True) is False
    hot_with_loop = types.SimpleNamespace(
        blocks=[
            types.SimpleNamespace(cold=False, loop=True),
            *[types.SimpleNamespace(cold=False, loop=False) for _ in range(300)],
        ],
    )
    assert inline_refcounts_for(hot_with_loop, True) == 'loops'

    # Multi-branch medium function exercises compact lowering + cross-arch codegen.
    def medium_dispatch(x: int, k: int) -> int:
        acc = 0
        for i in range(k):
            v = (x + i) & 15
            if v == 0:
                acc += i + 1
            elif v == 1:
                acc += i * 2
            elif v == 2:
                acc += i * 3 - 1
            elif v == 3:
                acc += i ^ 7
            elif v == 4:
                acc += (i << 1) + 5
            elif v == 5:
                acc += i - 3
            elif v == 6:
                acc += i + 11
            elif v == 7:
                acc += i * 4
            elif v == 8:
                acc += i + 17
            elif v == 9:
                acc += i * 5
            elif v == 10:
                acc += i - 9
            else:
                acc += i + v
        return acc

    check(medium_dispatch, [(3, 20), (11, 15)], [(0, 0), (-5, 8)])
    with hir_session():
        fm = _fresh(medium_dispatch)
        drive(fm, [(3, 20), (11, 15)])
        md = get_compiled_metadata(fm)
        assert md is not None and md['kind'] == 'hir'
        made = made_from(md)
        made = dc.replace(made, site_plans=plan_sites(fm.__code__, made.profile))
        for arch in ('amd64', 'arm64'):
            gen = generate(fm.__code__, made, target=Target(arch, 'linux'))
            assert len(gen.machine) > 0, arch


def test_exp5_identity_ctor_pure_leaf_item_and_const_slice() -> None:
    class SubInt(int):
        pass

    class SubFloat(float):
        pass

    class SubStr(str):
        __slots__ = ()

    # 1. `identity_ctor` on borrowed pending locals: conversions (`float(i)`, `int(f)`, `str(i)`) stay unboxed,
    #    identity (`float(x)`, `int(x)`, `str(s)`) preserves exact object identity (`y is x`) AND has zero aliasing
    #    when the source local is subsequently mutated!
    def convert_pending_loop(n: int) -> float:
        total = 0.0
        for i in range(n):
            total += float(i) * 0.5
        return total

    def mutate_after_pending_int(a: int, b: int) -> tuple[int, int, type]:
        x = a * b
        y = int(x)
        x = 999
        return y, x, type(y)

    def mutate_after_pending_float(a: float, b: float) -> tuple[float, float, type]:
        x = a * b
        y = float(x)
        x = 999.5
        return y, x, type(y)

    def identity_pending_float(a: float, b: float) -> tuple[bool, float]:
        x = a * b
        y = float(x)
        return (x is y), y

    def identity_pending_int(a: int, b: int) -> tuple[bool, int]:
        x = a * b
        y = int(x)
        return (x is y), y

    def mutate_after_ref_str(s: str) -> tuple[str, str, type]:
        y = str(s)
        s = 'changed'
        return y, s, type(y)

    def ctor_exact_int(x: object) -> tuple[int, type]:
        y = int(x)  # type: ignore[call-overload]
        return y, type(y)

    def ctor_exact_float(x: object) -> tuple[float, type]:
        y = float(x)  # type: ignore[arg-type]
        return y, type(y)

    def ctor_exact_str(x: object) -> tuple[str, type]:
        y = str(x)
        return y, type(y)

    check(convert_pending_loop, [(20,), (5,)], [(0,)])
    check(mutate_after_pending_int, [(300, 700), (3, 4)], [(10**20, 2)])
    check(mutate_after_pending_float, [(1.5, 2.5), (10.0, 20.0)], [(0.0, 1.0)])
    check(identity_pending_float, [(1.5, 2.5), (1234.5, 2.0)])
    check(identity_pending_int, [(300, 700), (1000, 2000)])
    check(mutate_after_ref_str, [('hello',), ('world',)], [(SubStr('sub'),)])
    check(ctor_exact_int, [(42,), (1000,)], [(True,), (False,), (SubInt(7),), (3.9,), ('12',)])
    check(ctor_exact_float, [(1.5,), (2.5,)], [(SubFloat(3.5),), (7,), ('4.5',)])
    check(ctor_exact_str, [('abc',), ('xyz',)], [(SubStr('sub'),), (123,)])

    # 2. Read-only `Item` in pure leaf-abort splicing + CPython 3.15 constant-slice loop splice.
    def peek_item(xs: list[int], i: int) -> int:
        return xs[i]

    def sum_via_peek(xs: list[int], n: int) -> int:
        total = 0
        for i in range(n):
            total += peek_item(xs, i)
        return total

    def sum_const_slice(xs: list[int]) -> int:
        total = 0
        for x in xs[1:]:
            total += x
        return total

    def outer_const_slice(rows: list[list[int]]) -> int:
        total = 0
        for r in rows:
            total += sum_const_slice(r)
        return total

    data = list(range(20))
    rows = [[i, i + 1, i + 2, i + 3] for i in range(10)]
    check(sum_via_peek, [(data, 20), (data, 5)], [(data, 25)])
    check(outer_const_slice, [(rows,)], [([[], [1], [1, 2]],)])

    with hir_session(threshold=3, direct_entries=True):
        f_conv = _fresh(convert_pending_loop)
        drive(f_conv, [(20,), (5,)])
        g_conv = graph_of(f_conv)
        assert 'IntToFloat' in g_conv and 'Generic CALL' not in g_conv and '= Call' not in g_conv, g_conv
        assert f_conv(20) == sum(float(i) * 0.5 for i in range(20))

        f_id_f = _fresh(identity_pending_float)
        drive(f_id_f, [(1.5, 2.5), (1234.5, 2.0)])
        assert f_id_f(1234.5, 2.0) == (True, 2469.0)

        f_id_i = _fresh(identity_pending_int)
        drive(f_id_i, [(300, 700), (1000, 2000)])
        assert f_id_i(1000, 2000) == (True, 2000000)

        f_mut_f = _fresh(mutate_after_pending_float)
        drive(f_mut_f, [(1.5, 2.5)])
        assert f_mut_f(1.5, 2.5) == (3.75, 999.5, float)

        f_mut_i = _fresh(mutate_after_pending_int)
        drive(f_mut_i, [(300, 700)])
        assert f_mut_i(300, 700) == (210000, 999, int)

        drive(peek_item, [(data, 0), (data, 5)])
        drive(sum_via_peek, [(data, 20)])
        g_peek = graph_of(sum_via_peek)
        assert 'Item list' in g_peek and '= Call' not in g_peek and 'Generic CALL' not in g_peek, g_peek
        assert sum_via_peek(data, 20) == sum(data)
        with pytest.raises(IndexError):
            sum_via_peek(data, 25)

        drive(sum_const_slice, [(data,)])
        drive(outer_const_slice, [(rows,)])
        assert outer_const_slice(rows) == sum(sum(r[1:]) for r in rows)


def test_exp6_frameless_len_issubclass_and_pure_c_methods() -> None:
    class CustomSized:
        def __init__(self, n: int, *, fail: bool = False) -> None:
            self.n = n
            self.fail = fail

        def __len__(self) -> int:
            if self.fail:
                raise RuntimeError('len boom')
            return self.n

    class PlainBase:
        pass

    class PlainSub(PlainBase):
        pass

    class Unrelated:
        pass

    class HookAbc(abc.ABC):  # noqa: B024
        @classmethod
        def __subclasshook__(cls, sub: type) -> bool:
            return hasattr(sub, 'magic_marker')

    class HasMarker:
        magic_marker = 1

    @_fresh
    def poly_len(x: object) -> int:
        return len(x)  # type: ignore[arg-type]

    # Use globals (no closure freevars) so `is_plain_sub` is eligible for frameless `IsSubclass`,
    # while `is_hook_sub` with an ABC target must NOT be frameless.
    ns_sub: dict[str, ta.Any] = {'PlainBase': PlainBase, 'HookAbc': HookAbc}
    exec(  # noqa: S102
        'def is_plain_sub(c):\n'
        '    return issubclass(c, PlainBase)\n'
        'def is_hook_sub(c):\n'
        '    return issubclass(c, HookAbc)\n',
        ns_sub,
    )
    is_plain_sub = ns_sub['is_plain_sub']
    is_hook_sub = ns_sub['is_hook_sub']

    cv: contextvars.ContextVar[int] = contextvars.ContextVar('paal_exp6_cv', default=123)

    @_fresh
    def run_pure_c_ops(
            xs: list[int],
            bio: io.BytesIO,
            idx: int,
            val: int,
            a: int,
            b: int,
            s: str,
    ) -> tuple[ta.Any, ...]:
        xs.insert(idx, val)
        buf = bio.getbuffer()
        nbytes = len(buf)
        return (
            len(xs),
            nbytes,
            cv.get(),
            cv.get(-1),
            math.gcd(a, b),
            s.encode('utf-8', 'replace'),
            s.encode('utf-8', 'ignore'),
            s.encode('utf-8', 'strict'),
        )

    @_fresh
    def encode_custom_err(s: str) -> bytes:
        return s.encode('utf-8', 'paal_exp6_err')

    codecs.register_error('paal_exp6_err', lambda err: (b'?', err.end))

    check(
        poly_len,
        [([1, 2],), ((1, 2, 3),), ('abcd',), ({'a': 1},), ({1, 2},), (CustomSized(7),)],
        [(CustomSized(0, fail=True),), (42,)],
    )
    check(is_plain_sub, [(PlainSub,), (PlainBase,), (Unrelated,)], [(int,), (123,)])
    check(is_hook_sub, [(HasMarker,), (Unrelated,)], [(PlainSub,), (123,)])
    check(
        run_pure_c_ops,
        [
            lambda: ([1, 2, 3], io.BytesIO(b'abcdef'), 0, 99, 48, 18, 'héllo'),
            lambda: ([1, 2], io.BytesIO(b'xy'), -1, 7, -12, 8, 'abc'),
        ],
        [
            lambda: ([], io.BytesIO(b''), 10, 5, 0, 0, '€😀'),
            lambda: ([1], io.BytesIO(b'123456'), -10, 5, 10**25, 10**15, 'ok'),
        ],
    )

    with hir_session(threshold=3, direct_entries=True):
        f_len = _fresh(poly_len)
        drive(
            f_len,
            [([1, 2],), ((1, 2, 3),), ('abcd',), ({'a': 1},), ({1, 2},)],
        )
        g_len = graph_of(f_len)
        assert 'CallBuiltin len' in g_len, g_len
        assert _rt.state_frameless_status(_rt.code_state_addr(f_len.__code__)) == 1
        d_len = get_code_state(f_len)['deopts']
        assert [f_len(v) for v in ([1, 2], (1, 2, 3), 'abcd', {'a': 1}, {1, 2}, b'xyz')] == [2, 3, 4, 1, 2, 3]
        assert get_code_state(f_len)['deopts'] == d_len
        # Custom Python `__len__` and non-sized objects bail out cleanly.
        assert f_len(CustomSized(9)) == 9
        with pytest.raises(RuntimeError, match='len boom'):
            f_len(CustomSized(0, fail=True))
        with pytest.raises(TypeError):
            f_len(42)

        f_sub = _fresh(is_plain_sub)
        drive(f_sub, [(PlainSub,), (PlainBase,), (Unrelated,)])
        g_sub = graph_of(f_sub)
        assert 'IsSubclass' in g_sub, g_sub
        assert _rt.state_frameless_status(_rt.code_state_addr(f_sub.__code__)) == 1
        assert f_sub(PlainSub) is True
        assert f_sub(PlainBase) is True
        assert f_sub(Unrelated) is False
        with pytest.raises(TypeError):
            f_sub(123)

        f_hook = _fresh(is_hook_sub)
        drive(f_hook, [(HasMarker,), (Unrelated,)])
        assert _rt.state_frameless_status(_rt.code_state_addr(f_hook.__code__)) != 1
        assert f_hook(HasMarker) is True
        assert f_hook(Unrelated) is False

        f_pc = _fresh(run_pure_c_ops)
        drive(f_pc, [lambda: ([1, 2], io.BytesIO(b'abcdef'), 0, 9, 48, 18, 'héllo')])
        g_pc = graph_of(f_pc)
        assert 'GuardNoFrameObject' not in g_pc, g_pc
        tok = cv.set(555)
        try:
            res = f_pc([10, 20], io.BytesIO(b'abcdef'), 1, 15, 48, 18, 'héllo')
            assert res == (3, 6, 555, 555, 6, b'h\xc3\xa9llo', b'h\xc3\xa9llo', b'h\xc3\xa9llo')
        finally:
            cv.reset(tok)
        assert f_pc([10], io.BytesIO(b'ab'), 0, 1, 0, 15, 'ok')[2:4] == (123, -1)
        with pytest.raises(UnicodeEncodeError):
            f_pc([1], io.BytesIO(b'ab'), 0, 1, 4, 6, '\ud800')

        # Custom error handler is NOT in `_PURE_ENCODE_ERRORS` -> falls back cleanly and invokes registered handler.
        drive(encode_custom_err, [('abc',), ('a\ud800b',)])
        assert encode_custom_err('a\ud800b') == b'a?b'


def test_exp7c_for_iter_leave_handler_release_and_loop_spill_priority() -> None:
    # 1. `ForIter` deopt does NOT falsely trigger `observed=True`.
    class CustomIter:
        def __init__(self, xs: list[int]) -> None:
            self._xs = xs
            self._i = 0

        def __iter__(self):
            return self

        def __next__(self) -> int:
            if self._i >= len(self._xs):
                raise StopIteration
            v = self._xs[self._i]
            self._i += 1
            return v

    @_fresh
    def sum_iter(xs: ta.Iterable[int]) -> int:
        s = 0
        for x in xs:
            s += x
        return s

    # 2. Non-looping `handler_only` `Release(check_frame=False)`: stays `observed=False` with 0 deopts on caught
    #    exceptions, AND if `e.__del__` mutates `f_locals['result']` before returning, `forget_locals` ensures the
    #    mutated local is STILL observed accurately!
    class SimpleError(Exception):
        def __init__(self, code: int) -> None:
            super().__init__(code)
            self.code = code

    class MutatingError(Exception):
        def __init__(self, code: int) -> None:
            super().__init__(code)
            self.code = code

        def __del__(self) -> None:
            f = sys._getframe(1)
            if 'result' in f.f_locals:
                f.f_locals['result'] = 777

    @_fresh
    def catch_and_return(flag: bool, mutate: bool) -> int:
        result = 10
        try:
            if flag:
                if mutate:
                    raise MutatingError(42)
                raise SimpleError(42)
        except (SimpleError, MutatingError) as e:
            result = e.code
        return result

    # 3. Post-handler loop (like `copy._deepcopy_tuple`): block reachable from handler that IS a loop must NOT
    #    receive `in_handler=True`, and pending loop locals must remain exact.
    @_fresh
    def loop_after_except(d: dict[int, int], xs: list[int]) -> int:
        try:
            return d[xs[0]]
        except KeyError:
            pass
        acc = 0
        for x in xs:
            acc += x * 2
        return acc

    # 4. >16 numeric locals (outer-loop invariants + inner-loop temps): inner-loop depth priority keeps inner temps
    #    unboxed cleanly and matches interpreter exactly.
    @_fresh
    def nested_many_numerics(n: int, m: int, base: float) -> float:
        o0 = base + 1.0
        o1 = base + 2.0
        o2 = base + 3.0
        o3 = base + 4.0
        o4 = base + 5.0
        o5 = base + 6.0
        o6 = base + 7.0
        o7 = base + 8.0
        o8 = base + 9.0
        o9 = base + 10.0
        o10 = base + 11.0
        o11 = base + 12.0
        total = 0.0
        for i in range(n):
            o0 += 0.1
            o1 += 0.2
            o2 += 0.3
            o3 += 0.4
            o4 += 0.5
            o5 += 0.6
            o6 += 0.7
            o7 += 0.8
            o8 += 0.9
            o9 += 1.0
            o10 += 1.1
            o11 += 1.2
            a = o0 + o1
            b = o2 + o3
            c = o4 + o5
            d = o6 + o7
            e = o8 + o9
            f = o10 + o11
            for j in range(m):
                t1 = a * 0.5 + float(j)
                t2 = b * 0.25 + t1
                t3 = c * 0.125 + t2
                t4 = d * 0.0625 + t3
                t5 = e * 0.03125 + t4
                t6 = f * 0.015625 + t5
                total += t1 + t2 + t3 + t4 + t5 + t6
            total += float(i)
        return total

    check(catch_and_return, [(False, False), (True, False)], [(True, True)])
    check(loop_after_except, [({1: 99}, [1, 2, 3]), ({}, [1, 2, 3, 4])], [({}, [])])
    check(nested_many_numerics, [(4, 6, 1.5), (3, 5, 2.0)], [(0, 4, 1.0), (4, 0, 1.0)])

    with hir_session(threshold=3, direct_entries=True):
        # 1. `ForIter` deopt leaves `observed=False`.
        drive(sum_iter, [([1, 2, 3, 4],)])
        for _ in range(100):
            assert sum_iter(CustomIter([1, 2, 3, 4])) == 10
        assert wait_jit_idle()
        md_it = dict(get_compiled_metadata(sum_iter) or {})
        assert md_it.get('kind') == 'hir', md_it
        assert not md_it.get('observed'), md_it

        # 2. `Release(check_frame=False)` in handler: zero deopts + `observed=False` + `__del__` mutation observed!
        drive(catch_and_return, [(False, False), (True, False)])
        g_exc = graph_of(catch_and_return)
        assert 'no-frame-check' in g_exc, g_exc
        d_exc = get_code_state(catch_and_return)['deopts']
        for _ in range(200):
            assert catch_and_return(True, False) == 42
        assert wait_jit_idle()
        assert get_code_state(catch_and_return)['deopts'] == d_exc
        assert not (get_compiled_metadata(catch_and_return) or {}).get('observed')
        # Soundness: `MutatingExc.__del__` modifies `f_locals['result'] = 777` while `e` is being released ->
        # subsequent `LOAD_FAST result` MUST reload 777 from the frame!
        assert catch_and_return(True, True) == 777

        # 3. Loop after `except: pass` works with zero deopts.
        drive(loop_after_except, [({1: 99}, [1, 2, 3]), ({}, [1, 2, 3, 4])])
        d_lae = get_code_state(loop_after_except)['deopts']
        for _ in range(50):
            assert loop_after_except({1: 99}, [1, 2, 3]) == 99
            assert loop_after_except({}, [1, 2, 3, 4]) == 20
        assert get_code_state(loop_after_except)['deopts'] == d_lae

        # 4. Nested many numerics stays compiled with 0 steady-state deopts.
        want_mn = nested_many_numerics(4, 6, 1.5)
        drive(nested_many_numerics, [(4, 6, 1.5)])
        d_mn = get_code_state(nested_many_numerics)['deopts']
        for _ in range(20):
            assert nested_many_numerics(4, 6, 1.5) == want_mn
        assert get_code_state(nested_many_numerics)['deopts'] == d_mn


def test_m1_object_lock_strict_hoisting_and_soundness() -> None:
    """
    M1 (`ObjectLock`): under default `memory_model='strict'`, loop-invariant `LoadField`s hoist behind a
    non-blocking `ob_mutex` try-lock (with `managed_dict == NULL` check for inline-dict instances), sharing one
    outer lock across nested loops, bailing out cleanly on `vars(o)` / aliasing / contention, and refusing to lock
    exit-feeding flags (livelock prevention) or bodies with blocking mutex ops (AB-BA deadlock prevention).
    """

    import array
    import threading

    class InlineGrid:
        def __init__(self, w: int, h: int) -> None:
            self.w = w
            self.h = h
            self.data = array.array('d', [float(i % 13) for i in range(w * h)])

    class SlottedCfg:
        __slots__ = ('scale', 'bias')

        def __init__(self, scale: int, bias: int) -> None:
            self.scale = scale
            self.bias = bias

    class StopFlag:
        def __init__(self) -> None:
            self.stop = False

    def sum_inline_nested(g: InlineGrid, reps: int) -> float:
        total = 0.0
        for _ in range(reps):
            for y in range(g.h):
                for x in range(g.w):
                    total += g.data[y * g.w + x]
        return total

    def sum_slotted(cfg: SlottedCfg, xs: list[int]) -> int:
        total = 0
        for x in xs:
            total += x * cfg.scale + cfg.bias
        return total

    def sum_two_cfgs(a: SlottedCfg, b: SlottedCfg, xs: list[int]) -> int:
        total = 0
        for x in xs:
            total += x * a.scale + b.bias
        return total

    def spin_while_flag(f: StopFlag) -> int:
        n = 0
        while not f.stop:
            n += 1
        return n

    def break_on_flag(f: StopFlag, n: int) -> int:
        s = 0
        for i in range(n):
            if f.stop:
                break
            s += i
        return s

    def blocking_dict_body(cfg: SlottedCfg, d: dict[int, int], n: int) -> int:
        s = 0
        for i in range(n):
            s += d[i % 4] + cfg.scale
        return s

    g = InlineGrid(8, 6)
    sc1 = SlottedCfg(3, 5)
    sc2 = SlottedCfg(7, 11)
    xs = list(range(30))
    d = {0: 1, 1: 2, 2: 3, 3: 4}

    check(sum_inline_nested, [(g, 3)], [(InlineGrid(4, 3), 2)])
    check(sum_slotted, [(sc1, xs)], [(sc2, [1, 2])])
    check(sum_two_cfgs, [(sc1, sc2, xs), (sc1, sc1, xs)])
    check(blocking_dict_body, [(sc1, d, 20)])

    with hir_session(threshold=3, direct_entries=True):
        # 1. Inline-dict nested loops share ONE outer ObjectLock (check_no_dict=True) and hoist LoadField/ArrayBuf!
        f_grid = _fresh(sum_inline_nested)
        drive(f_grid, [(g, 3)])
        g_grid = graph_of(f_grid)
        assert 'ObjectLock' in g_grid and 'ArrayUnlock' in g_grid, g_grid
        assert g_grid.count('ObjectLock') == 1, g_grid
        want_g = sum_inline_nested(g, 3)
        assert f_grid(g, 3) == want_g

        # Materializing `__dict__` via `vars(g)` must cause `ObjectLock` to bail out cleanly and observe dict edits!
        g_dict = InlineGrid(4, 3)
        _ = vars(g_dict)
        g_dict.w = 2
        assert f_grid(g_dict, 2) == sum_inline_nested(g_dict, 2)

        # 2. `__slots__` class uses `ObjectLock` without managed-dict check, and handles `f(a, a)` aliasing!
        f_slot = _fresh(sum_slotted)
        drive(f_slot, [(sc1, xs)])
        g_slot = graph_of(f_slot)
        assert 'ObjectLock' in g_slot and 'ArrayUnlock' in g_slot, g_slot
        assert f_slot(sc1, xs) == sum_slotted(sc1, xs)

        f_two = _fresh(sum_two_cfgs)
        drive(f_two, [(sc1, sc2, xs)])
        assert f_two(sc1, sc2, xs) == sum_two_cfgs(sc1, sc2, xs)
        assert f_two(sc1, sc1, xs) == sum_two_cfgs(sc1, sc1, xs)

        # 3. Livelock protection: exit-feeding flag loops NEVER emit ObjectLock on `flag`, and terminate under
        #    cross-thread stop signal!
        f_while = _fresh(spin_while_flag)
        f_done = StopFlag()
        f_done.stop = True
        drive(f_while, [(f_done,)])
        assert 'ObjectLock' not in graph_of(f_while), graph_of(f_while)

        live_flag = StopFlag()
        res_box: list[int] = []

        def _stopper() -> None:
            import time
            time.sleep(0.02)
            live_flag.stop = True

        t_stop = threading.Thread(target=_stopper)
        t_stop.start()
        res_box.append(f_while(live_flag))
        t_stop.join(timeout=5.0)
        assert not t_stop.is_alive() and res_box[0] >= 0

        f_brk = _fresh(break_on_flag)
        drive(f_brk, [(f_done, 50)])
        assert 'ObjectLock' not in graph_of(f_brk), graph_of(f_brk)

        # 4. Blocking-op exclusion: dict lookup inside loop blocks ObjectLock on `cfg` (prevents AB-BA deadlock).
        f_blk = _fresh(blocking_dict_body)
        drive(f_blk, [(sc1, d, 20)])
        assert 'ObjectLock' not in graph_of(f_blk), graph_of(f_blk)
        assert f_blk(sc1, d, 20) == blocking_dict_body(sc1, d, 20)

        # 5. Live multi-threaded Dekker linearizability test on an inline-dict class with ObjectLock:
        #    Writer publishes `a[k] = 1` then `s.flag = 1`; reader checks `if s.flag == 1 and a[k] == 0: bad += 1`.
        #    With `ObjectLock` (acquiring `s`'s `ob_mutex`), `s.flag` is linearizable at loop entry (acquire before
        #    every `a[k]` read), so `bad == 0` ALWAYS (and zero deadlocks under `setattr` contention)!
        class InlineFlag:
            def __init__(self) -> None:
                self.flag = 0

        def dekker_reader(s: InlineFlag, a: array.array, n: int) -> int:
            bad = 0
            for i in range(n):
                if s.flag == 1 and a[i] == 0:
                    bad += 1
            return bad

        f_dek = _fresh(dekker_reader)
        a_warm = array.array('q', [0] * 64)
        s_warm0 = InlineFlag()
        s_warm1 = InlineFlag()
        s_warm1.flag = 1
        drive(f_dek, [(s_warm0, a_warm, 64), (s_warm1, a_warm, 64)])
        g_dek = graph_of(f_dek)
        assert 'ObjectLock' in g_dek and 'ArrayUnlock' in g_dek, g_dek

        bad_total = 0
        n_iters = 256
        for _ in range(150):
            s_cur = InlineFlag()
            a_cur = array.array('q', [0] * n_iters)
            barrier = threading.Barrier(2)

            def _writer(s_w: InlineFlag = s_cur, a_w: array.array = a_cur, b_w: threading.Barrier = barrier) -> None:
                b_w.wait()
                for k in range(n_iters):
                    a_w[k] = 1
                s_w.flag = 1

            tw = threading.Thread(target=_writer)
            tw.start()
            barrier.wait()
            bad_total += f_dek(s_cur, a_cur, n_iters)
            tw.join()
        assert bad_total == 0, f'non-linearizable observation under ObjectLock: bad_total={bad_total}'


def test_m7b_virtual_tuple_and_dup_range_box_elision() -> None:
    """
    M7b: range-index box elision handles `Dup(rbox)` chains and `VirtualTuple` operands (e.g. `G[y, x]` subscripted
    into an inlined `__getitem__`/`__setitem__`), eliminating `BoxInt`/`Dup`/`SwapLocal` in SOR-style inner loops
    while preserving exact `IndexError` deopt parity.
    """

    import array

    class Array2D:
        def __init__(self, w: int, h: int) -> None:
            self.w = w
            self.h = h
            self.data = array.array('d', [float((i * 7) % 19) for i in range(w * h)])

        def __getitem__(self, y_x: tuple[int, int]) -> float:
            y, x = y_x
            return self.data[y * self.w + x]

        def __setitem__(self, y_x: tuple[int, int], val: float) -> None:
            y, x = y_x
            self.data[y * self.w + x] = val

    def sor_step(omega: float, g: Array2D, iters: int) -> float:
        omega_over_four = omega * 0.25
        one_minus_omega = 1.0 - omega
        mm1 = g.h - 1
        nm1 = g.w - 1
        for _ in range(iters):
            for y in range(1, mm1):
                for x in range(1, nm1):
                    g[y, x] = omega_over_four * (
                        g[y - 1, x] + g[y + 1, x] + g[y, x - 1] + g[y, x + 1]
                    ) + one_minus_omega * g[y, x]
        return g.data[g.w + 1]

    g_ref = Array2D(10, 10)
    want = sor_step(1.25, g_ref, 3)

    with hir_session(threshold=3, direct_entries=True):
        f_sor = _fresh(sor_step)
        g_jit = Array2D(10, 10)
        drive(f_sor, [(1.25, Array2D(10, 10), 2)])
        hir_txt = graph_of(f_sor)
        assert 'ObjectLock' in hir_txt and 'ArrayBuf' in hir_txt, hir_txt
        assert 'BoxInt' not in hir_txt, hir_txt
        assert 'Dup ' not in hir_txt, hir_txt
        assert 'SwapLocal' not in hir_txt, hir_txt
        got = f_sor(1.25, g_jit, 3)
        assert got == want
        assert list(g_jit.data) == list(g_ref.data)

        # Out-of-bounds deopt parity when `g.w` exceeds backing buffer length
        g_oob = Array2D(4, 4)
        g_oob.w = 20
        with pytest.raises(IndexError):
            f_sor(1.25, g_oob, 1)


def test_m5_frozenset_fast_close_binops_and_comparisons() -> None:
    """
    M5: `frozenset`/`set` fast-closing (incl. `mask >= 64, used <= 128` and GC-tracked tuple keys),
    `frozenset` LHS `SetBinop` (`|`, `&`, `-`, `^` and methods), `SetCompare` (`<=`, `<`, `>=`, `>`, `==`, `!=`,
    `.issubset`, `.issuperset`), `SetAndLenFusion` on `frozenset`, and non-set operand despecialization.
    """

    def fs_ops_and_cmp(a: frozenset, b: frozenset, c: set) -> tuple:
        u = a | b
        i = a & b
        d = a - b
        x = a ^ b
        return (
            len(a & b),
            len(a - c),
            len(u),
            len(i),
            len(d),
            len(x),
            a <= u,
            a < u,
            u >= b,
            u > b,
            a == b,
            a != b,
            a.issubset(u),
            u.issuperset(b),
            a.difference(b) == d,
            a.intersection(b) == i,
            a.union(b) == u,
            a.symmetric_difference(b) == x,
            c <= u,
            c < u,
            c.issubset(u),
            c.issuperset(i),
        )

    def fs_large_mask_loop(items: list[frozenset]) -> int:
        # Exercise mask >= 64, used <= 128 fast-close path & GC-tracked tuple elements
        acc = 0
        base = frozenset((k, k + 1) for k in range(40))
        for fs in items:
            tmp = (base | fs) - fs
            acc += len(tmp & base)
        return acc

    def set_cmp_nonset(s: set, other: object) -> tuple[bool, bool, bool]:
        return (s == other, s != other, s.issubset(other) if isinstance(other, (list, set, frozenset)) else False)

    fs1 = frozenset(range(12))
    fs2 = frozenset(range(6, 18))
    s1 = set(range(2, 10))
    fs_same = frozenset(range(12))
    fs_empty: frozenset[int] = frozenset()
    tup_items = [frozenset((k, k + 1) for k in range(i, i + 25)) for i in range(0, 20, 5)]

    check(
        fs_ops_and_cmp,
        [(fs1, fs2, s1), (fs1, fs_same, s1), (fs_empty, fs1, set())],
        [(fs2, fs_empty, set(range(100)))],
    )
    check(fs_large_mask_loop, [(tup_items,)])
    check(set_cmp_nonset, [(s1, fs1), (s1, list(s1)), (s1, {1: 2}), (s1, 'not_a_set')])

    with hir_session(threshold=3, direct_entries=True):
        f_ops = _fresh(fs_ops_and_cmp)
        drive(f_ops, [(fs1, fs2, s1), (fs1, fs_same, s1)])
        hir_txt = graph_of(f_ops)
        assert 'SetCompare' in hir_txt, hir_txt
        assert 'SetBinop' in hir_txt, hir_txt
        assert 'SetAndLen' in hir_txt, hir_txt
        d0 = get_code_state(f_ops)['deopts']
        for _ in range(30):
            assert f_ops(fs1, fs2, s1) == fs_ops_and_cmp(fs1, fs2, s1)
            assert f_ops(fs1, fs_same, s1) == fs_ops_and_cmp(fs1, fs_same, s1)
            assert f_ops(fs_empty, fs1, set()) == fs_ops_and_cmp(fs_empty, fs1, set())
        assert get_code_state(f_ops)['deopts'] == d0


def test_m4_polymorphic_class_and_overflowed_dict_getattr() -> None:
    """
    M4: polymorphic `ATTR_CLASS` (slotted + inline-dict, immortal + deferred-RC values), overflowed managed
    `__dict__` (`ATTR_DICT` + `ATTR_INLINE` `valid == 0` + class default fallback), class attribute mutation /
    deletion invalidation, 8-way cache saturation fallback, and frameless `ll_getattr_site_frameless`.
    """

    class _HelperObj:
        pass

    def _fn_a() -> int:
        return 1

    def _fn_b() -> int:
        return 2

    class SlotA:
        __slots__ = ('x',)
        TAG = 10
        KIND = _HelperObj
        CB = _fn_a

        def __init__(self, x: int) -> None:
            self.x = x

    class SlotB:
        __slots__ = ('x',)
        TAG = 20
        KIND = int
        CB = _fn_b

        def __init__(self, x: int) -> None:
            self.x = x

    class DictA:
        TAG = 30
        KIND = str
        CB = _fn_a

        def __init__(self, x: int) -> None:
            self.x = x

    class DictB:
        TAG = 40
        KIND = float
        CB = _fn_b

        def __init__(self, x: int) -> None:
            self.x = x

    # Extra classes to saturate the 8-way cache (> 8 distinct classes at one site).
    extra_classes = [type(f'ExtraCls{k}', (), {'TAG': 100 + k}) for k in range(10)]

    def read_poly_tag(objs: list) -> int:
        total = 0
        for o in objs:
            total += o.TAG
        return total

    def read_poly_deferred(objs: list) -> list:
        return [(o.KIND, o.CB) for o in objs]

    def read_single_frameless(o: ta.Any) -> int:
        return o.TAG

    a_slot = SlotA(1)
    b_slot = SlotB(2)
    a_dict = DictA(3)
    b_dict = DictB(4)

    # Instance shadowing via inline dict
    a_shadow = DictA(5)
    a_shadow.TAG = 300

    # Instance with overflowed managed dict (many dynamic attrs -> materializes PyDictObject, `valid == 0`)
    b_overflow = DictB(6)
    for k in range(40):
        setattr(b_overflow, f'dyn_{k}', k)
    b_overflow_shadow = DictB(7)
    for k in range(40):
        setattr(b_overflow_shadow, f'dyn_{k}', k)
    b_overflow_shadow.TAG = 400

    base_objs = [a_slot, b_slot, a_dict, b_dict, a_shadow, b_overflow, b_overflow_shadow]
    many_objs = [*base_objs, *(c() for c in extra_classes)]

    check(read_poly_tag, [(base_objs,), (many_objs,)])
    check(read_poly_deferred, [(base_objs[:4],)])
    check(read_single_frameless, [(o,) for o in base_objs])

    with hir_session(threshold=3, direct_entries=True):
        f_poly = _fresh(read_poly_tag)
        f_def = _fresh(read_poly_deferred)
        f_fl = _fresh(read_single_frameless)

        drive(f_poly, [(base_objs,)])
        drive(f_def, [(base_objs[:4],)])
        drive(f_fl, [(o,) for o in base_objs])

        assert f_poly(base_objs) == read_poly_tag(base_objs)
        assert f_poly(many_objs) == read_poly_tag(many_objs)
        assert f_def(base_objs[:4]) == read_poly_deferred(base_objs[:4])
        for o in base_objs:
            assert f_fl(o) == read_single_frameless(o)

        # Class attribute mutation & deletion invalidation!
        DictA.TAG = 31
        SlotA.TAG = 11
        assert f_poly(base_objs) == read_poly_tag(base_objs)
        assert f_fl(a_dict) == 31
        assert f_fl(a_slot) == 11
        assert f_fl(a_shadow) == 300  # instance shadow still wins

        # Delete instance shadow -> must fall back to mutated class attr (31)
        del a_shadow.TAG
        assert f_fl(a_shadow) == 31
        assert f_poly(base_objs) == read_poly_tag(base_objs)

        # Delete overflowed instance shadow -> must fall back to DictB.TAG (40)
        del b_overflow_shadow.TAG
        assert f_fl(b_overflow_shadow) == 40
        assert f_poly(base_objs) == read_poly_tag(base_objs)

        # Delete class attribute -> must raise AttributeError
        del DictB.TAG
        with pytest.raises(AttributeError):
            f_fl(b_dict)
        with pytest.raises(AttributeError):
            f_fl(b_overflow)


def test_m6_genexpr_fusion_expansion_and_runtime_range() -> None:
    """
    M6: `<genexpr>` fusion for `tuple`, `set`, `list`, `min`, `max` (incl. CPython 3.15 bytecode-inlined
    `BUILD_LIST`/`BUILD_SET` loops), closure-capturing genexprs (`COPY_FREE_VARS; RESUME`), runtime `range`
    variables, empty/NaN edge cases, and `Release(quiet=True)` inside pure genexpr bodies.
    """

    def fused_collectors(xs: list[int], offset: int) -> tuple:
        t = tuple(x * 2 + offset for x in xs if x % 2 == 0)
        s = set(x + offset for x in xs if x > 1)  # noqa: C401
        ls = list(x - offset for x in xs)  # noqa: C400
        mn = min(x * x - offset for x in xs)
        mx = max(x * x + offset for x in xs)
        return (t, s, ls, mn, mx)

    def fused_runtime_range(start: int, stop: int, step: int, bias: int) -> tuple:
        r = range(start, stop, step)
        t = tuple(i + bias for i in r if (i & 1) == 0)
        s = sum(i * 3 + bias for i in r)
        mn = min(i + bias for i in r)
        mx = max(i + bias for i in r)
        return (t, s, mn, mx)

    def fused_min_max_edge(xs: list[float]) -> tuple[float, float]:
        return (min(x * 1.0 for x in xs), max(x * 1.0 for x in xs))

    def fused_with_closure(xs: list[int], k: int) -> tuple:
        # Nested closure capturing `k` inside genexpr (`COPY_FREE_VARS` followed by `RESUME`)
        def inner() -> tuple:
            return (
                tuple(x + k for x in xs),
                set(x * k for x in xs),  # noqa: C401
                min(x - k for x in xs),
                max(x + k for x in xs),
            )
        return inner()

    xs = [3, -2, 5, 0, 8, -1, 4]
    check(fused_collectors, [(xs, 7), ([1, 2, 3], -3)])
    check(fused_runtime_range, [(0, 15, 2, 1), (10, -4, -3, 5), (0, 5, 1, 0)])
    check(fused_min_max_edge, [([3.0, -1.5, 2.5],), ([float('nan'), 1.0, 2.0],), ([1.0, float('nan'), 2.0],)])
    check(fused_with_closure, [(xs, 4), ([10, 20], -2)])

    with hir_session(threshold=3, direct_entries=True):
        f_col = _fresh(fused_collectors)
        f_rng = _fresh(fused_runtime_range)
        f_mm = _fresh(fused_min_max_edge)

        drive(f_col, [(xs, 7), ([1, 2, 3], -3)])
        drive(f_rng, [(0, 15, 2, 1), (10, -4, -3, 5)])
        drive(f_mm, [([3.0, -1.5, 2.5],)])

        assert f_col(xs, 7) == fused_collectors(xs, 7)
        assert f_rng(0, 15, 2, 1) == fused_runtime_range(0, 15, 2, 1)
        assert f_rng(10, -4, -3, 5) == fused_runtime_range(10, -4, -3, 5)

        # Empty min/max raises ValueError cleanly
        with pytest.raises(ValueError, match='empty'):
            f_mm([])
        # NaN propagation matches CPython exactly
        got_nan_first = f_mm([float('nan'), 1.0, 2.0])
        assert math.isnan(got_nan_first[0]) and math.isnan(got_nan_first[1])
        assert f_mm([1.0, float('nan'), 2.0]) == (1.0, 2.0)
        # Runtime range step == 0 raises ValueError cleanly
        with pytest.raises(ValueError, match='zero'):
            f_rng(0, 5, 0, 1)


class _L1BVec3Dict:
    def __init__(self, x: float, y: float, z: float) -> None:
        self.x = x
        self.y = y
        self.z = z


class _L1BVec3Slot:
    __slots__ = ('x', 'y', 'z')

    def __init__(self, x: float, y: float, z: float) -> None:
        self.x = x
        self.y = y
        self.z = z


class _L1BVecConstDefault:
    def __init__(self, x: float, y: float) -> None:
        self.x = x
        self.y = y
        self.kind = 'const_tag'


_L1B_DEL_EVENTS: list[str] = []


class _L1BTrackedDel:
    def __init__(self, label: str) -> None:
        self.label = label

    def __del__(self) -> None:
        _L1B_DEL_EVENTS.append(f'del:{self.label}')


def test_l1b_unboxed_float_and_multi_return_abi_and_pea() -> None:
    """
    L1-Part B: `UNBOXED_RET_FLOAT`, `arg_float_mask`, `UNBOXED_RET_MULTI` (`MULTI_TUPLE` & `MULTI_RECORD`),
    caller PEA-driven `ExtractOut` commitment (non-escaping, partial escape, unconditionally escaping abort),
    `__del__` finalizer ordering on unused `Rep.REF` slots, dynamic `__init__` monkey-patch fallback,
    constant-default record rejection, frameless-calling-frameless multi-return, and `amd64`/`arm64` codegen.
    """

    from ...engines import get_engine
    from ..ir.ops import UNBOXED_MULTI_RECORD
    from ..ir.ops import UNBOXED_MULTI_TUPLE
    from ..ir.ops import UNBOXED_RET_FLOAT
    from ..ir.ops import UNBOXED_RET_INT
    from ..ir.ops import UNBOXED_RET_MULTI
    from ..ir.ops import UNBOXED_RET_OBJ
    from ..ir.ops import unpack_unboxed_sig_full
    from ..ir.reps import Rep

    # Large-enough bodies so they do NOT inline into callers -> guarantees cross-call ABI + PEA `ExtractOut`!
    def _big_float_fn(x: float, y: float, n: int) -> float:
        acc = x * 1.0
        for i in range(n):
            acc = acc + y * 0.5 - float(i & 1) * 0.0
            if acc > 1e9:
                acc = acc * 0.5
        return acc

    def _big_float_to_int(x: float, y: float, n: int) -> int:
        acc = 0
        for i in range(n):
            if x + y > float(i):
                acc += 1
            else:
                acc += 2
        return acc

    def _big_float_to_obj(x: float, y: float, n: int) -> list:
        out = []
        for i in range(n):
            if x + y > float(i):
                out.append(i)
        return out

    def _big_multi_tuple(a: int, b: float, tag: object, n: int) -> tuple:
        si = a
        sf = b
        for i in range(n):
            si += (i & 3)
            sf += 0.25
        return (si, sf, si > 10, tag)

    def _make_vec_dict(x: float, y: float, z: float, n: int) -> _L1BVec3Dict:
        ax, ay, az = x + 0.0, y + 0.0, z + 0.0
        for i in range(n):
            ax = ax + 0.5
            ay = ay - 0.25
            az = az + float(i & 1) * 0.125
        return _L1BVec3Dict(ax, ay, az)

    def _make_vec_slot(x: float, y: float, z: float, n: int) -> _L1BVec3Slot:
        ax, ay, az = x + 0.0, y + 0.0, z + 0.0
        for i in range(n):
            ax = ax + 0.5
            ay = ay - 0.25
            az = az + float(i & 1) * 0.125
        return _L1BVec3Slot(ax, ay, az)

    def _make_vec_const_default(x: float, y: float, n: int) -> _L1BVecConstDefault:
        ax, ay = x + 0.0, y + 0.0
        for _ in range(n):
            ax = ax + 0.5
            ay = ay - 0.25
        return _L1BVecConstDefault(ax, ay)

    # Callers exercising non-escaping, partial escape, unconditionally escaping, and frameless-to-frameless
    def caller_float_and_tuple(x: float, y: float, tag: object, n: int, esc: bool) -> tuple:
        f_val = _big_float_fn(x, y, n)
        i_val = _big_float_to_int(x, y, n)
        o_val = _big_float_to_obj(x, y, n)
        if esc:
            t_esc = _big_multi_tuple(i_val, f_val, tag, n)
            return (t_esc, len(o_val))
        a, b, c, d = _big_multi_tuple(i_val, f_val, tag, n)
        return (a, b, c, d, len(o_val))

    def caller_vec_no_escape(x: float, y: float, z: float, n: int) -> float:
        total = 0.0
        for _ in range(4):
            v1 = _make_vec_dict(x, y, z, n)
            v2 = _make_vec_slot(x, y, z, n)
            total += v1.x + v1.y + v1.z + v2.x + v2.y + v2.z
        return total

    def caller_vec_partial_escape(x: float, y: float, z: float, n: int, esc: bool) -> object:
        v = _make_vec_dict(x, y, z, n)
        if esc:
            return v
        return v.x + v.y + v.z

    def caller_vec_always_escape(x: float, y: float, z: float, n: int) -> _L1BVec3Dict:
        return _make_vec_dict(x, y, z, n)

    def caller_frameless_vec(x: float, y: float, z: float, n: int) -> float:
        v = _make_vec_slot(x, y, z, n)
        return v.x * 2.0 + v.y + v.z

    def _make_with_del(a: int, label: str, n: int) -> tuple:
        s = a
        for i in range(n):
            s += i
        return (s, _L1BTrackedDel(label))

    def caller_del_order(a: int, label: str, n: int) -> int:
        pair = _make_with_del(a, label, n)
        x = pair[0]
        _L1B_DEL_EVENTS.append(f'mid:{label}')
        return x

    with hir_session(threshold=3, direct_entries=True):
        # 1. Warm all callees first so their `[UB]` entries & shapes are published before callers compile.
        drive(_big_float_fn, [(1.5, 2.5, 4), (-0.0, 0.0, 1)])
        drive(_big_float_to_int, [(1.5, 2.5, 4)])
        drive(_big_float_to_obj, [(1.5, 2.5, 4)])
        drive(_big_multi_tuple, [(5, 1.5, 'ok', 4)])
        drive(_make_vec_dict, [(1.0, 2.0, 3.0, 4)])
        drive(_make_vec_slot, [(1.0, 2.0, 3.0, 4)])
        drive(_make_vec_const_default, [(1.0, 2.0, 4)])
        drive(_make_with_del, [(3, 'w', 4)])
        assert wait_jit_idle()

        # Verify expected unboxed signatures on every callee
        sig_f = (get_compiled_metadata(_big_float_fn) or {}).get('unboxed_sig', 0)
        inf_f = unpack_unboxed_sig_full(sig_f)
        assert (
            inf_f.ret_kind == UNBOXED_RET_FLOAT and
            inf_f.arg_float_mask == 0b011 and
            inf_f.arg_int_mask == 0b100
        ), inf_f

        sig_fi = (get_compiled_metadata(_big_float_to_int) or {}).get('unboxed_sig', 0)
        inf_fi = unpack_unboxed_sig_full(sig_fi)
        assert (
            inf_fi.ret_kind == UNBOXED_RET_INT and
            inf_fi.arg_float_mask == 0b011 and
            inf_fi.arg_int_mask == 0b100
        ), inf_fi

        sig_fo = (get_compiled_metadata(_big_float_to_obj) or {}).get('unboxed_sig', 0)
        inf_fo = unpack_unboxed_sig_full(sig_fo)
        assert (
            inf_fo.ret_kind == UNBOXED_RET_OBJ and
            inf_fo.arg_float_mask == 0b011 and
            inf_fo.arg_int_mask == 0b100
        ), inf_fo

        sig_mt = (get_compiled_metadata(_big_multi_tuple) or {}).get('unboxed_sig', 0)
        inf_mt = unpack_unboxed_sig_full(sig_mt)
        assert inf_mt.ret_kind == UNBOXED_RET_MULTI and inf_mt.multi_kind == UNBOXED_MULTI_TUPLE, inf_mt
        assert inf_mt.out_reps == (Rep.INT, Rep.FLOAT, Rep.BOOL, Rep.REF), inf_mt

        sig_vd = (get_compiled_metadata(_make_vec_dict) or {}).get('unboxed_sig', 0)
        inf_vd = unpack_unboxed_sig_full(sig_vd)
        assert inf_vd.ret_kind == UNBOXED_RET_MULTI and inf_vd.multi_kind == UNBOXED_MULTI_RECORD, inf_vd
        assert inf_vd.out_reps == (Rep.FLOAT, Rep.FLOAT, Rep.FLOAT), inf_vd
        st_vd = _rt.code_state_addr(_make_vec_dict.__code__)
        hir_eng = get_engine('hir')
        assert getattr(hir_eng, 'unboxed_shapes').lookup(st_vd, sig_vd) is not None

        sig_vs = (get_compiled_metadata(_make_vec_slot) or {}).get('unboxed_sig', 0)
        inf_vs = unpack_unboxed_sig_full(sig_vs)
        assert inf_vs.ret_kind == UNBOXED_RET_MULTI and inf_vs.multi_kind == UNBOXED_MULTI_RECORD, inf_vs
        assert inf_vs.out_reps == (Rep.FLOAT, Rep.FLOAT, Rep.FLOAT), inf_vs

        # Constant-default record must NOT publish UNBOXED_RET_MULTI (no raw PyObject* in stores_rw)
        sig_vc = (get_compiled_metadata(_make_vec_const_default) or {}).get('unboxed_sig', 0)
        assert unpack_unboxed_sig_full(sig_vc).ret_kind != UNBOXED_RET_MULTI

        # 2. Warm callers and verify `ExtractOut` fires ONLY where beneficial!
        drive(caller_float_and_tuple, [(1.5, 2.5, 't', 4, False)])
        drive(caller_vec_no_escape, [(1.0, 2.0, 3.0, 4)])
        drive(caller_vec_partial_escape, [(1.0, 2.0, 3.0, 4, False)])
        drive(caller_vec_always_escape, [(1.0, 2.0, 3.0, 4)])
        drive(caller_frameless_vec, [(1.0, 2.0, 3.0, 4)])
        drive(caller_del_order, [(3, 'warm', 4)])
        assert wait_jit_idle()

        g_ft = graph_of(caller_float_and_tuple)
        g_noesc = graph_of(caller_vec_no_escape)
        g_part = graph_of(caller_vec_partial_escape)
        g_always = graph_of(caller_vec_always_escape)
        g_flvec = graph_of(caller_frameless_vec)

        assert 'ExtractOut' in g_ft, g_ft
        assert 'ExtractOut' in g_noesc, g_noesc
        assert 'ExtractOut' in g_part, g_part
        assert 'ExtractOut' not in g_always, g_always
        assert 'ExtractOut' in g_flvec, g_flvec
        assert (get_compiled_metadata(caller_frameless_vec) or {}).get('frameless_offset') is not None

        # 3. Functional parity: special floats (-0.0, NaN, ±inf), partial escape, cold deopt!
        assert math.copysign(1.0, _big_float_fn(-0.0, 0.0, 0)) == -1.0
        assert math.isnan(_big_float_fn(float('nan'), 1.0, 2))
        assert math.isinf(_big_float_fn(float('inf'), 1.0, 2))
        assert caller_float_and_tuple(1.5, 2.5, 'hi', 4, False) == (10, 7.5, False, 'hi', 4)
        assert caller_float_and_tuple(1.5, 2.5, 'hi', 4, True) == ((10, 7.5, False, 'hi'), 4)
        assert caller_vec_no_escape(1.0, 2.0, 3.0, 4) == pytest.approx(58.0)
        assert caller_vec_partial_escape(1.0, 2.0, 3.0, 4, False) == pytest.approx(7.25)
        esc_v = caller_vec_partial_escape(1.0, 2.0, 3.0, 4, True)
        assert isinstance(esc_v, _L1BVec3Dict) and (esc_v.x, esc_v.y, esc_v.z) == (3.0, 1.0, 3.25)
        alw_v = caller_vec_always_escape(1.0, 2.0, 3.0, 4)
        assert isinstance(alw_v, _L1BVec3Dict) and (alw_v.x, alw_v.y, alw_v.z) == (3.0, 1.0, 3.25)
        assert caller_frameless_vec(1.0, 2.0, 3.0, 4) == pytest.approx(10.25)

        # Cold deopt inside UNBOXED_RET_FLOAT callee (non-float arg / int arg triggering deopt + resume)
        assert _big_float_fn(1, 2.5, 3) == pytest.approx(4.75)

        # 4. __del__ finalizer ordering: `_L1BTrackedDel.__del__` MUST run AFTER `mid:chk` (not eagerly at ExtractOut)!
        _L1B_DEL_EVENTS.clear()
        assert caller_del_order(5, 'chk', 4) == 11
        assert _L1B_DEL_EVENTS == ['mid:chk', 'del:chk'], _L1B_DEL_EVENTS

        # 5. Cross-arch (`amd64` + `arm64`) codegen check on unboxed float, multi-tuple, and multi-record callers
        for fn_c in (_big_float_fn, _big_multi_tuple, _make_vec_dict, caller_vec_no_escape, caller_float_and_tuple):
            md_c = get_compiled_metadata(fn_c)
            assert md_c is not None and md_c['kind'] == 'hir'
            made_c = made_from(md_c)
            made_c = dc.replace(made_c, site_plans=plan_sites(fn_c.__code__, made_c.profile))
            for arch in ('amd64', 'arm64'):
                gen_c = generate(fn_c.__code__, made_c, target=Target(arch, 'linux'), direct_entries=True)
                assert len(gen_c.machine) > 0, (fn_c.__name__, arch)

        # 6. Dynamic monkey-patch of `_L1BVec3Dict.__init__` triggers cold `FRAMELESS_RESUME` cleanly!
        patched_calls: list[tuple[float, float, float]] = []
        orig_init = _L1BVec3Dict.__init__

        def _patched_init(self: _L1BVec3Dict, x: float, y: float, z: float) -> None:
            patched_calls.append((x, y, z))
            self.x = x * 10.0
            self.y = y * 10.0
            self.z = z * 10.0

        _L1BVec3Dict.__init__ = _patched_init  # type: ignore[method-assign]
        try:
            assert caller_vec_partial_escape(1.0, 2.0, 3.0, 4, False) == pytest.approx(72.5)
            assert len(patched_calls) == 1
        finally:
            _L1BVec3Dict.__init__ = orig_init  # type: ignore[method-assign]


def test_l1b_vault_roundtrip_and_record_fail_closed(tmp_path) -> None:
    """
    L1-Part B Vault soundness: `UNBOXED_RET_FLOAT`, `arg_float_mask`, and `MULTI_TUPLE` round-trip cleanly across
    processes through `paal/hir/vault`, while `MULTI_RECORD` fails closed (never crashes or loads stale pointers).
    """

    import json
    import subprocess
    import textwrap

    mod_dir = tmp_path / 'mod'
    cache_dir = tmp_path / 'cache'
    mod_dir.mkdir()
    cache_dir.mkdir()

    (mod_dir / 'l1b_mod.py').write_text(textwrap.dedent("""
        class Rec:
            __slots__ = ('x', 'y')
            def __init__(self, x, y):
                self.x = x
                self.y = y

        def ub_float(a, b, n):
            s = a
            for _ in range(n):
                s = s + b * 0.5
            return s

        def ub_tuple(a, b, n):
            si = a
            sf = b
            for i in range(n):
                si += i
                sf += 0.25
            return (si, sf)

        def ub_record(a, b, n):
            ax = a
            ay = b
            for _ in range(n):
                ax += 0.5
                ay -= 0.25
            return Rec(ax, ay)

        def driver(x, y, n):
            f = ub_float(x, y, n)
            t = ub_tuple(n, f, n)
            r = ub_record(f, y, n)
            return (f, t[0], t[1], r.x + r.y)
    """))

    runner = textwrap.dedent("""
        import json, sys
        import paal
        from paal.hir.vault import CacheConfig, register_engine
        from paal.testing import wait_jit_idle

        mod_dir, cache_dir, phase = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, mod_dir)
        import l1b_mod

        cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == 'reload'))
        register_engine(cfg, name='hir-l1b-cc')
        paal.install(engine='hir-l1b-cc', threshold=3, direct_entries=True)
        try:
            for _ in range(12 if phase == 'train' else 6):
                for _ in range(8):
                    l1b_mod.ub_float(1.5, 2.0, 4)
                    l1b_mod.ub_tuple(3, 1.5, 4)
                    l1b_mod.ub_record(1.0, 2.0, 4)
                    l1b_mod.driver(1.5, 2.0, 4)
                assert wait_jit_idle()
            res = l1b_mod.driver(1.5, 2.0, 4)
            info = {}
            for name in ('ub_float', 'ub_tuple', 'ub_record', 'driver'):
                fn = getattr(l1b_mod, name)
                md = paal.get_compiled_metadata(fn.__code__) or {}
                info[name] = {
                    'from_cache': bool(md.get('from_disk_cache')),
                    'sig': md.get('unboxed_sig', 0),
                }
            print(json.dumps({'res': list(res), 'info': info}))
        finally:
            paal.uninstall()
            paal.shutdown()
    """)

    for phase in ('train', 'reload'):
        p = subprocess.run(
            [sys.executable, '-c', runner, str(mod_dir), str(cache_dir), phase],
            capture_output=True,
            text=True,
            check=False,
        )
        assert p.returncode == 0, f'{phase} failed:\n{p.stdout}\n{p.stderr}'
        data = json.loads(p.stdout.strip().splitlines()[-1])
        assert data['res'] == [5.5, 10, 6.5, 8.5], (phase, data)
        if phase == 'reload':
            from ..ir.ops import UNBOXED_MULTI_TUPLE
            from ..ir.ops import UNBOXED_RET_FLOAT
            from ..ir.ops import UNBOXED_RET_MULTI
            from ..ir.ops import unpack_unboxed_sig_full

            assert data['info']['ub_float']['from_cache'], data
            assert data['info']['ub_tuple']['from_cache'], data
            assert unpack_unboxed_sig_full(data['info']['ub_float']['sig']).ret_kind == UNBOXED_RET_FLOAT, data
            tup_info = unpack_unboxed_sig_full(data['info']['ub_tuple']['sig'])
            assert tup_info.ret_kind == UNBOXED_RET_MULTI and tup_info.multi_kind == UNBOXED_MULTI_TUPLE, data
            # `ub_record` is cached safely with `allow_record=False` -> must NEVER cache `UNBOXED_RET_MULTI` record!
            assert unpack_unboxed_sig_full(data['info']['ub_record']['sig']).ret_kind != UNBOXED_RET_MULTI, data


@functools.cache
def _bug84_cached(x: int) -> int:
    return x * 3 + 1


def test_raw_lock_blocking_op_exclusion_and_aliased_viter_no_deadlock() -> None:
    """
    BUG-84 regression: raw loop/block mutex slots (`ArrayBuf`, `ObjectLock`, `ArrayCache`) hold `ob_mutex` without a
    `PyCriticalSection`, so blocking `PyCriticalSection_Begin`/`PyMutex_Lock` ops must never run while held:
    - Aliased `for x in b: a[0] = acc` (`ArrayBuf('list')` + `VirtualSeqIter(list)`) and `zip(b, c)` on cross-thread
      lists must deopt cleanly instead of single-thread self-deadlocking in `ll_list_viter_next`.
    - `ArrayBuf` / `_attach_block_list_locks` exclude blocking `StoreDictItem`/`DictItem`/`SetAdd`, while allowing
      `StoreField` via non-blocking `trylock_only=True`.
    - `ObjectLock` + `CallLruCache` / `GuardUnshadowed` / `VirtualSeqIter(list)` remain fast and deadlock-free.
    """

    import array as _array  # noqa: PLC0415
    import threading as _threading  # noqa: PLC0415

    class _Obj:
        def __init__(self, x: int) -> None:
            self.x = x

        def scale(self, v: int) -> int:
            return v + self.x

    def aliased_viter_list(a: list[float], b: list[float]) -> float:
        acc = 0.0
        for x in b:
            a[0] = acc
            acc += x
        return acc

    def aliased_vzip_list(a: list[float], b: list[float], c: list[float]) -> float:
        acc = 0.0
        for x, y in zip(b, c):
            a[0] = acc
            acc += x + y
        return acc

    def blk_list_dict(xs: list[float], d: dict[int, int]) -> float:
        xs[0] = 1.0
        d[0] = 1
        xs[1] = 2.0
        return xs[0]

    def blk_list_obj(xs: list[float], o: _Obj) -> float:
        xs[0] = 1.0
        o.x = 7
        xs[1] = 2.0
        return xs[0] + o.x

    def loop_arr_dict(arr: _array.array, d: dict[int, int], n: int) -> int:
        acc = 0
        for i in range(n):
            arr[i & 1] = acc
            d[0] = i
            acc += arr[0]
        return acc

    def obj_lock_lru_and_list(o: _Obj, xs: list[int]) -> int:
        acc = 0
        for x in xs:
            acc += o.x + _bug84_cached(x & 3)
        return acc

    # Create cross-thread lists (`ob_tid != main_tid`, `GC_BITS_SHARED == 0`) that trigger the cold slow path.
    box: list[tuple[list[float], list[float], list[int]]] = []
    t = _threading.Thread(target=lambda: box.append(([1.0, 2.0, 3.0], [4.0, 5.0, 6.0], [1, 2, 3, 4])))
    t.start()
    t.join()
    xt_a, xt_z, xt_i = box[0]

    with hir_session(threshold=3, direct_entries=True):
        f_viter = _fresh(aliased_viter_list)
        drive(f_viter, [([1.0, 2.0, 3.0], [1.0, 2.0, 3.0])])
        assert "ArrayBuf 'list'" in graph_of(f_viter), graph_of(f_viter)
        assert f_viter(xt_a, xt_a) == 6.0
        assert xt_a == [3.0, 2.0, 3.0]

        f_vzip = _fresh(aliased_vzip_list)
        drive(f_vzip, [([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], [4.0, 5.0, 6.0])])
        assert "ArrayBuf 'list'" in graph_of(f_vzip), graph_of(f_vzip)
        assert f_vzip(xt_z, xt_z, xt_z) == 30.0
        assert xt_z == [18.0, 5.0, 6.0]

        f_bld = _fresh(blk_list_dict)
        drive(f_bld, [([0.0, 0.0], {0: 0})])
        assert 'ArrayBuf' not in graph_of(f_bld), graph_of(f_bld)
        assert f_bld([0.0, 0.0], {0: 0}) == 1.0

        f_lad = _fresh(loop_arr_dict)
        drive(f_lad, [(_array.array('i', [1, 2]), {0: 0}, 8)])
        assert 'lock=' not in graph_of(f_lad), graph_of(f_lad)
        assert f_lad(_array.array('i', [1, 2]), {0: 0}, 8) == loop_arr_dict(_array.array('i', [1, 2]), {0: 0}, 8)

        f_blo = _fresh(blk_list_obj)
        o_in = _Obj(1)
        drive(f_blo, [([0.0, 0.0], o_in)])
        g_blo = graph_of(f_blo)
        assert "ArrayBuf 'list'" in g_blo and 'trylock' in g_blo, g_blo
        o_dict = _Obj(1)
        _ = vars(o_dict)
        assert f_blo([0.0, 0.0], o_dict) == 8.0 and o_dict.x == 7

        f_lru = _fresh(obj_lock_lru_and_list)
        drive(f_lru, [(_Obj(5), [1, 2, 3, 4])])
        g_lru = graph_of(f_lru)
        assert 'ObjectLock' in g_lru and 'CallLruCache' in g_lru, g_lru
        o_lru = _Obj(5)
        assert f_lru(o_lru, xt_i) == obj_lock_lru_and_list(o_lru, xt_i)
        _ = vars(o_lru)
        assert f_lru(o_lru, xt_i) == obj_lock_lru_and_list(o_lru, xt_i)
