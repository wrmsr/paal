"""
Central registry of pure-Python MIR-compiled runtime stubs (`STUBS`), consulted lazily by `paal.symbols.SymbolTable`.
"""
import sys
import threading
import typing as ta

from .compiler import StubRegistry


##


STUBS = StubRegistry()

_LOAD_LOCK = threading.Lock()
_LOADED = False


def ensure_loaded() -> StubRegistry:
    """Import and register all pure-Python stub modules once."""

    global _LOADED
    if _LOADED:
        return STUBS

    with _LOAD_LOCK:
        if not _LOADED:
            from .lib import builtins as ll_builtins  # noqa: PLC0415
            from .lib import calls  # noqa: PLC0415
            from .lib import containers  # noqa: PLC0415
            from .lib import ints  # noqa: PLC0415
            from .lib import mappings  # noqa: PLC0415
            from .lib import runtime  # noqa: PLC0415
            from .lib import seqs  # noqa: PLC0415
            from .lib import sortbuiltins  # noqa: PLC0415
            from .lib import strbuiltins  # noqa: PLC0415
            from .lib import structs  # noqa: PLC0415
            from .lib import typechecks  # noqa: PLC0415

            ints.register(STUBS)
            seqs.register(STUBS)
            structs.register(STUBS)
            containers.register(STUBS)
            mappings.register(STUBS)
            runtime.register(STUBS)
            typechecks.register(STUBS)
            calls.register(STUBS)
            ll_builtins.register(STUBS)
            sortbuiltins.register(STUBS)
            strbuiltins.register(STUBS)

            # Reuse any `llpy` stubs already materialized directly from Vault without importing `llpy`.
            sc_mod = sys.modules.get(f'{__name__.partition(".")[0]}.hir.vault.stubs_cache')
            if sc_mod is not None:
                vault_mems = getattr(sc_mod, '_VAULT_LL_MEMS', None)
                if isinstance(vault_mems, dict) and vault_mems:
                    with STUBS._lock:  # noqa: SLF001
                        for k, mem in list(vault_mems.items()):
                            STUBS._compiled_mems.setdefault(k, mem)  # noqa: SLF001

            _LOADED = True

    return STUBS


def resolve_stub(name: str, syms: ta.Mapping[str, int]) -> int | None:
    reg = ensure_loaded()
    if not reg.has(name):
        return None
    return reg.resolve_addr(name, syms)
