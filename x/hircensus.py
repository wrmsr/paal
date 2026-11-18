"""
What the hir engine takes of the bench workloads, and what it hands to the built-in tiers and why.

    ./python x/hircensus.py [suite ...]        (glue glue2 game numeric unless said)
    ./python x/hircensus.py --builtin          the built-in optimizing tier's compiles of the same: what they cost
    ./python x/hircensus.py --generic          ... and which bytecode instructions stay themselves in hir's code
"""
import sys
from collections import Counter

import paal
from paal.engines import get_engine
from paal.hir.ir.ops import Generic
from paal.hir.profiles.sites import FeedbackProfile
from paal.hir.runtime.compiling import build_graph
from paal.testing import wait_jit_idle
from paal.tools import bench


def main() -> None:
    args = sys.argv[1:]
    builtin = '--builtin' in args  # the built-in optimizing tier's compiles of the same, for their cost
    generic = '--generic' in args  # which bytecode instructions stay themselves in hir's code, by how many
    suites = [a for a in args if not a.startswith('--')] or ['glue', 'glue2', 'game', 'numeric']
    workloads = {
        name: bench._make(src, arg)
        for suite in suites
        for name, (src, arg) in bench.SUITES[suite].items()
    }
    if builtin:
        paal.install(threshold=20, specialize=True)
    else:
        paal.install(threshold=20, engine='hir')
    engine = get_engine('hir')
    for _ in range(8):
        for fn, arg in workloads.values():
            for _ in range(12):
                fn(arg)
        wait_jit_idle(timeout=120.0)
    kinds: Counter = Counter()
    ops: Counter = Counter()
    seconds = 0.0
    size = 0
    stay: Counter = Counter()
    for work, _ in workloads.values():
        seen = set()
        for value in work.__globals__.values():
            members = vars(value).values() if isinstance(value, type) else [value]
            for member in members:
                code = getattr(member, '__code__', None)
                if code is None or code in seen or getattr(member, '__globals__', None) is not work.__globals__:
                    continue
                seen.add(code)
                md = paal.get_compiled_metadata(member)
                kinds[md.get('kind') if md else 'not compiled'] += 1
                if md and md.get('kind') == 'optimized':
                    ops['optimized seconds x1000'] += int(md.get('compile_seconds', 0.0) * 1000)
                    ops['optimized bytes'] += md['code_bytes']
                if md and md.get('kind') == 'hir':
                    ops['typed'] += md['typed']
                    ops['generic'] += md['generic']
                    ops['spliced calls'] += len(md.get('callee_feedback', {}))
                    ops['observed'] += bool(md.get('observed'))
                    seconds += md.get('compile_seconds', 0.0)
                    size += md['code_bytes']
                    if generic:
                        callees = md.get('callee_feedback', {})
                        graph = build_graph(
                            code,
                            FeedbackProfile(md['feedback']),
                            profiles=lambda c, callees=callees: FeedbackProfile(callees[c]) if c in callees else None,
                            observed=bool(md.get('observed')),
                        )
                        stay.update(
                            op.instr.opinfo.name
                            for block in graph.reachable() for op in block.ops if isinstance(op, Generic))
    print('functions by what compiled them:', dict(kinds))
    print('refused by hir, by reason:', dict(engine.refused))
    for error in engine.errors:
        print(f'an hir compile failed: {error.qualname}\n{error.traceback}')
    print('in hir code: instructions', dict(ops))
    print(f'hir compiles: {seconds:.1f} s in all, {size} bytes of code')
    if generic:
        print('instructions that stay themselves:', ', '.join(f'{name} {n}' for name, n in stay.most_common(24)))
    paal.shutdown()


if __name__ == '__main__':
    main()
