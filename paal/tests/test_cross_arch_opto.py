"""
The optimizing tier, cross-compiled: everything it emits must assemble for arm64 (linux and darwin share pyqbe's arm64
backend) as well as amd64 - attribute and method caches, inlined bodies, loop carry, cached global loads (docs/42).
Only the native arch can run the code here, so the glue and numeric bench workloads are warmed natively to record real
type feedback, then each one's optimized compile is redone for every arch from that same feedback.
"""
import types

import pytest

from .. import get_code_state
from .. import get_compile_failure
from .. import get_compiled_metadata
from ..baseline.codegen import codegen
from ..feedback import FeedbackBuffer
from ..feedback import feedback_of
from ..runtime import _RUNTIME
from ..targets import Target
from ..testing import jit_session
from ..testing import native_backend
from ..tools import bench


##


def _callee_feedback(code: types.CodeType) -> FeedbackBuffer | None:
    return feedback_of(get_compiled_metadata(code))


def _compile_all(
        arches: str | tuple[str, ...],
        suites: tuple[str, ...],
        only: str | None = None,
) -> dict[str, set[str]]:
    # every workload of `suites` (or just `only`), warmed natively to the optimizing tier, then compiled again for each
    # of `arches` from the same feedback; {workload -> the optimizations its compiles used}
    workloads = {
        name: bench._make(src, arg)  # noqa: SLF001
        for suite in suites
        for name, (src, arg) in bench.SUITES[suite].items()
        if only is None or name == only
    }
    features: dict[str, set[str]] = {}
    # threshold 20: the workloads' own functions, called many times, compile; the one-off stdlib and harness code they
    # touch does not - at 1 it all queued, and a whole program's compiles could still be running at shutdown on a
    # loaded machine
    with jit_session(threshold=20, specialize=True):
        for fn, arg in workloads.values():
            bench._wait(fn, kind='optimized', arg=arg)  # noqa: SLF001
        for name, (fn, _) in workloads.items():
            md = get_compiled_metadata(fn)
            fb = feedback_of(md)
            assert fb is not None, (name, md, get_code_state(fn), get_compile_failure(fn))
            for arch in (arches,) if isinstance(arches, str) else arches:
                cg = codegen(
                    fn.__code__,
                    target=Target(arch, 'linux'),
                    registers=True,
                    specialize=fb,
                    callee_feedback=_callee_feedback,
                    resolve_code=_RUNTIME._resolve_code,  # noqa: SLF001  (function-call and nested inlines, docs/43-44)
                )
                assert len(cg.code) > 0, (name, arch)
                features.setdefault(name, set()).update(
                    k
                    for k, v in (
                        ('attr_cache', cg.attr_cache),
                        ('method_cache', cg.method_cache),
                        ('inlined', cg.inlined),
                        ('loop_carried', cg.loop_carried),
                        ('global_cache', cg.global_cache),
                        ('inline_nested', cg.inline_nested),
                    )
                    if v
                )
    return features


@pytest.mark.parametrize('arch', ['arm64', 'amd64'])
def test_optimized_tier_compiles_for_every_arch(arch: str) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch (the feedback is recorded natively)')
    features = _compile_all(arch, ('glue', 'glue2', 'numeric'))

    # the corpus really exercises each optimization on this arch
    seen = set().union(*features.values())
    assert {'attr_cache', 'method_cache', 'inlined', 'loop_carried', 'global_cache', 'inline_nested'} <= seen, features


@pytest.mark.parametrize('name', sorted(bench.SUITES['game']))
def test_whole_programs_compile_for_every_arch(name: str) -> None:
    # the composition suite (docs/45): whole programs reach op shapes the microbenchmarks do not - each warmed once,
    # then compiled for both arches
    if not native_backend():
        pytest.skip('no native backend for this arch (the feedback is recorded natively)')
    assert _compile_all(('arm64', 'amd64'), ('game',), only=name)
