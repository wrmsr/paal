"""
Python standard library & arbitrary user code ("final trick") cross-process cache benchmark & verification!

Exercises 12 diverse stdlib subsystems + a standalone arbitrary user script run as `__main__` + dynamic `exec()` code:
  1. `json` (dumps/loads nested records)
  2. `re` (compile/findall/sub)
  3. `difflib` (SequenceMatcher ratio & opcodes)
  4. `urllib.parse` (urlparse / parse_qs / urlencode)
  5. `email.parser` (Parser.parsestr + header access)
  6. `csv` (DictReader / DictWriter over StringIO)
  7. `html.parser` (subclass HTMLParser extracting tags/attrs)
  8. `ast` (parse + NodeVisitor walk)
  9. `tomllib` (loads TOML config)
  10. `collections` (Counter / deque / OrderedDict)
  11. `dataclasses` (runtime class instances, asdict, replace)
  12. `argparse` (ArgumentParser.parse_args)
  + Standalone user script (`__main__`) with custom classes, globals, closures, and helper functions!

Example:
    ./python -m x.codecache.bench.bench_stdlib --workers 4
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import typing as ta

from paal.tools.interpreter import interpreter_build


##


_STDLIB_CHILD = r'''
import argparse, ast, collections, csv, dataclasses, difflib, email.parser
import hashlib, html.parser, io, json, re, sys, time, tomllib, urllib.parse

mode = sys.argv[1]
cache_dir = sys.argv[2]
workers = int(sys.argv[3])
preload_flag = bool(int(sys.argv[4]))

class TagCollector(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, len(attrs)))

class ExprCounter(ast.NodeVisitor):
    def __init__(self):
        self.counts = collections.Counter()
    def generic_visit(self, node):
        self.counts[type(node).__name__] += 1
        super().generic_visit(node)

@dataclasses.dataclass
class UserRec:
    name: str
    score: int
    tags: tuple[str, ...]

SAMPLE_JSON = json.dumps({"items": [{"id": i, "k": f"v{i}", "ok": bool(i % 2)} for i in range(12)]})
SAMPLE_RE = re.compile(r"[a-z]+_[0-9]+")
SAMPLE_TEXT = "alpha_1 beta_22 gamma_333 delta_4444 epsilon_55 " * 6
SAMPLE_HTML = "<div class='a' id='1'><p>Hello <a href='/x'>world</a></p><ul><li>1</li><li>2</li></ul></div>"
SAMPLE_TOML = """
[server]
host = "127.0.0.1"
port = 8080
tags = ["web", "api", "fast"]
[limits]
max_conn = 1024
timeout = 2.5
"""
SAMPLE_EMAIL = (
    "From: alice@example.com\nTo: bob@example.com\n"
    "Subject: Hello World\nX-Test: 42\n\nBody line 1\nBody line 2\n"
)
SAMPLE_CSV = "name,age,city\nalice,30,nyc\nbob,25,sf\ncharlie,35,la\n"
SAMPLE_PY = "def f(x, y):\n    s = 0\n    for i in range(x):\n        s += i * y\n    return s\n"
PARSER = argparse.ArgumentParser(prog="demo", exit_on_error=False)
PARSER.add_argument("-n", "--count", type=int, default=5)
PARSER.add_argument("-v", "--verbose", action="store_true")
PARSER.add_argument("items", nargs="*")

def run_suite():
    # 1. json
    jobj = json.loads(SAMPLE_JSON)
    jstr = json.dumps(jobj, sort_keys=True)
    # 2. re
    ms = SAMPLE_RE.findall(SAMPLE_TEXT)
    subbed = SAMPLE_RE.sub("X", SAMPLE_TEXT[:40])
    # 3. difflib
    sm = difflib.SequenceMatcher(None, "abcdefg12345xyz", "abXdefg12399xyz")
    dr = round(sm.ratio(), 4)
    # 4. urllib.parse
    u = urllib.parse.urlparse("https://example.com:8443/a/b?k=1&k=2&z=hello%20world#frag")
    qs = urllib.parse.parse_qs(u.query)
    enc = urllib.parse.urlencode([("a", 1), ("b", "hi there")])
    # 5. email
    msg = email.parser.Parser().parsestr(SAMPLE_EMAIL)
    esub = (msg["Subject"], msg["X-Test"], len(msg.get_payload()))
    # 6. csv
    rows = list(csv.DictReader(io.StringIO(SAMPLE_CSV)))
    out_buf = io.StringIO()
    w = csv.DictWriter(out_buf, fieldnames=["name", "age", "city"])
    w.writeheader()
    w.writerows(rows)
    # 7. html.parser
    hp = TagCollector()
    hp.feed(SAMPLE_HTML)
    # 8. ast
    tree = ast.parse(SAMPLE_PY)
    ec = ExprCounter()
    ec.visit(tree)
    # 9. tomllib
    tdata = tomllib.loads(SAMPLE_TOML)
    # 10. collections
    cnt = collections.Counter(ms)
    dq = collections.deque(range(8), maxlen=5)
    dq.rotate(2)
    # 11. dataclasses
    ur = UserRec("alice", 99, ("a", "b"))
    ur2 = dataclasses.replace(ur, score=100)
    ud = dataclasses.asdict(ur2)
    # 12. argparse
    ns = PARSER.parse_args(["-n", "7", "-v", "one", "two"])
    return (
        len(jstr), len(ms), len(subbed), dr, u.port, len(qs), enc, esub,
        len(out_buf.getvalue()), tuple(hp.tags), sorted(ec.counts.items()),
        tdata["server"]["port"], cnt.most_common(2), list(dq), ud["score"],
        (ns.count, ns.verbose, tuple(ns.items)),
    )

ref = run_suite()
ref_hash = hashlib.sha256(repr(ref).encode("utf-8")).hexdigest()[:16]

t_preload = 0.0
preload_info = None
eng = None
STDLIB_PKGS = (
    "json", "re", "difflib", "urllib", "email", "csv", "html", "ast", "tomllib",
    "collections", "dataclasses", "argparse", "__main__",
)

if mode != "cpython":
    import paal, paal.runtime
    from paal.hir.vault import CacheConfig, register_engine, preload_modules
    if mode == "stock-hir":
        paal.install(engine="hir", threshold=5, compile_workers=workers)
    else:
        cfg = CacheConfig(cache_dir=cache_dir, read_only=(mode == "reload"), use_profiles=True)
        eng = register_engine(cfg, name="hir-cached-stdlib")
        paal.install(engine="hir-cached-stdlib", threshold=5, compile_workers=workers)
        if mode == "reload" and preload_flag:
            tp0 = time.perf_counter()
            preload_info = preload_modules(eng, STDLIB_PKGS)
            t_preload = time.perf_counter() - tp0

try:
    t0 = time.perf_counter()
    rounds = 6 if mode == "train" else 3
    for _ in range(rounds):
        for _ in range(15):
            r = run_suite()
            assert hashlib.sha256(repr(r).encode("utf-8")).hexdigest()[:16] == ref_hash
        if mode != "cpython":
            deadline = time.perf_counter() + 60.0
            while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
                time.sleep(0.01)
    t_cold = time.perf_counter() - t0

    # Measure steady-state 50 calls
    ts0 = time.perf_counter()
    for _ in range(50):
        r = run_suite()
    t_steady = (time.perf_counter() - ts0) / 50.0
    assert hashlib.sha256(repr(r).encode("utf-8")).hexdigest()[:16] == ref_hash

    rt_info = {}
    if mode != "cpython":
        rt = paal.runtime._RUNTIME
        from_c = 0
        deopts = 0
        opt = 0
        for rref, md in list(rt._compiled_metadata._entries.values()):
            c = rref()
            if c is None or md is None:
                continue
            if md.get("tier") == "optimizing":
                opt += 1
            if md.get("from_disk_cache"):
                from_c += 1
            deopts += paal._rt.get_code_state(c)["deopts"]
        rt_info = {
            "compiles": rt.compiles,
            "optimizing": opt,
            "from_disk_cache": from_c,
            "deopts": deopts,
            "errors": len(rt._engine.errors),
        }

    print("JSON_RESULT:" + json.dumps({
        "mode": mode,
        "ref_hash": ref_hash,
        "t_preload": t_preload,
        "t_cold": t_cold,
        "steady_ms": t_steady * 1000.0,
        "preload": preload_info,
        "cache_stats": eng.stats.snapshot() if eng is not None else None,
        "cache_errors": eng._cache_errors if eng is not None else [],
        "disk": eng.store.disk_usage() if eng is not None else None,
        "runtime": rt_info,
    }))
finally:
    if mode != "cpython":
        paal.uninstall()
'''


_USER_SCRIPT = textwrap.dedent('''
import dataclasses as dc
import json
import sys
import time
import paal
import paal.runtime
from paal.hir.vault import CacheConfig, register_engine, preload_modules

cache_dir = sys.argv[1]
phase = sys.argv[2]

MULTIPLIER = 7

@dc.dataclass
class Vec:
    x: int
    y: int
    def mag2(self) -> int:
        return self.x * self.x + self.y * self.y

def make_adder(bias: int):
    def add(v: Vec) -> int:
        return v.mag2() * MULTIPLIER + bias
    return add

ADDER = make_adder(11)

def run_user_app(n: int) -> int:
    acc = 0
    for i in range(n):
        v = Vec(i, i + 3)
        acc += ADDER(v)
    return acc

# Also test dynamically exec()'d user code in its own dict!
EXEC_NS: dict = {"SCALE": 5}
exec("""
def dyn_compute(n):
    s = 0
    for i in range(n):
        s += i * SCALE + (i & 3)
    return s
""", EXEC_NS)

cfg = CacheConfig(cache_dir=cache_dir, read_only=(phase == "reload"))
eng = register_engine(cfg, name="hir-cached-user")
paal.install(engine="hir-cached-user", threshold=2, compile_workers=0)
try:
    preload_info = None
    if phase == "reload":
        preload_info = preload_modules(eng, ("__main__",))
    last = None
    for _ in range(6 if phase == "train" else 3):
        for _ in range(12):
            last = (run_user_app(25), EXEC_NS["dyn_compute"](25))
        deadline = time.perf_counter() + 20.0
        while not paal.runtime.is_runtime_idle() and time.perf_counter() < deadline:
            time.sleep(0.01)
    md_app = paal.get_compiled_metadata(run_user_app.__code__) or {}
    md_dyn = paal.get_compiled_metadata(EXEC_NS["dyn_compute"].__code__) or {}
    print("JSON_RESULT:" + json.dumps({
        "phase": phase,
        "result": list(last),
        "preload": preload_info,
        "stats": eng.stats.snapshot(),
        "cache_errors": eng._cache_errors,
        "app_from_cache": bool(md_app.get("from_disk_cache")),
        "dyn_from_cache": bool(md_dyn.get("from_disk_cache")),
    }))
finally:
    paal.uninstall()
''')


def _run_stdlib_child(mode: str, cache_dir: str, workers: int, preload: bool) -> dict[str, ta.Any]:
    p = subprocess.run(
        [sys.executable, '-c', _STDLIB_CHILD, mode, cache_dir, str(workers), '1' if preload else '0'],
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    if p.returncode != 0:
        raise RuntimeError(
            f'[stdlib/{mode}] rc={p.returncode}\nSTDOUT:\n{p.stdout[-2000:]}\nSTDERR:\n{p.stderr[-2000:]}',
        )
    for line in p.stdout.splitlines():
        if line.startswith('JSON_RESULT:'):
            return json.loads(line[len('JSON_RESULT:'):])
    raise RuntimeError(f'[stdlib/{mode}] missing JSON_RESULT')


def run_stdlib_and_user(workers: int = 4) -> int:
    workers = min(workers, 6)
    print(f'=== Python Stdlib (12 Subsystems) + Arbitrary User Script Benchmark ({interpreter_build()}) ===\n')

    with tempfile.TemporaryDirectory() as cdir:
        r_cpy = _run_stdlib_child('cpython', cdir, workers, False)
        r_stk = _run_stdlib_child('stock-hir', cdir, workers, False)
        r_trn = _run_stdlib_child('train', cdir, workers, False)
        r_lzy = _run_stdlib_child('reload', cdir, workers, False)
        r_pre = _run_stdlib_child('reload', cdir, workers, True)

        for lbl, r in [('stock-hir', r_stk), ('train', r_trn), ('reload-lazy', r_lzy), ('reload-preload', r_pre)]:
            if r['ref_hash'] != r_cpy['ref_hash']:
                print(f'ERROR: hash mismatch in stdlib/{lbl}!')
                return 1
            if r['cache_errors']:
                print(f'CACHE ERRORS in stdlib/{lbl}:', r['cache_errors'][:2])

        print('--- 12-Subsystem Stdlib Suite ---')
        print(
            f'{"Mode":<16} {"preload":>8} {"steady_ms":>10} '
            f'{"vs_cpy":>7} {"opt_fns":>8} {"from_disk":>10} {"deopts":>7}',
        )
        for lbl, r in [
            ('cpython', r_cpy),
            ('stock-hir', r_stk),
            ('cached-train', r_trn),
            ('cached-lazy', r_lzy),
            ('cached-preload', r_pre),
        ]:
            rt = r['runtime']
            sp = r_cpy['steady_ms'] / max(1e-9, r['steady_ms'])
            print(
                f'{lbl:<16} {r["t_preload"] * 1000:6.1f}ms {r["steady_ms"]:8.3f}ms {sp:6.2f}x '
                f'{rt.get("optimizing", 0):8d} {rt.get("from_disk_cache", 0):10d} {rt.get("deopts", 0):7d}',
            )
        ts = r_trn['cache_stats']
        ps = r_pre['cache_stats']
        ls = r_lzy['cache_stats']
        disk = r_trn['disk']
        pt_delta = 100.0 * (r_pre['steady_ms'] - r_stk['steady_ms']) / max(1e-9, r_stk['steady_ms'])
        print(f'Train:   saved={ts["saved"]}, uncacheable={ts["uncacheable"]}, reasons={ts["uncacheable_reasons"]}')
        print(
            f'Disk:    {disk["code_files"]} codes ({disk["code_bytes"] / 1024:.1f} KB), '
            f'{disk["profile_files"]} profiles ({disk["profile_bytes"] / 1024:.1f} KB)',
        )
        print(
            f'Preload: {r_pre["preload"]}, extra_hits={ps["hits"]}, '
            f'load_fail={ps["load_failures"]}, reasons={ps["load_failure_reasons"]}',
        )
        print(
            f'Lazy:    hits={ls["hits"]}, misses={ls["misses"]}, '
            f'load_fail={ls["load_failures"]}, load_ms={ls["load_seconds"] * 1000:.1f}ms',
        )
        print(f'Steady-state delta vs stock HIR: {pt_delta:+.2f}%\n')

    # Standalone arbitrary user script (__main__) + exec() test!
    with tempfile.TemporaryDirectory() as d:
        script = os.path.join(d, 'user_app.py')
        cache_dir = os.path.join(d, 'cache')
        with open(script, 'w', encoding='utf-8') as f:
            f.write(_USER_SCRIPT)

        def run_user(phase: str) -> dict[str, ta.Any]:
            env = dict(os.environ)
            env['PYTHONPATH'] = os.getcwd() + (os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
            p = subprocess.run(
                [sys.executable, script, cache_dir, phase],
                capture_output=True, text=True, check=False, timeout=60, env=env,
            )
            if p.returncode != 0:
                raise RuntimeError(f'[user/{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}')
            for line in p.stdout.splitlines():
                if line.startswith('JSON_RESULT:'):
                    return json.loads(line[len('JSON_RESULT:'):])
            raise RuntimeError(f'[user/{phase}] missing JSON_RESULT')

        ut = run_user('train')
        ur = run_user('reload')
        if ut['result'] != ur['result']:
            raise RuntimeError(f'user script mismatch: {ut} vs {ur}')
        print('--- Standalone User Script (__main__) + exec() ---')
        print(f'  Result match:    {ut["result"]} == {ur["result"]}')
        print(f'  Train stats:     saved={ut["stats"]["saved"]}, uncacheable={ut["stats"]["uncacheable"]}')
        print(f'  Reload preload:  {ur["preload"]}')
        print(
            f'  Reload stats:    hits={ur["stats"]["hits"]}, preloaded={ur["stats"]["preloaded"]}, '
            f'load_fail={ur["stats"]["load_failures"]}',
        )
        print(f'  __main__ cached: {ur["app_from_cache"]} | exec() cached: {ur["dyn_from_cache"]}')
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='Stdlib + user script codecache benchmark')
    ap.add_argument('--workers', type=int, default=4)
    ns = ap.parse_args(argv)
    return run_stdlib_and_user(workers=ns.workers)


if __name__ == '__main__':
    sys.exit(main())
