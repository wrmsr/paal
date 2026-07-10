from ..baseline.tier import BaselineCompiler
from ..compiler import CompiledCode
from ..compiler import CompileFailure


##


def test_compiles_supported_shape() -> None:
    def f(a, b):
        return a + b

    result = BaselineCompiler().compile(f.__code__)

    assert isinstance(result, CompiledCode)
    assert result.metadata['kind'] == 'baseline'
    assert result.metadata['opcodes'][-2:] == ('BINARY_OP', 'RETURN_VALUE')


def test_refuses_unsupported_op() -> None:
    def f(a):
        yield a  # a generator: RETURN_GENERATOR/YIELD_VALUE need suspendable frames - deliberately out of scope

    failure = BaselineCompiler().compile(f.__code__)

    assert isinstance(failure, CompileFailure)
    assert failure.reason == 'unsupported_op'
    assert 'RETURN_GENERATOR' in failure.detail
    assert any('RETURN_GENERATOR' in instr for instr in failure.instructions)


def test_compiles_comprehension_with_exception_edges() -> None:
    def f(xs):
        return [x + 1 for x in xs]

    result = BaselineCompiler().compile(f.__code__)

    assert isinstance(result, CompiledCode)  # the exception table is lowered (handler + landing pads), not refused
    assert 'RERAISE' in result.metadata['opcodes']


def test_compiles_try_except() -> None:
    def f(x):
        try:
            return int(x)
        except ValueError:
            return 2

    result = BaselineCompiler().compile(f.__code__)

    assert isinstance(result, CompiledCode)  # the handler opcodes lower; the exception is caught in-frame
    assert {'PUSH_EXC_INFO', 'CHECK_EXC_MATCH', 'POP_EXCEPT'} <= set(result.metadata['opcodes'])
