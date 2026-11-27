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
from ....mir.nodes import Const as MirConst
from ....mir.nodes import Ty
from ...ir.values import Value
from ...lowering.rules import Emitter
from ..emitting import SEVERAL
from ..emitting import one_or_several
from ..emitting import record_now
from ..emitting import static_type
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
    # 'function', 'bound': the single PyFunctionObject seen (or None if several closures / gone)
    func: ta.Any = dc.field(default=None, compare=False)
    # for CALL with oparg in (1, 2, 3) (e.g. len(x), bool(x), object.__setattr__): single observed type of arg 0
    arg0_cls: type | None = dc.field(default=None, compare=False)


@kind
class Callees(Probe[Callee]):
    name = 'callees'

    def watches(self, instr: DecodedInstr) -> ta.Sequence[int] | None:
        if instr.opinfo.name == 'CALL' and instr.oparg in (1, 2, 3):
            return (0, 2)  # (callable and first positional argument)
        return (0,) if instr.opinfo.name in ('CALL', 'CALL_KW') else None  # (the callable is the window's first)

    def words(self, instr: DecodedInstr) -> int:
        return 3 if instr.opinfo.name == 'CALL' and instr.oparg in (1, 2, 3) else 2

    def record(self, e: Emitter, seen: ta.Sequence[Value], words: int) -> None:
        # In line: the callable is a plain function, word 0 holds its code already, and word 1 holds either this
        # function or SEVERAL. Everything else - another kind of callable, a word that changes - is the runtime's
        # (paal_profile_callee, which puts the callable in the forms above).
        b = e.b
        callee = e.obj(seen[0])
        w = b.copy(words)
        function, same_code, check_sev, same, slow, done = (
            e.cont(), e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont())
        b.jnz(b.cmp('cnel', type_of(e, seen[0]), _OBJ.function_type_addr, ty=Ty.W), slow, function)
        b.block(function)
        code = b.load(b.add(callee, _OBJ.function_code_offset), ty=Ty.L)
        # Functions lexically nested inside `e.code` are allocated afresh on each invocation by MAKE_FUNCTION:
        # mark word 1 as SEVERAL before slow/check so paal_profile_callee never notes an ephemeral nested closure
        # in paal_noted_types (which would retain captured locals until settle, e.g. test_scope.testLeaks).
        for nc in e.code.co_consts:
            if isinstance(nc, types.CodeType):
                mark_nested, next_nc = e.cont(cold=True), e.cont()
                b.jnz(b.cmp('ceql', code, id(nc), ty=Ty.W), mark_nested, next_nc)
                b.block(mark_nested)
                b.store(MirConst(SEVERAL), b.add(w, 8), ty=Ty.L)
                b.jmp(next_nc)
                b.block(next_nc)
        b.jnz(b.cmp('cnel', b.load(w, ty=Ty.L), code, ty=Ty.W), slow, same_code)
        b.block(same_code)
        w1 = b.load(b.add(w, 8), ty=Ty.L)
        b.jnz(b.cmp('ceql', w1, callee, ty=Ty.W), same, check_sev)
        b.block(check_sev)
        b.jnz(b.cmp('ceql', w1, SEVERAL, ty=Ty.W), same, slow)
        b.block(same)
        b.jmp(done)
        b.block(slow)
        b.call(e.helper('paal_profile_callee'), [(Ty.L, w), (Ty.L, callee)], ty=None)
        b.jmp(done)
        b.block(done)
        if len(seen) > 1:
            known = static_type(seen[1])
            if known is not None:
                record_now(words + 16, known)
            else:
                one_or_several(e, words + 16, type_of(e, seen[1]), a_type=True)

    def read(self, words: ta.Sequence[int], look: Lookup) -> Callee:
        word = words[0]
        func_word = words[1] if len(words) > 1 else 0
        arg0_word = words[2] if len(words) > 2 else 0
        arg0_cls = look.type(arg0_word) if arg0_word > 1 else None
        if word == 0:
            return Callee('never', arg0_cls=arg0_cls)
        if word == SEVERAL:
            return Callee('several', arg0_cls=arg0_cls)
        what, addr = word & _KIND, word & ~_KIND
        if what == _BOUND:
            code = look.code(addr)
            if code is None:
                return Callee('gone', addr=addr, arg0_cls=arg0_cls)
            fn = look.func(func_word) if func_word > 1 else None
            if fn is not None and fn.__code__ is not code:
                fn = None
            return Callee('bound', code=code, func=fn, arg0_cls=arg0_cls)
        if what == _BUILTIN:
            return Callee('builtin', addr=addr, arg0_cls=arg0_cls)
        if what == _INSTANCE:
            tp = look.type(addr)
            return (
                Callee('instance', cls=tp, addr=func_word if func_word > 1 else 0, arg0_cls=arg0_cls)
                if tp is not None else Callee('gone', addr=addr, arg0_cls=arg0_cls)
            )
        code = look.code(addr)
        if code is not None:
            fn = look.func(func_word) if func_word > 1 else None
            if fn is not None and fn.__code__ is not code:
                fn = None
            return Callee('function', code=code, func=fn, arg0_cls=arg0_cls)
        tp = look.type(addr)
        return (
            Callee('class', cls=tp, arg0_cls=arg0_cls)
            if tp is not None else Callee('gone', addr=addr, arg0_cls=arg0_cls)
        )
