"""hirsites.py [PROGRAM ...] : what became of the sites whose bodies hir spliced in, on the real programs (docs/81).

Each program is warmed under hir until nothing compiles; then, over every function hir compiled: the sites spliced
with ways out of their own, those whose ways out were counted once and kept (`quiet`), those given up (lifted as
themselves), and the functions still counting.

    ./python x/hirsites.py                 # the four
"""
import gc
import subprocess
import sys
import types


def one(name: str) -> None:
    import paal
    from paal.runtime import _RUNTIME
    from paal.testing import wait_jit_idle
    from paal.tools.bench import bench

    src, arg = bench.SUITES['real'][name]
    fn, a = bench._make(src, arg)
    paal.install(threshold=20, compile_workers=4, engine='hir')
    quiet_rounds = 0
    for _ in range(60):
        before = _RUNTIME.compiles
        for _ in range(5):
            fn(a)
        wait_jit_idle(timeout=120.0)
        quiet_rounds = quiet_rounds + 1 if _RUNTIME.compiles == before else 0
        if quiet_rounds >= 5:
            break
    functions = spliced = quiet = given_up = counting = storms = 0
    seen: set[int] = set()
    for o in gc.get_objects():
        if isinstance(o, types.FunctionType) and id(o.__code__) not in seen:
            seen.add(id(o.__code__))
            md = paal.get_compiled_metadata(o)
            if not md or md.get('kind') != 'hir':
                continue
            functions += 1
            spliced += len(md.get('spliced_sites', ()))
            quiet += len(md.get('quiet_sites', ()))
            given_up += len(md.get('despecialized', ()))
            counting += bool(md.get('counted_sites'))
            storms += int(md.get('storms', 0))
    paal.shutdown()
    print(f'{name:12} {functions:4d} functions by hir; {spliced:4d} sites spliced with a way out, {quiet:3d} of them '
          f'counted once and kept; {given_up:3d} instructions given up to storms ({storms} storms); '
          f'{counting} functions still counting')


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == '--one':
        one(sys.argv[2])
        return
    for name in sys.argv[1:] or ('http_ping', 'marshal', 'json_stream', 'sql_render'):
        subprocess.run([sys.executable, __file__, '--one', name], check=True)


if __name__ == '__main__':
    main()
