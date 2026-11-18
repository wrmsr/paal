"""
One soak module's run under the JIT, many times at once, each under gdb: for a crash the soak saw once.

    ./python x/soakrerun.py test.test_dynamic                    28 at once, the hir engine, the full soak's settings
    ./python x/soakrerun.py test.test_dynamic -n 56 --batches 4  ... four batches of 56
    ./python x/soakrerun.py test.test_dynamic --hookless
    ./python x/soakrerun.py test.test_dynamic --engine builtin   the built-in engine
    ./python x/soakrerun.py test.test_dynamic --quick            the quick soak's settings (threshold 2)

A run that dies is left with gdb's account of it - the backtrace, the registers, the instructions around the program
counter, every thread - in the directory printed; the rest are deleted. (docs/74, "What was run": the full soak under
hir died once in `test.test_dynamic`, in generated code by the look of it, and 150 reruns did not.)
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import typing as ta


sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from paal.tools.soak import FULL  # noqa: E402
from paal.tools.soak import QUICK  # noqa: E402


##


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

MARK = '=== died ==='

GDB = [
    'gdb', '-q', '-batch',
    # the tests send themselves signals: only the ones a crash is are stopped at
    '-ex', 'handle all nostop noprint pass',
    '-ex', 'handle SIGSEGV stop print nopass',
    '-ex', 'handle SIGBUS stop print nopass',
    '-ex', 'handle SIGILL stop print nopass',
    '-ex', 'handle SIGABRT stop print nopass',
    '-ex', 'run',
    '-ex', f'echo \\n{MARK}\\n',
    '-ex', 'bt',
    '-ex', 'info registers',
    '-ex', 'x/24i $pc-48',
    # what told docs/74's crash apart: the helper's frame argument and the Python frame's words (its locals and
    # operand stack), and the generated code that made the call, with its registers (each is an error, and no
    # more, where the frames are not those)
    '-ex', 'frame 1', '-ex', 'info frame',
    '-ex', 'frame 2', '-ex', 'p frame', '-ex', 'p *frame', '-ex', 'x/64gx frame',
    '-ex', 'frame 3', '-ex', 'info registers', '-ex', 'x/90i $pc-300', '-ex', 'x/12i $pc',
    '-ex', 'info proc mappings',
    '-ex', 'thread apply all bt 16',
]


class Run(ta.NamedTuple):
    proc: subprocess.Popen
    cwd: str
    out: str


def _batch(module: str, settings: str, n: int, keep: str, timeout_s: float) -> list[str]:
    env = dict(os.environ)
    env['PYTHONPATH'] = ROOT + (os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
    runs: list[Run] = []
    for _ in range(n):
        cwd = tempfile.mkdtemp(prefix='run-', dir=keep)  # (tests write where they are run)
        out = os.path.join(cwd, 'gdb.txt')
        with open(out, 'w') as f:
            runs.append(Run(
                subprocess.Popen(
                    [*GDB, '--args', sys.executable, '-X', 'faulthandler', '-m', 'paal.tools.soak',
                     '--child', module, 'jit', settings],
                    stdout=f,
                    stderr=subprocess.STDOUT,
                    cwd=cwd,
                    env=env,
                ),
                cwd,
                out,
            ))
    died: list[str] = []
    for run in runs:
        try:
            run.proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            run.proc.kill()
            run.proc.wait()
        with open(run.out, errors='replace') as f:
            text = f.read()
        # (gdb says "No stack." after the mark when the program had simply ended)
        if MARK in text and 'No stack.' not in text.split(MARK, 1)[1][:200]:
            died.append(run.out)
        else:
            shutil.rmtree(run.cwd, ignore_errors=True)
    return died


def _main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('module')
    parser.add_argument('-n', type=int, default=28, help='runs at once')
    parser.add_argument('--batches', type=int, default=1)
    parser.add_argument('--engine', default='hir', help="'hir' (default), 'rote', 'builtin'")
    parser.add_argument('--hookless', action='store_true')
    parser.add_argument('--quick', action='store_true', help="the quick soak's settings, not the full one's")
    parser.add_argument('--timeout', type=float, default=1800.0)
    args = parser.parse_args()

    if shutil.which('gdb') is None:
        raise SystemExit('gdb is not on the path')
    settings = json.dumps((QUICK if args.quick else FULL)._replace(
        engine=None if args.engine == 'builtin' else args.engine,
        hookless=args.hookless,
    ))
    keep = tempfile.mkdtemp(prefix='paal-soakrerun-')
    total = 0
    for k in range(args.batches):
        died = _batch(args.module, settings, args.n, keep, args.timeout)
        total += args.n
        print(f'batch {k + 1}: {args.n} runs, {len(died)} died', flush=True)
        if died:
            for path in died:
                print(f'  {path}')
            return
    print(f'{total} runs of {args.module}, none died')
    shutil.rmtree(keep, ignore_errors=True)


if __name__ == '__main__':
    _main()
