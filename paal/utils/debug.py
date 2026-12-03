import inspect
import shlex

from .cached import cached_nullary


##


@cached_nullary
def is_debugger_attached() -> bool:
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
