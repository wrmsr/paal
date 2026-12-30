"""Tests for `paal.tools.c` mid-level C-IR verification, printing, and optimization passes."""
from ....qbe import il
from ..backend.qbelower import IrToQbeLowerer
from ..configs import CompileConfig
from ..configs import OptimizeConfig
from ..configs import OutputKind
from ..configs import SymbolVisibility
from ..driver import CompilerDriver
from ..driver import SourceInput
from ..ir import Branch
from ..ir import Call
from ..ir import IrVerifier
from ..ir import Jump
from ..ir import Linkage
from ..ir import SymAddr
from ..ir import format_module
from ..ir import link_ir_modules
from ..ir import partition_ir_module
from ..targets import target_linux_amd64


def test_constant_folding_and_cfg_simplification():
    src = """
    int compute(void) {
        int a = (10 + 20) * 3;
        if (1 < 2) {
            return a - 48;
        } else {
            return 999;
        }
    }
    """
    drv = CompilerDriver()
    cfg_o0 = CompileConfig(target=target_linux_amd64(), optimize=OptimizeConfig(level=0))
    cfg_o1 = CompileConfig(target=target_linux_amd64(), optimize=OptimizeConfig(level=1))

    ir_o0 = drv.compile_to_ir(SourceInput('fold.c', src), config=cfg_o0)
    ir_o1 = drv.compile_to_ir(SourceInput('fold.c', src), config=cfg_o1)

    fn0 = ir_o0.functions[0]
    fn1 = ir_o1.functions[0]
    assert any(isinstance(b.term, Branch) for b in fn0.blocks)
    # After constant folding + CFG simplification, the dead else branch is gone.
    assert len(fn1.blocks) < len(fn0.blocks)
    assert all(not isinstance(b.term, Branch) for b in fn1.blocks)
    assert any(isinstance(b.term, Jump) for b in fn1.blocks)

    text = format_module(ir_o1)
    assert 'fn i32 $compute()' in text


def test_inline_agg_types_and_transitive_and_high_site_count():
    """
    Verify `InlinePass` inlines `AggType` params/returns (like CPython's `_PyStackRef` union),
    handles transitive `static inline` chains across multiple rounds, and does not cap tiny
    `static inline` helpers at 16 sites.
    """

    calls = '\n'.join(f'        acc += extract(make_ref(x + {i}));' for i in range(40))
    src = f"""
    #include <stdint.h>

    typedef union {{
        uintptr_t bits;
    }} StackRef;

    static inline StackRef make_ref(uintptr_t v) {{
        StackRef r;
        r.bits = (v << 1) | 1;
        return r;
    }}

    static inline uintptr_t raw_bits(StackRef r) {{
        return r.bits;
    }}

    static inline uintptr_t extract(StackRef r) {{
        return raw_bits(r) >> 1;
    }}

    uintptr_t sum_many(uintptr_t x) {{
        uintptr_t acc = 0;
{calls}
        return acc;
    }}
    """
    drv = CompilerDriver()
    cfg_o1 = CompileConfig(target=target_linux_amd64(), optimize=OptimizeConfig(level=1))
    ir_mod = drv.compile_to_ir(SourceInput('agg_inline.c', src), config=cfg_o1)

    fn = next(f for f in ir_mod.functions if f.name == 'sum_many')
    remaining_calls = [
        inst for blk in fn.blocks for inst in blk.insts if isinstance(inst, Call)
    ]
    # All 80 nested `make_ref` / `extract` / `raw_bits` calls must be completely inlined!
    assert remaining_calls == []
    # Single-block callees splice with zero block splits!
    assert len(fn.blocks) == 1

    # 8-byte Blits are scalarized into loadl+storel so QBE promotes `_PyStackRef` temps into registers.
    qbe_recs = IrToQbeLowerer().lower(ir_mod)
    assert not any(isinstance(r, il.Blit) for r in qbe_recs)


def test_dense_switch_lowers_to_qbe_jmptab():
    src = """
    int dispatch(int op, int x) {
        switch (op) {
            case 0: return x + 1;
            case 1: return x + 2;
            case 2: return x + 3;
            case 3: return x + 4;
            case 4: return x + 5;
            case 5: return x + 6;
            case 6: return x + 7;
            case 7: return x + 8;
            default: return -1;
        }
    }
    """
    drv = CompilerDriver()
    cfg = CompileConfig(target=target_linux_amd64(), optimize=OptimizeConfig(level=1))
    ir_mod = drv.compile_to_ir(SourceInput('sw.c', src), config=cfg)
    qbe_recs = IrToQbeLowerer().lower(ir_mod)
    jmptabs = [r for r in qbe_recs if isinstance(r, il.JmpTab)]
    assert len(jmptabs) == 1
    assert len(jmptabs[0].targets) == 8


def test_bottom_up_inlining_always_inline_fnptr_specialization_and_readtp():
    """
    Verify:
    1. 4-level `static inline` chain with `__builtin_thread_pointer()` flattens bottom-up with 0 calls and `ReadTp`.
    2. `__attribute__((always_inline))` helper passing a constant function pointer specializes and inlines the callback.
    3. `__attribute__((noinline))` prevents inlining even for tiny static functions.
    """

    src = """
    #include <stdint.h>

    static inline uintptr_t lvl0_tp(void) {
        return (uintptr_t)__builtin_thread_pointer();
    }
    static inline uintptr_t lvl1_tid(void) { return lvl0_tp() ^ 7ULL; }
    static inline int lvl2_owned(uintptr_t x) { return x == lvl1_tid(); }
    static inline int lvl3_check(uintptr_t x) { return lvl2_owned(x) ? 1 : 2; }

    static int cmp_eq(int a, int b) { return a == b; }

    static inline __attribute__((always_inline)) int lookup_with(
        const int *arr, int n, int key, int (*cmp)(int, int)
    ) {
        for (int i = 0; i < n; i++) {
            if (cmp(arr[i], key)) return i;
        }
        return -1;
    }

    static __attribute__((noinline)) int keep_out_of_line(int x) { return x + 1; }

    int entry_fn(const int *arr, int n, int key, uintptr_t tag) {
        int a = lvl3_check(tag);
        int b = lookup_with(arr, n, key, cmp_eq);
        int c = keep_out_of_line(a + b);
        return c;
    }
    """
    drv = CompilerDriver()
    cfg = CompileConfig(target=target_linux_amd64(), optimize=OptimizeConfig(level=1))
    ir_mod = drv.compile_to_ir(SourceInput('spec_inline.c', src), config=cfg)

    fn = next(f for f in ir_mod.functions if f.name == 'entry_fn')
    callees = [
        inst.callee.name if hasattr(inst.callee, 'name') else '<indirect>'
        for blk in fn.blocks
        for inst in blk.insts
        if isinstance(inst, Call)
    ]
    # Only `keep_out_of_line` (marked `noinline`) remains as a Call!
    assert callees == ['keep_out_of_line']

    qbe_recs = IrToQbeLowerer().lower(ir_mod)
    assert any(isinstance(r, il.Ins) and r.op == il.MNEMONICS['readtp'] for r in qbe_recs)


def test_loop_unroll_full_and_partial():
    src = """
    int sum4(const int *a) {
        int s = 0;
        for (int i = 0; i < 4; i++) {
            s += a[i];
        }
        return s;
    }

    int sum_n(const int *a, int n) {
        int s = 0;
        for (int i = 0; i < n; i++) {
            s += a[i];
        }
        return s;
    }
    """
    drv = CompilerDriver(verify_ir=True)
    cfg = CompileConfig(target=target_linux_amd64(), optimize=OptimizeConfig(level=2, unroll=True))
    ir_mod = drv.compile_to_ir(SourceInput('unr.c', src), config=cfg)

    fn4 = next(f for f in ir_mod.functions if f.name == 'sum4')
    # Constant-trip 4-iteration loop is fully unrolled with zero conditional branches.
    assert not any(isinstance(b.term, Branch) for b in fn4.blocks)

    fn_n = next(f for f in ir_mod.functions if f.name == 'sum_n')
    # Runtime-bounded unit-step loop gets a 4x partial-unroll header + body ahead of the scalar epilogue.
    labels = {b.label for b in fn_n.blocks}
    assert any(lbl.startswith('unrp') and lbl.endswith('_hdr') for lbl in labels)
    assert any(lbl.startswith('unrp') and lbl.endswith('_body') for lbl in labels)


def test_bitcount_builtins_lower_to_hardware_ctz_clz_and_swar_popcount():
    src = """
    int f_ctz(unsigned int x) { return __builtin_ctz(x); }
    int f_ctzll(unsigned long long x) { return __builtin_ctzll(x); }
    int f_clz(unsigned int x) { return __builtin_clz(x); }
    int f_clzll(unsigned long long x) { return __builtin_clzll(x); }
    int f_pop32(unsigned int x) { return __builtin_popcount(x); }
    int f_pop64(unsigned long long x) { return __builtin_popcountll(x); }
    """
    drv = CompilerDriver(verify_ir=True)
    cfg = CompileConfig(target=target_linux_amd64(), optimize=OptimizeConfig(level=2))
    ir_mod = drv.compile_to_ir(SourceInput('bits.c', src), config=cfg)

    # Every bitcount function (including SWAR popcount!) is straight-line single-block code with zero loops.
    for fn in ir_mod.functions:
        assert len(fn.blocks) == 1, f'expected single block for {fn.name}, got {len(fn.blocks)}'

    qbe_recs = IrToQbeLowerer().lower(ir_mod)
    ctz_op = il.MNEMONICS['ctz']
    clz_op = il.MNEMONICS['clz']
    assert sum(1 for r in qbe_recs if isinstance(r, il.Ins) and r.op == ctz_op) == 2
    assert sum(1 for r in qbe_recs if isinstance(r, il.Ins) and r.op == clz_op) == 2


def test_ir_lto_merge_internalize_dedupe_and_partition():
    src_a = """
    typedef struct { int x; int y; } Pair;
    typedef struct { double d; } LocalOnly;
    static int secret(LocalOnly lo) { return (int)lo.d + 10; }
    int shared_global = 7;
    int helper(Pair p) {
        LocalOnly lo = { (double)p.x };
        return secret(lo) + p.y + shared_global;
    }
    """
    src_b = """
    typedef struct { int x; int y; } Pair;
    typedef struct { long a; long b; long c; } LocalOnly;
    extern int shared_global;
    extern int helper(Pair p);
    static int secret(LocalOnly lo) { return (int)(lo.a + lo.c) * 2; }
    __attribute__((visibility("default")))
    int api_fn(int a, int b) {
        Pair p = { a, b };
        LocalOnly lo = { a, b, shared_global };
        return helper(p) + secret(lo);
    }
    """
    drv = CompilerDriver(verify_ir=True)
    ccfg = CompileConfig(
        target=target_linux_amd64(),
        optimize=OptimizeConfig(level=3, lto=True),
        default_visibility=SymbolVisibility.HIDDEN,
    )
    m_a = drv.compile_to_ir(SourceInput('a.c', src_a), config=ccfg, run_passes=False)
    m_b = drv.compile_to_ir(SourceInput('b.c', src_b), config=ccfg, run_passes=False)

    merged = link_ir_modules(
        [m_a, m_b],
        output_kind=OutputKind.SHARED_LIB,
        internalize=True,
    )
    IrVerifier().verify_module(merged)

    # Identical `Pair` typedefs deduplicated while conflicting `LocalOnly` typedefs remain distinct (3 total).
    assert len(merged.typedefs) == 3

    # `helper` and `shared_global` had default_visibility=HIDDEN so both are internalized; `api_fn` stays EXTERNAL.
    fn_by_name = {f.name: f for f in merged.functions}
    assert fn_by_name['api_fn'].linkage is Linkage.EXTERNAL
    assert fn_by_name['api_fn'].visibility is SymbolVisibility.DEFAULT
    assert fn_by_name['helper'].linkage is Linkage.INTERNAL
    glob_by_name = {g.name: g for g in merged.globals_}
    assert glob_by_name['shared_global'].linkage is Linkage.INTERNAL

    # Cross-TU reference to `shared_global` inside `api_fn` was relaxed to `extern=False` (direct PC-relative).
    api_sym_addrs = [
        op
        for blk in fn_by_name['api_fn'].blocks
        for inst in blk.insts
        for op in inst.operands()
        if isinstance(op, SymAddr) and op.name == 'shared_global'
    ]
    assert api_sym_addrs and all(not sa.extern for sa in api_sym_addrs)

    # Partitioning into 2 chunks promotes any cross-chunk INTERNAL symbol to EXTERNAL + HIDDEN.
    parts = partition_ir_module(merged, 2)
    assert len(parts) == 2
    for part in parts:
        IrVerifier().verify_module(part)
    all_part_fns = {f.name: f for p in parts for f in p.functions}
    assert all_part_fns['api_fn'].visibility is SymbolVisibility.DEFAULT
    for nm, fn in all_part_fns.items():
        if nm != 'api_fn':
            assert fn.visibility is SymbolVisibility.HIDDEN
