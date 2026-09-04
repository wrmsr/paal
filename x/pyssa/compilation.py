import dataclasses as dc
import types

from .bytecode import BcFunction
from .bytecode import decode_code
from .bytecodecfg import BcCfg
from .bytecodecfg import build_cfg
from .hir import HirFunction
from .lowering import lower_cfg_to_hir
from .qbe import QbeModule
from .qbe import render_qbe
from .verification import verify_all


##


@dc.dataclass(frozen=True)
class CompiledCode:
    bytecode: BcFunction
    cfg: BcCfg
    hir: HirFunction
    qbe: QbeModule | None


def compile_code(code: types.CodeType, *, qbe: bool = False) -> CompiledCode:
    bytecode = decode_code(code)
    cfg = build_cfg(bytecode)
    hir = lower_cfg_to_hir(cfg)
    verify_all(bytecode, cfg, hir)
    qbe_module = render_qbe(hir) if qbe else None
    return CompiledCode(
        bytecode=bytecode,
        cfg=cfg,
        hir=hir,
        qbe=qbe_module,
    )
