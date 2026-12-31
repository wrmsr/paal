"""Shared liveness bitset word helpers, `liveon`, and debug dump formatting."""
import array

from ...ir.dump import IrDumper
from ...ir.types import RTMP
from ...ir.types import Blk
from ...ir.types import BSet
from ...ir.types import Fn
from ...ir.types import ref_val
from ...ir.types import rtype


##


# 32-bit unsigned words (`array('I')`) in the dense flat bitset: aligns 1:1 with `SparseBitIntSet`'s 32-bit chunks
# so finalization is a direct `load_u32_slice` copy with zero bit-unpacking, and keeps every word in `[0, 0xFFFFFFFF]`
# well inside HIR's unboxed compact `Rep.INT` range.
WBITS = 32
U32_MASK = 0xFFFFFFFF
U32_ITEMSIZE = array.array('I').itemsize


def liveon(v: BSet, b: Blk, s: Blk) -> None:
    v.copy(s.in_)
    p = s.phi
    while p is not None:
        if rtype(p.to) == RTMP:
            v.clr(ref_val(p.to))
        p = p.link

    p = s.phi
    while p is not None:
        for a in range(p.narg):
            if p.blk[a] is b and rtype(p.arg[a]) == RTMP:
                v.set(ref_val(p.arg[a]))
                b.gen.set(ref_val(p.arg[a]))

        p = p.link


def or_words(out_w: array.array, base: int, in_w: array.array, sbase: int, nw: int) -> bool:
    chg = False
    for k in range(nw):
        old = out_w[base + k]
        nv = old | in_w[sbase + k]
        if nv != old:
            out_w[base + k] = nv
            chg = True
    return chg


def or_phi_words(
        out_w: array.array,
        base: int,
        in_w: array.array,
        sbase: int,
        pd: array.array,
        nw: int,
) -> bool:
    chg = False
    for k in range(nw):
        old = out_w[base + k]
        nv = old | (in_w[sbase + k] & (U32_MASK ^ pd[k]))
        if nv != old:
            out_w[base + k] = nv
            chg = True
    return chg


def or_phi_arg_words(
        out_w: array.array,
        base: int,
        in_w: array.array,
        sbase: int,
        pd: array.array,
        pa: array.array,
        nw: int,
) -> bool:
    chg = False
    for k in range(nw):
        old = out_w[base + k]
        nv = old | (in_w[sbase + k] & (U32_MASK ^ pd[k])) | pa[k]
        if nv != old:
            out_w[base + k] = nv
            chg = True
    return chg


def update_in_words(
        in_w: array.array,
        out_w: array.array,
        use_w: array.array,
        kill_w: array.array,
        base: int,
        nw: int,
) -> bool:
    chg = False
    for k in range(nw):
        nv = use_w[base + k] | (out_w[base + k] & (U32_MASK ^ kill_w[base + k]))
        if nv != in_w[base + k]:
            in_w[base + k] = nv
            chg = True
    return chg


def count_words(out_w: array.array, base: int, nw: int) -> int:
    tot = 0
    for k in range(nw):
        w = out_w[base + k]
        if w != 0:
            tot += w.bit_count()
    return tot


def count_words_f(out_w: array.array, f_w: array.array, base: int, nw: int) -> tuple[int, int]:
    tot = 0
    nf = 0
    for k in range(nw):
        w = out_w[base + k]
        if w != 0:
            tot += w.bit_count()
            fw = w & f_w[k]
            if fw != 0:
                nf += fw.bit_count()
    return tot, nf


def dump_live(dumper: IrDumper, f: Fn) -> None:
    out = dumper.out
    out.write('\n> Liveness analysis:\n')
    b_dbg = f.start
    while b_dbg is not None:
        out.write(f'\t{b_dbg.name:<10}in:   ')
        dumper.dumpts(b_dbg.in_, f.tmp)
        out.write('\t          out:  ')
        dumper.dumpts(b_dbg.out, f.tmp)
        out.write('\t          gen:  ')
        dumper.dumpts(b_dbg.gen, f.tmp)
        out.write('\t          live: ')
        out.write(f'{b_dbg.nlive0} {b_dbg.nlive1}\n')
        b_dbg = b_dbg.link
