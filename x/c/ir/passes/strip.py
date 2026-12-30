"""Dead internal function & global stripping pass (critical when headers define many `static inline` helpers)."""
import collections

from paal.utils import dataclasses as dc

from ..module import DataSymRef
from ..module import IrModule
from ..module import Linkage
from ..ops import SymAddr
from .base import IrPass


##


class DeadGlobalStripPass(IrPass):
    """
    Removes `INTERNAL` (`static`) functions and globals unreachable from any exported, weak, common, or
    constructor/destructor root in the translation unit.
    """

    @property
    def name(self) -> str:
        return 'strip-dead-globals'

    def run(self, mod: IrModule) -> IrModule:
        fn_by_name = {f.name: f for f in mod.functions}
        glob_by_name = {g.name: g for g in mod.globals_}

        live: set[str] = set()
        work: collections.deque[str] = collections.deque()

        def mark(sym: str) -> None:
            if sym not in live:
                live.add(sym)
                work.append(sym)

        for f in mod.functions:
            if f.linkage is not Linkage.INTERNAL or f.is_constructor or f.is_destructor:
                mark(f.name)
        for g in mod.globals_:
            if g.linkage is not Linkage.INTERNAL:
                mark(g.name)

        while work:
            sym = work.popleft()
            fn = fn_by_name.get(sym)
            if fn is not None:
                for blk in fn.blocks:
                    for inst in blk.insts:
                        for op in inst.operands():
                            if isinstance(op, SymAddr):
                                mark(op.name)
                    for op in blk.term.operands():
                        if isinstance(op, SymAddr):
                            mark(op.name)
            glob = glob_by_name.get(sym)
            if glob is not None:
                for item in glob.items:
                    if isinstance(item, DataSymRef):
                        mark(item.symbol)

        new_fns = tuple(f for f in mod.functions if f.name in live)
        new_globs = tuple(g for g in mod.globals_ if g.name in live)
        if len(new_fns) == len(mod.functions) and len(new_globs) == len(mod.globals_):
            return mod
        return dc.replace(mod, functions=new_fns, globals_=new_globs)
