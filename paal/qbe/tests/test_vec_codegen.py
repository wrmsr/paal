"""
Tests for Phase 2.1 vector IR (`KV`, `O.v*`), regalloc/spill/stack-reuse support, and dual-path (`emit` vs `asmemit`)
amd64 SSE2 and arm64 NEON codegen, including live native amd64 JIT execution and qemu-aarch64 cross execution.
"""
import ctypes as ct
import functools
import io
import typing as ta

import pytest

from ...asm.arches import Arch
from ...asm.dialects import AsmDialect
from ...asm.linking import Amd64Linker
from ...asm.linking import Arm64Linker
from ...asm.linking import link_module
from ...asm.objfmts.elf.writing import ElfWriter
from ...asm.tests.tools.jit import map_executable
from ...asm.tests.tools.qemu import have_arm64_runner
from ...asm.tests.tools.qemu import link_elf_and_run_arm64
from ...asm.text.parsing import assemble_text
from ...targets import CPU_CAP_AMD64_AVX2
from ...targets import CPU_CAP_AMD64_POPCNT
from ...targets import format_cpu_caps
from ...targets import host_cpu_caps
from ...targets import parse_cpu_caps
from ..analysis import cfg
from ..arch.amd64 import targ as amd64_targ
from ..arch.amd64.asmemit import _Amd64SysvAsmEmitfn
from ..arch.amd64.emit import _Amd64SysvEmitfn
from ..arch.amd64.emitbase import Amd64EmitEnv
from ..arch.amd64.types import RBP
from ..arch.amd64.types import XMM0
from ..arch.amd64.types import XMM1
from ..arch.arm64 import targ as arm64_targ
from ..arch.arm64.asmemit import _Arm64AsmEmitfn
from ..arch.arm64.emit import _Arm64Emitfn
from ..arch.arm64.emitbase import Arm64EmitEnv
from ..arch.arm64.types import V0
from ..arch.arm64.types import V1
from ..arch.rv64 import targ as rv64_targ
from ..driver import Driver
from ..emit.asm import AsmOut
from ..frontend.typecheck import typecheck
from ..ir import dump
from ..ir.check import nn
from ..ir.emitstate import EmitState
from ..ir.ops import NOP
from ..ir.ops import J
from ..ir.ops import O
from ..ir.ops import is_load
from ..ir.ops import is_store
from ..ir.ops import is_vec
from ..ir.ops import is_vred
from ..ir.ops import is_vshift
from ..ir.ops import optab
from ..ir.options import CompileOptions
from ..ir.options import DebugFlags
from ..ir.strings import StringTable
from ..ir.types import CADDR
from ..ir.types import CBITS
from ..ir.types import CON_Z
from ..ir.types import CUNDEF
from ..ir.types import KD
from ..ir.types import KL
from ..ir.types import KS
from ..ir.types import KV
from ..ir.types import KW
from ..ir.types import SGLO
from ..ir.types import SLOT
from ..ir.types import TMP
from ..ir.types import TMP0
from ..ir.types import Blk
from ..ir.types import Con
from ..ir.types import Fn
from ..ir.types import Ins
from ..ir.types import Phi
from ..ir.types import R
from ..ir.types import Ref
from ..ir.types import Sym
from ..ir.types import Tmp
from ..ir.types import f32_to_bits
from ..ir.types import f64_to_bits
from ..ir.types import kbase
from ..ir.types import kwide
from ..ir.util import get_con
from ..ir.util import new_con
from ..ir.util import new_tmp
from ..opt.load import loadsz
from ..opt.load import storesz
from ..regalloc.stack import reuse_slots
from . import harness


##


_BINARY_TARGETS: ta.Mapping[str, tuple[ta.Callable[[], ta.Any], Arch, AsmDialect]] = frozendict({
    'amd64_sysv': (amd64_targ.t_amd64_sysv, Arch.AMD64, AsmDialect.ELF),
    'amd64_apple': (amd64_targ.t_amd64_apple, Arch.AMD64, AsmDialect.MACHO),
    'amd64_sysv_avx2': (lambda: amd64_targ.t_amd64_sysv(avx2=True), Arch.AMD64, AsmDialect.ELF),
    'amd64_apple_avx2': (lambda: amd64_targ.t_amd64_apple(avx2=True), Arch.AMD64, AsmDialect.MACHO),
    'arm64': (arm64_targ.t_arm64, Arch.ARM64, AsmDialect.ELF),
    'arm64_apple': (arm64_targ.t_arm64_apple, Arch.ARM64, AsmDialect.MACHO),
})


def _make_fn(name: str, *, export: bool = True) -> tuple[Fn, Blk]:
    fn = Fn(name=name)
    fn.lnk.export = export
    fn.retty = -1
    fn.con = [Con(type=CUNDEF), Con(type=CBITS, bits=0)]
    fn.tmp = [Tmp() for _ in range(TMP0)]
    b0 = cfg.new_blk(fn)
    b0.name = 'start'
    fn.start = b0
    fn.nblk = 1
    return fn, b0


def _add_blk(fn: Fn, prev: Blk, name: str) -> Blk:
    b = cfg.new_blk(fn)
    b.id = fn.nblk
    b.name = name
    prev.link = b
    fn.nblk += 1
    return b


def _f32_con(fn: Fn, val: float) -> Ref:
    return new_con(Con(type=CBITS, bits=f32_to_bits(val), flt=1), fn)


def _f64_con(fn: Fn, val: float) -> Ref:
    return new_con(Con(type=CBITS, bits=f64_to_bits(val), flt=2), fn)


def _sym_con(fn: Fn, strings: StringTable, name: str) -> Ref:
    return new_con(Con(type=CADDR, sym=Sym(SGLO, strings.intern(name))), fn)


def _compile_fns_text(
        builders: ta.Sequence[ta.Callable[[StringTable], Fn]],
        target_name: str,
        *,
        options: CompileOptions = CompileOptions(),
) -> str:
    if target_name == 'amd64_win':
        target = amd64_targ.t_amd64_win()
    elif target_name == 'amd64_win_avx2':
        target = amd64_targ.t_amd64_win(avx2=True)
    else:
        target = _BINARY_TARGETS[target_name][0]()
    out = io.StringIO()
    drv = Driver(target, out, options=options)
    for build in builders:
        fn = build(drv.strings)
        typecheck(fn, lambda msg: (_ for _ in ()).throw(AssertionError(msg)))
        drv._func(fn)
    nn(target.emitfin)(target, drv.emit_state, out)
    return out.getvalue()


def _compile_fns_asm(
        builders: ta.Sequence[ta.Callable[[StringTable], Fn]],
        target_name: str,
        *,
        options: CompileOptions = CompileOptions(),
):
    t_fn, arch, _ = _BINARY_TARGETS[target_name]
    target = t_fn()
    asm_out = AsmOut(arch)
    drv = Driver(target, None, asm=asm_out, options=options)
    for build in builders:
        fn = build(drv.strings)
        typecheck(fn, lambda msg: (_ for _ in ()).throw(AssertionError(msg)))
        drv._func(fn)
    return asm_out.finish(target, drv.emit_state)


def _link_both(
        builders: ta.Sequence[ta.Callable[[StringTable], Fn]],
        target_name: str,
        *,
        options: CompileOptions = CompileOptions(),
):
    _, arch, dialect = _BINARY_TARGETS[target_name]
    asm_text = _compile_fns_text(builders, target_name, options=options)
    mod_text = assemble_text(asm_text, arch, dialect=dialect)
    mod_direct = _compile_fns_asm(builders, target_name, options=options)
    linker_cls = Amd64Linker if arch is Arch.AMD64 else Arm64Linker
    img_text = link_module(linker_cls(), mod_text, base=0x400000)
    img_direct = link_module(linker_cls(), mod_direct, base=0x400000)
    return asm_text, img_text, img_direct


##
# Synthetic KV IR builders exercising every O.v* op and regalloc/spill/ABI corner case.


def _build_i64_ops(strings: StringTable) -> Fn:
    """
    `i64_ops(int64_t *a, int64_t *b, int64_t *out, int64_t s) -> int64_t`
    Exercises: vload, vstore, vsplatl (reg + small const + wide const), vaddl, vsubl, vand, vor, vxor,
    vredaddl, vredandl, vredorl, vredxorl.
    Writes 5 vectors (10 int64s) to `out`:
      out[0..1] = a + b
      out[2..3] = a - b
      out[4..5] = (a & b) | splat(s)
      out[6..7] = (b - a) ^ splat(0x0102030405060708)
      out[8..9] = (a + splat(7))
    Returns: redadd(a+b) + redand(a|b) + redor(a&b) + redxor(a^b).
    """

    fn, b = _make_fn('i64_ops')
    pa = new_tmp('pa', KL, fn)
    pb = new_tmp('pb', KL, fn)
    pout = new_tmp('pout', KL, fn)
    sv = new_tmp('sv', KL, fn)
    va = new_tmp('va', KV, fn)
    vb = new_tmp('vb', KV, fn)
    vs_reg = new_tmp('vs_reg', KV, fn)
    vs_small = new_tmp('vs_small', KV, fn)
    vs_wide = new_tmp('vs_wide', KV, fn)
    v_add = new_tmp('v_add', KV, fn)
    v_sub = new_tmp('v_sub', KV, fn)
    v_rsub = new_tmp('v_rsub', KV, fn)
    v_and = new_tmp('v_and', KV, fn)
    v_or = new_tmp('v_or', KV, fn)
    v_xor = new_tmp('v_xor', KV, fn)
    v_and_or_s = new_tmp('v_and_or_s', KV, fn)
    v_rsub_xor = new_tmp('v_rsub_xor', KV, fn)
    v_add_small = new_tmp('v_add_small', KV, fn)
    p1 = new_tmp('p1', KL, fn)
    p2 = new_tmp('p2', KL, fn)
    p3 = new_tmp('p3', KL, fn)
    p4 = new_tmp('p4', KL, fn)
    r_add = new_tmp('r_add', KL, fn)
    r_and = new_tmp('r_and', KL, fn)
    r_or = new_tmp('r_or', KL, fn)
    r_xor = new_tmp('r_xor', KL, fn)
    t0 = new_tmp('t0', KL, fn)
    t1 = new_tmp('t1', KL, fn)
    t2 = new_tmp('t2', KL, fn)

    b.ins = [
        Ins(O.par, KL, pa, R, R),
        Ins(O.par, KL, pb, R, R),
        Ins(O.par, KL, pout, R, R),
        Ins(O.par, KL, sv, R, R),
        Ins(O.vload, KV, va, pa, R),
        Ins(O.vload, KV, vb, pb, R),
        Ins(O.vsplatl, KV, vs_reg, sv, R),
        Ins(O.vsplatl, KV, vs_small, get_con(7, fn), R),
        Ins(O.vsplatl, KV, vs_wide, get_con(0x0102030405060708, fn), R),
        Ins(O.vaddl, KV, v_add, va, vb),
        Ins(O.vsubl, KV, v_sub, va, vb),
        Ins(O.vsubl, KV, v_rsub, vb, va),
        Ins(O.vand, KV, v_and, va, vb),
        Ins(O.vor, KV, v_or, va, vb),
        Ins(O.vxor, KV, v_xor, va, vb),
        Ins(O.vor, KV, v_and_or_s, v_and, vs_reg),
        Ins(O.vxor, KV, v_rsub_xor, v_rsub, vs_wide),
        Ins(O.vaddl, KV, v_add_small, va, vs_small),
        Ins(O.vstore, KW, R, v_add, pout),
        Ins(O.add, KL, p1, pout, get_con(16, fn)),
        Ins(O.vstore, KW, R, v_sub, p1),
        Ins(O.add, KL, p2, pout, get_con(32, fn)),
        Ins(O.vstore, KW, R, v_and_or_s, p2),
        Ins(O.add, KL, p3, pout, get_con(48, fn)),
        Ins(O.vstore, KW, R, v_rsub_xor, p3),
        Ins(O.add, KL, p4, pout, get_con(64, fn)),
        Ins(O.vstore, KW, R, v_add_small, p4),
        Ins(O.vredaddl, KL, r_add, v_add, R),
        Ins(O.vredandl, KL, r_and, v_or, R),
        Ins(O.vredorl, KL, r_or, v_and, R),
        Ins(O.vredxorl, KL, r_xor, v_xor, R),
        Ins(O.add, KL, t0, r_add, r_and),
        Ins(O.add, KL, t1, r_or, r_xor),
        Ins(O.add, KL, t2, t0, t1),
    ]
    b.jmp.type = J.retl
    b.jmp.arg = t2
    return fn


def _build_f64_ops(strings: StringTable) -> Fn:
    """
    `f64_ops(double *a, double *b, double *out, double s) -> double`
    Exercises: vload, vstore, vsplatd (reg + 0.0 const + non-zero const), vaddd, vsubd, vmuld, vdivd, vredaddd.
    Writes 5 vectors (10 doubles) to `out`:
      out[0..1] = a + b
      out[2..3] = a - b
      out[4..5] = b - a
      out[6..7] = (a * b) / splat(s)
      out[8..9] = (a + splat(0.0)) + splat(2.5)
    Returns: redaddd((a * b) / splat(s) + (a - b)).
    """

    fn, b = _make_fn('f64_ops')
    pa = new_tmp('pa', KL, fn)
    pb = new_tmp('pb', KL, fn)
    pout = new_tmp('pout', KL, fn)
    sv = new_tmp('sv', KD, fn)
    va = new_tmp('va', KV, fn)
    vb = new_tmp('vb', KV, fn)
    vs_reg = new_tmp('vs_reg', KV, fn)
    vs_zero = new_tmp('vs_zero', KV, fn)
    vs_const = new_tmp('vs_const', KV, fn)
    v_add = new_tmp('v_add', KV, fn)
    v_sub = new_tmp('v_sub', KV, fn)
    v_rsub = new_tmp('v_rsub', KV, fn)
    v_mul = new_tmp('v_mul', KV, fn)
    v_div = new_tmp('v_div', KV, fn)
    v_z = new_tmp('v_z', KV, fn)
    v_c = new_tmp('v_c', KV, fn)
    v_fin = new_tmp('v_fin', KV, fn)
    p1 = new_tmp('p1', KL, fn)
    p2 = new_tmp('p2', KL, fn)
    p3 = new_tmp('p3', KL, fn)
    p4 = new_tmp('p4', KL, fn)
    res = new_tmp('res', KD, fn)

    b.ins = [
        Ins(O.par, KL, pa, R, R),
        Ins(O.par, KL, pb, R, R),
        Ins(O.par, KL, pout, R, R),
        Ins(O.par, KD, sv, R, R),
        Ins(O.vload, KV, va, pa, R),
        Ins(O.vload, KV, vb, pb, R),
        Ins(O.vsplatd, KV, vs_reg, sv, R),
        Ins(O.vsplatd, KV, vs_zero, _f64_con(fn, 0.0), R),
        Ins(O.vsplatd, KV, vs_const, _f64_con(fn, 2.5), R),
        Ins(O.vaddd, KV, v_add, va, vb),
        Ins(O.vsubd, KV, v_sub, va, vb),
        Ins(O.vsubd, KV, v_rsub, vb, va),
        Ins(O.vmuld, KV, v_mul, va, vb),
        Ins(O.vdivd, KV, v_div, v_mul, vs_reg),
        Ins(O.vaddd, KV, v_z, va, vs_zero),
        Ins(O.vaddd, KV, v_c, v_z, vs_const),
        Ins(O.vstore, KW, R, v_add, pout),
        Ins(O.add, KL, p1, pout, get_con(16, fn)),
        Ins(O.vstore, KW, R, v_sub, p1),
        Ins(O.add, KL, p2, pout, get_con(32, fn)),
        Ins(O.vstore, KW, R, v_rsub, p2),
        Ins(O.add, KL, p3, pout, get_con(48, fn)),
        Ins(O.vstore, KW, R, v_div, p3),
        Ins(O.add, KL, p4, pout, get_con(64, fn)),
        Ins(O.vstore, KW, R, v_c, p4),
        Ins(O.vaddd, KV, v_fin, v_div, v_sub),
        Ins(O.vredaddd, KD, res, v_fin, R),
    ]
    b.jmp.type = J.retd
    b.jmp.arg = res
    return fn


def _build_dot_f64_loop(strings: StringTable) -> Fn:
    """
    `dot_f64_loop(double *a, double *b, int64_t n_vecs) -> double`
    Exercises: KV phi accumulator in a loop, scaled indexed addressing (`idx << 4`), vmuld, vaddd, vredaddd.
    """

    fn, b_entry = _make_fn('dot_f64_loop')
    b_loop = _add_blk(fn, b_entry, 'loop')
    b_exit = _add_blk(fn, b_loop, 'exit')

    pa = new_tmp('pa', KL, fn)
    pb = new_tmp('pb', KL, fn)
    nv = new_tmp('nv', KL, fn)
    vzero = new_tmp('vzero', KV, fn)
    i_phi = new_tmp('i', KL, fn)
    acc_phi = new_tmp('acc', KV, fn)
    off = new_tmp('off', KL, fn)
    aa = new_tmp('aa', KL, fn)
    bb = new_tmp('bb', KL, fn)
    va = new_tmp('va', KV, fn)
    vb = new_tmp('vb', KV, fn)
    prod = new_tmp('prod', KV, fn)
    acc_next = new_tmp('acc_next', KV, fn)
    i_next = new_tmp('i_next', KL, fn)
    cond = new_tmp('cond', KW, fn)
    res = new_tmp('res', KD, fn)

    b_entry.ins = [
        Ins(O.par, KL, pa, R, R),
        Ins(O.par, KL, pb, R, R),
        Ins(O.par, KL, nv, R, R),
        Ins(O.vsplatd, KV, vzero, _f64_con(fn, 0.0), R),
    ]
    b_entry.jmp.type = J.jmp
    b_entry.s1 = b_loop

    p_i = Phi(to=i_phi, cls=KL, arg=[CON_Z, i_next], blk=[b_entry, b_loop])
    p_acc = Phi(to=acc_phi, cls=KV, arg=[vzero, acc_next], blk=[b_entry, b_loop], link=p_i)
    b_loop.phi = p_acc
    b_loop.ins = [
        Ins(O.shl, KL, off, i_phi, get_con(4, fn)),
        Ins(O.add, KL, aa, pa, off),
        Ins(O.add, KL, bb, pb, off),
        Ins(O.vload, KV, va, aa, R),
        Ins(O.vload, KV, vb, bb, R),
        Ins(O.vmuld, KV, prod, va, vb),
        Ins(O.vaddd, KV, acc_next, acc_phi, prod),
        Ins(O.add, KL, i_next, i_phi, get_con(1, fn)),
        Ins(O.csltl, KW, cond, i_next, nv),
    ]
    b_loop.jmp.type = J.jnz
    b_loop.jmp.arg = cond
    b_loop.s1 = b_loop
    b_loop.s2 = b_exit

    b_exit.ins = [
        Ins(O.vredaddd, KD, res, acc_next, R),
    ]
    b_exit.jmp.type = J.retd
    b_exit.jmp.arg = res
    return fn


def _build_kv_swap_loop(strings: StringTable) -> Fn:
    """
    `kv_swap_loop(int64_t *a_in, int64_t *b_in, int64_t iters) -> int64_t`
    Swaps two KV phi values across a loop back-edge (`a' = b`, `b' = a`) every iteration, forcing a KV swap
    parallel move cycle in `pmoves.py` (`O.swap` on `KV`).
    Returns `vredaddl(a_final) + 3 * vredaddl(b_final)`.
    """

    fn, b_entry = _make_fn('kv_swap_loop')
    b_loop = _add_blk(fn, b_entry, 'loop')
    b_exit = _add_blk(fn, b_loop, 'exit')

    pa = new_tmp('pa', KL, fn)
    pb = new_tmp('pb', KL, fn)
    iters = new_tmp('iters', KL, fn)
    va0 = new_tmp('va0', KV, fn)
    vb0 = new_tmp('vb0', KV, fn)
    a_phi = new_tmp('a', KV, fn)
    b_phi = new_tmp('b', KV, fn)
    k_phi = new_tmp('k', KL, fn)
    k_next = new_tmp('k_next', KL, fn)
    cond = new_tmp('cond', KW, fn)
    ra = new_tmp('ra', KL, fn)
    rb = new_tmp('rb', KL, fn)
    rb3 = new_tmp('rb3', KL, fn)
    res = new_tmp('res', KL, fn)

    b_entry.ins = [
        Ins(O.par, KL, pa, R, R),
        Ins(O.par, KL, pb, R, R),
        Ins(O.par, KL, iters, R, R),
        Ins(O.vload, KV, va0, pa, R),
        Ins(O.vload, KV, vb0, pb, R),
    ]
    b_entry.jmp.type = J.jmp
    b_entry.s1 = b_loop

    p_k = Phi(to=k_phi, cls=KL, arg=[CON_Z, k_next], blk=[b_entry, b_loop])
    p_b = Phi(to=b_phi, cls=KV, arg=[vb0, a_phi], blk=[b_entry, b_loop], link=p_k)
    p_a = Phi(to=a_phi, cls=KV, arg=[va0, b_phi], blk=[b_entry, b_loop], link=p_b)
    b_loop.phi = p_a
    b_loop.ins = [
        Ins(O.add, KL, k_next, k_phi, get_con(1, fn)),
        Ins(O.csltl, KW, cond, k_next, iters),
    ]
    b_loop.jmp.type = J.jnz
    b_loop.jmp.arg = cond
    b_loop.s1 = b_loop
    b_loop.s2 = b_exit

    b_exit.ins = [
        Ins(O.vredaddl, KL, ra, a_phi, R),
        Ins(O.vredaddl, KL, rb, b_phi, R),
        Ins(O.mul, KL, rb3, rb, get_con(3, fn)),
        Ins(O.add, KL, res, ra, rb3),
    ]
    b_exit.jmp.type = J.retl
    b_exit.jmp.arg = res
    return fn


def _build_kv_high_pressure_spill(strings: StringTable, *, n_live: int = 34, fn_name: str = 'kv_spill34') -> Fn:
    """
    Loads `n_live` KV vectors simultaneously (exceeding amd64's 15 XMM regs AND arm64's 31 V regs when `n_live >= 32`),
    mixes in a 4-byte `KW` spill to force 8-byte-only (non-16-byte) aligned KV stack slots, combines all of them
    with `vaddl`/`vsubl`, and returns the final `vredaddl`.
    """

    fn, b = _make_fn(fn_name)
    ptr = new_tmp('ptr', KL, fn)
    w_tag = new_tmp('w_tag', KW, fn)
    ins: list[Ins] = [
        Ins(O.par, KL, ptr, R, R),
        Ins(O.par, KW, w_tag, R, R),
    ]
    vecs: list[Ref] = []
    for k in range(n_live):
        addr = new_tmp(f'a{k}', KL, fn)
        v = new_tmp(f'v{k}', KV, fn)
        ins.append(Ins(O.add, KL, addr, ptr, get_con(k * 16, fn)))
        ins.append(Ins(O.vload, KV, v, addr, R))
        vecs.append(v)

    # Combine in reverse order so every vector stays live across all loads (forces massive KV spilling).
    acc = vecs[-1]
    for k in range(n_live - 2, -1, -1):
        nxt = new_tmp(f's{k}', KV, fn)
        op = O.vaddl if (k & 1) == 0 else O.vsubl
        ins.append(Ins(op, KV, nxt, acc, vecs[k]))
        acc = nxt

    red = new_tmp('red', KL, fn)
    w_ext = new_tmp('w_ext', KL, fn)
    res = new_tmp('res', KL, fn)
    ins.extend([
        Ins(O.vredaddl, KL, red, acc, R),
        Ins(O.extsw, KL, w_ext, w_tag, R),
        Ins(O.add, KL, res, red, w_ext),
    ])
    b.ins = ins
    b.jmp.type = J.retl
    b.jmp.arg = res
    return fn


def _build_clobber_callee(strings: StringTable) -> Fn:
    """
    `clobber_simd(int64_t *p) -> int64_t`
    Uses 20 KV temporaries (clobbering XMM0..15 on amd64 and V0..V30 including upper 64 bits of V8..V15 on arm64!)
    so any caller keeping a KV live across this call MUST spill & reload the full 128-bit vector.
    """

    fn, b = _make_fn('clobber_simd', export=False)
    ptr = new_tmp('ptr', KL, fn)
    ins: list[Ins] = [Ins(O.par, KL, ptr, R, R)]
    vs: list[Ref] = []
    for k in range(20):
        v = new_tmp(f'c{k}', KV, fn)
        ins.append(Ins(O.vsplatl, KV, v, get_con(0x11110000 + k, fn), R))
        vs.append(v)
    acc = vs[0]
    for k in range(1, 20):
        nxt = new_tmp(f'ca{k}', KV, fn)
        ins.append(Ins(O.vaddl, KV, nxt, acc, vs[k]))
        acc = nxt
    red = new_tmp('cred', KL, fn)
    ins.append(Ins(O.vredaddl, KL, red, acc, R))
    b.ins = ins
    b.jmp.type = J.retl
    b.jmp.arg = red
    return fn


def _build_kv_live_across_call(strings: StringTable) -> Fn:
    """
    `kv_across_call(int64_t *p) -> int64_t`
    Loads two KV vectors `v0, v1`, calls `clobber_simd(p)` while both `v0` and `v1` are live across the call,
    then returns `vredaddl(v0 + v1) + call_ret`.
    """

    fn, b = _make_fn('kv_across_call')
    ptr = new_tmp('ptr', KL, fn)
    p1 = new_tmp('p1', KL, fn)
    v0 = new_tmp('v0', KV, fn)
    v1 = new_tmp('v1', KV, fn)
    cret = new_tmp('cret', KL, fn)
    vsum = new_tmp('vsum', KV, fn)
    vred = new_tmp('vred', KL, fn)
    res = new_tmp('res', KL, fn)
    b.ins = [
        Ins(O.par, KL, ptr, R, R),
        Ins(O.vload, KV, v0, ptr, R),
        Ins(O.add, KL, p1, ptr, get_con(16, fn)),
        Ins(O.vload, KV, v1, p1, R),
        Ins(O.arg, KL, R, ptr, R),
        Ins(O.call, KL, cret, _sym_con(fn, strings, 'clobber_simd'), R),
        Ins(O.vaddl, KV, vsum, v0, v1),
        Ins(O.vredaddl, KL, vred, vsum, R),
        Ins(O.add, KL, res, vred, cret),
    ]
    b.jmp.type = J.retl
    b.jmp.arg = res
    return fn


def _build_vstore_barrier(strings: StringTable) -> Fn:
    """
    `vstore_barrier(int64_t *p, int64_t *src) -> int64_t`
    Tests memory-ordering safety across `load_opt`, `amd64` load folding (`MEM_CLOBBER`), and `arm64/pair.py`:
      p[0] = 111
      vstore p, vload(src)   # overwrites p[0] and p[1] with src[0], src[1]
      p[1] = 222
      return p[0] + p[1]     # must equal src[0] + 222 (not 111 + 222!)
    """

    fn, b = _make_fn('vstore_barrier')
    p = new_tmp('p', KL, fn)
    src = new_tmp('src', KL, fn)
    v = new_tmp('v', KV, fn)
    p1 = new_tmp('p1', KL, fn)
    r0 = new_tmp('r0', KL, fn)
    r1 = new_tmp('r1', KL, fn)
    res = new_tmp('res', KL, fn)
    b.ins = [
        Ins(O.par, KL, p, R, R),
        Ins(O.par, KL, src, R, R),
        Ins(O.vload, KV, v, src, R),
        Ins(O.storel, KW, R, get_con(111, fn), p),
        Ins(O.vstore, KW, R, v, p),
        Ins(O.add, KL, p1, p, get_con(8, fn)),
        Ins(O.storel, KW, R, get_con(222, fn), p1),
        Ins(O.load, KL, r0, p, R),
        Ins(O.load, KL, r1, p1, R),
        Ins(O.add, KL, res, r0, r1),
    ]
    b.jmp.type = J.retl
    b.jmp.arg = res
    return fn


def _build_kv_coldsink(strings: StringTable) -> Fn:
    """
    `kv_coldsink(int64_t *p, int32_t take_cold) -> int64_t`
    Defines a KV vector in the hot entry block, branches to a `.cold` block that calls `clobber_simd` while the KV
    temp is live (forcing a spill that `coldsink` sinks onto the hot->cold edge / `.cold` entry via `O.vstore`).
    """

    fn, b_entry = _make_fn('kv_coldsink')
    b_hot = _add_blk(fn, b_entry, 'hot')
    b_cold = _add_blk(fn, b_hot, 'slow.cold')

    p = new_tmp('p', KL, fn)
    flag = new_tmp('flag', KW, fn)
    v0 = new_tmp('v0', KV, fn)
    r_hot = new_tmp('r_hot', KL, fn)
    cret = new_tmp('cret', KL, fn)
    r_cold = new_tmp('r_cold', KL, fn)
    r_sum = new_tmp('r_sum', KL, fn)

    b_entry.ins = [
        Ins(O.par, KL, p, R, R),
        Ins(O.par, KW, flag, R, R),
        Ins(O.vload, KV, v0, p, R),
    ]
    b_entry.jmp.type = J.jnz
    b_entry.jmp.arg = flag
    b_entry.s1 = b_cold
    b_entry.s2 = b_hot

    b_hot.ins = [
        Ins(O.vredaddl, KL, r_hot, v0, R),
    ]
    b_hot.jmp.type = J.retl
    b_hot.jmp.arg = r_hot

    b_cold.ins = [
        Ins(O.arg, KL, R, p, R),
        Ins(O.call, KL, cret, _sym_con(fn, strings, 'clobber_simd'), R),
        Ins(O.vredaddl, KL, r_cold, v0, R),
        Ins(O.add, KL, r_sum, r_cold, cret),
    ]
    b_cold.jmp.type = J.retl
    b_cold.jmp.arg = r_sum
    return fn


def _build_i32_ops(strings: StringTable, *, stride: int = 16) -> Fn:
    """
    `i32_ops(int32_t *a, int32_t *b, int32_t *out, int32_t s) -> int32_t`
    Exercises `vsplatw` (reg + const), `vaddw`, `vsubw`, `vand`/`vor`/`vxor`, `vredaddw`, `vredandw`, `vredorw`,
    and `vredxorw`.
    """

    fn, b = _make_fn('i32_ops')
    pa, pb, pout, ps = (new_tmp(n, k, fn) for n, k in (('pa', KL), ('pb', KL), ('pout', KL), ('ps', KW)))
    va, vb = new_tmp('va', KV, fn), new_tmp('vb', KV, fn)
    vs_reg, vs_con = new_tmp('vs_reg', KV, fn), new_tmp('vs_con', KV, fn)
    v_add, v_sub, v_rsub = new_tmp('v_add', KV, fn), new_tmp('v_sub', KV, fn), new_tmp('v_rsub', KV, fn)
    v_and, v_or, v_xor = new_tmp('v_and', KV, fn), new_tmp('v_or', KV, fn), new_tmp('v_xor', KV, fn)
    r_add, r_and, r_or, r_xor = (new_tmp(n, KW, fn) for n in ('r_add', 'r_and', 'r_or', 'r_xor'))
    t1, t2, res = new_tmp('t1', KW, fn), new_tmp('t2', KW, fn), new_tmp('res', KW, fn)
    p1, p2 = new_tmp('p1', KL, fn), new_tmp('p2', KL, fn)

    b.ins = [
        Ins(O.par, KL, pa, R, R),
        Ins(O.par, KL, pb, R, R),
        Ins(O.par, KL, pout, R, R),
        Ins(O.par, KW, ps, R, R),
        Ins(O.vload, KV, va, pa, R),
        Ins(O.vload, KV, vb, pb, R),
        Ins(O.vsplatw, KV, vs_reg, ps, R),
        Ins(O.vsplatw, KV, vs_con, get_con(7, fn), R),
        Ins(O.vaddw, KV, v_add, va, vb),
        Ins(O.vsubw, KV, v_sub, va, vb),
        Ins(O.vsubw, KV, v_rsub, vs_reg, v_add),
        Ins(O.vand, KV, v_and, va, vs_reg),
        Ins(O.vor, KV, v_or, v_and, vs_con),
        Ins(O.vxor, KV, v_xor, v_sub, vs_con),
        Ins(O.vstore, KW, R, v_add, pout),
        Ins(O.add, KL, p1, pout, get_con(stride, fn)),
        Ins(O.vstore, KW, R, v_rsub, p1),
        Ins(O.add, KL, p2, pout, get_con(stride * 2, fn)),
        Ins(O.vstore, KW, R, v_xor, p2),
        Ins(O.vredaddw, KW, r_add, v_add, R),
        Ins(O.vredandw, KW, r_and, v_or, R),
        Ins(O.vredorw, KW, r_or, v_sub, R),
        Ins(O.vredxorw, KW, r_xor, v_xor, R),
        Ins(O.add, KW, t1, r_add, r_and),
        Ins(O.xor, KW, t2, r_or, r_xor),
        Ins(O.add, KW, res, t1, t2),
    ]
    b.jmp.type = J.retw
    b.jmp.arg = res
    return fn


def _build_vmulw_ops(strings: StringTable) -> Fn:
    """`vmulw_ops(int32_t *a, int32_t *b, int32_t *out) -> int32_t` (valid on arm64 and amd64 avx2)."""

    fn, b = _make_fn('vmulw_ops')
    pa, pb, pout = new_tmp('pa', KL, fn), new_tmp('pb', KL, fn), new_tmp('pout', KL, fn)
    va, vb, vm = new_tmp('va', KV, fn), new_tmp('vb', KV, fn), new_tmp('vm', KV, fn)
    res = new_tmp('res', KW, fn)
    b.ins = [
        Ins(O.par, KL, pa, R, R),
        Ins(O.par, KL, pb, R, R),
        Ins(O.par, KL, pout, R, R),
        Ins(O.vload, KV, va, pa, R),
        Ins(O.vload, KV, vb, pb, R),
        Ins(O.vmulw, KV, vm, va, vb),
        Ins(O.vstore, KW, R, vm, pout),
        Ins(O.vredaddw, KW, res, vm, R),
    ]
    b.jmp.type = J.retw
    b.jmp.arg = res
    return fn


def _build_f32_ops(strings: StringTable, *, stride: int = 16) -> Fn:
    """
    `f32_ops(float *a, float *b, float *out, float s) -> float`
    Exercises `vsplats` (reg + 0.0 + non-zero const), `vadds`, `vsubs`, `vmuls`, `vdivs`, `vredadds`.
    """

    fn, b = _make_fn('f32_ops')
    pa, pb, pout, ps = (new_tmp(n, k, fn) for n, k in (('pa', KL), ('pb', KL), ('pout', KL), ('ps', KS)))
    va, vb = new_tmp('va', KV, fn), new_tmp('vb', KV, fn)
    vs_reg, vs_z, vs_c = new_tmp('vs_reg', KV, fn), new_tmp('vs_z', KV, fn), new_tmp('vs_c', KV, fn)
    v_mul, v_add, v_sub, v_div = (new_tmp(n, KV, fn) for n in ('v_mul', 'v_add', 'v_sub', 'v_div'))
    v_fin = new_tmp('v_fin', KV, fn)
    res = new_tmp('res', KS, fn)
    p1 = new_tmp('p1', KL, fn)
    b.ins = [
        Ins(O.par, KL, pa, R, R),
        Ins(O.par, KL, pb, R, R),
        Ins(O.par, KL, pout, R, R),
        Ins(O.par, KS, ps, R, R),
        Ins(O.vload, KV, va, pa, R),
        Ins(O.vload, KV, vb, pb, R),
        Ins(O.vsplats, KV, vs_reg, ps, R),
        Ins(O.vsplats, KV, vs_z, CON_Z, R),
        Ins(O.vsplats, KV, vs_c, _f32_con(fn, 2.0), R),
        Ins(O.vmuls, KV, v_mul, va, vb),
        Ins(O.vadds, KV, v_add, v_mul, vs_reg),
        Ins(O.vsubs, KV, v_sub, v_add, vs_z),
        Ins(O.vdivs, KV, v_div, v_sub, vs_c),
        Ins(O.vsubs, KV, v_fin, vs_c, v_div),
        Ins(O.vstore, KW, R, v_div, pout),
        Ins(O.add, KL, p1, pout, get_con(stride, fn)),
        Ins(O.vstore, KW, R, v_fin, p1),
        Ins(O.vredadds, KS, res, v_div, R),
    ]
    b.jmp.type = J.rets
    b.jmp.arg = res
    return fn


def _build_i8_ops(strings: StringTable, *, stride: int = 16) -> Fn:
    """
    `i8_ops(uint8_t *a, uint8_t *b, uint8_t *out, int32_t s) -> int32_t`
    Exercises `vsplatb` (reg + const), `vaddb`, `vsubb`, `vredaddb`, `vredandb`, `vredorb`, `vredxorb`.
    Returns `(r_add & 0xFF) | ((r_and & 0xFF) << 8) | ((r_or & 0xFF) << 16) | ((r_xor & 0xFF) << 24)`.
    """

    fn, b = _make_fn('i8_ops')
    pa, pb, pout, ps = (new_tmp(n, k, fn) for n, k in (('pa', KL), ('pb', KL), ('pout', KL), ('ps', KW)))
    va, vb = new_tmp('va', KV, fn), new_tmp('vb', KV, fn)
    vs_reg, vs_con = new_tmp('vs_reg', KV, fn), new_tmp('vs_con', KV, fn)
    v_add, v_sub, v_mix = new_tmp('v_add', KV, fn), new_tmp('v_sub', KV, fn), new_tmp('v_mix', KV, fn)
    r_add, r_and, r_or, r_xor = (new_tmp(n, KW, fn) for n in ('r_add', 'r_and', 'r_or', 'r_xor'))
    e_add, e_and, e_or, e_xor = (new_tmp(n, KW, fn) for n in ('e_add', 'e_and', 'e_or', 'e_xor'))
    s1, s2, s3, o1, o2, res = (new_tmp(n, KW, fn) for n in ('s1', 's2', 's3', 'o1', 'o2', 'res'))
    p1 = new_tmp('p1', KL, fn)
    b.ins = [
        Ins(O.par, KL, pa, R, R),
        Ins(O.par, KL, pb, R, R),
        Ins(O.par, KL, pout, R, R),
        Ins(O.par, KW, ps, R, R),
        Ins(O.vload, KV, va, pa, R),
        Ins(O.vload, KV, vb, pb, R),
        Ins(O.vsplatb, KV, vs_reg, ps, R),
        Ins(O.vsplatb, KV, vs_con, get_con(5, fn), R),
        Ins(O.vaddb, KV, v_add, va, vb),
        Ins(O.vsubb, KV, v_sub, vs_reg, v_add),
        Ins(O.vxor, KV, v_mix, v_sub, vs_con),
        Ins(O.vstore, KW, R, v_add, pout),
        Ins(O.add, KL, p1, pout, get_con(stride, fn)),
        Ins(O.vstore, KW, R, v_mix, p1),
        Ins(O.vredaddb, KW, r_add, v_add, R),
        Ins(O.vredandb, KW, r_and, va, R),
        Ins(O.vredorb, KW, r_or, vb, R),
        Ins(O.vredxorb, KW, r_xor, v_mix, R),
        Ins(O.extub, KW, e_add, r_add, R),
        Ins(O.extub, KW, e_and, r_and, R),
        Ins(O.extub, KW, e_or, r_or, R),
        Ins(O.extub, KW, e_xor, r_xor, R),
        Ins(O.shl, KW, s1, e_and, get_con(8, fn)),
        Ins(O.shl, KW, s2, e_or, get_con(16, fn)),
        Ins(O.shl, KW, s3, e_xor, get_con(24, fn)),
        Ins(O.or_, KW, o1, e_add, s1),
        Ins(O.or_, KW, o2, o1, s2),
        Ins(O.or_, KW, res, o2, s3),
    ]
    b.jmp.type = J.retw
    b.jmp.arg = res
    return fn


##
# 1. Foundation, IR, options, and target geometry tests.


def test_kv_class_ops_options_and_targets():
    assert KV == 7
    assert kbase(KV) == 1
    assert kwide(KV) == 1
    assert (KS | KV) == KV
    assert (KD | KV) == KV
    assert kbase(KW) == 0 and kbase(KL) == 0 and kbase(KS) == 1 and kbase(KD) == 1

    assert NOP > 256
    vec_ops = (
        O.vload, O.vstore,
        O.vsplatl, O.vsplatd, O.vsplatw, O.vsplats, O.vsplath, O.vsplatb,
        O.vaddl, O.vsubl, O.vand, O.vor, O.vxor,
        O.vaddd, O.vsubd, O.vmuld, O.vdivd, O.vmind, O.vmaxd,
        O.vaddw, O.vsubw, O.vmulw, O.vminsw, O.vmaxsw, O.vminuw, O.vmaxuw,
        O.vadds, O.vsubs, O.vmuls, O.vdivs, O.vmins, O.vmaxs,
        O.vaddh, O.vsubh, O.vmulh, O.vminsh, O.vmaxsh, O.vminuh, O.vmaxuh,
        O.vaddb, O.vsubb, O.vminsb, O.vmaxsb, O.vminub, O.vmaxub,
        O.vnegl, O.vnegw, O.vnegh, O.vnegb, O.vnegd, O.vnegs, O.vsqrtd,
        O.vshll, O.vshrl, O.vshlw, O.vshrw, O.vsarw, O.vshlh, O.vshrh, O.vsarh,
        O.vredaddl, O.vredandl, O.vredorl, O.vredxorl, O.vredaddd,
        O.vredaddw, O.vredandw, O.vredorw, O.vredxorw, O.vredadds,
        O.vredaddh, O.vredandh, O.vredorh, O.vredxorh,
        O.vredaddb, O.vredandb, O.vredorb, O.vredxorb,
        O.vget0,
    )
    for op in vec_ops:
        assert is_vec(op)
        assert not is_load(op)
        assert not is_store(op)
        assert len(optab[op].argcls[0]) == 8
        assert len(optab[op].argcls[1]) == 8
    assert is_vred(O.vredaddl) and is_vred(O.vredaddh) and is_vred(O.vredxorb)
    assert is_vshift(O.vshll) and is_vshift(O.vsarh) and not is_vshift(O.vsqrtd)
    assert not is_vred(O.vdivd) and not is_vred(O.vget0)
    assert not is_vec(O.load)
    assert not is_vec(O.storel)
    assert not is_vec(O.xxorm)

    assert loadsz(Ins(O.vload, KV, R, R, R)) == 16
    assert loadsz(Ins(O.load, KV, R, R, R)) == 16
    assert storesz(Ins(O.vstore, KW, R, R, R)) == 16

    assert amd64_targ.t_amd64_sysv().vbytes == 16
    assert not amd64_targ.t_amd64_sysv().avx2
    assert not amd64_targ.t_amd64_sysv().has_vmulw
    assert not amd64_targ.t_amd64_sysv().vsave_full
    assert amd64_targ.t_amd64_sysv(avx2=True).vbytes == 32
    assert amd64_targ.t_amd64_sysv(avx2=True).avx2
    assert amd64_targ.t_amd64_sysv(avx2=True).has_vmulw
    assert amd64_targ.t_amd64_apple(avx2=True).vbytes == 32
    assert amd64_targ.t_amd64_win().vbytes == 16
    assert amd64_targ.t_amd64_win().vsave_full
    assert amd64_targ.t_amd64_win(avx2=True).vbytes == 32
    assert not amd64_targ.t_amd64_win(avx2=True).vsave_full
    assert arm64_targ.t_arm64().vbytes == 16
    assert arm64_targ.t_arm64().has_vmulw
    assert not arm64_targ.t_arm64().vsave_full
    assert arm64_targ.t_arm64_apple().vbytes == 16
    assert rv64_targ.t_rv64().vbytes == 0

    assert format_cpu_caps('amd64', CPU_CAP_AMD64_AVX2) == 'avx2'
    assert format_cpu_caps('amd64', CPU_CAP_AMD64_POPCNT | CPU_CAP_AMD64_AVX2) == 'popcnt+avx2'
    assert parse_cpu_caps('amd64', 'avx2') == CPU_CAP_AMD64_AVX2
    assert parse_cpu_caps('amd64', 'popcnt+avx2') == (CPU_CAP_AMD64_POPCNT | CPU_CAP_AMD64_AVX2)

    opts = CompileOptions()
    assert not opts.vectorize
    assert not opts.vectorize_fast_math
    assert DebugFlags.from_str('V').vect
    assert not DebugFlags.from_str('S').vect


def test_ir_dump_prints_kv_class():
    st = StringTable()
    fn = _build_dot_f64_loop(st)
    buf = io.StringIO()
    dump.print_fn(fn, buf, strings=st)
    text = buf.getvalue()
    assert '=v phi ' in text
    assert '=v vload ' in text
    assert '=v vmuld ' in text
    assert '=d vredaddd ' in text


##
# 2. Direct amd64 two-address & KV copy/reduction emitter parity tests.


@pytest.mark.parametrize('op', [O.vsubl, O.vsubd, O.vdivd, O.vsubw, O.vsubs, O.vdivs, O.vsubb])
def test_amd64_vec_two_address_preserves_operands_and_matches_text(op):
    for avx2 in (False, True):
        target = amd64_targ.t_amd64_sysv(avx2=avx2)
        ins = Ins(op, KV, TMP(XMM0), TMP(XMM1), TMP(XMM0))
        original = ins.copy()
        f = io.StringIO()
        e = Amd64EmitEnv(Fn(), f)
        _Amd64SysvEmitfn(target, StringTable(), EmitState())._emitins(ins, e)
        assert ins == original
        if avx2:
            assert '%ymm0' in f.getvalue() and '%ymm15' not in f.getvalue()

        out = AsmOut(Arch.AMD64)
        _Amd64SysvAsmEmitfn(target, StringTable(), EmitState(), out)._emitins(ins, e)
        assert ins == original
        assert out.assembler.finish().data == assemble_text('.text\n' + f.getvalue(), Arch.AMD64).sections[0].data


@pytest.mark.parametrize('avx2', [False, True])
def test_amd64_kv_copy_forms_match_text(avx2):
    target = amd64_targ.t_amd64_sysv(avx2=avx2)
    fn = Fn()
    fn.slot = 16
    cases = [
        Ins(O.copy, KV, TMP(XMM0), TMP(XMM1), R),
        Ins(O.copy, KV, TMP(XMM0), SLOT(0), R),
        Ins(O.copy, KV, SLOT(0), TMP(XMM1), R),
        Ins(O.copy, KV, SLOT(8), SLOT(0), R),
    ]
    for ins in cases:
        f = io.StringIO()
        e = Amd64EmitEnv(fn, f)
        e.fp = RBP
        _Amd64SysvEmitfn(target, StringTable(), EmitState())._emitins(ins, e)
        if avx2:
            assert '%ymm' in f.getvalue()
        out = AsmOut(Arch.AMD64)
        e2 = Amd64EmitEnv(fn)
        e2.fp = RBP
        _Amd64SysvAsmEmitfn(target, StringTable(), EmitState(), out)._emitins(ins, e2)
        assert out.assembler.finish().data == assemble_text('.text\n' + f.getvalue(), Arch.AMD64).sections[0].data


@pytest.mark.parametrize('target_fn', [arm64_targ.t_arm64, arm64_targ.t_arm64_apple])
def test_arm64_kv_copy_and_swap_forms_match_text(target_fn):
    target = target_fn()
    dialect = AsmDialect.MACHO if target.apple else AsmDialect.ELF
    fn = Fn()
    fn.slot = 12
    # SLOT(0) -> offset 16 (16-byte aligned: direct ldr/str q, [x29, 16]);
    # SLOT(2) -> offset 24 (8-byte-only aligned: fixed up via O.addr + ldr/str q, [x17/x18]).
    cases = [
        Ins(O.copy, KV, TMP(V0), TMP(V1), R),
        Ins(O.copy, KV, TMP(V0), SLOT(0), R),
        Ins(O.copy, KV, TMP(V0), SLOT(2), R),
        Ins(O.copy, KV, SLOT(0), TMP(V1), R),
        Ins(O.copy, KV, SLOT(2), TMP(V1), R),
        Ins(O.copy, KV, SLOT(6), SLOT(0), R),
        Ins(O.copy, KV, SLOT(2), SLOT(6), R),
        Ins(O.swap, KV, R, TMP(V0), TMP(V1)),
    ]
    for ins in cases:
        f = io.StringIO()
        e = Arm64EmitEnv(fn, f)
        e.frame = 48
        _Arm64Emitfn(target, StringTable(), EmitState())._emitins(ins, e)
        out = AsmOut(Arch.ARM64)
        e2 = Arm64EmitEnv(fn)
        e2.frame = 48
        _Arm64AsmEmitfn(target, StringTable(), EmitState(), out)._emitins(ins, e2)
        assert out.assembler.finish().data == assemble_text(
            '.text\n' + f.getvalue(), Arch.ARM64, dialect=dialect,
        ).sections[0].data


##
# 3. Stack-slot reuse (`narrow` and `wide`) with 16-byte KV spill slots.


@pytest.mark.parametrize('prefer_high', [False, True])
def test_reuse_slots_narrow_kv_disjoint_and_interfering(prefer_high):
    fn, b = _make_fn('stack_kv_narrow')
    # Three 16-byte KV slots (4 units each) + one 8-byte KL slot:
    # slot 0 and slot 4 are disjoint (can share); slot 8 interferes with slot 0 (cannot share slot 0).
    fn.slot = 16
    fn.tmp = [Tmp(cls=KV, slot=0), Tmp(cls=KV, slot=4), Tmp(cls=KV, slot=8), Tmp(cls=KL, slot=12)]
    b.ins = [
        Ins(O.vstore, KW, R, TMP(1), SLOT(0)),
        Ins(O.vstore, KW, R, TMP(2), SLOT(8)),
        Ins(O.load, KV, TMP(1), SLOT(0), R),
        Ins(O.vstore, KW, R, TMP(1), SLOT(4)),
        Ins(O.load, KV, TMP(1), SLOT(4), R),
        Ins(O.load, KV, TMP(2), SLOT(8), R),
        Ins(O.storel, KW, R, TMP(3), SLOT(12)),
        Ins(O.load, KL, TMP(3), SLOT(12), R),
    ]
    b.jmp.type = J.ret0
    cfg.fill_cfg(fn)
    assert reuse_slots(fn, 0, prefer_high=prefer_high)
    assert fn.slot == 8  # shrunk from 16 four-byte units (64B) to 8 four-byte units (32B)
    # Disjoint KV slots share; interfering KV slots do not overlap in [pos, pos+4).
    s0, s4, s8, s12 = (t.slot for t in fn.tmp)
    assert s0 % 2 == 0 and s4 % 2 == 0 and s8 % 2 == 0 and s12 % 2 == 0
    assert abs(s0 - s8) >= 4
    assert abs(s4 - s8) >= 4


@pytest.mark.parametrize('prefer_high', [False, True])
def test_reuse_slots_wide_kv_colors_without_word_straddle(prefer_high):
    fn, b = _make_fn('stack_kv_wide')
    # Create 70 non-overlapping spill slots (mix of KV=4 and KL=2) to force the wide (nslot > 58) path.
    ins: list[Ins] = []
    tmps: list[Tmp] = []
    s = 0
    # Keep 2 KV slots live across the whole function so they interfere with everything else.
    live_a, live_b = 0, 4
    tmps.append(Tmp(cls=KV, slot=live_a))
    tmps.append(Tmp(cls=KV, slot=live_b))
    ins.append(Ins(O.vstore, KW, R, TMP(1), SLOT(live_a)))
    ins.append(Ins(O.vstore, KW, R, TMP(2), SLOT(live_b)))
    s = 8
    for k in range(68):
        if k % 3 == 0:
            tmps.append(Tmp(cls=KV, slot=s))
            ins.append(Ins(O.vstore, KW, R, TMP(3), SLOT(s)))
            ins.append(Ins(O.load, KV, TMP(3), SLOT(s), R))
            s += 4
        else:
            tmps.append(Tmp(cls=KL, slot=s))
            ins.append(Ins(O.storel, KW, R, TMP(4), SLOT(s)))
            ins.append(Ins(O.load, KL, TMP(4), SLOT(s), R))
            s += 2
    ins.append(Ins(O.load, KV, TMP(1), SLOT(live_a), R))
    ins.append(Ins(O.load, KV, TMP(2), SLOT(live_b), R))
    fn.slot = s
    fn.tmp = tmps
    b.ins = ins
    b.jmp.type = J.ret0
    cfg.fill_cfg(fn)
    assert reuse_slots(fn, 0, prefer_high=prefer_high)
    # 2 live KV (8 units) + 1 shared scratch KV (4 units) = 12 four-byte units!
    assert fn.slot == 12
    sa, sb = fn.tmp[0].slot, fn.tmp[1].slot
    assert abs(sa - sb) >= 4
    for t in fn.tmp[2:]:
        w = 4 if t.cls == KV else 2
        assert t.slot % 2 == 0
        assert t.slot + w <= sa or t.slot >= sa + 4
        assert t.slot + w <= sb or t.slot >= sb + 4


@pytest.mark.parametrize('prefer_high', [False, True])
def test_reuse_slots_narrow_and_wide_kv_32byte(prefer_high):
    # Narrow path with 32-byte (8-unit) AVX2 KV slots: two disjoint + one interfering + one KL.
    fn, b = _make_fn('stack_kv32_narrow')
    fn.slot = 28
    fn.tmp = [Tmp(cls=KV, slot=0), Tmp(cls=KV, slot=8), Tmp(cls=KV, slot=16), Tmp(cls=KL, slot=24)]
    b.ins = [
        Ins(O.vstore, KW, R, TMP(1), SLOT(0)),
        Ins(O.vstore, KW, R, TMP(2), SLOT(16)),
        Ins(O.load, KV, TMP(1), SLOT(0), R),
        Ins(O.vstore, KW, R, TMP(1), SLOT(8)),
        Ins(O.load, KV, TMP(1), SLOT(8), R),
        Ins(O.load, KV, TMP(2), SLOT(16), R),
        Ins(O.storel, KW, R, TMP(3), SLOT(24)),
        Ins(O.load, KL, TMP(3), SLOT(24), R),
    ]
    b.jmp.type = J.ret0
    cfg.fill_cfg(fn)
    assert reuse_slots(fn, 0, prefer_high=prefer_high, vbytes=32)
    assert fn.slot == 16  # 2 live 8-unit KV slots (64B) instead of 28 units (112B)
    s0, s8, s16, s24 = (t.slot for t in fn.tmp)
    assert s0 % 2 == 0 and s8 % 2 == 0 and s16 % 2 == 0 and s24 % 2 == 0
    assert abs(s0 - s16) >= 8
    assert abs(s8 - s16) >= 8

    # Wide path (> 58 slots) with 32-byte (8-unit) KV slots: 2 live KV + 68 disjoint mixed KV/KL.
    fn2, b2 = _make_fn('stack_kv32_wide')
    ins: list[Ins] = []
    tmps: list[Tmp] = []
    live_a, live_b = 0, 8
    tmps.extend([Tmp(cls=KV, slot=live_a), Tmp(cls=KV, slot=live_b)])
    ins.append(Ins(O.vstore, KW, R, TMP(1), SLOT(live_a)))
    ins.append(Ins(O.vstore, KW, R, TMP(2), SLOT(live_b)))
    s = 16
    for k in range(68):
        if k % 3 == 0:
            tmps.append(Tmp(cls=KV, slot=s))
            ins.append(Ins(O.vstore, KW, R, TMP(3), SLOT(s)))
            ins.append(Ins(O.load, KV, TMP(3), SLOT(s), R))
            s += 8
        else:
            tmps.append(Tmp(cls=KL, slot=s))
            ins.append(Ins(O.storel, KW, R, TMP(4), SLOT(s)))
            ins.append(Ins(O.load, KL, TMP(4), SLOT(s), R))
            s += 2
    ins.append(Ins(O.load, KV, TMP(1), SLOT(live_a), R))
    ins.append(Ins(O.load, KV, TMP(2), SLOT(live_b), R))
    fn2.slot = s
    fn2.tmp = tmps
    b2.ins = ins
    b2.jmp.type = J.ret0
    cfg.fill_cfg(fn2)
    assert reuse_slots(fn2, 0, prefer_high=prefer_high, vbytes=32)
    assert fn2.slot == 24  # 2 live 8-unit KV (16) + 1 shared scratch 8-unit KV (8)
    sa, sb = fn2.tmp[0].slot, fn2.tmp[1].slot
    assert abs(sa - sb) >= 8
    for t in fn2.tmp[2:]:
        w = 8 if t.cls == KV else 2
        assert t.slot % 2 == 0
        assert t.slot + w <= sa or t.slot >= sa + 8
        assert t.slot + w <= sb or t.slot >= sb + 8


##
# 4. Dual-path (text `emitfn` vs direct `asmemitfn`) byte-for-byte parity across targets & modes.


_ALL_BUILDERS: ta.Sequence[tuple[str, ta.Sequence[ta.Callable[[StringTable], Fn]]]] = (
    ('i64_ops', (_build_i64_ops,)),
    ('f64_ops', (_build_f64_ops,)),
    ('i32_ops', (_build_i32_ops,)),
    ('f32_ops', (_build_f32_ops,)),
    ('i8_ops', (_build_i8_ops,)),
    ('dot_f64_loop', (_build_dot_f64_loop,)),
    ('kv_swap_loop', (_build_kv_swap_loop,)),
    ('kv_spill34', (_build_kv_high_pressure_spill,)),
    ('kv_across_call', (_build_clobber_callee, _build_kv_live_across_call)),
    ('vstore_barrier', (_build_vstore_barrier,)),
    ('kv_coldsink', (_build_clobber_callee, _build_kv_coldsink)),
)


@pytest.mark.parametrize('target', sorted(_BINARY_TARGETS))
@pytest.mark.parametrize('textonly', [False, True])
@pytest.mark.parametrize(('case_name', 'builders'), _ALL_BUILDERS, ids=[c[0] for c in _ALL_BUILDERS])
def test_dual_path_vec_emit_matches_asmemit(target, textonly, case_name, builders):
    opts = CompileOptions(textonly=textonly)
    asm_text, img_text, img_direct = _link_both(builders, target, options=opts)
    if target.endswith('_avx2'):
        assert 'vzeroupper' in asm_text
    assert img_direct.data == img_text.data, f'{case_name} on {target} (textonly={textonly})'
    for name, addr in img_direct.symbols.items():
        assert img_text.symbols.get(name) == addr, name


@pytest.mark.parametrize('target', ['amd64_sysv_avx2', 'amd64_apple_avx2', 'arm64', 'arm64_apple'])
def test_dual_path_vmulw_emit_matches_asmemit(target):
    asm_text, img_text, img_direct = _link_both((_build_vmulw_ops,), target)
    assert ('vpmulld' in asm_text) if 'avx2' in target else ('mul\tv' in asm_text)
    assert img_direct.data == img_text.data


def test_amd64_win_saves_xmm15_for_vector_ops():
    asm = _compile_fns_text((_build_i64_ops, _build_f64_ops), 'amd64_win')
    assert 'movups %xmm15' in asm
    assert 'paddq' in asm
    assert 'addpd' in asm
    assert 'pshufd $238' in asm

    asm_avx2 = _compile_fns_text((_build_i64_ops, _build_i32_ops, _build_vmulw_ops), 'amd64_win_avx2')
    assert 'vpaddq' in asm_avx2 and 'vpmulld' in asm_avx2 and 'vzeroupper' in asm_avx2
    assert 'movups %xmm15' in asm_avx2


##
# 5. Live native amd64_sysv JIT execution verifying numerical correctness of every O.v* op,
#    loop, swap cycle, 34-live spill, and call-across-live-KV.


@pytest.mark.skipif(harness.native_target() != 'amd64_sysv', reason='native amd64_sysv JIT test')
def test_live_jit_amd64_all_vec_ops():
    builders = (
        _build_i64_ops,
        _build_f64_ops,
        _build_dot_f64_loop,
        _build_kv_swap_loop,
        _build_kv_high_pressure_spill,
        _build_clobber_callee,
        _build_kv_live_across_call,
        _build_vstore_barrier,
        _build_kv_coldsink,
    )
    opts = CompileOptions.for_jit()
    mod = _compile_fns_asm(builders, 'amd64_sysv', options=opts)
    # Also verify exact byte-identity against text path for the full linked module.
    asm_text = _compile_fns_text(builders, 'amd64_sysv', options=opts)
    mod_text = assemble_text(asm_text, Arch.AMD64, dialect=AsmDialect.ELF)

    probe = link_module(Amd64Linker(), mod, base=0)
    probe_text = link_module(Amd64Linker(), mod_text, base=0)
    assert probe.data == probe_text.data

    exe = map_executable(bytes(len(probe.data)))
    try:
        image = link_module(Amd64Linker(), mod, base=exe.address)
        exe.write(image.data, 0)

        # 1. i64_ops
        a_i = (ct.c_int64 * 2)(0x123456789ABCDEF0, -0x0F0E0D0C0B0A0908)
        b_i = (ct.c_int64 * 2)(0x0011223344556677, 0x0101010101010101)
        out_i = (ct.c_int64 * 10)()
        s_val = 0x55AA00FF00FF55AA
        fn_i64 = ct.CFUNCTYPE(ct.c_int64, ct.c_void_p, ct.c_void_p, ct.c_void_p, ct.c_int64)(
            image.address_of('i64_ops'),
        )
        got_i = fn_i64(ct.addressof(a_i), ct.addressof(b_i), ct.addressof(out_i), s_val)
        mask64 = (1 << 64) - 1

        def s64(x: int) -> int:
            x &= mask64
            return x - (1 << 64) if x >= (1 << 63) else x

        va = [a_i[0], a_i[1]]
        vb = [b_i[0], b_i[1]]
        v_add = [s64(va[j] + vb[j]) for j in range(2)]
        v_sub = [s64(va[j] - vb[j]) for j in range(2)]
        v_rsub = [s64(vb[j] - va[j]) for j in range(2)]
        v_and = [s64(va[j] & vb[j]) for j in range(2)]
        v_or = [s64(va[j] | vb[j]) for j in range(2)]
        v_xor = [s64(va[j] ^ vb[j]) for j in range(2)]
        exp_out = [
            *v_add,
            *v_sub,
            s64(v_and[0] | s_val), s64(v_and[1] | s_val),
            s64(v_rsub[0] ^ 0x0102030405060708), s64(v_rsub[1] ^ 0x0102030405060708),
            s64(va[0] + 7), s64(va[1] + 7),
        ]
        assert list(out_i) == exp_out
        exp_ret = s64(
            s64(v_add[0] + v_add[1])
            + s64(v_or[0] & v_or[1])
            + s64(v_and[0] | v_and[1])
            + s64(v_xor[0] ^ v_xor[1]),
        )
        assert got_i == exp_ret

        # 2. f64_ops
        a_f = (ct.c_double * 2)(12.5, -7.25)
        b_f = (ct.c_double * 2)(3.0, 4.0)
        out_f = (ct.c_double * 10)()
        fn_f64 = ct.CFUNCTYPE(ct.c_double, ct.c_void_p, ct.c_void_p, ct.c_void_p, ct.c_double)(
            image.address_of('f64_ops'),
        )
        got_f = fn_f64(ct.addressof(a_f), ct.addressof(b_f), ct.addressof(out_f), 2.0)
        assert list(out_f) == [
            15.5, -3.25,
            9.5, -11.25,
            -9.5, 11.25,
            18.75, -14.5,
            15.0, -4.75,
        ]
        assert got_f == (18.75 + 9.5) + (-14.5 + -11.25)

        # 3. dot_f64_loop
        n_vecs = 16
        da = (ct.c_double * (2 * n_vecs))(*[float(k + 1) * 0.5 for k in range(2 * n_vecs)])
        db = (ct.c_double * (2 * n_vecs))(*[float((k % 5) - 2) for k in range(2 * n_vecs)])
        fn_dot = ct.CFUNCTYPE(ct.c_double, ct.c_void_p, ct.c_void_p, ct.c_int64)(image.address_of('dot_f64_loop'))
        got_dot = fn_dot(ct.addressof(da), ct.addressof(db), n_vecs)
        exp_dot = sum(da[k] * db[k] for k in range(2 * n_vecs))
        assert got_dot == pytest.approx(exp_dot, rel=1e-12)

        # 4. kv_swap_loop (odd and even iteration counts)
        sa = (ct.c_int64 * 2)(10, 20)
        sb = (ct.c_int64 * 2)(100, 200)
        fn_swap = ct.CFUNCTYPE(ct.c_int64, ct.c_void_p, ct.c_void_p, ct.c_int64)(image.address_of('kv_swap_loop'))
        # 1 iteration: loop exits with a_phi=sa, b_phi=sb (swap happens on back-edge for iter >= 2).
        assert fn_swap(ct.addressof(sa), ct.addressof(sb), 1) == 30 + 3 * 300
        assert fn_swap(ct.addressof(sa), ct.addressof(sb), 2) == 300 + 3 * 30
        assert fn_swap(ct.addressof(sa), ct.addressof(sb), 7) == 30 + 3 * 300
        assert fn_swap(ct.addressof(sa), ct.addressof(sb), 8) == 300 + 3 * 30

        # 5. kv_spill34 (34 simultaneously live KV vectors + KW tag)
        n_live = 34
        buf34 = (ct.c_int64 * (2 * n_live))(
            *[(k * 1000003 + 17) * (1 if k % 2 == 0 else -1) for k in range(2 * n_live)],
        )
        fn_sp = ct.CFUNCTYPE(ct.c_int64, ct.c_void_p, ct.c_int32)(image.address_of('kv_spill34'))
        got_sp = fn_sp(ct.addressof(buf34), -42)
        acc = [buf34[2 * (n_live - 1)], buf34[2 * (n_live - 1) + 1]]
        for k in range(n_live - 2, -1, -1):
            lo, hi = buf34[2 * k], buf34[2 * k + 1]
            if (k & 1) == 0:
                acc = [s64(acc[0] + lo), s64(acc[1] + hi)]
            else:
                acc = [s64(acc[0] - lo), s64(acc[1] - hi)]
        exp_sp = s64(s64(acc[0] + acc[1]) - 42)
        assert got_sp == exp_sp

        # 6. kv_across_call (verifies full 128-bit KV preservation across callee that clobbers XMM0..15)
        call_buf = (ct.c_int64 * 4)(0x1122334455667788, 0x0102030405060708, 0x1020304050607080, 0x0001000200030004)
        fn_call = ct.CFUNCTYPE(ct.c_int64, ct.c_void_p)(image.address_of('kv_across_call'))
        got_call = fn_call(ct.addressof(call_buf))
        callee_sum = sum(2 * (0x11110000 + k) for k in range(20))
        exp_call = s64(sum(call_buf) + callee_sum)
        assert got_call == exp_call

        # 7. vstore_barrier (must not forward stale storel or reorder across vstore)
        bar_dst = (ct.c_int64 * 2)(0, 0)
        bar_src = (ct.c_int64 * 2)(777, 888)
        fn_bar = ct.CFUNCTYPE(ct.c_int64, ct.c_void_p, ct.c_void_p)(image.address_of('vstore_barrier'))
        assert fn_bar(ct.addressof(bar_dst), ct.addressof(bar_src)) == 777 + 222
        assert list(bar_dst) == [777, 222]

        # 8. kv_coldsink (hot path + cold path with sunk KV spill across call)
        cs_buf = (ct.c_int64 * 2)(0x0102030405060708, 0x1020304050607080)
        fn_cs = ct.CFUNCTYPE(ct.c_int64, ct.c_void_p, ct.c_int32)(image.address_of('kv_coldsink'))
        assert fn_cs(ct.addressof(cs_buf), 0) == s64(cs_buf[0] + cs_buf[1])
        assert fn_cs(ct.addressof(cs_buf), 1) == s64(cs_buf[0] + cs_buf[1] + callee_sum)
    finally:
        exe.close()


##
# 6. Live arm64 execution under qemu-aarch64 (no cross-libc needed: uses paal/asm ElfWriter + cross-ld + qemu-aarch64).


def test_live_qemu_arm64_all_vec_ops():
    if not have_arm64_runner():
        pytest.skip('aarch64-linux-gnu-ld + qemu-aarch64 not available')

    builders = (
        _build_i64_ops,
        _build_f64_ops,
        _build_dot_f64_loop,
        _build_kv_swap_loop,
        _build_kv_high_pressure_spill,
        _build_clobber_callee,
        _build_kv_live_across_call,
        _build_vstore_barrier,
        _build_kv_coldsink,
    )
    # Verify exact byte-identity between text emitfn and direct asmemitfn for the arm64 vector functions.
    _, img_text, img_direct = _link_both(builders, 'arm64')
    assert img_direct.data == img_text.data

    # Compute expected reference results in Python so the QBE-compiled arm64 driver checks every value precisely.
    mask64 = (1 << 64) - 1

    def s64(x: int) -> int:
        x &= mask64
        return x - (1 << 64) if x >= (1 << 63) else x

    ai0, ai1 = 0x123456789ABCDEF0, -0x0F0E0D0C0B0A0908
    bi0, bi1 = 0x0011223344556677, 0x0101010101010101
    sv = 0x55AA00FF00FF55AA
    vadd = (s64(ai0 + bi0), s64(ai1 + bi1))
    vsub = (s64(ai0 - bi0), s64(ai1 - bi1))
    vrsub = (s64(bi0 - ai0), s64(bi1 - ai1))
    vand = (s64(ai0 & bi0), s64(ai1 & bi1))
    vor = (s64(ai0 | bi0), s64(ai1 | bi1))
    vxor = (s64(ai0 ^ bi0), s64(ai1 ^ bi1))
    exp_outi = [
        vadd[0], vadd[1],
        vsub[0], vsub[1],
        s64(vand[0] | sv), s64(vand[1] | sv),
        s64(vrsub[0] ^ 0x0102030405060708), s64(vrsub[1] ^ 0x0102030405060708),
        s64(ai0 + 7), s64(ai1 + 7),
    ]
    exp_ri = s64(
        s64(vadd[0] + vadd[1])
        + s64(vor[0] & vor[1])
        + s64(vand[0] | vand[1])
        + s64(vxor[0] ^ vxor[1]),
    )
    exp_outf = [15.5, -3.25, 9.5, -11.25, -9.5, 11.25, 18.75, -14.5, 15.0, -4.75]
    exp_rf = (18.75 + 9.5) + (-14.5 - 11.25)

    n_live = 34
    buf34 = [(k * 1000003 + 17) * (1 if k % 2 == 0 else -1) for k in range(2 * n_live)]
    acc = [buf34[2 * (n_live - 1)], buf34[2 * (n_live - 1) + 1]]
    for k in range(n_live - 2, -1, -1):
        if (k & 1) == 0:
            acc = [s64(acc[0] + buf34[2 * k]), s64(acc[1] + buf34[2 * k + 1])]
        else:
            acc = [s64(acc[0] - buf34[2 * k]), s64(acc[1] - buf34[2 * k + 1])]
    exp_sp = s64(s64(acc[0] + acc[1]) - 42)

    cb = [0x1122334455667788, 0x0102030405060708, 0x1020304050607080, 0x0001000200030004]
    exp_call = s64(sum(cb) + sum(2 * (0x11110000 + k) for k in range(20)))

    da = [float(k + 1) * 0.5 for k in range(8)]
    db = [float((k % 5) - 2) for k in range(8)]
    exp_dot = sum(da[k] * db[k] for k in range(8))

    # Build a QBE IL harness that calls every arm64 vector test function and returns 42 on pass or 1..N on fail.
    lines = [
        'export function w $run_all_arm64_tests() {',
        '@start',
        '  %ai =l alloc16 16',
        '  %bi =l alloc16 16',
        '  %outi =l alloc16 80',
        f'  storel {ai0}, %ai',
        '  %ai1 =l add %ai, 8',
        f'  storel {ai1}, %ai1',
        f'  storel {bi0}, %bi',
        '  %bi1 =l add %bi, 8',
        f'  storel {bi1}, %bi1',
        f'  %ri =l call $i64_ops(l %ai, l %bi, l %outi, l {sv})',
        f'  %c_ri =w ceql %ri, {exp_ri}',
        '  jnz %c_ri, @ok_ri, @fail1',
        '@ok_ri',
    ]
    for idx, val in enumerate(exp_outi):
        lines.extend([
            f'  %pi{idx} =l add %outi, {idx * 8}',
            f'  %vi{idx} =l loadl %pi{idx}',
            f'  %ci{idx} =w ceql %vi{idx}, {val}',
            f'  jnz %ci{idx}, @oki{idx}, @fail2',
            f'@oki{idx}',
        ])
    lines.extend([
        '  %af =l alloc16 16',
        '  %bf =l alloc16 16',
        '  %outf =l alloc16 80',
        f'  storel {f64_to_bits(12.5)}, %af',
        '  %af1 =l add %af, 8',
        f'  storel {f64_to_bits(-7.25)}, %af1',
        f'  storel {f64_to_bits(3.0)}, %bf',
        '  %bf1 =l add %bf, 8',
        f'  storel {f64_to_bits(4.0)}, %bf1',
        '  %rf =d call $f64_ops(l %af, l %bf, l %outf, d d_2.0)',
        '  %rf_b =l cast %rf',
        f'  %c_rf =w ceql %rf_b, {f64_to_bits(exp_rf)}',
        '  jnz %c_rf, @ok_rf, @fail3',
        '@ok_rf',
    ])
    for idx, fval in enumerate(exp_outf):
        lines.extend([
            f'  %pf{idx} =l add %outf, {idx * 8}',
            f'  %vf{idx} =l loadl %pf{idx}',
            f'  %cf{idx} =w ceql %vf{idx}, {f64_to_bits(fval)}',
            f'  jnz %cf{idx}, @okf{idx}, @fail4',
            f'@okf{idx}',
        ])
    lines.extend([
        '  %da =l alloc16 64',
        '  %db =l alloc16 64',
    ])
    for idx in range(8):
        lines.extend([
            f'  %pda{idx} =l add %da, {idx * 8}',
            f'  storel {f64_to_bits(da[idx])}, %pda{idx}',
            f'  %pdb{idx} =l add %db, {idx * 8}',
            f'  storel {f64_to_bits(db[idx])}, %pdb{idx}',
        ])
    lines.extend([
        '  %rdot =d call $dot_f64_loop(l %da, l %db, l 4)',
        '  %rdot_b =l cast %rdot',
        f'  %c_dot =w ceql %rdot_b, {f64_to_bits(exp_dot)}',
        '  jnz %c_dot, @ok_dot, @fail5',
        '@ok_dot',
        '  %sa =l alloc16 16',
        '  %sb =l alloc16 16',
        '  storel 10, %sa',
        '  %sa1 =l add %sa, 8',
        '  storel 20, %sa1',
        '  storel 100, %sb',
        '  %sb1 =l add %sb, 8',
        '  storel 200, %sb1',
        '  %sw1 =l call $kv_swap_loop(l %sa, l %sb, l 7)',
        '  %c_sw1 =w ceql %sw1, 930',
        '  jnz %c_sw1, @ok_sw1, @fail6',
        '@ok_sw1',
        '  %sw2 =l call $kv_swap_loop(l %sa, l %sb, l 8)',
        '  %c_sw2 =w ceql %sw2, 390',
        '  jnz %c_sw2, @ok_sw2, @fail7',
        '@ok_sw2',
        f'  %b34 =l alloc16 {len(buf34) * 8}',
    ])
    for idx, val in enumerate(buf34):
        lines.extend([
            f'  %p34_{idx} =l add %b34, {idx * 8}',
            f'  storel {val}, %p34_{idx}',
        ])
    lines.extend([
        '  %rsp =l call $kv_spill34(l %b34, w -42)',
        f'  %c_sp =w ceql %rsp, {exp_sp}',
        '  jnz %c_sp, @ok_sp, @fail8',
        '@ok_sp',
        '  %cb =l alloc16 32',
    ])
    for idx, val in enumerate(cb):
        lines.extend([
            f'  %pcb{idx} =l add %cb, {idx * 8}',
            f'  storel {val}, %pcb{idx}',
        ])
    lines.extend([
        '  %rc =l call $kv_across_call(l %cb)',
        f'  %c_rc =w ceql %rc, {exp_call}',
        '  jnz %c_rc, @ok_call, @fail9',
        '@ok_call',
        '  %bdst =l alloc16 16',
        '  %bsrc =l alloc16 16',
        '  storel 777, %bsrc',
        '  %bsrc1 =l add %bsrc, 8',
        '  storel 888, %bsrc1',
        '  %rbar =l call $vstore_barrier(l %bdst, l %bsrc)',
        '  %c_bar =w ceql %rbar, 999',
        '  jnz %c_bar, @ok_bar, @fail10',
        '@ok_bar',
        '  %rcs0 =l call $kv_coldsink(l %bsrc, w 0)',
        '  %c_cs0 =w ceql %rcs0, 1665',
        '  jnz %c_cs0, @ok_cs0, @fail11',
        '@ok_cs0',
        '  %rcs1 =l call $kv_coldsink(l %bsrc, w 1)',
        f'  %c_cs1 =w ceql %rcs1, {s64(1665 + sum(2 * (0x11110000 + k) for k in range(20)))}',
        '  jnz %c_cs1, @ok_all, @fail12',
        '@ok_all',
        '  ret 42',
        '@fail1', '  ret 1',
        '@fail2', '  ret 2',
        '@fail3', '  ret 3',
        '@fail4', '  ret 4',
        '@fail5', '  ret 5',
        '@fail6', '  ret 6',
        '@fail7', '  ret 7',
        '@fail8', '  ret 8',
        '@fail9', '  ret 9',
        '@fail10', '  ret 10',
        '@fail11', '  ret 11',
        '@fail12', '  ret 12',
        '}',
    ])
    harness_il = '\n'.join(lines) + '\n'

    target = arm64_targ.t_arm64()
    out = io.StringIO()
    drv = Driver(target, out)
    for build in builders:
        fn = build(drv.strings)
        typecheck(fn, lambda msg: (_ for _ in ()).throw(AssertionError(msg)))
        drv._func(fn)
    drv.parse(io.StringIO(harness_il), '-')
    nn(target.emitfin)(target, drv.emit_state, out)

    start_stub = (
        '.text\n'
        '.globl _start\n'
        '_start:\n'
        '\tbl run_all_arm64_tests\n'
        '\tmov x8, #93\n'
        '\t.word 0xd4000001\n'
    )
    mod = assemble_text(start_stub + out.getvalue(), Arch.ARM64, dialect=AsmDialect.ELF)
    rc = link_elf_and_run_arm64(ElfWriter(Arch.ARM64).write(mod))
    assert rc == 42, f'arm64 qemu vector test failed with exit code {rc}'


@pytest.mark.skipif(harness.native_target() != 'amd64_sysv', reason='native amd64_sysv JIT test')
@pytest.mark.parametrize('use_avx2', [False, True])
def test_live_jit_amd64_narrow_and_avx2_ops(use_avx2):
    if use_avx2 and not (host_cpu_caps('amd64') & CPU_CAP_AMD64_AVX2):
        pytest.skip('host CPU does not advertise AVX2')
    stride = 32 if use_avx2 else 16
    targ_name = 'amd64_sysv_avx2' if use_avx2 else 'amd64_sysv'
    builders: list[ta.Callable[[StringTable], Fn]] = [
        functools.partial(_build_i32_ops, stride=stride),
        functools.partial(_build_f32_ops, stride=stride),
        functools.partial(_build_i8_ops, stride=stride),
    ]
    if use_avx2:
        builders.extend([
            _build_vmulw_ops,
            _build_kv_high_pressure_spill,
            _build_clobber_callee,
            _build_kv_live_across_call,
        ])

    opts = CompileOptions.for_jit()
    mod = _compile_fns_asm(builders, targ_name, options=opts)
    asm_text = _compile_fns_text(builders, targ_name, options=opts)
    mod_text = assemble_text(asm_text, Arch.AMD64, dialect=AsmDialect.ELF)
    probe = link_module(Amd64Linker(), mod, base=0)
    assert probe.data == link_module(Amd64Linker(), mod_text, base=0).data

    exe = map_executable(bytes(len(probe.data)))
    try:
        image = link_module(Amd64Linker(), mod, base=exe.address)
        exe.write(image.data, 0)

        def s32(v: int) -> int:
            v &= 0xFFFFFFFF
            return v - 0x100000000 if v >= 0x80000000 else v

        def s64(v: int) -> int:
            v &= (1 << 64) - 1
            return v - (1 << 64) if v >= (1 << 63) else v

        # 1. i32_ops (4 lanes SSE2 / 8 lanes AVX2)
        n32 = stride // 4
        ai = (ct.c_int32 * n32)(*[s32(i * 1234567 - 50000) for i in range(n32)])
        bi = (ct.c_int32 * n32)(*[s32(i * 7654321 + 333) for i in range(n32)])
        oi = (ct.c_int32 * (n32 * 3))()
        sv = 0x13572468
        fn_i32 = ct.CFUNCTYPE(ct.c_int32, ct.c_void_p, ct.c_void_p, ct.c_void_p, ct.c_int32)(
            image.address_of('i32_ops'),
        )
        got_i32 = fn_i32(ct.addressof(ai), ct.addressof(bi), ct.addressof(oi), sv)
        exp_add = [s32(ai[k] + bi[k]) for k in range(n32)]
        exp_sub = [s32(ai[k] - bi[k]) for k in range(n32)]
        exp_rsub = [s32(sv - exp_add[k]) for k in range(n32)]
        exp_or = [(ai[k] & sv) | 7 for k in range(n32)]
        exp_xor = [s32(exp_sub[k] ^ 7) for k in range(n32)]
        assert list(oi[:n32]) == exp_add
        assert list(oi[n32:2 * n32]) == exp_rsub
        assert list(oi[2 * n32:3 * n32]) == exp_xor
        r_add = sum(exp_add)
        r_and = exp_or[0]
        r_or = exp_sub[0]
        r_xor = 0
        for k in range(1, n32):
            r_and &= exp_or[k]
            r_or |= exp_sub[k]
        for k in range(n32):
            r_xor ^= exp_xor[k]
        assert got_i32 == s32(s32(r_add + r_and) + (r_or ^ r_xor))

        # 2. f32_ops (4 lanes SSE2 / 8 lanes AVX2)
        af = (ct.c_float * n32)(*[float(k + 1) * 0.5 for k in range(n32)])
        bf = (ct.c_float * n32)(*[float(k + 2) * 0.25 for k in range(n32)])
        of = (ct.c_float * (n32 * 2))()
        fn_f32 = ct.CFUNCTYPE(ct.c_float, ct.c_void_p, ct.c_void_p, ct.c_void_p, ct.c_float)(
            image.address_of('f32_ops'),
        )
        got_f32 = fn_f32(ct.addressof(af), ct.addressof(bf), ct.addressof(of), 1.5)
        exp_div = [(af[k] * bf[k] + 1.5) / 2.0 for k in range(n32)]
        exp_fin = [2.0 - exp_div[k] for k in range(n32)]
        assert list(of[:n32]) == pytest.approx(exp_div, rel=1e-6)
        assert list(of[n32:2 * n32]) == pytest.approx(exp_fin, rel=1e-6)
        assert got_f32 == pytest.approx(sum(exp_div), rel=1e-6)

        # 3. i8_ops (16 lanes SSE2 / 32 lanes AVX2)
        n8 = stride
        ab = (ct.c_uint8 * n8)(*[(k * 13 + 7) & 0xFF for k in range(n8)])
        bb = (ct.c_uint8 * n8)(*[(k * 29 + 3) & 0xFF for k in range(n8)])
        ob = (ct.c_uint8 * (n8 * 2))()
        sb = 0x99
        fn_i8 = ct.CFUNCTYPE(ct.c_uint32, ct.c_void_p, ct.c_void_p, ct.c_void_p, ct.c_int32)(
            image.address_of('i8_ops'),
        )
        got_i8 = fn_i8(ct.addressof(ab), ct.addressof(bb), ct.addressof(ob), sb)
        exp_badd = [(ab[k] + bb[k]) & 0xFF for k in range(n8)]
        exp_bmix = [((sb - exp_badd[k]) ^ 5) & 0xFF for k in range(n8)]
        assert list(ob[:n8]) == exp_badd
        assert list(ob[n8:2 * n8]) == exp_bmix
        b_add = sum(exp_badd) & 0xFF
        b_and = 0xFF
        b_or = 0
        b_xor = 0
        for k in range(n8):
            b_and &= ab[k]
            b_or |= bb[k]
            b_xor ^= exp_bmix[k]
        assert got_i8 == (b_add | (b_and << 8) | (b_or << 16) | (b_xor << 24))

        if use_avx2:
            # 4. vmulw (8x i32 vpmulld)
            om = (ct.c_int32 * n32)()
            fn_mw = ct.CFUNCTYPE(ct.c_int32, ct.c_void_p, ct.c_void_p, ct.c_void_p)(image.address_of('vmulw_ops'))
            got_mw = fn_mw(ct.addressof(ai), ct.addressof(bi), ct.addressof(om))
            exp_mw = [s32(ai[k] * bi[k]) for k in range(n32)]
            assert list(om) == exp_mw
            assert got_mw == s32(sum(exp_mw))

            # 5. kv_spill34 with 34 live 256-bit YMM vectors (forces 32-byte spills!)
            buf34 = (ct.c_int64 * 70)(*[s64(k * 997 - 500) for k in range(70)])
            fn_sp = ct.CFUNCTYPE(ct.c_int64, ct.c_void_p, ct.c_int32)(image.address_of('kv_spill34'))
            # Each v[k] loads 4 i64s at offset k*16 bytes (k*2 i64s).
            acc = [buf34[33 * 2 + j] for j in range(4)]
            for k in range(32, -1, -1):
                cur = [buf34[k * 2 + j] for j in range(4)]
                if (k & 1) == 0:
                    acc = [s64(acc[j] + cur[j]) for j in range(4)]
                else:
                    acc = [s64(acc[j] - cur[j]) for j in range(4)]
            assert fn_sp(ct.addressof(buf34), -42) == s64(sum(acc) - 42)

            # 6. kv_across_call with 256-bit YMM vectors live across clobbering call + vzeroupper
            cb = (ct.c_int64 * 6)(10, 20, 30, 40, 50, 60)
            fn_call = ct.CFUNCTYPE(ct.c_int64, ct.c_void_p)(image.address_of('kv_across_call'))
            # v0 = cb[0..3], v1 = cb[2..5] (offset 16), clobber sums 20 splats x 4 lanes
            exp_clob = sum(4 * (0x11110000 + k) for k in range(20))
            assert fn_call(ct.addressof(cb)) == s64(sum(cb[0:4]) + sum(cb[2:6]) + exp_clob)
    finally:
        exe.close()


def test_live_qemu_arm64_narrow_vec_ops():
    if not have_arm64_runner():
        pytest.skip('aarch64-linux-gnu-ld + qemu-aarch64 not available')

    builders = (_build_i32_ops, _build_vmulw_ops, _build_f32_ops, _build_i8_ops)

    def s32(v: int) -> int:
        v &= 0xFFFFFFFF
        return v - 0x100000000 if v >= 0x80000000 else v

    ai = [s32(k * 100003 - 777) for k in range(4)]
    bi = [s32(k * 7919 + 13) for k in range(4)]
    sv = 0x13572468
    exp_add = [s32(ai[k] + bi[k]) for k in range(4)]
    exp_sub = [s32(ai[k] - bi[k]) for k in range(4)]
    exp_or = [(ai[k] & sv) | 7 for k in range(4)]
    exp_xor = [s32(exp_sub[k] ^ 7) for k in range(4)]
    r_and = exp_or[0] & exp_or[1] & exp_or[2] & exp_or[3]
    r_or = exp_sub[0] | exp_sub[1] | exp_sub[2] | exp_sub[3]
    r_xor = exp_xor[0] ^ exp_xor[1] ^ exp_xor[2] ^ exp_xor[3]
    exp_i32 = s32(s32(sum(exp_add) + r_and) + (r_or ^ r_xor))
    exp_mw = s32(sum(s32(ai[k] * bi[k]) for k in range(4)))

    ab = [(k * 13 + 7) & 0xFF for k in range(16)]
    bb = [(k * 29 + 3) & 0xFF for k in range(16)]
    sb = 0x99
    exp_badd = [(ab[k] + bb[k]) & 0xFF for k in range(16)]
    exp_bmix = [((sb - exp_badd[k]) ^ 5) & 0xFF for k in range(16)]
    b_add = sum(exp_badd) & 0xFF
    b_and = 0xFF
    b_or = 0
    b_xor = 0
    for k in range(16):
        b_and &= ab[k]
        b_or |= bb[k]
        b_xor ^= exp_bmix[k]
    exp_i8 = s32(b_add | (b_and << 8) | (b_or << 16) | (b_xor << 24))

    lines = [
        'export function w $run_arm64_narrow() {',
        '@start',
        '  %ai =l alloc16 16',
        '  %bi =l alloc16 16',
        '  %oi =l alloc16 48',
    ]
    for k in range(4):
        lines.append(f'  %pa{k} =l add %ai, {k * 4}')
        lines.append(f'  storew {ai[k]}, %pa{k}')
        lines.append(f'  %pb{k} =l add %bi, {k * 4}')
        lines.append(f'  storew {bi[k]}, %pb{k}')
    lines.extend([
        f'  %ri =w call $i32_ops(l %ai, l %bi, l %oi, w {sv})',
        f'  %ci =w ceqw %ri, {exp_i32}',
        '  jnz %ci, @t2, @f1',
        '@t2',
        '  %rm =w call $vmulw_ops(l %ai, l %bi, l %oi)',
        f'  %cm =w ceqw %rm, {exp_mw}',
        '  jnz %cm, @t3, @f2',
        '@t3',
        '  %af =l alloc16 16',
        '  %bf =l alloc16 16',
        '  %of =l alloc16 32',
    ])
    for k in range(4):
        lines.append(f'  %paf{k} =l add %af, {k * 4}')
        lines.append(f'  stores s_{(k + 1) * 0.5}, %paf{k}')
        lines.append(f'  %pbf{k} =l add %bf, {k * 4}')
        lines.append(f'  stores s_{(k + 2) * 0.25}, %pbf{k}')
    exp_fsum = sum(((k + 1) * 0.5 * (k + 2) * 0.25 + 1.5) / 2.0 for k in range(4))
    lines.extend([
        '  %rf =s call $f32_ops(l %af, l %bf, l %of, s s_1.5)',
        f'  %cf =w ceqs %rf, s_{exp_fsum}',
        '  jnz %cf, @t4, @f3',
        '@t4',
        '  %ab =l alloc16 16',
        '  %bb =l alloc16 16',
        '  %ob =l alloc16 32',
    ])
    for k in range(16):
        lines.append(f'  %pab{k} =l add %ab, {k}')
        lines.append(f'  storeb {ab[k]}, %pab{k}')
        lines.append(f'  %pbb{k} =l add %bb, {k}')
        lines.append(f'  storeb {bb[k]}, %pbb{k}')
    lines.extend([
        f'  %rb =w call $i8_ops(l %ab, l %bb, l %ob, w {sb})',
        f'  %cb =w ceqw %rb, {exp_i8}',
        '  jnz %cb, @ok, @f4',
        '@ok',
        '  ret 42',
        '@f1', '  ret 1',
        '@f2', '  ret 2',
        '@f3', '  ret 3',
        '@f4', '  ret 4',
        '}',
    ])

    target = arm64_targ.t_arm64()
    out = io.StringIO()
    drv = Driver(target, out)
    for build in builders:
        fn = build(drv.strings)
        typecheck(fn, lambda msg: (_ for _ in ()).throw(AssertionError(msg)))
        drv._func(fn)
    drv.parse(io.StringIO('\n'.join(lines) + '\n'), '-')
    nn(target.emitfin)(target, drv.emit_state, out)

    start_stub = (
        '.text\n'
        '.globl _start\n'
        '_start:\n'
        '\tbl run_arm64_narrow\n'
        '\tmov x8, #93\n'
        '\t.word 0xd4000001\n'
    )
    mod = assemble_text(start_stub + out.getvalue(), Arch.ARM64, dialect=AsmDialect.ELF)
    rc = link_elf_and_run_arm64(ElfWriter(Arch.ARM64).write(mod))
    assert rc == 42, f'arm64 qemu narrow vector test failed with exit code {rc}'


def _build_i16_ext_ops(strings: StringTable, *, has_ext_minmax: bool = False) -> Fn:
    """
    Exercises `vsplath`, `vaddh`, `vsubh`, `vmulh`, `vnegh`, `vshlh`, `vshrh`, `vsarh`, `vminsh`, `vmaxsh`,
    and all 4 16-bit horizontal reductions (plus `vminuh`/`vmaxuh`/`vminsw`/`vmaxsw`/`vminsb`/`vmaxsb` when enabled).
    """

    fn, b = _make_fn('i16_ext_ops')
    pa, pb, ps = new_tmp('pa', KL, fn), new_tmp('pb', KL, fn), new_tmp('ps', KW, fn)
    va, vb, vs = new_tmp('va', KV, fn), new_tmp('vb', KV, fn), new_tmp('vs', KV, fn)
    v1, v2, v3, v4 = (new_tmp(f'v{k}', KV, fn) for k in range(4))
    v5, v6, v7, v8 = (new_tmp(f'u{k}', KV, fn) for k in range(4))
    r1, r2, r3, r4 = (new_tmp(f'r{k}', KW, fn) for k in range(4))
    t1, t2, res = new_tmp('t1', KW, fn), new_tmp('t2', KW, fn), new_tmp('res', KW, fn)
    ins: list[Ins] = [
        Ins(O.par, KL, pa, R, R),
        Ins(O.par, KL, pb, R, R),
        Ins(O.par, KW, ps, R, R),
        Ins(O.vload, KV, va, pa, R),
        Ins(O.vload, KV, vb, pb, R),
        Ins(O.vsplath, KV, vs, ps, R),
        Ins(O.vaddh, KV, v1, va, vb),
        Ins(O.vsubh, KV, v2, vs, v1),
        Ins(O.vmulh, KV, v3, v2, vb),
        Ins(O.vnegh, KV, v4, v3, R),
        Ins(O.vshlh, KV, v5, v4, get_con(2, fn)),
        Ins(O.vshrh, KV, v6, v5, get_con(3, fn)),
        Ins(O.vsarh, KV, v7, v3, get_con(4, fn)),
        Ins(O.vminsh, KV, v8, v6, v7),
    ]
    cur = v8
    if has_ext_minmax:
        for op in (O.vmaxsh, O.vminuh, O.vmaxuh, O.vminsw, O.vmaxsw, O.vminuw, O.vmaxuw, O.vminsb, O.vmaxsb):
            nxt = new_tmp('mm', KV, fn)
            ins.append(Ins(op, KV, nxt, cur, va))
            cur = nxt
    ins.extend([
        Ins(O.vredaddh, KW, r1, cur, R),
        Ins(O.vredandh, KW, r2, va, R),
        Ins(O.vredorh, KW, r3, vb, R),
        Ins(O.vredxorh, KW, r4, v8, R),
        Ins(O.add, KW, t1, r1, r2),
        Ins(O.xor, KW, t2, r3, r4),
        Ins(O.add, KW, res, t1, t2),
    ])
    b.ins = ins
    b.jmp.type = J.retw
    b.jmp.arg = res
    return fn


@pytest.mark.parametrize(('target_name', 'targ_fn', 'arch', 'dialect', 'has_ext'), [
    ('amd64_sysv', amd64_targ.t_amd64_sysv, Arch.AMD64, AsmDialect.ELF, False),
    ('amd64_sysv_avx2', functools.partial(amd64_targ.t_amd64_sysv, avx2=True), Arch.AMD64, AsmDialect.ELF, True),
    ('amd64_apple', amd64_targ.t_amd64_apple, Arch.AMD64, AsmDialect.MACHO, False),
    ('arm64', arm64_targ.t_arm64, Arch.ARM64, AsmDialect.ELF, True),
    ('arm64_apple', arm64_targ.t_arm64_apple, Arch.ARM64, AsmDialect.MACHO, True),
])
@pytest.mark.parametrize('textonly', [False, True])
def test_dual_path_extended_vec_ops_parity(target_name, targ_fn, arch, dialect, has_ext, textonly):
    target = targ_fn()
    opts = CompileOptions(textonly=textonly)
    st1 = StringTable()
    fn1 = _build_i16_ext_ops(st1, has_ext_minmax=has_ext)
    typecheck(fn1, lambda msg: (_ for _ in ()).throw(AssertionError(msg)))
    out = io.StringIO()
    drv1 = Driver(target, out, options=opts, strings=st1)
    drv1._func(fn1)
    nn(target.emitfin)(target, drv1.emit_state, out)
    mod_text = assemble_text(out.getvalue(), arch, dialect=dialect)

    st2 = StringTable()
    fn2 = _build_i16_ext_ops(st2, has_ext_minmax=has_ext)
    asm_out = AsmOut(arch)
    drv2 = Driver(target, None, asm=asm_out, options=opts, strings=st2)
    drv2._func(fn2)
    mod_direct = asm_out.finish(target, drv2.emit_state)

    linker_cls = Amd64Linker if arch is Arch.AMD64 else Arm64Linker
    img_text = link_module(linker_cls(), mod_text, base=0x400000)
    img_direct = link_module(linker_cls(), mod_direct, base=0x400000)
    assert img_direct.data == img_text.data, target_name


_WIDEN_LOAD_OPS: tuple[int, ...] = (
    O.vloadzxbw,
    O.vloadsxbw,
    O.vloadzxbd,
    O.vloadsxbd,
    O.vloadzxwd,
    O.vloadsxwd,
    O.vloadzxbq,
    O.vloadsxbq,
    O.vloadzxwq,
    O.vloadsxwq,
    O.vloadzxdq,
    O.vloadsxdq,
    O.vloadsd,
)

_NARROW_STORE_OPS: tuple[int, ...] = (
    O.vstorehb,
    O.vstoredb,
    O.vstoredh,
    O.vstoreqw,
    O.vstoreqh,
    O.vstoreds,
)

_VABS_OPS: tuple[int, ...] = (
    O.vabsd,
    O.vabss,
    O.vabsl,
    O.vabsw,
    O.vabsh,
    O.vabsb,
)

_VCVT_OPS: tuple[int, ...] = (
    O.vswtofs,
    O.vstosiw,
    O.vswtofd,
    O.vdtosiw,
)


def _build_mixed_width_all_ops(strings: StringTable) -> Fn:
    """Exercises all widening loads, narrowing stores, vabs*, and vcvt* ops in one function for dual-path parity."""

    fn, b = _make_fn('mixed_width_all_ops')
    pin = new_tmp('pin', KL, fn)
    pout = new_tmp('pout', KL, fn)
    ins: list[Ins] = [
        Ins(O.par, KL, pin, R, R),
        Ins(O.par, KL, pout, R, R),
    ]
    acc = new_tmp('acc0', KV, fn)
    ins.append(Ins(O.vload, KV, acc, pin, R))
    off = 0
    for op in _WIDEN_LOAD_OPS:
        ptr = new_tmp(f'lp{off}', KL, fn)
        v = new_tmp(f'lv{off}', KV, fn)
        nxt = new_tmp(f'la{off}', KV, fn)
        ins.append(Ins(O.add, KL, ptr, pin, get_con(off, fn)))
        ins.append(Ins(op, KV, v, ptr, R))
        ins.append(Ins(O.vxor, KV, nxt, acc, v))
        acc = nxt
        off += 16
    for op in _VABS_OPS + _VCVT_OPS:
        v = new_tmp(f'uv{off}', KV, fn)
        nxt = new_tmp(f'ua{off}', KV, fn)
        ins.append(Ins(op, KV, v, acc, R))
        ins.append(Ins(O.vxor, KV, nxt, acc, v))
        acc = nxt
        off += 16
    soff = 0
    for op in _NARROW_STORE_OPS:
        ptr = new_tmp(f'sp{soff}', KL, fn)
        ins.append(Ins(O.add, KL, ptr, pout, get_con(soff, fn)))
        ins.append(Ins(op, KW, R, acc, ptr))
        soff += 16
    res = new_tmp('res', KL, fn)
    ins.append(Ins(O.vredxorl, KL, res, acc, R))
    b.ins = ins
    b.jmp.type = J.retl
    b.jmp.arg = res
    return fn


@pytest.mark.parametrize(('target_name', 'targ_fn', 'arch', 'dialect'), [
    (k, *v) for k, v in _BINARY_TARGETS.items()
])
@pytest.mark.parametrize('textonly', [False, True])
def test_dual_path_mixed_width_ops_parity(target_name, targ_fn, arch, dialect, textonly):
    target = targ_fn()
    opts = CompileOptions(textonly=textonly)
    st1 = StringTable()
    fn1 = _build_mixed_width_all_ops(st1)
    typecheck(fn1, lambda msg: (_ for _ in ()).throw(AssertionError(msg)))
    out = io.StringIO()
    drv1 = Driver(target, out, options=opts, strings=st1)
    drv1._func(fn1)
    nn(target.emitfin)(target, drv1.emit_state, out)
    mod_text = assemble_text(out.getvalue(), arch, dialect=dialect)

    st2 = StringTable()
    fn2 = _build_mixed_width_all_ops(st2)
    asm_out = AsmOut(arch)
    drv2 = Driver(target, None, asm=asm_out, options=opts, strings=st2)
    drv2._func(fn2)
    mod_direct = asm_out.finish(target, drv2.emit_state)

    linker_cls = Amd64Linker if arch is Arch.AMD64 else Arm64Linker
    img_text = link_module(linker_cls(), mod_text, base=0x400000)
    img_direct = link_module(linker_cls(), mod_direct, base=0x400000)
    assert img_direct.data == img_text.data, target_name


def _build_single_unary_or_load_store_fn(name: str, load_op: int, unary_op: int | None, store_op: int) -> Fn:
    """void name(void *src, void *dst): v = load_op(src); [v = unary_op(v)]; store_op(v, dst)."""

    fn, b = _make_fn(name)
    psrc = new_tmp('src', KL, fn)
    pdst = new_tmp('dst', KL, fn)
    v0 = new_tmp('v0', KV, fn)
    ins: list[Ins] = [
        Ins(O.par, KL, psrc, R, R),
        Ins(O.par, KL, pdst, R, R),
        Ins(load_op, KV, v0, psrc, R),
    ]
    v = v0
    if unary_op is not None:
        v1 = new_tmp('v1', KV, fn)
        ins.append(Ins(unary_op, KV, v1, v0, R))
        v = v1
    ins.append(Ins(store_op, KW, R, v, pdst))
    b.ins = ins
    b.jmp.type = J.ret0
    b.jmp.arg = R
    return fn


def _jit_run_vec_op(
        avx2: bool,
        load_op: int,
        unary_op: int | None,
        store_op: int,
        src_bytes: bytes,
        dst_len: int,
) -> bytes:
    target = amd64_targ.t_amd64_sysv(avx2=avx2)
    fn = _build_single_unary_or_load_store_fn('opfn', load_op, unary_op, store_op)
    typecheck(fn, lambda msg: (_ for _ in ()).throw(AssertionError(msg)))
    asm_out = AsmOut(Arch.AMD64)
    drv = Driver(target, None, asm=asm_out, options=CompileOptions(textonly=True))
    drv._func(fn)
    mod = asm_out.finish(target, drv.emit_state)
    probe = link_module(Amd64Linker(), mod, base=0)
    exe = map_executable(bytes(len(probe.data)))
    try:
        img = link_module(Amd64Linker(), mod, base=exe.address)
        exe.write(img.data, 0)
        call = ct.CFUNCTYPE(None, ct.c_void_p, ct.c_void_p)(img.address_of('opfn'))
        src_buf = (ct.c_ubyte * len(src_bytes))(*src_bytes)
        # Guard sentinel bytes after dst to prove zero over-write!
        guard = 8
        dst_buf = (ct.c_ubyte * (dst_len + guard))(*([0xA5] * (dst_len + guard)))
        call(ct.addressof(src_buf), ct.addressof(dst_buf))
        assert bytes(dst_buf[dst_len:]) == bytes([0xA5] * guard), 'store overwrote past exact byte width!'
        return bytes(dst_buf[:dst_len])
    finally:
        exe.close()


@pytest.mark.parametrize('avx2', [False, True])
def test_live_amd64_mixed_width_widen_narrow_abs_cvt(avx2):
    import math
    import struct

    if avx2 and not (host_cpu_caps('amd64') & CPU_CAP_AMD64_AVX2):
        pytest.skip('host CPU lacks AVX2')

    vbytes = 32 if avx2 else 16
    # 1. Widening loads -> vstore (exact vector lane contents)
    u8_vals = [(i * 37 + 13) & 0xFF for i in range(16)]
    i8_vals = [((v ^ 0x80) - 0x80) for v in u8_vals]
    u16_vals = [(i * 12345 + 0x8001) & 0xFFFF for i in range(8)]
    i16_vals = [((v ^ 0x8000) - 0x8000) for v in u16_vals]
    u32_vals = [0, 1, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, 0x12345678, 0xDEADBEEF, 0xCAFEBABE]
    i32_vals = [((v ^ 0x80000000) - 0x80000000) for v in u32_vals]
    f32_vals = [0.0, -0.0, 1.5, -2.25, 1e10, -1e-5, float('inf'), -float('inf')]

    n2, n4, n8 = vbytes // 2, vbytes // 4, vbytes // 8
    widen_cases: list[tuple[int, bytes, str, list]] = [
        (O.vloadzxbw, bytes(u8_vals[:n2]), f'<{n2}H', u8_vals[:n2]),
        (O.vloadsxbw, bytes(u8_vals[:n2]), f'<{n2}h', i8_vals[:n2]),
        (O.vloadzxbd, bytes(u8_vals[:n4]), f'<{n4}I', u8_vals[:n4]),
        (O.vloadsxbd, bytes(u8_vals[:n4]), f'<{n4}i', i8_vals[:n4]),
        (O.vloadzxwd, struct.pack(f'<{n4}H', *u16_vals[:n4]), f'<{n4}I', u16_vals[:n4]),
        (O.vloadsxwd, struct.pack(f'<{n4}h', *i16_vals[:n4]), f'<{n4}i', i16_vals[:n4]),
        (O.vloadzxbq, bytes(u8_vals[:n8]), f'<{n8}Q', u8_vals[:n8]),
        (O.vloadsxbq, bytes(u8_vals[:n8]), f'<{n8}q', i8_vals[:n8]),
        (O.vloadzxwq, struct.pack(f'<{n8}H', *u16_vals[:n8]), f'<{n8}Q', u16_vals[:n8]),
        (O.vloadsxwq, struct.pack(f'<{n8}h', *i16_vals[:n8]), f'<{n8}q', i16_vals[:n8]),
        (O.vloadzxdq, struct.pack(f'<{n8}I', *u32_vals[:n8]), f'<{n8}Q', u32_vals[:n8]),
        (O.vloadsxdq, struct.pack(f'<{n8}i', *i32_vals[:n8]), f'<{n8}q', i32_vals[:n8]),
    ]
    for lop, src, out_fmt, exp in widen_cases:
        raw = _jit_run_vec_op(avx2, lop, None, O.vstore, src, vbytes)
        assert list(struct.unpack(out_fmt, raw)) == exp, (avx2, O(lop).name)

    f32_n = vbytes // 8
    raw_sd = _jit_run_vec_op(avx2, O.vloadsd, None, O.vstore, struct.pack(f'<{f32_n}f', *f32_vals[:f32_n]), vbytes)
    got_sd = list(struct.unpack(f'<{f32_n}d', raw_sd))
    assert [math.copysign(1.0, x) for x in got_sd] == [math.copysign(1.0, x) for x in f32_vals[:f32_n]]
    assert got_sd == [float(x) for x in f32_vals[:f32_n]]

    # 2. Narrowing stores (exact low-bit truncation, NOT saturation!)
    h_in = [0x0000, 0x00FF, 0x0100, 0x7FFF, 0x8000, 0x80FF, 0xFF80, 0xFFFF,
            0x1234, 0x5678, 0x9ABC, 0xDEF0, 0x0080, 0xFF01, 0x01FE, 0xABCD][:vbytes // 2]
    got_hb = _jit_run_vec_op(avx2, O.vload, None, O.vstorehb, struct.pack(f'<{len(h_in)}H', *h_in), len(h_in))
    assert list(got_hb) == [x & 0xFF for x in h_in]

    w_in = [
        0x00000000, 0x000000FF, 0x00007FFF, 0x00008000,
        0xFFFF8000, 0xFFFFFFFF, 0x12345678, 0x80000080,
    ][:n4]
    got_db = _jit_run_vec_op(avx2, O.vload, None, O.vstoredb, struct.pack(f'<{len(w_in)}I', *w_in), len(w_in))
    assert list(got_db) == [x & 0xFF for x in w_in]
    got_dh = _jit_run_vec_op(avx2, O.vload, None, O.vstoredh, struct.pack(f'<{len(w_in)}I', *w_in), len(w_in) * 2)
    assert list(struct.unpack(f'<{len(w_in)}H', got_dh)) == [x & 0xFFFF for x in w_in]

    q_in = [0x0000000000000000, 0xFFFFFFFF80000000, 0x0123456789ABCDEF, 0x800000007FFFFFFF][:vbytes // 8]
    got_qw = _jit_run_vec_op(avx2, O.vload, None, O.vstoreqw, struct.pack(f'<{len(q_in)}Q', *q_in), len(q_in) * 4)
    assert list(struct.unpack(f'<{len(q_in)}I', got_qw)) == [x & 0xFFFFFFFF for x in q_in]
    got_qh = _jit_run_vec_op(avx2, O.vload, None, O.vstoreqh, struct.pack(f'<{len(q_in)}Q', *q_in), len(q_in) * 2)
    assert list(struct.unpack(f'<{len(q_in)}H', got_qh)) == [x & 0xFFFF for x in q_in]

    d_in = [0.0, -0.0, -3.5, 42.25][:vbytes // 8]
    got_ds = _jit_run_vec_op(avx2, O.vload, None, O.vstoreds, struct.pack(f'<{len(d_in)}d', *d_in), len(d_in) * 4)
    got_ds_vals = list(struct.unpack(f'<{len(d_in)}f', got_ds))
    assert got_ds_vals == [float(x) for x in d_in]
    assert math.copysign(1.0, got_ds_vals[1]) == -1.0

    # 3. Vector abs (including negative zero, INT_MIN wrapping, 0, positive, negative)
    d_abs_in = [-0.0, -3.5, 0.0, 42.25][:vbytes // 8]
    raw_absd = _jit_run_vec_op(avx2, O.vload, O.vabsd, O.vstore, struct.pack(f'<{len(d_abs_in)}d', *d_abs_in), vbytes)
    got_absd = list(struct.unpack(f'<{len(d_abs_in)}d', raw_absd))
    assert got_absd == [abs(x) for x in d_abs_in]
    assert math.copysign(1.0, got_absd[0]) == 1.0

    s_abs_in = [-0.0, -1.5, 0.0, 2.5, -100.0, 100.0, -0.25, 0.25][:vbytes // 4]
    raw_abss = _jit_run_vec_op(avx2, O.vload, O.vabss, O.vstore, struct.pack(f'<{len(s_abs_in)}f', *s_abs_in), vbytes)
    got_abss = list(struct.unpack(f'<{len(s_abs_in)}f', raw_abss))
    assert got_abss == [abs(x) for x in s_abs_in]
    assert math.copysign(1.0, got_abss[0]) == 1.0

    q_abs_in = [0, -1, -(1 << 63), (1 << 62) - 5][:vbytes // 8]
    raw_absl = _jit_run_vec_op(avx2, O.vload, O.vabsl, O.vstore, struct.pack(f'<{len(q_abs_in)}q', *q_abs_in), vbytes)
    exp_absl = [x if x == -(1 << 63) else abs(x) for x in q_abs_in]
    assert list(struct.unpack(f'<{len(q_abs_in)}q', raw_absl)) == exp_absl

    w_abs_in = [0, -1, -(1 << 31), 123456, -777777, 1, -2, 0x7FFFFFFF][:vbytes // 4]
    raw_absw = _jit_run_vec_op(avx2, O.vload, O.vabsw, O.vstore, struct.pack(f'<{len(w_abs_in)}i', *w_abs_in), vbytes)
    exp_absw = [x if x == -(1 << 31) else abs(x) for x in w_abs_in]
    assert list(struct.unpack(f'<{len(w_abs_in)}i', raw_absw)) == exp_absw

    h_abs_in = [0, -1, -32768, 32767, -1234, 5678, -2, 2, -100, 100, -3, 3, -4, 4, -5, 5][:vbytes // 2]
    raw_absh = _jit_run_vec_op(avx2, O.vload, O.vabsh, O.vstore, struct.pack(f'<{len(h_abs_in)}h', *h_abs_in), vbytes)
    exp_absh = [x if x == -32768 else abs(x) for x in h_abs_in]
    assert list(struct.unpack(f'<{len(h_abs_in)}h', raw_absh)) == exp_absh

    b_abs_in = ([0, -1, -128, 127, -42, 42, -100, 100] * 4)[:vbytes]
    raw_absb = _jit_run_vec_op(avx2, O.vload, O.vabsb, O.vstore, struct.pack(f'<{len(b_abs_in)}b', *b_abs_in), vbytes)
    exp_absb = [x if x == -128 else abs(x) for x in b_abs_in]
    assert list(struct.unpack(f'<{len(b_abs_in)}b', raw_absb)) == exp_absb

    # 4. In-register conversions (vswtofs, vstosiw, vswtofd, vdtosiw)
    i32_cvt = [-100000, 0, 1, 123456, -7, 42, -1, 999999][:vbytes // 4]
    raw_w2s = _jit_run_vec_op(avx2, O.vload, O.vswtofs, O.vstore, struct.pack(f'<{len(i32_cvt)}i', *i32_cvt), vbytes)
    assert list(struct.unpack(f'<{len(i32_cvt)}f', raw_w2s)) == [float(x) for x in i32_cvt]

    f32_cvt = [-3.9, 0.0, 2.7, -0.1, 100.99, -100.99, 42.0, -42.5][:vbytes // 4]
    raw_s2w = _jit_run_vec_op(avx2, O.vload, O.vstosiw, O.vstore, struct.pack(f'<{len(f32_cvt)}f', *f32_cvt), vbytes)
    assert list(struct.unpack(f'<{len(f32_cvt)}i', raw_s2w)) == [int(x) for x in f32_cvt]

    i64_w_in = [-1000000, 0, 123456789, -2147483648][:vbytes // 8]
    raw_w2d = _jit_run_vec_op(avx2, O.vload, O.vswtofd, O.vstore, struct.pack(f'<{len(i64_w_in)}q', *i64_w_in), vbytes)
    assert list(struct.unpack(f'<{len(i64_w_in)}d', raw_w2d)) == [float(x) for x in i64_w_in]

    f64_cvt = [-3.9, 123456.7, -2147483648.0, 2147483647.0][:vbytes // 8]
    raw_d2w = _jit_run_vec_op(avx2, O.vload, O.vdtosiw, O.vstore, struct.pack(f'<{len(f64_cvt)}d', *f64_cvt), vbytes)
    assert list(struct.unpack(f'<{len(f64_cvt)}q', raw_d2w)) == [int(x) for x in f64_cvt]


@pytest.mark.skipif(not have_arm64_runner(), reason='aarch64 linker/qemu not available')
def test_qemu_arm64_mixed_width_ops():
    """Executes widening loads, narrowing stores, vabs*, and vcvt* on ARM64 NEON under qemu-aarch64."""

    fn_fns = [
        _build_single_unary_or_load_store_fn('f_zxbw', O.vloadzxbw, None, O.vstore),
        _build_single_unary_or_load_store_fn('f_sxbw', O.vloadsxbw, None, O.vstore),
        _build_single_unary_or_load_store_fn('f_zxbd', O.vloadzxbd, None, O.vstore),
        _build_single_unary_or_load_store_fn('f_sxbd', O.vloadsxbd, None, O.vstore),
        _build_single_unary_or_load_store_fn('f_zxbq', O.vloadzxbq, None, O.vstore),
        _build_single_unary_or_load_store_fn('f_sxbq', O.vloadsxbq, None, O.vstore),
        _build_single_unary_or_load_store_fn('f_sxdq', O.vloadsxdq, None, O.vstore),
        _build_single_unary_or_load_store_fn('f_sd', O.vloadsd, None, O.vstore),
        _build_single_unary_or_load_store_fn('f_sthb', O.vload, None, O.vstorehb),
        _build_single_unary_or_load_store_fn('f_stdb', O.vload, None, O.vstoredb),
        _build_single_unary_or_load_store_fn('f_stdh', O.vload, None, O.vstoredh),
        _build_single_unary_or_load_store_fn('f_stqw', O.vload, None, O.vstoreqw),
        _build_single_unary_or_load_store_fn('f_stqh', O.vload, None, O.vstoreqh),
        _build_single_unary_or_load_store_fn('f_stds', O.vload, None, O.vstoreds),
        _build_single_unary_or_load_store_fn('f_absd', O.vload, O.vabsd, O.vstore),
        _build_single_unary_or_load_store_fn('f_absl', O.vload, O.vabsl, O.vstore),
        _build_single_unary_or_load_store_fn('f_absw', O.vload, O.vabsw, O.vstore),
        _build_single_unary_or_load_store_fn('f_w2d', O.vload, O.vswtofd, O.vstore),
        _build_single_unary_or_load_store_fn('f_d2w', O.vload, O.vdtosiw, O.vstore),
    ]
    harness_ir = """
export function w $run_arm64_mixed() {
@start
  %in =l alloc16 16
  %out =l alloc16 16
  storeb 200, %in
  %p1 =l add %in, 1
  storeb 250, %p1
  call $f_sxbq(l %in, l %out)
  %r0 =l loadl %out
  %c0 =w ceql %r0, -56
  jnz %c0, @t1, @fail1
@t1
  %o8 =l add %out, 8
  %r1 =l loadl %o8
  %c1 =w ceql %r1, -6
  jnz %c1, @t2, @fail2
@t2
  call $f_zxbq(l %in, l %out)
  %r2 =l loadl %out
  %c2 =w ceql %r2, 200
  jnz %c2, @t3, @fail3
@t3
  storel -42, %in
  %i8 =l add %in, 8
  storel 17, %i8
  call $f_absl(l %in, l %out)
  %r3 =l loadl %out
  %c3 =w ceql %r3, 42
  jnz %c3, @t4, @fail4
@t4
  call $f_w2d(l %in, l %out)
  %d0 =d loadd %out
  %c4 =w ceqd %d0, d_-42.0
  jnz %c4, @t5, @fail5
@t5
  stored d_-3.9, %in
  stored d_12345.7, %i8
  call $f_d2w(l %in, l %out)
  %w0 =l loadl %out
  %w1 =l loadl %o8
  %c5a =w ceql %w0, -3
  %c5b =w ceql %w1, 12345
  %c5 =w and %c5a, %c5b
  jnz %c5, @t6, @fail6
@t6
  storel 305430783, %in
  storel 2882371329, %i8
  call $f_stqh(l %in, l %out)
  %h0 =w loaduh %out
  %o2 =l add %out, 2
  %h1 =w loaduh %o2
  %c6a =w ceqw %h0, 33023
  %c6b =w ceqw %h1, 32513
  %c6 =w and %c6a, %c6b
  jnz %c6, @t7, @fail7
@t7
  stored d_-2.5, %in
  stored d_4.25, %i8
  call $f_stds(l %in, l %out)
  %s0 =s loads %out
  %o4 =l add %out, 4
  %s1 =s loads %o4
  %c7a =w ceqs %s0, s_-2.5
  %c7b =w ceqs %s1, s_4.25
  %c7 =w and %c7a, %c7b
  jnz %c7, @t8, @fail8
@t8
  call $f_sd(l %out, l %in)
  %dd0 =d loadd %in
  %c8 =w ceqd %dd0, d_-2.5
  jnz %c8, @ok, @fail9
@ok
  ret 42
@fail1
  ret 1
@fail2
  ret 2
@fail3
  ret 3
@fail4
  ret 4
@fail5
  ret 5
@fail6
  ret 6
@fail7
  ret 7
@fail8
  ret 8
@fail9
  ret 9
}
"""
    target = arm64_targ.t_arm64()
    out = io.StringIO()
    drv = Driver(target, out)
    for fn in fn_fns:
        typecheck(fn, lambda msg: (_ for _ in ()).throw(AssertionError(msg)))
        drv._func(fn)
    drv.parse(io.StringIO(harness_ir), '-')
    nn(target.emitfin)(target, drv.emit_state, out)
    start_stub = (
        '.text\n'
        '.globl _start\n'
        '_start:\n'
        '\tbl run_arm64_mixed\n'
        '\tmov x8, #93\n'
        '\t.word 0xd4000001\n'
    )
    mod = assemble_text(start_stub + out.getvalue(), Arch.ARM64, dialect=AsmDialect.ELF)
    rc = link_elf_and_run_arm64(ElfWriter(Arch.ARM64).write(mod))
    assert rc == 42, f'arm64 qemu mixed-width test failed with exit code {rc}'
