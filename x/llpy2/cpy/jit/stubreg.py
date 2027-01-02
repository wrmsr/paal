"""
Thread-safe, constructor-injected native stub registry (`Llpy2StubRegistry`) matching `paal.llpy.compiler.StubRegistry`.

Coordinates single-flight per-key compilation, cyclic-dependency detection, recursive sub-stub resolution, and
`_rt.set_thread_disabled(True)` around compilation, sharing `paal.llpy.stubmem.StubMemoryStore` when injected so
warm Vault loads and live stub compiles synchronize on the exact same store with zero mutable module globals.
"""
import types
import typing as ta

from paal import _rt
from paal.llpy.stubmem import StubMemoryStore
from paal.mir.backend import assemble as mir_assemble
from paal.targets import get_native_target
from paal.utils import check
from paal.utils import dataclasses as dc

from ...backends.mir import MirSymValue
from ...backends.mir import PreserveWrapperCache
from ...cimport import CHeaderModule
from ...decls import ExternFn
from .adapter import Llpy2JitAdapter


##


@dc.dataclass(frozen=True, slots=True)
class CompiledStub:
    name: str
    addr: int
    size: int
    mem: _rt.CodeMemory


@dc.dataclass(frozen=True, slots=True)
class _StubDef:
    fn: types.FunctionType
    spec: ta.Mapping[str, int | float | bool] | None = None
    fast: bool = False
    structs: tuple[type, ...] = ()
    cheaders: tuple[CHeaderModule, ...] = ()
    externs: tuple[ExternFn, ...] = ()


class Llpy2StubRegistry:
    """Thread-safe registry & immortal `CodeMemory` cache of `x.llpy2`-compiled native stubs."""

    def __init__(
            self,
            *,
            adapter: Llpy2JitAdapter | None = None,
            mems: StubMemoryStore | None = None,
            preserve_cache: PreserveWrapperCache | None = None,
    ) -> None:
        super().__init__()

        self._mems = mems if mems is not None else StubMemoryStore()
        self._lock = self._mems.lock
        self._preserve = (
            preserve_cache
            if preserve_cache is not None
            else (adapter.preserve_cache if adapter is not None else PreserveWrapperCache())
        )
        self._adapter = adapter if adapter is not None else Llpy2JitAdapter(preserve_cache=self._preserve)
        self._defs: dict[str, _StubDef] = {}

    @property
    def mems(self) -> StubMemoryStore:
        return self._mems

    @property
    def adapter(self) -> Llpy2JitAdapter:
        return self._adapter

    @property
    def preserve_cache(self) -> PreserveWrapperCache:
        return self._preserve

    def register(
            self,
            name: str,
            fn: ta.Callable[..., ta.Any],
            *,
            spec: ta.Mapping[str, int | float | bool] | None = None,
            fast: bool = False,
            structs: ta.Sequence[type] = (),
            cheaders: ta.Sequence[CHeaderModule] = (),
            externs: ta.Sequence[ExternFn] = (),
    ) -> None:
        fn_obj = check.isinstance(fn, types.FunctionType)
        with self._lock:
            self._defs[name] = _StubDef(
                fn=fn_obj,
                spec=dict(spec) if spec is not None else None,
                fast=fast,
                structs=tuple(structs),
                cheaders=tuple(cheaders),
                externs=tuple(externs),
            )

    def names(self) -> tuple[str, ...]:
        return tuple(self._defs)

    def has(self, name: str) -> bool:
        return name in self._defs

    def get_def(self, name: str) -> tuple[types.FunctionType, dict[str, int | float | bool] | None]:
        sd = self._defs[name]
        return sd.fn, (dict(sd.spec) if sd.spec is not None else None)

    def get_compiled_addr(self, key: str) -> int | None:
        return self._mems.get_addr(key)

    def store_compiled_mem(self, key: str, mem: _rt.CodeMemory) -> int:
        return self._mems.store(key, mem).addr

    def compile_stub(
            self,
            fn: ta.Callable[..., ta.Any],
            syms: ta.Mapping[str, int],
            *,
            name: str | None = None,
            spec: ta.Mapping[str, int | float | bool] | None = None,
            arch: str | None = None,
            fast: bool = False,
            structs: ta.Sequence[type] = (),
            cheaders: ta.Sequence[CHeaderModule] = (),
            externs: ta.Sequence[ExternFn] = (),
    ) -> CompiledStub:
        """Compile one `@ll.fn` directly into executable `_rt.CodeMemory(..., pool='stubs')`."""

        eff_arch = arch or self._adapter.arch or get_native_target().arch
        stub_name = name or fn.__name__
        mir_fn = self._adapter.compile_ast(
            fn,
            syms,
            name=stub_name,
            spec=spec,
            sym_resolver=self.as_sym_resolver(syms, arch=eff_arch),
            structs=structs,
            cheaders=cheaders,
            externs=externs,
        )
        code = mir_assemble(mir_fn, arch=eff_arch, fast=fast)
        mem = _rt.CodeMemory(len(code), pool='stubs')
        mem.write(0, code)
        mem.make_executable()
        return CompiledStub(name=stub_name, addr=mem.addr, size=len(code), mem=mem)

    def resolve_addr(
            self,
            name: str,
            syms: ta.Mapping[str, int],
            *,
            arch: str | None = None,
    ) -> int | None:
        """Single-flight compile & cache registered stub `name`, returning its executable address or `None`."""

        sd = self._defs.get(name)
        if sd is None:
            return None

        eff_arch = arch or self._adapter.arch or get_native_target().arch
        key = f'{name}:{eff_arch}'
        existing = self._mems.get_addr(key)
        if existing is not None:
            return existing

        addr, claim_ev = self._mems.claim_or_wait(key, cycle_label='x.llpy2 stub')
        if addr is not None:
            return addr

        ev = check.not_none(claim_ev)
        try:
            prev_disabled = _rt.is_thread_disabled()
            if not prev_disabled:
                _rt.set_thread_disabled(True)
            try:
                stub = self.compile_stub(
                    sd.fn,
                    syms,
                    name=name,
                    spec=sd.spec,
                    arch=eff_arch,
                    fast=sd.fast,
                    structs=sd.structs,
                    cheaders=sd.cheaders,
                    externs=sd.externs,
                )
            finally:
                if not prev_disabled:
                    _rt.set_thread_disabled(False)
            return self._mems.store(key, stub.mem).addr
        finally:
            self._mems.release_claim(key, ev)

    def resolve_symbol(
            self,
            name: str,
            syms: ta.Mapping[str, int],
            *,
            arch: str | None = None,
    ) -> int | None:
        """Resolve either a registered `x.llpy2` stub OR a preserve-CC wrapper (pluggable into `SymbolTable`)."""

        if name in self._defs:
            return self.resolve_addr(name, syms, arch=arch)
        return self._preserve.resolve(name, syms, arch=arch)

    def as_sym_resolver(
            self,
            syms: ta.Mapping[str, int],
            *,
            arch: str | None = None,
    ) -> ta.Callable[[str], MirSymValue | None]:
        """Return a `sym_resolver` callback consulting `syms`, registered stubs, and preserve-CC wrappers."""

        def _resolve(name: str) -> MirSymValue | None:
            hit = syms.get(name)
            if hit is not None:
                return hit
            if name in self._defs:
                return self.resolve_addr(name, syms, arch=arch)
            return self._preserve.resolve(name, syms, arch=arch)

        return _resolve
