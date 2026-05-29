import types

from . import _rt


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


def install() -> None:
    _rt.install()


def uninstall() -> None:
    _rt.uninstall()


def is_installed() -> bool:
    return _rt.is_installed()


def get_code_state(obj: object) -> dict[str, object]:
    return _rt.get_code_state(_as_code(obj))


def disable_code(obj: object) -> None:
    _rt.disable_code(_as_code(obj))
