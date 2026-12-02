"""
Central registry of pure-Python MIR-compiled runtime stubs (`STUBS`), consulted lazily by `paal.symbols.SymbolTable`.
"""
import threading
import typing as ta

from .compiler import StubRegistry


##


STUBS = StubRegistry()
_LOAD_LOCK = threading.Lock()
_LOADED = False


def ensure_loaded() -> StubRegistry:
    """Import all pure-Python stub modules once so every migrated helper name is registered in `STUBS`."""

    global _LOADED
    if _LOADED:
        return STUBS

    with _LOAD_LOCK:
        if not _LOADED:
            from . import builtins as ll_builtins  # noqa: PLC0415
            from . import calls  # noqa: PLC0415
            from . import containers  # noqa: PLC0415
            from . import ints  # noqa: PLC0415
            from . import mappings  # noqa: PLC0415
            from . import runtime  # noqa: PLC0415
            from . import seqs  # noqa: PLC0415
            from . import typechecks  # noqa: PLC0415
            ints.register(STUBS)
            seqs.register(STUBS)
            containers.register(STUBS)
            mappings.register(STUBS)
            runtime.register(STUBS)
            typechecks.register(STUBS)
            calls.register(STUBS)
            ll_builtins.register(STUBS)
            _LOADED = True

    return STUBS


def resolve_stub(name: str, syms: ta.Mapping[str, int]) -> int | None:
    reg = ensure_loaded()
    if not reg.has(name):
        return None
    return reg.resolve_addr(name, syms)
