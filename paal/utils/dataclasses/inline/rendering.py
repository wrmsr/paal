"""`PyWriter`-based source rendering for inline value-field constructors and flat hash/order tuples."""
import dataclasses as dc
import typing as ta

from ...pygen import PyWriter
from .planning import InlineCtorNode
from .planning import InlineTupleNode


##


def render_inline_ctor_lines(
        node: InlineCtorNode,
        self_name: str,
        *,
        cls_ident: ta.Callable[[str], str],
        slot_expr: ta.Callable[[str], str] | None = None,
) -> list[str]:
    """Render an unindented constructor call expression for an inline property getter."""

    def _slot(name: str) -> str:
        return slot_expr(name) if slot_expr is not None else f'{self_name}.{name}'

    w = PyWriter()

    def _emit(cur: InlineCtorNode, prefix: str = '', suffix: str = '') -> None:
        cid = cls_ident(cur.cls_key)
        if cur.present_slot is not None:
            if not cur.args:
                w.line(f'{prefix}({cid}() if {_slot(cur.present_slot)} else None){suffix}')
                return
            with w.parens(f'{prefix}(', f'){suffix}'):
                _emit(dc.replace(cur, present_slot=None))
                w.line(f'if {_slot(cur.present_slot)}')
                w.line('else None')
            return

        if not cur.args:
            w.line(f'{prefix}{cid}(){suffix}')
            return

        with w.parens(f'{prefix}{cid}(', f'){suffix}'):
            for arg in cur.args:
                arg_pfx = f'{arg.name}=' if arg.kw_only else ''
                if arg.nested is not None:
                    _emit(arg.nested, prefix=arg_pfx, suffix=',')
                else:
                    if arg.slot_name is None:
                        raise TypeError(f'inline ctor arg {arg.name!r} missing slot_name')
                    w.line(f'{arg_pfx}{_slot(arg.slot_name)},')

    _emit(node)
    return w.get_lines()


def render_inline_tuple_expr(
        node: InlineTupleNode,
        obj_name: str,
        *,
        slot_expr: ta.Callable[[str], str] | None = None,
) -> str:
    """Render a clean inline tuple expression for flat `__hash__` / ordering."""

    def _slot(name: str) -> str:
        return slot_expr(name) if slot_expr is not None else f'{obj_name}.{name}'

    parts: list[str] = []
    for item in node.items:
        if isinstance(item, InlineTupleNode):
            parts.append(render_inline_tuple_expr(item, obj_name, slot_expr=slot_expr))
        else:
            parts.append(_slot(item))
    if not parts:
        tup = '()'
    elif len(parts) == 1:
        tup = f'({parts[0]},)'
    else:
        tup = f'({", ".join(parts)})'
    if node.present_slot is not None:
        return f'({tup} if {_slot(node.present_slot)} else None)'
    return tup
