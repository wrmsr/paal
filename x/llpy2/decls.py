"""Function, global, ownership, and low-level intrinsic declarations for core `x.llpy2` (CPython-agnostic)."""
import types
import typing as ta

from paal.tools.c.ir import MemoryOrder
from paal.utils import dataclasses as dc


F = ta.TypeVar('F', bound=ta.Callable[..., ta.Any])
T = ta.TypeVar('T')


##
# Memory ordering constants (1-to-1 with `paal.tools.c.ir.MemoryOrder`).


relaxed: ta.Final[MemoryOrder] = MemoryOrder.RELAXED
acquire: ta.Final[MemoryOrder] = MemoryOrder.ACQUIRE
release: ta.Final[MemoryOrder] = MemoryOrder.RELEASE
acq_rel: ta.Final[MemoryOrder] = MemoryOrder.ACQ_REL
seq_cst: ta.Final[MemoryOrder] = MemoryOrder.SEQ_CST


##
# Function, method, and ownership/borrow metadata decorators.


_FN_META_ATTR = '__llpy2_fn__'
_CONSUME_ATTR = '__llpy2_consume__'
_BORROWS_ATTR = '__llpy2_borrows__'
_RAISES_ATTR = '__llpy2_raises__'


def _normalize_raises_arg(err_spec: ta.Any) -> tuple[ta.Any, ...]:
    if err_spec is None:
        return ()
    if isinstance(err_spec, (tuple, list)):
        return tuple(err_spec)
    return (err_spec,)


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
    borrows_from: tuple[str, ...] | None = None
    consumes_self: bool = False
    raises: tuple[ta.Any, ...] = ()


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
        borrows_from: ta.Sequence[str] | None = None,
        raises: ta.Any = None,
) -> ta.Any:
    """Mark a typed Python function for direct AST -> semantic IR -> backend compilation."""

    def _wrap(f: F) -> F:
        if not isinstance(f, types.FunctionType):
            raise TypeError(f'@ll.fn requires a Python function, got {type(f).__name__}')

        existing_borrows = getattr(f, _BORROWS_ATTR, None)
        eff_borrows = tuple(borrows_from) if borrows_from is not None else existing_borrows
        existing_raises = getattr(f, _RAISES_ATTR, ())
        eff_raises = _normalize_raises_arg(raises) if raises is not None else tuple(existing_raises)

        meta = FnMeta(
            fn=f,
            export=export,
            inline=inline,
            constructor=constructor or (constructor_priority is not None),
            constructor_priority=constructor_priority,
            destructor=destructor or (destructor_priority is not None),
            destructor_priority=destructor_priority,
            symbol_name=name,
            borrows_from=eff_borrows,
            consumes_self=bool(getattr(f, _CONSUME_ATTR, False)),
            raises=eff_raises,
        )
        setattr(f, _FN_META_ATTR, meta)
        return f

    return _wrap(func) if func is not None else _wrap


def method(func: F) -> F:
    """Marker decorator for methods on `@ll.struct` classes (compiled as `StructName__method`)."""

    return func


def consume(func: F) -> F:
    """Mark a struct method as consuming ownership of its receiver (e.g. `PyRef.steal`)."""

    setattr(func, _CONSUME_ATTR, True)
    existing = getattr(func, _FN_META_ATTR, None)
    if isinstance(existing, FnMeta):
        setattr(func, _FN_META_ATTR, dc.replace(existing, consumes_self=True))
    return func


def borrows(*param_names: str) -> ta.Callable[[F], F]:
    """Declare which parameter(s) a borrow-returning function/method derives its region provenance from."""

    def _wrap(f: F) -> F:
        names = tuple(param_names)
        setattr(f, _BORROWS_ATTR, names)
        existing = getattr(f, _FN_META_ATTR, None)
        if isinstance(existing, FnMeta):
            setattr(f, _FN_META_ATTR, dc.replace(existing, borrows_from=names))
        return f

    return _wrap


def raises(*error_types: ta.Any) -> ta.Callable[[F], F]:
    """Declare typed zero-cost error struct(s) a function or struct method may `raise`."""

    errs = tuple(error_types)

    def _wrap(f: F) -> F:
        setattr(f, _RAISES_ATTR, errs)
        existing = getattr(f, _FN_META_ATTR, None)
        if isinstance(existing, FnMeta):
            setattr(f, _FN_META_ATTR, dc.replace(existing, raises=errs))
        return f

    return _wrap


def get_fn_meta(obj: ta.Any) -> FnMeta | None:
    return getattr(obj, _FN_META_ATTR, None)


def is_consume_method(obj: ta.Any) -> bool:
    if getattr(obj, _CONSUME_ATTR, False):
        return True
    meta = get_fn_meta(obj)
    return meta.consumes_self if meta is not None else False


def get_borrows_from(obj: ta.Any) -> tuple[str, ...] | None:
    attr = getattr(obj, _BORROWS_ATTR, None)
    if attr is not None:
        return tuple(attr)
    meta = get_fn_meta(obj)
    return meta.borrows_from if meta is not None else None


def get_raises(obj: ta.Any) -> tuple[ta.Any, ...]:
    attr = getattr(obj, _RAISES_ATTR, None)
    if attr:
        return tuple(attr)
    meta = get_fn_meta(obj)
    return meta.raises if meta is not None else ()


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
    extern: bool = False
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


def extern_var(
        name: str,
        type_expr: ta.Any,
        *,
        thread_local: bool = False,
) -> ta.Any:
    """Declare an external C global variable (e.g. `extern PyObject *PyExc_ValueError;`)."""

    return GlobalVar(name=name, type_expr=type_expr, thread_local=thread_local, extern=True)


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


CALL_CC_DEFAULT: ta.Final[str] = 'default'
CALL_CC_PRESERVE_GPR: ta.Final[str] = 'preserve_gpr'
CALL_CC_PRESERVE_ALL: ta.Final[str] = 'preserve_all'

_VALID_CALL_CCS: ta.Final[frozenset[str]] = frozenset((
    CALL_CC_DEFAULT,
    CALL_CC_PRESERVE_GPR,
    CALL_CC_PRESERVE_ALL,
))


@dc.dataclass(frozen=True, slots=True)
class ExternFn:
    name: str
    params: tuple[ta.Any, ...]
    ret: ta.Any
    vararg: bool = False
    cc: str = CALL_CC_DEFAULT

    def __call__(self, *args: ta.Any) -> ta.Any:  # pragma: no cover - AST call marker
        raise RuntimeError(f'extern C function {self.name!r} cannot be called from interpreted Python')


def extern_fn(
        name: str,
        params: ta.Sequence[ta.Any],
        ret: ta.Any,
        *,
        vararg: bool = False,
        cc: str = CALL_CC_DEFAULT,
) -> ExternFn:
    """Explicitly declare an external C symbol signature (or pull it automatically via `cimport`)."""

    if cc not in _VALID_CALL_CCS:
        raise ValueError(f'unsupported calling convention {cc!r}; expected one of {sorted(_VALID_CALL_CCS)}')

    return ExternFn(name=name, params=tuple(params), ret=ret, vararg=vararg, cc=cc)


##
# Intrinsic compile-time stubs (recognized directly by the semantic frontend).


def move(x: T) -> T:  # pragma: no cover
    """Explicitly transfer ownership of an affine value, invalidating the source binding."""

    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def drop(x: ta.Any) -> None:  # pragma: no cover
    """Explicitly destroy an affine value early (running `__del__`/`__exit__` if defined) and mark it moved."""

    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def defer(func: ta.Callable[..., ta.Any], *args: ta.Any) -> None:  # pragma: no cover
    """Schedule `func(*args)` to run in LIFO order on every exit from the enclosing block (normal, return, raise)."""

    del func, args
    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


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
    """Branch prediction hint (marks else arm cold/unlikely)."""

    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def unlikely(cond: ta.Any) -> bool:  # pragma: no cover
    """Branch prediction hint (marks then arm cold/unlikely)."""

    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')


def zero_init(ty: type[T]) -> T:  # pragma: no cover
    """Zero-initialize a stack value of type `ty` (100% mypy-friendly struct zero constructor)."""

    raise RuntimeError('llpy2 intrinsic cannot be executed in Python')
