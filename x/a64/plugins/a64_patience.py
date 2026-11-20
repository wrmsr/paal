"""
pytest plugin for running paal's tests under qemu-user emulation (8-20x slower than native): stretches the TESTS'
wall-clock deadlines, and nothing else.

Loaded with `-p a64_patience` (in the controller and, through xdist, in every worker). For the modules it applies to -
test modules (`*.tests.*`, `test_*`, `conftest`), `paal.testing`, `paal.*.testing`, and `paal.tools*` - it replaces
the module-level names bound to:

  - the `time` module, by a proxy whose clocks (monotonic, time, perf_counter and their _ns forms) advance FACTOR
    times slower than the real ones (sleep and everything else are the real thing): `deadline = time.monotonic() +
    60` then lasts FACTOR*60 real seconds;
  - the `subprocess` module, by a proxy whose run/call/check_call/check_output and Popen.wait/communicate multiply a
    given `timeout` by FACTOR;
  - the `threading` module, by a proxy whose Thread.join and Event.wait multiply a given timeout by FACTOR.

Nothing in paal proper (paal.runtime's own thresholds, the compiler, generated code) sees any of this: the real
modules are untouched, only those modules' own global names are rebound. Functions that `import time` in their body
get the real module.

A64_PATIENCE=<n> sets FACTOR (default 30); A64_PATIENCE=1 turns the plugin into a no-op.

A64_PATIENCE_SLEEP=<n> (default 1: off) additionally makes those modules' `time.sleep(s)` last n times longer when
s >= 0.5 - for a test that gives the JIT a fixed window of real time (`time.sleep(3.0)`) and then asserts how much
happened in it. Short polling sleeps are left alone. Off by default: it is a diagnosis aid, to tell "too slow under
emulation" from "does not happen".

A64_PATIENCE_EXCLUDE=<module,module...> names modules left alone (default: paal.tests.test_bench_real, whose tests
run a workload "for 40 seconds" by the clock - a duration, not a deadline: slowed 30x that is 20 minutes of emulated
work per test, six tests).

A64_PATIENCE_RUNTIME=1 (default off) - again a diagnosis aid, the one thing here that reaches into paal proper:
paal.runtime's two real-time limits that emulation trips are stretched FACTOR times too - `_RETIER_MAX_COMPILE_S`
(a compile slower than 1 s is never re-tiered; every compile is slower than that here, so nothing waits for its
callees' feedback), and the 30 s `thread.join` in shutdown ("paal JIT thread did not stop"). A test that fails
without it and passes with it failed on those limits, not on what the code computed.

A64_PROGRESS=<file> (run.sh sets it): every test's start and finish is appended there as it happens, by whichever
process runs it - `<seconds since the epoch> <worker> start|finish <test id>` - so that a test that hangs or takes
minutes can be named while the run is still going (with -q and xdist, pytest itself names nothing until the end).
"""
import os
import subprocess as _subprocess
import sys
import threading as _threading
import time as _time
import types


FACTOR = float(os.environ.get('A64_PATIENCE', '30'))
SLEEP_FACTOR = float(os.environ.get('A64_PATIENCE_SLEEP', '1'))
EXCLUDE = frozenset(filter(None, (
    m.strip() for m in os.environ.get('A64_PATIENCE_EXCLUDE', 'paal.tests.test_bench_real').split(','))))
RUNTIME_TOO = os.environ.get('A64_PATIENCE_RUNTIME', '').strip().lower() not in ('', '0', 'false', 'no')


##


def _applies(name: str) -> bool:
    if name in EXCLUDE:
        return False
    parts = name.split('.')
    last = parts[-1]
    if last.startswith('test_') or last == 'conftest' or 'tests' in parts[:-1]:
        return True
    if parts[0] == 'paal' and (last == 'testing' or (len(parts) > 1 and parts[1] == 'tools')):
        return True
    return False


class _Proxy(types.ModuleType):
    def __init__(self, real: types.ModuleType, overrides: dict) -> None:
        super().__init__(real.__name__, real.__doc__)
        self.__dict__['_a64_real'] = real
        self.__dict__.update(overrides)

    def __getattr__(self, name: str):  # only reached for what is not overridden
        return getattr(self.__dict__['_a64_real'], name)

    def __dir__(self):
        return dir(self.__dict__['_a64_real'])


def _scale(timeout):
    return None if timeout is None else timeout * FACTOR


# time


def _slow(clock, origin):
    def slowed():
        return origin + (clock() - origin) / FACTOR
    slowed.__name__ = clock.__name__
    return slowed


def _slow_ns(clock, origin):
    def slowed():
        return origin + int((clock() - origin) / FACTOR)
    slowed.__name__ = clock.__name__
    return slowed


def _long_sleep(seconds):
    _time.sleep(seconds * SLEEP_FACTOR if seconds >= 0.5 else seconds)


_TIME_OVERRIDES = {
    **({'sleep': _long_sleep} if SLEEP_FACTOR != 1 else {}),
    'monotonic': _slow(_time.monotonic, _time.monotonic()),
    'time': _slow(_time.time, _time.time()),
    'perf_counter': _slow(_time.perf_counter, _time.perf_counter()),
    'monotonic_ns': _slow_ns(_time.monotonic_ns, _time.monotonic_ns()),
    'time_ns': _slow_ns(_time.time_ns, _time.time_ns()),
    'perf_counter_ns': _slow_ns(_time.perf_counter_ns, _time.perf_counter_ns()),
}

_time_proxy = _Proxy(_time, _TIME_OVERRIDES)


# subprocess


class _Popen(_subprocess.Popen):
    def wait(self, timeout=None):
        return super().wait(_scale(timeout))

    def communicate(self, input=None, timeout=None):  # noqa: A002
        return super().communicate(input, _scale(timeout))


def _with_timeout(fn):
    def wrapped(*args, timeout=None, **kwargs):
        return fn(*args, timeout=_scale(timeout), **kwargs)
    wrapped.__name__ = fn.__name__
    return wrapped


_SUBPROCESS_OVERRIDES = {
    'Popen': _Popen,
    'run': _with_timeout(_subprocess.run),
    'call': _with_timeout(_subprocess.call),
    'check_call': _with_timeout(_subprocess.check_call),
    'check_output': _with_timeout(_subprocess.check_output),
}

_subprocess_proxy = _Proxy(_subprocess, _SUBPROCESS_OVERRIDES)


# threading


class _Thread(_threading.Thread):
    def join(self, timeout=None):
        return super().join(_scale(timeout))


class _Event(_threading.Event):
    def wait(self, timeout=None):
        return super().wait(_scale(timeout))


_THREADING_OVERRIDES = {
    'Thread': _Thread,
    'Event': _Event,
}

_threading_proxy = _Proxy(_threading, _THREADING_OVERRIDES)


##


# id(real object) -> replacement: the modules themselves, and what `from time import monotonic` would have bound.
_REPLACEMENTS: dict = {
    id(_time): _time_proxy,
    id(_subprocess): _subprocess_proxy,
    id(_threading): _threading_proxy,
}
for _real, _overrides in (
        (_time, _TIME_OVERRIDES),
        (_subprocess, _SUBPROCESS_OVERRIDES),
        (_threading, _THREADING_OVERRIDES),
):
    for _name, _new in _overrides.items():
        _REPLACEMENTS[id(getattr(_real, _name))] = _new

_done: set = set()


def _patch_runtime() -> None:
    mod = sys.modules.get('paal.runtime')
    if mod is None or 'paal.runtime' in _done:
        return
    _done.add('paal.runtime')
    builtin = sys.modules.get('paal.baseline.engine')  # (the built-in engine's limit, where it is loaded)
    if builtin is not None:
        builtin._RETIER_MAX_COMPILE_S *= FACTOR  # noqa: SLF001
    if mod.__dict__.get('threading') is _threading:
        # its compile threads' join(timeout=30.0), in shutdown - and only that: its Events' waits are its polling
        mod.threading = _Proxy(_threading, {'Thread': _Thread})


def _patch_loaded() -> None:
    if FACTOR == 1:
        return
    if RUNTIME_TOO:
        _patch_runtime()
    for name, mod in list(sys.modules.items()):
        if name in _done or mod is None or not _applies(name):
            continue
        d = getattr(mod, '__dict__', None)
        if d is None or '__file__' not in d and '__path__' not in d:
            continue
        _done.add(name)
        for k, v in list(d.items()):
            new = _REPLACEMENTS.get(id(v))
            if new is not None and not k.startswith('_a64'):
                d[k] = new


# pytest hooks: test modules are imported during collection; paal.tools.* and the like may be imported by a test as
# it runs, so look again before each test and each fixture.


def pytest_collection_modifyitems(session, config, items):
    _patch_loaded()


def pytest_itemcollected(item):
    _patch_loaded()


def pytest_runtest_setup(item):
    _patch_loaded()


def pytest_runtest_call(item):
    _patch_loaded()


_PROGRESS = os.environ.get('A64_PROGRESS')


def _progress(what: str, nodeid: str) -> None:
    if not _PROGRESS:
        return
    line = f'{_time.time():.1f} {os.environ.get("PYTEST_XDIST_WORKER", "main")} {what} {nodeid}\n'
    try:
        fd = os.open(_PROGRESS, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, line.encode())
        finally:
            os.close(fd)
    except OSError:
        pass


def pytest_runtest_logstart(nodeid, location):
    if os.environ.get('PYTEST_XDIST_WORKER') or not _under_xdist_controller():
        _progress('start', nodeid)


def pytest_runtest_logfinish(nodeid, location):
    if os.environ.get('PYTEST_XDIST_WORKER') or not _under_xdist_controller():
        _progress('finish', nodeid)


_controller = [False]


def _under_xdist_controller() -> bool:
    return _controller[0]


def pytest_configure(config):
    # (the controller of an xdist run is forwarded its workers' logstart/logfinish: only the workers write them)
    _controller[0] = bool(getattr(config.option, 'numprocesses', None)) and not os.environ.get('PYTEST_XDIST_WORKER')


def pytest_report_header(config):
    sleeps = f', sleeps >= 0.5 s stretched {SLEEP_FACTOR:g}x' if SLEEP_FACTOR != 1 else ''
    runtime = ', PAAL.RUNTIME\'S LIMITS TOO' if RUNTIME_TOO else ''
    return f'a64_patience: test deadlines stretched {FACTOR:g}x{sleeps}{runtime} (emulated {os.uname().machine})'
