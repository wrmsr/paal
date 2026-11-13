"""
Inlining plain function calls (docs/43): a CALL whose recorded callee stayed one code object - `leaf(x)` with leaf a
global - splices the callee's body when it is a pure leaf, guarded by the callable being a plain function running
that code with no receiver. Every way the guard must miss, and the body's own deopts, against the interpreter's
answers; and the CALL-site feedback that feeds it.
"""
import gc
import time

import pytest

from .. import _rt
from .. import get_compiled_metadata
from .. import get_type_feedback
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_compiled


##


_SRC = """
def leaf(x):
    return x * 3 - 1

def other(x):
    return -x

def run(n):
    s = 0
    i = 0
    while i < n:
        s = s + leaf(i)
        i = i + 1
    return s

def run_obj(xs):
    s = 0
    for x in xs:
        s = s + leaf(x)
    return s
"""


def _make() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<inline_functions>', 'exec'), ns)  # noqa: S102
    return ns


def _settle(fn, *args) -> dict:  # noqa: ANN001, ANN002
    # drive to the optimizing tier and past a pending re-tier (the callee may not have recorded at the first compile)
    md = dict(drive_to_optimized(fn, *args))
    deadline = time.monotonic() + 60.0
    while md.get('inline_pending') and time.monotonic() < deadline:
        for _ in range(50):
            fn(*args)
        time.sleep(0.01)
        md = dict(get_compiled_metadata(fn) or {})
    return md


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def test_a_global_leaf_is_inlined_and_every_miss_is_a_real_call() -> None:
    ns = _make()
    run, leaf = ns['run'], ns['leaf']
    with jit_session(threshold=1, specialize=True):
        for _ in range(60):
            leaf(2)
        assert wait_compiled(leaf) == 'READY'
        md = _settle(run, 10)
        assert md.get('inlined'), md
        assert run(100) == sum(i * 3 - 1 for i in range(100))

        ns['leaf'] = ns['other']  # another function, other code: the guard misses, the real call runs
        assert run(10) == sum(-i for i in range(10))

        ns['leaf'] = lambda x: 'lambda'  # noqa: ARG005 - another code object
        with pytest.raises(TypeError):
            run(3)  # 0 + 'lambda'

        clone = type(leaf)(leaf.__code__, {'__builtins__': __builtins__})  # same code, other function: still a hit
        ns['leaf'] = clone
        assert run(10) == sum(i * 3 - 1 for i in range(10))

        class NotAFunction:
            def __call__(self, x):  # noqa: ANN001, ANN204
                return 7

        ns['leaf'] = NotAFunction()
        assert run(4) == 28


def test_the_inlined_body_deopts_like_the_interpreter() -> None:
    # the body was specialized for ints; a float, a big int, a str take its guard-miss deopt (ceval re-runs the call)
    ns = _make()
    run_obj, leaf = ns['run_obj'], ns['leaf']
    with jit_session(threshold=1, specialize=True):
        for _ in range(60):
            leaf(2)
        assert wait_compiled(leaf) == 'READY'
        md = _settle(run_obj, [1, 2, 3])
        assert md.get('inlined'), md
        for xs in ([1, 2, 3], [1.5, 2], [10 ** 30, 1], [True, 4]):
            assert run_obj(xs) == sum(x * 3 - 1 for x in xs)
        with pytest.raises(TypeError):
            run_obj(['a'])  # 'a' * 3 - 1


def test_call_site_feedback_records_the_callee_code() -> None:
    ns = _make()
    run, leaf = ns['run'], ns['leaf']
    with jit_session(threshold=1, feedback=True):
        run(5)
        assert wait_compiled(run) == 'READY'
        run(5)
        fb = get_type_feedback(run) or {}
        calls = [s for s in fb.values() if s.op == 'CALL']
        assert len(calls) == 1 and calls[0].operands[0].state == 'monomorphic'
        ns['leaf'] = ns['other']
        run(5)
        calls = [s for s in (get_type_feedback(run) or {}).values() if s.op == 'CALL']
        assert calls[0].operands[0].state == 'polymorphic'
        assert leaf(1) == 2


def test_a_recorded_type_that_died_reads_back_as_none() -> None:
    # a feedback word keeps a borrowed type pointer; once the type is gone the readout must not dereference it
    def read(o):  # noqa: ANN001, ANN202
        return o.v

    with jit_session(threshold=1, feedback=True):
        cls = type('Ephemeral', (), {})
        o = cls()
        o.v = 1
        read(o)
        assert wait_compiled(read) == 'READY'
        read(o)
        site = next(s for s in (get_type_feedback(read) or {}).values() if s.op == 'LOAD_ATTR')
        assert site.operands[0].type is cls
        del o, cls, site
        # (the runtime noted the class as `read` recorded it, and holds it until a compile thread's next poll trades
        # that reference for a weak one - docs/63; done here, so that the collection below is what frees it)
        _rt.settle_noted_types()
        gc.collect()
        site = next(s for s in (get_type_feedback(read) or {}).values() if s.op == 'LOAD_ATTR')
        assert site.operands[0].state == 'monomorphic' and site.operands[0].type is None
