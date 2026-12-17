"""
What it changes to tell an inlined `paal/llpy` helper the types the graph knows (docs/102) - with the switch that
turns the telling off, `paal.hir.lowering.builtins.SITE_TYPES`, at the commit that has it.

    taskset -c 3-5,27 ./python x/sitetypes.py time [--repeat 3] [--pads 4]   # small loops, timed told and not
    taskset -c 3-5,27 ./python x/sitetypes.py steps                           # ... and their instructions, exactly
    taskset -c 3-5,27 ./python x/sitetypes.py sites [program ...]             # the real programs' inlined helpers

The loops are over the instructions whose helpers are told something: a dict's and a frozendict's `d[k]` and
`k in d` with str and int keys, `ord(c)` of a str known to be one. (`d.get(k)` is inlined by the same code as
`d[k]`; in a loop this small the graph's own passes take it out - hoisted where the key is a constant, forwarded from
a `d[k]` beside it - so it is not timed.) Keys are picked so that each is found at its first probe: what runs is
the inlined code, not the call it falls back on. `was`: compiled by the hir engine with the switch off; `now`: on.

`time`: a process a setting, the two taking turns, `--repeat` of each. In each, every loop is compiled `--pads`
times over, with 0, 1, 2 ... tests of nothing before it - the same code some bytes further along, a layout of its
own: one layout says how that layout runs, and the two settings never have the same one (the helper told is
shorter). A loop is timed by a thread kept to one CPU, after 0.3 s of running it (the clock of a CPU that has
been idle is its lowest: 2.2 GHz for 3.8 here), as the least of 40 calls. Printed: for each layout the median of
the processes, `was` and `now`, and the geometric mean of their ratios over the layouts.

`steps`: one call of each loop single-stepped (paal.tools.footprint) - the instructions it runs, in all and in
generated code, and the 64-byte lines of generated code it runs from. Exact; a machine's load does not move it.
(The JIT session stays up while it is stepped, as it is while the loops are timed.)

`sites`: one process a program of the `real` suite (the four unless named), run until it is compiled, counting
every helper the lowering inlined and whether it was told a type.

All keep to the CPUs they are started on (`taskset`), compile threads and all.
"""
import collections
import json
import math
import os
import statistics
import subprocess
import sys
import time


_SRC = '''
def item(d, keys, n):
    t = 0
    for _ in range(n):
        for k in keys:
            t += d[k]
    return t

def has(d, keys, n):
    t = 0
    for _ in range(n):
        for k in keys:
            if k in d:
                t += 1
    return t

def ords(s, n):
    t = 0
    for _ in range(n):
        for i in range(len(s)):
            c = s[i]
            t += ord(c)
    return t
'''

_N = 20_000
_STEPPED_N = 250


def _first_probe_keys(count: int = 8) -> list[str]:
    """Strings whose hashes fall in `count` different slots of a table of 16: each found at its first probe."""

    keys: list[str] = []
    slots: set[int] = set()
    k = 0
    while len(keys) < count:
        s = f'key{k}'
        k += 1
        if (hash(s) & 15) not in slots:
            slots.add(hash(s) & 15)
            keys.append(s)
    return keys


def _workloads() -> dict:
    skeys = _first_probe_keys()
    ikeys = list(range(8))
    out: dict = {}
    for cls in (frozendict, dict):
        for kind, keys in (('str', skeys), ('int', ikeys)):
            d = cls({k: n for n, k in enumerate(keys)})
            for op in ('item', 'has'):
                out[f'{cls.__name__} {op} {kind}'] = (op, (d, list(keys), _N))
    out['ord of a str item'] = ('ords', ('the quick brown fox', _N // 2))
    return out


def _compiled(name: str, op: str, args: tuple, pad: int = 0):
    """The workload's function, of code of its own, run until the optimizing tier's code for it is attached."""

    from paal import get_compiled_metadata
    from paal.testing import wait_jit_idle

    # (`pad` tests that never hold, before the loop: the same loop, `pad` compares further along)
    tests = ''.join(f'    if n == -{k + 1}:\n        return -1\n' for k in range(pad))
    ns: dict = {}
    exec(compile(_SRC.replace('    t = 0\n', tests + '    t = 0\n'), f'<{name} {pad}>', 'exec'), ns)
    fn = ns[op]
    small = (*args[:-1], 40)
    want = fn(*small)
    for _ in range(60):
        assert fn(*small) == want
        wait_jit_idle(timeout=120.0)
    md = get_compiled_metadata(fn)
    assert md is not None and md.get('tier') == 'optimizing', (name, md and md.get('tier'))
    return fn


def one_time(setting: str, pads: int) -> None:
    import paal
    from paal import get_compiled_metadata
    from paal.hir.lowering import builtins as lowering_builtins
    from paal.testing import wait_jit_idle

    lowering_builtins.SITE_TYPES = setting == 'now'
    paal.install(threshold=20, compile_workers=4, engine='hir')
    cpus = sorted(os.sched_getaffinity(0))
    out: dict = {}
    for name, (op, args) in _workloads().items():
        for pad in range(pads):
            fn = _compiled(name, op, args, pad)
            fn(*args)
            wait_jit_idle(timeout=120.0)
            os.sched_setaffinity(0, {cpus[len(cpus) // 2]})  # (this thread only: the compile threads keep theirs)
            try:
                end = time.perf_counter() + 0.3
                while time.perf_counter() < end:
                    fn(*args)
                best = None
                for _ in range(40):
                    t0 = time.perf_counter_ns()
                    fn(*args)
                    dt = time.perf_counter_ns() - t0
                    best = dt if best is None or dt < best else best
            finally:
                os.sched_setaffinity(0, set(cpus))
            md = get_compiled_metadata(fn)
            assert md.get('tier') == 'optimizing'
            out[f'{name}|{pad}'] = {'ns': best, 'bytes': md['code_bytes']}
    print('JSON ' + json.dumps(out), flush=True)


def one_steps(setting: str) -> None:
    from paal.tools import footprint

    out: dict = {}
    for name, (op, args) in _workloads().items():
        few = (*args[:-1], _STEPPED_N)

        def prepare(name=name, op=op, args=args, few=few):
            import paal
            from paal.hir.lowering import builtins as lowering_builtins
            from paal.testing import wait_jit_idle

            lowering_builtins.SITE_TYPES = setting == 'now'
            paal.install(threshold=20, compile_workers=4, engine='hir')
            fn = _compiled(name, op, args)
            for _ in range(5):
                fn(*few)
            wait_jit_idle(timeout=120.0)
            # (the session is left running, its compile threads idle: shut down, the runtime no longer says "one
            # thread", and a dict that is not this thread's alone is looked up by a call - not what is timed)
            return lambda: fn(*few)

        fp = footprint.measure(prepare)
        gen = fp.region('generated code')
        out[name] = {
            'instructions': fp.instructions,
            'generated': gen.instructions,
            'lines': gen.lines,
            'ops': _STEPPED_N * len(args[0] if op == 'ords' else args[1]),
        }
    print('JSON ' + json.dumps(out), flush=True)


def one_sites(program: str) -> None:
    import paal
    from paal.hir.lowering import builtins as lowering_builtins
    from paal.testing import wait_jit_idle
    from paal.tools.bench import bench

    told: collections.Counter = collections.Counter()
    untold: collections.Counter = collections.Counter()
    emit = lowering_builtins.emit_inline

    def counting(fn, *args, **kwargs):
        exact = kwargs.get('exact')
        if exact:
            told[f'{fn.__name__} {" ".join(f"{k}={v.__name__}" for k, v in sorted(exact.items()))}'] += 1
        else:
            untold[fn.__name__] += 1
        return emit(fn, *args, **kwargs)

    lowering_builtins.emit_inline = counting
    src, arg = bench.SUITES['real'][program]
    fn, a = bench._make(src, arg)
    paal.install(threshold=20, compile_workers=4, engine='hir')
    for _ in range(30):
        for _ in range(5):
            fn(a)
        wait_jit_idle(timeout=120.0)
    from paal.engines import get_engine

    by_tier = dict(getattr(get_engine('hir'), 'by_tier', {}))
    tiers = {str(k): v for k, v in by_tier.items()}
    print('JSON ' + json.dumps({'told': told, 'untold': untold, 'by_tier': tiers}), flush=True)


def _child(*args: str) -> dict:
    proc = subprocess.run([sys.executable, __file__, *args], stdout=subprocess.PIPE, check=True, text=True)
    return json.loads([line for line in proc.stdout.splitlines() if line.startswith('JSON ')][-1][5:])


def _flag(args: list[str], name: str, default: int) -> int:
    return int(args[args.index(name) + 1]) if name in args else default


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ['--one-time']:
        one_time(args[1], int(args[2]))
        return
    if args[:1] == ['--one-steps']:
        one_steps(args[1])
        return
    if args[:1] == ['--one-sites']:
        one_sites(args[1])
        return

    from paal.hir.lowering import builtins as lowering_builtins
    from paal.tools.interpreter import interpreter_build

    if args[:1] in (['time'], ['steps']) and not hasattr(lowering_builtins, 'SITE_TYPES'):
        raise SystemExit('`time` and `steps` set the switch `paal.hir.lowering.builtins.SITE_TYPES`: run them at the '
                         'commit that has it (docs/102 names it)')
    print(interpreter_build())
    if args[:1] == ['time']:
        repeat, pads = _flag(args, '--repeat', 3), _flag(args, '--pads', 4)
        runs: dict = {'was': [], 'now': []}
        for _ in range(repeat):
            for setting in ('was', 'now'):
                runs[setting].append(_child('--one-time', setting, str(pads)))
        print(f'ms a call: the median of {repeat} processes, for each of {pads} layouts, was/now; the geometric '
              f'mean over the layouts of now/was; bytes of the compiled function (the first layout\'s)')
        for name in dict.fromkeys(k.partition('|')[0] for k in runs['was'][0]):
            ratios, cells = [], []
            for pad in range(pads):
                med = {s: statistics.median(r[f'{name}|{pad}']['ns'] / 1e6 for r in runs[s]) for s in runs}
                ratios.append(med['now'] / med['was'])
                cells.append(f'{med["was"]:.3f}/{med["now"]:.3f}')
            geo = math.exp(sum(map(math.log, ratios)) / len(ratios))
            size = {s: runs[s][0][f'{name}|0']['bytes'] for s in runs}
            print(f'  {name:22} now/was {geo:5.3f}  (by layout: {" ".join(f"{r:.3f}" for r in ratios)})   '
                  f'ms {"  ".join(cells)}   bytes {size["was"]} -> {size["now"]}', flush=True)
        return

    if args[:1] == ['steps']:
        was, now = _child('--one-steps', 'was'), _child('--one-steps', 'now')
        print('one call single-stepped: instructions in all and in generated code, generated instructions a lookup '
              '(or an ord); 64-byte lines of generated code executed from')
        for name in was:
            w, n = was[name], now[name]
            print(f'  {name:22} all {w["instructions"]:8d} -> {n["instructions"]:8d}   generated '
                  f'{w["generated"]:8d} -> {n["generated"]:8d}   '
                  f'an operation {w["generated"] / w["ops"]:6.2f} -> {n["generated"] / n["ops"]:6.2f}   '
                  f'lines {w["lines"]:3d} -> {n["lines"]:3d}', flush=True)
        return

    if args[:1] == ['sites']:
        for program in args[1:] or ['http_ping', 'marshal', 'json_stream', 'sql_render']:
            r = _child('--one-sites', program)
            n_told, n_untold = sum(r['told'].values()), sum(r['untold'].values())
            print(f'== {program}: {n_told + n_untold} helpers inlined, {n_told} told a type   '
                  f'(compiles by tier: {r["by_tier"]})')
            for k, v in sorted(r['told'].items(), key=lambda kv: -kv[1]):
                print(f'     told    {v:5d}  {k}')
            for k, v in sorted(r['untold'].items(), key=lambda kv: -kv[1]):
                print(f'     not     {v:5d}  {k}', flush=True)
        return

    raise SystemExit(__doc__)


if __name__ == '__main__':
    main()
