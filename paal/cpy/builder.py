"""
A FunctionBuilder for generated code that runs as a CPython frame: the standard entry signature, plus emitters for the
runtime ops in `ops`. Lowering code calls `b.sr_close(ref)` where it used to emit a call to the ll_sr_close shim; the
op stays visible to the passes and is expanded inline at the end (see `pipeline`).
"""
from ..mir import FunctionBuilder
from ..mir import Ty
from ..mir.nodes import Const
from ..mir.nodes import Temp
from ..mir.nodes import Value
from .layout import object_layout
from .ops import Decref
from .ops import Incref
from .ops import SetInstrPtr
from .ops import SetStackTop
from .ops import SrAsObjBorrow
from .ops import SrAsObjSteal
from .ops import SrBorrow
from .ops import SrClose
from .ops import SrCloseFast
from .ops import SrDup
from .ops import SrIsFalse
from .ops import SrIsNone
from .ops import SrIsNotNone
from .ops import SrIsNull
from .ops import SrIsTrue
from .ops import SrNew
from .ops import SrPredicate
from .ops import SrSteal
from .ops import SrTryNewCompare
from .ops import SrTryNewCompareStrong
from .ops import SrXClose


##


# The generated code's entry signature - mirrored by PaalJitEntry in _rt/rt.cc. tid (_Py_ThreadId()) and bytecode
# (_PyFrame_GetBytecode(frame)) are computed once per call by the eval-frame hook: the code needs both and cannot
# compute either without the thread pointer / an acquire load.
ENTRY_PARAMS: tuple[tuple[Ty, str], ...] = (
    (Ty.L, 'tstate'),
    (Ty.L, 'frame'),
    (Ty.L, 'cs'),
    (Ty.L, 'tid'),
    (Ty.L, 'bytecode'),
)


class FrameFunctionBuilder(FunctionBuilder):
    def __init__(self, name: str, *, params: list[tuple[Ty, str]] | None = None) -> None:
        super().__init__(name, ret=Ty.L, params=list(ENTRY_PARAMS) if params is None else params)

        self.tstate = self.param('tstate')
        self.tid = self.param('tid')
        if params is None:
            self.frame = self.param('frame')
            self.bytecode = self.param('bytecode')
        else:
            self.frame = Temp('__no_frame__')
            self.bytecode = Temp('__no_bytecode__')

        self._lay = object_layout()

    # frame

    def localsplus(self) -> Temp:
        """The frame's localsplus base (_PyFrame_GetLocalsArray): a fixed offset off the frame."""

        return self.add(self.frame, self._lay.frame_localsplus_offset)

    def set_stacktop(self, depth: int) -> None:
        self.emit(SetStackTop(None, (self.frame, Const(depth))))

    def set_instr_ptr(self, offset: int) -> None:
        self.emit(SetInstrPtr(None, (self.frame, self.bytecode, Const(offset))))

    # stackrefs

    def sr_null(self) -> Const:
        return Const(self._lay.stackref_null)

    def sr_immortal(self, addr: int) -> Const:
        """PyStackRef_FromPyObjectImmortal of a compile-time-known immortal object: a constant."""

        self.note_immortal(addr)
        return Const(addr | self._lay.stackref_tag_refcnt)

    def sr_pinned(self, addr: int, *, immortal: bool = False) -> Const:
        """
        A borrowed (tagged) stackref to an object the compiled code itself keeps alive - a code constant (pinned by the
        code object every running frame holds) or a cached method (pinned by the compiled metadata): a constant, with
        no refcount traffic, and closing it is a known no-op the passes delete. Sound for the same reason CPython pushes
        immortal constants tagged: every consumer that keeps a stack value (a store into the heap, a return) takes its
        own reference from a tagged ref (PyStackRef_AsPyObjectSteal / MakeHeapSafe), and the object outlives the frame.

        `immortal`: the object is immortal now, at compile time (see note_immortal).
        """

        if immortal:
            self.note_immortal(addr)
        return Const(addr | self._lay.stackref_tag_refcnt)

    def note_immortal(self, addr: int) -> None:
        """
        Declare the object at `addr` immortal (docs/56): None, a small int, a code constant - nearly every one of
        which this build interns and immortalizes. Immortality is for good, so where such an object reaches a
        refcount op as a constant, the op is nothing: `return None` took a reference to None by loading its count and
        owner and testing them, twenty instructions, to find out what the compiler knew. Recorded in
        fn.meta['immortal'] for the expansion; only ever objects named here, never an address taken on faith.
        """

        self.fn.meta.setdefault('immortal', set()).add(addr)

    def _def(self, cls: type, *args: Value | int) -> Temp:
        d = self.tmp()
        self.emit(cls(d, tuple(self._as_value(a) for a in args)))
        return d

    def sr_borrow(self, ref: Value) -> Temp:
        return self._def(SrBorrow, ref)

    def sr_dup(self, ref: Value) -> Temp:
        return self._def(SrDup, ref, self.tid)

    def sr_new(self, obj: Value | int) -> Temp:
        return self._def(SrNew, obj, self.tid)

    def sr_steal(self, obj: Value) -> Temp:
        return self._def(SrSteal, obj)

    def sr_try_new_compare(
            self,
            src: Value,
            obj: Value,
            *,
            strong: bool = False,
            owner: Value | None = None,
            lock_buf: Value | None = None,
            lock_count: int = 0,
    ) -> Temp:
        """
        A new stackref to `obj` (just loaded from slot `src`), or 0 if another thread replaced it meanwhile. `strong`:
        always an owned reference (never tagged) - required wherever the value is held outside the frame's visible stack
        across a point a GC can run (docs/40). `owner`: optional owning PyObject* whose critical section protects `src`
        so a cold cross-thread miss can upgrade `obj` via `_Py_NewRefWithLock` without deopting. When `lock_buf` and
        `lock_count > 0` are given (the function has active `ObjectLock`/`ArrayBuf` lock slots), the cold slow path
        checks whether `owner` is already held in `lock_buf` (`owner | 1`, avoiding non-reentrant self-deadlock) or
        must use a non-blocking trylock (`owner | 2`, preventing AB-BA deadlock).
        """

        if strong:
            if owner is not None and lock_buf is not None and lock_count > 0:
                return self._def(SrTryNewCompareStrong, src, obj, self.tid, owner, lock_buf, lock_count)
            return self._def(SrTryNewCompareStrong, src, obj, self.tid, owner if owner is not None else 0)
        return self._def(SrTryNewCompare, src, obj, self.tid)

    def sr_as_obj_borrow(self, ref: Value) -> Temp:
        return self._def(SrAsObjBorrow, ref)

    def sr_as_obj_steal(self, ref: Value) -> Temp:
        return self._def(SrAsObjSteal, ref, self.tid)

    def sr_close(self, ref: Value) -> None:
        self.emit(SrClose(None, (ref, self.tid)))

    def sr_xclose(self, ref: Value) -> None:
        self.emit(SrXClose(None, (ref, self.tid)))

    def sr_close_fast(self, ref: Value) -> Temp:
        return self._def(SrCloseFast, ref, self.tid)

    def sr_test(self, cls: type[SrPredicate], ref: Value) -> Temp:
        return self._def(cls, ref)

    def sr_is_null(self, ref: Value) -> Temp:
        return self.sr_test(SrIsNull, ref)

    def sr_is_none(self, ref: Value) -> Temp:
        return self.sr_test(SrIsNone, ref)

    def sr_is_not_none(self, ref: Value) -> Temp:
        return self.sr_test(SrIsNotNone, ref)

    def sr_is_true(self, ref: Value) -> Temp:
        return self.sr_test(SrIsTrue, ref)

    def sr_is_false(self, ref: Value) -> Temp:
        return self.sr_test(SrIsFalse, ref)

    # refcounts

    def incref(self, obj: Value) -> None:
        self.emit(Incref(None, (obj, self.tid)))

    def decref(self, obj: Value) -> None:
        self.emit(Decref(None, (obj, self.tid)))
