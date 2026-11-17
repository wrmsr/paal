"""
The IL lexer, parser, typechecker, and textual printer — the translation of qbe's ``parse.c``, in two halves that talk
one way, through ``il`` records.

``_Parser`` is parse.c's lexer and grammar. It reads IL text into records and hands each to its sink, and that is all:
no Context, no IR. ``Builder`` is the rest of parse.c. It takes records - from a parser, or from a producer that never
wrote text (paal's MIR) - and does what parse.c does with what it read: resolves names into temporaries, blocks,
constants and types, fills the instruction buffer, builds and typechecks the Fn, and runs the dbgfile/data/func
callbacks. ``parse()`` wires the two together, with parse.c's signature.

The lexer is a character-level scanner over the whole input held in memory (C reads a FILE*); keyword recognition
uses a plain dict where C uses an offline-computed perfect hash (identical observable behavior). Tokens share their
numeric space with the public ops, exactly like C: op keywords lex to their ``O`` value, and the parser-only tokens
start at ``NPUBOP``.

What the split moves: the checks parse.c makes by where it reads - a label first, phis at a block's head, nothing
after a terminator but a label, one environment, one ``...``, the operand count limit - are the Builder's now, so a
record stream from anywhere gets them. On malformed input that can change which of two errors is reported first, and
an error the Builder reports carries the line its statement starts on (parse.c's few that it raised after reading the
newline said the next line). ``blit`` is read strictly - three operands, no result - where parse.c ignored the extras.
"""
import re
import typing as ta

from . import cfg
from . import il
from .bits import MASK64
from .bits import wrap64
from .check import QbeParseError
from .check import check
from .check import err
from .check import nn
from .ops import NPUBOP
from .ops import J
from .ops import O
from .ops import is_ret
from .ops import is_store
from .ops import optab
from .types import CADDR
from .types import CBITS
from .types import CUNDEF
from .types import DB
from .types import DEND
from .types import DH
from .types import DL
from .types import DSTART
from .types import DW
from .types import DZ
from .types import FB
from .types import FD
from .types import FEND
from .types import FH
from .types import FL
from .types import FPAD
from .types import FS
from .types import FTYP
from .types import FW
from .types import INT
from .types import KD
from .types import KL
from .types import KW
from .types import KX
from .types import NFIELD
from .types import NINS
from .types import RCALL
from .types import RCON
from .types import RINT
from .types import RMEM
from .types import RSLOT
from .types import RTMP
from .types import RTYPE
from .types import SEXT
from .types import STHR
from .types import TMP
from .types import TMP0
from .types import TYPE
from .types import UNDEF
from .types import Blk
from .types import BSet
from .types import Con
from .types import Dat
from .types import Field
from .types import Fn
from .types import Ins
from .types import Lnk
from .types import Phi
from .types import R
from .types import Ref
from .types import Sym
from .types import Tmp
from .types import Typ
from .types import bits_to_f32
from .types import bits_to_f64
from .types import f32_to_bits
from .types import f64_to_bits
from .types import req
from .types import rsval
from .types import rtype
from .util import Context
from .util import get_con
from .util import intern
from .util import new_con
from .util import new_tmp
from .util import set_inpath
from .util import set_lnum
from .util import str_


##
# Sub-word and aggregate classes (qbe parse.c local enum; Ksb matches Oarg/Opar/Jret). il.Cls carries the same values.


KSB = 4
KUB = 5
KSH = 6
KUH = 7
KC = 8
K0 = 9


##
# Where the Builder is in the stream: parse.c's parser states (what may come next in a function body), plus the top
# level and a data definition's body.


PXXX = 0
PLBL = 1
PPHI = 2
PINS = 3
PDAT = 4


##
# Tokens (qbe enum Token); values < NPUBOP are op keywords.


TXXX = 0

TLOADW = NPUBOP + 0
TLOADL = NPUBOP + 1
TLOADS = NPUBOP + 2
TLOADD = NPUBOP + 3
TALLOC1 = NPUBOP + 4
TALLOC2 = NPUBOP + 5
TBLIT = NPUBOP + 6
TCALL = NPUBOP + 7
TENV = NPUBOP + 8
TPHI = NPUBOP + 9
TJMP = NPUBOP + 10
TJNZ = NPUBOP + 11
TRET = NPUBOP + 12
THLT = NPUBOP + 13
TEXPORT = NPUBOP + 14
TTHREAD = NPUBOP + 15
TEXTERN = NPUBOP + 16
TCOMMON = NPUBOP + 17
TFUNC = NPUBOP + 18
TTYPE = NPUBOP + 19
TDATA = NPUBOP + 20
TSECTION = NPUBOP + 21
TALIGN = NPUBOP + 22
TDBGFILE = NPUBOP + 23
TL = NPUBOP + 24
TW = NPUBOP + 25
TSH = NPUBOP + 26
TUH = NPUBOP + 27
TH = NPUBOP + 28
TSB = NPUBOP + 29
TUB = NPUBOP + 30
TB = NPUBOP + 31
TD = NPUBOP + 32
TS = NPUBOP + 33
TZ = NPUBOP + 34

TINT = NPUBOP + 35
TFLTS = NPUBOP + 36
TFLTD = NPUBOP + 37
TTMP = NPUBOP + 38
TLBL = NPUBOP + 39
TGLO = NPUBOP + 40
TTYP = NPUBOP + 41
TSTR = NPUBOP + 42

TPLUS = NPUBOP + 43
TEQ = NPUBOP + 44
TCOMMA = NPUBOP + 45
TLPAREN = NPUBOP + 46
TRPAREN = NPUBOP + 47
TLBRACE = NPUBOP + 48
TRBRACE = NPUBOP + 49
TNL = NPUBOP + 50
TDOTS = NPUBOP + 51
TEOF = NPUBOP + 52

NPRED = 63


def _build_kwmap() -> dict[str, int]:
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
        'ret': TRET,
        'hlt': THLT,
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
    for i in range(1, NPUBOP):
        name = optab[i].name
        if name:
            check(name not in kw, f'keyword clash: {name}')
            kw[name] = O(i)  # (the enum member: an op token is the op itself, and records carry it)
    return kw


_KWMAP: ta.Mapping[str, int] = _build_kwmap()

_SIMPLE_TOKS: ta.Mapping[str, int] = {
    ',': TCOMMA,
    '(': TLPAREN,
    ')': TRPAREN,
    '{': TLBRACE,
    '}': TRBRACE,
    '=': TEQ,
    '+': TPLUS,
}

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

_TTOA: ta.Mapping[int, str] = {
    TLBL: 'label',
    TCOMMA: ',',
    TEQ: '=',
    TNL: 'newline',
    TLPAREN: '(',
    TRPAREN: ')',
    TLBRACE: '{',
    TRBRACE: '}',
}

_ALPHA_REST = re.compile(r'[A-Za-z$._0-9]*')  # what the C lexer's loop accepts after a token's first character
_INT_PAT = re.compile(r'-?[0-9]+')
_WS_PAT = re.compile(r'[ \t]*')

_CLS_TOKS: ta.Mapping[int, il.Cls] = {
    TSB: il.Cls.SB,
    TUB: il.Cls.UB,
    TSH: il.Cls.SH,
    TUH: il.Cls.UH,
    TW: il.Cls.W,
    TL: il.Cls.L,
    TS: il.Cls.S,
    TD: il.Cls.D,
}

_FIELD_TOKS: ta.Mapping[int, il.Size] = {
    TD: il.Size.D,
    TL: il.Size.L,
    TS: il.Size.S,
    TW: il.Size.W,
    TH: il.Size.H,
    TB: il.Size.B,
}

_DATA_TOKS: ta.Mapping[int, il.Size] = {
    TL: il.Size.L,
    TW: il.Size.W,
    TH: il.Size.H,
    TB: il.Size.B,
    TS: il.Size.S,
    TD: il.Size.D,
    TZ: il.Size.Z,
}

_VARARGS = il.VarArgs()
_NO_LINKAGE = il.Linkage()


##
# Parser


def _isdigit(c: str) -> bool:
    return '0' <= c <= '9'


def _isalpha(c: str) -> bool:
    return ('a' <= c <= 'z') or ('A' <= c <= 'Z')


class _Parser:
    """
    parse.c's lexer and grammar: IL text in, records out to ``sink``, each as soon as its statement is read.

    A comment rides on the newline token that ends its line and goes to the sink when that token is consumed; a
    statement's record goes before its own newline is consumed. So records arrive in source order, a trailing comment
    after the statement it trails - the order a producer writing records directly would use.
    """

    def __init__(self, sink: ta.Callable[[il.Record], None]) -> None:
        super().__init__()

        self._sink = sink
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
        elif t == THLT:
            sink(il.Hlt(loc=loc))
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
        elif is_store(t) or t in (TBLIT, TCALL, O.vastart):
            # operations without result
            op = t
        else:
            self.err('label, instruction or jump expected')

        if op == TCALL:
            if (fn := self._ref()) is None:
                self.err('invalid call target')
            sink(il.Call(fn, tuple(self._args()), dst, loc=loc))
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
        elif op >= NPUBOP:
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
            path: str,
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
# Builder


_FIELD_LAYOUT: ta.Mapping[il.Size, tuple[int, int, int]] = {  # (field type, size, log2 alignment)
    il.Size.D: (FD, 8, 3),
    il.Size.L: (FL, 8, 3),
    il.Size.S: (FS, 4, 2),
    il.Size.W: (FW, 4, 2),
    il.Size.H: (FH, 2, 1),
    il.Size.B: (FB, 1, 0),
}

_DAT_TYPES: ta.Mapping[il.Size, int] = {
    il.Size.L: DL,
    il.Size.W: DW,
    il.Size.H: DH,
    il.Size.B: DB,
    il.Size.S: DW,
    il.Size.D: DL,
    il.Size.Z: DZ,
}

_INT_MIN = -(1 << 63)
_INT_MAX = (1 << 63) - 1

# a class specifier's class (an aggregate's is found by name)
_CLS_K: ta.Mapping[il.ClsSpec, int] = {c: int(c) for c in il.Cls}

_OSTOREB = int(O.storeb)
_OSTORED = int(O.stored)
_OVASTART = int(O.vastart)


class Builder:
    """
    parse.c without its lexer and grammar: records in (``feed``), and against a Context, what parse.c does with what it
    read - temporaries, blocks, constants and types resolved by name, the instruction buffer filled, each function
    built, typechecked and passed to ``func``, each data item to ``data``, each ``dbgfile`` to ``dbgfile``.

    It also checks what the grammar used to enforce by where it reads (statement order, names the lexer can read,
    single-line comments), so a stream it accepts is one IL text can say: ``il.render`` spells it, and the parser reads
    that back to the same records.
    """

    def __init__(
            self,
            ctx: Context,
            path: str = '-',
            *,
            dbgfile: ta.Callable[[str], None],
            data: ta.Callable[[Dat], None],
            func: ta.Callable[[Fn], None],
    ) -> None:
        super().__init__()

        self._ctx = ctx
        self._dbgfile = dbgfile
        self._data = data
        self._func = func

        set_inpath(ctx, path)
        set_lnum(ctx, 1)
        ctx.typ.clear()

        self._ps = PXXX

        # Function state (qbe parse.c statics).
        self._curf: Fn = Fn()
        self._tmph: dict[str, Ref] = {}
        # the instructions read since the last block was closed (qbe's insb, which the passes fill from its other end)
        self._insb: list[Ins] = []
        self._plink: Phi | None = None  # phi whose .link is the append slot; None -> curb.phi
        self._curb: Blk | None = None
        self._blink: Blk | None = None  # block whose .link is the append slot; None -> curf.start
        self._blkh: dict[str, Blk] = {}
        self._nblk: int = 0
        self._rcls: int = 0

        # comments read before the current function's first block (options['comments']): they go to that block
        self._pending_comments: list[str] = []

        # parse.c's one Dat per data definition, refilled and passed to the data callback for each item
        self._dat = Dat()

        # feed's dispatch: a record's own class to what reads it - the functions, not methods bound to this Builder,
        # which would make it part of a cycle: with the Context and the function it holds, it is to be freed when the
        # last reference to it goes, not when the collector next runs
        cls = type(self)
        self._readers: ta.Mapping[type, ta.Callable[[ta.Any, ta.Any], None]] = {
            il.Ins: cls._ins,
            il.Call: cls._call,
            il.Label: cls._label,
            il.Jnz: cls._jnz,
            il.Jmp: cls._jmp,
            il.Phi: cls._phi,
            il.Comment: cls._comment,
            il.Ret: cls._ret,
            il.Blit: cls._blit,
            il.DbgLoc: cls._dbgloc,
            il.Hlt: cls._hlt,
            il.FuncBegin: cls._func_begin,
            il.FuncEnd: cls._func_end,
            il.DataBegin: cls._data_begin,
            il.DataItem: cls._data_item,
            il.DataEnd: cls._data_end,
            il.TypeDef: cls._typedef,
            il.DbgFile: cls._dbgfile_rec,
        }

    #

    def err(self, msg: str) -> ta.NoReturn:
        err(self._ctx, msg)

    def _expect_top(self) -> None:
        if self._ps != PXXX:
            self.err('top-level definition expected')

    def _expect_body(self) -> None:
        if self._ps == PLBL:
            self.err('label or } expected')
        if self._ps != PPHI and self._ps != PINS:
            self.err('instruction outside a function body')

    #

    def _tmpref(self, name: str) -> Ref:
        r = self._tmph.get(name)
        if r is not None:
            return r
        if not il.is_ident(name):
            self.err(f'invalid temporary name {name!r}')
        tmps = self._curf.tmp
        # (new_tmp with no prefix, and the name: name, def_, use, ndef, nuse, bid, cost, slot, cls)
        tmps.append(Tmp(name, None, None, 1, 1, 0, 0, -1, KX))
        self._tmph[name] = r = TMP(len(tmps) - 1)
        return r

    def _ref(self, v: il.Operand) -> Ref:
        if isinstance(v, il.Temp):
            # (_tmpref, without the call for a temporary seen before: most operands)
            r = self._tmph.get(v.name)
            if r is not None:
                return r
            return self._tmpref(v.name)
        if isinstance(v, il.Int):
            if not _INT_MIN <= v.value <= _INT_MAX:
                self.err(f'integer constant {v.value} is not a signed 64-bit value')
            # (new_con of the constant, without making it to look it up: the constants parsed so far that are bits have
            # no symbol, so the one equal to it is the one get_con finds - the first with these bits)
            return get_con(v.value, self._curf)
        if isinstance(v, il.Single):
            c = Con(type=CBITS, bits=f32_to_bits(v.value), flt=1)
        elif isinstance(v, il.Double):
            c = Con(type=CBITS, bits=wrap64(f64_to_bits(v.value)), flt=2)
        elif isinstance(v, il.Global):
            if not il.is_global_name(v.name):
                self.err(f'invalid symbol name {v.name!r}')
            sym = Sym((SEXT if v.extern else 0) | (STHR if v.thread else 0), intern(self._ctx, v.name))
            c = Con(type=CADDR, sym=sym)
        else:
            raise TypeError(v)
        return new_con(c, self._curf)

    def _findtyp(self, name: str, i: int) -> int:
        while i > 0:
            i -= 1
            if name == self._ctx.typ[i].name:
                return i
        return self.err(f'undefined type :{name}')

    def _cls(self, spec: il.ClsSpec) -> tuple[int, int]:
        """A class specifier as (k, type index) - the index is only meaningful for KC."""

        if isinstance(spec, il.Agg):
            return KC, self._findtyp(spec.name, len(self._ctx.typ))
        return int(spec), 0

    def _findblk(self, name: str) -> Blk:
        b = self._blkh.get(name)
        if b is None:
            if not il.is_ident(name):
                self.err(f'invalid label name {name!r}')
            b = cfg.new_blk(self._curf)
            b.id = self._nblk
            self._nblk += 1
            b.name = name
            self._blkh[name] = b
        return b

    def _lnk(self, lnk: il.Linkage, align: int) -> Lnk:
        for s in (lnk.section, lnk.section_flags):
            if s is not None and not il.is_quoted(s):
                self.err(f'invalid section string {s!r}')
        if lnk.section_flags is not None and lnk.section is None:
            self.err('section flags without a section')
        return Lnk(
            export=lnk.export,
            thread=lnk.thread,
            common=lnk.common,
            align=align,
            sec=lnk.section,
            secf=lnk.section_flags,
        )

    #

    def _append_blk(self, b: Blk) -> None:
        if self._blink is None:
            self._curf.start = b
        else:
            self._blink.link = b

    def _append_phi(self, p: Phi) -> None:
        if self._plink is None:
            nn(self._curb).phi = p
        else:
            self._plink.link = p
        self._plink = p

    def _closeblk(self) -> None:
        nn(self._curb).ins = self._insb
        self._insb = []
        self._blink = self._curb

    def _ins_tail(self, op: int, k: int, r: Ref, arg0: Ref, arg1: Ref) -> None:
        # the Ins: label of qbe's parseline
        insb = self._insb
        if len(insb) >= NINS:
            self.err('too many instructions')
        insb.append(Ins(op, k, r, [arg0, arg1]))
        self._ps = PINS

    def _params(self, params: ta.Iterable[il.FuncParam]) -> None:
        insb = self._insb
        hasenv = False
        for p in params:
            if len(insb) >= NINS:
                self.err('too many instructions')
            if isinstance(p, il.EnvParam):
                if hasenv:
                    self.err('only one environment allowed')
                hasenv = True
                i = Ins(O.pare, KL, self._tmpref(p.name), [R, R])
            else:
                k, ty = self._cls(p.cls)
                r = self._tmpref(p.name)
                if k == KC:
                    i = Ins(O.parc, KL, r, [TYPE(ty), R])
                elif k >= KSB:
                    i = Ins(O.parsb + (k - KSB), KW, r, [R, R])
                else:
                    i = Ins(O.par, k, r, [R, R])
            insb.append(i)

    def _args(self, args: ta.Iterable[il.CallArg]) -> None:
        insb = self._insb
        hasenv = False
        vararg = False
        for a in args:
            if len(insb) >= NINS:
                self.err('too many instructions')
            if isinstance(a, il.VarArgs):
                if vararg:
                    self.err("only one '...' allowed")
                vararg = True
                i = Ins(O.argv, 0, R, [R, R])
            elif isinstance(a, il.EnvArg):
                if hasenv:
                    self.err('only one environment allowed')
                hasenv = True
                i = Ins(O.arge, KL, R, [self._ref(a.value), R])
            else:
                k, ty = self._cls(a.cls)
                r = self._ref(a.value)
                if k == KC:
                    i = Ins(O.argc, KL, R, [TYPE(ty), r])
                elif k >= KSB:
                    i = Ins(O.argsb + (k - KSB), KW, R, [r, R])
                else:
                    i = Ins(O.arg, k, R, [r, R])
            insb.append(i)

    # Function bodies (qbe parseline). Each statement resolves its names in the order parse.c read them: the result, its
    # class, then the operands left to right - the numbering of temporaries, blocks and constants depends on it.

    def _label(self, rec: il.Label) -> None:
        if self._ps not in (PLBL, PPHI, PINS):
            self.err('label outside a function body')
        b = self._findblk(rec.name)
        curb = self._curb
        if curb is not None and curb.jmp.type == J.xxx:
            self._closeblk()
            curb.jmp.type = J.jmp
            curb.s1 = b
        if b.jmp.type != J.xxx:
            self.err(f'multiple definitions of block @{b.name}')
        self._append_blk(b)
        self._curb = b
        if self._pending_comments:
            b.comments += self._pending_comments
            self._pending_comments.clear()
        self._plink = None
        self._ps = PPHI

    def _phi(self, rec: il.Phi) -> None:
        self._expect_body()
        r = self._tmpref(rec.dst.name)
        k, _ = self._cls(rec.dst.cls)
        if k >= KSB:
            self.err('size class must be w, l, s, or d')
        if len(rec.incoming) > NPRED:
            self.err('too many arguments')
        blks: list[Blk] = []
        args: list[Ref] = []
        for lbl, v in rec.incoming:
            blks.append(self._findblk(lbl))
            args.append(self._ref(v))
        if self._ps != PPHI or self._curb is self._curf.start:
            self.err('unexpected phi instruction')
        self._append_phi(Phi(to=r, cls=k, arg=args, blk=blks))

    def _ins(self, rec: il.Ins) -> None:
        if self._ps != PPHI and self._ps != PINS:
            self._expect_body()
        op = rec.op
        dst = rec.dst
        if dst is None:
            if not (_OSTOREB <= op <= _OSTORED or op == _OVASTART):
                self.err('label, instruction or jump expected')
            r = R
            k = KW
        else:
            r = self._tmpref(dst.name)
            kk = _CLS_K.get(dst.cls)
            if kk is None:
                k, _ = self._cls(dst.cls)
            else:
                k = kk
        if not 0 < op < NPUBOP:
            self.err('invalid instruction')
        if op == _OVASTART and not self._curf.vararg:
            self.err('cannot use vastart in non-variadic function')
        if k >= KSB:
            self.err('size class must be w, l, s, or d')
        n = len(rec.args)
        if n > NPRED:
            self.err('too many arguments')
        args = [self._ref(a) for a in rec.args]
        insb = self._insb
        if len(insb) >= NINS:
            self.err('too many instructions')
        insb.append(Ins(op, k, r, [args[0] if n > 0 else R, args[1] if n > 1 else R]))
        self._ps = PINS

    def _call(self, rec: il.Call) -> None:
        self._expect_body()
        r = R
        k = KW
        ty = 0
        if rec.dst is not None:
            r = self._tmpref(rec.dst.name)
            k, ty = self._cls(rec.dst.cls)
        self._curf.leaf = False
        fn = self._ref(rec.fn)
        self._args(rec.args)
        a1 = R
        if k == KC:
            k = KL
            a1 = TYPE(ty)
        if k >= KSB:
            k = KW
        self._ins_tail(O.call, k, r, fn, a1)

    def _blit(self, rec: il.Blit) -> None:
        self._expect_body()
        insb = self._insb
        src = self._ref(rec.src)
        dst = self._ref(rec.dst)
        size = self._ref(rec.size)
        if len(insb) >= NINS - 1:
            self.err('too many instructions')
        insb.append(Ins(O.blit0, 0, R, [src, dst]))
        if rtype(size) != RCON:
            self.err('blit size must be constant')
        c = self._curf.con[size.val]
        rr = INT(c.bits)
        if c.type != CBITS or rsval(rr) < 0 or rsval(rr) != c.bits:
            self.err('invalid blit size')
        insb.append(Ins(O.blit1, 0, R, [rr, R]))
        self._ps = PINS

    def _dbgloc(self, rec: il.DbgLoc) -> None:
        self._expect_body()
        a0 = INT(rec.line)
        if a0.val != rec.line:
            self.err('line number too big')
        a1 = INT(rec.col)
        if a1.val != rec.col:
            self.err('column number too big')
        self._ins_tail(O.dbgloc, KW, R, a0, a1)

    def _ret(self, rec: il.Ret) -> None:
        self._expect_body()
        cb = nn(self._curb)
        cb.jmp.type = J.retw + self._rcls
        if rec.value is None:
            cb.jmp.type = J.ret0
        else:
            if self._rcls == K0:
                self.err('return value in a function that returns nothing')
            cb.jmp.arg = self._ref(rec.value)
        self._closeblk()
        self._ps = PLBL

    def _jmp(self, rec: il.Jmp) -> None:
        self._expect_body()
        cb = nn(self._curb)
        cb.jmp.type = J.jmp
        cb.s1 = self._findblk(rec.target)
        if cb.s1 is self._curf.start:
            self.err('invalid jump to the start block')
        self._closeblk()
        self._ps = PLBL

    def _jnz(self, rec: il.Jnz) -> None:
        self._expect_body()
        cb = nn(self._curb)
        cb.jmp.type = J.jnz
        cb.jmp.arg = self._ref(rec.cond)
        cb.s1 = self._findblk(rec.if_true)
        cb.s2 = self._findblk(rec.if_false)
        if cb.s1 is self._curf.start or cb.s2 is self._curf.start:
            self.err('invalid jump to the start block')
        self._closeblk()
        self._ps = PLBL

    def _hlt(self, rec: il.Hlt) -> None:
        self._expect_body()
        nn(self._curb).jmp.type = J.hlt
        self._closeblk()
        self._ps = PLBL

    def _comment(self, rec: il.Comment) -> None:
        if not il.is_comment_text(rec.text):
            self.err(f'invalid comment text {rec.text!r}')
        if not self._ctx.options['comments']:
            return
        if self._curb is not None:
            self._curb.comments.append(rec.text)
        else:
            self._pending_comments.append(rec.text)

    # Functions (qbe parsefn).

    def _func_begin(self, rec: il.FuncBegin) -> None:
        self._expect_top()
        ctx = self._ctx
        if rec.linkage.thread:
            self.err('only data may have thread linkage')
        if not il.is_global_name(rec.name):
            self.err(f'invalid function name {rec.name!r}')

        # Library use: qbe's err() exits, so its per-function tables are only cleared on success; here err() raises, and
        # a caller that carries on would find the failed function's blocks and temps still defined. Start every function
        # clean.
        self._blkh.clear()
        self._tmph.clear()

        self._curb = None
        self._nblk = 0
        ctx.curi = 0
        self._insb = []
        self._curf = curf = Fn()
        for i in range(TMP0):
            if ctx.T.fpr0 <= i < ctx.T.fpr0 + ctx.T.nfpr:
                new_tmp(ctx, None, KD, curf)
            else:
                new_tmp(ctx, None, KL, curf)
        curf.con.append(Con(type=CBITS, bits=0xDEADDEAD))  # UNDEF
        curf.con.append(Con(type=CBITS, bits=0))
        curf.lnk = self._lnk(rec.linkage, 16)
        curf.leaf = True
        self._blink = None
        curf.retty = KX
        if rec.ret is None:
            self._rcls = K0
        else:
            self._rcls, ty = self._cls(rec.ret)
            if self._rcls == KC:
                curf.retty = ty
        curf.name = rec.name
        curf.vararg = rec.vararg
        self._params(rec.params)
        self._ps = PLBL

    def _func_end(self, rec: il.FuncEnd) -> None:
        if self._ps not in (PLBL, PPHI, PINS):
            self.err('} outside a function body')
        curb = self._curb
        if curb is None:
            self.err('empty function')
        if curb.jmp.type == J.xxx:
            self.err('last block misses jump')
        curf = self._curf
        curf.mem = []
        curf.nblk = self._nblk
        curf.rpo = []
        self._blkh.clear()
        self._tmph.clear()
        self.typecheck(curf)
        self._ps = PXXX
        self._func(curf)

    def usecheck(self, r: Ref, k: int, fn: Fn) -> bool:
        return rtype(r) != RTMP or fn.tmp[r.val].cls == k or (fn.tmp[r.val].cls == KL and k == KW)

    def typecheck(self, fn: Fn) -> None:
        cfg.fill_preds(fn)
        tmp = fn.tmp
        pb = BSet(fn.nblk)
        ppb = BSet(fn.nblk)
        for b in cfg.iter_blks(fn):
            p = b.phi
            while p is not None:
                tmp[p.to.val].cls = p.cls
                p = p.link
            for i in b.ins:
                to = i.to
                if to.type == RTMP and to.val != 0:
                    # (util.clsmerge of the temporary's class and the instruction's)
                    t = tmp[to.val]
                    k1 = t.cls
                    k = i.cls
                    if k1 == KX:
                        t.cls = k
                    elif k1 != k:
                        if (k1 == KW and k == KL) or (k1 == KL and k == KW):
                            t.cls = KW
                        else:
                            self.err(f'temporary %{t.name} is assigned with multiple types')
        for b in cfg.iter_blks(fn):
            pb.zero()
            for bp in b.pred:
                pb.set(bp.id)
            p = b.phi
            while p is not None:
                ppb.zero()
                t = fn.tmp[p.to.val]
                for n in range(p.narg):
                    k = t.cls
                    if ppb.has(p.blk[n].id):
                        self.err(f'multiple entries for @{p.blk[n].name} in phi %{t.name}')
                    if not self.usecheck(p.arg[n], k, fn):
                        self.err(f'invalid type for operand %{fn.tmp[p.arg[n].val].name} in phi %{t.name}')
                    ppb.set(p.blk[n].id)
                if not pb.equal(ppb):
                    self.err(f'predecessors not matched in phi %{t.name}')
                p = p.link
            for i in b.ins:
                acls = optab[i.op].argcls
                cls = i.cls
                for n in range(2):
                    k = acls[n][cls]
                    rr = i.arg[n]
                    # (the usual operands pass every check below: a temporary of the class wanted, a constant, none
                    # where none is wanted)
                    if rr.type == RTMP:
                        if rr.val == 0:
                            if k == KX:
                                continue
                        elif k >= 0 and ((tk := tmp[rr.val].cls) == k or (tk == KL and k == KW)):
                            continue
                    elif rr.type == RCON and k >= 0:
                        continue
                    if k == -2:  # Ke
                        self.err(f'invalid instruction type in {optab[i.op].name}')
                    if rtype(rr) == RTYPE:
                        continue
                    if rtype(rr) != -1 and k == KX:
                        self.err(f'no {"second" if n == 1 else "first"} operand expected in {optab[i.op].name}')
                    if rtype(rr) == -1 and k != KX:
                        self.err(f'missing {"second" if n == 1 else "first"} operand in {optab[i.op].name}')
                    if not self.usecheck(rr, k, fn):
                        name = fn.tmp[rr.val].name
                        self.err(
                            f'invalid type for {"second" if n == 1 else "first"} operand %{name} in {optab[i.op].name}',
                        )
            rr = b.jmp.arg
            bad = False
            if is_ret(b.jmp.type):
                if b.jmp.type == J.retc:
                    k = KL
                elif b.jmp.type >= J.retsb:
                    k = KW
                else:
                    k = b.jmp.type - J.retw
                if not self.usecheck(rr, k, fn):
                    bad = True
            if b.jmp.type == J.jnz and not self.usecheck(rr, KW, fn):
                bad = True
            if bad:
                self.err(f'invalid type for jump argument %{fn.tmp[rr.val].name} in block @{b.name}')
            if b.s1 is not None and b.s1.jmp.type == J.xxx:
                self.err(f'block @{b.s1.name} is used undefined')
            if b.s2 is not None and b.s2.jmp.type == J.xxx:
                self.err(f'block @{b.s2.name} is used undefined')

    # Types (qbe parsetyp/parsefields).

    def _fields(self, fld: list[Field], ty: Typ, fields: ta.Sequence[il.TypeField]) -> None:
        n = 0
        sz = 0
        al = ty.align
        for f in fields:
            ty1_idx = -1
            if isinstance(f.size, il.Agg):
                type_ = FTYP
                ty1_idx = self._findtyp(f.size.name, len(self._ctx.typ) - 1)
                ty1 = self._ctx.typ[ty1_idx]
                s = ty1.size
                a = ty1.align
            elif (lay := _FIELD_LAYOUT.get(f.size)) is not None:
                type_, s, a = lay
            else:
                self.err('invalid type member specifier')
            if a > al:
                al = a
            a = (1 << a) - 1
            a = ((sz + a) & ~a) - sz
            if a:
                if n < NFIELD:
                    # padding
                    fld.append(Field(FPAD, a))
                    n += 1
            c = f.count
            sz += a + c * s
            if type_ == FTYP:
                s = ty1_idx
            while c > 0 and n < NFIELD:
                fld.append(Field(type_, s))
                c -= 1
                n += 1
        fld.append(Field(FEND, 0))
        a = 1 << al
        if sz < ty.size:
            sz = ty.size
        ty.size = (sz + a - 1) & -a
        ty.align = al

    def _typedef(self, rec: il.TypeDef) -> None:
        # be careful if extending the syntax to handle nested types: any reference to typ[] might be invalidated!
        self._expect_top()
        if not il.is_ident(rec.name):
            self.err(f'invalid type name {rec.name!r}')
        ty = Typ()
        self._ctx.typ.append(ty)
        ty.isdark = False
        ty.isunion = False
        ty.align = -1
        ty.size = 0
        ty.name = rec.name
        if rec.align is not None:
            al = 0
            v = rec.align
            while True:
                # C: for (al=0; tokval.num /= 2; al++) — truncating division
                v = -((-v) // 2) if v < 0 else v // 2
                if not v:
                    break
                al += 1
            ty.align = al
        if rec.dark_size is not None:
            if rec.variants or rec.union:
                self.err('a dark type has no fields')
            ty.isdark = True
            ty.size = rec.dark_size
            if ty.align == -1:
                self.err('dark types need alignment')
            return
        if rec.union:
            if not rec.variants:
                self.err('a union needs a variant')
            ty.isunion = True
        elif len(rec.variants) != 1:
            self.err('a type that is not a union has one variant')
        for fields in rec.variants:
            variant: list[Field] = []
            ty.fields.append(variant)
            self._fields(variant, ty, fields)

    # Data (qbe parsedat).

    def _data_begin(self, rec: il.DataBegin) -> None:
        self._expect_top()
        if not il.is_global_name(rec.name):
            self.err(f'invalid data name {rec.name!r}')
        align = 8
        if rec.align is not None:
            align = rec.align
            if align <= 0 or align > 127 or (align & (align - 1)) != 0:
                self.err('invalid alignment')
        lnk = self._lnk(rec.linkage, align)
        d = self._dat = Dat()
        d.type = DSTART
        d.name = rec.name
        d.lnk = lnk
        self._ps = PDAT
        self._data(d)

    def _data_item(self, rec: il.DataItem) -> None:
        if self._ps != PDAT:
            self.err('data item outside a data definition')
        d = self._dat
        d.type = _DAT_TYPES[rec.size]
        d.isstr = False
        d.isref = False
        d.num = 0
        d.str_ = ''
        d.ref_name = ''
        d.ref_off = 0
        v = rec.value
        if isinstance(v, il.Int):
            if not _INT_MIN <= v.value <= _INT_MAX:
                self.err(f'integer constant {v.value} is not a signed 64-bit value')
            d.num = v.value
        elif isinstance(v, il.Single):
            d.num = f32_to_bits(v.value)
        elif isinstance(v, il.Double):
            d.num = wrap64(f64_to_bits(v.value))
        elif isinstance(v, il.SymRef):
            if not il.is_global_name(v.name):
                self.err(f'invalid symbol name {v.name!r}')
            d.isref = True
            d.ref_name = v.name
            d.ref_off = v.offset
        elif isinstance(v, il.Str):
            if not il.is_quoted(v.text):
                self.err(f'invalid string literal {v.text!r}')
            d.isstr = True
            d.str_ = v.text
        else:
            raise TypeError(v)
        self._data(d)

    def _data_end(self, rec: il.DataEnd) -> None:
        if self._ps != PDAT:
            self.err('} outside a data definition')
        d = self._dat
        d.type = DEND
        self._ps = PXXX
        self._data(d)

    def _dbgfile_rec(self, rec: il.DbgFile) -> None:
        self._expect_top()
        if not il.is_quoted(rec.name):
            self.err(f'invalid string literal {rec.name!r}')
        self._dbgfile(rec.name)

    #

    def feed(self, rec: il.Record) -> None:
        self._ctx.lnum = rec.loc
        if (read := self._readers.get(type(rec))) is not None:
            read(self, rec)
            return
        # (a record of a subclass. By frequency: instructions and block structure first)
        match rec:
            case il.Ins():
                self._ins(rec)
            case il.Call():
                self._call(rec)
            case il.Label():
                self._label(rec)
            case il.Jnz():
                self._jnz(rec)
            case il.Jmp():
                self._jmp(rec)
            case il.Phi():
                self._phi(rec)
            case il.Comment():
                self._comment(rec)
            case il.Ret():
                self._ret(rec)
            case il.Blit():
                self._blit(rec)
            case il.DbgLoc():
                self._dbgloc(rec)
            case il.Hlt():
                self._hlt(rec)
            case il.FuncBegin():
                self._func_begin(rec)
            case il.FuncEnd():
                self._func_end(rec)
            case il.DataBegin():
                self._data_begin(rec)
            case il.DataItem():
                self._data_item(rec)
            case il.DataEnd():
                self._data_end(rec)
            case il.TypeDef():
                self._typedef(rec)
            case il.DbgFile():
                self._dbgfile_rec(rec)
            case _:
                raise TypeError(rec)

    def feed_all(self, records: ta.Iterable[il.Record]) -> None:
        ctx = self._ctx
        reader = self._readers.get
        for rec in records:
            if (read := reader(type(rec))) is not None:
                ctx.lnum = rec.loc
                read(self, rec)
            else:
                self.feed(rec)

    def parse(self, f: ta.TextIO, path: str) -> None:
        """Feed the text parser's records as they are read."""

        _Parser(self.feed).parse(f, path)

    def close(self) -> None:
        """Release the current graph when this builder owns its functions, including a partially read one."""

        if self._curf.blks:
            cfg.free_fn(self._curf)


##


def parse(
        ctx: Context,
        f: ta.TextIO,
        path: str,
        dbgfile: ta.Callable[[str], None],
        data: ta.Callable[[Dat], None],
        func: ta.Callable[[Fn], None],
) -> None:
    Builder(ctx, path, dbgfile=dbgfile, data=data, func=func).parse(f, path)


def parse_records(f: ta.TextIO, path: str = '-') -> list[il.Record]:
    """IL text to its records, without building anything (no Context)."""

    out: list[il.Record] = []
    _Parser(out.append).parse(f, path)
    return out


##
# Printers (qbe printcon/printref/printfn).


def print_con(ctx: Context, c: Con, f: ta.TextIO) -> None:
    if c.type == CUNDEF:
        pass
    elif c.type == CADDR:
        if c.sym.type & SEXT:
            f.write('extern ')
        if c.sym.type & STHR:
            f.write('thread ')
        f.write(f'${str_(ctx, c.sym.id)}')
        if c.bits:
            f.write(f'{c.bits:+}')
    elif c.type == CBITS:
        if c.flt == 1:
            f.write(f's_{bits_to_f32(c.bits):f}')
        elif c.flt == 2:
            f.write(f'd_{bits_to_f64(c.bits):f}')
        else:
            f.write(str(c.bits))


def print_ref(ctx: Context, r: Ref, fn: Fn, f: ta.TextIO) -> None:
    t = rtype(r)
    if t == RTMP:
        if r.val < TMP0:
            f.write(f'R{r.val}')
        else:
            f.write(f'%{fn.tmp[r.val].name}')
    elif t == RCON:
        if req(r, UNDEF):
            f.write('UNDEF')
        else:
            print_con(ctx, fn.con[r.val], f)
    elif t == RSLOT:
        f.write(f'S{rsval(r)}')
    elif t == RCALL:
        f.write(f'{r.val:04x}')
    elif t == RTYPE:
        f.write(f':{ctx.typ[r.val].name}')
    elif t == RMEM:
        first = True
        m = fn.mem[r.val]
        f.write('[')
        if m.offset.type != CUNDEF:
            print_con(ctx, m.offset, f)
            first = False
        if not req(m.base, R):
            if not first:
                f.write(' + ')
            print_ref(ctx, m.base, fn, f)
            first = False
        if not req(m.index, R):
            if not first:
                f.write(' + ')
            f.write(f'{m.scale} * ')
            print_ref(ctx, m.index, fn, f)
        f.write(']')
    elif t == RINT:
        f.write(str(rsval(r)))
    elif t == -1:
        f.write('R')


_KTOC = 'wlsd'

# ops whose class letter is printed when they have no result
_CLS_SUFFIX_OPS = (
    O.arg,
    O.swap,
    O.xcmp,
    O.acmp,
    O.acmn,
    O.afcmp,
    O.xtest,
    O.xdiv,
    O.xidiv,
)


def print_fn(ctx: Context, fn: Fn, f: ta.TextIO) -> None:
    f.write(f'function ${fn.name}() {{\n')
    for b in cfg.iter_blks(fn):
        f.write(f'@{b.name}\n')
        p = b.phi
        while p is not None:
            f.write('\t')
            print_ref(ctx, p.to, fn, f)
            f.write(f' ={_KTOC[p.cls]} phi ')
            check(p.narg > 0)
            for n in range(p.narg):
                f.write(f'@{p.blk[n].name} ')
                print_ref(ctx, p.arg[n], fn, f)
                if n == p.narg - 1:
                    f.write('\n')
                else:
                    f.write(', ')
            p = p.link
        for i in b.ins:
            f.write('\t')
            if not req(i.to, R):
                print_ref(ctx, i.to, fn, f)
                f.write(f' ={_KTOC[i.cls]} ')
            check(bool(optab[i.op].name))
            f.write(optab[i.op].name)
            if req(i.to, R) and i.op in _CLS_SUFFIX_OPS:
                f.write(_KTOC[i.cls])
            if not req(i.arg[0], R):
                f.write(' ')
                print_ref(ctx, i.arg[0], fn, f)
            if not req(i.arg[1], R):
                f.write(', ')
                print_ref(ctx, i.arg[1], fn, f)
            f.write('\n')
        jt = b.jmp.type
        if is_ret(jt):
            f.write(f'\t{J(jt).name}')
            if jt != J.ret0 or not req(b.jmp.arg, R):
                f.write(' ')
                print_ref(ctx, b.jmp.arg, fn, f)
            if jt == J.retc:
                f.write(f', :{ctx.typ[fn.retty].name}')
            f.write('\n')
        elif jt == J.hlt:
            f.write('\thlt\n')
        elif jt == J.jmp:
            if b.s1 is not b.link:
                f.write(f'\tjmp @{nn(b.s1).name}\n')
        else:
            f.write(f'\t{J(jt).name} ')
            if not req(b.jmp.arg, R):  # (jnz, and its kin after selection: jz, jnzl, jzl)
                print_ref(ctx, b.jmp.arg, fn, f)
                f.write(', ')
            check(b.s1 is not None and b.s2 is not None)
            f.write(f'@{nn(b.s1).name}, @{nn(b.s2).name}\n')
    f.write('}\n')
