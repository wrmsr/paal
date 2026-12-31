"""Loop-pressure aggregation and loop-weighted spill cost calculation (`fill_cost`)."""
import array

from ...analysis.cfg import loopiter
from ...ir.bits import wrap32
from ...ir.check import nn
from ...ir.dump import IrDumper
from ...ir.types import RMEM
from ...ir.types import TMP0
from ...ir.types import TMP_LIMIT
from ...ir.types import Blk
from ...ir.types import Fn
from ...ir.types import Ref
from ...ir.types import ref_type
from ...ir.types import ref_val


##


def _merge_loop_gen(hd: Blk, blocks: list[Blk]) -> None:
    # A large loop can grow the same sorted sparse array thousands of times. Compress
    # once instead, limiting dense scratch space to 32 bytes per loop block. The first
    # TMP0 bits of a BSet live in r, and cap is rounded to whole 64-bit words.
    nw = (hd.gen.cap - TMP0) // 32
    if len(blocks) < 64 or nw > 8 * len(blocks):
        for b in blocks:
            if b is not hd:
                hd.gen.union(b.gen)
        return

    words = array.array('I', [0]) * nw
    for b in blocks:
        hd.gen.r |= b.gen.r
        for t in b.gen.s:
            words[t >> 5] |= 1 << (t & 31)
    hd.gen.s.load_u32_slice(words, 0, nw)


def _aggregate_loops(fn: Fn) -> None:
    # loopiter visits all members of one header together. Finish it before starting
    # the next header, retaining only a single loop's block references at a time.
    header: Blk | None = None
    blocks: list[Blk] = []

    def visit(hd: Blk, b: Blk) -> None:
        nonlocal header
        # A cold helper or deoptimization must not evict the hot loop's carried values.
        if b.name.endswith('.cold') and not hd.name.endswith('.cold'):
            return
        if hd is not header:
            if header is not None:
                _merge_loop_gen(header, blocks)
                blocks.clear()
            header = hd
            blocks.append(hd)
        if b is not hd:
            blocks.append(b)
        if b.nlive0 > hd.nlive0:
            hd.nlive0 = b.nlive0
        if b.nlive1 > hd.nlive1:
            hd.nlive1 = b.nlive1

    loopiter(fn, visit)
    if header is not None:
        _merge_loop_gen(header, blocks)


def _add_cost(r: Ref, weight: int, fn: Fn) -> None:
    if TMP0 <= r < TMP_LIMIT:
        t = fn.tmp[r]
        c = t.cost + weight
        t.cost = 0x7FFFFFFF if c > 0x7FFFFFFF else c
    elif ref_type(r) == RMEM:
        m = fn.mem[ref_val(r)]
        _add_cost(m.base, weight, fn)
        _add_cost(m.index, weight, fn)


def fill_cost(fn: Fn, *, dumper: IrDumper | None = None) -> None:
    """Compute loop-weighted spill costs. The last consumer of use counts was instruction selection."""

    _aggregate_loops(fn)
    debug_spill = dumper is not None and dumper.flags.spill
    if debug_spill:
        out = nn(dumper).out
        out.write('\n> Loop information:\n')
        b_dbg = fn.start
        while b_dbg is not None:
            for pb in b_dbg.pred:
                if b_dbg.id <= pb.id:
                    out.write(f'\t{b_dbg.name:<10}')
                    out.write(f' ({b_dbg.nlive0: 3d} ')
                    out.write(f'{b_dbg.nlive1: 3d}) ')
                    nn(dumper).dumpts(b_dbg.gen, fn.tmp)
                    break
            b_dbg = b_dbg.link

    tmp = fn.tmp
    for tn in range(fn.ntmp):
        tmp[tn].cost = 0xFFFFFFFF if tn < TMP0 else 0

    for b in fn.rpo:
        p = b.phi
        while p is not None:
            for pb, arg in zip(p.blk, p.arg):
                weight = 1 if pb.name.endswith('.cold') else min(pb.loop * 16, 0x10000000)
                _add_cost(p.to, weight, fn)
                _add_cost(arg, weight, fn)
            p = p.link

        weight = 1 if b.name.endswith('.cold') else min(b.loop * 16, 0x10000000)
        for i in b.ins:
            # A definition and a use cost the same. Remain on the hot path for plain temporaries.
            for r in (i.to, i.arg0, i.arg1):
                if TMP0 <= r < TMP_LIMIT:
                    t = tmp[r]
                    c = t.cost + weight
                    t.cost = 0x7FFFFFFF if c > 0x7FFFFFFF else c
                elif r >= TMP_LIMIT and ref_type(r) == RMEM:
                    _add_cost(r, weight, fn)
        _add_cost(b.jmp.arg, weight, fn)

    if debug_spill:
        out = nn(dumper).out
        out.write('\n> Spill costs:\n')
        for n in range(TMP0, fn.ntmp):
            # the C prints the uint cost with %d, so it shows up reinterpreted as signed
            out.write(f'\t{fn.tmp[n].name:<10} {wrap32(fn.tmp[n].cost)}\n')

        out.write('\n')
