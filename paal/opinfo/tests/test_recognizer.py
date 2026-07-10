"""
Tests for the recipe auto-recognizer: it must derive the straight-line recipes correctly (the migrated ops), and it
must fail closed - returning Unrecognized - on every shape it doesn't model (the bespoke / shim-fold overrides). The
strongest end-to-end guard is elsewhere (the native suite executes every op; the generated-table test pins the output);
these tests pin the recognizer's own behavior.
"""
import os

import pyops
from pyops.analyzer import analyze_files

from .. import OP_INFO_BY_NAME
from .._gen import SUPPORTED
from .._gen import build_op_infos
from ..intrinsics import AsObjectBorrow
from ..intrinsics import Close
from ..intrinsics import Dup
from ..intrinsics import LeafCall
from ..intrinsics import LeafCallTable
from ..intrinsics import LoadLocal
from ..intrinsics import Steal
from ..recipes import RECIPES
from ..recognizer import Unrecognized
from ..recognizer import recognize
from ..recognizer import semantic_uop


##


def _analysis():  # noqa: ANN202
    return analyze_files([os.path.join(os.path.dirname(pyops.__file__), 'csrc', 'bytecodes.c')])


def _uop(analysis, name: str):  # noqa: ANN001, ANN202
    return semantic_uop(analysis.instructions[name])


# the ops the recognizer derives (everything supported that has no hand-authored override)
_RECOGNIZED = tuple(n for n in SUPPORTED if n not in RECIPES)


def test_recognizes_load_fast_exactly() -> None:
    a = _analysis()
    body = recognize(_uop(a, 'LOAD_FAST'))
    assert not isinstance(body, Unrecognized)
    assert [type(i).__name__ for i in body] == ['LoadLocal', 'Dup']
    load, dup = body
    assert isinstance(load, LoadLocal) and isinstance(dup, Dup)
    assert dup.ref == load.out          # the DUP reads the loaded local
    assert dup.out == 'value'           # ... and produces the declared stack output


def test_recognizes_binary_op() -> None:
    a = _analysis()
    body = recognize(_uop(a, 'BINARY_OP'))
    assert not isinstance(body, Unrecognized)
    kinds = [type(i).__name__ for i in body]
    assert kinds.count('AsObjectBorrow') == 2 and kinds.count('Close') == 2
    table = next(i for i in body if isinstance(i, LeafCallTable))
    assert table.table == '_PyEval_BinaryOps' and table.may_error   # indexed table call, NULL-errors
    assert any(isinstance(i, Steal) for i in body)


def test_recognizes_get_iter_leaf_matches_shim_arity() -> None:
    a = _analysis()
    body = recognize(_uop(a, 'GET_ITER'))
    assert not isinstance(body, Unrecognized)
    leaf = next(i for i in body if isinstance(i, LeafCall))
    # the DSL calls PyObject_GetIter(borrow(iterable)) -> our shim takes exactly that one arg (no phantom tstate)
    assert leaf.sym == 'paal_get_iter' and leaf.may_error and len(leaf.args) == 1
    assert any(isinstance(i, AsObjectBorrow) for i in body)
    assert any(isinstance(i, Close) for i in body)


def test_all_recognized_ops_derive_a_recipe() -> None:
    a = _analysis()
    for name in _RECOGNIZED:
        body = recognize(_uop(a, name))
        assert not isinstance(body, Unrecognized), f'{name}: {body}'
        assert len(body) >= 1


def test_defers_on_bespoke_and_shimfold_shapes() -> None:
    a = _analysis()
    # (op, expected Unrecognized.reason substring) - each is a deliberate fall-back to a hand-authored override
    cases = {
        'CALL': 'array-stack',            # variable-arity operand window
        'BUILD_LIST': 'array-stack',
        'LOAD_ATTR': 'array-stack',       # conditional self_or_null modeled as an oparg-sized slot
        'TO_BOOL': 'unknown-call',        # int-error + bool materialization -> shim
        'COMPARE_OP': 'unknown-call',
        'FOR_ITER': 'unknown-rhs',        # runtime exhaust/error split
        'RETURN_VALUE': 'statement',      # frame teardown
        'JUMP_BACKWARD': 'statement',     # JUMPBY
        'LOAD_SMALL_INT': 'unknown-rhs',  # immortal static-array load
    }
    for name, reason in cases.items():
        r = recognize(_uop(a, name))
        assert isinstance(r, Unrecognized), f'{name} should defer, got {r}'
        assert r.reason == reason, f'{name}: reason {r.reason!r} != {reason!r}'


def test_semantic_uop_skips_specialization() -> None:
    a = _analysis()
    # BINARY_OP's parts are [_SPECIALIZE_BINARY_OP, _BINARY_OP]; the semantic one is the latter
    assert _uop(a, 'BINARY_OP').name == '_BINARY_OP'
    # LOAD_GLOBAL has two meaningful uops (value + conditional null) -> no single semantic uop
    assert semantic_uop(a.instructions['LOAD_GLOBAL']) is None


def test_recognizer_is_deterministic() -> None:
    a = _analysis()
    for name in _RECOGNIZED:
        assert repr(recognize(_uop(a, name))) == repr(recognize(_uop(a, name)))


def test_recognized_ops_are_in_the_generated_table() -> None:
    # every recognized op made it through _build_one into the runtime table with the same name
    build_op_infos()  # must not raise
    for name in _RECOGNIZED:
        assert name in OP_INFO_BY_NAME
