import types

from . import _rt
from .codeinfo import CodeInfo
from .runtime import shutdown_runtime
from .runtime import start_runtime


##


def _as_code(obj: object) -> types.CodeType:
    if isinstance(obj, types.CodeType):
        return obj

    code = getattr(obj, '__code__', None)
    if isinstance(code, types.CodeType):
        return code

    raise TypeError('expected a code object or function-like object with __code__')


##


def get_build_info() -> dict[str, object]:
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


def get_code_state(obj: object) -> dict[str, object]:
    return _rt.get_code_state(_as_code(obj))


def get_code_info(obj: object) -> CodeInfo:
    return CodeInfo.from_raw(_rt.get_code_info(_as_code(obj)))


def disable_code(obj: object) -> None:
    _rt.disable_code(_as_code(obj))


def take_compile_request(*, timeout: float | None = None) -> types.CodeType | None:
    return _rt.take_compile_request(timeout=timeout)


def enqueue_compile_request(obj: object) -> bool:
    return _rt.enqueue_compile_request(_as_code(obj))
