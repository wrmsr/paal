"""The graph as text: for tests to hold against, and for reading."""
import typing as ta

from .graphs import Block
from .graphs import Branch
from .graphs import Dispatch
from .graphs import ForIter
from .graphs import Graph
from .graphs import Jump
from .graphs import Leave
from .graphs import Raise
from .graphs import Return
from .graphs import Send
from .graphs import Term
from .graphs import Yield
from .ops import class_name
from .states import FrameState
from .values import Value


##


def _value(v: Value) -> str:
    return v.name


def _state(state: FrameState | None) -> str:
    if state is None:
        return ''
    stack = ' '.join(
        ('' if e.owned else '&') + _value(e.value) + (f'/{e.local}' if e.local is not None else '')
        for e in state.stack)
    pending = ''.join(f' {i}={_value(v)}' for i, v in state.pending)
    live = ''.join(f' {i}={_value(v)}' for i, v in state.live)
    drops = ' '.join(_value(v) for v in state.drops)
    callee = ''
    if (c := state.callee) is not None:
        parts = []
        for frame in c.chain():
            inner = ' '.join(('' if e.owned else '&') + _value(e.value) for e in frame.stack)
            parts.append(f' in {frame.func.__name__}@{frame.instr.offset}[{inner}]')

        callee = ''.join(parts)

    return (
        f'  @{state.instr.offset}[{stack}]' +
        (f' pending{pending}' if pending else '') +
        (f' live{live}' if live else '') +
        (f' drops {drops}' if drops else '') +
        callee
    )


def _term(term: Term | None) -> str:
    if term is None:
        return '<no terminator>'

    if isinstance(term, Jump):
        return f'jump {term.target.name}'

    if isinstance(term, Branch):
        return f'branch {_value(term.cond)} {term.then.name} {term.orelse.name}'

    if isinstance(term, Return):
        return f'return {"" if term.owned else "&"}{_value(term.value)}'

    if isinstance(term, Leave):
        return f'leave{_state(term.state)}'

    if isinstance(term, ForIter):
        kind = f' {term.kind}' if term.kind is not None else ''
        viter = f' viter {_value(term.viter)}' if term.viter is not None else ''
        return f'for_iter{kind}{viter} exhausted {term.exhausted.name} body {term.body.name}{_state(term.state)}'

    if isinstance(term, Yield):
        return f'yield{_state(term.state)}'

    if isinstance(term, Raise):
        return f'raise{_state(term.state)}'

    if isinstance(term, Send):
        return f'send finished {term.finished.name} yielded {term.yielded.name}{_state(term.state)}'

    if isinstance(term, Dispatch):
        resumes = ' '.join(f'@{r.offset}:{r.block.name}' for r in term.resumes)
        handlers = ' '.join(f'@{r.offset}:{r.block.name}' for r in term.handlers)
        return f'dispatch start {term.start.name} {resumes}' + (f' handlers {handlers}' if handlers else '')

    raise TypeError(term)


def format_block(block: Block) -> ta.Iterator[str]:
    preds = ' '.join(p.name for p in block.preds)
    yield f'{block.name}:' + (f'  <- {preds}' if preds else '') + (f'  ; {block.note}' if block.note else '')

    for phi in block.phis:
        yield f'    {phi.name}:{phi.rep.value if phi.rep else "-"} = phi {" ".join(_value(v) for v in phi.incoming)}'

    for op in block.ops:
        head = f'{op.name}:{op.rep.value} = ' if op.rep is not None else ''
        attrs = op.attrs()
        args = ' '.join(_value(a) for a in op.args)
        text = ' '.join(s for s in (op.mnemonic, attrs, args) if s)
        ty = f'  <{class_name(op.type)}>' if op.type is not None else ''
        yield f'    {head}{text}{ty}{_state(op.state)}'

    yield f'    {_term(block.term)}'


def format_graph(graph: Graph) -> str:
    lines: list[str] = []
    for block in graph.reachable():
        lines.extend(format_block(block))
    return '\n'.join(lines) + '\n'
