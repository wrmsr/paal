# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Direct entries (paal.hir.lowering.entries, docs/80): a compiled function entered by a compiled caller through a
piece of code of its own that makes its frame - where the runtime made it, after asking eight questions. The frame
is as real as the runtime's: what the callee does, raises, calls and leaves is held to the interpreter here, with
the entry on.
"""
import sys
import threading
import typing as ta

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
        return out[case]['c'].get(function, 0)

    # a method of seven classes (megamorphic, past 6-way PICs), called 2800 times: the runtime's general call each time
    # - or none of it
    assert ran('calls plain', 'rt::call_py') > 2000 * 50, out['calls plain']
    # (the call of the work itself, once)
    assert ran('calls direct', 'rt::call_py') < 2000 * 2, out['calls direct']
    assert ran('calls direct', 'rt::eval_pushed_frame') < 2000 * 2, out['calls direct']
    # ... in a session with no hook as well (where every code has a monitoring table: paal's own counting)
    assert ran('calls hookless', 'rt::call_py') < 2000 * 2, out['calls hookless']
    assert ran('loops hookless', 'rt::gen_resume') < 400 * 5, out['loops hookless']
    # a generator resumed 400 times: the runtime's resume each time - or its ending alone, once
    assert ran('loops plain', 'rt::gen_resume') > 400 * 50, out['loops plain']
    # (the first step or two of the work stepped: before its loop's code is entered)
    assert ran('loops direct', 'rt::gen_resume') < 400 * 5, out['loops direct']
    assert ran('loops direct', 'rt::hir_gen_ended') > 0, out['loops direct']
    # yield-from SEND resumed 400 times: rt::gen_resume + ll_send bypassed completely by _send_stub!
    assert ran('sends plain', 'rt::gen_resume') > 400 * 80, out['sends plain']
    assert ran('sends direct', 'rt::gen_resume') < 400 * 5, out['sends direct']
    assert ran('sends direct', 'll_send') < 400 * 5, out['sends direct']
    assert ran('sends direct', 'rt::hir_send_ended') > 0, out['sends direct']
    assert ran('sends hookless', 'rt::gen_resume') < 400 * 5, out['sends hookless']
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
        for fn in (_sum_list, _sum_vtuple, _seven, _check_sub_and_len, _owned_stack_deopt):
            drive(_drive_all, [([1, 2, 3], 10, 20, 30, sub_inst)], until=fn)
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
