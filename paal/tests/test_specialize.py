"""
The first end-to-end specialization: profile -> specialize -> guard -> deopt.

Under install(specialize=True) a function is first compiled with type-feedback instrumentation (the baseline). Once it
runs hot, it tiers up: a recompile that reads the recorded feedback and emits a guarded int fast path (direct
_PyLong_<op>) at each monomorphic (int, int) BINARY_OP site, with the generic BINARY_OP lowering as the *inline* deopt -
same localsplus, same function, no frame reconstruction (the whole reason the eager baseline is the deopt target).

These tests drive the real runtime loop: warm to compile, run hot to trigger tier-up, then assert the specialized code
is correct on ints (the fast path) AND on non-ints (the deopt path), and that non-monomorphic / non-arithmetic sites
are left generic.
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


def _await_ready(fn) -> str:  # noqa: ANN001
    deadline = time.monotonic() + 60.0
    while get_code_state(fn)['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.02)
    return get_code_state(fn)['state']


def _drive_tier_up(fn, *args) -> dict:  # noqa: ANN001, ANN002
    # run hot until the specialized recompile lands (or give up), returning the final metadata.
    deadline = time.monotonic() + 60.0
    while time.monotonic() < deadline:
        for _ in range(10):
            fn(*args)
        md = get_compiled_metadata(fn)
        if md is not None and md.get('kind') == 'optimized':
            return dict(md)
        time.sleep(0.02)
    return dict(get_compiled_metadata(fn) or {})


def test_specialize_off_by_default() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def add(a, b):  # noqa: ANN001, ANN202
        return a + b

    install(threshold=1)  # no specialize
    try:
        for _ in range(50):
            add(1, 2)
        assert _await_ready(add) == 'READY'
        md = get_compiled_metadata(add)
        assert md is not None and md.get('kind') == 'baseline'
        assert 'specialized' not in md
    finally:
        shutdown()


def test_int_binop_tiers_up_and_stays_correct() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def calc(a, b):  # noqa: ANN001, ANN202
        return a + b - 1  # NB_ADD then NB_SUBTRACT: two specializable sites

    install(threshold=1, specialize=True)
    try:
        for _ in range(3):
            calc(1, 2)
        assert _await_ready(calc) == 'READY'
        md = _drive_tier_up(calc, 10, 3)
        assert md.get('kind') == 'optimized', 'never tiered up'
        assert set(md['specialized'].values()) == {'int:add', 'int:sub'}
        # the fast path is correct on ints...
        for _ in range(20):
            assert calc(100, 25) == 124
    finally:
        shutdown()


def test_deopt_path_handles_non_int() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def add(a, b):  # noqa: ANN001, ANN202
        return a + b

    install(threshold=1, specialize=True)
    try:
        for _ in range(3):
            add(1, 2)
        assert _await_ready(add) == 'READY'
        md = _drive_tier_up(add, 5, 6)
        assert md.get('kind') == 'optimized'
        # ...and the guard-miss deopt to the generic BINARY_OP is correct for every non-int shape:
        assert add(2, 3) == 5           # both int -> fast path
        assert add(1.5, 2.5) == 4.0     # floats -> deopt
        assert add(2, 3.0) == 5.0       # mixed -> deopt (left int, right not)
        assert add('a', 'b') == 'ab'    # strings -> deopt
        assert add([1], [2]) == [1, 2]  # lists -> deopt
    finally:
        shutdown()


def test_unbox_fast_path_across_values() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    import operator

    def add(a, b):  # noqa: ANN001, ANN202
        return a + b

    def sub(a, b):  # noqa: ANN001, ANN202
        return a - b

    def mul(a, b):  # noqa: ANN001, ANN202
        return a * b

    install(threshold=1, specialize=True)
    try:
        for fn in (add, sub, mul):
            for _ in range(3):
                fn(3, 4)
            assert _await_ready(fn) == 'READY'
            assert _drive_tier_up(fn, 3, 4).get('kind') == 'optimized'

        # values spanning zero, both signs, the compact/non-compact boundary, and non-compact (deopt).
        cases = [
            (0, 0), (0, 5), (5, 0), (42, 58), (-7, -3), (-7, 3), (7, -3),
            (2 ** 30 - 1, 1), (-(2 ** 30 - 1), -1),   # near the single-digit boundary (still compact)
            (2 ** 60, 1), (1, -(2 ** 70)),            # non-compact -> deopt to generic
        ]
        for a, b in cases:
            for fn, oper in ((add, operator.add), (sub, operator.sub), (mul, operator.mul)):
                assert fn(a, b) == oper(a, b), f'{fn.__name__}({a}, {b})'
    finally:
        shutdown()


def test_float_fast_path() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    import operator

    def add(a, b):  # noqa: ANN001, ANN202
        return a + b

    def sub(a, b):  # noqa: ANN001, ANN202
        return a - b

    def mul(a, b):  # noqa: ANN001, ANN202
        return a * b

    install(threshold=1, specialize=True)
    try:
        for fn, want in ((add, 'float:add'), (sub, 'float:sub'), (mul, 'float:mul')):
            for _ in range(3):
                fn(1.5, 2.5)
            assert _await_ready(fn) == 'READY'
            md = _drive_tier_up(fn, 1.5, 2.5)
            assert md.get('kind') == 'optimized'
            assert want in md['specialized'].values()

        cases = [(0.0, 0.0), (-0.0, 2.0), (1.5, 2.5), (-3.25, 0.75), (1e300, 10.0), (0.1, 0.2)]
        for a, b in cases:
            for fn, oper in ((add, operator.add), (sub, operator.sub), (mul, operator.mul)):
                assert fn(a, b) == oper(a, b), f'{fn.__name__}({a}, {b})'
        # deopt: int / non-numeric operands fall through to the generic op
        assert add(2, 3) == 5
        assert add('a', 'b') == 'ab'
    finally:
        shutdown()


def test_int_compare_fast_path() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    import operator

    ops = [
        (lambda a, b: a < b, operator.lt, 'cmp:csltl'),
        (lambda a, b: a <= b, operator.le, 'cmp:cslel'),
        (lambda a, b: a == b, operator.eq, 'cmp:ceql'),
        (lambda a, b: a != b, operator.ne, 'cmp:cnel'),
        (lambda a, b: a > b, operator.gt, 'cmp:csgtl'),
        (lambda a, b: a >= b, operator.ge, 'cmp:csgel'),
    ]

    install(threshold=1, specialize=True)
    try:
        for fn, oper, want in ops:
            for _ in range(3):
                fn(3, 4)
            assert _await_ready(fn) == 'READY'
            md = _drive_tier_up(fn, 3, 4)
            assert md.get('kind') == 'optimized'
            assert want in md['specialized'].values()
            for a, b in [(0, 0), (5, 5), (-3, 7), (7, -3), (10 ** 6, 10 ** 6 + 1)]:
                assert fn(a, b) == oper(a, b), f'{want}({a}, {b})'
            # deopt: non-int and non-compact operands
            assert fn(1.5, 2) == oper(1.5, 2)
            assert fn(10 ** 40, 10 ** 40) == oper(10 ** 40, 10 ** 40)
    finally:
        shutdown()


def test_hot_loop_specializes_all_sites() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def loop(n):  # noqa: ANN001, ANN202
        s = 0
        i = 0
        while i < n:            # COMPARE_OP
            s = s + i           # BINARY_OP
            i = i + 1           # BINARY_OP
        return s

    install(threshold=1, specialize=True)
    try:
        for _ in range(3):
            loop(5)
        assert _await_ready(loop) == 'READY'
        md = _drive_tier_up(loop, 100)
        specialized = md.get('specialized') or {}
        assert 'cmp:csltl' in specialized.values()          # the loop condition
        assert list(specialized.values()).count('int:add') == 2  # both += sites
        assert loop(100) == 4950
        assert loop(0) == 0
    finally:
        shutdown()


def test_constant_operand_folding() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    import ctypes

    from .. import _rt
    from ..baseline.codegen import _plan_feedback
    from ..baseline.codegen import codegen
    from ..bytecode.decoding import decode
    from ..mir.render import render_function

    # structural: `i + 1` guards only the variable operand (one int type guard), vs two for `a + b`. The type guard is
    # Py_TYPE(o) == int, inlined as a load of ob_type compared against int's address - so count that baked-in address.
    int_addr = str(_rt.get_long_layout()['int_type_addr'])

    def _spec_type_guards(fn) -> int:  # noqa: ANN001
        d = decode(fn.__code__, refuse_instrumented=False)
        buf = _plan_feedback(d)
        assert buf is not None
        _rt.note_type(int)  # (as the recording code would have, docs/63: else this passes only after another test)
        for slots in buf.sites.values():
            for k in range(slots.noperands):
                ctypes.c_uint64.from_address(buf.word_addr(slots.word_base + k)).value = id(int)
        return render_function(codegen(fn.__code__, refuse_instrumented=False, specialize=buf).mir).count(int_addr)

    assert _spec_type_guards(lambda i: i + 1) == 1   # constant right operand -> guard only the left
    assert _spec_type_guards(lambda a, b: a + b) == 2

    # e2e: the common loop-counter shapes specialize and stay correct (incl. deopt on non-int / non-compact left).
    import operator

    def inc(i):  # noqa: ANN001, ANN202
        return i + 1

    def lt10(i):  # noqa: ANN001, ANN202
        return i < 10

    def dbl(x):  # noqa: ANN001, ANN202
        return x * 2

    install(threshold=1, specialize=True)
    try:
        for fn, oper in ((inc, lambda i: i + 1), (lt10, lambda i: i < 10), (dbl, lambda x: x * 2)):
            for _ in range(3):
                fn(3)
            assert _await_ready(fn) == 'READY'
            assert _drive_tier_up(fn, 3).get('kind') == 'optimized'
            for v in [0, 1, -1, 9, 10, 11, -100, 10 ** 6]:
                assert fn(v) == oper(v)
            assert inc(1.5) == 2.5 if fn is inc else True   # deopt: non-int left
            assert fn(10 ** 40) == oper(10 ** 40)           # deopt: non-compact left
        assert operator  # silence unused
    finally:
        shutdown()


def test_polymorphic_site_is_not_specialized() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def add(a, b):  # noqa: ANN001, ANN202
        return a + b

    install(threshold=1, specialize=True)
    try:
        # feed it mixed types from the very first runs, so the site never looks monomorphic-int
        add(1, 2)
        assert _await_ready(add) == 'READY'
        for _ in range(3):
            add(1, 2)
            add(1.0, 2.0)
            add('x', 'y')
        md = _drive_tier_up(add, 1, 2.0)
        # it may or may not have tiered up, but if it did, the polymorphic site must NOT be specialized
        assert not md.get('specialized'), f'specialized a non-monomorphic site: {md.get("specialized")}'
        assert add(1, 2) == 3
        assert add('p', 'q') == 'pq'
    finally:
        shutdown()


def test_non_arithmetic_int_op_not_specialized() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def divide(a, b):  # noqa: ANN001, ANN202
        return a / b  # NB_TRUE_DIVIDE returns float - deliberately not in the int fast-path set

    install(threshold=1, specialize=True)
    try:
        for _ in range(3):
            divide(6, 2)
        assert _await_ready(divide) == 'READY'
        md = _drive_tier_up(divide, 8, 2)
        assert not md.get('specialized'), 'true-divide must not be int-specialized'
        assert divide(9, 2) == 4.5
    finally:
        shutdown()


def test_inplace_operators_specialize() -> None:
    # `t += x` & co. (BINARY_OP's NB_INPLACE_* opargs) share the plain operators' fast paths: on exactly-int/float
    # operands in-place is the plain op. A guard miss (a big int, a str) must still give the interpreter's result.
    if not _native():
        pytest.skip('no native backend for this arch')

    def acc(xs, k):  # noqa: ANN001, ANN202
        t = k
        for x in xs:
            t += x
            t -= 1
            t *= 1
        return t

    ints = [1, 2, 3, 4]
    floats = [0.5, 1.5, 2.5]
    expected = {(tuple(ints), 0): acc(ints, 0), (tuple(floats), 0.0): acc(floats, 0.0)}

    install(threshold=1, specialize=True)
    try:
        for _ in range(3):
            acc(ints, 0)
        assert _await_ready(acc) == 'READY'
        md = _drive_tier_up(acc, ints, 0)
        specialized = set((md.get('specialized') or {}).values())
        assert {'int:add', 'int:sub', 'int:mul'} <= specialized, specialized
        assert acc(ints, 0) == expected[(tuple(ints), 0)]
        assert acc(floats, 0.0) == expected[(tuple(floats), 0.0)]  # type-guard miss -> generic, same result
        assert acc([10 ** 40], 10 ** 40) == 2 * 10 ** 40 - 1  # non-compact -> generic
        with pytest.raises(TypeError):
            acc(['a'], 'b')  # 'ba' - 1 raises, as in the interpreter
    finally:
        shutdown()
