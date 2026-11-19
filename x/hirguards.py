"""hirguards.py PROGRAM : the guards in hir's code for a real program, and how many of them ask again.

The program is warmed under hir until nothing compiles; every function hir compiled has its graph built again from
what its compile had (as paal.hir.testing.graph_of does), and every guard in it is put in one of three:

    first     nothing before it on every way to it asked the same of the same value
    again     an instruction that is passed on every way to it asked exactly this - the same kind of guard, of the
              same value, for the same thing - and it is asked again only because Python may have run since
    twice     ... and nothing that can run Python stands between the two in one block: asked twice for nothing

and, for the check that follows a call (GuardNoFrameObject, CheckBreaker): how many there are, and how many follow
another of their kind with no use of a local between them.

    ./python x/hirguards.py http_ping

Static: every guard in the code, not the ones a request executes (x/hirlines.py has those, by kind). What `again`
counts is what a guard that survived a call - a type that is watched rather than asked - would remove.
"""
import collections
import gc
import sys
import types


def main() -> None:
    name = sys.argv[1]

    import paal
    from paal import _rt
    from paal.hir.ir import ops
    from paal.hir.ir.graphs import dominates
    from paal.hir.ir.graphs import dominators
    from paal.hir.lifting.errors import HirUnsupportedError
    from paal.hir.profiles.sites import FeedbackProfile
    from paal.hir.runtime.compiling import build_graph
    from paal.hir.testing import _spliced_of
    from paal.runtime import _RUNTIME
    from paal.testing import wait_jit_idle
    from paal.tools import bench

    src, arg = bench.SUITES['real'][name]
    fn, a = bench._make(src, arg)
    paal.install(threshold=20, compile_workers=4, engine='hir')
    quiet = 0
    for _ in range(60):
        before = _RUNTIME.compiles
        for _ in range(5):
            fn(a)
        wait_jit_idle(timeout=120.0)
        quiet = quiet + 1 if _RUNTIME.compiles == before else 0
        if quiet >= 3:
            break
    paal.shutdown()

    def key(op):  # what a guard asks, of what
        if isinstance(op, ops.GuardType):
            return ('GuardType', op.args[0], op.cls, op.version)
        if isinstance(op, ops.GuardClassVersion):
            return ('GuardClassVersion', op.args[0], op.version)
        if isinstance(op, ops.GuardUnshadowed):
            return ('GuardUnshadowed', op.args[0], op.cls, op.keys_version)
        if isinstance(op, ops.GuardGlobal):
            return ('GuardGlobal', op.global_name, id(op.obj), id(op.globals))
        if isinstance(op, ops.GuardFunction):
            return ('GuardFunction', id(op.func))
        if isinstance(op, ops.GuardIs):
            return ('GuardIs', op.args[0], id(op.obj))
        return None

    counts: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    after_call: collections.Counter[str] = collections.Counter()
    functions = failed = 0
    seen: set[int] = set()
    _rt.set_thread_disabled(True)
    for o in gc.get_objects():
        if not isinstance(o, types.FunctionType) or id(o.__code__) in seen:
            continue
        seen.add(id(o.__code__))
        md = paal.get_compiled_metadata(o)
        if md is None or md.get('kind') != 'hir' or 'feedback' not in md:
            continue
        callees = md.get('callee_feedback', {})
        try:
            graph = build_graph(
                o.__code__, FeedbackProfile(md['feedback']),
                profiles=lambda c, callees=callees: FeedbackProfile(callees[c]) if c in callees else None,
                observed=bool(md.get('observed')), despecialize=frozenset(md.get('despecialized', ())),
                spliced=_spliced_of(md), dicts=(o.__globals__, o.__builtins__), site_plans=md.get('site_plans'))
        except HirUnsupportedError:
            failed += 1
            continue
        functions += 1
        order = graph.reachable()
        idom = dominators(order)
        # where each thing was asked: key -> [(block, index in block)]
        asked: dict[tuple, list[tuple]] = collections.defaultdict(list)
        for block in order:
            for i, op in enumerate(block.ops):
                k = key(op)
                if k is not None:
                    asked[k].append((block, i))
        for block in order:
            last_check: dict[str, int] = {}
            for i, op in enumerate(block.ops):
                kind = type(op).__name__
                if kind in ('GuardNoFrameObject', 'CheckBreaker'):
                    after_call[kind] += 1
                    j = last_check.get(kind)
                    if j is not None and not any(
                            isinstance(x, (ops.LoadLocal, ops.StoreLocal)) for x in block.ops[j + 1:i]):
                        after_call[kind + ', after another with no local read or written between'] += 1
                    last_check[kind] = i
                k = key(op)
                if k is None:
                    continue
                verdict = 'first'
                for other, j in asked[k]:
                    if other is block and j < i:
                        between = block.ops[j + 1:i]
                        runs = any(type(x).__name__ in ('GuardNoFrameObject', 'CheckBreaker') or
                                   isinstance(x, (ops.Call, ops.Generic, ops.Leaf)) for x in between)
                        verdict = 'again' if runs else 'twice'
                        if not runs:
                            break
                    elif other is not block and dominates(idom, other, block) and verdict == 'first':
                        verdict = 'again'
                counts[k[0]][verdict] += 1
    _rt.set_thread_disabled(False)

    print(f'{name}: {functions} functions of hir\'s ({failed} whose graph could not be built again)')
    print(f'  {"guard":22} {"all":>6} {"first":>6} {"again":>6} {"twice":>6}   again, of all')
    total: collections.Counter[str] = collections.Counter()
    for kind, c in sorted(counts.items(), key=lambda kv: -sum(kv[1].values())):
        n = sum(c.values())
        total.update(c)
        print(f'  {kind:22} {n:6d} {c["first"]:6d} {c["again"]:6d} {c["twice"]:6d}   {100 * c["again"] / n:5.1f}%')
    n = sum(total.values())
    print(f'  {"every guard above":22} {n:6d} {total["first"]:6d} {total["again"]:6d} {total["twice"]:6d}   '
          f'{100 * total["again"] / max(1, n):5.1f}%')
    for kind, n in sorted(after_call.items()):
        print(f'  {kind}: {n}')


if __name__ == '__main__':
    main()
