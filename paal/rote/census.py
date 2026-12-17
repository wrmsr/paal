"""
What the engine made of a workload's sites: how many instructions of adaptive families its compiled functions have,
how many of them got a fast path, and which specialized forms the interpreter had put there that the engine has no
emitters for - the list to write emitters from.

    python -m paal.rote.census test.test_json test.test_dataclasses     CPython test modules, three rounds each
    python -m paal.rote.census --bench glue glue2 game                   the bench suites' workloads

Counted per site of each function's latest compile, not per execution: a form on a cold path counts like one in a
loop.
"""
import collections
import io
import sys
import typing as ta
import unittest
import warnings

from .. import install
from .. import shutdown
from ..runtime import _RUNTIME
from ..testing import wait_jit_idle
from ..tools.bench import bench as _bench
from . import dsl
from .site import SiteStats
from .site import supported


##


def _run_tests(modules: ta.Sequence[str], rounds: int = 3) -> None:
    warnings.simplefilter('ignore')
    for _ in range(rounds):
        for module in modules:
            suite = unittest.defaultTestLoader.loadTestsFromName(module)
            unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)

        wait_jit_idle(timeout=60.0)


def _run_bench(suites: ta.Sequence[str], rounds: int = 3) -> None:
    made = [_bench._make(src, arg) for s in suites for src, arg in _bench.SUITES[s].values()]  # noqa: SLF001
    for _ in range(rounds):
        for fn, a in made:
            for _ in range(60):
                fn(a)

        wait_jit_idle(timeout=60.0)


def census() -> None:
    forms = dsl.forms()
    codes = 0
    sites = fast = unspecialized = 0
    code_bytes = 0
    seconds = 0.0
    missing: collections.Counter[str] = collections.Counter()
    compiled: collections.Counter[str] = collections.Counter()
    by_family: dict[str, list[int]] = {}
    for _ref, md in list(_RUNTIME._compiled_metadata._entries.values()):  # noqa: SLF001
        if md.get('kind') != 'rote':
            continue
        codes += 1
        code_bytes += md['code_bytes']
        seconds += md.get('seconds', 0.0)
        stats: ta.Mapping[int, SiteStats] = md['sites']
        for st in stats.values():
            sites += 1
            fam = by_family.setdefault(st.family, [0, 0])
            fam[0] += 1
            if st.forms:
                fast += 1
                fam[1] += 1
                compiled.update(st.forms)

            elif not st.seen:
                unspecialized += 1

            missing.update(f for f in st.seen if not supported(forms[f]))

    print(
        f'{codes} functions, {sites} sites: {fast} with a fast path ({100 * fast / max(1, sites):.0f}%), '
        f'{unspecialized} the interpreter had not specialized, '
        f'{sites - fast - unspecialized} specialized to something with no emitter',
    )
    print(
        f'{code_bytes:,} bytes of machine code ({code_bytes // max(1, sites):,} per site), '
        f'{seconds:.1f} s compiling them ({1000 * seconds / max(1, sites):.1f} ms per site; each function\'s '
        f'latest compile)',
    )
    print('\nby family (sites, with a fast path):')
    for name, (n, f) in sorted(by_family.items(), key=lambda kv: -kv[1][0]):
        print(f'  {name:18} {n:6} {f:6}  {100 * f / max(1, n):3.0f}%')
    print('\nforms seen that have no fast path (sites):')
    for name, n in missing.most_common(30):
        lacking = [p.uop for p in forms[name].parts if not _has(p.uop)]
        print(f'  {n:6}  {name:40} lacks {" ".join(lacking)}')

    print('\nforms compiled in (sites):')
    for name, n in compiled.most_common(40):
        print(f'  {n:6}  {name}')


def _has(uop: str) -> bool:
    from .site import UOPS  # noqa: PLC0415

    return uop in UOPS


def _main(argv: ta.Sequence[str]) -> None:
    args = list(argv)
    install(threshold=4, engine='rote')
    try:
        if args[:1] == ['--bench']:
            _run_bench(args[1:] or ['glue'])
        else:
            _run_tests(args or ['test.test_json'])

        wait_jit_idle(timeout=120.0)
        census()
    finally:
        shutdown()


if __name__ == '__main__':
    _main(sys.argv[1:])
