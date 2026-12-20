"""
Mypy plugin extending stdlib `dataclasses` to understand `dc.field(...) | mod1 | mod2` field-modifier pipes
(e.g. `cond: Value = dc.field() | dc.field_options(repr_fn='short')`).

Temporarily unwraps field-modifier `|` chains to their underlying `dataclasses.field(...)` call while mypy's compiled
`dataclass_class_maker_callback` collects field metadata, then restores the original `OpExpr` so the modifier calls
themselves remain fully type-checked.
"""
import typing as ta

from mypy.nodes import AssignmentStmt
from mypy.nodes import Block
from mypy.nodes import CallExpr
from mypy.nodes import Expression
from mypy.nodes import IfStmt
from mypy.nodes import OpExpr
from mypy.nodes import RefExpr
from mypy.plugin import ClassDefContext
from mypy.plugin import Plugin
from mypy.plugins import dataclasses as mp_dc


##


_FIELD_SPECIFIERS: frozenset[str] = frozenset({
    'dataclasses.field',
})


def _iter_assignments(block: Block) -> ta.Iterator[AssignmentStmt]:
    for stmt in block.body:
        if isinstance(stmt, AssignmentStmt):
            yield stmt
        elif isinstance(stmt, IfStmt):
            for body in stmt.body:
                yield from _iter_assignments(body)
            if stmt.else_body is not None:
                yield from _iter_assignments(stmt.else_body)


def _unwrap_field_pipe(expr: Expression) -> CallExpr | None:
    if not (isinstance(expr, OpExpr) and expr.op == '|'):
        return None
    cur: Expression = expr
    while isinstance(cur, OpExpr) and cur.op == '|':
        cur = cur.left
    if (
            isinstance(cur, CallExpr) and
            isinstance(cur.callee, RefExpr) and
            cur.callee.fullname in _FIELD_SPECIFIERS
    ):
        return cur
    return None


def _dataclass_maker_callback(ctx: ClassDefContext) -> bool:
    saved: list[tuple[AssignmentStmt, Expression]] = []
    for stmt in _iter_assignments(ctx.cls.defs):
        if stmt.new_syntax and (unwrapped := _unwrap_field_pipe(stmt.rvalue)) is not None:
            saved.append((stmt, stmt.rvalue))
            stmt.rvalue = unwrapped
    try:
        return mp_dc.dataclass_class_maker_callback(ctx)
    finally:
        for stmt, orig in saved:
            stmt.rvalue = orig


class PaalDataclassesPlugin(Plugin):
    def get_class_decorator_hook(
            self,
            fullname: str,
    ) -> ta.Callable[[ClassDefContext], None] | None:
        if fullname in mp_dc.dataclass_makers:
            return mp_dc.dataclass_tag_callback
        return None

    def get_class_decorator_hook_2(
            self,
            fullname: str,
    ) -> ta.Callable[[ClassDefContext], bool] | None:
        if fullname in mp_dc.dataclass_makers:
            return _dataclass_maker_callback
        return None


def plugin(version: str) -> type[Plugin]:
    return PaalDataclassesPlugin
