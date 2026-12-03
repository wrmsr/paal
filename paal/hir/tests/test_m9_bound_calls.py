# ruff: noqa: S101, S102
"""
Tests for M9:
- Pure memoryview len() in paal_fast_len (normal, 0-D scalar, released ValueError),
- CALL_FOUND bound-method unwrap (PyMethod_Type) and trailing positional defaults direct entry,
- Direct entries for functions with kwonlyargcount > 0 (safe against dynamic positional CALL TypeError),
- CallBound compile-time binding for un-spliced CALL_KW, CALL with defaults/kwonly, and heap constructors
  (normal, __init__ raising, __init__ returning non-None, kwdefaults mutation, inside spliced bodies, deep recursion),
- CallEx(virtual=True) zero-alloc *args/**kwargs forwarding (`paal_rt_call_vec`) and CallEx(virtual=False)
  (`paal_rt_call_ex`) across functions, bound methods, C callables, classes, non-tuple iterables, and exceptions.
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

        # 5. Deep recursion via CALL_BOUND crosses stack-chunk boundary cleanly (exercises paal_call_bound fallback).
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
