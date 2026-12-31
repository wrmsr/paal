"""Alignment pieces must not keep their assembler alive through a padding callback."""
import gc
import weakref

import pytest

from ..arch.amd64.assembler import Amd64Assembler
from ..arch.arm64.assembler import Arm64Assembler


@pytest.mark.parametrize('factory', [Amd64Assembler, Arm64Assembler])
def test_alignment_does_not_form_an_assembler_cycle(factory):
    enabled = gc.isenabled()
    gc.disable()
    try:
        asm = factory()
        ref = weakref.ref(asm)
        asm.align(16)
        asm.nop()
        asm.align(32)
        fragment = asm.finish()
        del asm
        assert ref() is None
        assert len(fragment.data) == 32
    finally:
        if enabled:
            gc.enable()
