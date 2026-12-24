"""
M10 tests:
- Lean borrowed-scratch CALL_BOUND and CallEx(virtual=True) (top-level + in-body error unwinding, ctor bad return)
- Identity-key pure dicts (enum.Enum, custom metaclass, polymorphic pure keys, custom __eq__ fallback)
- 2-word Callees profiling (`Callee.func`) + speculative splicing of dynamic callbacks & cached bound methods
- Constant-owner field specialization (`const_obj._cache.dispatch` chain + mutation invalidation)
- Fused `getattr(obj, name)(*args, **kwargs)` and `getattr(obj, name)(a, b)` (`ResolveMethod` + `VirtualBoundMethod`)
- Varargs thin-wrapper splicing with exact traceback / `sys._getframe` visibility
"""
import dis
import sys
import types

import pytest

from ..profiling.kinds.callees import Callees
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session
from ..testing import record


##


_SRC = """
import enum
import sys
import types


class Op:
    pass


Op.ADD = Op()
Op.SUB = Op()
Op.MUL = Op()


class StdEnum(enum.Enum):
    X = 'x'
    Y = 'y'


class CustomMeta(type):
    pass


class TagA(metaclass=CustomMeta):
    pass


class TagB(metaclass=CustomMeta):
    pass


class WeirdKey:
    def __init__(self, target):
        self.target = target

    def __hash__(self):
        return hash(self.target)

    def __eq__(self, other):
        return other == self.target


OP_NAMES = {Op.ADD: '+', Op.SUB: '-', Op.MUL: '*'}
POLY_MAP = {TagA: 'a', TagB: 'b', int: 'i', Op.ADD: 'op', 's': 'str', StdEnum.X: 'ex'}


def lookup_enum(op):
    return OP_NAMES[op]


def lookup_poly(d, k):
    return d[k]


def dict_get_poly(d, k):
    return d.get(k, 'miss')


# Dynamic callback stored on instance -> Callees records single func -> speculative splice.
class Runner:
    def __init__(self, cb):
        self._cb = cb


def add_ten(x):
    return x + 10


def add_twenty(x):
    return x + 20


def run_cb(r, x):
    return r._cb(x)


# Cached bound method stored in instance dict (like omcore.dispatch.Method.__get__).
def _bound_impl(self, x):
    return self.bias + x * 2


class CachedBound:
    def __init__(self, bias, fn=None):
        self.bias = bias
        self.__dict__['compute'] = types.MethodType(fn or _bound_impl, self)


def call_cached_bound(obj, x):
    return obj.compute(x)


# Constant-owner chained field load inside closure (Dispatcher -> _cache -> dispatch).
class _Cache:
    def __init__(self, table):
        def dispatch(cls):
            return table[cls]
        self.dispatch = dispatch


class _Dispatcher:
    def __init__(self, table):
        self._cache = _Cache(table)

    def dispatch(self, cls):
        return self._cache.dispatch(cls)


_TABLE = {int: 'handle_int', str: 'handle_str'}
_DISP = _Dispatcher(_TABLE)
_BOUND_DISP = _DISP.dispatch


def _make_method_wrapper(dispatch_fn):
    getattr_ = getattr
    type_ = type

    def wrapped(self, *args, **kwargs):
        if not args:
            raise TypeError('need 1 arg')
        impl = dispatch_fn(type_(args[0]))
        if impl is not None:
            return getattr_(self, impl)(*args, **kwargs)
        return None

    return wrapped


_DISPATCH_WRAPPER = _make_method_wrapper(_BOUND_DISP)


class Handler:
    def __init__(self, prefix):
        self.prefix = prefix
        self.__dict__['handle'] = types.MethodType(_DISPATCH_WRAPPER, self)

    def handle_int(self, x):
        if x < 0:
            raise ValueError(f'neg:{x}')
        if x == 999:
            f = sys._getframe(1)
            return (f.f_code.co_name, f.f_locals['args'], f.f_locals['kwargs'])
        return f'{self.prefix}:{x + 1}'

    def handle_str(self, s):
        return f'{self.prefix}:{s.upper()}'


def drive_dispatch(h, x):
    return h.handle(x)


# Direct getattr(obj, name)(a, b) fusion -> ResolveMethod + CALL_FOUND.
class MathObj:
    def __init__(self, scale):
        self.scale = scale

    def f_add(self, a, b):
        return (a + b) * self.scale

    def f_sub(self, a, b):
        if a < 0:
            raise KeyError(a)
        return (a - b) * self.scale

    @property
    def prop_fn(self):
        return lambda a, b: a * b + self.scale


def call_getattr_direct(obj, name, a, b):
    return getattr(obj, name)(a, b)


def call_getattr_with_handler(obj, name, a, b):
    try:
        return getattr(obj, name)(a, b)
    except (AttributeError, KeyError, TypeError) as e:
        return type(e).__name__


# Large function for top-level CallBound error-path / handler coverage under borrowed scratch.
def big_target(a, b=1, *, c=2, boom=False):
    s = a + b + c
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
    if boom:
        raise RuntimeError(f'boom:{s}')
    return s


def call_big_caught(a, boom):
    box = [a]
    try:
        return big_target(box[0], c=10, boom=boom)
    except RuntimeError as e:
        return str(e)


class BigInit:
    def __init__(self, a, *, tag='t', bad=0):
        self.a = a
        self.tag = tag
        s = a + 1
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
        self.s = s
        if bad == 1:
            raise ValueError('bad_init')
        if bad == 2:
            return 123


def make_big_init(a, bad):
    try:
        obj = BigInit(a, tag='k', bad=bad)
        return (obj.a, obj.tag, obj.s)
    except (ValueError, TypeError) as e:
        return type(e).__name__
"""


def _ns() -> dict:
    ns: dict = {}
    exec(_SRC, ns)
    return ns


def test_callees_records_single_func_and_polymorphic_closures() -> None:
    def call_it(f, x):
        return f(x)

    def make_adder(k: int):
        def add(x):
            return x + k
        return add

    a1 = make_adder(1)
    a2 = make_adder(2)

    class Box:
        def m(self, x):
            return x + 5

    b = Box()
    at, = [i.offset for i in dis.get_instructions(call_it) if i.opname == 'CALL']
    with hir_session():
        record(a1, [(1,)])
        record(Box.m, [(b, 1)])
        p1 = record(call_it, [(a1, 1), (a1, 2)]).read(Callees, at)
        assert p1 is not None and p1.kind == 'function' and p1.func is a1
        # Two different closures of the same code -> code recorded, func cleared to None.
        p2 = record(call_it, [(a1, 1), (a2, 2)]).read(Callees, at)
        assert p2 is not None and p2.kind == 'function' and p2.code is a1.__code__ and p2.func is None
        # Bound method instances sharing the same underlying function -> func recorded.
        p3 = record(call_it, [lambda: (b.m, 1), lambda: (b.m, 2)]).read(Callees, at)
        assert p3 is not None and p3.kind == 'bound' and p3.func is Box.m


def test_m10_shapes_and_dispatch_splicing() -> None:
    ns = _ns()
    op_cls = ns['Op']
    tag_a = ns['TagA']
    tag_b = ns['TagB']
    weird_key = ns['WeirdKey']
    poly_map = ns['POLY_MAP']
    runner_cls = ns['Runner']
    cached_bound_cls = ns['CachedBound']
    handler_cls = ns['Handler']
    math_obj_cls = ns['MathObj']

    with hir_session(direct_entries=True):
        # 1. Enum & polymorphic pure DictItem / DictGet.
        drive(ns['lookup_enum'], [(op_cls.ADD,), (op_cls.SUB,)])
        assert 'DictItem' in graph_of(ns['lookup_enum'])

        drive(ns['lookup_poly'], [(poly_map, tag_a), (poly_map, int), (poly_map, op_cls.ADD), (poly_map, 's')])
        assert 'DictItem' in graph_of(ns['lookup_poly'])
        assert ns['lookup_poly'](poly_map, weird_key('s')) == 'str'

        drive(ns['dict_get_poly'], [(poly_map, tag_a), (poly_map, int), (poly_map, tag_b)])
        assert 'DictGet' in graph_of(ns['dict_get_poly'])
        assert ns['dict_get_poly'](poly_map, weird_key('s')) == 'str'
        assert ns['dict_get_poly'](poly_map, weird_key('nope')) == 'miss'

        # 2. Dynamic callback & cached bound method speculative splicing + mutation fallback.
        r1 = runner_cls(ns['add_ten'])
        drive(ns['add_ten'], [(5,), (6,)])
        drive(ns['run_cb'], [(r1, 5), (r1, 6)])
        g_cb = graph_of(ns['run_cb'])
        assert 'GuardFunction add_ten' in g_cb and 'Call ' not in g_cb and 'CallKnown' not in g_cb, g_cb
        assert ns['run_cb'](r1, 7) == 17
        r2 = runner_cls(ns['add_twenty'])
        assert ns['run_cb'](r2, 7) == 27

        cb1 = cached_bound_cls(100)
        cb2 = cached_bound_cls(200)
        drive(ns['_bound_impl'], [(cb1, 3), (cb2, 4)])
        drive(ns['call_cached_bound'], [(cb1, 3), (cb2, 4)])
        g_bound = graph_of(ns['call_cached_bound'])
        assert 'GuardFunction _bound_impl' in g_bound and 'Call ' not in g_bound and 'CallKnown' not in g_bound, g_bound
        assert ns['call_cached_bound'](cb1, 5) == 110
        assert ns['call_cached_bound'](cb2, 5) == 210
        cb_alt = cached_bound_cls(10, lambda self, x: self.bias - x)
        assert ns['call_cached_bound'](cb_alt, 3) == 7

        # 3. Full 3-level dispatch splice: drive_dispatch -> wrapped -> Dispatcher.dispatch -> _Cache.dispatch
        #    -> ResolveMethod + CallEx virtual!
        h1, h2 = handler_cls('p'), handler_cls('q')
        drive(ns['_DISP']._cache.dispatch, [(int,), (str,)])
        drive(ns['_DISP'].dispatch, [(int,), (str,)])
        drive(ns['_DISPATCH_WRAPPER'], [(h1, 1), (h2, 'hi')])
        drive(ns['drive_dispatch'], [(h1, 1), (h2, 'hi'), (h1, 2), (h2, 'ok')])
        g_disp = graph_of(ns['drive_dispatch'])
        assert ' in wrapped@' in g_disp, g_disp
        assert ' in dispatch@' in g_disp, g_disp
        assert 'ResolveMethod' in g_disp, g_disp
        assert 'CallEx' in g_disp and 'virtual 2' in g_disp, g_disp
        assert ns['drive_dispatch'](h1, 10) == 'p:11'
        assert ns['drive_dispatch'](h2, 'abc') == 'q:ABC'
        # Exact frame visibility via sys._getframe(1) inside resolved method!
        assert ns['drive_dispatch'](h1, 999) == ('wrapped', (999,), {})
        # Exact exception & traceback through spliced wrapper!
        with pytest.raises(ValueError, match='neg:-5') as exc_info:
            ns['drive_dispatch'](h1, -5)
        frames = []
        tb: types.TracebackType | None = exc_info.tb
        while tb is not None:
            frames.append(tb.tb_frame.f_code.co_name)
            tb = tb.tb_next
        assert 'wrapped' in frames and 'handle_int' in frames, frames
        # Instance shadowing invalidates ResolveMethod cleanly!
        h_shadow = handler_cls('s')
        h_shadow.__dict__['handle_int'] = lambda x: f'shadowed:{x}'
        assert ns['drive_dispatch'](h_shadow, 7) == 'shadowed:7'
        # Mutating _DISP._cache invalidates constant-owner field GuardIs cleanly!
        old_cache = ns['_DISP']._cache
        try:
            ns['_DISP']._cache = ns['_Cache']({int: 'handle_str', str: 'handle_str'})
            assert ns['drive_dispatch'](h1, 'z') == 'p:Z'
        finally:
            ns['_DISP']._cache = old_cache

        # 4. Direct getattr(obj, name)(a, b) fusion -> ResolveMethod!
        mo = math_obj_cls(3)
        drive(ns['call_getattr_direct'], [(mo, 'f_add', 2, 4), (mo, 'f_sub', 5, 1)])
        g_ga = graph_of(ns['call_getattr_direct'])
        assert 'ResolveMethod' in g_ga, g_ga
        assert ns['call_getattr_direct'](mo, 'f_add', 3, 7) == 30
        assert ns['call_getattr_direct'](mo, 'f_sub', 10, 4) == 18
        # Fallback cases: property, instance shadow, missing attr, non-str name, exception inside method!
        assert ns['call_getattr_direct'](mo, 'prop_fn', 4, 5) == 23
        mo_s = math_obj_cls(2)
        mo_s.__dict__['f_add'] = lambda a, b: a * 100 + b
        assert ns['call_getattr_direct'](mo_s, 'f_add', 3, 4) == 304
        drive(ns['call_getattr_with_handler'], [(mo, 'f_add', 1, 2), (mo, 'f_sub', 5, 2)])
        assert ns['call_getattr_with_handler'](mo, 'no_such', 1, 2) == 'AttributeError'
        assert ns['call_getattr_with_handler'](mo, 'f_sub', -1, 2) == 'KeyError'
        assert ns['call_getattr_with_handler'](mo, 123, 1, 2) == 'TypeError'

        # 5. Borrowed-scratch CallBound top-level normal + exception + ctor bad-return paths.
        drive(ns['call_big_caught'], [(1, False), (2, False)])
        assert 'CallBound 4' in graph_of(ns['call_big_caught'])
        assert ns['call_big_caught'](5, False) == 481
        assert ns['call_big_caught'](5, True) == 'boom:481'

        drive(ns['make_big_init'], [(1, 0), (2, 0)])
        g_bi = graph_of(ns['make_big_init'])
        assert 'AllocInstance BigInit' in g_bi and 'CallBound 4' in g_bi and 'ctor' in g_bi, g_bi
        assert ns['make_big_init'](10, 0) == (10, 'k', 475)
        assert ns['make_big_init'](10, 1) == 'ValueError'
        assert ns['make_big_init'](10, 2) == 'TypeError'


def test_m10_refcounts_and_all_tiers() -> None:
    ns = _ns()
    op_cls = ns['Op']
    tag_a = ns['TagA']
    weird_key = ns['WeirdKey']
    poly_map = ns['POLY_MAP']
    runner_cls = ns['Runner']
    cached_bound_cls = ns['CachedBound']
    handler_cls = ns['Handler']
    math_obj_cls = ns['MathObj']

    check(ns['lookup_enum'], [(op_cls.ADD,), (op_cls.SUB,), (op_cls.MUL,)])
    check(ns['lookup_poly'], [
        (poly_map, tag_a), (poly_map, int), (poly_map, op_cls.ADD), (poly_map, 's'), (poly_map, weird_key('s')),
    ])
    check(ns['dict_get_poly'], [
        (poly_map, tag_a), (poly_map, int), (poly_map, weird_key('s')), (poly_map, weird_key('x')),
    ])
    check(ns['run_cb'], [
        (runner_cls(ns['add_ten']), 1), (runner_cls(ns['add_ten']), 2), (runner_cls(ns['add_twenty']), 3),
    ])
    check(ns['call_cached_bound'], [
        (cached_bound_cls(10), 1), (cached_bound_cls(20), 2), (cached_bound_cls(5, lambda s, x: s.bias - x), 3),
    ])
    h_shadow = handler_cls('s')
    h_shadow.__dict__['handle_int'] = lambda x: f'sh:{x}'
    check(ns['drive_dispatch'], [
        (handler_cls('a'), 1), (handler_cls('b'), 'hi'), (handler_cls('a'), 999),
        (handler_cls('a'), -1), (h_shadow, 4),
    ])
    mo = math_obj_cls(3)
    mo_s = math_obj_cls(2)
    mo_s.__dict__['f_add'] = lambda a, b: a - b
    check(ns['call_getattr_with_handler'], [
        (mo, 'f_add', 2, 3), (mo, 'f_sub', 5, 1), (mo, 'prop_fn', 2, 4),
        (mo_s, 'f_add', 9, 4), (mo, 'missing', 1, 2), (mo, 'f_sub', -1, 2), (mo, 42, 1, 2),
    ])
    check(ns['call_big_caught'], [(1, False), (2, False), (3, True)])
    check(ns['make_big_init'], [(1, 0), (2, 0), (3, 1), (4, 2)])


def test_top_level_closure_getattr_call_ex_bound() -> None:
    """
    Top-level `getattr_(self, name)(*args, **kwargs)` with closure-captured `getattr_` fuses into
    `GuardIs` + `ResolveMethod` + `GuardEmptyDict` + `CallEx(bound=True)`, avoiding `PyMethod_New` on the fast path
    while handling `>8` args, non-empty `**kwargs`, exceptions, shadowing, properties, and cell mutation cleanly.
    """

    class Target:
        def __init__(self, base: int) -> None:
            self.base = base

        def add(self, x: int, y: int = 0) -> int:
            if x < 0:
                raise ValueError(f'neg:{x}')
            return self.base + x + y

        def sum_many(self, *xs: int, bonus: int = 0) -> int:
            return self.base + sum(xs) + bonus

        @property
        def prop_fn(self):
            return lambda x: self.base * 10 + x

    def make_dispatcher():
        getattr_ = getattr
        table = {int: 'add', tuple: 'sum_many'}

        def dispatch(self, *args, **kwargs):
            name = table.get(type(args[0]))
            if name is not None:
                return getattr_(self, name)(*args, **kwargs)
            return getattr_(self, args[0])(*args[1:], **kwargs)

        return dispatch

    disp = make_dispatcher()
    t1, t2 = Target(10), Target(20)

    check(
        lambda t, x, y: disp(t, x, y),
        [(t1, 1, 2), (t2, 3, 4)],
        [(t1, -1, 0)],
    )
    with hir_session(direct_entries=True):
        drive(Target.add, [(t1, 1, 2), (t2, 3, 4)])
        drive(Target.sum_many, [(t1, 1, 2), (t2, 3, 4)])
        drive(disp, [(t1, 1, 2), (t2, 3, 4), (t1, 5)])
        g = graph_of(disp)
        assert 'ResolveMethod' in g, g
        assert 'CallEx' in g and 'bound' in g, g
        assert disp(t1, 5, 6) == 21
        assert disp(t2, 7) == 27
        # Non-empty kwargs -> GuardEmptyDict deopt (no leaked VirtualBoundMethod)
        assert disp(t1, 5, y=9) == 24
        # >8 positional args -> rt_call_ex bound_self fallback via PyMethod_New + paal_helpers_call_ex
        assert disp(t1, 'sum_many', 1, 2, 3, 4, 5, 6, 7, 8, 9, 10) == 65
        assert disp(t1, 'sum_many', 1, 2, bonus=100) == 113
        # Exception inside resolved method -> exact unwind & traceback, and zero refcount underflow on `Target.add`
        # (VirtualBoundMethod's func/obj are in `state.drops` and must not be double-closed by `close_popped_inputs`).
        rc_before = sys.getrefcount(Target.add)
        with pytest.raises(ValueError, match='neg:-3'):
            disp(t1, -3, 1)
        with pytest.raises(TypeError):
            disp(t1, 1, 2, 3)
        assert sys.getrefcount(Target.add) == rc_before
        # Property fallback, instance dict shadowing (invalidates absent-key cache), missing attr
        assert disp(t1, 'prop_fn', 4) == 104
        t_shadow = Target(5)
        t_shadow.__dict__['add'] = lambda x, y=0: x * 100 + y
        assert disp(t_shadow, 2, 3) == 203
        with pytest.raises(AttributeError):
            disp(t1, 'no_such', 1)
