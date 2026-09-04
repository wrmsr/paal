"""
Self-hosting: point the JIT at paal's own dependencies. The code paal is *made of* - pyasm/pyqbe doing bit-twiddling
through boxed integers - is exactly the long-running-hot-loop genre it targets, so it should be able to compile and
correctly run its own internals. This is a deliberately early flag; broader self-coverage grows as op support does.

Targets are real functions from pyasm (the ARM64 immediate encoders - pure integer bit manipulation). Reference results
are computed on the interpreter *before* install, then compared against the jitted results. If a target ever stops
compiling (a dependency starts using an opcode the baseline doesn't cover yet), that is a genuine coverage-regression
signal worth surfacing.
"""
import pytest

from .. import install
from .. import shutdown
from ..testing import native_backend as _native
from ..testing import wait_compiled as _wait


_BITS = [
    0x5555555555555555, 0xF0F0F0F0F0F0F0F0, 0xFF, 0x1, 0x3, 0xFFFFFFFF,
    0x0, 123, 0xAAAA, 0x7, 0xFFFF0000, 0xFEDCBA98, 0x8001, 0xFFFFFFFFFFFFFFFF,
]


def test_jits_its_own_pyasm_bit_twiddlers() -> None:
    if not _native():
        pytest.skip('no native backend for this arch')

    from ..pyasm.arm64.immediates import encode_logical_immediate  # noqa: PLC0415

    # reference on the interpreter, before the JIT is installed
    reference = {}
    for v in _BITS:
        for width in (64, 32):
            if v < (1 << width):
                reference[(v, width)] = encode_logical_immediate(v, width=width)

    install(threshold=1)
    try:
        encode_logical_immediate(0xFF, width=64)  # warm past the threshold
        state = _wait(encode_logical_immediate)
        assert state == 'READY', f'paal could no longer compile its own encode_logical_immediate ({state})'

        # every jitted result matches the interpreter's - paal running correctly on paal's own bit-twiddling
        for (v, width), expected in reference.items():
            assert encode_logical_immediate(v, width=width) == expected, (hex(v), width)
    finally:
        shutdown()
