#!/usr/bin/env python3
"""arm64 safepoint variants under Unicorn: the poll fires every time and
safepoint() destroys all caller-saved state (incl. top halves of v8-v15)."""
import struct, sys
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn.arm64_const import *

uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
uc.reg_write(UC_ARM64_REG_CPACR_EL1, 3 << 20)
syms = {}
with open(sys.argv[1], "rb") as f:
    elf = ELFFile(f)
    for seg in elf.iter_segments():
        if seg["p_type"] != "PT_LOAD":
            continue
        lo = seg["p_vaddr"] & ~0xfff
        hi = (seg["p_vaddr"] + seg["p_memsz"] + 0xfff) & ~0xfff
        for pg in range(lo, hi, 0x1000):
            try:
                uc.mem_map(pg, 0x1000)
            except Exception:
                pass
        uc.mem_write(seg["p_vaddr"], seg.data())
    for s in elf.get_section_by_name(".symtab").iter_symbols():
        syms[s.name] = s["st_value"]

N = 700
IMG, STACK, STOP = 0x10000000, 0x20000000, 0x30000000
uc.mem_map(IMG, 0x10000); uc.mem_map(STACK, 0x10000); uc.mem_map(STOP, 0x1000)
A, B, C = IMG, IMG + 8 * N, IMG + 16 * N
da = struct.pack("<%dd" % N, *[i * 0.25 for i in range(N)])
db = struct.pack("<%dd" % N, *[1.0 + i * 1e-3 for i in range(N)])
la = struct.pack("<%dQ" % N, *[(i * 2654435761) & (2**64 - 1) for i in range(N)])
lb = struct.pack("<%dQ" % N, *[(~i * 77) & (2**64 - 1) for i in range(N)])

def call(name, ints, dbl=None):
    for i, v in enumerate(ints):
        uc.reg_write(UC_ARM64_REG_X0 + i, v)
    if dbl is not None:
        uc.reg_write(UC_ARM64_REG_V0, struct.unpack("<Q", struct.pack("<d", dbl))[0])
    uc.reg_write(UC_ARM64_REG_SP, STACK + 0x10000 - 256)
    uc.reg_write(UC_ARM64_REG_X30, STOP)
    uc.emu_start(syms[name], STOP)
    return uc.reg_read(UC_ARM64_REG_X0)

def polls():
    return struct.unpack("<Q", bytes(uc.mem_read(syms["polls"], 8)))[0]

runs = fails = 0
p0 = polls()
for n in list(range(1, 140)) + [255, 256, 257, 511, 640, 700]:
    uc.mem_write(A, da); uc.mem_write(B, db); uc.mem_write(C, bytes(8 * N))
    call("fma_plain_ref", [A, B, C, n], 0.5)
    want_c = bytes(uc.mem_read(C, 8 * N))
    uc.mem_write(A, la); uc.mem_write(B, lb)
    want_s = call("sum_plain_ref", [A, B, n])
    for v in ("plain", "poll64", "strip64", "strip4096"):
        uc.mem_write(A, da); uc.mem_write(B, db); uc.mem_write(C, bytes(8 * N))
        call("fma_" + v, [A, B, C, n], 0.5)
        runs += 1
        if bytes(uc.mem_read(C, 8 * N)) != want_c:
            fails += 1; print("MISMATCH fma_" + v, n)
        uc.mem_write(A, la); uc.mem_write(B, lb)
        runs += 1
        if call("sum_" + v, [A, B, n]) != want_s:
            fails += 1; print("MISMATCH sum_" + v, n)
print("%d runs, %d mismatches, %d safepoints taken" % (runs, fails, polls() - p0))
sys.exit(1 if fails else 0)
