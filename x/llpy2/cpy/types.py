"""
CPython-layer types and decorators (`PyObj`, `PyRef`, `@pyfunc`, `@pyclass`, `@pymethod`, `@pyprop`)
strictly layered on top of core `x.llpy2`.
"""
import types
import typing as ta

from paal.tools.c.types import C_VOID_PTR
from paal.utils import dataclasses as dc

from ..decls import cast
from ..decls import consume
from ..decls import extern_fn
from ..decls import extern_var
from ..decls import fn
from ..types import ConstPtr
from ..types import LlScalarType
from ..types import Ref
from ..types import StructFieldSpec
from ..types import c_char
from ..types import i64
from ..types import struct
from ..types import u64
from ..types import void


F = ta.TypeVar('F', bound=ta.Callable[..., ta.Any])
T = ta.TypeVar('T')


##
# `PyObj` (borrowed `PyObject *`) and `PyRef` (owned RAII `PyObject *` guard written in pure `llpy2`!).


if ta.TYPE_CHECKING:
    class PyObj:
        """Borrowed or newly-returned `PyObject *` handle."""
else:
    PyObj = LlScalarType('PyObj', C_VOID_PTR)


PyExc_TypeError: ta.Any = extern_var('PyExc_TypeError', PyObj)
PyExc_ValueError: ta.Any = extern_var('PyExc_ValueError', PyObj)
PyExc_IndexError: ta.Any = extern_var('PyExc_IndexError', PyObj)
PyExc_RuntimeError: ta.Any = extern_var('PyExc_RuntimeError', PyObj)

PyErr_SetString: ta.Any = extern_fn('PyErr_SetString', (PyObj, ConstPtr[c_char]), void)
PyLong_FromLongLong: ta.Any = extern_fn('PyLong_FromLongLong', (i64,), PyObj)
Py_IncRef: ta.Any = extern_fn('Py_IncRef', (PyObj,), void)
Py_DecRef: ta.Any = extern_fn('Py_DecRef', (PyObj,), void)


@struct(affine=True)
class PyRef:
    """
    Owned affine RAII `PyObject *` scope guard written purely in `llpy2`!
    Usage:
        with PyRef(PyLong_FromLongLong(x)) as ref:
            if bad:
                return cast(PyObj, 0)  # auto-calls Py_DecRef(ref.ptr)!
            return ref.steal()         # consumes `ref` (compile-time OwnershipError on any subsequent use!)
    """

    ptr: PyObj

    def __enter__(self: Ref[PyRef]) -> Ref[PyRef]:
        return self

    @consume
    def steal(self: Ref[PyRef]) -> PyObj:
        out = self.ptr
        self.ptr = cast(PyObj, 0)
        return out

    def __exit__(self: Ref[PyRef], *exc: object) -> void:
        if cast(u64, self.ptr) != 0:
            Py_DecRef(self.ptr)
            self.ptr = cast(PyObj, 0)


##
# `@pyfunc`, `@pyclass`, `@pymethod`, `@pyprop` metadata markers.


_PYFUNC_ATTR = '__llpy2_pyfunc__'
_PYCLASS_ATTR = '__llpy2_pyclass__'
_PYMETHOD_ATTR = '__llpy2_pymethod__'
_PYPROP_ATTR = '__llpy2_pyprop__'


@dc.dataclass(frozen=True, slots=True)
class PyFuncMeta:
    fn: types.FunctionType
    py_name: str
    doc: str = ''


@dc.dataclass(frozen=True, slots=True)
class PyMethodMeta:
    fn: types.FunctionType
    py_name: str
    doc: str = ''


@dc.dataclass(frozen=True, slots=True)
class PyPropMeta:
    fn: types.FunctionType
    py_name: str
    doc: str = ''


@dc.dataclass(frozen=True, slots=True)
class PyClassMeta:
    cls: type
    py_name: str
    doc: str = ''
    methods: tuple[PyMethodMeta, ...] = ()
    props: tuple[PyPropMeta, ...] = ()
    init_fn: types.FunctionType | None = None
    del_fn: types.FunctionType | None = None


def pyfunc(
        func: F | None = None,
        *,
        name: str | None = None,
        doc: str = '',
) -> ta.Any:
    """
    Decorate a function to compile via core `@ll.fn` AND auto-generate CPython `METH_FASTCALL` wrapper glue.
    """

    def _wrap(f: F) -> F:
        if not isinstance(f, types.FunctionType):
            raise TypeError(f'@cpy.pyfunc requires a Python function, got {type(f).__name__}')
        fn(export=True)(f)
        setattr(f, _PYFUNC_ATTR, PyFuncMeta(
            fn=f,
            py_name=name or f.__name__,
            doc=doc or (f.__doc__ or '').strip(),
        ))
        return f

    return _wrap(func) if func is not None else _wrap


def pymethod(
        func: F | None = None,
        *,
        name: str | None = None,
        doc: str = '',
) -> ta.Any:
    """Mark a method on a `@cpy.pyclass` to be exposed as a `METH_FASTCALL` CPython method."""

    def _wrap(f: F) -> F:
        if not isinstance(f, types.FunctionType):
            raise TypeError(f'@cpy.pymethod requires a Python function, got {type(f).__name__}')
        setattr(f, _PYMETHOD_ATTR, PyMethodMeta(
            fn=f,
            py_name=name or f.__name__,
            doc=doc or (f.__doc__ or '').strip(),
        ))
        return f

    return _wrap(func) if func is not None else _wrap


def pyprop(
        func: F | None = None,
        *,
        name: str | None = None,
        doc: str = '',
) -> ta.Any:
    """Mark a getter method on a `@cpy.pyclass` to be exposed via `PyGetSetDef`."""

    def _wrap(f: F) -> F:
        if not isinstance(f, types.FunctionType):
            raise TypeError(f'@cpy.pyprop requires a Python function, got {type(f).__name__}')
        setattr(f, _PYPROP_ATTR, PyPropMeta(
            fn=f,
            py_name=name or f.__name__,
            doc=doc or (f.__doc__ or '').strip(),
        ))
        return f

    return _wrap(func) if func is not None else _wrap


@ta.overload
@ta.dataclass_transform()
def pyclass(cls: type[T]) -> type[T]: ...


@ta.overload
@ta.dataclass_transform()
def pyclass(
        cls: None = None,
        *,
        name: str | None = None,
        doc: str = '',
) -> ta.Callable[[type[T]], type[T]]:
    ...


@ta.dataclass_transform()
def pyclass(
        cls: type[T] | None = None,
        *,
        name: str | None = None,
        doc: str = '',
) -> ta.Any:
    """
    Decorate a Python class to become a native CPython extension type (`PyType_FromSpec` + `PyObject_HEAD` prefix),
    built strictly on core `@ll.struct(prefix_fields=...)`!
    """

    def _wrap(target_cls: type[T]) -> type[T]:
        # Prepend `ob_base: PyObject` via core `@ll.struct(prefix_fields=...)` — core llpy2 stays CPython-agnostic!
        struct(prefix_fields=(StructFieldSpec(name='ob_base', type_expr='PyObject'),))(target_cls)

        methods: list[PyMethodMeta] = []
        props: list[PyPropMeta] = []
        init_fn: types.FunctionType | None = None
        del_fn: types.FunctionType | None = None

        for attr_name, attr_val in target_cls.__dict__.items():
            if not isinstance(attr_val, types.FunctionType):
                continue
            if attr_name == '__init__':
                init_fn = attr_val
            elif attr_name == '__del__':
                del_fn = attr_val
            elif (pm := getattr(attr_val, _PYMETHOD_ATTR, None)) is not None:
                methods.append(pm)
            elif (pp := getattr(attr_val, _PYPROP_ATTR, None)) is not None:
                props.append(pp)

        setattr(target_cls, _PYCLASS_ATTR, PyClassMeta(
            cls=target_cls,
            py_name=name or target_cls.__name__,
            doc=doc or (target_cls.__doc__ or '').strip(),
            methods=tuple(methods),
            props=tuple(props),
            init_fn=init_fn,
            del_fn=del_fn,
        ))
        return target_cls

    return _wrap(cls) if cls is not None else _wrap


def get_pyfunc_meta(obj: ta.Any) -> PyFuncMeta | None:
    return getattr(obj, _PYFUNC_ATTR, None)


def get_pyclass_meta(obj: ta.Any) -> PyClassMeta | None:
    return getattr(obj, _PYCLASS_ATTR, None)
