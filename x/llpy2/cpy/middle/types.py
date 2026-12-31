"""
Hybrid static/dynamic type classification (`MiddleType`) and annotation resolver for `x.llpy2.cpy.middle`.

Explicitly receives the module's `@cpy.pyclass` list via constructor injection (zero global mutable state).
"""
import ast
import typing as ta

from paal.utils import dataclasses as dc
from paal.utils.abstract import Abstract

from ...types import get_struct_spec
from ..types import PyObj
from ..types import get_pyclass_meta
from .spec import MiddleError


##
# Middle-language type hierarchy.


class MiddleType(Abstract):
    """Static classification of a value inside a `@middle` function."""


@dc.dataclass(frozen=True, slots=True)
class NativeScalarMT(MiddleType):
    ll_name: str
    kind: ta.Literal['int', 'float', 'bool', 'void']


@dc.dataclass(frozen=True, slots=True)
class DynObjMT(MiddleType):
    """Arbitrary dynamic CPython `PyObject *`."""


@dc.dataclass(frozen=True, slots=True)
class FastListMT(MiddleType):
    """Python `list` eligible for guarded free-threaded `PyList_Size` / `PyList_GetItemRef` fast paths."""


@dc.dataclass(frozen=True, slots=True)
class FastDictMT(MiddleType):
    """Python `dict` eligible for guarded free-threaded `PyDict_GetItemRef` / `PyDict_SetItem` fast paths."""


@dc.dataclass(frozen=True, slots=True)
class FastStrMT(MiddleType):
    """Python `str` (`PyUnicodeObject *`)."""


@dc.dataclass(frozen=True, slots=True)
class PyClassMT(MiddleType):
    """Known `@cpy.pyclass` eligible for `ob_type == __llpy2_cls_type_<Name>` + direct native struct field access."""

    cls: type
    cls_name: str
    field_types: ta.Mapping[str, NativeScalarMT]


##
# Canonical singletons & predicates.


MT_I64 = NativeScalarMT(ll_name='i64', kind='int')
MT_I32 = NativeScalarMT(ll_name='i32', kind='int')
MT_U64 = NativeScalarMT(ll_name='u64', kind='int')
MT_F64 = NativeScalarMT(ll_name='f64', kind='float')
MT_BOOL = NativeScalarMT(ll_name='bool_', kind='bool')
MT_VOID = NativeScalarMT(ll_name='void', kind='void')
MT_OBJ = DynObjMT()
MT_LIST = FastListMT()
MT_DICT = FastDictMT()
MT_STR = FastStrMT()


_SCALAR_NAME_MAP: ta.Mapping[str, NativeScalarMT] = frozendict({
    'i64': MT_I64,
    'isize': MT_I64,
    'i32': MT_I32,
    'u64': MT_U64,
    'usize': MT_U64,
    'f64': MT_F64,
    'bool_': MT_BOOL,
    'void': MT_VOID,
    'None': MT_VOID,
})


def is_pyobj_mt(mt: MiddleType) -> bool:
    return isinstance(mt, (DynObjMT, FastListMT, FastDictMT, FastStrMT, PyClassMT))


def is_native_mt(mt: MiddleType) -> bool:
    return isinstance(mt, NativeScalarMT)


def ll_type_name_of(mt: MiddleType) -> str:
    if isinstance(mt, NativeScalarMT):
        return mt.ll_name

    return 'PyObj'


##
# Constructor-injected type resolver.


class MiddleTypeResolver:
    """Resolves Python AST type annotations inside `@middle` functions to `MiddleType`s."""

    def __init__(self, *, py_classes: ta.Sequence[type] = ()) -> None:
        super().__init__()

        self._pyclasses_by_name: dict[str, PyClassMT] = {}
        self._pyclasses_by_cls: dict[type, PyClassMT] = {}

        for cls in py_classes:
            pm = self._build_pyclass_mt(cls)
            self._pyclasses_by_name[cls.__name__] = pm
            self._pyclasses_by_cls[cls] = pm

    @property
    def py_classes(self) -> ta.Mapping[str, PyClassMT]:
        return self._pyclasses_by_name

    def _build_pyclass_mt(self, cls: type) -> PyClassMT:
        if get_pyclass_meta(cls) is None:
            raise MiddleError(f'{cls!r} passed to MiddleTypeResolver is not decorated with @cpy.pyclass')

        sspec = get_struct_spec(cls)
        fields: dict[str, NativeScalarMT] = {}
        if sspec is not None:
            for f in sspec.fields:
                fmt = self._descriptor_to_scalar(f.type_expr)
                if fmt is not None:
                    fields[f.name] = fmt

        return PyClassMT(
            cls=cls,
            cls_name=cls.__name__,
            field_types=frozendict(fields),
        )

    def _descriptor_to_scalar(self, desc: ta.Any) -> NativeScalarMT | None:
        if isinstance(desc, str):
            return _SCALAR_NAME_MAP.get(desc)

        name = getattr(desc, 'name', None)
        if isinstance(name, str) and name in _SCALAR_NAME_MAP:
            return _SCALAR_NAME_MAP[name]

        return None

    def lookup_pyclass(self, name: str, ns: ta.Mapping[str, ta.Any]) -> PyClassMT | None:
        if name in self._pyclasses_by_name:
            return self._pyclasses_by_name[name]

        obj = ns.get(name)
        if isinstance(obj, type) and obj in self._pyclasses_by_cls:
            return self._pyclasses_by_cls[obj]

        return None

    def resolve_annotation(self, ann: ast.expr | None, ns: ta.Mapping[str, ta.Any]) -> MiddleType:
        if ann is None:
            return MT_OBJ

        if isinstance(ann, ast.Constant) and ann.value is None:
            return MT_VOID

        if isinstance(ann, ast.Constant) and isinstance(ann.value, str):
            parsed = ast.parse(ann.value, mode='eval').body
            return self.resolve_annotation(parsed, ns)

        if isinstance(ann, ast.Subscript):
            return self._resolve_subscript(ann, ns)

        if isinstance(ann, ast.Name):
            return self._resolve_name(ann.id, ns)

        if isinstance(ann, ast.Attribute) and ann.attr == 'Any':
            return MT_OBJ

        raise MiddleError(f'unsupported annotation in @middle function: {ast.dump(ann)}')

    def _resolve_subscript(self, ann: ast.Subscript, ns: ta.Mapping[str, ta.Any]) -> MiddleType:
        if isinstance(ann.value, ast.Name):
            if ann.value.id == 'list':
                return MT_LIST

            if ann.value.id == 'dict':
                return MT_DICT

            if ann.value.id in ('tuple', 'set', 'Sequence', 'Mapping'):
                return MT_OBJ

        if isinstance(ann.value, ast.Attribute):
            if ann.value.attr in ('List', 'list'):
                return MT_LIST

            if ann.value.attr in ('Dict', 'dict'):
                return MT_DICT

            if ann.value.attr in ('Sequence', 'Mapping', 'Iterable', 'Callable', 'Any'):
                return MT_OBJ

        return self.resolve_annotation(ann.value, ns)

    def _resolve_name(self, name: str, ns: ta.Mapping[str, ta.Any]) -> MiddleType:
        if name in _SCALAR_NAME_MAP:
            return _SCALAR_NAME_MAP[name]

        if name in ('object', 'Any', 'PyObj', 'int', 'float', 'bool'):
            # Plain Python `int`/`float`/`bool` annotations represent Python objects unless explicit `i64`/`f64`/`bool_`
            # is used; `i64`/`f64`/`bool_` opt into unboxed native machine representation!
            return MT_OBJ

        if name == 'list':
            return MT_LIST

        if name == 'dict':
            return MT_DICT

        if name == 'str':
            return MT_STR

        if (pm := self.lookup_pyclass(name, ns)) is not None:
            return pm

        obj = ns.get(name)
        if obj is PyObj or obj is object or obj is ta.Any:
            return MT_OBJ

        if obj is list:
            return MT_LIST

        if obj is dict:
            return MT_DICT

        if obj is str:
            return MT_STR

        if isinstance(obj, type) and obj in self._pyclasses_by_cls:
            return self._pyclasses_by_cls[obj]

        raise MiddleError(f'unknown annotation {name!r} in @middle function')
