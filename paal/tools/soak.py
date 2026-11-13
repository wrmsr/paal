"""
CPython's own tests as a differential test of the JIT (docs/61): each named test module runs in a process of its own,
three rounds over, once plainly and once with paal installed (threshold 1, specializing) - the rounds so that the later
ones run on compiled code. What is reported is what differs: a test that fails or errors only under the JIT, a different
number of tests run, a process that died.

    python -m paal.tools.soak test.test_generators test.test_coroutines ...
    python -m paal.tools.soak            (a default set: generators, coroutines, context managers, containers)
    python -m paal.tools.soak --jobs 16 test.test_json ...     (modules at a time; 8 unless said)

Each module is reported as soon as both of its runs are done. A compile still in flight when a module's tests are
done is waited for, however long it takes - the largest functions take half a minute at the optimizing tier, longer
than shutdown() waits - and a wait worth knowing of is said with the module's line: it is no difference.

A module's tests that fail plainly too - on being run three times in one process, usually - are not the JIT's and are
not reported. Tests that look at the interpreter itself (tracing, frame internals, reference counts of code objects) can
differ legitimately: CAVEATS.md lists what the JIT may be told apart by.
"""
import concurrent.futures as cf
import io
import json
import subprocess
import sys
import threading
import time
import typing as ta
import unittest
import warnings


##


DEFAULT_MODULES: tuple[str, ...] = (
    'test.test_generators',
    'test.test_genexps',
    'test.test_yield_from',
    'test.test_generator_stop',
    'test.test_coroutines',
    'test.test_asyncgen',
    'test.test_contextlib',
    'test.test_contextlib_async',
    'test.test_itertools',
    'test.test_dict',
    'test.test_list',
    'test.test_set',
    'test.test_tuple',
    'test.test_class',
    'test.test_scope',
    'test.test_with',
    'test.test_exceptions',
    'test.test_functools',
    'test.test_collections',
    'test.test_dataclasses',
    'test.test_enum',
    'test.test_abc',
)

ROUNDS = 3

# a wait for the compile in flight at shutdown that is said, and the longest one waited through
SLOW_SHUTDOWN_S = 5.0
MAX_SHUTDOWN_S = 900.0


def _run_rounds(module: str, jit: bool) -> dict[str, ta.Any]:
    # (in the child) the module's tests, ROUNDS times; what failed in each
    if jit:
        from ..api import install  # noqa: PLC0415
        from ..api import shutdown  # noqa: PLC0415
        from ..runtime import _RUNTIME  # noqa: PLC0415
        from ..testing import wait_jit_idle  # noqa: PLC0415

        install(threshold=1, specialize=True)
    warnings.simplefilter('ignore')
    rounds: list[dict[str, ta.Any]] = []
    for _ in range(ROUNDS):
        try:
            suite = unittest.defaultTestLoader.loadTestsFromName(module)
        except Exception as e:  # noqa: BLE001
            return {'load_error': repr(e)[:300]}
        result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
        rounds.append({
            'run': result.testsRun,
            'failed': sorted(str(t) for t, _ in [*result.failures, *result.errors]),
            'detail': [tb[-700:] for _, tb in [*result.failures, *result.errors][:40]],
        })
        if jit:
            wait_jit_idle(timeout=120.0)
    out: dict[str, ta.Any] = {'rounds': rounds}
    if jit:
        out['compiles'] = _RUNTIME.compiles
        started = time.monotonic()
        try:
            shutdown()
        except RuntimeError:
            # The compile in flight outlasted shutdown()'s wait, which says nothing of the tests. Its thread has been
            # told to stop, and does when that compile is done: wait for that - a thread that never stops is a
            # finding, and still one - and shut down again, which now has nothing to wait for.
            deadline = started + MAX_SHUTDOWN_S
            for t in threading.enumerate():
                if t.name.startswith('paal-jit'):
                    t.join(timeout=max(0.0, deadline - time.monotonic()))
                    if t.is_alive():
                        raise
            shutdown()
        if (waited := time.monotonic() - started) >= SLOW_SHUTDOWN_S:
            out['shutdown_s'] = round(waited)
    return out


def _child(module: str, mode: str, timeout_s: float) -> dict[str, ta.Any]:
    try:
        proc = subprocess.run(
            [sys.executable, '-X', 'faulthandler', '-m', __spec__.name, '--child', module, mode],  # noqa
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {'died': f'no result after {timeout_s:.0f} s'}
    lines = proc.stdout.strip().splitlines()
    try:
        return ta.cast('dict[str, ta.Any]', json.loads(lines[-1]))
    except (IndexError, ValueError):
        # (both ends of what it said: a fault handler's report begins with the frame that faulted and ends, a hundred
        # frames of unittest later, with the extension modules loaded)
        err = proc.stderr
        return {
            'died': f'exit status {proc.returncode}',
            'stderr': err if len(err) <= 5000 else err[:3000] + '\n   [...]\n' + err[-2000:],
        }


def _compare(module: str, plain: dict[str, ta.Any], jit: dict[str, ta.Any]) -> tuple[bool, list[str]]:
    # whether the two runs of a module differ, and the lines that say how
    if 'rounds' not in plain or 'rounds' not in jit:
        why_plain = plain.get('died') or plain.get('load_error') or 'ran'
        why_jit = jit.get('died') or jit.get('load_error') or 'ran'
        same = 'rounds' not in plain and 'rounds' not in jit
        lines = [f'{module}: plain: {why_plain}; under the JIT: {why_jit}' + ('' if same else '  <-- DIFFERS')]
        if not same:
            lines.append('    | ' + str(jit.get('stderr', '')).replace('\n', '\n    | '))
        return not same, lines
    notes: list[str] = []
    for i, (rp, rj) in enumerate(zip(plain['rounds'], jit['rounds'])):
        only = sorted(set(rj['failed']) - set(rp['failed']))
        if only:
            notes.append(f'    round {i + 1}: only under the JIT: {only[:6]}')
            notes.extend('      | ' + d.replace('\n', '\n      | ')[-600:] for d in rj['detail'][:2])
        if rp['run'] != rj['run']:
            notes.append(f'    round {i + 1}: {rj["run"]} tests ran under the JIT, {rp["run"]} plainly')
    head = (
        f'{module}: {jit["rounds"][-1]["run"]} tests x{ROUNDS}, {jit.get("compiles")} compiles: ' +
        ('DIFFERS' if notes else 'the same as plain')
    )
    if 'shutdown_s' in jit:
        head += f' (shutdown waited {jit["shutdown_s"]} s for the compile in flight)'
    return bool(notes), [head, *notes]


def soak(modules: ta.Sequence[str], *, jobs: int = 8, timeout_s: float = 1800.0) -> int:
    """Run `modules` both ways, `jobs` of them at a time; print each as it finishes; the number that differ."""

    def both(module: str) -> tuple[bool, list[str]]:
        return _compare(module, _child(module, 'plain', timeout_s), _child(module, 'jit', timeout_s))

    differing = 0
    with cf.ThreadPoolExecutor(max_workers=jobs) as pool:
        for done in cf.as_completed([pool.submit(both, m) for m in modules]):
            differs, lines = done.result()
            differing += differs
            print('\n'.join(lines), flush=True)
    print(f'{len(modules)} modules, {differing} differing', flush=True)
    return differing


def _main(argv: list[str]) -> None:
    if argv[:1] == ['--child']:
        print(json.dumps(_run_rounds(argv[1], argv[2] == 'jit')), flush=True)
        return
    jobs = 8
    if argv[:1] == ['--jobs']:
        jobs, argv = int(argv[1]), argv[2:]
    raise SystemExit(1 if soak(argv or DEFAULT_MODULES, jobs=jobs) else 0)


if __name__ == '__main__':
    _main(sys.argv[1:])
