"""
QBE IL as a stream of records: the one-way hand-off from the parser (parse.py) to the Builder (build.py), and the way in
for a producer that builds IL without writing it as text (paal's MIR - paal/mir/render.py).

The parser reads IL text into these records and touches nothing else - a name is still a name, a constant still a
literal. The Builder resolves them against a Context into the Fn/Typ/Dat structures the passes work on, and runs the
parse callbacks. A producer can feed a Builder records of its own and skip the text entirely.

Records are de-stringed: ops are ``O`` values, as the parser maps the mnemonics (``loadw`` is ``loadsw``, ``loadl`` /
``loads`` / ``loadd`` are ``load``, ``alloc1`` / ``alloc2`` are ``alloc4``), classes are ``Cls`` / ``Agg``, numbers are
numbers. String literals (data strings, section names, ``dbgfile``, quoted ``$"..."`` symbols) stay as written, quotes
and escapes included: that is what the emitter writes out.

Order is part of the contract. Records come in IL order, a comment after the statement it trails; the Builder numbers
temporaries, blocks and constants by first appearance, and the passes' tie-breaks see those numbers.

Every record renders itself back to IL with ``render()`` (``render(records)`` for a stream). For any stream the Builder
accepts, the parser reads that text back to equal records - so re-feeding a rendered stream reproduces the compile. The
text is not the producer's original: spacing, the parser's spellings and comment placement (always a line of its own)
differ, only the records are the same. ``loc``, the source line, is not part of a record's equality. ``__str__`` and
``__repr__`` are the dataclass defaults, not IL.
"""
import enum
import re
import typing as ta

from ...utils import dataclasses as dc
from ...utils.enum import Enum
from ..ir.ops import NOP
from ..ir.ops import O
from ..ir.ops import is_pub_op
from ..ir.ops import optab
from ..ir.types import KD
from ..ir.types import KL
from ..ir.types import KS
from ..ir.types import KW


type ClsSpec = Cls | Agg
type CallArg = Arg | EnvArg | VarArgs
type FuncParam = Param | EnvParam
type DataValue = Int | Single | Double | SymRef | Str


##
# What the lexer reads back.


_IDENT_PAT = re.compile(r'[A-Za-z._][A-Za-z0-9$._]*')
_QUOTED_PAT = re.compile(r'"(?:[^"\\]|\\.)*"', re.DOTALL)


def is_ident(name: str) -> bool:
    """A name the lexer reads after a sigil (``%``, ``@``, ``:``, ``$``)."""

    return _IDENT_PAT.fullmatch(name) is not None


def is_quoted(s: str) -> bool:
    """A string literal as the lexer reads it, quotes and escapes included."""

    return _QUOTED_PAT.fullmatch(s) is not None


def is_global_name(name: str) -> bool:
    return is_ident(name) or is_quoted(name)


def is_comment_text(text: str) -> bool:
    # the lexer takes a comment to the end of its line and strips it
    return '\n' not in text and text == text.strip()


class RenderError(ValueError):
    """A record holding something IL text cannot spell (the Builder refuses the same things)."""


def _ident(sigil: str, name: str) -> str:
    if not is_ident(name):
        raise RenderError(f'not a name IL can spell: {sigil}{name!r}')
    return sigil + name


def _global(name: str) -> str:
    if not is_global_name(name):
        raise RenderError(f'not a symbol name IL can spell: ${name!r}')
    return '$' + name


def _quoted(s: str) -> str:
    if not is_quoted(s):
        raise RenderError(f'not a string literal IL can spell: {s!r}')
    return s


def op_name(op: int) -> str:
    """The mnemonic the parser reads as ``op`` - public ops only (the rest have no IL spelling)."""

    if not is_pub_op(op):
        raise RenderError(f'op {op} has no IL spelling')
    return optab[op].name


def _build_mnemonics() -> ta.Mapping[str, O]:
    ops = {optab[i].name: O(i) for i in range(1, NOP) if is_pub_op(i) and optab[i].name}
    # the parser's own spellings (parse.c's loads and allocs), read as these ops
    ops.update(
        loadw=O.loadsw,
        loadl=O.load,
        loads=O.load,
        loadd=O.load,
        alloc1=O.alloc4,
        alloc2=O.alloc4,
    )
    return frozendict(ops)


# Every instruction mnemonic the parser reads (all but phi, call and blit, which are records of their own), to the op it
# reads it as: for a producer that thinks in mnemonics.
MNEMONICS: ta.Mapping[str, O] = _build_mnemonics()


##
# Classes and sizes.


class Cls(enum.IntEnum):
    """A base or sub-word class: qbe's Kw/Kl/Ks/Kd, then parse.c's sub-word classes (the values are theirs)."""

    W = KW
    L = KL
    S = KS
    D = KD
    SB = 4
    UB = 5
    SH = 6
    UH = 7

    def render(self) -> str:
        return self.name.lower()


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Agg:
    """An aggregate class, ``:name``: a type from a TypeDef."""

    name: str

    def render(self) -> str:
        return _ident(':', self.name)


class Size(Enum):
    """A data item's or a type field's size letter (``z``, zero fill, is data only)."""

    B = 'b'
    H = 'h'
    W = 'w'
    L = 'l'
    S = 's'
    D = 'd'
    Z = 'z'

    def render(self) -> str:
        return self.value


##
# Operands.


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_options(no_gc=True)
class Operand:
    def render(self) -> str:
        raise NotImplementedError


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Temp(Operand):
    name: str

    def render(self) -> str:
        return _ident('%', self.name)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Int(Operand):
    """An integer constant as a signed 64-bit value: the lexer reads ``18446744073709551615`` as -1."""

    value: int

    def render(self) -> str:
        return str(self.value)


# Floats render with repr, which round-trips every double through the lexer's float syntax - except a NaN's payload and
# sign, which IL text cannot spell at all.


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Single(Operand):
    """``s_<float>``: the value as read, before rounding to single precision (the Builder rounds)."""

    value: float

    def render(self) -> str:
        return f's_{self.value!r}'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Double(Operand):
    value: float

    def render(self) -> str:
        return f'd_{self.value!r}'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Global(Operand):
    """A symbol's address, ``[extern] [thread] $name``."""

    name: str
    extern: bool = False
    thread: bool = False

    def render(self) -> str:
        return ('extern ' if self.extern else '') + ('thread ' if self.thread else '') + _global(self.name)


##
# Parts of statements.


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Def:
    """An instruction's result, ``%name =cls``."""

    name: str
    cls: ClsSpec

    def render(self) -> str:
        return f'{_ident("%", self.name)} ={self.cls.render()}'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Arg:
    cls: ClsSpec
    value: Operand

    def render(self) -> str:
        return f'{self.cls.render()} {self.value.render()}'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class EnvArg:
    value: Operand

    def render(self) -> str:
        return f'env {self.value.render()}'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class VarArgs:
    """``...`` in a call's arguments: where the variadic ones start."""

    def render(self) -> str:
        return '...'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Param:
    cls: ClsSpec
    name: str

    def render(self) -> str:
        return f'{self.cls.render()} {_ident("%", self.name)}'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class EnvParam:
    name: str

    def render(self) -> str:
        return f'env {_ident("%", self.name)}'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Linkage:
    export: bool = False
    thread: bool = False
    common: bool = False
    section: str | None = None  # string literals as written
    section_flags: str | None = None

    def render(self) -> str:
        """The linkage words before ``function`` / ``data``, each followed by a space ('' for none)."""

        out = []
        if self.export:
            out.append('export ')
        if self.thread:
            out.append('thread ')
        if self.common:
            out.append('common ')

        if self.section is not None:
            out.append(f'section {_quoted(self.section)} ')
            if self.section_flags is not None:
                out.append(f'{_quoted(self.section_flags)} ')

        elif self.section_flags is not None:
            raise RenderError('section flags without a section')

        return ''.join(out)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class TypeField:
    size: Size | Agg
    count: int = 1

    def render(self) -> str:
        s = self.size.render()
        return s if self.count == 1 else f'{s} {self.count}'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class SymRef:
    """A symbol's address (plus an offset) as a data item."""

    name: str
    offset: int = 0

    def render(self) -> str:
        s = _global(self.name)
        return f'{s} + {self.offset}' if self.offset else s


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Str:
    """A string data item: the literal as written, quotes and escapes included."""

    text: str

    def render(self) -> str:
        return _quoted(self.text)


##
# Records: the statements of the stream.


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Record:
    loc: int = dc.field(default=0, kw_only=True, compare=False, repr=False)  # source line (0: no source)

    def render(self) -> str:
        raise NotImplementedError


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Comment(Record):
    """A ``#`` comment's text, stripped. Kept on the block it appears in (``options['comments']``), never in the IR."""

    text: str

    def render(self) -> str:
        if not is_comment_text(self.text):
            raise RenderError(f'not a comment IL can spell: {self.text!r}')
        return f'# {self.text}' if self.text else '#'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class DbgFile(Record):
    name: str  # a string literal

    def render(self) -> str:
        return f'dbgfile {_quoted(self.name)}'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class TypeDef(Record):
    """
    ``type :name = [align N] {...}``: one variant of fields, one or more for a union (``union``), or none for an opaque
    ("dark") type of ``dark_size`` bytes. ``align`` is the number as written.
    """

    name: str
    variants: tuple[tuple[TypeField, ...], ...] = ()
    align: int | None = None
    union: bool = False
    dark_size: int | None = None

    def render(self) -> str:
        head = f'type {_ident(":", self.name)} = ' + (f'align {self.align} ' if self.align is not None else '')
        if self.dark_size is not None:
            if self.variants or self.union:
                raise RenderError('a dark type has no fields')
            return f'{head}{{ {self.dark_size} }}'

        def body(fields: tuple[TypeField, ...]) -> str:
            return '{ ' + ', '.join(f.render() for f in fields) + ' }' if fields else '{ }'

        if self.union:
            if not self.variants:
                raise RenderError('a union needs a variant')
            return head + '{ ' + ' '.join(body(v) for v in self.variants) + ' }'

        if len(self.variants) != 1:
            raise RenderError('a type that is not a union has one variant')
        return head + body(self.variants[0])


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class DataBegin(Record):
    name: str
    align: int | None = None
    linkage: Linkage = Linkage()

    def render(self) -> str:
        align = f'align {self.align} ' if self.align is not None else ''
        return f'{self.linkage.render()}data {_global(self.name)} = {align}{{'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class DataItem(Record):
    size: Size
    value: DataValue

    def render(self) -> str:
        return f'{self.size.render()} {self.value.render()},'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class DataEnd(Record):
    def render(self) -> str:
        return '}'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class FuncBegin(Record):
    name: str
    ret: ClsSpec | None = None  # None: returns nothing
    params: tuple[FuncParam, ...] = ()
    vararg: bool = False
    linkage: Linkage = Linkage()

    def render(self) -> str:
        ret = f'{self.ret.render()} ' if self.ret is not None else ''
        params = [p.render() for p in self.params] + (['...'] if self.vararg else [])
        return f'{self.linkage.render()}function {ret}{_global(self.name)}({", ".join(params)}) {{'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class FuncEnd(Record):
    def render(self) -> str:
        return '}'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Label(Record):
    name: str

    def render(self) -> str:
        return _ident('@', self.name)


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Phi(Record):
    dst: Def = dc.field() | dc.field_options(inline=True)
    incoming: tuple[tuple[str, Operand], ...]  # (predecessor label, value)

    def render(self) -> str:
        args = ', '.join(f'{_ident("@", lbl)} {v.render()}' for lbl, v in self.incoming)
        return f'{self.dst.render()} phi {args}' if args else f'{self.dst.render()} phi'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Ins(Record):
    """
    Any instruction but phi, call and blit. Without ``dst`` it is a store or ``vastart``. Operands past the second are
    read (a temporary they name is created) and otherwise ignored, as in qbe.
    """

    op: int
    args: tuple[Operand, ...] = ()
    dst: Def | None = dc.field(default=None) | dc.field_options(inline=True)

    def render(self) -> str:
        s = op_name(self.op)
        if self.args:
            s += ' ' + ', '.join(a.render() for a in self.args)
        return f'{self.dst.render()} {s}' if self.dst is not None else s


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Call(Record):
    fn: Operand
    args: tuple[CallArg, ...] = ()
    dst: Def | None = dc.field(default=None) | dc.field_options(inline=True)
    cc: int = 0

    def render(self) -> str:
        cc_s = 'preserve_gpr ' if self.cc == 1 else ('preserve_all ' if self.cc == 2 else '')
        s = f'call {cc_s}{self.fn.render()}({", ".join(a.render() for a in self.args)})'
        return f'{self.dst.render()} {s}' if self.dst is not None else s


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Blit(Record):
    """Copy ``size`` bytes (a constant) from address ``src`` to address ``dst``."""

    src: Operand
    dst: Operand
    size: Operand

    def render(self) -> str:
        return f'blit {self.src.render()}, {self.dst.render()}, {self.size.render()}'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class DbgLoc(Record):
    line: int
    col: int = 0

    def render(self) -> str:
        return f'dbgloc {self.line}, {self.col}'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Jmp(Record):
    target: str

    def render(self) -> str:
        return f'jmp {_ident("@", self.target)}'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Jnz(Record):
    cond: Operand
    if_true: str
    if_false: str

    def render(self) -> str:
        return f'jnz {self.cond.render()}, {_ident("@", self.if_true)}, {_ident("@", self.if_false)}'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class JmpTab(Record):
    """Dense jump-table branch: ``jmptab %idx, @lbl0, @lbl1, ...`` (0 <= %idx < len(targets))."""

    index: Operand
    targets: tuple[str, ...]

    def render(self) -> str:
        if not self.targets:
            raise RenderError('jmptab requires at least one target')
        tgts = ', '.join(_ident('@', t) for t in self.targets)
        return f'jmptab {self.index.render()}, {tgts}'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Ret(Record):
    value: Operand | None = None

    def render(self) -> str:
        return 'ret' if self.value is None else f'ret {self.value.render()}'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class ColdTarget:
    """
    A constant handler or context specifier for `ColdMap`: either a direct `Int` / `SymRef` (`indirect=False`) or an
    indirect 64-bit load from a `SymRef` (`indirect=True`, rendered ``loadl $sym [+ off]``).
    """

    ref: Int | SymRef
    indirect: bool = False

    def render(self) -> str:
        if self.indirect:
            if not isinstance(self.ref, SymRef):
                raise RenderError('indirect ColdTarget requires SymRef')
            return f'loadl {self.ref.render()}'
        return self.ref.render()


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class ColdMap(Record):
    """
    Generic cold stackmap site:
    - ``is_ret=True`` (terminator): ``coldexit <site_id>, <handler>, <ctx> (<val0>, ...)``
    - ``is_ret=False`` (resuming call): ``[%dst =l ]coldmap <site_id>, <handler>, <ctx> (<val0>, ...)``
    """

    site_id: int
    handler: ColdTarget
    ctx: ColdTarget
    vals: tuple[Operand, ...] = ()
    is_ret: bool = True
    dst: Def | None = dc.field(default=None) | dc.field_options(inline=True)
    sparse_regs: bool = False

    def render(self) -> str:
        vs = ', '.join(v.render() for v in self.vals)
        sp = 'sparse ' if self.sparse_regs else ''
        if self.is_ret:
            if self.dst is not None:
                raise RenderError('coldexit cannot have a destination')
            return f'coldexit {sp}{self.site_id}, {self.handler.render()}, {self.ctx.render()} ({vs})'
        s = f'coldmap {sp}{self.site_id}, {self.handler.render()}, {self.ctx.render()} ({vs})'
        return f'{self.dst.render()} {s}' if self.dst is not None else s


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class Hlt(Record):
    def render(self) -> str:
        return 'hlt'


##


_OPENS = (FuncBegin, DataBegin)
_CLOSES = (FuncEnd, DataEnd)


def render(records: ta.Iterable[Record]) -> str:
    """A stream as IL text, one statement per line: what the parser reads back to the same records."""

    lines: list[str] = []
    inside = False
    for r in records:
        if isinstance(r, _CLOSES):
            inside = False
        s = r.render()
        lines.append('\t' + s if inside and not isinstance(r, Label) else s)
        if isinstance(r, _OPENS):
            inside = True

    return ''.join(s + '\n' for s in lines)
