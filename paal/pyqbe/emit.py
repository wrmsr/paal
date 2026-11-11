"""
Common assembly emission helpers — the translation of qbe's ``emit.c``.

Linkage directives, the streaming data emitter (a small state machine over Dat fragments that turns trailing zero
runs into .bss/.comm/.fill), the float-constant stash flushed by the per-format emitfin variants, and dwarf
.file/.loc directives.
"""
import dataclasses as dc
import typing as ta

from . import util
from .bits import MASK64
from .check import check
from .check import die
from .check import err
from .types import DB
from .types import DEND
from .types import DH
from .types import DL
from .types import DSTART
from .types import DW
from .types import DZ
from .types import Dat
from .types import Lnk
from .types import bits_to_f32
from .types import bits_to_f64
from .util import intern


##


_SEC_TEXT = 0
_SEC_DATA = 1
_SEC_BSS = 2

_SECS: ta.Sequence[ta.Sequence[str]] = (
    ('.text', '.data', '.bss'),
    ('.abort "unreachable"', '.section .tdata,"awT"', '.section .tbss,"awT"'),
)


def emitlnk(n: str, l: Lnk, s: int, f: ta.TextIO) -> None:
    pfx = '' if n.startswith('"') else util.T.assym
    sfx = ''
    if util.T.apple and l.thread:
        l.sec = '__DATA'
        l.secf = '__thread_data,thread_local_regular'
        sfx = '$tlv$init'
        f.write('.section __DATA,__thread_vars,thread_local_variables\n')
        f.write(f'{pfx}{n}:\n')
        f.write(f'\t.quad __tlv_bootstrap\n\t.quad 0\n\t.quad {pfx}{n}{sfx}\n\n')
    if l.sec is not None:
        f.write(f'.section {l.sec}')
        if l.secf is not None:
            f.write(f',{l.secf}')
    else:
        f.write(_SECS[1 if l.thread else 0][s])
    f.write('\n')
    if l.align:
        f.write(f'.balign {l.align}\n')
    if l.export:
        f.write(f'.globl {pfx}{n}\n')
    f.write(f'{pfx}{n}{sfx}:\n')


def emitfnlnk(n: str, l: Lnk, f: ta.TextIO) -> None:
    emitlnk(n, l, _SEC_TEXT, f)


# (decl, mask) per Dat type
_DAT_DI: ta.Mapping[int, tuple[str, int]] = {
    DB: ('\t.byte', 0xFF),
    DH: ('\t.short', 0xFFFF),
    DW: ('\t.int', 0xFFFFFFFF),
    DL: ('\t.quad', MASK64),
}

_dat_zero: int = 0


def emitdat(d: Dat, f: ta.TextIO) -> None:
    global _dat_zero

    if d.type == DSTART:
        _dat_zero = 0
    elif d.type == DEND:
        lnk = d.lnk
        check(lnk is not None)
        lnk = ta.cast('Lnk', lnk)
        if lnk.common:
            if _dat_zero == -1:
                die('invalid common data definition')
            p = '' if d.name.startswith('"') else util.T.assym
            f.write(f'.comm {p}{d.name},{_dat_zero}')
            if lnk.align:
                f.write(f',{lnk.align}')
            f.write('\n')
        elif _dat_zero != -1:
            emitlnk(d.name, lnk, _SEC_BSS, f)
            f.write(f'\t.fill {_dat_zero},1,0\n')
    elif d.type == DZ:
        if _dat_zero != -1:
            _dat_zero += d.num
        else:
            f.write(f'\t.fill {d.num},1,0\n')
    else:
        if _dat_zero != -1:
            emitlnk(d.name, ta.cast('Lnk', d.lnk), _SEC_DATA, f)
            if _dat_zero > 0:
                f.write(f'\t.fill {_dat_zero},1,0\n')
            _dat_zero = -1
        if d.isstr:
            if d.type != DB:
                err("strings only supported for 'b' currently")
            f.write(f'\t.ascii {d.str_}\n')
        elif d.isref:
            p = '' if d.ref_name.startswith('"') else util.T.assym
            f.write(f'{_DAT_DI[d.type][0]} {p}{d.ref_name}{d.ref_off:+}\n')
        else:
            decl, mask = _DAT_DI[d.type]
            v = d.num & mask
            if d.type == DL:
                # C prints the int64 value
                v = d.num if d.num < 0 else v
            f.write(f'{decl} {v}\n')


##
# Float-constant stash (qbe's stashbits/emitfin).


@dc.dataclass(slots=True)
class _Asmbits:
    n: int
    size: int


_stash: list[_Asmbits] = []


def stashbits(n: int, size: int) -> int:
    check(size in (4, 8, 16))
    n &= MASK64
    for i, b in enumerate(_stash):
        if size <= b.size and b.n == n:
            return i
    _stash.append(_Asmbits(n, size))
    return len(_stash) - 1


def _emitfin(f: ta.TextIO, sec: ta.Sequence[str]) -> None:
    if not _stash:
        return
    f.write('/* floating point constants */\n')
    for lg in (4, 3, 2):
        for i, b in enumerate(_stash):
            if b.size == (1 << lg):
                f.write(f'.section {sec[lg - 2]}\n.p2align {lg}\n{util.T.asloc}fp{i}:')
                if lg == 4:
                    f.write(f'\n\t.quad {_i64(b.n)}\n\t.quad 0\n\n')
                elif lg == 3:
                    f.write(f'\n\t.quad {_i64(b.n)} /* {bits_to_f64(b.n):f} */\n\n')
                elif lg == 2:
                    f.write(f'\n\t.int {_i32(b.n)} /* {bits_to_f32(b.n):f} */\n\n')
    _stash.clear()


def _i64(n: int) -> int:
    n &= MASK64
    return n - (1 << 64) if n >> 63 else n


def _i32(n: int) -> int:
    n &= 0xFFFFFFFF
    return n - (1 << 32) if n >> 31 else n


def elf_emitfin(f: ta.TextIO) -> None:
    _emitfin(f, ('.rodata', '.rodata', '.rodata'))
    f.write('.section .note.GNU-stack,"",@progbits\n')


def elf_emitfnfin(fn: str, f: ta.TextIO) -> None:
    f.write(f'.type {fn}, @function\n')
    f.write(f'.size {fn}, .-{fn}\n')


def macho_emitfin(f: ta.TextIO) -> None:
    _emitfin(f, (
        '__TEXT,__literal4,4byte_literals',
        '__TEXT,__literal8,8byte_literals',
        '__TEXT,__literal16,16byte_literals',
    ))


def pe_emitfin(f: ta.TextIO) -> None:
    _emitfin(f, ('.rodata', '.rodata', '.rodata'))


##
# Debug file/loc directives.


_files: list[int] = []
_curfile: int = 0


def emitdbgfile(fn: str, f: ta.TextIO) -> None:
    global _curfile

    id_ = intern(fn)
    for n, fid in enumerate(_files):
        if fid == id_:
            # gas requires positive file numbers
            _curfile = n + 1
            return
    _files.append(id_)
    _curfile = len(_files)
    f.write(f'.file {_curfile} {fn}\n')


def emitdbgloc(line: int, col: int, f: ta.TextIO) -> None:
    if col != 0:
        f.write(f'\t.loc {_curfile} {line} {col}\n')
    else:
        f.write(f'\t.loc {_curfile} {line}\n')
