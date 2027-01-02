"""
Injectable semantic module cache (`SModuleCache`) for `x.llpy2.sema`.

Caches built and ownership-checked `(SModule, SemaTypeSystem)` pairs per compiler instance so repeated JIT inline
emissions (`MirEmitter.emit_inline` / `compile_to_mir_fast`) skip AST parsing, monomorphization, and static
ownership/borrow verification without any process-global mutable state.
"""
import typing as ta

from paal.tools.c.targets import TargetSpec
from paal.utils import dataclasses as dc

from ..cimport import CHeaderModule
from ..decls import ExternFn
from ..decls import GlobalVar
from .nodes import SIntrinsicSpec
from .nodes import SModule
from .types import SemaTypeSystem


##


@dc.dataclass(frozen=True, slots=True)
class SModuleCacheKey:
    module_name: str
    target: TargetSpec
    structs: tuple[type, ...]
    globals_: tuple[GlobalVar, ...]
    externs: tuple[ExternFn, ...]
    functions: tuple[ta.Callable[..., ta.Any], ...]
    cheader_ids: tuple[int, ...]
    specs: tuple[tuple[str, tuple[tuple[str, int | float | bool], ...]], ...]
    hook_specs: tuple[tuple[str, SIntrinsicSpec], ...]
    check_ownership: bool
    strict_raw_ptrs: bool


def make_smodule_cache_key(
        *,
        module_name: str,
        target: TargetSpec,
        structs: ta.Sequence[type] = (),
        globals_: ta.Sequence[GlobalVar] = (),
        externs: ta.Sequence[ExternFn] = (),
        functions: ta.Sequence[ta.Callable[..., ta.Any]] = (),
        cheaders: ta.Sequence[CHeaderModule] = (),
        specs: ta.Mapping[str, ta.Mapping[str, int | float | bool]] | None = None,
        intrinsics: ta.Mapping[str, SIntrinsicSpec] | None = None,
        check_ownership: bool = True,
        strict_raw_ptrs: bool = False,
) -> SModuleCacheKey:
    frozen_specs: tuple[tuple[str, tuple[tuple[str, int | float | bool], ...]], ...] = (
        tuple(
            (fname, tuple(sorted(fspec.items())))
            for fname, fspec in sorted(specs.items())
        )
        if specs
        else ()
    )
    frozen_hooks: tuple[tuple[str, SIntrinsicSpec], ...] = (
        tuple(sorted(intrinsics.items()))
        if intrinsics
        else ()
    )

    return SModuleCacheKey(
        module_name=module_name,
        target=target,
        structs=tuple(structs),
        globals_=tuple(globals_),
        externs=tuple(externs),
        functions=tuple(functions),
        cheader_ids=tuple(id(ch) for ch in cheaders),
        specs=frozen_specs,
        hook_specs=frozen_hooks,
        check_ownership=check_ownership,
        strict_raw_ptrs=strict_raw_ptrs,
    )


@dc.dataclass(frozen=True, slots=True)
class _SModuleCacheEntry:
    smod: SModule
    type_sys: SemaTypeSystem
    # Retain references to CHeaderModules while cached so `id(ch)` cannot be recycled for another instance.
    cheaders: tuple[CHeaderModule, ...]


class SModuleCache:
    """Explicit, constructor-injected cache of compiled `(SModule, SemaTypeSystem)` pairs."""

    def __init__(self) -> None:
        super().__init__()

        self._entries: dict[SModuleCacheKey, _SModuleCacheEntry] = {}
        self._hits = 0
        self._misses = 0

    @property
    def hits(self) -> int:
        return self._hits

    @property
    def misses(self) -> int:
        return self._misses

    def get(self, key: SModuleCacheKey) -> tuple[SModule, SemaTypeSystem] | None:
        entry = self._entries.get(key)
        if entry is not None:
            self._hits += 1
            return entry.smod, entry.type_sys

        self._misses += 1
        return None

    def put(
            self,
            key: SModuleCacheKey,
            smod: SModule,
            type_sys: SemaTypeSystem,
            *,
            cheaders: ta.Sequence[CHeaderModule] = (),
    ) -> None:
        self._entries[key] = _SModuleCacheEntry(
            smod=smod,
            type_sys=type_sys,
            cheaders=tuple(cheaders),
        )

    def clear(self) -> None:
        self._entries.clear()
        self._hits = 0
        self._misses = 0

    def __len__(self) -> int:
        return len(self._entries)
