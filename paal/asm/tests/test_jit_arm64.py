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


def test_neon_64bit_vector_ops_exit():
    # Exercise 64-bit NEON broadcast, lane insert/extract, stack q spill/reload, 2d add/sub, 16b eor/mov, & faddp:
    #   v0 = [10, 20], v1 = [7, 7], v2 = (v0 + v1) = [17, 27]
    #   spill/reload v2 via sp, v3 = v2 ^ [3, 3] = [18, 24] -> horizontal sum = 42
    from ..arch.arm64.operands import Arm64MemOffset  # noqa: PLC0415
    from ..arch.arm64.operands import Arm64VecElem  # noqa: PLC0415
    from ..arch.arm64.operands import Arm64VecElemKind  # noqa: PLC0415

    a = Arm64Assembler()
    a.emit('sub', a.SP, a.SP, 16)
    a.mov_imm(a.X1, 10)
    a.mov_imm(a.X2, 20)
    a.emit('mov', Arm64VecElem(0, Arm64VecElemKind.D, 0), a.X1)
    a.emit('mov', Arm64VecElem(0, Arm64VecElemKind.D, 1), a.X2)
    a.mov_imm(a.X3, 7)
    a.emit('dup', a.V1_2D, a.X3)
    a.emit('add', a.V2_2D, a.V0_2D, a.V1_2D)
    a.emit('str', a.Q2, Arm64MemOffset(a.SP, 0))
    a.emit('ldr', a.Q4, Arm64MemOffset(a.SP, 0))
    a.mov_imm(a.X4, 3)
    a.emit('dup', a.V5_2D, a.X4)
    a.emit('eor', a.V6_16B, a.V4_16B, a.V5_16B)
    a.emit('mov', a.V7_16B, a.V6_16B)
    a.emit('mov', a.X0, Arm64VecElem(7, Arm64VecElemKind.D, 0))
    a.emit('mov', a.X17, Arm64VecElem(7, Arm64VecElemKind.D, 1))
    a.emit('add', a.X0, a.X0, a.X17)
    a.emit('add', a.SP, a.SP, 16)
    a.mov_imm(a.X8, 93)
    a.put_bytes((0xd4000001).to_bytes(4, 'little'))  # svc #0
    rc = run_arm64_blob(a.finish().data)
    assert rc == ((10 + 7) ^ 3) + ((20 + 7) ^ 3)  # 18 + 24 == 42


def test_neon_f64_faddp_exit():
    # f64 vector multiply-add + faddp reduction under qemu-aarch64:
    #   [3.0, 5.0] * [4.0, 6.0] + [2.0, 2.0] = [14.0, 32.0] -> faddp = 46.0 -> fcvtzs -> exit(46)
    import struct  # noqa: PLC0415

    from ..arch.arm64.operands import Arm64VecElem  # noqa: PLC0415
    from ..arch.arm64.operands import Arm64VecElemKind  # noqa: PLC0415

    def _f64(val: float) -> int:
        return struct.unpack('<Q', struct.pack('<d', val))[0]

    a = Arm64Assembler()
    a.mov_imm(a.X1, _f64(3.0))
    a.mov_imm(a.X2, _f64(5.0))
    a.emit('mov', Arm64VecElem(0, Arm64VecElemKind.D, 0), a.X1)
    a.emit('mov', Arm64VecElem(0, Arm64VecElemKind.D, 1), a.X2)
    a.mov_imm(a.X1, _f64(4.0))
    a.mov_imm(a.X2, _f64(6.0))
    a.emit('mov', Arm64VecElem(1, Arm64VecElemKind.D, 0), a.X1)
    a.emit('mov', Arm64VecElem(1, Arm64VecElemKind.D, 1), a.X2)
    a.mov_imm(a.X3, _f64(2.0))
    a.emit('fmov', a.D2, a.X3)
    a.emit('dup', a.V2_2D, Arm64VecElem(2, Arm64VecElemKind.D, 0))
    a.emit('fmul', a.V3_2D, a.V0_2D, a.V1_2D)
    a.emit('fadd', a.V3_2D, a.V3_2D, a.V2_2D)
    a.emit('faddp', a.D4, a.V3_2D)
    a.emit('fcvtzs', a.X0, a.D4)
    a.mov_imm(a.X8, 93)
    a.put_bytes((0xd4000001).to_bytes(4, 'little'))  # svc #0
    rc = run_arm64_blob(a.finish().data)
    assert rc == 46
