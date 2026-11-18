"""
What stays a bytecode instruction in the hir engine's code for a real-program workload, and whether the built-in
tier's planner had a plan for it: over every function the engine compiled, by opcode.

    ./python x/hirgeneric.py http_ping

"planned" is an instruction lowered with one of the built-in tier's caches or call plans under it; the rest run
the generic way - a C call into the interpreter's own machinery - every time.
"""
import collections
import gc
import sys
import types

import paal
from paal import _rt
from paal.hir.ir.ops import Generic
from paal.hir.profiles.sites import FeedbackProfile
from paal.hir.runtime.compiling import build_graph
from paal.testing import wait_jit_idle
from paal.tools import bench


def main() -> None:
    name = sys.argv[1]
    src, arg = bench.SUITES['real'][name]
    fn, a = bench._make(src, arg)
    paal.install(threshold=20, engine='hir')
    for _ in range(30):
        for _ in range(5):
            fn(a)
        wait_jit_idle(timeout=120.0)
    paal.shutdown()
    # (a graph is lifted with the dicts its code was compiled for, which the plans name by address)
    dict_at = {id(o): o for o in gc.get_objects() if type(o) is dict}
    total: collections.Counter[str] = collections.Counter()
    planned: collections.Counter[str] = collections.Counter()
    typed = 0
    functions = 0
    for code in [o for o in gc.get_objects() if isinstance(o, types.CodeType)]:
        md = paal.get_compiled_metadata(code)
        if not md or md.get('kind') != 'hir':
            continue
        functions += 1
        plans = md.get('site_plans')
        callees = md.get('callee_feedback', {})
        dicts = None
        if plans is not None and plans.watch_dicts is not None:
            g, b = (dict_at.get(addr) for addr in plans.watch_dicts)
            if g is not None and b is not None:
                dicts = (g, b)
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
        have: set[int] = set()
        if plans is not None:
            for mapping in (
                    plans.method_cache, plans.poly_method_cache, plans.attr_cache, plans.class_values,
                    plans.class_attrs, plans.store_cache, plans.specialized):
                have |= set(mapping)
            if isinstance(plans.known_calls, dict):
                have |= set(plans.known_calls)
            for planned_calls in plans.calls.values():
                if planned_calls:
                    have |= set(planned_calls)
            if plans.global_cells is not None:
                have |= set(plans.global_cells.offsets)
            have -= plans.fused - graph.fused
        for block in graph.reachable():
            for op in block.ops:
                if isinstance(op, Generic):
                    opname = op.instr.opinfo.name
                    total[opname] += 1
                    if op.instr.offset in have:
                        planned[opname] += 1
                elif op.rep is not None:
                    typed += 1
    generic = sum(total.values())
    print(f'{name}: {functions} functions compiled by hir; {typed} typed instructions, {generic} generic '
          f'({sum(planned.values())} of them planned)')
    print(f'  {"opcode":28} {"generic":>8} {"planned":>8} {"unplanned":>10}')
    for opname, n in total.most_common(40):
        print(f'  {opname:28} {n:8d} {planned[opname]:8d} {n - planned[opname]:10d}')


if __name__ == '__main__':
    main()
