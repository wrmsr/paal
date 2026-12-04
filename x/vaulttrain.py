"""
The train phase of the vault's feature-matrix test (paal/hir/vault/tests/test_hir_features.py), several at once on a
few CPUs, with the compiles of the workload functions and of the `Poly*` methods traced: which trains end with a
workload function that has nothing saved, and the order its compiles and its callees' came in.

    ./python x/vaulttrain.py                          # 16 trains, mode `direct`, on CPUs 0-3, the test's 12 rounds
    ./python x/vaulttrain.py call_stats 16 0-3 40     # ... mode, how many, which CPUs, rounds

For the failure it was written for: with the machine several times oversubscribed, `test_cross_process_full_hir_matrix`
fails now and then with `not saved on train/<mode>: ['fn_polymorphic']`. The compile queue is then far behind the
program, and `fn_polymorphic` gets its optimizing code - `held_back`, so not saved - before `PolyA.calc`, which it
waits for, has any code at all. More rounds (the last argument) say whether it is ever compiled again.

What it showed (2026-12-03, this container: 48 CPUs, plain 3.15.2t; 16 trains on 4 CPUs, 40 rounds):

- `direct`: 3 of 16 trains in one batch, none in two others. In each of the three `fn_polymorphic` was optimized
  `held_back` a second or two BEFORE `PolyA.calc`'s first-tier code landed, and at the end - 600 calls later - stood
  as it was (`retiers=0`), with `PolyA.calc` still first-tier at `native_calls=0`: its code was never entered, so it
  recorded nothing, never reached the optimizing tier, and never woke its one caller. No train in which
  `fn_polymorphic` was held back got past it.
- `call_stats` (no direct entries): none of 16 with 40 rounds; with the test's 12 rounds it happens there too (the
  rounds run out first).

Not looked into: why `PolyA.calc`'s first-tier compile comes that late in those trains (`PolyB.calc`'s and
`PolyC.calc`'s, asked for at the same moment, are made half a minute earlier), and by which path the held-back
code calls it.

Each train is the test's own runner, in a process of its own with a cache directory of its own; the trace is the
runtime's (`add_runtime_trace_listener`), and the last lines of each are where the functions stood at the end.
"""
import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
import time


_LISTEN = """
import sys as _sys, time as _time
_T0 = _time.perf_counter()
def _watched(qn):
    return qn == "fn_polymorphic" or (qn.startswith("Poly") and qn.endswith(".calc"))
def _line(what, code, md):
    st = paal._rt.get_code_state(code)
    g = md.get if hasattr(md, "get") else (lambda _k: None)
    print(f"TRACE {_time.perf_counter() - _T0:7.2f} {what:9} {code.co_qualname:16} tier={g('tier')} "
          f"held_back={g('held_back')} retiers={g('retiers')} storms={g('storms')} "
          f"native_calls={st['native_calls']} deopts={st['deopts']}", file=_sys.stderr, flush=True)
def _listen(kind, code, payload):
    if _watched(code.co_qualname):
        _line(kind, code, payload)
paal.runtime.add_runtime_trace_listener(_listen)
"""

_AT_END = """
    for _fn in (_fixtures.fn_polymorphic, _fixtures.PolyA.calc, _fixtures.PolyB.calc, _fixtures.PolyC.calc):
        _line("at end", _fn.__code__, paal.get_compiled_metadata(_fn.__code__) or {})
    func_info = {}
"""


def _runner(rounds: int) -> str:
    from paal.hir.vault.tests import test_hir_features  # noqa

    src = test_hir_features._RUNNER  # noqa
    for old, new in (
            ('paal.install(**install_kw)\n', _LISTEN + 'paal.install(**install_kw)\n'),
            ('        for rnd in range(12):\n', f'        for rnd in range({rounds}):\n'),
            ('\n    func_info = {}\n', _AT_END),
    ):
        if src.count(old) != 1:
            raise RuntimeError(f'the runner is not as this tool knew it: {old!r}')
        src = src.replace(old, new)
    return src


def _train(runner: str, mode: str, cpus: str) -> tuple[float, dict | None, str]:
    with tempfile.TemporaryDirectory() as cache_dir:
        t0 = time.time()
        p = subprocess.run(
            ['taskset', '-c', cpus, sys.executable, '-c', runner, cache_dir, 'train', mode],
            capture_output=True,
            text=True,
            check=False,
            timeout=3600,
        )
        result = None
        for line in p.stdout.splitlines():
            if line.startswith('JSON_RESULT:'):
                result = json.loads(line[len('JSON_RESULT:'):])
        trace = '\n'.join(line for line in p.stderr.splitlines() if line.startswith('TRACE'))
        return time.time() - t0, result, trace if result is not None else p.stderr[-2000:]


def _main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else 'direct'
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 16
    cpus = sys.argv[3] if len(sys.argv) > 3 else '0-3'
    rounds = int(sys.argv[4]) if len(sys.argv) > 4 else 12

    runner = _runner(rounds)
    with concurrent.futures.ThreadPoolExecutor(count) as ex:
        trains = list(ex.map(lambda _: _train(runner, mode, cpus), range(count)))

    may_stay_first = {'fn_spliced_exception'} if mode == 'hookless' else set()
    bad = 0
    for i, (seconds, result, trace) in enumerate(trains):
        if result is None:
            print(f'train {i}: {seconds:6.1f}s no result\n{trace}')
            continue
        unsaved = sorted({name for name, info in result['funcs'].items() if not info['saved']} - may_stay_first)
        held = any('fn_polymorphic' in line and 'held_back=True' in line for line in trace.splitlines())
        print(
            f'train {i}: {seconds:6.1f}s saved={result["stats"]["saved"]} not saved: {unsaved or "-"}'
            + (' (fn_polymorphic was held back on the way)' if held and not unsaved else ''),
        )
        bad += bool(unsaved)
        if unsaved or held:
            print('    ' + trace.replace('\n', '\n    '))
    print(f'{bad} of {count} trains (mode {mode}, {os.cpu_count()} CPUs, kept to {cpus}, {rounds} rounds) '
          f'left a workload function with nothing saved')


if __name__ == '__main__':
    _main()
