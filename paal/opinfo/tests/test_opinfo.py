import pytest

from .. import OP_INFO_BY_NAME
from .. import OP_INFOS
from .. import PURE_OP_INFOS
from .._gen import RecipeError
from .._gen import build_op_infos
from .._gen import generated_path
from .._gen import render_module
from ..intrinsics import Borrow
from ..intrinsics import LoadLocal
from ..intrinsics import Oparg
from ..recipes import Recipe


##


def test_generated_table_is_up_to_date() -> None:
    # the checked-in _op_infos.py must match a fresh codegen run (regenerate with `make gen-opinfo`)
    with open(generated_path()) as f:
        on_disk = f.read()

    assert render_module(build_op_infos()) == on_disk


def test_table_shapes() -> None:
    assert set(OP_INFO_BY_NAME) == {
        'LOAD_FAST',
        'LOAD_FAST_BORROW',
        'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
        'LOAD_CONST',
        'LOAD_SMALL_INT',
        'BINARY_OP',
        'RETURN_VALUE',
        'STORE_FAST',
        'STORE_FAST_LOAD_FAST',
        'STORE_FAST_STORE_FAST',
        'LOAD_FAST_LOAD_FAST',
        'TO_BOOL',
        'COMPARE_OP',
        'POP_JUMP_IF_FALSE',
        'POP_JUMP_IF_TRUE',
        'JUMP_FORWARD',
        'JUMP_BACKWARD',
        'LOAD_GLOBAL',
        'LOAD_ATTR',
        'PUSH_NULL',
        'POP_TOP',
        'CALL',
        'GET_ITER',
        'FOR_ITER',
        'END_FOR',
        'POP_ITER',
        'BUILD_LIST',
        'BUILD_TUPLE',
        'BUILD_SET',
        'BUILD_MAP',
        'STORE_SUBSCR',
        'UNARY_NEGATIVE',
        'UNARY_INVERT',
        'UNARY_NOT',
        'IS_OP',
        'CONTAINS_OP',
        'FORMAT_WITH_SPEC',
        'COPY',
        'SWAP',
        'LIST_APPEND',
        'SET_ADD',
        'MAP_ADD',
        'LOAD_FAST_AND_CLEAR',
        'RERAISE',
        'PUSH_EXC_INFO',
        'CHECK_EXC_MATCH',
        'POP_EXCEPT',
        'LOAD_FAST_CHECK',
        'DELETE_FAST',
    }

    binop = OP_INFO_BY_NAME['BINARY_OP']
    assert binop.inputs == ('lhs', 'rhs')
    assert binop.outputs == ('res',)
    assert binop.has_oparg and binop.may_error and not binop.terminator
    assert binop.control == 'next'

    ret = OP_INFO_BY_NAME['RETURN_VALUE']
    assert ret.inputs == ('retval',)
    assert ret.terminator and ret.control == 'return'

    lfb2 = OP_INFO_BY_NAME['LOAD_FAST_BORROW_LOAD_FAST_BORROW']
    assert lfb2.outputs == ('value1', 'value2')

    # branch/jump control shapes are owned by the lowerer; branches name a recipe-local flag to jnz on
    store = OP_INFO_BY_NAME['STORE_FAST']
    assert store.inputs == ('value',) and store.outputs == () and not store.terminator

    pjif = OP_INFO_BY_NAME['POP_JUMP_IF_FALSE']
    assert pjif.control == 'branch' and pjif.branch_flag == 'flag' and pjif.inputs == ('cond',)

    jf = OP_INFO_BY_NAME['JUMP_FORWARD']
    assert jf.control == 'jump' and jf.inputs == () and jf.terminator

    # FOR_ITER keeps iter (pass-through) and pushes next; it is a bespoke branch whose taken edge is one shallower
    fi = OP_INFO_BY_NAME['FOR_ITER']
    assert fi.control == 'for_iter' and fi.terminator
    assert fi.inputs == ('iter',) and fi.outputs == ('iter', 'next')


def test_oparg_sized_stack_slots() -> None:
    from ..opinfo import StackSlot  # noqa: PLC0415

    # LOAD_GLOBAL pushes the value plus a conditional NULL (the call form); stack effect is oparg-dependent
    lg = OP_INFO_BY_NAME['LOAD_GLOBAL']
    assert lg.outputs == ('res', StackSlot('null', 'oparg&1'))
    assert lg.pushes(0) == 1 and lg.pushes(1) == 2 and lg.refuse_when_present == ()

    # LOAD_ATTR: the conditional self_or_null (method-load form) is a NULL marker, produced, so both forms are supported
    la = OP_INFO_BY_NAME['LOAD_ATTR']
    assert la.inputs == ('owner',)
    assert la.outputs == ('attr', StackSlot('self_or_null', 'oparg&1'))
    assert la.refuse_when_present == () and la.pushes(0) == 1 and la.pushes(1) == 2

    # CALL consumes callable + self_or_null + an oparg-sized args array (bespoke lowering handles the array)
    call = OP_INFO_BY_NAME['CALL']
    assert call.inputs == ('callable', 'self_or_null', StackSlot('args', 'oparg'))
    assert call.outputs == ('res',) and call.may_error
    assert call.pops(0) == 2 and call.pops(3) == 5 and call.pushes(3) == 1

    # container builds consume an oparg-sized value array (2*oparg for MAP) and push one container
    bl = OP_INFO_BY_NAME['BUILD_LIST']
    assert bl.inputs == (StackSlot('values', 'oparg'),) and bl.pops(3) == 3 and bl.pushes(3) == 1
    bm = OP_INFO_BY_NAME['BUILD_MAP']
    assert bm.inputs == (StackSlot('values', 'oparg*2'),) and bm.pops(2) == 4  # 2 key/value pairs -> 4 slots

    # STORE_SUBSCR is a fixed three-input, no-output op
    ss = OP_INFO_BY_NAME['STORE_SUBSCR']
    assert ss.inputs == ('v', 'container', 'sub') and ss.outputs == () and ss.may_error


def test_derived_views_come_from_single_list() -> None:
    assert all(oi in OP_INFOS for oi in PURE_OP_INFOS)
    assert {oi.name for oi in PURE_OP_INFOS} == {
        'LOAD_FAST', 'LOAD_FAST_BORROW', 'POP_TOP', 'POP_ITER', 'PUSH_NULL', 'UNARY_NOT', 'COPY', 'SWAP',
    }


def test_codegen_validates_name_flow() -> None:
    # a recipe that reads a value it never produced must fail the build, not silently generate
    from pyops.analyzer import analyze_files  # noqa: PLC0415

    from .._gen import _build_one  # noqa: PLC0415
    from .._gen import _csrc_path  # noqa: PLC0415

    analysis = analyze_files([_csrc_path()])
    bad = Recipe(semantic_uop='_BINARY_OP', body=(Borrow(ref='nope', out='x'),))

    with pytest.raises(RecipeError):
        _build_one(analysis, 'BINARY_OP', bad)


def test_every_output_is_produced() -> None:
    # structural invariant: every UNCONDITIONAL output is produced by some intrinsic; a conditional output the recipe
    # omits must instead be recorded in refuse_when_present (the front-end refuses opargs that would need it). A
    # self-lowering marker owns its whole stack effect, so the fixed-slot production rule does not apply to it.
    from .._gen import _SELF_LOWERING  # noqa: PLC0415
    from ..opinfo import slot_name  # noqa: PLC0415
    from ..opinfo import slot_size_expr  # noqa: PLC0415

    for oi in OP_INFOS:
        if any(isinstance(node, _SELF_LOWERING) for node in oi.recipe):
            continue
        produced = {getattr(node, 'out', None) for node in oi.recipe}
        input_names = {slot_name(s) for s in oi.inputs}
        for slot in oi.outputs:
            if slot_name(slot) in produced or slot_name(slot) in input_names:  # produced, or a pass-through input
                continue
            assert slot_size_expr(slot) != '', f'{oi.name}: unconditional output {slot!r} not produced'
            assert slot_size_expr(slot) in oi.refuse_when_present, f'{oi.name}: {slot!r} neither produced nor refused'


def test_intrinsics_are_a_type_hierarchy() -> None:
    # the discriminator is the node type, not a kind enum
    from ..intrinsics import Intrinsic  # noqa: PLC0415

    node = LoadLocal(index=Oparg(), out='x')
    assert isinstance(node, LoadLocal)
    assert isinstance(node, Intrinsic)
