"""
The amd64 instruction spec table - the declarative forms the encoder and decoder walk. Forms are emitted in encode
priority order (first match wins), so for a given mnemonic the shorter/canonical encodings precede the longer ones
(reg-reg uses the MR store-form, small immediates use the sign-extended imm8 form, ...), matching llvm-mc's choices.

Every form is proven against llvm-mc by the sweep tests; nothing here is trusted by transcription alone.
"""
import typing as ta

from .forms import AccRole
from .forms import Amd64Encoding
from .forms import FixedImmRole
from .forms import FixedRegRole
from .forms import ImmRole
from .forms import OperandRole
from .forms import OpRegRole
from .forms import RegRole
from .forms import RelRole
from .forms import RmRole
from .forms import VexRole
from .registers import Amd64RegisterClass as C  # noqa: N817
from .registers import Amd64Registers as R  # noqa: N817


##
# condition codes: (tttn, primary mnemonic suffix, accepted alias suffixes)

CONDITION_CODES: ta.Sequence[tuple[int, str, tuple[str, ...]]] = (
    (0x0, 'o', ()),
    (0x1, 'no', ()),
    (0x2, 'b', ('c', 'nae')),
    (0x3, 'ae', ('nb', 'nc')),
    (0x4, 'e', ('z',)),
    (0x5, 'ne', ('nz',)),
    (0x6, 'be', ('na',)),
    (0x7, 'a', ('nbe',)),
    (0x8, 's', ()),
    (0x9, 'ns', ()),
    (0xa, 'p', ('pe',)),
    (0xb, 'np', ('po',)),
    (0xc, 'l', ('nge',)),
    (0xd, 'ge', ('nl',)),
    (0xe, 'le', ('ng',)),
    (0xf, 'g', ('nle',)),
)


# (suffix, width, gpr operand-size prefixes, rex_w, opsize16)
_GPR_WIDTHS: ta.Sequence[tuple[str, int, tuple[int, ...], bool, bool]] = (
    ('b', 8, (), False, False),
    ('w', 16, (0x66,), False, True),
    ('l', 32, (), False, False),
    ('q', 64, (), True, False),
)


##


class _Builder:
    def __init__(self) -> None:
        super().__init__()

        self._specs: list[Amd64Encoding] = []

    def add(
            self,
            mnemonic: str,
            opcode: tuple[int, ...],
            roles: tuple[OperandRole, ...] = (),
            *,
            prefixes: tuple[int, ...] = (),
            rex_w: bool = False,
            modrm_ext: int | None = None,
            opsize16: bool = False,
            priority: int = 0,
            suffix: tuple[int, ...] = (),
            forbid_rex_b: bool = False,
            require_mod_reg: bool = False,
            require_mod_mem: bool = False,
    ) -> None:
        self._specs.append(Amd64Encoding(
            mnemonic=mnemonic,
            prefixes=prefixes,
            rex_w=rex_w,
            opcode=opcode,
            roles=roles,
            modrm_ext=modrm_ext,
            priority=priority,
            opsize16=opsize16,
            suffix=suffix,
            forbid_rex_b=forbid_rex_b,
            require_mod_reg=require_mod_reg,
            require_mod_mem=require_mod_mem,
        ))

    def add_vex(
            self,
            mnemonic: str,
            opcode: int,
            roles: tuple[OperandRole, ...] = (),
            *,
            vex_map: int = 1,
            vex_pp: int = 0,
            vex_l: int = 0,
            vex_w: int = 0,
            vex_wig: bool = False,
            vex_alt_op: int = -1,
            vex_alt_pp: int = -1,
            vex_commute: bool = False,
            modrm_ext: int | None = None,
            priority: int = 0,
            require_mod_reg: bool = False,
            require_mod_mem: bool = False,
    ) -> None:
        self._specs.append(Amd64Encoding(
            mnemonic=mnemonic,
            prefixes=(),
            rex_w=False,
            opcode=(opcode,),
            roles=roles,
            modrm_ext=modrm_ext,
            priority=priority,
            require_mod_reg=require_mod_reg,
            require_mod_mem=require_mod_mem,
            vex_map=vex_map,
            vex_pp=vex_pp,
            vex_l=vex_l,
            vex_w=vex_w,
            vex_wig=vex_wig,
            vex_alt_op=vex_alt_op,
            vex_alt_pp=vex_alt_pp,
            vex_commute=vex_commute,
        ))

    def build(self) -> tuple[Amd64Encoding, ...]:
        return tuple(self._specs)


def _reg(cls: C, width: int) -> RegRole:
    return RegRole(cls, width)


def _rm(cls: C, width: int, *, reg_ok: bool = True, mem_ok: bool = True) -> RmRole:
    return RmRole(cls, width, reg_ok, mem_ok)


def _vex(cls: C, width: int) -> VexRole:
    return VexRole(cls, width)


##


def _add_alu(b: _Builder, mnemonic: str, base: int, digit: int) -> None:
    # base is the r/m8,r8 opcode; +1 word/dword/qword, +2/+3 the load directions, +4/+5 the accumulator-immediate
    # shortcuts, 0x80/0x81/0x83 the generic immediate forms
    for suffix, width, prefixes, rex_w, opsize16 in _GPR_WIDTHS:
        mn = mnemonic + suffix
        if width == 8:
            mr, rm, imm_op = base, base + 2, 0x80
        else:
            mr, rm, imm_op = base + 1, base + 3, 0x81
        gp = (C.GPR, width)
        # store form (reg -> r/m); chosen for reg-reg so it matches llvm's canonical encoding
        b.add(mn, (mr,), (_reg(*gp), _rm(*gp)), prefixes=prefixes, rex_w=rex_w, opsize16=opsize16)
        # load form (r/m -> reg)
        b.add(mn, (rm,), (_rm(*gp), _reg(*gp)), prefixes=prefixes, rex_w=rex_w, opsize16=opsize16)
        imm_size = 1 if width == 8 else (2 if width == 16 else 4)
        if width != 8:
            # sign-extended imm8 form (shortest for small immediates)
            b.add(
                mn,
                (0x83,),
                (ImmRole(1, opsize=width), _rm(*gp)),
                prefixes=prefixes,
                rex_w=rex_w,
                opsize16=opsize16,
                modrm_ext=digit,
                priority=20,
            )
        # accumulator-immediate shortcut (no modrm byte) - llvm's choice for $imm32 into the accumulator
        b.add(
            mn,
            (base + (4 if width == 8 else 5),),
            (ImmRole(imm_size, opsize=width), AccRole(width)),
            prefixes=prefixes,
            rex_w=rex_w,
            opsize16=opsize16,
            priority=10,
        )
        # generic immediate form
        b.add(
            mn,
            (imm_op,),
            (ImmRole(imm_size, opsize=width), _rm(*gp)),
            prefixes=prefixes,
            rex_w=rex_w,
            opsize16=opsize16,
            modrm_ext=digit,
        )


def _add_unary(b: _Builder, mnemonic: str, digit: int) -> None:
    for suffix, width, prefixes, rex_w, opsize16 in _GPR_WIDTHS:
        op = 0xf6 if width == 8 else 0xf7
        b.add(
            mnemonic + suffix,
            (op,),
            (_rm(C.GPR, width),),
            prefixes=prefixes,
            rex_w=rex_w,
            opsize16=opsize16,
            modrm_ext=digit,
        )


def _add_shift(b: _Builder, mnemonic: str, digit: int) -> None:
    for suffix, width, prefixes, rex_w, opsize16 in _GPR_WIDTHS:
        op1 = 0xd0 if width == 8 else 0xd1   # shift by 1
        opc = 0xc0 if width == 8 else 0xc1   # shift by imm8
        opcl = 0xd2 if width == 8 else 0xd3  # shift by cl
        gp = _rm(C.GPR, width)
        b.add(
            mnemonic + suffix,
            (op1,),
            (FixedImmRole(1), gp),
            prefixes=prefixes,
            rex_w=rex_w,
            opsize16=opsize16,
            modrm_ext=digit,
            priority=10,
        )
        b.add(
            mnemonic + suffix,
            (opcl,),
            (FixedRegRole(R.CL), gp),
            prefixes=prefixes,
            rex_w=rex_w,
            opsize16=opsize16,
            modrm_ext=digit,
        )
        b.add(
            mnemonic + suffix,
            (opc,),
            (ImmRole(1, signed=False), gp),
            prefixes=prefixes,
            rex_w=rex_w,
            opsize16=opsize16,
            modrm_ext=digit,
        )


def _add_mov(b: _Builder) -> None:
    for suffix, width, prefixes, rex_w, opsize16 in _GPR_WIDTHS:
        mn = 'mov' + suffix
        mr = 0x88 if width == 8 else 0x89
        rm = 0x8a if width == 8 else 0x8b
        mi = 0xc6 if width == 8 else 0xc7
        oi = 0xb0 if width == 8 else 0xb8
        gp = (C.GPR, width)
        b.add(mn, (mr,), (_reg(*gp), _rm(*gp)), prefixes=prefixes, rex_w=rex_w, opsize16=opsize16)
        b.add(mn, (rm,), (_rm(*gp), _reg(*gp)), prefixes=prefixes, rex_w=rex_w, opsize16=opsize16)
        imm_size = 1 if width == 8 else (2 if width == 16 else 4)
        if width == 64:
            # 64-bit: the sign-extended imm32 (C7) form is preferred; movabs (below) handles wider immediates
            b.add(mn, (mi,), (ImmRole(4, opsize=64), _rm(*gp)), rex_w=True, modrm_ext=0, priority=10)
            b.add(mn, (oi,), (ImmRole(8, signed=False), OpRegRole(*gp)), rex_w=True)
        else:
            # narrower: the +rd immediate form is shortest for a register destination
            b.add(
                mn,
                (oi,),
                (ImmRole(imm_size, signed=False, opsize=width), OpRegRole(*gp)),
                prefixes=prefixes,
                rex_w=rex_w,
                opsize16=opsize16,
                priority=10,
            )
            b.add(
                mn,
                (mi,),
                (ImmRole(imm_size, opsize=width), _rm(*gp)),
                prefixes=prefixes,
                rex_w=rex_w,
                opsize16=opsize16,
                modrm_ext=0,
            )
    # movabs imm64 -> reg (priority above movq's b8 form so the b8 opcode disassembles as movabsq)
    b.add('movabsq', (0xb8,), (ImmRole(8, signed=False), OpRegRole(C.GPR, 64)), rex_w=True, priority=5)


def _add_test_imul_and_bitops(b: _Builder) -> None:
    # test (only the MR and MI forms exist)
    for suffix, width, prefixes, rex_w, opsize16 in _GPR_WIDTHS:
        op_mr = 0x84 if width == 8 else 0x85
        op_mi = 0xf6 if width == 8 else 0xf7
        op_acc = 0xa8 if width == 8 else 0xa9
        gp = (C.GPR, width)
        b.add('test' + suffix, (op_mr,), (_reg(*gp), _rm(*gp)), prefixes=prefixes, rex_w=rex_w, opsize16=opsize16)
        # TEST is symmetric: GNU as takes the memory operand first too (`testl -68(%rbp), %r9d`, which qbe emits for a
        # branch on an AND with a spilled operand) and encodes it as the MR form above - so does this
        b.add(
            'test' + suffix,
            (op_mr,),
            (_rm(*gp, reg_ok=False), _reg(*gp)),
            prefixes=prefixes,
            rex_w=rex_w,
            opsize16=opsize16,
        )
        imm_size = 1 if width == 8 else (2 if width == 16 else 4)
        b.add(
            'test' + suffix,
            (op_acc,),
            (ImmRole(imm_size, opsize=width), AccRole(width)),
            prefixes=prefixes,
            rex_w=rex_w,
            opsize16=opsize16,
            priority=10,
        )
        b.add(
            'test' + suffix,
            (op_mi,),
            (ImmRole(imm_size, opsize=width), _rm(*gp)),
            prefixes=prefixes,
            rex_w=rex_w,
            opsize16=opsize16,
            modrm_ext=0,
        )

    # unary
    _add_unary(b, 'not', 2)
    _add_unary(b, 'neg', 3)
    _add_unary(b, 'mul', 4)
    _add_unary(b, 'imul', 5)
    _add_unary(b, 'div', 6)
    _add_unary(b, 'idiv', 7)

    # imul 2-op and 3-op, bit-scan, popcnt
    for suffix, width, prefixes, rex_w, opsize16 in _GPR_WIDTHS:
        if width == 8:
            continue
        gp = (C.GPR, width)
        b.add('imul' + suffix, (0x0f, 0xaf), (_rm(*gp), _reg(*gp)), prefixes=prefixes, rex_w=rex_w, opsize16=opsize16)
        b.add(
            'imul' + suffix,
            (0x6b,),
            (ImmRole(1, opsize=width), _rm(*gp), _reg(*gp)),
            prefixes=prefixes,
            rex_w=rex_w,
            opsize16=opsize16,
            priority=10,
        )
        imm_size = 2 if width == 16 else 4
        b.add(
            'imul' + suffix,
            (0x69,),
            (ImmRole(imm_size, opsize=width), _rm(*gp), _reg(*gp)),
            prefixes=prefixes,
            rex_w=rex_w,
            opsize16=opsize16,
        )
        b.add('bsf' + suffix, (0x0f, 0xbc), (_rm(*gp), _reg(*gp)), prefixes=prefixes, rex_w=rex_w, opsize16=opsize16)
        b.add('bsr' + suffix, (0x0f, 0xbd), (_rm(*gp), _reg(*gp)), prefixes=prefixes, rex_w=rex_w, opsize16=opsize16)
        b.add(
            'popcnt' + suffix,
            (0x0f, 0xb8),
            (_rm(*gp), _reg(*gp)),
            prefixes=(*prefixes, 0xf3),
            rex_w=rex_w,
            opsize16=opsize16,
        )

    # byte-swap (32/64-bit; 16-bit bswap is architecturally undefined on x86-64)
    b.add('bswapl', (0x0f, 0xc8), (OpRegRole(C.GPR, 32),))
    b.add('bswapq', (0x0f, 0xc8), (OpRegRole(C.GPR, 64),), rex_w=True)


def _add_control_xchg_and_misc(b: _Builder) -> None:
    # lea (memory source only; ModRM.mod == 0b11 is architecturally #UD)
    for suffix, width, prefixes, rex_w, opsize16 in _GPR_WIDTHS:
        if width == 8:
            continue
        b.add(
            'lea' + suffix,
            (0x8d,),
            (_rm(C.GPR, width, reg_ok=False), _reg(C.GPR, width)),
            prefixes=prefixes,
            rex_w=rex_w,
            opsize16=opsize16,
            require_mod_mem=True,
        )

    # zero/sign extension (movzx/movsx); AT&T spelling encodes both source and dest widths
    _add_ext(b)

    # sign-extend rax into rdx (for division)
    b.add('cltd', (0x99,))
    b.add('cqto', (0x99,), rex_w=True)
    b.add('cwtl', (0x98,), opsize16=False)
    b.add('cltq', (0x98,), rex_w=True)

    # stack
    b.add('pushq', (0x50,), (OpRegRole(C.GPR, 64),), priority=10)
    b.add('pushq', (0xff,), (_rm(C.GPR, 64),), modrm_ext=6)
    b.add('popq', (0x58,), (OpRegRole(C.GPR, 64),), priority=10)
    b.add('popq', (0x8f,), (_rm(C.GPR, 64),), modrm_ext=0)

    # control flow
    b.add('callq', (0xe8,), (RelRole(4),))
    b.add('callq', (0xff,), (_rm(C.GPR, 64),), modrm_ext=2, priority=10)  # indirect *%reg / *mem
    # rel8 short forms precede rel32 so a literal int8 displacement re-encodes to the short form; a symbolic target
    # is rejected by rel8 (allow_symbol=False) and takes the rel32 form (which carries the relocation)
    b.add('jmp', (0xeb,), (RelRole(1, allow_symbol=False),))
    b.add('jmp', (0xe9,), (RelRole(4),))
    b.add('jmpq', (0xff,), (_rm(C.GPR, 64),), modrm_ext=4, priority=10)
    for tttn, primary, aliases in CONDITION_CODES:
        for cc in (primary, *aliases):
            b.add('j' + cc, (0x70 + tttn,), (RelRole(1, allow_symbol=False),))
            b.add('j' + cc, (0x0f, 0x80 + tttn), (RelRole(4),))

    # setcc / cmovcc (primary spellings and their aliases; cmov takes a width suffix, as gas spells it)
    for tttn, primary, aliases in CONDITION_CODES:
        for cc in (primary, *aliases):
            b.add('set' + cc, (0x0f, 0x90 + tttn), (_rm(C.GPR, 8),), modrm_ext=0)
            for suffix, width, prefixes, rex_w, opsize16 in _GPR_WIDTHS:
                if width == 8:
                    continue
                b.add(
                    'cmov' + cc + suffix,
                    (0x0f, 0x40 + tttn),
                    (_rm(C.GPR, width), _reg(C.GPR, width)),
                    prefixes=prefixes,
                    rex_w=rex_w,
                    opsize16=opsize16,
                )

    # xchg (symmetric, implicitly atomic). With the accumulator, llvm uses the 1-byte 0x90+rd short form; otherwise
    # the (rm, reg) form first so reg-reg pairs encode like llvm (the second operand lands in ModRM.reg).
    for suffix, width, prefixes, rex_w, opsize16 in _GPR_WIDTHS:
        op = 0x86 if width == 8 else 0x87
        gp = (C.GPR, width)
        if width != 8:
            b.add(
                'xchg' + suffix,
                (0x90,),
                (AccRole(width), OpRegRole(*gp)),
                prefixes=prefixes,
                rex_w=rex_w,
                opsize16=opsize16,
                priority=10,
            )
            b.add(
                'xchg' + suffix,
                (0x90,),
                (OpRegRole(*gp), AccRole(width)),
                prefixes=prefixes,
                rex_w=rex_w,
                opsize16=opsize16,
                priority=10,
            )
        b.add('xchg' + suffix, (op,), (_rm(*gp), _reg(*gp)), prefixes=prefixes, rex_w=rex_w, opsize16=opsize16)
        b.add(
            'xchg' + suffix,
            (op,),
            (_reg(*gp), _rm(*gp, reg_ok=False)),
            prefixes=prefixes,
            rex_w=rex_w,
            opsize16=opsize16,
        )

    # misc
    b.add('ret', (0xc3,))
    b.add('leave', (0xc9,))
    b.add('ud2', (0x0f, 0x0b))
    b.add('nop', (0x90,), priority=20, forbid_rex_b=True)  # 0x90 is nop only without rex.b (else xchg rAX, r8+)
    # the multi-byte nops (0f 1f /0), used for alignment fill; needed for disassembling padded code
    b.add('nopl', (0x0f, 0x1f), (_rm(C.GPR, 32),), modrm_ext=0)
    b.add('nopw', (0x0f, 0x1f), (_rm(C.GPR, 16),), modrm_ext=0, opsize16=True, prefixes=(0x66,))
    b.add('endbr64', (0x0f, 0x1e), prefixes=(0xf3,), suffix=(0xfa,))


def _build_specs() -> tuple[Amd64Encoding, ...]:
    b = _Builder()

    # integer alu
    _add_alu(b, 'add', 0x00, 0)
    _add_alu(b, 'or', 0x08, 1)
    _add_alu(b, 'and', 0x20, 4)
    _add_alu(b, 'sub', 0x28, 5)
    _add_alu(b, 'xor', 0x30, 6)
    _add_alu(b, 'cmp', 0x38, 7)

    _add_test_imul_and_bitops(b)

    # shifts & rotates
    _add_shift(b, 'rol', 0)
    _add_shift(b, 'ror', 1)
    _add_shift(b, 'shl', 4)
    _add_shift(b, 'sal', 4)
    _add_shift(b, 'shr', 5)
    _add_shift(b, 'sar', 7)

    # mov family
    _add_mov(b)

    _add_control_xchg_and_misc(b)

    # sse / sse4.1 & avx / avx2
    _add_sse(b)
    _add_avx2(b)

    # atomics
    _add_atomics(b)

    return b.build()


def _add_atomics(b: _Builder) -> None:
    # the lock prefix itself is modeled on Amd64Instruction.lock; these are the read-modify-write carriers used for
    # the free-threaded refcount dance. The starter set; new memory-order/size variants are cheap additional rows.
    for suffix, width, prefixes, rex_w, opsize16 in _GPR_WIDTHS:
        gp = (C.GPR, width)
        xadd = 0xc0 if width == 8 else 0xc1
        cmpxchg = 0xb0 if width == 8 else 0xb1
        b.add('xadd' + suffix, (0x0f, xadd), (_reg(*gp), _rm(*gp)), prefixes=prefixes, rex_w=rex_w, opsize16=opsize16)
        b.add(
            'cmpxchg' + suffix,
            (0x0f, cmpxchg),
            (_reg(*gp), _rm(*gp)),
            prefixes=prefixes,
            rex_w=rex_w,
            opsize16=opsize16,
        )

    # fences and the spin-loop hint (fixed-suffix forms sharing opcode 0f ae)
    b.add('mfence', (0x0f, 0xae), suffix=(0xf0,))
    b.add('lfence', (0x0f, 0xae), suffix=(0xe8,))
    b.add('sfence', (0x0f, 0xae), suffix=(0xf8,))
    b.add('pause', (0x90,), prefixes=(0xf3,))


def _add_ext(b: _Builder) -> None:
    # movzbw/movzbl/movzbq, movzwl/movzwq; movsb*/movsw*; movslq
    src_dsts = (
        ('b', 8, 'w', 16, (0x66,), False),
        ('b', 8, 'l', 32, (), False),
        ('b', 8, 'q', 64, (), True),
        ('w', 16, 'l', 32, (), False),
        ('w', 16, 'q', 64, (), True),
    )
    for ssfx, sw, dsfx, dw, prefixes, rex_w in src_dsts:
        b.add(
            'movz' + ssfx + dsfx,
            (0x0f, 0xb6 if sw == 8 else 0xb7),
            (_rm(C.GPR, sw), _reg(C.GPR, dw)),
            prefixes=prefixes,
            rex_w=rex_w,
        )
        b.add(
            'movs' + ssfx + dsfx,
            (0x0f, 0xbe if sw == 8 else 0xbf),
            (_rm(C.GPR, sw), _reg(C.GPR, dw)),
            prefixes=prefixes,
            rex_w=rex_w,
        )
    # movslq (sign-extend dword to qword): opcode 0x63
    b.add(
        'movslq',
        (0x63,),
        (_rm(C.GPR, 32), _reg(C.GPR, 64)),
        rex_w=True,
    )


def _add_sse(b: _Builder) -> None:
    x = (C.XMM, 128)
    f3 = (0xf3,)
    f2 = (0xf2,)
    p66 = (0x66,)
    # scalar & 128-bit vector moves
    b.add('movss', (0x0f, 0x10), (_rm(*x), _reg(*x)), prefixes=f3)            # load form
    b.add('movss', (0x0f, 0x11), (_reg(*x), _rm(*x, reg_ok=False)), prefixes=f3)  # store form (mem dest)
    b.add('movsd', (0x0f, 0x10), (_rm(*x), _reg(*x)), prefixes=f2)
    b.add('movsd', (0x0f, 0x11), (_reg(*x), _rm(*x, reg_ok=False)), prefixes=f2)
    b.add('movups', (0x0f, 0x10), (_rm(*x), _reg(*x)))               # unaligned 128-bit load (reg dest)
    b.add('movups', (0x0f, 0x11), (_reg(*x), _rm(*x, reg_ok=False)))  # unaligned 128-bit store (mem dest)
    b.add('movupd', (0x0f, 0x10), (_rm(*x), _reg(*x)), prefixes=p66)
    b.add('movupd', (0x0f, 0x11), (_reg(*x), _rm(*x, reg_ok=False)), prefixes=p66)
    b.add('movaps', (0x0f, 0x28), (_rm(*x), _reg(*x)))               # aligned 128-bit load (reg dest)
    b.add('movaps', (0x0f, 0x29), (_reg(*x), _rm(*x, reg_ok=False)))  # aligned 128-bit store (mem dest)
    b.add('movapd', (0x0f, 0x28), (_rm(*x), _reg(*x)), prefixes=p66)
    b.add('movapd', (0x0f, 0x29), (_reg(*x), _rm(*x, reg_ok=False)), prefixes=p66)
    b.add('movdqa', (0x0f, 0x6f), (_rm(*x), _reg(*x)), prefixes=p66)
    b.add('movdqa', (0x0f, 0x7f), (_reg(*x), _rm(*x, reg_ok=False)), prefixes=p66)
    b.add('movdqu', (0x0f, 0x6f), (_rm(*x), _reg(*x)), prefixes=f3)
    b.add('movdqu', (0x0f, 0x7f), (_reg(*x), _rm(*x, reg_ok=False)), prefixes=f3)

    # scalar & packed floating-point arithmetic (f32/f64)
    for mn, pfx, op in (
        ('addss', f3, 0x58), ('addsd', f2, 0x58), ('addps', (), 0x58), ('addpd', p66, 0x58),
        ('subss', f3, 0x5c), ('subsd', f2, 0x5c), ('subps', (), 0x5c), ('subpd', p66, 0x5c),
        ('mulss', f3, 0x59), ('mulsd', f2, 0x59), ('mulps', (), 0x59), ('mulpd', p66, 0x59),
        ('divss', f3, 0x5e), ('divsd', f2, 0x5e), ('divps', (), 0x5e), ('divpd', p66, 0x5e),
        ('sqrtsd', f2, 0x51), ('sqrtps', (), 0x51), ('sqrtpd', p66, 0x51),
        ('minps', (), 0x5d), ('minpd', p66, 0x5d),
        ('maxps', (), 0x5f), ('maxpd', p66, 0x5f),
    ):
        b.add(mn, (0x0f, op), (_rm(*x), _reg(*x)), prefixes=pfx)
    for mn, pfx, op in (
        ('andps', (), 0x54), ('andpd', p66, 0x54),
        ('andnps', (), 0x55), ('andnpd', p66, 0x55),
        ('orps', (), 0x56), ('orpd', p66, 0x56),
        ('xorps', (), 0x57), ('xorpd', p66, 0x57),
    ):
        b.add(mn, (0x0f, op), (_rm(*x), _reg(*x)), prefixes=pfx)

    # packed integer arithmetic (64/32/16/8-bit), 128-bit bitwise, & immediate shifts
    for mn, op in (
        ('paddq', 0xd4), ('psubq', 0xfb),
        ('paddd', 0xfe), ('psubd', 0xfa), ('pmuludq', 0xf4), ('pcmpeqd', 0x76), ('pcmpgtd', 0x66),
        ('paddw', 0xfd), ('psubw', 0xf9), ('paddsw', 0xed), ('psubsw', 0xe9),
        ('paddusw', 0xdd), ('psubusw', 0xd9),
        ('pmullw', 0xd5), ('pmulhw', 0xe5), ('pmulhuw', 0xe4), ('pmaddwd', 0xf5),
        ('pminsw', 0xea), ('pmaxsw', 0xee), ('pavgw', 0xe3), ('pcmpeqw', 0x75), ('pcmpgtw', 0x65),
        ('paddb', 0xfc), ('psubb', 0xf8),
        ('paddsb', 0xec), ('psubsb', 0xe8), ('paddusb', 0xdc), ('psubusb', 0xd8),
        ('pminub', 0xda), ('pmaxub', 0xde), ('pavgb', 0xe0), ('pcmpeqb', 0x74), ('pcmpgtb', 0x64),
        ('psadbw', 0xf6),
        ('packsswb', 0x63), ('packuswb', 0x67), ('packssdw', 0x6b),
        ('pand', 0xdb), ('pandn', 0xdf), ('por', 0xeb), ('pxor', 0xef),
    ):
        b.add(mn, (0x0f, op), (_rm(*x), _reg(*x)), prefixes=p66)
    for mn, op in (
        ('pshufb', 0x00), ('pmaddubsw', 0x04),
        ('pabsb', 0x1c), ('pabsw', 0x1d), ('pabsd', 0x1e),
        ('pmovsxbw', 0x20), ('pmovsxbd', 0x21), ('pmovsxbq', 0x22),
        ('pmovsxwd', 0x23), ('pmovsxwq', 0x24), ('pmovsxdq', 0x25),
        ('pcmpeqq', 0x29), ('packusdw', 0x2b),
        ('pmovzxbw', 0x30), ('pmovzxbd', 0x31), ('pmovzxbq', 0x32),
        ('pmovzxwd', 0x33), ('pmovzxwq', 0x34), ('pmovzxdq', 0x35),
        ('pcmpgtq', 0x37),
        ('pminsb', 0x38), ('pminsd', 0x39), ('pminuw', 0x3a), ('pminud', 0x3b),
        ('pmaxsb', 0x3c), ('pmaxsd', 0x3d), ('pmaxuw', 0x3e), ('pmaxud', 0x3f),
        ('pmulld', 0x40),
    ):
        b.add(mn, (0x0f, 0x38, op), (_rm(*x), _reg(*x)), prefixes=p66)
    for mn, op in (
        ('roundps', 0x08), ('roundpd', 0x09), ('roundss', 0x0a), ('roundsd', 0x0b),
        ('palignr', 0x0f),
    ):
        b.add(mn, (0x0f, 0x3a, op), (ImmRole(1, signed=False), _rm(*x), _reg(*x)), prefixes=p66)
    b.add(
        'pextrw',
        (0x0f, 0xc5),
        (ImmRole(1, signed=False), _rm(*x, mem_ok=False), _reg(C.GPR, 32)),
        prefixes=p66,
        priority=10,
        require_mod_reg=True,
    )
    b.add(
        'pextrw',
        (0x0f, 0x3a, 0x15),
        (ImmRole(1, signed=False), _reg(*x), _rm(C.GPR, 32, reg_ok=False)),
        prefixes=p66,
    )
    b.add('pinsrw', (0x0f, 0xc4), (ImmRole(1, signed=False), _rm(C.GPR, 32), _reg(*x)), prefixes=p66)
    b.add('pextrb', (0x0f, 0x3a, 0x14), (ImmRole(1, signed=False), _reg(*x), _rm(C.GPR, 32)), prefixes=p66)
    b.add('pextrd', (0x0f, 0x3a, 0x16), (ImmRole(1, signed=False), _reg(*x), _rm(C.GPR, 32)), prefixes=p66)
    b.add('pextrq', (0x0f, 0x3a, 0x16), (ImmRole(1, signed=False), _reg(*x), _rm(C.GPR, 64)), prefixes=p66, rex_w=True)
    b.add('pinsrb', (0x0f, 0x3a, 0x20), (ImmRole(1, signed=False), _rm(C.GPR, 32), _reg(*x)), prefixes=p66)
    b.add('pinsrd', (0x0f, 0x3a, 0x22), (ImmRole(1, signed=False), _rm(C.GPR, 32), _reg(*x)), prefixes=p66)
    b.add('pinsrq', (0x0f, 0x3a, 0x22), (ImmRole(1, signed=False), _rm(C.GPR, 64), _reg(*x)), prefixes=p66, rex_w=True)
    for mn, op, ext in (
        ('psllw', 0x71, 6), ('psrlw', 0x71, 2), ('psraw', 0x71, 4),
        ('pslld', 0x72, 6), ('psrld', 0x72, 2), ('psrad', 0x72, 4),
        ('psllq', 0x73, 6), ('psrlq', 0x73, 2), ('pslldq', 0x73, 7), ('psrldq', 0x73, 3),
    ):
        b.add(
            mn,
            (0x0f, op),
            (ImmRole(1, signed=False), _rm(*x, mem_ok=False)),
            prefixes=p66,
            modrm_ext=ext,
            require_mod_reg=True,
        )
    b.add('pmovmskb', (0x0f, 0xd7), (_rm(*x, mem_ok=False), _reg(C.GPR, 32)), prefixes=p66, require_mod_reg=True)

    # lane unpack, dup-move, & shuffle (64/32/16/8-bit)
    for mn, pfx, op in (
        ('unpcklps', (), 0x14), ('unpckhps', (), 0x15),
        ('unpcklpd', p66, 0x14), ('unpckhpd', p66, 0x15),
        ('movddup', f2, 0x12), ('movsldup', f3, 0x12), ('movshdup', f3, 0x16),
        ('punpcklbw', p66, 0x60), ('punpckhbw', p66, 0x68),
        ('punpcklwd', p66, 0x61), ('punpckhwd', p66, 0x69),
        ('punpckldq', p66, 0x62), ('punpckhdq', p66, 0x6a),
        ('punpcklqdq', p66, 0x6c), ('punpckhqdq', p66, 0x6d),
    ):
        b.add(mn, (0x0f, op), (_rm(*x), _reg(*x)), prefixes=pfx)
    b.add('movhlps', (0x0f, 0x12), (_rm(*x, mem_ok=False), _reg(*x)), require_mod_reg=True)
    b.add('movlhps', (0x0f, 0x16), (_rm(*x, mem_ok=False), _reg(*x)), require_mod_reg=True)
    b.add('pshufd', (0x0f, 0x70), (ImmRole(1, signed=False), _rm(*x), _reg(*x)), prefixes=p66)
    b.add('pshuflw', (0x0f, 0x70), (ImmRole(1, signed=False), _rm(*x), _reg(*x)), prefixes=f2)
    b.add('pshufhw', (0x0f, 0x70), (ImmRole(1, signed=False), _rm(*x), _reg(*x)), prefixes=f3)
    b.add('shufps', (0x0f, 0xc6), (ImmRole(1, signed=False), _rm(*x), _reg(*x)))
    b.add('shufpd', (0x0f, 0xc6), (ImmRole(1, signed=False), _rm(*x), _reg(*x)), prefixes=p66)

    # comparisons
    b.add('ucomiss', (0x0f, 0x2e), (_rm(*x), _reg(*x)))
    b.add('ucomisd', (0x0f, 0x2e), (_rm(*x), _reg(*x)), prefixes=p66)

    # conversions
    b.add('cvtss2sd', (0x0f, 0x5a), (_rm(*x), _reg(*x)), prefixes=f3)
    b.add('cvtsd2ss', (0x0f, 0x5a), (_rm(*x), _reg(*x)), prefixes=f2)
    b.add('cvtps2pd', (0x0f, 0x5a), (_rm(*x), _reg(*x)))
    b.add('cvtpd2ps', (0x0f, 0x5a), (_rm(*x), _reg(*x)), prefixes=p66)
    b.add('cvtdq2ps', (0x0f, 0x5b), (_rm(*x), _reg(*x)))
    b.add('cvttps2dq', (0x0f, 0x5b), (_rm(*x), _reg(*x)), prefixes=f3)
    b.add('cvtdq2pd', (0x0f, 0xe6), (_rm(*x), _reg(*x)), prefixes=f3)
    b.add('cvttpd2dq', (0x0f, 0xe6), (_rm(*x), _reg(*x)), prefixes=p66)
    # float -> int (truncating); the dest-width is spelled with an l/q suffix (gas/qbe) - both spellings accepted
    for mn in ('cvttss2si', 'cvttss2sil'):
        b.add(mn, (0x0f, 0x2c), (_rm(*x), _reg(C.GPR, 32)), prefixes=f3)
    b.add('cvttss2siq', (0x0f, 0x2c), (_rm(*x), _reg(C.GPR, 64)), prefixes=f3, rex_w=True)
    for mn in ('cvttsd2si', 'cvttsd2sil'):
        b.add(mn, (0x0f, 0x2c), (_rm(*x), _reg(C.GPR, 32)), prefixes=f2)
    b.add('cvttsd2siq', (0x0f, 0x2c), (_rm(*x), _reg(C.GPR, 64)), prefixes=f2, rex_w=True)
    # int -> float; the source operand-width is spelled with an l/q suffix (the bare gas spelling, which infers it
    # from a register source, is normalized to a suffix by the text frontend)
    b.add('cvtsi2ssl', (0x0f, 0x2a), (_rm(C.GPR, 32), _reg(*x)), prefixes=f3)
    b.add('cvtsi2ssq', (0x0f, 0x2a), (_rm(C.GPR, 64), _reg(*x)), prefixes=f3, rex_w=True)
    b.add('cvtsi2sdl', (0x0f, 0x2a), (_rm(C.GPR, 32), _reg(*x)), prefixes=f2)
    b.add('cvtsi2sdq', (0x0f, 0x2a), (_rm(C.GPR, 64), _reg(*x)), prefixes=f2, rex_w=True)
    # gpr <-> xmm bit moves (movd handles its memory operand through 6e/7e directly)
    b.add('movd', (0x0f, 0x6e), (_rm(C.GPR, 32), _reg(*x)), prefixes=p66)
    b.add('movd', (0x0f, 0x7e), (_reg(*x), _rm(C.GPR, 32)), prefixes=p66)
    # movq gpr <-> xmm: register-only (memory uses the dedicated xmm/m64 forms below, as llvm does)
    b.add('movq', (0x0f, 0x6e), (_rm(C.GPR, 64, mem_ok=False), _reg(*x)), prefixes=p66, rex_w=True, priority=10)
    b.add('movq', (0x0f, 0x7e), (_reg(*x), _rm(C.GPR, 64, mem_ok=False)), prefixes=p66, rex_w=True, priority=10)
    # movq load xmm <- xmm/m64 (F3 0F 7E) and store xmm/m64 <- xmm (66 0F D6)
    b.add('movq', (0x0f, 0x7e), (_rm(*x), _reg(*x)), prefixes=f3)
    b.add('movq', (0x0f, 0xd6), (_reg(*x), _rm(*x)), prefixes=p66)


def _add_avx2(b: _Builder) -> None:
    x = (C.XMM, 128)
    y = (C.YMM, 256)
    widths = ((x, 0), (y, 1))

    # upper-state management
    b.add_vex('vzeroupper', 0x77, vex_map=1, vex_pp=0, vex_l=0, vex_wig=True)
    b.add_vex('vzeroall', 0x77, vex_map=1, vex_pp=0, vex_l=1, vex_wig=True)

    # 128/256-bit moves
    for v, vl in widths:
        for mn, pp, op_ld, op_st in (
            ('vmovups', 0, 0x10, 0x11),
            ('vmovupd', 1, 0x10, 0x11),
            ('vmovaps', 0, 0x28, 0x29),
            ('vmovapd', 1, 0x28, 0x29),
            ('vmovdqa', 1, 0x6f, 0x7f),
            ('vmovdqu', 2, 0x6f, 0x7f),
        ):
            b.add_vex(
                mn,
                op_ld,
                (_rm(*v), _reg(*v)),
                vex_map=1,
                vex_pp=pp,
                vex_l=vl,
                vex_wig=True,
                vex_alt_op=op_st,
            )
            b.add_vex(mn, op_st, (_reg(*v), _rm(*v)), vex_map=1, vex_pp=pp, vex_l=vl, vex_wig=True)

    # scalar VEX moves & gpr <-> xmm moves
    for mn, pp in (('vmovss', 2), ('vmovsd', 3)):
        b.add_vex(
            mn,
            0x10,
            (_rm(*x, reg_ok=False), _reg(*x)),
            vex_map=1,
            vex_pp=pp,
            vex_l=0,
            vex_wig=True,
            require_mod_mem=True,
        )
        b.add_vex(
            mn,
            0x11,
            (_reg(*x), _rm(*x, reg_ok=False)),
            vex_map=1,
            vex_pp=pp,
            vex_l=0,
            vex_wig=True,
            require_mod_mem=True,
        )
        b.add_vex(
            mn,
            0x10,
            (_rm(*x, mem_ok=False), _vex(*x), _reg(*x)),
            vex_map=1,
            vex_pp=pp,
            vex_l=0,
            vex_wig=True,
            vex_alt_op=0x11,
            require_mod_reg=True,
        )
        b.add_vex(
            mn,
            0x11,
            (_reg(*x), _vex(*x), _rm(*x, mem_ok=False)),
            vex_map=1,
            vex_pp=pp,
            vex_l=0,
            vex_wig=True,
            require_mod_reg=True,
        )
    b.add_vex('vmovd', 0x6e, (_rm(C.GPR, 32), _reg(*x)), vex_map=1, vex_pp=1, vex_l=0, vex_w=0)
    b.add_vex('vmovd', 0x7e, (_reg(*x), _rm(C.GPR, 32)), vex_map=1, vex_pp=1, vex_l=0, vex_w=0)
    b.add_vex(
        'vmovq',
        0x6e,
        (_rm(C.GPR, 64, mem_ok=False), _reg(*x)),
        vex_map=1,
        vex_pp=1,
        vex_l=0,
        vex_w=1,
        priority=10,
    )
    b.add_vex(
        'vmovq',
        0x7e,
        (_reg(*x), _rm(C.GPR, 64, mem_ok=False)),
        vex_map=1,
        vex_pp=1,
        vex_l=0,
        vex_w=1,
        priority=10,
    )
    b.add_vex(
        'vmovq',
        0x7e,
        (_rm(*x), _reg(*x)),
        vex_map=1,
        vex_pp=2,
        vex_l=0,
        vex_wig=True,
        vex_alt_op=0xd6,
        vex_alt_pp=1,
    )
    b.add_vex('vmovq', 0xd6, (_reg(*x), _rm(*x)), vex_map=1, vex_pp=1, vex_l=0, vex_wig=True)

    # scalar FP arithmetic (3-operand VEX)
    for mn, pp, op in (
        ('vaddss', 2, 0x58), ('vaddsd', 3, 0x58),
        ('vsubss', 2, 0x5c), ('vsubsd', 3, 0x5c),
        ('vmulss', 2, 0x59), ('vmulsd', 3, 0x59),
        ('vdivss', 2, 0x5e), ('vdivsd', 3, 0x5e),
    ):
        b.add_vex(mn, op, (_rm(*x), _vex(*x), _reg(*x)), vex_map=1, vex_pp=pp, vex_l=0, vex_wig=True)

    # packed FP arithmetic, bitwise, unpack, & shuffle (128/256-bit, f32/f64)
    for v, vl in widths:
        for mn, pp, op, comm in (
            ('vaddps', 0, 0x58, True), ('vaddpd', 1, 0x58, True),
            ('vsubps', 0, 0x5c, False), ('vsubpd', 1, 0x5c, False),
            ('vmulps', 0, 0x59, True), ('vmulpd', 1, 0x59, True),
            ('vdivps', 0, 0x5e, False), ('vdivpd', 1, 0x5e, False),
            ('vminps', 0, 0x5d, False), ('vminpd', 1, 0x5d, False),
            ('vmaxps', 0, 0x5f, False), ('vmaxpd', 1, 0x5f, False),
            ('vandps', 0, 0x54, True), ('vandpd', 1, 0x54, True),
            ('vandnps', 0, 0x55, False), ('vandnpd', 1, 0x55, False),
            ('vorps', 0, 0x56, True), ('vorpd', 1, 0x56, True),
            ('vxorps', 0, 0x57, True), ('vxorpd', 1, 0x57, True),
            ('vunpcklps', 0, 0x14, False), ('vunpcklpd', 1, 0x14, False),
            ('vunpckhps', 0, 0x15, False), ('vunpckhpd', 1, 0x15, False),
        ):
            b.add_vex(
                mn,
                op,
                (_rm(*v), _vex(*v), _reg(*v)),
                vex_map=1,
                vex_pp=pp,
                vex_l=vl,
                vex_wig=True,
                vex_commute=comm,
            )
        b.add_vex('vsqrtps', 0x51, (_rm(*v), _reg(*v)), vex_map=1, vex_pp=0, vex_l=vl, vex_wig=True)
        b.add_vex('vsqrtpd', 0x51, (_rm(*v), _reg(*v)), vex_map=1, vex_pp=1, vex_l=vl, vex_wig=True)
        b.add_vex(
            'vshufps',
            0xc6,
            (ImmRole(1, signed=False), _rm(*v), _vex(*v), _reg(*v)),
            vex_map=1,
            vex_pp=0,
            vex_l=vl,
            vex_wig=True,
        )
        b.add_vex(
            'vshufpd',
            0xc6,
            (ImmRole(1, signed=False), _rm(*v), _vex(*v), _reg(*v)),
            vex_map=1,
            vex_pp=1,
            vex_l=vl,
            vex_wig=True,
        )
    b.add_vex(
        'vmovhlps',
        0x12,
        (_rm(*x, mem_ok=False), _vex(*x), _reg(*x)),
        vex_map=1,
        vex_pp=0,
        vex_l=0,
        vex_wig=True,
        require_mod_reg=True,
    )
    b.add_vex(
        'vmovlhps',
        0x16,
        (_rm(*x, mem_ok=False), _vex(*x), _reg(*x)),
        vex_map=1,
        vex_pp=0,
        vex_l=0,
        vex_wig=True,
        require_mod_reg=True,
    )

    # packed integer arithmetic (64/32/16/8-bit), bitwise, shifts, & movemask (128/256-bit)
    for v, vl in widths:
        for mn, pp, op in (
            ('vmovddup', 3, 0x12),
            ('vmovsldup', 2, 0x12),
            ('vmovshdup', 2, 0x16),
        ):
            b.add_vex(mn, op, (_rm(*v), _reg(*v)), vex_map=1, vex_pp=pp, vex_l=vl, vex_wig=True)

        for mn, op, comm in (
            ('vpaddq', 0xd4, True), ('vpsubq', 0xfb, False),
            ('vpaddd', 0xfe, True), ('vpsubd', 0xfa, False), ('vpmuludq', 0xf4, True),
            ('vpcmpeqd', 0x76, True), ('vpcmpgtd', 0x66, False),
            ('vpaddw', 0xfd, True), ('vpsubw', 0xf9, False),
            ('vpaddsw', 0xed, True), ('vpsubsw', 0xe9, False),
            ('vpaddusw', 0xdd, True), ('vpsubusw', 0xd9, False),
            ('vpmullw', 0xd5, True), ('vpmulhw', 0xe5, True), ('vpmulhuw', 0xe4, True), ('vpmaddwd', 0xf5, True),
            ('vpminsw', 0xea, True), ('vpmaxsw', 0xee, True), ('vpavgw', 0xe3, True),
            ('vpcmpeqw', 0x75, True), ('vpcmpgtw', 0x65, False),
            ('vpaddb', 0xfc, True), ('vpsubb', 0xf8, False),
            ('vpaddsb', 0xec, True), ('vpsubsb', 0xe8, False),
            ('vpaddusb', 0xdc, True), ('vpsubusb', 0xd8, False),
            ('vpminub', 0xda, True), ('vpmaxub', 0xde, True), ('vpavgb', 0xe0, True),
            ('vpcmpeqb', 0x74, True), ('vpcmpgtb', 0x64, False),
            ('vpsadbw', 0xf6, True),
            ('vpacksswb', 0x63, False), ('vpackuswb', 0x67, False), ('vpackssdw', 0x6b, False),
            ('vpand', 0xdb, True), ('vpandn', 0xdf, False), ('vpor', 0xeb, True), ('vpxor', 0xef, True),
            ('vpunpcklbw', 0x60, False), ('vpunpckhbw', 0x68, False),
            ('vpunpcklwd', 0x61, False), ('vpunpckhwd', 0x69, False),
            ('vpunpckldq', 0x62, False), ('vpunpckhdq', 0x6a, False),
            ('vpunpcklqdq', 0x6c, False), ('vpunpckhqdq', 0x6d, False),
        ):
            b.add_vex(
                mn,
                op,
                (_rm(*v), _vex(*v), _reg(*v)),
                vex_map=1,
                vex_pp=1,
                vex_l=vl,
                vex_wig=True,
                vex_commute=comm,
            )

        for mn, op in (
            ('vpshufb', 0x00), ('vpmaddubsw', 0x04),
            ('vpcmpeqq', 0x29), ('vpackusdw', 0x2b), ('vpcmpgtq', 0x37),
            ('vpminsb', 0x38), ('vpminsd', 0x39), ('vpminuw', 0x3a), ('vpminud', 0x3b),
            ('vpmaxsb', 0x3c), ('vpmaxsd', 0x3d), ('vpmaxuw', 0x3e), ('vpmaxud', 0x3f),
            ('vpmulld', 0x40),
        ):
            b.add_vex(mn, op, (_rm(*v), _vex(*v), _reg(*v)), vex_map=2, vex_pp=1, vex_l=vl, vex_wig=True)

        b.add_vex('vpabsb', 0x1c, (_rm(*v), _reg(*v)), vex_map=2, vex_pp=1, vex_l=vl, vex_wig=True)
        b.add_vex('vpabsw', 0x1d, (_rm(*v), _reg(*v)), vex_map=2, vex_pp=1, vex_l=vl, vex_wig=True)
        b.add_vex('vpabsd', 0x1e, (_rm(*v), _reg(*v)), vex_map=2, vex_pp=1, vex_l=vl, vex_wig=True)

        for mn, op, ext in (
            ('vpsllw', 0x71, 6), ('vpsrlw', 0x71, 2), ('vpsraw', 0x71, 4),
            ('vpslld', 0x72, 6), ('vpsrld', 0x72, 2), ('vpsrad', 0x72, 4),
            ('vpsllq', 0x73, 6), ('vpsrlq', 0x73, 2), ('vpslldq', 0x73, 7), ('vpsrldq', 0x73, 3),
        ):
            b.add_vex(
                mn,
                op,
                (ImmRole(1, signed=False), _rm(*v, mem_ok=False), _vex(*v)),
                vex_map=1,
                vex_pp=1,
                vex_l=vl,
                vex_wig=True,
                modrm_ext=ext,
                require_mod_reg=True,
            )

        for mn, pp in (('vpshufd', 1), ('vpshuflw', 3), ('vpshufhw', 2)):
            b.add_vex(
                mn,
                0x70,
                (ImmRole(1, signed=False), _rm(*v), _reg(*v)),
                vex_map=1,
                vex_pp=pp,
                vex_l=vl,
                vex_wig=True,
            )
        b.add_vex(
            'vpalignr',
            0x0f,
            (ImmRole(1, signed=False), _rm(*v), _vex(*v), _reg(*v)),
            vex_map=3,
            vex_pp=1,
            vex_l=vl,
            vex_wig=True,
        )
        for mn, op in (('vroundps', 0x08), ('vroundpd', 0x09)):
            b.add_vex(
                mn,
                op,
                (ImmRole(1, signed=False), _rm(*v), _reg(*v)),
                vex_map=3,
                vex_pp=1,
                vex_l=vl,
                vex_wig=True,
            )
        b.add_vex(
            'vpmovmskb',
            0xd7,
            (_rm(*v, mem_ok=False), _reg(C.GPR, 32)),
            vex_map=1,
            vex_pp=1,
            vex_l=vl,
            vex_wig=True,
            require_mod_reg=True,
        )

    for mn, op in (('vroundss', 0x0a), ('vroundsd', 0x0b)):
        b.add_vex(
            mn,
            op,
            (ImmRole(1, signed=False), _rm(*x), _vex(*x), _reg(*x)),
            vex_map=3,
            vex_pp=1,
            vex_l=0,
            vex_wig=True,
        )

    # broadcasts & widening zero/sign-extensions (128/256-bit)
    for mn, op in (
        ('vbroadcastss', 0x18),
        ('vpbroadcastb', 0x78),
        ('vpbroadcastw', 0x79),
        ('vpbroadcastd', 0x58),
        ('vpbroadcastq', 0x59),
        ('vpmovsxbw', 0x20),
        ('vpmovsxbd', 0x21),
        ('vpmovsxbq', 0x22),
        ('vpmovsxwd', 0x23),
        ('vpmovsxwq', 0x24),
        ('vpmovsxdq', 0x25),
        ('vpmovzxbw', 0x30),
        ('vpmovzxbd', 0x31),
        ('vpmovzxbq', 0x32),
        ('vpmovzxwd', 0x33),
        ('vpmovzxwq', 0x34),
        ('vpmovzxdq', 0x35),
    ):
        b.add_vex(mn, op, (_rm(*x), _reg(*x)), vex_map=2, vex_pp=1, vex_l=0, vex_w=0)
        b.add_vex(mn, op, (_rm(*x), _reg(*y)), vex_map=2, vex_pp=1, vex_l=1, vex_w=0)
    b.add_vex('vbroadcastsd', 0x19, (_rm(*x), _reg(*y)), vex_map=2, vex_pp=1, vex_l=1, vex_w=0)

    # lane extract & insert (128-bit)
    b.add_vex(
        'vpextrw',
        0xc5,
        (ImmRole(1, signed=False), _rm(*x, mem_ok=False), _reg(C.GPR, 32)),
        vex_map=1,
        vex_pp=1,
        vex_l=0,
        vex_wig=True,
        priority=10,
        require_mod_reg=True,
    )
    b.add_vex(
        'vpextrw',
        0x15,
        (ImmRole(1, signed=False), _reg(*x), _rm(C.GPR, 32, reg_ok=False)),
        vex_map=3,
        vex_pp=1,
        vex_l=0,
        vex_w=0,
    )
    b.add_vex(
        'vpinsrw',
        0xc4,
        (ImmRole(1, signed=False), _rm(C.GPR, 32), _vex(*x), _reg(*x)),
        vex_map=1,
        vex_pp=1,
        vex_l=0,
        vex_wig=True,
    )
    for mn, op, gw, vw in (
        ('vpextrb', 0x14, 32, 0),
        ('vpextrd', 0x16, 32, 0),
        ('vpextrq', 0x16, 64, 1),
    ):
        b.add_vex(
            mn,
            op,
            (ImmRole(1, signed=False), _reg(*x), _rm(C.GPR, gw)),
            vex_map=3,
            vex_pp=1,
            vex_l=0,
            vex_w=vw,
        )
    b.add_vex(
        'vpinsrb',
        0x20,
        (ImmRole(1, signed=False), _rm(C.GPR, 32), _vex(*x), _reg(*x)),
        vex_map=3,
        vex_pp=1,
        vex_l=0,
        vex_w=0,
    )
    b.add_vex(
        'vpinsrd',
        0x22,
        (ImmRole(1, signed=False), _rm(C.GPR, 32), _vex(*x), _reg(*x)),
        vex_map=3,
        vex_pp=1,
        vex_l=0,
        vex_w=0,
    )
    b.add_vex(
        'vpinsrq',
        0x22,
        (ImmRole(1, signed=False), _rm(C.GPR, 64), _vex(*x), _reg(*x)),
        vex_map=3,
        vex_pp=1,
        vex_l=0,
        vex_w=1,
    )

    # variable per-lane shifts & FMA3 (128/256-bit)
    for v, vl in widths:
        for mn, op, vw in (
            ('vpsrlvd', 0x45, 0), ('vpsrlvq', 0x45, 1),
            ('vpsravd', 0x46, 0),
            ('vpsllvd', 0x47, 0), ('vpsllvq', 0x47, 1),
            ('vfmadd213ps', 0xa8, 0), ('vfmadd213pd', 0xa8, 1),
            ('vfmadd231ps', 0xb8, 0), ('vfmadd231pd', 0xb8, 1),
            ('vfmsub213ps', 0xaa, 0), ('vfmsub213pd', 0xaa, 1),
            ('vfmsub231ps', 0xba, 0), ('vfmsub231pd', 0xba, 1),
        ):
            b.add_vex(mn, op, (_rm(*v), _vex(*v), _reg(*v)), vex_map=2, vex_pp=1, vex_l=vl, vex_w=vw)

    # 256-bit cross-lane extract, insert, & permute
    for mn, op in (('vextractf128', 0x19), ('vextracti128', 0x39)):
        b.add_vex(
            mn,
            op,
            (ImmRole(1, signed=False), _reg(*y), _rm(*x)),
            vex_map=3,
            vex_pp=1,
            vex_l=1,
            vex_w=0,
        )
    for mn, op in (('vinsertf128', 0x18), ('vinserti128', 0x38)):
        b.add_vex(
            mn,
            op,
            (ImmRole(1, signed=False), _rm(*x), _vex(*y), _reg(*y)),
            vex_map=3,
            vex_pp=1,
            vex_l=1,
            vex_w=0,
        )
    for mn, op in (('vperm2f128', 0x06), ('vperm2i128', 0x46)):
        b.add_vex(
            mn,
            op,
            (ImmRole(1, signed=False), _rm(*y), _vex(*y), _reg(*y)),
            vex_map=3,
            vex_pp=1,
            vex_l=1,
            vex_w=0,
        )
    for mn, op in (('vpermq', 0x00), ('vpermpd', 0x01)):
        b.add_vex(
            mn,
            op,
            (ImmRole(1, signed=False), _rm(*y), _reg(*y)),
            vex_map=3,
            vex_pp=1,
            vex_l=1,
            vex_w=1,
        )
    for mn, op in (('vpermps', 0x16), ('vpermd', 0x36)):
        b.add_vex(mn, op, (_rm(*y), _vex(*y), _reg(*y)), vex_map=2, vex_pp=1, vex_l=1, vex_w=0)

    # packed conversions (128/256-bit)
    for v, vl in widths:
        b.add_vex('vcvtdq2ps', 0x5b, (_rm(*v), _reg(*v)), vex_map=1, vex_pp=0, vex_l=vl, vex_wig=True)
        b.add_vex('vcvttps2dq', 0x5b, (_rm(*v), _reg(*v)), vex_map=1, vex_pp=2, vex_l=vl, vex_wig=True)
    b.add_vex('vcvtps2pd', 0x5a, (_rm(*x), _reg(*x)), vex_map=1, vex_pp=0, vex_l=0, vex_wig=True)
    b.add_vex('vcvtps2pd', 0x5a, (_rm(*x), _reg(*y)), vex_map=1, vex_pp=0, vex_l=1, vex_wig=True)
    b.add_vex(
        'vcvtpd2ps',
        0x5a,
        (_rm(*x, mem_ok=False), _reg(*x)),
        vex_map=1,
        vex_pp=1,
        vex_l=0,
        vex_wig=True,
        require_mod_reg=True,
    )
    b.add_vex(
        'vcvtpd2ps',
        0x5a,
        (_rm(*y, mem_ok=False), _reg(*x)),
        vex_map=1,
        vex_pp=1,
        vex_l=1,
        vex_wig=True,
        require_mod_reg=True,
    )
    b.add_vex(
        'vcvtpd2psx',
        0x5a,
        (_rm(*x, reg_ok=False), _reg(*x)),
        vex_map=1,
        vex_pp=1,
        vex_l=0,
        vex_wig=True,
        require_mod_mem=True,
    )
    b.add_vex(
        'vcvtpd2psy',
        0x5a,
        (_rm(*y, reg_ok=False), _reg(*x)),
        vex_map=1,
        vex_pp=1,
        vex_l=1,
        vex_wig=True,
        require_mod_mem=True,
    )
    b.add_vex('vcvtdq2pd', 0xe6, (_rm(*x), _reg(*x)), vex_map=1, vex_pp=2, vex_l=0, vex_wig=True)
    b.add_vex('vcvtdq2pd', 0xe6, (_rm(*x), _reg(*y)), vex_map=1, vex_pp=2, vex_l=1, vex_wig=True)
    b.add_vex(
        'vcvttpd2dq',
        0xe6,
        (_rm(*x, mem_ok=False), _reg(*x)),
        vex_map=1,
        vex_pp=1,
        vex_l=0,
        vex_wig=True,
        require_mod_reg=True,
    )
    b.add_vex(
        'vcvttpd2dq',
        0xe6,
        (_rm(*y, mem_ok=False), _reg(*x)),
        vex_map=1,
        vex_pp=1,
        vex_l=1,
        vex_wig=True,
        require_mod_reg=True,
    )
    b.add_vex(
        'vcvttpd2dqx',
        0xe6,
        (_rm(*x, reg_ok=False), _reg(*x)),
        vex_map=1,
        vex_pp=1,
        vex_l=0,
        vex_wig=True,
        require_mod_mem=True,
    )
    b.add_vex(
        'vcvttpd2dqy',
        0xe6,
        (_rm(*y, reg_ok=False), _reg(*x)),
        vex_map=1,
        vex_pp=1,
        vex_l=1,
        vex_wig=True,
        require_mod_mem=True,
    )


##


AMD64_INSTRUCTION_SPECS: tuple[Amd64Encoding, ...] = _build_specs()


def _build_specs_by_mnemonic() -> ta.Mapping[str, tuple[Amd64Encoding, ...]]:
    out: dict[str, list[Amd64Encoding]] = {}
    for s in sorted(AMD64_INSTRUCTION_SPECS, key=lambda s: -s.priority):
        out.setdefault(s.mnemonic, []).append(s)
    return frozendict({k: tuple(v) for k, v in out.items()})


AMD64_SPECS_BY_MNEMONIC: ta.Mapping[str, tuple[Amd64Encoding, ...]] = _build_specs_by_mnemonic()
