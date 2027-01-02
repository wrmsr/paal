"""
Shared amd64 emission tables, frame/slot layout, and instruction dispatch base.

Both the AT&T text emitter (`amd64/emit.py`) and the direct binary assembler emitter (`amd64/asmemit.py`) inherit
from `Amd64EmitBase` as equal peers without importing each other.
"""
import abc
import typing as ta

from ....utils.abstract import Abstract
from ...ir.check import check
from ...ir.check import die
from ...ir.emitstate import EmitKey
from ...ir.emitstate import EmitState
from ...ir.ops import NOP
from ...ir.ops import OXSEL
from ...ir.ops import O
from ...ir.ops import is_vabs
from ...ir.ops import is_vec
from ...ir.ops import is_vred
from ...ir.ops import is_xsel
from ...ir.ops import optab
from ...ir.options import DEFAULT_OPTIONS
from ...ir.options import CompileOptions
from ...ir.options import StackMapSink
from ...ir.strings import StringTable
from ...ir.types import CADDR
from ...ir.types import CBITS
from ...ir.types import CFGE
from ...ir.types import CFGT
from ...ir.types import CFLE
from ...ir.types import CFLT
from ...ir.types import CFO
from ...ir.types import CFUO
from ...ir.types import CIEQ
from ...ir.types import CINE
from ...ir.types import CISGE
from ...ir.types import CISGT
from ...ir.types import CISLE
from ...ir.types import CISLT
from ...ir.types import CIUGE
from ...ir.types import CIUGT
from ...ir.types import CIULE
from ...ir.types import CIULT
from ...ir.types import KD
from ...ir.types import KL
from ...ir.types import KS
from ...ir.types import KV
from ...ir.types import KW
from ...ir.types import NCMPI
from ...ir.types import RCON
from ...ir.types import RMEM
from ...ir.types import RSLOT
from ...ir.types import RTMP
from ...ir.types import TMP
from ...ir.types import Blk
from ...ir.types import Fn
from ...ir.types import Ins
from ...ir.types import R
from ...ir.types import Ref
from ...ir.types import Target
from ...ir.types import is_reg
from ...ir.types import kbase
from ...ir.types import kwide
from ...ir.types import ref_val
from ...ir.types import req
from ...ir.types import rsval
from ...ir.types import rtype
from .sysv import AMD64_SYSV_RCLOB
from .types import RBP
from .types import RSP
from .types import XMM0
from .types import XMM15


##


class Amd64EmitEnv:
    """Per-function emission state shared by amd64 text and binary emitters."""

    __slots__ = (
        'f',
        'fn',
        'fp',
        'fsz',
        'jt0',
        'nclob',
        'uses_avx2',
    )

    def __init__(self, fn: Fn, f: ta.TextIO | None = None) -> None:
        super().__init__()

        self.fn = fn
        self.f = f
        self.fp = 0
        self.fsz = 0
        self.nclob = 0
        self.jt0 = 0
        self.uses_avx2 = False


class SysvId0Key(EmitKey[int]):
    _default = 0


class Cm0Key(EmitKey[int]):
    _default = 0


class Jt0Key(EmitKey[int]):
    _default = 0


# (cmp code, set suffix, negated suffix)
CMP: ta.Sequence[tuple[int, str, str]] = (
    (CIULE, 'be', 'a'),
    (CIULT, 'b', 'ae'),
    (CISLE, 'le', 'g'),
    (CISLT, 'l', 'ge'),
    (CISGT, 'g', 'le'),
    (CISGE, 'ge', 'l'),
    (CIUGT, 'a', 'be'),
    (CIUGE, 'ae', 'b'),
    (CIEQ, 'z', 'nz'),
    (CINE, 'nz', 'z'),
    (NCMPI + CFLE, '?', '?'),
    (NCMPI + CFLT, '?', '?'),
    (NCMPI + CFGT, 'a', 'be'),
    (NCMPI + CFGE, 'ae', 'b'),
    (NCMPI + CFO, 'np', 'p'),
    (NCMPI + CFUO, 'p', 'np'),
)

SLONG = 0
SWORD = 1
SSHORT = 2
SBYTE = 3
SYMM = 4
SXMM = 5

_KI = -1  # matches Kw and Kl
_KA = -2  # matches all classes

FPR_MASK = (1 << XMM15) - (1 << XMM0)


def _build_omap() -> tuple[tuple[int, int, str], ...]:
    omap: list[tuple[int, int, str]] = [
        (O.add, _KA, '+add%k %1, %='),
        (O.sub, _KA, '-sub%k %1, %='),
        (O.and_, _KI, '+and%k %1, %='),
        (O.or_, _KI, '+or%k %1, %='),
        (O.xor, _KI, '+xor%k %1, %='),
        (O.sar, _KI, '-sar%k %B1, %='),
        (O.shr, _KI, '-shr%k %B1, %='),
        (O.shl, _KI, '-shl%k %B1, %='),
        (O.rotl, _KI, '-rol%k %B1, %='),
        (O.rotr, _KI, '-ror%k %B1, %='),
        (O.mul, _KI, '+imul%k %1, %='),
        (O.mul, KS, '+mulss %1, %='),
        (O.mul, KD, '+mulsd %1, %='),
        (O.div, _KA, '-div%k %1, %='),
        (O.storel, _KA, 'movq %L0, %M1'),
        (O.stlrl, _KA, 'movq %L0, %M1'),
        (O.stlrw, _KA, 'movl %W0, %M1'),
        (O.stlrh, _KA, 'movw %H0, %M1'),
        (O.stlrb, _KA, 'movb %B0, %M1'),
        (O.fence, _KA, 'mfence'),
        (O.storew, _KA, 'movl %W0, %M1'),
        (O.storeh, _KA, 'movw %H0, %M1'),
        (O.storeb, _KA, 'movb %B0, %M1'),
        (O.stores, _KA, 'movss %S0, %M1'),
        (O.stored, _KA, 'movsd %D0, %M1'),
        (O.load, KV, 'movups %M0, %='),
        (O.load, _KA, 'mov%k %M0, %='),
        (O.vload, KV, 'movups %M0, %='),
        (O.vloadzxbw, KV, 'movq %M0, %X=\n\tpxor %%xmm15, %%xmm15\n\tpunpcklbw %%xmm15, %X='),
        (O.vloadsxbw, KV, 'movq %M0, %X=\n\tpunpcklbw %X=, %X=\n\tpsraw $8, %X='),
        (
            O.vloadzxbd,
            KV,
            'movd %M0, %X=\n\tpxor %%xmm15, %%xmm15\n\tpunpcklbw %%xmm15, %X=\n\tpunpcklwd %%xmm15, %X=',
        ),
        (O.vloadsxbd, KV, 'movd %M0, %X=\n\tpunpcklbw %X=, %X=\n\tpunpcklwd %X=, %X=\n\tpsrad $24, %X='),
        (O.vloadzxwd, KV, 'movq %M0, %X=\n\tpxor %%xmm15, %%xmm15\n\tpunpcklwd %%xmm15, %X='),
        (O.vloadsxwd, KV, 'movq %M0, %X=\n\tpunpcklwd %X=, %X=\n\tpsrad $16, %X='),
        (
            O.vloadzxbq,
            KV,
            (
                'pxor %X=, %X=\n\tpinsrw $0, %M0, %X=\n\tpxor %%xmm15, %%xmm15\n\tpunpcklbw %%xmm15, %X='
                '\n\tpunpcklwd %%xmm15, %X=\n\tpunpckldq %%xmm15, %X='
            ),
        ),
        (
            O.vloadsxbq,
            KV,
            (
                'pxor %X=, %X=\n\tpinsrw $0, %M0, %X=\n\tpunpcklbw %X=, %X=\n\tpunpcklwd %X=, %X='
                '\n\tpsrad $24, %X=\n\tmovaps %X=, %%xmm15\n\tpsrad $31, %%xmm15\n\tpunpckldq %%xmm15, %X='
            ),
        ),
        (
            O.vloadzxwq,
            KV,
            'movd %M0, %X=\n\tpxor %%xmm15, %%xmm15\n\tpunpcklwd %%xmm15, %X=\n\tpunpckldq %%xmm15, %X=',
        ),
        (
            O.vloadsxwq,
            KV,
            (
                'movd %M0, %X=\n\tpunpcklwd %X=, %X=\n\tpsrad $16, %X='
                '\n\tmovaps %X=, %%xmm15\n\tpsrad $31, %%xmm15\n\tpunpckldq %%xmm15, %X='
            ),
        ),
        (O.vloadzxdq, KV, 'movq %M0, %X=\n\tpxor %%xmm15, %%xmm15\n\tpunpckldq %%xmm15, %X='),
        (O.vloadsxdq, KV, 'movq %M0, %X=\n\tmovaps %X=, %%xmm15\n\tpsrad $31, %%xmm15\n\tpunpckldq %%xmm15, %X='),
        (O.vloadsd, KV, 'cvtps2pd %M0, %X='),
        (O.vstore, _KA, 'movups %0, %M1'),
        (
            O.vstorehb,
            _KA,
            (
                'movaps %X0, %%xmm15\n\tpsllw $8, %%xmm15\n\tpsrlw $8, %%xmm15'
                '\n\tpackuswb %%xmm15, %%xmm15\n\tmovq %%xmm15, %M1'
            ),
        ),
        (
            O.vstoredb,
            _KA,
            (
                'movaps %X0, %%xmm15\n\tpslld $24, %%xmm15\n\tpsrld $24, %%xmm15'
                '\n\tpackssdw %%xmm15, %%xmm15\n\tpackuswb %%xmm15, %%xmm15\n\tmovd %%xmm15, %M1'
            ),
        ),
        (
            O.vstoredh,
            _KA,
            (
                'movaps %X0, %%xmm15\n\tpslld $16, %%xmm15\n\tpsrad $16, %%xmm15'
                '\n\tpackssdw %%xmm15, %%xmm15\n\tmovq %%xmm15, %M1'
            ),
        ),
        (O.vstoreqw, _KA, 'pshufd $136, %X0, %%xmm15\n\tmovq %%xmm15, %M1'),
        (
            O.vstoreqh,
            _KA,
            (
                'pshufd $136, %X0, %%xmm15\n\tpslld $16, %%xmm15\n\tpsrad $16, %%xmm15'
                '\n\tpackssdw %%xmm15, %%xmm15\n\tmovd %%xmm15, %M1'
            ),
        ),
        (O.vstoreds, _KA, 'cvtpd2ps %X0, %%xmm15\n\tmovq %%xmm15, %M1'),
        (O.vsplatl, KV, 'movq %L0, %=\n\tpunpcklqdq %=, %='),
        (O.vsplatd, KV, '-unpcklpd %=, %='),
        (O.vsplatw, KV, 'movd %W0, %=\n\tpshufd $0, %=, %='),
        (O.vsplats, KV, '-shufps $0, %=, %='),
        (O.vsplath, KV, 'movd %W0, %=\n\tpshuflw $0, %=, %=\n\tpshufd $0, %=, %='),
        (O.vsplatb, KV, 'movd %W0, %=\n\tpunpcklbw %=, %=\n\tpunpcklwd %=, %=\n\tpshufd $0, %=, %='),
        (O.vaddl, KV, '+paddq %1, %='),
        (O.vsubl, KV, '-psubq %1, %='),
        (O.vand, KV, '+pand %1, %='),
        (O.vor, KV, '+por %1, %='),
        (O.vxor, KV, '+pxor %1, %='),
        (O.vaddd, KV, '+addpd %1, %='),
        (O.vsubd, KV, '-subpd %1, %='),
        (O.vmuld, KV, '+mulpd %1, %='),
        (O.vdivd, KV, '-divpd %1, %='),
        (O.vmind, KV, '-minpd %1, %='),
        (O.vmaxd, KV, '-maxpd %1, %='),
        (O.vaddw, KV, '+paddd %1, %='),
        (O.vsubw, KV, '-psubd %1, %='),
        (O.vadds, KV, '+addps %1, %='),
        (O.vsubs, KV, '-subps %1, %='),
        (O.vmuls, KV, '+mulps %1, %='),
        (O.vdivs, KV, '-divps %1, %='),
        (O.vmins, KV, '-minps %1, %='),
        (O.vmaxs, KV, '-maxps %1, %='),
        (O.vaddh, KV, '+paddw %1, %='),
        (O.vsubh, KV, '-psubw %1, %='),
        (O.vmulh, KV, '+pmullw %1, %='),
        (O.vminsh, KV, '+pminsw %1, %='),
        (O.vmaxsh, KV, '+pmaxsw %1, %='),
        (O.vaddb, KV, '+paddb %1, %='),
        (O.vsubb, KV, '-psubb %1, %='),
        (O.vminub, KV, '+pminub %1, %='),
        (O.vmaxub, KV, '+pmaxub %1, %='),
        (O.vsqrtd, KV, 'sqrtpd %0, %='),
        (O.vswtofs, KV, 'cvtdq2ps %X0, %X='),
        (O.vstosiw, KV, 'cvttps2dq %X0, %X='),
        (O.vswtofd, KV, 'pshufd $136, %X0, %%xmm15\n\tcvtdq2pd %%xmm15, %X='),
        (
            O.vdtosiw,
            KV,
            'cvttpd2dq %X0, %X=\n\tmovaps %X=, %%xmm15\n\tpsrad $31, %%xmm15\n\tpunpckldq %%xmm15, %X=',
        ),
        (O.vshll, KV, '-psllq %1, %='),
        (O.vshrl, KV, '-psrlq %1, %='),
        (O.vshlw, KV, '-pslld %1, %='),
        (O.vshrw, KV, '-psrld %1, %='),
        (O.vsarw, KV, '-psrad %1, %='),
        (O.vshlh, KV, '-psllw %1, %='),
        (O.vshrh, KV, '-psrlw %1, %='),
        (O.vsarh, KV, '-psraw %1, %='),
        (O.vget0, KW, 'movd %X0, %W='),
        (O.vget0, KL, 'movq %X0, %L='),
        (O.ldarl, KL, 'movq %M0, %L='),
        (O.ldarw, _KI, 'movl %M0, %W='),
        (O.ldarh, _KI, 'movzwl %M0, %W='),
        (O.ldarb, _KI, 'movzbl %M0, %W='),
        (O.xcasb, _KI, 'lock cmpxchgb %B1, %M0'),
        (O.xxchgb, _KI, 'xchgb %%al, %M0\n\tmovzbl %%al, %%eax'),
        (O.xxchgh, _KI, 'xchgw %%ax, %M0\n\tmovzwl %%ax, %%eax'),
        (O.xxchgw, _KI, 'xchgl %%eax, %M0'),
        (O.xxchgl, _KI, 'xchgq %%rax, %M0'),
        (O.xxaddb, _KI, 'lock xaddb %%al, %M0\n\tmovzbl %%al, %%eax'),
        (O.xxaddh, _KI, 'lock xaddw %%ax, %M0\n\tmovzwl %%ax, %%eax'),
        (O.xxaddw, _KI, 'lock xaddl %%eax, %M0'),
        (O.xxaddl, _KI, 'lock xaddq %%rax, %M0'),
        (O.xcmpxchgb, _KI, 'lock cmpxchgb %B1, %M0\n\tmovzbl %%al, %%eax'),
        (O.xcmpxchgh, _KI, 'lock cmpxchgw %H1, %M0\n\tmovzwl %%ax, %%eax'),
        (O.xcmpxchgw, _KI, 'lock cmpxchgl %W1, %M0'),
        (O.xcmpxchgl, _KI, 'lock cmpxchgq %L1, %M0'),
        (O.loadsw, KL, 'movslq %M0, %L='),
        (O.loadsw, KW, 'movl %M0, %W='),
        (O.loaduw, _KI, 'movl %M0, %W='),
        (O.loadsh, _KI, 'movsw%k %M0, %='),
        (O.loaduh, _KI, 'movzwl %M0, %W='),
        (O.loadsb, _KI, 'movsb%k %M0, %='),
        (O.loadub, _KI, 'movzbl %M0, %W='),
        (O.extsw, KL, 'movslq %W0, %L='),
        (O.extuw, KL, 'movl %W0, %W='),
        (O.extsh, _KI, 'movsw%k %H0, %='),
        (O.extuh, _KI, 'movzwl %H0, %W='),
        (O.extsb, _KI, 'movsb%k %B0, %='),
        (O.extub, _KI, 'movzbl %B0, %W='),
        (O.exts, KD, 'cvtss2sd %0, %='),
        (O.sqrtd, KD, 'sqrtsd %0, %='),
        (O.ctz, _KI, 'bsf%k %0, %='),
        (O.clz, KW, 'bsrl %0, %=\n\txorl $31, %='),
        (O.clz, KL, 'bsrq %0, %=\n\txorq $63, %='),
        (O.bswap, _KI, '-bswap%k %='),
        (O.popcnt, _KI, 'popcnt%k %0, %='),
        (O.truncd, KS, 'cvtsd2ss %0, %='),
        (O.stosi, _KI, 'cvttss2si%k %0, %='),
        (O.dtosi, _KI, 'cvttsd2si%k %0, %='),
        (O.swtof, _KA, 'cvtsi2%k %W0, %='),
        (O.sltof, _KA, 'cvtsi2%k %L0, %='),
        (O.cast, _KI, 'movq %D0, %L='),
        (O.cast, _KA, 'movq %L0, %D='),
        (O.addr, _KI, 'lea%k %M0, %='),
        (O.swap, _KI, 'xchg%k %0, %1'),
        (O.sign, KL, 'cqto'),
        (O.sign, KW, 'cltd'),
        (O.xdiv, _KI, 'div%k %0'),
        (O.xidiv, _KI, 'idiv%k %0'),
        (O.xcmp, KS, 'ucomiss %S0, %S1'),
        (O.xcmp, KD, 'ucomisd %D0, %D1'),
        (O.xcmp, _KI, 'cmp%k %0, %1'),
        (O.xtest, _KI, 'test%k %0, %1'),
        (O.xaddm, _KI, 'add%k %0, %M1'),
        (O.xsubm, _KI, 'sub%k %0, %M1'),
        (O.xandm, _KI, 'and%k %0, %M1'),
        (O.xorm, _KI, 'or%k %0, %M1'),
        (O.xxorm, _KI, 'xor%k %0, %M1'),
    ]
    # Zero the 32-bit destination before `setcc` (`mov` leaves EFLAGS intact) instead of `setcc %B=; movzbl %B=, %W=`,
    # breaking the false dependency on the destination register on Intel/AMD cores.
    omap.extend(
        (O.flagieq + c, _KI, f'movl $0, %W=\n\tset{s} %B=')
        for c, s, _ in CMP
    )
    omap.extend([
        (O.flagfeq, _KI, 'movl $0, %W=\n\tsetz %B='),
        (O.flagfne, _KI, 'movl $0, %W=\n\tsetnz %B='),
        (NOP, 0, ''),
    ])
    return tuple(omap)


OMAP = _build_omap()


def omap_format(op: int, cls: int) -> str | None:
    # qbe's search of the table: the first row for the op that takes the class
    for o, c, fmt in OMAP:
        if o == NOP:
            break
        if o == op and (c in (cls, _KA) or (c == _KI and kbase(cls) == 0)):
            return fmt

    return None


# that search's answer for every op in the table and each supported class
OMAP_FORMATS: ta.Mapping[tuple[int, int], str] = frozendict({
    (int(op), cls): fmt
    for op in sorted({o for o, _, _ in OMAP if o != NOP})
    for cls in (KW, KL, KS, KD, KV)
    if (fmt := omap_format(op, cls)) is not None
})

_AVX2_OMAP_FORMATS: ta.Mapping[tuple[int, int], str] = frozendict({
    (int(O.load), KV): 'vmovups %M0, %Y=',
    (int(O.vload), KV): 'vmovups %M0, %Y=',
    (int(O.vloadzxbw), KV): 'vpmovzxbw %M0, %Y=',
    (int(O.vloadsxbw), KV): 'vpmovsxbw %M0, %Y=',
    (int(O.vloadzxbd), KV): 'vpmovzxbd %M0, %Y=',
    (int(O.vloadsxbd), KV): 'vpmovsxbd %M0, %Y=',
    (int(O.vloadzxwd), KV): 'vpmovzxwd %M0, %Y=',
    (int(O.vloadsxwd), KV): 'vpmovsxwd %M0, %Y=',
    (int(O.vloadzxbq), KV): 'vpmovzxbq %M0, %Y=',
    (int(O.vloadsxbq), KV): 'vpmovsxbq %M0, %Y=',
    (int(O.vloadzxwq), KV): 'vpmovzxwq %M0, %Y=',
    (int(O.vloadsxwq), KV): 'vpmovsxwq %M0, %Y=',
    (int(O.vloadzxdq), KV): 'vpmovzxdq %M0, %Y=',
    (int(O.vloadsxdq), KV): 'vpmovsxdq %M0, %Y=',
    (int(O.vloadsd), KV): 'vcvtps2pd %M0, %Y=',
    (int(O.vstore), KW): 'vmovups %Y0, %M1',
    (int(O.vstorehb), KW): (
        'vpsllw $8, %Y0, %%ymm15\n\tvpsrlw $8, %%ymm15, %%ymm15'
        '\n\tvpackuswb %%ymm15, %%ymm15, %%ymm15\n\tvpermq $216, %%ymm15, %%ymm15'
        '\n\tvmovups %%xmm15, %M1'
    ),
    (int(O.vstoredb), KW): (
        'vpslld $24, %Y0, %%ymm15\n\tvpsrld $24, %%ymm15, %%ymm15'
        '\n\tvpackssdw %%ymm15, %%ymm15, %%ymm15\n\tvpermq $216, %%ymm15, %%ymm15'
        '\n\tvpackuswb %%xmm15, %%xmm15, %%xmm15\n\tvmovq %%xmm15, %M1'
    ),
    (int(O.vstoredh), KW): (
        'vpslld $16, %Y0, %%ymm15\n\tvpsrad $16, %%ymm15, %%ymm15'
        '\n\tvpackssdw %%ymm15, %%ymm15, %%ymm15\n\tvpermq $216, %%ymm15, %%ymm15'
        '\n\tvmovups %%xmm15, %M1'
    ),
    (int(O.vstoreqw), KW): (
        'vpshufd $136, %Y0, %%ymm15\n\tvpermq $216, %%ymm15, %%ymm15\n\tvmovups %%xmm15, %M1'
    ),
    (int(O.vstoreqh), KW): (
        'vpshufd $136, %Y0, %%ymm15\n\tvpermq $216, %%ymm15, %%ymm15'
        '\n\tvpslld $16, %%xmm15, %%xmm15\n\tvpsrad $16, %%xmm15, %%xmm15'
        '\n\tvpackssdw %%xmm15, %%xmm15, %%xmm15\n\tvmovq %%xmm15, %M1'
    ),
    (int(O.vstoreds), KW): 'vcvtpd2ps %Y0, %%xmm15\n\tvmovups %%xmm15, %M1',
    (int(O.vsplatl), KV): 'vmovq %L0, %X=\n\tvpbroadcastq %X=, %Y=',
    (int(O.vsplatd), KV): 'vbroadcastsd %X0, %Y=',
    (int(O.vsplatw), KV): 'vmovd %W0, %X=\n\tvpbroadcastd %X=, %Y=',
    (int(O.vsplats), KV): 'vbroadcastss %X0, %Y=',
    (int(O.vsplath), KV): 'vmovd %W0, %X=\n\tvpbroadcastw %X=, %Y=',
    (int(O.vsplatb), KV): 'vmovd %W0, %X=\n\tvpbroadcastb %X=, %Y=',
    (int(O.vaddl), KV): 'vpaddq %Y1, %Y0, %Y=',
    (int(O.vsubl), KV): 'vpsubq %Y1, %Y0, %Y=',
    (int(O.vand), KV): 'vpand %Y1, %Y0, %Y=',
    (int(O.vor), KV): 'vpor %Y1, %Y0, %Y=',
    (int(O.vxor), KV): 'vpxor %Y1, %Y0, %Y=',
    (int(O.vaddd), KV): 'vaddpd %Y1, %Y0, %Y=',
    (int(O.vsubd), KV): 'vsubpd %Y1, %Y0, %Y=',
    (int(O.vmuld), KV): 'vmulpd %Y1, %Y0, %Y=',
    (int(O.vdivd), KV): 'vdivpd %Y1, %Y0, %Y=',
    (int(O.vmind), KV): 'vminpd %Y1, %Y0, %Y=',
    (int(O.vmaxd), KV): 'vmaxpd %Y1, %Y0, %Y=',
    (int(O.vaddw), KV): 'vpaddd %Y1, %Y0, %Y=',
    (int(O.vsubw), KV): 'vpsubd %Y1, %Y0, %Y=',
    (int(O.vmulw), KV): 'vpmulld %Y1, %Y0, %Y=',
    (int(O.vminsw), KV): 'vpminsd %Y1, %Y0, %Y=',
    (int(O.vmaxsw), KV): 'vpmaxsd %Y1, %Y0, %Y=',
    (int(O.vminuw), KV): 'vpminud %Y1, %Y0, %Y=',
    (int(O.vmaxuw), KV): 'vpmaxud %Y1, %Y0, %Y=',
    (int(O.vadds), KV): 'vaddps %Y1, %Y0, %Y=',
    (int(O.vsubs), KV): 'vsubps %Y1, %Y0, %Y=',
    (int(O.vmuls), KV): 'vmulps %Y1, %Y0, %Y=',
    (int(O.vdivs), KV): 'vdivps %Y1, %Y0, %Y=',
    (int(O.vmins), KV): 'vminps %Y1, %Y0, %Y=',
    (int(O.vmaxs), KV): 'vmaxps %Y1, %Y0, %Y=',
    (int(O.vaddh), KV): 'vpaddw %Y1, %Y0, %Y=',
    (int(O.vsubh), KV): 'vpsubw %Y1, %Y0, %Y=',
    (int(O.vmulh), KV): 'vpmullw %Y1, %Y0, %Y=',
    (int(O.vminsh), KV): 'vpminsw %Y1, %Y0, %Y=',
    (int(O.vmaxsh), KV): 'vpmaxsw %Y1, %Y0, %Y=',
    (int(O.vminuh), KV): 'vpminuw %Y1, %Y0, %Y=',
    (int(O.vmaxuh), KV): 'vpmaxuw %Y1, %Y0, %Y=',
    (int(O.vaddb), KV): 'vpaddb %Y1, %Y0, %Y=',
    (int(O.vsubb), KV): 'vpsubb %Y1, %Y0, %Y=',
    (int(O.vminsb), KV): 'vpminsb %Y1, %Y0, %Y=',
    (int(O.vmaxsb), KV): 'vpmaxsb %Y1, %Y0, %Y=',
    (int(O.vminub), KV): 'vpminub %Y1, %Y0, %Y=',
    (int(O.vmaxub), KV): 'vpmaxub %Y1, %Y0, %Y=',
    (int(O.vsqrtd), KV): 'vsqrtpd %Y0, %Y=',
    (int(O.vabsw), KV): 'vpabsd %Y0, %Y=',
    (int(O.vabsh), KV): 'vpabsw %Y0, %Y=',
    (int(O.vabsb), KV): 'vpabsb %Y0, %Y=',
    (int(O.vswtofs), KV): 'vcvtdq2ps %Y0, %Y=',
    (int(O.vstosiw), KV): 'vcvttps2dq %Y0, %Y=',
    (int(O.vswtofd), KV): (
        'vpshufd $136, %Y0, %%ymm15\n\tvpermq $216, %%ymm15, %%ymm15\n\tvcvtdq2pd %%xmm15, %Y='
    ),
    (int(O.vdtosiw), KV): 'vcvttpd2dq %Y0, %%xmm15\n\tvpmovsxdq %%xmm15, %Y=',
    (int(O.vshll), KV): 'vpsllq %1, %Y0, %Y=',
    (int(O.vshrl), KV): 'vpsrlq %1, %Y0, %Y=',
    (int(O.vshlw), KV): 'vpslld %1, %Y0, %Y=',
    (int(O.vshrw), KV): 'vpsrld %1, %Y0, %Y=',
    (int(O.vsarw), KV): 'vpsrad %1, %Y0, %Y=',
    (int(O.vshlh), KV): 'vpsllw %1, %Y0, %Y=',
    (int(O.vshrh), KV): 'vpsrlw %1, %Y0, %Y=',
    (int(O.vsarh), KV): 'vpsraw %1, %Y0, %Y=',
    (int(O.vget0), KW): 'vmovd %X0, %W=',
    (int(O.vget0), KL): 'vmovq %X0, %L=',
})

_VNONCOMM_OPS: ta.AbstractSet[int] = frozenset((
    O.vsubl,
    O.vsubd,
    O.vdivd,
    O.vmind,
    O.vmaxd,
    O.vsubw,
    O.vsubs,
    O.vdivs,
    O.vmins,
    O.vmaxs,
    O.vsubh,
    O.vsubb,
))

_VNEG_INT_SUB: ta.Mapping[int, str] = frozendict({
    O.vnegl: 'psubq',
    O.vnegw: 'psubd',
    O.vnegh: 'psubw',
    O.vnegb: 'psubb',
})

_VRED_INT_MNEM: ta.Mapping[int, str] = frozendict({
    O.vredaddl: 'paddq',
    O.vredandl: 'pand',
    O.vredorl: 'por',
    O.vredxorl: 'pxor',
    O.vredaddw: 'paddd',
    O.vredandw: 'pand',
    O.vredorw: 'por',
    O.vredxorw: 'pxor',
    O.vredaddh: 'paddw',
    O.vredandh: 'pand',
    O.vredorh: 'por',
    O.vredxorh: 'pxor',
    O.vredaddb: 'paddb',
    O.vredandb: 'pand',
    O.vredorb: 'por',
    O.vredxorb: 'pxor',
})

CMOV: ta.Mapping[int, tuple[str, str]] = frozendict({
    c: (f'cmov{s0} %0, %=', f'cmov{s1} %1, %=')
    for c, s0, s1 in CMP
})

RNAME: ta.Mapping[int, tuple[str, str, str, str]] = frozendict({
    1: ('rax', 'eax', 'ax', 'al'),
    10: ('rbx', 'ebx', 'bx', 'bl'),
    2: ('rcx', 'ecx', 'cx', 'cl'),
    3: ('rdx', 'edx', 'dx', 'dl'),
    4: ('rsi', 'esi', 'si', 'sil'),
    5: ('rdi', 'edi', 'di', 'dil'),
    15: ('rbp', 'ebp', 'bp', 'bpl'),
    16: ('rsp', 'esp', 'sp', 'spl'),
    6: ('r8', 'r8d', 'r8w', 'r8b'),
    7: ('r9', 'r9d', 'r9w', 'r9b'),
    8: ('r10', 'r10d', 'r10w', 'r10b'),
    9: ('r11', 'r11d', 'r11w', 'r11b'),
    11: ('r12', 'r12d', 'r12w', 'r12b'),
    12: ('r13', 'r13d', 'r13w', 'r13b'),
    13: ('r14', 'r14d', 'r14w', 'r14b'),
    14: ('r15', 'r15d', 'r15w', 'r15b'),
})

NEGMASK: ta.Mapping[int, int] = frozendict({
    KS: 0x80000000,
    KD: 0x8000000000000000,
})

CTOA: ta.Mapping[int, tuple[str, str]] = frozendict({c: (s, n) for c, s, n in CMP})


def nn_id(b: Blk | None) -> int:
    check(b is not None)
    return b.id  # type: ignore[union-attr]


class Amd64EmitBase(Abstract):
    """Shared amd64 instruction selection/dispatch and frame-slot layout for text and binary emitters."""

    def __init__(
            self,
            target: Target,
            strings: StringTable,
            emit_state: EmitState,
            *,
            options: CompileOptions = DEFAULT_OPTIONS,
            stackmap_sink: StackMapSink | None = None,
    ) -> None:
        super().__init__()

        self._target = target
        self._strings = strings
        self._emit_state = emit_state
        self._options = options
        self._stackmap_sink = stackmap_sink

    def _slot(self, r: Ref, e: Amd64EmitEnv) -> int:
        s = rsval(r)
        check(s <= e.fn.slot)

        # specific to NAlign == 3
        if s < 0:
            if e.fp == RSP:
                return 4 * -s - 8 + e.fsz + e.nclob * 8
            return 4 * -s

        if e.fp == RSP:
            return 4 * s + e.nclob * 8

        if e.fn.vararg:
            if self._target.windows:
                return -4 * (e.fn.slot - s)
            return -176 + -4 * (e.fn.slot - s)

        return -4 * (e.fn.slot - s)

    def _sysv_framesz(self, e: Amd64EmitEnv) -> None:
        # specific to NAlign == 3
        o = 0
        if not e.fn.leaf:
            for rc in AMD64_SYSV_RCLOB:
                o ^= e.fn.reg >> rc
            o &= 1

        f = e.fn.slot
        f = (f + 3) & -4
        if f > 0 and e.fp == RSP and e.fn.salign == 4:
            f += 2
        e.fsz = 4 * f + 8 * o + 176 * int(e.fn.vararg)

    def _getarg(self, c: str, i: Ins) -> Ref:
        if c == '0':
            return i.arg0
        if c == '1':
            return i.arg1
        if c == '=':
            return i.to
        return die(f'invalid arg letter {c}')

    def _emitcopy(self, r1: Ref, r2: Ref, k: int, e: Amd64EmitEnv) -> None:
        icp = Ins(O.copy, k, r1, r2, R)
        self._emitins(icp, e)

    def _save_rhs(self, i: Ins, e: Amd64EmitEnv) -> Ins:
        # A two-address sub or div would overwrite its right operand. Preserve the
        # allocated instruction and rewrite only the one that needs a scratch.
        tmp = Ins(i.op, i.cls, i.to, i.arg0, TMP(XMM15))
        self._emitf('mov%k %=, %1', tmp, e)
        self._emitf('mov%k %0, %=', tmp, e)
        tmp.arg0 = i.to
        return tmp

    def _emitneg(self, i: Ins, e: Amd64EmitEnv) -> None:
        if not req(i.to, i.arg0):
            self._emitf('mov%k %0, %=', i, e)

        if kbase(i.cls) == 0:
            self._emitf('neg%k %=', i, e)
        elif self._options.textonly:
            # Build the sign mask in the reserved scratch register. No reference to a constant pool.
            self._emitf('pcmpeqd %%xmm15, %%xmm15', i, e)
            if i.cls == KS:
                self._emitf('pslld $31, %%xmm15', i, e)
                self._emitf('xorps %%xmm15, %=', i, e)
            else:
                self._emitf('psllq $63, %%xmm15', i, e)
                self._emitf('xorpd %%xmm15, %=', i, e)
        else:
            self._emit_neg_mask(i, e)

    def _fn_uses_avx2(self, fn: Fn) -> bool:
        if not self._target.avx2:
            return False
        b = fn.start
        while b is not None:
            for i in b.ins:
                if i.cls == KV or is_vec(i.op):
                    return True
            b = b.link
        return False

    def _emit_vred(self, i: Ins, e: Amd64EmitEnv) -> None:
        op = i.op
        if self._target.avx2:
            if op == O.vredaddd:
                self._emitf(
                    'vextractf128 $1, %Y0, %%xmm15\n'
                    '\tvaddpd %X0, %%xmm15, %X=\n'
                    '\tvunpckhpd %X=, %X=, %%xmm15\n'
                    '\tvaddsd %%xmm15, %X=, %X=',
                    i,
                    e,
                )
                return

            if op == O.vredadds:
                self._emitf(
                    'vextractf128 $1, %Y0, %%xmm15\n'
                    '\tvaddps %X0, %%xmm15, %X=\n'
                    '\tvpshufd $238, %X=, %%xmm15\n'
                    '\tvaddps %%xmm15, %X=, %X=\n'
                    '\tvpshufd $85, %X=, %%xmm15\n'
                    '\tvaddss %%xmm15, %X=, %X=',
                    i,
                    e,
                )
                return

            mn = _VRED_INT_MNEM[op]
            if O.vredaddl <= op <= O.vredxorl:
                self._emitf(
                    f'vextracti128 $1, %Y0, %%xmm15\n'
                    f'\tv{mn} %X0, %%xmm15, %X=\n'
                    f'\tvpshufd $238, %X=, %%xmm15\n'
                    f'\tv{mn} %%xmm15, %X=, %X=',
                    i,
                    e,
                )
                return

            if O.vredaddw <= op <= O.vredxorw:
                self._emitf(
                    f'vextracti128 $1, %Y0, %%xmm15\n'
                    f'\tv{mn} %X0, %%xmm15, %X=\n'
                    f'\tvpshufd $238, %X=, %%xmm15\n'
                    f'\tv{mn} %%xmm15, %X=, %X=\n'
                    f'\tvpshufd $85, %X=, %%xmm15\n'
                    f'\tv{mn} %%xmm15, %X=, %X=',
                    i,
                    e,
                )
                return

            if O.vredaddh <= op <= O.vredxorh:
                self._emitf(
                    f'vextracti128 $1, %Y0, %%xmm15\n'
                    f'\tv{mn} %X0, %%xmm15, %X=\n'
                    f'\tvpshufd $238, %X=, %%xmm15\n'
                    f'\tv{mn} %%xmm15, %X=, %X=\n'
                    f'\tvpshufd $85, %X=, %%xmm15\n'
                    f'\tv{mn} %%xmm15, %X=, %X=\n'
                    f'\tvpshuflw $1, %X=, %%xmm15\n'
                    f'\tv{mn} %%xmm15, %X=, %X=',
                    i,
                    e,
                )
                return

            # 32x8-bit byte reduction -> byte 0 of %X=
            self._emitf(
                f'vextracti128 $1, %Y0, %%xmm15\n'
                f'\tv{mn} %X0, %%xmm15, %X=\n'
                f'\tvpshufd $238, %X=, %%xmm15\n'
                f'\tv{mn} %%xmm15, %X=, %X=\n'
                f'\tvpshufd $85, %X=, %%xmm15\n'
                f'\tv{mn} %%xmm15, %X=, %X=\n'
                f'\tvpshuflw $1, %X=, %%xmm15\n'
                f'\tv{mn} %%xmm15, %X=, %X=\n'
                f'\tvpsrldq $1, %X=, %%xmm15\n'
                f'\tv{mn} %%xmm15, %X=, %X=',
                i,
                e,
            )
            return

        if op == O.vredaddd:
            self._emitcopy(i.to, i.arg0, KV, e)
            self._emitf('movhlps %=, %%xmm15', i, e)
            self._emitf('addsd %%xmm15, %=', i, e)
            return

        if op == O.vredadds:
            self._emitf(
                'movhlps %0, %%xmm15\n'
                '\taddps %0, %%xmm15\n'
                '\tpshufd $85, %%xmm15, %=\n'
                '\taddss %%xmm15, %=',
                i,
                e,
            )
            return

        mn = _VRED_INT_MNEM[op]
        if O.vredaddl <= op <= O.vredxorl:
            self._emitf(f'pshufd $238, %0, %%xmm15\n\t{mn} %0, %%xmm15\n\tmovq %%xmm15, %L=', i, e)
            return

        if O.vredaddw <= op <= O.vredxorw:
            self._emitf(
                f'pshufd $238, %0, %%xmm15\n'
                f'\t{mn} %0, %%xmm15\n'
                f'\tpshufd $85, %%xmm15, %=\n'
                f'\t{mn} %%xmm15, %=',
                i,
                e,
            )
            return

        if O.vredaddh <= op <= O.vredxorh:
            self._emitf(
                f'pshufd $238, %0, %%xmm15\n'
                f'\t{mn} %0, %%xmm15\n'
                f'\tpshufd $85, %%xmm15, %=\n'
                f'\t{mn} %%xmm15, %=\n'
                f'\tpshuflw $1, %=, %%xmm15\n'
                f'\t{mn} %%xmm15, %=',
                i,
                e,
            )
            return

        # 16x8-bit byte reduction -> byte 0 of %=
        self._emitf(
            f'pshufd $238, %0, %%xmm15\n'
            f'\t{mn} %0, %%xmm15\n'
            f'\tpshufd $85, %%xmm15, %=\n'
            f'\t{mn} %%xmm15, %=\n'
            f'\tpshuflw $1, %=, %%xmm15\n'
            f'\t{mn} %%xmm15, %=\n'
            f'\tmovaps %=, %%xmm15\n'
            f'\tpsrldq $1, %%xmm15\n'
            f'\t{mn} %%xmm15, %=',
            i,
            e,
        )

    def _emit_vneg(self, i: Ins, e: Amd64EmitEnv) -> None:
        op = i.op
        if self._target.avx2:
            if (sub_mn := _VNEG_INT_SUB.get(op)) is not None:
                self._emitf(f'vpxor %%xmm15, %%xmm15, %%xmm15\n\tv{sub_mn} %Y0, %%ymm15, %Y=', i, e)
                return
            if op == O.vnegd:
                self._emitf(
                    'vpcmpeqd %%ymm15, %%ymm15, %%ymm15\n'
                    '\tvpsllq $63, %%ymm15, %%ymm15\n'
                    '\tvxorpd %%ymm15, %Y0, %Y=',
                    i,
                    e,
                )
                return
            self._emitf(
                'vpcmpeqd %%ymm15, %%ymm15, %%ymm15\n'
                '\tvpslld $31, %%ymm15, %%ymm15\n'
                '\tvxorps %%ymm15, %Y0, %Y=',
                i,
                e,
            )
            return

        if (sub_mn := _VNEG_INT_SUB.get(op)) is not None:
            if req(i.to, i.arg0):
                self._emitf(f'pxor %%xmm15, %%xmm15\n\t{sub_mn} %0, %%xmm15\n\tmovaps %%xmm15, %=', i, e)
            else:
                self._emitf(f'pxor %=, %=\n\t{sub_mn} %0, %=', i, e)
            return

        sh = 'psllq $63' if op == O.vnegd else 'pslld $31'
        xmn = 'xorpd' if op == O.vnegd else 'xorps'
        if req(i.to, i.arg0):
            self._emitf(f'pcmpeqd %%xmm15, %%xmm15\n\t{sh}, %%xmm15\n\t{xmn} %%xmm15, %=', i, e)
        else:
            self._emitf(f'pcmpeqd %=, %=\n\t{sh}, %=\n\t{xmn} %0, %=', i, e)

    def _emit_vabs(self, i: Ins, e: Amd64EmitEnv) -> None:
        op = i.op
        if self._target.avx2:
            if op in (O.vabsw, O.vabsh, O.vabsb):
                self._emit_table(i, e)
                return
            if op == O.vabsd:
                self._emitf(
                    'vpcmpeqd %%ymm15, %%ymm15, %%ymm15\n'
                    '\tvpsrlq $1, %%ymm15, %%ymm15\n'
                    '\tvandpd %%ymm15, %Y0, %Y=',
                    i,
                    e,
                )
                return
            if op == O.vabss:
                self._emitf(
                    'vpcmpeqd %%ymm15, %%ymm15, %%ymm15\n'
                    '\tvpsrld $1, %%ymm15, %%ymm15\n'
                    '\tvandps %%ymm15, %Y0, %Y=',
                    i,
                    e,
                )
                return
            # O.vabsl
            self._emitf(
                'vpxor %%xmm15, %%xmm15, %%xmm15\n'
                '\tvpcmpgtq %Y0, %%ymm15, %%ymm15\n'
                '\tvpxor %%ymm15, %Y0, %Y=\n'
                '\tvpsubq %%ymm15, %Y=, %Y=',
                i,
                e,
            )
            return

        if op in (O.vabsd, O.vabss):
            sh = 'psrlq $1' if op == O.vabsd else 'psrld $1'
            amn = 'andpd' if op == O.vabsd else 'andps'
            if req(i.to, i.arg0):
                self._emitf(f'pcmpeqd %%xmm15, %%xmm15\n\t{sh}, %%xmm15\n\t{amn} %%xmm15, %X=', i, e)
            else:
                self._emitf(f'pcmpeqd %X=, %X=\n\t{sh}, %X=\n\t{amn} %X0, %X=', i, e)
            return

        if op == O.vabsl:
            self._emitf(
                'movaps %X0, %%xmm15\n\tpsrad $31, %%xmm15\n\tpshufd $245, %%xmm15, %%xmm15',
                i,
                e,
            )
            sub_mn = 'psubq'
        elif op == O.vabsw:
            self._emitf('movaps %X0, %%xmm15\n\tpsrad $31, %%xmm15', i, e)
            sub_mn = 'psubd'
        elif op == O.vabsh:
            self._emitf('movaps %X0, %%xmm15\n\tpsraw $15, %%xmm15', i, e)
            sub_mn = 'psubw'
        else:
            # O.vabsb
            self._emitf('pxor %%xmm15, %%xmm15\n\tpcmpgtb %X0, %%xmm15', i, e)
            sub_mn = 'psubb'

        if not req(i.to, i.arg0):
            self._emitf('movaps %X0, %X=', i, e)
        self._emitf(f'pxor %%xmm15, %X=\n\t{sub_mn} %%xmm15, %X=', i, e)

    def _emitins(self, i: Ins, e: Amd64EmitEnv) -> None:  # noqa: C901
        if i.op == O.nop:
            # just do nothing for nops, they are inserted by some passes
            return

        if i.op == O.mul:
            # Use the three-address form of multiplication when possible.
            if rtype(i.arg1) == RCON:
                i = Ins(i.op, i.cls, i.to, i.arg1, i.arg0)

            if kbase(i.cls) == 0 and rtype(i.arg0) == RCON and rtype(i.arg1) == RTMP:
                # only available for ints
                self._emitf('imul%k %0, %1, %=', i, e)
                return

            self._emit_table(i, e)
            return

        if i.op == O.sub:
            # we have to use the negation trick to handle some 3-address subtractions
            if req(i.to, i.arg1) and not req(i.arg0, i.to):
                if kbase(i.cls) == 1 and self._options.textonly:
                    # (the textonly extension) subtract from xmm15 holding the subtrahend, as div does
                    i = self._save_rhs(i, e)
                    self._emit_table(i, e)
                    return

                ineg = Ins(O.neg, i.cls, i.to, i.to, R)
                self._emitins(ineg, e)
                self._emitf('add%k %0, %=', i, e)
                return

            self._emit_table(i, e)
            return

        if i.op == O.neg:
            self._emitneg(i, e)
            return

        if i.op in _VNONCOMM_OPS:
            if not self._target.avx2 and req(i.to, i.arg1) and not req(i.to, i.arg0):
                self._emitcopy(TMP(XMM15), i.arg1, KV, e)
                i = Ins(i.op, i.cls, i.to, i.arg0, TMP(XMM15))
            self._emit_table(i, e)
            return

        if O.vnegl <= i.op <= O.vnegs:
            self._emit_vneg(i, e)
            return

        if is_vabs(i.op):
            self._emit_vabs(i, e)
            return

        if is_vred(i.op):
            self._emit_vred(i, e)
            return

        if i.op == O.div:
            # use xmm15 to adjust the instruction when the conversion to 2-address in emitf() would fail
            if req(i.to, i.arg1):
                i = self._save_rhs(i, e)

            self._emit_table(i, e)
            return

        if i.op == O.copy:
            # copies are used for many things; see my note to understand how to load big constants:
            # https://c9x.me/notes/2015-09-19.html
            check(rtype(i.to) != RMEM)
            if req(i.to, R) or req(i.arg0, R):
                return
            if req(i.to, i.arg0):
                return
            t0 = rtype(i.arg0)
            if i.cls == KV:
                # whole-register moves; spill slots are only guaranteed 8-byte alignment
                if self._target.avx2:
                    if is_reg(i.to) and t0 == RTMP:
                        self._emitf('vmovaps %Y0, %Y=', i, e)
                    elif is_reg(i.to) or t0 == RTMP:
                        self._emitf('vmovups %Y0, %Y=', i, e)
                    else:
                        self._emitf('vmovups %0, %%ymm15', i, e)
                        self._emitf('vmovups %%ymm15, %=', i, e)
                elif is_reg(i.to) and t0 == RTMP:
                    self._emitf('movaps %0, %=', i, e)
                elif is_reg(i.to) or t0 == RTMP:
                    self._emitf('movups %0, %=', i, e)
                else:
                    self._emitf('movups %0, %%xmm15', i, e)
                    self._emitf('movups %%xmm15, %=', i, e)
                return

            if kbase(i.cls) == 1 and t0 == RCON:
                check(e.fn.con[ref_val(i.arg0)].type == CBITS and e.fn.con[ref_val(i.arg0)].bits == 0)
                if is_reg(i.to):
                    self._emitf('xorps %=, %=' if i.cls == KS else 'xorpd %=, %=', i, e)
                else:
                    self._emitf('movl $0, %=' if i.cls == KS else 'movq $0, %=', i, e)

                return

            if i.cls == KL and t0 == RCON and e.fn.con[ref_val(i.arg0)].type == CBITS:
                val = e.fn.con[ref_val(i.arg0)].bits
                if is_reg(i.to) and 0 <= val <= 0xFFFFFFFF:
                    self._emitf('movl %W0, %W=', i, e)
                    return

                if rtype(i.to) == RSLOT and (val < -(1 << 31) or val > (1 << 31) - 1):
                    self._emitf('movl %0, %=', i, e)
                    self._emitf('movl %0>>32, 4+%=', i, e)
                    return

            if is_reg(i.to) and t0 == RCON and e.fn.con[ref_val(i.arg0)].type == CADDR:
                self._emitf('lea%k %M0, %=', i, e)
                return

            if rtype(i.to) == RSLOT and t0 in (RSLOT, RMEM):
                i = Ins(i.op, KD if kwide(i.cls) else KS, i.to, i.arg0, TMP(XMM15))
                self._emitf('mov%k %0, %1', i, e)
                self._emitf('mov%k %1, %=', i, e)
                return

            # conveniently, the assembler knows if it should use movabsq when reading movq
            self._emitf('mov%k %0, %=', i, e)
            return

        if i.op == O.addr:
            if rtype(i.arg0) != RCON:
                self._emit_table(i, e)
                return

            self._emit_symbol_addr(i, e)
            return

        if i.op == O.call:
            if e.uses_avx2:
                self._emitf('vzeroupper', i, e)
            # calls simply have a weird syntax in AT&T assembly...
            rt = rtype(i.arg0)
            if rt == RCON:
                self._emit_call_con(i, e)

            elif rt == RTMP:
                self._emitf('callq *%L0', i, e)

            elif rt == RMEM:
                self._emitf('callq *%M0', i, e)

            else:
                die('invalid call argument')

            return

        if i.op == O.salloc:
            # there is no good reason why this is here; maybe we should split Osalloc in 2 different instructions
            # depending on the result
            check(e.fp == RBP)
            self._emitf('subq %L0, %%rsp', i, e)
            if not req(i.to, R):
                self._emitcopy(i.to, TMP(RSP), KL, e)
            return

        if i.op == O.swap:
            if kbase(i.cls) == 0:
                self._emit_table(i, e)
                return

            # for floats, there is no swap instruction so we use xmm15 as a temporary
            self._emitcopy(TMP(XMM15), i.arg0, i.cls, e)
            self._emitcopy(i.arg0, i.arg1, i.cls, e)
            self._emitcopy(i.arg1, TMP(XMM15), i.cls, e)
            return

        if i.op == O.dbgloc:
            self._emit_dbgloc(i, e)
            return

        if i.op == O.retaddr:
            self._emit_retaddr(i, e)
            return

        if i.op == O.readtp:
            self._emit_readtp(i, e)
            return

        if i.op == O.jtaddr:
            self._emit_jtaddr(i, e)
            return

        if is_xsel(i.op):
            if req(i.to, i.arg1):
                self._emitf(CMOV[i.op - OXSEL][0], i, e)
            else:
                if not req(i.to, i.arg0):
                    self._emitf('mov %0, %=', i, e)
                self._emitf(CMOV[i.op - OXSEL][1], i, e)

            return

        if i.op == O.xtest and rtype(i.arg0) == RCON:
            c = e.fn.con[ref_val(i.arg0)]
            if c.type == CBITS:
                if 0 <= c.bits <= 127:
                    if is_reg(i.arg1):
                        self._emitf('testb %0, %B1', i, e)
                        return

                    if rtype(i.arg1) in (RSLOT, RMEM):
                        self._emitf('testb %0, %M1', i, e)
                        return

                elif c.bits == 0xFF:
                    if is_reg(i.arg1):
                        self._emitf('cmpb $0, %B1', i, e)
                        return

                    if rtype(i.arg1) in (RSLOT, RMEM):
                        self._emitf('cmpb $0, %M1', i, e)
                        return

        self._emit_table(i, e)

    def _emit_table(self, i: Ins, e: Amd64EmitEnv) -> None:
        # most instructions are just pulled out of the table OMAP
        if self._target.avx2 and (afmt := _AVX2_OMAP_FORMATS.get((i.op, i.cls))) is not None:
            self._emitf(afmt, i, e)
            return

        fmt = OMAP_FORMATS.get((i.op, i.cls))
        if fmt is None:
            # (not in the table - or a class that is none of the four, which the search has its own answer for)
            fmt = omap_format(i.op, i.cls)
            if fmt is None:
                die(f'no match for {optab[i.op].name}({"wlsd???v"[i.cls]})')

        self._emitf(fmt, i, e)

    @abc.abstractmethod
    def _emitf(self, s: str, i: Ins, e: Amd64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _emit_neg_mask(self, i: Ins, e: Amd64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _emit_symbol_addr(self, i: Ins, e: Amd64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _emit_call_con(self, i: Ins, e: Amd64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _emit_dbgloc(self, i: Ins, e: Amd64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _emit_retaddr(self, i: Ins, e: Amd64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _emit_readtp(self, i: Ins, e: Amd64EmitEnv) -> None:
        raise NotImplementedError

    @abc.abstractmethod
    def _emit_jtaddr(self, i: Ins, e: Amd64EmitEnv) -> None:
        raise NotImplementedError
