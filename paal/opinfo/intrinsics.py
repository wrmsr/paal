"""
The opcode-semantics IR: the small, primitive vocabulary a recipe is built from. This is our single representation of
"what a bytecode does", lifted out of CPython's C DSL (pyops/csrc/bytecodes.c) into data we own. It is higher than the
MIR (QBE) and lower than the C DSL; the baseline lowers each intrinsic to MIR.

The node TYPE is the discriminator (Java-style hierarchy), not a `kind` enum - so future passes can recognise, e.g., a
`Borrow` and elide it. Every node is a frozen, data-only dataclass with str/int/bool/tuple/nested-node fields only (no
enums), so the whole table round-trips through `repr()` to valid Python source and is JSON-friendly.

v1 lowers the stackref primitives (`Borrow`/`Dup`/.../`IsNull`) and the localsplus access to `_rt` shim calls, and the
leaves (`LeafCall`/`LeafCallTable`) to indirect calls through compile-time-constant addresses. Owning them as distinct
IR nodes now is what lets us inline/elide them later with no structural change.
"""
from ..utils import dataclasses as dc


##
# operands: what an intrinsic reads. A recipe-local value (Ref), an ambient pointer (Frame/Tstate), or an oparg slice.


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True)
class Operand:
    """Base for an intrinsic input."""


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class Ref(Operand):
    """A recipe-local value produced by an earlier intrinsic or bound from a stack input."""

    name: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class Frame(Operand):
    """The current `_PyInterpreterFrame *` (a function parameter)."""


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class Tstate(Operand):
    """The current `PyThreadState *` (a function parameter)."""


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True)
class OpargExpr(Operand):
    """Base for the compile-time-constant oparg, possibly sliced (e.g. the packed LOAD_FAST_..._LOAD_FAST_... pair)."""


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class Oparg(OpargExpr):
    """oparg"""


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class OpargHi(OpargExpr):
    """oparg >> 4"""


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class OpargLo(OpargExpr):
    """oparg & 15"""


##
# intrinsics: the recipe body elements. Each names its result(s) with `out` (recipe-local).


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True)
class Intrinsic:
    """Base for an opcode-semantics IR node."""


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class Null(Intrinsic):
    """out = PyStackRef_NULL: the null marker PUSH_NULL and the call-form LOAD_GLOBAL/LOAD_ATTR push (shimmed)."""

    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class LoadLocal(Intrinsic):
    """out = GETLOCAL(index): the _PyStackRef in frame->localsplus[index]."""

    index: OpargExpr
    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class Borrow(Intrinsic):
    """out = PyStackRef_Borrow(ref): a borrowed (non-owning) _PyStackRef."""

    ref: str
    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class Dup(Intrinsic):
    """out = PyStackRef_DUP(ref): a new owning _PyStackRef."""

    ref: str
    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class New(Intrinsic):
    """out = PyStackRef_FromPyObjectNew(obj): wrap a borrowed PyObject* as a new owning _PyStackRef."""

    obj: str
    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class Steal(Intrinsic):
    """out = PyStackRef_FromPyObjectSteal(obj): wrap an owned PyObject* as a _PyStackRef, stealing the reference."""

    obj: str
    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class Close(Intrinsic):
    """PyStackRef_CLOSE(ref): release a _PyStackRef (DECREF_INPUTS lowers to these)."""

    ref: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class XClose(Intrinsic):
    """PyStackRef_XCLOSE(ref): release a possibly-null _PyStackRef (STORE_FAST closes the previous local)."""

    ref: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class CheckLocalBound(Intrinsic):
    """
    Raise UnboundLocalError (naming local `index`) if that local slot is NULL, else continue. The guard of
    LOAD_FAST_CHECK / DELETE_FAST; may_error (the raise takes the op's error exit).
    """

    index: OpargExpr


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class StoreLocal(Intrinsic):
    """GETLOCAL(index) = ref: store a _PyStackRef into frame->localsplus[index] (the write half of STORE_FAST)."""

    index: OpargExpr
    ref: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class AsObjectBorrow(Intrinsic):
    """out = PyStackRef_AsPyObjectBorrow(ref): the borrowed PyObject* inside a _PyStackRef."""

    ref: str
    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class AsObjectSteal(Intrinsic):
    """out = PyStackRef_AsPyObjectSteal(ref): take ownership of the PyObject* out of a _PyStackRef."""

    ref: str
    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class IsNull(Intrinsic):
    """out = PyStackRef_IsNull(ref): a 0/1 word (shimmed in v1)."""

    ref: str
    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class IsFalse(Intrinsic):
    """out = PyStackRef_IsFalse(ref): a 0/1 word - ref is Py_False (shimmed; ref must be a bool singleton)."""

    ref: str
    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class IsTrue(Intrinsic):
    """out = PyStackRef_IsTrue(ref): a 0/1 word - ref is Py_True (shimmed; ref must be a bool singleton)."""

    ref: str
    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class IsNone(Intrinsic):
    """out = PyStackRef_IsNone(ref): a 0/1 word - ref is the None singleton (shimmed). POP_JUMP_IF_NONE's flag."""

    ref: str
    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class IsNotNone(Intrinsic):
    """out = !PyStackRef_IsNone(ref): a 0/1 word (shimmed). POP_JUMP_IF_NOT_NONE's branch flag."""

    ref: str
    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class BuildContainer(Intrinsic):
    """
    out = build a container from the operand-stack values[] window via `shim` (may raise on allocation/hashing).

    A marker for the lowerer's bespoke build path: the values are variable-arity (BUILD_MAP takes 2 per pair), and the
    shim borrows them into the container while the generated code closes the inputs - neither expressible in the
    fixed-slot recipe walk. `shim` is the _rt helper (paal_build_list/tuple/set/map).
    """

    out: str
    shim: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class SetFunctionAttribute(Intrinsic):
    """
    SET_FUNCTION_ATTRIBUTE(oparg) (attr, func -- func): install attr into func's defaults/closure/annotations slot (by
    oparg) and pass func through. A marker for the lowerer's bespoke path (attr is stolen into an internal field and
    func moves down a slot, past the consumed attr - not a fixed-slot shape).
    """


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class UnpackSequence(Intrinsic):
    """
    UNPACK_SEQUENCE(oparg): unpack the sequence into `oparg` stack slots. A marker for the lowerer's bespoke path - it
    steals the sequence and calls the unpack helper with a pointer to the (oparg-sized) output window.
    """


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class DoCall(Intrinsic):
    """
    out = vectorcall of the operand-stack [callable, self_or_null, args[oparg]] window (may raise).

    A marker for the lowerer's bespoke CALL path: the args are variable-arity and the input cleanup is a runtime-count
    loop, neither of which the fixed-slot recipe walk expresses. The lowerer computes the localsplus args pointer, calls
    the paal_call shim, and closes callable/self/args on the success path.
    """

    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class DoCallKw(Intrinsic):
    """
    out = vectorcall of the [callable, self_or_null, args[oparg], kwnames] window (may raise). Like DoCall but the
    trailing kwnames tuple names the keyword arguments; a marker for the lowerer's bespoke CALL path.
    """

    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class CallFunctionEx(Intrinsic):
    """
    out = PyObject_Call over the [func, null, callargs, kwargs] window (may raise) - the `f(*args, **kwargs)` form.

    A marker for the lowerer's bespoke CALL_FUNCTION_EX path: the shim folds in _MAKE_CALLARGS_A_TUPLE (coerce a non-
    tuple callargs, with ceval's error rewrite) then PyObject_Call, with kwargs being NULL when the call has no `**`.
    The kwargs slot is always present (a PUSH_NULL when absent), so the window is a fixed four slots, but the NULL
    kwargs and borrowed-then-teardown-closed cleanup are not what the fixed-slot recipe walk expresses.
    """

    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class GetIter(Intrinsic):
    """
    GET_ITER(oparg) (iterable -- iter, index_or_null): acquire an iterator (2-slot protocol in 3.15). For sequences
    with `_tp_iteritem` (`list`, `tuple`, `str`, `bytes`), leaves the container on stack and pushes a tagged 0 index;
    otherwise pushes `(iter, PyStackRef_NULL)`. `oparg` selects normal vs yield-from modes (replacing
    `GET_YIELD_FROM_ITER`). A marker for the lowerer's bespoke 2-output path.
    """


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class ForIter(Intrinsic):
    """
    FOR_ITER(iter, null_or_index -- iter, null_or_index, next): advance the 2-slot iterator (kept on the stack). On
    success pushes `out` (the next value) and falls through; on clean exhaustion jumps to the loop-exit target; a real
    iterator error goes to the error exit.

    A marker for the lowerer's bespoke FOR_ITER path: the two edges have different operand-stack depths (next is only
    present on fall-through) and exhaustion-vs-error is a runtime test, neither of which the fixed-slot recipe models.
    """

    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class PushExcInfo(Intrinsic):
    """
    PUSH_EXC_INFO(exc -- prev_exc, new_exc): install `exc` as the handled exception (tstate->exc_info) and push the
    previous one below it (new_exc is the same stackref, moved up). A marker for the lowerer's bespoke path - it calls
    paal_push_exc_info and moves the incoming exception up a slot, neither expressible as a fixed-slot recipe.
    """


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class RaiseVarargs(Intrinsic):
    """
    RAISE_VARARGS(oparg): the `raise` statement. oparg 0 = bare re-raise, 1 = `raise exc`, 2 = `raise exc from Y`. A
    marker for the lowerer's bespoke terminator - it steals the oparg-many operands, calls paal_raise, and jumps to this
    instruction's exception dest (an enclosing handler if protected, else the frame exit).
    """


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class Reraise(Intrinsic):
    """
    RERAISE(0): steal the exception on top of the stack, set it as the raised exception, and re-enter unwinding. A
    marker for the lowerer's bespoke path (it sets tstate's exception then jumps to this instruction's exception dest -
    an enclosing handler if the RERAISE is itself protected, else the frame exit).
    """


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class YieldValue(Intrinsic):
    """
    YIELD_VALUE(retval -- value): a generator's frame is suspended and `retval` handed to whoever resumed it; the
    next resumption continues at the following instruction with the sent value pushed where `retval` was. A marker
    for the lowerer's bespoke terminator (docs/61): the native code returns, and is entered again.
    """


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class Send(Intrinsic):
    """
    SEND(receiver, null_or_index, v -- receiver, null_or_index, retval): a `yield from` / `await` step - the value sent
    to the receiver (virtual iterator step when `null_or_index` is non-null and `v` is None, else `_PyIter_Send`). What
    it yields is `retval`, falling through to the YIELD_VALUE that passes it on; when it finishes, `retval` is its
    return value and SEND jumps to its target. A marker for the lowerer's bespoke terminator.
    """


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class EndSend(Intrinsic):
    """
    END_SEND(receiver, index_or_null, value -- val): the end of a `yield from` / `await` - the finished receiver closed,
    `index_or_null` dropped, its return value moved down into the receiver slot.
    """


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class EndAsyncFor(Intrinsic):
    """
    END_ASYNC_FOR(awaitable, exc --): the handler that ends an `async for` - a StopAsyncIteration closes the loop's
    two operands and falls through; any other exception is raised again, unwinding from here. A marker for the
    lowerer's bespoke path (paal_end_async_for).
    """


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class CleanupThrow(Intrinsic):
    """
    CLEANUP_THROW(sub_iter, null_in, last_sent_val, exc -- none, null_out, value): the handler of an exception thrown
    into a generator suspended in a `yield from`. Reached only by a throw() or close(), which the interpreter runs: a
    marker the lowerer never lowers - the frame goes to the interpreter at this instruction.
    """


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class ReturnGenerator(Intrinsic):
    """
    RETURN_GENERATOR(-- res): a generator function's first instruction - the frame is copied into a new generator
    object, which the call returns. A marker: the lowerer leaves it to the interpreter (the runtime never enters
    native code with a generator function's own call), and the instruction after it is where the first resumption
    starts.
    """


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class LoadSpecial(Intrinsic):
    """
    LOAD_SPECIAL(self -- method, self_or_null): `with`'s __enter__ / __exit__ lookup (_INSERT_NULL + _LOAD_SPECIAL). A
    marker for the lowerer's bespoke path: it moves self up a slot, puts a NULL below, and has paal_load_special resolve
    the special method in place - neither expressible as a fixed-slot recipe. May raise (a missing method).
    """


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class WithExceptStart(Intrinsic):
    """
    WITH_EXCEPT_START(exit_func, exit_self, lasti, prev, val -- ..., res): call __exit__ for the exception being handled
    inside a `with` block, pushing its result. A marker for the lowerer's bespoke path (paal_with_except_start reads the
    five-slot window in place). May raise.
    """


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class SwapOp(Intrinsic):
    """
    SWAP(oparg): exchange the top of the operand stack with the value oparg-deep below it (the window between is
    untouched). A marker for the lowerer's bespoke path: it swaps two localsplus slots in place - a pure relabeling, so
    no value flows through the fixed-slot recipe walk and there is no refcount effect.
    """


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class CompareOp(Intrinsic):
    """
    COMPARE_OP: out = PyObject_RichCompare(left, right, oparg >> 5), then coerced to a bool when oparg & 16 is set.

    A marker for the lowerer's bespoke path: the `oparg & 16` cast is a compile-time branch (the lowerer emits only the
    taken arm) and the coerce path does a raw Py_DECREF of the comparison result, neither of which the fixed-slot recipe
    walk expresses. The lowerer calls PyObject_RichCompare / PyObject_IsTrue / Py_DecRef directly - no per-op C shim.
    """

    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class LeafCall(Intrinsic):
    """out = sym(args...): a call to a runtime leaf (C-API or shim). may_error: NULL result jumps to the error exit."""

    sym: str
    args: tuple[Operand, ...]
    out: str | None
    may_error: bool = False


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class LeafCallTable(Intrinsic):
    """out = table[index](args...): an indirect call through a function-pointer table indexed by an oparg slice."""

    table: str
    index: OpargExpr
    args: tuple[Operand, ...]
    out: str | None
    may_error: bool = False


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class LeafCallInt(Intrinsic):
    """
    out = sym(args...): a call to a runtime leaf returning a C int (0/1/-1). may_error: a result < 0 jumps to the error
    exit (the int-error contract, distinct from LeafCall's NULL sentinel). The result is a 0/1 flag for a BoolFromInt
    once the error is checked. This is how the predicate ops (TO_BOOL/CONTAINS_OP) call PyObject_IsTrue /
    PySequence_Contains directly - no bool-materializing C shim.
    """

    sym: str
    args: tuple[Operand, ...]
    out: str
    may_error: bool = False


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class Identity(Intrinsic):
    """
    out = (left is right): a 0/1 flag from PyObject* pointer equality (the DSL's Py_Is). Pure - no error, no refcount
    effect. Feeds BoolFromInt (IS_OP).
    """

    left: str
    right: str
    out: str


@dc.dataclass(frozen=True, slots=True)
@dc.class_struct_options(no_gc=True)
class BoolFromInt(Intrinsic):
    """
    out = ((flag ^ invert) ? Py_True : Py_False) as an immortal _PyStackRef. `flag` is a 0/1 word (from LeafCallInt or
    Identity); `invert` is a compile-time oparg bit xored in (the negate flag of IS_OP/CONTAINS_OP), or None. The
    interned bool is materialized with no allocation and no per-op shim - the `res = flag ? True : False` DSL idiom.
    """

    flag: str
    out: str
    invert: OpargExpr | None = None
