import types

from . import _rt
from .bytecode import BytecodePlanner
from .bytecode import StrictBytecodePlanner
from .codeinfo import CodeInfo
from .lowering import CodeLowerer
from .lowering import CompiledCode
from .lowering import make_native_lowerer


##


class CodeCompiler:
    def __init__(
            self,
            *,
            planner: BytecodePlanner | None = None,
            lowerer: CodeLowerer | None = None,
    ) -> None:
        super().__init__()

        self._planner = planner if planner is not None else StrictBytecodePlanner()
        self._lowerer = lowerer if lowerer is not None else make_native_lowerer()

    def compile(self, code: types.CodeType) -> CompiledCode | None:
        ci = CodeInfo.from_raw(_rt.get_code_info(code))

        plan = self._planner.plan(ci)
        if plan is None:
            return None

        return self._lowerer.lower(ci, plan)
