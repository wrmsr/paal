"""
What an attribute was read from (LOAD_ATTR): up to two types - a method read off one of two classes can still be
planned - and, where the owner was itself a class (`Color.RED`, `Config.make()`), that class.

Two words: the first thing seen, and the second - or SEVERAL once there was a third. A thing seen is the owner's
type; or, for an owner that is a class, the class itself, marked, so that a class is told from an instance of its
metaclass and two classes are two things.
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


@dc.dataclass(frozen=True)
class Receiver:
    """What the owner of an attribute read has been."""

    things: int  # how many: 0 (never run), 1, 2, or 3 for more
    cls: type | None = None  # the first type (for a class that was the owner: its metaclass)
    second: type | None = None  # the second, where there were two types
    itself: type | None = None  # the one class the owner itself always was

    @property
    def one(self) -> type | None:
        return self.cls if self.things == 1 else None


@kind
class Receivers(Probe[Receiver]):
    name = 'receivers'

    def watches(self, instr: DecodedInstr) -> ta.Sequence[int] | None:
        return (0,) if instr.opinfo.name == 'LOAD_ATTR' else None

    def words(self, instr: DecodedInstr) -> int:
        return 2

    def record(self, e: Emitter, seen: ta.Sequence[Value], words: int) -> None:
        # In line: the owner is an instance of the type the first word holds already. Everything else - a second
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
            b.call(e.helper('paal_profile_seen_two'), [(Ty.L, w), (Ty.L, plain)], ty=None)  # (a machine number)
        b.jmp(done)
        b.block(done)

    def read(self, words: ta.Sequence[int], look: Lookup) -> Receiver:
        first, second = words
        if first == 0:
            return Receiver(0)
        if second == 0:
            if first & _ITSELF:
                cls = look.type(first & ~_ITSELF)
                return Receiver(1, type(cls) if cls is not None else None, itself=cls)
            return Receiver(1, look.type(first))
        if second == SEVERAL or (first | second) & _ITSELF:
            return Receiver(3)  # (three things, two classes, or a class and an instance: nothing to plan on)
        return Receiver(2, look.type(first), look.type(second))
