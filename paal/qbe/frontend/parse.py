"""
The IL lexer and grammar - the textual front end of qbe's ``parse.c``.

``Parser`` reads IL text into ``il.Record`` events and hands each to a ``Builder`` (``build.py``) or any record sink,
and that is all: no Context, no IR. Normal JIT compilation feeds records straight to ``Builder`` and never imports this
module; ``Driver.parse`` imports it lazily only when compiling IL text (the CLI, corpus tests, or ``il_text``/
``via_text`` diagnostics).

The lexer is a character-level scanner over the whole input held in memory (C reads a FILE*); keyword recognition
uses a plain dict where C uses an offline-computed perfect hash (identical observable behavior). Tokens share their
numeric space with the public ops, exactly like C: op keywords lex to their ``O`` value, and the parser-only tokens
start at ``NPUBOP``.
"""
import re
import typing as ta

from ..ir.bits import MASK64
from ..ir.check import check
from ..ir.check import nn
from ..ir.ops import NOP
from ..ir.ops import O
from ..ir.ops import is_pub_op
from ..ir.ops import is_store
from ..ir.ops import optab
from ..ir.options import DEFAULT_OPTIONS
from ..ir.options import CompileOptions
from ..ir.strings import StringTable
from ..ir.types import Dat
from ..ir.types import Fn
from ..ir.types import Target
from ..ir.types import Typ
from ..lite.bits import wrap64
from ..lite.check import QbeParseError
from . import il
from .build import Builder


##
# Tokens (qbe enum Token); values < NOP with is_pub_op() are op keywords.


TXXX = 0

TLOADW = NOP + 0
TLOADL = NOP + 1
TLOADS = NOP + 2
TLOADD = NOP + 3
TALLOC1 = NOP + 4
TALLOC2 = NOP + 5
TBLIT = NOP + 6
TCALL = NOP + 7
TENV = NOP + 8
TPHI = NOP + 9
TJMP = NOP + 10
TJNZ = NOP + 11
TRET = NOP + 12
THLT = NOP + 13
TEXPORT = NOP + 14
TTHREAD = NOP + 15
TEXTERN = NOP + 16
TCOMMON = NOP + 17
TFUNC = NOP + 18
TTYPE = NOP + 19
TDATA = NOP + 20
TSECTION = NOP + 21
TALIGN = NOP + 22
TDBGFILE = NOP + 23
TL = NOP + 24
TW = NOP + 25
TSH = NOP + 26
TUH = NOP + 27
TH = NOP + 28
TSB = NOP + 29
TUB = NOP + 30
TB = NOP + 31
TD = NOP + 32
TS = NOP + 33
TZ = NOP + 34

TINT = NOP + 35
TFLTS = NOP + 36
TFLTD = NOP + 37
TTMP = NOP + 38
TLBL = NOP + 39
TGLO = NOP + 40
TTYP = NOP + 41
TSTR = NOP + 42

TPLUS = NOP + 43
TEQ = NOP + 44
TCOMMA = NOP + 45
TLPAREN = NOP + 46
TRPAREN = NOP + 47
TLBRACE = NOP + 48
TRBRACE = NOP + 49
TNL = NOP + 50
TDOTS = NOP + 51
TEOF = NOP + 52
TCOLDMAP = NOP + 53
TCOLDEXIT = NOP + 54
TSPARSE = NOP + 55
TPRESERVE_GPR = NOP + 56
TPRESERVE_ALL = NOP + 57
TJMPTAB = NOP + 58


def _build_kwmap() -> ta.Mapping[str, int]:
    kw = {
        'loadw': TLOADW,
        'loadl': TLOADL,
        'loads': TLOADS,
        'loadd': TLOADD,
        'alloc1': TALLOC1,
        'alloc2': TALLOC2,
        'blit': TBLIT,
        'call': TCALL,
        'env': TENV,
        'phi': TPHI,
        'jmp': TJMP,
        'jnz': TJNZ,
        'jmptab': TJMPTAB,
        'ret': TRET,
        'hlt': THLT,
        'coldmap': TCOLDMAP,
        'coldexit': TCOLDEXIT,
        'sparse': TSPARSE,
        'preserve_gpr': TPRESERVE_GPR,
        'preserve_all': TPRESERVE_ALL,
        'export': TEXPORT,
        'thread': TTHREAD,
        'extern': TEXTERN,
        'common': TCOMMON,
        'function': TFUNC,
        'type': TTYPE,
        'data': TDATA,
        'section': TSECTION,
        'align': TALIGN,
        'dbgfile': TDBGFILE,
        'sb': TSB,
        'ub': TUB,
        'sh': TSH,
        'uh': TUH,
        'b': TB,
        'h': TH,
        'w': TW,
        'l': TL,
        's': TS,
        'd': TD,
        'z': TZ,
        '...': TDOTS,
    }

    for i in range(1, NOP):
        if not is_pub_op(i):
            continue
        name = optab[i].name
        if name:
            check(name not in kw, f'keyword clash: {name}')
            kw[name] = O(i)  # (the enum member: an op token is the op itself, and records carry it)

    return frozendict(kw)


_KWMAP: ta.Mapping[str, int] = _build_kwmap()

_SIMPLE_TOKS: ta.Mapping[str, int] = frozendict({
    ',': TCOMMA,
    '(': TLPAREN,
    ')': TRPAREN,
    '{': TLBRACE,
    '}': TRBRACE,
    '=': TEQ,
    '+': TPLUS,
})

_FLT_PAT = re.compile(
    r'[+-]?(?:'
    r'inf(?:inity)?'
    r'|nan(?:\([0-9a-z_]*\))?'
    r'|0[xX][0-9a-fA-F]+(?:\.[0-9a-fA-F]*)?(?:[pP][+-]?[0-9]+)?'
    r'|[0-9]+(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)?'
    r'|\.[0-9]+(?:[eE][+-]?[0-9]+)?'
    r')',
    re.IGNORECASE,
)

_TTOA: ta.Mapping[int, str] = frozendict({
    TLBL: 'label',
    TCOMMA: ',',
    TEQ: '=',
    TNL: 'newline',
    TLPAREN: '(',
    TRPAREN: ')',
    TLBRACE: '{',
    TRBRACE: '}',
})

_ALPHA_REST = re.compile(r'[A-Za-z$._0-9]*')  # what the C lexer's loop accepts after a token's first character
_INT_PAT = re.compile(r'-?[0-9]+')
_WS_PAT = re.compile(r'[ \t]*')

_CLS_TOKS: ta.Mapping[int, il.Cls] = frozendict({
    TSB: il.Cls.SB,
    TUB: il.Cls.UB,
    TSH: il.Cls.SH,
    TUH: il.Cls.UH,
    TW: il.Cls.W,
    TL: il.Cls.L,
    TS: il.Cls.S,
    TD: il.Cls.D,
})

_FIELD_TOKS: ta.Mapping[int, il.Size] = frozendict({
    TD: il.Size.D,
    TL: il.Size.L,
    TS: il.Size.S,
    TW: il.Size.W,
    TH: il.Size.H,
    TB: il.Size.B,
})

_DATA_TOKS: ta.Mapping[int, il.Size] = frozendict({
    TL: il.Size.L,
    TW: il.Size.W,
    TH: il.Size.H,
    TB: il.Size.B,
    TS: il.Size.S,
    TD: il.Size.D,
    TZ: il.Size.Z,
})

_VARARGS = il.VarArgs()
_NO_LINKAGE = il.Linkage()


##
# Parser


def _isdigit(c: str) -> bool:
    return '0' <= c <= '9'


def _isalpha(c: str) -> bool:
    return ('a' <= c <= 'z') or ('A' <= c <= 'Z')


class Parser:
    """
    parse.c's lexer and grammar: IL text in, ``il.Record`` events out to ``sink`` (a ``Builder`` or any record
    callable), each as soon as its statement is read.

    A comment rides on the newline token that ends its line and goes to the sink when that token is consumed; a
    statement's record goes before its own newline is consumed. So records arrive in source order, a trailing comment
    after the statement it trails - the order a producer writing records directly would use.
    """

    def __init__(self, sink: Builder | ta.Callable[[il.Record], None]) -> None:
        super().__init__()

        self._sink: ta.Callable[[il.Record], None] = sink.feed if isinstance(sink, Builder) else sink
        self._path = '-'

        # Lexer state.
        self._inf: str = ''
        self._pos: int = 0
        self._thead: int = TXXX
        self._head_comment: il.Comment | None = None  # the comment on the lookahead newline token
        self._lnum: int = 0

        # Token values (qbe's global tokval).
        self._chr: str = ''
        self._fltd: float = 0.0
        self._flts: float = 0.0
        self._num: int = 0
        self._str: str = ''

        # Whether the current function returns a value: whether `ret` reads one.
        self._has_ret = False

        # One Temp per name per function (records compare by value; this only saves allocations).
        self._temps: dict[str, il.Temp] = {}

    #

    def err(self, msg: str) -> ta.NoReturn:
        raise QbeParseError(f'qbe:{self._path}:{self._lnum}: {msg}')

    #

    def _getc(self) -> str:
        if self._pos < len(self._inf):
            c = self._inf[self._pos]
            self._pos += 1
            return c

        return ''

    def _ungetc(self, c: str) -> None:
        if c != '':
            self._pos -= 1

    def _getint(self) -> int:
        m = _INT_PAT.match(self._inf, self._pos)
        if m is None:
            self.err('integer expected')
        digits = m.group(0)
        self._pos = m.end()
        neg = digits[0] == '-'
        n = 0
        for ch in (digits[1:] if neg else digits):  # (the C lexer's digit-at-a-time accumulation, modulo 2**64)
            n = (10 * n + (ord(ch) - 48)) & MASK64
        if neg:
            n = (1 + (n ^ MASK64)) & MASK64
        return wrap64(n)

    def _scan_flt(self) -> float | None:
        """Match the `_<float>` after a leading 's'/'d' (C: fscanf("_%f")), without consuming on failure."""

        if self._pos >= len(self._inf) or self._inf[self._pos] != '_':
            return None
        m = _FLT_PAT.match(self._inf, self._pos + 1)
        if m is None:
            return None
        self._pos = m.end()
        s = m.group(0)
        if s.lstrip('+-')[:2].lower() == '0x':
            return float.fromhex(s)
        return float(s)

    def _lex_quoted(self, t: int) -> int:
        cs = ['"']
        esc = False
        while True:
            c = self._getc()
            if c == '':
                self.err('unterminated string')
            cs.append(c)
            if c == '"' and not esc:
                self._str = ''.join(cs)
                return t

            esc = c == '\\' and not esc

    def _lex_alpha(self, t: int, c: str) -> int:
        if not _isalpha(c) and c != '.' and c != '_':
            self.err(f'invalid character {c!r} ({ord(c) if c else -1})')
        # (c was consumed by _getc: the rest of the token is matched in one step - the same characters, one call)
        m = nn(_ALPHA_REST.match(self._inf, self._pos))  # (a `*` pattern always matches)
        self._str = c + m.group(0)
        self._pos = m.end()
        if t != TXXX:
            return t
        t = _KWMAP.get(self._str, TXXX)
        if t == TXXX:
            self.err(f'unknown keyword {self._str}')
        return t

    def _lex(self) -> int:
        self._pos = nn(_WS_PAT.match(self._inf, self._pos)).end()  # (a `*` pattern always matches)
        c = self._getc()
        self._chr = c
        if c == '':
            return TEOF
        if (t := _SIMPLE_TOKS.get(c)) is not None:
            return t

        if c == 's' and (f := self._scan_flt()) is not None:
            self._flts = f
            return TFLTS

        if c == 'd' and (f := self._scan_flt()) is not None:
            self._fltd = f
            return TFLTD

        t = TXXX
        if c == '%':
            t = TTMP
            c = self._getc()

        elif c == '@':
            t = TLBL
            c = self._getc()

        elif c == '$':
            t = TGLO
            c = self._getc()
            if c == '"':
                return self._lex_quoted(t)

        elif c == ':':
            t = TTYP
            c = self._getc()

        elif c == '#':
            text: list[str] = []
            while True:
                c = self._getc()
                if c == '\n' or c == '':
                    break
                text.append(c)

            self._head_comment = il.Comment(''.join(text).strip(), loc=self._lnum)
            self._lnum += 1
            return TNL

        elif c == '\n':
            self._lnum += 1
            return TNL

        if t == TXXX:
            if _isdigit(c) or c == '-':
                self._ungetc(c)
                self._num = self._getint()
                return TINT

            if c == '"':
                return self._lex_quoted(TSTR)

        return self._lex_alpha(t, c)

    def _peek(self) -> int:
        if self._thead == TXXX:
            self._thead = self._lex()
        return self._thead

    def _next(self) -> int:
        t = self._peek()
        self._thead = TXXX
        if (cm := self._head_comment) is not None:
            self._head_comment = None
            self._sink(cm)

        return t

    def _nextnl(self) -> int:
        while (t := self._next()) == TNL:
            pass
        return t

    def expect(self, t: int) -> None:
        t1 = self._next()
        if t == t1:
            return
        s1 = _TTOA.get(t, '??')
        s2 = _TTOA.get(t1, '??')
        self.err(f'{s1} expected, got {s2} instead')

    #

    def _temp(self, name: str) -> il.Temp:
        if (t := self._temps.get(name)) is None:
            t = self._temps[name] = il.Temp(name)
        return t

    def _ref(self) -> il.Operand | None:
        tok = self._next()
        if tok == TTMP:
            return self._temp(self._str)
        if tok == TINT:
            return il.Int(self._num)
        if tok == TFLTS:
            return il.Single(self._flts)
        if tok == TFLTD:
            return il.Double(self._fltd)
        extern = False
        thread = False
        while True:
            if tok == TEXTERN:
                extern = True

            elif tok == TTHREAD:
                thread = True

            else:
                break

            tok = self._next()

        if tok != TGLO:
            return None
        return il.Global(self._str, extern, thread)

    def _cls(self) -> il.ClsSpec:
        t = self._next()
        if t == TTYP:
            return il.Agg(self._str)
        if (k := _CLS_TOKS.get(t)) is None:
            self.err('invalid class specifier')
        return k

    def _params(self) -> tuple[list[il.FuncParam], bool]:
        params: list[il.FuncParam] = []
        vararg = False
        self.expect(TLPAREN)
        while self._peek() != TRPAREN:
            if vararg:
                self.err("no parameters allowed after '...'")
            t = self._peek()
            if t == TDOTS:
                vararg = True
                self._next()
            else:
                cls: il.ClsSpec | None = None
                if t == TENV:
                    self._next()
                else:
                    cls = self._cls()

                r = self._ref()
                if r is None:
                    self.err('invalid argument')
                if not isinstance(r, il.Temp):
                    self.err('invalid function parameter')
                params.append(il.EnvParam(r.name) if cls is None else il.Param(cls, r.name))

            if self._peek() == TRPAREN:
                break
            self.expect(TCOMMA)

        self.expect(TRPAREN)
        return params, vararg

    def _args(self) -> list[il.CallArg]:
        args: list[il.CallArg] = []
        self.expect(TLPAREN)
        while self._peek() != TRPAREN:
            t = self._peek()
            if t == TDOTS:
                args.append(_VARARGS)
                self._next()
            else:
                cls: il.ClsSpec | None = None
                if t == TENV:
                    self._next()
                else:
                    cls = self._cls()

                r = self._ref()
                if r is None:
                    self.err('invalid argument')
                args.append(il.EnvArg(r) if cls is None else il.Arg(cls, r))

            if self._peek() == TRPAREN:
                break
            self.expect(TCOMMA)

        self.expect(TRPAREN)
        return args

    def _cold_target(self) -> il.ColdTarget:
        t = self._peek()
        indirect = False
        if t == TLOADL:
            self._next()
            indirect = True
            t = self._peek()
        if t == TGLO:
            self._next()
            name = self._str
            off = 0
            if self._peek() == TPLUS:
                self._next()
                self.expect(TINT)
                off = self._num
            return il.ColdTarget(il.SymRef(name, off), indirect=indirect)
        if not indirect and t == TINT:
            self._next()
            return il.ColdTarget(il.Int(self._num), indirect=False)
        return self.err('invalid coldmap target specifier')

    def _cold_map(self, *, is_ret: bool, dst: il.Def | None, loc: int) -> il.ColdMap:
        sparse_regs = False
        if self._peek() == TSPARSE:
            self._next()
            sparse_regs = True
        self.expect(TINT)
        site_id = self._num
        self.expect(TCOMMA)
        handler = self._cold_target()
        self.expect(TCOMMA)
        ctx = self._cold_target()
        self.expect(TLPAREN)
        vals: list[il.Operand] = []
        if self._peek() != TRPAREN:
            while True:
                if (r := self._ref()) is None:
                    self.err('invalid coldmap value operand')
                vals.append(r)
                if self._peek() == TRPAREN:
                    break
                self.expect(TCOMMA)
        self.expect(TRPAREN)
        return il.ColdMap(
            site_id, handler, ctx, tuple(vals), is_ret=is_ret, dst=dst, sparse_regs=sparse_regs, loc=loc,
        )

    def _line(self) -> bool:
        """One statement of a function body to the sink (parse.c's parseline); True at the closing brace."""

        sink = self._sink
        t = self._nextnl()
        loc = self._lnum

        dst: il.Def | None = None
        if t == TTMP:
            name = self._str
            self.expect(TEQ)
            dst = il.Def(name, self._cls())
            op = self._next()

        elif t == TRBRACE:
            sink(il.FuncEnd(loc=loc))
            return True

        elif t == TLBL:
            sink(il.Label(self._str, loc=loc))
            self.expect(TNL)
            return False

        elif t == TRET:
            value = None
            if self._peek() != TNL and self._has_ret:
                if (value := self._ref()) is None:
                    self.err('invalid return value')

            sink(il.Ret(value, loc=loc))
            self.expect(TNL)
            return False

        elif t == TJMP:
            self.expect(TLBL)
            sink(il.Jmp(self._str, loc=loc))
            self.expect(TNL)
            return False

        elif t == TJNZ:
            if (cond := self._ref()) is None:
                self.err('invalid argument for jnz jump')
            self.expect(TCOMMA)
            self.expect(TLBL)
            s1 = self._str
            self.expect(TCOMMA)
            self.expect(TLBL)
            sink(il.Jnz(cond, s1, self._str, loc=loc))
            self.expect(TNL)
            return False

        elif t == TJMPTAB:
            if (idx := self._ref()) is None:
                self.err('invalid index for jmptab jump')
            targets: list[str] = []
            while True:
                self.expect(TCOMMA)
                self.expect(TLBL)
                targets.append(self._str)
                if self._peek() != TCOMMA:
                    break
            sink(il.JmpTab(idx, tuple(targets), loc=loc))
            self.expect(TNL)
            return False

        elif t == THLT:
            sink(il.Hlt(loc=loc))
            self.expect(TNL)
            return False

        elif t == TCOLDEXIT:
            sink(self._cold_map(is_ret=True, dst=None, loc=loc))
            self.expect(TNL)
            return False

        elif t == TCOLDMAP:
            sink(self._cold_map(is_ret=False, dst=None, loc=loc))
            self.expect(TNL)
            return False

        elif t == O.dbgloc:
            self.expect(TINT)
            line = self._num
            col = 0
            if self._peek() == TCOMMA:
                self._next()
                self.expect(TINT)
                col = self._num

            sink(il.DbgLoc(line, col, loc=loc))
            return False

        elif is_store(t) or t in (TBLIT, TCALL, O.vastart, O.stlrl, O.stlrb, O.stlrh, O.stlrw, O.fence):
            # operations without result
            op = t

        else:
            self.err('label, instruction or jump expected')

        if op == TCALL:
            cc = 0
            nxt = self._peek()
            if nxt == TPRESERVE_GPR:
                self._next()
                cc = 1
            elif nxt == TPRESERVE_ALL:
                self._next()
                cc = 2
            if (fn := self._ref()) is None:
                self.err('invalid call target')
            sink(il.Call(fn, tuple(self._args()), dst, cc=cc, loc=loc))
            self.expect(TNL)
            return False

        if op == TCOLDMAP:
            sink(self._cold_map(is_ret=False, dst=dst, loc=loc))
            self.expect(TNL)
            return False

        if op == TLOADW:
            op = O.loadsw

        elif TLOADL <= op <= TLOADD:
            op = O.load

        elif op in (TALLOC1, TALLOC2):
            op = O.alloc4

        args: list[il.Operand] = []
        blks: list[str] = []
        if self._peek() != TNL:
            while True:
                if op == TPHI:
                    self.expect(TLBL)
                    blks.append(self._str)

                if (r := self._ref()) is None:
                    self.err('invalid instruction argument')
                args.append(r)
                t = self._peek()
                if t == TNL:
                    break
                if t != TCOMMA:
                    self.err(', or end of line expected')
                self._next()

        if op == TPHI:
            sink(il.Phi(nn(dst), tuple(zip(blks, args, strict=True)), loc=loc))

        elif op == TBLIT:
            if dst is not None or len(args) != 3:
                self.err('blit takes three operands and has no result')
            sink(il.Blit(args[0], args[1], args[2], loc=loc))

        elif not is_pub_op(op):
            self.err('invalid instruction')

        else:
            sink(il.Ins(op, tuple(args), dst, loc=loc))

        self._next()
        return False

    def _func(self, lnk: il.Linkage, loc: int) -> None:
        self._temps.clear()
        ret: il.ClsSpec | None = None
        if self._peek() != TGLO:
            ret = self._cls()
        if self._next() != TGLO:
            self.err('function name expected')
        name = self._str
        params, vararg = self._params()
        self._has_ret = ret is not None
        self._sink(il.FuncBegin(name, ret, tuple(params), vararg, lnk, loc=loc))
        if self._nextnl() != TLBRACE:
            self.err('function body must start with {')
        while not self._line():
            pass

    def _fields(self, t: int) -> tuple[il.TypeField, ...]:
        fields: list[il.TypeField] = []
        while t != TRBRACE:
            size: il.Size | il.Agg
            if t == TTYP:
                size = il.Agg(self._str)

            elif (sz := _FIELD_TOKS.get(t)) is not None:
                size = sz

            else:
                self.err('invalid type member specifier')

            t = self._nextnl()
            count = 1
            if t == TINT:
                count = self._num
                t = self._nextnl()

            fields.append(il.TypeField(size, count))
            if t != TCOMMA:
                break
            t = self._nextnl()

        if t != TRBRACE:
            self.err(', or } expected')
        return tuple(fields)

    def _typ(self, loc: int) -> None:
        if self._nextnl() != TTYP:
            self.err('type name and then = expected')
        name = self._str
        if self._nextnl() != TEQ:
            self.err('type name and then = expected')
        t = self._nextnl()
        align = None
        if t == TALIGN:
            if self._nextnl() != TINT:
                self.err('alignment expected')
            align = self._num
            t = self._nextnl()

        if t != TLBRACE:
            self.err('type body must start with {')
        t = self._nextnl()
        if t == TINT:
            dark_size = self._num
            if self._nextnl() != TRBRACE:
                self.err('} expected')
            self._sink(il.TypeDef(name, (), align, dark_size=dark_size, loc=loc))
            return

        if t == TLBRACE:
            variants = []
            while True:
                if t != TLBRACE:
                    self.err('invalid union member')
                variants.append(self._fields(self._nextnl()))
                t = self._nextnl()
                if t == TRBRACE:
                    break

            self._sink(il.TypeDef(name, tuple(variants), align, union=True, loc=loc))
        else:
            self._sink(il.TypeDef(name, (self._fields(t),), align, loc=loc))

    def _dat(self, lnk: il.Linkage, loc: int) -> None:
        if self._nextnl() != TGLO:
            self.err('data name, then = expected')
        name = self._str
        if self._nextnl() != TEQ:
            self.err('data name, then = expected')
        t = self._nextnl()
        align = None
        if t == TALIGN:
            if self._nextnl() != TINT:
                self.err('alignment expected')
            align = self._num
            t = self._nextnl()

        self._sink(il.DataBegin(name, align, lnk, loc=loc))

        if t != TLBRACE:
            self.err('expected data contents in { .. }')

        while True:
            t = self._nextnl()
            if t == TRBRACE:
                break
            if (size := _DATA_TOKS.get(t)) is None:
                self.err(f'invalid size specifier {self._chr!r} in data')

            t = self._nextnl()
            while True:
                iloc = self._lnum
                v: il.DataValue

                if t == TFLTS:
                    v = il.Single(self._flts)

                elif t == TFLTD:
                    v = il.Double(self._fltd)

                elif t == TINT:
                    v = il.Int(self._num)

                elif t == TGLO:
                    ref = self._str
                    off = 0
                    if self._peek() == TPLUS:
                        self._next()
                        if self._next() != TINT:
                            self.err('invalid token after offset in ref')
                        off = self._num

                    v = il.SymRef(ref, off)

                elif t == TSTR:
                    v = il.Str(self._str)

                else:
                    self.err('constant literal expected')

                self._sink(il.DataItem(size, v, loc=iloc))
                t = self._nextnl()
                if t not in (TINT, TFLTS, TFLTD, TSTR, TGLO):
                    break

            if t == TRBRACE:
                break
            if t != TCOMMA:
                self.err(', or } expected')

        self._sink(il.DataEnd(loc=self._lnum))

    def _lnk(self) -> tuple[il.Linkage, int]:
        export = False
        thread = False
        common = False
        sec: str | None = None
        secf: str | None = None
        haslnk = False
        while True:
            t = self._nextnl()
            if t == TEXPORT:
                export = True

            elif t == TTHREAD:
                thread = True

            elif t == TCOMMON:
                common = True

            elif t == TSECTION:
                if sec is not None:
                    self.err('only one section allowed')
                if self._next() != TSTR:
                    self.err('section "name" expected')
                sec = self._str
                if self._peek() == TSTR:
                    self._next()
                    secf = self._str

            else:
                if haslnk and t not in (TDATA, TFUNC):
                    self.err('only data and function have linkage')
                if not haslnk:
                    return _NO_LINKAGE, t
                return il.Linkage(export, thread, common, sec, secf), t

            haslnk = True

    def parse(
            self,
            f: ta.TextIO,
            path: str = '-',
    ) -> None:
        self._inf = f.read()
        self._pos = 0
        self._path = path
        self._lnum = 1
        self._thead = TXXX
        self._head_comment = None

        while True:
            lnk, t = self._lnk()
            loc = self._lnum
            if t == TDBGFILE:
                self.expect(TSTR)
                self._sink(il.DbgFile(self._str, loc=loc))

            elif t == TFUNC:
                self._func(lnk, loc)

            elif t == TDATA:
                self._dat(lnk, loc)

            elif t == TTYPE:
                self._typ(loc)

            elif t == TEOF:
                return

            else:
                self.err('top-level definition expected')


##


def parse(
        target: Target,
        strings: StringTable,
        types: list[Typ],
        f: ta.TextIO,
        path: str,
        dbgfile: ta.Callable[[str], None],
        data: ta.Callable[[Dat], None],
        func: ta.Callable[[Fn], None],
        *,
        options: CompileOptions = DEFAULT_OPTIONS,
) -> None:
    """Parse IL text into ``Builder`` with qbe ``parse.c``'s callbacks."""

    builder = Builder(
        target,
        strings,
        types,
        path,
        options=options,
        dbgfile=dbgfile,
        data=data,
        func=func,
    )
    Parser(builder).parse(f, path)


def parse_records(f: ta.TextIO, path: str = '-') -> list[il.Record]:
    """IL text to its records, without building anything (no Context)."""

    out: list[il.Record] = []
    Parser(out.append).parse(f, path)
    return out
