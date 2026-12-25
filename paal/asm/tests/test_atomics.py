"""
Atomics: the starter set for the free-threaded refcount work. amd64 lock-prefixed RMW (xadd/cmpxchg/add) plus
fences, and arm64 acquire/release, exclusives, and LSE atomics - all checked byte-for-byte against llvm-mc, with the
amd64 lock prefix round-tripping through decode.
"""
import pytest

from ..amd64.assembler import Amd64Assembler
from ..amd64.decoding import decode_amd64_word
from ..amd64.encoding import encode_amd64_instruction
from ..amd64.instructions import Amd64Instruction
from ..amd64.operands import mem
from ..amd64.printing import format_amd64_instruction
from ..amd64.registers import Amd64Registers as AR  # noqa: N814,N817
from ..arm64.encoding import encode_arm64_instruction
from ..arm64.instructions import Arm64Instruction
from ..arm64.operands import Arm64Barrier
from ..arm64.operands import Arm64MemOffset
from ..arm64.printing import format_arm64_instruction
from ..arm64.registers import Arm64Registers as XR  # noqa: N814,N817
from .tools.llvmmc import assemble_encodings


def _amd64_cases():
    rdi = AR.RDI
    return [
        Amd64Instruction('xaddq', (AR.RAX, mem(base=rdi)), lock=True),
        Amd64Instruction('cmpxchgq', (AR.RCX, mem(base=rdi)), lock=True),
        Amd64Instruction('cmpxchgl', (AR.ECX, mem(base=rdi)), lock=True),
        Amd64Instruction('addq', (AR.RAX, mem(base=rdi)), lock=True),
        Amd64Instruction('xaddl', (AR.EAX, mem(base=rdi))),  # unlocked is also valid
        Amd64Instruction('mfence'),
        Amd64Instruction('lfence'),
        Amd64Instruction('sfence'),
        Amd64Instruction('pause'),
    ]


def test_amd64_atomics_match_llvm():
    cases = _amd64_cases()
    lines = [format_amd64_instruction(i) for i in cases]
    llvm = assemble_encodings('x86_64-linux-gnu', lines)
    for inst, text, ref in zip(cases, lines, llvm):
        assert encode_amd64_instruction(inst).data == ref, f'{text!r}'


def test_amd64_lock_round_trips():
    for inst in _amd64_cases():
        data = encode_amd64_instruction(inst).data
        dec = decode_amd64_word(data)
        assert dec.lock == inst.lock, f'{inst!r} lost its lock prefix'
        assert encode_amd64_instruction(dec).data == data


def test_amd64_lock_assembler_convenience():
    a = Amd64Assembler()
    a.lock('xaddq', a.RAX, mem(base=a.RDI))
    a.emit('mfence')
    a.emit('pause')
    # lock xadd (f0 48 0f c1 07), mfence (0f ae f0), pause (f3 90)
    assert a.finish().data == bytes.fromhex('f0480fc107') + bytes.fromhex('0faef0') + bytes.fromhex('f390')


def test_arm64_atomics_match_llvm():
    cases = [
        Arm64Instruction('ldar', (XR.X0, Arm64MemOffset(XR.X1, 0))),
        Arm64Instruction('stlr', (XR.W0, Arm64MemOffset(XR.X1, 0))),
        Arm64Instruction('ldaxr', (XR.X0, Arm64MemOffset(XR.X1, 0))),
        Arm64Instruction('stlxr', (XR.W2, XR.X0, Arm64MemOffset(XR.X1, 0))),
        Arm64Instruction('casal', (XR.W0, XR.W1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('casal', (XR.X0, XR.X1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('casb', (XR.W0, XR.W1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('casab', (XR.W0, XR.W1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('caslb', (XR.W0, XR.W1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('casalb', (XR.W0, XR.W1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('casalb', (XR.W17, XR.WZR, Arm64MemOffset(XR.X0, 0))),
        Arm64Instruction('swpal', (XR.W0, XR.W1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('ldaddal', (XR.X0, XR.X1, Arm64MemOffset(XR.X2, 0))),
        Arm64Instruction('dmb', (Arm64Barrier.ISH,)),
    ]
    lines = [format_arm64_instruction(i) for i in cases]
    llvm = assemble_encodings('aarch64-linux-gnu', lines, mattr='+lse')
    for inst, text, ref in zip(cases, lines, llvm):
        assert encode_arm64_instruction(inst).data == ref, f'{text!r}'


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
