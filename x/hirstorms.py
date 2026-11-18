"""
Which of the hir engine's compiles keep leaving for the interpreter, and from where: for a real-program workload,
each function the engine recompiles (or gives to the built-in tier) because its code left 64 times - the bytecode
instruction it left at most, and the typed instructions of the graph that leave there.

    ./python x/hirstorms.py http_ping
"""
import collections
import gc
import sys
import types

import paal
from paal import _rt
from paal.hir.profiles.sites import FeedbackProfile
from paal.hir.runtime import engine as eng
from paal.hir.runtime.compiling import build_graph
from paal.testing import wait_jit_idle
from paal.tools import bench


def main() -> None:
    name = sys.argv[1]
    src, arg = bench.SUITES['real'][name]
    fn, a = bench._make(src, arg)
    storms: list[tuple[types.CodeType, bool, dict, dict]] = []
    orig = eng.HirEngine.compile_one

    def compile_one(self, runtime, code, dicts):  # noqa: ANN001, ANN202
        prev = runtime.get_compiled_metadata(code)
        if prev is not None and prev.get('kind') == 'hir':
            state = _rt.get_code_state(code)
            if state['deopts'] - prev.get('deopts_at_compile', 0) >= eng.STORM:
                storms.append((code, bool(prev.get('observed')), dict(state), prev))
        return orig(self, runtime, code, dicts)

    eng.HirEngine.compile_one = compile_one  # type: ignore[method-assign]
    paal.install(threshold=20, engine='hir')
    for _ in range(30):
        for _ in range(5):
            fn(a)
        wait_jit_idle(timeout=120.0)
    paal.shutdown()

    dict_at = {id(o): o for o in gc.get_objects() if type(o) is dict}
    print(f'{name}: {len(storms)} storms')
    reasons: collections.Counter[str] = collections.Counter()
    plan_kinds: collections.Counter[str] = collections.Counter()
    for code, observed, state, md in storms:
        sites = sorted(dict(state.get('deopt_sites', {})).items(), key=lambda s: -s[1])[:2]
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
                observed=observed,
                despecialize=frozenset(md.get('despecialized', ())),
                dicts=dicts,
                site_plans=plans,
            )
        finally:
            _rt.set_thread_disabled(False)
        leaving: dict[int, collections.Counter[str]] = {}
        opname = {i.offset: i.opinfo.name for i in graph.decoded.instrs}
        for block in graph.reachable():
            for op in block.ops:
                if op.state is not None:
                    leaving.setdefault(op.state.instr.offset, collections.Counter())[
                        f'{op.mnemonic} {op.attrs()}'.strip()] += 1
        said = []
        for offset, n in sites:
            ops = ', '.join(f'{k}' for k, _ in leaving.get(offset, collections.Counter()).most_common(4))
            kind = None
            if plans is not None:
                for field in ('method_cache', 'poly_method_cache', 'attr_cache', 'class_values', 'class_attrs',
                              'store_cache', 'specialized'):
                    if offset in getattr(plans, field):
                        kind = field
                for field, planned in plans.calls.items():
                    if planned and offset in planned:
                        kind = field
                if kind is None and isinstance(plans.known_calls, dict) and offset in plans.known_calls:
                    kind = 'known_calls'
            if kind is not None:
                ops += f' <{kind}>'
                plan_kinds[kind] += 1
            said.append(f'{n}x at {offset} {opname.get(offset, "?")} [{ops}]')
            for k in leaving.get(offset, {}):
                reasons[k.split(' ')[0]] += 1
        print(f'  {code.co_qualname:44} {"observed" if observed else "first":8} {"; ".join(said)}'[:230])
    print(f'  the built-in tier\'s plans under the stormed sites: {dict(plan_kinds)}')
    print('  the instructions that can leave at the stormed sites, by kind:')
    for kind, n in reasons.most_common(12):
        print(f'    {n:4d}  {kind}')


if __name__ == '__main__':
    main()
