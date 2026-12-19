import inspect
import shlex
import sys


##


def is_debugger_attached() -> bool:
    if sys.gettrace() is not None:
        return True

    if sys.monitoring.get_tool(sys.monitoring.DEBUGGER_ID) is not None:
        return True

    return any(frame[1].endswith(('pydevd.py', 'pydevd_runpy.py')) for frame in inspect.stack())


##


_SUBPROCESS_SHELL_WRAP_EXECS = False


def shell_wrap_exec(*cmd: str) -> tuple[str, ...]:
    return ('sh', '-c', ' '.join(map(shlex.quote, cmd)))


def maybe_shell_wrap_exec(*cmd: str) -> tuple[str, ...]:
    if _SUBPROCESS_SHELL_WRAP_EXECS or is_debugger_attached():
        return shell_wrap_exec(*cmd)
    else:
        return cmd
