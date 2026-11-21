"""
What a call called (CALL, CALL_KW): the one thing, or that there were several.

One word, and five things a callable can be recorded as - by what is the same from call to call, not by the
object, which for a bound method is made anew at every read:

- a plain function: its code object (a function is one of any number over a code object; the plan guards it);
- a bound method of a plain function: that function's code object, marked;
- a builtin function or bound builtin method: its method definition, marked - static for the process's life;
- a class called as `type` calls one - its metaclass `type`, or one with no `__call__` of its own: the class;
- anything else - an instance with a `__call__`, a weakref, a method descriptor: its type, marked.
"""
import dataclasses as dc
import types
import typing as ta

from ....bytecode.decoding import DecodedInstr
from ....cpy.layout import object_layout
from ....mir.nodes import Ty
from ...ir.values import Value
from ...lowering.rules import Emitter
from ..emitting import SEVERAL
from ..emitting import type_of
from ..probes import Lookup
from ..probes import Probe
from ..probes import kind


##


_OBJ = object_layout()

# What a word holds besides an address, in bits 1 and 2 (bit 0 is SEVERAL's; eight-byte alignment is all a static
# type or method definition is sure of): a code, not flags.
_KIND = 6
_BOUND = 2  # a code object's address: called through a bound method
_BUILTIN = 4  # a method definition's address
_INSTANCE = 6  # a type's address: an instance of it was what was called


@dc.dataclass(frozen=True)
class Callee:
    """What was called at a site."""

    # 'never' (not run), 'several', or what the one thing was: 'function', 'bound' (a bound method of a function),
    # 'builtin', 'class', 'instance' - or 'gone': one thing, which no longer resolves
    kind: str
    code: types.CodeType | None = None  # 'function', 'bound': the function's code
    cls: type | None = None  # 'class': the class; 'instance': the type of what was called
    addr: int = 0  # 'builtin': its method definition's address; 'gone': the address recorded


@kind
class Callees(Probe[Callee]):
    name = 'callees'

    def watches(self, instr: DecodedInstr) -> ta.Sequence[int] | None:
        return (0,) if instr.opinfo.name in ('CALL', 'CALL_KW') else None  # (the callable is the window's first)

    def record(self, e: Emitter, seen: ta.Sequence[Value], words: int) -> None:
        # In line: the callable is a plain function, and the word holds its code already. Everything else - another
        # kind of callable, a word that changes - is the runtime's (paal_profile_callee, which puts the callable
        # in the forms above: the one place besides this module that knows them).
        b = e.b
        callee = e.obj(seen[0])
        w = b.copy(words)
        function, same, slow, done = e.cont(), e.cont(), e.cont(cold=True), e.cont()
        b.jnz(b.cmp('cnel', type_of(e, seen[0]), _OBJ.function_type_addr, ty=Ty.W), slow, function)
        b.block(function)
        code = b.load(b.add(callee, _OBJ.function_code_offset), ty=Ty.L)
        b.jnz(b.cmp('cnel', b.load(w, ty=Ty.L), code, ty=Ty.W), slow, same)
        b.block(same)
        b.jmp(done)
        b.block(slow)
        b.call(e.helper('paal_profile_callee'), [(Ty.L, w), (Ty.L, callee)], ty=None)
        b.jmp(done)
        b.block(done)

    def read(self, words: ta.Sequence[int], look: Lookup) -> Callee:
        word, = words
        if word == 0:
            return Callee('never')
        if word == SEVERAL:
            return Callee('several')
        what, addr = word & _KIND, word & ~_KIND
        if what == _BOUND:
            code = look.code(addr)
            return Callee('bound', code=code) if code is not None else Callee('gone', addr=addr)
        if what == _BUILTIN:
            return Callee('builtin', addr=addr)
        if what == _INSTANCE:
            tp = look.type(addr)
            return Callee('instance', cls=tp) if tp is not None else Callee('gone', addr=addr)
        code = look.code(addr)
        if code is not None:
            return Callee('function', code=code)
        tp = look.type(addr)
        return Callee('class', cls=tp) if tp is not None else Callee('gone', addr=addr)
