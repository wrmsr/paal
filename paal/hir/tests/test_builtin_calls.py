# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
`type(x)` and `isinstance(x, C)` as instructions of the graph (paal.hir.lifting.calls): the builtin is known to be
the builtin - a global read of a definition leaves it on the stack as a constant behind its guard - so `type(x)` is
a load, and `isinstance` a load and a comparison where the object's type is the class asked about, the interpreter's
own function otherwise: called with the frame in order, since an `__instancecheck__` is Python and an error is an
error.
"""
import abc
import threading
import types
import typing as ta
from unittest import mock

import pytest

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_SRC = """
import abc


class Base:
    pass


class Sub(Base):
    pass


class Other:
    pass


class Sized(abc.ABC):
    @classmethod
    def __subclasshook__(cls, c):
        return hasattr(c, 'size')


class HasSize:
    size = 3


class Loud(type):
    seen = 0

    def __instancecheck__(cls, obj):
        Loud.seen += 1
        return obj == 'yes'


class Asked(metaclass=Loud):
    pass


def kind(x):
    t = type(x)
    if t is int:
        return 'int'
    if t is Base:
        return 'base'
    return t.__name__


def is_base(x):
    if isinstance(x, Base):
        return 1
    return 0


def is_either(x):
    return isinstance(x, (Base, int))


def is_sized(x):
    return isinstance(x, Sized)


def is_asked(x):
    return isinstance(x, Asked), Loud.seen > 0


def is_what(x, c):
    try:
        return isinstance(x, c)
    except TypeError as e:
        return type(e).__name__


def count_bases(xs):
    n = 0
    for x in xs:
        if isinstance(x, Base):
            n += 1
    return n


class Mixin:
    pass


class Moved(Mixin):
    pass


class Lying:
    @property
    def __class__(self):
        return Base


class Registered(abc.ABC):
    pass


def is_registered(x):
    return isinstance(x, Registered)


KINDS = (Base, int)


def is_kind(x):
    return isinstance(x, KINDS)


def apply(f, x):
    return f(x)


def one_more(x):
    return x + 1


def chosen(c, a, b):
    return isinstance(a if c else b, Base), type(a or b), one_more(a if c else b)


def after_a_loop(v, spec):
    # (a checker's own line: the callable lies on the stack through a loop - the generator `all` is run over)
    return isinstance(v, spec if type(spec) is type or all(type(x) is type for x in spec) else tuple(spec))


def make_of():
    type_ = type

    def of(*args):
        return type_(args[0])

    return of


of = make_of()
"""


def _ns() -> dict:
    ns: dict = {'__name__': 'paal_hir_builtin_calls'}
    exec(compile(_SRC, '<hir-builtin-calls>', 'exec'), ns)  # noqa: S102
    return ns


def test_type_and_isinstance_are_the_interpreters_on_every_way_out() -> None:
    ns = _ns()
    base, sub, other = ns['Base'], ns['Sub'], ns['Other']
    spec = mock.Mock(spec=base)  # (not a Base, and `isinstance` says it is: its `__class__` answers)
    cases: list[tuple[ta.Any, list, list]] = [
        (ns['kind'], [(base(),), (3,)], [(sub(),), (2.5,), (None,), ('s',)]),
        (ns['is_base'], [(base(),)], [(sub(),), (other(),), (3,), (spec,), (None,)]),
        (ns['is_either'], [(base(),), (3,)], [(sub(),), (True,), (other(),), ('s',)]),
        (ns['is_sized'], [(ns['HasSize'](),)], [(other(),), (3,)]),
        (ns['is_asked'], [('yes',)], [('no',), (ns['Asked'](),)]),
        (ns['is_what'], [(base(), base)], [(3, 3), (3, (int, 'x')), (sub(), base), (other(), abc.ABC)]),
        (ns['count_bases'], [([base(), other(), sub(), 3],)], [([],), ([spec, base()],)]),
        (ns['is_kind'], [(base(),), (3,), ('s',)], [(sub(),), (True,), (spec,), (None,)]),
    ]
    for fn, typical, others in cases:
        check(fn, typical, others)


@pytest.mark.parametrize(('name', 'args', 'op'), [
    ('kind', (3,), 'TypeOf'),
    ('is_base', (None,), 'IsInstance'),
    ('count_bases', ([],), 'IsInstance'),
])
def test_the_call_is_an_instruction_of_the_graph(name, args, op) -> None:
    ns = _ns()
    fn = ns[name]
    typical = {'kind': [(ns['Base'](),), (3,)], 'is_base': [(ns['Base'](),)],
               'count_bases': [([ns['Base'](), ns['Other']()],)]}[name]
    with hir_session():
        drive(fn, typical)
        graph = graph_of(fn)
        fn(*args)
    assert op in graph and 'Generic CALL' not in graph, graph


def test_a_sites_answer_is_kept_for_the_type_as_it_is_and_no_longer() -> None:
    # (docs/87: a class asked about by a constant, its metaclass `type` - the site keeps the answer by the version
    # of the object's type; a type that changes is a type at another version, and is asked about again)
    ns = _ns()
    is_base, base, sub, other, moved, mixin = (ns[n] for n in ('is_base', 'Base', 'Sub', 'Other', 'Moved', 'Mixin'))
    with hir_session():
        drive(is_base, [(base(),), (sub(),), (other(),)])
        assert 'IsInstance cached' in graph_of(is_base)
        for _ in range(50):
            assert is_base(sub()) == 1 and is_base(other()) == 0 and is_base(moved()) == 0 and is_base(3) == 0
        moved.__bases__ = (base,)
        for _ in range(50):
            assert is_base(moved()) == 1 and is_base(other()) == 0
        moved.__bases__ = (mixin,)
        for _ in range(50):
            assert is_base(moved()) == 0 and is_base(sub()) == 1
        # an object that says it is something else when asked for its class: never an answer kept for its type
        lying = ns['Lying']()
        for _ in range(50):
            assert is_base(lying) == 1 and is_base(other()) == 0


def test_a_tuple_of_classes_is_kept_the_same_way_and_an_abc_is_not_kept_at_all() -> None:
    ns = _ns()
    is_either, is_registered, base, sub, other = (
        ns[n] for n in ('is_either', 'is_registered', 'Base', 'Sub', 'Other'))
    with hir_session():
        drive(is_either, [(base(),), (3,), ('s',)])
        assert 'IsInstance cached' in graph_of(is_either)
        for _ in range(50):
            assert is_either(sub()) is True and is_either(True) is True and is_either(2.5) is False
            assert is_either(other()) is False
        # (the tuple, made of two names at every call as the bytecode has it, is one constant: nothing is built)
        assert 'BUILD_TUPLE' not in graph_of(is_either)
        # a global that holds such a tuple: held to it by a guard, and answered the same way
        is_kind = ns['is_kind']
        drive(is_kind, [(base(),), (3,), ('s',)])
        assert 'IsInstance cached' in graph_of(is_kind) and 'GuardIs' in graph_of(is_kind)
        for _ in range(50):
            assert is_kind(sub()) is True and is_kind(2.5) is False and is_kind(False) is True
        ns['KINDS'] = (str,)
        for _ in range(50):
            assert is_kind('s') is True and is_kind(3) is False and is_kind(sub()) is False
        drive(is_registered, [(other(),), (3,)])
        assert 'IsInstance cached' not in graph_of(is_registered) and 'IsInstance' in graph_of(is_registered)
        for _ in range(50):
            assert is_registered(other()) is False
        ns['Registered'].register(other)  # (what the class's own caches say now is another answer)
        for _ in range(50):
            assert is_registered(other()) is True and is_registered(3) is False


def test_type_come_by_another_way_than_its_name_is_still_the_load() -> None:
    ns = _ns()
    apply, of, base = ns['apply'], ns['of'], ns['Base']
    check(apply, [(type, 3), (type, 's')], [(str, 3), (len, 'ab'), (base, ), (type, None), (type, base())])
    check(of, [(3,), ('s',)], [(None,), (base(),), (3, 4)])
    for fn, argsets in ((ns['apply'], [(type, 3), (type, 's')]), (ns['of'], [(3,), ('s',)])):
        fresh = types.FunctionType(fn.__code__.replace(), fn.__globals__, fn.__name__, None, fn.__closure__)
        with hir_session():
            drive(fresh, argsets)
            graph = graph_of(fresh)
        assert 'TypeOf' in graph and 'GuardIs' in graph and ' CALL ' not in graph, graph


def test_a_call_whose_argument_a_branch_chooses_still_knows_what_it_calls() -> None:
    # `f(a if c else b)`: the callable lies on the stack across the branch. Where the two ways meet it is the one
    # constant it was either way - not a value "chosen" between itself and itself, which no call can know (docs/87)
    ns = _ns()
    chosen, base, sub = ns['chosen'], ns['Base'], ns['Sub']
    check(chosen, [(1, 2, 3), (0, 2, 3), (1, 0, 5)], [
        (1, base(), 3), (0, 2, sub()), (1, 2.5, 3), (0, 2, 's'), (1, None, None), (0, 1, None)])
    fresh = types.FunctionType(chosen.__code__.replace(), chosen.__globals__, chosen.__name__)
    with hir_session():
        for _ in range(300):
            ns['one_more'](1)
        drive(fresh, [(1, 2, 3), (0, 2, 3), (1, 0, 5)])
        graph = graph_of(fresh)
    assert 'IsInstance' in graph and 'TypeOf' in graph, graph
    assert ' CALL ' not in graph and 'CallC' not in graph and 'CallBuiltin' not in graph, graph
    # ... and the same through a loop: once every way into the loop's first block is lifted - the way back too -
    # what is chosen there between the constant and itself is the constant
    after = ns['after_a_loop']
    check(after, [(3, int), (base(), (base, int)), ('s', (int, float))], [
        (3, [int, str]), (3, ()), (None, base), (sub(), [base]), (3, 'int'), (3, (int, 'x'))])
    fresh = types.FunctionType(after.__code__.replace(), after.__globals__, after.__name__)
    with hir_session():
        drive(fresh, [(3, int), (base(), (base, int)), ('s', (int, float))])
        graph = graph_of(fresh)
    assert 'IsInstance' in graph, graph


def test_wave2_inline_scalar_and_ll_builtins() -> None:
    """
    Wave 2A inline scalar builtins (`abs`, 2-arg `min`/`max`, `ord`, `chr`) and Wave 2B pure-Python `paal/llpy`
    builtins (`all`, `any`, `sum`, `list`, `tuple`, `set`, 1-arg/`key=` `min`/`max`, `map`/`filter` stepping).
    """

    def scalar_ops(a: int, b: int, x: float, y: float, ch: str, code: int):
        return (
            abs(a),
            abs(x),
            min(a, b),
            max(a, b),
            min(x, y),
            max(x, y),
            ord(ch),
            chr(code),
        )

    def ord_bytes(bs: bytes) -> int:
        return ord(bs)

    def dbl(n: int) -> int:
        if n == -999:
            raise ValueError('bad n')
        return n * 2

    def is_even(n: ta.Any) -> bool:
        if n == -999:
            raise ValueError('bad pred')
        return (n & 1) == 0

    class Scaler:
        def __init__(self, k: int) -> None:
            super().__init__()
            self.k = k

        def scale(self, x: int) -> int:
            return x * self.k

    class WeirdBool:
        def __init__(self, val: bool, boom: bool = False) -> None:
            super().__init__()
            self.val = val
            self.boom = boom

        def __bool__(self) -> bool:
            if self.boom:
                raise RuntimeError('bool boom')
            return self.val

    def gen_ints(n: int):
        for i in range(n):  # noqa: UP028
            yield i

    def all_any_ops(xs, n: int):
        g1 = (i + 1 for i in range(n))
        g2 = (i == 3 for i in range(n))
        return (
            all(xs),
            any(xs),
            all(g1),
            any(g2),
            all(map(dbl, xs)) if isinstance(xs, list) and all(isinstance(v, int) for v in xs) else False,
            any(filter(is_even, xs)) if isinstance(xs, list) and all(isinstance(v, int) for v in xs) else False,
        )

    def sum_ops(xs, start=0):
        return (
            sum(xs),
            sum(xs, start),
            sum(i * 2 for i in range(6)),
        )

    def materialize_ops(n: int, xs: list[int], scaler: Scaler):
        m = map(dbl, xs)
        f1 = filter(None, xs)
        f2 = filter(is_even, xs)
        m_bound = map(scaler.scale, xs)
        loop_m = []
        for v in map(dbl, xs):
            loop_m.append(v)  # noqa: PERF402
        loop_f = []
        for v in filter(is_even, xs):
            loop_f.append(v)  # noqa: PERF402
        return (
            tuple(gen_ints(n)),
            set(i * 3 for i in range(n)),  # noqa: C401
            list(gen_ints(n)),
            list(m),
            tuple(f1),
            list(f2),
            list(m_bound),
            loop_m,
            loop_f,
        )

    def minmax_ops(xs, d: dict[str, int]):
        return (
            min(xs),
            max(xs),
            max(d, key=lambda k: d[k]),
            min(d, key=lambda k: d[k]),
        )

    check(
        scalar_ops,
        [(-5, 3, -1.5, 2.5, 'A', 65), (7, -2, 0.0, -0.0, 'z', 122)],
        [
            (-(1 << 59), 1, float('nan'), 1.0, 'é', 0x2603),
            (0, 0, 1.0, float('nan'), '☃', 0),
            (1, 2, -float('inf'), float('inf'), '😀', 127),
            (1, 2, 1.0, 2.0, '', 65),
            (1, 2, 1.0, 2.0, 'ab', 65),
            (1, 2, 1.0, 2.0, 'a', -1),
            (1, 2, 1.0, 2.0, 'a', 0x110000),
        ],
    )
    check(ord_bytes, [(b'A',), (b'\xff',)], [(b'',), (b'ab',)])
    check(
        all_any_ops,
        [([1, 2, 3], 5), ([0, 1, 2], 2), ((1, 0), 4)],
        [
            ([], 0),
            ([WeirdBool(True), WeirdBool(False)], 3),
            ([WeirdBool(True), WeirdBool(False, boom=True)], 3),
            ([1, -999], 2),
        ],
    )
    check(
        sum_ops,
        [([1, 2, 3], 10), ((4, 5, 6), 0)],
        [
            ([1e100, 1.0, -1e100], 0),
            lambda: ((x for x in [1e100, 1.0, -1e100]), 0),
            ([1 << 58, 1 << 58], 0),
            (['a', 'b'], ''),
            ([-0.0], -0.0),
        ],
    )
    sc = Scaler(3)
    check(
        materialize_ops,
        [(5, [0, 1, 2, 3, 4], sc), (8, [1, 2, 3], sc)],
        [(20, [0, 2, 4], sc), (0, [], sc), (3, [1, -999, 2], sc)],
    )
    check(
        minmax_ops,
        [([3, 1, 4, 2], {'a': 10, 'b': 30, 'c': 20})],
        [
            ((1.5, -2.5, 3.0), {'x': 1}),
            ([], {'a': 1}),
            ([1], {}),
        ],
    )

    with hir_session():
        drive(scalar_ops, [(-5, 3, -1.5, 2.5, 'A', 65)])
        gs = graph_of(scalar_ops)
        for tok in ('IntAbs', 'FloatAbs', 'IntBinary min', 'IntBinary max', 'FloatBinary min', 'FloatBinary max',
                    'Ord', 'Chr'):
            assert tok in gs, (tok, gs)

        drive(all_any_ops, [([1, 2, 3], 5)])
        ga = graph_of(all_any_ops)
        assert 'CallBuiltin all' in ga and 'CallBuiltin any' in ga, ga

        drive(sum_ops, [([1, 2, 3], 10)])
        gsum = graph_of(sum_ops)
        assert 'CallBuiltin sum1' in gsum and 'CallBuiltin sum2' in gsum, gsum

        drive(minmax_ops, [([3, 1, 4, 2], {'a': 10, 'b': 30, 'c': 20})])
        gmm = graph_of(minmax_ops)
        assert 'CallBuiltin min1' in gmm and 'CallBuiltin max_key' in gmm, gmm


def test_wave3_list_sort_and_sorted() -> None:
    """Wave 3B: pure-Python `paal_builtin_list_sort` & `paal_builtin_sorted` (stability, keys, mutation, >32 merge)."""

    def sort_plain(xs):
        ys = list(xs)
        ys.sort()
        return ys

    def sort_rev(xs):
        ys = list(xs)
        ys.sort(reverse=True)
        return ys

    def sort_key_rev(xs, fn, rev):
        ys = list(xs)
        ys.sort(key=fn, reverse=rev)
        return ys

    def sorted_all(it, fn, rev):
        a = sorted(it)
        b = sorted(it, reverse=rev)
        c = sorted(it, key=fn)
        d = sorted(it, key=fn, reverse=rev)
        return (a, b, c, d)

    items_small = [(i % 5, i) for i in range(18)]
    items_big = [(i % 13, i) for i in range(95)]
    nums_big = [(i * 37) % 97 - 40 for i in range(80)]
    floats_big = [float((i * 19) % 53) * 0.5 for i in range(60)]
    strs_big = [f'k{(i * 23) % 41:02d}' for i in range(55)]

    def key_first(pair):
        return pair[0]

    def key_tuple(pair):
        return (pair[0], -pair[1])

    def key_tuple3(pair):
        return (pair[0] % 3, pair[0], -pair[1])

    check(
        sort_plain,
        [(nums_big,), (floats_big,), (strs_big,), ([],), ([42],), (list(range(70)),), (list(range(70, 0, -1)),)],
        [([3, 1, 2],), ([1.5, -0.5, 2.0, 1.5],)],
    )
    check(
        sort_rev,
        [(nums_big,), (floats_big,), (list(range(64)),), ([],)],
        [([1, 3, 2],)],
    )
    check(
        sort_key_rev,
        [
            (items_small, key_first, False),
            (items_small, key_first, True),
            (items_big, key_first, False),
            (items_big, key_first, True),
            (items_big, key_tuple, False),
            (items_big, key_tuple, True),
            (items_big, key_tuple3, False),
            (items_big, key_tuple3, True),
        ],
        [
            ([(1, 'a'), (1, 'b'), (0, 'c'), (1, 'd')], key_first, False),
            ([(1, 'a'), (1, 'b'), (0, 'c'), (1, 'd')], key_first, True),
        ],
    )
    check(
        sorted_all,
        [(items_small, key_first, True), (items_big, key_tuple, True)],
        [(tuple(items_small), key_first, False), lambda: ((x for x in items_small), key_first, True)],
    )

    with hir_session():
        drive(sort_plain, [(nums_big,)])
        assert 'CallBuiltin list_sort ' in graph_of(sort_plain), graph_of(sort_plain)
        drive(sort_key_rev, [(items_big, key_tuple, False)])
        assert 'CallBuiltin list_sort_kr' in graph_of(sort_key_rev), graph_of(sort_key_rev)
        drive(sorted_all, [(items_small, key_first, True)])
        assert 'CallBuiltin sorted1' in graph_of(sorted_all), graph_of(sorted_all)

        # Mutation during sort must raise ValueError and restore items cleanly.
        target: list[int] = [3, 1, 2]

        def mut_key(x: int) -> int:
            target.append(99)
            return x

        def sort_in_place(xs, fn):
            xs.sort(key=fn)

        drive(sort_in_place, [([3, 1, 2], lambda x: x)])
        with pytest.raises(ValueError, match='modified during sort'):
            sort_in_place(target, mut_key)
        assert sorted(target) == [1, 2, 3]
        # Repeated mutation-during-sort must free the mutated `_PyListArray` safely under free-threaded CPython 3.15t.
        for _ in range(64):
            t_mut = [3, 1, 2]
            with pytest.raises(ValueError, match='modified during sort'):
                sort_in_place(t_mut, lambda x, lst=t_mut: (lst.append(99), x)[1])
            assert sorted(t_mut) == [1, 2, 3]

        # Exception raised in key must restore original list cleanly.
        orig = [5, 2, 8, 1]

        def boom_key(x: int) -> int:
            if x == 8:
                raise RuntimeError('key boom')
            return x

        with pytest.raises(RuntimeError, match='key boom'):
            sort_in_place(orig, boom_key)
        assert orig == [5, 2, 8, 1]


def test_frameless_list_clear_and_finalizer_bailout() -> None:
    """Layer 6: `list.clear()` lifts to frameless `CallBuiltin list_clear` (`ll_list_clear_nofin`) with safe bailout."""

    from ... import _rt  # noqa: PLC0415
    from ...utils import dataclasses as pdc  # noqa: PLC0415

    @pdc.dataclass(slots=True)
    @pdc.class_options(no_gc=True, unboxed=True)
    class Pod:
        x: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')

    def clear_lists(a: list, b: list) -> int:
        n = len(a) + len(b)
        a.clear()
        b.clear()
        return n

    class WeirdClear:
        clear = list.clear

    def call_clear_any(obj: object) -> None:
        obj.clear()  # type: ignore[attr-defined]

    del_log: list[int] = []

    class Fin:
        def __init__(self, tag: int) -> None:
            self.tag = tag

        def __del__(self) -> None:
            del_log.append(self.tag)

    ext = object()

    with hir_session():
        drive(clear_lists, [lambda: ([1, 2, 3], [ext, 'a']), lambda: ([], [4, 5])])
        g = graph_of(clear_lists)
        assert 'CallBuiltin list_clear ' in g and 'Generic ' not in g, g
        assert _rt.state_frameless_status(_rt.code_state_addr(clear_lists.__code__)) == 1

        # Hot frameless path: zero deopts on empty, builtin, multi-ref, and POD struct lists (including worker threads
        # where the POD heap type is owned by the main thread).
        d0 = _rt.get_code_state(clear_lists.__code__)['deopts']
        for _ in range(32):
            xs = [1, 2, ext, 'x']
            ys = [ext, ext]
            assert clear_lists(xs, ys) == 6
            assert xs == [] and ys == []
            ps = [Pod(1), Pod(2), Pod(3)]
            qs = [Pod(4)]
            assert clear_lists(ps, qs) == 4
            assert ps == [] and qs == []

        w_errs: list[BaseException] = []

        def _clear_pods_worker() -> None:
            try:
                for _ in range(32):
                    ps = [Pod(i) for i in range(6)]
                    qs = [Pod(99)]
                    assert clear_lists(ps, qs) == 7
                    assert ps == [] and qs == []
            except BaseException as exc:  # noqa: BLE001
                w_errs.append(exc)

        workers = [threading.Thread(target=_clear_pods_worker) for _ in range(2)]
        for t in workers:
            t.start()
        for t in workers:
            t.join()
        assert not w_errs, w_errs[0]
        assert _rt.get_code_state(clear_lists.__code__)['deopts'] == d0

        # Cold finalizer bailout including duplicate `[f, f]` (no external ref) must resume cleanly and fire `__del__`.
        f_dup = Fin(11)
        a_fin = [ext, f_dup, f_dup]
        del f_dup
        b_fin = [Fin(22)]
        assert clear_lists(a_fin, b_fin) == 4
        assert a_fin == [] and b_fin == []
        assert del_log == [11, 22]

        # Non-list receiver borrowing `list.clear` must still raise TypeError.
        drive(call_clear_any, [lambda: ([1, 2],)])
        with pytest.raises(TypeError):
            call_clear_any(WeirdClear())

    check(
        clear_lists,
        [lambda: ([1, 2, 3], [ext, 's']), lambda: ([], [4])],
        [lambda: ([Fin(1)], [Fin(2)])],
    )
