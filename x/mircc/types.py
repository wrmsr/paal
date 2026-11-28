"""
Static machine types, struct field descriptors, C-API/runtime namespaces, and decorators for `x/mircc`.
"""
import dataclasses as dc
import typing as ta

from paal.mir.nodes import Ty


##
# Machine types


@dc.dataclass(frozen=True)
class MType:
    name: str
    ty: Ty | None            # QBE register class (W, L, D, or None for void)
    bits: int                # memory/logical width in bits (0 for void)
    signed: bool = True
    is_float: bool = False
    is_ptr: bool = False
    struct: type['CStruct'] | None = None

    @property
    def load_op(self) -> str | None:
        if self.is_float or self.bits == 64:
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
        if self.is_float or self.bits in (64, 32):
            return None
        if self.bits == 16:
            return 'storeh'
        if self.bits in (8, 1):
            return 'storeb'
        raise ValueError(f'unsupported store width: {self}')

    def __call__(self, x: ta.Any) -> ta.Any:  # pragma: no cover - static typing cast marker
        return x


i64 = MType('i64', Ty.L, 64, signed=True)
u64 = MType('u64', Ty.L, 64, signed=False)
i32 = MType('i32', Ty.W, 32, signed=True)
u32 = MType('u32', Ty.W, 32, signed=False)
i16 = MType('i16', Ty.W, 16, signed=True)
u16 = MType('u16', Ty.W, 16, signed=False)
i8 = MType('i8', Ty.W, 8, signed=True)
u8 = MType('u8', Ty.W, 8, signed=False)
f64 = MType('f64', Ty.D, 64, signed=True, is_float=True)
ptr = MType('ptr', Ty.L, 64, signed=False, is_ptr=True)
sr = MType('sr', Ty.L, 64, signed=False, is_ptr=True)
bool_ = MType('bool_', Ty.W, 1, signed=False)
void = MType('void', None, 0, signed=False)

MTYPES: dict[str, MType] = {
    'i64': i64,
    'u64': u64,
    'i32': i32,
    'u32': u32,
    'i16': i16,
    'u16': u16,
    'i8': i8,
    'u8': u8,
    'f64': f64,
    'ptr': ptr,
    'sr': sr,
    'bool_': bool_,
    'bool': bool_,
    'void': void,
    'None': void,
}


class Ptr:
    """Marker for typed pointer annotations (lowers to `ptr`)."""

    def __class_getitem__(cls, item: ta.Any) -> MType:
        return ptr


##
# Struct descriptors (bound to real offsetof values from `_rt`)


@dc.dataclass(frozen=True)
class Field:
    offset: int
    mtype: MType


@dc.dataclass(frozen=True)
class ArrayField:
    offset: int
    elem_type: MType
    elem_size: int


class CStruct:
    """Base for zero-cost CPython struct views; subclasses declare `Field` / `ArrayField` class attributes."""

    @classmethod
    def mtype(cls) -> MType:
        return MType(cls.__name__, Ty.L, 64, signed=False, is_ptr=True, struct=cls)

    @classmethod
    def field(cls, name: str) -> Field | ArrayField:
        f = getattr(cls, name, None)
        if not isinstance(f, (Field, ArrayField)):
            raise KeyError(f'{cls.__name__} has no field {name!r}')
        return f


##
# CPython C-API / libc and _rt symbol signature registries


C_SIGS: dict[str, tuple[MType, tuple[MType, ...]]] = {
    # Refcounting & GC
    'Py_IncRef': (void, (ptr,)),
    'Py_DecRef': (void, (ptr,)),
    'PyObject_GC_UnTrack': (void, (ptr,)),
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
    'PyFloat_FromDouble': (ptr, (f64,)),
    # Bytes & Unicode
    'PyBytes_FromStringAndSize': (ptr, (ptr, i64)),
    '_PyUnicode_Equal': (i32, (ptr, ptr)),
    'PyUnicode_New': (ptr, (i64, i32)),
    'PyUnicode_Substring': (ptr, (ptr, i64, i64)),
    'PyUnicode_Contains': (i32, (ptr, ptr)),
    'PyUnicode_FromOrdinal': (ptr, (i32,)),
    '_PyUnicode_JoinArray': (ptr, (ptr, ptr, i64)),
    # Tuples, Lists, Dicts, Sets, Slices
    'PyTuple_New': (ptr, (i64,)),
    'PyList_New': (ptr, (i64,)),
    'PyList_Extend': (i32, (ptr, ptr)),
    'PyList_Append': (i32, (ptr, ptr)),
    'PyDict_New': (ptr, ()),
    'PyDict_SetItem': (i32, (ptr, ptr, ptr)),
    '_PyDict_SetItem_KnownHash': (i32, (ptr, ptr, ptr, i64)),
    'PySet_New': (ptr, (ptr,)),
    'PySet_Add': (i32, (ptr, ptr)),
    'PySet_Clear': (i32, (ptr,)),
    'PySet_Contains': (i32, (ptr, ptr)),
    'PySlice_New': (ptr, (ptr, ptr, ptr)),
    # Generic Object / Buffer / Error / Alloc
    'PyObject_Hash': (i64, (ptr,)),
    'PyObject_GetItem': (ptr, (ptr, ptr)),
    'PyObject_SetItem': (i32, (ptr, ptr, ptr)),
    'PyObject_GetIter': (ptr, (ptr,)),
    'PyObject_Format': (ptr, (ptr, ptr)),
    'PyObject_CallOneArg': (ptr, (ptr, ptr)),
    'PyObject_GetBuffer': (i32, (ptr, ptr, i32)),
    'PyBuffer_Release': (void, (ptr,)),
    'PyWeakref_NewRef': (ptr, (ptr, ptr)),
    'PyWeakref_GetRef': (i32, (ptr, ptr)),
    'PyType_IsSubtype': (i32, (ptr, ptr)),
    'PyMem_Malloc': (ptr, (u64,)),
    'PyMem_Free': (void, (ptr,)),
    'PyErr_Clear': (void, ()),
    'PyErr_NoMemory': (ptr, ()),
    'PyErr_Occurred': (ptr, ()),
    'Py_FatalError': (void, (ptr,)),
    # libc / libm
    'memcmp': (i32, (ptr, ptr, u64)),
    'memcpy': (ptr, (ptr, ptr, u64)),
    'memset': (ptr, (ptr, i32, u64)),
    'memchr': (ptr, (ptr, i32, u64)),
    'pow': (f64, (f64, f64)),
}

RT_SIGS: dict[str, tuple[MType, tuple[MType, ...]]] = {
    'paal_try_incref_compare': (sr, (ptr, ptr)),
    'paal_try_incref_compare_strong': (ptr, (ptr, ptr)),
    'paal_sr_close': (void, (sr,)),
    'paal_sr_as_object_steal': (ptr, (sr,)),
}


class _Namespace:
    def __init__(self, kind: str) -> None:
        self.kind = kind

    def __getattr__(self, name: str) -> ta.Any:  # pragma: no cover - AST marker only
        raise RuntimeError(f'{self.kind}.{name} is a mircc intrinsic and cannot be executed directly in Python')


cpy = _Namespace('cpy')
rt = _Namespace('rt')


##
# Function decorators (tag Python functions for AST compilation, never executed as Python)


F = ta.TypeVar('F', bound=ta.Callable[..., ta.Any])


def mir_fn(fn: F) -> F:
    setattr(fn, '_mircc_kind', 'fn')
    return fn


def mir_inline(fn: F) -> F:
    setattr(fn, '_mircc_kind', 'inline')
    return fn
