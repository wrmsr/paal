# ruff: noqa: S101
"""
What this engine emits, compiled for the other architecture too: everything must go through qbe and asm for arm64
(linux and darwin share the backend) as well as amd64. Only the native one can be run here, so the bench workloads
are warmed natively - which records their profiles and says which functions this engine takes - and each of those is
then compiled again for every architecture, in both tiers: from the same profile, and as the first tier makes it.
"""
import types

import pytest

from ... import get_compiled_metadata
from ...targets import Target
from ...testing import wait_jit_idle
from ...tools.bench import bench
from ...utils import dataclasses as dc
from ..lifting.errors import HirUnsupportedError
from ..profiling.recording import Recording
from ..profiling.store import ProfileStore
from ..runtime.compiling import KIND
from ..runtime.compiling import Inputs
from ..runtime.compiling import generate
from ..runtime.compiling import made_from
from ..runtime.compiling import plan_sites
from ..runtime.tiers import FIRST
from ..testing import hir_session


##


def _functions(ns_fn: types.FunctionType) -> list[types.FunctionType]:
    # the workload's function and every function and method of its module
    found: dict[types.CodeType, types.FunctionType] = {}
    for value in ns_fn.__globals__.values():
        members = vars(value).values() if isinstance(value, type) else [value]
        for member in members:
            if isinstance(member, types.FunctionType) and member.__globals__ is ns_fn.__globals__:
                found[member.__code__] = member
    return list(found.values())


@pytest.mark.parametrize('suite', ['glue', 'glue2', 'game', 'numeric'])
def test_everything_compiled_assembles_for_both_architectures(suite: str) -> None:
    workloads = {name: bench._make(src, arg) for name, (src, arg) in bench.SUITES[suite].items()}  # noqa: SLF001
    compiled = 0
    typed = 0
    with hir_session(threshold=20):
        for _ in range(6):
            for fn, arg in workloads.values():
                for _ in range(12):
                    fn(arg)
            assert wait_jit_idle(timeout=120.0)
        for name, (work, _) in workloads.items():
            for fn in _functions(work):  # type: ignore[arg-type]
                md = get_compiled_metadata(fn)
                if md is None or md.get('kind') != KIND:
                    continue
                made = made_from(md)
                # (with its calls planned, as the engine compiles)
                made = dc.replace(made, site_plans=plan_sites(fn.__code__, made.profile))
                first = Inputs(tier=FIRST, recording=Recording(FIRST.probes(), ProfileStore()))
                for arch in ('arm64', 'amd64'):
                    target = Target(arch, 'linux')
                    # the first tier's code: every instruction itself, and the recording
                    assert len(generate(fn.__code__, first, target=target).machine) > 0, (name, fn.__qualname__, arch)
                    try:
                        gen = generate(fn.__code__, made, target=target)
                    except HirUnsupportedError:
                        continue  # (what was spliced in natively may since have changed its mind)
                    assert len(gen.machine) > 0, (name, fn.__qualname__, arch)
                    typed += gen.typed
                compiled += 1
    assert compiled >= 3 and typed > 0, (suite, compiled, typed)
