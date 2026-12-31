"""
SIMD (SSE2/SSE4.1/AVX/AVX2 on amd64, 64/32/8-bit NEON on arm64): encoding against llvm-mc, decode & disassembly
round-trips, canonical alias disassembly, and full text-assembly -> disassemble -> reassemble parity across ELF and
Mach-O.
"""
from ..arch.amd64.assembler import Amd64Assembler
from ..arch.amd64.decoding import decode_amd64_word
from ..arch.amd64.encoding import encode_amd64_instruction
from ..arch.amd64.instructions import Amd64Instruction
from ..arch.amd64.operands import Amd64Segment
from ..arch.amd64.operands import mem
from ..arch.amd64.printing import format_amd64_instruction
from ..arch.amd64.registers import Amd64Registers as AR  # noqa: N814,N817
from ..arch.arm64.assembler import Arm64Assembler
from ..arch.arm64.decoding import decode_arm64_instruction
from ..arch.arm64.encoding import encode_arm64_instruction
from ..arch.arm64.instructions import Arm64Instruction
from ..arch.arm64.operands import Arm64MemOffset
from ..arch.arm64.operands import Arm64MemPostIndex
from ..arch.arm64.operands import Arm64MemPreIndex
from ..arch.arm64.operands import Arm64MemReg
from ..arch.arm64.operands import Arm64ShiftedImmediate
from ..arch.arm64.operands import Arm64VecElem
from ..arch.arm64.operands import Arm64VecElemKind
from ..arch.arm64.operands import Arm64VecRegList
from ..arch.arm64.printing import format_arm64_instruction
from ..arch.arm64.registers import Arm64RegisterKind
from ..arch.arm64.registers import Arm64Registers as XR  # noqa: N814,N817
from ..arches import Arch
from ..dialects import AsmDialect
from ..disasm.listings import disassemble_listing
from ..disasm.sweeps import disassemble
from ..objfmts.elf.reading import ElfReader
from ..objfmts.elf.writing import ElfWriter
from ..objfmts.macho.reading import MachoReader
from ..objfmts.macho.writing import MachoWriter
from ..sections import SectionKind
from ..text.parsing import assemble_text
from .tools.llvmmc import assemble_encodings
from .tools.llvmmc import assemble_object


def _amd64_sse2_cases():
    rdi = AR.RDI
    m0 = mem(base=rdi)
    m16 = mem(base=AR.RBP, disp=-32)
    m_sib = mem(base=AR.R8, index=AR.R9, scale=8, disp=16)
    return [
        # 128-bit moves (aligned & unaligned, float & integer)
        Amd64Instruction('movups', (m0, AR.XMM0)),
        Amd64Instruction('movups', (AR.XMM15, m16)),
        Amd64Instruction('movups', (AR.XMM8, AR.XMM1)),
        Amd64Instruction('movupd', (m_sib, AR.XMM2)),
        Amd64Instruction('movupd', (AR.XMM2, m_sib)),
        Amd64Instruction('movdqa', (m16, AR.XMM3)),
        Amd64Instruction('movdqa', (AR.XMM3, m16)),
        Amd64Instruction('movdqa', (AR.XMM12, AR.XMM4)),
        Amd64Instruction('movdqu', (m0, AR.XMM5)),
        Amd64Instruction('movdqu', (AR.XMM5, m0)),

        # packed f64 arithmetic & bitwise
        Amd64Instruction('addpd', (AR.XMM1, AR.XMM0)),
        Amd64Instruction('addpd', (m0, AR.XMM9)),
        Amd64Instruction('subpd', (AR.XMM15, AR.XMM2)),
        Amd64Instruction('mulpd', (AR.XMM3, AR.XMM10)),
        Amd64Instruction('divpd', (AR.XMM4, AR.XMM11)),
        Amd64Instruction('sqrtpd', (AR.XMM5, AR.XMM12)),
        Amd64Instruction('minpd', (AR.XMM6, AR.XMM13)),
        Amd64Instruction('maxpd', (AR.XMM7, AR.XMM14)),
        Amd64Instruction('andpd', (AR.XMM0, AR.XMM1)),
        Amd64Instruction('andnpd', (AR.XMM2, AR.XMM3)),
        Amd64Instruction('orpd', (AR.XMM4, AR.XMM5)),

        # packed i64 arithmetic, bitwise, & shift
        Amd64Instruction('paddq', (AR.XMM1, AR.XMM0)),
        Amd64Instruction('paddq', (m_sib, AR.XMM8)),
        Amd64Instruction('psubq', (AR.XMM9, AR.XMM2)),
        Amd64Instruction('pand', (AR.XMM3, AR.XMM4)),
        Amd64Instruction('pandn', (AR.XMM5, AR.XMM6)),
        Amd64Instruction('por', (AR.XMM7, AR.XMM8)),
        Amd64Instruction('pxor', (AR.XMM15, AR.XMM15)),
        Amd64Instruction('psrlq', (32, AR.XMM10)),

        # broadcast, unpack, lane-move, & shuffle
        Amd64Instruction('punpcklqdq', (AR.XMM0, AR.XMM0)),
        Amd64Instruction('punpckhqdq', (AR.XMM8, AR.XMM9)),
        Amd64Instruction('unpcklpd', (AR.XMM1, AR.XMM1)),
        Amd64Instruction('unpckhpd', (m0, AR.XMM10)),
        Amd64Instruction('movhlps', (AR.XMM1, AR.XMM15)),
        Amd64Instruction('movlhps', (AR.XMM14, AR.XMM2)),
        Amd64Instruction('pshufd', (238, AR.XMM0, AR.XMM15)),
        Amd64Instruction('pshufd', (0x4e, m16, AR.XMM8)),
        Amd64Instruction('shufpd', (1, AR.XMM1, AR.XMM2)),
        Amd64Instruction('shufpd', (3, m0, AR.XMM12)),
    ]


def _amd64_sse32_8_cases():
    m0 = mem(base=AR.RDI)
    m16 = mem(base=AR.RBP, disp=-16)
    return [
        # 32-bit packed FP & conversions
        Amd64Instruction('addps', (AR.XMM1, AR.XMM0)),
        Amd64Instruction('subps', (m0, AR.XMM9)),
        Amd64Instruction('mulps', (AR.XMM15, AR.XMM2)),
        Amd64Instruction('divps', (AR.XMM3, AR.XMM10)),
        Amd64Instruction('sqrtps', (AR.XMM4, AR.XMM11)),
        Amd64Instruction('minps', (AR.XMM5, AR.XMM12)),
        Amd64Instruction('maxps', (AR.XMM6, AR.XMM13)),
        Amd64Instruction('andps', (AR.XMM0, AR.XMM1)),
        Amd64Instruction('andnps', (AR.XMM2, AR.XMM3)),
        Amd64Instruction('orps', (AR.XMM4, AR.XMM5)),
        Amd64Instruction('unpcklps', (AR.XMM7, AR.XMM8)),
        Amd64Instruction('unpckhps', (m16, AR.XMM9)),
        Amd64Instruction('shufps', (0xe4, AR.XMM1, AR.XMM14)),
        Amd64Instruction('cvtdq2ps', (AR.XMM0, AR.XMM8)),
        Amd64Instruction('cvttps2dq', (m0, AR.XMM9)),
        Amd64Instruction('cvtps2pd', (AR.XMM2, AR.XMM10)),
        Amd64Instruction('cvtpd2ps', (AR.XMM3, AR.XMM11)),

        # 32-bit & 8-bit packed integer, SSE4.1 0F38 / 0F3A
        Amd64Instruction('paddd', (AR.XMM1, AR.XMM0)),
        Amd64Instruction('psubd', (m0, AR.XMM8)),
        Amd64Instruction('pmulld', (AR.XMM2, AR.XMM9)),
        Amd64Instruction('pmuludq', (AR.XMM3, AR.XMM10)),
        Amd64Instruction('pminsd', (AR.XMM4, AR.XMM11)),
        Amd64Instruction('pmaxsd', (AR.XMM5, AR.XMM12)),
        Amd64Instruction('pminud', (m16, AR.XMM13)),
        Amd64Instruction('pmaxud', (AR.XMM6, AR.XMM14)),
        Amd64Instruction('pabsd', (AR.XMM7, AR.XMM15)),
        Amd64Instruction('pcmpeqd', (AR.XMM1, AR.XMM2)),
        Amd64Instruction('pcmpgtd', (AR.XMM3, AR.XMM4)),
        Amd64Instruction('pcmpeqq', (AR.XMM5, AR.XMM6)),
        Amd64Instruction('pcmpgtq', (AR.XMM7, AR.XMM8)),
        Amd64Instruction('pslld', (3, AR.XMM9)),
        Amd64Instruction('psrld', (5, AR.XMM10)),
        Amd64Instruction('psrad', (7, AR.XMM11)),
        Amd64Instruction('psllq', (11, AR.XMM12)),
        Amd64Instruction('paddb', (AR.XMM0, AR.XMM1)),
        Amd64Instruction('psubb', (AR.XMM2, AR.XMM3)),
        Amd64Instruction('paddsb', (AR.XMM4, AR.XMM5)),
        Amd64Instruction('psubsb', (AR.XMM6, AR.XMM7)),
        Amd64Instruction('paddusb', (AR.XMM8, AR.XMM9)),
        Amd64Instruction('psubusb', (AR.XMM10, AR.XMM11)),
        Amd64Instruction('pminsb', (AR.XMM12, AR.XMM13)),
        Amd64Instruction('pmaxsb', (AR.XMM14, AR.XMM15)),
        Amd64Instruction('pminub', (AR.XMM1, AR.XMM8)),
        Amd64Instruction('pmaxub', (AR.XMM2, AR.XMM9)),
        Amd64Instruction('pavgb', (AR.XMM3, AR.XMM10)),
        Amd64Instruction('pabsb', (AR.XMM4, AR.XMM11)),
        Amd64Instruction('pcmpeqb', (AR.XMM5, AR.XMM12)),
        Amd64Instruction('pcmpgtb', (AR.XMM6, AR.XMM13)),
        Amd64Instruction('pshufb', (AR.XMM7, AR.XMM14)),
        Amd64Instruction('punpcklbw', (AR.XMM0, AR.XMM1)),
        Amd64Instruction('punpckhbw', (AR.XMM2, AR.XMM3)),
        Amd64Instruction('punpckldq', (AR.XMM4, AR.XMM5)),
        Amd64Instruction('punpckhdq', (AR.XMM6, AR.XMM7)),
        Amd64Instruction('pmovzxbd', (AR.XMM1, AR.XMM8)),
        Amd64Instruction('pmovsxbd', (m0, AR.XMM9)),
        Amd64Instruction('pmovzxdq', (AR.XMM2, AR.XMM10)),
        Amd64Instruction('pmovsxdq', (AR.XMM3, AR.XMM11)),
        Amd64Instruction('pmovzxbq', (AR.XMM4, AR.XMM12)),
        Amd64Instruction('pmovsxbq', (AR.XMM5, AR.XMM13)),
        Amd64Instruction('pmovmskb', (AR.XMM15, AR.EAX)),
        Amd64Instruction('pextrb', (15, AR.XMM8, AR.ECX)),
        Amd64Instruction('pextrb', (3, AR.XMM1, m0)),
        Amd64Instruction('pextrd', (2, AR.XMM9, AR.EDX)),
        Amd64Instruction('pextrq', (1, AR.XMM10, AR.R12)),
        Amd64Instruction('pinsrb', (7, AR.ESI, AR.XMM11)),
        Amd64Instruction('pinsrd', (3, m16, AR.XMM12)),
        Amd64Instruction('pinsrq', (1, AR.R13, AR.XMM13)),

        # 16-bit integer, packs/widening, byte shifts, alignr, dup-moves, psadbw, & round
        Amd64Instruction('paddw', (AR.XMM1, AR.XMM0)),
        Amd64Instruction('psubw', (m0, AR.XMM8)),
        Amd64Instruction('paddsw', (AR.XMM2, AR.XMM3)),
        Amd64Instruction('psubusw', (AR.XMM4, AR.XMM5)),
        Amd64Instruction('pmullw', (AR.XMM6, AR.XMM7)),
        Amd64Instruction('pmulhw', (AR.XMM8, AR.XMM9)),
        Amd64Instruction('pmulhuw', (AR.XMM10, AR.XMM11)),
        Amd64Instruction('pmaddwd', (AR.XMM12, AR.XMM13)),
        Amd64Instruction('pmaddubsw', (AR.XMM14, AR.XMM15)),
        Amd64Instruction('pminsw', (AR.XMM0, AR.XMM1)),
        Amd64Instruction('pmaxsw', (AR.XMM2, AR.XMM3)),
        Amd64Instruction('pminuw', (AR.XMM4, AR.XMM5)),
        Amd64Instruction('pmaxuw', (AR.XMM6, AR.XMM7)),
        Amd64Instruction('pabsw', (AR.XMM8, AR.XMM9)),
        Amd64Instruction('pavgw', (AR.XMM10, AR.XMM11)),
        Amd64Instruction('pcmpeqw', (AR.XMM12, AR.XMM13)),
        Amd64Instruction('pcmpgtw', (AR.XMM14, AR.XMM15)),
        Amd64Instruction('psllw', (3, AR.XMM0)),
        Amd64Instruction('psrlw', (5, AR.XMM1)),
        Amd64Instruction('psraw', (7, AR.XMM2)),
        Amd64Instruction('pslldq', (4, AR.XMM3)),
        Amd64Instruction('psrldq', (8, AR.XMM15)),
        Amd64Instruction('punpcklwd', (AR.XMM4, AR.XMM5)),
        Amd64Instruction('punpckhwd', (AR.XMM6, AR.XMM7)),
        Amd64Instruction('pshuflw', (0xe4, AR.XMM8, AR.XMM9)),
        Amd64Instruction('pshufhw', (0x1b, AR.XMM10, AR.XMM11)),
        Amd64Instruction('packsswb', (AR.XMM0, AR.XMM1)),
        Amd64Instruction('packuswb', (AR.XMM2, AR.XMM3)),
        Amd64Instruction('packssdw', (AR.XMM4, AR.XMM5)),
        Amd64Instruction('packusdw', (AR.XMM6, AR.XMM7)),
        Amd64Instruction('pmovzxbw', (AR.XMM0, AR.XMM8)),
        Amd64Instruction('pmovsxbw', (m0, AR.XMM9)),
        Amd64Instruction('pmovzxwd', (AR.XMM1, AR.XMM10)),
        Amd64Instruction('pmovsxwd', (AR.XMM2, AR.XMM11)),
        Amd64Instruction('pmovzxwq', (AR.XMM3, AR.XMM12)),
        Amd64Instruction('pmovsxwq', (AR.XMM4, AR.XMM13)),
        Amd64Instruction('pextrw', (5, AR.XMM8, AR.EAX)),
        Amd64Instruction('pextrw', (3, AR.XMM1, m0)),
        Amd64Instruction('pinsrw', (7, AR.ECX, AR.XMM14)),
        Amd64Instruction('pinsrw', (2, m16, AR.XMM15)),
        Amd64Instruction('palignr', (6, AR.XMM1, AR.XMM2)),
        Amd64Instruction('movddup', (AR.XMM3, AR.XMM4)),
        Amd64Instruction('movsldup', (m0, AR.XMM5)),
        Amd64Instruction('movshdup', (AR.XMM6, AR.XMM7)),
        Amd64Instruction('psadbw', (AR.XMM8, AR.XMM9)),
        Amd64Instruction('roundps', (0, AR.XMM1, AR.XMM2)),
        Amd64Instruction('roundpd', (1, m0, AR.XMM3)),
        Amd64Instruction('roundss', (2, AR.XMM4, AR.XMM5)),
        Amd64Instruction('roundsd', (3, AR.XMM6, AR.XMM7)),
    ]


def _amd64_avx2_cases():
    m0 = mem(base=AR.RDI)
    m32 = mem(base=AR.RBP, disp=-32)
    m_sib = mem(base=AR.R8, index=AR.R9, scale=8, disp=32)
    m_fs = mem(base=AR.RAX, disp=16, segment=Amd64Segment.FS)
    return [
        # upper state & moves (128/256-bit, C5 & C4, alt store-opcode C5 canonicalization)
        Amd64Instruction('vzeroupper', ()),
        Amd64Instruction('vzeroall', ()),
        Amd64Instruction('vmovups', (m0, AR.YMM0)),
        Amd64Instruction('vmovups', (AR.YMM15, m32)),
        Amd64Instruction('vmovups', (AR.YMM15, AR.YMM0)),  # 2-byte C5 via store opcode 0x11
        Amd64Instruction('vmovupd', (m_sib, AR.YMM2)),
        Amd64Instruction('vmovaps', (AR.YMM1, AR.YMM9)),
        Amd64Instruction('vmovapd', (AR.XMM15, AR.XMM0)),  # 2-byte C5 via store opcode 0x29
        Amd64Instruction('vmovdqa', (m32, AR.YMM3)),
        Amd64Instruction('vmovdqu', (AR.YMM4, m0)),
        Amd64Instruction('vmovdqu', (AR.YMM15, AR.YMM0)),  # 2-byte C5 via store opcode 0x7f
        Amd64Instruction('vmovss', (m0, AR.XMM1)),
        Amd64Instruction('vmovss', (AR.XMM1, m0)),
        Amd64Instruction('vmovsd', (AR.XMM15, AR.XMM0, AR.XMM1)),  # 2-byte C5 via 3-op 0x11
        Amd64Instruction('vmovd', (AR.EDI, AR.XMM0)),
        Amd64Instruction('vmovd', (AR.XMM15, AR.R12D)),
        Amd64Instruction('vmovq', (AR.RDI, AR.XMM8)),
        Amd64Instruction('vmovq', (AR.XMM15, AR.XMM0)),  # 2-byte C5 via 0xd6 pp=1

        # 256-bit & 128-bit FP arithmetic, FMA3, shuffles, & conversions
        Amd64Instruction('vaddpd', (AR.YMM2, AR.YMM1, AR.YMM0)),
        Amd64Instruction('vaddpd', (m_fs, AR.YMM1, AR.YMM2)),  # segmented VEX memory operand
        Amd64Instruction('vsubps', (AR.YMM15, AR.YMM8, AR.YMM9)),
        Amd64Instruction('vmulpd', (m_sib, AR.YMM3, AR.YMM10)),
        Amd64Instruction('vdivps', (AR.YMM4, AR.YMM5, AR.YMM6)),
        Amd64Instruction('vsqrtpd', (AR.YMM7, AR.YMM11)),
        Amd64Instruction('vminps', (AR.YMM15, AR.YMM0, AR.YMM1)),
        Amd64Instruction('vmaxpd', (AR.YMM2, AR.YMM3, AR.YMM4)),
        Amd64Instruction('vxorps', (AR.YMM0, AR.YMM0, AR.YMM0)),
        Amd64Instruction('vshufps', (0xe4, AR.YMM2, AR.YMM1, AR.YMM0)),
        Amd64Instruction('vshufpd', (0x05, AR.YMM3, AR.YMM2, AR.YMM1)),
        Amd64Instruction('vfmadd213pd', (AR.YMM2, AR.YMM1, AR.YMM0)),
        Amd64Instruction('vfmadd231ps', (m0, AR.YMM8, AR.YMM15)),
        Amd64Instruction('vfmsub213pd', (AR.XMM3, AR.XMM4, AR.XMM5)),
        Amd64Instruction('vcvtdq2ps', (AR.YMM1, AR.YMM2)),
        Amd64Instruction('vcvttps2dq', (AR.YMM3, AR.YMM4)),
        Amd64Instruction('vcvtps2pd', (AR.XMM5, AR.YMM6)),
        Amd64Instruction('vcvtpd2ps', (AR.YMM7, AR.XMM8)),
        Amd64Instruction('vcvtpd2psy', (m32, AR.XMM9)),

        # 256-bit integer (64/32/8-bit), shifts, & movemask
        Amd64Instruction('vpaddq', (AR.YMM1, AR.YMM2, AR.YMM3)),
        Amd64Instruction('vpsubd', (AR.YMM4, AR.YMM5, AR.YMM6)),
        Amd64Instruction('vpmulld', (AR.YMM7, AR.YMM8, AR.YMM9)),
        Amd64Instruction('vpmuludq', (AR.YMM10, AR.YMM11, AR.YMM12)),
        Amd64Instruction('vpminsd', (AR.YMM1, AR.YMM2, AR.YMM3)),
        Amd64Instruction('vpmaxud', (AR.YMM4, AR.YMM5, AR.YMM6)),
        Amd64Instruction('vpabsd', (AR.YMM7, AR.YMM8)),
        Amd64Instruction('vpaddb', (AR.YMM0, AR.YMM1, AR.YMM2)),
        Amd64Instruction('vpaddusb', (AR.YMM3, AR.YMM4, AR.YMM5)),
        Amd64Instruction('vpminub', (AR.YMM6, AR.YMM7, AR.YMM8)),
        Amd64Instruction('vpavgb', (AR.YMM9, AR.YMM10, AR.YMM11)),
        Amd64Instruction('vpabsb', (AR.YMM12, AR.YMM13)),
        Amd64Instruction('vpcmpeqb', (AR.YMM1, AR.YMM2, AR.YMM3)),
        Amd64Instruction('vpcmpeqq', (AR.YMM4, AR.YMM5, AR.YMM6)),
        Amd64Instruction('vpshufb', (AR.YMM7, AR.YMM8, AR.YMM9)),
        Amd64Instruction('vpshufd', (0x4e, AR.YMM1, AR.YMM14)),
        Amd64Instruction('vpslld', (4, AR.YMM2, AR.YMM3)),
        Amd64Instruction('vpsrld', (8, AR.YMM4, AR.YMM5)),
        Amd64Instruction('vpsrad', (16, AR.YMM6, AR.YMM7)),
        Amd64Instruction('vpsrlq', (32, AR.YMM8, AR.YMM9)),
        Amd64Instruction('vpsllvd', (AR.YMM1, AR.YMM2, AR.YMM3)),
        Amd64Instruction('vpsravd', (AR.YMM4, AR.YMM5, AR.YMM6)),
        Amd64Instruction('vpsrlvq', (AR.YMM7, AR.YMM8, AR.YMM9)),
        Amd64Instruction('vpmovmskb', (AR.YMM15, AR.EAX)),

        # broadcasts, widening extensions, cross-lane extracts/inserts/permutes, & lane ops
        Amd64Instruction('vbroadcastss', (AR.XMM0, AR.YMM1)),
        Amd64Instruction('vbroadcastsd', (m0, AR.YMM2)),
        Amd64Instruction('vpbroadcastb', (AR.XMM3, AR.YMM4)),
        Amd64Instruction('vpbroadcastd', (m0, AR.YMM5)),
        Amd64Instruction('vpbroadcastq', (AR.XMM6, AR.YMM7)),
        Amd64Instruction('vpmovzxbd', (AR.XMM0, AR.YMM8)),
        Amd64Instruction('vpmovsxdq', (m0, AR.YMM9)),
        Amd64Instruction('vextractf128', (1, AR.YMM15, AR.XMM0)),
        Amd64Instruction('vextracti128', (1, AR.YMM8, m0)),
        Amd64Instruction('vinsertf128', (1, AR.XMM2, AR.YMM1, AR.YMM0)),
        Amd64Instruction('vinserti128', (1, m0, AR.YMM3, AR.YMM4)),
        Amd64Instruction('vperm2f128', (0x21, AR.YMM2, AR.YMM1, AR.YMM0)),
        Amd64Instruction('vperm2i128', (0x31, AR.YMM5, AR.YMM4, AR.YMM3)),
        Amd64Instruction('vpermq', (0x4e, AR.YMM6, AR.YMM7)),
        Amd64Instruction('vpermpd', (0x1b, AR.YMM8, AR.YMM9)),
        Amd64Instruction('vpermd', (AR.YMM2, AR.YMM1, AR.YMM0)),
        Amd64Instruction('vpermps', (AR.YMM5, AR.YMM4, AR.YMM3)),
        Amd64Instruction('vpextrb', (15, AR.XMM1, AR.EAX)),
        Amd64Instruction('vpextrd', (3, AR.XMM2, AR.ECX)),
        Amd64Instruction('vpextrq', (1, AR.XMM3, AR.RDX)),
        Amd64Instruction('vpinsrb', (7, AR.ESI, AR.XMM4, AR.XMM5)),
        Amd64Instruction('vpinsrd', (2, m0, AR.XMM6, AR.XMM7)),
        Amd64Instruction('vpinsrq', (1, AR.R8, AR.XMM9, AR.XMM10)),

        # 16-bit AVX2, packs/widening, byte shifts, alignr, dup-moves, psadbw, & vround
        Amd64Instruction('vpaddw', (AR.YMM1, AR.YMM2, AR.YMM3)),
        Amd64Instruction('vpsubsw', (AR.YMM4, AR.YMM5, AR.YMM6)),
        Amd64Instruction('vpmullw', (AR.YMM7, AR.YMM8, AR.YMM9)),
        Amd64Instruction('vpmulhuw', (AR.YMM1, AR.YMM2, AR.YMM3)),
        Amd64Instruction('vpmaddwd', (AR.YMM4, AR.YMM5, AR.YMM6)),
        Amd64Instruction('vpmaddubsw', (AR.YMM7, AR.YMM8, AR.YMM9)),
        Amd64Instruction('vpminsw', (AR.YMM0, AR.YMM1, AR.YMM2)),
        Amd64Instruction('vpmaxuw', (AR.YMM3, AR.YMM4, AR.YMM5)),
        Amd64Instruction('vpabsw', (AR.YMM6, AR.YMM7)),
        Amd64Instruction('vpavgw', (AR.YMM8, AR.YMM9, AR.YMM10)),
        Amd64Instruction('vpcmpeqw', (AR.YMM1, AR.YMM2, AR.YMM3)),
        Amd64Instruction('vpcmpgtw', (AR.YMM4, AR.YMM5, AR.YMM6)),
        Amd64Instruction('vpsllw', (3, AR.YMM1, AR.YMM2)),
        Amd64Instruction('vpsrlw', (5, AR.YMM3, AR.YMM4)),
        Amd64Instruction('vpsraw', (7, AR.YMM5, AR.YMM6)),
        Amd64Instruction('vpslldq', (4, AR.YMM7, AR.YMM8)),
        Amd64Instruction('vpsrldq', (8, AR.YMM9, AR.YMM10)),
        Amd64Instruction('vpunpcklwd', (AR.YMM1, AR.YMM2, AR.YMM3)),
        Amd64Instruction('vpunpckhwd', (AR.YMM4, AR.YMM5, AR.YMM6)),
        Amd64Instruction('vpshuflw', (0xe4, AR.YMM1, AR.YMM14)),
        Amd64Instruction('vpshufhw', (0x1b, AR.YMM2, AR.YMM15)),
        Amd64Instruction('vpacksswb', (AR.YMM1, AR.YMM2, AR.YMM3)),
        Amd64Instruction('vpackuswb', (AR.YMM4, AR.YMM5, AR.YMM6)),
        Amd64Instruction('vpackssdw', (AR.YMM7, AR.YMM8, AR.YMM9)),
        Amd64Instruction('vpackusdw', (AR.YMM10, AR.YMM11, AR.YMM12)),
        Amd64Instruction('vpmovzxbw', (AR.XMM0, AR.YMM1)),
        Amd64Instruction('vpmovsxbw', (m0, AR.YMM2)),
        Amd64Instruction('vpmovzxwd', (AR.XMM3, AR.YMM4)),
        Amd64Instruction('vpmovsxwd', (AR.XMM5, AR.YMM6)),
        Amd64Instruction('vpmovzxwq', (AR.XMM7, AR.YMM8)),
        Amd64Instruction('vpmovsxwq', (AR.XMM9, AR.YMM10)),
        Amd64Instruction('vpbroadcastw', (AR.XMM1, AR.YMM11)),
        Amd64Instruction('vpextrw', (5, AR.XMM8, AR.EAX)),
        Amd64Instruction('vpextrw', (3, AR.XMM1, m0)),
        Amd64Instruction('vpinsrw', (7, AR.ECX, AR.XMM2, AR.XMM3)),
        Amd64Instruction('vpinsrw', (2, m0, AR.XMM4, AR.XMM5)),
        Amd64Instruction('vpalignr', (6, AR.YMM2, AR.YMM1, AR.YMM0)),
        Amd64Instruction('vmovddup', (AR.YMM1, AR.YMM2)),
        Amd64Instruction('vmovsldup', (AR.YMM3, AR.YMM4)),
        Amd64Instruction('vmovshdup', (m0, AR.YMM5)),
        Amd64Instruction('vpsadbw', (AR.YMM1, AR.YMM2, AR.YMM3)),
        Amd64Instruction('vroundps', (0, AR.YMM1, AR.YMM2)),
        Amd64Instruction('vroundpd', (1, AR.YMM3, AR.YMM4)),
        Amd64Instruction('vroundss', (2, AR.XMM2, AR.XMM1, AR.XMM0)),
        Amd64Instruction('vroundsd', (3, AR.XMM5, AR.XMM4, AR.XMM3)),
    ]


def _arm64_neon_cases():
    d0 = Arm64VecElem(1, Arm64VecElemKind.D, 0)
    d1 = Arm64VecElem(31, Arm64VecElemKind.D, 1)
    d0_dst = Arm64VecElem(0, Arm64VecElemKind.D, 0)
    d1_dst = Arm64VecElem(15, Arm64VecElemKind.D, 1)
    return [
        # 128-bit q loads/stores
        Arm64Instruction('ldr', (XR.Q0, Arm64MemOffset(XR.X1, 0))),
        Arm64Instruction('str', (XR.Q31, Arm64MemOffset(XR.SP, 16))),
        Arm64Instruction('ldr', (XR.Q2, Arm64MemReg(XR.X1, XR.X2, 0))),
        Arm64Instruction('ldr', (XR.Q3, Arm64MemReg(XR.X1, XR.X2, 4))),
        Arm64Instruction('str', (XR.Q4, Arm64MemReg(XR.X1, XR.X2, 4))),
        Arm64Instruction('stp', (XR.Q0, XR.Q1, Arm64MemOffset(XR.X2, -32))),
        Arm64Instruction('ldp', (XR.Q8, XR.Q9, Arm64MemOffset(XR.SP, 32))),
        Arm64Instruction('stp', (XR.Q2, XR.Q3, Arm64MemPreIndex(XR.SP, -32))),
        Arm64Instruction('ldp', (XR.Q2, XR.Q3, Arm64MemPostIndex(XR.SP, 32))),

        # 128-bit bitwise & vector copy
        Arm64Instruction('mov', (XR.V0_16B, XR.V1_16B)),
        Arm64Instruction('mov', (XR.V31_16B, XR.V15_16B)),
        Arm64Instruction('orr', (XR.V0_16B, XR.V1_16B, XR.V2_16B)),
        Arm64Instruction('and', (XR.V3_16B, XR.V4_16B, XR.V5_16B)),
        Arm64Instruction('eor', (XR.V6_16B, XR.V7_16B, XR.V8_16B)),
        Arm64Instruction('bic', (XR.V9_16B, XR.V10_16B, XR.V11_16B)),
        Arm64Instruction('mvn', (XR.V12_16B, XR.V13_16B)),

        # 2x64-bit integer & floating-point ops
        Arm64Instruction('add', (XR.V0_2D, XR.V1_2D, XR.V2_2D)),
        Arm64Instruction('sub', (XR.V3_2D, XR.V4_2D, XR.V5_2D)),
        Arm64Instruction('neg', (XR.V6_2D, XR.V7_2D)),
        Arm64Instruction('addp', (XR.D0, XR.V1_2D)),
        Arm64Instruction('fadd', (XR.V8_2D, XR.V9_2D, XR.V10_2D)),
        Arm64Instruction('fsub', (XR.V11_2D, XR.V12_2D, XR.V13_2D)),
        Arm64Instruction('fmul', (XR.V14_2D, XR.V15_2D, XR.V16_2D)),
        Arm64Instruction('fdiv', (XR.V17_2D, XR.V18_2D, XR.V19_2D)),
        Arm64Instruction('fneg', (XR.V20_2D, XR.V21_2D)),
        Arm64Instruction('fsqrt', (XR.V22_2D, XR.V23_2D)),
        Arm64Instruction('fmin', (XR.V24_2D, XR.V25_2D, XR.V26_2D)),
        Arm64Instruction('fmax', (XR.V27_2D, XR.V28_2D, XR.V29_2D)),
        Arm64Instruction('fmla', (XR.V0_2D, XR.V1_2D, XR.V2_2D)),
        Arm64Instruction('fmls', (XR.V3_2D, XR.V4_2D, XR.V5_2D)),
        Arm64Instruction('faddp', (XR.D7, XR.V31_2D)),

        # 64-bit broadcasts & lane moves
        Arm64Instruction('dup', (XR.V0_2D, XR.X1)),
        Arm64Instruction('dup', (XR.V31_2D, XR.XZR)),
        Arm64Instruction('dup', (XR.V2_2D, d0)),
        Arm64Instruction('dup', (XR.V3_2D, d1)),
        Arm64Instruction('mov', (XR.X0, d0)),
        Arm64Instruction('mov', (XR.X17, d1)),
        Arm64Instruction('mov', (XR.XZR, d0)),
        Arm64Instruction('mov', (d0_dst, XR.X1)),
        Arm64Instruction('mov', (d1_dst, XR.X30)),
        Arm64Instruction('mov', (d0_dst, XR.XZR)),
    ]


def _arm64_neon32_8_cases():
    s0 = Arm64VecElem(1, Arm64VecElemKind.S, 0)
    s3 = Arm64VecElem(31, Arm64VecElemKind.S, 3)
    s2_dst = Arm64VecElem(7, Arm64VecElemKind.S, 2)
    b0 = Arm64VecElem(2, Arm64VecElemKind.B, 0)
    b15 = Arm64VecElem(30, Arm64VecElemKind.B, 15)
    b9_dst = Arm64VecElem(5, Arm64VecElemKind.B, 9)
    h0 = Arm64VecElem(3, Arm64VecElemKind.H, 0)
    h7 = Arm64VecElem(29, Arm64VecElemKind.H, 7)
    h4_dst = Arm64VecElem(6, Arm64VecElemKind.H, 4)
    return [
        # 4x32-bit integer, comparisons, & reductions
        Arm64Instruction('add', (XR.V0_4S, XR.V1_4S, XR.V2_4S)),
        Arm64Instruction('sub', (XR.V3_4S, XR.V4_4S, XR.V5_4S)),
        Arm64Instruction('mul', (XR.V6_4S, XR.V7_4S, XR.V8_4S)),
        Arm64Instruction('mla', (XR.V9_4S, XR.V10_4S, XR.V11_4S)),
        Arm64Instruction('mls', (XR.V12_4S, XR.V13_4S, XR.V14_4S)),
        Arm64Instruction('neg', (XR.V15_4S, XR.V16_4S)),
        Arm64Instruction('abs', (XR.V17_4S, XR.V18_4S)),
        Arm64Instruction('smin', (XR.V0_4S, XR.V1_4S, XR.V2_4S)),
        Arm64Instruction('smax', (XR.V3_4S, XR.V4_4S, XR.V5_4S)),
        Arm64Instruction('umin', (XR.V6_4S, XR.V7_4S, XR.V8_4S)),
        Arm64Instruction('umax', (XR.V9_4S, XR.V10_4S, XR.V11_4S)),
        Arm64Instruction('cmeq', (XR.V12_4S, XR.V13_4S, XR.V14_4S)),
        Arm64Instruction('cmgt', (XR.V15_4S, XR.V16_4S, XR.V17_4S)),
        Arm64Instruction('cmge', (XR.V18_4S, XR.V19_4S, XR.V20_4S)),
        Arm64Instruction('cmhi', (XR.V21_4S, XR.V22_4S, XR.V23_4S)),
        Arm64Instruction('cmhs', (XR.V24_4S, XR.V25_4S, XR.V26_4S)),
        Arm64Instruction('addp', (XR.V0_4S, XR.V1_4S, XR.V2_4S)),
        Arm64Instruction('addv', (XR.S0, XR.V31_4S)),
        Arm64Instruction('sminv', (XR.S1, XR.V2_4S)),
        Arm64Instruction('smaxv', (XR.S2, XR.V3_4S)),
        Arm64Instruction('uminv', (XR.S3, XR.V4_4S)),
        Arm64Instruction('umaxv', (XR.S4, XR.V5_4S)),
        Arm64Instruction('saddlv', (XR.D5, XR.V6_4S)),
        Arm64Instruction('uaddlv', (XR.D6, XR.V7_4S)),

        # 4x32-bit FP, conversions, & pairwise reductions
        Arm64Instruction('fadd', (XR.V0_4S, XR.V1_4S, XR.V2_4S)),
        Arm64Instruction('fsub', (XR.V3_4S, XR.V4_4S, XR.V5_4S)),
        Arm64Instruction('fmul', (XR.V6_4S, XR.V7_4S, XR.V8_4S)),
        Arm64Instruction('fdiv', (XR.V9_4S, XR.V10_4S, XR.V11_4S)),
        Arm64Instruction('fneg', (XR.V12_4S, XR.V13_4S)),
        Arm64Instruction('fabs', (XR.V14_4S, XR.V15_4S)),
        Arm64Instruction('fsqrt', (XR.V16_4S, XR.V17_4S)),
        Arm64Instruction('fmin', (XR.V18_4S, XR.V19_4S, XR.V20_4S)),
        Arm64Instruction('fmax', (XR.V21_4S, XR.V22_4S, XR.V23_4S)),
        Arm64Instruction('fmla', (XR.V24_4S, XR.V25_4S, XR.V26_4S)),
        Arm64Instruction('fmls', (XR.V27_4S, XR.V28_4S, XR.V29_4S)),
        Arm64Instruction('faddp', (XR.V0_4S, XR.V1_4S, XR.V2_4S)),
        Arm64Instruction('faddp', (XR.S7, XR.V31_2S)),
        Arm64Instruction('scvtf', (XR.V0_4S, XR.V1_4S)),
        Arm64Instruction('ucvtf', (XR.V2_4S, XR.V3_4S)),
        Arm64Instruction('fcvtzs', (XR.V4_4S, XR.V5_4S)),
        Arm64Instruction('fcvtzu', (XR.V6_4S, XR.V7_4S)),

        # 16x8-bit integer, saturating ops, popcount, & reductions
        Arm64Instruction('add', (XR.V0_16B, XR.V1_16B, XR.V2_16B)),
        Arm64Instruction('sub', (XR.V3_16B, XR.V4_16B, XR.V5_16B)),
        Arm64Instruction('sqadd', (XR.V6_16B, XR.V7_16B, XR.V8_16B)),
        Arm64Instruction('uqadd', (XR.V9_16B, XR.V10_16B, XR.V11_16B)),
        Arm64Instruction('sqsub', (XR.V12_16B, XR.V13_16B, XR.V14_16B)),
        Arm64Instruction('uqsub', (XR.V15_16B, XR.V16_16B, XR.V17_16B)),
        Arm64Instruction('urhadd', (XR.V18_16B, XR.V19_16B, XR.V20_16B)),
        Arm64Instruction('neg', (XR.V21_16B, XR.V22_16B)),
        Arm64Instruction('abs', (XR.V23_16B, XR.V24_16B)),
        Arm64Instruction('smin', (XR.V0_16B, XR.V1_16B, XR.V2_16B)),
        Arm64Instruction('smax', (XR.V3_16B, XR.V4_16B, XR.V5_16B)),
        Arm64Instruction('umin', (XR.V6_16B, XR.V7_16B, XR.V8_16B)),
        Arm64Instruction('umax', (XR.V9_16B, XR.V10_16B, XR.V11_16B)),
        Arm64Instruction('cmeq', (XR.V12_16B, XR.V13_16B, XR.V14_16B)),
        Arm64Instruction('cmgt', (XR.V15_16B, XR.V16_16B, XR.V17_16B)),
        Arm64Instruction('cmhi', (XR.V18_16B, XR.V19_16B, XR.V20_16B)),
        Arm64Instruction('cnt', (XR.V21_16B, XR.V22_16B)),
        Arm64Instruction('addp', (XR.V23_16B, XR.V24_16B, XR.V25_16B)),
        Arm64Instruction('addv', (XR.B0, XR.V31_16B)),
        Arm64Instruction('sminv', (XR.B1, XR.V2_16B)),
        Arm64Instruction('smaxv', (XR.B2, XR.V3_16B)),
        Arm64Instruction('uminv', (XR.B3, XR.V4_16B)),
        Arm64Instruction('umaxv', (XR.B4, XR.V5_16B)),
        Arm64Instruction('saddlv', (XR.H5, XR.V6_16B)),
        Arm64Instruction('uaddlv', (XR.H6, XR.V7_16B)),

        # 2x64-bit symmetry additions, shifts, shuffles, & 32/8-bit lane ops
        Arm64Instruction('abs', (XR.V0_2D, XR.V1_2D)),
        Arm64Instruction('fabs', (XR.V2_2D, XR.V3_2D)),
        Arm64Instruction('cmeq', (XR.V4_2D, XR.V5_2D, XR.V6_2D)),
        Arm64Instruction('scvtf', (XR.V7_2D, XR.V8_2D)),
        Arm64Instruction('fcvtzs', (XR.V9_2D, XR.V10_2D)),
        Arm64Instruction('shl', (XR.V0_16B, XR.V1_16B, 7)),
        Arm64Instruction('sshr', (XR.V2_16B, XR.V3_16B, 8)),
        Arm64Instruction('ushr', (XR.V4_16B, XR.V5_16B, 1)),
        Arm64Instruction('shl', (XR.V6_4S, XR.V7_4S, 31)),
        Arm64Instruction('sshr', (XR.V8_4S, XR.V9_4S, 32)),
        Arm64Instruction('ushr', (XR.V10_4S, XR.V11_4S, 16)),
        Arm64Instruction('shl', (XR.V12_2D, XR.V13_2D, 63)),
        Arm64Instruction('sshr', (XR.V14_2D, XR.V15_2D, 64)),
        Arm64Instruction('ushr', (XR.V16_2D, XR.V17_2D, 1)),
        Arm64Instruction('sshl', (XR.V0_4S, XR.V1_4S, XR.V2_4S)),
        Arm64Instruction('ushl', (XR.V3_16B, XR.V4_16B, XR.V5_16B)),
        Arm64Instruction('bsl', (XR.V6_16B, XR.V7_16B, XR.V8_16B)),
        Arm64Instruction('ext', (XR.V9_16B, XR.V10_16B, XR.V11_16B, 15)),
        Arm64Instruction('zip1', (XR.V0_16B, XR.V1_16B, XR.V2_16B)),
        Arm64Instruction('zip2', (XR.V3_4S, XR.V4_4S, XR.V5_4S)),
        Arm64Instruction('uzp1', (XR.V6_4S, XR.V7_4S, XR.V8_4S)),
        Arm64Instruction('trn2', (XR.V9_2D, XR.V10_2D, XR.V11_2D)),
        Arm64Instruction('dup', (XR.V0_4S, XR.W1)),
        Arm64Instruction('dup', (XR.V1_4S, s3)),
        Arm64Instruction('mov', (XR.W2, s0)),
        Arm64Instruction('mov', (s2_dst, XR.W3)),
        Arm64Instruction('dup', (XR.V2_16B, XR.W4)),
        Arm64Instruction('dup', (XR.V3_16B, b15)),
        Arm64Instruction('umov', (XR.W5, b15)),
        Arm64Instruction('smov', (XR.W6, b0)),
        Arm64Instruction('smov', (XR.X7, b15)),
        Arm64Instruction('mov', (b9_dst, XR.W8)),

        # 8x16-bit NEON, widening/narrowing, movi/mvni, fcvtl/fcvtn, frint*, rev*, uabd/saba, & tbl/tbx
        Arm64Instruction('add', (XR.V0_8H, XR.V1_8H, XR.V2_8H)),
        Arm64Instruction('sub', (XR.V3_8H, XR.V4_8H, XR.V5_8H)),
        Arm64Instruction('sqadd', (XR.V6_8H, XR.V7_8H, XR.V8_8H)),
        Arm64Instruction('uqsub', (XR.V9_8H, XR.V10_8H, XR.V11_8H)),
        Arm64Instruction('urhadd', (XR.V12_8H, XR.V13_8H, XR.V14_8H)),
        Arm64Instruction('mul', (XR.V0_8H, XR.V1_8H, XR.V2_8H)),
        Arm64Instruction('mla', (XR.V3_8H, XR.V4_8H, XR.V5_8H)),
        Arm64Instruction('mls', (XR.V6_8H, XR.V7_8H, XR.V8_8H)),
        Arm64Instruction('neg', (XR.V9_8H, XR.V10_8H)),
        Arm64Instruction('abs', (XR.V11_8H, XR.V12_8H)),
        Arm64Instruction('smin', (XR.V0_8H, XR.V1_8H, XR.V2_8H)),
        Arm64Instruction('umax', (XR.V3_8H, XR.V4_8H, XR.V5_8H)),
        Arm64Instruction('cmeq', (XR.V6_8H, XR.V7_8H, XR.V8_8H)),
        Arm64Instruction('cmgt', (XR.V9_8H, XR.V10_8H, XR.V11_8H)),
        Arm64Instruction('addp', (XR.V12_8H, XR.V13_8H, XR.V14_8H)),
        Arm64Instruction('addv', (XR.H0, XR.V31_8H)),
        Arm64Instruction('sminv', (XR.H1, XR.V2_8H)),
        Arm64Instruction('umaxv', (XR.H2, XR.V3_8H)),
        Arm64Instruction('saddlv', (XR.S3, XR.V4_8H)),
        Arm64Instruction('uaddlv', (XR.S4, XR.V5_8H)),
        Arm64Instruction('shl', (XR.V0_8H, XR.V1_8H, 15)),
        Arm64Instruction('sshr', (XR.V2_8H, XR.V3_8H, 16)),
        Arm64Instruction('ushr', (XR.V4_8H, XR.V5_8H, 1)),
        Arm64Instruction('sshl', (XR.V6_8H, XR.V7_8H, XR.V8_8H)),
        Arm64Instruction('zip1', (XR.V9_8H, XR.V10_8H, XR.V11_8H)),
        Arm64Instruction('uzp2', (XR.V12_8H, XR.V13_8H, XR.V14_8H)),
        Arm64Instruction('dup', (XR.V0_8H, XR.W1)),
        Arm64Instruction('dup', (XR.V1_8H, h7)),
        Arm64Instruction('umov', (XR.W2, h7)),
        Arm64Instruction('smov', (XR.W3, h0)),
        Arm64Instruction('smov', (XR.X4, h7)),
        Arm64Instruction('mov', (h4_dst, XR.W5)),
        Arm64Instruction('sxtl', (XR.V0_8H, XR.V1_8B)),
        Arm64Instruction('sxtl2', (XR.V2_8H, XR.V3_16B)),
        Arm64Instruction('uxtl', (XR.V4_4S, XR.V5_4H)),
        Arm64Instruction('uxtl2', (XR.V6_2D, XR.V7_4S)),
        Arm64Instruction('xtn', (XR.V0_8B, XR.V1_8H)),
        Arm64Instruction('xtn2', (XR.V2_8H, XR.V3_4S)),
        Arm64Instruction('sqxtn', (XR.V4_8B, XR.V5_8H)),
        Arm64Instruction('sqxtn2', (XR.V6_4S, XR.V7_2D)),
        Arm64Instruction('uqxtn', (XR.V8_4H, XR.V9_4S)),
        Arm64Instruction('sqxtun2', (XR.V10_16B, XR.V11_8H)),
        Arm64Instruction('saddl', (XR.V0_8H, XR.V1_8B, XR.V2_8B)),
        Arm64Instruction('uaddl2', (XR.V3_4S, XR.V4_8H, XR.V5_8H)),
        Arm64Instruction('ssubl', (XR.V6_2D, XR.V7_2S, XR.V8_2S)),
        Arm64Instruction('smull2', (XR.V9_8H, XR.V10_16B, XR.V11_16B)),
        Arm64Instruction('umlal', (XR.V12_4S, XR.V13_4H, XR.V14_4H)),
        Arm64Instruction('movi', (XR.V0_16B, 0)),
        Arm64Instruction('movi', (XR.V1_16B, 0xab)),
        Arm64Instruction('movi', (XR.V2_8H, Arm64ShiftedImmediate(0x55, 8))),
        Arm64Instruction('movi', (XR.V3_4S, Arm64ShiftedImmediate(0xff, 24))),
        Arm64Instruction('mvni', (XR.V4_8H, 0x12)),
        Arm64Instruction('mvni', (XR.V5_4S, Arm64ShiftedImmediate(0x34, 16))),
        Arm64Instruction('fcvtl', (XR.V0_2D, XR.V1_2S)),
        Arm64Instruction('fcvtl2', (XR.V2_2D, XR.V3_4S)),
        Arm64Instruction('fcvtn', (XR.V4_2S, XR.V5_2D)),
        Arm64Instruction('fcvtn2', (XR.V6_4S, XR.V7_2D)),
        Arm64Instruction('frintn', (XR.S0, XR.S1)),
        Arm64Instruction('frintm', (XR.D2, XR.D3)),
        Arm64Instruction('frintp', (XR.V0_4S, XR.V1_4S)),
        Arm64Instruction('frintz', (XR.V2_2D, XR.V3_2D)),
        Arm64Instruction('frinta', (XR.V4_4S, XR.V5_4S)),
        Arm64Instruction('rev16', (XR.V0_16B, XR.V1_16B)),
        Arm64Instruction('rev32', (XR.V2_16B, XR.V3_16B)),
        Arm64Instruction('rev32', (XR.V4_8H, XR.V5_8H)),
        Arm64Instruction('rev64', (XR.V6_16B, XR.V7_16B)),
        Arm64Instruction('rev64', (XR.V8_4S, XR.V9_4S)),
        Arm64Instruction('sabd', (XR.V0_16B, XR.V1_16B, XR.V2_16B)),
        Arm64Instruction('uabd', (XR.V3_16B, XR.V4_16B, XR.V5_16B)),
        Arm64Instruction('saba', (XR.V6_16B, XR.V7_16B, XR.V8_16B)),
        Arm64Instruction('uaba', (XR.V9_16B, XR.V10_16B, XR.V11_16B)),
        Arm64Instruction('tbl', (XR.V0_16B, Arm64VecRegList(1, 1, Arm64RegisterKind.V16B), XR.V2_16B)),
        Arm64Instruction('tbl', (XR.V3_16B, Arm64VecRegList(31, 2, Arm64RegisterKind.V16B), XR.V4_16B)),
        Arm64Instruction('tbl', (XR.V5_16B, Arm64VecRegList(8, 3, Arm64RegisterKind.V16B), XR.V6_16B)),
        Arm64Instruction('tbx', (XR.V7_16B, Arm64VecRegList(12, 4, Arm64RegisterKind.V16B), XR.V8_16B)),
    ]


def test_amd64_sse2_encode_decode_and_llvm():
    cases = _amd64_sse2_cases()
    lines = [format_amd64_instruction(i) for i in cases]
    llvm = assemble_encodings('x86_64-linux-gnu', lines)

    for inst, text, ref in zip(cases, lines, llvm):
        data = encode_amd64_instruction(inst).data
        assert data == ref, f'{text!r}: ours={data.hex()} llvm={ref.hex()}'
        dec = decode_amd64_word(data)
        assert dec == inst, f'{text!r}: decoded {dec!r} != {inst!r}'


def test_amd64_sse32_8_and_avx2_encode_decode_and_llvm():
    cases = [*_amd64_sse32_8_cases(), *_amd64_avx2_cases()]
    lines = [format_amd64_instruction(i) for i in cases]
    llvm = assemble_encodings('x86_64-linux-gnu', lines)

    for inst, text, ref in zip(cases, lines, llvm):
        data = encode_amd64_instruction(inst).data
        assert data == ref, f'{text!r}: ours={data.hex()} llvm={ref.hex()}'
        dec = decode_amd64_word(data)
        assert dec == inst, f'{text!r}: decoded {dec!r} != {inst!r}'

    # Explicit check of 2-byte C5 VEX canonicalization:
    # 1) reg-reg move with src>=8, dst<8 uses store opcode (4 bytes instead of 5) and decodes identically
    mv = encode_amd64_instruction(Amd64Instruction('vmovups', (AR.YMM15, AR.YMM0))).data
    assert mv == bytes.fromhex('c57c11f8')
    assert decode_amd64_word(mv) == Amd64Instruction('vmovups', (AR.YMM15, AR.YMM0))

    # 2) commutative map=1 VEX with src2>=8, src1<8 swaps sources for 4-byte C5 (matching llvm-mc)
    comm = encode_amd64_instruction(Amd64Instruction('vaddps', (AR.YMM15, AR.YMM0, AR.YMM1))).data
    assert comm == bytes.fromhex('c58458c8')
    assert encode_amd64_instruction(decode_amd64_word(comm)).data == comm


def test_arm64_neon_encode_decode_and_llvm():
    cases = [*_arm64_neon_cases(), *_arm64_neon32_8_cases()]
    lines = [format_arm64_instruction(i) for i in cases]
    llvm = assemble_encodings('aarch64-linux-gnu', lines)

    for inst, text, ref in zip(cases, lines, llvm):
        data = encode_arm64_instruction(inst).data
        assert data == ref, f'{text!r}: ours={data.hex()} llvm={ref.hex()}'
        dec = decode_arm64_instruction(data)
        assert dec == inst, f'{text!r}: decoded {dec!r} != {inst!r}'


def test_arm64_neon_preferred_aliases():
    # `orr vd.16b, vn.16b, vn.16b` disassembles as `mov vd.16b, vn.16b`
    orr_same = encode_arm64_instruction(Arm64Instruction('orr', (XR.V0_16B, XR.V3_16B, XR.V3_16B))).data
    assert decode_arm64_instruction(orr_same) == Arm64Instruction('mov', (XR.V0_16B, XR.V3_16B))

    # `not` disassembles as `mvn`
    not_bytes = encode_arm64_instruction(Arm64Instruction('not', (XR.V4_16B, XR.V5_16B))).data
    assert decode_arm64_instruction(not_bytes) == Arm64Instruction('mvn', (XR.V4_16B, XR.V5_16B))

    # `umov` and `ins` for `.d[lane]` and `.s[lane]` disassemble as `mov`
    elem_d = Arm64VecElem(7, Arm64VecElemKind.D, 1)
    umov_d = encode_arm64_instruction(Arm64Instruction('umov', (XR.X2, elem_d))).data
    assert decode_arm64_instruction(umov_d) == Arm64Instruction('mov', (XR.X2, elem_d))

    ins_d = encode_arm64_instruction(Arm64Instruction('ins', (elem_d, XR.X2))).data
    assert decode_arm64_instruction(ins_d) == Arm64Instruction('mov', (elem_d, XR.X2))

    elem_s = Arm64VecElem(9, Arm64VecElemKind.S, 3)
    umov_s = encode_arm64_instruction(Arm64Instruction('umov', (XR.W4, elem_s))).data
    assert decode_arm64_instruction(umov_s) == Arm64Instruction('mov', (XR.W4, elem_s))

    ins_s = encode_arm64_instruction(Arm64Instruction('ins', (elem_s, XR.W4))).data
    assert decode_arm64_instruction(ins_s) == Arm64Instruction('mov', (elem_s, XR.W4))

    # For `.b[lane]` and `.h[lane]`, `ins` disassembles as `mov`, whereas `umov` remains canonical `umov`
    elem_b = Arm64VecElem(11, Arm64VecElemKind.B, 15)
    umov_b = encode_arm64_instruction(Arm64Instruction('umov', (XR.W6, elem_b))).data
    assert decode_arm64_instruction(umov_b) == Arm64Instruction('umov', (XR.W6, elem_b))

    ins_b = encode_arm64_instruction(Arm64Instruction('ins', (elem_b, XR.W6))).data
    assert decode_arm64_instruction(ins_b) == Arm64Instruction('mov', (elem_b, XR.W6))

    elem_h = Arm64VecElem(13, Arm64VecElemKind.H, 7)
    umov_h = encode_arm64_instruction(Arm64Instruction('umov', (XR.W7, elem_h))).data
    assert decode_arm64_instruction(umov_h) == Arm64Instruction('umov', (XR.W7, elem_h))

    ins_h = encode_arm64_instruction(Arm64Instruction('ins', (elem_h, XR.W7))).data
    assert decode_arm64_instruction(ins_h) == Arm64Instruction('mov', (elem_h, XR.W7))


def test_amd64_sse2_text_parse_disasm_and_objects():
    lines = [format_amd64_instruction(i) for i in _amd64_sse2_cases()]
    src = '.text\n.globl sse2_fn\nsse2_fn:\n' + '\n'.join(f'  {line}' for line in lines) + '\n  ret\n'

    mod_elf = assemble_text(src, Arch.AMD64, dialect=AsmDialect.ELF)
    got_elf = ElfReader().read(ElfWriter(Arch.AMD64).write(mod_elf)).section_bytes('.text')
    ref_elf = ElfReader().read(assemble_object('x86_64-linux-gnu', src)).section_bytes('.text')
    assert got_elf == ref_elf

    mod_macho = assemble_text(src, Arch.AMD64, dialect=AsmDialect.MACHO)
    got_macho = MachoReader().read(MachoWriter(Arch.AMD64).write(mod_macho)).section_bytes('__text')
    ref_macho = MachoReader().read(assemble_object('x86_64-apple-darwin', src)).section_bytes('__text')
    assert got_macho == ref_macho

    # Full disassemble -> re-parse -> byte-identical check
    dis = disassemble(Arch.AMD64, mod_elf.section(SectionKind.TEXT).data)
    rebuilt = assemble_text('.text\n' + '\n'.join(d.text for d in dis) + '\n', Arch.AMD64)
    assert rebuilt.section(SectionKind.TEXT).data == mod_elf.section(SectionKind.TEXT).data

    listing = disassemble_listing(Arch.AMD64, mod_elf.section(SectionKind.TEXT).data)
    assert 'pshufd $238, %xmm0, %xmm15' in listing
    assert 'movhlps %xmm1, %xmm15' in listing


def test_amd64_avx2_and_sse32_8_text_parse_disasm_and_objects():
    lines = [format_amd64_instruction(i) for i in (*_amd64_sse32_8_cases(), *_amd64_avx2_cases())]
    src = '.text\n.globl avx2_fn\navx2_fn:\n' + '\n'.join(f'  {line}' for line in lines) + '\n  ret\n'

    mod_elf = assemble_text(src, Arch.AMD64, dialect=AsmDialect.ELF)
    got_elf = ElfReader().read(ElfWriter(Arch.AMD64).write(mod_elf)).section_bytes('.text')
    ref_elf = ElfReader().read(assemble_object('x86_64-linux-gnu', src)).section_bytes('.text')
    assert got_elf == ref_elf

    mod_macho = assemble_text(src, Arch.AMD64, dialect=AsmDialect.MACHO)
    got_macho = MachoReader().read(MachoWriter(Arch.AMD64).write(mod_macho)).section_bytes('__text')
    ref_macho = MachoReader().read(assemble_object('x86_64-apple-darwin', src)).section_bytes('__text')
    assert got_macho == ref_macho

    dis = disassemble(Arch.AMD64, mod_elf.section(SectionKind.TEXT).data)
    rebuilt = assemble_text('.text\n' + '\n'.join(d.text for d in dis) + '\n', Arch.AMD64)
    assert rebuilt.section(SectionKind.TEXT).data == mod_elf.section(SectionKind.TEXT).data

    listing = disassemble_listing(Arch.AMD64, mod_elf.section(SectionKind.TEXT).data)
    assert 'vfmadd213pd %ymm2, %ymm1, %ymm0' in listing
    assert 'vextractf128 $1, %ymm15, %xmm0' in listing
    assert 'vpmovmskb %ymm15, %eax' in listing
    assert 'vpalignr $6, %ymm2, %ymm1, %ymm0' in listing
    assert 'vroundsd $3, %xmm5, %xmm4, %xmm3' in listing
    assert 'vzeroupper' in listing


def test_arm64_neon_text_parse_disasm_and_objects():
    # Include both canonical aliases (`mov`, `mvn`) and underlying spellings (`umov`, `ins`, `not`, range lists)
    lines = [
        *[format_arm64_instruction(i) for i in (*_arm64_neon_cases(), *_arm64_neon32_8_cases())],
        'not v2.16b, v3.16b',
        'umov x4, v5.d[0]',
        'umov x5, v6.d[1]',
        'ins v7.d[0], x8',
        'ins v9.d[1], x10',
        'umov w1, v2.s[3]',
        'ins v3.s[2], w4',
        'ins v5.h[7], w6',
        'ins v5.b[15], w6',
        'tbl v0.16b, {v4.16b - v7.16b}, v1.16b',
    ]
    src = '.text\n.globl neon_fn\nneon_fn:\n' + '\n'.join(f'  {line}' for line in lines) + '\n  ret\n'

    mod_elf = assemble_text(src, Arch.ARM64, dialect=AsmDialect.ELF)
    got_elf = ElfReader().read(ElfWriter(Arch.ARM64).write(mod_elf)).section_bytes('.text')
    ref_elf = ElfReader().read(assemble_object('aarch64-linux-gnu', src)).section_bytes('.text')
    assert got_elf == ref_elf

    mod_macho = assemble_text(src, Arch.ARM64, dialect=AsmDialect.MACHO)
    got_macho = MachoReader().read(MachoWriter(Arch.ARM64).write(mod_macho)).section_bytes('__text')
    ref_macho = MachoReader().read(assemble_object('aarch64-apple-darwin', src)).section_bytes('__text')
    assert got_macho == ref_macho

    # Full disassemble -> re-parse -> byte-identical check
    dis = disassemble(Arch.ARM64, mod_elf.section(SectionKind.TEXT).data)
    rebuilt = assemble_text('.text\n' + '\n'.join(d.text for d in dis) + '\n', Arch.ARM64)
    assert rebuilt.section(SectionKind.TEXT).data == mod_elf.section(SectionKind.TEXT).data

    listing = disassemble_listing(Arch.ARM64, mod_elf.section(SectionKind.TEXT).data)
    assert 'faddp d7, v31.2d' in listing
    assert 'faddp s7, v31.2s' in listing
    assert 'addv b0, v31.16b' in listing
    assert 'uaddlv h6, v7.16b' in listing
    assert 'sshr v8.4s, v9.4s, #32' in listing
    assert 'movi v3.4s, #255, lsl #24' in listing
    assert 'tbl v3.16b, {v31.16b, v0.16b}, v4.16b' in listing
    assert 'fcvtl2 v2.2d, v3.4s' in listing
    assert 'dup v2.2d, v1.d[0]' in listing
    assert 'mov x17, v31.d[1]' in listing


def test_fluent_assemblers_emit_simd():
    # Exercises the exact instruction sequences x/vect generates on both targets
    a64 = Amd64Assembler()
    a64.emit('movups', mem(base=a64.RDI), a64.XMM0)
    a64.emit('movups', mem(base=a64.RSI), a64.XMM1)
    a64.emit('unpcklpd', a64.XMM2, a64.XMM2)
    a64.emit('mulpd', a64.XMM1, a64.XMM0)
    a64.emit('addpd', a64.XMM2, a64.XMM0)
    a64.emit('movups', a64.XMM0, mem(base=a64.RDX))
    a64.emit('movhlps', a64.XMM0, a64.XMM15)
    a64.emit('addsd', a64.XMM15, a64.XMM0)
    a64.emit('pshufd', 238, a64.XMM0, a64.XMM15)
    a64.emit('paddq', a64.XMM0, a64.XMM15)
    a64.emit('movq', a64.XMM15, a64.RAX)
    a64.ret()
    dis_x64 = disassemble(Arch.AMD64, a64.finish().data)
    assert [d.mnemonic for d in dis_x64] == [
        'movups', 'movups', 'unpcklpd', 'mulpd', 'addpd', 'movups',
        'movhlps', 'addsd', 'pshufd', 'paddq', 'movq', 'ret',
    ]

    arm = Arm64Assembler()
    arm.emit('ldr', arm.Q0, Arm64MemOffset(arm.X0, 0))
    arm.emit('ldr', arm.Q1, Arm64MemOffset(arm.X1, 0))
    arm.emit('dup', arm.V2_2D, Arm64VecElem(2, Arm64VecElemKind.D, 0))
    arm.emit('fmul', arm.V0_2D, arm.V0_2D, arm.V1_2D)
    arm.emit('fadd', arm.V0_2D, arm.V0_2D, arm.V2_2D)
    arm.emit('str', arm.Q0, Arm64MemOffset(arm.X2, 0))
    arm.emit('faddp', arm.D0, arm.V0_2D)
    arm.emit('dup', arm.V3_2D, arm.X3)
    arm.emit('add', arm.V3_2D, arm.V3_2D, arm.V0_2D)
    arm.emit('mov', arm.V4_16B, arm.V3_16B)
    arm.emit('mov', arm.X0, Arm64VecElem(4, Arm64VecElemKind.D, 0))
    arm.emit('mov', arm.X17, Arm64VecElem(4, Arm64VecElemKind.D, 1))
    arm.emit('add', arm.X0, arm.X0, arm.X17)
    arm.ret()
    dis_arm = disassemble(Arch.ARM64, arm.finish().data)
    assert [d.mnemonic for d in dis_arm] == [
        'ldr', 'ldr', 'dup', 'fmul', 'fadd', 'str',
        'faddp', 'dup', 'add', 'mov', 'mov', 'mov', 'add', 'ret',
    ]
