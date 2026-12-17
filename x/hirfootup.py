"""hirfootup.py [PROGRAM ...] : one request single-stepped with the JIT session up, and after `shutdown_runtime()`.

The tools that step a request (x/hirvary.py --foot, x/hirdiff.py, x/hirlines.py, x/hirowners.py) and the one that
counts its cycles (x/hirperf.py) stop the compile threads first. Shutting the runtime down also clears what tells
generated code that the process has one thread of its own (`paal_st_head`, `paal/_rt/rt.cc`): from then on every
test of it fails - in the dict, set and list fast paths of `paal/llpy`, in hir's loops - and the code takes its
longer ways (ownership by reference counts; for a dict others hold references to, the call). So what those tools
step is the request of a program with other threads: more instructions, most of them in generated code, than the
one a single-threaded program runs (docs/102, section 5).

    taskset -c 3-5,27 ./python x/hirfootup.py                  # http_ping marshal sql_render
    taskset -c 3-5,27 ./python x/hirfootup.py json_stream      # (ten million instructions: minutes)

Each line: a process of its own that warms the program up under the hir engine as x/hirvary.py --foot does, then
steps one request (paal.tools.footprint) - its instructions, those in generated code, the 64-byte lines it ran from,
and the C functions that ran the most.
"""
import json
import subprocess
import sys


def one(program: str, shut: bool) -> None:
    from paal.tools.bench import bench
    from paal.tools import footprint

    def prepare():
        import gc

        import paal
        from paal.runtime import shutdown_runtime
        from paal.testing import wait_jit_idle

        src, arg = bench.SUITES['real'][program]
        fn, a = bench._make(src, arg)
        paal.install(threshold=20, compile_workers=4, engine='hir')
        for _ in range(30):
            for _ in range(5):
                fn(a)
            wait_jit_idle(timeout=120.0)
        for _ in range(20):
            fn(1)
        wait_jit_idle(timeout=120.0)
        if shut:
            shutdown_runtime()
        gc.collect()
        for _ in range(3):
            fn(1)
        return lambda: fn(1)

    fp = footprint.measure(prepare)
    gen = fp.region('generated code')
    top = [(c.name, c.instructions) for c in fp.c_functions[:4]]
    print('JSON ' + json.dumps(dict(all=fp.instructions, gen=gen.instructions, lines=fp.lines, top=top)), flush=True)


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ['--one']:
        one(args[1], args[2] == 'shut')
        return
    for program in args or ['http_ping', 'marshal', 'sql_render']:
        for state in ('shut', 'up'):
            proc = subprocess.run(
                [sys.executable, __file__, '--one', program, state], stdout=subprocess.PIPE, check=True, text=True)
            r = json.loads([line for line in proc.stdout.splitlines() if line.startswith('JSON ')][-1][5:])
            print(f'{program:12} runtime {state:4}: {r["all"]:9d} instructions, {r["gen"]:9d} in generated code, '
                  f'{r["lines"]:6d} lines; in C, most: {", ".join(f"{n} {i}" for n, i in r["top"])}', flush=True)


if __name__ == '__main__':
    main()
