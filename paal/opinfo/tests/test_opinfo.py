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


def test_derived_views_come_from_single_list() -> None:
    assert all(oi in OP_INFOS for oi in PURE_OP_INFOS)
    assert {oi.name for oi in PURE_OP_INFOS} == {'LOAD_FAST', 'LOAD_FAST_BORROW'}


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
    # structural invariant the codegen guarantees: each declared stack output is produced by some intrinsic
    for oi in OP_INFOS:
        produced = {getattr(node, 'out', None) for node in oi.recipe}
        assert set(oi.outputs) <= produced, oi.name


def test_intrinsics_are_a_type_hierarchy() -> None:
    # the discriminator is the node type, not a kind enum
    from ..intrinsics import Intrinsic  # noqa: PLC0415

    node = LoadLocal(index=Oparg(), out='x')
    assert isinstance(node, LoadLocal)
    assert isinstance(node, Intrinsic)
