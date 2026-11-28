"""
Render a MIR Function for qbe: as qbe IL records (``render_records``), which ``qbe.build.Builder`` takes directly with
no text in the middle, and as QBE IL text (``render_function``), which renders those exact records via ``qbe.il.render``
— the form a worker process is sent, and the one to read. Because ``render_function`` formats ``render_records``, there
is one renderer and the text always parses back to the exact same records.
"""
import typing as ta

from ..qbe import il
from ..qbe.bits import wrap64
from ..qbe.ops import O
from ..utils import check
from .nodes import Alloc
from .nodes import Bin
from .nodes import Block
from .nodes import Call
from .nodes import CasB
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
from .nodes import Ty
from .nodes import Value


##


def comment_text(text: str) -> str:
    # one line, and nothing either text format reads as more than a comment (asm strips /* ... */ blocks first)
    return ' '.join(text.replace('/*', '/ *').replace('*/', '* /').splitlines())


def block_name(label: str, cold: ta.Container[str] = ()) -> str:
    # a cold block's label carries the `.cold` suffix in the IL (docs/54): the layout hint qbe honours - such blocks
    # are laid out after every other block of the function - and the text wall carries it as plain label spelling
    return f'{label}.cold' if label in cold else label


def layout(fn: Function) -> list[Block]:
    """
    The blocks in emission order (docs/54): the hot ones as built, then the cold ones - a guard's miss, a generic
    fallback, a deopt, an error pad - so the path a hit takes is contiguous code. Every block ends in its own
    terminator, so the order is layout only; the entry block is never cold.
    """

    return [b for b in fn.blocks if not b.cold] + [b for b in fn.blocks if b.cold]


##


_CLS: ta.Mapping[Ty, il.Cls] = {
    Ty.W: il.Cls.W,
    Ty.L: il.Cls.L,
    Ty.D: il.Cls.D,
}

_LOAD_OPS: ta.Mapping[Ty, O] = {ty: il.MNEMONICS[f'load{ty.value}'] for ty in Ty}
_STORE_OPS: ta.Mapping[Ty, O] = {ty: il.MNEMONICS[f'store{ty.value}'] for ty in Ty}


class _Records:
    def __init__(self, fn: Function) -> None:
        super().__init__()

        self._symbols: ta.Mapping[int, str] | None = fn.meta.get('symbols')
        self._cold = {b.label for b in fn.blocks if b.cold}
        self._out: list[il.Record] = []

        # one operand record per temp / constant (records compare by value: this only saves allocations)
        self._temps: dict[str, il.Temp] = {}
        self._ints: dict[int, il.Int] = {}

    def _int(self, v: int) -> il.Int:
        if (c := self._ints.get(v)) is None:
            c = self._ints[v] = il.Int(wrap64(v))  # (as the lexer reads a constant: modulo 2**64, signed)
        return c

    def _value(self, v: Value) -> il.Operand:
        if isinstance(v, Temp):
            if (t := self._temps.get(v.name)) is None:
                t = self._temps[v.name] = il.Temp(v.name)
            return t

        if isinstance(v, Const):
            return self._int(v.value)

        raise TypeError(v)

    def _block_name(self, label: str) -> str:
        return block_name(label, self._cold)

    def _note(self, value: Value) -> None:
        # a known address (a helper, a CPython function) annotated with its name when comments are on (docs/47)
        if self._symbols and isinstance(value, Const) and (name := self._symbols.get(value.value)) is not None:
            self._out.append(il.Comment(name.strip()))

    def _inst(self, inst: Inst) -> None:
        out = self._out

        if isinstance(inst, Comment):
            out.append(il.Comment(comment_text(inst.text).strip()))

        elif isinstance(inst, Macro):
            raise TypeError(f'unexpanded macro {type(inst).__name__} reached the renderer (run the expansion pass)')

        elif isinstance(inst, Copy):
            out.append(il.Ins(O.copy, (self._value(inst.src),), il.Def(inst.dst.name, _CLS[inst.ty])))
            self._note(inst.src)

        elif isinstance(inst, Phi):
            out.append(il.Phi(
                il.Def(inst.dst.name, _CLS[inst.ty]),
                tuple((self._block_name(lbl), self._value(v)) for lbl, v in inst.incoming),
            ))

        elif isinstance(inst, (Bin, Cmp)):
            out.append(il.Ins(
                il.MNEMONICS[inst.op],
                (self._value(inst.lhs), self._value(inst.rhs)),
                il.Def(inst.dst.name, _CLS[inst.ty]),
            ))

        elif isinstance(inst, Load):
            op = il.MNEMONICS[inst.op] if inst.op is not None else _LOAD_OPS[inst.ty]
            out.append(il.Ins(op, (self._value(inst.addr),), il.Def(inst.dst.name, _CLS[inst.ty])))

        elif isinstance(inst, Store):
            op = il.MNEMONICS[inst.op] if inst.op is not None else _STORE_OPS[inst.ty]
            out.append(il.Ins(op, (self._value(inst.val), self._value(inst.addr))))

        elif isinstance(inst, CasB):
            out.append(il.Ins(
                O.casb, (self._value(inst.addr), self._value(inst.packed)), il.Def(inst.dst.name, il.Cls.W),
            ))

        elif isinstance(inst, Alloc):
            out.append(il.Ins(O.alloc8, (self._int(inst.size),), il.Def(inst.dst.name, il.Cls.L)))

        elif isinstance(inst, Conv):
            out.append(il.Ins(il.MNEMONICS[inst.op], (self._value(inst.src),), il.Def(inst.dst.name, _CLS[inst.ty])))

        elif isinstance(inst, Call):
            args = tuple(il.Arg(_CLS[a.ty], self._value(a.val)) for a in inst.args)
            dst = il.Def(inst.dst.name, _CLS[check.not_none(inst.ty)]) if inst.dst is not None else None
            out.append(il.Call(self._value(inst.fn), args, dst))
            self._note(inst.fn)

        else:
            raise TypeError(inst)

    def _term(self, term: Term) -> None:
        if isinstance(term, Jmp):
            self._out.append(il.Jmp(self._block_name(term.target)))

        elif isinstance(term, Jnz):
            self._out.append(il.Jnz(
                self._value(term.cond),
                self._block_name(term.if_true),
                self._block_name(term.if_false),
            ))

        elif isinstance(term, Ret):
            self._out.append(il.Ret(None if term.value is None else self._value(term.value)))

        else:
            raise TypeError(term)

    def _block(self, block: Block) -> None:
        term = check.not_none(block.term, lambda: f'block @{block.label} has no terminator')
        self._out.append(il.Label(self._block_name(block.label)))
        for i in block.insts:
            self._inst(i)
        self._term(term)

    def function(self, fn: Function) -> list[il.Record]:
        params = tuple(il.Param(_CLS[p.ty], p.temp.name) for p in fn.params)
        self._out.append(il.FuncBegin(fn.name, _CLS[fn.ret] if fn.ret is not None else None, params))
        for block in layout(fn):
            self._block(block)
        self._out.append(il.FuncEnd())
        return self._out


def render_records(fn: Function) -> list[il.Record]:
    """A MIR Function as qbe IL records, for ``qbe.build.Builder`` without text in the middle."""

    return _Records(fn).function(fn)


def render_function(fn: Function) -> str:
    """A MIR Function as QBE IL text: ``render_records(fn)`` formatted by ``qbe.il.render``."""

    return il.render(render_records(fn))
