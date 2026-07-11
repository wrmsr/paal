"""
The loop-carry analysis (paal/baseline/loops.py) - the fail-closed recognizer that decides which loop locals may be kept
unboxed-in-register across the back-edge. These are pure CFG/feedback tests (no compilation): the analysis must accept
the one canonical natural-loop shape and refuse everything else, since a wrongly-accepted loop would later miscompile.
"""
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


def test_refuses_nested_loop() -> None:
    src = ('def work(n):\n s=0\n i=0\n while i<n:\n  j=0\n  while j<i:\n   s=s+j\n   j=j+1\n  i=i+1\n return s\n')
    assert _analyze(src) is None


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
