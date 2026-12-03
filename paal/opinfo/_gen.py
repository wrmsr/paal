"""
Codegen for the OpInfo table. Reads the recipes (paal.opinfo.recipes) and the CPython bytecode DSL via pyops (purely a
read-only oracle - we never emit in its style), validates each recipe against the DSL stack effect/properties, and
writes the single declarative runtime table to `_op_infos.py`.

Run with `python -m paal.opinfo._gen` (or `make gen-opinfo`). Deterministic: same inputs -> same output. The generated
file is checked in; a test asserts it is up to date.
"""
import os.path

from .. import pyops
from ..pyops.analyzer import Instruction
from ..pyops.analyzer import Uop
from ..pyops.analyzer import analyze_files
from ..utils import dataclasses as dc
from .fingerprint import dsl_fingerprint
from .intrinsics import BuildContainer
from .intrinsics import CallFunctionEx
from .intrinsics import CheckLocalBound
from .intrinsics import CleanupThrow
from .intrinsics import CompareOp
from .intrinsics import DoCall
from .intrinsics import DoCallKw
from .intrinsics import EndAsyncFor
from .intrinsics import EndSend
from .intrinsics import ForIter
from .intrinsics import GetIter
from .intrinsics import LeafCall
from .intrinsics import LeafCallInt
from .intrinsics import LeafCallTable
from .intrinsics import LoadSpecial
from .intrinsics import OpargExpr
from .intrinsics import PushExcInfo
from .intrinsics import RaiseVarargs
from .intrinsics import Ref
from .intrinsics import Reraise
from .intrinsics import ReturnGenerator
from .intrinsics import Send
from .intrinsics import SetFunctionAttribute
from .intrinsics import SwapOp
from .intrinsics import UnpackSequence
from .intrinsics import WithExceptStart
from .intrinsics import YieldValue
from .opinfo import CONTROL_KINDS
from .opinfo import OpInfo
from .opinfo import Slot
from .opinfo import StackSlot
from .opinfo import slot_name
from .opinfo import slot_size_expr
from .recipes import RECIPES
from .recipes import Recipe
from .recognizer import Unrecognized
from .recognizer import recognize
from .recognizer import semantic_uop
from .recognizer import trailing_pop_tops


##


class RecipeError(Exception):
    pass


# Markers whose bespoke lowering owns the op's whole stack effect (variable-arity windows, in-place swaps, multi-output
# handler entries); the fixed-slot output-production check does not apply to a recipe containing one.
_SELF_LOWERING = (
    DoCall,
    DoCallKw,
    CallFunctionEx,
    BuildContainer,
    GetIter,
    ForIter,
    CompareOp,
    SwapOp,
    Reraise,
    PushExcInfo,
    RaiseVarargs,
    UnpackSequence,
    SetFunctionAttribute,
    LoadSpecial,
    WithExceptStart,
    YieldValue,
    ReturnGenerator,
    Send,
    EndSend,
    EndAsyncFor,
    CleanupThrow,
)


def _csrc_path() -> str:
    return os.path.join(os.path.dirname(pyops.__file__), 'csrc', 'bytecodes.c')


def _intr_reads(intr: object) -> list[str]:
    reads: list[str] = []
    for f in dc.fields(intr):  # type: ignore[arg-type]
        v = getattr(intr, f.name)
        if f.name in ('ref', 'obj', 'left', 'right', 'flag') and isinstance(v, str):
            reads.append(v)
        elif isinstance(v, tuple):  # call args
            reads.extend(op.name for op in v if isinstance(op, Ref))
    return reads


def _intr_uses_oparg(intr: object) -> bool:
    for f in dc.fields(intr):  # type: ignore[arg-type]
        v = getattr(intr, f.name)
        if isinstance(v, OpargExpr):
            return True
        if isinstance(v, tuple) and any(isinstance(op, OpargExpr) for op in v):
            return True
    return False


def _find_uop(inst: object, name: str, opname: str) -> Uop:
    uop = next((p for p in inst.parts if isinstance(p, Uop) and p.name == name), None)  # type: ignore[attr-defined]
    if uop is None:
        parts = [p.name for p in inst.parts]  # type: ignore[attr-defined]
        raise RecipeError(f'{opname}: uop {name!r} not among parts {parts}')
    return uop


def _norm_size(size: str) -> str:
    # pyops writes a single unconditional slot as '' or '1'; normalize both to '' so the table stays a bare name.
    return '' if size in ('', '1') else size.replace(' ', '')


def _slot(stack_item: object) -> Slot:
    size = _norm_size(getattr(stack_item, 'size', '') or '')
    nm = getattr(stack_item, 'name')  # noqa: B009
    return nm if size == '' else StackSlot(nm, size)


def _build_one(analysis: object, name: str, recipe: Recipe) -> OpInfo:
    inst = analysis.instructions.get(name)  # type: ignore[attr-defined]
    if inst is None:
        raise RecipeError(f'{name}: not an instruction in bytecodes.c')

    uop = _find_uop(inst, recipe.semantic_uop, name)
    inputs: tuple[Slot, ...]
    outputs: list[Slot]
    if recipe.stack is not None:
        # A composite op whose uops split the effect across a consumed intermediate (POP_JUMP_IF_NONE = _IS_NONE +
        # _POP_JUMP_IF_TRUE) has no single uop with the net effect; the recipe states it explicitly (each name a plain
        # size-1 slot). has_oparg/pure still come from the named semantic uop.
        inputs = tuple(recipe.stack[0])
        outputs = list(recipe.stack[1])
    else:
        inputs = tuple(_slot(s) for s in uop.stack.inputs)
        outputs = [_slot(s) for s in uop.stack.outputs]
        tpops = trailing_pop_tops(inst)
        if tpops:
            outputs = outputs[:-tpops]
    has_oparg = bool(uop.properties.oparg)
    pure = bool(uop.properties.pure)

    # Some instructions span uops (LOAD_GLOBAL = _LOAD_GLOBAL + _PUSH_NULL_CONDITIONAL). also_uops append their pushes
    # to the stack shape; we only support append-only extras (no inter-uop stack consumption) and fail closed otherwise.
    for extra_name in recipe.also_uops:
        extra = _find_uop(inst, extra_name, name)
        if extra.stack.inputs:
            raise RecipeError(f'{name}: also_uop {extra_name!r} consumes stack; only append-only extras are supported')
        outputs.extend(_slot(s) for s in extra.stack.outputs)
        has_oparg = has_oparg or bool(extra.properties.oparg)

    available = {slot_name(s) for s in inputs}
    produced: set[str] = set()
    may_error = False
    uses_oparg = False
    for intr in recipe.body:
        for r in _intr_reads(intr):
            if r not in available:
                raise RecipeError(f'{name}: intrinsic {intr!r} reads undefined value {r!r}')
        uses_oparg = uses_oparg or _intr_uses_oparg(intr)
        may_error = may_error or isinstance(
            intr, (
                DoCall, DoCallKw, CallFunctionEx, GetIter, ForIter, BuildContainer, CompareOp, CheckLocalBound,
                LoadSpecial, WithExceptStart, Send, EndAsyncFor,
            ),
        ) or (
            isinstance(intr, (LeafCall, LeafCallTable, LeafCallInt)) and intr.may_error
        )
        out = getattr(intr, 'out', None)
        if out is not None:
            available.add(out)
            produced.add(out)

    # Unconditional outputs must be produced (or be pass-through: an output whose name is also an input, e.g. FOR_ITER's
    # `iter`, which stays on the stack). A conditional output (size like 'oparg&1') the recipe does NOT produce is
    # allowed: the op form is unsupported and the front-end refuses opargs that make the slot present (see
    # OpInfo.refuse_when_present). A self-lowering marker (its bespoke lowering owns the whole stack effect, e.g.
    # PUSH_EXC_INFO's two fresh outputs) is trusted to produce its outputs; the fixed-slot check does not apply.
    self_lowering = any(isinstance(i, _SELF_LOWERING) for i in recipe.body)
    input_names = {slot_name(s) for s in inputs}
    missing = {} if self_lowering else {
        slot_name(s) for s in outputs
        if slot_size_expr(s) == '' and slot_name(s) not in produced and slot_name(s) not in input_names
    }
    if missing:
        raise RecipeError(f'{name}: recipe does not produce stack outputs {sorted(missing)}')
    refuse_when_present = () if self_lowering else tuple(dict.fromkeys(
        slot_size_expr(s) for s in outputs
        # a sized output the recipe doesn't produce is a refusable conditional (LOAD_GLOBAL's null) - UNLESS it is
        # also a sized input, i.e. a pass-through window (SWAP/COPY/LIST_APPEND's `unused[oparg-…]`), always present.
        if slot_size_expr(s) != '' and slot_name(s) not in produced and slot_name(s) not in input_names
    ))
    if uses_oparg and not has_oparg:
        raise RecipeError(f'{name}: recipe uses oparg but the DSL marks no oparg')

    if recipe.control not in CONTROL_KINDS:
        raise RecipeError(f'{name}: unknown control {recipe.control!r} (expected one of {sorted(CONTROL_KINDS)})')
    if recipe.control == 'branch':
        if not recipe.branch_flag:
            raise RecipeError(f'{name}: control=branch requires a branch_flag')
        if recipe.branch_flag not in produced:
            raise RecipeError(f'{name}: branch_flag {recipe.branch_flag!r} is not produced by the recipe')
    elif recipe.branch_flag:
        raise RecipeError(f'{name}: branch_flag is only valid with control=branch')
    if recipe.control == 'return' and not outputs:
        raise RecipeError(f'{name}: control=return requires the recipe to produce a stack output to return')

    return OpInfo(
        name=name,
        inputs=inputs,
        outputs=tuple(outputs),
        has_oparg=has_oparg,
        pure=pure,
        may_error=may_error,
        control=recipe.control,
        branch_flag=recipe.branch_flag,
        refuse_when_present=refuse_when_present,
        semantic_uop=recipe.semantic_uop,
        recipe=recipe.body,
    )


# The opcodes the baseline tier compiles, in table order. An op with a hand-authored entry in recipes.py (RECIPES, used
# here as OVERRIDES) uses it - those are the bespoke, oparg-conditional, and shim-fold shapes the recognizer defers on.
# Every other op is derived from its pyops uop body by the recognizer.
SUPPORTED: tuple[str, ...] = (
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'LOAD_FAST_LOAD_FAST',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
    'LOAD_CONST',
    'LOAD_SMALL_INT',
    'BINARY_OP',
    'UNARY_NEGATIVE',
    'UNARY_INVERT',
    'UNARY_NOT',
    'IS_OP',
    'CONTAINS_OP',
    'RETURN_VALUE',
    'STORE_FAST',
    'POP_TOP',
    'CALL',
    'CALL_KW',
    'CALL_FUNCTION_EX',
    'BUILD_LIST',
    'BUILD_TUPLE',
    'BUILD_SET',
    'BUILD_MAP',
    'BUILD_SLICE',
    'STORE_SUBSCR',
    'GET_ITER',
    'FOR_ITER',
    'END_FOR',
    'POP_ITER',
    'PUSH_NULL',
    'LOAD_GLOBAL',
    'LOAD_ATTR',
    'STORE_FAST_LOAD_FAST',
    'STORE_FAST_STORE_FAST',
    'TO_BOOL',
    'COMPARE_OP',
    'POP_JUMP_IF_FALSE',
    'POP_JUMP_IF_TRUE',
    'JUMP_FORWARD',
    'JUMP_BACKWARD',
    'JUMP_BACKWARD_NO_INTERRUPT',
    'FORMAT_WITH_SPEC',  # added with only a shim + a _LEAF_SHIMS entry - the recipe is recognizer-derived
    'COPY',
    'SWAP',
    'LIST_APPEND',
    'SET_ADD',
    'MAP_ADD',
    'LIST_EXTEND',
    'SET_UPDATE',
    'DICT_UPDATE',
    'DICT_MERGE',
    'LOAD_FAST_AND_CLEAR',
    'RERAISE',
    'YIELD_VALUE',
    'RETURN_GENERATOR',
    'SEND',
    'END_SEND',
    'CLEANUP_THROW',
    'GET_AWAITABLE',
    'GET_AITER',
    'GET_ANEXT',
    'END_ASYNC_FOR',
    'PUSH_EXC_INFO',
    'CHECK_EXC_MATCH',
    'POP_EXCEPT',
    'LOAD_FAST_CHECK',
    'DELETE_FAST',
    'RAISE_VARARGS',
    'LOAD_COMMON_CONSTANT',
    'STORE_ATTR',
    'DELETE_ATTR',
    'DELETE_SUBSCR',
    'STORE_GLOBAL',
    'LOAD_NAME',
    'STORE_NAME',
    'DELETE_NAME',
    'LOAD_LOCALS',
    'LOAD_FROM_DICT_OR_GLOBALS',
    'LOAD_FROM_DICT_OR_DEREF',
    'LOAD_SUPER_ATTR',
    'IMPORT_NAME',
    'IMPORT_FROM',
    'BINARY_SLICE',
    'STORE_SLICE',
    'CALL_INTRINSIC_1',
    'POP_JUMP_IF_NONE',
    'POP_JUMP_IF_NOT_NONE',
    'FORMAT_SIMPLE',
    'CONVERT_VALUE',
    'BUILD_STRING',
    'UNPACK_SEQUENCE',
    'MAKE_CELL',
    'COPY_FREE_VARS',
    'LOAD_DEREF',
    'STORE_DEREF',
    'MAKE_FUNCTION',
    'SET_FUNCTION_ATTRIBUTE',
    'LOAD_SPECIAL',
    'WITH_EXCEPT_START',
)


def _check_dsl_pin(inst: Instruction, name: str, recipe: Recipe) -> None:
    # A hand recipe is only validated against its uop's stack effect/properties below, so it also pins the DSL text it
    # was written against (see fingerprint.py). Recognizer-derived recipes need no pin: they are re-derived each run.
    actual = dsl_fingerprint(inst)
    if recipe.dsl_fingerprint == actual:
        return
    if not recipe.dsl_fingerprint:
        raise RecipeError(f'{name}: hand recipe has no dsl_fingerprint; once reviewed, pin {actual!r}')
    raise RecipeError(
        f'{name}: its bytecodes.c definition changed since the hand recipe was last reviewed (recipe pins '
        f'{recipe.dsl_fingerprint!r}, the DSL is now {actual!r}). Review the recipe against the new definition (e.g. '
        f'`git diff pyops/csrc/bytecodes.c`), then re-pin its dsl_fingerprint.',
    )


def _recipe_for(analysis: object, name: str) -> Recipe:
    inst = analysis.instructions.get(name)  # type: ignore[attr-defined]

    override = RECIPES.get(name)
    if override is not None:
        if inst is None:
            raise RecipeError(f'{name}: not an instruction in bytecodes.c')
        _check_dsl_pin(inst, name, override)
        return override

    uop = semantic_uop(inst) if inst is not None else None
    if uop is None:
        raise RecipeError(f'{name}: no single semantic uop and no hand-authored override')
    body = recognize(uop, trailing_pops=trailing_pop_tops(inst))
    if isinstance(body, Unrecognized):
        raise RecipeError(f'{name}: not recognized ({body.reason}: {body.detail!r}) and no hand-authored override')
    return Recipe(semantic_uop=uop.name, body=body)


def build_op_infos() -> list[OpInfo]:
    analysis = analyze_files([_csrc_path()])
    return [_build_one(analysis, name, _recipe_for(analysis, name)) for name in SUPPORTED]


##


def _classes_used(opinfos: list[OpInfo]) -> set[str]:
    names = {'OpInfo'}

    def walk(o: object) -> None:
        if dc.is_dataclass(o) and not isinstance(o, type):
            names.add(type(o).__name__)
            for f in dc.fields(o):
                walk(getattr(o, f.name))
        elif isinstance(o, tuple):
            for x in o:
                walk(x)

    for oi in opinfos:
        walk(oi)
    return names


_INDENT = '    '


def _pp(obj: object, level: int) -> str:
    """Pretty-print a node tree to source: each field/element on its own line; () and no-arg calls stay inline."""

    if dc.is_dataclass(obj) and not isinstance(obj, type):
        fields = dc.fields(obj)
        if not fields:
            return f'{type(obj).__name__}()'
        pad = _INDENT * (level + 1)
        inner = ''.join(f'{pad}{f.name}={_pp(getattr(obj, f.name), level + 1)},\n' for f in fields)
        return f'{type(obj).__name__}(\n{inner}{_INDENT * level})'

    if isinstance(obj, tuple):
        if not obj:
            return '()'
        pad = _INDENT * (level + 1)
        inner = ''.join(f'{pad}{_pp(x, level + 1)},\n' for x in obj)
        return f'(\n{inner}{_INDENT * level})'

    return repr(obj)


def render_module(opinfos: list[OpInfo]) -> str:
    # StackSlot is defined alongside OpInfo; everything else used in the table is an intrinsic node.
    used = _classes_used(opinfos)
    opinfo_names = sorted(n for n in used if n in ('OpInfo', 'StackSlot'))
    intr_names = sorted(n for n in used if n not in ('OpInfo', 'StackSlot'))
    parts = [
        '# @omlish-generated',
        '# ruff: noqa',
        '# flake8: noqa',
        '"""Generated by paal.opinfo._gen from pyops/csrc/bytecodes.c + recipes.py; run `make gen-opinfo`."""',
        *(f'from .intrinsics import {n}' for n in intr_names),
        *(f'from .opinfo import {n}' for n in opinfo_names),
        '',
        '',
        'OP_INFOS = [',
        '',
    ]
    for oi in opinfos:
        parts.append(f'{_INDENT}{_pp(oi, 1)},')
        parts.append('')
    parts.append(']')
    return '\n'.join(parts) + '\n'


def generated_path() -> str:
    return os.path.join(os.path.dirname(__file__), '_op_infos.py')


def main() -> None:
    opinfos = build_op_infos()
    src = render_module(opinfos)
    path = generated_path()
    with open(path, 'w') as f:
        f.write(src)
    print(f'wrote {path} ({len(opinfos)} ops)')


if __name__ == '__main__':
    main()
