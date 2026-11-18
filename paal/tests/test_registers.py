"""
Register-decoupling mode (the first step toward CFG virtualization): under install(registers=True) a straight-line run
of simple ops keeps operand-stack values in MIR temps instead of round-tripping localsplus, materializing to localsplus
before every other op / safepoint / block boundary. It must be a pure optimization - identical results to the dumb 1:1
eager executor - and it must stay off by default.

The tests are differential: the same functions, exercised across loads/stores/arithmetic/loops/branches/calls/
exceptions, must produce identical results in register mode and under the interpreter. Plus a structural check that the
mode actually removes localsplus stores (otherwise it would be a no-op).
"""
import time
import typing as ta

import pytest

from .. import _rt
from .. import get_code_state
from ..baseline.codegen import codegen
from ..mir.render import render_function


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _await_ready(fn) -> str:  # noqa: ANN001
    deadline = time.monotonic() + 60.0
    while get_code_state(fn)['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
        time.sleep(0.02)
    return get_code_state(fn)['state']


# a corpus that stresses the whitelisted ops (LOAD_FAST/LOAD_FAST_BORROW/STORE_FAST/POP_TOP) amid everything that must
# fall back to the eager path (arithmetic, calls, loops, branches, exception edges).
def _f_assign(y):  # noqa: ANN001, ANN202
    x = y
    z = x
    return z


def _f_arith(a, b):  # noqa: ANN001, ANN202
    t = a + b
    u = t * 2
    return u - 1


def _f_loop(n):  # noqa: ANN001, ANN202
    s = 0
    for i in range(n):
        s = s + i
    return s


def _f_branch(a):  # noqa: ANN001, ANN202
    x = a
    if x > 0:
        y = x + 1
    else:
        y = x - 1
    return y


def _f_call(a, b):  # noqa: ANN001, ANN202
    return max(a, b) + min(a, b)


def _f_except(a):  # noqa: ANN001, ANN202
    try:
        x = 1 / a
    except ZeroDivisionError:
        x = -1
    return x


def _f_discard(a):  # noqa: ANN001, ANN202
    a           # noqa: B018  - an expression statement -> LOAD_FAST + POP_TOP
    b = a
    b           # noqa: B018
    return b


_CASES: list[tuple[ta.Callable[..., ta.Any], tuple]] = [
    (_f_assign, (5,)),
    (_f_arith, (3, 4)),
    (_f_loop, (10,)),
    (_f_branch, (5,)),
    (_f_branch, (-3,)),
    (_f_call, (7, 2)),
    (_f_except, (2,)),
    (_f_except, (0,)),
    (_f_discard, (9,)),
]


def test_register_mode_matches_interpreter() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    expected = [fn(*args) for fn, args in _CASES]  # under the interpreter, before install

    from .. import install
    from .. import shutdown
    install(threshold=1, registers=True)
    try:
        fns = list({fn for fn, _ in _CASES})
        for _ in range(3):
            for fn, args in _CASES:
                fn(*args)
        for fn in fns:
            assert _await_ready(fn) == 'READY', f'{fn.__name__} did not compile'
        for (fn, args), exp in zip(_CASES, expected):
            assert fn(*args) == exp, f'{fn.__name__}{args} mismatch under register mode'
    finally:
        shutdown()


def test_register_mode_off_by_default() -> None:
    # the default install must be the dumb 1:1 executor - register mode is opt-in.
    def assign(y):  # noqa: ANN001, ANN202
        x = y
        return x

    eager = codegen(assign.__code__, refuse_instrumented=False, registers=False)
    default = codegen(assign.__code__, refuse_instrumented=False)
    assert default.code == eager.code  # registers defaults to False -> identical bytes


def test_register_mode_removes_localsplus_stores() -> None:
    # x = y is LOAD_FAST y ; STORE_FAST x - register mode must skip the intermediate operand-stack slot store.
    def assign(y):  # noqa: ANN001, ANN202
        x = y
        return x

    eager = render_function(codegen(assign.__code__, refuse_instrumented=False, registers=False).mir)
    reg = render_function(codegen(assign.__code__, refuse_instrumented=False, registers=True).mir)
    assert reg.count('store') < eager.count('store')


def test_register_mode_compile_parity_over_corpus() -> None:
    # Register mode is purely additive: anything eager mode compiles, register mode must also compile (and vice versa).
    # Walk a real corpus - paal's own front-end/lowering code objects - and assert the two modes agree on compilability.
    import types

    from ..baseline import codegen as _codegen_mod
    from ..baseline import lowering as _low_mod
    from ..bytecode import decoding as _frontend_mod
    from ..bytecode.decoding import UnsupportedError

    def code_objects(*mods):  # noqa: ANN002, ANN202
        seen: set = set()
        roots: list = []
        for mod in mods:
            for obj in vars(mod).values():
                fns = [obj] if callable(obj) else []
                fns += [m for m in vars(obj).values() if callable(m)] if isinstance(obj, type) else []
                roots += [f.__code__ for f in fns if isinstance(getattr(f, '__code__', None), types.CodeType)]
        stack = list(roots)
        while stack:
            c = stack.pop()
            if id(c) in seen:
                continue
            seen.add(id(c))
            yield c
            stack.extend(k for k in c.co_consts if isinstance(k, types.CodeType))

    def compiles(code, registers):  # noqa: ANN001, ANN202
        try:
            codegen(code, refuse_instrumented=False, registers=registers)
        except UnsupportedError:
            return False
        return True

    # a bounded sample keeps the (pure-Python-backend) double-compile cheap while still spanning a real corpus.
    corpus = sorted(code_objects(_low_mod, _frontend_mod, _codegen_mod), key=lambda c: c.co_qualname)[:40]
    for code in corpus:
        eager_ok = compiles(code, False)
        reg_ok = compiles(code, True)
        assert eager_ok == reg_ok, f'{code.co_qualname}: eager={eager_ok} register={reg_ok} disagree'
    assert len(corpus) >= 30  # actually exercised a corpus, not an empty walk


def test_register_mode_preserves_exceptions() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def divide(a, b):  # noqa: ANN001, ANN202
        q = a
        return q / b

    from .. import install
    from .. import shutdown
    install(threshold=1, registers=True)
    try:
        for _ in range(3):
            divide(10, 2)
        assert _await_ready(divide) == 'READY'
        assert divide(10, 2) == 5.0
        with pytest.raises(ZeroDivisionError):
            divide(10, 0)   # the exception path must still raise correctly from register-mode code
    finally:
        shutdown()
