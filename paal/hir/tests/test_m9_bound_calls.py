# ruff: noqa: S101, S102
"""
Tests for M9:
- Pure memoryview len() in ll_fast_len (normal, 0-D scalar, released ValueError),
- CALL_FOUND bound-method unwrap (PyMethod_Type) and trailing positional defaults direct entry,
- Direct entries for functions with kwonlyargcount > 0 (safe against dynamic positional CALL TypeError),
- CallBound compile-time binding for un-spliced CALL_KW, CALL with defaults/kwonly, and heap constructors
  (normal, __init__ raising, __init__ returning non-None, kwdefaults mutation, inside spliced bodies, deep recursion),
- CallEx(virtual=True) zero-alloc *args/**kwargs forwarding (`rt_call_vec`) and CallEx(virtual=False)
  (`rt_call_ex`) across functions, bound methods, C callables, classes, non-tuple iterables, and exceptions.
"""
import types
import typing as ta
import weakref

from ... import api
from .. import testing
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


def _load_module(src: str, name: str) -> dict[str, ta.Any]:
    mod = types.ModuleType(name)
    exec(compile(src, f'<{name}>', 'exec'), mod.__dict__)
    return mod.__dict__


def _ns() -> dict[str, ta.Any]:
    src = """
def mv_len_body(mv):
    return len(mv) > 0


def call_mv_len(mv):
    return mv_len_body(mv)


# Intentionally large (> _MAX_INLINE_INSTRS_WRAPPER) so calls exercise CallBound / CALL_BOUND direct entry.
def big_kw_fn(a, b=10, *, c=100, d=1000):
    s = a
    s = s + b
    s = s + c
    s = s + d
    s = s + (a * 2)
    s = s + (b * 3)
    s = s + (c * 4)
    s = s + (d * 5)
    s = s + 1
    s = s + 2
    s = s + 3
    s = s + 4
    s = s + 5
    s = s + 6
    s = s + 7
    s = s + 8
    s = s + 9
    s = s + 10
    s = s + 11
    s = s + 12
    s = s + 13
    s = s + 14
    s = s + 15
    s = s + 16
    s = s + 17
    s = s + 18
    s = s + 19
    s = s + 20
    s = s + 21
    s = s + 22
    s = s + 23
    s = s + 24
    s = s + 25
    s = s + 26
    s = s + 27
    s = s + 28
    s = s + 29
    s = s + 30
    return s


def call_big_kw(x, y):
    return big_kw_fn(x, d=y, c=20)


def call_big_defaults(x):
    return big_kw_fn(x)


def big_kw_only(x, *, k):
    s = x + k
    s = s + 1
    s = s + 2
    s = s + 3
    s = s + 4
    s = s + 5
    s = s + 6
    s = s + 7
    s = s + 8
    s = s + 9
    s = s + 10
    s = s + 11
    s = s + 12
    s = s + 13
    s = s + 14
    s = s + 15
    s = s + 16
    s = s + 17
    s = s + 18
    return s


def dynamic_call_one(fn, x):
    return fn(x)


def dynamic_call_two(fn, x, y):
    return fn(x, y)


class Adder:
    def __init__(self, base):
        self.base = base

    def add(self, x, y=5):
        return self.base + x + y


def big_ctor_init_helper(x):
    if x < 0:
        raise ValueError(f'neg:{x}')
    return x * 2


class BigBox:
    def __init__(self, a, b=2, *, tag='ok', bad_ret=False):
        self.a = a
        self.b = b
        self.tag = tag
        s = a + b
        s = s + 1
        s = s + 2
        s = s + 3
        s = s + 4
        s = s + 5
        s = s + 6
        s = s + 7
        s = s + 8
        s = s + 9
        s = s + 10
        s = s + 11
        s = s + 12
        s = s + 13
        s = s + 14
        s = s + 15
        s = s + 16
        self.total = s + big_ctor_init_helper(a)
        if bad_ret:
            return 123  # type: ignore[misc]

    def __eq__(self, other):
        return (
            type(other) is BigBox and
            (self.a, self.b, self.tag, self.total) == (other.a, other.b, other.tag, other.total)
        )

    def __repr__(self):
        return f'BigBox({self.a!r}, {self.b!r}, {self.tag!r}, {self.total!r})'


def make_big_box(a, tag='t', bad_ret=False):
    return BigBox(a, tag=tag, bad_ret=bad_ret)


def wrap_make_big_box(a, tag='t'):
    return BigBox(a, tag=tag)


def call_spliced_big_box(a, tag='t'):
    return wrap_make_big_box(a, tag=tag)


def recurse_kw(n, *, acc=0):
    if n <= 0:
        return acc
    s = acc + 1
    s = s + 0
    s = s + 0
    s = s + 0
    s = s + 0
    s = s + 0
    s = s + 0
    s = s + 0
    s = s + 0
    s = s + 0
    s = s + 0
    s = s + 0
    s = s + 0
    s = s + 0
    s = s + 0
    s = s + 0
    s = s + 0
    s = s + 0
    return recurse_kw(n - 1, acc=s)


def dyn_forward_body(fn, *args, **kwargs):
    if fn is None:
        return None
    return fn(*args, **kwargs)


def call_dyn_forward(fn, x, y):
    return dyn_forward_body(fn, x, y)


def call_ex_plain(fn, args, kw):
    return fn(*args, **kw)


def add2(x, y=10):
    return x + y
"""
    return _load_module(src, 'paal_hir_m9_bound_calls')


def test_m9_shapes_direct_entries_and_zero_deopts() -> None:
    ns = _ns()
    with hir_session(direct_entries=True):
        # 1. memoryview len() in spliced body -> Length, 0 deopts!
        mv = memoryview(b'hello')
        drive(ns['mv_len_body'], [(mv,)])
        drive(ns['call_mv_len'], [(mv,)])
        g_mv = graph_of(ns['call_mv_len'])
        assert ' in mv_len_body@' in g_mv and 'Length' in g_mv, g_mv
        before = (api.get_code_state(ns['call_mv_len']) or {}).get('deopts', 0)
        for _ in range(20):
            assert ns['call_mv_len'](mv) is True
        assert (api.get_code_state(ns['call_mv_len']) or {}).get('deopts', 0) == before

        # 2. kwonlyargcount > 0 gets direct entry; CallBound emits on CALL_KW, CALL with defaults, and BigBox ctor.
        drive(ns['big_kw_fn'], [(1, 2)])
        assert (api.get_code_state(ns['big_kw_fn']) or {}).get('direct') is True
        drive(lambda x: ns['big_kw_only'](x, k=2), [(1,)], until=ns['big_kw_only'])
        assert (api.get_code_state(ns['big_kw_only']) or {}).get('direct') is True
        drive(ns['call_big_kw'], [(1, 2), (3, 4)])
        drive(ns['call_big_defaults'], [(1,), (2,)])
        assert 'CallBound 4' in graph_of(ns['call_big_kw'])
        assert 'CallBound 4' in graph_of(ns['call_big_defaults'])

        # 3. Un-spliced heap-class constructor -> AllocInstance + CallBound ctor!
        drive(ns['BigBox'].__init__, [lambda: (object.__new__(ns['BigBox']), 1)])
        assert (api.get_code_state(ns['BigBox'].__init__) or {}).get('direct') is True
        drive(ns['make_big_box'], [(1,), (2, 'x')])
        g_bb = graph_of(ns['make_big_box'])
        assert 'AllocInstance BigBox' in g_bb and 'CallBound 5' in g_bb and 'ctor' in g_bb, g_bb

        # 4. CallEx(virtual=True) for dynamic *args, **kwargs forwarding inside spliced wrapper!
        adder = ns['Adder'](100)
        drive(ns['dyn_forward_body'], [(ns['add2'], 1, 2), (adder.add, 1, 2)])
        drive(ns['call_dyn_forward'], [(ns['add2'], 1, 2), (adder.add, 1, 2)])
        g_df = graph_of(ns['call_dyn_forward'])
        assert ' in dyn_forward_body@' in g_df and 'CallEx' in g_df and 'virtual 2' in g_df, g_df

        # 5. Deep recursion via CALL_BOUND crosses stack-chunk boundary cleanly (exercises ll_call_bound fallback).
        drive(ns['recurse_kw'], [(5,), (10,)])
        assert ns['recurse_kw'](300) == 300

        # 6. Dynamic bound-method call with weakref on PyMethodObject + trailing defaults via CALL_FOUND.
        drive(ns['Adder'].add, [(adder, 1, 2)])
        drive(ns['dynamic_call_one'], [(adder.add, 3), (ns['add2'], 4)])
        bm = adder.add
        wr = weakref.ref(bm)
        assert ns['dynamic_call_one'](bm, 7) == 112
        assert wr() is bm


def test_m9_semantics_edge_cases_and_refs(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    ns = _ns()
    adder = ns['Adder'](50)
    mv_ok = memoryview(b'abc')
    mv_empty = memoryview(b'')
    mv_scalar = memoryview(b'x').cast('B', shape=[])
    mv_released = memoryview(b'xyz')
    mv_released.release()

    def boom_fn(*args, **kwargs):
        raise RuntimeError(f'boom:{args}:{kwargs}')

    cases: list[tuple[str, list, list]] = [
        ('call_mv_len', [(mv_ok,), (mv_empty,)], [(mv_scalar,), (mv_released,)]),
        ('call_big_kw', [(1, 2), (5, 7)], [(0, -3)]),
        ('call_big_defaults', [(1,), (5,)], [(-2,)]),
        (
            'dynamic_call_one',
            [(adder.add, 3), (ns['add2'], 4)],
            [(ns['big_kw_only'], 1), (len, 'abcd'), (boom_fn, 9)],
        ),
        (
            'dynamic_call_two',
            [(adder.add, 3, 4), (ns['add2'], 5, 6)],
            [(pow, 2, 3), (boom_fn, 1, 2)],
        ),
        (
            'make_big_box',
            [(1, 'a', False), (2, 'b', False)],
            [(-1, 'neg', False), (3, 'bad', True)],
        ),
        (
            'call_spliced_big_box',
            [(1, 'a'), (2, 'b')],
            [(-1, 'neg')],
        ),
        (
            'call_dyn_forward',
            [(ns['add2'], 1, 2), (adder.add, 3, 4)],
            [(pow, 2, 5), (boom_fn, 7, 8)],
        ),
        (
            'call_ex_plain',
            [(ns['add2'], (1, 2), {}), (adder.add, (3,), {})],
            [
                (ns['add2'], [1, 2], {}),
                (ns['add2'], (1,), {'y': 20}),
                (ns['add2'], 123, {}),
                (boom_fn, (1,), {'k': 2}),
            ],
        ),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)

    # Verify kwdefaults mutation invalidates CallBound GuardGlobal immediately!
    with hir_session(direct_entries=True):
        drive(ns['call_big_defaults'], [(1,), (2,)])
        orig = ns['call_big_defaults'](1)
        old_kw = dict(ns['big_kw_fn'].__kwdefaults__)
        ns['big_kw_fn'].__kwdefaults__['c'] = 200
        try:
            assert ns['call_big_defaults'](1) == orig + 500
        finally:
            ns['big_kw_fn'].__kwdefaults__.update(old_kw)
        assert ns['call_big_defaults'](1) == orig


_CORO_BOUND_SOURCE = """
async def big_coro(a: int, b: int = 10, *, c: int = 20, d: int = 30) -> int:
    acc = a + b
    for i in range(6):
        acc += i
    if acc < 0:
        acc = -acc
    return acc + c * 2 + d * 3


async def call_coro_kw(x: int, y: int) -> int:
    return await big_coro(d=y, a=x)


async def call_coro_pos_defaults(x: int) -> int:
    return await big_coro(x)


def make_closure_coro(bias: int):
    async def closure_coro(a: int, *, k: int = 5) -> int:
        def inner() -> int:
            return a + bias + k

        return inner() + 1

    return closure_coro


clos_coro = make_closure_coro(100)


async def call_closure_coro(x: int) -> int:
    return await clos_coro(a=x, k=7)


def big_gen(a: int, b: int = 2, *, step: int = 3):
    for i in range(4):
        yield a + b + i * step


def call_gen_kw(x: int) -> int:
    return sum(big_gen(step=4, a=x))


def wide17(
        p0: int,
        p1: int = 1,
        *,
        k0: int = 2,
        k1: int = 3,
        k2: int = 4,
        k3: int = 5,
        k4: int = 6,
        k5: int = 7,
        k6: int = 8,
        k7: int = 9,
        k8: int = 10,
        k9: int = 11,
        k10: int = 12,
        k11: int = 13,
        k12: int = 14,
        k13: int = 15,
        k14: int = 16,
) -> int:
    # Intentionally large (> _MAX_INLINE_INSTRS_WRAPPER) so call_wide17 exercises CallBound 17 (max_bound_params=24).
    acc = p0 + p1
    if acc < 0:
        acc = -acc
    for i in range(4):
        acc += i
    t0 = k0 + k1 + k2 + k3
    t1 = k4 + k5 + k6 + k7
    t2 = k8 + k9 + k10 + k11
    t3 = k12 + k13 + k14
    if t0 > 1000:
        t0 -= 1
    if t1 > 1000:
        t1 -= 1
    if t2 > 1000:
        t2 -= 1
    if t3 > 1000:
        t3 -= 1
    for j in range(3):
        acc += j
    for k in range(2):
        acc += k
    return acc + t0 + t1 + t2 + t3 - 10


def call_wide17(x: int) -> int:
    return wide17(x, k14=100, k0=20, k7=70)
"""


def test_call_bound_coroutines_generators_and_wide_params() -> None:
    import asyncio  # noqa: PLC0415

    ns: dict[str, ta.Any] = {}
    exec(compile(_CORO_BOUND_SOURCE, '<coro-bound-test>', 'exec'), ns)  # noqa: S102
    big_coro = ns['big_coro']
    call_coro_kw = ns['call_coro_kw']
    call_coro_pos_defaults = ns['call_coro_pos_defaults']
    call_closure_coro = ns['call_closure_coro']
    call_gen_kw = ns['call_gen_kw']
    call_wide17 = ns['call_wide17']

    def run_coro(fn, *args):
        return asyncio.run(fn(*args))

    with hir_session(direct_entries=True):
        # Compile callee coroutine first so `fast_gen_entry` is active (exercises `make_gen_direct_borrowed`).
        drive(lambda x, y: run_coro(big_coro, x, y), [(1, 2), (3, 4)], until=big_coro)
        drive(lambda x, y: run_coro(call_coro_kw, x, y), [(1, 2), (3, 4)], until=call_coro_kw)
        drive(lambda x: run_coro(call_coro_pos_defaults, x), [(1,), (2,)], until=call_coro_pos_defaults)
        drive(lambda x: run_coro(call_closure_coro, x), [(1,), (2,)], until=call_closure_coro)
        drive(call_gen_kw, [(1,), (2,)])
        drive(call_wide17, [(1,), (2,)])

        g_ckw = graph_of(call_coro_kw)
        g_cpos = graph_of(call_coro_pos_defaults)
        g_cclos = graph_of(call_closure_coro)
        g_gkw = graph_of(call_gen_kw)
        g_w17 = graph_of(call_wide17)
        assert 'CallBound 4' in g_ckw and ' gen' in g_ckw, g_ckw
        assert 'CallBound 4' in g_cpos and ' gen' in g_cpos, g_cpos
        assert 'CallBound 2' in g_cclos and ' gen' in g_cclos, g_cclos
        assert 'CallBound 3' in g_gkw and ' gen' in g_gkw, g_gkw
        assert 'CallBound 17' in g_w17, g_w17

        assert run_coro(call_coro_kw, 5, 7) == (5 + 10 + 15 + 20 * 2 + 7 * 3)
        assert run_coro(call_coro_pos_defaults, 5) == (5 + 10 + 15 + 20 * 2 + 30 * 3)
        assert run_coro(call_closure_coro, 5) == (5 + 100 + 7 + 1)
        assert call_gen_kw(5) == sum(5 + 2 + i * 4 for i in range(4))
        assert call_wide17(10) == (10 + 1 + 20 + 3 + 4 + 5 + 6 + 7 + 8 + 70 + 10 + 11 + 12 + 13 + 14 + 15 + 100)

        # Mutating `__kwdefaults__` on a coroutine invalidates `CallBound` immediately!
        old_c = big_coro.__kwdefaults__['c']
        big_coro.__kwdefaults__['c'] = 500
        try:
            assert run_coro(call_coro_kw, 5, 7) == (5 + 10 + 15 + 500 * 2 + 7 * 3)
        finally:
            big_coro.__kwdefaults__['c'] = old_c
        assert run_coro(call_coro_kw, 5, 7) == (5 + 10 + 15 + 20 * 2 + 7 * 3)
