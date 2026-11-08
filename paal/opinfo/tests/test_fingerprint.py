"""
The DSL-fingerprint pins on hand recipes (opinfo/fingerprint.py). Each test edits a copy of pyops' bytecodes.c the way a
CPython release might, re-analyzes it, and checks what the fingerprint - and so _gen - makes of the edit.
"""
import os.path
import tempfile

import pytest

from ...pyops.analyzer import Analysis
from ...pyops.analyzer import analyze_files
from .._gen import RecipeError
from .._gen import _check_dsl_pin
from .._gen import _csrc_path
from .._gen import _recipe_for
from ..fingerprint import dsl_fingerprint
from ..recipes import RECIPES
from ..recipes import Recipe


##


def _dsl() -> str:
    with open(_csrc_path()) as f:
        return f.read()


def _analyze(src: str) -> Analysis:
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'bytecodes.c')
        with open(path, 'w') as f:
            f.write(src)
        return analyze_files([path])


def _edit(src: str, old: str, new: str) -> str:
    assert src.count(old) == 1, f'edit anchor not unique in bytecodes.c: {old!r}'  # the DSL moved: update the test
    return src.replace(old, new)


_SET_ADD_ERROR = """int err = _PySet_AddTakeRef((PySetObject *)set_o,
                                        PyStackRef_AsPyObjectSteal(v));
            ERROR_IF(err);"""


def test_every_hand_recipe_is_pinned_to_the_current_dsl() -> None:
    analysis = analyze_files([_csrc_path()])
    for name, recipe in RECIPES.items():
        assert recipe.dsl_fingerprint == dsl_fingerprint(analysis.instructions[name]), name


def test_a_body_change_under_a_hand_recipe_fails_the_build() -> None:
    # the shape of 3.14.10's SET_ADD change: same stack effect and properties, different body
    src = _edit(_dsl(), _SET_ADD_ERROR, _SET_ADD_ERROR.replace('ERROR_IF(err);', 'ERROR_IF(err < 0);'))
    analysis = _analyze(src)

    assert dsl_fingerprint(analysis.instructions['SET_ADD']) != RECIPES['SET_ADD'].dsl_fingerprint
    with pytest.raises(RecipeError, match=r'SET_ADD: its bytecodes\.c definition changed'):
        _recipe_for(analysis, 'SET_ADD')

    # every other op is untouched by the edit, so only SET_ADD trips
    _recipe_for(analysis, 'LIST_APPEND')


def test_comments_and_whitespace_do_not_count() -> None:
    reflowed = _SET_ADD_ERROR.replace('int err = ', '/* reviewed */\n            int   err =\n                ')
    analysis = _analyze(_edit(_dsl(), _SET_ADD_ERROR, reflowed))

    assert dsl_fingerprint(analysis.instructions['SET_ADD']) == RECIPES['SET_ADD'].dsl_fingerprint


def test_specialization_changes_do_not_count() -> None:
    # recipes ignore quickening, so a change inside COMPARE_OP's _SPECIALIZE_ uop must not demand a review
    anchor = 'specializing op(_SPECIALIZE_COMPARE_OP, (counter/1, left, right -- left, right)) {\n'
    analysis = _analyze(_edit(_dsl(), anchor, anchor + '            (void)counter;\n'))

    assert dsl_fingerprint(analysis.instructions['COMPARE_OP']) == RECIPES['COMPARE_OP'].dsl_fingerprint


def test_an_unpinned_hand_recipe_is_refused() -> None:
    analysis = analyze_files([_csrc_path()])
    unpinned = Recipe(semantic_uop='_SET_ADD', body=RECIPES['SET_ADD'].body)

    with pytest.raises(RecipeError, match='no dsl_fingerprint'):
        _check_dsl_pin(analysis.instructions['SET_ADD'], 'SET_ADD', unpinned)
