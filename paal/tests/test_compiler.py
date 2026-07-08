from .. import _rt
from ..bytecode import DirectPlan
from ..bytecode import PlanFailure
from ..bytecode import plan_direct
from ..codeinfo import CodeInfo
from ..compiler import CodeCompiler
from ..compiler import CompileFailure


##


def _code_info(fn) -> CodeInfo:
    return CodeInfo.from_raw(_rt.get_code_info(fn.__code__))


def test_compile_failure_for_unsupported_opcode() -> None:
    def f(x):
        return len(x)

    failure = CodeCompiler().compile(f.__code__)

    assert isinstance(failure, CompileFailure)
    assert failure.reason == 'unsupported_opcode'
    assert 'LOAD_GLOBAL' in failure.detail
    assert any(instr.startswith('LOAD_GLOBAL') for instr in failure.instructions)


def test_compile_failure_for_exception_table() -> None:
    def f(x):
        try:
            return x + 1
        except TypeError:
            return None

    failure = CodeCompiler().compile(f.__code__)

    assert isinstance(failure, CompileFailure)
    assert failure.reason == 'unsupported_exception_table'


def test_compile_failure_for_generator() -> None:
    def f():
        yield 1

    failure = CodeCompiler().compile(f.__code__)

    assert isinstance(failure, CompileFailure)
    assert failure.reason == 'unsupported_code_flags'


def test_compile_failure_for_maybe_unbound_local() -> None:
    def f(x):
        if x:
            y = 1
        return y  # noqa

    failure = CodeCompiler().compile(f.__code__)

    assert isinstance(failure, CompileFailure)
    assert failure.reason == 'unsupported_opcode'
    assert 'LOAD_FAST_CHECK' in failure.detail


def test_direct_plan_for_identity() -> None:
    def f(a):
        return a

    plan = plan_direct(_code_info(f))

    assert isinstance(plan, DirectPlan)
    assert plan.max_depth == 1


def test_direct_plan_for_branch_and_loop() -> None:
    def choose(x):
        if x:
            y = 1
        else:
            y = 2
        return y

    def sum_to(n):
        i = 0
        acc = 0
        while i < n:
            acc = acc + i
            i = i + 1
        return acc

    choose_plan = plan_direct(_code_info(choose))
    assert isinstance(choose_plan, DirectPlan)
    assert choose_plan.max_depth == 1
    assert choose_plan.jump_target_offsets

    sum_plan = plan_direct(_code_info(sum_to))
    assert isinstance(sum_plan, DirectPlan)
    assert sum_plan.max_depth == 2
    assert sum_plan.jump_target_offsets


def test_direct_plan_rejects_copy_swap() -> None:
    def f(a, b):
        return a < b <= a

    failure = plan_direct(_code_info(f))

    assert isinstance(failure, PlanFailure)
    assert failure.reason == 'unsupported_opcode'


def test_direct_plan_rejects_closure() -> None:
    def outer():
        x = 1

        def inner():
            return x

        return inner

    failure = plan_direct(_code_info(outer()))

    assert isinstance(failure, PlanFailure)
    assert failure.reason == 'unsupported_cell_vars'
