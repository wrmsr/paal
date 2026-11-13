# ruff: noqa: S101
"""
LOAD_GLOBAL's forms (docs/66) against the interpreter: a global and a builtin read where the specializer found them,
and what their guards are there for - a name rebound, deleted, shadowed; the dicts grown; the same code run with
other globals, a copy of them, a dict that is not exactly a dict.
"""
import builtins
import gc
import sys
import threading
import types
import typing as ta

from ... import get_code_state
from ...testing import native_backend
from ...testing import wait_jit_idle
from ..testing import compiled
from ..testing import forms_compiled
from ..testing import rote_session
from ..testing import warm
from .attr_support import Script
from .attr_support import balanced
from .attr_support import counters
from .attr_support import hammer
from .attr_support import namespace
from .attr_support import scripted
from .attr_support import sites_of


_SRC = """
G = 5

def helper(x):
    return ('helper', x)

def f(x):
    return G, helper(x), len(str(x)), abs(-x), G
"""


def _world(src: str = _SRC) -> dict[str, ta.Any]:
    # builtins of its own, so that what a test does to them is done to no one else
    return namespace(src, __builtins__=dict(vars(builtins)))


def _setitem(d: dict[str, ta.Any], name: str, value: ta.Any) -> ta.Callable[[], None]:
    return lambda: d.__setitem__(name, value)


def _delitem(d: dict[str, ta.Any], name: str) -> ta.Callable[[], None]:
    return lambda: d.__delitem__(name)


def test_a_global_and_a_builtin() -> None:
    if not native_backend():
        return

    def make() -> Script:
        g = _world()
        b = g['__builtins__']

        def grow() -> None:
            for i in range(200):  # the globals' keys replaced, several times over
                g[f'n{i}'] = i

        return Script(
            g['f'],
            [(1,), (22,)],
            [
                _setitem(g, 'G', 'rebound'),  # a value replaced: the keys as they were
                (3,),
                _setitem(g, 'helper', lambda x: 'another helper'),
                (4,),
                _setitem(g, 'len', lambda s: 'a global len'),  # a builtin shadowed: a key added to the globals
                (5,),
                _delitem(g, 'len'),
                (6,),
                _setitem(b, 'abs', lambda v: 'another abs'),  # a builtin replaced where it is
                (7,),
                _delitem(b, 'abs'),
                (8,),
                _setitem(b, 'abs', abs),
                (9,),
                _delitem(g, 'G'),
                (10,),
                _setitem(b, 'G', 'a builtin now'),
                (11,),
                _setitem(g, 'G', 'a global again'),
                (12,),
                grow,
                (13,),
                _delitem(g, 'helper'),
                (14,),
            ],
        )

    scripted(make, expect_forms={'LOAD_GLOBAL_MODULE', 'LOAD_GLOBAL_BUILTIN'})


def test_the_same_code_with_other_globals() -> None:
    if not native_backend():
        return
    g = _world('G = "one"\ndef f():\n    return G, len("abc")\n')
    f = g['f']
    code = f.__code__
    warm(f, [()])  # (the dicts have their keys' versions from here: what is copied from them now has them too)

    def hooked_len(s: str) -> str:
        return 'a hooked len'

    class Hooked(dict):
        def __getitem__(self, name: str) -> ta.Any:
            if name == 'G':
                return 'a hooked G'
            if name == 'len':
                return hooked_len
            return dict.__getitem__(self, name)

    def read_elsewhere(d: dict[str, ta.Any]) -> None:
        # a dict read by a thread that is not its owner is marked shared from then on - as the code's own globals
        # and builtins are: what is left to tell a copy of them from them is that it is not exactly a dict
        t = threading.Thread(target=lambda: dict.get(d, 'G'))
        t.start()
        t.join()

    # a copy has the keys of what it copies, version and all - and is not marked shared (attr.guard_shared)
    copied = dict(g)
    copied['G'] = 'copy'
    hooked_globals = Hooked(g)
    read_elsewhere(hooked_globals)
    fns = [
        f,
        types.FunctionType(code, copied),
        types.FunctionType(code, {'__builtins__': g['__builtins__'], 'f': None, 'G': 'other', 'more': 1}),
        types.FunctionType(code, {**g, 'len': lambda s: 'a global len', 'G': 'shadowing'}),
        types.FunctionType(code, hooked_globals),
    ]
    want = [fn() for fn in fns]
    assert want[0] == ('one', 3) and want[1] == ('copy', 3) and want[4] == ('a hooked G', 'a hooked len'), want
    warm(f, [()])  # (the calls above ran the same bytecode: as f alone leaves it)
    with rote_session():
        md = compiled(f)
        assert wait_jit_idle()
        assert {'LOAD_GLOBAL_MODULE', 'LOAD_GLOBAL_BUILTIN'} <= forms_compiled(md), md['sites']
        for _ in range(60):
            assert [fn() for fn in fns] == want
        # builtins that are not exactly a dict, under the very globals - the dict itself - the code is specialized with
        builtins_ = g['__builtins__']
        g['__builtins__'] = Hooked(builtins_)
        read_elsewhere(g['__builtins__'])
        hooked_builtins = types.FunctionType(code, g)
        g['__builtins__'] = builtins_
        for _ in range(60):
            assert hooked_builtins() == ('one', 'a hooked len')
            assert f() == ('one', 3)
        copied['later'] = 1
        assert [fn() for fn in fns] == want


def test_a_copy_of_the_globals_is_read_the_long_way() -> None:
    if not native_backend():
        return
    # dict(g) has g's keys, version and all - the interpreter's guards pass on it - and is not marked shared, as g is
    # since the specializer took its keys' version: the engine's own guard (attr.guard_shared) is what its reads miss
    g = _world('G = "one"\ndef f():\n    return G, len("abc")\n')
    f = g['f']
    warm(f, [()])
    copied = dict(g)
    copied['G'] = 'copy'
    on_copy = types.FunctionType(f.__code__, copied)
    sites = sites_of(f, 'LOAD_GLOBAL')
    before = counters(f, sites)
    for _ in range(20):
        assert on_copy() == ('copy', 3)
    assert counters(f, sites) == before  # (the interpreter's fast paths took the copy)
    with rote_session():
        compiled(f)
        assert wait_jit_idle()
        state = (counters(f, sites), get_code_state(f)['deopts'])
        for _ in range(20):
            assert f() == ('one', 3)
        assert (counters(f, sites), get_code_state(f)['deopts']) == state
        assert on_copy() == ('copy', 3)
        assert (counters(f, sites), get_code_state(f)['deopts']) != state
        for _ in range(200):
            assert on_copy() == ('copy', 3)
            assert f() == ('one', 3)


def test_globals_are_referenced_not_taken() -> None:
    if not native_backend():
        return
    # a value with a reference count of this thread's, and (helper, len) ones that need none
    g = _world('G = [1]\ndef helper():\n    pass\ndef f():\n    return G, helper, len, G\n')
    balanced(g['f'], (), [g['G'], g['helper'], len], expect_forms={'LOAD_GLOBAL_MODULE', 'LOAD_GLOBAL_BUILTIN'})


def test_threads_reading_while_the_globals_change() -> None:
    if not native_backend():
        return
    g = _world('G = 0\ndef f(x):\n    return G, len(x), abs(-1), G\n')
    b = g['__builtins__']
    f = g['f']
    values = [(i, str(i)) for i in range(16)]  # (objects with reference counts, not immortal small ints)
    ok_g = {*values, 0, 'a builtin G'}

    def my_len(x: ta.Any) -> str:
        return 'a global len'

    def my_abs(x: ta.Any) -> str:
        return 'another abs'

    def work() -> None:
        try:
            got = f('ab')
        except NameError:
            return  # (G deleted, and not a builtin just then)
        assert got[0] in ok_g and got[3] in ok_g, got
        assert got[1] in (2, 'a global len'), got
        assert got[2] in (1, 'another abs'), got

    n = 0

    def mutate() -> None:
        nonlocal n
        n += 1
        j = n % 10
        if j == 0:
            g['len'] = my_len
        elif j == 1:
            g['G'] = values[n % len(values)]
        elif j == 2:
            g.pop('len', None)
        elif j == 3:
            g[f'n{n % 211}'] = n  # the globals' keys, and now and then their size
        elif j == 4:
            b['abs'] = my_abs
        elif j == 5:
            g.pop('G', None)
        elif j == 6:
            b['G'] = 'a builtin G'
            b[f'n{n % 53}'] = n
        elif j == 7:
            g['G'] = values[n % len(values)]
            b.pop('G', None)
        elif j == 8:
            b['abs'] = abs
            g.pop(f'n{(n + 100) % 211}', None)
        else:
            b.pop(f'n{(n + 20) % 53}', None)

    def clear() -> None:
        g['G'] = 0
        gc.collect()

    for _ in range(40):
        work()
    clear()
    before = [sys.getrefcount(v) for v in values]
    with rote_session():
        hammer(work, mutate)
    clear()
    after = [sys.getrefcount(v) for v in values]
    assert after == before, (before, after)
