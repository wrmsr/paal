"""Static machine types, CStruct field descriptors, C-API/runtime namespaces, and decorators for `paal/llpy`."""
import typing as ta

from ..mir.nodes import Ty
from ..utils import dataclasses as dc


##
# Machine types


class ScalarInt(int):
    """Integer constant explicitly known to be a process-independent scalar (never a process address)."""


class CStruct:
    """Base for zero-cost CPython struct views; subclasses declare `Field` / `ArrayField` class attributes."""

    def __init__(self, _: ta.Any = None) -> None:  # pragma: no cover - AST cast marker only
        pass

    @classmethod
    def mtype(cls) -> MType:
        return MType(cls.__name__, Ty.L, 64, signed=False, is_ptr=True, struct=cls)

    @classmethod
    def field(cls, name: str) -> Field | ArrayField:
        f = getattr(cls, name, None)
        if not isinstance(f, (Field, ArrayField)):
            raise KeyError(f'{cls.__name__} has no field {name!r}')
        return f


@dc.dataclass(frozen=True, slots=True)
class MType:
    name: str
    ty: Ty | None            # QBE register class (W, L, D, or None for void)
    bits: int                # memory/logical width in bits (0 for void)
    signed: bool = True
    is_float: bool = False
    is_ptr: bool = False
    struct: type[CStruct] | None = None

    @property
    def load_op(self) -> str | None:
        if self.is_float:
            return 'loads' if self.bits == 32 else None
        if self.bits == 64:
            return None
        if self.bits == 32:
            return 'loadsw' if self.signed else 'loaduw'
        if self.bits == 16:
            return 'loadsh' if self.signed else 'loaduh'
        if self.bits == 8 or self.bits == 1:
            return 'loadsb' if self.signed else 'loadub'
        raise ValueError(f'unsupported load width: {self}')

    @property
    def store_op(self) -> str | None:
        if self.is_float:
            return 'stores' if self.bits == 32 else None
        if self.bits in (64, 32):
            return None
        if self.bits == 16:
            return 'storeh'
        if self.bits in (8, 1):
            return 'storeb'
        raise ValueError(f'unsupported store width: {self}')

    def __call__(self, x: ta.Any) -> ta.Any:  # pragma: no cover - static typing cast marker
        return x


if ta.TYPE_CHECKING:
    i64 = int
    u64 = int
    i32 = int
    u32 = int
    i16 = int
    u16 = int
    i8 = int
    u8 = int
    f32 = float
    f64 = float
    ptr = int
    sr = int
    bool_ = bool
    void = None
    MTYPES: ta.Mapping[str, MType]
else:
    i64 = MType('i64', Ty.L, 64, signed=True)
    u64 = MType('u64', Ty.L, 64, signed=False)
    i32 = MType('i32', Ty.W, 32, signed=True)
    u32 = MType('u32', Ty.W, 32, signed=False)
    i16 = MType('i16', Ty.W, 16, signed=True)
    u16 = MType('u16', Ty.W, 16, signed=False)
    i8 = MType('i8', Ty.W, 8, signed=True)
    u8 = MType('u8', Ty.W, 8, signed=False)
    f32 = MType('f32', Ty.S, 32, signed=True, is_float=True)
    f64 = MType('f64', Ty.D, 64, signed=True, is_float=True)
    ptr = MType('ptr', Ty.L, 64, signed=False, is_ptr=True)
    sr = MType('sr', Ty.L, 64, signed=False, is_ptr=True)
    bool_ = MType('bool_', Ty.W, 1, signed=False)
    void = MType('void', None, 0, signed=False)

    MTYPES = frozendict({
        'i64': i64,
        'u64': u64,
        'i32': i32,
        'u32': u32,
        'i16': i16,
        'u16': u16,
        'i8': i8,
        'u8': u8,
        'f32': f32,
        'f64': f64,
        'ptr': ptr,
        'sr': sr,
        'bool_': bool_,
        'bool': bool_,
        'void': void,
        'None': void,
    })


class Ptr:
    """Marker for typed pointer annotations (lowers to `ptr`)."""

    def __class_getitem__(cls, item: ta.Any) -> MType:
        return MTYPES['ptr']


##
# Struct descriptors (bound to real offsetof values from `_rt`)


@dc.dataclass(frozen=True, slots=True)
class Field:
    offset: int
    mtype: ta.Any
    atomic: ta.Literal['relaxed', 'acquire', 'release'] | None = None

    if ta.TYPE_CHECKING:
        def __get__(self, inst: object, owner: type | None = None) -> ta.Any: ...
        def __set__(self, inst: object, value: ta.Any) -> None: ...


@dc.dataclass(frozen=True, slots=True)
class ArrayField:
    offset: int
    elem_type: ta.Any
    elem_size: int

    if ta.TYPE_CHECKING:
        def __getitem__(self, idx: int) -> ta.Any: ...
        def __setitem__(self, idx: int, value: ta.Any) -> None: ...


##
# CPython C-API / libc and _rt symbol signature registries


C_SIGS: ta.Mapping[str, tuple[ta.Any, tuple[ta.Any, ...]]] = frozendict({
    # Refcounting & GC
    'Py_IncRef': (void, (ptr,)),
    'Py_DecRef': (void, (ptr,)),
    '_Py_Dealloc': (void, (ptr,)),
    '_Py_MergeZeroLocalRefcount': (void, (ptr,)),
    'PyObject_GC_Track': (void, (ptr,)),
    'PyObject_GC_UnTrack': (void, (ptr,)),
    'PyObject_GC_IsTracked': (i32, (ptr,)),
    # Critical sections & mutexes
    'PyCriticalSection_Begin': (void, (ptr, ptr)),
    'PyCriticalSection_End': (void, (ptr,)),
    'PyCriticalSection2_Begin': (void, (ptr, ptr, ptr)),
    'PyCriticalSection2_End': (void, (ptr,)),
    'PyMutex_Lock': (void, (ptr,)),
    'PyMutex_Unlock': (void, (ptr,)),
    # Numbers
    'PyLong_FromLongLong': (ptr, (i64,)),
    'PyLong_FromUnsignedLongLong': (ptr, (u64,)),
    'PyLong_FromSsize_t': (ptr, (i64,)),
    'PyLong_FromLong': (ptr, (i64,)),
    'PyLong_AsDouble': (f64, (ptr,)),
    'PyFloat_FromDouble': (ptr, (f64,)),
    # Bytes & Unicode
    'PyBytes_FromStringAndSize': (ptr, (ptr, i64)),
    '_PyUnicode_Equal': (i32, (ptr, ptr)),
    'PyUnicode_Equal': (i32, (ptr, ptr)),
    'PyUnicode_New': (ptr, (i64, i32)),
    'PyUnicode_Substring': (ptr, (ptr, i64, i64)),
    'PyUnicode_Contains': (i32, (ptr, ptr)),
    'PyUnicode_FromOrdinal': (ptr, (i32,)),
    'PyUnicode_FromString': (ptr, (ptr,)),
    'PyUnicode_FromStringAndSize': (ptr, (ptr, i64)),
    'PyUnicode_Concat': (ptr, (ptr, ptr)),
    'PyUnicode_Join': (ptr, (ptr, ptr)),
    '_PyUnicode_JoinArray': (ptr, (ptr, ptr, i64)),
    'PyUnicode_JoinArray': (ptr, (ptr, ptr, i64)),
    'PyByteArray_FromStringAndSize': (ptr, (ptr, i64)),
    'PyByteArray_Resize': (i32, (ptr, i64)),
    'PySequence_Repeat': (ptr, (ptr, i64)),
    # Tuples, Lists, Dicts, Sets, Slices
    'PyTuple_New': (ptr, (i64,)),
    'PyTuple_GetSlice': (ptr, (ptr, i64, i64)),
    'PyList_New': (ptr, (i64,)),
    'PyList_GetSlice': (ptr, (ptr, i64, i64)),
    'PyList_GetItemRef': (ptr, (ptr, i64)),
    'PyList_AsTuple': (ptr, (ptr,)),
    'PyList_Extend': (i32, (ptr, ptr)),
    'PyList_ExtendInternal': (ptr, (ptr, ptr)),
    'PyList_Append': (i32, (ptr, ptr)),
    'PyList_AppendTakeRefListResize': (i32, (ptr, ptr)),
    'PyList_Clear': (i32, (ptr,)),
    'PyDict_New': (ptr, ()),
    '_PyDict_NewPresized': (ptr, (i64,)),
    'PyDict_Copy': (ptr, (ptr,)),
    'PyDict_Merge': (i32, (ptr, ptr, i32)),
    'PyDict_SetItem': (i32, (ptr, ptr, ptr)),
    'PyDict_GetItemRef': (i32, (ptr, ptr, ptr)),
    'PyDict_Update': (i32, (ptr, ptr)),
    'PyDict_MergeUniq': (i32, (ptr, ptr, ptr)),
    '_PyDict_SetItem_KnownHash': (i32, (ptr, ptr, ptr, i64)),
    'PyDict_SetItem_KnownHash': (i32, (ptr, ptr, ptr, i64)),
    'PyDict_SetItem_KnownHash_LockHeld': (i32, (ptr, ptr, ptr, i64)),
    'PyDict_GetItemRef_KnownHash_LockHeld': (i32, (ptr, ptr, i64, ptr)),
    'PySet_New': (ptr, (ptr,)),
    'PyFrozenSet_New': (ptr, (ptr,)),
    'PySet_Add': (i32, (ptr, ptr)),
    'PySet_Clear': (i32, (ptr,)),
    'PySet_Contains': (i32, (ptr, ptr)),
    'PySlice_New': (ptr, (ptr, ptr, ptr)),
    'PyIter_Next': (ptr, (ptr,)),
    # Closures, Functions, Frames, Imports, Eval, Exceptions
    'PyCell_New': (ptr, (ptr,)),
    'PyCell_Get': (ptr, (ptr,)),
    'PyCell_Set': (i32, (ptr, ptr)),
    'PyFunction_New': (ptr, (ptr, ptr)),
    'PyFunction_SetVersion': (void, (ptr, u32)),
    'PySuper_Lookup': (ptr, (ptr, ptr, ptr, ptr)),
    'PyEval_LoadGlobalStackRef': (void, (ptr, ptr, ptr, ptr)),
    'PyEval_LoadName': (ptr, (ptr, ptr, ptr)),
    'PyEval_ImportName': (ptr, (ptr, ptr, ptr, ptr, ptr, ptr, ptr)),
    'PyEval_LazyImportName': (ptr, (ptr, ptr, ptr, ptr, ptr, ptr, ptr, i32)),
    'PyEval_ImportFrom': (ptr, (ptr, ptr, ptr)),
    'PyEval_LazyImportFrom': (ptr, (ptr, ptr, ptr, ptr)),
    'PyLazyImport_Reify': (ptr, (ptr, ptr, ptr, ptr)),
    'PyEval_GetIter': (sr, (sr, ptr, i32)),
    'PyForIter_VirtualIteratorNext': (sr, (ptr, ptr, sr, ptr)),
    'PyEval_GetAwaitable': (ptr, (ptr, i32)),
    'PyEval_GetANext': (ptr, (ptr,)),
    'PyEval_UnpackIterableStackRef': (i32, (ptr, ptr, i32, i32, ptr)),
    'PyEval_FormatExcCheckArg': (void, (ptr, ptr, ptr, ptr)),
    'PyEval_FormatExcUnbound': (void, (ptr, ptr, i32)),
    'PyEval_FormatKwargsError': (void, (ptr, ptr, ptr, ptr)),
    'PyEval_CheckExceptTypeValid': (i32, (ptr, ptr)),
    'PyEval_EvalFrameDefault': (ptr, (ptr, ptr, i32)),
    'Py_Instrument': (i32, (ptr, ptr)),
    'PyThreadState_GetFrame': (ptr, (ptr,)),
    'PyTraceBack_Here': (i32, (ptr,)),
    'PyException_GetTraceback': (ptr, (ptr,)),
    'PyException_SetCause': (void, (ptr, ptr)),
    # Generic Object / Buffer / Error / Alloc
    'PyObject_Hash': (i64, (ptr,)),
    'PyObject_Repr': (ptr, (ptr,)),
    'PyObject_Str': (ptr, (ptr,)),
    'PyObject_IsTrue': (i32, (ptr,)),
    'PyObject_IsInstance': (i32, (ptr, ptr)),
    'PyObject_IsSubclass': (i32, (ptr, ptr)),
    'PyObject_GetAttr': (ptr, (ptr, ptr)),
    'PyObject_GenericGetAttr': (ptr, (ptr, ptr)),
    'PyObject_GetOptionalAttr': (i32, (ptr, ptr, ptr)),
    '_Py_LoadAttr_StackRefSteal': (sr, (ptr, sr, ptr, ptr)),
    'PyObject_HasAttrWithError': (i32, (ptr, ptr)),
    'PyObject_GetItem': (ptr, (ptr, ptr)),
    'PyObject_SetItem': (i32, (ptr, ptr, ptr)),
    'PyObject_DelItem': (i32, (ptr, ptr)),
    'PyObject_GetIter': (ptr, (ptr,)),
    'PyIter_Check': (i32, (ptr,)),
    'PyGen_FetchStopIterationValue': (i32, (ptr,)),
    'PyGen_SetStopIterationValue': (i32, (ptr,)),
    'PyObject_LookupSpecialMethod': (i32, (ptr, ptr)),
    'PyEval_SpecialMethodCanSuggest': (i32, (ptr, i32)),
    'Py_HandlePending': (i32, (ptr,)),
    'PyUnstable_Type_AssignVersionTag': (i32, (ptr,)),
    'PyObject_Format': (ptr, (ptr, ptr)),
    'PyObject_CallNoArgs': (ptr, (ptr,)),
    'PyObject_CallOneArg': (ptr, (ptr, ptr)),
    'PyObject_Vectorcall': (ptr, (ptr, ptr, u64, ptr)),
    'PyObject_VectorcallMethod': (ptr, (ptr, ptr, u64, ptr)),
    'PySequence_Check': (i32, (ptr,)),
    'PySequence_List': (ptr, (ptr,)),
    'PySequence_Tuple': (ptr, (ptr,)),
    'PyNumber_Add': (ptr, (ptr, ptr)),
    'PyNumber_AsSsize_t': (i64, (ptr, ptr)),
    'PyNumber_Index': (ptr, (ptr,)),
    'PyNumber_InPlaceAdd': (ptr, (ptr, ptr)),
    'PyNumber_InPlaceOr': (ptr, (ptr, ptr)),
    'PyNumber_Subtract': (ptr, (ptr, ptr)),
    'PyObject_RichCompareBool': (i32, (ptr, ptr, i32)),
    'PyMapping_GetOptionalItem': (i32, (ptr, ptr, ptr)),
    'PyObject_GetBuffer': (i32, (ptr, ptr, i32)),
    'PyBuffer_Release': (void, (ptr,)),
    'PyWeakref_NewRef': (ptr, (ptr, ptr)),
    'PyWeakref_GetRef': (i32, (ptr, ptr)),
    'PyType_IsSubtype': (i32, (ptr, ptr)),
    'PyType_LookupRef': (ptr, (ptr, ptr)),
    'PyType_GetName': (ptr, (ptr,)),
    'PyType_GetQualName': (ptr, (ptr,)),
    'PyType_GetFullyQualifiedName': (ptr, (ptr,)),
    '_PyObject_ThreadIncrefSlow': (void, (ptr, u64)),
    'PyUnicode_Compare': (i32, (ptr, ptr)),
    'PyObjectArray_FromStackRefArray': (ptr, (ptr, i64, ptr)),
    'PyObjectArray_Free': (void, (ptr, ptr)),
    'Py_CheckFunctionResult': (ptr, (ptr, ptr, ptr, ptr)),
    'PyMem_Malloc': (ptr, (u64,)),
    'PyMem_Free': (void, (ptr,)),
    'PyErr_Clear': (void, ()),
    'PyErr_NoMemory': (ptr, ()),
    'PyErr_Occurred': (ptr, ()),
    'PyErr_ExceptionMatches': (i32, (ptr,)),
    'PyErr_GivenExceptionMatches': (i32, (ptr, ptr)),
    'PyErr_SetString': (void, (ptr, ptr)),
    'PyErr_SetNone': (void, (ptr,)),
    'PyErr_SetObject': (void, (ptr, ptr)),
    'PyErr_SetRaisedException': (void, (ptr,)),
    'PyErr_SetRaisedExceptionInternal': (void, (ptr, ptr)),
    'PyErr_GetRaisedException': (ptr, ()),
    '_PyErr_ChainExceptions1': (void, (ptr,)),
    'PyErr_Format': (ptr, (ptr, ptr, ptr)),
    'Py_FatalError': (void, (ptr,)),
    # libc / libm
    'memcmp': (i32, (ptr, ptr, u64)),
    'memcpy': (ptr, (ptr, ptr, u64)),
    'memset': (ptr, (ptr, i32, u64)),
    'memchr': (ptr, (ptr, i32, u64)),
    'pow': (f64, (f64, f64)),
})

RT_SIGS: ta.Mapping[str, tuple[ta.Any, tuple[ta.Any, ...]]] = frozendict({
    'rt_close_shared_quiet': (i64, (ptr,)),
    'rt_try_incref_compare': (sr, (ptr, ptr)),
    'rt_try_incref_compare_strong': (ptr, (ptr, ptr, ptr)),
    'rt_feedback_note_type': (void, (ptr,)),
    'rt_call_py': (ptr, (ptr, ptr, ptr, i32)),
    'hir_frameless_finish': (ptr, (ptr, ptr)),
    'hir_gen_ended': (ptr, (ptr, ptr, ptr, ptr)),
    'hir_send_ended': (i32, (ptr, ptr, ptr, ptr, ptr)),
    'll_gen_next_fast': (ptr, (ptr, ptr, u64)),
    'll_gen_send': (ptr, (ptr, ptr, ptr)),
    'll_gen_send_val': (i32, (ptr, ptr, ptr, ptr)),
    'll_set_stop_iteration': (void, (ptr, ptr)),
    'll_gen_drain_buf': (i64, (ptr, ptr, ptr, i64, u64, ptr)),
    'll_gen_drain_list': (i32, (ptr, ptr, ptr, u64)),
    'll_gen_sum_int': (ptr, (ptr, ptr, i64, u64, ptr, ptr)),
})


class _Namespace:
    def __init__(self, kind: str) -> None:
        self.kind = kind

    def __getattr__(self, name: str) -> ta.Any:  # pragma: no cover - AST marker only
        raise RuntimeError(f'{self.kind}.{name} is a paal.llpy intrinsic and cannot be executed in Python')


cpy = _Namespace('cpy')
rt = _Namespace('rt')


##
# Function decorators (tag Python functions for AST compilation, never executed as Python)


F = ta.TypeVar('F', bound=ta.Callable[..., ta.Any])


def mir_fn(fn: F) -> F:
    setattr(fn, '_ll_kind', 'fn')
    return fn


def mir_inline(fn: F) -> F:
    setattr(fn, '_ll_kind', 'inline')
    return fn


# Static-typing stubs for built-in paal.llpy intrinsics (so mypy checks intrinsic modules cleanly!)


NULL: ta.Any = 0


def unlikely(cond: ta.Any) -> bool:  # pragma: no cover
    return bool(cond)


def likely(cond: ta.Any) -> bool:  # pragma: no cover
    return bool(cond)


def stack_alloc(size: int) -> ta.Any:  # pragma: no cover
    return size


def cstr(text: str) -> ta.Any:  # pragma: no cover
    return text


def f64_bits(v: ta.Any) -> ta.Any:  # pragma: no cover
    return v


def f64_from_bits(v: ta.Any) -> ta.Any:  # pragma: no cover
    return v


def call_ptr(fn_addr: ta.Any, ret_ty: ta.Any, *args: tuple[ta.Any, ta.Any]) -> ta.Any:  # pragma: no cover
    return fn_addr


def stub_call(fn: ta.Any, *args: ta.Any) -> ta.Any:  # pragma: no cover
    return fn


def load_i64(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def load_u64(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def load_i32(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def load_u32(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def load_i16(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def load_u16(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def load_i8(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def load_u8(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def load_f32(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0.0


def load_f64(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0.0


def load_ptr(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def load_sr(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def store_i64(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def store_u64(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def store_i32(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def store_u32(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def store_i16(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def store_u16(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def store_i8(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def store_u8(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def store_f32(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def store_f64(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def store_ptr(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def store_sr(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def incref(obj: ta.Any, tid: ta.Any) -> None:  # pragma: no cover
    pass


def decref(obj: ta.Any, tid: ta.Any) -> None:  # pragma: no cover
    pass


def sr_new(obj: ta.Any, tid: ta.Any) -> ta.Any:  # pragma: no cover
    return 0


def sr_dup(ref: ta.Any, tid: ta.Any) -> ta.Any:  # pragma: no cover
    return 0


def sr_steal(obj: ta.Any) -> ta.Any:  # pragma: no cover
    return 0


def sr_borrow(ref: ta.Any) -> ta.Any:  # pragma: no cover
    return 0


def sr_as_obj_borrow(ref: ta.Any) -> ta.Any:  # pragma: no cover
    return 0


def sr_as_obj_steal(ref: ta.Any, tid: ta.Any) -> ta.Any:  # pragma: no cover
    return 0


def sr_close(ref: ta.Any, tid: ta.Any) -> None:  # pragma: no cover
    pass


def sr_xclose(ref: ta.Any, tid: ta.Any) -> None:  # pragma: no cover
    pass


def sr_try_new_compare(src: ta.Any, obj: ta.Any, tid: ta.Any) -> ta.Any:  # pragma: no cover
    return 0


def sr_try_new_compare_strong(src: ta.Any, obj: ta.Any, tid: ta.Any) -> ta.Any:  # pragma: no cover
    return 0


def atomic_load_i8_relaxed(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def atomic_load_u8_relaxed(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def atomic_load_i16_relaxed(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def atomic_load_i32_relaxed(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def atomic_load_u32_relaxed(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def atomic_load_u64_relaxed(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def atomic_load_i64_relaxed(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def atomic_load_ptr_relaxed(addr: ta.Any, off: ta.Any = 0) -> ta.Any:  # pragma: no cover
    return 0


def atomic_store_i8_relaxed(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def atomic_store_u8_relaxed(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def atomic_store_i16_relaxed(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def atomic_store_i32_relaxed(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def atomic_store_u32_relaxed(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def atomic_store_u64_relaxed(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def atomic_store_i64_relaxed(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def atomic_store_ptr_relaxed(addr: ta.Any, off_or_val: ta.Any, val: ta.Any = None) -> None:  # pragma: no cover
    pass


def atomic_load_ptr_acquire(addr: ta.Any) -> ta.Any:  # pragma: no cover
    return 0


def atomic_store_ptr_release(addr: ta.Any, val: ta.Any) -> None:  # pragma: no cover
    pass


def atomic_load_u64_acquire(addr: ta.Any) -> ta.Any:  # pragma: no cover
    return 0


def atomic_store_u64_release(addr: ta.Any, val: ta.Any) -> None:  # pragma: no cover
    pass


def atomic_store_u8_release(addr: ta.Any, val: ta.Any) -> None:  # pragma: no cover
    pass


def casb(addr: ta.Any, expected: int, desired: int) -> bool:  # pragma: no cover
    return False


def mutex_trylock(obj: ta.Any) -> bool:  # pragma: no cover
    return False


def mutex_unlock(obj: ta.Any) -> None:  # pragma: no cover
    pass
