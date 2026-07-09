"""
Codegen for the OpInfo table. Reads the recipes (paal.opinfo.recipes) and the CPython bytecode DSL via pyops (purely a
read-only oracle - we never emit in its style), validates each recipe against the DSL stack effect/properties, and
writes the single declarative runtime table to `_op_infos.py`.

Run with `python -m paal.opinfo._gen` (or `make gen-opinfo`). Deterministic: same inputs -> same output. The generated
file is checked in; a test asserts it is up to date.
"""
import dataclasses as dc
import os.path

import pyops
from pyops.analyzer import Uop
from pyops.analyzer import analyze_files

from .intrinsics import LeafCall
from .intrinsics import LeafCallTable
from .intrinsics import OpargExpr
from .intrinsics import Ref
from .opinfo import CONTROL_KINDS
from .opinfo import OpInfo
from .recipes import RECIPES
from .recipes import Recipe


##


class RecipeError(Exception):
    pass


def _csrc_path() -> str:
    return os.path.join(os.path.dirname(pyops.__file__), 'csrc', 'bytecodes.c')


def _intr_reads(intr: object) -> list[str]:
    reads: list[str] = []
    for f in dc.fields(intr):  # type: ignore[arg-type]
        v = getattr(intr, f.name)
        if f.name in ('ref', 'obj') and isinstance(v, str):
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


def _build_one(analysis: object, name: str, recipe: Recipe) -> OpInfo:
    inst = analysis.instructions.get(name)  # type: ignore[attr-defined]
    if inst is None:
        raise RecipeError(f'{name}: not an instruction in bytecodes.c')

    uop = next((p for p in inst.parts if isinstance(p, Uop) and p.name == recipe.semantic_uop), None)
    if uop is None:
        parts = [p.name for p in inst.parts]
        raise RecipeError(f'{name}: semantic uop {recipe.semantic_uop!r} not among parts {parts}')

    inputs = tuple(s.name for s in uop.stack.inputs)
    outputs = tuple(s.name for s in uop.stack.outputs)
    has_oparg = bool(uop.properties.oparg)
    pure = bool(uop.properties.pure)

    available = set(inputs)
    produced: set[str] = set()
    may_error = False
    uses_oparg = False
    for intr in recipe.body:
        for r in _intr_reads(intr):
            if r not in available:
                raise RecipeError(f'{name}: intrinsic {intr!r} reads undefined value {r!r}')
        uses_oparg = uses_oparg or _intr_uses_oparg(intr)
        may_error = may_error or (isinstance(intr, (LeafCall, LeafCallTable)) and intr.may_error)
        out = getattr(intr, 'out', None)
        if out is not None:
            available.add(out)
            produced.add(out)

    missing = set(outputs) - produced
    if missing:
        raise RecipeError(f'{name}: recipe does not produce stack outputs {sorted(missing)}')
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
        outputs=outputs,
        has_oparg=has_oparg,
        pure=pure,
        may_error=may_error,
        control=recipe.control,
        branch_flag=recipe.branch_flag,
        semantic_uop=recipe.semantic_uop,
        recipe=recipe.body,
    )


def build_op_infos() -> list[OpInfo]:
    analysis = analyze_files([_csrc_path()])
    return [_build_one(analysis, name, recipe) for name, recipe in RECIPES.items()]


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
    intr_names = sorted(n for n in _classes_used(opinfos) if n != 'OpInfo')
    parts = [
        '# @omlish-generated',
        '# ruff: noqa',
        '# flake8: noqa',
        '"""Generated by paal.opinfo._gen from pyops/csrc/bytecodes.c + recipes.py; run `make gen-opinfo`."""',
        *(f'from .intrinsics import {n}' for n in intr_names),
        'from .opinfo import OpInfo',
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
