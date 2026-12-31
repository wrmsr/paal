"""
The amd64 JIT-proof: assemble functions with the fluent assembler, link them into one flat image with the in-memory
linker, map it executable, and actually call it via ctypes. Native x86-64 only; skips elsewhere.
"""
import ctypes as ct
import platform

import pytest

from ..arch.amd64.assembler import Amd64Assembler
from ..linking import Amd64Linker
from ..linking import link_module
from ..linking import resolve_fragment
from ..modules import Module
from ..relocations import SymbolRef
from ..symbols import SymbolBinding
from .tools.jit import map_executable


pytestmark = pytest.mark.skipif(
    platform.machine() not in ('x86_64', 'AMD64'),
    reason='amd64 JIT execution requires a native x86-64 host',
)


def test_leaf_add():
    a = Amd64Assembler()
    a.emit('movl', a.EDI, a.EAX)
    a.emit('addl', a.ESI, a.EAX)
    a.ret()
    code = a.finish().data

    exe = map_executable(code)
    try:
        fn = exe.cfunc(ct.c_int, ct.c_int, ct.c_int)
        assert fn(3, 4) == 7
        assert fn(-10, 100) == 90
    finally:
        exe.close()


def test_loop_sum_with_branch_relaxation():
    # int sum_to(int n): s=0; for(i=n;i>0;i--) s+=i; return s;  -> exercises label binding + a backward jcc
    a = Amd64Assembler()
    a.emit('xorl', a.EAX, a.EAX)            # s = 0
    a.emit('movl', a.EDI, a.ECX)            # i = n
    top = a.label('top')
    done = a.label('done')
    a.bind(top)
    a.emit('testl', a.ECX, a.ECX)
    a.emit('jle', done)                     # i <= 0 -> done
    a.emit('addl', a.ECX, a.EAX)            # s += i
    a.emit('subl', 1, a.ECX)               # i -= 1
    a.emit('jmp', top)
    a.bind(done)
    a.ret()
    code = a.finish().data

    exe = map_executable(code)
    try:
        fn = exe.cfunc(ct.c_int, ct.c_int)
        assert fn(0) == 0
        assert fn(1) == 1
        assert fn(5) == 15
        assert fn(100) == 5050
    finally:
        exe.close()


def test_intramodule_call_relocation():
    # two functions in one module; main calls helper via a PC32 relocation resolved by the in-memory linker
    helper = Amd64Assembler()
    helper.emit('movl', 41, helper.EAX)
    helper.ret()

    main = Amd64Assembler()
    main.push(main.RBX)                     # keep the stack 16-aligned across the call
    main.call(SymbolRef('helper'))
    main.emit('addl', 1, main.EAX)         # return helper()+1 = 42
    main.pop(main.RBX)
    main.ret()

    m = Module()
    m.place_fragment('helper', helper.finish())
    m.place_fragment('main', main.finish(), binding=SymbolBinding.GLOBAL)

    total = sum(s.size for s in m.sections)
    exe = map_executable(bytes(total))
    try:
        image = link_module(Amd64Linker(), m, base=exe.address)
        exe.write(image.data)
        fn = ct.CFUNCTYPE(ct.c_int)(image.address_of('main'))
        assert fn() == 42
    finally:
        exe.close()


def test_resolve_fragment_patches_abs64():
    from ..arch.amd64.relocationkinds import Amd64RelocationKind  # noqa: PLC0415
    from ..fragments import Fragment  # noqa: PLC0415
    from ..relocations import Relocation  # noqa: PLC0415

    frag = Fragment(b'\x00' * 8, (Relocation(0, Amd64RelocationKind.ABS64, 'target', 16),))
    out = resolve_fragment(Amd64Linker(), frag, base=0x1000, symbols={'target': 0xdead0000})
    assert int.from_bytes(out, 'little') == 0xdead0000 + 16


def test_sse2_f64_fma_and_horizontal_sum():
    # double fma2(const double *a, const double *b, double *c, double k):
    #   c[0..1] = a[0..1] * b[0..1] + k; return c[0] + c[1];
    from ..arch.amd64.operands import mem  # noqa: PLC0415

    a = Amd64Assembler()
    a.emit('movups', mem(base=a.RDI), a.XMM1)
    a.emit('movups', mem(base=a.RSI), a.XMM2)
    a.emit('unpcklpd', a.XMM0, a.XMM0)          # splat k into both f64 lanes
    a.emit('mulpd', a.XMM2, a.XMM1)
    a.emit('addpd', a.XMM0, a.XMM1)
    a.emit('movups', a.XMM1, mem(base=a.RDX))
    a.emit('movaps', a.XMM1, a.XMM0)
    a.emit('movhlps', a.XMM0, a.XMM15)
    a.emit('addsd', a.XMM15, a.XMM0)
    a.ret()

    exe = map_executable(a.finish().data)
    try:
        dbl_p = ct.POINTER(ct.c_double)
        fn = exe.cfunc(ct.c_double, dbl_p, dbl_p, dbl_p, ct.c_double)
        va = (ct.c_double * 2)(2.5, -4.0)
        vb = (ct.c_double * 2)(3.0, 1.5)
        vc = (ct.c_double * 2)(0.0, 0.0)
        res = fn(va, vb, vc, 1.25)
        assert vc[0] == 2.5 * 3.0 + 1.25
        assert vc[1] == -4.0 * 1.5 + 1.25
        assert res == vc[0] + vc[1]
    finally:
        exe.close()


def test_sse2_i64_xor_add_reduction():
    # int64_t xorsum2(const int64_t *a, const int64_t *b, int64_t bias):
    #   v = (a[0..1] ^ b[0..1]) + [bias, bias]; return v[0] + v[1];
    from ..arch.amd64.operands import mem  # noqa: PLC0415

    a = Amd64Assembler()
    a.emit('movups', mem(base=a.RDI), a.XMM0)
    a.emit('movups', mem(base=a.RSI), a.XMM1)
    a.emit('pxor', a.XMM1, a.XMM0)
    a.emit('movq', a.RDX, a.XMM2)
    a.emit('punpcklqdq', a.XMM2, a.XMM2)
    a.emit('paddq', a.XMM2, a.XMM0)
    a.emit('pshufd', 238, a.XMM0, a.XMM15)
    a.emit('paddq', a.XMM0, a.XMM15)
    a.emit('movq', a.XMM15, a.RAX)
    a.ret()

    exe = map_executable(a.finish().data)
    try:
        fn = exe.cfunc(ct.c_int64, ct.POINTER(ct.c_int64), ct.POINTER(ct.c_int64), ct.c_int64)
        va = (ct.c_int64 * 2)(0x123456789abcdef0, 0x0f0f0f0f0f0f0f0f)
        vb = (ct.c_int64 * 2)(0x00ff00ff00ff00ff, 0x0f0f0f0f0f0f0f00)
        bias = 100
        expected = ((va[0] ^ vb[0]) + bias) + ((va[1] ^ vb[1]) + bias)
        assert fn(va, vb, bias) == expected
    finally:
        exe.close()


def _has_cpu_flags(*needed: str) -> bool:
    try:
        with open('/proc/cpuinfo', encoding='utf-8') as f:
            for line in f:
                if line.startswith('flags'):
                    flags = set(line.split(':', 1)[1].split())
                    return all(flag in flags for flag in needed)
    except OSError:
        return False
    return False


@pytest.mark.skipif(not _has_cpu_flags('avx2', 'fma'), reason='host CPU lacks AVX2/FMA')
def test_avx2_f64_fma_and_horizontal_sum():
    # double fma4(const double *a, const double *b, double *c, double k):
    #   c[0..3] = a[0..3] * b[0..3] + k; return sum(c[0..3]);
    from ..arch.amd64.operands import mem  # noqa: PLC0415

    a = Amd64Assembler()
    a.emit('vmovupd', mem(base=a.RDI), a.YMM1)
    a.emit('vmovupd', mem(base=a.RSI), a.YMM2)
    a.emit('vbroadcastsd', a.XMM0, a.YMM0)
    a.emit('vfmadd213pd', a.YMM0, a.YMM2, a.YMM1)   # ymm1 = ymm1 * ymm2 + ymm0
    a.emit('vmovupd', a.YMM1, mem(base=a.RDX))
    a.emit('vextractf128', 1, a.YMM1, a.XMM3)
    a.emit('vaddpd', a.XMM3, a.XMM1, a.XMM0)
    a.emit('vunpckhpd', a.XMM0, a.XMM0, a.XMM3)
    a.emit('vaddsd', a.XMM3, a.XMM0, a.XMM0)
    a.emit('vzeroupper')
    a.ret()

    exe = map_executable(a.finish().data)
    try:
        dbl_p = ct.POINTER(ct.c_double)
        fn = exe.cfunc(ct.c_double, dbl_p, dbl_p, dbl_p, ct.c_double)
        va = (ct.c_double * 4)(1.5, -2.0, 3.25, 4.0)
        vb = (ct.c_double * 4)(2.0, 5.0, -4.0, 0.5)
        vc = (ct.c_double * 4)(0.0, 0.0, 0.0, 0.0)
        k = 1.25
        res = fn(va, vb, vc, k)
        expected = [va[i] * vb[i] + k for i in range(4)]
        assert list(vc) == expected
        assert res == sum(expected)
    finally:
        exe.close()


@pytest.mark.skipif(not _has_cpu_flags('avx2'), reason='host CPU lacks AVX2')
def test_avx2_i32_mul_add_reduction():
    # int32_t dot8_bias(const int32_t *a, const int32_t *b, int32_t bias):
    #   return sum_i(a[i] * b[i] + bias) for i in 0..7
    from ..arch.amd64.operands import mem  # noqa: PLC0415

    a = Amd64Assembler()
    a.emit('vmovdqu', mem(base=a.RDI), a.YMM0)
    a.emit('vmovdqu', mem(base=a.RSI), a.YMM1)
    a.emit('vpmulld', a.YMM1, a.YMM0, a.YMM0)
    a.emit('vmovd', a.EDX, a.XMM2)
    a.emit('vpbroadcastd', a.XMM2, a.YMM2)
    a.emit('vpaddd', a.YMM2, a.YMM0, a.YMM0)
    a.emit('vextracti128', 1, a.YMM0, a.XMM1)
    a.emit('vpaddd', a.XMM1, a.XMM0, a.XMM0)
    a.emit('vpshufd', 0x4e, a.XMM0, a.XMM1)
    a.emit('vpaddd', a.XMM1, a.XMM0, a.XMM0)
    a.emit('vpshufd', 0xb1, a.XMM0, a.XMM1)
    a.emit('vpaddd', a.XMM1, a.XMM0, a.XMM0)
    a.emit('vmovd', a.XMM0, a.EAX)
    a.emit('vzeroupper')
    a.ret()

    exe = map_executable(a.finish().data)
    try:
        i32_p = ct.POINTER(ct.c_int32)
        fn = exe.cfunc(ct.c_int32, i32_p, i32_p, ct.c_int32)
        va = (ct.c_int32 * 8)(1, -2, 3, -4, 5, 6, -7, 8)
        vb = (ct.c_int32 * 8)(10, 20, -30, 40, 50, -60, 70, 80)
        bias = 7
        expected = sum(va[i] * vb[i] + bias for i in range(8))
        assert fn(va, vb, bias) == expected
    finally:
        exe.close()


@pytest.mark.skipif(not _has_cpu_flags('avx2'), reason='host CPU lacks AVX2')
def test_avx2_u8_search_movemask():
    # uint32_t find_byte32(const uint8_t *buf, uint32_t needle):
    #   returns 32-bit bitmask where bit i is 1 iff buf[i] == (needle & 0xff)
    from ..arch.amd64.operands import mem  # noqa: PLC0415

    a = Amd64Assembler()
    a.emit('vmovdqu', mem(base=a.RDI), a.YMM0)
    a.emit('vmovd', a.ESI, a.XMM1)
    a.emit('vpbroadcastb', a.XMM1, a.YMM1)
    a.emit('vpcmpeqb', a.YMM1, a.YMM0, a.YMM0)
    a.emit('vpmovmskb', a.YMM0, a.EAX)
    a.emit('vzeroupper')
    a.ret()

    exe = map_executable(a.finish().data)
    try:
        fn = exe.cfunc(ct.c_uint32, ct.c_char_p, ct.c_uint32)
        buf = bytes([ord('a') if i in (0, 5, 17, 31) else ord('x') for i in range(32)])
        assert fn(buf, ord('a')) == ((1 << 0) | (1 << 5) | (1 << 17) | (1 << 31))
        assert fn(buf, ord('z')) == 0
    finally:
        exe.close()


@pytest.mark.skipif(not _has_cpu_flags('avx2'), reason='host CPU lacks AVX2')
def test_avx2_16bit_widen_pmaddwd_and_psrldq():
    # int32_t dot16_u8(const uint8_t *a, const uint8_t *b):
    #   vpmovzxbw (16xu8 -> 16xu16) + vpmaddwd (16xi16 -> 8xi32) + vextracti128 + vpsrldq reduction
    from ..arch.amd64.operands import mem  # noqa: PLC0415

    a = Amd64Assembler()
    a.emit('vpmovzxbw', mem(base=a.RDI), a.YMM0)
    a.emit('vpmovzxbw', mem(base=a.RSI), a.YMM1)
    a.emit('vpmaddwd', a.YMM1, a.YMM0, a.YMM0)
    a.emit('vextracti128', 1, a.YMM0, a.XMM1)
    a.emit('vpaddd', a.XMM1, a.XMM0, a.XMM0)
    a.emit('vpsrldq', 8, a.XMM0, a.XMM1)
    a.emit('vpaddd', a.XMM1, a.XMM0, a.XMM0)
    a.emit('vpsrldq', 4, a.XMM0, a.XMM1)
    a.emit('vpaddd', a.XMM1, a.XMM0, a.XMM0)
    a.emit('vmovd', a.XMM0, a.EAX)
    a.emit('vzeroupper')
    a.ret()

    exe = map_executable(a.finish().data)
    try:
        fn = exe.cfunc(ct.c_int32, ct.c_char_p, ct.c_char_p)
        va = bytes(range(1, 17))
        vb = bytes(range(16, 0, -1))
        assert fn(va, vb) == sum(x * y for x, y in zip(va, vb))
    finally:
        exe.close()


@pytest.mark.skipif(not _has_cpu_flags('avx2'), reason='host CPU lacks AVX2')
def test_avx2_psadbw_and_roundpd():
    # double sad_plus_floors(const uint8_t *a, const uint8_t *b, const double *d4):
    #   returns sum_i |a[i] - b[i]| (i=0..31 via vpsadbw) + sum_j floor(d4[j]) (via vroundpd $1)
    from ..arch.amd64.operands import mem  # noqa: PLC0415

    a = Amd64Assembler()
    a.emit('vmovdqu', mem(base=a.RDI), a.YMM0)
    a.emit('vmovdqu', mem(base=a.RSI), a.YMM1)
    a.emit('vpsadbw', a.YMM1, a.YMM0, a.YMM0)
    a.emit('vextracti128', 1, a.YMM0, a.XMM1)
    a.emit('vpaddq', a.XMM1, a.XMM0, a.XMM0)
    a.emit('vpsrldq', 8, a.XMM0, a.XMM1)
    a.emit('vpaddq', a.XMM1, a.XMM0, a.XMM0)
    a.emit('vmovq', a.XMM0, a.RAX)
    a.emit('cvtsi2sdq', a.RAX, a.XMM2)

    a.emit('vmovupd', mem(base=a.RDX), a.YMM3)
    a.emit('vroundpd', 1, a.YMM3, a.YMM3)           # floor (imm8 = 1)
    a.emit('vextractf128', 1, a.YMM3, a.XMM4)
    a.emit('vaddpd', a.XMM4, a.XMM3, a.XMM0)
    a.emit('vunpckhpd', a.XMM0, a.XMM0, a.XMM4)
    a.emit('vaddsd', a.XMM4, a.XMM0, a.XMM0)
    a.emit('vaddsd', a.XMM2, a.XMM0, a.XMM0)
    a.emit('vzeroupper')
    a.ret()

    exe = map_executable(a.finish().data)
    try:
        fn = exe.cfunc(ct.c_double, ct.c_char_p, ct.c_char_p, ct.POINTER(ct.c_double))
        va = bytes([(i * 7) & 0xff for i in range(32)])
        vb = bytes([(i * 3 + 5) & 0xff for i in range(32)])
        vd = (ct.c_double * 4)(1.9, -2.1, 3.5, -0.25)
        expected = sum(abs(x - y) for x, y in zip(va, vb)) + (1.0 - 3.0 + 3.0 - 1.0)
        assert fn(va, vb, vd) == expected
    finally:
        exe.close()
