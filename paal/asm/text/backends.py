"""
Per-architecture glue for the text frontend: parse a mnemonic's operand text into operands and emit the instruction into
a section buffer, deciding (for branches) whether a target is a same-section label (resolved/relaxed in place) or an
external symbol (a relocation). Data-directive handling is arch-neutral and lives in the parser.
"""
import abc
import typing as ta

from ...utils import check
from ...utils.abstract import Abstract
from ..amd64.assembler import _BranchRelax  # noqa: PLC2701
from ..amd64.encoding import encode_amd64
from ..amd64.operands import RIP
from ..amd64.operands import Amd64Memory
from ..amd64.operands import Amd64Register
from ..amd64.registers import Amd64RegisterClass
from ..arches import Arch
from ..arm64.encoding import encode_arm64
from ..arm64.operands import Arm64Condition
from ..buffers import CodeBuffer
from ..buffers import LabelResolver
from ..labels import Label
from ..relocations import SymbolRef
from ..relocations import SymbolRefModifier
from .amd64ops import Indirect
from .amd64ops import parse_amd64_operands
from .arm64ops import as_barrier
from .arm64ops import as_condition
from .arm64ops import parse_arm64_operands


_GPR_CLASS = Amd64RegisterClass.GPR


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


_AMD64_BRANCHES: ta.AbstractSet[str] = frozenset([
    'callq', 'call', 'jmp', 'jmpq',
    *(f'j{p}' for p in ('o', 'no', 'b', 'ae', 'e', 'ne', 'be', 'a', 's', 'ns', 'p', 'np', 'l', 'ge', 'le', 'g',
                        'c', 'nae', 'nb', 'nc', 'z', 'nz', 'na', 'nbe', 'pe', 'po', 'nge', 'nl', 'ng', 'nle')),
])

# the conditional jumps that relax (jmp + j<cc>); a call is always rel32
_AMD64_RELAXING = frozenset(m for m in _AMD64_BRANCHES if m not in ('callq', 'call'))

# gas and llvm-mc take a sized mov's immediate modulo its operand size (gas warns): qbe stores a 64-bit constant to a
# stack slot as `movl $N, slot` then `movl $N>>32, 4+slot`, relying on it for the low half
_AMD64_TRUNCATING_MOVS: ta.Mapping[str, int] = {
    'movb': 8,
    'movw': 16,
    'movl': 32,
}


class Amd64TextBackend(TextBackend):
    arch = Arch.AMD64

    def parse_operands(self, operand_text: str) -> list:
        return parse_amd64_operands(operand_text)

    def emit(self, buffer: CodeBuffer, mnemonic: str, operands: list, same_section_label: SameSectionLabel) -> None:
        lock = False
        if mnemonic.startswith('lock '):
            lock = True
            mnemonic = mnemonic[5:]
        mnemonic = self._normalize_mnemonic(mnemonic, operands)

        if mnemonic in _AMD64_BRANCHES and len(operands) == 1 and isinstance(operands[0], SymbolRef):
            ref = operands[0]
            if ref.modifier is SymbolRefModifier.PLAIN:
                if (lbl := same_section_label(ref.name)) is not None:
                    self._emit_label_branch(buffer, mnemonic, lbl, ref.addend)
                    return
                # a direct call/jump to an external symbol relocates through the PLT, as gas/llvm do
                operands = [SymbolRef(ref.name, ref.addend, SymbolRefModifier.PLT)]

        ops = tuple(o.operand if isinstance(o, Indirect) else o for o in operands)
        if (bits := _AMD64_TRUNCATING_MOVS.get(mnemonic)) is not None and ops and isinstance(ops[0], int):
            ops = (ops[0] & ((1 << bits) - 1), *ops[1:])
        for idx, op in enumerate(ops):
            if (
                    isinstance(op, Amd64Memory)
                    and op.is_rip_relative
                    and isinstance(op.disp, SymbolRef)
                    and op.disp.modifier is SymbolRefModifier.PLAIN
                    and (lbl := same_section_label(op.disp.name)) is not None
            ):
                addend = op.disp.addend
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
                return
        buffer.put(*encode_amd64(mnemonic, ops, lock=lock))

    def _normalize_mnemonic(self, mnemonic: str, operands: list) -> str:
        # gas infers the operand-size suffix from the register operands; qbe emits bare `mov` and bare `cmov<cc>`
        # (the condition suffix overlaps the width letters, so cmov is always treated as unsuffixed here). Append
        # the width suffix so they match the suffixed spec-table forms.
        if mnemonic == 'mov' or mnemonic.startswith('cmov'):
            width = next((o.width for o in operands if isinstance(o, Amd64Register) and o.cls is _GPR_CLASS), None)
            if width is not None:
                return mnemonic + {8: 'b', 16: 'w', 32: 'l', 64: 'q'}[width]
        # cvtsi2ss/cvtsi2sd's source operand-width is inferred from the (gpr) source register
        if mnemonic in ('cvtsi2ss', 'cvtsi2sd'):
            width = next((o.width for o in operands if isinstance(o, Amd64Register) and o.cls is _GPR_CLASS), None)
            if width is not None:
                return mnemonic + {32: 'l', 64: 'q'}[width]
        return mnemonic

    def _emit_label_branch(self, buffer: CodeBuffer, mnemonic: str, target: Label, addend: int) -> None:
        check.arg(addend == 0, 'branch to a local label with an addend is unsupported')
        if mnemonic in ('jmp', 'jmpq'):
            buffer.put_relaxable(_BranchRelax('jmp', target))
        elif mnemonic in _AMD64_RELAXING:
            buffer.put_relaxable(_BranchRelax(mnemonic, target))
        else:
            # a direct call: always rel32 (E8 cd)
            def encoder(offset: int, resolve: LabelResolver) -> bytes:
                delta = resolve(target) - (offset + 5)
                return b'\xe8' + (delta & 0xffffffff).to_bytes(4, 'little')

            buffer.put_patch(5, encoder)


# the arm64 branch mnemonics whose final operand is a (label or symbol) target
_ARM64_BRANCH_ALIASES: ta.Mapping[str, str] = {f'b{c.name.lower()}': f'b.{c.name.lower()}' for c in Arm64Condition}

_ARM64_LABEL_BRANCHES: ta.AbstractSet[str] = frozenset([
    'b', 'bl', 'cbz', 'cbnz', 'tbz', 'tbnz', 'ldr', *(f'b.{c.name.lower()}' for c in Arm64Condition),
])

# mnemonics whose trailing operand is a condition code
_ARM64_CONDITION_MNEMONICS: ta.AbstractSet[str] = frozenset([
    'cset', 'csetm', 'csel', 'csinc', 'csinv', 'csneg', 'cinc', 'cinv', 'cneg', 'ccmp', 'ccmn',
])


class Arm64TextBackend(TextBackend):
    arch = Arch.ARM64

    def parse_operands(self, operand_text: str) -> list:
        return parse_arm64_operands(operand_text)

    def emit(self, buffer: CodeBuffer, mnemonic: str, operands: list, same_section_label: SameSectionLabel) -> None:
        mnemonic = _ARM64_BRANCH_ALIASES.get(mnemonic, mnemonic)
        operands = self._resolve_context_operands(mnemonic, operands)

        # adrp's bare symbol operand is a page reference
        if mnemonic == 'adrp' and len(operands) == 2 and isinstance(operands[1], SymbolRef) \
                and operands[1].modifier is SymbolRefModifier.PLAIN:
            operands = [operands[0], SymbolRef(operands[1].name, operands[1].addend, SymbolRefModifier.PAGE)]

        if mnemonic in _ARM64_LABEL_BRANCHES and operands and isinstance(operands[-1], SymbolRef) \
                and operands[-1].modifier is SymbolRefModifier.PLAIN:
            ref = operands[-1]
            lbl = same_section_label(ref.name)
            if lbl is not None:
                self._emit_label_branch(buffer, mnemonic, operands[:-1], lbl, ref.addend)
                return

        buffer.put(*encode_arm64(mnemonic, tuple(operands)))

    def _resolve_context_operands(self, mnemonic: str, operands: list) -> list:
        # condition codes (cset/csel/...) and barriers (dmb) arrive parsed as symbols, since they collide with
        # plausible symbol names; resolve them from the mnemonic
        if mnemonic in _ARM64_CONDITION_MNEMONICS and operands and isinstance(operands[-1], SymbolRef):
            cond = as_condition(operands[-1].name)
            if cond is not None:
                return [*operands[:-1], cond]
        if mnemonic == 'dmb' and operands and isinstance(operands[0], SymbolRef):
            barrier = as_barrier(operands[0].name)
            if barrier is not None:
                return [barrier]
        return operands

    def _emit_label_branch(self, buffer: CodeBuffer, mnemonic: str, head: list, target: Label, addend: int) -> None:
        check.arg(addend == 0, 'branch to a local label with an addend is unsupported')

        def encoder(offset: int, resolve: LabelResolver) -> bytes:
            return encode_arm64(mnemonic, (*head, resolve(target) - offset))[0]

        buffer.put_patch(4, encoder)
