"""
The optimizing tier as a distinct tier. It shares the baseline's front-end (decode) and back-end (MIR -> native), but is
a separate compiler with its own policy: given the type feedback the baseline recorded, it recompiles with register
decoupling + feedback-driven specialization. The baseline itself stays a dumb 1:1 executor - its job is to *enable* this
tier (a trustworthy fallback + the feedback source), not to optimize.
"""
import ctypes
import time

import pytest

from .. import _rt
from .. import get_code_state
from .. import get_compiled_metadata
from .. import install
from .. import shutdown
from ..baseline.codegen import _plan_feedback
from ..baseline.opto import OptoCompiler
from ..baseline.tier import BaselineCompiler
from ..bytecode.decoding import decode
from ..compiler import CompiledCode


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _mark_int_feedback(code):  # noqa: ANN001, ANN202
    # decode + build a feedback buffer and mark every operand int, as if the function had run hot on ints.
    fb = _plan_feedback(decode(code, refuse_instrumented=False))
    assert fb is not None
    # (as the recording code would have: a readout resolves a word against the types that were noted, docs/63 -
    # without this the test passed only after some other test's instrumented code had seen an int)
    _rt.note_type(int)
    for slots in fb.sites.values():
        for k in range(slots.noperands):
            ctypes.c_uint64.from_address(fb.word_addr(slots.word_base + k)).value = id(int)
    return fb


def test_opto_is_a_distinct_tier_sharing_the_pipeline() -> None:
    def add(a, b):  # noqa: ANN001, ANN202
        return a + b

    fb = _mark_int_feedback(add.__code__)
    result = OptoCompiler().compile(add.__code__, feedback=fb)
    assert isinstance(result, CompiledCode)
    assert result.metadata['kind'] == 'optimized'         # the opto tier stamps its own kind...
    assert result.metadata['specialized']                 # ...and specializes from the feedback

    # the baseline, on the same code, is dumb: no specialization, kind 'baseline'.
    base = BaselineCompiler().compile(add.__code__)
    assert isinstance(base, CompiledCode)
    assert base.metadata['kind'] == 'baseline'
    assert 'specialized' not in base.metadata


def test_optimized_metadata_carries_the_consumed_feedback() -> None:
    # The opto tier carries the feedback buffer it consumed forward into its metadata. Load-bearing: a CALLER's later
    # opto compile finds an inline candidate's recorded feedback through the candidate's compiled metadata - which,
    # once the candidate has itself tiered up, is this optimized metadata (see codegen._specialize_inline_plan).
    def add(a, b):  # noqa: ANN001, ANN202
        return a + b

    fb = _mark_int_feedback(add.__code__)
    result = OptoCompiler().compile(add.__code__, feedback=fb)
    assert isinstance(result, CompiledCode)
    assert result.metadata.get('feedback') is fb


def test_baseline_never_specializes() -> None:
    # even with feedback instrumentation on, the baseline only profiles - it never emits fast paths.
    def calc(a, b):  # noqa: ANN001, ANN202
        return a * b + 1

    md = BaselineCompiler(feedback=True).compile(calc.__code__)
    assert isinstance(md, CompiledCode)
    assert md.metadata['kind'] == 'baseline'
    assert md.metadata.get('feedback') is not None        # it DID instrument feedback
    assert 'specialized' not in md.metadata               # but it did NOT specialize


def test_runtime_tiers_up_through_the_opto_tier() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    def hot(a, b):  # noqa: ANN001, ANN202
        return a + b - 1

    install(threshold=1, specialize=True)
    try:
        for _ in range(3):
            hot(1, 2)
        deadline = time.monotonic() + 60.0
        while get_code_state(hot)['state'] not in ('READY', 'FAILED') and time.monotonic() < deadline:
            time.sleep(0.02)

        def kind() -> str | None:
            md = get_compiled_metadata(hot)
            return md.get('kind') if md is not None else None

        # first compile is the baseline (dumb + feedback)
        assert kind() == 'baseline'
        # run hot -> the runtime tiers up through the opto tier
        deadline = time.monotonic() + 60.0
        while kind() != 'optimized' and time.monotonic() < deadline:
            hot(5, 6)
            time.sleep(0.02)
        assert kind() == 'optimized'
        assert hot(100, 25) == 124  # and stays correct
    finally:
        shutdown()
