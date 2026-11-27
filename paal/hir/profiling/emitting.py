"""
What the probes' recording code is made of: the type of a graph value as the machine reads it, and the little
state machines that keep "the one thing seen here, or that there were several" in a word.

A word starts at 0 (nothing seen), takes the first value seen, and is SEVERAL once another has been. In line there
is only the test that the word already holds what is seen now - one load, one compare, a branch not taken. A word
that changes does so in the runtime (paal._rt: paal_profile_seen and its kin - shared by every site, so a site is
a few instructions), once or twice in its life; and nothing writes a word that would not change, so a site many
threads run does not have them trading its cache line for nothing.
"""
import ctypes
import typing as ta

from ... import _rt
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ..ir.ops import Const
from ..ir.reps import Rep
from ..ir.values import Value
from ..lowering.rules import Emitter


##


_OBJ = object_layout()

# a word's value for "more than one thing was seen": no address (bit 0), never 0
SEVERAL = 1
# a word's value for "only exact int and exact float were seen": no address (bit 0), never 0 or SEVERAL
NUMBER = 3

# what a value that is not held as an object is, by how it is held
_REP_TYPES: ta.Mapping[Rep, type] = {Rep.INT: int, Rep.FLOAT: float, Rep.BOOL: bool}


def known_type(v: Value) -> type | None:
    """The type of a value the graph holds as a machine number or a flag; None for one held as an object."""

    return _REP_TYPES.get(check_rep(v))


def static_type(v: Value) -> type | None:
    """The type of a value that can only ever be of one: a machine number, a flag, a constant of the code's."""

    if isinstance(v, Const):
        return type(v.obj)
    return known_type(v)


def record_now(word: int, tp: type) -> None:
    """
    What the one-word machine would do on seeing `tp`, done by the compile - for an operand whose type it knows,
    which then needs no code at all. (The word may be written by running code meanwhile: the same benign race.)
    """

    at = ctypes.c_uint64.from_address(word)
    cur = at.value
    val = id(tp)
    if cur == 0:
        _rt.note_type(tp)
        at.value = val
    elif cur != val:
        if tp in (int, float) and cur in (id(int), id(float), NUMBER):
            at.value = NUMBER
        else:
            at.value = SEVERAL


def check_rep(v: Value) -> Rep:
    if v.rep is None:
        raise TypeError(v)
    return v.rep


def type_of(e: Emitter, v: Value) -> MirValue:
    """The address of the type of what `v` is: read from the object, or known from how the value is held."""

    tp = known_type(v)
    if tp is not None:
        return MirConst(id(tp))
    return e.b.load(e.b.add(e.obj(v), _OBJ.ob_type_offset), ty=Ty.L)


def one_or_several(e: Emitter, word: int, value: MirValue, *, a_type: bool) -> None:
    """
    The one-word machine, on the word at address `word`: nothing seen -> `value`; `value` again -> as it is;
    anything else -> SEVERAL. `a_type`: the value is a type's address (marked or not), noted as it is first kept.
    In line, the test that the word holds `value` already; out of line, that it is SEVERAL already; and the
    runtime for a word that changes (paal_profile_seen) - once or twice in its life.
    """

    b = e.b
    w = b.copy(word)
    done = e.cont()
    other = e.cont(cold=True)
    cur = b.load(w, ty=Ty.L)
    b.jnz(b.cmp('cnel', cur, value, ty=Ty.W), other, done)
    b.block(other)
    changes = e.cont()
    b.jnz(b.cmp('ceql', cur, SEVERAL, ty=Ty.W), done, changes)
    b.block(changes)
    b.call(e.helper('paal_profile_seen'), [(Ty.L, w), (Ty.L, value), (Ty.L, MirConst(int(a_type)))], ty=None)
    b.jmp(done)
    b.block(done)
