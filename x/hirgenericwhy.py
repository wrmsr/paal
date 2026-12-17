"""
What the instructions hir leaves as they are were given, for one opcode of a real-program workload: over every
function the engine compiled from a profile, each generic instruction of that opcode with its oparg and what the
profile says of its operands - counted (statically: a site once, however often it runs; x/hirweights.py weighs).

    ./python x/hirgenericwhy.py json_stream COMPARE_OP

To see what a typed form would have to cover before writing one.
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
    name, opname = sys.argv[1], sys.argv[2]
    src, arg = bench.SUITES['real'][name]
    fn, a = bench._make(src, arg)  # noqa: SLF001
    paal.install(threshold=20, engine='hir')
    for _ in range(30):
        for _ in range(5):
            fn(a)
        wait_jit_idle(timeout=120.0)
    paal.shutdown()
    seen: collections.Counter[str] = collections.Counter()
    where: dict[str, str] = {}
    for code in [o for o in gc.get_objects() if isinstance(o, types.CodeType)]:
        md = paal.get_compiled_metadata(code)
        if not md or md.get('kind') != 'hir':
            continue
        _rt.set_thread_disabled(True)
        try:
            made = made_from(md)
            graph = build_graph(code, made)
        except Exception:  # noqa: BLE001, S112
            continue
        finally:
            _rt.set_thread_disabled(False)
        for block in graph.reachable():
            for op in block.ops:
                if isinstance(op, Generic) and op.instr.opinfo.name == opname:
                    said = made.profile.operand_types(op.instr.offset)
                    kinds = tuple(getattr(t, '__name__', '?') for t in said) if said is not None else 'no profile'
                    key = f'oparg {op.instr.oparg:<4} {kinds}'
                    seen[key] += 1
                    where.setdefault(key, f'{code.co_qualname}:{op.instr.offset}')
    print(f'{name}: generic {opname} sites, by oparg and the profile\'s operand types')
    for key, n in seen.most_common(30):
        print(f'  {n:5d}  {key:60}  e.g. {where[key]}')


if __name__ == '__main__':
    main()
