"""Tests for Slice 2: 3.15 bytecode assembler, bizarre bytecode synthesizer, mutators, and malformed decode lane."""
import types

import pytest

from ....testing import native_backend
from ..bytecodeasm import AsmExcEntry
from ..bytecodeasm import AsmFuncSpec
from ..bytecodeasm import AsmInstr
from ..bytecodeasm import AsmItem
from ..bytecodeasm import AsmLabel
from ..bytecodeasm import BytecodeAssemblyError
from ..bytecodeasm import assemble_function
from ..bytecodeasm import decode_exception_table
from ..bytecodegen import BYTECODE_PROFILES
from ..bytecodegen import build_malformed_code
from ..bytecodegen import generate_bytecode_case
from ..bytecodegen import generate_malformed_case
from ..models import CEVAL_MODE
from ..models import HIR_MODE
from ..models import ROTE_MODE
from ..models import BytecodeMutationSpec
from ..mutators import BYTECODE_MUTATION_KINDS
from ..mutators import apply_bytecode_mutations
from ..mutators import disassemble_code
from ..mutators import mutate_bytecode_case
from ..mutators import mutate_case
from ..mutators import mutate_source_bytecode
from ..oracle import execute_case
from ..sourcegen import generate_source_case
from ..taps import EngineTap
from ..taps import check_malformed_code
from ..workers import run_standalone


##


def test_bytecodeasm_extended_arg_relaxation_and_exctable():
    # Build a function with redundant EXTENDED_ARG prefixes, forward/backward jumps, and an exception table.
    items: list[AsmItem] = [
        AsmInstr('RESUME', 0),
        AsmLabel('L_TRY'),
        AsmInstr('LOAD_FAST', 0, ext_prefix=2),
        AsmInstr('LOAD_FAST', 1, ext_prefix=1),
        AsmInstr('BINARY_OP', 2),  # //
        AsmInstr('RETURN_VALUE'),
        AsmLabel('L_END'),
        AsmLabel('L_H'),
        AsmInstr('POP_TOP'),
        AsmInstr('LOAD_SMALL_INT', 42),
        AsmInstr('RETURN_VALUE'),
    ]
    spec = AsmFuncSpec(
        name='div_safe',
        argnames=('a', 'b'),
        varnames=('a', 'b'),
        consts=(),
        names=(),
        items=tuple(items),
        exc_table=(AsmExcEntry('L_TRY', 'L_END', 'L_H', depth=0, lasti=False),),
    )
    code = assemble_function(spec, verify=True)
    fn = types.FunctionType(code, {})
    assert fn(10, 2) == 5
    assert fn(10, 0) == 42
    entries = decode_exception_table(code.co_exceptiontable)
    assert len(entries) == 1
    assert entries[0][3] == 0 and entries[0][4] is False


def test_bytecodeasm_rejects_stack_underflow_and_depth_mismatch():
    bad_underflow = AsmFuncSpec(
        name='bad1',
        argnames=(),
        varnames=(),
        consts=(),
        names=(),
        items=(AsmInstr('RESUME', 0), AsmInstr('POP_TOP'), AsmInstr('RETURN_VALUE')),
    )
    with pytest.raises(BytecodeAssemblyError, match='underflow'):
        assemble_function(bad_underflow, verify=True)

    bad_merge = AsmFuncSpec(
        name='bad2',
        argnames=('x',),
        varnames=('x',),
        consts=(),
        names=(),
        items=(
            AsmInstr('RESUME', 0),
            AsmInstr('LOAD_FAST', 0),
            AsmInstr('POP_JUMP_IF_FALSE', target='L_M'),
            AsmInstr('LOAD_SMALL_INT', 1),
            AsmLabel('L_M'),
            AsmInstr('RETURN_VALUE'),
        ),
    )
    with pytest.raises(BytecodeAssemblyError, match='depth mismatch'):
        assemble_function(bad_merge, verify=True)


@pytest.mark.parametrize('profile', BYTECODE_PROFILES)
def test_every_bizarre_bytecode_profile_is_valid_and_deterministic_in_ceval(profile):
    tap = EngineTap(CEVAL_MODE)
    for seed in (1, 13, 42):
        case = generate_bytecode_case(seed, profile=profile)
        r1 = execute_case(case, tap, refcount_calls=4)
        r2 = execute_case(case, tap, refcount_calls=4)
        assert r1.ok, (profile, seed, r1.failure_kind, r1.failure_detail)
        assert r2.ok, (profile, seed, r2.failure_kind, r2.failure_detail)
        assert r1.phases == r2.phases, (profile, seed)


@pytest.mark.parametrize('profile', BYTECODE_PROFILES)
def test_bizarre_bytecode_differential_ceval_hir_and_rote(profile):
    if not native_backend():
        pytest.skip('no native backend for this arch')

    case = generate_bytecode_case(5, profile=profile)
    ref, ref_err = run_standalone(case, CEVAL_MODE, refcount_calls=4)
    assert ref.ok and ref.phases is not None, (profile, ref, ref_err)

    for mode in (HIR_MODE, ROTE_MODE):
        got, got_err = run_standalone(case, mode, expected=ref.phases, refcount_calls=4, timeout_s=120.0)
        assert got.ok, (profile, mode.name, got.failure_kind, got.failure_detail, got_err)


def test_disassemble_and_all_bytecode_mutations_preserve_semantics():
    def target_loop(n, k):
        s = 0
        for i in range(n):
            if i % 2 == 0:
                s += i + k
            else:
                s -= 1
        return s

    want = [target_loop(n, 3) for n in (0, 1, 5, 10)]
    spec = disassemble_code(target_loop.__code__)
    rebuilt = assemble_function(spec, verify=True)
    fn_rebuilt = types.FunctionType(rebuilt, target_loop.__globals__)
    assert [fn_rebuilt(n, 3) for n in (0, 1, 5, 10)] == want

    for kind in BYTECODE_MUTATION_KINDS:
        mod = types.ModuleType(f'test_mut_{kind}')
        mod.__dict__['__builtins__'] = __builtins__
        fn = types.FunctionType(target_loop.__code__, mod.__dict__, 'target_loop')
        mod.__dict__['target_loop'] = fn
        applied = apply_bytecode_mutations(mod, (BytecodeMutationSpec('target_loop', kind, seed=17),))
        assert applied == 1, kind
        assert [fn(n, 3) for n in (0, 1, 5, 10)] == want, kind


def test_source_ast_and_bytecode_mutators_produce_valid_cases():
    tap = EngineTap(CEVAL_MODE)
    base_src = generate_source_case(9, profile='arith')
    mbc = mutate_source_bytecode(base_src, seed=101)
    assert mbc is not None and mbc.kind == 'mutated_bytecode'
    res_mbc = execute_case(mbc, tap, refcount_calls=2)
    assert res_mbc.ok, (res_mbc.failure_kind, res_mbc.failure_detail)

    # Exercise both AST and bytecode mutations across multiple seeds.
    ast_seen = 0
    for s in range(10, 22):
        mut = mutate_case(base_src, s)
        assert mut is not None
        if mut.origin.startswith('mut:ast'):
            ast_seen += 1
        res = execute_case(mut, tap, refcount_calls=0)
        assert res.ok, (s, mut.origin, res.failure_kind, res.failure_detail)
    assert ast_seen > 0

    base_bc = generate_bytecode_case(3, profile='bc_cfg')
    mut_bc = mutate_bytecode_case(base_bc, seed=77)
    assert mut_bc is not None
    res_bc = execute_case(mut_bc, tap, refcount_calls=0)
    assert res_bc.ok, (res_bc.failure_kind, res_bc.failure_detail)


def test_malformed_bytecode_fails_closed():
    for seed in range(30):
        case = generate_malformed_case(seed)
        assert case.bytecode_spec is not None
        code = build_malformed_code(case.bytecode_spec)
        err = check_malformed_code(code)
        assert err is None, (seed, case.bytecode_spec.get('variant'), err)


def test_get_code_bytes_survives_raw_instrumented_and_executor_opcodes():
    """
    Regression: `paal/_rt/layout.cc:safe_base_code_unit` must not dereference NULL `_co_monitoring`/`co_executors` or
    trip CPython `--with-assertions` `assert(inst.op.code < MIN_SPECIALIZED_OPCODE)` when reading malformed `CodeType`
    objects containing raw instrumented, `ENTER_EXECUTOR`, `TRACE_RECORD`, or unused specialized opcode bytes.
    """

    def _base() -> int:
        return 1

    for raw_op in (225, 233, 237, 253, 254, 255):
        code = _base.__code__.replace(co_code=bytes([raw_op, 0]))
        err = check_malformed_code(code)
        assert err is None, (raw_op, err)


def test_observed_back_edge_preserves_operand_stack_across_jump_backward():
    """
    Regression (fuzz Campaign F `hir_forcing_mismatch_209954c7a721`): `BackEdge` uses `call_out_aside` on its cold
    periodic path and does not spill operand stack slots to the frame on its fast path. Under `observed=True`,
    `term_jump` must forget locals/types (`keep_stack=True`) without emitting `LoadStack` reads after `BackEdge`.
    """

    from ....hir.testing import check as hir_check  # noqa: PLC0415

    spec = AsmFuncSpec(
        name='stack_back_edge',
        argnames=('a', 'b', 'n'),
        varnames=('a', 'b', 'n'),
        consts=(0, 1, 2, 3),
        names=(),
        items=(
            AsmInstr('RESUME', 0),
            AsmInstr('LOAD_FAST', 0),
            AsmInstr('LOAD_SMALL_INT', 3),
            AsmInstr('BINARY_OP', 0),
            AsmInstr('LOAD_FAST', 1),
            AsmInstr('LOAD_SMALL_INT', 4),
            AsmInstr('BINARY_OP', 0),
            AsmInstr('LOAD_FAST', 0),
            AsmInstr('LOAD_SMALL_INT', 5),
            AsmInstr('BINARY_OP', 0),
            AsmLabel('L_LOOP'),
            AsmInstr('LOAD_FAST', 2),
            AsmInstr('LOAD_SMALL_INT', 0),
            AsmInstr('COMPARE_OP', 148),  # >
            AsmInstr('TO_BOOL'),
            AsmInstr('POP_JUMP_IF_FALSE', target='L_END'),
            AsmInstr('LOAD_FAST', 2),
            AsmInstr('LOAD_SMALL_INT', 1),
            AsmInstr('BINARY_OP', 10),  # -
            AsmInstr('STORE_FAST', 2),
            AsmInstr('LOAD_FAST', 1),
            AsmInstr('BINARY_OP', 0),  # top += b
            AsmInstr('SWAP', 3),       # rotate operand stack before JUMP_BACKWARD!
            AsmInstr('JUMP_BACKWARD', target='L_LOOP'),
            AsmLabel('L_END'),
            AsmInstr('BUILD_TUPLE', 3),
            AsmInstr('RETURN_VALUE'),
        ),
    )
    fn = types.FunctionType(assemble_function(spec, verify=True), {})
    hir_check(fn, [(3, 5, 6), (7, 2, 5)], [(0, 1, 0), (10, -3, 9), (10**20, 7, 4)])
