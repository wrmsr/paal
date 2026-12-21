import opcode
import sys
import types

import pytest

from ..decoding import DecodedCode
from ..decoding import UnsupportedError
from ..decoding import decode


##


def _names(d: DecodedCode) -> list[str]:
    return [i.opinfo.name for i in d.instrs]


def _block(d: DecodedCode, label: str):  # noqa: ANN202
    return next(b for b in d.blocks if b.label == label)


def test_decode_add() -> None:
    def f(a, b):
        return a + b

    d = decode(f.__code__)

    assert _names(d)[-1] == 'RETURN_VALUE'
    binops = [i for i in d.instrs if i.opinfo.name == 'BINARY_OP']
    assert len(binops) == 1
    assert binops[0].stack_depth == 2          # both operands loaded first
    assert d.instrs[-1].stack_depth == 1       # RETURN_VALUE sees one value
    assert d.stacksize >= 2


def test_decode_const_return() -> None:
    def g():
        return 'native'

    d = decode(g.__code__)

    assert _names(d) == ['LOAD_CONST', 'RETURN_VALUE']
    assert d.instrs[0].stack_depth == 0
    assert d.instrs[-1].opinfo.terminator


def test_cfg_if_else() -> None:
    def f(x):
        if x:
            y = 1
        else:
            y = 2
        return y

    d = decode(f.__code__, refuse_instrumented=False)

    # entry ends in a branch to two blocks; both return; every block enters at operand depth 0
    entry = _block(d, d.entry_label)
    assert entry.instrs[-1].opinfo.name == 'POP_JUMP_IF_FALSE'
    assert len(entry.successors) == 2
    assert all(b.entry_depth == 0 for b in d.blocks)
    returns = [b for b in d.blocks if b.instrs[-1].opinfo.name == 'RETURN_VALUE']
    assert len(returns) == 2 and all(b.successors == () for b in returns)


def test_cfg_while_loop_has_backedge() -> None:
    def f(n):
        i = 0
        acc = 0
        while i < n:
            acc = acc + i
            i = i + 1
        return acc

    d = decode(f.__code__, refuse_instrumented=False)

    # the loop header is reached by both the entry fallthrough and the body's JUMP_BACKWARD (a real backedge)
    header = next(b for b in d.blocks if any(i.opinfo.name == 'COMPARE_OP' for i in b.instrs))
    body = next(b for b in d.blocks if b.instrs[-1].opinfo.name == 'JUMP_BACKWARD')
    assert body.successors == (header.label,)
    assert header.instrs[-1].opinfo.name == 'POP_JUMP_IF_FALSE'
    preds = [b for b in d.blocks if header.label in b.successors]
    assert len(preds) == 2  # entry + backedge


def test_cfg_for_loop() -> None:
    def f(xs):
        total = 0
        for x in xs:
            total = total + x
        return total

    d = decode(f.__code__, refuse_instrumented=False)

    header = next(b for b in d.blocks if b.instrs[-1].opinfo.name == 'FOR_ITER')
    # FOR_ITER has two successors at different depths: the exhausted exit is one shallower than the loop body
    taken, fallthrough = header.successors
    taken_block = _block(d, taken)
    body_block = _block(d, fallthrough)
    assert taken_block.entry_depth == header.entry_depth       # exhausted: iter still on the stack
    assert body_block.entry_depth == header.entry_depth + 1    # body: iter + next
    # the exhausted edge lands on POP_ITER (END_FOR, the dead landing pad, is skipped and pruned)
    assert taken_block.instrs[0].opinfo.name == 'POP_ITER'
    assert all(b.instrs[0].opinfo.name != 'END_FOR' for b in d.blocks)
    # the body loops back to the header (backedge)
    assert header.label in body_block.successors


def test_refuse_unsupported_op() -> None:
    def f(a):
        match a:  # a class pattern: MATCH_CLASS has no recipe
            case int():
                return 1
        return 0

    with pytest.raises(UnsupportedError) as ei:
        decode(f.__code__)
    assert ei.value.reason == 'unsupported_op'


def test_a_coroutine_decodes_with_its_resumption_points() -> None:
    async def f(a):
        return await a + 1

    decoded = decode(f.__code__)
    enders = [b.instrs[-1].opinfo.name for b in decoded.blocks if b.instrs[-1].opinfo.control in ('yield', 'send')]
    assert sorted(enders) == ['RETURN_GENERATOR', 'SEND', 'YIELD_VALUE']


def test_a_generator_decodes_with_its_resumption_points() -> None:
    def f(n):
        for i in range(n):
            yield i + 1

    decoded = decode(f.__code__)
    enders = [b.instrs[-1] for b in decoded.blocks if b.instrs[-1].opinfo.control == 'yield']
    assert [i.opinfo.name for i in enders] == ['RETURN_GENERATOR', 'YIELD_VALUE']
    # each is followed by a block of its own: where the frame is resumed, the sent value on its stack
    by_label = {b.label: b for b in decoded.blocks}
    for b in decoded.blocks:
        if b.instrs[-1].opinfo.control == 'yield':
            (after,) = b.successors
            assert by_label[after].entry_depth == b.instrs[-1].stack_depth - b.instrs[-1].opinfo.pops(0) + 1


def test_comprehension_exception_edges_decode() -> None:
    # a comprehension's exception table is now built into handler edges rather than refused; its handler block compiles.
    def f(xs):
        return [x + 1 for x in xs]

    assert f.__code__.co_exceptiontable
    d = decode(f.__code__)
    assert any(i.handler is not None for b in d.blocks for i in b.instrs)
    assert any(i.opinfo.name == 'RERAISE' for b in d.blocks for i in b.instrs)


def test_refuse_when_traced() -> None:
    def f(a, b):
        return a + b

    old = sys.gettrace()
    sys.settrace(lambda *a: None)
    try:
        with pytest.raises(UnsupportedError) as ei:
            decode(f.__code__)
        assert ei.value.reason == 'instrumented'
    finally:
        sys.settrace(old)


def test_malformed_opargs_fail_closed() -> None:
    def _tmpl(x):
        return x

    base = _tmpl.__code__

    # 1. Out-of-range varname/const/name oparg (EXTENDED_ARG + LOAD_FAST past co_varnames): must raise
    #    UnsupportedError rather than leaking raw IndexError from dis._get_name_info.
    bad_local_code = base.replace(
        co_code=bytes([
            opcode.opmap['RESUME'], 0, 0, 0,
            opcode.opmap['EXTENDED_ARG'], 1,
            opcode.opmap['LOAD_FAST'], 5,
            opcode.opmap['RETURN_VALUE'], 0,
        ]),
        co_exceptiontable=b'',
    )
    assert isinstance(bad_local_code, types.CodeType)
    with pytest.raises(UnsupportedError) as ei1:
        decode(bad_local_code, refuse_instrumented=False)
    assert ei1.value.reason == 'bad_bytecode'

    # 2. Out-of-range LOAD_SPECIAL oparg (past opcode._special_method_names): must raise UnsupportedError
    #    rather than leaking raw IndexError from dis.
    bad_special_code = base.replace(
        co_code=bytes([
            opcode.opmap['RESUME'], 0, 0, 0,
            opcode.opmap['LOAD_SPECIAL'], 200,
            opcode.opmap['RETURN_VALUE'], 0,
        ]),
        co_exceptiontable=b'',
    )
    with pytest.raises(UnsupportedError) as ei2:
        decode(bad_special_code, refuse_instrumented=False)
    assert ei2.value.reason == 'bad_bytecode'

    # 3. Negative-sized oparg stack slots (SWAP 0/1 -> unused[oparg-2], COPY/LIST_APPEND/SET_ADD/MAP_ADD 0 ->
    #    unused[oparg-1]): must fail closed as UnsupportedError('bad_bytecode') rather than crashing HIR lifting with
    #    IndexError (caught by malformed-bytecode fuzzing on 8-byte co_code 7400b505c20e9002).
    bad_slot_cases = [
        bytes([opcode.opmap['SWAP'], 0, opcode.opmap['LOAD_SMALL_INT'], 0, opcode.opmap['RETURN_VALUE'], 0]),
        bytes([opcode.opmap['LOAD_SMALL_INT'], 1, opcode.opmap['SWAP'], 1, opcode.opmap['RETURN_VALUE'], 0]),
        bytes([opcode.opmap['COPY'], 0, opcode.opmap['RETURN_VALUE'], 0]),
        bytes([opcode.opmap['LOAD_SMALL_INT'], 1, opcode.opmap['LIST_APPEND'], 0, opcode.opmap['RETURN_VALUE'], 0]),
        bytes([opcode.opmap['LOAD_SMALL_INT'], 1, opcode.opmap['SET_ADD'], 0, opcode.opmap['RETURN_VALUE'], 0]),
        bytes([
            opcode.opmap['LOAD_SMALL_INT'], 1,
            opcode.opmap['LOAD_SMALL_INT'], 2,
            opcode.opmap['MAP_ADD'], 0,
            opcode.opmap['RETURN_VALUE'], 0,
        ]),
        bytes.fromhex('7400b505c20e9002'),
    ]
    for raw_code in bad_slot_cases:
        bad_code = base.replace(co_code=raw_code, co_exceptiontable=b'')
        assert isinstance(bad_code, types.CodeType)
        with pytest.raises(UnsupportedError) as ei_slot:
            decode(bad_code, refuse_instrumented=False)
        assert ei_slot.value.reason == 'bad_bytecode'
