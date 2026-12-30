"""Tests for `x.c` mid-level C-IR verification, printing, and optimization passes."""
from ..configs import CompileConfig
from ..configs import OptimizeConfig
from ..driver import CompilerDriver
from ..driver import SourceInput
from ..ir import Branch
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
