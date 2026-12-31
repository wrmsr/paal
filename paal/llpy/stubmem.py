"""
Lightweight, import-safe storage for compiled `llpy` stub `CodeMemory` and single-flight claims.

Kept strictly free of `paal.llpy.compiler`, `paal.llpy.lib`, `paal.mir`, `paal.qbe`, and `paal.asm` so warm Vault
reloads can materialize and share compiled `llpy` stubs without importing the compiler stack. When `paal.llpy.stubs`
later loads on a cold miss, `StubRegistry` shares this `StubMemoryStore` directly.
"""
import threading

from .. import _rt


##


class StubMemoryStore:
    """Thread-safe store of compiled stub `CodeMemory` buffers and per-key single-flight claims."""

    __slots__ = ('_lock', '_mems', '_in_flight')

    def __init__(self) -> None:
        super().__init__()

        self._lock = threading.RLock()
        # Keyed by non-GC `str` (`f'{name}:{arch}'`) -> non-GC `_rt.CodeMemory` so lazy stub compilation on an
        # ephemeral scratch thread leaves zero surviving GC-tracked objects.
        self._mems: dict[str, _rt.CodeMemory] = {}
        self._in_flight: dict[str, tuple[int, threading.Event]] = {}

    @property
    def lock(self) -> threading.RLock:
        return self._lock

    def get_mem(self, key: str) -> _rt.CodeMemory | None:
        return self._mems.get(key)

    def get_addr(self, key: str) -> int | None:
        mem = self._mems.get(key)
        return mem.addr if mem is not None else None

    def store(self, key: str, mem: _rt.CodeMemory) -> _rt.CodeMemory:
        with self._lock:
            return self._mems.setdefault(key, mem)

    def claim_or_wait(
            self,
            key: str,
            *,
            cycle_label: str = 'paal.llpy stub',
    ) -> tuple[int | None, threading.Event | None]:
        """
        Return `(existing_addr, None)` if `key` is already materialized, or `(None, claim_event)` after installing
        this thread's single-flight claim (caller must pass `claim_event` to `release_claim(key, claim_event)` in a
        `finally:` block).
        """

        tid = threading.get_ident()
        while True:
            with self._lock:
                hit = self._mems.get(key)
                if hit is not None:
                    return hit.addr, None
                inflight = self._in_flight.get(key)
                if inflight is None:
                    ev = threading.Event()
                    self._in_flight[key] = (tid, ev)
                    return None, ev
                owner_tid, ev = inflight
                if owner_tid == tid:
                    raise RuntimeError(f'cyclic {cycle_label} dependency on {key!r}')
            ev.wait()

    def release_claim(self, key: str, ev: threading.Event) -> None:
        with self._lock:
            cur = self._in_flight.get(key)
            if cur is not None and cur[1] is ev:
                self._in_flight.pop(key, None)
                ev.set()


SHARED_STUB_MEMS = StubMemoryStore()
