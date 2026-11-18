import json
import os


W = ['http_ping', 'marshal', 'json_stream', 'sql_render']
E = ['ceval', 'rote', 'builtin', 'baseline']
def load(p):
    return json.load(open(p)) if os.path.exists(p) else None
print(f'{"workload":12} {"engine":9} {"us/unit":>9} {"x ceval":>8} {"settle s":>8} | {"instr/unit":>11} {"x ceval":>8} {"generated":>10} {"paal _rt":>9} {"python":>10} | {"gen lines":>9} {"all lines":>9} {"instr/us":>8}')
for w in W:
    ct = load(f'out/t_{w}_ceval.json'); cs = load(f'out/s_{w}_ceval.json')
    for e in E:
        t = load(f'out/t_{w}_{e}.json'); s = load(f'out/s_{w}_{e}.json')
        row = f'{w:12} {e:9} '
        if t:
            row += f"{t['us']:9.1f} {t['us'] / ct['us']:7.2f}x {t.get('settle_s', 0):8.1f} | "
        else:
            row += f"{'-':>9} {'-':>8} {'-':>8} | "
        if s:
            u = s['units']; reg = {n: (i, l) for n, i, l, p in s['regions']}
            g = reg.get('generated code', (0, 0)); r = reg.get('paal _rt', (0, 0)); py = reg.get('python', (0, 0))
            row += f"{s['instructions'] / u:11,.0f} {s['instructions'] / cs['instructions'] * cs['units'] / u:7.2f}x {g[0] / u:10,.0f} {r[0] / u:9,.0f} {py[0] / u:10,.0f} | {g[1]:9} {sum(l for n, i, l, p in s['regions']):9}"
            if t:
                row += f" {s['instructions'] / u / t['us']:8.0f}"
        print(row)
