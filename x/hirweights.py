"""
What one request of a real-program workload executes, bytecode instruction by bytecode instruction, and what the hir
engine made of each: typed in its graph, or left to the built-in tier's lowering (`Generic`) - with one of that
tier's plans under it, by kind, or bare.

    ./python x/hirweights.py http_ping [top]

The engine compiles what it compiles; then the JIT is taken off and one request is counted under the interpreter
(sys.monitoring's INSTRUCTION events). An instruction of a body the engine spliced into its caller is counted where
the interpreter runs it - in the callee - and classified by the callee's own compile, if it has one.
"""
import collections
import gc
import sys
import types

import paal
from paal import _rt
from paal.bytecode.decoding import decode
from paal.engines import get_engine
from paal.hir.ir.ops import Generic
from paal.hir.profiles.plans import plan_field
from paal.hir.profiles.plans import plan_method
from paal.hir.profiles.sites import FeedbackProfile
from paal.hir.runtime.compiling import build_graph
from paal.testing import wait_jit_idle
from paal.tools import bench


def _plan_kind(plans, offset: int) -> str | None:  # noqa: ANN001
    if plans is None:
        return None
    for kind in ('method_cache', 'poly_method_cache', 'attr_cache', 'class_values', 'class_attrs', 'store_cache',
                 'specialized'):
        if offset in getattr(plans, kind):
            return kind
    for kind, planned in plans.calls.items():
        if planned and offset in planned:
            entry = planned[offset] if isinstance(planned, dict) else None
            return f'{kind}: {entry.kind}' if kind in ('builtin_calls', 'c_calls') and hasattr(entry, 'kind') else kind
    if isinstance(plans.known_calls, dict) and offset in plans.known_calls:
        return 'known_calls'
    if plans.global_cells is not None and offset in plans.global_cells.offsets:
        return 'global_cell'
    return None


def _why_attr(code: types.CodeType, instr, profile: FeedbackProfile) -> str:  # noqa: ANN001
    # why hir's own lifter did not type this LOAD_ATTR (its own rules, asked again)
    seen = profile.operand_types(instr.offset)
    if not seen:
        return 'no profile'
    cls = seen[0]
    if cls is None:
        return 'several types'
    name = code.co_names[instr.oparg >> 1]
    form = 'method' if instr.oparg & 1 else 'plain'
    if form == 'method':
        if plan_method(cls, name) is not None:
            return 'method: plannable (not typed: operand?)'
        return f'method: no plan ({"class" if isinstance(cls, type) and issubclass(cls, type) else "instance"})'
    if plan_field(cls, name) is not None:
        return 'plain: plannable (not typed: operand?)'
    if issubclass(cls, type):
        return 'plain: read off a class'
    if cls is types.ModuleType:
        return 'plain: read off a module'
    return 'plain: not an instance value or slot'


def _planned_attr(code: types.CodeType, instr, profile: FeedbackProfile, plans, kind: str) -> str:  # noqa: ANN001
    # a LOAD_ATTR the built-in tier planned and hir left to it: which shape of plan
    form = 'method form' if instr.oparg & 1 else 'plain form'
    seen = profile.operand_types(instr.offset)
    cls = seen[0] if seen else None
    name = code.co_names[instr.oparg >> 1]
    mine = None
    if cls is not None:
        mine = plan_method(cls, name) if instr.oparg & 1 else plan_field(cls, name)
    own = 'hir plans it too' if mine is not None else 'hir has no plan'
    if kind == 'attr_cache':
        e = plans.attr_cache[instr.offset]
        shape = (
            'tuple field' if e.tuple_index >= 0 else
            'value behind a class default, fallback' if e.fallback else
            'value behind a class default' if e.descr_addr else
            'slot' if e.is_slot else
            'instance value')
        return f'attr_cache: {shape}, {form}; {own}'
    if kind == 'method_cache':
        e = plans.method_cache[instr.offset]
        shape = {0: 'instance receiver', 1: 'class receiver, classmethod', 2: 'class receiver, function'}[
            e.class_receiver]
        fused = ', with its PUSH_NULL' if instr.offset in plans.fused_nulls else ''
        return f'method_cache: {shape}{fused}, {form}; {own}'
    return f'{kind}: {form}'


def main() -> None:
    name = sys.argv[1]
    top = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    src, arg = bench.SUITES['real'][name]
    fn, a = bench._make(src, arg)
    paal.install(threshold=20, engine='hir')
    for _ in range(30):
        for _ in range(5):
            fn(a)
        wait_jit_idle(timeout=120.0)
    engine = get_engine('hir')
    refused = dict(engine.refused)
    errors = list(engine.errors)
    paal.shutdown()

    dict_at = {id(o): o for o in gc.get_objects() if type(o) is dict}
    kinds: dict[tuple[types.CodeType, int], str] = {}
    whys: dict[tuple[types.CodeType, int], str] = {}
    compiled: set[types.CodeType] = set()
    for code in [o for o in gc.get_objects() if isinstance(o, types.CodeType)]:
        md = paal.get_compiled_metadata(code)
        if not md or md.get('kind') != 'hir':
            continue
        compiled.add(code)
        plans = md.get('site_plans')
        callees = md.get('callee_feedback', {})
        dicts = None
        if plans is not None and plans.watch_dicts is not None:
            g, b = (dict_at.get(addr) for addr in plans.watch_dicts)
            if g is not None and b is not None:
                dicts = (g, b)
        profile = FeedbackProfile(md['feedback'])
        _rt.set_thread_disabled(True)
        try:
            graph = build_graph(
                code,
                profile,
                profiles=lambda c, callees=callees: FeedbackProfile(callees[c]) if c in callees else None,
                observed=bool(md.get('observed')),
                despecialize=frozenset(md.get('despecialized', ())),
                dicts=dicts,
                site_plans=plans,
            )
        finally:
            _rt.set_thread_disabled(False)
        fused_away = (plans.fused - graph.fused) if plans is not None else frozenset()
        for block in graph.reachable():
            for op in block.ops:
                if not isinstance(op, Generic):
                    continue
                off = op.instr.offset
                kind = _plan_kind(plans, off) if off not in fused_away else None
                kinds[(code, off)] = f'generic: {kind}' if kind is not None else 'generic: bare'
                if op.instr.opinfo.name == 'LOAD_ATTR' and kind is None:
                    whys[(code, off)] = _why_attr(code, op.instr, profile)
                elif op.instr.opinfo.name == 'LOAD_ATTR':
                    whys[(code, off)] = _planned_attr(code, op.instr, profile, plans, kind)

    counts: collections.Counter[tuple[types.CodeType, int]] = collections.Counter()
    mon = sys.monitoring
    tool = 3
    mon.use_tool_id(tool, 'hirweights')

    def on_instruction(code: types.CodeType, offset: int) -> None:
        counts[(code, offset)] += 1

    mon.register_callback(tool, mon.events.INSTRUCTION, on_instruction)
    for _ in range(3):
        fn(1)
    mon.set_events(tool, mon.events.INSTRUCTION)
    try:
        fn(1)
    finally:
        mon.set_events(tool, 0)
        mon.free_tool_id(tool)

    opname: dict[tuple[types.CodeType, int], str] = {}
    by_code: dict[types.CodeType, dict[int, str]] = {}
    for code, off in counts:
        names = by_code.get(code)
        if names is None:
            try:
                names = {i.offset: i.opinfo.name for i in decode(code, refuse_instrumented=False).instrs}
            except Exception:  # noqa: BLE001
                names = {}
            by_code[code] = names
        opname[(code, off)] = names.get(off, '?')

    total = sum(counts.values())
    by_class: collections.Counter[str] = collections.Counter()
    by_op: collections.Counter[tuple[str, str]] = collections.Counter()
    by_why: collections.Counter[str] = collections.Counter()
    for key, n in counts.items():
        code, _ = key
        if opname[key] == '?':
            cls = 'skipped by the decoder (RESUME, NOP, caches)'
        elif code not in compiled:
            cls = 'not compiled by hir'
        else:
            cls = kinds.get(key, 'typed')
        by_class[cls] += n
        by_op[(opname[key], cls)] += n
        if key in whys:
            by_why[whys[key]] += n

    print(f'{name}: one request, {total} bytecode instructions executed')
    for cls, n in by_class.most_common():
        print(f'  {n:7d} {100 * n / total:5.1f}%  {cls}')
    print(f'  the generic ones, by opcode and plan (top {top}):')
    shown = 0
    for (op, cls), n in by_op.most_common():
        if not cls.startswith('generic'):
            continue
        print(f'    {n:7d} {100 * n / total:5.1f}%  {op:24} {cls}')
        shown += 1
        if shown >= top:
            break
    print('  generic LOAD_ATTRs, by what they are:')
    for why, n in by_why.most_common():
        print(f'    {n:7d} {100 * n / total:5.1f}%  {why}')
    # the functions hir does not have, by what runs them instead and how much of the request they are
    elsewhere: collections.Counter[tuple[str, str]] = collections.Counter()
    for (code, _), n in counts.items():
        if code in compiled:
            continue
        md = paal.get_compiled_metadata(code)
        state = (md or {}).get('kind') or 'interpreted'
        if md is not None and md.get('kind') == 'optimized' and 'feedback' in md:
            state = 'optimized (after hir: refused, or its code kept leaving)'
        elsewhere[(state, code.co_qualname)] += n
    print(f'  hir refused, by reason: {refused}')
    for error in errors[:3]:
        print(f'  hir error in {error.qualname}: {error.traceback.strip().splitlines()[-1]}')
    print('  not compiled by hir, by function (top 14):')
    for (state, qualname), n in elsewhere.most_common(14):
        print(f'    {n:7d} {100 * n / total:5.1f}%  {qualname:48} {state}')
    print('  not compiled by hir, by opcode (top 8):')
    shown = 0
    for (op, cls), n in by_op.most_common():
        if cls != 'not compiled by hir':
            continue
        print(f'    {n:7d} {100 * n / total:5.1f}%  {op}')
        shown += 1
        if shown >= 8:
            break


if __name__ == '__main__':
    main()
