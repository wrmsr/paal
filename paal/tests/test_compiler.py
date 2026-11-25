import dis

import pytest

from ..compiler import CompiledCode
from ..hir.lifting.errors import HirUnsupportedError
from ..hir.runtime.compiling import Inputs
from ..hir.runtime.compiling import compile_code
from ..hir.runtime.tiers import ENTRY


##


def test_compiles_supported_shape() -> None:
    def f(a, b):
        return a + b

    result = compile_code(f.__code__, Inputs(tier=ENTRY))

    assert isinstance(result, CompiledCode)
    assert result.metadata['kind'] == 'hir_first'
    assert tuple(i.opname for i in dis.get_instructions(f))[-2:] == ('BINARY_OP', 'RETURN_VALUE')


def test_refuses_unsupported_op() -> None:
    def f(a):
        match a:  # a class pattern: MATCH_CLASS has no recipe
            case int():
                return 1
        return 0

    with pytest.raises(HirUnsupportedError) as exc_info:
        compile_code(f.__code__, Inputs(tier=ENTRY))
    assert exc_info.value.reason == 'unsupported_op'
    assert 'MATCH_CLASS' in exc_info.value.detail


def test_compiles_comprehension_with_exception_edges() -> None:
    def f(xs):
        return [x + 1 for x in xs]

    result = compile_code(f.__code__, Inputs(tier=ENTRY))

    assert isinstance(result, CompiledCode)
    assert 'RERAISE' in {i.opname for i in dis.get_instructions(f)}


def test_compiles_try_except() -> None:
    def f(x):
        try:
            return int(x)
        except ValueError:
            return 2

    result = compile_code(f.__code__, Inputs(tier=ENTRY))

    assert isinstance(result, CompiledCode)
    assert {'PUSH_EXC_INFO', 'CHECK_EXC_MATCH', 'POP_EXCEPT'} <= {i.opname for i in dis.get_instructions(f)}
