"""
Mypy/PyCharm-friendly low-level type system for `x.llpy2`.

Design highlights:
- Scalar types (`i8`..`i64`, `u8`..`u64`, `f32`, `f64`, `bool_`, `void`, `usize`, `isize`, `c_char`) alias Python
  built-in types under `TYPE_CHECKING` so mypy/PyCharm typecheck arithmetic naturally.
- `Ptr[T]` / `ConstPtr[T]` are explicit raw C-interop pointers (nullable, indexable `p[i]`, pointer arithmetic).
- `Ref[T]` and `MutRef[T]` are non-null, region-checked safe borrows that alias `T` under `TYPE_CHECKING` so
  `self: Ref[MyStruct]` / `self: MutRef[Vec[T]]` get zero-noise IDE autocomplete and full field checking.
- `Array[T, N]` represents a fixed-size inline array (`T[N]`).
- `Atomic[T]` wraps any 1/2/4/8-byte scalar or pointer with C11 `_Atomic` semantics.
- `@struct(affine=..., borrow=..., region=..., align=..., packed=..., union=...)` defines native C-ABI structs/unions,
  including PEP 695 generic structs (`class Vec[T]:`) and classic `ta.Generic[T]` structs.
"""
import annotationlib
import inspect
import typing as ta

from paal.tools.c.types import C_BOOL
from paal.tools.c.types import C_DOUBLE
from paal.tools.c.types import C_FLOAT
from paal.tools.c.types import C_INT
from paal.tools.c.types import C_LONG
from paal.tools.c.types import C_SCHAR
from paal.tools.c.types import C_SHORT
from paal.tools.c.types import C_UCHAR
from paal.tools.c.types import C_UINT
from paal.tools.c.types import C_ULONG
from paal.tools.c.types import C_USHORT
from paal.tools.c.types import C_VOID
from paal.tools.c.types import ArrayType
from paal.tools.c.types import CType
from paal.tools.c.types import FieldDecl
from paal.tools.c.types import FuncParamType
from paal.tools.c.types import FuncType
from paal.tools.c.types import PtrType
from paal.tools.c.types import RecordRefType
from paal.tools.c.types import RecordRegistry
from paal.tools.c.types import make_atomic
from paal.utils import dataclasses as dc

from .errors import TypeAnnotationError


T = ta.TypeVar('T')
N = ta.TypeVar('N')
P = ta.ParamSpec('P')
R = ta.TypeVar('R')


##
# Runtime type descriptor objects.


@dc.dataclass(frozen=True, slots=True)
class LlScalarType:
    name: str
    ctype: CType

    def __call__(self, value: ta.Any) -> ta.Any:  # pragma: no cover - static cast marker
        return value


@dc.dataclass(frozen=True, slots=True)
class LlPtrType:
    elem: ta.Any
    is_const: bool = False
    is_ref: bool = False
    is_mut: bool = False

    def __call__(self, value: ta.Any) -> ta.Any:  # pragma: no cover - static cast marker
        return value


@dc.dataclass(frozen=True, slots=True)
class LlArrayType:
    elem: ta.Any
    length: int


@dc.dataclass(frozen=True, slots=True)
class LlAtomicType:
    elem: ta.Any


@dc.dataclass(frozen=True, slots=True)
class LlFnPtrType:
    params: tuple[ta.Any, ...]
    ret: ta.Any
    vararg: bool = False


@dc.dataclass(frozen=True, slots=True)
class LlGenericAlias:
    """Runtime generic specialization marker (`Vec[u64]`, `HashMap[u64, i64]`) accepting `LlScalarType` args."""

    origin: type
    args: tuple[ta.Any, ...]

    def __call__(self, *args: ta.Any, **kwargs: ta.Any) -> ta.Any:  # pragma: no cover - AST constructor marker
        raise RuntimeError(f'generic struct {self.origin.__name__} cannot be instantiated from interpreted Python')


@dc.dataclass(frozen=True, slots=True)
class StructFieldSpec:
    name: str
    type_expr: ta.Any


@dc.dataclass(frozen=True, slots=True)
class StructSpec:
    name: str
    cls: type
    fields: tuple[StructFieldSpec, ...]
    prefix_fields: tuple[StructFieldSpec, ...] = ()
    type_params: tuple[str, ...] = ()
    align: int | None = None
    packed: bool = False
    is_union: bool = False
    affine: bool = False
    borrow: bool = False
    region: bool = False
    methods: ta.Mapping[str, ta.Callable[..., ta.Any]] = dc.field(default_factory=dict)
    static_methods: ta.Mapping[str, ta.Callable[..., ta.Any]] = dc.field(default_factory=dict)


##
# User-facing type constructors (mypy/PyCharm-friendly under `TYPE_CHECKING`).


if ta.TYPE_CHECKING:
    i8 = int
    u8 = int
    i16 = int
    u16 = int
    i32 = int
    u32 = int
    i64 = int
    u64 = int
    isize = int
    usize = int
    c_char = int
    f32 = float
    f64 = float
    bool_ = bool
    void: ta.TypeAlias = None  # noqa: PYI042

    class Ptr(ta.Generic[T]):
        """Typed nullable/indexable raw pointer (`T *`)."""

        def __init__(self, value: ta.Any = 0) -> None: ...

        @property
        def deref(self) -> T: ...

        @deref.setter
        def deref(self, value: T) -> None: ...

        def __getitem__(self, idx: int) -> T: ...
        def __setitem__(self, idx: int, value: T) -> None: ...
        def __add__(self, offset: int) -> Ptr[T]: ...
        def __sub__(self, offset: int) -> Ptr[T]: ...

    class ConstPtr(Ptr[T]):
        """Typed pointer to constant data (`const T *`)."""

    type Ref[T] = T
    type MutRef[T] = T

    class Array(ta.Generic[T, N]):
        """Fixed-size inline C array (`T[N]`)."""

        def __getitem__(self, idx: int) -> T: ...
        def __setitem__(self, idx: int, value: T) -> None: ...

    class Atomic(ta.Generic[T]):
        """C11 `_Atomic(T)` storage qualifier."""

        def __init__(self, value: T) -> None: ...

    FnPtr: ta.TypeAlias = ta.Callable[P, R]

    SCALAR_TYPES: ta.Mapping[str, LlScalarType]

else:
    i8 = LlScalarType('i8', C_SCHAR)
    u8 = LlScalarType('u8', C_UCHAR)
    i16 = LlScalarType('i16', C_SHORT)
    u16 = LlScalarType('u16', C_USHORT)
    i32 = LlScalarType('i32', C_INT)
    u32 = LlScalarType('u32', C_UINT)
    i64 = LlScalarType('i64', C_LONG)
    u64 = LlScalarType('u64', C_ULONG)
    isize = LlScalarType('isize', C_LONG)
    usize = LlScalarType('usize', C_ULONG)
    c_char = LlScalarType('c_char', C_SCHAR)
    f32 = LlScalarType('f32', C_FLOAT)
    f64 = LlScalarType('f64', C_DOUBLE)
    bool_ = LlScalarType('bool_', C_BOOL)
    void = LlScalarType('void', C_VOID)

    class _PtrFactory:
        def __init__(
                self,
                *,
                is_const: bool = False,
                is_ref: bool = False,
                is_mut: bool = False,
        ) -> None:
            self._is_const = is_const
            self._is_ref = is_ref
            self._is_mut = is_mut

        def __getitem__(self, elem: ta.Any) -> LlPtrType:
            return LlPtrType(
                elem=elem,
                is_const=self._is_const,
                is_ref=self._is_ref,
                is_mut=self._is_mut,
            )

        def __call__(self, value: ta.Any = 0) -> ta.Any:
            return value

    Ptr = _PtrFactory()
    ConstPtr = _PtrFactory(is_const=True)
    Ref = _PtrFactory(is_ref=True)
    MutRef = _PtrFactory(is_ref=True, is_mut=True)

    class _ArrayFactory:
        def __getitem__(self, params: tuple[ta.Any, ta.Any]) -> LlArrayType:
            if not isinstance(params, tuple) or len(params) != 2:
                raise TypeAnnotationError(f'Array expects Array[T, N], got {params!r}')

            elem, length = params
            if ta.get_origin(length) is ta.Literal:
                largs = ta.get_args(length)
                if len(largs) == 1 and isinstance(largs[0], int):
                    length = largs[0]

            if not isinstance(length, int) or length < 0:
                raise TypeAnnotationError(f'Array length must be a non-negative int, got {length!r}')

            return LlArrayType(elem=elem, length=length)

    Array = _ArrayFactory()

    class _AtomicFactory:
        def __getitem__(self, elem: ta.Any) -> LlAtomicType:
            return LlAtomicType(elem=elem)

    Atomic = _AtomicFactory()

    class _FnPtrFactory:
        def __getitem__(self, spec: tuple[ta.Any, ta.Any]) -> LlFnPtrType:
            if not isinstance(spec, tuple) or len(spec) != 2:
                raise TypeAnnotationError(f'FnPtr expects FnPtr[[P1, ...], Ret], got {spec!r}')

            params, ret = spec
            ptup = tuple(params) if isinstance(params, (list, tuple)) else (params,)
            return LlFnPtrType(params=ptup, ret=ret)

    FnPtr = _FnPtrFactory()

    SCALAR_TYPES = frozendict({
        'i8': i8,
        'u8': u8,
        'i16': i16,
        'u16': u16,
        'i32': i32,
        'u32': u32,
        'i64': i64,
        'u64': u64,
        'isize': isize,
        'usize': usize,
        'c_char': c_char,
        'f32': f32,
        'f64': f64,
        'bool_': bool_,
        'bool': bool_,
        'void': void,
        'None': void,
    })


NULL: ta.Final[int] = 0


class Error(Exception):
    """Base class for zero-cost value-based `@struct` error types used with `raise` / `try` / `except`."""


##
# `@struct` class decorator (zero-cost C-ABI aggregate definition, with optional generics & ownership markers).


_STRUCT_ATTR = '__llpy2_struct__'


def _extract_type_param_names(target_cls: type) -> tuple[str, ...]:
    tparams = getattr(target_cls, '__type_params__', ())
    if not tparams:
        tparams = getattr(target_cls, '__parameters__', ())
    out: list[str] = []
    for tp in tparams:
        name = getattr(tp, '__name__', None)
        if isinstance(name, str) and name not in out:
            out.append(name)
    return tuple(out)


def _extract_class_annotations(target_cls: type) -> dict[str, ta.Any]:
    # Prefer evaluated VALUE annotations so locally-defined structs inside test functions resolve cleanly;
    # fall back to STRING (PEP 649) when forward/self references are not yet bound at class-creation time.
    try:
        return dict(inspect.get_annotations(target_cls, format=annotationlib.Format.VALUE))
    except NameError:
        return dict(inspect.get_annotations(target_cls, format=annotationlib.Format.STRING))


_STRUCT_DUNDER_METHODS: ta.Final[frozenset[str]] = frozenset((
    '__enter__',
    '__exit__',
    '__init__',
    '__del__',
    '__repr__',
    '__call__',
    '__len__',
    '__getitem__',
    '__setitem__',
    '__iter__',
    '__next__',
    '__traverse__',
    '__clear__',
))


@ta.overload
@ta.dataclass_transform()
def struct(cls: type[T]) -> type[T]: ...


@ta.overload
@ta.dataclass_transform()
def struct(
        cls: None = None,
        *,
        align: int | None = None,
        packed: bool = False,
        union: bool = False,
        affine: bool = False,
        borrow: bool = False,
        region: bool = False,
        prefix_fields: ta.Sequence[StructFieldSpec] = (),
) -> ta.Callable[[type[T]], type[T]]:
    ...


@ta.dataclass_transform()
def struct(
        cls: type[T] | None = None,
        *,
        align: int | None = None,
        packed: bool = False,
        union: bool = False,
        affine: bool = False,
        borrow: bool = False,
        region: bool = False,
        prefix_fields: ta.Sequence[StructFieldSpec] = (),
) -> ta.Any:
    """Decorate a Python class to define a native C-ABI `struct` (or `union`) with optional generics & ownership."""

    def _wrap(target_cls: type[T]) -> type[T]:
        ann = _extract_class_annotations(target_cls)
        fields = tuple(StructFieldSpec(name=k, type_expr=v) for k, v in ann.items())
        type_params = _extract_type_param_names(target_cls)

        methods: dict[str, ta.Callable[..., ta.Any]] = {}
        static_methods: dict[str, ta.Callable[..., ta.Any]] = {}
        for attr_name, attr_val in target_cls.__dict__.items():
            if isinstance(attr_val, staticmethod):
                static_methods[attr_name] = attr_val.__func__
            elif callable(attr_val) and not attr_name.startswith('__'):
                methods[attr_name] = attr_val
            elif attr_name in _STRUCT_DUNDER_METHODS and callable(attr_val):
                methods[attr_name] = attr_val

        spec = StructSpec(
            name=target_cls.__name__,
            cls=target_cls,
            fields=fields,
            prefix_fields=tuple(prefix_fields),
            type_params=type_params,
            align=align,
            packed=packed,
            is_union=union,
            affine=affine or region,
            borrow=borrow,
            region=region,
            methods=methods,
            static_methods=static_methods,
        )

        setattr(target_cls, _STRUCT_ATTR, spec)

        # Allow `Vec[u64]` / `HashMap[u64, i64]` at runtime with `LlScalarType` arguments.
        if type_params:
            def _ll_class_getitem(cls_: type, item: ta.Any) -> LlGenericAlias:
                targs = item if isinstance(item, tuple) else (item,)
                return LlGenericAlias(origin=cls_, args=targs)

            setattr(target_cls, '__class_getitem__', classmethod(_ll_class_getitem))

        return target_cls

    return _wrap(cls) if cls is not None else _wrap


def get_struct_spec(obj: ta.Any) -> StructSpec | None:
    return getattr(obj, _STRUCT_ATTR, None)


##
# Type bridge: `llpy2` type descriptor -> `paal.tools.c.types.CType` (+ `RecordRegistry`).


class LlTypeBridge:
    """Converts `x.llpy2` type descriptors and `@struct` classes into canonical `paal.tools.c.types.CType`."""

    def __init__(self, records: RecordRegistry) -> None:
        super().__init__()

        self._records = records
        self._struct_refs: dict[str, RecordRefType] = {}
        self._struct_specs: dict[str, StructSpec] = {}
        self._c_record_aliases: dict[str, RecordRefType] = {}

    @property
    def records(self) -> RecordRegistry:
        return self._records

    @property
    def struct_specs(self) -> ta.Mapping[str, StructSpec]:
        return self._struct_specs

    def register_c_record(self, name: str, ref: RecordRefType) -> None:
        self._c_record_aliases[name] = ref

    def lookup_c_record(self, name: str) -> RecordRefType | None:
        return self._c_record_aliases.get(name) or self._struct_refs.get(name)

    def register_struct_ref(self, name: str, ref: RecordRefType, spec: StructSpec) -> None:
        self._struct_refs[name] = ref
        self._struct_specs[name] = spec

    def resolve_struct(self, spec: StructSpec, ns: ta.Mapping[str, ta.Any]) -> RecordRefType:
        existing = self._struct_refs.get(spec.name)
        if existing is not None:
            return existing

        ref = self._records.declare(spec.name, is_union=spec.is_union)
        self._struct_refs[spec.name] = ref
        self._struct_specs[spec.name] = spec

        local_ns = dict(ns)
        local_ns[spec.name] = spec.cls
        c_fields: list[FieldDecl] = []
        for f in (*spec.prefix_fields, *spec.fields):
            fty = self.to_ctype(f.type_expr, local_ns)
            c_fields.append(FieldDecl(name=f.name, ty=fty))

        if not c_fields:
            c_fields.append(FieldDecl(name='_empty', ty=C_UCHAR))

        self._records.define(ref.record_id, c_fields, align_override=spec.align, is_packed=spec.packed)
        return ref

    def to_ctype(self, desc: ta.Any, ns: ta.Mapping[str, ta.Any]) -> CType:
        if desc is None:
            return C_VOID

        if isinstance(desc, CType):
            return desc

        if isinstance(desc, LlScalarType):
            return desc.ctype

        if isinstance(desc, LlPtrType):
            pt = self.to_ctype(desc.elem, ns)
            return PtrType(pt, is_const=desc.is_const)

        if isinstance(desc, LlArrayType):
            et = self.to_ctype(desc.elem, ns)
            return ArrayType(et, desc.length)

        if isinstance(desc, LlAtomicType):
            et = self.to_ctype(desc.elem, ns)
            return make_atomic(et)

        if isinstance(desc, LlFnPtrType):
            params = tuple(FuncParamType(None, self.to_ctype(p, ns)) for p in desc.params)
            ret = self.to_ctype(desc.ret, ns)
            return PtrType(FuncType(ret=ret, params=params, vararg=desc.vararg))

        if isinstance(desc, StructSpec):
            return self.resolve_struct(desc, ns)

        if (sp := get_struct_spec(desc)) is not None:
            return self.resolve_struct(sp, ns)

        if isinstance(desc, str):
            if desc in SCALAR_TYPES:
                return SCALAR_TYPES[desc].ctype

            if desc in self._c_record_aliases:
                return self._c_record_aliases[desc]

            if desc in ns:
                return self.to_ctype(ns[desc], ns)

            try:
                val = eval(desc, {}, dict(ns))  # noqa: S307
            except Exception as exc:
                raise TypeAnnotationError(f'cannot resolve type annotation {desc!r}: {exc}') from exc

            return self.to_ctype(val, ns)

        raise TypeAnnotationError(f'unsupported llpy2 type descriptor: {desc!r}')
