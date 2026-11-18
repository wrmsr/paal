"""
The rules of calls that are instructions of the graph: a builtin whose answer the code can find itself.
"""
from ... import _rt
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import IsInstance
from ..ir.ops import TypeOf
from .rules import Emitter
from .rules import lowers


##


_TYPE = _rt.get_type_layout()


@lowers(TypeOf)
def _type_of(e: Emitter, op: TypeOf) -> MirValue | None:
    b = e.b
    return b.sr_new(b.load(b.add(e.obj(op.args[0]), _TYPE['ob_type_offset']), ty=Ty.L))


@lowers(IsInstance)
def _is_instance(e: Emitter, op: IsInstance) -> MirValue | None:
    # PyObject_IsInstance's own first question, in line: the object's type is the class itself. Then what the
    # runtime knows without running anything (paal_isinstance_remembered): a base of the type's; a tuple of classes
    # holding either; a plain class the type is no kind of, where the type's `__class__` is object's own (the one
    # way it could still be yes); an ABC's remembered answer. What is left is the full check (paal_isinstance: the
    # interpreter's, with an ABC asked through the C function under its `__instancecheck__`), which may run Python
    # and may raise: called with the frame in order, on a path of its own.
    b = e.b
    state = check.not_none(op.state)
    obj, cls = e.obj(op.args[0]), e.obj(op.args[1])
    exact, other, known, full, done = e.cont(), e.cont(), e.cont(), e.cont(cold=True), e.cont()
    tp = b.load(b.add(obj, _TYPE['ob_type_offset']), ty=Ty.L)
    b.jnz(b.cmp('ceql', tp, cls, ty=Ty.W), exact, other)
    b.block(exact)
    b.store(1, e.meet, ty=Ty.W)
    b.jmp(done)
    b.block(other)
    remembered = check.not_none(b.call(
        e.helper('paal_isinstance_remembered'), [(Ty.L, obj), (Ty.L, cls)], ty=Ty.W))
    b.jnz(b.cmp('csltw', remembered, 0, ty=Ty.W), full, known)
    b.block(known)
    b.store(remembered, e.meet, ty=Ty.W)
    b.jmp(done)
    b.block(full, cold=True)
    e.call_out_aside(op.instr, state)
    answer = check.not_none(b.call(e.helper('paal_isinstance'), [(Ty.L, obj), (Ty.L, cls)], ty=Ty.W))
    answered = e.cont(cold=True)
    b.jnz(b.cmp('csltw', answer, 0, ty=Ty.W), e.raised(op.instr, state), answered)
    b.block(answered, cold=True)
    b.store(b.cmp('cnew', answer, 0, ty=Ty.W), e.meet, ty=Ty.W)
    b.jmp(done)
    b.block(done)
    e.consumed(state, 4)
    return b.cmp('cnew', b.load(e.meet, ty=Ty.W), 0, ty=Ty.W)
