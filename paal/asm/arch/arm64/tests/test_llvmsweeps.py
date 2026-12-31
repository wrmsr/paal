"""
The stage-B workhorse: for every arm64 instruction spec, generate operand sample sweeps, print canonical text, and
differentially compare our encodings against llvm-mc. Decode is validated by round-trip (decode -> re-encode -> same
bytes) and by reassembly (our printed decode, fed back through llvm-mc, must reproduce the original bytes - llvm
itself judges our alias renderings).
"""
import itertools

from ....relocations import SymbolRef
from ....tests.tools.llvmmc import assemble_encodings
from ..decoding import decode_arm64_instruction
from ..encoding import encode_arm64_instruction
from ..fields import AddSubImmField
from ..fields import AdrField
from ..fields import AdrpField
from ..fields import BarrierField
from ..fields import BitHighField
from ..fields import BranchField
from ..fields import BtiField
from ..fields import CondField
from ..fields import DupRegField
from ..fields import ImmField
from ..fields import LogicalImmField
from ..fields import MemBaseField
from ..fields import MemPairField
from ..fields import MemRegField
from ..fields import MemSImm9Field
from ..fields import MemUImm12Field
from ..fields import MovImmField
from ..fields import MovWideAliasField
from ..fields import RegField
from ..fields import RegShiftField
from ..fields import ShiftAmountField
from ..fields import SysRegField
from ..fields import VecElemField
from ..fields import VecModImmField
from ..fields import VecRegListField
from ..fields import VecRShiftField
from ..instructions import Arm64Instruction
from ..operands import Arm64Barrier
from ..operands import Arm64BtiKind
from ..operands import Arm64Condition
from ..operands import Arm64MemOffset
from ..operands import Arm64MemReg
from ..operands import Arm64RegShift
from ..operands import Arm64ShiftedImmediate
from ..operands import Arm64ShiftKind
from ..operands import Arm64SysReg
from ..operands import Arm64VecElem
from ..operands import Arm64VecRegList
from ..printing import format_arm64_instruction
from ..registers import Arm64RegisterKind as K  # noqa: N817
from ..registers import find_register
from ..specs import ARM64_INSTRUCTION_SPECS


TRIPLE = 'aarch64-linux-gnu'


def _reg_samples(f: RegField | DupRegField):
    if f.base in (K.B, K.H, K.S, K.D, K.Q, K.V8B, K.V16B, K.V4H, K.V8H, K.V2S, K.V4S, K.V2D):
        return [find_register(f.base, i) for i in (0, 7, 31)]
    out = [find_register(f.base, i) for i in (0, 3, 15, 30)]
    if f.alt31 is not None:
        out.append(find_register(f.alt31, 31))
    return out


def _field_samples(f):  # noqa: PLR0911
    if isinstance(f, (RegField, DupRegField)):
        return _reg_samples(f)
    if isinstance(f, VecElemField):
        return [Arm64VecElem(r, f.elem, lane) for r in (0, 7, 31) for lane in range(1 << f.lane_bits)]
    if isinstance(f, VecRegListField):
        return [Arm64VecRegList(r, f.count, f.kind) for r in (0, 7, 30, 31)]
    if isinstance(f, RegShiftField):
        return [Arm64RegShift(kind, n) for kind in Arm64ShiftKind for n in (0, 8, f.width - 1)]
    if isinstance(f, MovWideAliasField):
        w = f.width
        if not f.negated:
            return [5, 0xffff, 1 << 16, 0xbeef << (w - 16)]
        m = (1 << w) - 1
        return [m, (~5) & m, (~(3 << 16)) & m]
    if isinstance(f, MovImmField):
        out = [0, 5, 0xffff, Arm64ShiftedImmediate(1, 16)]
        if f.width == 64:
            out.append(Arm64ShiftedImmediate(0xbeef, 48))
        return out
    if isinstance(f, LogicalImmField):
        # the negative spellings are the width-masked bit patterns (what qbe emits, e.g. `mov x2, #-1073741824`)
        if f.width == 64:
            return [0xff, 0x3ff0, 0x5555555555555555, 0xfffffffffffffffe, 0x8000000000000003, -1073741824, -16]
        return [0xff, 0x3c0, 0x55555555, 0xfffffffe, -1431655766, -16]
    if isinstance(f, AddSubImmField):
        return [0, 1, 4095, 4096, 0xfff000, Arm64ShiftedImmediate(5, 12)]
    if isinstance(f, ShiftAmountField):
        return [1, f.width // 2, f.width - 1]
    if isinstance(f, VecRShiftField):
        return [1, f.width // 2, f.width]
    if isinstance(f, VecModImmField):
        out = [0, 1, 0x55, 0xff]
        for sh in range(1, f.shifts):
            out.append(Arm64ShiftedImmediate(0xab, sh * 8))
        return out
    if isinstance(f, ImmField):
        hi = (f.limit if f.limit is not None else (1 << f.bits)) - 1
        return [0, 1, hi]
    if isinstance(f, BitHighField):
        return [32, 33, 63]
    if isinstance(f, BranchField):
        lim = (1 << (f.bits - 1)) * 4
        return [4, -4, lim - 4, -lim]
    if isinstance(f, AdrField):
        return [0, 4, -4, 16, -1024, 0xfffff, -0x100000]
    if isinstance(f, AdrpField):
        return [0, 4096, -4096, 0x12345000, -(1 << 32)]
    if isinstance(f, MemUImm12Field):
        bases = [find_register(K.X, 2), find_register(K.SP, 31)]
        offs = [0, f.scale, 4095 * f.scale]
        return [Arm64MemOffset(b, o) for b, o in itertools.product(bases, offs)]
    if isinstance(f, MemSImm9Field):
        bases = [find_register(K.X, 5), find_register(K.SP, 31)]
        return [f.mode(b, o) for b, o in itertools.product(bases, [-256, -16, 0, 255])]
    if isinstance(f, MemPairField):
        bases = [find_register(K.X, 5), find_register(K.SP, 31)]
        offs = [-64 * f.scale, -16, 0, 63 * f.scale]
        return [f.mode(b, o) for b, o in itertools.product(bases, offs)]
    if isinstance(f, MemBaseField):
        return [Arm64MemOffset(find_register(K.X, 3), 0), Arm64MemOffset(find_register(K.SP, 31), 0)]
    if isinstance(f, MemRegField):
        bases = [find_register(K.X, 3), find_register(K.SP, 31)]
        idxs = [find_register(K.X, 4), find_register(K.XZR, 31)]
        shifts = (0,) if f.scale == 1 else (0, f.scale.bit_length() - 1)
        return [Arm64MemReg(b, ix, sh) for b, ix, sh in itertools.product(bases, idxs, shifts)]
    if isinstance(f, CondField):
        out = [Arm64Condition.EQ, Arm64Condition.NE, Arm64Condition.HI, Arm64Condition.LE]
        if not f.invert:
            out.append(Arm64Condition.AL)
        return out
    if isinstance(f, BarrierField):
        return list(Arm64Barrier)
    if isinstance(f, BtiField):
        return list(Arm64BtiKind)
    if isinstance(f, SysRegField):
        return list(Arm64SysReg)
    raise TypeError(f)


def _spec_sample_instructions(spec):
    if not spec.operands:
        return [Arm64Instruction(spec.mnemonic)]
    sample_lists = [_field_samples(f) for f in spec.operands]
    n = max(len(s) for s in sample_lists)
    out = []
    for i in range(n):
        ops = tuple(s[(i + fi) % len(s)] for fi, s in enumerate(sample_lists))
        out.append(Arm64Instruction(spec.mnemonic, ops))
    return out


def _sweep_corpus():
    """All (instruction, our_text, our_bytes) sweep entries, deduped by text."""

    seen = set()
    out = []
    for spec in ARM64_INSTRUCTION_SPECS:
        if any(isinstance(f, BranchField) and f.symbol_kind is not None for f in spec.operands):
            pass  # int-delta samples still apply; symbolic targets are covered by the object-mode test
        for inst in _spec_sample_instructions(spec):
            if any(isinstance(v, SymbolRef) for v in inst.operands):
                continue
            enc = encode_arm64_instruction(inst)
            assert not enc.relocations
            text = format_arm64_instruction(inst)
            if text in seen:
                continue
            seen.add(text)
            out.append((inst, text, enc.data))
    return out


def test_encodings_match_llvm():
    corpus = _sweep_corpus()
    lines = [text for _, text, _ in corpus]
    llvm = assemble_encodings(TRIPLE, lines, mattr='+lse')

    mismatches = [
        f'{text!r}: ours={ours.hex()} llvm={ref.hex()}'
        for (_, text, ours), ref in zip(corpus, llvm)
        if ours != ref
    ]
    assert not mismatches, f'{len(mismatches)}/{len(corpus)} encoding mismatches:\n' + '\n'.join(mismatches[:40])


def test_decode_round_trips():
    for _inst, text, data in _sweep_corpus():
        dec = decode_arm64_instruction(data)
        enc2 = encode_arm64_instruction(dec)
        assert enc2.data == data, f'{text!r}: decoded to {dec!r} which re-encodes to {enc2.data.hex()}'


def test_decoded_prints_reassemble():
    corpus = _sweep_corpus()
    decoded_texts = [format_arm64_instruction(decode_arm64_instruction(data)) for _, _, data in corpus]
    llvm = assemble_encodings(TRIPLE, decoded_texts, mattr='+lse')

    mismatches = [
        f'{text!r} -> decoded {dtext!r}: original={data.hex()} reassembled={ref.hex()}'
        for (_, text, data), dtext, ref in zip(corpus, decoded_texts, llvm)
        if data != ref
    ]
    assert not mismatches, f'{len(mismatches)}/{len(corpus)} reassembly mismatches:\n' + '\n'.join(mismatches[:40])


def test_encodings_match_gnu_as():
    # the cross-check oracle; gas does not accept '#imm' pc-relative branch/adrp spellings, so those samples
    # (already llvm-proven above) are filtered
    from ....tests.tools.gnuas import assemble_object  # noqa: PLC0415
    from ....tests.tools.llvmmc import object_section_bytes  # noqa: PLC0415

    corpus = [
        (inst, text, data)
        for inst, text, data in _sweep_corpus()
        if inst.mnemonic not in ('b', 'bl', 'adrp', 'cbz', 'cbnz', 'tbz', 'tbnz')
        and not inst.mnemonic.startswith('b.')
        and not (inst.mnemonic == 'ldr' and isinstance(inst.operands[-1], int))
    ]

    text = '.arch armv8.1-a\n.text\n' + '\n'.join(t for _, t, _ in corpus) + '\n'
    obj = assemble_object('aarch64-linux-gnu-as', text)
    ref = object_section_bytes(obj, '.text')

    ours = b''.join(data for _, _, data in corpus)
    assert len(ref) == len(ours)
    mismatches = [
        f'{corpus[i][1]!r}: ours={corpus[i][2].hex()} gas={ref[i * 4:(i + 1) * 4].hex()}'
        for i in range(len(corpus))
        if corpus[i][2] != ref[i * 4:(i + 1) * 4]
    ]
    assert not mismatches, f'{len(mismatches)} gas mismatches:\n' + '\n'.join(mismatches[:40])
