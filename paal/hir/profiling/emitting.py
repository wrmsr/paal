"""
What the probes' recording code is made of: the type of a graph value as the machine reads it, and the little
state machines that keep "the one thing seen here, or that there were several" in a word.

A word starts at 0 (nothing seen), takes the first value seen, and is SEVERAL once another has been. In line there
is only the test that the word already holds what is seen now - one load, one compare, a branch not taken. A word
that changes does so in the runtime (paal._rt: ll_profile_seen and its kin - shared by every site, so a site is
a few instructions), once or twice in its life; and nothing writes a word that would not change, so a site many
threads run does not have them trading its cache line for nothing.
"""
import array as _array
import typing as ta

from ... import _rt
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ..ir.ops import Const
from ..ir.reps import Rep
from ..ir.values import Value
from ..lowering.assets import RuntimeAssets
from ..lowering.mirstate import MirEmitter


##


_OBJ = object_layout()

# a word's value for "more than one thing was seen": no address (bit 0), never 0
SEVERAL = 1
# a word's value for "only exact int and exact float were seen": no address (bit 0), never 0 or SEVERAL
NUMBER = 3
# a word's value for "only exact int was seen, and at least one value was >= 2**60 (3+ digits)": never 0/1/3
BIG_INT = 5
# a word's value for "only exact array.array with integer typecode ('i'/'q'/'l'/'I'/'B') was seen": never 0/1/3/5
ARRAY_INT = 7
# a word's value for "only exact array.array with double typecode ('d') was seen": never 0/1/3/5/7
ARRAY_DBL = 9
# a word's value for "only exact tuple was seen, and at least one tuple was not a pure hash/eq key": never 0/1/3/5/7/9
IMPURE_TUPLE = 11
# single-format integer array.array sentinels (degrade to ARRAY_INT if multiple integer typecodes are seen at one site)
ARRAY_INT_I = 13
ARRAY_INT_U32 = 15
ARRAY_INT_Q = 17
ARRAY_INT_B = 19
ARRAY_INT_SENTINELS: tuple[int, ...] = (
    ARRAY_INT,
    ARRAY_INT_I,
    ARRAY_INT_U32,
    ARRAY_INT_Q,
    ARRAY_INT_B,
)
_COMPACT_INT_LIMIT = 1 << 59

_PURE_CONST_LEAVES: frozenset[type] = frozenset({
    int,
    str,
    bytes,
    bool,
    type(None),
})


def is_pure_key_const_tuple(obj: object, depth: int = 0) -> bool:
    """Mirror `ll_is_pure_key_tuple`: whether constant tuple `obj` can use pure-C dict/set key hashing & equality."""

    if type(obj) is not tuple or len(obj) > 8:
        return False
    for el in obj:
        tp: ta.Any = type(el)
        if tp in _PURE_CONST_LEAVES:
            continue
        if tp is tuple:
            if depth >= 2 or not is_pure_key_const_tuple(el, depth + 1):
                return False
            continue
        if (
            issubclass(tp, int) and
            tp.__hash__ is int.__hash__ and
            tp.__eq__ is int.__eq__
        ):
            continue
        if (
            tp is type or
            (
                issubclass(tp, type) and
                tp.__hash__ is type.__hash__ and
                tp.__eq__ is type.__eq__
            )
        ):
            continue
        if (
            tp.__hash__ is object.__hash__ and
            tp.__eq__ is object.__eq__
        ):
            continue
        return False
    return True


# what a value that is not held as an object is, by how it is held
_REP_TYPES: ta.Mapping[Rep, type] = frozendict({
    Rep.INT: int,
    Rep.FLOAT: float,
    Rep.BOOL: bool,
})


def known_type(v: Value) -> type | None:
    """The type of a value the graph holds as a machine number or a flag; None for one held as an object."""

    return _REP_TYPES.get(check_rep(v))


def static_type(v: Value) -> type | None:
    """The type of a value that can only ever be of one: a machine number, a flag, a constant of the code's."""

    if isinstance(v, Const):
        return type(v.obj)
    return known_type(v)


def record_now(word: int, tp: type, *, big_int: bool = False, impure_tuple: bool = False) -> None:
    """
    What the one-word machine would do on seeing `tp`, done by the compile - for an operand whose type it knows,
    which then needs no code at all. (The word may be written by running code meanwhile: the same benign race.)
    """

    cur = _rt.atomic_read_u64(word)
    val = (
        BIG_INT if (big_int and tp is int) else
        IMPURE_TUPLE if (impure_tuple and tp is tuple) else
        id(tp)
    )
    if cur == 0:
        _rt.note_type(tp)
        _rt.atomic_write_u64(word, val)

    elif cur != val:
        if tp is int and cur in (id(int), BIG_INT):
            if big_int:
                _rt.atomic_write_u64(word, BIG_INT)

        elif tp is tuple and cur in (id(tuple), IMPURE_TUPLE):
            if impure_tuple:
                _rt.atomic_write_u64(word, IMPURE_TUPLE)

        elif tp in (int, float) and cur in (id(int), id(float), NUMBER, BIG_INT):
            _rt.atomic_write_u64(word, NUMBER)

        elif tp is _array.array and cur in (id(_array.array), *ARRAY_INT_SENTINELS, ARRAY_DBL):
            _rt.atomic_write_u64(word, id(_array.array))

        else:
            _rt.atomic_write_u64(word, SEVERAL)


def record_operand_seen(
        mir: MirEmitter,
        assets: RuntimeAssets,
        word: int,
        v: Value,
) -> None:
    """
    Record an operand's type (plus `BIG_INT` when exact `int` values reach >= 3 digits / >= 2**60, and
    `IMPURE_TUPLE` when exact `tuple` values contain non-pure-key elements).
    Static values record at compile time; dynamic objects call `ll_profile_seen_operand` with zero extra CFG blocks.
    """

    known = static_type(v)
    if known is not None:
        is_big = (
            isinstance(v, Const) and
            type(v.obj) is int and
            not (-_COMPACT_INT_LIMIT < v.obj < _COMPACT_INT_LIMIT)
        )
        is_impure_tup = (
            known is tuple and
            isinstance(v, Const) and
            not is_pure_key_const_tuple(v.obj)
        )
        record_now(word, known, big_int=is_big, impure_tuple=is_impure_tup)
        return

    b = mir.b
    b.call(assets.helper('ll_profile_seen_operand'), [(Ty.L, b.copy(word)), (Ty.L, mir.obj(v))], ty=None)


def check_rep(v: Value) -> Rep:
    if v.rep is None:
        raise TypeError(v)
    return v.rep


def type_of(mir: MirEmitter, v: Value) -> MirValue:
    """The address of the type of what `v` is: read from the object, or known from how the value is held."""

    tp = known_type(v)
    if tp is not None:
        return MirConst(id(tp))
    return mir.b.load(mir.b.add(mir.obj(v), _OBJ.ob_type_offset), ty=Ty.L)


def one_or_several(
        mir: MirEmitter,
        assets: RuntimeAssets,
        word: int,
        value: MirValue,
        *,
        a_type: bool,
) -> None:
    """
    The one-word machine, on the word at address `word`: nothing seen -> `value`; `value` again -> as it is;
    anything else -> SEVERAL. `a_type`: the value is a type's address (marked or not), noted as it is first kept.
    In line, the test that the word holds `value` already; out of line, that it is SEVERAL already; and the
    runtime for a word that changes (ll_profile_seen) - once or twice in its life.
    """

    b = mir.b
    w = b.copy(word)
    done = mir.cont()
    other = mir.cont(cold=True)
    cur = b.load(w, ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('cnel', cur, value, ty=Ty.W), other, done)
    b.block(other)
    changes = mir.cont()
    b.jnz(b.cmp('ceql', cur, SEVERAL, ty=Ty.W), done, changes)
    b.block(changes)
    b.call(assets.helper('ll_profile_seen'), [(Ty.L, w), (Ty.L, value), (Ty.L, MirConst(int(a_type)))], ty=None)
    b.jmp(done)
    b.block(done)
