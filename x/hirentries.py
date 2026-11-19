"""hirentries.py [PROGRAM ...] : what the direct entries (docs/80) cost in code memory, on the real programs.

Each program is warmed under hir with direct entries, and every function with compiled code is counted: how many
got an entry, the bytes of their code, the bytes of their entries.

    ./python x/hirentries.py                 # the four
    ./python x/hirentries.py http_ping
"""
import gc
import sys
import types


def one(name: str) -> None:
    import paal
    from paal.testing import wait_jit_idle
    from paal.tools import bench

    src, arg = bench.SUITES['real'][name]
    fn, a = bench._make(src, arg)
    paal.install(threshold=20, compile_workers=4, engine='hir', direct_entries=True)
    for _ in range(30):
        for _ in range(5):
            fn(a)
        wait_jit_idle(timeout=120.0)
    functions = with_entry = code = entries = 0
    seen: set[int] = set()
    for o in gc.get_objects():
        if isinstance(o, types.FunctionType) and id(o.__code__) not in seen:
            seen.add(id(o.__code__))
            md = paal.get_compiled_metadata(o)
            if not md or md.get('kind') != 'hir':
                continue
            functions += 1
            code += md['code_bytes']
            if md.get('direct_bytes'):
                with_entry += 1
                entries += md['direct_bytes']
    paal.shutdown()
    print(f'{name:12} {functions:5d} functions compiled by hir, {code:8d} bytes; {with_entry:5d} with a direct entry, '
          f'{entries:7d} bytes of entries ({100 * entries / code:.1f}% of the code; {entries / max(1, with_entry):.0f} '
          f'bytes an entry)')


def main() -> None:
    import subprocess

    if len(sys.argv) == 3 and sys.argv[1] == '--one':
        one(sys.argv[2])
        return
    for name in sys.argv[1:] or ('http_ping', 'marshal', 'json_stream', 'sql_render'):
        subprocess.run([sys.executable, __file__, '--one', name], check=True)


if __name__ == '__main__':
    main()
