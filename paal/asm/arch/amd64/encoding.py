"""
amd64 instruction encoding: pick the first table form whose roles match the operands, fill the structural fields, and
assemble the bytes (legacy prefixes, rex, opcode, modrm/sib/disp, immediate) - emitting relocations for symbolic
displacements, branch targets, and absolute symbol immediates.

`Amd64EncodingTable` lazily builds per-arity flat dispatch tables (`_idx0`..`_idx3`) per mnemonic on demand, compiling
each valid `(mnemonic, operand-kinds)` entry into a specialized encoder closure via `formcomp.build_mnemonic_entry`.
Cache population respects the injectable `CacheWarmer` policy so ephemeral scratch threads defer permanent table writes.
"""
import threading
import typing as ta

from ...errors import EncodingError
from ...relocations import Relocation
from ...warming import CacheWarmer
from ...warming import get_cache_warmer
from .formcomp import BYTES
from .formcomp import GPR
from .formcomp import XMM
from .formcomp import XMM_KIND
from .formcomp import Amd64Form
from .formcomp import Amd64MnemEntry
from .formcomp import Enc1
from .formcomp import Enc2
from .formcomp import Enc3
from .formcomp import Encoded
from .formcomp import Kind
from .formcomp import assemble_general
from .formcomp import build_mnemonic_entry
from .instructions import Amd64Instruction
from .operands import Amd64Memory
from .operands import Amd64Operand
from .operands import Amd64Segment
from .registers import Amd64Register
from .specs import AMD64_SPECS_BY_MNEMONIC


##


class EncodedAmd64Instruction(ta.NamedTuple):
    data: bytes
    relocations: tuple[Relocation, ...]


def _apply_prefix(res: Encoded, seg: Amd64Segment | None, lock: bool) -> Encoded:
    pfx = (b'\xf0' if lock else b'') + (BYTES[seg.value] if seg is not None else b'')
    if not pfx:
        return res
    data, relocs = res
    if relocs:
        n = len(pfx)
        return pfx + data, tuple(r.shifted(n) for r in relocs)
    return pfx + data, ()


class Amd64EncodingTable:
    """Thread-safe lazy dispatch table for amd64 instruction encoding."""

    __slots__ = (
        '_forms',
        '_idx0',
        '_idx1',
        '_idx2',
        '_idx3',
        '_indexed',
        '_lock',
        '_warmer',
    )

    def __init__(self, *, warmer: CacheWarmer | None = None) -> None:
        super().__init__()

        self._warmer = warmer
        self._lock = threading.Lock()
        self._forms: dict[str, tuple[tuple[Amd64Form, ...], ...]] = {}
        self._indexed: set[str] = set()
        self._idx0: dict[str, Encoded] = {}
        self._idx1: dict[tuple[str, Kind], Enc1] = {}
        self._idx2: dict[tuple[str, Kind, Kind], Enc2] = {}
        self._idx3: dict[tuple[str, Kind, Kind, Kind], Enc3] = {}

    def _active_warmer(self) -> CacheWarmer:
        return self._warmer if self._warmer is not None else get_cache_warmer()

    def warm_mnemonic(self, mnemonic: str) -> None:
        if mnemonic in self._indexed:
            return
        with self._lock:
            if mnemonic in self._indexed:
                return
            ent = build_mnemonic_entry(mnemonic)
            if ent is None:
                return
            by_count, e0, e1, e2, e3 = ent
            self._forms[mnemonic] = by_count
            if e0 is not None:
                self._idx0[mnemonic] = e0
            for k0, fn1 in e1.items():
                self._idx1[(mnemonic, k0)] = fn1
            for (k0, k1), fn2 in e2.items():
                self._idx2[(mnemonic, k0, k1)] = fn2
            for (k0, k1, k2), fn3 in e3.items():
                self._idx3[(mnemonic, k0, k1, k2)] = fn3
            self._indexed.add(mnemonic)

    def _get_ephemeral_mnemonic(self, mnemonic: str, warmer: CacheWarmer) -> Amd64MnemEntry | None:
        ent = build_mnemonic_entry(mnemonic)
        if ent is not None:
            warmer.defer(self.warm_mnemonic, mnemonic)
        return ent

    def _ensure_mnemonic(self, mnemonic: str) -> tuple[tuple[Amd64Form, ...], ...] | None:
        if mnemonic in self._indexed:
            return self._forms.get(mnemonic)
        warmer = self._active_warmer()
        if warmer.should_defer():
            ent = self._get_ephemeral_mnemonic(mnemonic, warmer)
            return ent[0] if ent is not None else None
        self.warm_mnemonic(mnemonic)
        return self._forms.get(mnemonic)

    def encode(  # noqa: C901
            self,
            mnemonic: str,
            operands: ta.Sequence[Amd64Operand] = (),
            *,
            lock: bool = False,
    ) -> tuple[bytes, tuple[Relocation, ...]]:
        n = len(operands)
        indexed = self._indexed

        if n == 2:
            o0 = operands[0]
            k0: ta.Any = (
                (o0.width if o0.cls is GPR else (XMM_KIND if o0.cls is XMM and o0.width == 128 else None))
                if type(o0) is Amd64Register else type(o0)
            )
            o1 = operands[1]
            k1: ta.Any = (
                (o1.width if o1.cls is GPR else (XMM_KIND if o1.cls is XMM and o1.width == 128 else None))
                if type(o1) is Amd64Register else type(o1)
            )
            key2 = (mnemonic, k0, k1)
            fn2 = self._idx2.get(key2)
            if fn2 is None and mnemonic not in indexed:
                warmer = self._active_warmer()
                if warmer.should_defer():
                    ent = self._get_ephemeral_mnemonic(mnemonic, warmer)
                    fn2 = ent[3].get((k0, k1)) if ent is not None else None
                else:
                    self.warm_mnemonic(mnemonic)
                    fn2 = self._idx2.get(key2)
            if fn2 is not None:
                if (res := fn2(o0, o1)) is not None:
                    seg = (
                        ta.cast(Amd64Memory, o0).segment if k0 is Amd64Memory else
                        ta.cast(Amd64Memory, o1).segment if k1 is Amd64Memory else
                        None
                    )
                    return _apply_prefix(res, seg, lock) if (lock or seg is not None) else res
                raise EncodingError(
                    f'no encodable form of {mnemonic!r} for operands {operands!r} '
                    f'({len(AMD64_SPECS_BY_MNEMONIC[mnemonic])} forms considered)',
                )

        elif n == 1:
            o0 = operands[0]
            k0 = (
                (o0.width if o0.cls is GPR else (XMM_KIND if o0.cls is XMM and o0.width == 128 else None))
                if type(o0) is Amd64Register else type(o0)
            )
            key1 = (mnemonic, k0)
            fn1 = self._idx1.get(key1)
            if fn1 is None and mnemonic not in indexed:
                warmer = self._active_warmer()
                if warmer.should_defer():
                    ent = self._get_ephemeral_mnemonic(mnemonic, warmer)
                    fn1 = ent[2].get(k0) if ent is not None else None
                else:
                    self.warm_mnemonic(mnemonic)
                    fn1 = self._idx1.get(key1)
            if fn1 is not None:
                if (res := fn1(o0)) is not None:
                    seg = ta.cast(Amd64Memory, o0).segment if k0 is Amd64Memory else None
                    return _apply_prefix(res, seg, lock) if (lock or seg is not None) else res
                raise EncodingError(
                    f'no encodable form of {mnemonic!r} for operands {operands!r} '
                    f'({len(AMD64_SPECS_BY_MNEMONIC[mnemonic])} forms considered)',
                )

        elif n == 0:
            res0 = self._idx0.get(mnemonic)
            if res0 is None and mnemonic not in indexed:
                warmer = self._active_warmer()
                if warmer.should_defer():
                    ent = self._get_ephemeral_mnemonic(mnemonic, warmer)
                    res0 = ent[1] if ent is not None else None
                else:
                    self.warm_mnemonic(mnemonic)
                    res0 = self._idx0.get(mnemonic)
            if res0 is not None:
                return _apply_prefix(res0, None, lock) if lock else res0

        elif n == 3:
            o0 = operands[0]
            k0 = (
                (o0.width if o0.cls is GPR else (XMM_KIND if o0.cls is XMM and o0.width == 128 else None))
                if type(o0) is Amd64Register else type(o0)
            )
            o1 = operands[1]
            k1 = (
                (o1.width if o1.cls is GPR else (XMM_KIND if o1.cls is XMM and o1.width == 128 else None))
                if type(o1) is Amd64Register else type(o1)
            )
            o2 = operands[2]
            k2: ta.Any = (
                (o2.width if o2.cls is GPR else (XMM_KIND if o2.cls is XMM and o2.width == 128 else None))
                if type(o2) is Amd64Register else type(o2)
            )
            key3 = (mnemonic, k0, k1, k2)
            fn3 = self._idx3.get(key3)
            if fn3 is None and mnemonic not in indexed:
                warmer = self._active_warmer()
                if warmer.should_defer():
                    ent = self._get_ephemeral_mnemonic(mnemonic, warmer)
                    fn3 = ent[4].get((k0, k1, k2)) if ent is not None else None
                else:
                    self.warm_mnemonic(mnemonic)
                    fn3 = self._idx3.get(key3)
            if fn3 is not None:
                if (res := fn3(o0, o1, o2)) is not None:
                    return _apply_prefix(res, None, lock) if lock else res
                raise EncodingError(
                    f'no encodable form of {mnemonic!r} for operands {operands!r} '
                    f'({len(AMD64_SPECS_BY_MNEMONIC[mnemonic])} forms considered)',
                )

        if (by_count := self._ensure_mnemonic(mnemonic)) is None:
            raise EncodingError(f'unknown amd64 mnemonic: {mnemonic!r}')

        if n < len(by_count):
            for form in by_count[n]:
                for matches, op in zip(form.matchers, operands):
                    if not matches(op):
                        break
                else:
                    return assemble_general(form, operands, lock)

        raise EncodingError(
            f'no encodable form of {mnemonic!r} for operands {operands!r} '
            f'({len(AMD64_SPECS_BY_MNEMONIC[mnemonic])} forms considered)',
        )


_DEFAULT_TABLE = Amd64EncodingTable()

encode_amd64 = _DEFAULT_TABLE.encode


def encode_amd64_instruction(inst: Amd64Instruction) -> EncodedAmd64Instruction:
    return EncodedAmd64Instruction(*encode_amd64(inst.mnemonic, inst.operands, lock=inst.lock))
