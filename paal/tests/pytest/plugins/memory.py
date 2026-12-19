import ctypes
import os
import resource
import sys
import typing as ta

import pytest

from ._registry import register


##


_MIB = 1024 * 1024

_LINUX_PAGE_SIZE: int | None = None
_DARWIN_RSS_FN: ta.Callable[[], int | None] | None = None
_DARWIN_RSS_INIT = False


def _get_linux_rss_bytes() -> int | None:
    global _LINUX_PAGE_SIZE
    try:
        if _LINUX_PAGE_SIZE is None:
            _LINUX_PAGE_SIZE = os.sysconf('SC_PAGE_SIZE')
        with open('/proc/self/statm', encoding='ascii') as f:
            parts = f.read().split()
        return int(parts[1]) * _LINUX_PAGE_SIZE
    except Exception:  # noqa: BLE001
        return None


def _init_darwin_rss_fn() -> ta.Callable[[], int | None] | None:
    class TimeValueT(ctypes.Structure):
        _fields_ = [
            ('seconds', ctypes.c_int32),
            ('microseconds', ctypes.c_int32),
        ]

    class MachTaskBasicInfo(ctypes.Structure):
        _fields_ = [
            ('virtual_size', ctypes.c_uint64),
            ('resident_size', ctypes.c_uint64),
            ('resident_size_max', ctypes.c_uint64),
            ('user_time', TimeValueT),
            ('system_time', TimeValueT),
            ('policy', ctypes.c_int32),
            ('suspend_count', ctypes.c_int32),
        ]

    mach_task_basic_info = 20
    info_count = ctypes.sizeof(MachTaskBasicInfo) // ctypes.sizeof(ctypes.c_uint32)

    try:
        libc = ctypes.CDLL(None)
        mach_task_self = libc.mach_task_self
        mach_task_self.argtypes = []
        mach_task_self.restype = ctypes.c_uint32

        task_info = libc.task_info
        task_info.argtypes = [
            ctypes.c_uint32,
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        task_info.restype = ctypes.c_int

        task = mach_task_self()
    except Exception:  # noqa: BLE001
        return None

    def get_rss() -> int | None:
        info = MachTaskBasicInfo()
        count = ctypes.c_uint32(info_count)
        if task_info(task, mach_task_basic_info, ctypes.byref(info), ctypes.byref(count)) != 0:
            return None
        return int(info.resident_size)

    return get_rss


def _get_rss_bytes() -> int | None:
    global _DARWIN_RSS_FN
    global _DARWIN_RSS_INIT

    if sys.platform.startswith('linux'):
        rss = _get_linux_rss_bytes()
        if rss is not None:
            return rss

    if sys.platform == 'darwin':
        if not _DARWIN_RSS_INIT:
            _DARWIN_RSS_FN = _init_darwin_rss_fn()
            _DARWIN_RSS_INIT = True
        if _DARWIN_RSS_FN is not None:
            rss = _DARWIN_RSS_FN()
            if rss is not None:
                return rss

    try:
        ru = resource.getrusage(resource.RUSAGE_SELF)
        if getattr(sys, 'platform') == 'darwin':
            return int(ru.ru_maxrss)
        return int(ru.ru_maxrss) * 1024
    except Exception:  # noqa: BLE001
        return None


def _format_bytes(n: int, *, signed: bool = False) -> str:
    sign = ''
    if signed:
        sign = '+' if n >= 0 else '-'
    elif n < 0:
        sign = '-'

    val = float(abs(n))
    for unit in ('B', 'KiB', 'MiB', 'GiB', 'TiB'):
        if val < 1024.0 or unit == 'TiB':
            if unit == 'B':
                return f'{sign}{int(val)} {unit}'
            return f'{sign}{val:.2f} {unit}'
        val /= 1024.0

    return f'{sign}{val:.2f} TiB'


@register
class MemoryPlugin:
    _rss_before_key: ta.ClassVar[pytest.StashKey[int]] = pytest.StashKey[int]()

    def pytest_addoption(self, parser: pytest.Parser) -> None:
        group = parser.getgroup('terminal reporting', 'Reporting', after='general')
        group.addoption(
            '--memory',
            action='store',
            type=int,
            default=None,
            metavar='N',
            help='Show N tests with highest RSS memory increase after completion (N=0 for all, N<0 to disable)',
        )
        group.addoption(
            '--memory-min',
            action='store',
            type=float,
            default=None,
            metavar='MB',
            help=(
                'Minimal RSS memory increase in MiB for inclusion in memory report. '
                'Default: 1.0 (or 0.0 if -vv is given).'
            ),
        )

    @staticmethod
    def _is_enabled(config: pytest.Config) -> bool:
        memory = config.option.memory
        return memory is not None and memory >= 0

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_setup(self, item: pytest.Item) -> None:
        if not self._is_enabled(item.config):
            return
        rss = _get_rss_bytes()
        if rss is not None:
            item.stash[self._rss_before_key] = rss

    @pytest.hookimpl(wrapper=True)
    def pytest_runtest_makereport(
        self,
        item: pytest.Item,
        call: pytest.CallInfo[ta.Any],
    ) -> ta.Generator[None, pytest.TestReport, pytest.TestReport]:
        rep = yield
        if (
            call.when == 'teardown' and
            self._is_enabled(item.config) and
            (before := item.stash.get(self._rss_before_key, None)) is not None and
            (after := _get_rss_bytes()) is not None
        ):
            # Store as float (exact up to 2**53 bytes) to avoid an upstream execnet
            # bug where ints < -2**31 fail struct.pack('!i') during xdist serialization.
            rep.memory_before = float(before)  # type: ignore[attr-defined]
            rep.memory_after = float(after)  # type: ignore[attr-defined]
            rep.memory_delta = float(after - before)  # type: ignore[attr-defined]
        return rep

    def pytest_terminal_summary(self, terminalreporter: pytest.TerminalReporter) -> None:
        memory = terminalreporter.config.option.memory
        if memory is None or memory < 0:
            return

        memory_min = terminalreporter.config.option.memory_min
        verbose = terminalreporter.config.get_verbosity()
        if memory_min is None:
            memory_min = 1.0 if verbose < 2 else 0.0
        min_bytes = int(memory_min * _MIB)

        tr = terminalreporter
        mlist: list[pytest.TestReport] = []
        for replist in tr.stats.values():
            for rep in replist:
                if hasattr(rep, 'memory_delta'):
                    mlist.append(rep)
        if not mlist:
            return

        mlist.sort(key=lambda x: x.memory_delta, reverse=True)
        if not memory:
            tr.write_sep('=', 'highest memory increases')
        else:
            tr.write_sep('=', f'highest {memory} memory increases')
            mlist = mlist[:memory]

        for i, rep in enumerate(mlist):
            delta = int(rep.memory_delta)
            if delta < min_bytes:
                tr.write_line('')
                message = f'({len(mlist) - i} memory increases < {memory_min:g} MiB hidden.'
                if terminalreporter.config.option.memory_min is None:
                    message += '  Use -vv to show these memory increases.'
                message += ')'
                tr.write_line(message)
                break

            after = int(rep.memory_after)
            delta_s = _format_bytes(delta, signed=True)
            after_s = _format_bytes(after)
            worker = f'[{rep.node.gateway.id}] ' if hasattr(rep, 'node') else ''
            tr.write_line(f'{delta_s:>11} (rss {after_s:>10}) {worker}{rep.nodeid}')
