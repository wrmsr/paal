"""
Everything the engine emits assembles for arm64 as well as amd64 (linux and darwin share qbe's arm64 backend): the
bench workloads, warmed in the interpreter so that their bytecode is specialized, generated for both. Only the native
one can run here; the other must at least be code.
"""
import types

import pytest

from ...targets import Target
from ...testing import native_backend
from ...tools.bench import bench
from .. import snapshot
from ..compiler import generate


def _functions(suite: str) -> list[tuple[str, types.FunctionType]]:
    out: list[tuple[str, types.FunctionType]] = []
    for name, (src, arg) in bench.SUITES[suite].items():
        fn, a = bench._make(src, arg)
        for _ in range(8):
            fn(a)
        ns = fn.__globals__
        out.extend(
            (f'{name}.{k}', v)
            for k, v in ns.items()
            if isinstance(v, types.FunctionType) and v.__globals__ is ns
        )
    return out


@pytest.mark.parametrize('suite', ['glue', 'glue2', 'game'])
def test_the_workloads_generate_for_both_arches(suite: str) -> None:
    if not native_backend():
        return
    forms: set[str] = set()
    for name, fn in _functions(suite):
        snap = snapshot.take(fn.__code__)
        sizes = {}
        for arch in ('amd64', 'arm64'):
            gen = generate(fn.__code__, snap, target=Target(arch=arch, platform='linux'))
            assert gen.machine, (name, arch)
            sizes[arch] = len(gen.machine)
            forms |= {f for st in gen.sites.values() for f in st.forms}
        assert all(sizes.values()), (name, sizes)
    assert forms, suite  # (something was specialized, and compiled in)
