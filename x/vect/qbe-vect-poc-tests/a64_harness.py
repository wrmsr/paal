#!/usr/bin/env python3
"""Differential test of QBE's arm64 output under the Unicorn CPU emulator.

Loads a statically linked aarch64 ELF holding every test function twice
(vectorized `f` and unvectorized `f_ref`), runs both on identical memory
images with identical arguments, and compares memory and return values.
"""
import struct, sys, random
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn.arm64_const import *

elf_path = sys.argv[1]
fast = len(sys.argv) > 2 and sys.argv[2] == "fast"

N, PAD = 80, 16
SZ = N + 2 * PAD
IMG, IMGSZ = 0x10000000, 3 * SZ * 8
STACK, STACKSZ = 0x20000000, 0x10000
STOP = 0x30000000

uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
uc.reg_write(UC_ARM64_REG_CPACR_EL1, 3 << 20)      # enable fp/simd
syms = {}
with open(elf_path, "rb") as f:
    elf = ELFFile(f)
    for seg in elf.iter_segments():
        if seg["p_type"] != "PT_LOAD":
            continue
        lo = seg["p_vaddr"] & ~0xfff
        hi = (seg["p_vaddr"] + seg["p_memsz"] + 0xfff) & ~0xfff
        try:
            uc.mem_map(lo, hi - lo)
        except Exception:
            pass                                   # page shared with previous segment
        uc.mem_write(seg["p_vaddr"], seg.data())
    for s in elf.get_section_by_name(".symtab").iter_symbols():
        syms[s.name] = s["st_value"]
uc.mem_map(IMG, (IMGSZ + 0xfff) & ~0xfff)
uc.mem_map(STACK, STACKSZ)
uc.mem_map(STOP, 0x1000)

XR = [UC_ARM64_REG_X0 + i for i in range(8)]
VR = [UC_ARM64_REG_V0 + i for i in range(8)]

def call(name, ints, dbls, image):
    uc.mem_write(IMG, image)
    for r, v in zip(XR, ints):
        uc.reg_write(r, v & (2**64 - 1))
    for r, v in zip(VR, dbls):
        uc.reg_write(r, struct.unpack("<Q", struct.pack("<d", v))[0])
    uc.reg_write(UC_ARM64_REG_SP, STACK + STACKSZ - 256)
    uc.reg_write(UC_ARM64_REG_X30, STOP)
    uc.emu_start(syms[name], STOP)
    x0 = uc.reg_read(UC_ARM64_REG_X0)
    d0 = uc.reg_read(UC_ARM64_REG_V0) & (2**64 - 1)
    return bytes(uc.mem_read(IMG, IMGSZ)), x0, d0

rng = random.Random(1234)
def image(isd):
    if isd:
        vals = [rng.randrange(-1000, 1001) / 8.0 + 1.5 for _ in range(3 * SZ)]
        return struct.pack("<%dd" % len(vals), *vals)
    return bytes(rng.getrandbits(8) for _ in range(IMGSZ))

offs = [(0, SZ, 2*SZ), (0, 0, 2*SZ), (0, SZ, 0), (0, SZ, 1), (1, SZ, 0),
        (0, 2, 1), (2, 0, 1), (0, 3, 5), (5, 3, 0), (0, 1, 2), (2, 1, 0), (0, 0, 0)]
runs = fails = 0
def check(name, ints, dbls, isd, ret=None):
    global runs, fails
    img = image(isd)
    m1, x1, d1 = call(name, ints, dbls, img)
    m2, x2, d2 = call(name + "_ref", ints, dbls, img)
    ok = m1 == m2
    if ret == "l":
        ok = ok and x1 == x2
    if ret == "d":
        if fast:
            a, b = (struct.unpack("<d", struct.pack("<Q", v))[0] for v in (d1, d2))
            ok = ok and abs(a - b) <= 1e-9 * (abs(b) + 1)
        else:
            ok = ok and d1 == d2
    runs += 1
    if not ok:
        fails += 1
        if fails < 10:
            print("MISMATCH", name, ints, dbls)

sizes = list(range(1, 41)) + [47, 48, 63, 64, 65, 72]
for oa, ob, oc in offs:
    A, B, C = (IMG + 8 * (PAD + o) for o in (oa, ob, oc))
    for n in sizes:
        check("fma", [A, B, C, n], [0.75], 1)
        check("xorsum", [A, B, n], [], 0, "l")
        for lo in range(min(3, n)):
            if lo < n:
                check("axpy", [A, C, lo, n], [0.75], 1)
        check("imix", [A, B, C, n, 12345, 0x0f0f0f0f0f0f0f0f], [], 0)
        check("bump", [A, C, n], [], 0)
        check("press", [A, C, n], [1.25, -2.5, 3.0, 0.5, 1.5, -0.75, 2.0, 9.0], 1)
        check("imul", [A, C, n], [], 0)
        check("dot", [A, B, n], [], 1, "d")
        if n <= 24:
            check("press2", [A, n], [], 0, "l")
print("%d runs, %d mismatches" % (runs, fails))
sys.exit(1 if fails else 0)
