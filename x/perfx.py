"""perfx.py WORKLOAD [ENGINE ...] [--seconds N] [--json PATH]      ENGINE: ceval | rote | hir (default: all three)

Hardware counters for a settled `bench real` workload, per unit of work, the engines side by side (docs/70 section 3).

One process per engine, one after another. Each settles the workload, then runs `perf stat` on itself once per group
of events - four at a time, so nothing is multiplexed - for N seconds (default 8) of the workload each. Needs `perf`
and permission to count the process (kernel.perf_event_paranoid at most 1 for the kernel's share; a container's
seccomp profile usually refuses altogether). The event names beyond perf's generic ones are AMD Zen's; one that this
perf does not know, or may not count, is left out and listed.
"""
import json
import os
import subprocess
import sys
import tempfile
import time


sys.path.insert(0, os.getcwd())

WORKERS = 4
THRESHOLD = 20
ENGINES = ('ceval', 'rote', 'hir')

# (group, [(row label, [event names, the first this perf accepts is used])])
GROUPS = [
    ('user and kernel', [
        ('cycles, user', ['cycles:u']),
        ('cycles, kernel', ['cycles:k']),
        ('instructions, user', ['instructions:u']),
        ('instructions, kernel', ['instructions:k']),
    ]),
    ('stalls', [
        ('cycles', ['cycles']),
        ('instructions', ['instructions']),
        ('cycles the front end delivered nothing', ['stalled-cycles-frontend']),
        ('cycles the back end took nothing', ['stalled-cycles-backend']),
    ]),
    ('branches', [
        ('branches retired', ['branches']),
        ('... mispredicted', ['branch-misses']),
        ('taken branches retired', ['ex_ret_brn_tkn']),
        ('... mispredicted', ['ex_ret_brn_tkn_misp']),
    ]),
    ('branch kinds', [
        ('conditional branches retired', ['ex_ret_cond']),
        ('returns retired', ['ex_ret_near_ret']),
        ('... mispredicted', ['ex_ret_near_ret_mispred']),
        ('indirect branches mispredicted', ['ex_ret_brn_ind_misp']),
    ]),
    ('predictor', [
        ('first-level target buffer overrides', ['bp_l1_btb_correct']),
        ('second-level target buffer overrides', ['bp_l2_btb_correct']),
        ('redirects at decode (no target buffer entry)', ['bp_de_redirect']),
        ('indirect predictions', ['bp_dyn_ind_pred']),
    ]),
    ('instruction cache', [
        ('32-byte fetches', ['ic_fw32']),
        ('... that miss', ['ic_fw32_miss', 'L1-icache-load-misses']),
        ('lines filled from the second-level cache', ['ic_cache_fill_l2']),
        ('lines filled from beyond it', ['ic_cache_fill_sys']),
    ]),
    ('second-level cache, code', [
        ('code reads', ['l2_request_g1.cacheable_ic_read']),
        ('... that miss', ['l2_cache_req_stat.ic_fill_miss']),
        ('... that hit, shared', ['l2_cache_req_stat.ic_fill_hit_s']),
        ('... that hit, exclusive', ['l2_cache_req_stat.ic_fill_hit_x']),
    ]),
    ('instruction TLB, op cache', [
        ('first-level iTLB misses, second hits', ['bp_l1_tlb_miss_l2_tlb_hit', 'bp_l1_tlb_miss_l2_hit']),
        ('page walks for code', ['bp_l1_tlb_miss_l2_tlb_miss', 'iTLB-load-misses']),
        ('uops from the op cache', ['de_dis_uops_from_decoder.opcache_dispatched']),
        ('uops from the decoder', ['de_dis_uops_from_decoder.decoder_dispatched']),
    ]),
    ('data', [
        ('first-level data cache misses', ['L1-dcache-load-misses']),
        ('second-level data misses', ['l2_cache_req_stat.ls_rd_blk_c']),
        ('page walks for data', ['dTLB-load-misses']),
        ('loads blocked behind a store', ['ls_bad_status2.stli_other']),
    ]),
]


def _perf_knows(event):
    try:
        r = subprocess.run(
            ['perf', 'stat', '-e', event, '--', 'true'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60,
        )
    except FileNotFoundError:
        sys.exit('perfx: no `perf` on PATH')
    return r.returncode == 0


def resolve():
    """GROUPS with each row's first countable event; the rows that have none."""
    out, missing = [], []
    for group, rows in GROUPS:
        got = []
        for label, names in rows:
            for name in names:
                if _perf_knows(name):
                    got.append((label, name))
                    break
            else:
                missing.append(names[0])
        if got:
            out.append((group, got))
    return out, missing


def _install(engine):
    from paal import install
    if engine == 'rote':
        install(threshold=THRESHOLD, engine='rote', compile_workers=WORKERS)
    elif engine == 'hir':
        install(threshold=THRESHOLD, engine='hir', compile_workers=WORKERS)
    elif engine == 'hookless':
        install(threshold=THRESHOLD, engine='hir', hookless=True, compile_workers=WORKERS)
    elif engine != 'ceval':
        sys.exit(f'perfx: no engine {engine!r}')


def _settle(fn, a):
    from paal.runtime import _RUNTIME
    from paal.testing import wait_jit_idle
    quiet = 0
    t0 = time.monotonic()
    while quiet < 4 and time.monotonic() - t0 < 900:
        c0 = _RUNTIME.compiles
        w0 = time.monotonic()
        while time.monotonic() - w0 < 2.0:
            fn(a)
        wait_jit_idle()
        quiet = quiet + 1 if _RUNTIME.compiles == c0 else 0
    return round(time.monotonic() - t0, 1), _RUNTIME.compiles


def _parse(path, events):
    """perf stat -x, : value,unit,event,time counted,percent of the time counted,..."""
    rows = []
    with open(path) as f:
        for line in f:
            fields = line.rstrip('\n').split(',')
            if line.startswith('#') or len(fields) < 3 or not fields[2]:
                continue
            try:
                value = float(fields[0])
            except ValueError:
                value = None     # <not counted>, <not supported>
            try:
                share = float(fields[4])
            except (IndexError, ValueError):
                share = None
            rows.append((fields[2], value, share))
    by_name = {name: (value, share) for name, value, share in rows}
    if not all(e in by_name for e in events) and len(rows) == len(events):
        by_name = {e: (value, share) for e, (_, value, share) in zip(events, rows)}    # renamed: by position
    return by_name


def count(fn, a, events, seconds):
    """`perf stat` on this process for `seconds` of the workload: {event: count per unit of work}."""
    fd, path = tempfile.mkstemp(prefix='perfx', suffix='.csv')
    os.close(fd)
    try:
        cmd = ['perf', 'stat', '-x', ',', '-o', path, '-e', ','.join(events), '-p', str(os.getpid()),
               '--', 'sleep', str(seconds)]
        n = 0
        t0 = time.perf_counter()
        perf = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        while perf.poll() is None:
            fn(a)
            n += a
        t1 = time.perf_counter()
        err = perf.stderr.read().decode(errors='replace')
        if perf.returncode != 0:
            return {'error': err.strip()[-400:] or f'perf exited {perf.returncode}'}
        # The loop ran from before perf attached until after it had gone: what was counted is `seconds` of it.
        units = n * seconds / (t1 - t0)
        got = _parse(path, events)
    finally:
        os.unlink(path)
    out = {'units': units, 'us_per_unit': (t1 - t0) / n * 1e6}
    for e in events:
        value, share = got.get(e, (None, None))
        out[e] = None if value is None else value / units
        if value is not None and share is not None and share < 99.0:
            out.setdefault('multiplexed', {})[e] = share
    return out


def run_one(name, engine, seconds, out_path):
    from paal.tools.bench import bench
    from paal.tools.bench.bench_real import REAL_WORKLOADS
    groups, missing = resolve()
    src, arg = REAL_WORKLOADS[name]
    fn, a = bench._make(src, arg)
    for _ in range(200):
        fn(a)
    res = {'name': name, 'engine': engine, 'seconds': seconds, 'missing': missing, 'groups': []}
    if engine != 'ceval':
        _install(engine)
        res['settle_s'], res['compiles'] = _settle(fn, a)
    best = None
    for _ in range(45):
        t = time.perf_counter()
        fn(a)
        d = time.perf_counter() - t
        best = d if best is None or d < best else best
    res['us'] = best / a * 1e6
    print(f"perfx: {name} {engine}: settled, {res['us']:.1f} us a unit; counting {len(groups)} groups", flush=True)
    for group, rows in groups:
        events = [e for _, e in rows] + ['task-clock']
        counted = count(fn, a, events, seconds)
        if 'error' in counted:
            print(f'perfx: {group}: {counted["error"]}', flush=True)
        res['groups'].append({'group': group, 'rows': rows, 'counted': counted})
    with open(out_path, 'w') as f:
        json.dump(res, f)
    sys.stdout.flush()
    os._exit(0)


def _fmt(v):
    if v is None:
        return '-'
    if abs(v) >= 100:
        return f'{v:,.0f}'
    return f'{v:,.1f}'


def table(name, results):
    engines = list(results)
    width = 46
    print()
    print(f'{name}, per unit of work'.ljust(width) + ''.join(e.rjust(14) for e in engines))
    print('time by the clock, best (us)'.ljust(width) + ''.join(_fmt(results[e]['us']).rjust(14) for e in engines))
    first = results[engines[0]]
    for gi, g in enumerate(first['groups']):
        print(f'-- {g["group"]}')
        cells = {e: results[e]['groups'][gi]['counted'] for e in engines if gi < len(results[e]['groups'])}
        print('   time while counting (us)'.ljust(width) + ''.join(_fmt(cells.get(e, {}).get('us_per_unit')).rjust(14) for e in engines))
        for label, event in g['rows']:
            print(f'   {label}'.ljust(width) + ''.join(_fmt(cells.get(e, {}).get(event)).rjust(14) for e in engines))
        # the process's CPU time in the window against the window: 1.00 is one busy thread and nothing else
        busy = []
        for e in engines:
            c = cells.get(e, {})
            if c.get('task-clock') is not None and c.get('us_per_unit'):
                busy.append(f"{c['task-clock'] * 1e3 / c['us_per_unit']:.2f}".rjust(14))
            else:
                busy.append('-'.rjust(14))
        print('   threads busy'.ljust(width) + ''.join(busy))
        for e in engines:
            for event, share in (cells.get(e, {}).get('multiplexed') or {}).items():
                print(f'   ({e}: {event} counted {share:.0f}% of the time, scaled)')
    for e in engines:
        if results[e]['missing']:
            print(f'not counted ({e}): ' + ', '.join(results[e]['missing']))
    print()
    print('events counted:')
    for g in first['groups']:
        print(f'   {g["group"]}: ' + ', '.join(event for _, event in g['rows']))


def main(argv):
    seconds = 8
    dump = None
    if '--seconds' in argv:
        i = argv.index('--seconds')
        seconds = int(argv[i + 1])
        del argv[i:i + 2]
    if '--json' in argv:
        i = argv.index('--json')
        dump = argv[i + 1]
        del argv[i:i + 2]
    if argv and argv[0] == '--one':
        run_one(argv[1], argv[2], seconds, argv[3])
        return
    if not argv:
        sys.exit(__doc__)
    name, engines = argv[0], argv[1:] or list(ENGINES)
    results = {}
    with tempfile.TemporaryDirectory(prefix='perfx') as d:
        for engine in engines:
            out = os.path.join(d, engine + '.json')
            r = subprocess.run([sys.executable, os.path.abspath(__file__), '--one', name, engine, out,
                                '--seconds', str(seconds)])
            if r.returncode != 0 or not os.path.exists(out):
                print(f'perfx: {engine} failed (exit {r.returncode})', flush=True)
                continue
            with open(out) as f:
                results[engine] = json.load(f)
    if results:
        table(name, results)
        if dump:
            with open(dump, 'w') as f:
                json.dump(results, f)


if __name__ == '__main__':
    main(sys.argv[1:])
