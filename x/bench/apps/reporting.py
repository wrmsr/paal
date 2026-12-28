"""Summary statistics and tabular reporting for `warmup` JSONL and `paired` NDJSON output files."""
import json
import os
import statistics
import typing as ta


##


def read_jsonl(path: str) -> list[dict[str, ta.Any]]:
    with open(path, encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]


def quartiles(values: ta.Sequence[float]) -> list[float]:
    if len(values) < 2:
        val = round(values[0], 4) if values else 0.0
        return [val, val, val]
    q = statistics.quantiles(values, n=4, method='inclusive')
    return [round(statistics.median(values), 4), round(q[0], 4), round(q[2], 4)]


def summarize_paired_rows(rows: ta.Sequence[dict[str, ta.Any]]) -> dict[str, ta.Any]:
    """Compute paired speedup quartiles, stability counts, and profile category shares."""

    trials = [r for r in rows if r.get('kind') == 'trial']
    py_trials = [r for r in trials if r.get('mode') == 'py']
    jit_trials = [r for r in trials if r.get('mode') == 'jit']
    if len(py_trials) != len(jit_trials) or len(py_trials) < 1:
        raise ValueError(f'expected matching non-empty py/jit trial rows, got {len(py_trials)} vs {len(jit_trials)}')

    ready_jit = next((r for r in rows if r.get('kind') == 'ready' and r.get('mode') == 'jit'), None)
    initial_compiles = int(ready_jit['compiles']) if ready_jit is not None else 0
    last_compiles = initial_compiles
    previous_idle = True
    clean_pairs: list[tuple[dict[str, ta.Any], dict[str, ta.Any]]] = []
    for a, b in zip(py_trials, jit_trials):
        if previous_idle and bool(b.get('idle')) and last_compiles == int(b.get('compiles', 0)):
            clean_pairs.append((a, b))
        previous_idle = bool(b.get('idle'))
        last_compiles = int(b.get('compiles', 0))

    def sec(row: dict[str, ta.Any], metric: str = 'dt') -> float:
        return float(row[metric]) / float(row['n'])

    wall_ratios = [sec(a, 'dt') / sec(b, 'dt') for a, b in zip(py_trials, jit_trials)]
    cpu_ratios = [sec(a, 'dc') / sec(b, 'dc') for a, b in zip(py_trials, jit_trials)]
    n_comp = len(py_trials[0]['per'])
    comp_quartiles = [
        quartiles([float(a['per'][i]) / float(b['per'][i]) for a, b in zip(py_trials, jit_trials)])
        for i in range(n_comp)
    ]

    profiles: dict[str, ta.Any] = {}
    for row in rows:
        if row.get('kind') == 'profile' and row.get('samples'):
            cats: ta.Mapping[str, int] = row['categories']
            total = float(row['samples'])

            def pct(*keys: str) -> float:
                return round(sum(cats.get(k, 0) for k in keys) / total * 100.0, 2)

            jit_cats = [k for k in cats if k.startswith('JIT:')]
            profiles[str(row['mode'])] = {
                'n': int(row['samples']),
                'interpreter': pct('py:opcode', 'py:ceval'),
                'alloc_rc': pct('py:alloc_gc', 'py:refcnt'),
                'jit': pct(*jit_cats),
                'jit_fl': pct('JIT:FL', 'JIT:UB'),
                'llpy': pct('llpy'),
                'entries': pct('entries'),
                'vm': pct('rt:deopt_vm'),
                'dict_attr': pct('py:dict', 'py:attr_type'),
                'cext': pct('cext'),
                'extra_compiles': int(row.get('extra_compiles', 0)),
            }

    stats = {str(r['mode']): r.get('counts') for r in rows if r.get('kind') == 'stats'}
    return {
        'n': len(jit_trials),
        'stable': len(clean_pairs),
        'extra_attempts': last_compiles - initial_compiles,
        'stable_wall': quartiles([sec(a) / sec(b) for a, b in clean_pairs]) if len(clean_pairs) > 1 else None,
        'wall': quartiles(wall_ratios),
        'cpu': quartiles(cpu_ratios),
        'components': comp_quartiles,
        'py_ms': round(1000.0 * statistics.median(sec(a) for a in py_trials), 3),
        'jit_ms': round(1000.0 * statistics.median(sec(b) for b in jit_trials), 3),
        'wins': sum(1 for x in wall_ratios if x > 1.0),
        'ready_s': round(float(ready_jit['ready_s']), 2) if ready_jit is not None and 'ready_s' in ready_jit else None,
        'stats': stats,
        'profiles': profiles,
    }


def summarize_warmup_rows(rows: ta.Sequence[dict[str, ta.Any]], *, idle_streak: int = 12) -> dict[str, ta.Any]:
    """Compute warmup trajectory, settle point, first-30s work ratio, and cache summary."""

    install = next(r for r in rows if r.get('kind') == 'install')
    base_all = [r for r in rows if r.get('kind') == 'base']
    base = base_all[1:] if len(base_all) > 1 else base_all
    test = [r for r in rows if r.get('kind') == 'test']
    end_row = rows[-1]
    if end_row.get('kind') != 'end':
        raise ValueError('warmup JSONL is incomplete (missing final kind="end" row)')
    if not base or not test:
        raise ValueError('warmup JSONL is missing base or test rows')

    settled = int(test[-1].get('streak', 0)) >= idle_streak and len(test) > idle_streak
    head = test[:-idle_streak] if settled else test
    steady = test[-idle_streak:] if settled else []

    def per(items: ta.Sequence[dict[str, ta.Any]], key: str) -> float:
        return statistics.median(float(x[key]) / float(x['cycles']) for x in items)

    base_dt_per_cycle = per(base, 'dt')
    base_dc_per_cycle = per(base, 'dc')

    def roll(items: ta.Sequence[dict[str, ta.Any]]) -> dict[str, ta.Any] | None:
        if not items:
            return None
        cycles = sum(int(x['cycles']) for x in items)
        last = items[-1]
        t_val = float(last['t'])
        cpu_val = float(last['cpu'])
        return {
            't': round(t_val, 2),
            'cpu': round(cpu_val, 2),
            'fg': round(float(last['fg']), 2),
            'cycles': cycles,
            'work_wall': round(cycles * base_dt_per_cycle / t_val, 3) if t_val > 0 else 0.0,
            'work_cpu': round(cycles * base_dc_per_cycle / cpu_val, 3) if cpu_val > 0 else 0.0,
        }

    cache = end_row.get('cache')
    cache_summary = (
        {k: cache[k] for k in ('hits', 'misses', 'saved', 'load_failures') if k in cache}
        if isinstance(cache, dict) else {}
    )
    first_30_rows = [r for r in test if float(r['t']) <= 30.0]
    components = [
        round(
            statistics.median(statistics.median(x['us'][i]) for x in base) /
            statistics.median(statistics.median(x['us'][i]) for x in steady),
            3,
        )
        for i in range(len(base[0]['us']))
    ] if steady else []

    preload = install.get('preload') or {}
    return {
        'install': round(float(install['wall']), 2),
        'loaded': preload.get('loaded'),
        'settled': settled,
        'start_idle': roll(head) if settled else None,
        'first_30': roll(first_30_rows),
        'end': roll(test),
        'py_ms': round(1000.0 * base_dt_per_cycle, 3),
        'late_ms': round(1000.0 * per(steady, 'dt'), 3) if steady else None,
        'attempts': int(head[-1]['comp']),
        'max_queue': max(int(r['q']) for r in test),
        'max_rss_mib': round(max(int(r['rss']) for r in test) / 1024.0, 1),
        'cache': cache_summary,
        'extra_cpu': round(float(head[-1]['cpu']) - float(head[-1]['fg']), 2),
        'components': components,
    }


def summarize_paths(paths: ta.Sequence[str], *, idle_streak: int = 12) -> dict[str, ta.Any]:
    """Summarize all `.jsonl` (warmup) and `.ndjson` (paired) result files in `paths`."""

    files: list[str] = []
    for p in paths:
        if os.path.isdir(p):
            for entry in sorted(os.listdir(p)):
                if entry.endswith(('.jsonl', '.ndjson')):
                    files.append(os.path.join(p, entry))
        elif os.path.isfile(p):
            files.append(p)

    results: dict[str, ta.Any] = {}
    for path in files:
        stem = os.path.splitext(os.path.basename(path))[0]
        rows = read_jsonl(path)
        if not rows:
            continue
        last_kind = rows[-1].get('kind')
        if path.endswith('.jsonl') and last_kind == 'end':
            results[stem] = summarize_warmup_rows(rows, idle_streak=idle_streak)
        elif path.endswith('.ndjson') and last_kind in ('profile', 'stats', 'trial'):
            results[stem] = summarize_paired_rows(rows)
    return results


def format_summary_table(results: ta.Mapping[str, ta.Any]) -> str:
    """Render a compact human-readable table for both warmup and paired summaries."""

    lines: list[str] = []
    paired_items = [(k, v) for k, v in results.items() if 'wall' in v]
    warmup_items = [(k, v) for k, v in results.items() if 'settled' in v]

    if paired_items:
        lines.append('Paired steady-state speedups (py / jit, larger is faster):')
        lines.append(
            f'  {"run":22s} {"n":>4s} {"stab":>4s} {"wall med [q1, q3]":>24s} '
            f'{"wins":>7s} {"py ms":>8s} {"jit ms":>8s}',
        )
        for name, row in paired_items:
            med, q1, q3 = row['wall']
            lines.append(
                f'  {name:22s} {row["n"]:4d} {row["stable"]:4d} '
                f'{med:6.3f}x [{q1:5.3f}, {q3:5.3f}] '
                f'{row["wins"]:3d}/{row["n"]:<3d} {row["py_ms"]:8.2f} {row["jit_ms"]:8.2f}',
            )

    if warmup_items:
        if lines:
            lines.append('')
        lines.append('Warmup trajectories (from install to stable idle):')
        lines.append(
            f'  {"run":22s} {"idle":>5s} {"wall s":>8s} {"cpu s":>8s} '
            f'{"30s work":>9s} {"hits/lookups":>13s} {"rss MiB":>8s}',
        )
        for name, row in warmup_items:
            si = row.get('start_idle') or row.get('end') or {}
            f30 = row.get('first_30') or {}
            cache = row.get('cache') or {}
            hits = int(cache.get('hits', 0))
            total_l = hits + int(cache.get('misses', 0))
            hit_str = f'{hits}/{total_l}' if total_l else '-'
            work_30 = f'{f30["work_wall"] * 100.0:6.1f}%' if 'work_wall' in f30 else '      -'
            settled_s = 'yes' if row['settled'] else 'NO'
            lines.append(
                f'  {name:22s} {settled_s:>5s} {si.get("t", 0.0):8.2f} {si.get("cpu", 0.0):8.2f} '
                f'{work_30:>9s} {hit_str:>13s} {row["max_rss_mib"]:8.1f}',
            )

    return '\n'.join(lines)
