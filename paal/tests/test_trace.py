"""
The trace optimizer's first slice: unboxed forwarding of int add/sub across ops.

Register mode's VStack gains a third entry kind - _Unboxed, a raw Py_ssize_t in a machine register of known-int type. A
specialized int add/sub (const or non-const) reads its operands (an already-unboxed one is used directly; a boxed one is
guarded int+compact and unboxed), does one machine op, and - if the result stays compact (|r| < 2**30) - pushes the
result UNBOXED, deferring the rebox. So a chain a + b - c + 1 - ... does one rebox at the end, not one per op, with
no intermediate safepoint (an int close is not a safepoint: int has no __del__ and is not GC-tracked). Any guard miss or
overflow materializes the live unboxed intermediates (reboxing each to its localsplus slot) and deopts to ceval.

These tests drive the real runtime: warm to baseline, run hot to tier up to the optimizing tier, then assert the forward
path is correct on compact ints AND every deopt shape (overflow out of compact range, float, str) matches the
interpreter. The chains are wrapped in a hot loop so tier-up fires reliably.
"""
import time

import pytest

from .. import _rt
from .. import get_code_state
from .. import get_compiled_metadata
from .. import install
from .. import shutdown


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _make(src: str):  # noqa: ANN202
    ns: dict = {}
    exec(src, ns)  # noqa: S102
    return ns['work']


def _drive_to_optimized(fn, *args, deadline_s: float = 60.0) -> dict:  # noqa: ANN001, ANN002
    # warm past baseline into the optimizing tier, returning its metadata (or the last seen, on timeout).
    deadline = time.monotonic() + deadline_s
    while time.monotonic() < deadline:
        for _ in range(30):
            fn(*args)
        st = get_code_state(fn)['state']
        assert st != 'FAILED', 'compile failed'
        md = get_compiled_metadata(fn)
        if st == 'READY' and md is not None and md.get('kind') == 'optimized':
            return dict(md)
        time.sleep(0.01)
    return dict(get_compiled_metadata(fn) or {})


# each source loops (so it tiers up) with a forwarding chain in the body; `work(n)` returns the last computed value.
_NONCONST = (
    'def work(n, a, b, c):\n'
    '    r = 0\n'
    '    i = 0\n'
    '    while i < n:\n'
    '        r = a + b - c + a - b\n'   # a 4-op non-const int add/sub chain -> one rebox at the store
    '        i = i + 1\n'
    '    return r\n'
)
_CONST = (
    'def work(n, a):\n'
    '    r = 0\n'
    '    i = 0\n'
    '    while i < n:\n'
    '        r = a - 1 + 2 - 3 + 4 - 5\n'   # a folded-const chain (each right operand a LOAD_SMALL_INT)
    '        i = i + 1\n'
    '    return r\n'
)
_MIXED = (
    'def work(n, a, b):\n'
    '    r = 0\n'
    '    i = 0\n'
    '    while i < n:\n'
    '        r = a + b - 1 + i - 2\n'   # non-const, const, and the loop var interleaved
    '        i = i + 1\n'
    '    return r\n'
)


def test_nonconst_chain_forwards_and_is_correct() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    ref = _make(_NONCONST)
    install(threshold=1, specialize=True)
    try:
        work = _make(_NONCONST)
        md = _drive_to_optimized(work, 40, 3, 4, 5)
        assert md.get('kind') == 'optimized', 'never tiered up'
        for args in [(40, 3, 4, 5), (40, -7, 2, 9), (40, 0, 0, 0), (40, 1000, -1000, 500)]:
            assert work(*args) == ref(*args), args
    finally:
        shutdown()


def test_const_chain_forwards_and_is_correct() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    ref = _make(_CONST)
    install(threshold=1, specialize=True)
    try:
        work = _make(_CONST)
        md = _drive_to_optimized(work, 40, 100)
        assert md.get('kind') == 'optimized', 'never tiered up'
        for a in [-50, 0, 1, 255, 10 ** 6]:
            assert work(40, a) == ref(40, a), a
    finally:
        shutdown()


def test_overflow_out_of_compact_deopts_correctly() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    # a chain whose result leaves the compact range (|r| >= 2**30) must deopt and still produce the right big int.
    ref = _make(_NONCONST)
    install(threshold=1, specialize=True)
    try:
        work = _make(_NONCONST)
        md = _drive_to_optimized(work, 40, 3, 4, 5)
        assert md.get('kind') == 'optimized'
        big = 2 ** 29
        # r = a + b - c + a - b = 2a - c; with a = 2**29, c small -> ~2**30, out of compact -> deopt path
        assert work(40, big, 7, 1) == ref(40, big, 7, 1)
        assert work(40, 2 ** 40, 0, 0) == ref(40, 2 ** 40, 0, 0)  # far out of range
    finally:
        shutdown()


def test_type_guard_miss_deopts_correctly() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    ref = _make(_MIXED)
    install(threshold=1, specialize=True)
    try:
        work = _make(_MIXED)
        md = _drive_to_optimized(work, 40, 3, 4)
        assert md.get('kind') == 'optimized'
        assert work(40, 3, 4) == ref(40, 3, 4)          # all int -> forward
        assert work(40, 1.5, 4) == ref(40, 1.5, 4)      # float operand -> type-guard deopt
        assert work(40, 3, 2.5) == ref(40, 3, 2.5)      # other float operand -> deopt
        # str operands: `a + b` concatenates, then `- 1` raises - the JIT deopts and raises the same TypeError as ceval.
        with pytest.raises(TypeError):
            ref(40, 'x', 'y')
        with pytest.raises(TypeError):
            work(40, 'x', 'y')
    finally:
        shutdown()


def test_forwarding_matches_interpreter_under_fuzz() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    import random
    rng = random.Random(20260709)
    ref = _make(_MIXED)
    install(threshold=1, specialize=True)
    try:
        work = _make(_MIXED)
        md = _drive_to_optimized(work, 40, 3, 4)
        assert md.get('kind') == 'optimized'

        def val():  # noqa: ANN202
            r = rng.random()
            if r < 0.7:
                return rng.randint(-10_000, 10_000)  # compact -> forward
            if r < 0.85:
                return rng.randint(2 ** 28, 2 ** 32)  # push out of compact -> overflow deopt
            if r < 0.95:
                return float(rng.randint(-50, 50))    # float -> type deopt
            return 'z'                                # str -> type deopt

        for _ in range(3000):
            a, b = val(), val()
            try:
                expected = ref(40, a, b)
                exc = None
            except Exception as e:  # noqa: BLE001
                expected, exc = None, type(e)
            if exc is None:
                assert work(40, a, b) == expected, (a, b)
            else:
                with pytest.raises(exc):
                    work(40, a, b)
    finally:
        shutdown()


# --- float forwarding (the same unboxed-across-ops idea, as IEEE doubles; no range guard - floats do not grow) ---

_FLOAT_CHAIN = (
    'def work(n, a, b, c):\n'
    '    r = 0.0\n'
    '    i = 0\n'
    '    while i < n:\n'
    '        r = a + b - c * a\n'   # a float add/sub/mul chain -> one PyFloat_FromDouble at the store
    '        i = i + 1\n'
    '    return r\n'
)


def test_float_chain_forwards_and_is_correct() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    ref = _make(_FLOAT_CHAIN)
    install(threshold=1, specialize=True)
    try:
        work = _make(_FLOAT_CHAIN)
        assert _drive_to_optimized(work, 40, 1.5, 2.0, 0.5).get('kind') == 'optimized', 'never tiered up'
        for args in [(40, 1.5, 2.0, 0.5), (40, -3.25, 0.0, 8.0), (40, 1e300, 1e300, 1.0)]:  # incl. overflow -> inf
            assert work(*args) == ref(*args) or (work(*args) != work(*args) and ref(*args) != ref(*args)), args
    finally:
        shutdown()


def test_float_chain_nonfloat_operand_deopts_correctly() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    ref = _make(_FLOAT_CHAIN)
    install(threshold=1, specialize=True)
    try:
        work = _make(_FLOAT_CHAIN)
        assert _drive_to_optimized(work, 40, 1.5, 2.0, 0.5).get('kind') == 'optimized'
        assert work(40, 1.5, 2.0, 0.5) == ref(40, 1.5, 2.0, 0.5)  # all float -> forward
        assert work(40, 2, 2.0, 0.5) == ref(40, 2, 2.0, 0.5)      # int a -> type-guard deopt
        with pytest.raises(TypeError):
            work(40, 'x', 2.0, 0.5)                                # str a -> deopt then TypeError, as in ceval
    finally:
        shutdown()


# --- mixed int-OP-float: the integer operand is sltof-coerced to a double, then a float op; result forwards float ---

_MIXED_NUM = (
    'def work(n, a, b):\n'          # a int, b float
    '    r = 0.0\n'
    '    i = 0\n'
    '    while i < n:\n'
    '        r = a * b + b - a + a * 2.0 - 3.0 * b\n'   # int*float, float+float, float-int, int*float, float*float
    '        i = i + 1\n'
    '    return r\n'
)


def test_mixed_int_float_matches_interpreter() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    ref = _make(_MIXED_NUM)
    install(threshold=1, specialize=True)
    try:
        work = _make(_MIXED_NUM)
        assert _drive_to_optimized(work, 40, 3, 1.5).get('kind') == 'optimized', 'never tiered up'
        for args in [(40, 3, 1.5), (40, -7, 2.25), (40, 0, -0.0), (40, 1000, 1e6)]:
            assert work(*args) == ref(*args), args
        # deopts: the int operand becomes a float, or a non-numeric operand -> ceval
        assert work(40, 2.0, 1.5) == ref(40, 2.0, 1.5)   # a float (not int) -> type-guard deopt on the int side
        assert work(40, 3, 4) == ref(40, 3, 4)           # b int (not float) -> deopt
    finally:
        shutdown()
