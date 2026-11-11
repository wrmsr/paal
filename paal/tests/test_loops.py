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
from ..testing import wait_jit_idle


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


def _drive_to_optimized(fn, *args, deadline_s: float = 60.0) -> dict:  # noqa: ANN001, ANN002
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


# --- carry over inlined-call regions (docs/33): a region containing a method-cache'd LOAD_ATTR + a PURE inlined CALL
#     (slot attrs + specialized body) carries its loop locals across the call. Every path that would run ordinary
#     Python - the cache/callable guard misses, any body deopt - flushes the carried locals and hands the frame to
#     ceval. These drive the real runtime and pin the fast path AND each flush edge, including post-loop local state.

_CALL_SRC = (
    'class P:\n'
    '    __slots__ = ("x",)\n'
    '    def __init__(self, x): self.x = x\n'
    '    def step(self): return self.x * 3 - 1\n'
    'def work(o, n):\n'
    '    s = 0\n'
    '    i = 0\n'
    '    while i < n:\n'
    '        s = s + o.step()\n'
    '        i = i + 1\n'
    '    return (s, i)\n'
)


def _drive_to_carried(fn, *args, deadline_s: float = 60.0) -> dict:  # noqa: ANN001, ANN002
    # like _drive_to_optimized, but wait for the settled state with the loop actually carried (the bounded re-tier
    # may need to recompile once the callee's feedback lands).
    deadline = time.monotonic() + deadline_s
    while time.monotonic() < deadline:
        for _ in range(30):
            fn(*args)
        st = get_code_state(fn)['state']
        assert st != 'FAILED', 'compile failed'
        md = get_compiled_metadata(fn)
        if st == 'READY' and md is not None and md.get('loop_carried'):
            return dict(md)
        time.sleep(0.01)
    return dict(get_compiled_metadata(fn) or {})


def test_carried_call_loop_matches_interpreter() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')
    ns: dict = {}
    exec(_CALL_SRC, ns)  # noqa: S102
    p_cls, work = ns['P'], ns['work']
    ref_ns: dict = {}
    exec(_CALL_SRC, ref_ns)  # noqa: S102
    ref = ref_ns['work']

    install(threshold=1, specialize=True)
    try:
        md = _drive_to_carried(work, p_cls(3), 20)
        assert md.get('loop_carried'), 'the call region should carry its loop locals'
        assert md.get('inline_slotted') and md.get('inline_specialized')  # the pure-body prerequisites
        for x, n in [(3, 50), (-7, 20), (0, 5), (1000, 3), (0, 0)]:  # incl. never-entered
            assert work(p_cls(x), n) == ref(ref_ns['P'](x), n), (x, n)
    finally:
        shutdown()


def test_carried_call_loop_flush_edges_match_interpreter() -> None:
    # every edge that leaves the carried fast path must leave the frame boxed and the results identical:
    # - a mid-loop compact overflow of the carried accumulator (the caller add's bound deopt),
    # - a non-int attr making the BODY deopt mid-call (big-int / float / str-TypeError),
    # - a different receiver TYPE (the method-cache guard miss -> flush + whole-frame deopt),
    # - a reassigned method (version bump) mid-training.
    if not _native():
        pytest.skip('no native backend for this arch')
    ns: dict = {}
    exec(_CALL_SRC, ns)  # noqa: S102
    p_cls, work = ns['P'], ns['work']
    ref_ns: dict = {}
    exec(_CALL_SRC, ref_ns)  # noqa: S102
    ref, ref_p = ref_ns['work'], ref_ns['P']

    class _Other:  # a different receiver type: the cache guard misses on iteration 1
        __slots__ = ('x',)

        def __init__(self, x) -> None:  # noqa: ANN001
            self.x = x

        def step(self):  # noqa: ANN202
            return self.x + 1000

    install(threshold=1, specialize=True)
    try:
        assert _drive_to_carried(work, p_cls(3), 20).get('loop_carried')
        # mid-loop overflow of s: x*3-1 sized so s crosses the compact bound partway through the loop
        big = (1 << 30) // 8
        assert work(p_cls(big), 20) == ref(ref_p(big), 20)
        # body deopts: non-compact int, float, and an error shape (str -> TypeError from the sub)
        assert work(p_cls(10**30), 5) == ref(ref_p(10**30), 5)
        assert work(p_cls(2.5), 5) == ref(ref_p(2.5), 5)
        with pytest.raises(TypeError):
            work(p_cls('ab'), 5)
        # a different receiver type: in-region cache miss -> flush + deopt; ceval runs the loop correctly
        o = _Other(4)
        assert work(o, 10) == (10 * 1004, 10)
        # and the fast path is healthy after every off-path shape
        assert work(p_cls(5), 8) == ref(ref_p(5), 8)
    finally:
        shutdown()


def test_call_region_carried_with_a_pure_property_in_the_body() -> None:
    # a property attr in the call body was arbitrary Python on the hit path, so the body was impure and the carry
    # refused (fail-closed). Since docs/54 a body carries the getter's own plan: a pure getter (a slot read, an int
    # add) spliced inside it keeps the body pure, so the call inlines and the loop carries - and every result is the
    # interpreter's. (An impure getter still refuses: test_property_side_effects_run_once_across_a_deopt.)
    if not _native():
        pytest.skip('no native backend for this arch')
    src = (
        'class Q:\n'
        '    __slots__ = ("_x",)\n'
        '    def __init__(self, x): self._x = x\n'
        '    @property\n'
        '    def x(self): return self._x + 100\n'
        '    def step(self): return self.x * 3 - 1\n'
        'def work(o, n):\n'
        '    s = 0\n'
        '    i = 0\n'
        '    while i < n:\n'
        '        s = s + o.step()\n'
        '        i = i + 1\n'
        '    return (s, i)\n'
    )
    ns: dict = {}
    exec(src, ns)  # noqa: S102
    q_cls, work = ns['Q'], ns['work']

    install(threshold=1, specialize=True)
    try:
        md = _drive_to_optimized(work, q_cls(3), 20)
        assert md.get('kind') == 'optimized'
        for _ in range(8):  # (the getter's feedback fills in after its first compile: the bounded re-tier)
            if md.get('inlined') and md.get('loop_carried'):
                break
            for _ in range(60):
                work(q_cls(3), 20)
            wait_jit_idle()
            md = dict(get_compiled_metadata(work) or {})
        assert md.get('inlined') and md.get('loop_carried'), md
        for x, n in [(3, 10), (-7, 5)]:
            assert work(q_cls(x), n) == (n * ((x + 100) * 3 - 1), n), (x, n)
    finally:
        shutdown()
