import types
import typing as ta

from . import _rt
from .codeinfo import CodeInfo
from .compiler import CompileFailure
from .runtime import get_runtime_compile_failure
from .runtime import get_runtime_compiled_metadata
from .runtime import shutdown_runtime
from .runtime import start_runtime


##


def _as_code(obj: ta.Any) -> types.CodeType:
    if isinstance(obj, types.CodeType):
        return obj

    code = getattr(obj, '__code__', None)
    if isinstance(code, types.CodeType):
        return code

    raise TypeError('expected a code object or function-like object with __code__')


##


def get_build_info() -> dict[str, ta.Any]:
    return _rt.get_build_info()


def install(*, threshold: int = 10) -> None:
    _rt.install(threshold=threshold)
    start_runtime()


def uninstall() -> None:
    _rt.uninstall()


def shutdown() -> None:
    shutdown_runtime()
    uninstall()


def is_installed() -> bool:
    return _rt.is_installed()


def get_code_state(obj: ta.Any) -> dict[str, ta.Any]:
    return _rt.get_code_state(_as_code(obj))


def get_compile_failure(obj: ta.Any) -> CompileFailure | None:
    return get_runtime_compile_failure(_as_code(obj))


def get_compiled_metadata(obj: ta.Any) -> ta.Mapping[str, ta.Any] | None:
    return get_runtime_compiled_metadata(_as_code(obj))


def is_compiled(obj: ta.Any) -> bool:
    return get_code_state(obj)['state'] == 'READY'


def get_code_info(obj: ta.Any) -> CodeInfo:
    return CodeInfo.from_raw(_rt.get_code_info(_as_code(obj)))


def disable_code(obj: ta.Any) -> None:
    _rt.disable_code(_as_code(obj))


def take_compile_request(*, timeout: float | None = None) -> types.CodeType | None:
    return _rt.take_compile_request(timeout=timeout)


def enqueue_compile_request(obj: ta.Any) -> bool:
    return _rt.enqueue_compile_request(_as_code(obj))
