"""Dead code elimination pass removing unused pure instructions to a fixpoint."""
from paal.utils import dataclasses as dc

from ..module import IrBlock
from ..module import IrFunction
from ..module import IrModule
from ..ops import Reg
from .base import IrPass


##


class DeadCodeElimPass(IrPass):
    """Iteratively removes pure instructions whose result register is never referenced."""

    @property
    def name(self) -> str:
        return 'dce'

    def run(self, mod: IrModule) -> IrModule:
        return dc.replace(
            mod,
            functions=tuple(self._run_fn(fn) for fn in mod.functions),
        )

    def _run_fn(self, fn: IrFunction) -> IrFunction:
        blocks = list(fn.blocks)
        while True:
            used: set[str] = set()
            for blk in blocks:
                for inst in blk.insts:
                    for op in inst.operands():
                        if isinstance(op, Reg):
                            used.add(op.name)
                for op in blk.term.operands():
                    if isinstance(op, Reg):
                        used.add(op.name)

            changed = False
            next_blocks: list[IrBlock] = []
            for blk in blocks:
                kept = []
                for inst in blk.insts:
                    res = inst.def_reg()
                    if res is not None and inst.is_pure and res.name not in used:
                        changed = True
                        continue
                    kept.append(inst)
                next_blocks.append(IrBlock(blk.label, tuple(kept), blk.term))

            blocks = next_blocks
            if not changed:
                break

        return dc.replace(fn, blocks=tuple(blocks))
