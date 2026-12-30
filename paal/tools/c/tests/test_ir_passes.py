"""Tests for `paal.tools.c` mid-level C-IR verification, printing, and optimization passes."""
from ....qbe import il
from ..backend.qbelower import IrToQbeLowerer
from ..configs import CompileConfig
from ..configs import OptimizeConfig
from ..driver import CompilerDriver
from ..driver import SourceInput
from ..ir import Branch
from ..ir import Call
from ..ir import Jump
from ..ir import format_module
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
