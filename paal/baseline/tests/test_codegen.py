"""
"Almost e2e" tests: given a Python function, run the WHOLE baseline codegen (decode -> recipe lowering -> MIR -> native
machine code) without installing or swapping anything in. These are written to be debuggable - they pass
refuse_instrumented=False so the pipeline runs even under a debugger's trace function. Set a breakpoint anywhere from
codegen() down through frontend.decode / lowering.lower / mir.backend.assemble and step the entire compiler.
"""
import pytest

from ... import _rt
from ...bytecode.decoding import UnsupportedError
from ..codegen import Codegen
from ..codegen import codegen


##


def _native() -> bool:
    return _rt.get_build_info()['machine'] in ('arm64', 'amd64')


def _names(cg: Codegen) -> list[str]:
    return [instr.opinfo.name for instr in cg.decoded.instrs]


def test_codegen_add_reaches_native_bytes() -> None:
    def f(a, b):
        return a + b

    cg = codegen(f.__code__, refuse_instrumented=False)

    assert _names(cg)[-1] == 'RETURN_VALUE'
    assert 'BINARY_OP' in _names(cg)
    assert len(cg.mir.blocks) >= 2          # start + error exit, at least
    if _native():
        assert len(cg.code) > 0             # the full pipeline emitted native instructions


def test_codegen_const_return() -> None:
    def g():
        return 'native'

    cg = codegen(g.__code__, refuse_instrumented=False)

    assert _names(cg) == ['LOAD_CONST', 'RETURN_VALUE']
    if _native():
        assert len(cg.code) > 0


def test_codegen_small_int_mix() -> None:
    def f(a):
        return a + 5

    cg = codegen(f.__code__, refuse_instrumented=False)

    assert 'LOAD_SMALL_INT' in _names(cg)
    assert 'BINARY_OP' in _names(cg)
    if _native():
        assert len(cg.code) > 0


def test_codegen_if_else_reaches_native_bytes() -> None:
    def f(x):
        if x:
            y = 1
        else:
            y = 2
        return y

    cg = codegen(f.__code__, refuse_instrumented=False)

    assert 'TO_BOOL' in _names(cg) and 'POP_JUMP_IF_FALSE' in _names(cg)
    assert len(cg.mir.blocks) >= 4          # start + two arms + error
    if _native():
        assert len(cg.code) > 0


def test_codegen_while_loop_reaches_native_bytes() -> None:
    def f(n):
        i = 0
        acc = 0
        while i < n:
            acc = acc + i
            i = i + 1
        return acc

    cg = codegen(f.__code__, refuse_instrumented=False)

    assert 'COMPARE_OP' in _names(cg) and 'JUMP_BACKWARD' in _names(cg)
    if _native():
        assert len(cg.code) > 0


def test_codegen_refuses_unsupported_op() -> None:
    def f(a):
        match a:  # a class pattern: MATCH_CLASS has no recipe
            case int():
                return 1
        return 0

    with pytest.raises(UnsupportedError) as ei:
        codegen(f.__code__, refuse_instrumented=False)
    assert ei.value.reason == 'unsupported_op'
