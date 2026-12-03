import platform as _platform
import sys as _sys

from .__about__ import __python_version__


if _sys.version_info[:3] != __python_version__:
    raise ImportError(f'paal requires exactly Python version {__python_version__}, got version {_sys.version_info[:3]}')

if _platform.python_implementation() != 'CPython':
    raise ImportError(f'paal requires CPython, got {_platform.python_implementation()}')


##


from .api import (
    disable_code,
    enqueue_compile_request,
    get_build_info,
    get_compile_failure,
    get_compiled_metadata,
    get_code_info,
    get_code_state,
    install,
    is_compiled,
    is_installed,
    shutdown,
    take_compile_request,
    uninstall,
)

from .codeinfo import (
    CodeInfo,
)

from .compiler import (
    CompileFailure,
)

from .marks import (
    CompileMarks,
    compile_under_instrumentation,
)
