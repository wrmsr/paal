"""
Test-only executable-memory helper: map bytes executable and hand back a ctypes callable. Linux/amd64 only (the
sandbox's native arch); other platforms skip. This is the mock-free proof that pyasm's output really runs.
"""
import ctypes
import mmap

import pytest


##


class ExecutableCode:
    def __init__(self, code: bytes) -> None:
        super().__init__()

        self._size = len(code)
        self._mmap = mmap.mmap(-1, len(code), prot=mmap.PROT_READ | mmap.PROT_WRITE | mmap.PROT_EXEC)
        self._mmap.write(code)
        self._addr = ctypes.addressof(ctypes.c_char.from_buffer(self._mmap))

    @property
    def address(self) -> int:
        return self._addr

    def write(self, data: bytes, offset: int = 0) -> None:
        self._mmap.seek(offset)
        self._mmap.write(data)

    def cfunc(self, restype, *argtypes):  # noqa: ANN001
        proto = ctypes.CFUNCTYPE(restype, *argtypes)
        return proto(self._addr)

    def close(self) -> None:
        self._mmap.close()


def map_executable(code: bytes) -> ExecutableCode:
    if not hasattr(mmap, 'PROT_EXEC'):
        pytest.skip('no PROT_EXEC on this platform')
    return ExecutableCode(code)
