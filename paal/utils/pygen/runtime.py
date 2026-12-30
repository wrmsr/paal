"""
Runtime JIT module execution and per-class `PyCodeObject` cloning helpers.

Intentionally has zero imports of `paal._rt` or `paal.clean`: callers pass `ephemeral=True` when running on a scratch
thread that must not pin GC-tracked modules into `sys.modules`.
"""
import inspect
import sys
import types
import typing as ta


##


def _ensure_parent_package(pkg_name: str) -> None:
    if not pkg_name or pkg_name in sys.modules:
        return
    parent, _, _ = pkg_name.rpartition('.')
    if parent:
        _ensure_parent_package(parent)
    pkg = types.ModuleType(pkg_name)
    pkg.__package__ = pkg_name
    pkg.__path__ = []
    sys.modules[pkg_name] = pkg


def exec_module(
        mod_name: str,
        source: str,
        *,
        package: str | None = None,
        filename: str | None = None,
        namespace: ta.Mapping[str, ta.Any] | None = None,
        ephemeral: bool = False,
) -> types.ModuleType:
    """
    Execute generated Python source into a `types.ModuleType`.

    When `ephemeral=False`, registers the module (and any synthetic parent package) in `sys.modules` so module globals
    remain real watched module namespaces. When `ephemeral=True`, leaves `sys.modules` untouched.
    """

    mod = types.ModuleType(mod_name)
    if package is not None:
        mod.__package__ = package
    ns = mod.__dict__
    if namespace:
        ns.update(namespace)

    if source:
        code = compile(source, filename or f'<pygen:{mod_name}>', 'exec')
        exec(code, ns)  # noqa: S102

    if not ephemeral:
        if package:
            _ensure_parent_package(package)
        sys.modules[mod_name] = mod

    return mod


##


_CODE_TYPE = types.CodeType


def clone_code(code: types.CodeType) -> types.CodeType:
    """Return a fresh `CodeType` (recursively cloning nested code constants) with empty runtime extra state."""

    consts = code.co_consts
    for c in consts:
        if type(c) is _CODE_TYPE:
            new_consts = tuple([
                clone_code(x) if type(x) is _CODE_TYPE else x
                for x in consts
            ])
            return code.replace(co_consts=new_consts)
    return code.replace()


def call_with_cloned_code(
        fn: ta.Callable[..., ta.Any],
        *args: ta.Any,
        **kwargs: ta.Any,
) -> ta.Any:
    """
    Invoke `fn(*args, **kwargs)` with a recursively cloned `CodeType` so every inner function/class constructed by
    `MAKE_FUNCTION` inside `fn` gets its own fresh `PyCodeObject` and a valid `func_version == co_version`.

    Post-hoc `f.__code__ = clone_code(f.__code__)` clears `PyFunctionObject.func_version` to `FUNC_VERSION_CLEARED` (1)
    in CPython 3.15, which breaks function-version guards; cloning the enclosing factory before invocation avoids any
    post-creation `__code__` mutation.
    """

    if not isinstance(fn, types.FunctionType):
        raise TypeError(f'Expected Python function, got {type(fn).__name__}')

    cloned = types.FunctionType(
        clone_code(fn.__code__),
        fn.__globals__,
        fn.__name__,
        fn.__defaults__,
        fn.__closure__,
    )
    if fn.__kwdefaults__ is not None:
        cloned.__kwdefaults__ = fn.__kwdefaults__
    return cloned(*args, **kwargs)


def clone_function_code(fn: types.FunctionType) -> types.FunctionType:
    """Clone `fn.__code__` (and any wrapped inner function's `__code__`) in-place."""

    fn.__code__ = clone_code(fn.__code__)
    if hasattr(fn, '__wrapped__'):
        unwrapped = inspect.unwrap(fn)
        if isinstance(unwrapped, types.FunctionType) and unwrapped is not fn:
            unwrapped.__code__ = clone_code(unwrapped.__code__)
    return fn


def clone_attr_code(
        obj: ta.Any,
        *,
        generated_attr: str | None = None,
) -> ta.Any:
    """
    Clone `CodeType`s on a generated function, property, descriptor, or companion class.

    Ensures distinct classes sharing a deduplicated pregen installer receive independent `PyCodeObject`s for monomorphic
    per-class profiling and specialization.
    """

    if isinstance(obj, types.FunctionType):
        if generated_attr is None or getattr(obj, generated_attr, False):
            clone_function_code(obj)
        elif hasattr(obj, '__wrapped__'):
            unwrapped = inspect.unwrap(obj)
            if isinstance(unwrapped, types.FunctionType) and getattr(unwrapped, generated_attr, False):
                unwrapped.__code__ = clone_code(unwrapped.__code__)
        return obj

    if isinstance(obj, property):
        if isinstance(obj.fget, types.FunctionType):
            clone_attr_code(obj.fget, generated_attr=generated_attr)
        if isinstance(obj.fset, types.FunctionType):
            clone_attr_code(obj.fset, generated_attr=generated_attr)
        if isinstance(obj.fdel, types.FunctionType):
            clone_attr_code(obj.fdel, generated_attr=generated_attr)
        return obj

    if isinstance(obj, (classmethod, staticmethod)):
        if isinstance(obj.__func__, types.FunctionType):
            clone_attr_code(obj.__func__, generated_attr=generated_attr)
        return obj

    if isinstance(obj, type):
        for val in obj.__dict__.values():
            if isinstance(val, (types.FunctionType, property, classmethod, staticmethod)):
                clone_attr_code(val, generated_attr=generated_attr)
        return obj

    return obj
