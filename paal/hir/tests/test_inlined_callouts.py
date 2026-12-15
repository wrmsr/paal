"""
Un-inlined call-outs inside spliced bodies, nested splices, and lazy frame materialization:
tracebacks, sys._getframe(), f_locals inspection & mutation, in-body exception handlers,
signals, recursion errors, parameter writes, bool parameters, containers, compares, and deletes.
"""
import signal
import traceback

import pytest

from .. import testing
from ..lifting import lifter
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_CALLOUTS = """
import sys


def leaf_target(x):
    # Cellvar keeps leaf_target un-spliced so call_single always exercises an un-inlined CallKnown call-out.
    _ = lambda: x  # noqa: E731
    total = 0
    for i in range(x):
        total += i
    return total


def kw_target(x, *, scale=2):
    return x * scale


def boom(x):
    for _ in range(1):
        pass
    if x < 0:
        raise ValueError(f'bad:{x}')
    return x + 10


def inspect_frames(depth):
    out = []
    for i in range(1, depth + 1):
        f = sys._getframe(i)
        out.append((f.f_code.co_name, dict(f.f_locals)))
    return out


def mutate_caller_local(target_depth, name, value):
    for _ in range(1):
        pass
    f = sys._getframe(target_depth)
    f.f_locals[name] = value
    return value


class Wrapper:
    def __init__(self, bias):
        self.bias = bias

    def call_single(self, x):
        y = x + self.bias
        return leaf_target(y) + 1

    def call_kw(self, x):
        return kw_target(x, scale=self.bias)

    def call_c(self, items, x):
        items.append(x + self.bias)
        return len(items)

    def call_caught(self, x):
        flag = 0
        try:
            r = boom(x)
            flag = 1
            return r + self.bias
        except ValueError as e:
            return f'caught:{e}:{flag}:{self.bias}'

    def call_finally(self, log, x):
        try:
            return boom(x)
        finally:
            log.append(self.bias)

    def inspect_mid(self, tag):
        local_mid = tag + '_mid'
        return inspect_frames(2)

    def mutate_mid(self, x):
        a = x + 1
        mutate_caller_local(1, 'a', 99)
        return a + self.bias

    def mutate_outer(self, x):
        mutate_caller_local(2, 'k', 77)
        return x + self.bias


class DeepA:
    def __init__(self, b):
        self.b = b

    def step(self, x):
        local_a = x * 2
        return self.b.step(local_a) + 1


class DeepB:
    def __init__(self, bias):
        self.bias = bias

    def step(self, y):
        local_b = y + self.bias
        return boom(local_b)


class DeepCatchA:
    def __init__(self, b):
        self.b = b

    def step(self, x):
        try:
            return self.b.step(x)
        except ValueError as e:
            return f'outer:{e}'


def run_single(w, x):
    return w.call_single(x)


def run_kw(w, x):
    return w.call_kw(x)


def run_c(w, items, x):
    return w.call_c(items, x)


def run_caught(w, x):
    return w.call_caught(x)


def run_finally(w, log, x):
    return w.call_finally(log, x)


def run_inspect(w, tag):
    outer_var = tag + '_outer'
    return w.inspect_mid(tag), outer_var


def run_mutate_mid(w, x):
    return w.mutate_mid(x)


def run_mutate_outer(w, x):
    k = 10
    r = w.mutate_outer(x)
    return r, k


def run_deep(a, x):
    return a.step(x)


def run_deep_catch(a, x):
    return a.step(x)
"""


def _ns(src: str = _CALLOUTS, name: str = 'paal_hir_callouts') -> dict:
    ns: dict = {'__name__': name}
    exec(compile(src, f'<{name}>', 'exec'), ns)  # noqa: S102
    return ns


def _tb_entries(fn, *args) -> list[tuple[str, int | None]]:
    try:
        fn(*args)
    except ValueError as exc:
        return [(f.name, f.lineno) for f in traceback.extract_tb(exc.__traceback__) if f.name != '_tb_entries']
    raise AssertionError('did not raise')


def test_in_body_callouts_match_interpreter_on_every_way_out(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    monkeypatch.setattr(lifter, 'MAX_UNCONDITIONAL_CALLOUTS', 6)
    ns = _ns()
    w, da, db, dca = ns['Wrapper'], ns['DeepA'], ns['DeepB'], ns['DeepCatchA']
    cases: list[tuple[str, list, list]] = [
        ('run_single', [(w(2), 3)], [(w(1), 0), (w(0), 5)]),
        ('run_kw', [(w(3), 4)], [(w(2), 5), (w(0), 1)]),
        ('run_c', [lambda: (w(2), [1], 3)], [lambda: (w(5), [], 0)]),
        ('run_caught', [(w(2), 3), (w(2), -1)], [(w(4), -5), (w(1), 0)]),
        ('run_finally', [lambda: (w(7), [], 2), lambda: (w(7), [], -1)], [lambda: (w(3), [], -2)]),
        ('run_deep', [(da(db(1)), 3)], [(da(db(1)), -5), (da(db(-20)), 1)]),
        ('run_deep_catch', [(dca(db(1)), 3), (dca(db(1)), -5)], [(dca(db(-10)), 2)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)


def test_in_body_callouts_are_actually_spliced(monkeypatch) -> None:
    monkeypatch.setattr(lifter, 'MAX_UNCONDITIONAL_CALLOUTS', 6)
    ns = _ns()
    w, da, db = ns['Wrapper'], ns['DeepA'], ns['DeepB']
    with hir_session():
        drive(ns['run_single'], [(w(2), 3)])
        g_single = graph_of(ns['run_single'])
        assert ' in call_single@' in g_single and 'CallKnown' in g_single, g_single

        drive(ns['run_kw'], [(w(3), 4)])
        g_kw = graph_of(ns['run_kw'])
        assert (
            'GuardFunction Wrapper.call_kw' in g_kw and
            'GuardFunction kw_target' in g_kw and
            'CallKnown' not in g_kw
        ), g_kw

        drive(ns['run_deep'], [(da(db(1)), 3)])
        g_deep = graph_of(ns['run_deep'])
        assert ' in step@' in g_deep and g_deep.count('GuardFunction') >= 2, g_deep


def test_tracebacks_through_spliced_callouts_match_cpython(monkeypatch) -> None:
    monkeypatch.setattr(lifter, 'MAX_UNCONDITIONAL_CALLOUTS', 6)
    ns = _ns()
    da, db = ns['DeepA'], ns['DeepB']
    run_deep = ns['run_deep']
    a = da(db(-20))
    want = _tb_entries(run_deep, a, 2)
    assert [name for name, _ in want] == ['run_deep', 'step', 'step', 'boom']
    with hir_session():
        drive(run_deep, [(da(db(1)), 3)])
        assert ' in step@' in graph_of(run_deep)
        got = _tb_entries(run_deep, a, 2)
        assert got == want


def test_getframe_and_f_locals_inspection_and_mutation(monkeypatch) -> None:
    monkeypatch.setattr(lifter, 'MAX_UNCONDITIONAL_CALLOUTS', 6)
    ns = _ns()
    w = ns['Wrapper']
    run_inspect = ns['run_inspect']
    run_mutate_mid = ns['run_mutate_mid']
    run_mutate_outer = ns['run_mutate_outer']
    inst = w(1)
    want_inspect = run_inspect(inst, 'hi')
    want_mid = run_mutate_mid(w(5), 10)
    want_outer = run_mutate_outer(w(5), 10)
    assert want_mid == 104
    assert want_outer == (15, 77)
    with hir_session():
        drive(run_inspect, [(inst, 'hi')])
        assert ' in inspect_mid@' in graph_of(run_inspect)
        assert run_inspect(inst, 'hi') == want_inspect

        drive(run_mutate_mid, [(w(5), 10)])
        assert ' in mutate_mid@' in graph_of(run_mutate_mid)
        assert run_mutate_mid(w(5), 10) == want_mid

        drive(run_mutate_outer, [(w(5), 10)])
        assert ' in mutate_outer@' in graph_of(run_mutate_outer)
        assert run_mutate_outer(w(5), 10) == want_outer


def test_signal_during_in_body_callout_caught_by_in_body_handler(monkeypatch) -> None:
    if not hasattr(signal, 'SIGUSR1'):
        pytest.skip('no SIGUSR1')
    monkeypatch.setattr(lifter, 'MAX_UNCONDITIONAL_CALLOUTS', 6)
    src = """
import signal


def trigger(fire):
    for _ in range(1):
        pass
    if fire:
        signal.raise_signal(signal.SIGUSR1)
    return 42


def inner(fire):
    try:
        return trigger(fire)
    except RuntimeError as e:
        return f'sig:{e}'


def outer(fire):
    return inner(fire)
"""
    ns = _ns(src, 'paal_hir_callout_sig')
    outer = ns['outer']
    old = signal.getsignal(signal.SIGUSR1)

    def handler(signum, frame):
        raise RuntimeError('usr1')

    signal.signal(signal.SIGUSR1, handler)
    try:
        assert outer(False) == 42
        assert outer(True) == 'sig:usr1'
        with hir_session():
            drive(outer, [(False,)])
            assert ' in inner@' in graph_of(outer)
            assert outer(True) == 'sig:usr1'
            assert outer(False) == 42
    finally:
        signal.signal(signal.SIGUSR1, old)


def test_in_body_ops_compare_container_leaf_delete_params_bools_and_props(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    monkeypatch.setattr(lifter, 'MAX_UNCONDITIONAL_CALLOUTS', 6)
    src = """
G_VAL = 10


class Box:
    def __init__(self, x):
        self.x = x

    def __eq__(self, other):
        if isinstance(other, Box):
            return self.x == other.x
        return False


class Cache:
    def __init__(self):
        self.v = 1

    def clear_v(self):
        del self.v
        return 1

    @property
    def val(self):
        # Cellvar keeps val un-spliced so read_val exercises an un-inlined CallGetter call-out.
        _ = lambda: self  # noqa: E731
        return self.v

    def read_val(self):
        return self.val + 1


def cmp_body(a, b):
    if a == b:
        return a == b
    return a != b


def containers_body(a, b):
    t0 = ()
    t = (a, b)
    lst = [a, b]
    d = {a: b}
    return len(t0) + len(t) + len(lst) + len(d)


def containers_body2(a, b):
    s = {a}
    fs = f'{a}:{b}'
    return len(s) + len(fs)


def leaf_body(d, k, v):
    hit = k in d
    d[k] = v
    del d[k]
    return hit


def param_write_body(x, flag):
    if flag is True:
        x = x + 1
    elif not flag:
        x = x + 2
    return x


def run_cmp(a, b):
    return cmp_body(a, b)


def run_containers(a, b):
    return containers_body(a, b)


def run_containers2(a, b):
    return containers_body2(a, b)


def run_leaf(d, k, v):
    return leaf_body(d, k, v)


def run_delete(c):
    return c.clear_v()


def run_prop(c):
    return c.read_val()


def run_param_bool(x, n):
    return param_write_body(x, n > 0)
"""
    ns = _ns(src, 'paal_hir_callout_ops')
    box, cache = ns['Box'], ns['Cache']
    cases: list[tuple[str, list, list]] = [
        ('run_cmp', [(box(1), box(1)), (box(1), box(2))], [(box(3), 'x')]),
        ('run_containers', [('a', 'b')], [('x', 1), ([1], 'unhashable')]),
        ('run_containers2', [('a', 'b')], [('x', 1), ([1], 'unhashable')]),
        ('run_leaf', [lambda: ({'a': 1}, 'a', 2), lambda: ({}, 'b', 3)], [lambda: ({}, [], 1)]),
        ('run_delete', [lambda: (cache(),)], [lambda: (cache(),)]),
        ('run_prop', [lambda: (cache(),)], []),
        ('run_param_bool', [(5, 1), (5, -1)], [(0, 0), (10, 3)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)

    with hir_session():
        drive(ns['run_cmp'], [(box(1), box(1)), (box(1), box(2))])
        assert ' in cmp_body@' in graph_of(ns['run_cmp']) and 'Compare' in graph_of(ns['run_cmp'])
        drive(ns['run_containers'], [('a', 'b')])
        g_c = graph_of(ns['run_containers'])
        assert ' in containers_body@' in g_c and 'MakeContainer' in g_c and 'Const <tuple' in g_c, g_c
        drive(ns['run_containers2'], [('a', 'b')])
        g_c2 = graph_of(ns['run_containers2'])
        assert ' in containers_body2@' in g_c2 and 'MakeContainer' in g_c2, g_c2
        drive(ns['run_leaf'], [lambda: ({'a': 1}, 'a', 2)])
        g_leaf = graph_of(ns['run_leaf'])
        assert ' in leaf_body@' in g_leaf and 'Contains' in g_leaf and 'Leaf' in g_leaf, g_leaf
        drive(ns['run_delete'], [lambda: (cache(),)])
        assert ' in clear_v@' in graph_of(ns['run_delete']) and 'DeleteField' in graph_of(ns['run_delete'])
        drive(ns['run_prop'], [lambda: (cache(),)])
        assert ' in read_val@' in graph_of(ns['run_prop']) and 'CallGetter' in graph_of(ns['run_prop'])
        drive(ns['run_param_bool'], [(5, 1), (5, -1)])
        g_pb = graph_of(ns['run_param_bool'])
        assert 'GuardFunction param_write_body' in g_pb and 'CallKnown' not in g_pb, g_pb


def test_pure_builtin_ops_in_bodies_and_hash_collision_soundness(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    src = """
import collections


ALLOWED = frozenset({'a', 'b', 'c'})


class BadKey:
    def __init__(self, h, match=False, boom=False):
        self.h = h
        self.match = match
        self.boom = boom

    def __hash__(self):
        return self.h

    def __eq__(self, other):
        if self.boom:
            raise RuntimeError('eq boom')
        return self.match


def poll_deque(dq):
    if not dq:
        return None
    return dq.popleft()


def dict_lookup(d, k):
    return d[k]


def dict_has(d, k):
    return k in d


def str_has(s, sub):
    return sub not in s


def fset_has(k):
    return k in ALLOWED


def len_in_body(xs):
    return len(xs) + 1


def use_poll(dq):
    return poll_deque(dq)


def use_dict_lookup(d, k):
    return dict_lookup(d, k)


def use_dict_has(d, k):
    return dict_has(d, k)


def use_str_has(s, sub):
    return str_has(s, sub)


def use_fset_has(k):
    return fset_has(k)


def use_len(xs):
    return len_in_body(xs)
"""
    ns = _ns(src, 'paal_hir_pure_builtins')
    import collections
    bad_key = ns['BadKey']
    dq = collections.deque
    cases: list[tuple[str, list, list]] = [
        ('use_poll', [lambda: (dq(),), lambda: (dq([1, 2]),)], [lambda: (dq(['x']),)]),
        (
            'use_dict_lookup',
            [({'a': 1, 'b': 2}, 'a'), ({int: 10, str: 20}, int)],
            [
                ({'a': 1}, 'missing'),
                ({bad_key(hash('a'), match=True): 99}, 'a'),
                ({bad_key(hash('a'), boom=True): 99}, 'a'),
                ({bad_key(hash(int), match=True): 77}, int),
                ({}, 'a'),
            ],
        ),
        (
            'use_dict_has',
            [({'a': 1}, 'a'), ({'a': 1}, 'z'), ({int: 1}, int), ({int: 1}, str)],
            [
                ({bad_key(hash('a'), match=True): 99}, 'a'),
                ({bad_key(hash('a'), boom=True): 99}, 'a'),
                ({}, 'a'),
            ],
        ),
        ('use_str_has', [('hello', '\n'), ('a\nb', '\n')], [('x', 'x')]),
        ('use_fset_has', [('a',), ('z',)], [(1,), (None,)]),
        ('use_len', [([1, 2],), ('abc',), ({'a': 1},), ({1, 2, 3},)], [(dq([1, 2]),), ((),)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)

    ns = _ns(src, 'paal_hir_pure_builtins_shape')
    with hir_session():
        drive(ns['dict_lookup'], [({'a': 1}, 'a')])
        drive(ns['str_has'], [('hello', '\n')])
        drive(ns['fset_has'], [('a',)])
        drive(ns['len_in_body'], [([1, 2],)])
        drive(ns['use_poll'], [lambda: (dq(),), lambda: (dq([1, 2]),)])
        g_poll = graph_of(ns['use_poll'])
        assert ' in poll_deque@' in g_poll and 'Truth deque' in g_poll, g_poll

        drive(ns['use_dict_lookup'], [({'a': 1}, 'a')])
        g_dl = graph_of(ns['use_dict_lookup'])
        assert ' in dict_lookup@' in g_dl and 'DictItem' in g_dl, g_dl

        drive(ns['use_str_has'], [('hello', '\n')])
        g_sh = graph_of(ns['use_str_has'])
        assert ' in str_has@' in g_sh and 'Contains not ' in g_sh, g_sh

        drive(ns['use_fset_has'], [('a',)])
        g_fs = graph_of(ns['use_fset_has'])
        assert ' in fset_has@' in g_fs and 'Contains frozenset' in g_fs, g_fs

        drive(ns['use_len'], [([1, 2],)])
        g_len = graph_of(ns['use_len'])
        assert 'GuardFunction len_in_body' in g_len and 'Length' in g_len and 'CallKnown' not in g_len, g_len


def test_recursion_error_in_spliced_callout() -> None:
    import sys

    src = """
def rec(n):
    return helper(n)


def helper(n):
    if n <= 0:
        return 0
    return rec(n - 1) + 1
"""
    ns = _ns(src, 'paal_hir_callout_rec')
    rec = ns['rec']
    with hir_session():
        drive(rec, [(3,)])
        assert rec(5) == 5
        with pytest.raises(RecursionError):
            rec(sys.getrecursionlimit() + 500)
        assert rec(4) == 4


def test_context_sensitive_polymorphic_wrapper_monomorphizes() -> None:
    # PartTransform.__call__ pattern: a shared wrapper calling self._transform(x) becomes monomorphic at each call site
    src = """
class Base:
    def __call__(self, x):
        return self._transform(x)


class Double(Base):
    def _transform(self, x):
        return x * 2


class Inc(Base):
    def _transform(self, x):
        return x + 1


def pipeline(d, inc, x):
    return inc(d(x))
"""
    ns = _ns(src, 'paal_hir_callout_poly')
    d, inc, pipeline = ns['Double'](), ns['Inc'](), ns['pipeline']
    with hir_session():
        # Warm Base.__call__ polymorphically on both subclasses first!
        for _ in range(50):
            d(3)
            inc(3)
        drive(pipeline, [(d, inc, 5)])
        graph = graph_of(pipeline)
        assert pipeline(d, inc, 5) == 11
        # Both Base.__call__ AND each subclass's _transform are spliced completely — ZERO Call ops left!
        assert 'Call' not in graph, graph


def test_observed_call_and_phi_receiver_never_splice_null_as_self() -> None:
    # Regression for `_seljmp` SIGSEGV: when `observed=True`, `Release` reloads `[callee, NULL, arg0]` as
    # `LoadStack 0 / 1 / 2`. `_splice_profiled_call` / `Inliner.call` must not treat a `LoadStack` or `Phi`
    # receiver as a guaranteed non-null `self` (which passed NULL as arg0 to a 2-arg function with a default!).
    import sys

    src = """
class Inner:
    def __init__(self, tag):
        self.tag = tag


class Outer:
    def __init__(self, inner):
        self.inner = inner


def check_cond(cond, msg=''):
    if not cond:
        raise ValueError(msg or 'bad')
    return 1


def inspect_caller():
    return sys._getframe(1)


def observed_caller(o, do_inspect):
    if do_inspect:
        inspect_caller()
    # LOAD_GLOBAL check_cond + NULL sits across Release(o.inner) when observed=True.
    return check_cond(o.inner.tag == 7)


def sibling_guard_nonnull(flag):
    if flag:
        x = 10
        a = x
    else:
        a = 0
    if not flag:
        return x  # UnboundLocalError when flag is False!
    return a
"""
    ns = _ns(src, 'paal_hir_observed_null_recv')
    ns['sys'] = sys
    check_cond = ns['check_cond']
    observed_caller = ns['observed_caller']
    sibling_guard_nonnull = ns['sibling_guard_nonnull']
    o_ok = ns['Outer'](ns['Inner'](7))
    o_bad = ns['Outer'](ns['Inner'](8))

    with hir_session():
        # Give `check_cond`'s TO_BOOL polymorphic (bool, int) receivers so dereferencing NULL would SIGSEGV.
        drive(check_cond, [(True,), (1,)])
        # Trigger `observed=True` on `observed_caller` via frame inspection, then run the check_cond path.
        drive(observed_caller, [(o_ok, False)])
        for _ in range(80):
            assert observed_caller(o_ok, True) == 1
        drive(observed_caller, [(o_ok, False)])
        assert observed_caller(o_ok, False) == 1
        with pytest.raises(ValueError, match='bad'):
            observed_caller(o_bad, False)

        # Sibling GuardNonNull must not leak `seen_nonnull` across dominator subtrees.
        drive(sibling_guard_nonnull, [(True,)])
        assert sibling_guard_nonnull(True) == 10
        with pytest.raises(UnboundLocalError):
            sibling_guard_nonnull(False)
