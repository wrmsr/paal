"""
The CPython runtime's primitive operations as MIR macros (see mir.nodes.Macro). Each mirrors one inline function or
macro from the free-threaded 3.15 headers; `expand` holds the implementation of each in plain MIR.

Operands are explicit, never implied: an op that may touch a refcount takes the thread id (`tid`, the owner check of
biased refcounting) as an operand, and frame ops take the frame (and bytecode base). So a pass sees every data
dependency in the operand list.

Stackref ops (pycore_stackref.h, Py_GIL_DISABLED):

    SrBorrow(dst; ref)              PyStackRef_Borrow             ref | TAG
    SrDup(dst; ref, tid)            PyStackRef_DUP                untagged -> Py_INCREF; same bits
    SrNew(dst; obj, tid)            PyStackRef_FromPyObjectNew    deferred obj -> obj | TAG, else Py_INCREF + obj
    SrSteal(dst; obj)               PyStackRef_FromPyObjectSteal  obj (same bits)
    SrAsObjBorrow(dst; ref)         PyStackRef_AsPyObjectBorrow   ref & ~TAG
    SrAsObjSteal(dst; ref, tid)     PyStackRef_AsPyObjectSteal    tagged -> Py_INCREF; ref & ~TAG
    SrTryNewCompare(dst; src, obj, tid)  _Py_TryIncrefCompareStackRef  (0 if src moved)
    SrTryNewCompareStrong(...)      _Py_TryIncrefCompare          always owned, never tagged
    SrClose(-; ref, tid)            PyStackRef_CLOSE              untagged -> Py_DECREF
    SrXClose(-; ref, tid)           PyStackRef_XCLOSE             same (NULL is tagged)
    SrIsNull/IsNone/IsNotNone/IsTrue/IsFalse(dst:w; ref)

Refcounts (refcount.h, Py_GIL_DISABLED):

    Incref(-; obj, tid)             Py_INCREF
    Decref(-; obj, tid)             Py_DECREF - may deallocate, i.e. run arbitrary code

Frame state (the generated code's half of ceval's frame contract):

    SetStackTop(-; frame, depth)            frame->stackpointer = localsplus + depth
    SetInstrPtr(-; frame, bytecode, off)    frame->instr_ptr = bytecode + off
"""
from ..mir.nodes import Macro
from ..utils import dataclasses as dc


##
# _PyStackRef


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SrBorrow(Macro):
    observes_frame = False


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SrDup(Macro):
    observes_frame = False


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SrNew(Macro):
    observes_frame = False


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SrSteal(Macro):
    observes_frame = False


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SrAsObjBorrow(Macro):
    observes_frame = False


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SrAsObjSteal(Macro):
    observes_frame = False


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SrTryNewCompare(Macro):
    """
    _Py_TryIncrefCompareStackRef(src, obj): a new stackref to `obj`, just loaded from the shared slot `src` - or 0 if
    another thread replaced the slot's value meanwhile. Deferred / immortal / owned-by-this-thread values are handled
    inline; the shared-count case (atomic, then a re-check of `src`) calls into C. (dst; src, obj, tid)
    """

    observes_frame = True  # the C slow path Py_DECREFs obj when src moved: possibly a dealloc, i.e. arbitrary code


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SrTryNewCompareStrong(SrTryNewCompare):
    """
    SrTryNewCompare's owned variant: never a tagged result - a deferred object is incref'd like any other. For values
    held where the free-threaded GC cannot see them: it keeps a deferred object alive only through tagged references on
    a frame's visible stack (localsplus up to stackpointer), and an inlined body's scratch frame and registers are not
    on any frame. (dst; src, obj, tid) - 0 if src moved.
    """


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SrClose(Macro):
    observes_frame = True  # a Py_DECREF to zero deallocates: __del__, weakref callbacks, a GC


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SrXClose(Macro):
    observes_frame = True


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SrCloseFast(Macro):
    """
    A close made only where it runs nothing (docs/74): a tagged reference, an immortal object, one of this thread's
    that is not at its last local reference. Then the result is 0. Otherwise nothing has been done and the result is
    1: the reference is still the caller's, to close - with SrClose - where a deallocation may run.

    Where the result is the last thing its block computes and what the block's `jnz` tests, it is used by nothing
    else: the expansion makes no result there and sends each arm where the branch would (expand.py).
    """

    observes_frame = False


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True)
class SrPredicate(Macro):
    """A 0/1 (w) test of a stackref against a constant; subclasses differ only in the test."""

    observes_frame = False


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SrIsNull(SrPredicate):
    pass


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SrIsNone(SrPredicate):
    pass


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SrIsNotNone(SrPredicate):
    pass


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SrIsTrue(SrPredicate):
    pass


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SrIsFalse(SrPredicate):
    pass


##
# refcounts


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Incref(Macro):
    observes_frame = False  # never runs Python: the slow path is an atomic add


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class Decref(Macro):
    observes_frame = True


##
# frame state


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SetStackTop(Macro):
    observes_frame = False


@dc.dataclass(frozen=True, init=False, repr=False, eq=False, match_args=False, slots=True)
@dc.class_struct_options(no_gc=True, arena=True)
class SetInstrPtr(Macro):
    observes_frame = False


# ops whose expansion may run a refcount slow path or touch an object's refcount (for analyses that need it)
REFCOUNTING_OPS: tuple[type[Macro], ...] = (
    SrDup,
    SrNew,
    SrAsObjSteal,
    SrTryNewCompare,
    SrClose,
    SrXClose,
    Incref,
    Decref,
)
