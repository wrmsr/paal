# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Direct entries (paal.hir.lowering.entries, docs/80): a compiled function entered by a compiled caller through a
piece of code of its own that makes its frame - where the runtime made it, after asking eight questions. The frame
is as real as the runtime's: what the callee does, raises, calls and leaves is held to the interpreter here, with
the entry on.
"""
import sys
import threading

import pytest

import paal

from ...testing import wait_jit_idle
from ..testing import check
from ..testing import drive
from ..testing import hir_session


##


_SRC = """
import sys


def total(xs):
    n = 0
    for x in xs:
        n += x
    return n


def picky(xs):
    for x in xs:
        if x < 0:
            raise ValueError(x)
    return len(xs)


def frames(xs):
    for _ in xs:
        pass
    f = sys._getframe()
    return f.f_code.co_name, f.f_back.f_code.co_name, f.f_back.f_lineno, f.f_lineno, sorted(f.f_locals)


def fib(n):
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)


def depth(n):
    if n == 0:
        return 0
    return 1 + depth(n - 1)


class Acc:
    def __init__(self, start):
        self.n = start

    def add_all(self, xs):
        for x in xs:
            self.n += x
        return self.n


def gen(xs):
    for x in xs:
        yield x * 2


def closure(k):
    def inner(xs):
        n = k
        for x in xs:
            n += x
        return n
    return inner


INNER = closure(10)


def many(xs, a, b, c):
    d = [a]
    e = (b, c)
    f = {a: b}
    g = str(c)
    h = d + [e]
    i = len(f)
    j = g * 2
    k = [h, i, j]
    n = 0
    for x in xs:
        n += x
    return n, k


def many_locals(xs, tag):
    return many(xs, tag, [tag], 2.5)


def plain(xs):
    return total(xs) + 1


def twice(xs, ys):
    return total(xs) - total(ys)


def method(a, xs):
    return a.add_all(xs)


def raises(xs):
    return picky(xs)


def caught(xs, base):
    try:
        return base + picky(xs)
    except ValueError as e:
        return base - e.args[0]


def seen(xs):
    return frames(xs)


def recursive(n):
    return fib(n)


def deep(n):
    try:
        return depth(n)
    except RecursionError:
        return 'too deep'


def generated(xs):
    return total(gen(xs))


def enclosed(xs):
    return INNER(xs)
"""


def _ns() -> dict:
    ns: dict = {'__name__': 'paal_hir_direct'}
    exec(compile(_SRC, '<hir-direct>', 'exec'), ns)  # noqa: S102
    return ns


def _session():
    return hir_session(direct_entries=True)


def test_directly_entered_code_is_the_interpreters_on_every_way_out(monkeypatch) -> None:
    from .. import testing

    monkeypatch.setattr(testing, 'hir_session', lambda **kw: hir_session(direct_entries=True, **kw))
    ns = _ns()
    acc = ns['Acc']
    cases: list[tuple[str, list, list]] = [
        ('plain', [([1, 2, 3],)], [([],), ((1.5, 2),), (None,), (['a'],)]),
        ('twice', [([1, 2], [3])], [([], []), ([1], None), ([1.5], [2])]),
        ('method', [lambda: (acc(1), [1, 2])], [lambda: (acc(1.5), [1]), lambda: (acc(0), None), (3, [1])]),
        ('raises', [([1, 2],)], [([1, -2],), (None,), ([1, 'a'],)]),
        ('caught', [([1, 2], 10), ([3, -4], 10)], [([], 2.5), (None, 1)]),
        ('seen', [([1],)], [([],), ('ab',)]),
        ('recursive', [(12,)], [(0,), (1,), (2.5,)]),
        ('generated', [([1, 2],)], [([],), (None,)]),
        ('enclosed', [([1, 2],)], [([],), ([1.5],), (None,)]),
        ('many_locals', [([1, 2], 'a')], [([], 3), (None, 'b'), ([1.5], ())]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)


@pytest.mark.parametrize('name', ['total', 'picky', 'fib'])
def test_a_compiled_function_has_a_direct_entry_and_a_generator_none(name) -> None:
    ns = _ns()
    callers: dict[str, tuple[str, list[tuple]]] = {
        'total': ('plain', [([1, 2, 3],)]), 'picky': ('raises', [([1, 2],)]), 'fib': ('recursive', [(12,)])}
    caller, typical = callers[name]
    with _session():
        drive(ns[caller], typical)
        for _ in range(50):
            ns[caller](*typical[0])
        assert wait_jit_idle()
        assert paal.get_code_state(ns[name])['direct'], paal.get_code_state(ns[name])
        drive(ns['generated'], [([1, 2],)])
        assert not paal.get_code_state(ns['gen'])['direct']
    # (the session over: the entry answers that it is not taken, and the call is made the old way)
    assert ns[caller](*typical[0]) == {'total': 7, 'picky': 2, 'fib': 144}[name]


def test_a_session_without_them_makes_none() -> None:
    ns = _ns()
    with hir_session(direct_entries=False):
        drive(ns['plain'], [([1, 2, 3],)])
        for _ in range(50):
            ns['plain']([1, 2, 3])
        assert wait_jit_idle()
        assert not paal.get_code_state(ns['total'])['direct']


def test_the_frame_a_direct_entry_makes_is_the_one_the_interpreter_makes() -> None:
    ns = _ns()
    seen = ns['seen']
    want = seen([1])
    assert want[:2] == ('frames', 'seen')
    with _session():
        drive(seen, [([1],)])
        for _ in range(50):
            assert seen([1]) == want
        assert wait_jit_idle()
        assert paal.get_code_state(ns['frames'])['direct']
        assert seen([1]) == want and seen([1, 2]) == want


def test_a_traceback_through_directly_entered_frames_is_the_interpreters() -> None:
    ns = _ns()
    raises = ns['raises']

    def frames(fn, *args):
        try:
            fn(*args)
        except ValueError:
            tb = sys.exc_info()[2]
            out = []
            while tb is not None:
                out.append((tb.tb_frame.f_code.co_name, tb.tb_lineno))
                tb = tb.tb_next
            return out[1:]
        raise AssertionError('did not raise')

    want = frames(raises, [1, -2])
    with _session():
        drive(raises, [([1, 2],)])
        for _ in range(50):
            raises([1, 2])
        assert wait_jit_idle()
        assert paal.get_code_state(ns['picky'])['direct']
        assert frames(raises, [1, -2]) == want
    assert [name for name, _ in want] == ['raises', 'picky']


def test_recursion_through_direct_entries_ends_as_the_interpreters_does() -> None:
    ns = _ns()
    deep = ns['deep']
    limit = sys.getrecursionlimit()
    assert deep(50) == 50
    with _session():
        drive(deep, [(50,)])
        for _ in range(50):
            assert deep(50) == 50
        assert wait_jit_idle()
        assert paal.get_code_state(ns['depth'])['direct']
        assert deep(limit // 2) == limit // 2
        assert deep(limit * 3) == 'too deep'
        assert deep(50) == 50  # (the depth given back at every level)


def test_threads_enter_directly_each_on_its_own_bytecode() -> None:
    # a thread other than the main one runs a copy of the bytecode of its own: the entry finds it in the code's
    # table - or, the copy not made yet, leaves the call to the runtime, which makes it
    ns = _ns()
    plain, method, acc = ns['plain'], ns['method'], ns['Acc']
    with _session():
        drive(plain, [([1, 2, 3],)])
        drive(method, [lambda: (acc(1), [1, 2])])
        for _ in range(50):
            plain([1, 2, 3])
        assert wait_jit_idle()
        assert paal.get_code_state(ns['total'])['direct']
        wrong: list = []

        def work(k):
            for i in range(3000):
                if plain([i, k]) != i + k + 1:
                    wrong.append((k, i))
                if method(acc(k), [i]) != i + k:
                    wrong.append((k, i, 'method'))

        threads = [threading.Thread(target=work, args=(k,)) for k in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not wrong, wrong[:5]


def test_a_callee_made_again_is_entered_through_its_new_entry() -> None:
    # the callee's code leaves for the interpreter until it is made again; its callers load the entry at each call
    ns = _ns()
    plain, total = ns['plain'], ns['total']
    with _session():
        drive(plain, [([1, 2, 3],)])
        for _ in range(50):
            plain([1, 2, 3])
        assert wait_jit_idle()
        assert paal.get_code_state(total)['direct']
        for _ in range(40):
            for _ in range(20):
                assert plain([1.5, 2]) == 4.5  # (floats: the callee's int arithmetic leaves, a storm)
            assert wait_jit_idle()
        assert plain([1.5, 2]) == 4.5 and plain([1, 2, 3]) == 7
        assert (paal.get_compiled_metadata(total) or {})['kind'] in ('hir', 'optimized')
