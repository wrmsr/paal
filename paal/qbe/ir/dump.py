"""
Textual IR printers - the dump half of qbe's ``parse.c`` (``printcon``, ``printref``, ``printfn``).

Kept separate from ``parse.py`` and ``build.py`` so every pass can print a function for ``-d`` dumps without pulling in
the IL lexer, parser, or builder (and without circular imports).
"""
import sys
import typing as ta

from .check import check
from .check import nn
from .ops import J
from .ops import O
from .ops import is_ret
from .ops import optab
from .options import EMPTY_DEBUG
from .options import DebugFlags
from .strings import StringTable
from .types import CADDR
from .types import CBITS
from .types import CUNDEF
from .types import RCALL
from .types import RCON
from .types import RINT
from .types import RMEM
from .types import RSLOT
from .types import RTMP
from .types import RTYPE
from .types import SEXT
from .types import STHR
from .types import TMP0
from .types import UNDEF
from .types import BSet
from .types import Con
from .types import Fn
from .types import R
from .types import Ref
from .types import Tmp
from .types import Typ
from .types import bits_to_f32
from .types import bits_to_f64
from .types import ref_val
from .types import req
from .types import rsval
from .types import rtype
from .util import dumpts


##


def print_con(c: Con, f: ta.TextIO, *, strings: StringTable) -> None:
    if c.type == CUNDEF:
        pass

    elif c.type == CADDR:
        if c.sym.type & SEXT:
            f.write('extern ')
        if c.sym.type & STHR:
            f.write('thread ')
        f.write(f'${strings.str_(c.sym.id)}')
        if c.bits:
            f.write(f'{c.bits:+}')

    elif c.type == CBITS:
        if c.flt == 1:
            f.write(f's_{bits_to_f32(c.bits):f}')

        elif c.flt == 2:
            f.write(f'd_{bits_to_f64(c.bits):f}')

        else:
            f.write(str(c.bits))


def print_ref(
        r: Ref,
        fn: Fn,
        f: ta.TextIO,
        *,
        strings: StringTable,
        types: ta.Sequence[Typ] = (),
) -> None:
    t = rtype(r)
    if t == RTMP:
        if ref_val(r) < TMP0:
            f.write(f'R{ref_val(r)}')
        else:
            f.write(f'%{fn.tmp[ref_val(r)].name}')

    elif t == RCON:
        if req(r, UNDEF):
            f.write('UNDEF')
        else:
            print_con(fn.con[ref_val(r)], f, strings=strings)

    elif t == RSLOT:
        f.write(f'S{rsval(r)}')

    elif t == RCALL:
        f.write(f'{ref_val(r):04x}')

    elif t == RTYPE:
        f.write(f':{types[ref_val(r)].name}')

    elif t == RMEM:
        first = True
        m = fn.mem[ref_val(r)]
        f.write('[')
        if m.offset.type != CUNDEF:
            print_con(m.offset, f, strings=strings)
            first = False

        if not req(m.base, R):
            if not first:
                f.write(' + ')
            print_ref(m.base, fn, f, strings=strings, types=types)
            first = False

        if not req(m.index, R):
            if not first:
                f.write(' + ')
            f.write(f'{m.scale} * ')
            print_ref(m.index, fn, f, strings=strings, types=types)

        f.write(']')

    elif t == RINT:
        f.write(str(rsval(r)))

    elif t == -1:
        f.write('R')


_KTOC = 'wlsd???v'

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


def print_fn(
        fn: Fn,
        f: ta.TextIO,
        *,
        strings: StringTable,
        types: ta.Sequence[Typ] = (),
) -> None:
    f.write(f'function ${fn.name}() {{\n')
    b = fn.start
    while b is not None:
        f.write(f'@{b.name}\n')
        p = b.phi
        while p is not None:
            f.write('\t')
            print_ref(p.to, fn, f, strings=strings, types=types)
            f.write(f' ={_KTOC[p.cls]} phi ')
            check(p.narg > 0)
            for n in range(p.narg):
                f.write(f'@{p.blk[n].name} ')
                print_ref(p.arg[n], fn, f, strings=strings, types=types)
                if n == p.narg - 1:
                    f.write('\n')
                else:
                    f.write(', ')

            p = p.link

        for i in b.ins:
            f.write('\t')
            if not req(i.to, R):
                print_ref(i.to, fn, f, strings=strings, types=types)
                f.write(f' ={_KTOC[i.cls]} ')

            if i.op == O.coldmap:
                site = fn.cold_sites[rsval(i.arg0)]
                f.write('coldexit' if site.is_ret else 'coldmap')
                f.write(f' {site.site_id}, ')
                if site.handler_indirect:
                    f.write('loadl ')
                print_ref(site.handler, fn, f, strings=strings, types=types)
                f.write(', ')
                if site.ctx_indirect:
                    f.write('loadl ')
                print_ref(site.ctx, fn, f, strings=strings, types=types)
                f.write(' (')
                for vi, vr in enumerate(site.vals):
                    if vi:
                        f.write(', ')
                    print_ref(vr, fn, f, strings=strings, types=types)
                f.write(')\n')
                continue

            check(bool(optab[i.op].name))
            f.write(optab[i.op].name)
            if req(i.to, R) and i.op in _CLS_SUFFIX_OPS:
                f.write(_KTOC[i.cls])

            if not req(i.arg0, R):
                f.write(' ')
                print_ref(i.arg0, fn, f, strings=strings, types=types)

            if not req(i.arg1, R):
                f.write(', ')
                print_ref(i.arg1, fn, f, strings=strings, types=types)

            f.write('\n')

        jt = b.jmp.type
        if is_ret(jt):
            f.write(f'\t{J(jt).name}')
            if jt != J.ret0 or not req(b.jmp.arg, R):
                f.write(' ')
                print_ref(b.jmp.arg, fn, f, strings=strings, types=types)

            if jt == J.retc:
                f.write(f', :{types[fn.retty].name}')
            f.write('\n')

        elif jt == J.hlt:
            f.write('\thlt\n')

        elif jt == J.jmp:
            if b.s1 is not b.link:
                f.write(f'\tjmp @{nn(b.s1).name}\n')

        elif jt == J.jmptab:
            f.write('\tjmptab ')
            print_ref(b.jmp.arg, fn, f, strings=strings, types=types)
            for tb in nn(b.targets):
                f.write(f', @{tb.name}')
            f.write('\n')

        else:
            f.write(f'\t{J(jt).name} ')
            if not req(b.jmp.arg, R):  # (jnz, and its kin after selection: jz, jnzl, jzl)
                print_ref(b.jmp.arg, fn, f, strings=strings, types=types)
                f.write(', ')

            check(b.s1 is not None and b.s2 is not None)
            f.write(f'@{nn(b.s1).name}, @{nn(b.s2).name}\n')

        b = b.link

    f.write('}\n')


class IrDumper:
    """Optional debug-dump sink passed into passes only when `-d` flags are active."""

    __slots__ = (
        'flags',
        'strings',
        'types',
        '_out',
    )

    def __init__(
            self,
            strings: StringTable,
            types: ta.Sequence[Typ] = (),
            flags: DebugFlags = EMPTY_DEBUG,
            out: ta.TextIO | None = None,
    ) -> None:
        super().__init__()

        self.strings = strings
        self.types = types
        self.flags = flags
        self._out = out

    @property
    def out(self) -> ta.TextIO:
        return self._out if self._out is not None else sys.stderr

    def write(self, s: str) -> None:
        self.out.write(s)

    def print_con(self, c: Con) -> None:
        print_con(c, self.out, strings=self.strings)

    def print_ref(self, r: Ref, fn: Fn) -> None:
        print_ref(r, fn, self.out, strings=self.strings, types=self.types)

    def print_fn(self, fn: Fn, header: str | None = None) -> None:
        out = self.out
        if header is not None:
            out.write(header)
        print_fn(fn, out, strings=self.strings, types=self.types)

    def dumpts(self, bs: BSet, tmp: list[Tmp]) -> None:
        dumpts(bs, tmp, self.out)
