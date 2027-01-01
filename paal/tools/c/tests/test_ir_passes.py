"""Tests for `paal.tools.c` mid-level C-IR verification, printing, and optimization passes."""
from ....qbe.frontend import il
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


def test_slice3_ptr_diff_mem_builtins_zeromem_and_bitops():
    from ....targets import CPU_CAP_AMD64_POPCNT  # noqa: PLC0415
    from ..targets import target_linux_arm64  # noqa: PLC0415

    src = """
    typedef unsigned long size_t;
    void *memcpy(void *, const void *, size_t);
    void *memmove(void *, const void *, size_t);
    void *memset(void *, int, size_t);
    int memcmp(const void *, const void *, size_t);
    size_t strlen(const char *);

    struct S24 { long a, b, c; };
    struct Big256 { long v[32]; };

    long pdiff24(const struct S24 *a, const struct S24 *b) { return a - b; }
    void cp32(void *d, const void *s) { memcpy(d, s, 32); }
    void mv16(void *d, const void *s) { memmove(d, s, 16); }
    void ms24(void *d, int v) { memset(d, v, 24); }
    size_t slen_lit(void) { return strlen("hello_world"); }
    int eq16(const void *a, const void *b) { return memcmp(a, b, 16) == 0; }
    int z_big(void) { char buf[256] = {0}; return buf[0] + buf[255]; }
    void copy_big(struct Big256 *d, const struct Big256 *s) { *d = *s; }
    unsigned int bs32(unsigned int x) { return __builtin_bswap32(x); }
    unsigned long bs64(unsigned long x) { return __builtin_bswap64(x); }
    int pc32(unsigned int x) { return __builtin_popcount(x); }
    int pc64(unsigned long x) { return __builtin_popcountll(x); }
    """
    drv = CompilerDriver(verify_ir=True)

    # 1. Hosted amd64 portable baseline (popcnt=0).
    cfg_hosted = CompileConfig(
        target=target_linux_amd64(),
        optimize=OptimizeConfig(level=2),
        emit_asm_text=True,
    )
    res_h = drv.compile_unit(SourceInput('s3.c', src), config=cfg_hosted)
    asm_h = res_h.unit.asm_text or ''

    # Pointer diff by 24 uses sar + imul (zero idivq in whole module).
    assert 'idiv' not in asm_h

    # Small memcpy/memmove/memset/strlen/memcmp==0 have zero Call instructions in IR.
    fn_by_name = {f.name: f for f in res_h.ir_module.functions}
    for fname in ('cp32', 'mv16', 'ms24', 'slen_lit', 'eq16'):
        calls = [inst for b in fn_by_name[fname].blocks for inst in b.insts if isinstance(inst, Call)]
        assert calls == [], f'unexpected call in {fname}: {calls}'

    # Hosted ZeroMem > 64B and Blit > 128B call memset / memcpy.
    assert 'callq memset' in asm_h or 'call memset' in asm_h
    assert 'callq memcpy' in asm_h or 'call memcpy' in asm_h

    # Hardware bswap emitted; baseline popcnt uses SWAR (no hardware popcnt instruction).
    assert 'bswapl' in asm_h
    assert 'bswapq' in asm_h
    assert 'popcnt' not in asm_h

    # 2. With CPU_CAP_AMD64_POPCNT enabled, hardware popcntl/popcntq are emitted.
    cfg_popcnt = CompileConfig(
        target=target_linux_amd64(),
        optimize=OptimizeConfig(level=2),
        target_cpu_caps=CPU_CAP_AMD64_POPCNT,
        emit_asm_text=True,
    )
    res_pop = drv.compile_unit(SourceInput('s3.c', src), config=cfg_popcnt)
    asm_pop = res_pop.unit.asm_text or ''
    assert 'popcntl' in asm_pop
    assert 'popcntq' in asm_pop

    # 3. Freestanding disables libc builtin expansion and lowers ZeroMem>64 / Blit>128 to 8-byte loops.
    cfg_fs = CompileConfig(
        target=target_linux_amd64(),
        optimize=OptimizeConfig(level=2),
        freestanding=True,
        emit_asm_text=True,
    )
    res_fs = drv.compile_unit(SourceInput('s3.c', src), config=cfg_fs)
    fs_fns = {f.name: f for f in res_fs.ir_module.functions}
    assert any(isinstance(i, Call) for b in fs_fns['cp32'].blocks for i in b.insts)
    assert any(isinstance(i, Call) for b in fs_fns['eq16'].blocks for i in b.insts)
    asm_fs = res_fs.unit.asm_text or ''
    # z_big and copy_big must not synthesize memset/memcpy calls in freestanding mode.
    z_big_section = asm_fs.split('z_big:', 1)[1].split('.type ', 1)[0]
    copy_big_section = asm_fs.split('copy_big:', 1)[1].split('.type ', 1)[0]
    assert 'memset' not in z_big_section
    assert 'memcpy' not in copy_big_section

    # 4. ARM64 lowers bswap to `rev` and pointer diff without `sdiv`.
    cfg_arm = CompileConfig(
        target=target_linux_arm64(),
        optimize=OptimizeConfig(level=2),
        emit_asm_text=True,
    )
    res_arm = drv.compile_unit(SourceInput('s3.c', src), config=cfg_arm)
    asm_arm = res_arm.unit.asm_text or ''
    assert '\trev\t' in asm_arm
    assert 'sdiv' not in asm_arm


def test_slice3_noreturn_cold_expect_single_site_inline_and_loop_rotate():
    src = """
    _Noreturn void fatal_err(int code);
    __attribute__((cold)) void slow_log(int x);

    int check_fast(int x) {
        if (__builtin_expect(x < 0, 0)) {
            fatal_err(x);
        }
        if (x == 999) {
            slow_log(x);
        }
        return x + 1;
    }

    static int big_single_site(int a, int b) {
        int acc = a;
        acc = (acc * 3 + b) ^ (acc >> 1);
        acc = (acc * 5 + a) ^ (acc >> 2);
        acc = (acc * 7 + b) ^ (acc >> 3);
        acc = (acc * 11 + a) ^ (acc >> 4);
        acc = (acc * 13 + b) ^ (acc >> 5);
        acc = (acc * 17 + a) ^ (acc >> 6);
        acc = (acc * 19 + b) ^ (acc >> 7);
        acc = (acc * 23 + a) ^ (acc >> 8);
        return acc;
    }

    static int addr_taken_helper(int a, int b) {
        int acc = a;
        acc = (acc * 3 + b) ^ (acc >> 1);
        acc = (acc * 5 + a) ^ (acc >> 2);
        acc = (acc * 7 + b) ^ (acc >> 3);
        acc = (acc * 11 + a) ^ (acc >> 4);
        acc = (acc * 13 + b) ^ (acc >> 5);
        acc = (acc * 17 + a) ^ (acc >> 6);
        acc = (acc * 19 + b) ^ (acc >> 7);
        acc = (acc * 23 + a) ^ (acc >> 8);
        return acc;
    }

    int (*keep_cb)(int, int) = addr_taken_helper;

    int caller_fn(int x, int y) {
        return big_single_site(x, y) + addr_taken_helper(x, y);
    }

    long sum_rotated(const long *a, long n) {
        long s = 0;
        for (long i = 0; i < n; i++) {
            s += a[i];
        }
        return s;
    }
    """
    drv = CompilerDriver(verify_ir=True)
    cfg = CompileConfig(
        target=target_linux_amd64(),
        optimize=OptimizeConfig(level=2, unroll=False, rotate_loops=True),
        emit_il_text=True,
        emit_asm_text=True,
    )
    res = drv.compile_unit(SourceInput('s3_cfg.c', src), config=cfg)
    fn_by_name = {f.name: f for f in res.ir_module.functions}

    # 1. check_fast emits `.cold` labels for noreturn & cold arms, and `hlt` (`ud2`) after `fatal_err`.
    cf_labels = [b.label for b in fn_by_name['check_fast'].blocks]
    assert sum(1 for lbl in cf_labels if lbl.endswith('.cold')) >= 2
    asm_cf = (res.unit.asm_text or '').split('check_fast:', 1)[1].split('.type ', 1)[0]
    assert 'ud2' in asm_cf

    # 2. big_single_site (~80 insts > 48 cap) was inlined into caller_fn and stripped; addr_taken_helper was NOT.
    assert 'big_single_site' not in fn_by_name
    assert 'addr_taken_helper' in fn_by_name
    caller_calls = [
        inst.callee.name
        for b in fn_by_name['caller_fn'].blocks
        for inst in b.insts
        if isinstance(inst, Call) and isinstance(inst.callee, SymAddr)
    ]
    assert caller_calls == ['addr_taken_helper']

    # 3. sum_rotated was rotated into an entry guard + cloned bottom latch, yielding a 1-branch loop in asm.
    sr = fn_by_name['sum_rotated']
    assert any(b.label.startswith('_rot') for b in sr.blocks)
    asm_sr = (res.unit.asm_text or '').split('sum_rotated:', 1)[1].split('.type ', 1)[0]
    loop_hdr = asm_sr.split('.p2align 4\n', 1)[1]
    loop_lbl = loop_hdr.split(':', 1)[0].strip()
    assert f'jl {loop_lbl}' in loop_hdr
    loop_body = loop_hdr.split(f'jl {loop_lbl}', 1)[0]
    assert '\tjmp ' not in loop_body


def test_slice4a_unreachable_jmptab_bounds_and_computed_goto_tail_dup():
    from ..targets import target_linux_arm64  # noqa: PLC0415

    src = """
    int switch_unreach(int x) {
        switch (x) {
            case 0: return 11;
            case 1: return 22;
            case 2: return 33;
            case 3: return 44;
            default: __builtin_unreachable();
        }
    }

    int vm_computed_goto(const unsigned char *code) {
        static const void * const tbl[4] = { &&op_add, &&op_sub, &&op_mul, &&op_ret };
        int acc = 1;
        const unsigned char *pc = code;
        goto *tbl[*pc++];
    op_add:
        acc += 3;
        goto *tbl[*pc++];
    op_sub:
        acc -= 1;
        goto *tbl[*pc++];
    op_mul:
        acc *= 2;
        goto *tbl[*pc++];
    op_ret:
        return acc;
    }
    """
    drv = CompilerDriver(verify_ir=True)

    for targ, indirect_tok, bounds_tok in (
        (target_linux_amd64(), '\tjmpq *', 'jae '),
        (target_linux_arm64(), '\tbr\tx', 'b.hs\t'),
    ):
        cfg = CompileConfig(
            target=targ,
            optimize=OptimizeConfig(level=2),
            emit_asm_text=True,
        )
        res = drv.compile_unit(SourceInput('vm.c', src), config=cfg)
        asm = res.unit.asm_text or ''

        sw_sec = asm.split('switch_unreach:', 1)[1].split('.type ', 1)[0]
        assert indirect_tok in sw_sec, sw_sec
        assert bounds_tok not in sw_sec, sw_sec

        vm_sec = asm.split('vm_computed_goto:', 1)[1].split('.type ', 1)[0]
        # Computed-goto default is unreachable (no bounds check) and each handler gets its own indirect jump.
        assert bounds_tok not in vm_sec, vm_sec
        assert vm_sec.count(indirect_tok) >= 4, vm_sec


def test_inliner_cold_error_guard_single_site_loop_guard_and_long_double_lit_conv():
    """
    Verify:
    1. Call-dense / error-raising non-inline helpers (`raise_err`) are kept out-of-line across multiple sites.
    2. Single-site loop helpers are NOT merged into an already-large looped caller (`loop_caller`).
    3. Compile-time `long double` literals converted to `double` (e.g. CPython `Py_MATH_TAU`) lower cleanly on
       16-byte `long double` targets while runtime `long double` arithmetic still fails closed.
    """

    extra_blocks = '\n'.join(
        f'        if (x == {i}) acc += i * {i + 1};'
        for i in range(1, 20)
    )
    src = f"""
    extern void *ext_a(const char *s);
    extern void *ext_b(void *p, int n);
    extern void ext_c(void *p);
    extern double ext_take_double(double d);

    static void raise_err(const char *msg, int code) {{
        void *m = ext_a(msg);
        if (!m) return;
        void *e = ext_b(m, code);
        ext_c(e);
    }}

    int multi_caller(int n) {{
        if (n < 0) {{ raise_err("neg", n); return -1; }}
        if (n == 1) {{ raise_err("one", n); return -1; }}
        if (n == 2) {{ raise_err("two", n); return -1; }}
        return n * 2;
    }}

    static int big_loop_helper(int *buf, int n) {{
        int s = 0;
        for (int i = 0; i < n; i++) {{
            if (buf[i] > 0) s += buf[i];
            else if (buf[i] < -10) s -= buf[i];
            else s ^= i;
        }}
        return s;
    }}

    int looped_caller(int *buf, int n, int x) {{
        int acc = 0;
        for (int i = 0; i < n; i++) {{
            acc += buf[i];
{extra_blocks}
        }}
        return acc + big_loop_helper(buf, n);
    }}

    double tau_double(void) {{
        return ext_take_double(6.2831853071795864769252867665590057683943L) + (double)(-3.14159265358979323846L);
    }}
    """
    drv = CompilerDriver(verify_ir=True)
    cfg = CompileConfig(
        target=target_linux_amd64(),
        optimize=OptimizeConfig(level=2, unroll=False, rotate_loops=False),
    )
    ir = drv.compile_to_ir(SourceInput('inl_guard.c', src), config=cfg)
    fn_by_name = {f.name: f for f in ir.functions}

    # 1. raise_err stays out-of-line in multi_caller.
    assert 'raise_err' in fn_by_name
    mc_calls = [
        inst.callee.name
        for b in fn_by_name['multi_caller'].blocks
        for inst in b.insts
        if isinstance(inst, Call) and isinstance(inst.callee, SymAddr)
    ]
    assert mc_calls.count('raise_err') == 3

    # 2. big_loop_helper stays out-of-line from looped_caller (both have loops & caller has >= 32 blocks).
    assert 'big_loop_helper' in fn_by_name
    lc_calls = [
        inst.callee.name
        for b in fn_by_name['looped_caller'].blocks
        for inst in b.insts
        if isinstance(inst, Call) and isinstance(inst.callee, SymAddr)
    ]
    assert 'big_loop_helper' in lc_calls

    # 3. tau_double lowered cleanly to f64 without erroring on the compile-time long double literal.
    assert 'tau_double' in fn_by_name


def test_f32_overflow_and_i64_to_f32_single_rounding():
    """Verify f32 constant overflow saturates to +/-inf and i64/u64->f32 avoids binary64 double-rounding."""

    import math
    import struct

    from ..ir import FloatConst
    from ..ir import Return

    src = """
    #include <stdint.h>

    static float g_ovf_pos = 1e100;
    static float g_ovf_neg = -1e100;

    float mul_ovf(void) { return 1e30f * 1e30f; }
    float neg_mul_ovf(void) { return -1e30f * 1e30f; }
    float cast_ovf(void) { return (float)1e100; }
    float i64_single_round(void) { return (float)0x400000bfffffffLL; }
    float u64_single_round(void) { return (float)0x8000017fffffffffULL; }
    float read_globals(void) { return g_ovf_pos + g_ovf_neg; }
    """
    drv = CompilerDriver(verify_ir=True)
    cfg = CompileConfig(target=target_linux_amd64(), optimize=OptimizeConfig(level=1))
    ir = drv.compile_to_ir(SourceInput('f32_edge.c', src), config=cfg)
    fn_by_name = {f.name: f for f in ir.functions}

    def _ret_f32(name: str) -> float:
        fn = fn_by_name[name]
        assert len(fn.blocks) == 1
        term = fn.blocks[0].term
        assert isinstance(term, Return) and isinstance(term.value, FloatConst)
        return term.value.value

    assert math.isinf(_ret_f32('mul_ovf')) and _ret_f32('mul_ovf') > 0
    assert math.isinf(_ret_f32('neg_mul_ovf')) and _ret_f32('neg_mul_ovf') < 0
    assert math.isinf(_ret_f32('cast_ovf')) and _ret_f32('cast_ovf') > 0
    assert struct.pack('<f', _ret_f32('i64_single_round')).hex() == '0100805a'
    assert struct.pack('<f', _ret_f32('u64_single_round')).hex() == '0100005f'

    # Lowering static initializers + functions to QBE must also succeed cleanly.
    qbe_recs = IrToQbeLowerer().lower(ir)
    assert len(qbe_recs) > 0


def test_f32_literal_rounding_and_bitfield_inc_assign_and_standalone_fold() -> None:
    """
    Regressions for C11 differential fuzzer findings:
    - Float literals (`21.85f`) must be rounded to IEEE-754 binary32 at parse/fold time so `Cast(f32 -> f64)`
      produces `(double)(float)21.85`, not `(double)21.85`.
    - Bitfield `++`/`--`/`=`/`+=` expression results must be truncated/sign-extended to the bitfield's width.
    - Standalone `ConstantFoldingPass` (without `SimplifyCfgPass`) must prune stale `Phi` predecessors when
      folding a constant `Branch`/`Switch` into a `Jump`.
    """

    import os
    import platform
    import stat
    import struct
    import subprocess
    import sys
    import tempfile

    from ..ir import FloatConst
    from ..ir import Return
    from ..ir.passes import ConstantFoldingPass
    from ..probe import HostToolchainProber

    src = """
#include <stdint.h>

struct Bf {
    unsigned u : 9;
    signed s : 3;
};

double promote_f32_lit(void) {
    return (double)21.85f;
}

int bitfield_wrap_results(void) {
    struct Bf b = { .u = 511U, .s = 3 };
    unsigned r1 = ++b.u;
    int r2 = ++b.s;
    unsigned r3 = (b.u = 1000U);
    int r4 = (b.s = 5);
    unsigned r5 = (b.u += 50U);
    return (int)(r1 == 0U && r2 == -4 && r3 == (1000U & 511U) && r4 == -3 && r5 == ((488U + 50U) & 511U));
}

int fold_const_branch_phi(int x) {
    int y = (0 && (x + 1)) || (1 && (x > 0));
    return y;
}
"""
    drv = CompilerDriver(verify_ir=True)
    cfg_o0 = CompileConfig(target=target_linux_amd64(), optimize=OptimizeConfig(level=0))
    ir_o0 = drv.compile_to_ir(SourceInput('bf_f32.c', src), config=cfg_o0)
    ir_fold_only = ConstantFoldingPass().run(ir_o0)
    IrVerifier().verify_module(ir_fold_only)

    # Standalone ConstantFoldingPass output must lower and parse in QBE without `predecessors not matched in phi`.
    qbe_recs = IrToQbeLowerer().lower(ir_fold_only)
    assert len(qbe_recs) > 0

    # `promote_f32_lit` must fold to binary32-rounded `21.850000381469727`, not binary64 `21.85`.
    fn_map = {fn.name: fn for fn in ir_fold_only.functions}
    ret = fn_map['promote_f32_lit'].blocks[0].term
    assert isinstance(ret, Return) and isinstance(ret.value, FloatConst)
    want_d = struct.unpack('<f', struct.pack('<f', 21.85))[0]
    assert ret.value.value == want_d and ret.value.value != 21.85

    # End-to-end execution check on Linux amd64 host toolchain.
    if getattr(sys, 'platform') != 'linux' or platform.machine() not in ('x86_64', 'amd64'):
        return

    main_src = src + """
int main(void) {
    double d = promote_f32_lit();
    union { double f; uint64_t u; } x;
    x.f = d;
    /* (double)(21.85f) == 0x4035d999a0000000ULL */
    if (x.u != 0x4035d999a0000000ULL) return 1;
    if (!bitfield_wrap_results()) return 2;
    if (fold_const_branch_phi(5) != 1 || fold_const_branch_phi(-1) != 0) return 3;
    return 0;
}
"""
    bundle = HostToolchainProber().probe()
    for opt in (
        OptimizeConfig(level=0),
        OptimizeConfig(level=2, simplify_cfg=False),
        OptimizeConfig(level=2, unroll=True, rotate_loops=True),
    ):
        _, linked = drv.build_with_bundle([SourceInput('t.c', main_src)], bundle=bundle, optimize=opt)
        with tempfile.TemporaryDirectory() as td:
            exe = os.path.join(td, 't')
            with open(exe, 'wb') as f:
                f.write(linked.data)
            os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)
            r = subprocess.run([exe], capture_output=True, text=True, timeout=10, check=False)
            assert r.returncode == 0, f'opt={opt} rc={r.returncode} stderr={r.stderr!r}'
