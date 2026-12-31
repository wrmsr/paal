"""
arm64 end-to-end proof under qemu-user: assemble a no-libc program with the fluent assembler, run it, and assert on
its exit status. Skips cleanly when the cross linker / qemu are absent. This exercises the arm64 encoder, label
binding, and branch patching on a real (emulated) CPU.
"""
import pytest

from ..arch.arm64.assembler import Arm64Assembler
from .tools.qemu import have_arm64_runner
from .tools.qemu import run_arm64_blob


pytestmark = pytest.mark.skipif(not have_arm64_runner(), reason='arm64 cross-ld + qemu-aarch64 required')


def test_exit_status():
    a = Arm64Assembler()
    a.mov_imm(a.X0, 42)
    a.mov_imm(a.X8, 93)                 # exit
    a.put_bytes((0xd4000001).to_bytes(4, 'little'))  # svc #0
    rc = run_arm64_blob(a.finish().data)
    assert rc == 42


def test_loop_countdown_exit():
    # x0 = sum(1..4) = 10, computed with a backward branch, then exit(x0)
    a = Arm64Assembler()
    a.mov_imm(a.X0, 0)                  # acc
    a.mov_imm(a.X1, 4)                  # i
    top = a.label('top')
    done = a.label('done')
    a.bind(top)
    a.emit('cbz', a.X1, done)
    a.emit('add', a.X0, a.X0, a.X1)
    a.emit('sub', a.X1, a.X1, 1)
    a.emit('b', top)
    a.bind(done)
    a.mov_imm(a.X8, 93)
    a.put_bytes((0xd4000001).to_bytes(4, 'little'))  # svc #0
    rc = run_arm64_blob(a.finish().data)
    assert rc == 10
