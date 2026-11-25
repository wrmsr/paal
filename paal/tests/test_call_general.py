"""
`f(*args)`, and a callee that takes `*args` or `**kwargs`, have their frames pushed directly (docs/72).

Both went to CPython's general call - PyObject_Call or the vectorcall, `_PyEval_Vector`, the eval-frame hook - at
1,400-1,500 instructions where a plain call is 420: ceval pushes these frames itself (`_PY_FRAME_EX`,
`_PY_FRAME_GENERAL`, `_PY_FRAME_KW`) but not under a hook. The runtime now does what ceval does, with the
interpreter's own binding (`_PyEvalFramePushAndInit`), so every result and every TypeError here is compared with
what the interpreter gave for the same call before the JIT was on.
"""
import gc
import sys
import traceback
import typing as ta

import pytest

from ..runtime import _RUNTIME
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


_SRC = """
class O:
    def __init__(self):
        self.v = None

    def one(self, x):
        self.v = x
        return ('one', x)

    def dflt(self, x, y=7):
        return ('dflt', x, y)

    def star(self, *args):
        return ('star', args)

    def both(self, a, *args, k=3, **kwargs):
        return ('both', a, args, k, sorted(kwargs.items()))

    def gen(self, n):
        for i in range(n):
            yield i

    def boom(self, x):
        raise KeyError(x)

    @staticmethod
    def static(x):
        return ('static', x)

    @classmethod
    def cls(cls, x):
        return ('cls', cls.__name__, x)


def plain(x):
    return ('plain', x)


def two(x, y=5):
    return ('two', x, y)


def va(*args, **kwargs):
    return ('va', args, sorted(kwargs.items()))


def kwonly(a, *, k):
    return ('kwonly', a, k)


def lead(a, *rest):
    return ('lead', a, rest)


def call_ex(f, args):
    return f(*args)


def call_ex_kw(f, args, kwargs):
    return f(*args, **kwargs)


def call_ex_lead(f, a, args):
    return f(a, *args)


def call0(f):
    return f()


def call1(f, x):
    return f(x)


def call3(f, x, y, z):
    return f(x, y, z)


def call_kw(f, x):
    return f(x, k=9)


def call_kw2(f, x):
    return f(a=x, zz=1)


def call_gen_ex(f, args):
    return list(f(*args))


def depth(n, args):
    if n == 0:
        return 0
    return 1 + depth(*(n - 1, args))
"""


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def _ns() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<call_general>', 'exec'), ns)  # noqa: S102
    return ns


def _outcome(fn: ta.Callable[..., ta.Any], *args: ta.Any) -> tuple[str, ta.Any]:
    try:
        return ('ok', fn(*args))
    except Exception as e:  # noqa: BLE001
        return (type(e).__name__, str(e))


def _cases(ns: dict) -> list[tuple[ta.Callable[..., ta.Any], tuple[ta.Any, ...]]]:
    o = ns['O']()
    ex, ex_kw, ex_lead = ns['call_ex'], ns['call_ex_kw'], ns['call_ex_lead']
    out: list[tuple[ta.Callable[..., ta.Any], tuple[ta.Any, ...]]] = []
    callees = [
        ns['plain'], ns['two'], ns['va'], ns['kwonly'], ns['lead'], o.one, o.dflt, o.star, o.both, o.static, o.cls,
        ns['O'].one, ns['O'].static, ns['O'].cls, len, ns['O'], dict, max,
    ]
    argsets: list[ta.Any] = [
        (), (1,), (1, 2), (1, 2, 3), (o, 4), tuple(range(8)), tuple(range(9)), tuple(range(12)),
        [1], [1, 2], 'ab', iter((1, 2)), {'q': 1},
    ]
    for f in callees:
        for a in argsets:
            if hasattr(a, '__next__'):
                continue  # (an iterator is used up by the interpreter's run; made fresh below)
            out.append((ex, (f, a)))
            out.append((ex_kw, (f, a, {})))
            out.append((ex_kw, (f, a, {'k': 2})))
            out.append((ex_kw, (f, a, {'x': 2, 'zz': 3})))
            out.append((ex_lead, (f, 0, a)))
        out.append((ns['call0'], (f,)))
        out.append((ns['call1'], (f, 1)))
        out.append((ns['call3'], (f, 1, 2, 3)))
        out.append((ns['call_kw'], (f, 1)))
        out.append((ns['call_kw2'], (f, 1)))
    out.append((ex, (ns['plain'], 5)))       # not iterable: the interpreter's own message
    out.append((ex, (o.one, None)))
    out.append((ex_kw, (ns['plain'], (1,), 5)))
    return out


def test_every_shape_gives_what_the_interpreter_gives() -> None:
    ns = _ns()
    cases = _cases(ns)
    expect = [_outcome(fn, *args) for fn, args in cases]
    assert sum(1 for kind, _ in expect if kind == 'ok') > 100
    assert sum(1 for kind, _ in expect if kind == 'TypeError') > 100
    with jit_session(threshold=1):
        for round_ in range(6):
            for (fn, args), want in zip(cases, expect):
                got = _outcome(fn, *args)
                if want[0] == 'ok' and isinstance(want[1], ns['O']):
                    assert got[0] == 'ok' and isinstance(got[1], ns['O'])  # (a class called: a new instance)
                else:
                    assert got == want, (round_, fn.__name__, args)
            wait_jit_idle()


def test_an_iterator_of_arguments_is_used_once() -> None:
    ns = _ns()
    want = ns['call_ex'](ns['va'], iter((1, 2)))
    with jit_session(threshold=1):
        for _ in range(300):
            assert ns['call_ex'](ns['va'], iter((1, 2))) == want
        wait_jit_idle()
        assert ns['call_ex'](ns['va'], iter((1, 2))) == want


def test_no_reference_is_kept_or_dropped() -> None:
    ns = _ns()
    o = ns['O']()
    marks = [object() for _ in range(4)]
    args = (marks[0], )
    kw = {'k': marks[1]}

    def run() -> None:
        ns['call_ex'](o.one, args)
        ns['call_ex'](ns['va'], args)
        ns['call_ex'](o.star, args)
        ns['call_ex_kw'](o.both, args, kw)
        ns['call_ex_kw'](o.both, args, {})
        ns['call1'](ns['va'], marks[2])
        ns['call_kw'](o.both, marks[3])
        o.v = None
        for bad in ((), (1, 2, 3)):
            with pytest.raises(TypeError):
                ns['call_ex'](o.one, (*bad,) if bad else ())
            with pytest.raises(TypeError):
                ns['call_ex'](ns['kwonly'], (marks[0],))

    with jit_session(threshold=1):
        for _ in range(300):
            run()
        wait_jit_idle()
        for _ in range(10):
            compiles = _RUNTIME.compiles
            for _ in range(100):
                run()
            wait_jit_idle()
            if _RUNTIME.compiles == compiles:
                break
        gc.collect()
        before = [sys.getrefcount(x) for x in (*marks, args, kw, o, ns['va'], ns['O'].one)]
        for _ in range(500):
            run()
        wait_jit_idle()
        gc.collect()
        after = [sys.getrefcount(x) for x in (*marks, args, kw, o, ns['va'], ns['O'].one)]
    assert after == before


def test_an_exception_out_of_the_callee_has_both_frames() -> None:
    ns = _ns()
    o = ns['O']()
    with jit_session(threshold=1):
        for _ in range(300):
            with pytest.raises(KeyError):
                ns['call_ex'](o.boom, ('k',))
        wait_jit_idle()
        with pytest.raises(KeyError) as ei:
            ns['call_ex'](o.boom, ('k',))
        assert ei.value.args == ('k',)
        assert [f.name for f in traceback.extract_tb(ei.value.__traceback__)][-2:] == ['call_ex', 'boom']
        # a binding error is raised in the caller: the callee's frame never started
        with pytest.raises(TypeError) as ei2:
            ns['call_ex'](o.one, ())
        assert [f.name for f in traceback.extract_tb(ei2.value.__traceback__)][-1] == 'call_ex'


def test_a_generator_function_called_with_star_args() -> None:
    ns = _ns()
    o = ns['O']()
    with jit_session(threshold=1):
        for _ in range(300):
            assert ns['call_gen_ex'](o.gen, (4,)) == [0, 1, 2, 3]
        wait_jit_idle()
        assert ns['call_gen_ex'](o.gen, (5,)) == [0, 1, 2, 3, 4]


def test_recursion_through_star_args_is_a_recursion_error() -> None:
    ns = _ns()
    with jit_session(threshold=1):
        for _ in range(300):
            assert ns['depth'](20, None) == 20
        wait_jit_idle()
        assert ns['depth'](50, None) == 50
        with pytest.raises(RecursionError):
            ns['depth'](10 ** 6, None)
        assert ns['depth'](50, None) == 50
