"""
Loop-carried unboxing (docs/26). Two layers:

- the fail-closed *analysis* (paal/baseline/loops.py) that decides which loop locals may be kept unboxed-in-register
  across the back-edge - pure CFG/feedback tests: it must accept the one canonical natural-loop shape and refuse
  everything else, since a wrongly-accepted loop would later miscompile;
- the *end-to-end* lowering that carries them: drive the real runtime to the optimizing tier and assert the carried
  loop matches the interpreter on the fast path AND on every exit that leaves the region boxed - normal loop exit,
  a mid-loop overflow deopt, and a non-int loop-condition (compare-guard) deopt - including the post-loop local state.
"""
import time

import pytest

from .. import get_code_state
from .. import get_compiled_metadata
from .. import install
from .. import shutdown
from ..baseline.frontend import decode
from ..baseline.loops import analyze_loop_carry


##


def _analyze(src: str, *, spec: bool = True):  # noqa: ANN202
    ns: dict = {}
    exec(src, ns)  # noqa: S102
    fn = ns['work']
    d = decode(fn.__code__, refuse_instrumented=False)
    # a stand-in specialization plan: every BINARY_OP is int:add, every COMPARE_OP an int compare (what a hot int loop's
    # recorded feedback would yield). `spec=False` models an un-specialized (baseline) compile - nothing to carry.
    plan_spec: dict[int, str] = {}
    if spec:
        for ins in d.instrs:
            if ins.opinfo.name == 'BINARY_OP':
                plan_spec[ins.offset] = 'int:add'
            elif ins.opinfo.name == 'COMPARE_OP':
                plan_spec[ins.offset] = 'cmp:csltl'
    return analyze_loop_carry(d, plan_spec)


_COUNTER = 'def work(n):\n s=0\n i=0\n while i<n:\n  s=s+i\n  i=i+1\n return s\n'


def test_accepts_canonical_counter_loop() -> None:
    plan = _analyze(_COUNTER)
    assert plan is not None
    assert plan.carried == frozenset({1, 2})       # s (slot 1) and i (slot 2) are both carried
    assert plan.header in plan.region and plan.preheader not in plan.region
    assert plan.exit_label not in plan.region      # the loop-exit block is where carried locals flush back to boxed


def test_refuses_without_specialization() -> None:
    # carrying is a feedback-driven opto-tier optimization; a baseline (un-specialized) compile carries nothing.
    assert _analyze(_COUNTER, spec=False) is None


def test_accepts_nested_loop_half_carried() -> None:
    # a nested `while` nest: the outer accumulator s and outer counter i are bound on entry and carried; the inner
    # counter j is re-initialised inside the region (not bound on entry) so it stays NON-carried (half-carrying).
    src = ('def work(n):\n s=0\n i=0\n while i<n:\n  j=0\n  while j<i:\n   s=s+j\n   j=j+1\n  i=i+1\n return s\n')
    plan = _analyze(src)
    assert plan is not None
    assert plan.carried == frozenset({1, 2})   # s, i carried; j (slot 3) not
    assert 3 not in plan.carried


def test_refuses_call_in_loop() -> None:
    # a call is a safepoint and an un-whitelisted op: the region must refuse (an un-flushed exit / GC hazard otherwise).
    src = 'def work(n):\n s=0\n i=0\n while i<n:\n  s=s+len(str(i))\n  i=i+1\n return s\n'
    assert _analyze(src) is None


def test_refuses_store_not_fed_by_forwarding_op() -> None:
    # `i = n` stores a boxed value (not a forwarded compact int) into i, so i cannot be carried -> the whole loop is
    # refused (a half-carried region is not modelled). The `if` also adds un-whitelisted control, doubly refused.
    src = 'def work(n):\n i=0\n while i<n:\n  i=n\n return i\n'
    assert _analyze(src) is None


def test_refuses_loop_with_exception_handler() -> None:
    # a try/except inside the loop body puts an invisible handler edge on region instructions: an un-flushed loop exit.
    src = ('def work(n):\n s=0\n i=0\n while i<n:\n  try:\n   s=s+i\n  except Exception:\n   s=0\n  i=i+1\n return s\n')
    assert _analyze(src) is None


# --- end-to-end: the carried lowering must match the interpreter, on the fast path and every deopt/exit edge ---

def _native() -> bool:
    from .. import _rt
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _make(src: str):  # noqa: ANN202
    ns: dict = {}
    exec(src, ns)  # noqa: S102
    return ns['work']


def _drive_to_optimized(fn, *args, deadline_s: float = 12.0) -> dict:  # noqa: ANN001, ANN002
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


# a carried loop returning (s, i) so the post-loop LOCAL state is checked, not just a single value.
_CARRIED = (
    'def work(n, b):\n'
    '    s = 0\n'
    '    i = 0\n'
    '    while i < n:\n'
    '        s = s + b - 1\n'
    '        i = i + 1\n'
    '    return (s, i)\n'
)


def test_carried_loop_matches_interpreter_on_fast_path() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    ref = _make(_CARRIED)
    install(threshold=1, specialize=True)
    try:
        work = _make(_CARRIED)
        assert _drive_to_optimized(work, 30, 2).get('kind') == 'optimized', 'never tiered up'
        for args in [(0, 5), (1, 5), (30, 2), (30, -3), (100, 1)]:  # incl. n=0 (loop body never runs)
            assert work(*args) == ref(*args), args
    finally:
        shutdown()


def test_carried_loop_overflow_deopts_correctly() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    # s = s + b - 1 with a large b drives s out of the compact range mid-loop -> the body binop deopts to ceval, which
    # must resume a fully-boxed frame (carried s, i reboxed). The result stays exactly right past the boundary.
    ref = _make(_CARRIED)
    install(threshold=1, specialize=True)
    try:
        work = _make(_CARRIED)
        assert _drive_to_optimized(work, 30, 2).get('kind') == 'optimized'
        for args in [(50, 2 ** 20), (200, 10 ** 7), (1000, 2 ** 30)]:
            assert work(*args) == ref(*args), args
    finally:
        shutdown()


def test_carried_loop_noninteger_condition_deopts_correctly() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    # the loop condition `i < n` compares the carried counter against n; when n is a float the compare-guard misses and
    # must deopt (flushing the carried locals) rather than miscompile. (Python's int < float is well-defined.)
    src = 'def work(n):\n s=0\n i=0\n while i<n:\n  s=s+i-1\n  i=i+1\n return (s, i)\n'
    ref = _make(src)
    install(threshold=1, specialize=True)
    try:
        work = _make(src)
        assert _drive_to_optimized(work, 30).get('kind') == 'optimized'
        assert work(20) == ref(20)          # int n -> fast path
        assert work(5.5) == ref(5.5)        # float n -> compare-guard deopt, loop still runs to 6
        assert work(0) == ref(0)            # never enters
        assert work(-3.0) == ref(-3.0)      # float, never enters
    finally:
        shutdown()


def test_carried_float_accumulator_matches_interpreter() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    # s is a carried *double* accumulator; i a carried int counter. Both reboxed only on the way out (return checks s).
    src = 'def work(n, a):\n s=0.0\n i=0\n while i<n:\n  s=s+a-0.5\n  i=i+1\n return (s, i)\n'
    ref = _make(src)
    install(threshold=1, specialize=True)
    try:
        work = _make(src)
        assert _drive_to_optimized(work, 30, 1.5).get('kind') == 'optimized'
        for args in [(0, 1.5), (1, 1.5), (30, 2.25), (30, -4.0), (100, 0.1)]:
            assert work(*args) == ref(*args), args
        assert work(30, 3) == ref(30, 3)     # int a -> s=s+a is float+int (mixed, generic) but still exactly right
    finally:
        shutdown()


def test_refuses_loop_with_break() -> None:
    # a `break` leaves the region from a *body* block, not the header - an un-flushed exit for the carried locals. The
    # analysis must refuse (only the header's exit edge is flushed).
    src = 'def work(n):\n s=0\n i=0\n while i<n:\n  s=s+i\n  if s>1000:\n   break\n  i=i+1\n return s\n'
    assert _analyze(src) is None


def test_break_loop_is_correct_end_to_end() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    # not carried (refused above), but must still compile+run correctly via the non-carried path.
    src = 'def work(n):\n s=0\n i=0\n while i<n:\n  s=s+i\n  if s>1000:\n   break\n  i=i+1\n return (s, i)\n'
    ref = _make(src)
    install(threshold=1, specialize=True)
    try:
        work = _make(src)
        _drive_to_optimized(work, 100)
        for n in [0, 5, 50, 100, 500]:
            assert work(n) == ref(n), n
    finally:
        shutdown()


# --- guarded loops: an `if`/`if-else` inside the body (rejoining, no break). Carried locals live in scratch, which
#     persists across the region's multiple blocks; the sole flush is still the header's loop-exit edge. ---

def test_carried_guarded_loop_both_branches() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    src = ('def work(n, b):\n s=0\n i=0\n while i<n:\n'
           '  if i>3:\n   s=s+b\n  else:\n   s=s-b+1\n  i=i+1\n return (s, i)\n')
    ref = _make(src)
    install(threshold=1, specialize=True)
    try:
        work = _make(src)
        assert _drive_to_optimized(work, 8, 2).get('kind') == 'optimized'
        for args in [(0, 2), (4, 2), (8, -3), (50, 7), (8, 2 ** 30)]:  # last: overflow deopt inside a branch
            assert work(*args) == ref(*args), args
    finally:
        shutdown()


def test_carried_one_sided_guard() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    # s updated only on the if-path; the else-path must leave s (in scratch) untouched and still correct.
    src = 'def work(n, b):\n s=0\n i=0\n while i<n:\n  if i>3:\n   s=s+b\n  i=i+1\n return (s, i)\n'
    ref = _make(src)
    install(threshold=1, specialize=True)
    try:
        work = _make(src)
        assert _drive_to_optimized(work, 8, 2).get('kind') == 'optimized'
        for args in [(0, 5), (4, 5), (8, 5), (50, -2), (8, 2 ** 30)]:
            assert work(*args) == ref(*args), args
    finally:
        shutdown()


# --- nested loops (half-carried): the outer accumulator/counter are carried across BOTH back-edges; the inner counter,
#     re-initialised each outer iteration, stays boxed in localsplus on the normal path. Only the outer header flushes.

def test_nested_loop_matches_interpreter() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    src = ('def work(n, m, b):\n s=0\n i=0\n j=0\n while i<n:\n  j=0\n  while j<m:\n'
           '   s=s+i*b-j\n   j=j+1\n  i=i+1\n return (s, i, j)\n')   # returns the non-carried j too
    ref = _make(src)
    install(threshold=1, specialize=True)
    try:
        work = _make(src)
        assert _drive_to_optimized(work, 4, 4, 2).get('kind') == 'optimized', 'never tiered up'
        for args in [(0, 0, 2), (1, 1, 3), (4, 4, 2), (10, 5, -3), (4, 4, 2 ** 30)]:  # last: inner-loop overflow deopt
            assert work(*args) == ref(*args), args
    finally:
        shutdown()
