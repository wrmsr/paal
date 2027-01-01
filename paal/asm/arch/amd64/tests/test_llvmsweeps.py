"""
The amd64 stage-C workhorse: sweep operand combinations for every spec, differentially compare our encodings against
llvm-mc, and validate decode by round-trip (decode -> re-encode -> same bytes). Branch forms (rel operands) are
covered separately by the symbolic object-mode test.
"""
from ....tests.tools.llvmmc import assemble_encodings
from ..decoding import decode_amd64_instruction
from ..encoding import encode_amd64_instruction
from ..forms import AccRole
from ..forms import FixedImmRole
from ..forms import FixedRegRole
from ..forms import ImmRole
from ..forms import OpRegRole
from ..forms import RegRole
from ..forms import RelRole
from ..forms import RmRole
from ..forms import VexRole
from ..instructions import Amd64Instruction
from ..operands import mem
from ..operands import rip
from ..printing import format_amd64_instruction
from ..registers import Amd64Register
from ..registers import Amd64RegisterClass as C  # noqa: N817
from ..registers import find_register
from ..specs import AMD64_INSTRUCTION_SPECS


TRIPLE = 'x86_64-linux-gnu'

# representative register numbers exercising rex.r/rex.b, rsp/rbp/r12/r13 quirks
_GPR_NUMS = (0, 1, 3, 4, 5, 7, 8, 12, 13)
_XMM_NUMS = (0, 1, 7, 8, 15)
_YMM_NUMS = (0, 1, 7, 8, 15)


def _regs(cls, width, nums):
    return [find_register(cls, width, n) for n in nums]


def _nums_for(cls):
    if cls is C.XMM:
        return _XMM_NUMS
    if cls is C.YMM:
        return _YMM_NUMS
    return _GPR_NUMS


def _mem_samples(width):
    return [
        mem(base=find_register(C.GPR, 64, 0)),
        mem(base=find_register(C.GPR, 64, 4)),       # rsp -> forces SIB
        mem(base=find_register(C.GPR, 64, 5), disp=0),  # rbp -> forces disp8
        mem(base=find_register(C.GPR, 64, 13), disp=16),
        mem(base=find_register(C.GPR, 64, 3), disp=-8),
        mem(base=find_register(C.GPR, 64, 3), disp=0x1234),
        mem(base=find_register(C.GPR, 64, 1), index=find_register(C.GPR, 64, 2), scale=4, disp=8),
        mem(base=find_register(C.GPR, 64, 8), index=find_register(C.GPR, 64, 12), scale=4, disp=16),  # r12 index
        mem(index=find_register(C.GPR, 64, 6), scale=8, disp=0x40),  # no base
        mem(index=find_register(C.GPR, 64, 12), scale=8, disp=0x20),  # no base + r12 index
        rip(0x100),
    ]


def _role_samples(role):  # noqa: PLR0911
    if isinstance(role, RmRole):
        out = []
        if role.reg_ok:
            out += _regs(role.cls, role.width, _nums_for(role.cls))
        if role.mem_ok:
            out += _mem_samples(role.width)
        return out
    if isinstance(role, (RegRole, VexRole)):
        return _regs(role.cls, role.width, _nums_for(role.cls))
    if isinstance(role, OpRegRole):
        return _regs(role.cls, role.width, _GPR_NUMS)
    if isinstance(role, AccRole):
        return [find_register(C.GPR, role.width, 0)]
    if isinstance(role, ImmRole):
        bits = role.size * 8
        if role.signed:
            return [0, 1, -1, (1 << (bits - 1)) - 1, -(1 << (bits - 1))]
        return [0, 1, (1 << bits) - 1, 1 << (bits - 1)]
    if isinstance(role, FixedImmRole):
        return [role.value]
    if isinstance(role, FixedRegRole):
        return [role.register]
    raise TypeError(role)


def _spec_sample_instructions(enc):
    if not enc.roles:
        return [Amd64Instruction(enc.mnemonic)]
    sample_lists = [_role_samples(r) for r in enc.roles]
    n = max(len(s) for s in sample_lists)
    out = []
    for i in range(n):
        ops = tuple(s[(i + fi) % len(s)] for fi, s in enumerate(sample_lists))
        out.append(Amd64Instruction(enc.mnemonic, ops))
    return out


def _sweep_corpus():
    seen = set()
    out = []
    for enc in AMD64_INSTRUCTION_SPECS:
        if any(isinstance(r, RelRole) for r in enc.roles):
            continue  # branch targets handled by the symbolic object-mode test
        for inst in _spec_sample_instructions(enc):
            # xchg of a register with itself is degenerate (it aliases nop) and llvm canonicalizes it
            # inconsistently; qbe never emits it, so skip the case
            if enc.mnemonic.startswith('xchg') and len(inst.operands) == 2 and inst.operands[0] == inst.operands[1]:
                continue
            data = encode_amd64_instruction(inst).data
            text = format_amd64_instruction(inst)
            if text in seen:
                continue
            seen.add(text)
            out.append((inst, text, data))
    return out


def test_encodings_match_llvm():
    corpus = _sweep_corpus()
    llvm = assemble_encodings(TRIPLE, [t for _, t, _ in corpus])
    mismatches = [
        f'{text!r}: ours={ours.hex()} llvm={ref.hex()}'
        for (_, text, ours), ref in zip(corpus, llvm)
        if ours != ref
    ]
    assert not mismatches, f'{len(mismatches)}/{len(corpus)} encoding mismatches:\n' + '\n'.join(mismatches[:50])


def test_decode_round_trips():
    for _inst, text, data in _sweep_corpus():
        dec = decode_amd64_instruction(data)
        assert dec.length == len(data), f'{text!r}: decoded {dec.length} of {len(data)} bytes'
        re_enc = encode_amd64_instruction(dec.inst).data
        assert re_enc == data, f'{text!r}: decoded to {dec.inst!r} re-encoding to {re_enc.hex()} (was {data.hex()})'


def test_corpus_size():
    assert len(_sweep_corpus()) > 800


def test_encodings_match_gnu_as():
    # cross-check oracle (native binutils). gas and our llvm-matched output agree across the sweep, with two
    # documented llvm-vs-gas divergences:
    #  1) gas places a reg-reg xchg's first operand in ModRM.reg while llvm (which we match) places it in ModRM.rm.
    #  2) llvm commutes reg-reg sources on commutative map=1 VEX instructions when src2>=8 and src1<8 to emit a
    #     4-byte C5 VEX prefix, whereas gas preserves source order and emits a 5-byte C4 VEX prefix.
    # Both cases are excluded here and covered by test_encodings_match_llvm.
    from ....tests.tools.gnuas import assemble_object  # noqa: PLC0415
    from ....tests.tools.llvmmc import object_section_bytes  # noqa: PLC0415

    vex_commute = frozenset(e.mnemonic for e in AMD64_INSTRUCTION_SPECS if e.vex_commute)

    def _skip_gas(inst):
        if inst.mnemonic.startswith('xchg'):
            return True
        return (
            inst.mnemonic in vex_commute and
            len(inst.operands) == 3 and
            isinstance(inst.operands[0], Amd64Register) and
            isinstance(inst.operands[1], Amd64Register) and
            inst.operands[0].number >= 8 and
            inst.operands[1].number < 8
        )

    corpus = [(i, t, d) for i, t, d in _sweep_corpus() if not _skip_gas(i)]
    text = '.text\n' + '\n'.join(t for _, t, _ in corpus) + '\n'
    obj = assemble_object('x86_64-linux-gnu-as', text)
    ref = object_section_bytes(obj, '.text')
    ours = b''.join(d for _, _, d in corpus)

    assert len(ref) == len(ours), f'gas .text length {len(ref)} != ours {len(ours)} (encoding-length divergence)'
    assert ref == ours, 'gas cross-check diverged from our llvm-matched encodings'
