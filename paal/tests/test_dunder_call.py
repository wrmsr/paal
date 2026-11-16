"""
An instance called is its type's `__call__`, called as a method (docs/71).

`obj(a)` reaches a Python `__call__` through tp_call - an argument tuple, a lookup, a bound call - at three times a
plain call's instructions under either engine. Where a CALL's callable stayed an instance of one type whose
`__call__` is a plain function, the optimizing tier rewrites the window to the method call it is, guarded on the
type and its version, and makes it as it makes any other.
"""
import functools
import traceback

import pytest

from .. import get_compiled_metadata
from ..api import get_default_engine
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


_SRC = """
import functools


class Adder:
    def __init__(self, k):
        self.k = k
        self.calls = 0

    def __call__(self, x, y=10):
        self.calls += 1
        return self.k + x + y


class Other:
    def __call__(self, x, y=10):
        return ('other', x, y)


class Raiser:
    def __call__(self, x):
        raise KeyError(x)


class Gen:
    def __call__(self, n):
        for i in range(n):
            yield i


class Static:
    @staticmethod
    def __call__(x):
        return ('static', x)


def call1(f, x):
    return f(x)


def call2(f, x, y):
    return f(x, y)


def call_kw(f, x):
    return f(x, y=1)


def call_gen(f, n):
    return list(f(n))
"""


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def _ns() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<dunder_call>', 'exec'), ns)  # noqa: S102
    return ns


def _hot(fn, *args) -> dict:  # noqa: ANN001, ANN002
    drive_to_optimized(fn, *args)
    for _ in range(200):
        fn(*args)
    wait_jit_idle()
    for _ in range(50):
        fn(*args)
    wait_jit_idle()
    return dict(get_compiled_metadata(fn) or {})


def test_an_instance_call_is_made_as_its_types_method() -> None:
    ns = _ns()
    a = ns['Adder'](5)
    with jit_session(threshold=1, specialize=True):
        assert ns['call1'](a, 1) == 16
        md = _hot(ns['call1'], a, 1)
        if get_default_engine() is None:
            assert md.get('dunder_calls'), md.get('kind')
        before = a.calls
        assert ns['call1'](a, 2) == 17
        assert ns['call2'](a, 2, 3) == 10
        assert a.calls == before + 2


def test_another_type_at_the_site_is_still_called_right() -> None:
    ns = _ns()
    a = ns['Adder'](5)
    with jit_session(threshold=1, specialize=True):
        _hot(ns['call1'], a, 1)
        assert ns['call1'](ns['Other'](), 7) == ('other', 7, 10)
        assert ns['call1'](ns['Static'](), 7) == ('static', 7)
        assert ns['call1'](functools.partial(max, 3), 9) == 9
        assert ns['call1'](len, 'abc') == 3
        assert ns['call1'](ns['Adder'], 2).k == 2   # (a class: constructs)
        assert ns['call1'](a, 1) == 16


def test_a_call_reassigned_on_the_class_is_seen() -> None:
    ns = _ns()
    a = ns['Adder'](5)
    with jit_session(threshold=1, specialize=True):
        _hot(ns['call1'], a, 1)
        assert ns['call1'](a, 1) == 16
        ns['Adder'].__call__ = lambda self, x, y=0: ('new', x, y)
        assert ns['call1'](a, 1) == ('new', 1, 0)
        del ns['Adder'].__call__
        with pytest.raises(TypeError):
            ns['call1'](a, 1)


def test_a_call_set_on_the_instance_is_not() -> None:
    ns = _ns()
    a = ns['Adder'](5)
    with jit_session(threshold=1, specialize=True):
        _hot(ns['call1'], a, 1)
        a.__call__ = lambda x: 'instance'   # (a special method is looked up on the type)
        assert ns['call1'](a, 1) == 16


def test_the_wrong_number_of_arguments_is_the_interpreters_error() -> None:
    ns = _ns()
    a = ns['Adder'](5)
    try:
        a(1, 2, 3)
    except TypeError as e:
        expect = str(e)
    with jit_session(threshold=1, specialize=True):
        _hot(ns['call2'], a, 1, 2)

        def three(f):  # noqa: ANN001, ANN202
            return f(1, 2, 3)

        for _ in range(300):
            with pytest.raises(TypeError) as ei:
                three(a)
            assert str(ei.value) == expect
        wait_jit_idle()
        with pytest.raises(TypeError) as ei:
            three(a)
        assert str(ei.value) == expect


def test_an_exception_out_of_it_has_its_frame() -> None:
    ns = _ns()
    r = ns['Raiser']()
    with jit_session(threshold=1, specialize=True):
        _hot(ns['call1'], ns['Adder'](1), 1)
        for _ in range(300):
            with pytest.raises(KeyError):
                ns['call1'](r, 'k')
        wait_jit_idle()
        with pytest.raises(KeyError) as ei:
            ns['call1'](r, 'k')
        assert ei.value.args == ('k',)
        assert [f.name for f in traceback.extract_tb(ei.value.__traceback__)][-2:] == ['call1', '__call__']


def test_a_keyword_call_and_a_generator_call() -> None:
    ns = _ns()
    a = ns['Adder'](5)
    g = ns['Gen']()
    with jit_session(threshold=1, specialize=True):
        _hot(ns['call_kw'], a, 1)
        assert ns['call_kw'](a, 2) == 8
        _hot(ns['call_gen'], g, 4)
        assert ns['call_gen'](g, 5) == [0, 1, 2, 3, 4]
