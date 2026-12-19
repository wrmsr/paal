"""
Typed-Python AST -> SSA MIR compiler (`paal/llpy/compiler.py`).

Parses `@mir_fn` / `@mir_inline` Python functions strictly from AST (never executing them as Python) and lowers them
to `paal.mir.Function` SSA IR — emitting either immortal native stubs in `CodeMemory` or inline MIR directly into a
caller's `FunctionBuilder` / `FrameFunctionBuilder`.
"""
import threading
import types
import typing as ta

from .. import _rt
from ..cpy.pipeline import legalize
from ..mir.backend import assemble
from ..mir.builder import FunctionBuilder
from ..mir.nodes import Function
from ..mir.nodes import Ty
from ..mir.nodes import Value
from ..targets import get_native_target
from ..utils import check
from ..utils import dataclasses as dc
from .astcache import _PINNED_CSTRS  # noqa: F401
from .astcache import _PINNED_FLOATS  # noqa: F401
from .astcache import _POOL_LOCK  # noqa: F401
from .astcache import _RESOLVED_C_SYMS  # noqa: F401
from .astcache import _parse_fn
from .astcache import _parse_inline_fn
from .astcache import _pin_cstr  # noqa: F401
from .astcache import _pin_float  # noqa: F401
from .astcache import exact_type_addr  # noqa: F401
from .astcache import pop_inline_ast_cache  # noqa: F401
from .astcache import push_inline_ast_cache  # noqa: F401
from .intrinsics import _ty
from .lowering import _Compiler
from .types import MType


##
# Public entry points


def compile_ast(
        fn: ta.Callable[..., ta.Any],
        syms: ta.Mapping[str, int],
        *,
        name: str | None = None,
        spec: ta.Mapping[str, int | bool | float] | None = None,
        arch: str | None = None,
        inline_refcounts: bool | ta.Literal['loops', 'hot'] = 'hot',
        stub_resolver: ta.Callable[[types.FunctionType], int] | None = None,
) -> Function:
    """Compile a `@mir_fn` Python function's AST into a legalized, renderable MIR `Function`."""

    fn_obj = check.isinstance(fn, types.FunctionType)
    fdef = _parse_fn(fn_obj)
    ns = dict(fn_obj.__globals__)
    spec_map = dict(spec) if spec else {}
    a = arch or get_native_target().arch
    probe = _Compiler(FunctionBuilder('_tmp', ret=None, params=[]), syms, arch=a)
    ret_mt = probe.resolve_mtype(fdef.returns, ns)

    params: list[tuple[Ty, str]] = []
    param_mts: list[tuple[str, MType]] = []
    for p in fdef.args.args:
        if p.arg in spec_map:
            ns[p.arg] = spec_map[p.arg]
            continue

        pmt = probe.resolve_mtype(p.annotation, ns)
        params.append((_ty(pmt), p.arg))
        param_mts.append((p.arg, pmt))

    fn_name = name or fn.__name__
    b = FunctionBuilder(fn_name, ret=ret_mt.ty, params=params)
    entry = b.block('entry')
    cc = _Compiler(b, syms, arch=a, label_prefix='m', alloc_block=entry, stub_resolver=stub_resolver)
    cc.lower_top(fdef, ns, ret_mt, param_mts, fn_name)
    return legalize(b.fn, syms, inline_refcounts=inline_refcounts)


def emit_inline(
        fn: ta.Callable[..., ta.Any],
        b: FunctionBuilder,
        syms: ta.Mapping[str, int],
        args: ta.Sequence[tuple[Value, MType]],
        *,
        spec: ta.Mapping[str, int | bool | float] | None = None,
        arch: str | None = None,
        label_prefix: str = 'inl',
        stub_resolver: ta.Callable[[types.FunctionType], int] | None = None,
        exact: ta.Mapping[str, type] | None = None,
) -> Value | None:
    """
    Emit a `@mir_inline` / `@mir_fn` function inline directly into an active `FunctionBuilder`.

    What the site knows and the function would otherwise find out as it runs is said here, and the function is
    compiled for it - tests on it decided, the arms not taken never lowered:

     - `spec`: a parameter's value, a constant (the parameter is not passed). A `Const` among `args` does the same.
     - `exact`: a parameter's object is exactly of a type - `{'dict_obj': frozendict}` - where the code around the
       site has seen to it (a guard, how the object was made). Every read of that object's `ob_type` is then the
       type's address, in the function and in what it inlines. Only for the types `exact_type_addr` takes.
    """

    fn_obj = check.isinstance(fn, types.FunctionType)
    fdef = _parse_inline_fn(fn_obj)
    ns = dict(fn_obj.__globals__)
    if spec:
        ns.update(spec)
    a = arch or get_native_target().arch
    cc = _Compiler(b, syms, arch=a, label_prefix=label_prefix, alloc_block=b.fn.blocks[0], stub_resolver=stub_resolver)
    return cc.lower_inline_entry(fn_obj, fdef, ns, args, set(spec) if spec else set(), exact)


@dc.dataclass(frozen=True, slots=True)
class CompiledStub:
    name: str
    addr: int
    size: int
    mem: _rt.CodeMemory


def compile_stub(
        fn: ta.Callable[..., ta.Any],
        syms: ta.Mapping[str, int],
        *,
        name: str | None = None,
        spec: ta.Mapping[str, int | bool | float] | None = None,
        arch: str | None = None,
        via_text: bool = False,
        fast: bool = False,
        stub_resolver: ta.Callable[[types.FunctionType], int] | None = None,
) -> CompiledStub:
    """Compile a `@mir_fn` function into executable `CodeMemory` (retaining zero AST/MIR objects)."""

    a = arch or get_native_target().arch
    mir_fn = compile_ast(fn, syms, name=name, spec=spec, arch=a, stub_resolver=stub_resolver)
    code = assemble(mir_fn, arch=a, via_text=via_text, fast=fast)
    stub_name = name or fn.__name__

    mem = _rt.CodeMemory(len(code), pool='stubs')
    mem.write(0, code)
    mem.make_executable()
    return CompiledStub(name=stub_name, addr=mem.addr, size=len(code), mem=mem)


class StubRegistry:
    """Thread-safe registry & immortal cache of pure-Python MIR-compiled native stubs."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        # Separate dicts so registering a plain sub-stub (`spec is None`) allocates zero GC-tracked tuples.
        self._def_fns: dict[str, types.FunctionType] = {}
        self._def_specs: dict[str, dict[str, int | bool | float]] = {}
        self._fast: set[str] = set()
        self._fn_names: dict[types.FunctionType, str] = {}
        # Keyed by non-GC `str` (`f'{name}:{arch}'`) -> non-GC `_rt.CodeMemory` so lazy stub compilation on an
        # ephemeral scratch thread leaves zero surviving GC-tracked objects!
        self._compiled_mems: dict[str, _rt.CodeMemory] = {}
        self._in_flight: dict[str, tuple[int, threading.Event]] = {}

    def register(
            self,
            name: str,
            fn: ta.Callable[..., ta.Any],
            *,
            spec: dict[str, int | bool | float] | None = None,
            fast: bool = False,
    ) -> None:
        fn_obj = check.isinstance(fn, types.FunctionType)
        self._def_fns[name] = fn_obj
        if spec is not None:
            self._def_specs[name] = spec
        else:
            self._def_specs.pop(name, None)
        if fast:
            self._fast.add(name)
        else:
            self._fast.discard(name)

        if spec is None and fn_obj not in self._fn_names:
            self._fn_names[fn_obj] = name

    def names(self) -> tuple[str, ...]:
        return tuple(self._def_fns)

    def has(self, name: str) -> bool:
        return name in self._def_fns

    def get_def(self, name: str) -> tuple[types.FunctionType, dict[str, int | bool | float] | None]:
        return self._def_fns[name], self._def_specs.get(name)

    @property
    def _defs(self) -> dict[str, tuple[types.FunctionType, dict[str, int | bool | float] | None]]:
        return {k: (fn, self._def_specs.get(k)) for k, fn in self._def_fns.items()}

    def get_compiled_addr(self, key: str) -> int | None:
        mem = self._compiled_mems.get(key)
        return mem.addr if mem is not None else None

    def store_compiled_mem(self, key: str, mem: _rt.CodeMemory) -> int:
        with self._lock:
            existing = self._compiled_mems.setdefault(key, mem)
        return existing.addr

    def resolve_addr(self, name: str, syms: ta.Mapping[str, int], *, arch: str | None = None) -> int | None:
        fn = self._def_fns.get(name)
        if fn is None:
            return None
        spec = self._def_specs.get(name)

        a = arch or get_native_target().arch
        key = f'{name}:{a}'
        hit = self._compiled_mems.get(key)
        if hit is not None:
            return hit.addr
        tid = threading.get_ident()
        while True:
            with self._lock:
                hit = self._compiled_mems.get(key)
                if hit is not None:
                    return hit.addr
                inflight = self._in_flight.get(key)
                if inflight is None:
                    ev = threading.Event()
                    self._in_flight[key] = (tid, ev)
                    break

                owner_tid, ev = inflight
                if owner_tid == tid:
                    raise RuntimeError(f'cyclic paal.llpy stub dependency on {name!r}')

            ev.wait()

        try:
            def _resolve_sub(sub_fn: types.FunctionType) -> int:
                with self._lock:
                    sub_name = self._fn_names.get(sub_fn)
                    if sub_name is None:
                        sub_name = f'_ll_{sub_fn.__name__}'
                        self.register(sub_name, sub_fn)

                return check.not_none(self.resolve_addr(sub_name, syms, arch=a))

            prev_disabled = _rt.is_thread_disabled()
            if not prev_disabled:
                _rt.set_thread_disabled(True)
            try:
                stub = compile_stub(
                    fn,
                    syms,
                    name=name,
                    spec=spec,
                    arch=a,
                    fast=name in self._fast,
                    stub_resolver=_resolve_sub,
                )
            finally:
                if not prev_disabled:
                    _rt.set_thread_disabled(False)
            return self.store_compiled_mem(key, stub.mem)
        finally:
            with self._lock:
                self._in_flight.pop(key, None)
                ev.set()
