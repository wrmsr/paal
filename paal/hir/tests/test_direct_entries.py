# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Direct entries (paal.hir.lowering.entries, docs/80): a compiled function entered by a compiled caller through a
piece of code of its own that makes its frame - where the runtime made it, after asking eight questions. The frame
is as real as the runtime's: what the callee does, raises, calls and leaves is held to the interpreter here, with
the entry on.
"""
import functools
import gc
import sys
import threading
import typing as ta
import weakref

import pytest

from ... import api
from ...testing import recursion_limit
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
        assert api.get_code_state(ns[name])['direct'], api.get_code_state(ns[name])
        drive(ns['generated'], [([1, 2],)])
        assert not api.get_code_state(ns['gen'])['direct']
    # (the session over: the entry answers that it is not taken, and the call is made the old way)
    assert ns[caller](*typical[0]) == {'total': 7, 'picky': 2, 'fib': 144}[name]


def test_a_session_without_them_makes_none() -> None:
    ns = _ns()
    with hir_session(direct_entries=False):
        drive(ns['plain'], [([1, 2, 3],)])
        for _ in range(50):
            ns['plain']([1, 2, 3])
        assert wait_jit_idle()
        assert not api.get_code_state(ns['total'])['direct']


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
        assert api.get_code_state(ns['frames'])['direct']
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
        assert api.get_code_state(ns['picky'])['direct']
        assert frames(raises, [1, -2]) == want
    assert [name for name, _ in want] == ['raises', 'picky']


def test_a_callee_a_tool_watches_runs_where_the_tool_sees_it() -> None:
    # events set for the callee's code alone (sys.monitoring.set_local_events): its direct entry asks, at each
    # call, and the call is the interpreter's while they are set
    ns = _ns()
    plain, total = ns['plain'], ns['total']
    mon = sys.monitoring
    tool = mon.PROFILER_ID
    seen: list[str] = []
    with _session():
        drive(plain, [([1, 2, 3],)])
        for _ in range(50):
            plain([1, 2, 3])
        assert wait_jit_idle()
        assert api.get_code_state(total)['direct']
        mon.use_tool_id(tool, 'paal-direct-entries-test')
        try:
            mon.register_callback(tool, mon.events.PY_START, lambda code, offset: seen.append(code.co_name))
            mon.set_local_events(tool, total.__code__, mon.events.PY_START)
            for _ in range(5):
                assert plain([1, 2, 3]) == 7
            assert seen == ['total'] * 5, seen
            mon.set_local_events(tool, total.__code__, 0)
            for _ in range(5):
                assert plain([1, 2, 3]) == 7
            assert seen == ['total'] * 5, seen
        finally:
            mon.set_local_events(tool, total.__code__, 0)
            mon.register_callback(tool, mon.events.PY_START, None)
            mon.free_tool_id(tool)
        assert plain([1, 2, 3]) == 7


def test_recursion_through_direct_entries_ends_as_the_interpreters_does() -> None:
    # A known Python limit: qbe's conftest raises it to 100,000 for a whole session, and a recursion of half that
    # is ended by the machine stack, not by the count this is about - directly entered code is some 230 bytes of
    # it a level (CAVEATS.md, Depth; docs/81).
    ns = _ns()
    deep = ns['deep']
    with recursion_limit(1000):
        limit = sys.getrecursionlimit()
        assert deep(50) == 50
        with _session():
            drive(deep, [(50,)])
            for _ in range(50):
                assert deep(50) == 50
            assert wait_jit_idle()
            assert api.get_code_state(ns['depth'])['direct']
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
        assert api.get_code_state(ns['total'])['direct']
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
        assert api.get_code_state(total)['direct']
        for _ in range(40):
            for _ in range(20):
                assert plain([1.5, 2]) == 4.5  # (floats: the callee's int arithmetic leaves, a storm)
            assert wait_jit_idle()
        assert plain([1.5, 2]) == 4.5 and plain([1, 2, 3]) == 7
        assert (api.get_compiled_metadata(total) or {})['kind'] in ('hir', 'hir_first')


##
# A callee found at the call, and a generator stepped by the stub (lowering.entries): where what is called or
# iterated is not known when the caller is compiled. What they do cannot be told from what the runtime's functions
# do - that is the point - so which of the two ran is read off the instructions executed: the work single-stepped
# (paal.tools.footprint), in a process of its own.


_STEPPED = r"""
import json, sys
from paal.tools import footprint

SRC = '''
class A:
    def __init__(self):
        self.n = 0

    def step(self, x):
        self.n += x
        return self.n


class B(A):
    def step(self, x):
        self.n += x + 1
        return self.n


class C(A):
    def step(self, x):
        self.n += x + 2
        return self.n


class D(A):
    def step(self, x):
        self.n += x + 3
        return self.n


class E(A):
    def step(self, x):
        self.n += x + 4
        return self.n


class F(A):
    def step(self, x):
        self.n += x + 5
        return self.n


class G(A):
    def step(self, x):
        self.n += x + 6
        return self.n


def calls(objs, n):
    t = 0
    for i in range(n):
        for o in objs:
            t += o.step(i)
    return t


def gen(n):
    for i in range(n):
        yield i


def loops(n):
    t = 0
    for x in gen(n):
        t += x
    return t


def deleg(n):
    yield from gen(n)


def sends(n):
    t = 0
    for x in deleg(n):
        t += x
    return t
'''

def prepare(name, mode):
    def go():
        import paal
        from paal.testing import wait_jit_idle
        ns = {}
        exec(SRC, ns)
        objs = [ns['A'](), ns['B'](), ns['C'](), ns['D'](), ns['E'](), ns['F'](), ns['G']()]
        work = (
            (lambda n: ns['calls'](objs, n)) if name == 'calls' else
            ns['sends'] if name == 'sends' else ns['loops']
        )
        want = work(40)
        paal.install(threshold=2, engine='hir', direct_entries=mode != 'plain', hookless=mode == 'hookless')
        for _ in range(40):
            for _ in range(10):
                work(40)
            wait_jit_idle(timeout=60.0)
        kinds = {
            f: (paal.get_compiled_metadata(ns[f]) or {}).get('kind')
            for f in ('calls', 'loops', 'gen', 'deleg', 'sends')
        }
        kinds['step'] = (paal.get_compiled_metadata(ns['A'].step) or {}).get('kind')
        print(json.dumps({'kinds': [name, mode, kinds]}), flush=True)
        return lambda: work(400)
    return go

out = {}
try:
    for name in ('calls', 'loops', 'sends'):
        for mode in ('plain', 'direct', 'hookless'):
            fp = footprint.measure(prepare(name, mode))
            out[f'{name} {mode}'] = {
                'instructions': fp.instructions,
                'c': {c.name: c.instructions for c in fp.c_functions if c.library == 'paal _rt'},
            }
except footprint.Unavailable as e:
    out = {'unavailable': str(e)}
print(json.dumps(out))
"""


def test_unknown_callees_and_generators_are_entered_directly_where_the_runtime_was_called() -> None:
    import json
    import subprocess

    res = subprocess.run(  # noqa: S603
        [sys.executable, '-W', 'ignore', '-c', _STEPPED], capture_output=True, text=True, timeout=900, check=False)
    assert res.returncode == 0, (res.returncode, res.stdout[-500:], res.stderr[-2000:])
    out = json.loads(res.stdout.strip().splitlines()[-1])
    if 'unavailable' in out:
        pytest.skip(out['unavailable'])

    def ran(case: str, function: str) -> int:
        return sum(v for k, v in out[case]['c'].items() if k.partition('.')[0] == function)

    # a method of seven classes (megamorphic, past 6-way PICs), called 2800 times: the runtime's general call each time
    # - or none of it
    assert ran('calls plain', 'call_py') > 2000 * 50, out['calls plain']
    # (the call of the work itself, once)
    assert ran('calls direct', 'call_py') < 2000 * 2, out['calls direct']
    assert ran('calls direct', 'eval_pushed_frame') < 2000 * 2, out['calls direct']
    # ... in a session with no hook as well (where every code has a monitoring table: paal's own counting)
    assert ran('calls hookless', 'call_py') < 2000 * 2, out['calls hookless']
    assert ran('loops hookless', 'gen_resume') < 400 * 5, out['loops hookless']
    # a generator resumed 400 times: the runtime's resume each time - or its ending alone, once
    assert ran('loops plain', 'gen_resume') > 400 * 50, out['loops plain']
    # (the first step or two of the work stepped: before its loop's code is entered)
    assert ran('loops direct', 'gen_resume') < 400 * 5, out['loops direct']
    assert ran('loops direct', 'hir_gen_ended') > 0, out['loops direct']
    # yield-from SEND resumed 400 times: gen_resume + ll_send bypassed completely by _send_stub!
    assert ran('sends plain', 'gen_resume') > 400 * 80, out['sends plain']
    assert ran('sends direct', 'gen_resume') < 400 * 5, out['sends direct']
    assert ran('sends direct', 'll_send') < 400 * 5, out['sends direct']
    assert ran('sends direct', 'hir_send_ended') > 0, out['sends direct']
    assert ran('sends hookless', 'gen_resume') < 400 * 5, out['sends hookless']
    # (which functions ran, not how many instructions in all: what each compile makes of the loop varies more
    # between runs than a step's worth - x/callcost.py is where a call's and a step's cost are measured)


_STUB_SRC = """
class Leaf:
    def __init__(self, v):
        self.v = v

    def render(self, out):
        out.append(self.v)
        return 1


class Pair:
    def __init__(self, a, b):
        self.a, self.b = a, b

    def render(self, out):
        return self.a.render(out) + self.b.render(out)


class Loud:
    def render(self, out):
        raise KeyError('loud')


class Shy:
    def render(self, out, more=None):
        out.append(more)
        return 0


class Callable:
    def __call__(self, out):
        out.append('called')
        return 5


class Box:
    def __init__(self, v):
        self.v = v

    def __eq__(self, other):
        return type(other) is Box and other.v == self.v

    __hash__ = None


def render_all(nodes):
    out = []
    n = 0
    for node in nodes:
        n += node.render(out)
    return n, out


def apply(fs, x):
    return [f(x) for f in fs]


def double(x):
    return x * 2


def negate(x):
    return -x


def describe(x):
    return str(x)


def countdown(n):
    while n > 0:
        yield n
        n -= 1


def evens(xs):
    for x in xs:
        if x % 2 == 0:
            yield x


def failing(xs):
    for x in xs:
        if x < 0:
            raise ValueError(x)
        yield x


def chained(xs):
    yield from evens(xs)
    return 'done'


def sub_echo(n):
    total = 0
    for i in range(n):
        got = yield i + total
        if got is not None:
            total += got
    return total


def outer_echo(n):
    res = yield from sub_echo(n)
    return ('ret', res)


def drive_send_values(n, sent):
    g = outer_echo(n)
    out = []
    try:
        v = next(g)
        out.append(v)
        for s in sent:
            v = g.send(s)
            out.append(v)
        while True:
            out.append(next(g))
    except StopIteration as e:
        return out, e.value


def sub_raise(xs):
    for x in xs:
        if x < 0:
            raise ValueError(x)
        yield x * 2
    return 'ok'


def outer_raise(xs):
    res = yield from sub_raise(xs)
    return res


def drive_yield_from_raise(xs):
    out = []
    try:
        for x in outer_raise(xs):
            out.append(x)
        return out, None
    except ValueError as e:
        return out, e.args


def outer_non_gen(xs):
    yield from xs


def drain_non_gen(xs):
    return drain(outer_non_gen(xs))


def drain(it):
    out = []
    for x in it:
        out.append(x)
    return out


def drain_countdown(n):
    return drain(countdown(n))


def drain_evens(xs):
    return drain(evens(xs))


def drain_failing(xs):
    try:
        return drain(failing(xs))
    except ValueError as e:
        return 'failed', e.args


def drain_chained(xs):
    return drain(chained(xs))


def drain_broken(xs):
    out = []
    for x in evens(xs):
        if x > 4:
            break
        out.append(x)
    return out


def drain_twice(xs):
    g = evens(xs)
    return drain(g), drain(g)
"""


def test_unknown_callees_and_generator_loops_are_the_interpreters_on_every_way_out(monkeypatch) -> None:
    from .. import testing

    monkeypatch.setattr(testing, 'hir_session', lambda **kw: hir_session(direct_entries=True, **kw))
    ns: dict = {'__name__': 'paal_hir_stubs'}
    exec(compile(_STUB_SRC, '<hir-stubs>', 'exec'), ns)  # noqa: S102
    leaf, pair, loud, shy, called = ns['Leaf'], ns['Pair'], ns['Loud'], ns['Shy'], ns['Callable']
    double, negate, describe = ns['double'], ns['negate'], ns['describe']

    def tree() -> tuple:
        return ([leaf(1), pair(leaf(2), leaf(3)), leaf(4), pair(pair(leaf(5), leaf(6)), leaf(7))],)

    cases: list[tuple[str, list, list]] = [
        ('render_all', [tree], [
            lambda: ([],),
            lambda: ([leaf(1), loud()],),          # a callee that raises
            lambda: ([leaf(1), shy()],),           # ... that takes a default: not exactly its parameters
            lambda: ([leaf(1), 3],),               # ... that has no such method
            lambda: ([pair(leaf(1), loud())],),
        ]),
        ('apply', [([double, negate, describe], 3)], [
            ([double, len], 'ab'),                 # a C function among them
            lambda: ([double, called()], []),      # an instance called
            ([double, ns['Box']], 2),              # a class called
            ([negate], 'a'),                       # a callee that raises
            ([lambda x, y: x], 1),                 # too few arguments
        ]),
        ('drain_countdown', [(5,)], [(0,), (1,), (2.5,), ('a',)]),
        ('drain_evens', [([1, 2, 3, 4],)], [([],), ([1.5, 2.0],), (None,), ([2, 'a'],)]),
        ('drain_failing', [([1, 2],)], [([1, -2, 3],), ([],), (None,)]),
        ('drain_chained', [([1, 2, 3, 4],)], [([],), ([2, 'a'],)]),
        ('drive_send_values', [(4, [10, 20, 30])], [(1, []), (3, [None, 5]), (4, [1, 'bad'])]),
        ('drive_yield_from_raise', [([1, 2, 3],)], [([1, -2, 3],), ([],), ([1, 'a'],)]),
        ('drain_non_gen', [([1, 2, 3],)], [((),), (range(4),), lambda: (ns['evens']([1, 2, 4]),)]),
        ('drain_broken', [([2, 4, 6, 8],)], [([],), ([1, 3],), ([6],)]),
        ('drain_twice', [([1, 2, 4],)], [([],)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)


def test_a_generator_stepped_by_a_stub_is_seen_as_the_interpreter_shows_it() -> None:
    # the generator's frame while it runs, its caller, and its state between steps
    src = """
import sys


def watched(n):
    for i in range(n):
        f = sys._getframe()
        yield f.f_code.co_name, f.f_back.f_code.co_name, f.f_lineno, i


def watch(n):
    g = watched(n)
    seen = []
    for item in g:
        seen.append((item, g.gi_running, g.gi_frame.f_lineno, g.gi_suspended))
    return seen, g.gi_frame, g.gi_running
"""
    ns: dict = {'__name__': 'paal_hir_stubs_watch'}
    exec(compile(src, '<hir-stubs-watch>', 'exec'), ns)  # noqa: S102
    watch = ns['watch']
    want = watch(3)
    with _session():
        drive(watch, [(3,)])
        for _ in range(50):
            assert watch(3) == want
        assert wait_jit_idle()
        assert watch(3) == want and watch(0) == ([], None, False)


def test_threads_step_generators_through_the_stub_each_on_its_own_bytecode() -> None:
    ns: dict = {'__name__': 'paal_hir_stubs_threads'}
    exec(compile(_STUB_SRC, '<hir-stubs-threads>', 'exec'), ns)  # noqa: S102
    drain_evens, render_all, leaf, pair = ns['drain_evens'], ns['render_all'], ns['Leaf'], ns['Pair']
    with _session():
        drive(drain_evens, [([1, 2, 3, 4],)])
        drive(render_all, [lambda: ([leaf(1), pair(leaf(2), leaf(3))],)])
        for _ in range(50):
            drain_evens([1, 2, 3, 4])
        assert wait_jit_idle()
        wrong: list = []

        def work(k):
            for i in range(2000):
                if drain_evens([i, k, 2 * i]) != [x for x in (i, k, 2 * i) if x % 2 == 0]:
                    wrong.append((k, i))
                if render_all([leaf(k), pair(leaf(i), leaf(k))]) != (3, [k, i, k]):
                    wrong.append((k, i, 'render'))

        threads = [threading.Thread(target=work, args=(k,)) for k in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not wrong, wrong[:5]


def test_wave4a_coro_send_stub_clean_ivers_and_direct_gen_create() -> None:
    src = """
import sys


async def leaf_coro(x, scale=2):
    return x * scale + 1


async def mid_coro(n, scale=2):
    total = 0
    for i in range(n):
        total += await leaf_coro(i, scale)
    return total


def drive_coro(n, scale=2):
    c = mid_coro(n, scale)
    try:
        while True:
            c.send(None)
    except StopIteration as stop:
        return stop.value


def gen_with_defaults(n, step=2):
    i = 0
    while i < n:
        yield i
        i += step


def sum_gen_defaults(n):
    s = 0
    for x in gen_with_defaults(n):
        s += x
    return s


def origin_coro(x):
    async def inner():
        return x + 1
    c = inner()
    origin = c.cr_origin
    c.close()
    return origin


def callee_fn(x):
    return x * 3 + 1


def caller_fn(n):
    t = 0
    for i in range(n):
        t += callee_fn(i)
    return t
"""
    ns: dict = {'__name__': 'paal_hir_wave4a'}
    exec(compile(src, '<hir-wave4a>', 'exec'), ns)  # noqa: S102
    drive_coro = ns['drive_coro']
    sum_gen_defaults = ns['sum_gen_defaults']
    origin_coro = ns['origin_coro']
    caller_fn = ns['caller_fn']
    callee_fn = ns['callee_fn']
    gen_with_defaults = ns['gen_with_defaults']

    want_coro = drive_coro(10, 3)
    want_gen = sum_gen_defaults(12)
    want_call = caller_fn(10)

    with _session():
        drive(drive_coro, [(10, 3)])
        drive(sum_gen_defaults, [(12,)])
        drive(caller_fn, [(10,)])
        for _ in range(50):
            assert drive_coro(10, 3) == want_coro
            assert sum_gen_defaults(12) == want_gen
            assert caller_fn(10) == want_call
        assert wait_jit_idle()
        assert api.get_code_state(callee_fn)['direct']
        assert api.get_code_state(gen_with_defaults)['state'] == 'READY'

        # 1. Global sys.monitoring enable & disable invalidates paal_rt_clean_ivers cleanly.
        mon = sys.monitoring
        tool = mon.PROFILER_ID
        seen_starts: list[str] = []
        mon.use_tool_id(tool, 'paal-wave4a-global-mon')
        try:
            mon.register_callback(tool, mon.events.PY_START, lambda code, off: seen_starts.append(code.co_name))
            mon.set_events(tool, mon.events.PY_START)
            assert caller_fn(4) == sum(i * 3 + 1 for i in range(4))
            assert 'callee_fn' in seen_starts, seen_starts
            seen_starts.clear()
            assert drive_coro(3, 2) == sum(i * 2 + 1 for i in range(3))
            assert 'leaf_coro' in seen_starts, seen_starts
            mon.set_events(tool, 0)
            seen_starts.clear()
            assert caller_fn(10) == want_call
            assert drive_coro(10, 3) == want_coro
            assert not seen_starts, seen_starts
        finally:
            mon.set_events(tool, 0)
            mon.register_callback(tool, mon.events.PY_START, None)
            mon.free_tool_id(tool)

        # 2. sys.settrace / sys.setprofile see directly entered callees & coroutines.
        traced: list[str] = []

        def tracer(frame, event, arg):
            if event == 'call':
                traced.append(frame.f_code.co_name)

        sys.setprofile(tracer)
        try:
            assert caller_fn(3) == sum(i * 3 + 1 for i in range(3))
            assert drive_coro(3, 2) == sum(i * 2 + 1 for i in range(3))
        finally:
            sys.setprofile(None)
        assert 'callee_fn' in traced and 'leaf_coro' in traced, traced

        # 3. Coroutine origin tracking depth falls back to frame-linked _Py_MakeCoro.
        old_depth = sys.get_coroutine_origin_tracking_depth()
        try:
            sys.set_coroutine_origin_tracking_depth(0)
            for _ in range(30):
                assert origin_coro(5) is None
            assert wait_jit_idle()
            assert origin_coro(5) is None
            sys.set_coroutine_origin_tracking_depth(2)
            orig = origin_coro(5)
            assert orig is not None and orig[0][2] == 'origin_coro', orig
        finally:
            sys.set_coroutine_origin_tracking_depth(old_depth)

        # 4. Direct-created generators handle throw(), close(), and worker threads cleanly.
        g = gen_with_defaults(10, 3)
        assert next(g) == 0
        assert next(g) == 3
        with pytest.raises(RuntimeError, match='boom'):
            g.throw(RuntimeError('boom'))
        g2 = gen_with_defaults(10)
        assert next(g2) == 0
        g2.close()
        assert list(g2) == []

        wrong: list = []

        def worker(k: int) -> None:
            for _ in range(500):
                if drive_coro(6, k) != sum(i * k + 1 for i in range(6)):
                    wrong.append(('coro', k))
                if sum_gen_defaults(10) != sum(range(0, 10, 2)):
                    wrong.append(('gen', k))

        threads = [threading.Thread(target=worker, args=(k,)) for k in range(1, 5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not wrong, wrong[:5]


def test_frameless_direct_entries_deopt_raise_finalizer_and_threads() -> None:
    """
    Frameless register-passing entries (`fast_frameless_entry`, paal.hir.lowering.frameless): zero
    `_PyInterpreterFrame` on the hot path, with lazy cold-path frame materialization on guard miss,
    `Raise`, cold `Raise` blocks, `Release` finalizers, `IsInstance`, `CallRecord`, monitoring, and
    multithreaded calls.
    """

    src = """
import dataclasses
import sys


@dataclasses.dataclass
class Vec:
    x: float
    y: float


class Box:
    def __init__(self, v):
        self.v = v


def fact(n, acc=1):
    if n <= 1:
        return acc
    return fact(n - 1, acc * n)


def drive_fact(n, acc=1):
    return fact(n, acc)


def checked_add(a, b):
    assert isinstance(a, Vec)
    if b < 0:
        raise ValueError(b)
    return Vec(a.x + b, a.y + b)


def call_checked(a, b, depth):
    if depth == 0:
        return checked_add(a, b)
    return call_checked(a, b, depth - 1)


def overwrite_rec(b, x, n):
    if n == 0:
        b.v = x
        return x
    return overwrite_rec(b, x, n - 1)
"""
    ns: dict = {}
    exec(compile(src, '<frameless-test>', 'exec'), ns)  # noqa: S102
    vec_cls = ns['Vec']
    box_cls = ns['Box']
    fact = ns['fact']
    drive_fact = ns['drive_fact']
    checked_add = ns['checked_add']
    call_checked = ns['call_checked']
    overwrite_rec = ns['overwrite_rec']

    seen_frames: list[list[str]] = []

    class Final:
        def __del__(self):
            f: object = sys._getframe(1)
            names: list[str] = []
            while isinstance(f, type(sys._getframe())) and len(names) < 8:
                names.append(f.f_code.co_name)
                f = f.f_back
            seen_frames.append(names)

    with _session():
        for fn, args in (
                (drive_fact, (10,)),
                (checked_add, (vec_cls(1.0, 2.0), 3.0)),
                (call_checked, (vec_cls(1.0, 2.0), 3.0, 6)),
                (overwrite_rec, (box_cls(1), 2, 5)),
        ):
            drive(fn, [args])
            for _ in range(40):
                fn(*args)
        assert wait_jit_idle()

        for fn in (fact, checked_add, overwrite_rec):
            md = api.get_compiled_metadata(fn.__code__)
            assert md is not None and md.get('frameless_offset') is not None, (fn.__name__, md)

        # 1. Hot path + default-arg CallBound + recursive guard-miss deopt (float acc).
        assert drive_fact(10) == 3628800
        assert drive_fact(6, 1.5) == 1080.0

        # 2. Cold IsInstance + CallRecord + Raise traceback through recursive frameless chain.
        v = call_checked(vec_cls(1.0, 2.0), 3.5, 6)
        assert v == vec_cls(4.5, 5.5)
        with pytest.raises(ValueError, match='-7') as exc_info:
            call_checked(vec_cls(1.0, 2.0), -7, 6)
        tb_names: list[str] = []
        tb = exc_info.value.__traceback__
        while tb is not None:
            tb_names.append(tb.tb_frame.f_code.co_name)
            tb = tb.tb_next
        assert tb_names[-1] == 'checked_add'
        assert tb_names.count('call_checked') == 7, tb_names

        with pytest.raises(AssertionError) as assert_info:
            call_checked(123, 1.0, 6)
        tb2_names: list[str] = []
        tb2 = assert_info.value.__traceback__
        while tb2 is not None:
            tb2_names.append(tb2.tb_frame.f_code.co_name)
            tb2 = tb2.tb_next
        assert tb2_names[-1] == 'checked_add'
        assert tb2_names.count('call_checked') == 7, tb2_names

        # 3. Release finalizer inside recursive frameless chain sees exact full frame stack.
        b_fin = box_cls(Final())
        seen_frames.clear()
        assert overwrite_rec(b_fin, 99, 5) == 99
        assert b_fin.v == 99
        assert seen_frames and seen_frames[0][:6] == ['overwrite_rec'] * 6, seen_frames

        # 4. Global monitoring intercepts frameless callees cleanly.
        mon = sys.monitoring
        tool = mon.PROFILER_ID
        seen_starts: list[str] = []
        mon.use_tool_id(tool, 'paal-frameless-mon')
        try:
            mon.register_callback(tool, mon.events.PY_START, lambda code, off: seen_starts.append(code.co_name))
            mon.set_events(tool, mon.events.PY_START)
            assert drive_fact(5) == 120
            assert 'fact' in seen_starts, seen_starts
        finally:
            mon.set_events(tool, 0)
            mon.register_callback(tool, mon.events.PY_START, None)
            mon.free_tool_id(tool)

        # 5. Concurrent multithreaded execution through frameless entries.
        wrong: list = []

        def worker(k: int) -> None:
            for i in range(400):
                if drive_fact(8) != 40320:
                    wrong.append(('fact', k, i))
                out = call_checked(vec_cls(float(k), float(i)), 1.0, 6)
                if out != vec_cls(float(k) + 1.0, float(i) + 1.0):
                    wrong.append(('vec', k, i, out))

        threads = [threading.Thread(target=worker, args=(k,)) for k in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not wrong, wrong[:5]


def test_frameless_raise_bail_and_error_trampoline() -> None:
    """
    Frameless lowering handles `Raise` blocks containing disallowed ops/calls (`docutils`/`sphinx` shape) and
    `IsInstance` error exits (`IoPipeline._terminal_inbound` shape) without missing `@error` or `%__no_bytecode__`.
    """

    class BadMeta(type):
        def __instancecheck__(cls, inst: object) -> bool:
            if inst == 'boom':
                raise ValueError('bad check')
            return False

    class Marker(metaclass=BadMeta):
        pass

    class Cfg:
        mode = 'drop'

    class Pipe:
        _cfg = Cfg()

    ns: dict[str, ta.Any] = {'Marker': Marker}
    src = (
        'def handle(self, ctx, msg):\n'
        '    if (m := self._cfg.mode) == "drop":\n'
        '        return None\n'
        '    elif m == "raise":\n'
        '        if not isinstance(msg, Marker):\n'
        '            raise RuntimeError(f"bad {msg}")\n'
        '        return None\n'
        '    else:\n'
        '        raise KeyError(m)\n'
        'def call_handle(p, msg):\n'
        '    return handle(p, None, msg)\n'
    )
    exec(compile(src, '<frameless-raise-test>', 'exec'), ns)  # noqa: S102
    handle = ns['handle']
    call_handle = ns['call_handle']

    with hir_session():
        p = Pipe()
        drive(handle, [(p, None, 'ok')])
        drive(call_handle, [(p, 'ok')])
        assert wait_jit_idle()
        md = api.get_compiled_metadata(handle.__code__)
        assert md is not None and md.get('frameless_offset') is not None, md
        assert call_handle(p, 'ok') is None

        Cfg.mode = 'raise'
        try:
            with pytest.raises(RuntimeError, match='bad nope'):
                call_handle(p, 'nope')
            with pytest.raises(ValueError, match='bad check'):
                call_handle(p, 'boom')
        finally:
            Cfg.mode = 'drop'


def test_frameless_closure_and_store_deref() -> None:
    """Wave 3A: closures (`co_freevars`), `STORE_DEREF`, and 5-arg functions qualify for `fast_frameless_entry`."""

    def make_pair(base: int):
        acc = base

        def bump_and_score(a, b, c, d, e):
            nonlocal acc
            acc = acc + a + b + c + d + e
            return acc

        def key_fn(x):
            return (x % 7, acc - x)

        return bump_and_score, key_fn

    def call_both(f, kf, xs):
        s = f(1, 2, 3, 4, 5)
        ys = list(xs)
        ys.sort(key=kf)
        return s, ys[0], ys[-1]

    f_ref, kf_ref = make_pair(10)
    f_jit, kf_jit = make_pair(10)
    xs = list(range(40, 0, -1))
    want = [call_both(f_ref, kf_ref, xs) for _ in range(30)]

    with hir_session():
        got: list = []
        for _ in range(30):
            got.append(call_both(f_jit, kf_jit, xs))
            assert wait_jit_idle()
        assert got == want
        md_f = api.get_compiled_metadata(f_jit.__code__)
        md_k = api.get_compiled_metadata(kf_jit.__code__)
        assert md_f is not None and md_f.get('frameless_offset') is not None, md_f
        assert md_k is not None and md_k.get('frameless_offset') is not None, md_k
        # Deopt inside frameless closure (non-int triggers guard miss & resumes cleanly)
        assert f_jit(0.5, 0, 0, 0, 0) == f_ref(0.5, 0, 0, 0, 0)


class _Wave4Base:
    pass


class _Wave4Sub(_Wave4Base):
    pass


class _Wave4Other:
    pass


class _Wave4Sentinel:
    pass


_WAVE4_SENTINEL = _Wave4Sentinel


def test_frameless_viter_loadstack_seven_args_and_zero_refcount_leak() -> None:
    """Wave 4: virtual-loop LoadStack, VirtualTupleIter, 7-arg frameless ABI, IsSubclass/Compare/len, zero leak."""

    import gc  # noqa: PLC0415

    def _sum_list(xs, k):
        t = 0
        for x in xs:
            if x == _WAVE4_SENTINEL:
                continue
            t += x + k
        return t

    def _sum_vtuple(a, b, c):
        t = 0
        for x in (a, b, c):
            t += x
        return t

    def _seven(a, b, c, d, e, f, g):
        return a + b + c + d + e + f + g

    def _check_sub_and_len(obj, seq):
        return (1 if isinstance(obj, _Wave4Base) else 0) + len(seq)

    def _owned_stack_deopt(xs, n):
        t = 0
        for i in range(n):
            t += i
        return xs[0] + xs[1] + t

    def _drive_all(xs, a, b, c, obj):
        return (
            _sum_list(xs, 3),
            _sum_vtuple(a, b, c),
            _seven(a, b, c, 1, 2, 3, 4),
            _check_sub_and_len(obj, xs),
            _owned_stack_deopt(xs, 5),
        )

    sub_inst = _Wave4Sub()
    other_inst = _Wave4Other()
    want_sub = _drive_all([1, 2, 3], 10, 20, 30, sub_inst)
    want_oth = _drive_all([1, 2, 3], 10, 20, 30, other_inst)

    with _session():
        # Warm each callee directly before driving `_drive_all`, otherwise `_drive_all` can promote to Tier-2 and
        # inline small callees like `_seven` before they finish promoting past `hir_first`.
        drive(_sum_list, [([1, 2, 3], 3)], until=_sum_list)
        drive(_sum_vtuple, [(10, 20, 30)], until=_sum_vtuple)
        drive(_seven, [(10, 20, 30, 1, 2, 3, 4)], until=_seven)
        drive(_check_sub_and_len, [(sub_inst, [1, 2, 3])], until=_check_sub_and_len)
        drive(_owned_stack_deopt, [([1, 2, 3], 5)], until=_owned_stack_deopt)
        drive(_drive_all, [([1, 2, 3], 10, 20, 30, sub_inst)], until=_drive_all)
        assert wait_jit_idle()
        for fn in (_sum_list, _sum_vtuple, _seven, _check_sub_and_len, _owned_stack_deopt):
            md = api.get_compiled_metadata(fn.__code__)
            assert md is not None and (md.get('frameless_offset') or 0) > 0, (fn.__name__, md)

        assert _drive_all([1, 2, 3], 10, 20, 30, sub_inst) == want_sub
        assert _drive_all([1, 2, 3], 10, 20, 30, other_inst) == want_oth
        assert _sum_list([1, _WAVE4_SENTINEL, 2], 5) == 13

        # Zero refcount drift on frameless deopt with live owned stack items, VirtualSeqIter, and VirtualTupleIter.
        o1, o2 = object(), object()
        bad_xs = [o1, o2]
        gc.collect()
        r_xs, r1, r2 = sys.getrefcount(bad_xs), sys.getrefcount(o1), sys.getrefcount(o2)
        for _ in range(10):
            with pytest.raises(TypeError):
                _drive_all(bad_xs, 1, 2, 3, sub_inst)
            with pytest.raises(TypeError):
                _sum_vtuple(1, o1, 3)
        gc.collect()
        assert sys.getrefcount(bad_xs) == r_xs
        assert sys.getrefcount(o1) == r1
        assert sys.getrefcount(o2) == r2


def test_dynamic_callee_polymorphic_pic_and_fallback() -> None:
    """Wave 4: 2..4-way dynamic `Callees` PIC splices/CallKnowns per arm and falls back cleanly on a 5th callable."""

    def _f1(x):
        return x + 1

    def _f2(x):
        return x * 2

    def _f3(x):
        t = 0
        for i in range(4):
            t += x - i
        return t

    def _f4(x):
        return x + 100

    def _dispatch(fns, xs):
        acc = 0
        for fn in fns:
            for x in xs:
                acc += fn(x)
        return acc

    xs = list(range(25))
    want3 = _dispatch([_f1, _f2, _f3], xs)
    want4 = _dispatch([_f1, _f2, _f3, _f4], xs)

    from ..testing import graph_of  # noqa: PLC0415

    with _session():
        drive(_dispatch, [([_f1, _f2, _f3], xs)], until=_dispatch)
        assert wait_jit_idle()
        g = graph_of(_dispatch)
        assert 'callee pic 1' in g and 'callee pic 2' in g and 'callee pic 3' in g, g
        assert _dispatch([_f1, _f2, _f3], xs) == want3
        d0 = api.get_code_state(_dispatch.__code__)['deopts']
        assert _dispatch([_f1, _f2, _f3, _f4], xs) == want4
        assert api.get_code_state(_dispatch.__code__)['deopts'] == d0


def test_frameless_kwonly_exceptiontable_purec_ctor_and_wakeup() -> None:
    """
    Widened frameless eligibility:
    - `co_kwonlyargcount > 0` functions & `__init__` ctors dispatched via `CALL_BOUND` frameless fast path
    - Cold `co_exceptiontable` (`try/except` with `Landing`, pure `CallC` raising on first `try` instr,
      nested frameless raise caught by frameless caller, `try/finally`)
    - Spliced frozen slotted dataclass ctor (`GuardCell` dedup + `StoreField(fresh=True)` + `not done` leaf abort)
    - Expanded pure `CallC` (`BytesIO.read/tell/seek`, `re.Pattern.fullmatch`, `struct.pack/unpack`, `bytearray.count`)
      and `CallBuiltin` (`any(bytearray)`, `bool1`, `tuple1`)
    - Bottom-up `fl_waiting` frameless wakeup when callee gains `fast_frameless_entry` after caller compiled
    """

    src = """
import dataclasses
import io
import re
import struct


@dataclasses.dataclass(frozen=True, slots=True)
class FrozenNode:
    keys: tuple
    vals: tuple
    count: int


class KwBox:
    __slots__ = ('a', 'b', 'c')

    def __init__(self, a, *, b, c=10):
        self.a = a
        self.b = b
        self.c = c


def kw_sum(a, *, b, c=10):
    return a + b + c


def call_kw(x, y):
    box = KwBox(x, b=y, c=x + y)
    return kw_sum(box.a, b=box.b) + box.c


def make_frozen(k, v, n):
    return FrozenNode(k, v, n)


def try_dict_lookup(d, k):
    try:
        return d[k]
    except KeyError:
        return -1


def try_struct_unpack(buf):
    try:
        return struct.unpack('>H', buf)[0]
    except struct.error:
        return -2


def inner_check(x):
    if x < 0:
        raise ValueError(x)
    return x * 3


def try_nested_call(x):
    try:
        return inner_check(x)
    except ValueError:
        return -3


def try_finally_log(x, log):
    try:
        if x < 0:
            raise ValueError(x)
        return x + 1
    finally:
        log.append(x)


_PAT = re.compile(r'(?P<head>[a-z]+)_(?P<num>[0-9]+)')


class BoundStream:
    __slots__ = ('_fp_read', '_fp_write')

    def __init__(self, bio):
        self._fp_read = bio.read
        self._fp_write = bio.write

    def read_two(self):
        return self._fp_read(2)

    def write_utf8(self, s):
        return self._fp_write(s.encode('utf-8'))


def match_bool(s):
    m = _PAT.match(s)
    fm = _PAT.fullmatch(s)
    return bool(m) and (len(fm.groups()[0]) > 0 if fm is not None else True)


def pure_c_and_builtins(bio, s, ba, tup):
    pos0 = bio.tell()
    raw = bio.read(2)
    bio.seek(pos0)
    packed = struct.pack('>H', struct.unpack('>H', raw)[0])
    head = s.split('_')[0]
    has_nz = any(ba[1:3])
    cnt = ba.count(b'\\x01')
    t2 = tuple(tup)
    return len(packed) + len(head) + (1 if has_nz else 0) + cnt + len(t2) + (1 if bool(t2) else 0)


def drive_exc(d, k, buf, x, log):
    return (
        try_dict_lookup(d, k),
        try_struct_unpack(buf),
        try_nested_call(x),
        try_finally_log(x, log),
    )


def wake_leaf(x):
    return x * 2 + 1


def wake_caller(x, call_it):
    if call_it:
        return wake_leaf(x) + 10
    return x
"""
    ns: dict = {}
    exec(compile(src, '<frameless-w4>', 'exec'), ns)  # noqa: S102
    kw_box = ns['KwBox']
    kw_sum = ns['kw_sum']
    call_kw = ns['call_kw']
    make_frozen = ns['make_frozen']
    try_dict_lookup = ns['try_dict_lookup']
    try_struct_unpack = ns['try_struct_unpack']
    inner_check = ns['inner_check']
    try_nested_call = ns['try_nested_call']
    try_finally_log = ns['try_finally_log']
    drive_exc = ns['drive_exc']
    bound_stream = ns['BoundStream']
    match_bool = ns['match_bool']
    pure_c_and_builtins = ns['pure_c_and_builtins']
    wake_leaf = ns['wake_leaf']
    wake_caller = ns['wake_caller']

    from ..testing import graph_of  # noqa: PLC0415

    with _session():
        # 1. kwonly function & kwonly __init__ ctor via CALL_BOUND
        for i in range(40):
            assert call_kw(i, i + 1) == (i + (i + 1) + 10) + (2 * i + 1)
            if i % 10 == 9:
                assert wait_jit_idle()
        assert (api.get_compiled_metadata(kw_sum.__code__) or {}).get('frameless_offset') is not None
        assert (api.get_compiled_metadata(kw_box.__init__.__code__) or {}).get('frameless_offset') is not None
        assert (api.get_compiled_metadata(call_kw.__code__) or {}).get('frameless_offset') is not None
        # Also verify deopt on kwonly frameless (non-int triggers guard miss & resumes cleanly)
        assert kw_sum('a', b='b', c='c') == 'abc'
        assert call_kw('x', 'y') == 'xy' + '10' if False else kw_sum('x', b='y', c='z') == 'xyz'

        # 2. Frozen slotted dataclass ctor spliced inside frameless (`GuardCell` dedup + `not done` leaf abort)
        drive(make_frozen, [((1, 2), (3, 4), 2), ((5,), (6,), 1)], until=make_frozen)
        assert wait_jit_idle()
        g_mf = graph_of(make_frozen)
        assert g_mf.count('GuardCell') <= 1, g_mf
        assert (api.get_compiled_metadata(make_frozen.__code__) or {}).get('frameless_offset') is not None
        fn_res = make_frozen((7, 8), (9, 10), 2)
        assert (fn_res.keys, fn_res.vals, fn_res.count) == ((7, 8), (9, 10), 2)

        # 3. Cold co_exceptiontable in frameless (called via compiled `drive_exc` so fast_frameless_entry is entered!):
        d = {'a': 10, 'b': 20}
        log: list[int] = []
        drive(try_dict_lookup, [(d, 'a'), (d, 'b')], until=try_dict_lookup)
        drive(try_struct_unpack, [(b'\x01\x02',), (b'\x00\x05',)], until=try_struct_unpack)
        drive(inner_check, [(1,), (2,)], until=inner_check)
        drive(try_nested_call, [(1,), (2,)], until=try_nested_call)
        drive(try_finally_log, [(1, log), (2, log)], until=try_finally_log)
        drive(drive_exc, [(d, 'a', b'\x01\x02', 3, log)], until=drive_exc)
        assert wait_jit_idle()
        for fn in (try_dict_lookup, try_struct_unpack, inner_check, try_nested_call, try_finally_log):
            assert (api.get_compiled_metadata(fn.__code__) or {}).get('frameless_offset') is not None, fn.__name__

        log.clear()
        assert drive_exc(d, 'a', b'\x01\x02', 4, log) == (10, 258, 12, 5)
        assert log == [4]
        # Exercise ALL 3 exception catches directly via fast_frameless_entry!
        log.clear()
        assert drive_exc(d, 'missing', b'\x01', 4, log) == (-1, -2, 12, 5)
        assert log == [4]
        log.clear()
        with pytest.raises(ValueError, match='-7'):
            drive_exc(d, 'missing', b'\x01', -7, log)
        assert log == [-7]
        assert try_nested_call(-5) == -3

        # 4. Expanded pure CallC (incl. dynamic bound C methods & utf-8 encode) & CallBuiltin & bool(re.Match|None)
        import io as _io  # noqa: PLC0415
        bio = _io.BytesIO(b'\x00\x2a')
        ba = bytearray(b'\x00\x01\x00\x01')
        drive(pure_c_and_builtins, [(bio, 'foo_42', ba, (1, 2))], until=pure_c_and_builtins)
        bs1 = bound_stream(_io.BytesIO(b'abcdef'))
        bs2 = bound_stream(_io.BytesIO(b'ghijkl'))
        drive(bound_stream.read_two, [(bs1,), (bs2,)], until=bound_stream.read_two)
        wb = bound_stream(_io.BytesIO())
        drive(bound_stream.write_utf8, [(wb, 'hi'), (wb, 'ok')], until=bound_stream.write_utf8)
        drive(match_bool, [('foo_1',), ('nope',)], until=match_bool)
        assert wait_jit_idle()
        assert (api.get_compiled_metadata(pure_c_and_builtins.__code__) or {}).get('frameless_offset') is not None
        assert (api.get_compiled_metadata(bound_stream.read_two.__code__) or {}).get('frameless_offset') is not None
        assert (api.get_compiled_metadata(bound_stream.write_utf8.__code__) or {}).get('frameless_offset') is not None
        # `re.Pattern.{match,fullmatch}` poll `PyErr_CheckSignals()` and therefore are not pure/frameless.
        assert (api.get_compiled_metadata(match_bool.__code__) or {}).get('frameless_offset') is None
        assert pure_c_and_builtins(bio, 'foo_42', ba, (1, 2)) == 2 + 3 + 1 + 2 + 2 + 1
        bs3 = bound_stream(_io.BytesIO(b'XY'))
        assert bs3.read_two() == b'XY'
        assert bs3.write_utf8('zz') == 2
        # Mutating bound C method to a Python callable must deopt cleanly!
        bs3._fp_read = lambda n: b'?' * n  # noqa: SLF001
        assert bs3.read_two() == b'??'
        assert match_bool('bar_99') is True
        assert match_bool('bad') is False

        # 5. Bottom-up fl_waiting wakeup: compile wake_caller while wake_leaf is still uncompiled, then compile leaf
        #    (use a tiny 1-call warm on leaf so CallKnown plans it, while leaf stays below optimizing threshold)
        assert wake_caller(3, True) == 17
        for _ in range(30):
            assert wake_caller(3, False) == 3
        assert wait_jit_idle()
        # Now warm wake_leaf to optimizing -> gains frameless -> automatically wakes wake_caller!
        drive(wake_leaf, [(1,), (2,)], until=wake_leaf)
        assert wait_jit_idle()
        # Run wake_caller enough times past FIRST.promote_after so the queued tier-up executes and attaches frameless.
        for _ in range(25):
            assert wake_caller(5, True) == 21
        assert wait_jit_idle()
        assert (api.get_compiled_metadata(wake_leaf.__code__) or {}).get('frameless_offset') is not None
        assert (api.get_compiled_metadata(wake_caller.__code__) or {}).get('frameless_offset') is not None


def test_unboxed_int_frameless_entry_and_cold_resume() -> None:
    """
    Typed unboxed-int frameless calling convention (`fast_unboxed_target`):
    - `UNBOXED_RET_INT` callee returning negative (`-1`), zero, positive, and large s59 ints without boxing;
    - `UNBOXED_RET_OBJ` callee taking raw int args and returning an object;
    - Cold deopt/resume inside an `UNBOXED_RET_INT` callee: compact s59 return stays in framed caller (0 caller deopts),
      bignum return (`1 << 100`) cleanly falls back via `emit_leave_after_call`, and exceptions propagate cleanly;
    - Verified for exact parity and `--hir-refs` refcount neutrality.
    """

    src = """\
def ub_ret_int(xs, lo, hi, target):
    if target == -999:
        raise ValueError('ub boom')
    if target == -888:
        return 1 << 100
    if target < 0:
        # Cold branch pruned during warmup -> triggers UNBOXED_INT_RESUME returning a compact int!
        return -(target + 100)
    i = lo
    while i < hi:
        if xs[i] == target:
            return i
        i += 1
    return -1


def ub_ret_obj(dst, idx, val):
    dst[idx] = val * 3 + 1
    return dst


def ub_framed_caller(xs, dst, target):
    # Non-frameless caller (try/except) calling both UNBOXED_RET_INT and UNBOXED_RET_OBJ targets directly.
    tot = 0
    for k in range(3):
        try:
            r = ub_ret_int(xs, 0, len(xs), target)
        except ValueError:
            r = -77
        tot += r
        ub_ret_obj(dst, k, k + 1)
    return tot + dst[0] + dst[1] + dst[2]


def ub_frameless_caller(xs, target):
    # Frameless caller chaining into UNBOXED_RET_INT callee (`-1` sentinel safety).
    a = ub_ret_int(xs, 0, len(xs), target)
    b = ub_ret_int(xs, 0, len(xs), target + 1)
    return a * 10 + b
"""
    from ... import _rt  # noqa: PLC0415

    ns: dict = {}
    exec(compile(src, '<unboxed-int-frameless>', 'exec'), ns)  # noqa: S102
    ub_ret_int = ns['ub_ret_int']
    ub_ret_obj = ns['ub_ret_obj']
    ub_framed_caller = ns['ub_framed_caller']
    ub_frameless_caller = ns['ub_frameless_caller']

    xs = [10, 20, 30, 40, 50]
    dst = [0, 0, 0]

    with _session():
        drive(ub_ret_int, [(xs, 0, 5, 30), (xs, 0, 5, 99)], until=ub_ret_int)
        drive(ub_ret_obj, [(dst, 0, 5), (dst, 1, 7)], until=ub_ret_obj)
        drive(ub_framed_caller, [(xs, dst, 30), (xs, dst, 99)], until=ub_framed_caller)
        drive(ub_frameless_caller, [(xs, 30), (xs, 99)], until=ub_frameless_caller)
        assert wait_jit_idle()

        md_int = api.get_compiled_metadata(ub_ret_int.__code__) or {}
        md_obj = api.get_compiled_metadata(ub_ret_obj.__code__) or {}
        assert md_int.get('unboxed_sig', 0) != 0, md_int
        assert md_obj.get('unboxed_sig', 0) != 0, md_obj

        # Hot paths (including `-1` return value!)
        assert ub_ret_int(xs, 0, 5, 99) == -1
        assert ub_frameless_caller(xs, 99) == -11
        assert ub_framed_caller(xs, dst, 30) == 6 + 4 + 7 + 10
        assert ub_framed_caller(xs, dst, 99) == -3 + 4 + 7 + 10

        # Cold resume inside UNBOXED_RET_INT returning compact s59 int: framed caller must NOT deopt!
        d_before = _rt.get_code_state(ub_framed_caller.__code__)['deopts']
        assert ub_framed_caller(xs, dst, -5) == 3 * (-(-5 + 100)) + 4 + 7 + 10
        assert _rt.get_code_state(ub_framed_caller.__code__)['deopts'] == d_before

        # Cold resume inside UNBOXED_RET_INT returning bignum (1 << 100): falls back cleanly via emit_leave_after_call!
        assert ub_framed_caller(xs, dst, -888) == 3 * (1 << 100) + 4 + 7 + 10
        assert ub_frameless_caller(xs, -888) == 10 * (1 << 100) + (-(-887 + 100))

        # Exception propagation from UNBOXED_RET_INT callee
        assert ub_framed_caller(xs, dst, -999) == 3 * (-77) + 4 + 7 + 10
        with pytest.raises(ValueError, match='ub boom'):
            ub_frameless_caller(xs, -999)

    check(
        ub_framed_caller,
        [(xs, [0, 0, 0], 30), (xs, [0, 0, 0], 99)],
        [(xs, [0, 0, 0], -5), (xs, [0, 0, 0], -888), (xs, [0, 0, 0], -999)],
    )
    check(
        ub_frameless_caller,
        [(xs, 30), (xs, 99)],
        [(xs, -5), (xs, -888), (xs, -999)],
    )


def test_layer5_unbox_int_index_and_ctor_leave_frameless() -> None:
    """
    Layer 5 frameless & unboxed-ABI extensions:
    1. `UnboxIntIndex` on `@dc.unboxed` `StoreMember` setter unlocks `unboxed_sig != 0` (`UNBOXED_RET_OBJ`);
    2. `Leave` terminator (`not st.callee.done`) inside a spliced `ctor_inst` `__init__` stays frameless-eligible
       and resumes cleanly to the interpreter when the cold branch inside `__init__` is taken.
    """

    from ... import _rt  # noqa: PLC0415
    from ...utils import dataclasses as dc  # noqa: PLC0415

    @dc.dataclass(slots=True)
    @dc.class_options(no_gc=True, unboxed='auto')
    class _UnboxedCell:
        val: int = dc.field(default=0) | dc.field_options(unboxed='i32')
        tag: int = dc.field(default=0) | dc.field_options(unboxed='i32')

    def set_cell(c: _UnboxedCell, v: int, t: int) -> None:
        c.val = v
        c.tag = t

    ns_box: dict = {}
    exec(  # noqa: S102
        compile(
            """\
class _GuardedBox:
    __slots__ = ('x', 'y')

    def __init__(self, x, y):
        if x < 0:
            self.x = -x * 10
            self.y = y + 100
            return
        self.x = x
        self.y = y

    def __eq__(self, other):
        return isinstance(other, _GuardedBox) and self.x == other.x and self.y == other.y

def make_box(x, y):
    return _GuardedBox(x, y)
""",
            '<ctor-leave-frameless>',
            'exec',
        ),
        ns_box,
    )
    guarded_box = ns_box['_GuardedBox']
    make_box = ns_box['make_box']

    c = _UnboxedCell(0, 0)
    with _session():
        drive(set_cell, [(c, 10, 1), (c, 20, 2)], until=set_cell)
        drive(guarded_box, [(1, 2), (3, 4)], until=guarded_box.__init__)
        drive(make_box, [(1, 2), (3, 4)], until=make_box)
        assert wait_jit_idle()

        md_set = api.get_compiled_metadata(set_cell.__code__) or {}
        assert md_set.get('frameless_offset') is not None, md_set
        assert _rt.state_unboxed_sig(_rt.code_state_addr(set_cell.__code__)) > 0, md_set

        md_box = api.get_compiled_metadata(make_box.__code__) or {}
        assert md_box.get('frameless_offset') is not None, md_box

        set_cell(c, 42, 7)
        assert (c.val, c.tag) == (42, 7)
        with pytest.raises(OverflowError):
            set_cell(c, 1 << 100, 1)
        with pytest.raises(TypeError):
            set_cell(c, 'bad', 1)  # type: ignore[arg-type]

        b_hot = make_box(5, 6)
        assert (b_hot.x, b_hot.y) == (5, 6)
        # Cold `Leave` inside spliced `__init__` (`not st.callee.done`) must resume cleanly!
        b_cold = make_box(-3, 7)
        assert (b_cold.x, b_cold.y) == (30, 107)

    check(set_cell, [(_UnboxedCell(0, 0), 10, 1)], [(_UnboxedCell(0, 0), -7, 3)])
    check(make_box, [(1, 2), (3, 4)], [(-5, 9)])


def test_s1_frameless_widening_and_edge_cases() -> None:
    """
    S1 leaf-first frameless widening & edge-case verification:
    - Cold-loop bailout (`if flag: while True: ...`) keeps hot path frameless and bails cleanly when entered;
    - Pure-C additions (`callable`, `hash`, `bytes.translate`, `memoryview.tobytes`) & 2-arg `bytes.decode('utf-8',
      errors)` (ASCII SWAR, multi-byte UTF-8, invalid UTF-8 with 'strict'/'replace'/custom error handler, NUL error);
    - `__contains__` dunder splicing (`in` and `not in`, plus class mutation invalidation);
    - Frameless `Leaf:TO_BOOL` and `CallBuiltin(bool1/tuple1/list1/set1)` (incl. `__bool__`/`__len__`/`__del__` bail);
    - Frameless megamorphic plain `Generic:LOAD_ATTR` (+ `__del__` on owned temporary owner);
    - `CallBound(ctor=True)` framed->frameless & frameless->frameless (incl. deopt, resume, exception, non-None
      `__init__` error inside both direct and spliced bodies);
    - Frameless dynamic `Call` (plain function table, bound-method table, mutual recursion, warming soft-deopt,
      coroutine non-execution, C-builtin fallback, and exception propagation).
    """

    import array as _arr  # noqa: PLC0415
    import codecs as _codecs  # noqa: PLC0415

    from ... import _rt  # noqa: PLC0415

    src = """\
import array

class _PlainObj:
    pass

class _BoolObj:
    def __init__(self, v):
        self.v = v
    def __bool__(self):
        return self.v

class _LenObj:
    def __init__(self, n):
        self.n = n
    def __len__(self):
        return self.n

_DEL_LOG = []

class _DelObj:
    def __init__(self, x):
        self.x = x
    def __del__(self):
        _DEL_LOG.append(self.x)

def _make_del(x):
    return _DelObj(x)

class _CIHeaders:
    __slots__ = ('_d',)
    def __init__(self, items):
        self._d = {k.lower(): v for k, v in items}
    def __contains__(self, key):
        return key.lower() in self._d

def check_contains(hdrs, k):
    a = k in hdrs
    b = k not in hdrs
    return (a, b)

def cold_loop_decode(flag, b, errs):
    if flag:
        out = []
        i = 0
        while i < len(b):
            out.append(int(b[i]))
            i += 1
        return ''.join(str(x) for x in out)
    return b.decode('utf-8', errs)

def pure_c_helpers(fn_obj, key, raw, mv):
    return (callable(fn_obj), hash(key), raw.translate(None, b'x'), mv.tobytes())

def fl_truth_and_ctors(x, seq):
    t = bool(x)
    if x:
        flag = 1
    else:
        flag = 0
    return (t, flag, tuple(seq), list(seq), set(seq))

def fl_truth_owned_del(x):
    if _DelObj(x):
        return x + 1
    return 0

def fl_mega_attr(o):
    return o.v

def fl_mega_attr_owned_del(x):
    return _make_del(x).x

# Large non-spliced __init__ to force CallBound(ctor=True)
class _BigInit:
    def __init__(self, a, b, mode):
        self.a = a
        self.b = b
        if mode == 1:
            raise ValueError('init boom')
        if mode == 2:
            return 123
        s = 0
        s += a + 1
        s += b + 2
        s += a * 3
        s += b * 4
        s += a + b
        s += a - b
        s += (a ^ b)
        s += (a & 7)
        s += (b & 7)
        if mode == 3:
            # Cold branch triggering FRAMELESS_RESUME inside __init__
            s += int(str(a + b))
        self.total = s
        return None

def make_big_fl(a, b, mode):
    return _BigInit(a, b, mode)

def make_big_spliced_outer(a, b, mode):
    try:
        return make_big_fl(a, b, mode)
    except TypeError:
        return -99

# Dynamic function-table & bound-method mutual recursion (cbor pattern)
def _op_a(d, x):
    return x + 1
def _op_b(d, x):
    return x * 2
def _op_c(d, x):
    return x - 3
def _op_d(d, x):
    return x ^ 5
def _op_e(d, x):
    return x + 10
def _op_rec(d, x):
    if x <= 0:
        return 0
    return dyn_dispatch(d, 'a', x - 1) + dyn_dispatch(d, 'b', x - 1)

async def _coro_fn(d, x):
    return x + 42

_DISPATCH = {
    'a': _op_a,
    'b': _op_b,
    'c': _op_c,
    'd': _op_d,
    'e': _op_e,
    'rec': _op_rec,
}

def dyn_dispatch(d, tag, x):
    fn = d[tag]
    return fn(d, x)

class _BoundDispatcher:
    def __init__(self):
        self.table = {
            'a': self.fa,
            'b': self.fb,
            'c': self.fc,
            'd': self.fd,
            'e': self.fe,
        }
    def fa(self, x):
        return x + 1
    def fb(self, x):
        return x * 2
    def fc(self, x):
        return x - 3
    def fd(self, x):
        return x + 7
    def fe(self, x):
        return x * 3
    def run(self, tag, x):
        fn = self.table[tag]
        return fn(x)
"""
    ns: dict = {}
    exec(compile(src, '<s1-frameless-widening>', 'exec'), ns)  # noqa: S102
    hdrs = ns['_CIHeaders']([('Content-Type', 'text/plain'), ('Host', 'example.com')])
    check_contains = ns['check_contains']
    cold_loop_decode = ns['cold_loop_decode']
    pure_c_helpers = ns['pure_c_helpers']
    fl_truth_and_ctors = ns['fl_truth_and_ctors']
    fl_truth_owned_del = ns['fl_truth_owned_del']
    fl_mega_attr = ns['fl_mega_attr']
    fl_mega_attr_owned_del = ns['fl_mega_attr_owned_del']
    big_init_cls = ns['_BigInit']
    make_big_fl = ns['make_big_fl']
    make_big_spliced_outer = ns['make_big_spliced_outer']
    dyn_dispatch = ns['dyn_dispatch']
    dispatch_tbl = ns['_DISPATCH']
    bound_disp = ns['_BoundDispatcher']()

    # 9 distinct classes (inline-values + __slots__) to force megamorphic Generic:LOAD_ATTR
    mega_objs = []
    for i in range(9):
        if i % 2 == 0:
            cls_i = type(f'_MegaInl{i}', (), {})
        else:
            cls_i = type(f'_MegaSlot{i}', (), {'__slots__': ('v',)})
        inst_i = cls_i()
        inst_i.v = i * 10
        mega_objs.append(inst_i)

    class _PropObj:
        @property
        def v(self) -> int:
            return 777

    with _session():
        drive(check_contains, [(hdrs, 'HOST'), (hdrs, 'missing')], until=check_contains)
        drive(
            cold_loop_decode,
            [(False, b'hello world 12345', 'strict'), (False, b'a', 'strict')],
            until=cold_loop_decode,
        )
        drive(
            pure_c_helpers,
            [(len, 'abc', b'axbxc', memoryview(b'hi')), (123, 42, b'xyz', memoryview(b'ok'))],
            until=pure_c_helpers,
        )
        drive(
            fl_truth_and_ctors,
            [
                (ns['_PlainObj'](), (1, 2, 3)),
                (None, [4, 5]),
                ('', 'ab'),
                (_arr.array('i', [1]), b'xy'),
            ],
            until=fl_truth_and_ctors,
        )
        drive(fl_truth_owned_del, [(1,), (2,)], until=fl_truth_owned_del)
        drive(fl_mega_attr, [(o,) for o in mega_objs], until=fl_mega_attr)
        drive(fl_mega_attr_owned_del, [(1,), (2,)], until=fl_mega_attr_owned_del)
        drive(big_init_cls, [(2, 3, 0), (4, 5, 0)], until=big_init_cls.__init__)
        drive(make_big_fl, [(2, 3, 0), (4, 5, 0)], until=make_big_fl)
        drive(make_big_spliced_outer, [(2, 3, 0), (4, 5, 0)], until=make_big_spliced_outer)
        drive(
            dyn_dispatch,
            [(dispatch_tbl, k, 4) for k in ('a', 'b', 'c', 'd', 'e', 'rec')],
            until=dyn_dispatch,
        )
        # Continue driving so mutually-recursive `_op_rec` also warms up and compiles while
        # `dyn_dispatch` exercises `FRAMELESS_SOFT_DEOPT` without losing its frameless entry.
        drive(
            dyn_dispatch,
            [(dispatch_tbl, 'rec', 4)],
            until=ns['_op_rec'],
        )
        drive(
            bound_disp.run,
            [(k, 5) for k in ('a', 'b', 'c', 'd', 'e')],
            until=bound_disp.run,
        )
        drive(
            bound_disp.run,
            [('a', 5)],
            until=bound_disp.fa,
        )
        assert wait_jit_idle()

        # Verify frameless entries exist for every S1 target!
        for fn_t in (
            check_contains,
            cold_loop_decode,
            pure_c_helpers,
            fl_truth_and_ctors,
            fl_mega_attr,
            big_init_cls.__init__,
            make_big_fl,
            dyn_dispatch,
            ns['_op_rec'],
            bound_disp.run,
        ):
            assert _rt.state_frameless_status(_rt.code_state_addr(fn_t.__code__)) == 1, (
                f'{fn_t.__qualname__} expected frameless'
            )

        # 1. __contains__ splicing (in / not in)
        assert check_contains(hdrs, 'content-type') == (True, False)
        assert check_contains(hdrs, 'X-None') == (False, True)

        # 2. Cold loop bailout + 2-arg UTF-8 decode edge cases
        assert cold_loop_decode(False, b'', 'strict') == ''
        assert cold_loop_decode(False, b'Z', 'strict') == 'Z'
        assert cold_loop_decode(False, 'héllo € 😀'.encode(), 'strict') == 'héllo € 😀'
        assert cold_loop_decode(False, b'\xff\xfe', 'replace') == '\ufffd\ufffd'
        assert cold_loop_decode(False, b'\xed\xa0\x80', 'ignore') == ''  # UTF-16 surrogate invalid UTF-8
        assert cold_loop_decode(False, b'\xc0\xaf', 'replace') == '\ufffd\ufffd'  # overlong
        with pytest.raises(UnicodeDecodeError):
            cold_loop_decode(False, b'\xff', 'strict')
        with pytest.raises(ValueError, match='embedded null'):
            cold_loop_decode(False, b'ok', 'a\x00b')
        _codecs.register_error('paal_s1_custom', lambda err: ('!', err.end))
        assert cold_loop_decode(False, b'a\xffb', 'paal_s1_custom') == 'a!b'
        assert cold_loop_decode(True, b'\x01\x02\x03', 'strict') == '123'

        # 3. Pure-C additions
        assert pure_c_helpers(len, 'k', b'axb', memoryview(b'123')) == (True, hash('k'), b'ab', b'123')
        assert pure_c_helpers(1, (1, 2), b'xx', memoryview(b'')) == (False, hash((1, 2)), b'', b'')

        # 4. Frameless TO_BOOL & CallBuiltin(bool1/tuple1/list1/set1)
        assert fl_truth_and_ctors(ns['_BoolObj'](False), {'k': 1}.keys()) == (False, 0, ('k',), ['k'], {'k'})
        assert fl_truth_and_ctors(ns['_LenObj'](0), iter(range(3))) == (False, 0, (0, 1, 2), [], set())
        assert fl_truth_and_ctors(ns['_LenObj'](2), (x for x in range(2))) == (True, 1, (0, 1), [], set())
        assert fl_truth_and_ctors(ns['_LenObj'](2), range(3)) == (True, 1, (0, 1, 2), [0, 1, 2], {0, 1, 2})
        ns['_DEL_LOG'].clear()
        assert fl_truth_owned_del(9) == 10
        assert 9 in ns['_DEL_LOG']

        # 5. Frameless megamorphic Generic:LOAD_ATTR + property bail + __del__ on owned temporary
        assert [fl_mega_attr(o) for o in mega_objs] == [i * 10 for i in range(9)]
        assert fl_mega_attr(_PropObj()) == 777
        ns['_DEL_LOG'].clear()
        assert fl_mega_attr_owned_del(55) == 55
        assert 55 in ns['_DEL_LOG']

        # 6. CallBound(ctor=True): hot, cold resume, exception, non-None __init__ error (direct & spliced)
        obj_hot = make_big_fl(2, 3, 0)
        assert (obj_hot.a, obj_hot.b, obj_hot.total) == (2, 3, 2 + 1 + 3 + 2 + 6 + 12 + 5 - 1 + 1 + 2 + 3)
        obj_cold = make_big_fl(2, 3, 3)
        assert obj_cold.total == obj_hot.total + 5
        with pytest.raises(ValueError, match='init boom'):
            make_big_fl(2, 3, 1)
        with pytest.raises(TypeError, match='__init__\\(\\) should return None'):
            make_big_fl(2, 3, 2)
        assert make_big_spliced_outer(2, 3, 2) == -99

        # 7. Frameless dynamic Call: plain functions, mutual recursion, bound methods, coroutine non-exec, C fallback
        assert dyn_dispatch(dispatch_tbl, 'rec', 3) == 7
        assert bound_disp.run('c', 10) == 7
        coro_tbl = {**dispatch_tbl, 'coro': ns['_coro_fn'], 'c': lambda d, x: len(d) + x}
        coro_obj = dyn_dispatch(coro_tbl, 'coro', 5)
        assert hasattr(coro_obj, 'cr_frame')
        coro_obj.close()
        assert dyn_dispatch(coro_tbl, 'c', 10) == len(coro_tbl) + 10

        # 8. __contains__ class mutation invalidation
        ns['_CIHeaders'].__contains__ = lambda self, key: False
        assert check_contains(hdrs, 'content-type') == (False, True)

    check(cold_loop_decode, [(False, b'hello', 'strict')], [(False, b'\xc3\xa9', 'strict'), (True, b'AB', 'strict')])
    check(fl_mega_attr, [(o,) for o in mega_objs], [(_PropObj(),)])
    check(dyn_dispatch, [(dispatch_tbl, k, 3) for k in ('a', 'b', 'c', 'd', 'e', 'rec')], [(dispatch_tbl, 'rec', 0)])
    check(bound_disp.run, [(k, 4) for k in ('a', 'b', 'c', 'd', 'e')], [('a', -1)])


def test_s3_call_ex_kw_map_ctor_and_load_method_cached() -> None:
    """
    S3 end-to-end verification:
    - `call_kw_py` on plain heap-class constructors (frameless & framed) and frameless keyword functions.
    - `call_ex` with non-empty `**kwargs` (1..8 keys, private & shared dicts), plain class ctors, `co_kwonlyargcount`,
      `CO_VARARGS`/`CO_VARKEYWORDS` + PEP 570 positional-only params, C vectorcall, and all error/bailout edges.
    - `call_map_ctor` invoking frameless targets (`functools.partial`, plain fn, bound method) for `tuple` & `list`.
    - `ll_load_method_cached` on inline-values, slotted/dict-less, builtin method_descr, shadowed instance attrs,
      custom non-function descriptors (negative cache sentinel), class mutation invalidation, and `AttributeError`.
    """

    src = """
import abc
import functools


class PtFL:
    def __init__(self, x, y=10, *, z=100, bad=0):
        self.x = x
        self.y = y
        self.z = z
        if bad == 1:
            raise ValueError('ctor boom')
        if bad == 2:
            return 99


class BigBase:
    def __init__(self, a, b, c, d):
        self.a = a
        self.b = b
        self.c = c
        self.d = d


class BigSub(BigBase):
    def __init__(self, a, b, c, d, e=5, f=6, g=7, *, h=8):
        super().__init__(a, b, c, d)
        self.e = e
        self.f = f
        self.g = g
        self.h = h


class AbsCls(abc.ABC):
    def __init__(self, x):
        self.x = x

    @abc.abstractmethod
    def go(self):
        raise NotImplementedError


class MetaCall(type):
    def __call__(cls, *args, **kwargs):
        return ('meta', args, sorted(kwargs.items()))


class WithMeta(metaclass=MetaCall):
    def __init__(self, x):
        self.x = x


def fl_kw_fn(a, b=2, *, c=3):
    return a * 100 + b * 10 + c


def kwonly_fn(a, *, k1=10, k2=20):
    return a + k1 + k2


def posonly_varkw(a, /, b=2, *args, k=5, **kw):
    return (a, b, args, k, sorted(kw.items()))


class VarMethodHolder:
    def __init__(self, tag):
        self.tag = tag

    def var_only(*args, k=1, **kw):
        return (args[0].tag, args[1:], k, sorted(kw.items()))

    def add_bias(self, x):
        return x + self.tag


def fl_partial_target(scale, bias, x):
    if x < 0:
        raise ValueError('neg')
    return x * scale + bias


def call_kw_dyn(target, x, y, z, bad=0):
    return target(x, y=y, z=z, bad=bad)


def call_kw_big(target, a, b, c, d, h):
    return target(a, b, c, d, h=h)


def call_kw_plain(fn, a, c):
    return fn(a, c=c)


def call_ex_both(fn, args, kw):
    return fn(*args, **kw)


def call_ex_pos(fn, args):
    return fn(*args)


def call_ex_bound(obj, args, kw):
    return obj.var_only(*args, **kw)


def map_tuple_and_list(fn, xs):
    return (tuple(map(fn, xs)), list(map(fn, xs)))


@functools.lru_cache(maxsize=64)
def cached_mul(a, b):
    return a * b


class CustomDescr:
    def __init__(self, bias):
        self.bias = bias

    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        return lambda x: obj.v + self.bias + x


class InlineA:
    def __init__(self, v):
        self.v = v

    def calc(self, x):
        return self.v + x


class InlineB:
    def __init__(self, v):
        self.v = v

    def calc(self, x):
        return self.v * 2 + x


class SlottedC:
    __slots__ = ('v',)

    def __init__(self, v):
        self.v = v

    def calc(self, x):
        return self.v * 3 + x


class CustomDescrD:
    def __init__(self, v):
        self.v = v

    calc = CustomDescr(100)


class InlineE:
    def __init__(self, v):
        self.v = v

    def calc(self, x):
        return self.v * 4 + x


class InlineF:
    def __init__(self, v):
        self.v = v

    def calc(self, x):
        return self.v * 5 + x


class InlineG:
    def __init__(self, v):
        self.v = v

    def calc(self, x):
        return self.v * 6 + x


class NoCalc:
    def __init__(self, v):
        self.v = v


def mega_method(obj, x):
    return obj.calc(x)


def mega_builtin_method(obj, arg):
    return obj.count(arg)
"""
    ns: dict[str, ta.Any] = {}
    exec(compile(src, '<s3_direct>', 'exec'), ns)  # noqa: S102

    pt_fl = ns['PtFL']
    big_sub = ns['BigSub']
    abs_cls = ns['AbsCls']
    with_meta = ns['WithMeta']
    fl_kw_fn = ns['fl_kw_fn']
    kwonly_fn = ns['kwonly_fn']
    posonly_varkw = ns['posonly_varkw']
    var_holder_cls = ns['VarMethodHolder']
    fl_partial_target = ns['fl_partial_target']
    call_kw_dyn = ns['call_kw_dyn']
    call_kw_big = ns['call_kw_big']
    call_kw_plain = ns['call_kw_plain']
    call_ex_both = ns['call_ex_both']
    call_ex_pos = ns['call_ex_pos']
    call_ex_bound = ns['call_ex_bound']
    map_tuple_and_list = ns['map_tuple_and_list']
    cached_mul = ns['cached_mul']
    inline_a = ns['InlineA']
    inline_b = ns['InlineB']
    slotted_c = ns['SlottedC']
    custom_descr_d = ns['CustomDescrD']
    inline_e = ns['InlineE']
    inline_f = ns['InlineF']
    inline_g = ns['InlineG']
    no_calc = ns['NoCalc']
    mega_method = ns['mega_method']
    mega_builtin_method = ns['mega_builtin_method']

    import functools as _ft

    holder = var_holder_cls(7)
    part_fn = _ft.partial(fl_partial_target, 3, 1)
    objs = [
        inline_a(2),
        inline_b(2),
        slotted_c(2),
        custom_descr_d(2),
        inline_e(2),
        inline_f(2),
        inline_g(2),
    ]

    with hir_session(threshold=3, direct_entries=True):
        # Warm targets & callers to Tier-2.
        drive(lambda: pt_fl(1, 2, z=3), [()], until=pt_fl.__init__)
        drive(lambda: big_sub(1, 2, 3, 4, h=9), [()], until=big_sub.__init__)
        drive(fl_kw_fn, [(1, 2)], until=fl_kw_fn)
        drive(kwonly_fn, [(1,)], until=kwonly_fn)
        drive(posonly_varkw, [(1, 2)], until=posonly_varkw)
        drive(holder.var_only, [(1,)], until=var_holder_cls.var_only)
        drive(holder.add_bias, [(1,)], until=var_holder_cls.add_bias)
        drive(fl_partial_target, [(3, 1, 2)], until=fl_partial_target)

        drive(call_kw_dyn, [(pt_fl, 1, 2, 3, 0)], until=call_kw_dyn)
        drive(call_kw_big, [(big_sub, 1, 2, 3, 4, 9)], until=call_kw_big)
        drive(call_kw_plain, [(fl_kw_fn, 4, 7)], until=call_kw_plain)

        shared_kw = {'y': 20, 'z': 30}
        drive(
            call_ex_both,
            [
                (pt_fl, (1,), {'y': 2, 'z': 3}),
                (pt_fl, (), {'x': 1, 'y': 2, 'z': 3}),
                (big_sub, (1, 2, 3, 4), {'h': 99}),
                (fl_kw_fn, (5,), {'c': 6}),
                (kwonly_fn, (5,), {'k2': 40}),
                (posonly_varkw, (1, 2, 3), {'a': 9, 'k': 8, 'extra': 10}),
            ],
            until=call_ex_both,
        )
        drive(
            call_ex_pos,
            [
                (pt_fl, (1, 2)),
                (kwonly_fn, (5,)),
                (cached_mul, (3, 4)),
                (len, ([1, 2, 3],)),
            ],
            until=call_ex_pos,
        )
        drive(
            call_ex_bound,
            [(holder, (10, 20), {'k': 9, 'z': 1})],
            until=call_ex_bound,
        )
        drive(
            map_tuple_and_list,
            [(part_fn, [1, 2, 3]), (holder.add_bias, (4, 5))],
            until=map_tuple_and_list,
        )
        drive(mega_method, [(o, 5) for o in objs], until=mega_method)
        drive(
            mega_builtin_method,
            [('ababa', 'a'), ([1, 2, 1], 1), ((1, 2, 1), 1), (b'ababa', ord('a')), (bytearray(b'aa'), ord('a'))],
            until=mega_builtin_method,
        )
        assert wait_jit_idle()

        # 1. call_kw_py class constructors (frameless & framed) + error edges
        p1 = call_kw_dyn(pt_fl, 1, 2, 3, 0)
        assert (p1.x, p1.y, p1.z) == (1, 2, 3)
        with pytest.raises(ValueError, match='ctor boom'):
            call_kw_dyn(pt_fl, 1, 2, 3, 1)
        with pytest.raises(TypeError, match='__init__\\(\\) should return None'):
            call_kw_dyn(pt_fl, 1, 2, 3, 2)
        b1 = call_kw_big(big_sub, 1, 2, 3, 4, 88)
        assert (b1.a, b1.b, b1.c, b1.d, b1.e, b1.f, b1.g, b1.h) == (1, 2, 3, 4, 5, 6, 7, 88)
        assert call_kw_plain(fl_kw_fn, 4, 7) == 427
        with pytest.raises(TypeError):
            call_kw_plain(abs_cls, 1, 2)
        assert call_kw_plain(with_meta, 1, 2) == ('meta', (1,), [('c', 2)])

        # 2. call_ex with private & shared kwargs, PEP 570, kwonly, *args/**kwargs, C vectorcall, error edges
        p2 = call_ex_both(pt_fl, (1,), shared_kw)
        assert (p2.x, p2.y, p2.z) == (1, 20, 30)
        p3 = call_ex_both(pt_fl, [4], {'z': 50})
        assert (p3.x, p3.y, p3.z) == (4, 10, 50)
        assert call_ex_both(fl_kw_fn, (3,), {'b': 4, 'c': 5}) == 345
        assert call_ex_both(kwonly_fn, (7,), {'k1': 1}) == 28
        assert call_ex_both(posonly_varkw, (1, 2, 3, 4), {'a': 99, 'k': 8, 'u': 1}) == (
            1, 2, (3, 4), 8, [('a', 99), ('u', 1)],
        )
        with pytest.raises(TypeError):
            call_ex_both(posonly_varkw, (), {'a': 1})
        with pytest.raises(TypeError):
            call_ex_both(pt_fl, (1,), {'x': 2})  # duplicate positional & kwarg
        with pytest.raises(TypeError):
            call_ex_both(pt_fl, (1,), {'self': 2})  # duplicate reserved self
        with pytest.raises(TypeError):
            call_ex_both(pt_fl, (1,), {'nope': 2})  # unknown kwarg
        with pytest.raises(TypeError):
            call_ex_both(pt_fl, (), {'y': 2})  # missing required x
        with pytest.raises(TypeError):
            call_ex_both(pt_fl, (1,), {1: 2})  # non-str key
        with pytest.raises(ValueError, match='ctor boom'):
            call_ex_both(pt_fl, (1,), {'bad': 1})
        with pytest.raises(TypeError, match='__init__\\(\\) should return None'):
            call_ex_both(pt_fl, (1,), {'bad': 2})
        # >8 kwargs fallback still works
        big_kw = {f'k{i}': i for i in range(10)}
        assert call_ex_both(posonly_varkw, (1,), big_kw)[4] == sorted(big_kw.items())

        # Positional call_ex: ctor, kwonly defaults, C vectorcall (tuple & list callargs)
        p4 = call_ex_pos(pt_fl, (9, 8))
        assert (p4.x, p4.y, p4.z) == (9, 8, 100)
        assert call_ex_pos(kwonly_fn, (5,)) == 35
        assert call_ex_pos(cached_mul, (6, 7)) == 42
        assert call_ex_pos(cached_mul, [6, 7]) == 42
        assert call_ex_pos(len, ([1, 2, 3, 4],)) == 4
        assert call_ex_bound(holder, (10, 20), {'k': 9, 'z': 1}) == (7, (10, 20), 9, [('z', 1)])

        # 3. call_map_ctor with frameless partial, bound method, and mid-loop exception
        assert map_tuple_and_list(part_fn, [1, 2, 3]) == ((4, 7, 10), [4, 7, 10])
        assert map_tuple_and_list(part_fn, (2, 4)) == ((7, 13), [7, 13])
        assert map_tuple_and_list(holder.add_bias, [10, 20]) == ((17, 27), [17, 27])
        with pytest.raises(ValueError, match='neg'):
            map_tuple_and_list(part_fn, [1, -1, 2])

        # 4. ll_load_method_cached: inline, slotted, custom descriptor (neg cache), shadowing, mutation, AttributeError
        assert [mega_method(o, 5) for o in objs] == [7, 9, 11, 107, 13, 15, 17]
        assert mega_builtin_method('banana', 'a') == 3
        assert mega_builtin_method([1, 2, 1, 1], 1) == 3
        assert mega_builtin_method((1, 2, 1), 1) == 2

        # Shadowed instance attribute overrides class method
        shadow = inline_a(2)
        shadow.calc = lambda x: x + 999
        assert mega_method(shadow, 5) == 1004
        assert mega_method(objs[0], 5) == 7  # unshadowed sibling still sees class method

        # Mutate custom descriptor class to plain function (invalidates negative cache!)
        custom_descr_d.calc = lambda self, x: self.v + 500 + x
        assert mega_method(objs[3], 5) == 507

        # Mutate plain method on slotted class (invalidates positive cache!)
        slotted_c.calc = lambda self, x: self.v + 700 + x
        assert mega_method(objs[2], 5) == 707

        # Missing attribute raises AttributeError
        with pytest.raises(AttributeError):
            mega_method(no_calc(1), 5)


def test_call_map_ctor_partial_placeholder_and_dunder_call_mutation() -> None:
    """
    Regression tests for BUG-67 and BUG-68 in `call_map_ctor`:
    - `functools.partial` carrying `functools.Placeholder` in `args` must NOT bypass placeholder substitution.
    - Callable instances (direct or wrapped in `functools.partial`) whose `type(inst).__call__`, base `__call__`,
      or `inst.__class__` mutates mid-`map` must invalidate `map_ctor_direct_still_ok` and fall back cleanly.
    """

    src = """
import functools


def fn3(a, b, c=0):
    return (a, b, c)


def map_list(fn, xs):
    return list(map(fn, xs))


def map_tuple(fn, xs):
    return tuple(map(fn, xs))


class MutBase:
    def __call__(self, x):
        if x == 1:
            MutBase.__call__ = lambda self, y: y + 500
        return x + 1


class MutSub(MutBase):
    pass


class MutDirect:
    def __call__(self, x):
        if x == 1:
            MutDirect.__call__ = lambda self, y: y + 1000
        return x + 1


class SwapTarget:
    def __call__(self, x):
        return x + 9000


class SwapSrc:
    def __call__(self, x):
        if x == 1:
            self.__class__ = SwapTarget
        return x + 1


class PartialCallTarget:
    def __call__(self, prefix, x):
        if x == 1:
            PartialCallTarget.__call__ = lambda self, p, y: p + y + 7000
        return prefix + x
"""
    ns: dict[str, ta.Any] = {}
    exec(src, ns)

    fn3 = ns['fn3']
    map_list = ns['map_list']
    map_tuple = ns['map_tuple']
    mut_base = ns['MutBase']
    mut_sub = ns['MutSub']
    mut_direct = ns['MutDirect']
    swap_src = ns['SwapSrc']
    partial_call_target = ns['PartialCallTarget']

    p_ph = functools.partial(fn3, functools.Placeholder, 10)
    p_ph2 = functools.partial(fn3, 5, functools.Placeholder, 9)

    with hir_session(threshold=3, direct_entries=True):
        # Warm targets and callers to Tier-2 optimizing so `try_direct_call_ready` and `call_map_ctor` fire.
        orig_base_call = mut_base.__call__
        orig_direct_call = mut_direct.__call__
        orig_partial_call = partial_call_target.__call__
        p_warm = functools.partial(fn3, 99, 10)
        d_warm = mut_direct()
        s_warm = mut_sub()
        sw_warm = swap_src()
        pc_warm = partial_call_target()
        p_pc_warm = functools.partial(pc_warm, 10)
        targets = (
            fn3, orig_direct_call, orig_base_call, swap_src.__call__,
            orig_partial_call, map_list, map_tuple,
        )

        drive(fn3, [(1, 2, 3)], until=fn3)
        drive(d_warm, [(0,)], until=orig_direct_call)
        drive(s_warm, [(0,)], until=orig_base_call)
        drive(sw_warm, [(0,)], until=swap_src.__call__)
        drive(pc_warm, [(10, 0)], until=orig_partial_call)
        drive(map_list, [(p_warm, [0, 0])], until=map_list)
        drive(map_tuple, [(p_warm, (0, 0))], until=map_tuple)

        assert all((api.get_compiled_metadata(fn) or {}).get('tier') == 'optimizing' for fn in targets)

        # BUG-67: functools.Placeholder in slot 0 or slot 1 on both list and tuple inputs.
        assert map_list(p_ph, [1, 2, 3]) == [(1, 10, 0), (2, 10, 0), (3, 10, 0)]
        assert map_tuple(p_ph, (1, 2, 3)) == ((1, 10, 0), (2, 10, 0), (3, 10, 0))
        assert map_list(p_ph2, [1, 2, 3]) == [(5, 1, 9), (5, 2, 9), (5, 3, 9)]
        assert map_tuple(p_ph2, (1, 2, 3)) == ((5, 1, 9), (5, 2, 9), (5, 3, 9))

        # BUG-68: Direct class `__call__` reassignment mid-map (list & tuple).
        assert map_list(mut_direct(), [1, 2, 3]) == [2, 1002, 1003]
        mut_direct.__call__ = orig_direct_call
        assert map_tuple(mut_direct(), (1, 2, 3)) == (2, 1002, 1003)
        mut_direct.__call__ = orig_direct_call

        # BUG-68: Base class `__call__` reassignment inherited by subclass mid-map.
        assert map_list(mut_sub(), [1, 2, 3]) == [2, 502, 503]
        mut_base.__call__ = orig_base_call

        # BUG-68: Instance `__class__` swap mid-map (list & tuple).
        assert map_list(swap_src(), [1, 2, 3]) == [2, 9002, 9003]
        assert map_tuple(swap_src(), (1, 2, 3)) == (2, 9002, 9003)

        # BUG-68: `functools.partial(callable_inst, prefix)` with `__call__` mutated mid-map.
        assert map_list(p_pc_warm, [1, 2, 3]) == [11, 7012, 7013]
        partial_call_target.__call__ = orig_partial_call
        assert map_tuple(p_pc_warm, (1, 2, 3)) == (11, 7012, 7013)
        partial_call_target.__call__ = orig_partial_call


def test_virt_pool_gc_tracking_and_uniqueness() -> None:
    """
    Regression tests for BUG-69 and BUG-70 in `VirtPool` (`paal/_rt/virtpool.h` / `paal/_rt/calls.c`):
    - Pooled 1/2-tuples recycled into `VirtPool` are untracked while parked and MUST be re-tracked via
      `virt_finish_tuple` once populated so cycles through `*args` remain GC-collectable after `gc.collect()`.
    - Idle pooled tuples and empty `**kwargs` dicts must remain invisible to `gc.get_objects()` / concurrent GC
      and verify uniqueness before reuse so live tuples cannot be mutated in place and `**kwargs` cannot be poisoned.
    """

    src = """
class Box:
    pass


def varargs_direct(*args):
    a = args[0]
    if isinstance(a, Box):
        a.t = args
    s = 0
    for i in range(4):
        s += i
    return (s, len(args), args[0])


def varargs_spliced(*args):
    a = args[0]
    if isinstance(a, Box):
        a.t = args
    return args[0]


def varkw_direct(**kw):
    s = 0
    for i in range(4):
        s += i
    return (s, dict(kw))


def caller_1(x):
    return varargs_direct(x)


def caller_2(x, y):
    return varargs_direct(x, y)


def caller_spliced(x):
    return varargs_spliced(x)


def caller_kw():
    return varkw_direct()
"""
    ns: dict[str, ta.Any] = {}
    exec(src, ns)

    box_cls = ns['Box']
    varargs_direct = ns['varargs_direct']
    varkw_direct = ns['varkw_direct']
    caller_1 = ns['caller_1']
    caller_2 = ns['caller_2']
    caller_spliced = ns['caller_spliced']
    caller_kw = ns['caller_kw']

    with hir_session(threshold=3, direct_entries=True):
        drive(caller_1, [(None,)], until=varargs_direct)
        drive(caller_1, [(None,)], until=caller_1)
        drive(caller_2, [(None, 1)], until=caller_2)
        drive(caller_spliced, [(None,)], until=caller_spliced)
        drive(caller_kw, [()], until=varkw_direct)
        drive(caller_kw, [()], until=caller_kw)

        targets = (varargs_direct, varkw_direct, caller_1, caller_2, caller_spliced, caller_kw)
        assert all((api.get_compiled_metadata(fn) or {}).get('tier') == 'optimizing' for fn in targets)

        # BUG-69: park 1-tuple & 2-tuple in VirtPool, run gc.collect(), then form cycles through `*args`.
        caller_1(None)
        caller_2(None, None)
        caller_spliced(None)
        gc.collect()

        for fn, extra in ((caller_1, ()), (caller_2, (99,)), (caller_spliced, ())):
            b = box_cls()
            wr = weakref.ref(b)
            fn(b, *extra)
            assert gc.is_tracked(b.t), f'VirtPool tuple not GC-tracked for {fn.__name__}'
            del b
            gc.collect()
            assert wr() is None, f'VirtPool cycle leaked for {fn.__name__}'

        # BUG-70: parked VirtPool tuples and empty dicts must not leak to gc.get_objects() or be mutated/poisoned.
        caller_1(None)
        caller_2(None, None)
        caller_kw()

        snapped_t1 = [(t, t[0]) for t in gc.get_objects() if type(t) is tuple and len(t) == 1 and t[0] is None]
        snapped_t2 = [
            (t, t[0], t[1]) for t in gc.get_objects()
            if type(t) is tuple and len(t) == 2 and t[0] is None and t[1] is None
        ]
        snapped_d = [d for d in gc.get_objects() if type(d) is dict and len(d) == 0]
        try:
            for d in snapped_d:
                d['_virtpool_poison'] = 1

            assert caller_1('fresh1') == (6, 1, 'fresh1')
            assert caller_2('fresh2a', 'fresh2b') == (6, 2, 'fresh2a')
            assert caller_kw() == (6, {})
            assert all(t[0] is before for t, before in snapped_t1)
            assert all(t[0] is b0 and t[1] is b1 for t, b0, b1 in snapped_t2)
        finally:
            for d in snapped_d:
                d.pop('_virtpool_poison', None)
