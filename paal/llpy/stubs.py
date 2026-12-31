"""
Central registry of pure-Python MIR-compiled runtime stubs (`STUBS`), consulted lazily by `paal.symbols.SymbolTable`.
"""
import threading
import typing as ta

from .compiler import StubRegistry
from .stubmem import SHARED_STUB_MEMS


##


STUBS = StubRegistry(mems=SHARED_STUB_MEMS)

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
            _LOADED = True

    return STUBS


def resolve_stub(name: str, syms: ta.Mapping[str, int]) -> int | None:
    reg = ensure_loaded()
    if not reg.has(name):
        return None
    return reg.resolve_addr(name, syms)
