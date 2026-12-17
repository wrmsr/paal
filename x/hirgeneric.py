"""
What stays a bytecode instruction in the hir engine's code for a real-program workload: over every function the
engine compiled, by opcode.

    ./python x/hirgeneric.py http_ping

Each runs the plain way - the interpreter's own step, a C call - every time (paal.hir.lowering.generic). Until
docs/82 some had one of the built-in tier's caches or call plans under them, and this printed which; none has
now. `x/hirweights.py` says what each costs in a request.
"""
import collections
import gc
import sys
import types

import paal
from paal import _rt
from paal.hir.ir.ops import Generic
from paal.hir.runtime.compiling import build_graph
from paal.hir.runtime.compiling import made_from
from paal.testing import wait_jit_idle
from paal.tools.bench import bench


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
    total: collections.Counter[str] = collections.Counter()
    typed = 0
    functions = 0
    for code in [o for o in gc.get_objects() if isinstance(o, types.CodeType)]:
        md = paal.get_compiled_metadata(code)
        if not md or md.get('kind') != 'hir':
            continue
        functions += 1
        _rt.set_thread_disabled(True)
        try:
            graph = build_graph(code, made_from(md))
        finally:
            _rt.set_thread_disabled(False)
        for block in graph.reachable():
            for op in block.ops:
                if isinstance(op, Generic):
                    opname = op.instr.opinfo.name
                    total[opname] += 1
                elif op.rep is not None:
                    typed += 1
    generic = sum(total.values())
    print(f'{name}: {functions} functions compiled by hir; {typed} typed instructions, {generic} generic')
    print(f'  {"opcode":28} {"generic":>8}')
    for opname, n in total.most_common(40):
        print(f'  {opname:28} {n:8d}')


if __name__ == '__main__':
    main()
