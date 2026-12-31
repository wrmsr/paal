# ruff: noqa: S101, S102
"""
Tests for non-escaping `MAKE_FUNCTION` / closure virtualization (`VirtualFunc`, `MakeFunction`, `OP_MAT_FUNC`)
and generalized `<genexpr>` fusion.
"""
import builtins
import math
import struct
import types
import typing as ta

import pytest

from ... import _rt
from ... import get_compiled_metadata
from ...targets import Target
from ...utils import dataclasses as dc
from ..profiling.reading import RecordedProfile
from ..profiling.store import ProfileStore
from ..runtime.compiling import KIND
from ..runtime.compiling import Inputs
from ..runtime.compiling import generate
from ..runtime.compiling import made_from
from ..runtime.compiling import plan_sites
from ..runtime.tiers import OPTIMIZING as _OPT_TIER
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session
from ..vault.loader import materialize_artifact
from ..vault.reloc import compile_relocatable


##


def _load_module(src: str, name: str) -> dict[str, ta.Any]:
    mod = types.ModuleType(name)
    exec(compile(src, f'<{name}>', 'exec'), mod.__dict__)
    return mod.__dict__


def test_virtual_func_eliminates_unescaped_lambdas_closures_and_genexpr_funcs() -> None:
    """
    Unescaped local lambdas, closures, and fused `<genexpr>`s emit `VirtualFunc` without allocating
    `PyFunctionObject` or closure tuples on the fast path, while escaping lambdas, defaults+closure, and cold
    deopts (framed and frameless `[FL]`) materialize exact working functions via `MakeFunction` / `OP_MAT_FUNC`.
    """

    ns = _load_module(
        """
class Obj:
    __slots__ = ('v',)
    def __init__(self, v):
        self.v = v


class Other:
    def __init__(self, v):
        self.v = v


def call_lambda(o):
    return (lambda a: a.v)(o)


def loop_lambda(items):
    s = 0
    for o in items:
        s += (lambda a: a.v)(o)
    return s


def call_closed(o):
    return (lambda: o.v)()


def loop_closed(items):
    s = 0
    for o in items:
        s += (lambda: o.v)()
    return s


def is_json_field(meta):
    return any(type(item) is Obj for item in meta)


def escape_closure(x):
    return lambda y: x + y


def escape_defaults_and_closure(x):
    return lambda y, z=10: x + y + z


def call_fl_lambda(o):
    return call_lambda(o)


def call_fl_closed(o):
    return call_closed(o)


def deopt_with_live_virtual_funcs(o, flag):
    f1 = lambda a: a.v
    f2 = lambda: o.v
    if flag:
        return f1(o) + f2()
    return (f1, f2)
""",
        'm_virtual_func',
    )

    obj_cls = ns['Obj']
    other_cls = ns['Other']
    o1 = obj_cls(7)
    o2 = obj_cls(11)
    other = other_cls(23)
    items = [obj_cls(i) for i in range(6)]
    meta_hit = (1, 'a', o1)
    meta_miss = (1, 'a', other)

    # 1. Forced-leave, observed, and Tier 1 equivalence across every case (including deopt paths).
    check(ns['call_lambda'], [(o1,), (o2,), (other,)])
    check(ns['loop_lambda'], [(items,), ([o1, other],)])
    check(ns['call_closed'], [(o1,), (o2,), (other,)])
    check(ns['loop_closed'], [(items,), ([o1, other],)])
    check(ns['is_json_field'], [(meta_hit,), (meta_miss,), ([o1],)])
    check(ns['deopt_with_live_virtual_funcs'], [(o1, True), (other, True)])

    # 2. Verify zero `MakeFunction` / closure `BuildTuple` / `SetFuncAttr` / `MaterializeLocal` on hot paths.
    with hir_session():
        drive(ns['call_lambda'], [(o1,), (o2,)])
        drive(ns['loop_lambda'], [(items,)])
        drive(ns['call_closed'], [(o1,), (o2,)])
        drive(ns['loop_closed'], [(items,)])
        drive(ns['is_json_field'], [(meta_hit,), (meta_miss,)])
        drive(ns['escape_closure'], [(3,), (5,)])
        drive(ns['escape_defaults_and_closure'], [(3,), (5,)])
        drive(ns['call_fl_lambda'], [(o1,), (o2,)])
        drive(ns['call_fl_closed'], [(o1,), (o2,)])
        drive(ns['deopt_with_live_virtual_funcs'], [(o1, True), (o2, True)])

        for fn_name in ('call_lambda', 'loop_lambda', 'call_closed', 'loop_closed', 'is_json_field'):
            g = graph_of(ns[fn_name])
            assert 'MakeFunction' not in g, f'{fn_name} still allocates MakeFunction:\n{g}'
            assert 'MAKE_FUNCTION' not in g, f'{fn_name} still has Leaf MAKE_FUNCTION:\n{g}'
            assert 'SetFuncAttr' not in g, f'{fn_name} still sets function attr:\n{g}'
            assert 'BuildTuple' not in g, f'{fn_name} still builds closure tuple:\n{g}'

        g_loop_lam = graph_of(ns['loop_lambda'])
        assert 'GuardNoFrameObject' not in g_loop_lam, g_loop_lam
        # Only `return s` boxes the unboxed int accumulator at function exit; the loop body has zero MaterializeLocal.
        assert g_loop_lam.count('MaterializeLocal') <= 1, g_loop_lam

        g_esc = graph_of(ns['escape_closure'])
        assert 'MakeFunction' in g_esc, g_esc
        assert 'SetFuncAttr' in g_esc, g_esc

        # Hot compiled results + cold deopts (framed & frameless) including `OP_MAT_FUNC` materialization.
        assert ns['call_lambda'](o1) == 7
        assert ns['call_lambda'](other) == 23
        assert ns['call_fl_lambda'](o2) == 11
        assert ns['call_fl_lambda'](other) == 23

        assert ns['call_closed'](o1) == 7
        assert ns['call_closed'](other) == 23
        assert ns['call_fl_closed'](o2) == 11
        assert ns['call_fl_closed'](other) == 23

        assert ns['loop_lambda'](items) == 15
        assert ns['loop_lambda']([o1, other]) == 30
        assert ns['loop_closed'](items) == 15
        assert ns['loop_closed']([o1, other]) == 30

        assert ns['is_json_field'](meta_hit) is True
        assert ns['is_json_field'](meta_miss) is False
        assert ns['is_json_field']([o1]) is True

        f_add = ns['escape_closure'](40)
        assert f_add(2) == 42
        f_def = ns['escape_defaults_and_closure'](40)
        assert f_def(2) == 52
        assert f_def(2, 5) == 47

        # Cold branch materializes live `VirtualFunc`s (both plain and with closure cells) via `OP_MAT_FUNC`.
        assert ns['deopt_with_live_virtual_funcs'](o1, True) == 14
        f1, f2 = ns['deopt_with_live_virtual_funcs'](other, False)
        assert f1(o2) == 11
        assert f2() == 23

    # 3. Verify Vault relocatable compile + materialize round-trip for `VirtualFunc`, `MakeFunction`, and `OP_MAT_FUNC`.
    for target_name in ('call_closed', 'escape_closure', 'deopt_with_live_virtual_funcs'):
        fn_t = ns[target_name]
        code_t = fn_t.__code__
        art = compile_relocatable(
            code_t,
            Inputs(
                tier=_OPT_TIER,
                profile=RecordedProfile(ProfileStore()),
                dicts=(fn_t.__globals__, builtins.__dict__),
                allow_instrumented=True,
            ),
            direct_entries=True,
        )
        loaded = materialize_artifact(
            art,
            code_t,
            own_globals=fn_t.__globals__,
            own_builtins=builtins.__dict__,
            direct_entries=True,
            verify_epoch=False,
        )
        assert loaded.mem.size > 0
        if target_name == 'escape_closure':
            helper_names = {getattr(s, 'name', '') for s in art.patch_slots}
            assert 'PyFunction_New' in helper_names, helper_names
        if target_name == 'call_closed':
            assert _rt.get_code_state(code_t) is not None


def test_genexpr_static_tuple_and_virtual_tuple_unrolling() -> None:
    """
    Small `BuildTuple` (1..4 elems), `VirtualTuple` (0..4 elems), and empty `()` sources unroll inside
    `<genexpr>` fusion without `Length`, `Item`, loop back-edges, or `MakeFunction`, allowing PEA to eliminate
    the source `BuildTuple` (e.g. `merged(o)`).
    """

    ns = _load_module(
        """
class Obj:
    __slots__ = ('v',)
    def __init__(self, v):
        self.v = v


def merged(o):
    return any(isinstance(i, int) for i in (o.v,)) and o.v


def sum_small_int(a, b, c):
    return sum(x + 1 for x in (a, b, c))


def sum_small_float(a, b):
    return sum(x + 0.5 for x in (a, b))


def minmax_small(a, b, c):
    return (min(x for x in (a, b, c)), max(x for x in (a, b, c)))


def tuple_set_small(a, b):
    return (tuple(x * 2 for x in (a, b)), set(x for x in (a, b)))


def empty_reducers():
    return (
        any(x for x in ()),
        all(x for x in ()),
        sum(x for x in ()),
        tuple(x for x in ()),
        list(x for x in ()),
        set(x for x in ()),
    )


def large_tuple_sum(a, b, c, d, e):
    return sum(x for x in (a, b, c, d, e))
""",
        'm_genexpr_static_tuple',
    )

    obj_cls = ns['Obj']
    o_int = obj_cls(7)
    o_str = obj_cls('nope')
    o_zero = obj_cls(0)

    check(ns['merged'], [(o_int,), (o_str,), (o_zero,)])
    check(ns['sum_small_int'], [(1, 2, 3), (10, -5, 4)])
    check(ns['sum_small_float'], [(1.0, 2.0), (0.5, 1.5)])
    check(ns['minmax_small'], [(3, 1, 2), (9, 5, 7)])
    check(ns['tuple_set_small'], [(2, 5), (4, 4)])
    check(ns['empty_reducers'], [()])
    check(ns['large_tuple_sum'], [(1, 2, 3, 4, 5)])

    with hir_session():
        drive(ns['merged'], [(o_int,), (o_str,)])
        drive(ns['sum_small_int'], [(1, 2, 3)])
        drive(ns['sum_small_float'], [(1.0, 2.0)])
        drive(ns['minmax_small'], [(3, 1, 2)])
        drive(ns['tuple_set_small'], [(2, 5)])
        drive(ns['empty_reducers'], [()])
        drive(ns['large_tuple_sum'], [(1, 2, 3, 4, 5)])

        g_merged = graph_of(ns['merged'])
        assert 'MakeFunction' not in g_merged, g_merged
        assert 'BuildTuple' not in g_merged, g_merged
        assert 'Length' not in g_merged, g_merged
        assert 'Item' not in g_merged, g_merged
        assert 'BackEdge' not in g_merged, g_merged

        g_sum = graph_of(ns['sum_small_int'])
        assert 'MakeFunction' not in g_sum, g_sum
        assert 'BackEdge' not in g_sum, g_sum

        # >4 element BuildTuple falls back to indexed tuple loop, still fused without MakeFunction.
        g_large = graph_of(ns['large_tuple_sum'])
        assert 'MakeFunction' not in g_large, g_large
        assert 'CallKnown' not in g_large, g_large

        assert ns['merged'](o_int) == 7
        assert ns['merged'](o_str) is False
        assert ns['merged'](o_zero) == 0
        assert ns['sum_small_int'](1, 2, 3) == 9
        assert ns['sum_small_float'](1.0, 2.0) == 4.0
        assert ns['minmax_small'](3, 1, 2) == (1, 3)
        assert ns['tuple_set_small'](2, 5) == ((4, 10), {2, 5})
        assert ns['empty_reducers']() == (False, True, 0, (), [], set())
        assert ns['large_tuple_sum'](1, 2, 3, 4, 5) == 15


def test_genexpr_dict_views_and_itertools_chain_keep_lazy() -> None:
    """
    Fused `<genexpr>` over `dict`/`frozendict` (direct, `.keys()`, `.values()`) and multi-stage
    `itertools.chain(...)` (including Django's `keep_lazy` wrapper `itertools.chain(args, kwargs.values())`)
    eliminates `MakeFunction`, `dict_values` views, `itertools.chain` objects, and `PyGenObject`, with an
    O(1) empty-dict fast skip and zero-allocation `VirtualDictIter` non-empty path.
    """

    ns = _load_module(
        """
import itertools


class Promise:
    pass


class SubPromise(Promise):
    pass


def inner_target(x, y=0):
    return (x, y)


def keep_lazy_wrapper(*args, **kwargs):
    if any(isinstance(arg, Promise) for arg in itertools.chain(args, kwargs.values())):
        return ('lazy', args, kwargs)
    return inner_target(*args, **kwargs)


def make_keep_lazy_closure(fn):
    def wrapper(*args, **kwargs):
        if any(isinstance(arg, Promise) for arg in itertools.chain(args, kwargs.values())):
            return ('lazy', len(args), len(kwargs))
        return fn(*args, **kwargs)
    return wrapper


def keep_lazy_ret(*args, **kwargs):
    return any(isinstance(arg, Promise) for arg in itertools.chain(args, kwargs.values()))


def dict_any_vals(d):
    return any(v > 10 for v in d.values())


def dict_all_keys(d):
    return all(len(k) > 0 for k in d.keys())


def dict_sum_vals(d):
    return sum(v for v in d.values())


def dict_sum_float_vals(d):
    return sum(v + 0.5 for v in d.values())


def dict_list_vals(d):
    return list(v * 2 for v in d.values())


def dict_set_keys(d):
    return set(k for k in d)


def frozendict_any_vals(fd):
    return any(v > 5 for v in fd.values())


def owned_temp_dict_vals(x):
    return any(v > 5 for v in {'a': x, 'b': 1}.values())


def chain_two_lists(a, b):
    return list(x + 1 for x in itertools.chain(a, b))


def chain_two_dict_views(d1, d2):
    return sum(v for v in itertools.chain(d1.values(), d2.values()))
""",
        'm_genexpr_dict_chain',
    )

    p = ns['Promise']()
    sp = ns['SubPromise']()
    closed_wrap = ns['make_keep_lazy_closure'](ns['inner_target'])

    check(ns['keep_lazy_wrapper'], [('hi',), ('hi', 2), ('a', p), ('a', sp)])
    check(ns['dict_any_vals'], [({'a': 1, 'b': 2},), ({'a': 1, 'b': 20},), ({},)])
    check(ns['dict_all_keys'], [({'a': 1, 'bb': 2},), ({'a': 1, '': 2},), ({},)])
    check(ns['dict_sum_vals'], [({'a': 3, 'b': 4},), ({},)])
    check(ns['dict_sum_float_vals'], [({'a': 1.0, 'b': 2.0},), ({},)])
    check(ns['dict_list_vals'], [({'a': 3, 'b': 4},), ({},)])
    check(ns['dict_set_keys'], [({'a': 1, 'b': 2},), ({},)])
    check(ns['frozendict_any_vals'], [(frozendict(a=1, b=2),), (frozendict(a=1, b=9),), (frozendict(),)])
    check(ns['owned_temp_dict_vals'], [(2,), (9,)])
    check(ns['chain_two_lists'], [([1, 2], [3, 4]), ([], [5]), ([], [])])
    check(ns['chain_two_dict_views'], [({'a': 1}, {'b': 2, 'c': 3}), ({}, {})])

    with hir_session():
        drive(ns['inner_target'], [('hi',), ('hi', 2)])
        drive(ns['keep_lazy_wrapper'], [('hi',), ('a', 1)])
        drive(closed_wrap, [('hi',), ('a', 1)])
        drive(ns['keep_lazy_ret'], [('hi',), ('a', 1)])
        drive(ns['dict_any_vals'], [({'a': 1, 'b': 2},), ({'a': 1, 'b': 20},)])
        drive(ns['dict_all_keys'], [({'a': 1, 'bb': 2},)])
        drive(ns['dict_sum_vals'], [({'a': 3, 'b': 4},)])
        drive(ns['dict_sum_float_vals'], [({'a': 1.0, 'b': 2.0},)])
        drive(ns['dict_list_vals'], [({'a': 3, 'b': 4},)])
        drive(ns['dict_set_keys'], [({'a': 1, 'b': 2},)])
        drive(ns['frozendict_any_vals'], [(frozendict(a=1, b=2),), (frozendict(a=1, b=9),)])
        drive(ns['owned_temp_dict_vals'], [(2,), (9,)])
        drive(ns['chain_two_lists'], [([1, 2], [3, 4])])
        drive(ns['chain_two_dict_views'], [({'a': 1}, {'b': 2, 'c': 3})])

        for fn_obj in (ns['keep_lazy_wrapper'], closed_wrap, ns['keep_lazy_ret'], ns['dict_any_vals']):
            g = graph_of(fn_obj)
            assert 'MakeFunction' not in g, f'{fn_obj.__name__}:\n{g}'
            assert 'CallC' not in g, f'{fn_obj.__name__}:\n{g}'
            assert 'CallKnown' not in g, f'{fn_obj.__name__}:\n{g}'
            assert 'VirtualDictIter' in g, f'{fn_obj.__name__}:\n{g}'
            assert 'Length dict' in g, f'{fn_obj.__name__}:\n{g}'

        # Functional checks covering empty kwargs, non-empty kwargs, Promises in args & kwargs, and deopts.
        assert ns['keep_lazy_wrapper']('hi') == ('hi', 0)
        assert ns['keep_lazy_wrapper']('hi', 2) == ('hi', 2)
        assert ns['keep_lazy_wrapper']('a', p) == ('lazy', ('a', p), {})
        assert ns['keep_lazy_wrapper']('a', y=5) == ('a', 5)
        assert ns['keep_lazy_wrapper']('a', y=p) == ('lazy', ('a',), {'y': p})
        assert ns['keep_lazy_wrapper']('a', y=sp) == ('lazy', ('a',), {'y': sp})

        assert closed_wrap('hi') == ('hi', 0)
        assert closed_wrap('a', y=5) == ('a', 5)
        assert closed_wrap('a', y=p) == ('lazy', 1, 1)

        assert ns['keep_lazy_ret']('a', 1) is False
        assert ns['keep_lazy_ret']('a', p) is True
        assert ns['keep_lazy_ret']('a', k=1) is False
        assert ns['keep_lazy_ret']('a', k=p) is True

        assert ns['dict_any_vals']({}) is False
        assert ns['dict_any_vals']({'a': 1, 'b': 2}) is False
        assert ns['dict_any_vals']({'a': 1, 'b': 20}) is True
        assert ns['dict_all_keys']({}) is True
        assert ns['dict_all_keys']({'a': 1, '': 2}) is False
        assert ns['dict_sum_vals']({}) == 0
        assert ns['dict_sum_vals']({'a': 3, 'b': 4}) == 7
        # `sum(float_expr for ... in empty)` MUST return `int(0)`, not `0.0`!
        sf_empty = ns['dict_sum_float_vals']({})
        assert sf_empty == 0 and type(sf_empty) is int
        assert ns['dict_sum_float_vals']({'a': 1.0, 'b': 2.0}) == 4.0
        assert ns['dict_list_vals']({'a': 3, 'b': 4}) == [6, 8]
        assert ns['dict_set_keys']({'a': 1, 'b': 2}) == {'a', 'b'}
        assert ns['frozendict_any_vals'](frozendict()) is False
        assert ns['frozendict_any_vals'](frozendict(a=9)) is True
        assert ns['owned_temp_dict_vals'](2) is False
        assert ns['owned_temp_dict_vals'](9) is True
        assert ns['chain_two_lists']([1, 2], [3, 4]) == [2, 3, 4, 5]
        assert ns['chain_two_dict_views']({'a': 1}, {'b': 2, 'c': 3}) == 6

        # Global rebinding of `Promise` must invalidate and deopt cleanly.
        orig_promise = ns['Promise']
        try:
            class OtherPromise:
                pass

            ns['Promise'] = OtherPromise
            op_inst = OtherPromise()
            assert ns['keep_lazy_wrapper']('a', op_inst) == ('lazy', ('a', op_inst), {})
            assert ns['keep_lazy_wrapper']('a', p) == ('a', p)
        finally:
            ns['Promise'] = orig_promise

        # Cross-arch (arm64 + amd64) assembly verification for `ForIter(viter=VirtualDictIter)`.
        for fn_x in (ns['keep_lazy_wrapper'], ns['dict_any_vals']):
            md = get_compiled_metadata(fn_x)
            assert md is not None and md.get('kind') == KIND
            made = made_from(md)
            made = dc.replace(made, site_plans=plan_sites(fn_x.__code__, made.profile))
            for arch in ('arm64', 'amd64'):
                gen = generate(fn_x.__code__, made, target=Target(arch, 'linux'))
                assert len(gen.machine) > 0, (fn_x.__name__, arch)

    # Vault relocatable compile + materialize round-trip for `dict_any_vals` and `keep_lazy_wrapper`.
    for fn_v in (ns['dict_any_vals'], ns['keep_lazy_wrapper']):
        art = compile_relocatable(
            fn_v.__code__,
            Inputs(
                tier=_OPT_TIER,
                profile=RecordedProfile(ProfileStore()),
                dicts=(fn_v.__globals__, builtins.__dict__),
                allow_instrumented=True,
            ),
            direct_entries=True,
        )
        loaded = materialize_artifact(
            art,
            fn_v.__code__,
            own_globals=fn_v.__globals__,
            own_builtins=builtins.__dict__,
            direct_entries=True,
            verify_epoch=False,
        )
        assert loaded.mem.size > 0


def test_genexpr_next_1arg_and_2arg_default() -> None:
    """
    Fused 1-arg `next(<genexpr>)` and 2-arg `next(<genexpr>, default)` (e.g. FastAPI `request_params_to_args`)
    eliminate `MakeFunction`, closure `BuildTuple`, `PyGenObject`, and `CallBuiltin next2` while preserving
    exact Python evaluation order (`iter(src)` before `default`, `default` before advancing generator,
    side-effecting defaults falling back cleanly, `StopIteration` / `IndexError` / `TypeError` parity).
    """

    ns = _load_module(
        """
import itertools


def find_alias(aliases, received_params):
    return next((pair for pair in aliases if pair[1] in received_params), aliases[0])


def next_gt3(xs):
    return next(x for x in xs if x > 3)


def next_unfiltered(xs):
    return next(x for x in xs)


def next_range_default(n, thresh):
    return next((x * 2 for x in range(n) if x > thresh), -1)


def next_dict_val_default(d, thresh):
    return next((v for v in d.values() if v > thresh), None)


def next_chain_default(a, b, target):
    return next((x for x in itertools.chain(a, b) if x == target), 'missing')


def next_order_iter_before_default(src, denom):
    return next((x for x in src if x > 0), 1 // denom)


def next_default_oob_before_match(aliases):
    return next((x for x in aliases if x == 1), aliases[99])


def next_impure_default(xs, log):
    return next((x for x in xs if x > 0), log.append('ran'))
""",
        'm_genexpr_next',
    )

    aliases = [('a', 'x'), ('b', 'y'), ('c', 'z')]
    check(ns['find_alias'], [(aliases, {'y'}), (aliases, {'nope'}), (aliases, {'x'})])
    check(ns['next_gt3'], [([1, 2, 5, 6],), ([4],)])
    check(ns['next_unfiltered'], [([10, 20],), (['k'],)])
    check(ns['next_range_default'], [(10, 3), (3, 10), (0, 0)])
    check(ns['next_dict_val_default'], [({'a': 1, 'b': 8}, 5), ({'a': 1, 'b': 2}, 5), ({}, 5)])
    check(ns['next_chain_default'], [([1, 2], [3, 4], 3), ([1, 2], [3, 4], 9)])

    with hir_session():
        drive(ns['find_alias'], [(aliases, {'y'}), (aliases, {'nope'})])
        drive(ns['next_gt3'], [([1, 2, 5, 6],)])
        drive(ns['next_unfiltered'], [([10, 20],)])
        drive(ns['next_range_default'], [(10, 3), (3, 10)])
        drive(ns['next_dict_val_default'], [({'a': 1, 'b': 8}, 5), ({'a': 1, 'b': 2}, 5)])
        drive(ns['next_chain_default'], [([1, 2], [3, 4], 3), ([1, 2], [3, 4], 9)])
        drive(ns['next_order_iter_before_default'], [([1, 2], 1)])
        drive(ns['next_default_oob_before_match'], [([1, 2],)])
        drive(ns['next_impure_default'], [([1, 2], [])])

        for fn_name in ('find_alias', 'next_gt3', 'next_unfiltered', 'next_range_default', 'next_dict_val_default'):
            g = graph_of(ns[fn_name])
            assert 'MakeFunction' not in g, f'{fn_name}:\n{g}'
            assert 'SetFuncAttr' not in g, f'{fn_name}:\n{g}'
            assert 'CallKnown' not in g, f'{fn_name}:\n{g}'
            assert 'CallBuiltin' not in g, f'{fn_name}:\n{g}'

        # Hot compiled results + edge/error parity.
        assert ns['find_alias'](aliases, {'y'}) == ('b', 'y')
        assert ns['find_alias'](aliases, {'z'}) == ('c', 'z')
        assert ns['find_alias'](aliases, {'nope'}) == ('a', 'x')
        with pytest.raises(IndexError):
            ns['find_alias']([], {'y'})

        # Custom `__contains__` deopts cleanly.
        class _AlwaysMatch:
            def __contains__(self, item: object) -> bool:
                return item == 'z'

        assert ns['find_alias'](aliases, _AlwaysMatch()) == ('c', 'z')

        assert ns['next_gt3']([1, 2, 5, 6]) == 5
        with pytest.raises(StopIteration):
            ns['next_gt3']([1, 2, 3])
        assert ns['next_unfiltered']([10, 20]) == 10
        with pytest.raises(StopIteration):
            ns['next_unfiltered']([])

        assert ns['next_range_default'](10, 3) == 8
        assert ns['next_range_default'](3, 10) == -1
        assert ns['next_dict_val_default']({'a': 1, 'b': 8}, 5) == 8
        assert ns['next_dict_val_default']({'a': 1, 'b': 2}, 5) is None
        assert ns['next_dict_val_default']({}, 5) is None
        assert ns['next_chain_default']([1, 2], [3, 4], 3) == 3
        assert ns['next_chain_default']([1, 2], [3, 4], 9) == 'missing'

        # Exact Python evaluation order: `iter(123)` raises TypeError BEFORE `1 // 0`!
        with pytest.raises(TypeError):
            ns['next_order_iter_before_default'](123, 0)
        # Valid iterable + `1 // 0` raises ZeroDivisionError even though match exists!
        with pytest.raises(ZeroDivisionError):
            ns['next_order_iter_before_default']([1, 2], 0)
        # Default `aliases[99]` raises IndexError BEFORE `next` consumes match `1`!
        with pytest.raises(IndexError):
            ns['next_default_oob_before_match']([1])

        # Side-effecting default falls back and ALWAYS executes even when match is found.
        log: list[str] = []
        assert ns['next_impure_default']([1, 2], log) == 1
        assert log == ['ran']
        assert ns['next_impure_default']([-1, -2], log) is None
        assert log == ['ran', 'ran']

        # Cross-arch assembly check for `find_alias` and `next_dict_val_default`.
        for fn_x in (ns['find_alias'], ns['next_dict_val_default']):
            md = get_compiled_metadata(fn_x)
            assert md is not None and md.get('kind') == KIND
            made = made_from(md)
            made = dc.replace(made, site_plans=plan_sites(fn_x.__code__, made.profile))
            for arch in ('arm64', 'amd64'):
                gen = generate(fn_x.__code__, made, target=Target(arch, 'linux'))
                assert len(gen.machine) > 0, (fn_x.__name__, arch)

    # Vault relocatable compile + materialize round-trip for `find_alias`.
    art_n = compile_relocatable(
        ns['find_alias'].__code__,
        Inputs(
            tier=_OPT_TIER,
            profile=RecordedProfile(ProfileStore()),
            dicts=(ns['find_alias'].__globals__, builtins.__dict__),
            allow_instrumented=True,
        ),
        direct_entries=True,
    )
    loaded_n = materialize_artifact(
        art_n,
        ns['find_alias'].__code__,
        own_globals=ns['find_alias'].__globals__,
        own_builtins=builtins.__dict__,
        direct_entries=True,
        verify_epoch=False,
    )
    assert loaded_n.mem.size > 0


def test_virtual_func_builtins_capture_and_swap() -> None:
    """
    `VirtualFunc` materialization and spliced local functions must capture `globals['__builtins__']` at
    `MAKE_FUNCTION` time (never observing a later swap inside a spliced callback) and must invalidate if
    `globals['__builtins__']` is swapped between calls. Pure spliced getters between `MAKE_FUNCTION` and use
    still keep `VirtualFunc` virtual.
    """

    ns: dict[str, ta.Any] = {'__name__': 'm_vfunc_builtins', '__builtins__': vars(builtins)}
    exec(
        compile(
            """
def direct(fn):
    return (lambda v: len(v))(fn())

def closure(fn):
    return ((lambda: len(())), fn())[0]()

def with_cb(fn):
    return (lambda v: len(v)), fn()

def aliased():
    x = y = lambda: 1
    return (x is y, x.__code__ is y.__code__)

def cell_access(x):
    f = lambda: x
    x += 1
    return f()

class Holder:
    def __init__(self, items):
        self._items = items

    @property
    def items(self):
        return self._items

def pure_prop_genexpr(h):
    return any(x > 0 for x in h.items)
""",
            '<m_vfunc_builtins>',
            'exec',
        ),
        ns,
    )

    class Functor:
        active = False

        def __call__(self):
            if self.active:
                ns['__builtins__'] = dict(vars(builtins), len=lambda x: 213)
            return (1, 2, 3)

    cb = Functor()

    def run_case(fn):
        cb.active = True
        ns['__builtins__'] = vars(builtins)
        try:
            args = {'cell_access': (1,), 'aliased': ()}.get(fn.__name__, (cb,))
            out = fn(*args)
            if fn.__name__ == 'with_cb':
                out = out[0](out[1])
            return out
        finally:
            cb.active = False
            ns['__builtins__'] = vars(builtins)

    fns = [ns[n] for n in ('direct', 'closure', 'with_cb', 'aliased', 'cell_access')]
    wants = [run_case(fn) for fn in fns]
    assert wants == [3, 0, 3, (True, True), 2]

    with hir_session():
        for fn, expected in zip(fns, wants, strict=True):
            typical = {'cell_access': (1,), 'aliased': ()}.get(fn.__name__, (cb,))
            drive(fn, [typical])
            assert run_case(fn) == expected, fn.__name__

        # Pure spliced property between MAKE_FUNCTION and <genexpr> keeps VirtualFunc (no MakeFunction!).
        h = ns['Holder']([-1, 0, 3])
        drive(ns['pure_prop_genexpr'], [(h,)])
        assert ns['pure_prop_genexpr'](h) is True
        g_prop = graph_of(ns['pure_prop_genexpr'])
        assert 'MakeFunction' not in g_prop, g_prop

    # Swapping globals['__builtins__'] between calls must invalidate a spliced local lambda's builtin lookup.
    ns2: dict[str, ta.Any] = {'__name__': 'm_vfunc_swap', '__builtins__': dict(vars(builtins), tag=1)}
    exec(compile('def outer():\n    return (lambda: tag)()\n', '<m_vfunc_swap>', 'exec'), ns2)
    outer = ns2['outer']
    with hir_session():
        drive(outer, [()])
        assert outer() == 1
        ns2['__builtins__'] = dict(vars(builtins), tag=2)
        assert outer() == 2


def test_float_sum_compensated_bit_exact_and_vault() -> None:
    """
    Fused float `sum(<genexpr>)` uses CPython 3.15's Neumaier compensated summation (`cs_add` / `cs_to_double`),
    staying fused with zero deopts while matching CPython bit-for-bit across cancellation, overflow (`1e308`),
    signed zero (`-0.0`), `inf`/`nan`, empty iterables (`int(0)`), filters, mixed `int`/`float`, Vault relocation,
    and cross-arch `amd64`/`arm64` codegen.
    """

    def _f64_bits(x: float) -> int:
        return struct.unpack('<Q', struct.pack('<d', x))[0]

    def _bit_same(a: object, b: object) -> bool:
        if type(a) is not type(b):
            return False
        if isinstance(a, float) and isinstance(b, float):
            if math.isnan(a) and math.isnan(b):
                return True
            return _f64_bits(a) == _f64_bits(b)
        return a == b

    ns = _load_module(
        """
import itertools

def sum_dict_vals(d):
    return sum(v * 1.0 for v in d.values())

def sum_list_filt(xs):
    return sum(x for x in xs if x != 0.0)

def sum_tuple3(a, b, c):
    return sum(x * 1.0 for x in (a, b, c))

def sum_chain(xs, d):
    return sum(v for v in itertools.chain(xs, d.values()))

def sum_mixed(xs, flag):
    return sum((x * 1.0 if flag else x) for x in xs)
""",
        'm_float_sum_comp',
    )

    sum_dict = ns['sum_dict_vals']
    sum_filt = ns['sum_list_filt']
    sum_tup3 = ns['sum_tuple3']
    sum_chain = ns['sum_chain']
    sum_mixed = ns['sum_mixed']

    edge_lists: list[list[float]] = [
        [],
        [1e16, 1.0, -1e16],
        [1e16, 1.0, -1e16, 1e-16],
        [1e100, 1.0, -1e100, 1e-100],
        [1e308, 1e308, -1e308],
        [1e308, 1e308, -1e308, -1e308],
        [1e308, 1e308, float('-inf')],
        [-0.0],
        [-0.0, -0.0],
        [0.0, -0.0],
        [1.0, float('inf'), -1.0],
        [float('inf'), float('-inf')],
        [1.0, float('nan'), 2.0],
    ]

    check(
        sum_dict,
        [({'a': 1.0, 'b': 2.0, 'c': 3.0},)],
        [
            ({'a': 1e16, 'b': 1.0, 'c': -1e16},),
            ({'a': 1e308, 'b': 1e308, 'c': -1e308},),
            ({},),
        ],
    )
    check(sum_tup3, [(1.0, 2.0, 3.0)], [(1e16, 1.0, -1e16), (-0.0, -0.0, -0.0)])

    with hir_session():
        drive(sum_dict, [({'a': 1.0, 'b': 2.0, 'c': 3.0},)])
        drive(sum_filt, [([1.0, 0.0, 2.0],)])
        drive(sum_tup3, [(1.0, 2.0, 3.0)])
        drive(sum_chain, [([1.0, 2.0], {'a': 3.0})])
        drive(sum_mixed, [([1, 2, 3], True), ([1, 2, 3], False)])

        g_dict = graph_of(sum_dict)
        assert 'VirtualDictIter' in g_dict and 'FloatAbs' in g_dict and 'MakeFunction' not in g_dict, g_dict

        # Cancellation with zero new deopts!
        d_cancel = {'a': 1e16, 'b': 1.0, 'c': -1e16}
        deopts_before = _rt.get_code_state(sum_dict.__code__)['deopts']
        for _ in range(5):
            assert _bit_same(sum_dict(d_cancel), 1.0)
        assert _rt.get_code_state(sum_dict.__code__)['deopts'] == deopts_before

        # Bit-exact parity across all IEEE-754 edge cases.
        for xs in edge_lists:
            d = {f'k{i}': v for i, v in enumerate(xs)}
            want_d = sum(v * 1.0 for v in d.values())
            got_d = sum_dict(d)
            assert _bit_same(got_d, want_d), (xs, want_d, got_d)

            want_f = sum(x for x in xs if x != 0.0)
            got_f = sum_filt(xs)
            assert _bit_same(got_f, want_f), (xs, want_f, got_f)

            want_c = sum(v for v in [*xs, *xs])
            got_c = sum_chain(xs, d)
            assert _bit_same(got_c, want_c), (xs, want_c, got_c)

        assert _bit_same(sum_tup3(1e16, 1.0, -1e16), 1.0)
        assert _bit_same(sum_tup3(-0.0, -0.0, -0.0), 0.0)
        assert _bit_same(sum_mixed([2**53, 1, 1], False), 2**53 + 2)
        assert _bit_same(sum_mixed([2**53, 1.0, 1.0], True), float(2**53) + 2.0)

        # Vault round-trip + cross-arch amd64/arm64 codegen (verifies ConstFloat(inf) relocation too!).
        md = get_compiled_metadata(sum_dict)
        assert md is not None and md.get('tier') == 'optimizing'
        prof = md.get('profile')
        assert isinstance(prof, ProfileStore)
        made = Inputs(
            tier=_OPT_TIER,
            profile=RecordedProfile(prof),
            dicts=(sum_dict.__globals__, builtins.__dict__),
            site_plans=plan_sites(sum_dict.__code__, RecordedProfile(prof)),
        )
        art = compile_relocatable(sum_dict.__code__, made, direct_entries=True)
        assert art is not None
        loaded = materialize_artifact(
            art,
            sum_dict.__code__,
            own_globals=sum_dict.__globals__,
            own_builtins=builtins.__dict__,
            direct_entries=True,
            verify_epoch=False,
        )
        assert loaded.mem.size > 0
        for arch in ('amd64', 'arm64'):
            gen = generate(sum_dict.__code__, made, target=Target(arch, 'linux'))
            assert len(gen.machine) > 0, arch


def test_genexpr_pure_callee_splicing_and_zip_stage() -> None:
    """
    1. Pure helpers called inside a fused `<genexpr>` (`resumed=None`) splice inline directly (e.g.
       `[sum(entry(i, j) * v[j] for j in range(n)) for i in range(n)]` from power iteration), while
       mutating / side-effecting helpers are refused so rollback to `call0_state` remains 100% pure.
    2. `zip(s0, s1[, ...])` (`2 <= k <= 4`, non-kw) fuses as a single indexed `<genexpr>` stage over
       `list`, `tuple`, `range(...)`, `range` variables, and empty sequences, yielding a `VirtualTuple`
       that unpacks with zero tuple allocation across `sum`, `any`, `all`, `min`, `max`, `list`, `tuple`,
       `set`, and `next` (1-arg and 2-arg), while preserving `strict=True` and non-iterable errors.
    """

    ns = _load_module(
        """
def entry(i, j):
    return 1.0 / (i + j + 1)

def times(v):
    n = len(v)
    return [sum(entry(i, j) * v[j] for j in range(n)) for i in range(n)]

def helper_add(x, y):
    return x * 2 + y

def sum_with_kw(xs):
    return sum(helper_add(x, y=3) for x in xs)

def sum_with_mut(xs, log):
    def bad(x):
        log.append(x)
        return x
    return sum(bad(x) for x in xs)

def filter_with_mut(xs, log):
    def bad_pred(x):
        log.append(x)
        return x > 0
    return sum(x for x in xs if bad_pred(x))

def dot_zip(a, b):
    return sum(x * y for x, y in zip(a, b))

def zip_float_dot(a, b):
    return sum(x * y for x, y in zip(a, b))

def zip_any_eq(a, b):
    return any(x == y for x, y in zip(a, b))

def zip_all_lt(a, b):
    return all(x < y for x, y in zip(a, b))

def zip_minmax(a, b):
    return (min(x + y for x, y in zip(a, b)), max(x + y for x, y in zip(a, b)))

def zip_list_gen(a, b):
    return list(x + y for x, y in zip(a, b))

def zip_tuple_gen(a, b):
    return tuple((x, y) for x, y in zip(a, b))

def zip_set_gen(a, b):
    return set(x + y for x, y in zip(a, b))

def zip_next_default(a, b):
    return next((x for x, y in zip(a, b) if y > 0), -1)

def zip_next_pair(a, b):
    return next((p for p in zip(a, b)), None)

def zip_diamond(a, b):
    return sum((x if x > y else y) for x, y in zip(a, b))

def zip_3_ranges(a, n):
    return sum(x * i + k for x, i, k in zip(a, range(1, n, 2), range(n, 0, -2)))

def zip_range_obj(a, r):
    return sum(x * i for x, i in zip(a, r))

def zip_strict_mismatch(a, b):
    return sum(x + y for x, y in zip(a, b, strict=True))

def zip_empty_check(a):
    return sum(x + y for x, y in zip((), a))

def zip_helper_splice(a, b):
    return sum(helper_add(x, y) for x, y in zip(a, b))
""",
        'm_genexpr_pure_zip',
    )

    entry_fn = ns['entry']
    times_fn = ns['times']
    helper_add = ns['helper_add']
    sum_with_kw = ns['sum_with_kw']
    sum_with_mut = ns['sum_with_mut']
    filter_with_mut = ns['filter_with_mut']
    dot_zip = ns['dot_zip']
    zip_float_dot = ns['zip_float_dot']
    zip_any_eq = ns['zip_any_eq']
    zip_all_lt = ns['zip_all_lt']
    zip_minmax = ns['zip_minmax']
    zip_list_gen = ns['zip_list_gen']
    zip_tuple_gen = ns['zip_tuple_gen']
    zip_set_gen = ns['zip_set_gen']
    zip_next_default = ns['zip_next_default']
    zip_next_pair = ns['zip_next_pair']
    zip_diamond = ns['zip_diamond']
    zip_3_ranges = ns['zip_3_ranges']
    zip_range_obj = ns['zip_range_obj']
    zip_strict_mismatch = ns['zip_strict_mismatch']
    zip_empty_check = ns['zip_empty_check']
    zip_helper_splice = ns['zip_helper_splice']

    with hir_session():
        v = [1.0, 2.0, 3.0, 4.0]
        drive(entry_fn, [(0, 0), (1, 2)])
        drive(times_fn, [(v,), ([1.0, 0.5],)])
        gt = graph_of(times_fn)
        assert 'MakeFunction' not in gt and 'Call ' not in gt and 'FloatBinary' in gt, gt
        assert times_fn(v) == [sum(entry_fn(i, j) * v[j] for j in range(len(v))) for i in range(len(v))]

        drive(helper_add, [(1, 2), (3, 4)])
        drive(sum_with_kw, [([1, 2, 3],), ([4, 5],)])
        gkw = graph_of(sum_with_kw)
        assert 'MakeFunction' not in gkw and 'Call ' not in gkw, gkw
        assert sum_with_kw([1, 2, 3]) == sum(x * 2 + 3 for x in [1, 2, 3])

        # Mutating helpers inside genexpr body / filter MUST NOT double-execute on exception/deopt.
        drive(sum_with_mut, [([1, 2], []), ([3, 4], [])])
        log_m: list[object] = []
        with pytest.raises(TypeError):
            sum_with_mut([1, 2, 'boom'], log_m)
        assert log_m == [1, 2, 'boom']

        drive(filter_with_mut, [([1, -2, 3], []), ([0, 4], [])])
        log_f: list[object] = []
        with pytest.raises(TypeError):
            filter_with_mut([1, -2, 'boom'], log_f)
        assert log_f == [1, -2, 'boom']

        # zip stages across all reducers + mixed sequence/range/empty sources + helper splicing
        a = [1, 2, 3, 4]
        b = [10, 20, 30]
        drive(dot_zip, [(a, b), ([5, 6], [7, 8])])
        gd = graph_of(dot_zip)
        assert 'MakeFunction' not in gd and 'Call ' not in gd and 'BuildTuple' not in gd, gd
        assert dot_zip(a, b) == 140
        assert dot_zip([], b) == 0

        drive(zip_float_dot, [([1.5, 2.5], [2.0, 4.0]), ([1.0], [3.0])])
        gfd = graph_of(zip_float_dot)
        assert 'MakeFunction' not in gfd and 'FloatBinary mul' in gfd, gfd
        assert zip_float_dot([1.5, 2.5], [2.0, 4.0]) == 13.0

        drive(zip_any_eq, [(a, b), ([1, 2], [9, 2])])
        assert 'MakeFunction' not in graph_of(zip_any_eq)
        assert zip_any_eq([1, 2], [9, 2]) is True and zip_any_eq([1, 2], [9, 8]) is False

        drive(zip_all_lt, [(a, b), ([10, 2], [9, 8])])
        assert 'MakeFunction' not in graph_of(zip_all_lt)
        assert zip_all_lt([1, 2], [2, 3]) is True and zip_all_lt([1, 5], [2, 3]) is False

        drive(zip_minmax, [(a, b), ([5, 6], [1, 2])])
        assert 'MakeFunction' not in graph_of(zip_minmax)
        assert zip_minmax(a, b) == (11, 33)

        drive(zip_list_gen, [(a, b), ([1, 2], [3, 4])])
        assert 'MakeFunction' not in graph_of(zip_list_gen)
        assert zip_list_gen(a, b) == [11, 22, 33]

        drive(zip_tuple_gen, [(a, b), ([1, 2], [3, 4])])
        assert 'MakeFunction' not in graph_of(zip_tuple_gen)
        assert zip_tuple_gen(a, b) == ((1, 10), (2, 20), (3, 30))

        drive(zip_set_gen, [(a, b), ([1, 2], [3, 4])])
        assert 'MakeFunction' not in graph_of(zip_set_gen)
        assert zip_set_gen(a, b) == {11, 22, 33}

        drive(zip_next_default, [(a, [-1, 0, 5, 2]), ([1, 2], [-1, -2])])
        assert 'MakeFunction' not in graph_of(zip_next_default)
        assert zip_next_default(a, [-1, 0, 5, 2]) == 3
        assert zip_next_default([1, 2], [-1, -2]) == -1

        drive(zip_next_pair, [(a, b), ([], [])])
        assert 'MakeFunction' not in graph_of(zip_next_pair)
        assert zip_next_pair(a, b) == (1, 10)
        assert zip_next_pair([], b) is None

        drive(zip_diamond, [(a, [5, 1, 9, 2]), ([1, 2], [3, 0])])
        assert 'MakeFunction' not in graph_of(zip_diamond)
        assert zip_diamond([1, 2, 3, 4], [5, 1, 9, 2]) == 5 + 2 + 9 + 4

        drive(zip_3_ranges, [(a, 10), ([1, 2], 4)])
        assert 'MakeFunction' not in graph_of(zip_3_ranges)
        assert zip_3_ranges(a, 10) == sum(x * i + k for x, i, k in zip(a, range(1, 10, 2), range(10, 0, -2)))
        assert zip_3_ranges(a, 0) == 0

        drive(zip_range_obj, [(a, range(2, 20, 3)), ([1, 2], range(5))])
        assert 'MakeFunction' not in graph_of(zip_range_obj)
        assert zip_range_obj(a, range(2, 20, 3)) == sum(x * i for x, i in zip(a, range(2, 20, 3)))
        assert zip_range_obj(a, range(10, 0, -2)) == sum(x * i for x, i in zip(a, range(10, 0, -2)))

        drive(zip_helper_splice, [(a, b), ([2, 3], [4, 5])])
        ghs = graph_of(zip_helper_splice)
        assert 'MakeFunction' not in ghs and 'Call ' not in ghs, ghs
        assert zip_helper_splice(a, b) == sum(x * 2 + y for x, y in zip(a, b))

        # Vault round-trip + cross-arch amd64/arm64 on both pure-spliced times_fn and dot_zip
        for fn_v in (times_fn, dot_zip):
            md = get_compiled_metadata(fn_v)
            assert md is not None and md.get('tier') == 'optimizing'
            prof = md.get('profile')
            assert isinstance(prof, ProfileStore)
            made = Inputs(
                tier=_OPT_TIER,
                profile=RecordedProfile(prof),
                dicts=(fn_v.__globals__, builtins.__dict__),
                site_plans=plan_sites(fn_v.__code__, RecordedProfile(prof)),
            )
            art = compile_relocatable(fn_v.__code__, made, direct_entries=True)
            assert art is not None
            loaded = materialize_artifact(
                art,
                fn_v.__code__,
                own_globals=fn_v.__globals__,
                own_builtins=builtins.__dict__,
                direct_entries=True,
                verify_epoch=False,
            )
            assert loaded.mem.size > 0
            for arch in ('amd64', 'arm64'):
                gen = generate(fn_v.__code__, made, target=Target(arch, 'linux'))
                assert len(gen.machine) > 0, arch

    check(
        dot_zip,
        [([1, 2, 3], [4, 5, 6]), ([1, 2], [3, 4, 5])],
        [
            ([], []),
            ([1], []),
            ((1, 2), (3, 4)),
            ([1, 2], [3, 'bad']),
            ([1, 2], 123),
        ],
    )
    check(
        zip_strict_mismatch,
        [([1, 2], [3, 4]), ([5], [6])],
        [([1, 2], [3]), ([], [1])],
    )
    check(
        zip_empty_check,
        [([1, 2],), ((),)],
        [(123,)],  # non-iterable must still raise TypeError!
    )
    check(
        zip_next_default,
        [([1, 2, 3], [-1, 5, 0]), ([1], [-1])],
        [([], []), ([1, 2], [1]), ([1, 2], [-1, -2])],
    )
    check(
        zip_3_ranges,
        [([1, 2, 3, 4], 10), ([1, 2], 4)],
        [([1, 2, 3], 0), ([1, 2, 3], 1), ([1, 2, 3], 2), ([], 10)],
    )
