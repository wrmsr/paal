import collections, json, sys
names = sys.argv[1:] or ['http_ping', 'marshal', 'json_stream', 'sql_render']
for name in names:
    d = json.load(open(f'out/c_{name}.json'))
    u = d['units']
    sites = d['sites']
    tot = sum(s['n'] for s in sites)
    kinds = collections.Counter()
    for s in sites:
        for c in s['callees']:
            k = c['kind']
            if k == 'py':
                k = 'py ' + c['via']
            elif k == 'class':
                k = 'class (python __init__)' if c['cls']['py_init'] else ('class (python __new__)' if c['cls']['py_new'] else 'class (C)')
            kinds[k] += c['n']
    print(f'=== {name}: per unit of work')
    print(f'  CALL instructions executed: {tot / u:8.1f}')
    for k, n in kinds.most_common():
        print(f'      {k:28} {n / u:8.1f}  {n / tot * 100:5.1f}%')
    starts = sum(r['starts'] for r in d['starts'])
    expl = sum(min(r['explicit'], r['starts']) for r in d['starts'])
    res = sum(r['resumes'] for r in d['starts'])
    print(f'  Python frames entered (PY_START): {starts / u:8.1f}   of them named by a CALL: {expl / u:.1f}; entered otherwise: {(starts - expl) / u:.1f}')
    print(f'  generator/coroutine resumes: {res / u:8.1f}')
    imp = [((r['starts'] - min(r['explicit'], r['starts'])), r) for r in d['starts']]
    imp = [(n, r) for n, r in sorted(imp, key=lambda t: -t[0]) if n > 0]
    cat = collections.Counter()
    for n, r in imp:
        nm = r['code']['name'].rsplit('.', 1)[-1]
        if r['code']['gen']:
            c = 'generator body (first entry)'
        elif nm == '__init__':
            c = '__init__ (class call)'
        elif nm.startswith('__') and nm.endswith('__'):
            c = 'other dunder (' + nm + ')'
        else:
            c = 'property / descriptor / callback'
        cat[c] += n
    for c, n in cat.most_common(10):
        print(f'      entered otherwise: {c:36} {n / u:8.1f}')
    # polymorphism of sites with python callees
    py_sites = []
    for s in sites:
        py = [c for c in s['callees'] if c['kind'] == 'py']
        n_py = sum(c['n'] for c in py)
        if n_py:
            py_sites.append((s, py, n_py))
    tot_py = sum(n for _, _, n in py_sites)
    poly = collections.Counter()
    dom = 0
    for s, py, n_py in py_sites:
        k = len(py) + (1 if n_py < s['n'] else 0)
        poly['1' if k == 1 else '2' if k == 2 else '3-4' if k <= 4 else '5+'] += n_py
        dom += max(c['n'] for c in py)
    print(f'  CALLs of Python functions: {tot_py / u:.1f} per unit at {len(py_sites)} sites; by distinct callees at the site (weighted by calls):')
    for k in ('1', '2', '3-4', '5+'):
        print(f'      {k:4} {poly[k] / tot_py * 100:5.1f}%')
    print(f'      a one-entry cache per site (last callee) would hit at most {dom / tot_py * 100:.1f}% if the dominant callee were always the cached one')
    # callee features, weighted, for mono sites
    why = collections.Counter(); size = collections.Counter(); ops = collections.Counter()
    for s, py, n_py in py_sites:
        ops[s['op']] += n_py
        for c in py:
            cr = c['code']
            why[cr['why_not'] or 'inlinable (statically)'] += c['n']
            un = cr['units']
            size['<=16' if un <= 16 else '<=32' if un <= 32 else '<=64' if un <= 64 else '<=128' if un <= 128 else '>128'] += c['n']
    print('  call instruction:', {k: round(v / tot_py * 100, 1) for k, v in ops.most_common()})
    print('  callee size (code units incl. caches):', {k: round(size[k] / tot_py * 100, 1) for k in ('<=16', '<=32', '<=64', '<=128', '>128')})
    print('  the current inliner on the callee body:')
    for k, n in why.most_common(8):
        print(f'      {k:44} {n / tot_py * 100:5.1f}%')
    print()
