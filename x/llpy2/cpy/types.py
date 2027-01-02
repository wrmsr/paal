"""
CPython-layer types, RAII guards (`PyRef`, `PyBufferGuard`), and decorators (`@pyfunc`, `@pyclass`, `@pymethod`,
`@pyprop`, `@pysetter`) strictly layered on top of core `x.llpy2`.
"""
import types
import typing as ta

from paal.tools.c.types import C_VOID_PTR
from paal.utils import dataclasses as dc

from ..decls import addr_of
from ..decls import cast
from ..decls import consume
from ..decls import extern_fn
from ..decls import extern_var
from ..decls import fn
from ..decls import move
from ..decls import zero_init
from ..types import ConstPtr
from ..types import LlScalarType
from ..types import Ptr
from ..types import Ref
from ..types import StructFieldSpec
from ..types import bool_
from ..types import c_char
from ..types import i32
from ..types import i64
from ..types import struct
from ..types import u8
from ..types import u64
from ..types import void


F = ta.TypeVar('F', bound=ta.Callable[..., ta.Any])
T = ta.TypeVar('T')


##
# `PyObj` (borrowed `PyObject *`), common C-API externs, and affine RAII guards (`PyRef`, `PyBufferGuard`).


if ta.TYPE_CHECKING:
    class PyObj:
        """Borrowed or newly-returned `PyObject *` handle."""

    PyCStr: ta.TypeAlias = str

    class Py_buffer:  # noqa: N801
        buf: Ptr[void]
        obj: PyObj
        len: i64
        itemsize: i64
        readonly: i32
        ndim: i32
else:
    PyObj = LlScalarType('PyObj', C_VOID_PTR)
    PyCStr = ConstPtr[c_char]


PyExc_AttributeError: ta.Any = extern_var('PyExc_AttributeError', PyObj)
PyExc_IndexError: ta.Any = extern_var('PyExc_IndexError', PyObj)
PyExc_MemoryError: ta.Any = extern_var('PyExc_MemoryError', PyObj)
PyExc_RuntimeError: ta.Any = extern_var('PyExc_RuntimeError', PyObj)
PyExc_TypeError: ta.Any = extern_var('PyExc_TypeError', PyObj)
PyExc_ValueError: ta.Any = extern_var('PyExc_ValueError', PyObj)

PyErr_SetString: ta.Any = extern_fn('PyErr_SetString', (PyObj, ConstPtr[c_char]), void)
PyErr_Clear: ta.Any = extern_fn('PyErr_Clear', (), void)
PyLong_FromLongLong: ta.Any = extern_fn('PyLong_FromLongLong', (i64,), PyObj)
PyUnicode_FromString: ta.Any = extern_fn('PyUnicode_FromString', (ConstPtr[c_char],), PyObj)
PyBytes_FromStringAndSize: ta.Any = extern_fn('PyBytes_FromStringAndSize', (ConstPtr[c_char], i64), PyObj)
Py_IncRef: ta.Any = extern_fn('Py_IncRef', (PyObj,), void)
Py_DecRef: ta.Any = extern_fn('Py_DecRef', (PyObj,), void)
PyModule_GetState: ta.Any = extern_fn('PyModule_GetState', (PyObj,), Ptr[void])
PyObject_GetBuffer: ta.Any = extern_fn('PyObject_GetBuffer', (PyObj, Ptr[void], i32), i32)
PyBuffer_Release: ta.Any = extern_fn('PyBuffer_Release', (Ptr[void],), void)
PyCapsule_New: ta.Any = extern_fn('PyCapsule_New', (Ptr[void], ConstPtr[c_char], Ptr[void]), PyObj)
PyCapsule_GetPointer: ta.Any = extern_fn('PyCapsule_GetPointer', (PyObj, ConstPtr[c_char]), Ptr[void])
PyCapsule_IsValid: ta.Any = extern_fn('PyCapsule_IsValid', (PyObj, ConstPtr[c_char]), i32)
PyThreadState_GetDict: ta.Any = extern_fn('PyThreadState_GetDict', (), PyObj)
PyDict_GetItemString: ta.Any = extern_fn('PyDict_GetItemString', (PyObj, ConstPtr[c_char]), PyObj)
PyDict_SetItemString: ta.Any = extern_fn('PyDict_SetItemString', (PyObj, ConstPtr[c_char], PyObj), i32)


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


@struct(affine=True)
class PyBufferGuard:
    """
    Owned affine RAII `Py_buffer` scope guard wrapping `PyObject_GetBuffer` / `PyBuffer_Release` purely in `llpy2`.
    Usage:
        with PyBufferGuard.acquire(data_obj) as view:
            if not view.ok():
                return
            # use view.data() and view.len(); PyBuffer_Release runs automatically on every exit path!
    """

    view: Py_buffer
    active: bool_

    @staticmethod
    def acquire(obj: PyObj) -> PyBufferGuard:
        g: PyBufferGuard = zero_init(PyBufferGuard)
        rc: i32 = PyObject_GetBuffer(obj, cast(Ptr[void], addr_of(g.view)), 0)
        if rc == 0:
            g.active = True
        return move(g)

    def __enter__(self: Ref[PyBufferGuard]) -> Ref[PyBufferGuard]:
        return self

    def ok(self: Ref[PyBufferGuard]) -> bool_:
        return self.active

    def data(self: Ref[PyBufferGuard]) -> Ptr[u8]:
        return cast(Ptr[u8], self.view.buf)

    def len(self: Ref[PyBufferGuard]) -> i64:
        return self.view.len

    def __exit__(self: Ref[PyBufferGuard], *exc: object) -> void:
        if self.active:
            PyBuffer_Release(cast(Ptr[void], addr_of(self.view)))
            self.active = False


##
# Parameter metadata & `@pyfunc`, `@pyclass`, `@pymethod`, `@pyprop`, `@pysetter` markers.


_PYFUNC_ATTR = '__llpy2_pyfunc__'
_PYCLASS_ATTR = '__llpy2_pyclass__'
_PYMETHOD_ATTR = '__llpy2_pymethod__'
_PYPROP_ATTR = '__llpy2_pyprop__'
_PYSETTER_ATTR = '__llpy2_pysetter__'
_RTHELPER_ATTR = '__llpy2_rthelper__'


@dc.dataclass(frozen=True, slots=True)
class PyParamSpec:
    name: str
    has_default: bool = False
    default_val: int | float | bool | str | None = None


def extract_param_specs(fn_obj: types.FunctionType, *, skip_first: bool = False) -> tuple[PyParamSpec, ...]:
    code = fn_obj.__code__
    n_pos = code.co_argcount
    names = list(code.co_varnames[:n_pos])
    defaults = fn_obj.__defaults__ or ()
    first_default_idx = n_pos - len(defaults)

    start = 1 if (skip_first and names) else 0
    out: list[PyParamSpec] = []

    for idx in range(start, n_pos):
        pname = names[idx]
        if idx < first_default_idx:
            out.append(PyParamSpec(name=pname, has_default=False))
            continue

        dval = defaults[idx - first_default_idx]
        if not (dval is None or isinstance(dval, (bool, int, float, str))):
            raise TypeError(
                f'unsupported default value {dval!r} for parameter {pname!r} of {fn_obj.__qualname__}',
            )
        out.append(PyParamSpec(name=pname, has_default=True, default_val=dval))

    return tuple(out)


@dc.dataclass(frozen=True, slots=True)
class PyFuncMeta:
    fn: types.FunctionType
    py_name: str
    doc: str = ''
    keywords: bool = False
    pass_module: bool = False
    params: tuple[PyParamSpec, ...] = ()


@dc.dataclass(frozen=True, slots=True)
class PyMethodMeta:
    fn: types.FunctionType
    py_name: str
    doc: str = ''
    keywords: bool = False
    params: tuple[PyParamSpec, ...] = ()


@dc.dataclass(frozen=True, slots=True)
class PyPropMeta:
    fn: types.FunctionType
    py_name: str
    doc: str = ''
    setter_fn: types.FunctionType | None = None


@dc.dataclass(frozen=True, slots=True)
class PySetterMeta:
    fn: types.FunctionType
    py_name: str


@dc.dataclass(frozen=True, slots=True)
class RtHelperMeta:
    fn: types.FunctionType
    helper_name: str
    c_sym: str


@dc.dataclass(frozen=True, slots=True)
class PyClassMeta:
    cls: type
    py_name: str
    doc: str = ''
    gc: bool = False
    spec_name: str | None = None
    methods: tuple[PyMethodMeta, ...] = ()
    props: tuple[PyPropMeta, ...] = ()
    init_fn: types.FunctionType | None = None
    init_params: tuple[PyParamSpec, ...] = ()
    del_fn: types.FunctionType | None = None
    repr_fn: types.FunctionType | None = None
    call_fn: types.FunctionType | None = None
    call_params: tuple[PyParamSpec, ...] = ()
    len_fn: types.FunctionType | None = None
    getitem_fn: types.FunctionType | None = None
    setitem_fn: types.FunctionType | None = None
    iter_fn: types.FunctionType | None = None
    next_fn: types.FunctionType | None = None
    traverse_fn: types.FunctionType | None = None
    clear_fn: types.FunctionType | None = None


def pyfunc(
        func: F | None = None,
        *,
        name: str | None = None,
        doc: str = '',
        keywords: bool = False,
        pass_module: bool = False,
) -> ta.Any:
    """
    Decorate a function to compile via core `@ll.fn` AND auto-generate CPython `METH_FASTCALL` (or
    `METH_FASTCALL | METH_KEYWORDS` when `keywords=True` or defaults are present) wrapper glue.
    """

    def _wrap(f: F) -> F:
        if not isinstance(f, types.FunctionType):
            raise TypeError(f'@cpy.pyfunc requires a Python function, got {type(f).__name__}')
        fn(export=True)(f)
        pspecs = extract_param_specs(f, skip_first=pass_module)
        use_kw = keywords or any(p.has_default for p in pspecs)
        setattr(f, _PYFUNC_ATTR, PyFuncMeta(
            fn=f,
            py_name=name or f.__name__,
            doc=doc or (f.__doc__ or '').strip(),
            keywords=use_kw,
            pass_module=pass_module,
            params=pspecs,
        ))
        return f

    return _wrap(func) if func is not None else _wrap


def pymethod(
        func: F | None = None,
        *,
        name: str | None = None,
        doc: str = '',
        keywords: bool = False,
) -> ta.Any:
    """Mark a method on a `@cpy.pyclass` to be exposed as a CPython `METH_FASTCALL` / `METH_KEYWORDS` method."""

    def _wrap(f: F) -> F:
        if not isinstance(f, types.FunctionType):
            raise TypeError(f'@cpy.pymethod requires a Python function, got {type(f).__name__}')
        pspecs = extract_param_specs(f, skip_first=True)
        use_kw = keywords or any(p.has_default for p in pspecs)
        setattr(f, _PYMETHOD_ATTR, PyMethodMeta(
            fn=f,
            py_name=name or f.__name__,
            doc=doc or (f.__doc__ or '').strip(),
            keywords=use_kw,
            params=pspecs,
        ))
        return f

    return _wrap(func) if func is not None else _wrap


def rt_helper(
        func: F | None = None,
        *,
        name: str | None = None,
        symbol: str | None = None,
) -> ta.Any:
    """
    Mark a native C-ABI helper function for multi-TU `RT_HELPER(name, sym)` registration (`rt_helper_reg_<sym>`),
    matching `paal/_rt/registry.h` while keeping the underlying function directly callable from sibling C/llpy2 TUs.
    """

    def _wrap(f: F) -> F:
        if not isinstance(f, types.FunctionType):
            raise TypeError(f'@cpy.rt_helper requires a Python function, got {type(f).__name__}')
        c_sym = symbol or f.__name__
        fn(export=True, name=c_sym)(f)
        setattr(f, _RTHELPER_ATTR, RtHelperMeta(
            fn=f,
            helper_name=name or c_sym,
            c_sym=c_sym,
        ))
        return f

    return _wrap(func) if func is not None else _wrap


def pysetter(
        name: str,
) -> ta.Callable[[F], F]:
    """Mark a setter method on a `@cpy.pyclass` paired with `@cpy.pyprop(name=...)`."""

    def _wrap(f: F) -> F:
        if not isinstance(f, types.FunctionType):
            raise TypeError(f'@cpy.pysetter requires a Python function, got {type(f).__name__}')
        setattr(f, _PYSETTER_ATTR, PySetterMeta(fn=f, py_name=name))
        return f

    return _wrap


class _PyPropDecorator:
    """Decorator for `@cpy.pyprop` getters with `@cpy.pyprop.setter('name')` support."""

    def __call__(
            self,
            func: F | None = None,
            *,
            name: str | None = None,
            doc: str = '',
    ) -> ta.Any:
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

    def setter(self, name: str) -> ta.Callable[[F], F]:
        return pysetter(name)


pyprop: ta.Final[_PyPropDecorator] = _PyPropDecorator()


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
        gc: bool = False,
        spec_name: str | None = None,
) -> ta.Callable[[type[T]], type[T]]:
    ...


@ta.dataclass_transform()
def pyclass(
        cls: type[T] | None = None,
        *,
        name: str | None = None,
        doc: str = '',
        gc: bool = False,
        spec_name: str | None = None,
) -> ta.Any:
    """
    Decorate a Python class to become a native CPython extension type (`PyType_FromModuleAndSpec` + `PyObject_HEAD`
    prefix), built strictly on core `@ll.struct(prefix_fields=...)`!
    """

    def _wrap(target_cls: type[T]) -> type[T]:
        # Prepend `ob_base: PyObject` via core `@ll.struct(prefix_fields=...)` so core llpy2 stays CPython-agnostic!
        struct(prefix_fields=(StructFieldSpec(name='ob_base', type_expr='PyObject'),))(target_cls)

        methods: list[PyMethodMeta] = []
        raw_props: list[PyPropMeta] = []
        setters: dict[str, types.FunctionType] = {}

        init_fn: types.FunctionType | None = None
        del_fn: types.FunctionType | None = None
        repr_fn: types.FunctionType | None = None
        call_fn: types.FunctionType | None = None
        len_fn: types.FunctionType | None = None
        getitem_fn: types.FunctionType | None = None
        setitem_fn: types.FunctionType | None = None
        iter_fn: types.FunctionType | None = None
        next_fn: types.FunctionType | None = None
        traverse_fn: types.FunctionType | None = None
        clear_fn: types.FunctionType | None = None

        for attr_name, attr_val in target_cls.__dict__.items():
            if not isinstance(attr_val, types.FunctionType):
                continue

            if attr_name == '__init__':
                init_fn = attr_val
            elif attr_name == '__del__':
                del_fn = attr_val
            elif attr_name == '__repr__':
                repr_fn = attr_val
            elif attr_name == '__call__':
                call_fn = attr_val
            elif attr_name == '__len__':
                len_fn = attr_val
            elif attr_name == '__getitem__':
                getitem_fn = attr_val
            elif attr_name == '__setitem__':
                setitem_fn = attr_val
            elif attr_name == '__iter__':
                iter_fn = attr_val
            elif attr_name == '__next__':
                next_fn = attr_val
            elif attr_name == '__traverse__':
                traverse_fn = attr_val
            elif attr_name == '__clear__':
                clear_fn = attr_val
            elif (pm := getattr(attr_val, _PYMETHOD_ATTR, None)) is not None:
                methods.append(pm)
            elif (pp := getattr(attr_val, _PYPROP_ATTR, None)) is not None:
                raw_props.append(pp)
            elif (ps := getattr(attr_val, _PYSETTER_ATTR, None)) is not None:
                setters[ps.py_name] = ps.fn

        props: list[PyPropMeta] = []
        for pp in raw_props:
            sfn = setters.pop(pp.py_name, None)
            props.append(dc.replace(pp, setter_fn=sfn) if sfn is not None else pp)

        if setters:
            unknown = ', '.join(sorted(setters))
            raise TypeError(f'@cpy.pyclass {target_cls.__name__} has setter(s) without matching @pyprop: {unknown}')

        init_params = extract_param_specs(init_fn, skip_first=True) if init_fn is not None else ()
        call_params = extract_param_specs(call_fn, skip_first=True) if call_fn is not None else ()
        eff_gc = gc or (traverse_fn is not None) or (clear_fn is not None)

        setattr(target_cls, _PYCLASS_ATTR, PyClassMeta(
            cls=target_cls,
            py_name=name or target_cls.__name__,
            doc=doc or (target_cls.__doc__ or '').strip(),
            gc=eff_gc,
            spec_name=spec_name,
            methods=tuple(methods),
            props=tuple(props),
            init_fn=init_fn,
            init_params=init_params,
            del_fn=del_fn,
            repr_fn=repr_fn,
            call_fn=call_fn,
            call_params=call_params,
            len_fn=len_fn,
            getitem_fn=getitem_fn,
            setitem_fn=setitem_fn,
            iter_fn=iter_fn,
            next_fn=next_fn,
            traverse_fn=traverse_fn,
            clear_fn=clear_fn,
        ))
        return target_cls

    return _wrap(cls) if cls is not None else _wrap


def get_pyfunc_meta(obj: ta.Any) -> PyFuncMeta | None:
    return getattr(obj, _PYFUNC_ATTR, None)


def get_pyclass_meta(obj: ta.Any) -> PyClassMeta | None:
    return getattr(obj, _PYCLASS_ATTR, None)


def get_rt_helper_meta(obj: ta.Any) -> RtHelperMeta | None:
    return getattr(obj, _RTHELPER_ATTR, None)
