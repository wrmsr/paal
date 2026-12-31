"""Abstract code generator interface lowering C-IR to target machine code (`paal.asm.modules.Module`)."""
import abc

from ....asm.modules import Module
from ....utils import dataclasses as dc
from ....utils.abstract import Abstract
from ..configs import OptimizeConfig
from ..ir import IrModule
from ..targets import TargetSpec


##


@dc.dataclass(frozen=True, slots=True)
class CompiledUnit:
    name: str
    target: TargetSpec
    asm_module: Module
    il_text: str | None = None
    asm_text: str | None = None


class CodeGenerator(Abstract):
    """Compiles a mid-level `IrModule` into an assembled `CompiledUnit`."""

    @abc.abstractmethod
    def generate(
            self,
            ir_module: IrModule,
            *,
            optimize: OptimizeConfig,
            frame_pointer: bool = True,
            unwind_tables: bool = True,
            pic: bool = False,
            freestanding: bool = False,
            target_cpu_caps: int = 0,
            emit_il_text: bool = False,
            emit_asm_text: bool = False,
    ) -> CompiledUnit:
        raise NotImplementedError
