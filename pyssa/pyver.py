import sys

from .errors import UnsupportedPythonVersionError


##


EXPECTED_VERSION: tuple[int, int, int] = (3, 14, 5)


def check_python_version() -> None:
    current = sys.version_info[:3]
    if current != EXPECTED_VERSION:
        msg = f'pyssa currently supports CPython {EXPECTED_VERSION!r} only, got {current!r}'
        raise UnsupportedPythonVersionError(msg)
