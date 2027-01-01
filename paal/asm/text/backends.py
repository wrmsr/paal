"""
Per-architecture glue for the text frontend: parse a mnemonic's operand text into operands and emit the instruction into
a section buffer, deciding (for branches) whether a target is a same-section label (resolved/relaxed in place) or an
external symbol (a relocation). Data-directive handling is arch-neutral and lives in the parser.
"""
import abc
import struct
import typing as ta

from ...utils.abstract import Abstract
from ..arch.amd64.assembler import BranchRelax
from ..arch.amd64.encoding import encode_amd64
from ..arch.amd64.operands import RIP
from ..arch.amd64.operands import Amd64Memory
from ..arch.amd64.registers import Amd64Register
from ..arch.amd64.registers import Amd64RegisterClass
from ..arch.arm64.assembler import make_arm64_branch_patch
from ..arch.arm64.encoding import encode_arm64
from ..arch.arm64.operands import Arm64BtiKind
from ..arch.arm64.operands import Arm64Condition
from ..arches import Arch
from ..buffers import CodeBuffer
from ..buffers import LabelResolver
from ..labels import Label
from ..relocations import SymbolRef
from ..relocations import SymbolRefModifier
from .amd64ops import Indirect
from .amd64ops import parse_amd64_operands
from .arm64ops import as_barrier
from .arm64ops import as_bti_kind
from .arm64ops import as_condition
from .arm64ops import as_sysreg
from .arm64ops import parse_arm64_operands


_GPR_CLASS = Amd64RegisterClass.GPR
_PACK_CALL_REL32 = struct.Struct('<BI').pack


SameSectionLabel: ta.TypeAlias = ta.Callable[[str], Label | None]


##


class TextBackend(Abstract):
    arch: ta.ClassVar[Arch]

    @abc.abstractmethod
    def parse_operands(self, operand_text: str) -> list:
        raise NotImplementedError

    @abc.abstractmethod
    def emit(self, buffer: CodeBuffer, mnemonic: str, operands: list, same_section_label: SameSectionLabel) -> None:
        raise NotImplementedError


_AMD64_CONDITIONS: tuple[str, ...] = (
    'o',
    'no',
    'b',
    'ae',
    'e',
    'ne',
    'be',
    'a',
    's',
    'ns',
    'p',
    'np',
    'l',
    'ge',
    'le',
    'g',
    'c',
    'nae',
    'nb',
    'nc',
    'z',
    'nz',
    'na',
    'nbe',
    'pe',
    'po',
    'nge',
    'nl',
    'ng',
    'nle',
)

_AMD64_BRANCHES: ta.AbstractSet[str] = frozenset([
    'callq',
    'call',
    'jmp',
    *(f'j{p}' for p in _AMD64_CONDITIONS),
])

# Bare unsuffixed `cmov<cc>` mnemonics (100% disjoint from suffixed `cmov<cc>{w,l,q}` forms).
_AMD64_BARE_CMOV: ta.AbstractSet[str] = frozenset(f'cmov{p}' for p in _AMD64_CONDITIONS)

# the conditional jumps that relax (jmp + j<cc>); a call is always rel32
_AMD64_RELAXING = frozenset(m for m in _AMD64_BRANCHES if m not in ('callq', 'call'))

# gas and llvm-mc take a sized mov's immediate modulo its operand size (gas warns): qbe stores a 64-bit constant to a
# stack slot as `movl $N, slot` then `movl $N>>32, 4+slot`, relying on it for the low half
_AMD64_TRUNCATING_MOV_MASKS: ta.Mapping[str, int] = frozendict({
    'movb': 0xff,
    'movw': 0xffff,
    'movl': 0xffffffff,
})

_WIDTH_SUFFIX: ta.Mapping[int, str] = frozendict({
    8: 'b',
    16: 'w',
    32: 'l',
    64: 'q',
})
_CVT_WIDTH_SUFFIX: ta.Mapping[int, str] = frozendict({
    32: 'l',
    64: 'q',
})


class Amd64TextBackend(TextBackend):
    arch = Arch.AMD64

    def parse_operands(self, operand_text: str) -> list:
        return parse_amd64_operands(operand_text)

    def emit(  # noqa: C901
            self,
            buffer: CodeBuffer,
            mnemonic: str,
            operands: list,
            same_section_label: SameSectionLabel,
    ) -> None:
        lock = False
        if mnemonic:
            c0 = mnemonic[0]
            if c0 == 'l' and mnemonic.startswith('lock '):
                lock = True
                mnemonic = mnemonic[5:]
                c0 = mnemonic[0] if mnemonic else ''
            if mnemonic == 'call':
                mnemonic = 'callq'
            elif mnemonic == 'mov' or (c0 == 'c' and mnemonic.startswith(('cmov', 'cvtsi2s'))):
                mnemonic = self._normalize_mnemonic(mnemonic, operands)

        n = len(operands)
        if n == 2:
            o0 = operands[0]
            o1 = operands[1]
            t0 = type(o0)
            t1 = type(o1)
            if t0 is Amd64Register and t1 is Amd64Register:
                buffer.put(*encode_amd64(mnemonic, operands, lock=lock))
                return
            if t0 is Indirect or t1 is Indirect:
                operands = [o0.operand if t0 is Indirect else o0, o1.operand if t1 is Indirect else o1]
                o0 = operands[0]
                o1 = operands[1]
                t0 = type(o0)
                t1 = type(o1)
            if t0 is int and (mask := _AMD64_TRUNCATING_MOV_MASKS.get(mnemonic)) is not None:
                operands = [o0 & mask, o1]
                o0 = operands[0]
            if t0 is Amd64Memory and o0.base is RIP and type(o0.disp) is SymbolRef:
                if self._try_emit_rip_label(
                        buffer,
                        mnemonic,
                        operands,
                        0,
                        o0.disp,
                        same_section_label,
                        lock=lock,
                ):
                    return
            elif t1 is Amd64Memory and o1.base is RIP and type(o1.disp) is SymbolRef:
                if self._try_emit_rip_label(
                        buffer,
                        mnemonic,
                        operands,
                        1,
                        o1.disp,
                        same_section_label,
                        lock=lock,
                ):
                    return
            buffer.put(*encode_amd64(mnemonic, operands, lock=lock))
            return

        if n == 1:
            o0 = operands[0]
            t0 = type(o0)
            if t0 is SymbolRef and mnemonic in _AMD64_BRANCHES:
                if o0.modifier is SymbolRefModifier.PLAIN:
                    if (lbl := same_section_label(o0.name)) is not None:
                        self._emit_label_branch(buffer, mnemonic, lbl, o0.addend)
                        return
                    # a direct call/jump to an external symbol relocates through the PLT, as gas/llvm do
                    operands = [SymbolRef(o0.name, o0.addend, SymbolRefModifier.PLT)]
            elif t0 is Indirect:
                if mnemonic == 'jmp':
                    mnemonic = 'jmpq'
                operands = [o0.operand]
                o0 = operands[0]
                t0 = type(o0)
            if t0 is Amd64Memory and o0.base is RIP and type(o0.disp) is SymbolRef:
                if self._try_emit_rip_label(
                        buffer,
                        mnemonic,
                        operands,
                        0,
                        o0.disp,
                        same_section_label,
                        lock=lock,
                ):
                    return
        elif n > 2:
            for o in operands:
                if type(o) is Indirect:
                    operands = [x.operand if type(x) is Indirect else x for x in operands]
                    break
            if type(operands[0]) is int and (mask := _AMD64_TRUNCATING_MOV_MASKS.get(mnemonic)) is not None:
                operands = [operands[0] & mask, *operands[1:]]
            for idx, op in enumerate(operands):
                if type(op) is Amd64Memory and op.base is RIP and type(op.disp) is SymbolRef:
                    if self._try_emit_rip_label(
                            buffer,
                            mnemonic,
                            operands,
                            idx,
                            op.disp,
                            same_section_label,
                            lock=lock,
                    ):
                        return

        buffer.put(*encode_amd64(mnemonic, operands, lock=lock))

    def _try_emit_rip_label(
            self,
            buffer: CodeBuffer,
            mnemonic: str,
            operands: list,
            idx: int,
            disp: SymbolRef,
            same_section_label: SameSectionLabel,
            *,
            lock: bool,
    ) -> bool:
        if disp.modifier is not SymbolRefModifier.PLAIN:
            return False
        lbl = same_section_label(disp.name)
        if lbl is None:
            return False
        ops = tuple(operands)
        addend = disp.addend
        zero_ops = (*ops[:idx], Amd64Memory(RIP, None, 1, 0), *ops[idx + 1:])
        size = len(encode_amd64(mnemonic, zero_ops, lock=lock)[0])

        def _rip_enc(
                offset: int,
                resolve: LabelResolver,
                _m: str = mnemonic,
                _ops: tuple = ops,
                _idx: int = idx,
                _lbl: Label = lbl,
                _add: int = addend,
                _sz: int = size,
                _lock: bool = lock,
        ) -> bytes:
            delta = resolve(_lbl) + _add - (offset + _sz)
            patched = (*_ops[:_idx], Amd64Memory(RIP, None, 1, delta), *_ops[_idx + 1:])
            return encode_amd64(_m, patched, lock=_lock)[0]

        buffer.put_patch(size, _rip_enc)
        return True

    def _normalize_mnemonic(self, mnemonic: str, operands: list) -> str:
        # gas infers the operand-size suffix from the register operands; qbe emits bare `mov` and bare `cmov<cc>`.
        # `_AMD64_BARE_CMOV` is disjoint from suffixed `cmov<cc>{w,l,q}`, so already-suffixed `cmov` forms pass
        # straight through while bare `cmov<cc>` gets its operand-width suffix appended.
        if mnemonic == 'mov' or mnemonic in _AMD64_BARE_CMOV:
            for o in operands:
                if type(o) is Amd64Register and o.cls is _GPR_CLASS:
                    return mnemonic + _WIDTH_SUFFIX[o.width]
        # cvtsi2ss/cvtsi2sd's source operand-width is inferred from the (gpr) source register
        if mnemonic in ('cvtsi2ss', 'cvtsi2sd'):
            for o in operands:
                if type(o) is Amd64Register and o.cls is _GPR_CLASS:
                    return mnemonic + _CVT_WIDTH_SUFFIX[o.width]
        return mnemonic

    def _emit_label_branch(self, buffer: CodeBuffer, mnemonic: str, target: Label, addend: int) -> None:
        if addend != 0:
            raise ValueError('branch to a local label with an addend is unsupported')
        if mnemonic in ('jmp', 'jmpq'):
            buffer.put_relaxable(BranchRelax('jmp', target))
        elif mnemonic in _AMD64_RELAXING:
            buffer.put_relaxable(BranchRelax(mnemonic, target))
        else:
            # a direct call: always rel32 (E8 cd)
            def encoder(offset: int, resolve: LabelResolver) -> bytes:
                delta = resolve(target) - (offset + 5)
                return _PACK_CALL_REL32(0xe8, delta & 0xffffffff)

            buffer.put_patch(5, encoder)


# the arm64 branch mnemonics whose final operand is a (label or symbol) target
_ARM64_BRANCH_ALIASES: ta.Mapping[str, str] = frozendict({
    f'b{c.name.lower()}': f'b.{c.name.lower()}' for c in Arm64Condition
})

_ARM64_LABEL_BRANCHES: ta.AbstractSet[str] = frozenset([
    'adr',
    'b',
    'bl',
    'cbz',
    'cbnz',
    'tbz',
    'tbnz',
    'ldr',
    *(f'b.{c.name.lower()}' for c in Arm64Condition),
])

# mnemonics whose trailing operand is a condition code
_ARM64_CONDITION_MNEMONICS: ta.AbstractSet[str] = frozenset([
    'cset',
    'csetm',
    'csel',
    'csinc',
    'csinv',
    'csneg',
    'cinc',
    'cinv',
    'cneg',
    'ccmp',
    'ccmn',
])


class Arm64TextBackend(TextBackend):
    arch = Arch.ARM64

    def parse_operands(self, operand_text: str) -> list:
        return parse_arm64_operands(operand_text)

    def emit(self, buffer: CodeBuffer, mnemonic: str, operands: list, same_section_label: SameSectionLabel) -> None:
        if (aliased := _ARM64_BRANCH_ALIASES.get(mnemonic)) is not None:
            mnemonic = aliased

        if operands:
            last = operands[-1]
            if type(last) is SymbolRef:
                if mnemonic in _ARM64_CONDITION_MNEMONICS:
                    if (cond := as_condition(last.name)) is not None:
                        operands = [*operands[:-1], cond]
                elif mnemonic == 'dmb':
                    if (barrier := as_barrier(last.name)) is not None:
                        operands = [barrier]
                elif mnemonic == 'bti':
                    if (bti := as_bti_kind(last.name)) is not None:
                        operands = [bti]
                elif mnemonic == 'mrs':
                    if (sysreg := as_sysreg(last.name)) is not None:
                        operands = [*operands[:-1], sysreg]
                elif mnemonic == 'adrp' and len(operands) == 2 and last.modifier is SymbolRefModifier.PLAIN:
                    operands = [operands[0], SymbolRef(last.name, last.addend, SymbolRefModifier.PAGE)]
                elif last.modifier is SymbolRefModifier.PLAIN and mnemonic in _ARM64_LABEL_BRANCHES:
                    if (lbl := same_section_label(last.name)) is not None:
                        self._emit_label_branch(buffer, mnemonic, operands[:-1], lbl, last.addend)
                        return

        elif mnemonic == 'bti':
            operands = [Arm64BtiKind.NONE]

        buffer.put(*encode_arm64(mnemonic, operands))

    def _emit_label_branch(self, buffer: CodeBuffer, mnemonic: str, head: list, target: Label, addend: int) -> None:
        if addend != 0:
            raise ValueError('branch to a local label with an addend is unsupported')

        buffer.put_patch(4, make_arm64_branch_patch(mnemonic, head, target))
