# ruff: noqa: I001
# flake8: noqa: E402
import sys as _sys
import sysconfig as _sysconfig

from .__about__ import __python_version__


if _sys.version_info[:3] != __python_version__:
    raise ImportError(
        f'{__name__} requires exactly Python version {__python_version__}, got version {_sys.version_info[:3]}',
    )

if _sys.implementation.name != 'cpython':
    raise ImportError(f'{__name__} requires CPython, got {_sys.implementation.name}')

if _sysconfig.get_config_var('Py_GIL_DISABLED') != 1:
    raise ImportError(f'{__name__} requires the freethreaded build of CPython')


##


lazy from .api import (
    code_arena_stats,
    disable_code,
    enqueue_compile_request,
    get_build_info,
    get_code_info,
    get_code_state,
    get_compile_failure,
    get_compiled_metadata,
    install,
    install_from_config,
    is_compiled,
    is_installed,
    reclaim_code_memory,
    shutdown,
    take_compile_request,
    uninstall,
)

lazy from .codeinfo import (
    CodeInfo,
)

lazy from .compiler import (
    CompileFailure,
)

lazy from .config import (
    SELF_ACCEL_MODES,
    CodeReclaimConfig,
    Config,
    DebugConfig,
    InstallConfig,
    MemoryModel,
    SelfAccelMode,
    VaultConfig,
    is_installed_release,
)

lazy from .marks import (
    CompileMarks,
    compile_under_instrumentation,
)
