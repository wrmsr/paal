"""
Float division and power specialized from feedback (docs/48): `/` on two floats, or a float and a compact int, is the
machine division with a zero divisor left to the interpreter; `**` is float_pow's plain case through libm's pow, every
special case and an overflow left to the interpreter. Both against the interpreter, on the values that take each path.
"""
import math

import pytest

from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend


##


_SRC = """
def div(a, b):
    return a / b

def pw(a, b):
    return a ** b

def chain(a, b, c):
    x = a / b
    y = x ** c
    x /= c
    y **= 0.5
    return x - y
"""


def _make() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<float_ops>', 'exec'), ns)  # noqa: S102
    return ns


def _outcome(fn, *args):  # noqa: ANN001, ANN002, ANN202
    try:
        r = fn(*args)
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, str(e)
    if isinstance(r, float):
        return 'ok', type(r).__name__, 'nan' if math.isnan(r) else r.hex()
    return 'ok', type(r).__name__, repr(r)


_VALUES = [
    0.0, -0.0, 1.0, -1.0, 2.0, -2.0, 0.5, 3.7, -3.7, 1e-320, 1e308, -1e308, 1e-200, 1e200, math.inf, -math.inf,
    math.nan, 3, -3, 0, 2 ** 40, True,
]


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


@pytest.mark.parametrize('name', ['div', 'pw'])
@pytest.mark.parametrize('warm', [(1.5, 2.5), (3, 2.5), (2.5, 3)])
def test_matches_the_interpreter(name: str, warm: tuple) -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(ns[name], *warm)
        kind = 'float' if all(type(w) is float for w in warm) else 'floatmix'
        assert any(s.startswith(kind + ':') for s in md.get('specialized', {}).values()), md
        for a in _VALUES:
            for b in _VALUES:
                if name == 'pw' and isinstance(a, int) and isinstance(b, int):
                    continue  # (an int power - 2 ** 40 ** 2 ** 40 - is no float op, and never finishes)
                assert _outcome(ns[name], a, b) == _outcome(ref[name], a, b), (name, a, b)


def test_a_chain_stays_unboxed() -> None:
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(ns['chain'], 7.0, 2.0, 3.0)
        assert sorted(set(md.get('specialized', {}).values())) == ['float:div', 'float:pow', 'float:sub'], md
        for args in ((7.0, 2.0, 3.0), (7.0, 0.0, 3.0), (7.0, 2.0, 0.0), (-7.0, 2.0, 0.5), (1e300, 1e-10, 3.0)):
            assert _outcome(ns['chain'], *args) == _outcome(ref['chain'], *args), args
        assert (get_compiled_metadata(ns['chain']) or {}).get('kind') == 'optimized'


_CMP_SRC = """
def lt(a, b):
    return a < b

def le(a, b):
    return a <= b

def eq(a, b):
    return a == b

def ne(a, b):
    return a != b

def gt(a, b):
    return a > b

def ge(a, b):
    return a >= b

def chained(a, b):
    x = a * b
    return x > 4.0 and a - b < x
"""


@pytest.mark.parametrize('warm', [(1.5, 2.5), (3, 2.5), (2.5, 3)])
def test_comparisons_match_the_interpreter(warm: tuple) -> None:
    # CPython's COMPARE_OP_FLOAT (docs/48): an IEEE compare - ordered but for != - on two floats or a float and a
    # compact int; NaN, signed zeros, infinities and a big int against the interpreter
    ns: dict = {}
    ref: dict = {}
    exec(compile(_CMP_SRC, '<float_cmp>', 'exec'), ns)  # noqa: S102
    exec(compile(_CMP_SRC, '<float_cmp>', 'exec'), ref)  # noqa: S102
    with jit_session(threshold=1, specialize=True):
        for name in ('lt', 'le', 'eq', 'ne', 'gt', 'ge', 'chained'):
            md = drive_to_optimized(ns[name], *warm)
            assert any(s.startswith('fcmp:') for s in md.get('specialized', {}).values()), (name, md)
            for a in _VALUES:
                for b in _VALUES:
                    assert _outcome(ns[name], a, b) == _outcome(ref[name], a, b), (name, a, b)
