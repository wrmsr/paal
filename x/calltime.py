"""calltime.py [VARIANT ...] [--modes hir,direct] : what calls cost in TIME, settled, by how the frame is reached.

x/callcost.py counts instructions; docs/80 found that instructions and time part ways on direct entries. Each
variant here is a loop whose body is calls of tiny functions, timed - the least of many rounds, nanoseconds a
call - under each mode in a process of its own:

    one      one known function, called 64 times an iteration from 64 sites
    shapes   64 known functions - one to four parameters, none to eight more locals - one site each
    found    the same 64 functions called through one site (what is called is not known there: found at the call)
    methods  a storing method of 8 classes in turn through one site

`--modes`: any of ceval, builtin, hir, direct (hir with direct entries); hir and direct unless said.
"""
import subprocess
import sys
import time


def _source() -> str:
    lines = ['SINK = [None]', '']
    for i in range(64):
        nparams = 1 + i % 4
        nmore = (i * 5) % 9
        params = ', '.join(f'a{k}' for k in range(nparams))
        lines.append(f'def f{i}({params}):')
        for k in range(nmore):
            lines.append(f'    v{k} = a0')
        lines.append('    SINK[0] = a0')
        lines.append('    return a0')
        lines.append('')
    lines += ['def g(a0):', '    SINK[0] = a0', '    return a0', '']
    lines += ['def one(n, x):', '    for _ in range(n):']
    lines += ['        g(x)'] * 64
    lines += ['', 'def shapes(n, x):', '    for _ in range(n):']
    for i in range(64):
        args = ', '.join(['x'] * (1 + i % 4))
        lines.append(f'        f{i}({args})')
    lines += ['', 'FS1 = [f for i, f in enumerate([' + ', '.join(f'f{i}' for i in range(64)) + ']) if i % 4 == 0]', '']
    lines += ['def found(n, x):', '    fs = FS1', '    for _ in range(n):', '        for f in fs:',
              '            f(x)', '            f(x)', '            f(x)', '            f(x)', '']
    for c in range(8):
        lines += [f'class C{c}:', '    def __init__(self):', '        self.v = None', '',
                  '    def store(self, x):', '        self.v = x', '        return x', '']
    lines += ['OBJS = [' + ', '.join(f'C{c}()' for c in range(8)) + '] * 8', '']
    lines += ['def methods(n, x):', '    objs = OBJS', '    for _ in range(n):', '        for o in objs:',
              '            o.store(x)', '']
    return '\n'.join(lines)


VARIANTS = ('one', 'shapes', 'found', 'methods')
INSTALLS = {
    'builtin': dict(specialize=True),
    'hir': dict(engine='hir'),
    'direct': dict(engine='hir', direct_entries=True),
}


def one(variant: str, mode: str) -> None:
    ns: dict = {'__name__': 'calltime'}
    exec(compile(_source(), '<calltime>', 'exec'), ns)  # noqa: S102
    work = ns[variant]
    x = object()
    if mode != 'ceval':
        import paal
        from paal.runtime import _RUNTIME
        from paal.testing import wait_jit_idle

        paal.install(threshold=2, compile_workers=2, **INSTALLS[mode])
        quiet = 0
        began = time.monotonic()
        while quiet < 4 and time.monotonic() - began < 180:
            before = _RUNTIME.compiles
            until = time.monotonic() + 0.5
            while time.monotonic() < until:
                work(20, x)
            wait_jit_idle(timeout=60.0)
            quiet = quiet + 1 if _RUNTIME.compiles == before else 0
    n = 300
    best = None
    for _ in range(60):
        t0 = time.perf_counter_ns()
        work(n, x)
        t = time.perf_counter_ns() - t0
        best = t if best is None or t < best else best
    print(f'{best / (n * 64):.2f}')


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ['--one']:
        one(args[1], args[2])
        return
    modes = ['hir', 'direct']
    if '--modes' in args:
        at = args.index('--modes')
        modes = args[at + 1].split(',')
        del args[at:at + 2]
    variants = args or list(VARIANTS)
    print(f'{"ns a call":10}' + ''.join(f'{m:>10}' for m in modes))
    for v in variants:
        row = []
        for m in modes:
            out = subprocess.run([sys.executable, __file__, '--one', v, m], check=True, capture_output=True, text=True)
            row.append(float(out.stdout.strip().splitlines()[-1]))
        print(f'{v:10}' + ''.join(f'{t:10.2f}' for t in row), flush=True)


if __name__ == '__main__':
    main()
