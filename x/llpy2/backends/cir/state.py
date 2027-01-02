"""
Explicit module and function emission state records for `x.llpy2.backends.cir`.
"""
from paal.tools.c.frontend.builder import FunctionIrBuilder
from paal.tools.c.ir import DataBytes
from paal.tools.c.ir import IrGlobal
from paal.tools.c.ir import IrType
from paal.tools.c.ir import Linkage
from paal.tools.c.ir import Reg
from paal.utils import dataclasses as dc

from ...sema.types import SType


##


@dc.dataclass(frozen=True, slots=True)
class CirRaiiExit:
    guard_slot: Reg
    exit_fn: str
    ret_ir: IrType


@dc.dataclass(slots=True)
class CirModuleState:
    globals_list: list[IrGlobal]
    string_pool: dict[bytes, str]
    extern_syms: set[str]

    def intern_cstr(self, text: str) -> str:
        raw = text.encode('utf-8') + b'\x00'
        sym = self.string_pool.get(raw)
        if sym is None:
            sym = f'.Lllstr_{len(self.string_pool)}'
            self.string_pool[raw] = sym
            self.globals_list.append(IrGlobal(
                name=sym,
                align=1,
                linkage=Linkage.INTERNAL,
                readonly=True,
                items=(DataBytes(raw),),
            ))
        return sym


@dc.dataclass(slots=True)
class CirFnState:
    fb: FunctionIrBuilder
    ret_ty: SType
    locals: dict[str, tuple[Reg, SType]]
    break_stack: list[tuple[str, int]]
    continue_stack: list[tuple[str, int]]
    raii_scopes: list[list[CirRaiiExit]]
    block_stack: list[tuple[str, str, int]] = dc.field(default_factory=list)

    def has_active_raii(self) -> bool:
        return any(self.raii_scopes)
