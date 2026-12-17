"""hirleaves.py PROGRAM [top] : the leaves to the interpreter a SETTLED call of a real program still makes, and from where.

A leave is a guard of hir's code that missed (or an instruction it only knows how to hand over): the frame is put
in order and the rest of that call of the function runs in the interpreter. The engine answers 64 of them from one
function by compiling it again without what missed (x/hirstorms.py) - so a settled program should make few. This
counts what it makes: the program is warmed under hir until nothing compiles, every function's count of leaves is
read, the workload is called a few times more, and the counts are read again.

    ./python x/hirleaves.py http_ping

    leaves a call of the workload, and a request; then, by function: its leaves a call, and the bytecode
    instructions it left at (the runtime keeps the commonest few a function: `LOAD_ATTR@46 x30`)

Counts, not time: it does not need an idle machine.
"""
import collections
import dis
import gc
import os
import sys
import types


CALLS = 4


def main() -> None:
    name = sys.argv[1]
    top = int(sys.argv[2]) if len(sys.argv) > 2 else 25

    import paal
    from paal.runtime import _RUNTIME
    from paal.testing import wait_jit_idle
    from paal.tools.bench import bench

    src, arg = bench.SUITES['real'][name]
    fn, a = bench._make(src, arg)
    paal.install(threshold=1, engine='hir')
    bench._wait(fn, kind='hir', arg=a, deadline_s=1800.0)
    for _ in range(40):
        before = _RUNTIME.compiles
        bench._settle(fn, a)
        wait_jit_idle()
        if _RUNTIME.compiles == before:
            break

    own = os.path.dirname(os.path.abspath(paal.__file__)) + os.sep

    def read() -> dict[types.CodeType, tuple[int, dict[int, int]]]:
        # (not paal's own functions: this reading calls some of them a few thousand times, compiled)
        out = {}
        for o in gc.get_objects():
            if isinstance(o, types.FunctionType) and o.__code__ not in out and \
                    not o.__code__.co_filename.startswith(own):
                md = paal.get_compiled_metadata(o)
                if md is not None and md.get('kind') == 'hir':
                    state = paal.get_code_state(o.__code__) or {}
                    out[o.__code__] = (int(state.get('deopts') or 0), dict(state.get('deopt_sites') or {}))
        return out

    before_counts = read()
    wait_jit_idle()
    compiles = _RUNTIME.compiles
    for _ in range(CALLS):
        fn(a)
    wait_jit_idle()
    still = _RUNTIME.compiles - compiles
    after_counts = read()
    paal.shutdown()

    rows = []
    kinds: collections.Counter[str] = collections.Counter()
    for code, (n, sites) in after_counts.items():
        n0, sites0 = before_counts.get(code, (0, {}))
        if n == n0:
            continue
        opname = {i.offset: i.opname for i in dis.get_instructions(code)}
        at = sorted(((sites[off] - sites0.get(off, 0), off) for off in sites if sites[off] != sites0.get(off, 0)),
                    reverse=True)
        for count, off in at:
            kinds[opname.get(off, '?')] += count
        kinds['(sites the runtime did not keep)'] += (n - n0) - sum(count for count, _ in at)
        rows.append((n - n0, code, [f'{opname.get(off, "?")}@{off} x{count / CALLS:.0f}' for count, off in at]))
    total = sum(r[0] for r in rows)
    requests = a if isinstance(a, int) and a > 0 else 1
    print(f'{name}: {len(after_counts)} functions of hir\'s; settled, {total / CALLS:.0f} leaves a call of the '
          f'workload ({total / CALLS / requests:.1f} a request of its {requests}) from {len(rows)} functions'
          + (f'; {still} compiles while counting - not settled' if still else ''))
    print('  by the instruction left at: ' + ', '.join(f'{k} {v / CALLS:.0f}' for k, v in kinds.most_common(12)))
    for n, code, at in sorted(rows, key=lambda r: -r[0])[:top]:
        where = f'{code.co_filename.rsplit("/", 1)[-1]}:{code.co_firstlineno}'
        print(f'  {n / CALLS:8.0f}  {code.co_qualname:44.44} {where:24.24} {" ".join(at[:4])}')


if __name__ == '__main__':
    main()
