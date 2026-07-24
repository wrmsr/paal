import dis
import os
import subprocess

import pytest

from ..bytecode import decode_code
from ..bytecodecfg import build_cfg
from ..compilation import compile_code
from ..dumps import dump_cfg
from ..dumps import dump_hir
from ..errors import LoweringError
from ..errors import QbeError
from ..errors import UnsupportedOpcodeError
from ..exceptiontable import parse_exception_table
from ..qbe import render_qbe


def _add(a, b):
    return a + b


def _choose(x):
    if x:
        y = 1
    else:
        y = 2
    return y


def _sum_to(n):
    i = 0
    acc = 0
    while i < n:
        acc = acc + i
        i = i + 1
    return acc


def _try_attr(a):
    try:
        return a.x
    except AttributeError:
        return None


def _call_len(x):
    return len(x)


def _call_kw(f, a):
    return f(x=a)


def _call_ex(f, args):
    return f(*args)


def _local_superinstructions(x, y):
    a, b = x, y
    return a or b


def _maybe_unbound(x):
    if x:
        y = 1
    return y


def _is_op(a, b):
    return a is b


def _unary_negative(a):
    return -a


def _unsupported_list():
    return []


def test_decode_accounts_for_inline_caches():
    fn = decode_code(_add.__code__)

    assert [(instr.offset, instr.opname, instr.cache_entries) for instr in fn.instructions] == [
        (0, 'RESUME', 0),
        (2, 'LOAD_FAST_BORROW_LOAD_FAST_BORROW', 0),
        (4, 'BINARY_OP', 5),
        (16, 'RETURN_VALUE', 0),
    ]


def test_exception_table_parser_matches_dis_oracle():
    ours = parse_exception_table(_try_attr.__code__)
    parse_oracle = getattr(dis, '_parse_exception_table')
    oracle = parse_oracle(_try_attr.__code__)

    assert [(e.start, e.end, e.target, e.depth, e.lasti) for e in ours] == [
        (e.start, e.end, e.target, e.depth, e.lasti) for e in oracle
    ]


def test_exception_cfg_is_visible_and_hir_fails_closed():
    cfg = build_cfg(decode_code(_try_attr.__code__))

    assert any(block.exception_successors for block in cfg.blocks)
    with pytest.raises(LoweringError, match='exceptional CFG lowering is not implemented'):
        compile_code(_try_attr.__code__)


def test_cfg_builds_branches_and_loops():
    choose_cfg = build_cfg(decode_code(_choose.__code__))
    sum_cfg = build_cfg(decode_code(_sum_to.__code__))

    assert 'b0@0' in dump_cfg(choose_cfg)
    assert 'normal=[26,16]' in dump_cfg(choose_cfg)
    assert 'b1@10' in dump_cfg(sum_cfg)
    assert 'normal=[60,20]' in dump_cfg(sum_cfg)
    assert 'b2@20' in dump_cfg(sum_cfg)
    assert 'normal=[10]' in dump_cfg(sum_cfg)


def test_hir_lowers_straightline_and_loop_code():
    add = compile_code(_add.__code__)
    sum_to = compile_code(_sum_to.__code__)

    add_dump = dump_hir(add.hir)
    sum_dump = dump_hir(sum_to.hir)

    assert 'py_binary_op(%0:pyobject, %1:pyobject)' in add_dump
    assert 'return %2:pyobject' in add_dump
    assert 'b1@10(%1:pyobject, %2:pyobject, %3:pyobject)' in sum_dump
    assert 'branch %12:bool b20' in sum_dump
    assert 'jump b10' in sum_dump


def test_call_is_represented_but_not_qbe_lowered():
    compiled = compile_code(_call_len.__code__)

    text = dump_hir(compiled.hir)
    assert 'py_load_global()' in text
    assert 'py_call(' in text

    with pytest.raises(QbeError):
        render_qbe(compiled.hir)


def test_keyword_and_ex_calls_are_represented():
    kw = dump_hir(compile_code(_call_kw.__code__).hir)
    ex = dump_hir(compile_code(_call_ex.__code__).hir)

    assert 'py_call_kw(' in kw
    assert 'argc=1' in kw
    assert 'py_call_function_ex(' in ex
    assert 'flags=0' in ex


def test_local_superinstructions_are_normalized_by_lowering():
    compiled = compile_code(_local_superinstructions.__code__)
    opnames = [instr.opname for instr in compiled.bytecode.instructions]

    assert 'LOAD_FAST_LOAD_FAST' in opnames
    assert 'STORE_FAST_STORE_FAST' in opnames
    assert 'return' in dump_hir(compiled.hir)


def test_maybe_unbound_local_is_explicit_in_hir_and_rejected_by_qbe():
    compiled = compile_code(_maybe_unbound.__code__)
    text = dump_hir(compiled.hir)

    assert 'const_unbound()' in text
    assert 'check_local_bound(' in text
    with pytest.raises(QbeError):
        render_qbe(compiled.hir)


def test_expression_ops_return_python_objects():
    is_op = compile_code(_is_op.__code__, qbe=True)
    unary = compile_code(_unary_negative.__code__, qbe=True)

    assert 'py_is_op(%0:pyobject, %1:pyobject)' in dump_hir(is_op.hir)
    assert 'return %2:pyobject' in dump_hir(is_op.hir)
    assert 'py_unary_op(%0:pyobject)' in dump_hir(unary.hir)
    assert is_op.qbe is not None
    assert 'call $pyssa_is_op' in is_op.qbe.text


def test_qbe_projection_for_supported_subset():
    compiled = compile_code(_sum_to.__code__, qbe=True)

    assert compiled.qbe is not None
    text = compiled.qbe.text
    assert 'function l $_sum_to(l %v0)' in text
    assert '@b10' in text
    assert 'phi @b0' in text
    assert 'call $pyssa_binary_op' in text
    assert 'jnz %v12, @b20, @b60' in text


def test_qbe_projection_is_accepted_by_local_qbe_binary_when_available():
    qbe_path = os.path.join(os.getcwd(), 'ref', 'qbe', 'qbe')
    if not os.path.exists(qbe_path):
        pytest.skip('local qbe binary is not built')

    compiled = compile_code(_sum_to.__code__, qbe=True)

    assert compiled.qbe is not None
    proc = subprocess.run(
        [qbe_path],
        input=compiled.qbe.text,
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert '.text' in proc.stdout


def test_unsupported_opcode_fails_closed():
    with pytest.raises(UnsupportedOpcodeError):
        compile_code(_unsupported_list.__code__)
