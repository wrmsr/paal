"""
Textual IR printers — the dump half of qbe's ``parse.c`` (``printcon``, ``printref``, ``printfn``).

Kept separate from ``parse.py`` and ``build.py`` so every pass can print a function for ``-d`` dumps without pulling in
the IL lexer, parser, or builder (and without circular imports).
"""
import typing as ta

from .check import check
from .check import nn
from .ops import J
from .ops import O
from .ops import is_ret
from .ops import optab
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
from .types import Con
from .types import Fn
from .types import R
from .types import Ref
from .types import bits_to_f32
from .types import bits_to_f64
from .types import ref_val
from .types import req
from .types import rsval
from .types import rtype
from .util import Context
from .util import str_


##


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
        if ref_val(r) < TMP0:
            f.write(f'R{ref_val(r)}')
        else:
            f.write(f'%{fn.tmp[ref_val(r)].name}')

    elif t == RCON:
        if req(r, UNDEF):
            f.write('UNDEF')
        else:
            print_con(ctx, fn.con[ref_val(r)], f)

    elif t == RSLOT:
        f.write(f'S{rsval(r)}')

    elif t == RCALL:
        f.write(f'{ref_val(r):04x}')

    elif t == RTYPE:
        f.write(f':{ctx.typ[ref_val(r)].name}')

    elif t == RMEM:
        first = True
        m = fn.mem[ref_val(r)]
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
    b = fn.start
    while b is not None:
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

            if i.op == O.coldmap:
                site = fn.cold_sites[rsval(i.arg0)]
                f.write('coldexit' if site.is_ret else 'coldmap')
                f.write(f' {site.site_id}, ')
                if site.handler_indirect:
                    f.write('loadl ')
                print_ref(ctx, site.handler, fn, f)
                f.write(', ')
                if site.ctx_indirect:
                    f.write('loadl ')
                print_ref(ctx, site.ctx, fn, f)
                f.write(' (')
                for vi, vr in enumerate(site.vals):
                    if vi:
                        f.write(', ')
                    print_ref(ctx, vr, fn, f)
                f.write(')\n')
                continue

            check(bool(optab[i.op].name))
            f.write(optab[i.op].name)
            if req(i.to, R) and i.op in _CLS_SUFFIX_OPS:
                f.write(_KTOC[i.cls])

            if not req(i.arg0, R):
                f.write(' ')
                print_ref(ctx, i.arg0, fn, f)

            if not req(i.arg1, R):
                f.write(', ')
                print_ref(ctx, i.arg1, fn, f)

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

        elif jt == J.jmptab:
            f.write('\tjmptab ')
            print_ref(ctx, b.jmp.arg, fn, f)
            for tb in nn(b.targets):
                f.write(f', @{tb.name}')
            f.write('\n')

        else:
            f.write(f'\t{J(jt).name} ')
            if not req(b.jmp.arg, R):  # (jnz, and its kin after selection: jz, jnzl, jzl)
                print_ref(ctx, b.jmp.arg, fn, f)
                f.write(', ')

            check(b.s1 is not None and b.s2 is not None)
            f.write(f'@{nn(b.s1).name}, @{nn(b.s2).name}\n')

        b = b.link

    f.write('}\n')
