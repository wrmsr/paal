import types

from . import _rt
from .bytecode import match_plan
from .codeinfo import CodeInfo
from .lowering import CompiledCode
from .lowering import compile_arm64


##


def compile_code(code: types.CodeType) -> CompiledCode | None:
    ci = CodeInfo.from_raw(_rt.get_code_info(code))

    plan = match_plan(code)
    if plan is None:
        return None

    return compile_arm64(ci, plan)
