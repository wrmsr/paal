from ..compiler import CodeCompiler
from ..compiler import CompileFailure


##


def test_compile_failure_for_unsupported_bytecode() -> None:
    def f(a):
        return a

    failure = CodeCompiler().compile(f.__code__)

    assert isinstance(failure, CompileFailure)
    assert failure.reason == 'unsupported_bytecode_shape'
    assert failure.detail == 'bytecode did not match any supported strict plan'
    assert any(instr.startswith('LOAD_FAST') for instr in failure.instructions)
