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


def test_neon_32bit_i32_and_f32_exit():
    # 4x32-bit integer (mul + shl + addv) and 4x32-bit float (scvtf + faddp v.4s + faddp s, v.2s):
    #   v0 = [2, 3, 4, 5]
    #   int part: sum(([2,3,4,5] * 3) << 1) = (6 + 9 + 12 + 15) * 2 = 84
    #   f32 part: sum([2.0, 3.0, 4.0, 5.0]) = 14.0 -> 14
    #   exit(84 + 14) == 98
    from ..arch.arm64.operands import Arm64VecElem  # noqa: PLC0415
    from ..arch.arm64.operands import Arm64VecElemKind  # noqa: PLC0415

    a = Arm64Assembler()
    for lane, val in enumerate((2, 3, 4, 5)):
        a.mov_imm(a.W1, val)
        a.emit('mov', Arm64VecElem(0, Arm64VecElemKind.S, lane), a.W1)
    a.mov_imm(a.W2, 3)
    a.emit('dup', a.V1_4S, a.W2)
    a.emit('mul', a.V2_4S, a.V0_4S, a.V1_4S)
    a.emit('shl', a.V2_4S, a.V2_4S, 1)
    a.emit('addv', a.S3, a.V2_4S)
    a.emit('fmov', a.W4, a.S3)

    a.emit('scvtf', a.V5_4S, a.V0_4S)
    a.emit('faddp', a.V5_4S, a.V5_4S, a.V5_4S)
    a.emit('faddp', a.S6, a.V5_2S)
    a.emit('fcvtzs', a.W5, a.S6)

    a.emit('add', a.W0, a.W4, a.W5)
    a.mov_imm(a.X8, 93)
    a.put_bytes((0xd4000001).to_bytes(4, 'little'))  # svc #0
    rc = run_arm64_blob(a.finish().data)
    assert rc == 98


def test_neon_8bit_cnt_cmeq_addv_exit():
    # 16x8-bit NEON: dup 0x0f -> cnt (16 bytes of 4) -> override lane 3 to 9 -> cmeq against 4
    #   -> ushr #7 (15 ones, 1 zero) -> addv b (15) + uaddlv h on v1 (15*4 + 9 = 69) -> exit(84)
    from ..arch.arm64.operands import Arm64VecElem  # noqa: PLC0415
    from ..arch.arm64.operands import Arm64VecElemKind  # noqa: PLC0415

    a = Arm64Assembler()
    a.mov_imm(a.W1, 0x0f)
    a.emit('dup', a.V0_16B, a.W1)
    a.emit('cnt', a.V1_16B, a.V0_16B)
    a.mov_imm(a.W2, 9)
    a.emit('mov', Arm64VecElem(1, Arm64VecElemKind.B, 3), a.W2)
    a.mov_imm(a.W3, 4)
    a.emit('dup', a.V2_16B, a.W3)
    a.emit('cmeq', a.V3_16B, a.V1_16B, a.V2_16B)
    a.emit('ushr', a.V3_16B, a.V3_16B, 7)
    a.emit('addv', a.B4, a.V3_16B)
    a.emit('umov', a.W0, Arm64VecElem(4, Arm64VecElemKind.B, 0))
    a.emit('uaddlv', a.H5, a.V1_16B)
    a.emit('fmov', a.W6, a.S5)
    a.emit('add', a.W0, a.W0, a.W6)
    a.mov_imm(a.X8, 93)
    a.put_bytes((0xd4000001).to_bytes(4, 'little'))  # svc #0
    rc = run_arm64_blob(a.finish().data)
    assert rc == 15 + (15 * 4 + 9)  # 84


def test_neon_16bit_widen_narrow_and_movi_exit():
    # Exercises movi (shifted & unshifted), v.8h add, uqxtn/sqxtn saturating narrow, uxtl widen, & .h/.b umov:
    #   v1.8h = [256, ...], v2.8h = [4, ...] -> v3.8h = [260, ...]
    #   uqxtn -> 255, uxtl -> 255; sqxtn -> 127; exit(255 - 127) == 128
    from ..arch.arm64.operands import Arm64ShiftedImmediate  # noqa: PLC0415
    from ..arch.arm64.operands import Arm64VecElem  # noqa: PLC0415
    from ..arch.arm64.operands import Arm64VecElemKind  # noqa: PLC0415

    a = Arm64Assembler()
    a.emit('movi', a.V0_16B, 0)
    a.emit('movi', a.V1_8H, Arm64ShiftedImmediate(1, 8))   # 0x0100 == 256 per lane
    a.emit('movi', a.V2_8H, 4)
    a.emit('add', a.V3_8H, a.V1_8H, a.V2_8H)               # 260 per lane
    a.emit('uqxtn', a.V4_8B, a.V3_8H)                      # saturates unsigned -> 255
    a.emit('uxtl', a.V5_8H, a.V4_8B)                       # widens back -> 255
    a.emit('umov', a.W1, Arm64VecElem(5, Arm64VecElemKind.H, 0))
    a.emit('sqxtn', a.V6_8B, a.V3_8H)                      # saturates signed -> 127
    a.emit('umov', a.W2, Arm64VecElem(6, Arm64VecElemKind.B, 0))
    a.emit('sub', a.W0, a.W1, a.W2)
    a.mov_imm(a.X8, 93)
    a.put_bytes((0xd4000001).to_bytes(4, 'little'))  # svc #0
    rc = run_arm64_blob(a.finish().data)
    assert rc == 128


def test_neon_tbl_fcvtl_and_frintm_exit():
    # Exercises tbl 2-register table lookup ({v0.16b, v1.16b}), fcvtl (v.2s -> v.2d), & frintm (floor):
    #   table v0 = [10,10,...], v1 = [40,40,...] (with v1.b[2] = 77)
    #   lookup index 18 -> v1.b[2] == 77
    #   fcvtl + frintm on [5.9f, -2.1f] -> [5.0, -3.0] -> faddp = 2.0 -> exit(77 + 2) == 79
    import struct  # noqa: PLC0415

    from ..arch.arm64.operands import Arm64VecElem  # noqa: PLC0415
    from ..arch.arm64.operands import Arm64VecElemKind  # noqa: PLC0415
    from ..arch.arm64.operands import Arm64VecRegList  # noqa: PLC0415
    from ..arch.arm64.registers import Arm64RegisterKind  # noqa: PLC0415

    def _f32(val: float) -> int:
        return struct.unpack('<I', struct.pack('<f', val))[0]

    a = Arm64Assembler()
    a.emit('movi', a.V0_16B, 10)
    a.emit('movi', a.V1_16B, 40)
    a.mov_imm(a.W1, 77)
    a.emit('mov', Arm64VecElem(1, Arm64VecElemKind.B, 2), a.W1)
    a.emit('movi', a.V2_16B, 18)                           # byte index 18 -> second reg (v1), lane 2
    a.emit('tbl', a.V3_16B, Arm64VecRegList(0, 2, Arm64RegisterKind.V16B), a.V2_16B)
    a.emit('umov', a.W4, Arm64VecElem(3, Arm64VecElemKind.B, 0))

    a.mov_imm(a.W5, _f32(5.9))
    a.mov_imm(a.W6, _f32(-2.1))
    a.emit('mov', Arm64VecElem(4, Arm64VecElemKind.S, 0), a.W5)
    a.emit('mov', Arm64VecElem(4, Arm64VecElemKind.S, 1), a.W6)
    a.emit('fcvtl', a.V5_2D, a.V4_2S)
    a.emit('frintm', a.V5_2D, a.V5_2D)
    a.emit('faddp', a.D6, a.V5_2D)
    a.emit('fcvtzs', a.W5, a.D6)

    a.emit('add', a.W0, a.W4, a.W5)
    a.mov_imm(a.X8, 93)
    a.put_bytes((0xd4000001).to_bytes(4, 'little'))  # svc #0
    rc = run_arm64_blob(a.finish().data)
    assert rc == 79
