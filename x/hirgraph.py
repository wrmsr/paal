"""
The hir engine's graph for one function of a real-program workload, as the engine compiled it, with its source.

    ./python x/hirgraph.py http_ping ByteStreamBuffers.iter_segments
"""
import gc
import inspect
import sys
import types

import paal
from paal import _rt
from paal.hir.ir.printing import format_graph
from paal.hir.profiles.sites import FeedbackProfile
from paal.hir.runtime.compiling import build_graph
from paal.testing import wait_jit_idle
from paal.tools import bench


def main() -> None:
    name, qualname = sys.argv[1], sys.argv[2]
    src, arg = bench.SUITES['real'][name]
    fn, a = bench._make(src, arg)
    paal.install(threshold=20, engine='hir')
    for _ in range(30):
        for _ in range(5):
            fn(a)
        wait_jit_idle(timeout=120.0)
    paal.shutdown()
    dict_at = {id(o): o for o in gc.get_objects() if type(o) is dict}
    for code in [o for o in gc.get_objects() if isinstance(o, types.CodeType) and o.co_qualname == qualname]:
        md = paal.get_compiled_metadata(code)
        print(f'== {code.co_qualname}  {code.co_filename}:{code.co_firstlineno}')
        try:
            print(inspect.getsource(code))
        except (OSError, TypeError):
            pass
        if not md or md.get('kind') != 'hir':
            print('not hir:', (md or {}).get('kind'))
            continue
        print({k: md.get(k) for k in ('typed', 'generic', 'leaves', 'observed', 'despecialized', 'storms')})
        plans = md.get('site_plans')
        dicts = None
        if plans is not None and plans.watch_dicts is not None:
            g, b = (dict_at.get(addr) for addr in plans.watch_dicts)
            if g is not None and b is not None:
                dicts = (g, b)
        callees = md.get('callee_feedback', {})
        _rt.set_thread_disabled(True)
        try:
            graph = build_graph(
                code,
                FeedbackProfile(md['feedback']),
                profiles=lambda c, callees=callees: FeedbackProfile(callees[c]) if c in callees else None,
                observed=bool(md.get('observed')),
                despecialize=frozenset(md.get('despecialized', ())),
                dicts=dicts,
                site_plans=plans,
            )
        finally:
            _rt.set_thread_disabled(False)
        print(format_graph(graph))


if __name__ == '__main__':
    main()
