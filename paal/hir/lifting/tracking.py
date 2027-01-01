"""
What the lifter keeps of the frame as it walks the bytecode: the operand stack and the locals as values, what is known
of those values, and - inside a body spliced in - what the body holds. The lifter's rules (attributes, calls) read
and write these.
"""
import array
import re
import types
import typing as ta
import weakref

from ...cpy.layout import lru_cache_layout
from ...utils import dataclasses as dc
from ..ir.ops import Dup
from ..ir.ops import LoadStack
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import SetDiscard
from ..ir.ops import StoreDictItem
from ..ir.ops import StoreField
from ..ir.ops import SwapLocal
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.values import Phi
from ..ir.values import Value


##


_V = ta.TypeVar('_V')


def type_in(cls: object, types_set: frozenset[type] | tuple[type, ...]) -> ta.TypeGuard[type]:
    """
    Membership check for static builtin type sets (`type(t) is type`) immune to custom metaclass `__hash__`/`__eq__`
    while keeping the underlying `frozenset` exact for HIR self-acceleration.
    """

    return type(cls) is type and cls in types_set


def type_get(table: ta.Mapping[type, _V], cls: object) -> _V | None:
    """Lookup in a static builtin type mapping immune to custom metaclass `__hash__`/`__eq__`."""

    return table.get(cls) if type(cls) is type else None


class Unbound:
    """A local nothing has been bound to on any way here: its slot is empty."""


class Safe:
    """A local not known, but for this: its slot is empty, or holds a number - something whose release runs nothing."""


UNBOUND = Unbound()
SAFE = Safe()

Local: ta.TypeAlias = Value | Unbound | Safe | None  # None: not known - the frame has it

NUMBERS = (Rep.INT, Rep.FLOAT)

# whose values are released without running anything (no weakref support, no arbitrary-object fields)
NO_FINALIZER: frozenset[type] = frozenset((
    int,
    float,
    bool,
    str,
    bytes,
    bytearray,
    complex,
    type(None),
    range,
    type(iter(range(0))),
))


def is_pending(v: Local) -> bool:
    return isinstance(v, Value) and v.rep in NUMBERS


def may_be_null(v: Value, st: State | None = None, _seen: set[Phi] | None = None) -> bool:
    """
    Whether a stack value may hold `PyStackRef_NULL` at runtime (e.g. `Null`, an untyped `LoadStack` reloaded across
    an `observed` release or generic instruction, or a `Phi` merging `Null` with a receiver).
    """

    while isinstance(v, Dup):
        v = v.args[0]
    if v.rep is not Rep.REF or v.type is not None:
        return False
    if st is not None and (v in st.types or v in st.ints or v in st.floats):
        return False
    if isinstance(v, LoadStack):
        return not v.non_null
    if isinstance(v, Phi):
        if not v.incoming:
            return True
        seen = set() if _seen is None else _seen
        if v in seen:
            return False
        seen.add(v)
        return any(may_be_null(inc, st, seen) for inc in v.incoming)

    if isinstance(v, MaterializeLocal) and len(v.args) > 1:
        return True

    return isinstance(
        v,
        (
            Null,
            SwapLocal,
            SetDiscard,
            StoreField,
            StoreDictItem,
        ),
    )


@dc.dataclass(slots=True)
class Entry:
    value: Value = dc.field() | dc.field_options(repr_fn='short')
    owned: bool = False
    # a borrow of this pending local (`value` is its machine number)
    local: int | None = dc.field(default=None) | dc.field_options(repr_fn='or_none')


class TypeFact(ta.NamedTuple):
    cls: type
    version: int


@dc.dataclass(slots=True)
class State:
    stack: list[Entry] = dc.field() | dc.field_options(repr_fn='short')
    locals: list[Local] = dc.field() | dc.field_options(repr_fn='short')
    # an object -> its value as a machine int, where that is known here
    ints: dict[Value, Value] = dc.field() | dc.field_options(repr_fn='short')
    floats: dict[Value, Value] = dc.field() | dc.field_options(repr_fn='short')  # ... as a double
    # an object -> the type a guard has found it to be an instance of, and the version it found the type at: good
    # until Python runs (which may change the type) - except for IMMUTABLE_TYPES, which never change
    types: dict[Value, TypeFact] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    # a pending local -> the flag that says whether its number is its value now (FrameState.live), where that is not
    # simply so
    live: dict[int, Value] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    # a polymorphic Phi(Const(fn1), ...) -> ((fn1, owner, TypeFact1), ...): cleared whenever Python runs so
    # polymorphic CALL dispatch can restore the exact receiver TypeFact inside each specialized arm
    poly_types: dict[Value, tuple[tuple[object, Value, TypeFact], ...]] = (
        dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    )
    # Bitmask of local indices cached before Python ran: emit GuardNoFrameObject lazily only when a stale cached local
    # is read, relied on by a droppable store, or carried into a multi-predecessor join (freshly stored locals clear
    # their bit so back-to-back calls and chains don't spuriously emit frame guards).
    needs_frame_guard_mask: int = 0

    def copy(self) -> State:
        return State(
            [Entry(e.value, e.owned, e.local) for e in self.stack],
            list(self.locals),
            dict(self.ints),
            dict(self.floats),
            dict(self.types),
            dict(self.live),
            dict(self.poly_types),
            self.needs_frame_guard_mask,
        )

    def clear_types(self) -> None:
        self.types = {k: v for k, v in self.types.items() if type_in(v.cls, IMMUTABLE_TYPES)}
        self.poly_types.clear()

    def number(self, v: Local) -> Rep | None:
        """The kind of machine number a local being this is known to be, if it is known to be one."""

        if not isinstance(v, Value):
            return None
        if v.rep in NUMBERS:
            return v.rep
        if v.type is int or v in self.ints:
            return Rep.INT
        if v.type is float or v in self.floats:
            return Rep.FLOAT
        return None

    def droppable(self, v: Local) -> bool:
        """Whether a local being this means its slot holds nothing whose release could run anything."""

        if isinstance(v, (Unbound, Safe)):
            return True
        if not isinstance(v, Value):
            return False
        if v.rep in NUMBERS or type_in(v.type, NO_FINALIZER) or v in self.ints or v in self.floats:
            return True
        tf = self.types.get(v)
        return tf is not None and type_in(tf.cls, NO_FINALIZER)


class NotInlinedError(Exception):
    """A call's body turned out not to be one this lifter splices in: the call stays a call."""


@dc.dataclass(slots=True)
class Inline:
    """
    The body of a call being spliced in. It has no frame: its locals and its stack are values only, and whatever of
    it leaves to the interpreter leaves from the call - the caller's frame as the call found it, the interpreter
    making the call itself - which is right because nothing in a body spliced in can be seen from outside it until
    it returns: such a body reads, computes and returns (anything else and it is not spliced).
    """

    # the frame at the call (with what the callers of a nested splice hold)
    call_state: FrameState = dc.field() | dc.field_options(repr_fn='short')
    nparams: int
    depth: int
    func: types.FunctionType | None  # the function whose body it is (None for unescaped local MAKE_FUNCTION splice)
    local_cells: tuple[Value, ...] | None = (
        dc.field(default=None) | dc.field_options(repr_fn='short')
    )  # enclosing frame's cell Values for a local closure splice
    owned_locals: set[int] = (
        dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    )  # the body's locals holding a reference of their own
    maybe_unbound: set[int] = (
        dc.field(default_factory=set) | dc.field_options(repr_fn='short')
    )  # owned_locals whose SSA value may be Null() at runtime
    deferred: list[Value] = (
        dc.field(default_factory=list) | dc.field_options(repr_fn='short')
    )  # references the body has done with: given up after it
    in_loop: bool = False  # inside a loop: release overwritten/popped refs in place instead of deferring
    # Where the body can say how far it has got (docs/79): the block of the caller's the code goes on at once the
    # call's result has been had another way. A frame
    # state made inside the body then carries the callee's own frame (states.CalleeFrame), and whatever of the body
    # cannot go on - a guard missed, an instruction with no typed form - goes on in the interpreter *in the
    # callee*: what the body did before is not done again, so it may do what can be seen. Without (a body inside
    # a body): the way out is the call made again, and the body must be one that can be: it reads, computes, returns.
    resumed: ta.Any = dc.field(default=None) | dc.field_options(repr_fn='short')  # (graphs.Block)
    # the body has done something that can be seen - a store or a call-out - on the way it is being lifted along:
    # from here the call cannot be made again, and a way out is the interpreter's, from the callee's frame
    done: bool = False
    # Python may have run inside the body (an un-inlined call-out): the caller must clear its type facts
    ran_python: bool = False
    # Number of frame-pushing un-inlined call-outs emitted along this path through the body
    callouts: int = 0
    # Number of call-outs emitted inside a loop of this body
    loop_callouts: int = 0
    # Caller-known type/const facts monomorphized a polymorphic attribute or call site inside this body
    monomorphized: bool = False
    window: int = 0  # the entries of the caller's stack the spliced instruction takes (CalleeFrame.window)
    quiet: bool = False  # its ways out are not counted (CalleeFrame.quiet)
    counting: bool = False  # engine is currently measuring this splice's way-out rate (counted_sites)
    # enclosing spliced body's CalleeFrame snapshot at this nested call site (depth > 1), with its operand stack
    # truncated below this call's window
    parent_frame: CalleeFrame | None = dc.field(default=None) | dc.field_options(repr_fn='short')
    # newly allocated instance for a constructor splice (returned instead of `__init__`'s None)
    ctor_inst: Value | None = dc.field(default=None) | dc.field_options(repr_fn='short')


_CMETHOD_TYPE: type = type(re.compile('').match)

# static C builtin types that are immutable (Py_TPFLAGS_IMMUTABLETYPE) and non-heap: neither `__class__` on any
# instance nor the class's own dict/version tag can ever change during the process's life.
IMMUTABLE_TYPES: frozenset[type] = frozenset({
    int,
    float,
    bool,
    str,
    bytes,
    bytearray,
    array.array,
    complex,
    type(None),
    list,
    tuple,
    dict,
    frozendict,
    set,
    frozenset,
    sentinel,
    range,
    slice,
    weakref.ref,
    types.FunctionType,
    types.MethodType,
    types.BuiltinFunctionType,
    types.MethodDescriptorType,
    types.ClassMethodDescriptorType,
    types.WrapperDescriptorType,
    _CMETHOD_TYPE,
})

# the types an object of which is of that type for good: `__class__` cannot be assigned
_FIXED_TYPES = IMMUTABLE_TYPES


def fixed_type(obj: object) -> type | None:
    """
    The type to record as known for an object read as a constant: its exact type where that cannot change, else
    nothing. A module's `__class__` can be assigned, and a class's, and any instance's of a class written in
    Python; a type recorded for one of those would be believed after it stopped being true.
    """

    tp = type(obj)
    return tp if type_in(tp, _FIXED_TYPES) else None


def is_definition(obj: object) -> bool:
    """
    What a global is taken to stay, and so is read as a constant behind a guard (`_load_global`): a function, a
    bound Python method, a builtin, a module, a class. Asked of the object's exact type - `isinstance` would ask the
    object for its `__class__`, which a program's object may answer with code of its own (and a mock with a lie).
    """

    tp = type(obj)
    return (
        tp is types.FunctionType or
        (tp is types.MethodType and type(ta.cast(types.MethodType, obj).__func__) is types.FunctionType) or
        tp is types.BuiltinFunctionType or
        tp is types.WrapperDescriptorType or
        tp is _CMETHOD_TYPE or
        tp is lru_cache_layout().wrapper_type or
        tp is types.ModuleType or
        issubclass(tp, type)
    )


class SplicedSites(ta.NamedTuple):
    """
    What the engine says of the sites whose bodies are spliced in, by the offset of the instruction spliced
    (docs/81). `quiet`: the site's ways out were held against its executions (counted: profiling.kinds.executions),
    and the splice kept - its ways out are not counted any more.
    """

    quiet: frozenset[int] = frozenset()


NO_SPLICED_SITES = SplicedSites()
