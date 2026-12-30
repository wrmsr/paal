"""Function, global, CPython-glue decorators, and low-level intrinsic markers for `x.llpy2`."""
import types
import typing as ta

from paal.utils import dataclasses as dc

from ..c.ir import MemoryOrder


F = ta.TypeVar('F', bound=ta.Callable[..., ta.Any])
T = ta.TypeVar('T')


##
# Memory ordering constants (1-to-1 with `x.c.ir.MemoryOrder`).


relaxed: ta.Final[MemoryOrder] = MemoryOrder.RELAXED
acquire: ta.Final[MemoryOrder] = MemoryOrder.ACQUIRE
release: ta.Final[MemoryOrder] = MemoryOrder.RELEASE
acq_rel: ta.Final[MemoryOrder] = MemoryOrder.ACQ_REL
seq_cst: ta.Final[MemoryOrder] = MemoryOrder.SEQ_CST


##
# Function & export metadata decorators.


_FN_META_ATTR = '__llpy2_fn__'


@dc.dataclass(frozen=True, slots=True)
class FnMeta:
    fn: types.FunctionType
    export: bool = True
    inline: bool = False
    constructor: bool = False
    constructor_priority: int | None = None
    destructor: bool = False
    destructor_priority: int | None = None
    symbol_name: str | None = None
    is_pyfunc: bool = False
    py_name: str | None = None
    py_doc: str = ''


def fn(
        func: F | None = None,
        *,
        export: bool = True,
        inline: bool = False,
        constructor: bool = False,
        constructor_priority: int | None = None,
        destructor: bool = False,
        destructor_priority: int | None = None,
        name: str | None = None,
) -> ta.Any:
    """Mark a typed Python function for direct AST -> `x.c.ir` compilation."""

    def _wrap(f: F) -> F:
        if not isinstance(f, types.FunctionType):
            raise TypeError(f'@ll.fn requires a Python function, got {type(f).__name__}')
        meta = FnMeta(
            fn=f,
            export=export,
            inline=inline,
            constructor=constructor or (constructor_priority is not None),
            constructor_priority=constructor_priority,
            destructor=destructor or (destructor_priority is not None),
            destructor_priority=destructor_priority,
            symbol_name=name,
        )
        setattr(f, _FN_META_ATTR, meta)
        return f

    return _wrap(func) if func is not None else _wrap


def pyfunc(
        func: F | None = None,
        *,
        name: str | None = None,
        doc: str = '',
) -> ta.Any:
    """
    Mark a typed Python function to compile natively AND auto-generate CPython `METH_FASTCALL` glue directly in
    `x.c.ir` (unboxing Python args, checking `PyErr_Occurred()`, calling the native function, and boxing the result).
    """

    def _wrap(f: F) -> F:
        if not isinstance(f, types.FunctionType):
            raise TypeError(f'@ll.pyfunc requires a Python function, got {type(f).__name__}')
        meta = FnMeta(
            fn=f,
            export=True,
            is_pyfunc=True,
            py_name=name or f.__name__,
            py_doc=doc or (f.__doc__ or '').strip(),
        )
        setattr(f, _FN_META_ATTR, meta)
        return f

    return _wrap(func) if func is not None else _wrap


def method(func: F) -> F:
    """Marker decorator for methods on `@ll.struct` classes (compiled as `StructName__method`)."""

    return func


def get_fn_meta(obj: ta.Any) -> FnMeta | None:
    return getattr(obj, _FN_META_ATTR, None)


##
# Module-level global & thread-local declarations.


@dc.dataclass(frozen=True, slots=True)
class GlobalVar:
    name: str
    type_expr: ta.Any
    init: int | float | bool | None = None
    thread_local: bool = False
    const: bool = False
    export: bool = False
    align: int | None = None


def global_var(
        name: str,
        type_expr: ta.Any,
        init: float | bool | None = None,
        *,
        const: bool = False,
        export: bool = False,
        align: int | None = None,
) -> ta.Any:
    """Declare a module-level static/global variable."""

    return GlobalVar(name=name, type_expr=type_expr, init=init, const=const, export=export, align=align)


def thread_local(
        name: str,
        type_expr: ta.Any,
        init: float | bool | None = None,
        *,
        export: bool = False,
        align: int | None = None,
) -> ta.Any:
    """Declare a C11 `_Thread_local` (`PT_TLS` / Darwin TLV) variable."""

    return GlobalVar(name=name, type_expr=type_expr, init=init, thread_local=True, export=export, align=align)


@dc.dataclass(frozen=True, slots=True)
class ExternFn:
    name: str
    params: tuple[ta.Any, ...]
    ret: ta.Any
    vararg: bool = False

    def __call__(self, *args: ta.Any) -> ta.Any:  # pragma: no cover - AST call marker
        raise RuntimeError(f'extern C function {self.name!r} cannot be called from interpreted Python')


def extern_fn(
        name: str,
        params: ta.Sequence[ta.Any],
        ret: ta.Any,
        *,
        vararg: bool = False,
) -> ExternFn:
    """Explicitly declare an external C symbol signature (or pull it automatically via `cimport`)."""

    return ExternFn(name=name, params=tuple(params), ret=ret, vararg=vararg)


##
# Intrinsic compile-time stubs (never executed at Python runtime; recognized directly by AST lowerer).


def addr_of(x: T) -> ta.Any:  # pragma: no cover
    """Take the address (`&x`) of a local, global, struct field, or array element."""
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def deref(p: ta.Any) -> ta.Any:  # pragma: no cover
    """Dereference a pointer (`*p`)."""
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def cast(ty: ta.Any, val: ta.Any) -> ta.Any:  # pragma: no cover
    """Explicit typed conversion / bitcast between compatible low-level types."""
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def sizeof(ty: ta.Any) -> int:  # pragma: no cover
    """Target ABI `sizeof(ty)` in bytes (compile-time constant)."""
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def alignof(ty: ta.Any) -> int:  # pragma: no cover
    """Target ABI `alignof(ty)` in bytes (compile-time constant)."""
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def offsetof(struct_ty: ta.Any, field_name: str) -> int:  # pragma: no cover
    """Target ABI `offsetof(struct_ty, field_name)` in bytes (compile-time constant)."""
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def cstr(text: str) -> ta.Any:  # pragma: no cover
    """Intern a NUL-terminated UTF-8 C string literal in `.rodata`, returning `ConstPtr[c_char]`."""
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def stack_alloc(size: int, align: int = 16) -> ta.Any:  # pragma: no cover
    """Allocate `size` bytes on the function stack (`alloca`), returning `Ptr[void]`."""
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def atomic_load(ptr: ta.Any, order: MemoryOrder = seq_cst) -> ta.Any:  # pragma: no cover
    """C11 atomic load (`ldar*`) with explicit memory ordering."""
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def atomic_store(ptr: ta.Any, value: ta.Any, order: MemoryOrder = seq_cst) -> None:  # pragma: no cover
    """C11 atomic store (`stlr*`) with explicit memory ordering."""
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def atomic_fetch_add(ptr: ta.Any, delta: ta.Any, order: MemoryOrder = seq_cst) -> ta.Any:  # pragma: no cover
    """C11 atomic fetch-and-add (`xadd*`), returning previous value."""
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def atomic_fetch_sub(ptr: ta.Any, delta: ta.Any, order: MemoryOrder = seq_cst) -> ta.Any:  # pragma: no cover
    """C11 atomic fetch-and-subtract, returning previous value."""
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def atomic_exchange(ptr: ta.Any, value: ta.Any, order: MemoryOrder = seq_cst) -> ta.Any:  # pragma: no cover
    """C11 atomic exchange (`xchg*`), returning previous value."""
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def atomic_cas(
        ptr: ta.Any,
        expected_ptr: ta.Any,
        desired: ta.Any,
        succ: MemoryOrder = seq_cst,
        fail: MemoryOrder = seq_cst,
) -> bool:  # pragma: no cover
    """C11 atomic compare-exchange-strong, updating `*expected_ptr` on failure."""
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def atomic_fence(order: MemoryOrder = seq_cst) -> None:  # pragma: no cover
    """C11 memory fence."""
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def likely(cond: ta.Any) -> bool:  # pragma: no cover
    """Branch prediction hint (marks else arm cold in JIT MIR)."""
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def unlikely(cond: ta.Any) -> bool:  # pragma: no cover
    """Branch prediction hint (marks then arm cold in JIT MIR)."""
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')
