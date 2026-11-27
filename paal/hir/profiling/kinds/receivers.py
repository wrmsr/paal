"""
What an attribute was read from (LOAD_ATTR): up to six types - a field or method read off up to six classes can
still be planned as a polymorphic inline cache - and, where the owner was itself a class (`Color.RED`,
`Config.make()`), that class.

Six words: up to six distinct things seen, or SEVERAL in the sixth word once there was a seventh. A thing seen is
the owner's type; or, for an owner that is a class, the class itself, marked, so that a class is told from an
instance of its metaclass and two classes are two things.
"""
import dataclasses as dc
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ....mir.nodes import Ty
from ...ir.values import Value
from ...lowering.rules import Emitter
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


@dc.dataclass(frozen=True)
class Receiver:
    """What the owner of an attribute read has been."""

    things: int  # how many: 0 (never run), 1..6, or 7 for more / mixed classes
    cls: type | None = None  # the first type (for a class that was the owner: its metaclass)
    second: type | None = None  # the second, where there were at least two instance types
    itself: type | None = None  # the one class the owner itself always was
    types: tuple[type, ...] = ()  # the 2..6 resolved instance types when polymorphic

    @property
    def one(self) -> type | None:
        return self.cls if self.things == 1 else None


@kind
class Receivers(Probe[Receiver]):
    name = 'receivers'

    def watches(self, instr: DecodedInstr) -> ta.Sequence[int] | None:
        name = instr.opinfo.name
        if name in ('LOAD_ATTR', 'LOAD_SPECIAL', 'TO_BOOL', 'GET_YIELD_FROM_ITER'):
            return (0,)
        if name == 'STORE_ATTR':
            return (1,)
        return None

    def words(self, instr: DecodedInstr) -> int:
        return MAX_RECEIVERS

    def record(self, e: Emitter, seen: ta.Sequence[Value], words: int) -> None:
        # In line: the owner is an instance of the type the first word holds already. Everything else - another
        # type, a class that is itself the owner, a word that changes - is the runtime's (paal_profile_owner, which
        # makes the mark above: the one place besides this module that knows it).
        b = e.b
        owner = seen[0]
        plain = type_of(e, owner)
        w = b.copy(words)
        slow, done = e.cont(cold=True), e.cont()
        b.jnz(b.cmp('cnel', b.load(w, ty=Ty.L), plain, ty=Ty.W), slow, done)
        b.block(slow)
        if known_type(owner) is None:
            b.call(e.helper('paal_profile_owner'), [(Ty.L, w), (Ty.L, e.obj(owner))], ty=None)
        else:
            b.call(e.helper('paal_profile_seen_six'), [(Ty.L, w), (Ty.L, plain)], ty=None)  # (a machine number)
        b.jmp(done)
        b.block(done)

    def read(self, words: ta.Sequence[int], look: Lookup) -> Receiver:
        raw: list[int] = []
        for w in words:
            if w == 0:
                break
            if w == SEVERAL:
                return Receiver(MAX_RECEIVERS + 1)
            if w not in raw:
                raw.append(w)
        if not raw:
            return Receiver(0)
        if len(raw) == 1:
            first = raw[0]
            if first & _ITSELF:
                cls = look.type(first & ~_ITSELF)
                return Receiver(1, type(cls) if cls is not None else None, itself=cls)
            return Receiver(1, look.type(first))
        if any(w & _ITSELF for w in raw):
            return Receiver(MAX_RECEIVERS + 1)  # (multiple classes, or a class and an instance: nothing to plan on)
        resolved = tuple(look.type(w) for w in raw)
        if any(t is None for t in resolved):
            return Receiver(len(raw), resolved[0], resolved[1])
        return Receiver(len(raw), resolved[0], resolved[1], types=ta.cast('tuple[type, ...]', resolved))
