"""
What an attribute was read from (LOAD_ATTR): up to six types - a field or method read off up to six classes can
still be planned as a polymorphic inline cache - and, where the owner was itself a class (`Color.RED`,
`Config.make()`), that class.

Six words: up to six distinct things seen, or SEVERAL in the sixth word once there was a seventh. A thing seen is
the owner's type; or, for an owner that is a class, the class itself, marked, so that a class is told from an
instance of its metaclass and two classes are two things.
"""
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ....mir.nodes import Ty
from ....utils import dataclasses as dc
from ...ir.values import Value
from ...lowering.assets import RuntimeAssets
from ...lowering.mirstate import MirEmitter
from ..emitting import SEVERAL
from ..emitting import known_type
from ..emitting import type_of
from ..probes import Lookup
from ..probes import Probe
from ..probes import kind


##


# the mark on a word that holds a class which was itself the owner (bit 0 is SEVERAL's; an address has bits 0-2
# clear - eight-byte alignment is all a static type is sure of)
_ITSELF = 2
MAX_RECEIVERS = 6


@dc.dataclass(frozen=True, slots=True)
class Receiver:
    """What the owner of an attribute read has been."""

    things: int  # how many: 0 (never run), 1..6, or 7 for more / mixed classes
    cls: type | None = None  # the first type (for a class that was the owner: its metaclass)
    second: type | None = None  # the second, where there were at least two instance types
    itself: type | None = None  # the one class the owner itself always was
    types: tuple[type, ...] = ()  # the 2..6 resolved instance types when polymorphic
    itself_classes: tuple[type, ...] = ()  # the 2..6 resolved classes when owner was polymorphic classes

    @property
    def one(self) -> type | None:
        return self.cls if self.things == 1 else None


@kind
class Receivers(Probe[Receiver]):
    name = 'receivers'

    def watches(self, instr: DecodedInstr) -> ta.Sequence[int] | None:
        name = instr.opinfo.name
        if name in ('LOAD_ATTR', 'LOAD_SPECIAL', 'TO_BOOL') or (name == 'BINARY_OP' and instr.oparg == 26):
            return (0,)
        if name in ('STORE_ATTR', 'CONTAINS_OP'):
            return (1,)
        if name == 'LOAD_SUPER_ATTR':
            return (2,)
        return None

    def words(self, instr: DecodedInstr) -> int:
        return MAX_RECEIVERS

    def record(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            seen: ta.Sequence[Value],
            words: int,
    ) -> None:
        # Delegate directly to `ll_profile_owner` / `ll_profile_seen_six` (0 extra CFG blocks in `hir_first`).
        b = mir.b
        owner = seen[0]
        w = b.copy(words)
        if known_type(owner) is None:
            b.call(assets.helper('ll_profile_owner'), [(Ty.L, w), (Ty.L, mir.obj(owner))], ty=None)
        else:
            b.call(assets.helper('ll_profile_seen_six'), [(Ty.L, w), (Ty.L, type_of(mir, owner))], ty=None)

    def read(self, words: ta.Sequence[int], look: Lookup) -> Receiver:
        raw: list[int] = []
        several = False
        for w in words:
            if w == 0:
                break
            if w == SEVERAL:
                several = True
                break
            if w not in raw:
                raw.append(w)

        if several:
            if raw and not any(w & _ITSELF for w in raw):
                resolved_m = tuple(t for w in raw if (t := look.type(w)) is not None)
                if len(resolved_m) >= 2:
                    return Receiver(MAX_RECEIVERS + 1, resolved_m[0], resolved_m[1], types=resolved_m)
            return Receiver(MAX_RECEIVERS + 1)

        if not raw:
            return Receiver(0)

        if len(raw) == 1:
            first = raw[0]
            if first & _ITSELF:
                cls = look.type(first & ~_ITSELF)
                return Receiver(1, type(cls) if cls is not None else None, itself=cls)

            return Receiver(1, look.type(first))

        if any(w & _ITSELF for w in raw):
            if all(w & _ITSELF for w in raw):
                resolved_cls = tuple(look.type(w & ~_ITSELF) for w in raw)
                if not any(c is None for c in resolved_cls):
                    return Receiver(len(raw), itself_classes=ta.cast('tuple[type, ...]', resolved_cls))
            return Receiver(MAX_RECEIVERS + 1)  # (mixed class and instance, or dead class: nothing to plan on)
        resolved = tuple(look.type(w) for w in raw)
        if any(t is None for t in resolved):
            return Receiver(len(raw), resolved[0], resolved[1])
        return Receiver(len(raw), resolved[0], resolved[1], types=ta.cast('tuple[type, ...]', resolved))
