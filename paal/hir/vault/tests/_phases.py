"""
The processes a test of the cache is made of - one that fills it, one that loads from it - run here, so that two things
hold for every one of them:

- **They agree on the cache epoch, or the test fails saying so.** The epoch is a hash of the interpreter, `_rt`'s
  binary and paal's sources (`..epoch`), taken anew by each process. A source saved, a `make fix`, a checkout or a
  rebuilt `_rt` between two of a test's processes gives the second another epoch, and it finds - rightly - nothing of
  what the first saved: `hits == 0`, `preloaded == 0`, every statistic that of a cold cache, which reads as a fault
  of the cache and is none. So each process says what its epoch was made from as its first statement, and one that
  differs from the test's first raises `EpochChangedError`, naming the inputs that differ.
- **Their time limit only ends a hang.** A process here compiles for tens of seconds on an idle machine - every test
  starts from an empty cache - and several times that with the rest of the suite on its CPUs; nothing is measured by
  the limit.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import typing as ta

from ....utils import dataclasses as dc
from ..epoch import current_epoch
from ..epoch import current_epoch_inputs


##


PATIENCE = float(os.environ.get('A64_PATIENCE', '1.0'))

# Two of these fit inside the suite's own limit for one test (pyproject.toml, pytest-timeout: 600).
PHASE_TIMEOUT_S = 240.0

_MAX_NAMED = 12


@dc.dataclass(frozen=True)
class EpochReport:
    epoch: str
    inputs: ta.Mapping[str, str]


class EpochChangedError(Exception):
    """Two of a test's processes were made from different sources: what the test asserts of the cache cannot hold."""


def current_report() -> EpochReport:
    return EpochReport(current_epoch(), dict(current_epoch_inputs()))


def report_epoch() -> None:
    """
    In the process under test, first thing (`instrumented`): writes its epoch and what that was made from to the
    file named last on its command line, and takes the name off again - the script finds its arguments as it had
    them.
    """

    path = sys.argv.pop()
    report = current_report()
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'epoch': report.epoch, 'inputs': report.inputs}, f)


_PRELUDE = f'from {__name__} import report_epoch as _report_epoch; _report_epoch(); del _report_epoch'


def instrumented(script: str) -> str:
    """
    `script` with the statement that reports its process's epoch put first. A script that starts with an empty
    line - a dedented triple-quoted one does - keeps its line numbers.
    """

    return _PRELUDE + script if script.startswith('\n') else f'{_PRELUDE}\n{script}'


def run_python(
        *argv: str,
        env: ta.Mapping[str, str] | None = None,
        timeout_s: float = PHASE_TIMEOUT_S,
) -> subprocess.CompletedProcess[str]:
    """This interpreter over `argv`, its output captured as text. Still running at the limit: a hang."""

    return subprocess.run(
        [sys.executable, *argv],
        capture_output=True,
        text=True,
        check=False,
        timeout=int(timeout_s * PATIENCE),
        env=None if env is None else dict(env),
    )


def _names(names: ta.Collection[str]) -> str:
    if not names:
        return '-'
    shown = sorted(names)[:_MAX_NAMED]
    more = len(names) - len(shown)
    return ', '.join(shown) + (f' (and {more} more)' if more else '')


def describe_change(was_label: str, was: EpochReport, now_label: str, now: EpochReport) -> str:
    changed = {k for k in was.inputs.keys() & now.inputs.keys() if was.inputs[k] != now.inputs[k]}
    return (
        f"paal's sources changed while this test ran: {was_label!r} was made from epoch {was.epoch} and "
        f'{now_label!r} from {now.epoch}, so nothing the one saved is the other\'s to load, and what the test '
        f'asserts of the cache cannot hold.\n'
        f'  changed: {_names(changed)}\n'
        f'  added:   {_names(now.inputs.keys() - was.inputs.keys())}\n'
        f'  removed: {_names(was.inputs.keys() - now.inputs.keys())}\n'
        f'(the epoch\'s inputs: paal/hir/vault/epoch.py - a name with a "/" is a source file, "_rt" the '
        f'extension\'s binary)'
    )


class Phases:
    """The processes of one test, each held to the epoch of the first of them."""

    def __init__(self) -> None:
        super().__init__()

        self._lock = threading.Lock()
        self._first: tuple[str, EpochReport] | None = None
        self._count = 0

    def hold(self, label: str, report: EpochReport) -> None:
        """`report` is that of one more of this test's processes: the first is what the rest are held to."""

        with self._lock:
            if self._first is None:
                self._first = (label, report)
                return
            first_label, first = self._first

        if report.epoch != first.epoch:
            raise EpochChangedError(describe_change(first_label, first, label, report))

    def run_argv(
            self,
            *argv: str,
            label: str = '',
            env: ta.Mapping[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """
        This interpreter over `argv` - a script made by `instrumented`, however it is named there, and its
        arguments - held to the epoch of this test's first process.
        """

        with self._lock:
            self._count += 1
            label = label or f'process {self._count}'

        eff_env = dict(os.environ) if env is None else dict(env)
        eff_env.setdefault('PAAL_HIR_PROFITABILITY', '0')

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'epoch.json')
            proc = run_python(*argv, path, env=eff_env)
            try:
                with open(path, encoding='utf-8') as f:
                    raw = json.load(f)
            except (OSError, ValueError):
                return proc  # (it died before its first statement was done: the test has its exit status to go by)

        self.hold(label, EpochReport(raw['epoch'], raw['inputs']))
        return proc

    def run(
            self,
            script: str,
            *args: str,
            label: str = '',
            env: ta.Mapping[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """`script` (as `python -c`) with `args`, held to the epoch of this test's first process."""

        return self.run_argv('-c', instrumented(script), *args, label=label, env=env)
