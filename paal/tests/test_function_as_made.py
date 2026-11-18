"""
A function changed after the code that calls it was compiled (docs/74).

Assigning a function's `__code__` changes neither the function's identity nor the version of the type it is found on,
and `PyFunction_SetVectorcall` changes nothing a guard used to read at all. Either way the body spliced into a caller,
or the frame a direct call pushes for the function's code, is no longer what a call of the function runs. A spliced
body's guard now reads the function's version - which any such change clears - and every path of the runtime that
pushes a function's frame itself first asks whether the function is still called that way.
"""
import typing as ta

import pytest

from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import wait_jit_idle


_SRC = """
class View:
    __slots__ = ('_n',)

    def __init__(self, n):
        self._n = n

    def label(self):
        return 'first'

    @property
    def tag(self):
        return 'first'

def second(self):
    return 'second'

def init2(self, n):
    self._n = n + 100

def free():
    return 'first'

def free2():
    return 'second'

def render(v):
    return v.label()

def read(v):
    return v.tag

def make(n):
    return View(n)._n

def call_free():
    return free()

def looped(x):
    while x is None:  # (a loop on its hot path keeps a callee out of the inliner)
        pass
    return x + 1

def call_looped(x):
    return looped(x)

def call_star(args):
    return looped(*args)
"""


def _ns() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<as-made>', 'exec'), ns)  # noqa: S102
    return ns


def _optimized(fn, *args):  # noqa: ANN001, ANN002, ANN202
    md: ta.Mapping[str, ta.Any] | None = drive_to_optimized(fn, *args)
    for _ in range(8):  # (a caller that tiered up before its callee landed recompiles when it does)
        assert wait_jit_idle()
        for _ in range(80):
            fn(*args)
        md = get_compiled_metadata(fn)
    return md


def test_a_spliced_method_follows_its_functions_code() -> None:
    ns = _ns()
    view, render, second = ns['View'], ns['render'], ns['second']
    v = view(1)
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(view.label, v)
        md = _optimized(render, v)
        if md.get('kind') == 'optimized':  # (the built-in engine: the call is a splice there)
            assert md.get('inlined'), md
        assert render(v) == 'first'
        original = view.label.__code__
        view.label.__code__ = second.__code__
        try:
            assert [render(v) for _ in range(200)] == ['second'] * 200
        finally:
            view.label.__code__ = original


def test_a_spliced_getter_follows_its_functions_code() -> None:
    ns = _ns()
    view, read, second = ns['View'], ns['read'], ns['second']
    v = view(1)
    fget = view.__dict__['tag'].fget
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(fget, v)
        _optimized(read, v)
        assert read(v) == 'first'
        original = fget.__code__
        fget.__code__ = second.__code__
        try:
            assert [read(v) for _ in range(200)] == ['second'] * 200
        finally:
            fget.__code__ = original


def test_a_spliced_constructor_follows_its_inits_code() -> None:
    ns = _ns()
    view, make, init2 = ns['View'], ns['make'], ns['init2']
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(view.__init__, view(0), 1)
        _optimized(make, 1)
        assert make(1) == 1
        original = view.__init__.__code__
        view.__init__.__code__ = init2.__code__
        try:
            assert [make(1) for _ in range(200)] == [101] * 200
        finally:
            view.__init__.__code__ = original


def test_a_spliced_function_follows_its_code() -> None:
    ns = _ns()
    free, free2, call_free = ns['free'], ns['free2'], ns['call_free']
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(free)
        _optimized(call_free)
        assert call_free() == 'first'
        original = free.__code__
        free.__code__ = free2.__code__
        try:
            assert [call_free() for _ in range(200)] == ['second'] * 200
        finally:
            free.__code__ = original


@pytest.mark.parametrize('shape', ['method', 'getter', 'function', 'known', 'star'])
def test_a_replaced_vectorcall_is_called(shape: str) -> None:
    testcapi = pytest.importorskip('_testcapi')
    ns = _ns()
    view = ns['View']
    v = view(1)
    target, caller, args, before = {
        'method': (view.label, ns['render'], (v,), 'first'),
        'getter': (view.__dict__['tag'].fget, ns['read'], (v,), 'first'),
        'function': (ns['free'], ns['call_free'], (), 'first'),
        'known': (ns['looped'], ns['call_looped'], (1,), 2),
        'star': (ns['looped'], ns['call_star'], ((1,),), 2),
    }[shape]
    with jit_session(threshold=1, specialize=True):
        if shape in ('method', 'getter'):
            drive_to_optimized(target, v)
        elif shape == 'function':
            drive_to_optimized(target)
        else:
            drive_to_optimized(target, 1)
        _optimized(caller, *args)
        assert caller(*args) == before
        testcapi.function_setvectorcall(target)  # (its calls now answer 'overridden', as CPython's test_call has it)
        assert [caller(*args) for _ in range(200)] == ['overridden'] * 200
