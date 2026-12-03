"""
Central registry of pure-Python MIR-compiled runtime stubs (`STUBS`), consulted lazily by `paal.symbols.SymbolTable`.
"""
import threading
import typing as ta

from ..pool import run_on_clean_heap
from .compiler import StubRegistry


##


STUBS = StubRegistry()
_LOAD_LOCK = threading.Lock()
_LOADED = False


def _load_all_stubs() -> None:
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


def ensure_loaded() -> StubRegistry:
    """Import all pure-Python stub modules once on the clean heap so they never pin temporary compiler segments."""

    global _LOADED
    if _LOADED:
        return STUBS

    with _LOAD_LOCK:
        if not _LOADED:
            run_on_clean_heap(_load_all_stubs)
            _LOADED = True

    return STUBS


def resolve_stub(name: str, syms: ta.Mapping[str, int]) -> int | None:
    reg = ensure_loaded()
    if not reg.has(name):
        return None
    return reg.resolve_addr(name, syms)
