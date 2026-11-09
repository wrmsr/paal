"""
Render a MIR Function to QBE IL text. This is the temporary bridge to the existing pyqbe stack (which parses text);
per the plan it will be replaced by building pyqbe IR / pyasm directly, with no text in the middle.
"""
import typing as ta

from ..utils import check
from .nodes import Alloc
from .nodes import Bin
from .nodes import Block
from .nodes import Call
from .nodes import Cmp
from .nodes import Comment
from .nodes import Const
from .nodes import Conv
from .nodes import Copy
from .nodes import Function
from .nodes import Inst
from .nodes import Jmp
from .nodes import Jnz
from .nodes import Load
from .nodes import Macro
from .nodes import Phi
from .nodes import Ret
from .nodes import Store
from .nodes import Temp
from .nodes import Term
from .nodes import Value


##


def render_value(v: Value) -> str:
    if isinstance(v, Temp):
        return f'%{v.name}'

    if isinstance(v, Const):
        return str(v.value)

    raise TypeError(v)


def comment_text(text: str) -> str:
    # one line, and nothing either text format reads as more than a comment (pyasm strips /* ... */ blocks first)
    return ' '.join(text.replace('/*', '/ *').replace('*/', '* /').splitlines())


def _note(line: str, value: Value, symbols: ta.Mapping[int, str] | None) -> str:
    # a known address (a helper, a CPython function) annotated with its name when comments are on
    if symbols and isinstance(value, Const) and (name := symbols.get(value.value)) is not None:
        return f'{line}  # {name}'
    return line


def render_inst(inst: Inst, symbols: ta.Mapping[int, str] | None = None) -> str:
    if isinstance(inst, Comment):
        return f'# {comment_text(inst.text)}'

    if isinstance(inst, Macro):
        raise TypeError(f'unexpanded macro {type(inst).__name__} reached the renderer (run the expansion pass first)')

    if isinstance(inst, Copy):
        return _note(f'%{inst.dst.name} ={inst.ty.value} copy {render_value(inst.src)}', inst.src, symbols)

    if isinstance(inst, Phi):
        args = ', '.join(f'@{lbl} {render_value(v)}' for lbl, v in inst.incoming)
        return f'%{inst.dst.name} ={inst.ty.value} phi {args}'

    if isinstance(inst, (Bin, Cmp)):
        return f'%{inst.dst.name} ={inst.ty.value} {inst.op} {render_value(inst.lhs)}, {render_value(inst.rhs)}'

    if isinstance(inst, Load):
        op = inst.op if inst.op is not None else f'load{inst.ty.value}'
        return f'%{inst.dst.name} ={inst.ty.value} {op} {render_value(inst.addr)}'

    if isinstance(inst, Store):
        return f'store{inst.ty.value} {render_value(inst.val)}, {render_value(inst.addr)}'

    if isinstance(inst, Alloc):
        return f'%{inst.dst.name} =l alloc8 {inst.size}'

    if isinstance(inst, Conv):
        return f'%{inst.dst.name} ={inst.ty.value} {inst.op} {render_value(inst.src)}'

    if isinstance(inst, Call):
        args = ', '.join(f'{a.ty.value} {render_value(a.val)}' for a in inst.args)
        callexpr = f'call {render_value(inst.fn)}({args})'
        if inst.dst is None:
            return _note(callexpr, inst.fn, symbols)
        ty = check.not_none(inst.ty)
        return _note(f'%{inst.dst.name} ={ty.value} {callexpr}', inst.fn, symbols)

    raise TypeError(inst)


def render_term(term: Term) -> str:
    if isinstance(term, Jmp):
        return f'jmp @{term.target}'

    if isinstance(term, Jnz):
        return f'jnz {render_value(term.cond)}, @{term.if_true}, @{term.if_false}'

    if isinstance(term, Ret):
        return 'ret' if term.value is None else f'ret {render_value(term.value)}'

    raise TypeError(term)


def render_block(block: Block, symbols: ta.Mapping[int, str] | None = None) -> list[str]:
    term = check.not_none(block.term, lambda: f'block @{block.label} has no terminator')
    lines = [f'@{block.label}']
    lines.extend('\t' + render_inst(i, symbols) for i in block.insts)
    lines.append('\t' + render_term(term))
    return lines


def render_function(fn: Function) -> str:
    # fn.meta['symbols'] ({address: name}), set when comments are on, annotates the addresses the code calls (docs/47)
    symbols = fn.meta.get('symbols')
    params = ', '.join(f'{p.ty.value} %{p.temp.name}' for p in fn.params)
    sig = f'{fn.ret.value} ' if fn.ret is not None else ''
    lines = [f'function {sig}${fn.name}({params}) {{']
    for block in fn.blocks:
        lines.extend(render_block(block, symbols))
    lines.append('}')
    return '\n'.join(lines) + '\n'
