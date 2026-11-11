"""
The IL lexer, parser, typechecker, and textual printer — the translation of qbe's ``parse.c``.

The lexer is a character-level scanner over the whole input held in memory (C reads a FILE*); keyword recognition
uses a plain dict where C uses an offline-computed perfect hash (identical observable behavior). Tokens share their
numeric space with the public ops, exactly like C: op keywords lex to their ``O`` value, and the parser-only tokens
start at ``NPUBOP``.
"""
import dataclasses as dc
import re
import typing as ta

from . import cfg
from . import util
from .bits import MASK64
from .bits import wrap64
from .check import QbeParseError
from .check import check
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
from .types import KS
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
from .types import Typ
from .types import bits_to_f32
from .types import bits_to_f64
from .types import f32_to_bits
from .types import f64_to_bits
from .types import req
from .types import rsval
from .types import rtype
from .util import clsmerge
from .util import idup
from .util import intern
from .util import new_con
from .util import new_tmp
from .util import str_


##
# Sub-word and aggregate classes (qbe parse.c local enum; Ksb matches Oarg/Opar/Jret).


KSB = 4
KUB = 5
KSH = 6
KUH = 7
KC = 8
K0 = 9


##
# Parser states.


PXXX = 0
PLBL = 1
PPHI = 2
PINS = 3
PEND = 4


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
            kw[name] = i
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


##
# Lexer state.


@dc.dataclass(slots=True)
class _TokVal:
    chr: str = ''
    fltd: float = 0.0
    flts: float = 0.0
    num: int = 0
    str: str = ''


tokval = _TokVal()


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


##
# Parser state.


_ALPHA_REST = re.compile(r'[A-Za-z$._0-9]*')  # what the C lexer's loop accepts after a token's first character
_INT_PAT = re.compile(r'-?[0-9]+')
_WS_PAT = re.compile(r'[ \t]*')


##
# Parser


def _isdigit(c: str) -> bool:
    return '0' <= c <= '9'


def _isalpha(c: str) -> bool:
    return ('a' <= c <= 'z') or ('A' <= c <= 'Z')


class _Parser:
    def __init__(
            self,
            inpath: str,
            set_inpath: ta.Callable[[str], None] | None = None,
            set_lnum: ta.Callable[[int], None] | None = None,
    ) -> None:
        super().__init__()

        self._inpath = inpath
        self._set_inpath = set_inpath
        self._set_lnum = set_lnum

        # Lexer state.
        self._inf: str = ''
        self._pos: int = 0
        self._thead: int = TXXX
        self._lnum: int = 0

        # Parser state (qbe parse.c statics).
        self.curf: Fn = Fn()
        self._tmph: dict[str, int] = {}
        self._plink: Phi | None = None  # phi whose .link is the append slot; None -> curb.phi
        self.curb: Blk | None = None
        self._blink: Blk | None = None  # block whose .link is the append slot; None -> curf.start
        self._blkh: dict[str, Blk] = {}
        self._nblk: int = 0
        self._rcls: int = 0

        # comments read before the current function's first block (options['comments']): they go to that block
        self._pending_comments: list[str] = []

    #

    def err(self, msg: str) -> ta.NoReturn:
        raise QbeParseError(f'qbe:{self._inpath}:{self._lnum}: {msg}')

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

    def _bump_lnum(self) -> None:
        self._lnum += 1
        if (set_lnum := self._set_lnum) is not None:
            set_lnum(self._lnum)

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
                tokval.str = ''.join(cs)
                return t
            esc = c == '\\' and not esc

    def _lex_alpha(self, t: int, c: str) -> int:
        if not _isalpha(c) and c != '.' and c != '_':
            self.err(f'invalid character {c!r} ({ord(c) if c else -1})')
        # (c was consumed by _getc: the rest of the token is matched in one step - the same characters, one call)
        m = nn(_ALPHA_REST.match(self._inf, self._pos))  # (a `*` pattern always matches)
        tokval.str = c + m.group(0)
        self._pos = m.end()
        if t != TXXX:
            return t
        t = _KWMAP.get(tokval.str, TXXX)
        if t == TXXX:
            self.err(f'unknown keyword {tokval.str}')
        return t

    def _lex(self) -> int:
        self._pos = nn(_WS_PAT.match(self._inf, self._pos)).end()  # (a `*` pattern always matches)
        c = self._getc()
        tokval.chr = c
        if c == '':
            return TEOF
        if (t := _SIMPLE_TOKS.get(c)) is not None:
            return t
        if c == 's' and (f := self._scan_flt()) is not None:
            tokval.flts = f
            return TFLTS
        if c == 'd' and (f := self._scan_flt()) is not None:
            tokval.fltd = f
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
            if util.options['comments']:
                self._keep_comment(''.join(text).strip())
            self._bump_lnum()
            return TNL
        elif c == '\n':
            self._bump_lnum()
            return TNL
        if t == TXXX:
            if _isdigit(c) or c == '-':
                self._ungetc(c)
                tokval.num = self._getint()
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

    def _tmpref(self) -> Ref:
        t = self._tmph.get(tokval.str)
        if t is not None:
            return TMP(t)
        t = self.curf.ntmp
        self._tmph[tokval.str] = t
        new_tmp(None, KX, self.curf)
        self.curf.tmp[t].name = tokval.str
        return TMP(t)

    def _parseref(self) -> Ref:
        c = Con()
        tok = self._next()
        if tok == TTMP:
            return self._tmpref()
        if tok == TINT:
            c.type = CBITS
            c.bits = tokval.num
        elif tok == TFLTS:
            c.type = CBITS
            c.bits = f32_to_bits(tokval.flts)
            c.flt = 1
        elif tok == TFLTD:
            c.type = CBITS
            c.bits = wrap64(f64_to_bits(tokval.fltd))
            c.flt = 2
        else:
            while True:
                if tok == TEXTERN:
                    c.sym.type |= SEXT
                elif tok == TTHREAD:
                    c.sym.type |= STHR
                else:
                    break
                tok = self._next()
            if tok != TGLO:
                return R
            c.type = CADDR
            c.sym.id = intern(tokval.str)
        return new_con(c, self.curf)

    def _findtyp(self, i: int) -> int:
        while i > 0:
            i -= 1
            if tokval.str == util.typ[i].name:
                return i
        return self.err(f'undefined type :{tokval.str}')

    def _parsecls(self) -> tuple[int, int]:
        """Parse a class specifier; returns (k, type-index) — the index is only meaningful for KC."""

        t = self._next()
        if t == TTYP:
            return KC, self._findtyp(len(util.typ))
        if t == TSB:
            return KSB, 0
        if t == TUB:
            return KUB, 0
        if t == TSH:
            return KSH, 0
        if t == TUH:
            return KUH, 0
        if t == TW:
            return KW, 0
        if t == TL:
            return KL, 0
        if t == TS:
            return KS, 0
        if t == TD:
            return KD, 0
        return self.err('invalid class specifier')

    def _parserefl(self, arg: bool) -> bool:
        hasenv = False
        vararg = False
        self.expect(TLPAREN)
        while self._peek() != TRPAREN:
            if util.curi >= NINS:
                self.err('too many instructions')
            if not arg and vararg:
                self.err("no parameters allowed after '...'")
            t = self._peek()
            env = False
            k = KW
            ty = 0
            if t == TDOTS:
                if vararg:
                    self.err("only one '...' allowed")
                vararg = True
                if arg:
                    util.insb[util.curi] = Ins(O.argv, 0, R, [R, R])
                    util.curi += 1
                self._next()
            else:
                if t == TENV:
                    if hasenv:
                        self.err('only one environment allowed')
                    hasenv = True
                    env = True
                    self._next()
                    k = KL
                else:
                    k, ty = self._parsecls()
                r = self._parseref()
                if req(r, R):
                    self.err('invalid argument')
                if not arg and rtype(r) != RTMP:
                    self.err('invalid function parameter')
                if env:
                    if arg:
                        i = Ins(O.arge, k, R, [r, R])
                    else:
                        i = Ins(O.pare, k, r, [R, R])
                elif k == KC:
                    if arg:
                        i = Ins(O.argc, KL, R, [TYPE(ty), r])
                    else:
                        i = Ins(O.parc, KL, r, [TYPE(ty), R])
                elif k >= KSB:
                    if arg:
                        i = Ins(O.argsb + (k - KSB), KW, R, [r, R])
                    else:
                        i = Ins(O.parsb + (k - KSB), KW, r, [R, R])
                else:
                    if arg:
                        i = Ins(O.arg, k, R, [r, R])
                    else:
                        i = Ins(O.par, k, r, [R, R])
                util.insb[util.curi] = i
                util.curi += 1
            if self._peek() == TRPAREN:
                break
            self.expect(TCOMMA)
        self.expect(TRPAREN)
        return vararg

    def _keep_comment(self, text: str) -> None:
        if self.curb is not None:
            self.curb.comments.append(text)
        else:
            self._pending_comments.append(text)

    def _findblk(self) -> Blk:
        b = self._blkh.get(tokval.str)
        if b is None:
            b = cfg.new_blk()
            b.id = self._nblk
            self._nblk += 1
            b.name = tokval.str
            self._blkh[tokval.str] = b
        return b

    def _append_blk(self, b: Blk) -> None:
        if self._blink is None:
            self.curf.start = b
        else:
            self._blink.link = b

    def _append_phi(self, p: Phi) -> None:
        if self._plink is None:
            nn(self.curb).phi = p
        else:
            self._plink.link = p
        self._plink = p

    def _closeblk(self) -> None:
        idup(nn(self.curb), util.insb[0:util.curi])
        self._blink = self.curb
        util.curi = 0

    def _ins_tail(self, op: int, k: int, r: Ref, arg0: Ref, arg1: Ref) -> int:
        # the Ins: label of qbe's parseline
        if util.curi >= NINS:
            self.err('too many instructions')
        util.insb[util.curi] = Ins(op, k, r, [arg0, arg1])
        util.curi += 1
        return PINS

    def _parseline(self, ps: int) -> int:
        arg: list[Ref] = [R] * NPRED
        blk: list[Blk | None] = [None] * NPRED
        t = self._nextnl()
        if ps == PLBL and t not in (TLBL, TRBRACE):
            self.err('label or } expected')

        r = R
        k = KW
        ty = 0

        if t == TTMP:
            r = self._tmpref()
            self.expect(TEQ)
            k, ty = self._parsecls()
            op = self._next()
        elif t == TRBRACE:
            return PEND
        elif t == TLBL:
            b = self._findblk()
            if self.curb is not None and self.curb.jmp.type == J.xxx:
                self._closeblk()
                self.curb.jmp.type = J.jmp
                self.curb.s1 = b
            if b.jmp.type != J.xxx:
                self.err(f'multiple definitions of block @{b.name}')
            self._append_blk(b)
            self.curb = b
            if self._pending_comments:
                b.comments += self._pending_comments
                self._pending_comments.clear()
            self._plink = None
            self.expect(TNL)
            return PPHI
        elif t == TRET:
            cb = nn(self.curb)
            cb.jmp.type = J.retw + self._rcls
            if self._peek() == TNL:
                cb.jmp.type = J.ret0
            elif self._rcls != K0:
                r = self._parseref()
                if req(r, R):
                    self.err('invalid return value')
                cb.jmp.arg = r
            self.expect(TNL)
            self._closeblk()
            return PLBL
        elif t in (TJMP, TJNZ):
            cb = nn(self.curb)
            if t == TJMP:
                cb.jmp.type = J.jmp
            else:
                cb.jmp.type = J.jnz
                r = self._parseref()
                if req(r, R):
                    self.err('invalid argument for jnz jump')
                cb.jmp.arg = r
                self.expect(TCOMMA)
            self.expect(TLBL)
            cb.s1 = self._findblk()
            if cb.jmp.type != J.jmp:
                self.expect(TCOMMA)
                self.expect(TLBL)
                cb.s2 = self._findblk()
            if cb.s1 is self.curf.start or cb.s2 is self.curf.start:
                self.err('invalid jump to the start block')
            self.expect(TNL)
            self._closeblk()
            return PLBL
        elif t == THLT:
            nn(self.curb).jmp.type = J.hlt
            self.expect(TNL)
            self._closeblk()
            return PLBL
        elif t == O.dbgloc:
            self.expect(TINT)
            a0 = INT(tokval.num)
            if a0.val != tokval.num:
                self.err('line number too big')
            if self._peek() == TCOMMA:
                self._next()
                self.expect(TINT)
                a1 = INT(tokval.num)
                if a1.val != tokval.num:
                    self.err('column number too big')
            else:
                a1 = INT(0)
            return self._ins_tail(t, KW, R, a0, a1)
        elif is_store(t) or t in (TBLIT, TCALL, O.vastart):
            # operations without result
            r = R
            k = KW
            op = t
        else:
            self.err('label, instruction or jump expected')

        if op == TCALL:
            self.curf.leaf = False
            arg[0] = self._parseref()
            self._parserefl(True)
            self.expect(TNL)
            a1 = R
            if k == KC:
                k = KL
                a1 = TYPE(ty)
            if k >= KSB:
                k = KW
            return self._ins_tail(O.call, k, r, arg[0], a1)

        if op == TLOADW:
            op = O.loadsw
        if TLOADL <= op <= TLOADD:
            op = O.load
        if op in (TALLOC1, TALLOC2):
            op = O.alloc4
        if op == O.vastart and not self.curf.vararg:
            self.err('cannot use vastart in non-variadic function')
        if k >= KSB:
            self.err('size class must be w, l, s, or d')

        i = 0
        if self._peek() != TNL:
            while True:
                if i == NPRED:
                    self.err('too many arguments')
                if op == TPHI:
                    self.expect(TLBL)
                    blk[i] = self._findblk()
                arg[i] = self._parseref()
                if req(arg[i], R):
                    self.err('invalid instruction argument')
                i += 1
                t = self._peek()
                if t == TNL:
                    break
                if t != TCOMMA:
                    self.err(', or end of line expected')
                self._next()
        self._next()

        if op == TPHI:
            if ps != PPHI or self.curb is self.curf.start:
                self.err('unexpected phi instruction')
            phi = Phi(
                to=r,
                cls=k,
                arg=arg[:i],
                blk=[nn(blk[n]) for n in range(i)],
            )
            self._append_phi(phi)
            return PPHI

        if op == TBLIT:
            if util.curi >= NINS - 1:
                self.err('too many instructions')
            util.insb[util.curi] = Ins(O.blit0, 0, R, [arg[0], arg[1]])
            util.curi += 1
            if rtype(arg[2]) != RCON:
                self.err('blit size must be constant')
            c = self.curf.con[arg[2].val]
            rr = INT(c.bits)
            if c.type != CBITS or rsval(rr) < 0 or rsval(rr) != c.bits:
                self.err('invalid blit size')
            util.insb[util.curi] = Ins(O.blit1, 0, R, [rr, R])
            util.curi += 1
            return PINS

        if op >= NPUBOP:
            self.err('invalid instruction')
        return self._ins_tail(op, k, r, arg[0], arg[1])

    def usecheck(self, r: Ref, k: int, fn: Fn) -> bool:
        return rtype(r) != RTMP or fn.tmp[r.val].cls == k or (fn.tmp[r.val].cls == KL and k == KW)

    def typecheck(self, fn: Fn) -> None:
        cfg.fill_preds(fn)
        pb = BSet(fn.nblk)
        ppb = BSet(fn.nblk)
        for b in cfg.iter_blks(fn):
            p = b.phi
            while p is not None:
                fn.tmp[p.to.val].cls = p.cls
                p = p.link
            for i in b.ins:
                if rtype(i.to) == RTMP:
                    t = fn.tmp[i.to.val]
                    t.cls, bad = clsmerge(t.cls, i.cls)
                    if bad:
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
                for n in range(2):
                    k = optab[i.op].argcls[n][i.cls]
                    rr = i.arg[n]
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

    def _parsefn(self, lnk: Lnk) -> Fn:
        # Library use: qbe's err() exits, so its per-function tables are only cleared on success; here err() raises, and
        # a caller that carries on would find the failed function's blocks and temps still defined. Start every function
        # clean.
        self._blkh.clear()
        self._tmph.clear()

        # the cast stops mypy from narrowing the global to None across the _parseline calls below
        self.curb = ta.cast('Blk | None', None)
        self._nblk = 0
        util.curi = 0
        self.curf = Fn()
        for i in range(TMP0):
            if util.T.fpr0 <= i < util.T.fpr0 + util.T.nfpr:
                new_tmp(None, KD, self.curf)
            else:
                new_tmp(None, KL, self.curf)
        self.curf.con.append(Con(type=CBITS, bits=0xDEADDEAD))  # UNDEF
        self.curf.con.append(Con(type=CBITS, bits=0))
        self.curf.lnk = dc.replace(lnk)
        self.curf.leaf = True
        self._blink = None
        self.curf.retty = KX
        if self._peek() != TGLO:
            self._rcls, ty = self._parsecls()
            if self._rcls == KC:
                self.curf.retty = ty
        else:
            self._rcls = K0
        if self._next() != TGLO:
            self.err('function name expected')
        self.curf.name = tokval.str
        self.curf.vararg = self._parserefl(False)
        if self._nextnl() != TLBRACE:
            self.err('function body must start with {')
        ps = PLBL
        while True:
            ps = self._parseline(ps)
            if ps == PEND:
                break
        if self.curb is None:
            self.err('empty function')
        if self.curb.jmp.type == J.xxx:
            self.err('last block misses jump')
        self.curf.mem = []
        self.curf.nblk = self._nblk
        self.curf.rpo = []
        self._blkh.clear()
        self._tmph.clear()
        self.typecheck(self.curf)
        return self.curf

    def _parsefields(self, fld: list[Field], ty: Typ, t: int) -> None:
        n = 0
        sz = 0
        al = ty.align
        while t != TRBRACE:
            ty1_idx = -1
            if t == TD:
                type_, s, a = FD, 8, 3
            elif t == TL:
                type_, s, a = FL, 8, 3
            elif t == TS:
                type_, s, a = FS, 4, 2
            elif t == TW:
                type_, s, a = FW, 4, 2
            elif t == TH:
                type_, s, a = FH, 2, 1
            elif t == TB:
                type_, s, a = FB, 1, 0
            elif t == TTYP:
                type_ = FTYP
                ty1_idx = self._findtyp(len(util.typ) - 1)
                ty1 = util.typ[ty1_idx]
                s = ty1.size
                a = ty1.align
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
            t = self._nextnl()
            if t == TINT:
                c = tokval.num
                t = self._nextnl()
            else:
                c = 1
            sz += a + c * s
            if type_ == FTYP:
                s = ty1_idx
            while c > 0 and n < NFIELD:
                fld.append(Field(type_, s))
                c -= 1
                n += 1
            if t != TCOMMA:
                break
            t = self._nextnl()
        if t != TRBRACE:
            self.err(', or } expected')
        fld.append(Field(FEND, 0))
        a = 1 << al
        if sz < ty.size:
            sz = ty.size
        ty.size = (sz + a - 1) & -a
        ty.align = al

    def _parsetyp(self) -> None:
        # be careful if extending the syntax to handle nested types: any reference to typ[] might be invalidated!
        ty = Typ()
        util.typ.append(ty)
        ty.isdark = False
        ty.isunion = False
        ty.align = -1
        ty.size = 0
        if self._nextnl() != TTYP or self._nextnl() != TEQ:
            self.err('type name and then = expected')
        ty.name = tokval.str
        t = self._nextnl()
        if t == TALIGN:
            if self._nextnl() != TINT:
                self.err('alignment expected')
            al = 0
            v = tokval.num
            while True:
                # C: for (al=0; tokval.num /= 2; al++) — truncating division
                v = -((-v) // 2) if v < 0 else v // 2
                if not v:
                    break
                al += 1
            ty.align = al
            t = self._nextnl()
        if t != TLBRACE:
            self.err('type body must start with {')
        t = self._nextnl()
        if t == TINT:
            ty.isdark = True
            ty.size = tokval.num
            if ty.align == -1:
                self.err('dark types need alignment')
            if self._nextnl() != TRBRACE:
                self.err('} expected')
            return
        if t == TLBRACE:
            ty.isunion = True
            while True:
                if t != TLBRACE:
                    self.err('invalid union member')
                variant: list[Field] = []
                ty.fields.append(variant)
                self._parsefields(variant, ty, self._nextnl())
                t = self._nextnl()
                if t == TRBRACE:
                    break
        else:
            variant = []
            ty.fields.append(variant)
            self._parsefields(variant, ty, t)

    def _parsedatref(self, d: Dat) -> None:
        d.isref = True
        d.ref_name = tokval.str
        d.ref_off = 0
        t = self._peek()
        if t == TPLUS:
            self._next()
            if self._next() != TINT:
                self.err('invalid token after offset in ref')
            d.ref_off = tokval.num

    def _parsedatstr(self, d: Dat) -> None:
        d.isstr = True
        d.str_ = tokval.str

    def _parsedat(self, cb: ta.Callable[[Dat], None], lnk: Lnk) -> None:
        if self._nextnl() != TGLO or self._nextnl() != TEQ:
            self.err('data name, then = expected')
        name = tokval.str
        t = self._nextnl()
        lnk.align = 8
        if t == TALIGN:
            if self._nextnl() != TINT:
                self.err('alignment expected')
            if tokval.num <= 0 or tokval.num > 127 or (tokval.num & (tokval.num - 1)) != 0:
                self.err('invalid alignment')
            lnk.align = tokval.num
            t = self._nextnl()
        d = Dat()
        d.type = DSTART
        d.name = name
        d.lnk = lnk
        cb(d)

        if t != TLBRACE:
            self.err('expected data contents in { .. }')
        while True:
            t = self._nextnl()
            if t == TRBRACE:
                break
            if t == TL:
                d.type = DL
            elif t == TW:
                d.type = DW
            elif t == TH:
                d.type = DH
            elif t == TB:
                d.type = DB
            elif t == TS:
                d.type = DW
            elif t == TD:
                d.type = DL
            elif t == TZ:
                d.type = DZ
            else:
                self.err(f'invalid size specifier {tokval.chr!r} in data')
            t = self._nextnl()
            while True:
                d.isstr = False
                d.isref = False
                d.num = 0
                d.str_ = ''
                d.ref_name = ''
                d.ref_off = 0
                if t == TFLTS:
                    d.num = f32_to_bits(tokval.flts)
                elif t == TFLTD:
                    d.num = wrap64(f64_to_bits(tokval.fltd))
                elif t == TINT:
                    d.num = tokval.num
                elif t == TGLO:
                    self._parsedatref(d)
                elif t == TSTR:
                    self._parsedatstr(d)
                else:
                    self.err('constant literal expected')
                cb(d)
                t = self._nextnl()
                if t not in (TINT, TFLTS, TFLTD, TSTR, TGLO):
                    break
            if t == TRBRACE:
                break
            if t != TCOMMA:
                self.err(', or } expected')
        d.type = DEND
        cb(d)

    def _parselnk(self, lnk: Lnk) -> int:
        haslnk = False
        while True:
            t = self._nextnl()
            if t == TEXPORT:
                lnk.export = True
            elif t == TTHREAD:
                lnk.thread = True
            elif t == TCOMMON:
                lnk.common = True
            elif t == TSECTION:
                if lnk.sec is not None:
                    self.err('only one section allowed')
                if self._next() != TSTR:
                    self.err('section "name" expected')
                lnk.sec = tokval.str
                if self._peek() == TSTR:
                    self._next()
                    lnk.secf = tokval.str
            else:
                if t == TFUNC and lnk.thread:
                    self.err('only data may have thread linkage')
                if haslnk and t not in (TDATA, TFUNC):
                    self.err('only data and function have linkage')
                return t
            haslnk = True

    def parse(
            self,
            f: ta.TextIO,
            path: str,
            dbgfile: ta.Callable[[str], None],
            data: ta.Callable[[Dat], None],
            func: ta.Callable[[Fn], None],
    ) -> None:
        self._inf = f.read()
        self._pos = 0
        self._inpath = path
        if (set_inpath := self._set_inpath) is not None:
            set_inpath(path)
        self._lnum = 1
        if (set_lnum := self._set_lnum) is not None:
            set_lnum(1)
        self._thead = TXXX
        util.typ.clear()
        while True:
            lnk = Lnk()
            t = self._parselnk(lnk)
            if t == TDBGFILE:
                self.expect(TSTR)
                dbgfile(tokval.str)
            elif t == TFUNC:
                lnk.align = 16
                func(self._parsefn(lnk))
            elif t == TDATA:
                self._parsedat(data, lnk)
            elif t == TTYPE:
                self._parsetyp()
            elif t == TEOF:
                return
            else:
                self.err('top-level definition expected')


def parse(
        f: ta.TextIO,
        path: str,
        dbgfile: ta.Callable[[str], None],
        data: ta.Callable[[Dat], None],
        func: ta.Callable[[Fn], None],
        set_inpath: ta.Callable[[str], None] | None = None,
        set_lnum: ta.Callable[[int], None] | None = None,
) -> None:
    if set_inpath is None:
        from .check import set_inpath
    if set_lnum is None:
        from .check import set_lnum
    _Parser(
        path,
        set_inpath,
        set_lnum,
    ).parse(
        f,
        path,
        dbgfile,
        data,
        func,
    )


##
# Printers (qbe printcon/printref/printfn).


def print_con(c: Con, f: ta.TextIO) -> None:
    if c.type == CUNDEF:
        pass
    elif c.type == CADDR:
        if c.sym.type & SEXT:
            f.write('extern ')
        if c.sym.type & STHR:
            f.write('thread ')
        f.write(f'${str_(c.sym.id)}')
        if c.bits:
            f.write(f'{c.bits:+}')
    elif c.type == CBITS:
        if c.flt == 1:
            f.write(f's_{bits_to_f32(c.bits):f}')
        elif c.flt == 2:
            f.write(f'd_{bits_to_f64(c.bits):f}')
        else:
            f.write(str(c.bits))


def print_ref(r: Ref, fn: Fn, f: ta.TextIO) -> None:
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
            print_con(fn.con[r.val], f)
    elif t == RSLOT:
        f.write(f'S{rsval(r)}')
    elif t == RCALL:
        f.write(f'{r.val:04x}')
    elif t == RTYPE:
        f.write(f':{util.typ[r.val].name}')
    elif t == RMEM:
        first = True
        m = fn.mem[r.val]
        f.write('[')
        if m.offset.type != CUNDEF:
            print_con(m.offset, f)
            first = False
        if not req(m.base, R):
            if not first:
                f.write(' + ')
            print_ref(m.base, fn, f)
            first = False
        if not req(m.index, R):
            if not first:
                f.write(' + ')
            f.write(f'{m.scale} * ')
            print_ref(m.index, fn, f)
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


def print_fn(fn: Fn, f: ta.TextIO) -> None:
    f.write(f'function ${fn.name}() {{\n')
    for b in cfg.iter_blks(fn):
        f.write(f'@{b.name}\n')
        p = b.phi
        while p is not None:
            f.write('\t')
            print_ref(p.to, fn, f)
            f.write(f' ={_KTOC[p.cls]} phi ')
            check(p.narg > 0)
            for n in range(p.narg):
                f.write(f'@{p.blk[n].name} ')
                print_ref(p.arg[n], fn, f)
                if n == p.narg - 1:
                    f.write('\n')
                else:
                    f.write(', ')
            p = p.link
        for i in b.ins:
            f.write('\t')
            if not req(i.to, R):
                print_ref(i.to, fn, f)
                f.write(f' ={_KTOC[i.cls]} ')
            check(bool(optab[i.op].name))
            f.write(optab[i.op].name)
            if req(i.to, R) and i.op in _CLS_SUFFIX_OPS:
                f.write(_KTOC[i.cls])
            if not req(i.arg[0], R):
                f.write(' ')
                print_ref(i.arg[0], fn, f)
            if not req(i.arg[1], R):
                f.write(', ')
                print_ref(i.arg[1], fn, f)
            f.write('\n')
        jt = b.jmp.type
        if is_ret(jt):
            f.write(f'\t{J(jt).name}')
            if jt != J.ret0 or not req(b.jmp.arg, R):
                f.write(' ')
                print_ref(b.jmp.arg, fn, f)
            if jt == J.retc:
                f.write(f', :{util.typ[fn.retty].name}')
            f.write('\n')
        elif jt == J.hlt:
            f.write('\thlt\n')
        elif jt == J.jmp:
            if b.s1 is not b.link:
                f.write(f'\tjmp @{nn(b.s1).name}\n')
        else:
            f.write(f'\t{J(jt).name} ')
            if jt == J.jnz:
                print_ref(b.jmp.arg, fn, f)
                f.write(', ')
            check(b.s1 is not None and b.s2 is not None)
            f.write(f'@{nn(b.s1).name}, @{nn(b.s2).name}\n')
    f.write('}\n')
